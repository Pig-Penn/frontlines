// Where to look, and how fast time may go: what a cameraman and a cutter would do. Everything comes from the events of the
// battle, each worth so much, and through one side's eyes only from those it saw. No page and no graphics here.

import { lastAt } from './replay.js';

const AHEAD = 5;           // seconds of the battle, at normal speed, it looks ahead: a shot is best seen from before it is fired
const NEAR = 90;           // metres within which other things that happen make a place more worth a look
const LINGER = 1.8;        // seconds to stay after what one came for
const QUIET = 0.45;        // of what is usual in the battle: below it time goes at double speed, and at four times with next to nothing going on

const HIT = { through: 5, track: 2, wheel: 2, barrel: 2.5, ricochet: 2, stopped: 2, blast: 0.8 };
const BOMB = 3.5;          // a mortar's bomb coming down
const AIR = { drop: 5, hit: 1.5, crash: 7, down: 8, comes: 1 };
const SEA = { torpedo: 4, struck: 10, sinks: 9, aground: 3, ashore: 3 };

/** What an event is worth, and whom to look at: {w, at, by} or null. */
function worth(e) {
  switch (e.type) {
    case 'status': return e.status === 'fighting' ? null : { w: 9, at: e.unit, by: e.by };
    case 'explode': return { w: 6, at: e.unit };
    case 'fire': return e.state === 'started' ? { w: 3, at: e.unit } : null;
    case 'hit': return { w: HIT[e.result] || 1, at: e.unit, by: e.by };
    case 'shot': return { w: 1.2, at: e.unit };
    case 'ram': return { w: 4, at: Array.isArray(e.units) ? e.units[0] : null };
    case 'burst': return { w: 0.08, at: e.at, by: e.unit };
    case 'man': return e.state === 'down' ? { w: 0.8, at: e.unit, by: e.by } : null;
    case 'pinned': return e.state === 'on' ? { w: 1, at: e.unit } : null;
    case 'work': return { w: 1.5, at: e.by };
    case 'air': return AIR[e.what] ? { w: AIR[e.what], at: e.unit, by: e.by } : null;
    case 'sea': return SEA[e.what] ? { w: SEA[e.what], at: e.unit, by: e.by } : null;
    default: return null;
  }
}

/** Everything worth a look, in the order of time: {t, w, at, by}. `by` is left out if this view does not know it. */
export function moments(replay, view = 'both') {
  const out = [];
  for (const e of replay.events) {
    const bomb = e.type === 'impact' && replay.shells.get(e.shell);
    if (bomb && bomb.bomb && Array.isArray(e.pos)) {          // where a mortar's bomb comes down, which all see: a place, not a unit
      out.push({ t: e.t, w: BOMB, at: null, pos: e.pos, by: replay.shown(view, bomb.by, bomb.t) ? bomb.by : null });
      continue;
    }
    const m = worth(e);
    if (!m || !m.at || !replay.who(m.at) || !replay.shown(view, m.at, e.t)) continue;
    out.push({ t: e.t, w: m.w, at: m.at, by: m.by && m.by !== m.at && replay.who(m.by) && replay.shown(view, m.by, e.t) ? m.by : null });
  }
  return out;
}

export class Director {
  constructor(replay) { Object.assign(this, { replay, view: 'both', known: -1, list: [], calm: [] }); }

  setView(view) { this.view = view; this.known = -1; }

  _sync() {
    const { replay } = this;
    if (this.known === replay.events.length) return;
    this.known = replay.events.length;
    this.list = moments(replay, this.view);
    // How much goes on in every second, with what is just before and after it.
    const bins = new Float32Array(Math.ceil(replay.end) + 4), near = [0.35, 0.7, 1, 0.8, 0.5];
    for (const m of this.list) near.forEach((k, i) => { const at = Math.floor(m.t) + i - 3; if (at >= 0 && at < bins.length) bins[at] += m.w * k; });
    const some = [...bins].filter((v) => v > 0.5).sort((p, q) => p - q);
    this.usual = Math.max(2, some.length ? some[some.length >> 1] : 0);
    this.calm = bins;
  }

  /** How fast time may go at t: 1, 2 or 4. */
  pace(t) {
    this._sync();
    const k = (this.calm[Math.floor(t)] || 0) / this.usual;
    return k >= QUIET ? 1 : k >= QUIET / 3 ? 2 : 4;
  }

  /** The best thing to look at from t on, when time goes at `speed`: {t, w, at, by, score} or null. */
  pick(t, speed = 1) {
    this._sync();
    const { list, replay, view } = this, ahead = AHEAD * Math.max(1, speed), from = lastAt(list, t - 0.4) + 1, soon = [];
    for (let i = from; i < list.length && list[i].t <= t + ahead; i++) if (list[i].pos || replay.drawn(view, list[i].at, t)) soon.push(list[i]);
    if (!soon.length) return null;
    const where = new Map(), at = (m) => { if (m.pos) return m.pos; if (!where.has(m.at)) where.set(m.at, replay.pose(m.at, t).pos.slice()); return where.get(m.at); };
    const heavy = soon.filter((m) => m.w >= 1), pool = heavy.length ? heavy : soon;
    let best = null;
    for (const m of pool) {
      const p = at(m), late = 1 - 0.6 * Math.max(0, m.t - t) / (ahead + 3);
      let score = m.w * late;
      for (const o of heavy) if (o !== m) { const q = at(o); if (Math.hypot(p[0] - q[0], p[1] - q[1]) < NEAR) score += o.w * 0.25; }
      if (!best || score > best.score) best = { ...m, score };
    }
    return best;
  }

  /** Until when a look at `m` should last. */
  static until(m) { return m.t + LINGER; }
}
