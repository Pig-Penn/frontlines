// A battle as a function of time (docs/battle-contracts.md section 9.2).
// Rounds are added in order; everything else is asked for by time, so playing,
// scrubbing and stepping backwards all give the same picture. No page, no
// graphics and no imports here: this file is tested with Node.

const FIELDS = 9;            // x, y, z, quaternion w x y z, turret, gun
const PLANE = 8;             // of a plane: x, y, z, quaternion w x y z, and whether it is over the field (contracts 14.2)
const BOAT = 5;              // of a boat besides: its second turret and that one's gun, rudder, screws, and how full of water it is (contracts 15.10)
const SCREWS = 38;           // radians a second its screws turn at full speed
const GRAVITY = 9.81;
const SHELL_LIFE = 6, BOMB_LIFE = 14;
const STAND = 0.8, MAX_STEER = 0.7;    // m/s below which a car's wheels are left as they were; about 40 degrees
const DIRTY = 280, SOOTY = 8;          // metres driven, and shots fired, that bring a machine two thirds of the way to the dirtiest
// How much one of each wears a machine's paint; the wear goes to 1 as the sum of them grows.
const WEAR = { through: 0.2, stopped: 0.16, ricochet: 0.14, track: 0.1, wheel: 0.1, barrel: 0.1, blast: 0.14, rifles: 0.01, mg: 0.02, shot: 0.01 };
export const CREW = ['driver', 'commander', 'gunner', 'loader'];
export const POSES = ['stand', 'run', 'kneel', 'lie', 'down'];     // a man's pose is its index (contracts 12.8); a lying man who moves crawls
/** A part or a seat of a boat's second gun is called as on its first, with this before it. */
export const AFT = 'aft_';
export const isSeat = (name) => CREW.includes(name.startsWith(AFT) ? name.slice(AFT.length) : name);
const MEN_GAP = 0.45;      // seconds: frames of men further apart than this are not drawn between
const BLEND_S = 0.35;      // seconds a man takes to change his pose
const LIE_S = 0.55;        // and to lie down or get up from it
export const GUNS = ['rifle', 'mg', 'rocket', 'at_rifle'];       // what a man may carry
export const HEAVY = ['rocket', 'at_rifle'];                      // weapons that send shells, each worked by a team
/** Weapons that are carried in pieces and put up, each the whole of a squad of three (battle-teams contracts 17). */
export const CREWED = ['mortar', 'heavy_mortar', 'light_mg', 'heavy_mg'];
const gunKind = (g) => (GUNS.includes(g) || CREWED.includes(g) ? g : 'rifle');
const TEAM = 5;            // of a team in a frame: x, y, up (0 packed, 1 ready), heading, where the weapon is laid from it
/** A tripod's machine gun in the second a `burst` of it stands for: so many rounds, this far apart. */
export const MG_ROUNDS = 9, MG_PERIOD = 0.11;

/** How many seconds into the second of burst number `index` man number `man` (from 0) fires. The men's kick, the
 * flashes and the tracers all go by it. */
export function shotDelay(index, man) { return noise(index + 1, man + 11) * 0.85; }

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
/** How far a man goes in a stride, which is two steps, at a speed. */
export const strideAt = (speed) => 0.6 + 0.5 * speed;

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

/** A hull may say where its turret stands (`turret_x`, which the engine's `turret_at` reads before the
 *  turret's own `x`). The viewer reads `spec.turret.x`, so the hull's place is written there, once, as
 *  the spec comes in. The guns against aircraft (`sky`) are drawn by skyguns.js from their own numbers. */
export function placeTurret(spec) {
  const x = spec && spec.hull && spec.hull.turret_x;
  if (typeof x === 'number' && spec.turret && !spec.turret.sky && spec.turret.x !== x) spec.turret = { ...spec.turret, x };
  return spec;
}
const isPoint = (p) => Array.isArray(p) && p.length >= 3 && p.every(Number.isFinite);
const isSpot = (p) => Array.isArray(p) && p.length >= 2 && p.slice(0, 2).every(Number.isFinite);
const HOME = { action: 'retreat', fire: 'free', speed: 'full' };
const UNKNOWN = Object.freeze({ t: -1, since: 0, state: 'unknown', pos: null });
const OWN = Object.freeze({ t: -1, since: 0, state: 'own', pos: null });
const WHOLE = Object.freeze({ t: -1, state: 'whole', by: null });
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
    this.hill = [{ t: -1, side: null, clock: 0, stopped: null }];
    this.squads = new Map();            // id -> squad; its id is in the same series as the machines' (contracts 12)
    this.planes = new Map();            // id -> plane; its id is in that series too (contracts 14)
    this.torpedoes = [];                // {id, by, t, pos, vel, end, struck (whom)}, in the order of their launch
    this.bombs = [];                    // the shells that are bombs
    this.mtimes = [];                   // of every frame of men (0.2 s apart, and only in rounds that have them)
    this._buf = null;
    this.outcome = null;
    this.sides = {};
    this.places = [];                   // the arena's, for putting orders into words
    this.works = [];                    // the arena's field works, for the same
    this.workLog = new Map();           // "id part" -> [{t, state, by}]: a part not in it is whole
    this.sights = { a: new Map(), b: new Map() };     // observer -> enemy id -> [{t, since, state, pos}]
    const nations = list(manifest && manifest.nations);
    for (const side of ['a', 'b']) {
      const force = table(table(forces)[side]);
      const nation = nations.find((n) => n && n.id === side) || {};
      this.sides[side] = { id: side, nation, name: nation.name || side.toUpperCase(), plan: typeof force.plan === 'string' ? force.plan : '', units: [], rejections: list(force.rejections), model: force.model && typeof force.model === 'object' ? force.model : null, squads: [], planes: [], tasks: list(force.tasks) };
      for (const m of list(force.machines)) {
        const spec = placeTurret(table(force.specs)[m.design]);
        if (!spec) continue;
        this._unit(m, side, spec, table(force.designs)[m.design]);
      }
      const kinds = table(force.squad_specs);
      for (const q of list(force.squads)) {
        if (!q || typeof q.id !== 'string' || this.units.has(q.id) || this.squads.has(q.id)) continue;
        const spec = kinds[q.design] || kinds[`${side}:${q.design}`] || Object.values(kinds).find((k) => k && k.name === q.design);
        this._squad(q, side, table(spec));
      }
      for (const p of list(force.planes)) {
        const spec = p && table(force.plane_specs)[p.design];
        if (spec && typeof p.id === 'string' && !this.who(p.id)) this._plane(p, side, spec);
      }
    }
  }

  _unit(m, side, spec, design) {
    const parts = {}, crew = {};
    for (const group of [table(spec.hull).inside, table(spec.turret).inside]) {
      for (const name of Object.keys(table(group))) (CREW.includes(name) ? crew : parts)[name] = 'ok';
    }
    parts.barrel = 'ok';
    const boat = table(spec.hull).boat;
    if (boat) {
      crew.driver = 'ok';                // on the bridge
      if (spec.aft) for (const name of [...Object.keys(table(table(spec.aft.turret).inside)), 'barrel']) (CREW.includes(name) ? crew : parts)[AFT + name] = 'ok';
    }
    const axles = list(table(spec.hull).axles);
    if (spec.tracks && axles.length) axles.forEach((_, i) => { parts[`wheel_l${i + 1}`] = 'ok'; parts[`wheel_r${i + 1}`] = 'ok'; });
    else if (spec.tracks) { parts.track_l = 'ok'; parts.track_r = 'ok'; }
    const h = (Number(m.heading) || 0) / 2;
    this.units.set(m.id, {
      id: m.id, side, spec, design: design || {}, designName: m.design, aboard: m.aboard || null, company: Number(m.company) || 0,
      start: [m.x, m.y, 0, Math.cos(h), 0, 0, Math.sin(h), 0, 0],
      frames: new Float32Array(0), roll: new Float32Array(0), steer: new Float32Array(0), run: new Float32Array(0), count: 0,
      axles: spec.tracks ? axles : [],
      gauge: spec.tracks ? spec.hull.width + spec.tracks.width : 0,
      states: [{ t: -1, parts, crew, status: 'fighting', reason: '', by: null, since: 0, fire: null, turretOff: false }],
      hits: [], shots: [], fires: [], kills: [], blasts: [], orders: [], falls: [], arrivals: [], bursts: [], ducks: [],
      ...(boat ? { boat, sea: new Float32Array(0), spun: new Float32Array(0), afloat: 0, holes: [], stores: [], lands: [], sunk: null } : {}),       // `holes`: {t, n}, how many are open from then on
      knocks: [],          // what has worn its paint: {t, sum}, the sum of it so far
    });
    this.sides[side].units.push(m.id);
  }

  /** A squad: its men are columns of its own frames. It keeps what a machine keeps (states, orders, falls, kills) beside them. */
  _squad(q, side, spec) {
    const kind = table(spec.kind), guns = list(kind.men).map(gunKind);
    const teams = list(kind.teams).filter((p) => Array.isArray(p) && p.length >= 2 && p.every((i) => Number.isInteger(i) && i >= 0)).map((p) => [p[0], p[1]]);
    const heading = Number.isFinite(q.heading) ? q.heading : side === 'a' ? 0 : Math.PI;
    this.squads.set(q.id, {
      id: q.id, side, spec, aboard: q.aboard || null, company: Number(q.company) || 0, design: table(spec.design), designName: q.design, name: String(spec.name || q.design || 'squad'), guns, n: guns.length,
      cost: Number(spec.cost) || Number(kind.cost) || 0, squad: true, count: 0,
      start: [Number(q.x) || 0, Number(q.y) || 0, heading], mx: new Float32Array(0), my: new Float32Array(0), mp: new Uint8Array(0),
      mg: new Float32Array(0),               // strides since the start, for his gait
      teams,                                 // [gunner, assistant], places in the squad from 0
      weapon: CREWED.includes(kind.crewed) ? kind.crewed : null,
      crew: null,                            // of a weapon's team: TEAM numbers for each frame of men
      crewLog: [],                           // its `team` events, {t, state}
      hist: guns.map(() => []),              // per man: [{t, state}] from `man` events
      gunHist: guns.map(() => []),           // per man: [{t, gun}] from `takes` events
      loads: [],                             // per round: {t, rockets, stress}, as its state has them
      states: [{ t: -1, parts: {}, crew: {}, status: 'fighting', reason: '', by: null, since: 0, fire: null, turretOff: false, pinned: false }],
      hits: [], shots: [], fires: [], kills: [], blasts: [], orders: [], falls: [], arrivals: [], bursts: [], ducks: [],
    });
    this.sides[side].squads.push(q.id);
  }

  /** A plane: it has frames of its own and keeps what a machine keeps. */
  _plane(p, side, spec) {
    const h = (Number(p.heading) || 0) / 2, kind = table(spec.kind), parts = { engine: 'ok', tank: 'ok', pilot: 'ok', wing_l: 'ok', wing_r: 'ok', control: 'ok' };
    if (kind.gunner) parts.gunner = 'ok';
    const full = list(table(kind.stores)[spec.stores])[1];
    this.planes.set(p.id, {
      id: p.id, side, spec: { ...spec, kind }, company: Number(p.company) || 0, design: table(spec.design), designName: p.design, name: String(kind.name || p.design || 'plane'), cost: Number(spec.cost) || 0, plane: true,
      start: [Number(p.x) || 0, Number(p.y) || 0, 0, Math.cos(h), 0, 0, Math.sin(h), 0], frames: new Float32Array(0), count: 0,
      states: [{ t: -1, parts, crew: {}, status: 'fighting', reason: '', by: null, since: 0, fire: null, turretOff: false }],
      full: Number(full) || 0,
      loads: [],                             // {t, n}: the bombs or rockets it has from then on
      visits: [],                            // `comes` and `goes`
      drops: [], rear: [],                   // what it let fall, and its gunner's fire
      hurtAt: null, crashed: null,           // when it was first harmed, and when it met the ground
      hits: [], shots: [], fires: [], kills: [], blasts: [], orders: [], falls: [], arrivals: [], bursts: [], ducks: [],
    });
    this.sides[side].planes.push(p.id);
  }

  _planeFrames(planes) {
    const poses = list(planes.poses), ids = list(planes.ids), from = this.times.length;
    for (const u of this.planes.values()) {
      const at = ids.indexOf(u.id), need = from * PLANE;
      if (u.frames.length < need) { const wider = new Float32Array(Math.max(need, u.frames.length * 2)); wider.set(u.frames); u.frames = wider; }
      const f = u.frames, first = this.rounds.length ? this.rounds[this.rounds.length - 1].count : 0;
      for (let n = first; n < from; n++) {
        const row = list(poses[n - first]), known = at >= 0 && row.length >= (at + 1) * PLANE;
        for (let k = 0; k < PLANE; k++) f[n * PLANE + k] = known ? row[at * PLANE + k] : n ? f[(n - 1) * PLANE + k] : u.start[k];
      }
      u.count = from;
    }
  }

  /** Whether a plane is over the field, or lies on it, at t. */
  aloft(id, t) {
    const u = this.planes.get(id);
    return !!u && u.count > 0 && u.frames[Math.min(this.frameAt(t), u.count - 1) * PLANE + 7] > 0;
  }

  /** The bombs or rockets a plane has at t. */
  storesLeft(id, t) {
    const u = this.planes.get(id), i = u ? lastAt(u.loads, t) : -1;
    return i < 0 ? (u ? u.full : 0) : u.loads[i].n;
  }

  /** The rounds its cannon has left at t. */
  roundsLeft(id, t) {
    const u = this.planes.get(id), v = u ? u.visits.filter((e) => e.what === 'comes' && e.t <= t) : [], from = v.length ? v[v.length - 1].t : -1;
    return u ? Math.max(0, (Number(u.spec.kind.rounds) || 0) - (lastAt(u.shots, t) - lastAt(u.shots, from - 1e-6))) : 0;
  }

  /** How shot about a plane is by t, 0 to 1. */
  holesAt(id, t) { const u = this.planes.get(id); return u ? 1 - Math.exp(-(lastAt(u.hits, t) + 1) / 2.5) : 0; }

  /** What a plane is doing at t: 'away', 'gone' (it stays at home), 'here', 'leaving', 'falling' or 'down'. */
  flying(id, t) {
    const u = this.planes.get(id);
    if (u.crashed !== null && t >= u.crashed) return 'down';
    if (this.condition(id, t).status !== 'fighting') return 'falling';
    const v = u.visits[lastAt(u.visits, t)], leaves = v && v.what === 'goes';
    if (this.aloft(id, t)) return leaves ? 'leaving' : 'here';
    return leaves && v.why === 'damaged' ? 'gone' : 'away';
  }

  _airEvent(e) {
    const u = this.planes.get(e.unit), t = e.t;
    if (e.what === 'tracer') { if (u && this.who(e.at)) u.rear.push(e); return; }
    const shell = e.shell === undefined ? null : this.shells.get(e.shell);
    if (!u) return;
    if (e.what === 'comes') { u.visits.push(e); u.loads.push({ t, n: Number.isFinite(e.stores) ? e.stores : u.full }); }
    else if (e.what === 'goes') u.visits.push(e);
    else if (e.what === 'hit') { if (shell && isPoint(e.pos)) this._stop(shell, e); u.hits.push(e); }
    else if (e.what === 'part') { if (u.hurtAt === null) u.hurtAt = t; this._change(u, t, (s) => { s.parts[e.part] = e.state; }); }
    else if (e.what === 'fire') { if (u.hurtAt === null) u.hurtAt = t; this._change(u, t, (s) => { s.fire = e.state === 'started' ? t : null; }); }
    else if (e.what === 'down') { if (u.hurtAt === null) u.hurtAt = t; } else if (e.what === 'crash') { if (u.hurtAt === null) u.hurtAt = t; u.crashed = t; this._blast(list(e.pos), t, 15, WEAR.blast, null); }
    else if (e.what === 'drop' && isPoint(e.pos) && isPoint(e.vel)) {
      const arm = table(table(table(this.parts.air).arms)[e.arm]), kind = e.arm === 'bomb' ? 'bomb' : 'rocket';
      const falls = { id: e.shell, by: e.unit, ammo: 'he', kind, air: true, arm: String(e.arm), man: 0, calibre: arm.calibre || 100, drag: arm.drag || 0, t, pos: e.pos, vel: e.vel, end: null, last: null };
      this.shells.set(e.shell, falls); u.drops.push(e);
      if (kind === 'bomb') this.bombs.push(falls);
      if (Number.isFinite(e.left)) u.loads.push({ t, n: e.left });
    }
  }

  /** The round's state has the last word on planes too. */
  _settlePlanes(state) {
    for (const p of list(state.planes)) {
      const u = p && this.planes.get(p.id);
      if (!u) continue;
      const last = u.states[u.states.length - 1], parts = table(p.parts);
      if (Object.entries(parts).every(([k, v]) => last.parts[k] === v) && (typeof p.status !== 'string' || p.status === last.status)) continue;
      if (u.hurtAt === null) u.hurtAt = this.end;
      this._change(u, this.end, (s) => { Object.assign(s.parts, parts); if (typeof p.status === 'string' && s.status !== p.status) { s.status = p.status; s.since = this.end; s.reason = ''; s.by = null; } });
    }
  }

  /** What a man (from 0) has in his hands at t: an assistant who `takes` over his gunner's weapon exchanges with him. */
  gunAt(q, i, t) {
    const h = q.gunHist[i], k = h ? lastAt(h, t) : -1;
    return k < 0 ? q.guns[i] || 'rifle' : h[k].gun;
  }

  /** The team of a man at t: {n (1, 2...), gunner, assistant (places from 0)} or null. Once the assistant has the weapon
   * he is the gunner, and the man it was taken from is the assistant. */
  team(q, i, t) {
    for (let k = 0; k < q.teams.length; k++) {
      const [a, b] = q.teams[k];
      if (i !== a && i !== b) continue;
      const swapped = this.gunAt(q, b, t) !== q.guns[b];
      return { n: k + 1, gunner: swapped ? b : a, assistant: swapped ? a : b, took: swapped };
    }
    return null;
  }

  /** The rockets a squad still has at t, or null for a squad that never had a launcher. The round's state says how many
   * there were at its end; the shots since are taken off. */
  rocketsLeft(id, t) {
    const q = this.squads.get(id);
    if (!q || !q.guns.includes('rocket')) return null;
    const i = lastAt(q.loads, t);
    let n = null, from = -1, k = i;
    while (k >= 0 && q.loads[k].rockets === null) k -= 1;
    if (k >= 0) { n = q.loads[k].rockets; from = q.loads[k].t; }
    if (n === null) n = Number(table(table(this.parts.small_arms).rocket).carries);
    if (!Number.isFinite(n)) return null;
    for (const e of q.shots) if (e.ammo === 'rocket' && e.t > from && e.t <= t) n -= 1;
    return Math.max(0, n);
  }

  /** A squad's nerves as the last round's state had them by t: {t, stress} or null. */
  nerves(id, t) {
    const q = this.squads.get(id), i = q ? lastAt(q.loads, t) : -1;
    return i >= 0 && q.loads[i].stress !== null ? q.loads[i] : null;
  }

  /** A machine, a squad or a plane: ids are one series. */
  who(id) { return this.units.get(id) || this.squads.get(id) || this.planes.get(id) || null; }

  get end() { return this.times.length ? this.times[this.times.length - 1] : 0; }

  // ---- loading ------------------------------------------------------------

  addRound(round) {
    const frames = table(round.frames), poses = list(frames.poses), ids = list(frames.ids);
    const t0 = Number(frames.t0) || 0, dt = Number(frames.dt) || 0.1;
    const before = this.times.length, start = before ? this.end : 0;
    for (let i = 0; i < poses.length; i++) this.times.push(t0 + i * dt);
    for (const u of this.units.values()) this._frames(u, ids.indexOf(u.id), poses, before);
    if (this.squads.size) this._men(table(round.men));
    if (this.planes.size) this._planeFrames(table(round.planes));
    this._boatFrames(table(round.boats));
    this.rounds.push({ n: round.round, t: start, end: this.end, orders: table(round.orders), tasks: table(table(round.state).tasks), count: this.times.length });
    for (const [side, given] of Object.entries(table(round.orders))) {
      for (const [id, order] of Object.entries(table(table(given).accepted))) {
        const u = this.who(id);
        if (u && u.side === side) u.orders.push({ t: start, round: round.round, order });
      }
    }
    for (const e of list(round.events)) if (e && Number.isFinite(e.t)) this._event(e);
    this._settle(table(round.state));
    this._settleSquads(table(round.state));
    this._settleWorks(table(round.state));
    this._settlePlanes(table(round.state));
    this._settleBoats(table(round.state));
    this._known(table(round.state).known);
  }

  // ---- boats (contracts 15.10) -----------------------------------------------------

  _boatFrames(boats) {
    const poses = list(boats.poses), ids = list(boats.ids), upTo = this.times.length;
    for (const u of this.units.values()) {
      if (!u.boat) continue;
      const at = ids.indexOf(u.id), need = upTo * BOAT, from = u.afloat;
      if (u.sea.length < need) {
        const wider = new Float32Array(Math.max(need, u.sea.length * 2)), spun = new Float32Array(wider.length / BOAT);
        wider.set(u.sea); spun.set(u.spun); u.sea = wider; u.spun = spun;
      }
      for (let n = from; n < upTo; n++) {
        const row = list(poses[n - from]), known = at >= 0 && row.length >= (at + 1) * BOAT;
        for (let k = 0; k < BOAT; k++) u.sea[n * BOAT + k] = known ? row[at * BOAT + k] : n ? u.sea[(n - 1) * BOAT + k] : 0;
        const drive = u.sea[n * BOAT + 3];
        u.spun[n] = n ? u.spun[n - 1] + Math.sign(drive) * Math.sqrt(Math.abs(drive)) * SCREWS * (this.times[n] - this.times[n - 1]) : 0;
      }
      u.afloat = upTo;
    }
  }

  /** What a boat has besides, for its pose: the second gun (`aft`, `aftGun`, from its rest astern), rudder, screws, and how full it is. */
  _boatPose(u, i, j, s, out) {
    if (!u.afloat) { out.aft = out.aftGun = out.rudder = out.screws = out.water = out.ramp = 0; return; }
    const f = u.sea, last = u.afloat - 1, I = Math.min(i, last), J = Math.min(j, last), mid = (k) => f[I * BOAT + k] + (f[J * BOAT + k] - f[I * BOAT + k]) * s;
    let turn = f[J * BOAT] - f[I * BOAT];
    if (turn > Math.PI) turn -= 2 * Math.PI; else if (turn < -Math.PI) turn += 2 * Math.PI;
    out.ramp = u.boat.hold ? mid(0) : 0;                  // a landing craft has no second gun, and its ramp in that place
    out.aft = u.boat.hold ? 0 : f[I * BOAT] + turn * s; out.aftGun = mid(1); out.rudder = mid(2); out.water = mid(4);
    out.screws = u.spun[I] + (u.spun[J] - u.spun[I]) * s;
  }

  _seaEvent(e) {
    const u = this.units.get(e.unit), t = e.t;
    if (!u || !u.boat) return;
    const open = u.holes.length ? u.holes[u.holes.length - 1].n : 0;
    if (e.what === 'hole') u.holes.push({ t, n: open + 1 });
    else if (e.what === 'ashore') u.lands.push({ t, unit: e.cargo });
    else if (e.what === 'closed') u.holes.push({ t, n: Math.max(0, open - 1) });
    else if (e.what === 'sinks') {
      u.sunk = t;
      const burning = u.fires[u.fires.length - 1];        // the water puts it out, without a word
      if (burning && burning.end === null) burning.end = t;
      this._change(u, t, (s) => { s.fire = null; });
    }
    else if (e.what === 'torpedo' && isPoint(e.pos) && isPoint(e.vel)) {
      this.torpedoes.push({ id: e.shell, by: e.unit, t, pos: e.pos, vel: e.vel, end: null, struck: null });
      if (Number.isFinite(e.left)) u.stores.push({ t, n: e.left });
    } else if (e.what === 'struck' || e.what === 'spent') {
      const run = this.torpedoes.find((p) => p.id === e.shell);
      if (run) { run.end = t; run.struck = e.what === 'struck' ? e.unit : null; }
      if (e.what === 'struck' && isPoint(e.pos)) this._blast(e.pos, t, 16, WEAR.blast, null);
    }
  }

  /** The file leaves the parts of a second gun whole on a boat that blew up; they are gone with the rest. */
  _settleBoats(state) {
    for (const b of list(state.boats)) {
      const u = b && this.units.get(b.id);
      if (!u || !u.boat) continue;
      const aft = table(b.aft), last = u.states[u.states.length - 1], named = (x) => Object.fromEntries(Object.entries(table(x)).map(([k, v]) => [AFT + k, v]));
      const parts = u.blasts.length ? {} : named(aft.parts), crew = named(aft.crew), n = list(b.holes).length;
      if (Object.entries(parts).some(([k, v]) => last.parts[k] !== v) || Object.entries(crew).some(([k, v]) => last.crew[k] !== v)) {
        this._change(u, this.end, (s) => { Object.assign(s.parts, parts); Object.assign(s.crew, crew); });
      }
      if (n !== this.holesOpen(b.id, this.end)) u.holes.push({ t: this.end, n });
    }
  }

  /** Whether a machine or a squad is still carried by a boat at t. */
  carried(who, t) { return !!who.aboard && this.aboard(who.aboard, t) === who.id; }

  /** Who is aboard a landing craft at t, or null. */
  aboard(id, t) {
    const u = this.units.get(id);
    if (!u.boat || !u.boat.hold || u.lands.some((e) => e.t <= t)) return null;
    for (const who of [...this.squads.values(), ...this.units.values()]) if (who.aboard === id) return who.id;
    return null;
  }

  /** How many holes of a boat are open at t. */
  holesOpen(id, t) { const { holes } = this.units.get(id), i = lastAt(holes, t); return i < 0 ? 0 : holes[i].n; }

  /** How many holes it has had by t. */
  holesMade(id, t) {
    let made = 0, was = 0;
    for (const h of this.units.get(id).holes) { if (h.t > t) break; made += Math.max(0, h.n - was); was = h.n; }
    return made;
  }

  /** The torpedoes a boat has left at t. */
  torpedoesLeft(id, t) { const u = this.units.get(id), i = lastAt(u.stores, t); return i < 0 ? Number(u.boat.torpedoes) || 0 : u.stores[i].n; }

  /** Where a torpedo is at t, [x, y, heading], or null before its launch and after its end. */
  torpedoAt(run, t) {
    const age = t - run.t;
    return age < 0 || (run.end !== null && t > run.end) ? null : [run.pos[0] + run.vel[0] * age, run.pos[1] + run.vel[1] * age, Math.atan2(run.vel[1], run.vel[0])];
  }

  /** The last shot by t of a boat's first gun, or of its second, or undefined. */
  lastShot(id, aft, t) {
    const { shots } = this.units.get(id);
    for (let i = lastAt(shots, t); i >= 0; i--) if (!!shots[i].aft === aft) return shots[i];
    return undefined;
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
      const runs = new Float32Array(wider.length / FIELDS);
      runs.set(u.run); u.run = runs;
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
      u.run[n] = u.run[n - 1] + Math.abs(along);          // the way driven, for the dirt on it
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
    const u = this.units.get(e.unit), t = e.t, any = u || this.squads.get(e.unit) || this.planes.get(e.unit);
    if (e.type === 'air') { this._airEvent(e); return; }
    if (e.type === 'sea') { this._seaEvent(e); return; }
    if (e.type === 'shot' && isPoint(e.pos) && isPoint(e.vel)) {
      const squad = u ? null : this.squads.get(e.unit), plane = u || squad ? null : this.planes.get(e.unit);
      // A squad's shell has no machine's gun: a rocket, or what the man who fired carries (`small_arms`).
      const bomb = !u && !plane && CREWED.includes(e.ammo);             // a mortar's: no drag, and long in the air
      const kind = u || plane ? null : e.ammo === 'rocket' || bomb ? e.ammo : squad ? this.gunAt(squad, Number(e.man) - 1, t) : null;
      const gun = u ? table(e.aft ? table(u.spec.aft).gun : u.spec.gun) : plane ? table(table(table(this.parts.air).arms)[e.arm]) : table(table(this.parts.small_arms)[kind]);
      this.shells.set(e.shell, { id: e.shell, by: e.unit, ammo: e.ammo, kind, man: Number(e.man) || 0, calibre: gun.calibre || (kind ? 20 : 50), drag: gun.drag || 0.0002, t, pos: e.pos, vel: e.vel, end: null, last: null });
      if (bomb) Object.assign(this.shells.get(e.shell), { bomb: true, drag: 0, flight: Number(e.flight) || 15 });
      if (e.aft) this.shells.get(e.shell).aft = true;
      if (plane) Object.assign(this.shells.get(e.shell), { air: true, arm: String(e.arm) });
      if (any) any.shots.push(e);
      if (u) this._knock(u, t, WEAR.shot);
    } else if (e.type === 'hit' && isPoint(e.pos)) {
      const shell = this.shells.get(e.shell);
      if (shell) this._stop(shell, e);
      if (e.result === 'ricochet' && isPoint(e.vel)) {
        this.shells.set(e.next, { ...(shell || { ammo: 'ap', calibre: 50, drag: 0.0002 }), id: e.next, by: e.by, t, pos: e.pos, vel: e.vel, end: null, last: null, bounced: true });
      }
      if (u) { u.hits.push(e); this._knock(u, t, WEAR[e.result] ?? WEAR.stopped); }
    } else if (e.type === 'impact' && isPoint(e.pos)) {
      const shell = this.shells.get(e.shell);
      if (shell) this._stop(shell, e);
      if (shell && (shell.ammo === 'he' || shell.bomb)) this._blast(e.pos, t, 10, WEAR.blast * Math.min(1.5, shell.calibre / 75), null);
    } else if (e.type === 'part' && u) {
      this._change(u, t, (s) => { (isSeat(String(e.part)) ? s.crew : s.parts)[e.part] = e.state; });
    } else if (e.type === 'fire' && u) {
      const burning = u.fires[u.fires.length - 1];
      if (e.state === 'started') { if (!burning || burning.end !== null) u.fires.push({ t, end: null }); } else if (burning && burning.end === null) burning.end = t;
      this._change(u, t, (s) => { s.fire = e.state === 'started' ? t : null; });
    } else if (e.type === 'explode' && u) {
      u.blasts.push(e);
      this._blast(this.pose(u.id, t).pos, t, 15, WEAR.blast, u.id);
      this._change(u, t, (s) => {
        s.turretOff = s.turretOff || e.turret !== null;          // a casemate has no turret to lose
        for (const seat of Object.keys(s.crew)) s.crew[seat] = 'lost';
        for (const part of Object.keys(s.parts)) if (!/^(track|wheel)/.test(part)) s.parts[part] = 'out';
      });
    } else if (e.type === 'status' && any) {
      const by = this.who(e.by);
      if (any.states[any.states.length - 1].status === 'fighting' && e.status !== 'fighting') this._wreck(any, t);
      if (by && by.side !== any.side && any.states[any.states.length - 1].status === 'fighting') by.kills.push({ t, unit: any.id });
      this._change(any, t, (s) => { s.status = e.status; s.reason = e.reason || ''; s.by = e.by || null; s.since = t; });
    } else if (e.type === 'spotted' || e.type === 'lost_sight') this._note(e.side, e.unit, t, e.type === 'spotted' ? 'seen' : 'lost', e.pos);
    else if ((e.type === 'falls_back' || e.type === 'backs_off') && any) any.falls.push({ ...e, order: any.orders.length - 1 });          // the order it breaks off
    else if (e.type === 'arrived' && any) any.arrivals.push(e);
    else if (e.type === 'burst' && any && isSpot(e.pos) && isSpot(e.to)) {
      any.bursts.push(e);
      const target = this.units.get(e.at);
      if (target) this._knock(target, t, WEAR[e.with] ?? WEAR.rifles);
    }
    else if (e.type === 'man' && any && any.squad) {
      const m = any.hist[Number(e.man) - 1];
      if (m && ['hurt', 'down', 'ok'].includes(e.state)) m.push({ t, state: e.state });
    } else if (e.type === 'takes' && any && any.squad) {
      const i = Number(e.man) - 1, from = Number(e.from) - 1;
      if (any.gunHist[i] && any.gunHist[from] && i !== from && (GUNS.includes(e.gun) || CREWED.includes(e.gun))) {
        const had = this.gunAt(any, i, t);
        any.gunHist[i].push({ t, gun: e.gun }); any.gunHist[from].push({ t, gun: had });
      }
    } else if (e.type === 'pinned' && any && any.squad) this._change(any, t, (s) => { s.pinned = e.state === 'on'; });
    else if (e.type === 'team' && any && any.weapon) any.crewLog.push({ t, state: e.state });
    else if (e.type === 'duck' && u) u.ducks.push({ t, on: e.state === 'on', by: e.by || null });
    else if (e.type === 'hill') this.hill.push({ t, side: e.side || null, clock: Number.isFinite(e.clock) ? e.clock : 0, stopped: this.squads.has(e.stopped) ? e.stopped : null });
    else if (e.type === 'work' && ['cracked', 'broken'].includes(e.state)) this._work(e.work, Number(e.part), t, e.state, e.by || null);
    else if (e.type === 'end') this.outcome = { ...table(e.outcome), t };
  }

  // ---- field works (contracts 13) ------------------------------------------------

  _work(id, part, t, state, by) {
    const key = `${id} ${part}`, log = this.workLog.get(key) || [];
    log.push({ t, state, by }); this.workLog.set(key, log);
  }

  /** What has become of a part of a field work by t: {t, state: 'whole'|'cracked'|'broken', by}. */
  workAt(id, part, t) {
    const log = this.workLog.get(`${id} ${part}`), i = log ? lastAt(log, t) : -1;
    return i < 0 ? WHOLE : log[i];
  }

  /** The round's state has the last word: a part with no strength left is broken. */
  _settleWorks(state) {
    for (const [id, parts] of Object.entries(table(state.works))) {
      list(parts).forEach((left, i) => { if (left === 0 && this.workAt(id, i, this.end).state !== 'broken') this._work(id, i, this.end, 'broken', null); });
    }
  }

  // ---- fog: what a side knows of an enemy, and when (contracts 9.3) -------------

  _note(side, id, t, state, pos) {
    const u = this.who(id), seen = this.sights[side];
    if (!u || !seen || u.side === side) return;
    let list = seen.get(id);
    if (!list) seen.set(id, list = []);
    // The engine tells that a side lost sight of one only if that side never saw it out of the fight: then it was no
    // wreck to them, though it was put out after they last looked.
    if (state === 'lost' && list.length > 1 && list[list.length - 1].state === 'wreck' && !list[list.length - 1].told) list.pop();
    const last = list[list.length - 1];
    if (last && (last.state === 'wreck' || last.t > t)) return;
    list.push({ t, since: t, state, pos: isSpot(pos) ? pos.slice(0, 3) : last ? last.pos : null });
  }

  /** A machine put out of the fight while the other side sees it is a wreck at once, unless `_note` hears otherwise. */
  _wreck(u, t) {
    const side = u.side === 'a' ? 'b' : 'a';
    if (this.sight(side, u.id, t).state === 'seen') this._note(side, u.id, t, 'wreck', null);
  }

  /** A round's `known`: an enemy found out of the fight is a wreck from the round's end. */
  _known(known) {
    for (const side of SIDES) {
      for (const [id, entry] of Object.entries(table(table(known)[side]))) {
        if (entry && entry.status && entry.status !== 'fighting') {
          this._note(side, id, this.end, 'wreck', null);
          const seen = this.sights[side].get(id), last = seen && seen[seen.length - 1];
          if (last && last.state === 'wreck') last.told = true;      // now the file itself says that they know
        }
      }
    }
  }

  /** What `side` knows of a machine at t: {state: 'own'|'seen'|'lost'|'unknown'|'wreck', pos, since}.
   * `pos` is where a lost machine was last seen; the others are drawn where they are. */
  sight(side, id, t) {
    const u = this.who(id);
    if (!u) return UNKNOWN;
    if (u.side === side) return OWN;
    if (u.plane) {            // nobody misses a plane over the field: it is seen while it is there
      const c = this.condition(id, t);
      return c.status !== 'fighting' ? { t: c.since, since: c.since, state: 'wreck', pos: null } : this.aloft(id, t) ? { t, since: t, state: 'seen', pos: null } : this._been(u, t);
    }
    const list = this.sights[side] && this.sights[side].get(id);
    const i = list ? lastAt(list, t) : -1;
    return i < 0 ? UNKNOWN : list[i];
  }

  /** A plane that is away, for the other side: 'lost', without a place, once it has been here. */
  _been(u, t) {
    const v = u.visits[lastAt(u.visits, t)];
    return v ? { t: v.t, since: v.t, state: 'lost', pos: null } : UNKNOWN;
  }

  /** Whether a view ('a', 'b', or anything else for both sides) draws a machine at t. */
  drawn(view, id, t) {
    if (this.planes.has(id)) return this.aloft(id, t);
    if (view !== 'a' && view !== 'b') return true;
    const s = this.sight(view, id, t).state;
    return s === 'own' || s === 'seen' || s === 'wreck';
  }

  /** Drawn at t, or just after: for what happened at t. */
  shown(view, id, t) { return this.drawn(view, id, t) || this.drawn(view, id, t + GRACE); }

  /** Where an order's line ends: [x, y], or null. A lost enemy's is where it was last seen. */
  goal(view, order, t) {
    const id = order && order.target;
    if (!id || !this.who(id)) return order && isSpot(order.to) ? order.to : null;
    return this.drawn(view, id, t) ? this.pose(id, t).pos : this.sight(view, id, t).pos;
  }

  /** Who fired a hit, as far as a view knows, or null. */
  shooter(view, e) { return this.who(e.by) && this.shown(view, e.by, e.t) ? e.by : null; }

  /** What one has put out by t, as far as a view knows: [{t, unit}]. */
  putOut(view, id, t) {
    const u = this.who(id), all = u.kills.slice(0, lastAt(u.kills, t) + 1);
    return view !== 'a' && view !== 'b' ? all : all.filter((k) => ['own', 'wreck'].includes(this.sight(view, k.unit, t).state));
  }

  /** How many machines one has put out by t, as far as a view knows. */
  kills(view, id, t) { return this.putOut(view, id, t).length; }

  /** Whether the battle is over at t. */
  over(t) { return !!this.outcome && t >= this.outcome.t - 0.05; }

  /** Whether the other side's words and workings may be shown: all views, or the end. */
  open(view, side, t) { return (view !== 'a' && view !== 'b') || view === side || this.over(t); }

  /** The `falls_back` or `backs_off` in force for a machine, or null: it lasts until the next order or its next `arrived`. */
  falling(id, t) {
    const u = this.who(id), i = u ? lastAt(u.falls, t) : -1;
    if (i < 0) return null;
    const fall = u.falls[i], j = lastAt(u.arrivals, t);
    if (j >= 0 && u.arrivals[j].t > fall.t) return null;
    return lastAt(u.orders, t > 0 ? t - 1e-6 : 0) === fall.order ? fall : null;          // as in order()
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

  /** The same for squads: what the round's state says of its status, its nerves and each man. */
  _settleSquads(state) {
    const given = state.squads, all = Array.isArray(given) ? given : Object.entries(table(given)).map(([id, q]) => ({ id, ...table(q) }));
    for (const m of all) {
      const q = m && this.squads.get(m.id);
      if (!q) continue;
      const last = q.states[q.states.length - 1], pinned = typeof m.pinned === 'boolean' ? m.pinned : last.pinned;
      if ((typeof m.status === 'string' && m.status !== last.status) || pinned !== last.pinned) {
        this._change(q, this.end, (s) => {
          if (typeof m.status === 'string' && s.status !== m.status) { s.status = m.status; s.since = this.end; s.reason = ''; s.by = null; }
          s.pinned = pinned;
        });
      }
      q.loads.push({ t: this.end, rockets: Number.isFinite(m.rockets) ? m.rockets : null, stress: Number.isFinite(m.stress) ? m.stress : null });
      list(m.men).forEach((man, i) => {
        if (q.gunHist[i] && man && (GUNS.includes(man.gun) || CREWED.includes(man.gun)) && man.gun !== this.gunAt(q, i, this.end)) q.gunHist[i].push({ t: this.end, gun: man.gun });
        const was = this.manState(q, i, this.end), now = man && man.state;
        if (q.hist[i] && ['ok', 'hurt', 'down'].includes(now) && now !== was) q.hist[i].push({ t: this.end, state: now });
      });
    }
  }

  // ---- men -----------------------------------------------------------------------

  /** A round's `men`: one frame every 0.2 s, three numbers a man (x, y, pose), in the order of `ids` ("a5.1" is man 1 of a5). */
  _men(men) {
    const rows = list(men.poses), ids = list(men.ids);
    if (!rows.length) return;
    const t0 = Number(men.t0) || 0, dt = Number(men.dt) || 0.2, before = this.mtimes.length, cols = new Map();
    ids.forEach((name, k) => {
      const m = /^(.+)\.(\d+)$/.exec(String(name)), q = m && this.squads.get(m[1]), i = m ? Number(m[2]) - 1 : -1;
      if (!q || i < 0 || i > 63) return;
      if (!cols.has(q)) cols.set(q, []);
      cols.get(q).push([i, k]);
    });
    for (let i = 0; i < rows.length; i++) this.mtimes.push(t0 + i * dt);
    for (const q of this.squads.values()) this._manFrames(q, cols.get(q) || [], rows, before);
    for (const q of this.squads.values()) if (q.weapon) this._crewFrames(q, table(men.teams), rows.length, before);
  }

  _crewFrames(q, teams, count, before) {
    const at = list(teams.ids).indexOf(q.id), poses = list(teams.poses), need = (before + count) * TEAM;
    if (!q.crew || q.crew.length < need) {
      const wider = new Float32Array(Math.max(need, (q.crew ? q.crew.length : 0) * 2));
      if (q.crew) wider.set(q.crew);
      q.crew = wider;
    }
    const [x, y, h] = q.start, start = [x, y, 0, h, 0];
    for (let f = 0; f < count; f++) {
      const o = (before + f) * TEAM, row = list(poses[f]);
      for (let k = 0; k < TEAM; k++) {
        const v = at >= 0 ? row[at * TEAM + k] : undefined;
        q.crew[o + k] = Number.isFinite(v) ? v : before + f > 0 ? q.crew[o - TEAM + k] : start[k];
      }
    }
  }

  /** A team's weapon at t: {x, y, up, heading, laid, speed (m/s), rising}; `rising` whether `up` last grew. */
  crewAt(id, t, out = {}) {
    const q = this.squads.get(id), last = q && q.crew ? q.count - 1 : -1;
    if (last < 0) {
      const [x, y, heading] = q ? q.start : [0, 0, 0];
      return Object.assign(out, { x, y, heading, up: 0, laid: 0, speed: 0, rising: true });
    }
    const mt = this.mtimes, i = Math.min(last, this._mframe(t)), j = Math.min(last, i + 1), span = mt[j] - mt[i], ok = span > 0 && span <= MEN_GAP;
    const s = ok ? Math.min(1, Math.max(0, (t - mt[i]) / span)) : 0, c = q.crew, I = i * TEAM, J = (ok ? j : i) * TEAM;
    const mid = (k) => c[I + k] + (c[J + k] - c[I + k]) * s;
    const round_ = (k) => c[I + k] + Math.atan2(Math.sin(c[J + k] - c[I + k]), Math.cos(c[J + k] - c[I + k])) * s;
    out.x = mid(0); out.y = mid(1); out.up = mid(2); out.heading = round_(3); out.laid = mid(4);
    out.speed = ok ? Math.hypot(c[J] - c[I], c[J + 1] - c[I + 1]) / span : 0;
    out.rising = true;
    for (let k = ok ? j : i; k > 0; k--) {          // the last change of `up` by then
      const d = c[k * TEAM + 2] - c[(k - 1) * TEAM + 2];
      if (d) { out.rising = d > 0; break; }
    }
    return out;
  }

  /** The bombs a mortar has left at t: what it sets out with, less those it has sent. */
  bombsLeft(id, t) {
    const q = this.squads.get(id), carries = Number(table(table(this.parts.small_arms)[q && q.weapon]).carries);
    return Number.isFinite(carries) ? Math.max(0, carries - (lastAt(q.shots, t) + 1)) : null;
  }

  /** What a team's card says at t: {phase: 'carried' | 'putting up' | 'ready' | 'packing', left (bombs, of a mortar, else null), hot}. */
  crewState(id, t) {
    const c = this.crewAt(id, t, (this._crew ||= {})), left = this.bombsLeft(id, t), q = this.squads.get(id);
    const phase = c.up >= 1 ? 'ready' : c.up <= 0 ? 'carried' : c.rising ? 'putting up' : 'packing';
    return { phase, left, hot: q.weapon.endsWith('_mg') && this.isHot(id, t) };
  }

  /** Whether a machine gun on a tripod is too hot to fire at t. */
  isHot(id, t) {
    const log = this.squads.get(id).crewLog;
    for (let i = lastAt(log, t); i >= 0; i--) if (log[i].state === 'hot' || log[i].state === 'cool') return log[i].state === 'hot';
    return false;
  }

  _manFrames(q, cols, rows, before) {
    if (!q.n) q.n = cols.reduce((n, [i]) => Math.max(n, i + 1), 0);
    const n = q.n;
    if (!n) return;
    const need = (before + rows.length) * n;
    if (q.mx.length < need) {
      const size = Math.max(need, q.mx.length * 2), mx = new Float32Array(size), my = new Float32Array(size), mp = new Uint8Array(size), mg = new Float32Array(size);
      mx.set(q.mx); my.set(q.my); mp.set(q.mp); q.mx = mx; q.my = my; q.mp = mp; mg.set(q.mg); q.mg = mg;
    }
    while (q.hist.length < n) { q.hist.push([]); q.gunHist.push([]); }
    for (let f = 0; f < rows.length; f++) {
      const o = (before + f) * n, row = list(rows[f]);
      for (let m = 0; m < n; m++) {      // a man the file does not give stays as he was, or where his squad put him
        const k = o - n + m;
        if (before + f > 0) { q.mx[o + m] = q.mx[k]; q.my[o + m] = q.my[k]; q.mp[o + m] = q.mp[k]; } else { [q.mx[o + m], q.my[o + m]] = this._place(q, m); q.mp[o + m] = 0; }
      }
      for (const [m, k] of cols) {
        if (m >= n) continue;
        const x = row[k * 3], y = row[k * 3 + 1], p = Math.round(row[k * 3 + 2]);
        if (Number.isFinite(x) && Number.isFinite(y)) { q.mx[o + m] = x; q.my[o + m] = y; }
        if (p >= 0 && p < POSES.length) q.mp[o + m] = p;
      }
      // Counted along the way he goes, so that his feet keep to the ground: a stride is longer the faster he is.
      const span = before + f > 0 ? this.mtimes[before + f] - this.mtimes[before + f - 1] : 0;
      for (let m = 0; m < n; m++) {
        const k = o - n + m, d = span > 0 && span <= MEN_GAP ? Math.hypot(q.mx[o + m] - q.mx[k], q.my[o + m] - q.my[k]) : 0;
        q.mg[o + m] = (before + f > 0 ? q.mg[k] : 0) + (d ? d / strideAt(d / span) : 0);
      }
    }
    q.count = before + rows.length;
  }

  /** Where a man stands before any frame says: the squad in two rows, as foot.place puts them. */
  _place(q, m) {
    const [x, y, h] = q.start, c = Math.floor(m / 2) - (Math.ceil(q.n / 2) - 1) / 2, back = (m % 2) * 3;
    return [x - Math.cos(h) * back + Math.sin(h) * c * 3.5, y - Math.sin(h) * back - Math.cos(h) * c * 3.5];
  }

  /** The state a man is in at t by the events: 'ok', 'hurt' or 'down'. */
  manState(q, i, t) {
    const h = q.hist[i], k = h ? lastAt(h, t) : -1;
    return k < 0 ? 'ok' : h[k].state;
  }

  /** How many of a squad's men are up (not down), hurt, and down at t. */
  muster(id, t) {
    const q = this.squads.get(id), out = { n: 0, up: 0, hurt: 0, down: 0 };
    if (!q) return out;
    out.n = q.n;
    for (let i = 0; i < q.n; i++) {
      const s = this.manState(q, i, t);
      if (s === 'down') out.down += 1; else { out.up += 1; if (s === 'hurt') out.hurt += 1; }
    }
    return out;
  }

  /** Where a squad's men look when they stand or lie still: at what the squad last fired at, else at its order's `face`,
   * else the way its side faced at the start. A place {x, y} or an angle. */
  _rest(q, t) {
    const b = q.bursts[lastAt(q.bursts, t)];
    if (b) return { x: b.to[0], y: b.to[1] };
    const o = this.order(q.id, t), face = o && o.order && o.order.face;
    if (isSpot(face)) return { x: face[0], y: face[1] };
    return { angle: q.start[2] };
  }

  /** Every man of a squad at t, in `out`: arrays x, y, pose, prev, blend (how far from `prev` to `pose`), face (radians),
   * speed (m/s), state (0 ok, 1 hurt, 2 down), and `n`. Heights are the ground's: that is for the drawing to add.
   * A man looks the way he moves; standing or lying still, towards `_rest`. */
  menAt(id, t, out = {}) {
    const q = this.squads.get(id), n = q ? q.n : 0;
    out.n = n;
    if (!out.x || out.x.length < n) {
      const size = Math.max(n, 8);
      Object.assign(out, { x: new Float32Array(size), y: new Float32Array(size), face: new Float32Array(size), speed: new Float32Array(size), gait: new Float32Array(size), blend: new Float32Array(size),
        pose: new Uint8Array(size), prev: new Uint8Array(size), state: new Uint8Array(size), fell: new Float32Array(size) });
    }
    if (!n) return out;
    const mt = this.mtimes, last = q.count - 1, rest = this._rest(q, t);
    const i = last < 0 ? -1 : Math.min(last, Math.max(0, this._mframe(t))), j = i < 0 ? -1 : Math.min(last, i + 1);
    const span = i >= 0 && j > i ? mt[j] - mt[i] : 0, ok = span > 0 && span <= MEN_GAP, s = ok ? Math.min(1, Math.max(0, (t - mt[i]) / span)) : 0;
    for (let m = 0; m < n; m++) {
      out.gait[m] = 0;
      let x, y, vx = 0, vy = 0, pose = 0, prev = 0, blend = 1, tFace = t;
      if (i < 0) { [x, y] = this._place(q, m); } else {
        const a = i * n + m, b = (ok ? j : i) * n + m;
        x = q.mx[a] + (q.mx[b] - q.mx[a]) * s; y = q.my[a] + (q.my[b] - q.my[a]) * s; out.gait[m] = q.mg[a] + (q.mg[b] - q.mg[a]) * s;
        if (ok) { vx = (q.mx[b] - q.mx[a]) / span; vy = (q.my[b] - q.my[a]) / span; }       // at the last frame, or past a round without men, they stand
        pose = q.mp[a]; prev = pose;
        for (let k = i - 1; k >= Math.max(0, i - 3); k--) {       // what he was a moment ago, and how long since he changed
          const was = q.mp[k * n + m];
          if (was !== pose) { prev = was; blend = Math.min(1, Math.max(0, (t - mt[k + 1]) / (was === 3 || pose === 3 ? LIE_S : BLEND_S))); break; }
        }
      }
      let state = this.manState(q, m, t);
      if (pose === 4) state = 'down';
      const down = state === 'down', speed = down ? 0 : Math.hypot(vx, vy);
      out.fell[m] = -1e6;
      if (down) { const h = q.hist[m], k = h ? lastAt(h, t) : -1; tFace = k >= 0 ? h[k].t : t; if (k >= 0) out.fell[m] = h[k].t; }       // one who fell keeps looking where he fell
      const way = tFace === t ? rest : this._rest(q, tFace);
      let fx, fy;
      if (way.angle !== undefined) { fx = Math.cos(way.angle); fy = Math.sin(way.angle); } else { fx = way.x - x; fy = way.y - y; const d = Math.hypot(fx, fy) || 1; fx /= d; fy /= d; }
      const w = Math.min(1, Math.max(0, (speed - 0.3) / 0.6));
      if (w > 0) { fx = fx * (1 - w) + vx / speed * w; fy = fy * (1 - w) + vy / speed * w; }
      out.x[m] = x; out.y[m] = y; out.pose[m] = pose; out.prev[m] = prev; out.blend[m] = blend; out.speed[m] = speed;
      out.face[m] = Math.atan2(fy, fx) + (noise(m + 1, q.id.length * 31 + q.id.charCodeAt(q.id.length - 1)) - 0.5) * 0.3;
      out.state[m] = state === 'down' ? 2 : state === 'hurt' ? 1 : 0;
    }
    return out;
  }

  /** The frame of men at or before t. */
  _mframe(t) {
    const times = this.mtimes;
    let lo = 0, hi = times.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (times[mid] <= t + 1e-9) lo = mid + 1; else hi = mid; }
    return Math.max(0, lo - 1);
  }

  /** The middle of the men of a squad who are up (all, if none is), at t: [x, y]. */
  middle(id, t) {
    const q = this.squads.get(id), men = (this._buf ||= {});
    if (!q || !q.n) return q ? [q.start[0], q.start[1]] : [0, 0];
    this.menAt(id, t, men);
    let x = 0, y = 0, c = 0;
    for (let pass = 0; pass < 2 && !c; pass++) {
      for (let m = 0; m < q.n; m++) if (men.state[m] !== 2 || pass) { x += men.x[m]; y += men.y[m]; c += 1; }
    }
    return [x / c, y / c];
  }

  /** The crew of a machine is ducking at t, and by whose fire: {by}, or null. */
  ducking(id, t) {
    const u = this.units.get(id), i = u ? lastAt(u.ducks, t) : -1;
    return i >= 0 && u.ducks[i].on ? u.ducks[i] : null;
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
    if (!u && this.planes.has(id)) return this._planePose(this.planes.get(id), t, out);
    if (!u && this.squads.has(id)) {        // a squad is where its men are: the middle, on level 0
      const [x, y] = this.middle(id, t);
      out.pos[0] = x; out.pos[1] = y; out.pos[2] = 0; out.rot[0] = 1; out.rot[1] = out.rot[2] = out.rot[3] = 0;
      out.turret = out.gun = out.left = out.right = out.steer = 0;
      const here = this._buf, speed = here.n ? here.speed.reduce((a, b, k) => (k < here.n ? a + b : a), 0) / here.n : 0;
      out.speed = speed;
      return out;
    }
    if (!u || !u.count) {
      const s = u ? u.start : [0, 0, 0, 1, 0, 0, 0, 0, 0];
      for (let k = 0; k < 3; k++) out.pos[k] = s[k];
      for (let k = 0; k < 4; k++) out.rot[k] = s[3 + k];
      out.turret = out.gun = out.left = out.right = out.speed = out.steer = 0;
      if (u && u.boat) this._boatPose(u, 0, 0, 0, out);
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
    if (u.boat) this._boatPose(u, i, j, s, out);
    return out;
  }

  _planePose(u, t, out) {
    out.turret = out.gun = out.left = out.right = out.speed = out.steer = 0;
    const f = u.frames, last = u.count - 1;
    if (last < 0) { for (let k = 0; k < 3; k++) out.pos[k] = u.start[k]; for (let k = 0; k < 4; k++) out.rot[k] = u.start[3 + k]; return out; }
    const on = (n) => n >= 0 && n <= last && f[n * PLANE + 7] > 0, i = Math.min(this.frameAt(t), last), j = on(i) && on(i + 1) ? i + 1 : i;
    const span = this.times[j] - this.times[i], s = span > 0 ? Math.min(1, Math.max(0, (t - this.times[i]) / span)) : 0;
    // Smooth where the frames on both sides are of the same flight; not across the crash.
    const h = on(i - 1) ? i - 1 : i, k = on(j + 1) ? j + 1 : j, landed = u.crashed !== null && t > u.crashed - 0.3, smooth = h < i && k > j && !landed;
    let dot = 0, size = 0, fast = 0;
    for (let n = 0; n < 3; n++) {
      const a = f[h * PLANE + n], b = f[i * PLANE + n], c = f[j * PLANE + n], d = f[k * PLANE + n];
      out.pos[n] = smooth ? b + 0.5 * s * (c - a + s * (2 * a - 5 * b + 4 * c - d + s * (3 * (b - c) + d - a))) : b + (c - b) * s;
      fast += (c - b) ** 2;
    }
    for (let n = 3; n < 7; n++) dot += f[i * PLANE + n] * f[j * PLANE + n];
    for (let n = 3; n < 7; n++) { const v = f[i * PLANE + n] * (1 - s) + (dot < 0 ? -1 : 1) * f[j * PLANE + n] * s; out.rot[n - 3] = v; size += v * v; }
    size = Math.sqrt(size) || 1;
    for (let n = 0; n < 4; n++) out.rot[n] /= size;
    out.speed = span > 0 ? Math.sqrt(fast) / span : 0;
    return out;
  }

  /** What this battle has done to a machine by t: {dirt, wear, powder}, each from 0, as new, to 1.
   * Dirt comes with the way driven, wear with hits, bullets, near blasts and firing, powder with shots of its gun. */
  use(id, t, out = {}) {
    const u = this.units.get(id), last = u.count - 1;
    let run = 0;
    if (last >= 0) {
      const i = Math.min(this.frameAt(t), last), j = Math.min(i + 1, last), span = this.times[j] - this.times[i];
      run = u.run[i] + (u.run[j] - u.run[i]) * (span > 0 ? Math.min(1, Math.max(0, (t - this.times[i]) / span)) : 0);
    }
    const i = lastAt(u.knocks, t);
    out.dirt = 1 - Math.exp(-run / DIRTY);
    out.wear = i < 0 ? 0 : 1 - Math.exp(-u.knocks[i].sum);
    out.powder = 1 - Math.exp(-(lastAt(u.shots, t) + 1) / SOOTY);
    return out;
  }

  /** Something that wears a machine's paint. */
  _knock(u, t, much) {
    const last = u.knocks[u.knocks.length - 1];
    u.knocks.push({ t, sum: (last ? last.sum : 0) + much });
  }

  /** A blast scuffs every machine within `reach` metres, the more the nearer. */
  _blast(pos, t, reach, much, except) {
    for (const u of this.units.values()) {
      if (u.id === except) continue;
      const at = this.pose(u.id, t).pos, far = Math.hypot(at[0] - pos[0], at[1] - pos[1]);
      if (far < reach) this._knock(u, t, much * (1 - far / reach));
    }
  }

  condition(id, t) {
    const u = this.who(id);
    return u.states[Math.max(0, lastAt(u.states, t))];
  }

  /** The order in force: {t, round, order}, or null before the first one. A craft that has landed its men goes home (contracts 15.11). */
  order(id, t) {
    const u = this.who(id), i = lastAt(u.orders, t > 0 ? t - 1e-6 : 0);  // as in round()
    if (i < 0) return null;
    const given = u.orders[i];
    return u.lands && u.lands.some((e) => e.t <= t) && given.order && given.order.action === 'land' ? { ...given, order: HOME } : given;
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
    // A squad on the hill (`stopped`) holds the clock where it stands; it runs on from there when the next event says so.
    return { side: h.side, clock: h.side ? h.clock + (h.stopped ? 0 : Math.max(0, stop - h.t)) : 0, stopped: h.side ? h.stopped : null };
  }

  /** Machines and squads still fighting on a side, and what they cost. */
  strength(side, t) {
    let count = 0, cost = 0;
    for (const id of this.sides[side].units) {
      if (this.condition(id, t).status !== 'fighting') continue;
      count += 1; cost += this.units.get(id).spec.cost || 0;
    }
    for (const id of this.sides[side].squads) {
      if (this.condition(id, t).status !== 'fighting') continue;
      count += 1; cost += this.squads.get(id).cost;
    }
    for (const id of this.sides[side].planes) {
      if (this.condition(id, t).status !== 'fighting') continue;
      count += 1; cost += this.planes.get(id).cost;
    }
    return { count, cost };
  }

  /** Where a shell is at t, or null when it is not in the air. */
  shellAt(shell, t) {
    const age = t - shell.t;
    if (age < 0 || age > (shell.bomb ? shell.flight + 1 : shell.kind === 'bomb' ? BOMB_LIFE : SHELL_LIFE) || (shell.end && t > shell.end.t)) return null;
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
    this.trenches = list(arena.works).filter((w) => w && w.kind === 'trench').flatMap((w) => list(w.parts).map(([x, y, a]) => (
      { x, y, c: Math.cos(a), s: Math.sin(a), deep: w.size[0] / 2 + 0.15, long: w.size[1] / 2 + 0.15 })));
  }

  /** Where a man's boots are: on the ground, or in a trench on the step at its front, 1.02 m down, or on its floor, 1.47 m; heights as in fortifications.js. */
  floor(x, y) {
    let down = 0;
    for (const p of this.trenches) {
      const dx = x - p.x, dy = y - p.y, ahead = dx * p.c + dy * p.s, u = p.deep - Math.abs(ahead), v = p.long - Math.abs(dy * p.c - dx * p.s);
      if (u > 0 && v > 0) down = Math.max(down, Math.min(1, u / 0.4, v / 0.4) * (1.47 - 0.45 * Math.min(1, Math.max(0, (ahead - 0.1) / 0.15))));
    }
    return this.height(x, y) - down;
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
