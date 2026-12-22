// A battle as a function of time (docs/battle-contracts.md section 9.2).
// Rounds are added in order; everything else is asked for by time, so playing,
// scrubbing and stepping backwards all give the same picture. No page, no
// graphics and no imports here: this file is tested with Node.

const FIELDS = 9;            // x, y, z, quaternion w x y z, turret, gun
const GRAVITY = 9.81;
const SHELL_LIFE = 6;
const STAND = 0.8, MAX_STEER = 0.7;    // m/s below which a car's wheels are left as they were; about 40 degrees
export const CREW = ['driver', 'commander', 'gunner', 'loader'];

/** The index of the last entry with `t` at or before the given time, or -1. */
export function lastAt(list, t) {
  let lo = 0, hi = list.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (list[mid].t <= t) lo = mid + 1; else hi = mid;
  }
  return lo - 1;
}

/** A repeatable number from 0 to 1 for a pair of whole numbers. */
export function noise(a, b = 0) {
  let h = Math.imul(a ^ 0x9e3779b9, 0x85ebca6b) ^ Math.imul(b + 0x7f4a7c15, 0xc2b2ae35);
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d);
  h = Math.imul(h ^ (h >>> 12), 0x297a2d39);
  return ((h ^ (h >>> 15)) >>> 0) / 4294967296;
}

function rotate(q, v) {      // hull to world
  const [w, x, y, z] = q, [a, b, c] = v;
  const tx = 2 * (y * c - z * b), ty = 2 * (z * a - x * c), tz = 2 * (x * b - y * a);
  return [a + w * tx + y * tz - z * ty, b + w * ty + z * tx - x * tz, c + w * tz + x * ty - y * tx];
}

const list = (x) => (Array.isArray(x) ? x : []);
const table = (x) => (x && typeof x === 'object' && !Array.isArray(x) ? x : {});
const isPoint = (p) => Array.isArray(p) && p.length >= 3 && p.every(Number.isFinite);
const isSpot = (p) => Array.isArray(p) && p.length >= 2 && p.slice(0, 2).every(Number.isFinite);
const UNKNOWN = Object.freeze({ t: -1, since: 0, state: 'unknown', pos: null });
const OWN = Object.freeze({ t: -1, since: 0, state: 'own', pos: null });
const GRACE = 0.25;        // a look is taken five times a second: a shot just before the sighting is told too
const SIDES = ['a', 'b'];

export class Replay {
  constructor(manifest, forces, parts) {
    this.parts = table(parts);
    this.times = [];                    // of every frame
    this.rounds = [];                   // {n, t (its start), end, orders}
    this.events = [];                   // all of them, in order of time
    this.units = new Map();             // id -> unit
    this.shells = new Map();            // id -> shell
    this.hill = [{ t: -1, side: null }];
    this.outcome = null;
    this.sides = {};
    this.places = [];                   // the arena's, for putting orders into words
    this.sights = { a: new Map(), b: new Map() };     // observer -> enemy id -> [{t, since, state, pos}]
    const nations = list(manifest && manifest.nations);
    for (const side of ['a', 'b']) {
      const force = table(table(forces)[side]);
      const nation = nations.find((n) => n && n.id === side) || {};
      this.sides[side] = { id: side, nation, name: nation.name || side.toUpperCase(), plan: typeof force.plan === 'string' ? force.plan : '', units: [], rejections: list(force.rejections), model: force.model && typeof force.model === 'object' ? force.model : null };
      for (const m of list(force.machines)) {
        const spec = table(force.specs)[m.design];
        if (!spec) continue;
        this._unit(m, side, spec, table(force.designs)[m.design]);
      }
    }
  }

  _unit(m, side, spec, design) {
    const parts = {}, crew = {};
    for (const group of [table(spec.hull).inside, table(spec.turret).inside]) {
      for (const name of Object.keys(table(group))) (CREW.includes(name) ? crew : parts)[name] = 'ok';
    }
    parts.barrel = 'ok';
    const axles = list(table(spec.hull).axles);
    if (spec.tracks && axles.length) axles.forEach((_, i) => { parts[`wheel_l${i + 1}`] = 'ok'; parts[`wheel_r${i + 1}`] = 'ok'; });
    else if (spec.tracks) { parts.track_l = 'ok'; parts.track_r = 'ok'; }
    const h = (Number(m.heading) || 0) / 2;
    this.units.set(m.id, {
      id: m.id, side, spec, design: design || {}, designName: m.design,
      start: [m.x, m.y, 0, Math.cos(h), 0, 0, Math.sin(h), 0, 0],
      frames: new Float32Array(0), roll: new Float32Array(0), steer: new Float32Array(0), count: 0,
      axles: spec.tracks ? axles : [],
      gauge: spec.tracks ? spec.hull.width + spec.tracks.width : 0,
      states: [{ t: -1, parts, crew, status: 'fighting', reason: '', by: null, since: 0, fire: null, turretOff: false }],
      hits: [], shots: [], fires: [], kills: [], blasts: [], orders: [], falls: [], arrivals: [],
    });
    this.sides[side].units.push(m.id);
  }

  get end() { return this.times.length ? this.times[this.times.length - 1] : 0; }

  // ---- loading ------------------------------------------------------------

  addRound(round) {
    const frames = table(round.frames), poses = list(frames.poses), ids = list(frames.ids);
    const t0 = Number(frames.t0) || 0, dt = Number(frames.dt) || 0.1;
    const before = this.times.length, start = before ? this.end : 0;
    for (let i = 0; i < poses.length; i++) this.times.push(t0 + i * dt);
    for (const u of this.units.values()) this._frames(u, ids.indexOf(u.id), poses, before);
    this.rounds.push({ n: round.round, t: start, end: this.end, orders: table(round.orders) });
    for (const [side, given] of Object.entries(table(round.orders))) {
      for (const [id, order] of Object.entries(table(table(given).accepted))) {
        const u = this.units.get(id);
        if (u && u.side === side) u.orders.push({ t: start, round: round.round, order });
      }
    }
    for (const e of list(round.events)) if (e && Number.isFinite(e.t)) this._event(e);
    this._settle(table(round.state));
    this._known(table(round.state).known);
  }

  _frames(u, at, poses, before) {
    const need = (before + poses.length) * FIELDS;
    if (u.frames.length < need) {
      const wider = new Float32Array(Math.max(need, u.frames.length * 2));
      wider.set(u.frames); u.frames = wider;
      const rolls = new Float32Array(wider.length / FIELDS * 2);
      rolls.set(u.roll); u.roll = rolls;
      const steers = new Float32Array(wider.length / FIELDS);
      steers.set(u.steer); u.steer = steers;
    }
    const f = u.frames;
    for (let i = 0; i < poses.length; i++) {
      const n = before + i, o = n * FIELDS, p = o - FIELDS;
      const row = list(poses[i]);
      const known = at >= 0 && row.length >= (at + 1) * FIELDS;
      for (let k = 0; k < FIELDS; k++) f[o + k] = known ? row[at * FIELDS + k] : n ? f[p + k] : u.start[k];
      if (!n || !u.gauge) continue;
      // How far each track has run: the way forward, and the turn times half the gauge.
      const [w, x, y, z] = [f[o + 3], f[o + 4], f[o + 5], f[o + 6]];
      const ax = 1 - 2 * (y * y + z * z), ay = 2 * (x * y + w * z);
      const bw = f[p + 3], bx = f[p + 4], by = f[p + 5], bz = f[p + 6];
      const cx = 1 - 2 * (by * by + bz * bz), cy = 2 * (bx * by + bw * bz);
      const along = (f[o] - f[p]) * ax + (f[o + 1] - f[p + 1]) * ay;
      const turn = Math.atan2(cx * ay - cy * ax, cx * ax + cy * ay) * u.gauge / 2;
      u.roll[n * 2] = u.roll[n * 2 - 2] + along - turn;
      u.roll[n * 2 + 1] = u.roll[n * 2 - 1] + along + turn;
      if (u.axles.length > 1) {       // the front wheels' angle from the curve driven: tan = curvature x wheelbase, held when it stands
        const dt = this.times[n] - this.times[n - 1], yaw = turn * 2 / u.gauge, was = u.steer[n - 1];
        const base = u.axles[0] - u.axles.slice(1).reduce((a, b) => a + b, 0) / (u.axles.length - 1);
        const raw = dt > 0 && Math.abs(along / dt) > STAND ? Math.max(-MAX_STEER, Math.min(MAX_STEER, Math.atan(yaw / along * base))) : was;
        u.steer[n] = was + (raw - was) * 0.5;
      }
    }
    u.count = before + poses.length;
  }

  /** A new entry in a unit's history, copied from the last one. */
  _change(u, t, change) {
    const last = u.states[u.states.length - 1];
    const next = { ...last, t, parts: { ...last.parts }, crew: { ...last.crew } };
    change(next);
    if (last.t === t) u.states[u.states.length - 1] = next; else u.states.push(next);
  }

  _event(e) {
    e = { ...e, index: this.events.length };
    this.events.push(e);
    const u = this.units.get(e.unit), t = e.t;
    if (e.type === 'shot' && isPoint(e.pos) && isPoint(e.vel)) {
      const gun = u ? u.spec.gun : {};
      this.shells.set(e.shell, { id: e.shell, by: e.unit, ammo: e.ammo, calibre: gun.calibre || 50, drag: gun.drag || 0.0002, t, pos: e.pos, vel: e.vel, end: null, last: null });
      if (u) u.shots.push(e);
    } else if (e.type === 'hit' && isPoint(e.pos)) {
      const shell = this.shells.get(e.shell);
      if (shell) this._stop(shell, e);
      if (e.result === 'ricochet' && isPoint(e.vel)) {
        this.shells.set(e.next, { ...(shell || { ammo: 'ap', calibre: 50, drag: 0.0002 }), id: e.next, by: e.by, t, pos: e.pos, vel: e.vel, end: null, last: null, bounced: true });
      }
      if (u) u.hits.push(e);
    } else if (e.type === 'impact' && isPoint(e.pos)) {
      const shell = this.shells.get(e.shell);
      if (shell) this._stop(shell, e);
    } else if (e.type === 'part' && u) {
      this._change(u, t, (s) => { (CREW.includes(e.part) ? s.crew : s.parts)[e.part] = e.state; });
    } else if (e.type === 'fire' && u) {
      const burning = u.fires[u.fires.length - 1];
      if (e.state === 'started') { if (!burning || burning.end !== null) u.fires.push({ t, end: null }); } else if (burning && burning.end === null) burning.end = t;
      this._change(u, t, (s) => { s.fire = e.state === 'started' ? t : null; });
    } else if (e.type === 'explode' && u) {
      u.blasts.push(e);
      this._change(u, t, (s) => {
        s.turretOff = true;
        for (const seat of Object.keys(s.crew)) s.crew[seat] = 'lost';
        for (const part of Object.keys(s.parts)) if (!/^(track|wheel)/.test(part)) s.parts[part] = 'out';
      });
    } else if (e.type === 'status' && u) {
      const by = this.units.get(e.by);
      if (u.states[u.states.length - 1].status === 'fighting' && e.status !== 'fighting') this._wreck(u, t);
      if (by && by.side !== u.side && u.states[u.states.length - 1].status === 'fighting') by.kills.push({ t, unit: u.id });
      this._change(u, t, (s) => { s.status = e.status; s.reason = e.reason || ''; s.by = e.by || null; s.since = t; });
    } else if (e.type === 'spotted' || e.type === 'lost_sight') this._note(e.side, e.unit, t, e.type === 'spotted' ? 'seen' : 'lost', e.pos);
    else if ((e.type === 'falls_back' || e.type === 'backs_off') && u) u.falls.push(e);
    else if (e.type === 'arrived' && u) u.arrivals.push(e);
    else if (e.type === 'hill') this.hill.push({ t, side: e.side || null });
    else if (e.type === 'end') this.outcome = { ...table(e.outcome), t };
  }

  // ---- fog: what a side knows of an enemy, and when (contracts 9.3) -------------

  _note(side, id, t, state, pos) {
    const u = this.units.get(id), seen = this.sights[side];
    if (!u || !seen || u.side === side) return;
    let list = seen.get(id);
    if (!list) seen.set(id, list = []);
    const last = list[list.length - 1];
    if (last && (last.state === 'wreck' || last.t > t)) return;
    list.push({ t, since: t, state, pos: isSpot(pos) ? pos.slice(0, 3) : last ? last.pos : null });
  }

  /** A machine put out of the fight while the other side sees it is a wreck at once. */
  _wreck(u, t) {
    const side = u.side === 'a' ? 'b' : 'a';
    if (this.sight(side, u.id, t).state === 'seen') this._note(side, u.id, t, 'wreck', null);
  }

  /** A round's `known`: an enemy found out of the fight is a wreck from the round's end. */
  _known(known) {
    for (const side of SIDES) {
      for (const [id, entry] of Object.entries(table(table(known)[side]))) {
        if (entry && entry.status && entry.status !== 'fighting') this._note(side, id, this.end, 'wreck', null);
      }
    }
  }

  /** What `side` knows of a machine at t: {state: 'own'|'seen'|'lost'|'unknown'|'wreck', pos, since}.
   * `pos` is where a lost machine was last seen; the others are drawn where they are. */
  sight(side, id, t) {
    const u = this.units.get(id);
    if (!u) return UNKNOWN;
    if (u.side === side) return OWN;
    const list = this.sights[side] && this.sights[side].get(id);
    const i = list ? lastAt(list, t) : -1;
    return i < 0 ? UNKNOWN : list[i];
  }

  /** Whether a view ('a', 'b', or anything else for both sides) draws a machine at t. */
  drawn(view, id, t) {
    if (view !== 'a' && view !== 'b') return true;
    const s = this.sight(view, id, t).state;
    return s === 'own' || s === 'seen' || s === 'wreck';
  }

  /** Drawn at t, or just after: for what happened at t. */
  shown(view, id, t) { return this.drawn(view, id, t) || this.drawn(view, id, t + GRACE); }

  /** Where an order's line ends: [x, y], or null. A lost enemy's is where it was last seen. */
  goal(view, order, t) {
    const id = order && order.target;
    if (!id || !this.units.has(id)) return order && isSpot(order.to) ? order.to : null;
    return this.drawn(view, id, t) ? this.pose(id, t).pos : this.sight(view, id, t).pos;
  }

  /** Who fired a hit, as far as a view knows, or null. */
  shooter(view, e) { return this.units.has(e.by) && this.shown(view, e.by, e.t) ? e.by : null; }

  /** How many machines one has put out by t, as far as a view knows. */
  kills(view, id, t) {
    const all = this.units.get(id).kills.slice(0, lastAt(this.units.get(id).kills, t) + 1);
    return view !== 'a' && view !== 'b' ? all.length : all.filter((k) => ['own', 'wreck'].includes(this.sight(view, k.unit, t).state)).length;
  }

  /** Whether the battle is over at t. */
  over(t) { return !!this.outcome && t >= this.outcome.t - 0.05; }

  /** Whether the other side's words and workings may be shown: all views, or the end. */
  open(view, side, t) { return (view !== 'a' && view !== 'b') || view === side || this.over(t); }

  /** The `falls_back` or `backs_off` in force for a machine, or null: it lasts until the next order or its next `arrived`. */
  falling(id, t) {
    const u = this.units.get(id), i = u ? lastAt(u.falls, t) : -1;
    if (i < 0) return null;
    const fall = u.falls[i], j = lastAt(u.arrivals, t), at = (x) => lastAt(u.orders, x > 0 ? x - 1e-6 : 0);
    if (j >= 0 && u.arrivals[j].t > fall.t) return null;
    return at(t) === at(fall.t) ? fall : null;
  }

  /** The first thing a shell meets ends it; a track also lets it on to the hull. */
  _stop(shell, e) {
    if (shell.end && !(shell.last.type === 'hit' && ['track', 'wheel'].includes(shell.last.result) && e.type === 'hit' && e.result !== 'blast')) return;
    if (e.t < shell.t) return;
    shell.end = { t: e.t, pos: e.pos };
    shell.last = e;
  }

  /** The round's own state has the last word on what is broken. */
  _settle(state) {
    for (const m of list(state.machines)) {
      const u = this.units.get(m && m.id);
      if (!u) continue;
      const last = u.states[u.states.length - 1];
      const differs = (have, want) => Object.entries(table(want)).some(([k, v]) => have[k] !== v);
      if (!differs(last.parts, m.parts) && !differs(last.crew, m.crew) && last.status === m.status && last.turretOff === !!m.turret_off) continue;
      this._change(u, this.end, (s) => {
        Object.assign(s.parts, table(m.parts)); Object.assign(s.crew, table(m.crew));
        if (s.status !== m.status) { s.status = m.status; s.since = this.end; s.reason = ''; s.by = null; }
        s.turretOff = !!m.turret_off;
      });
    }
  }

  // ---- asking by time ------------------------------------------------------

  /** The frame at or before t. */
  frameAt(t) {
    const times = this.times;
    let lo = 0, hi = times.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (times[mid] <= t + 1e-9) lo = mid + 1; else hi = mid; }
    return Math.max(0, lo - 1);
  }

  /** Where a machine is. `out` is filled and returned: {pos, rot, turret, gun, left, right, speed, steer}. */
  pose(id, t, out = { pos: [0, 0, 0], rot: [1, 0, 0, 0] }) {
    const u = this.units.get(id);
    if (!u || !u.count) {
      const s = u ? u.start : [0, 0, 0, 1, 0, 0, 0, 0, 0];
      for (let k = 0; k < 3; k++) out.pos[k] = s[k];
      for (let k = 0; k < 4; k++) out.rot[k] = s[3 + k];
      out.turret = out.gun = out.left = out.right = out.speed = out.steer = 0;
      return out;
    }
    const f = u.frames, last = u.count - 1;
    const i = Math.min(this.frameAt(t), last), j = Math.min(i + 1, last);
    const h = Math.max(0, i - 1), k = Math.min(j + 1, last);
    const span = this.times[j] - this.times[i];
    const s = span > 0 ? Math.min(1, Math.max(0, (t - this.times[i]) / span)) : 0;
    const H = h * FIELDS, I = i * FIELDS, J = j * FIELDS, K = k * FIELDS;
    for (let n = 0; n < 3; n++) {           // a smooth curve through the frames
      const a = f[H + n], b = f[I + n], c = f[J + n], d = f[K + n];
      out.pos[n] = b + 0.5 * s * (c - a + s * (2 * a - 5 * b + 4 * c - d + s * (3 * (b - c) + d - a)));
    }
    let dot = 0, size = 0;
    for (let n = 3; n < 7; n++) dot += f[I + n] * f[J + n];
    const way = dot < 0 ? -1 : 1;
    for (let n = 3; n < 7; n++) {
      const v = f[I + n] * (1 - s) + way * f[J + n] * s;
      out.rot[n - 3] = v; size += v * v;
    }
    size = Math.sqrt(size) || 1;
    for (let n = 0; n < 4; n++) out.rot[n] /= size;
    let turn = f[J + 7] - f[I + 7];
    if (turn > Math.PI) turn -= 2 * Math.PI; else if (turn < -Math.PI) turn += 2 * Math.PI;
    out.turret = f[I + 7] + turn * s;
    out.gun = f[I + 8] + (f[J + 8] - f[I + 8]) * s;
    out.left = u.roll[i * 2] + (u.roll[j * 2] - u.roll[i * 2]) * s;
    out.right = u.roll[i * 2 + 1] + (u.roll[j * 2 + 1] - u.roll[i * 2 + 1]) * s;
    out.steer = u.axles.length > 1 ? u.steer[i] + (u.steer[j] - u.steer[i]) * s : 0;
    const dx = f[J] - f[I], dy = f[J + 1] - f[I + 1], dz = f[J + 2] - f[I + 2];
    out.speed = span > 0 ? Math.sqrt(dx * dx + dy * dy + dz * dz) / span : 0;
    return out;
  }

  condition(id, t) {
    const u = this.units.get(id);
    return u.states[Math.max(0, lastAt(u.states, t))];
  }

  /** The order in force: {t, round, order}, or null before the first one. */
  order(id, t) {
    const u = this.units.get(id), i = lastAt(u.orders, t > 0 ? t - 1e-6 : 0);  // as in round()
    return i < 0 ? null : u.orders[i];
  }

  /** The round being played at t, or null before any is loaded. */
  round(t) {
    if (!this.rounds.length) return null;
    // A round's last moment belongs to it, and the next one starts just after.
    for (let i = this.rounds.length - 1; i > 0; i--) if (t > this.rounds[i].t + 1e-6) return this.rounds[i];
    return this.rounds[0];
  }

  /** Who holds the hill and for how long: {side, clock}. */
  hillAt(t) {
    const h = this.hill[Math.max(0, lastAt(this.hill, t))];
    const stop = this.outcome ? Math.min(t, this.outcome.t) : t;
    return { side: h.side, clock: h.side ? Math.max(0, stop - h.t) : 0 };
  }

  /** Machines still fighting on a side, and what they cost. */
  strength(side, t) {
    let count = 0, cost = 0;
    for (const id of this.sides[side].units) {
      if (this.condition(id, t).status !== 'fighting') continue;
      count += 1; cost += this.units.get(id).spec.cost || 0;
    }
    return { count, cost };
  }

  /** Where a shell is at t, or null when it is not in the air. */
  shellAt(shell, t) {
    const age = t - shell.t;
    if (age < 0 || age > SHELL_LIFE || (shell.end && t > shell.end.t)) return null;
    return this.path(shell, age);
  }

  /** The shell's place after `age` seconds. Drag slows it along its own line,
   * gravity bends it, and the end is where the file says it was. */
  path(shell, age) {
    const [vx, vy, vz] = shell.vel, v = Math.sqrt(vx * vx + vy * vy + vz * vz) || 1;
    const k = shell.drag * v;
    const run = (s) => (k > 1e-9 ? Math.log(1 + k * s) / k : s);
    const p = shell.pos;
    if (shell.end) {
      const T = shell.end.t - shell.t, q = shell.end.pos;
      if (T <= 0) return [...q];
      const s = run(age) / run(T);
      return [p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s,
        p[2] + (q[2] - p[2]) * s + 0.5 * GRAVITY * age * (T - age)];
    }
    const s = run(age);
    return [p[0] + vx * s, p[1] + vy * s, p[2] + vz * s - 0.5 * GRAVITY * age * age];
  }

  /** A point of the world seen from a hull: x forward, y left, z up. */
  toHull(id, t, point) {
    const { pos, rot } = this.pose(id, t);
    return rotate([rot[0], -rot[1], -rot[2], -rot[3]], point.map((v, i) => v - pos[i]));
  }

  toWorld(id, t, point) {
    const { pos, rot } = this.pose(id, t);
    return rotate(rot, point).map((v, i) => v + pos[i]);
  }
}

/** How far up its spring a car's wheel is drawn (below 0: down), from where it rests,
 * so that it touches the ground: (x, y, z) is the bottom of the resting wheel in the
 * hull, and it goes at most `down` and `up`. A car lying over lets its wheels hang. */
export function wheelLift(ground, pos, rot, x, y, z, down, up) {
  const [w, a, b, c] = rot, upright = 1 - 2 * (a * a + b * b);
  if (upright < 0.5) return -down;
  const east = pos[0] + (1 - 2 * (b * b + c * c)) * x + 2 * (a * b - w * c) * y + 2 * (a * c + w * b) * z;
  const north = pos[1] + 2 * (a * b + w * c) * x + (1 - 2 * (a * a + c * c)) * y + 2 * (b * c - w * a) * z;
  const height = pos[2] + 2 * (a * c - w * b) * x + 2 * (b * c + w * a) * y + upright * z;
  return Math.min(up, Math.max(-down, (ground.height(east, north) - height) / upright));
}

/** The battlefield's ground: bilinear between grid points, level past the edge. */
export class Ground {
  constructor(arena) {
    this.cell = arena.cell; this.n = arena.n; this.size = arena.size;
    this.h = new Float32Array(arena.n * arena.n);
    arena.heights.forEach((row, j) => this.h.set(row, j * arena.n));
  }

  height(x, y) {
    const top = this.n - 1;
    let u = Math.min(top, Math.max(0, x / this.cell)), v = Math.min(top, Math.max(0, y / this.cell));
    const i = Math.min(Math.floor(u), top - 1), j = Math.min(Math.floor(v), top - 1);
    u -= i; v -= j;
    const h = this.h, a = j * this.n + i, b = a + this.n;
    return (h[a] * (1 - u) + h[a + 1] * u) * (1 - v) + (h[b] * (1 - u) + h[b + 1] * u) * v;
  }

  normal(x, y, d = 2) {
    const dx = (this.height(x + d, y) - this.height(x - d, y)) / (2 * d);
    const dy = (this.height(x, y + d) - this.height(x, y - d)) / (2 * d);
    const s = 1 / Math.sqrt(dx * dx + dy * dy + 1);
    return [-dx * s, -dy * s, s];
  }
}

export function clock(t) {
  const s = Math.max(0, Math.floor(t + 1e-6));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
