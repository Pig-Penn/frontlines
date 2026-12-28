// Loading and caching of one run's files. Turn files are fetched on demand and
// kept in a small LRU cache; a compact per-turn summary (for the strength strip
// and running cost totals) is kept for every turn that has ever been loaded.

const MAX_CACHED_TURNS = 150;

async function fetchJSON(url) {
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

export function fetchRuns() {
  return fetchJSON('/api/runs');
}

/** One file of a run that is not open, such as its map. */
export function runFile(id, name) {
  return fetchJSON(`/runs/${encodeURIComponent(id)}/${name}`);
}

export function summarizeTurn(turn) {
  const state = turn.state || {};
  const nations = {};
  const regions = state.regions || {};
  for (const id of Object.keys(state.nations || {})) {
    const ns = state.nations[id];
    nations[id] = { units: 0, strength: 0, regions: 0, pp: ns.production_points ?? 0 };
    // Economy keys (phase 4), kept only when the turn file has them.
    if (ns.manpower !== undefined && ns.manpower !== null) {
      nations[id].mp = ns.manpower;
      nations[id].mpIncome = ns.manpower_income ?? null;
      nations[id].income = ns.income ?? null;
    }
    // Oil and steel (phase 4 stage B), only when the turn file has them.
    if (typeof ns.oil === 'number' || typeof ns.steel === 'number') {
      nations[id].oil = ns.oil ?? null;
      nations[id].steel = ns.steel ?? null;
    }
  }
  // Tech (phase 5), only when the turn file has it: levels and the points a turn put into research.
  for (const id of Object.keys(state.nations || {})) {
    const ns = state.nations[id];
    if (ns && ns.tech && typeof ns.tech === 'object') {
      nations[id].tech = {};
      for (const [f, t] of Object.entries(ns.tech)) nations[id].tech[f] = Number(t && t.level) || 0;
      nations[id].rs = Object.values(ns.research && typeof ns.research === 'object' ? ns.research : {})
        .reduce((a, v) => a + (Number(v) || 0), 0);
    }
  }
  for (const u of state.units || []) {
    const n = nations[u.nation] || (nations[u.nation] = { units: 0, strength: 0, regions: 0, pp: 0 });
    n.units += 1;
    n.strength += Number(u.strength) || 0;
  }
  for (const r of Object.values(regions)) {
    if (r && r.owner) {
      const n = nations[r.owner] || (nations[r.owner] = { units: 0, strength: 0, regions: 0, pp: 0 });
      n.regions += 1;
    }
  }
  const cost = {};
  const leaders = (turn.record && turn.record.leaders) || {};
  for (const [id, l] of Object.entries(leaders)) cost[id] = Number(l && l.cost_usd) || 0;
  // What the strip marks: battles, and regions taken by whom.
  const taken = {};
  let fights = 0;
  for (const ev of (turn.record && Array.isArray(turn.record.events) ? turn.record.events : [])) {
    if (!ev) continue;
    if (ev.type === 'battle' || ev.type === 'sea_battle') fights += 1;
    if (ev.type === 'capture' && ev.to_owner) taken[ev.to_owner] = (taken[ev.to_owner] || 0) + 1;
  }
  return { turn: turn.turn, date: turn.date, nations, cost, fights, taken };
}

export class RunStore {
  constructor(runId) {
    this.runId = runId;
    this.base = `/runs/${encodeURIComponent(runId)}`;
    this.manifest = null;
    this.map = null;
    this.catalog = null;
    this.cache = new Map(); // n -> Promise<turn>
    this.loaded = new Map(); // n -> turn (resolved)
    this.summaries = new Map(); // n -> summary
    this.onSummary = null;
    this._prefetching = false;
  }

  async load() {
    const [manifest, map, catalog] = await Promise.all([
      fetchJSON(`${this.base}/run.json`),
      fetchJSON(`${this.base}/map.json`),
      fetchJSON(`${this.base}/catalog.json`).catch(() => ({ units: {}, terrain: {}, rules: {} })),
    ]);
    this.manifest = manifest;
    this.map = map;
    this.catalog = catalog;
  }

  get latest() {
    const n = this.manifest && this.manifest.latest_turn;
    return Number.isInteger(n) && n >= 0 ? n : 0;
  }

  /** Re-read the manifest. Returns true when something visible changed. */
  async refreshManifest() {
    const next = await fetchJSON(`${this.base}/run.json`);
    const prev = this.manifest;
    this.manifest = next;
    return !prev || prev.latest_turn !== next.latest_turn || prev.status !== next.status;
  }

  getTurn(n) {
    let p = this.cache.get(n);
    if (p) {
      this.cache.delete(n); // refresh LRU position
      this.cache.set(n, p);
      return p;
    }
    const num = String(n).padStart(4, '0');
    p = fetchJSON(`${this.base}/turns/turn_${num}.json`).then((t) => {
      this.loaded.set(n, t);
      this._remember(n, t);
      return t;
    });
    p.catch(() => {
      // Do not cache failures: the file may simply not be written yet.
      if (this.cache.get(n) === p) this.cache.delete(n);
    });
    this.cache.set(n, p);
    while (this.cache.size > MAX_CACHED_TURNS) {
      const oldest = this.cache.keys().next().value;
      this.cache.delete(oldest);
      this.loaded.delete(oldest);
    }
    return p;
  }

  _remember(n, turn) {
    if (!this.summaries.has(n)) {
      this.summaries.set(n, summarizeTurn(turn));
      if (this.onSummary) this.onSummary(n);
    }
  }

  /** Quietly load every turn up to latest so the strip and cost totals fill in. */
  async prefetch(concurrency = 3) {
    if (this._prefetching) return;
    this._prefetching = true;
    try {
      let next = 0;
      const worker = async () => {
        while (next <= this.latest) {
          const n = next++;
          if (this.summaries.has(n)) continue;
          try { await this.getTurn(n); } catch (e) { /* file not there yet; retried on next prefetch */ }
        }
      };
      await Promise.all(Array.from({ length: concurrency }, worker));
    } finally {
      this._prefetching = false;
    }
  }

  /** Total cost of a nation through turn n, or null while turns are missing. */
  runningCost(nationId, n) {
    let total = 0;
    for (let i = 0; i <= n; i++) {
      const sm = this.summaries.get(i);
      if (!sm) return null;
      total += (sm.cost && sm.cost[nationId]) || 0;
    }
    return total;
  }
}
