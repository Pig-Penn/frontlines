// Loads a battle's files, and keeps up with one that is still being played.

import { Replay } from './replay.js';

const AHEAD = 4;             // rounds fetched side by side

async function fetchJSON(url) {
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

export class BattleStore {
  constructor(runId) {
    this.runId = runId;
    this.base = `/runs/${encodeURIComponent(runId)}`;
    this.manifest = null;
    this.replay = null;
    this.onRound = () => {};
    this.loading = false;
  }

  async load() {
    this.manifest = await fetchJSON(`${this.base}/run.json`);
    if (this.manifest.mode !== 'battle') throw new Error('this run is a war, not a battle');
    const [arena, parts, forces] = await Promise.all(
      ['arena', 'parts', 'forces'].map((name) => fetchJSON(`${this.base}/${name}.json`)));
    Object.assign(this, { arena, parts, forces });
    this.replay = new Replay(this.manifest, forces, parts);
  }

  get latest() { const n = this.manifest.latest_turn; return Number.isInteger(n) && n > 0 ? n : 0; }
  get running() { return this.manifest.status === 'running'; }
  get complete() { return this.replay.rounds.length >= this.latest; }

  /** Load the rounds not yet here, in order. A missing file is tried again by the next call. */
  async loadRounds() {
    if (this.loading) return;
    this.loading = true;
    try {
      while (!this.complete) {
        const from = this.replay.rounds.length + 1, to = Math.min(this.latest, from + AHEAD - 1);
        const wanted = [];
        for (let n = from; n <= to; n++) wanted.push(fetchJSON(`${this.base}/rounds/round_${String(n).padStart(4, '0')}.json`));
        const got = await Promise.allSettled(wanted);
        for (const r of got) {
          if (r.status === 'rejected') throw r.reason;
          this.replay.addRound(r.value);
          this.onRound();
        }
      }
    } finally {
      this.loading = false;
    }
  }

  async refresh() {
    const old = this.manifest;
    this.manifest = await fetchJSON(`${this.base}/run.json`);
    return old.status !== this.manifest.status || old.latest_turn !== this.manifest.latest_turn;
  }
}
