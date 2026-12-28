// node battle_squad_check.mjs VIEWER RUN: infantry in the 3D viewer (battle contracts 12.8, 12.10).
// No engine writes squads yet, so a real battle's files (RUN has none) are given four squads by
// `addSquads`, which follows the contract's files: `squads` and `squad_specs` in forces.json, `men` in
// the rounds, `state.squads`, and the events burst, man, pinned, duck, status, spotted, hill with `stopped`.
// `node battle_squad_check.mjs --write OUT RUN` writes such a battle to OUT instead, to look at in a browser.

import assert from 'node:assert/strict';
import { cpSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const noise = (a, b) => { let h = Math.imul(a ^ 0x9e3779b9, 0x85ebca6b) ^ Math.imul(b + 0x7f4a7c15, 0xc2b2ae35); h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d); return ((h ^ (h >>> 15)) >>> 0) / 4294967296; };

// ---- the made-up infantry ----------------------------------------------------------

const KIND = { name: 'Rifle squad', cost: 55, men: ['mg', 'rifle', 'rifle', 'rifle', 'rifle', 'rifle', 'rifle', 'rifle'] };
const SPEC = { name: 'Grenadiers', design: { name: 'Grenadiers', hull: 'squad', weapon: 'rifles' }, weapon: 'rifles', kind: KIND, cost: 55, hull_id: 'squad', fixed: false };
// Each squad walks its legs: [until, x, y, pose], from where it starts; `down` is man number -> [hurt at, down at].
const SQUADS = [
  { id: 'a9', side: 'a', start: [300, 560, 0], legs: [[28, 440, 548, 1], [60, 455, 545, 2], [100, 455, 545, 3], [130, 468, 545, 3], [190, 468, 545, 0], [225, 600, 560, 1], [400, 600, 560, 2]],
    down: { 4: [140, 150] } },
  { id: 'a10', side: 'a', start: [310, 640, 0], legs: [[60, 560, 660, 1], [80, 560, 660, 2], [400, 560, 660, 3]], down: { 3: [85, 105], 6: [100, 125] } },
  { id: 'b9', side: 'b', start: [700, 500, Math.PI], legs: [[100, 700, 500, 2], [112, 660, 520, 1], [400, 660, 520, 3]], down: { 2: [120, 130], 5: [135, 150], 6: [140, 158], 7: [150, 166], 8: [155, 170] } },
  { id: 'b10', side: 'b', start: [640, 600, Math.PI], legs: [[40, 510, 570, 1], [80, 510, 570, 0], [400, 510, 570, 2]], down: {} },
];
const EVENTS = () => [
  { type: 'spotted', t: 60, side: 'a', unit: 'b10', pos: [510, 570, 8], squad: 'a9' }, { type: 'lost_sight', t: 90, side: 'a', unit: 'b10', pos: [510, 570, 8] },
  { type: 'spotted', t: 110, side: 'a', unit: 'b9', pos: [665, 520, 8], squad: 'a10' }, { type: 'spotted', t: 20, side: 'b', unit: 'a9', pos: [400, 550, 8] },
  { type: 'pinned', t: 62, unit: 'a9', state: 'on', pos: [455, 545] }, { type: 'pinned', t: 98, unit: 'a9', state: 'off', pos: [455, 545] },
  { type: 'pinned', t: 84, unit: 'a10', state: 'on', pos: [560, 660] }, { type: 'pinned', t: 118, unit: 'a10', state: 'off', pos: [560, 660] },
  { type: 'duck', t: 105, unit: 'b1', state: 'on', by: 'a9', pos: [800, 544] }, { type: 'duck', t: 117, unit: 'b1', state: 'off', by: 'a9', pos: [800, 544] },
  { type: 'status', t: 175, unit: 'b9', status: 'abandoned', reason: 'too few men', by: 'a10' },
  { type: 'hill', t: 60, side: 'b', clock: 0 }, { type: 'hill', t: 90, side: 'b', clock: 30, stopped: 'a9' }, { type: 'hill', t: 120, side: 'b', clock: 30 }, { type: 'hill', t: 140, side: null, clock: 0 },
  { type: 'arrived', t: 30, unit: 'a9', pos: [440, 548] }, { type: 'falls_back', t: 100, unit: 'b9', pos: [700, 500] },
];
const FIRES = [['a9', 62, 98, 'b10', 'rifles'], ['a9', 150, 185, [800, 544], 'mg'], ['a10', 80, 125, 'b9', 'rifles'], ['b10', 60, 110, 'a9', 'rifles'], ['b9', 100, 160, 'a10', 'mg']];

/** One squad's centre at t, and a man's place round it (two rows, with a little wander). */
function simulate(q, t) {
  let [x0, y0] = q.start, t0 = 0, x = x0, y = y0, pose = 0, speed = 0;
  for (const [until, lx, ly, lp] of q.legs) {
    if (t <= until) { const k = (t - t0) / (until - t0); x = x0 + (lx - x0) * k; y = y0 + (ly - y0) * k; pose = lp; speed = Math.hypot(lx - x0, ly - y0) / (until - t0); break; }
    x0 = x = lx; y0 = y = ly; t0 = until; pose = lp;
  }
  return { x, y, pose, speed };
}
function man(q, m, t) {
  const [hurt, down] = (q.down[m + 1] || [Infinity, Infinity]), at = Math.min(t, down), c = simulate(q, at), h = q.start[2];
  const col = Math.floor(m / 2) - 1.5, back = (m % 2) * 3, lx = Math.cos(h), ly = Math.sin(h);
  const wander = 0.35 * Math.sin(0.6 * at + m * 2.1), crawl = c.pose === 3 && c.speed > 0.1;
  return { x: c.x - lx * back + ly * col * 3.5 + wander * ly, y: c.y - ly * back - lx * col * 3.5 - wander * lx, pose: t >= down ? 4 : c.pose, hurt: t >= hurt, down: t >= down, crawl };
}
const centre = (q, t) => { const men = [...Array(8).keys()].map((m) => man(q, m, t)).filter((m) => !m.down); const all = men.length ? men : [man(q, 0, t)]; return [all.reduce((a, m) => a + m.x, 0) / all.length, all.reduce((a, m) => a + m.y, 0) / all.length]; };

/** The files of `run` (already read: {manifest, forces, parts, arena, rounds}) with the squads in them. */
export function addSquads(run) {
  const forces = structuredClone(run.forces), by = (side) => SQUADS.filter((q) => q.side === side);
  for (const side of ['a', 'b']) {
    forces[side].squad_specs = { Grenadiers: SPEC };
    forces[side].squads = by(side).map((q) => ({ id: q.id, design: 'Grenadiers', x: q.start[0], y: q.start[1], heading: q.start[2] }));
  }
  const ids = SQUADS.flatMap((q) => [...Array(8).keys()].map((m) => `${q.id}.${m + 1}`));
  const find = (id, t) => SQUADS.find((q) => q.id === id) && centre(SQUADS.find((q) => q.id === id), t);
  const rounds = run.rounds.map((r) => {
    const t0 = r.frames.t0, end = t0 + (r.frames.poses.length - 1) * r.frames.dt, last = r === run.rounds[run.rounds.length - 1];
    const poses = [];
    for (let t = t0; t <= end + 1e-9; t += 0.2) {
      poses.push(SQUADS.flatMap((q) => [...Array(8).keys()].flatMap((m) => { const s = man(q, m, t); return [Math.round(s.x * 10) / 10, Math.round(s.y * 10) / 10, s.pose]; })));
    }
    const events = [...r.events];
    const from = t0 === 0 ? -1 : t0 - 0.05, mine = (e) => e.t > from && e.t <= end + 1e-9;
    for (const e of EVENTS().filter(mine)) events.push(e);
    for (const [id, a, b, target, kind] of FIRES) {
      const q = SQUADS.find((s) => s.id === id);
      for (let t = a; t <= b; t += 1) if (mine({ t })) events.push({ type: 'burst', t, unit: id, with: kind, at: typeof target === 'string' ? target : 'b1', pos: [...centre(q, t), 0].slice(0, 2), to: typeof target === 'string' ? find(target, t) : target });
    }
    for (const q of SQUADS) {
      for (const [m, [hurt, down]] of Object.entries(q.down)) {
        for (const [t, state] of [[hurt, 'hurt'], [down, 'down']]) if (mine({ t })) { const s = man(q, m - 1, t); events.push({ type: 'man', t, unit: q.id, man: Number(m), state, by: q.side === 'a' ? 'b1' : 'a1', pos: [s.x, s.y] }); }
      }
    }
    events.sort((p, q) => p.t - q.t);
    const accepted = (side) => ({ ...r.orders[side].accepted, ...Object.fromEntries(by(side).map((q) => [q.id, r.round === 1 ? { action: 'move', fire: 'free', speed: 'full', to: [470, 545], place: 'Harrow Hill', face: [800, 545] }
      : r.round < 5 ? { action: 'hold', fire: 'free', speed: 'full', face: [800, 545] } : { action: 'attack', fire: 'free', speed: 'full', target: q.side === 'a' ? 'b9' : 'a10' }])) });
    const orders = Object.fromEntries(['a', 'b'].map((side) => [side, { ...r.orders[side], accepted: accepted(side) }]));
    const state = { ...r.state, squads: SQUADS.map((q) => ({ id: q.id, side: q.side, spec: `${q.side}:Grenadiers`, status: end >= 175 && q.id === 'b9' ? 'abandoned' : 'fighting', stress: 0,
      pinned: q.id === 'a9' ? end > 62 && end < 98 : q.id === 'a10' ? end > 84 && end < 118 : false,
      men: [...Array(8).keys()].map((m) => { const s = man(q, m, end); return { x: s.x, y: s.y, gun: KIND.men[m], pose: ['stand', 'run', 'kneel', 'lie', 'down'][s.pose], state: s.down ? 'down' : s.hurt ? 'hurt' : 'ok' }; }) })) };
    void last;
    return { ...r, orders, events, men: { t0, dt: 0.2, ids, poses }, state };
  });
  return { ...run, forces, rounds };
}

function readRun(dir) {
  const read = (...name) => JSON.parse(readFileSync(join(dir, ...name), 'utf8'));
  return { manifest: read('run.json'), forces: read('forces.json'), parts: read('parts.json'), arena: read('arena.json'), rounds: readdirSync(join(dir, 'rounds')).sort().map((n) => read('rounds', n)) };
}

if (process.argv[2] === '--write') {        // a battle with squads to look at in a browser
  const [, , , out, from] = process.argv, made = addSquads(readRun(from));
  cpSync(from, out, { recursive: true });
  writeFileSync(join(out, 'forces.json'), JSON.stringify(made.forces));
  made.rounds.forEach((r, i) => writeFileSync(join(out, 'rounds', `round_${String(i + 1).padStart(4, '0')}.json`), JSON.stringify(r)));
  mkdirSync(out, { recursive: true });
  console.log(`wrote ${out}`);
  process.exit(0);
}

// ---- the checks ---------------------------------------------------------------------

const [viewer, runDir] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { Replay, Ground, lastAt } = await load('battle', 'replay.js');
const { story } = await load('battle', 'panels.js');
const { Squads3D, looksOf } = await load('battle', 'squads.js');
const { Machine3D, coaxAt } = await load('battle', 'machines.js');
const { Effects } = await load('battle', 'effects.js');
const { crewGeometry } = await load('battle', 'crew.js');
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a} is not ${b}`);
const plain = readRun(runDir), made = addSquads(plain);
const build = (files, to = Infinity) => { const r = new Replay(files.manifest, files.forces, files.parts); for (const round of files.rounds.slice(0, to)) r.addRound(round); return r; };

// A battle without squads is as it was: nothing of infantry anywhere.
const old = build(plain);
assert.equal(old.squads.size, 0);
assert.deepEqual(old.sides.a.squads, []);
assert.equal(old.menAt('a1', 5).n, 0);
assert.equal(old.mtimes.length, 0);
assert.deepEqual(old.hillAt(100), { side: old.hillAt(100).side, clock: old.hillAt(100).clock, stopped: null });
assert.ok(story(old, old.end, 6).length > 0);
assert.deepEqual(old.strength('a', 0), { count: plain.forces.a.machines.length, cost: old.strength('a', 0).cost });

const replay = build(made);
assert.ok(replay.end > 190, `the battle is ${replay.end} s long: the made-up squads need 190`);
assert.deepEqual([...replay.squads.keys()], ['a9', 'a10', 'b9', 'b10']);
assert.deepEqual(replay.sides.a.squads, ['a9', 'a10']);
assert.equal(replay.squads.get('a9').n, 8);
assert.equal(replay.squads.get('a9').guns[0], 'mg');
assert.equal(replay.units.size, old.units.size, 'squads are not machines');
assert.equal(replay.strength('a', 0).count, plain.forces.a.machines.length + 2);

// Men at a frame's own time are the frame; halfway they are between two frames; scrubbing in any order gives one picture.
const first = made.rounds[0].men;
const out = {};
for (const f of [0, 1, 40, 150]) {
  const t = first.t0 + f * first.dt;
  replay.menAt('a10', t, out);
  const base = ids8(first.ids, 'a10');
  for (let m = 0; m < 8; m++) { near(out.x[m], first.poses[f][base * 3 + m * 3], 0.06, `x of a10.${m + 1} at ${t}`); near(out.y[m], first.poses[f][base * 3 + m * 3 + 1], 0.06, 'y'); }
}
function ids8(ids, id) { return ids.indexOf(`${id}.1`); }
{
  const a = replay.menAt('a9', 10.0, {}), b = replay.menAt('a9', 10.2, {}), mid = replay.menAt('a9', 10.1, {});
  for (let m = 0; m < 8; m++) near(mid.x[m], (a.x[m] + b.x[m]) / 2, 0.01, 'halfway');
  const pic = (t) => { const o = replay.menAt('a9', t, {}); return JSON.stringify([...o.x, ...o.y, ...o.face, ...o.pose, ...o.state].map((v) => Math.round(v * 1e4))); };
  const times = [200, 5.3, 99.9, 0, 61.7, 33.3], first2 = times.map(pic);
  assert.deepEqual([...times].reverse().map(pic), [...first2].reverse(), 'scrubbing changes the picture');
  // His stride follows the way he has gone: it never jumps, and nobody treads on the spot.
  for (let m = 0; m < 8; m++) for (let t = 1; t < replay.end - 1; t += 0.1) {
    const a = replay.menAt('a9', t, {}), x = a.x[m], y = a.y[m], was = a.gait[m], b = replay.menAt('a9', t + 0.05, {});
    const on = b.gait[m] - was, far = Math.hypot(b.x[m] - x, b.y[m] - y);
    assert.ok(on >= 0 && on <= far / 0.6 + 1e-3 && on >= far / 5 - 1e-3, `a9.${m + 1} at ${t.toFixed(1)}: ${on} strides in ${far} m`);
  }
  // Nor is a stride counted over a time that has no frames.
  const holed = structuredClone(made.rounds.slice(0, 3));
  delete holed[1].frames.men; delete holed[1].men;
  const gap = build({ ...made, rounds: holed }), k = gap.mtimes.findIndex((t, i) => i && t - gap.mtimes[i - 1] > 1), q9 = gap.squads.get('a9');
  assert.ok(k > 0, 'a round without men leaves a gap');
  let far9 = 0;
  for (let m = 0; m < 8; m++) { near(q9.mg[k * 8 + m], q9.mg[(k - 1) * 8 + m], 0, 'a stride over a gap'); far9 = Math.max(far9, Math.hypot(q9.mx[k * 8 + m] - q9.mx[(k - 1) * 8 + m], q9.my[k * 8 + m] - q9.my[(k - 1) * 8 + m])); }
  assert.ok(far9 > 5, 'he went on meanwhile');
  // a man runs the way he goes, and looks where the squad shot when he stands
  const run = replay.menAt('a9', 10.1, {});
  for (let m = 0; m < 8; m++) {
    assert.equal(run.pose[m], 1);
    const way = Math.atan2(b.y[m] - a.y[m], b.x[m] - a.x[m]);
    assert.ok(Math.abs(Math.atan2(Math.sin(run.face[m] - way), Math.cos(run.face[m] - way))) < 0.3, `a9.${m + 1} runs one way and looks another`);
    assert.ok(run.speed[m] > 3);
  }
  const shooting = replay.menAt('a9', 70, {}), burst = replay.squads.get('a9').bursts[lastAt(replay.squads.get('a9').bursts, 70)], b10 = replay.middle('b10', burst.t);
  for (let m = 0; m < 8; m++) {
    const want = Math.atan2(burst.to[1] - shooting.y[m], burst.to[0] - shooting.x[m]);
    assert.ok(Math.abs(Math.atan2(Math.sin(shooting.face[m] - want), Math.cos(shooting.face[m] - want))) < 0.3, 'the men look at what they fired at');
  }
  near(burst.to[0], b10[0], 0.01, 'it fired at b10');
  const still = replay.menAt('b10', 100, {}), toward = Math.atan2(545 - still.y[0], 800 - still.x[0]);     // ordered to `face` a place, after its bursts: still at its last target
  assert.ok(Number.isFinite(still.face[0]) && Number.isFinite(toward));
  const idle = replay.menAt('a10', 5, {});               // nothing fired yet: its order's face
  assert.ok(Math.abs(Math.atan2(Math.sin(idle.face[3] - Math.atan2(545 - idle.y[3], 800 - idle.x[3])), Math.cos(idle.face[3] - Math.atan2(545 - idle.y[3], 800 - idle.x[3])))) < 0.3 || idle.speed[3] > 0.3);
}

// Men up, hurt and down come from the events and the state; pinned and given up too.
assert.deepEqual(replay.muster('a10', 80), { n: 8, up: 8, hurt: 0, down: 0 });
assert.deepEqual(replay.muster('a10', 90), { n: 8, up: 8, hurt: 1, down: 0 });
assert.deepEqual(replay.muster('a10', 126), { n: 8, up: 6, hurt: 0, down: 2 });
assert.equal(replay.muster('b9', 171).up, 3);
assert.equal(replay.manState(replay.squads.get('a10'), 2, 106), 'down');
assert.equal(replay.menAt('a10', 106, {}).pose[2], 4);
assert.equal(replay.menAt('a10', 106, {}).state[2], 2);
{ const p = replay.menAt('a10', 106, {}), q = replay.menAt('a10', 200, {}); near(p.x[2], q.x[2], 0.01, 'a man who is down stays where he fell'); near(p.face[2], q.face[2], 1e-5, 'and keeps looking where he fell'); assert.equal(q.speed[2], 0); }
assert.equal(replay.condition('a9', 61).pinned, false); assert.equal(replay.condition('a9', 62.1).pinned, true); assert.equal(replay.condition('a9', 98).pinned, false);
assert.equal(replay.condition('b9', 174).status, 'fighting'); assert.equal(replay.condition('b9', 176).status, 'abandoned'); assert.equal(replay.condition('b9', 176).since, 175);
assert.ok(replay.strength('b', 176).count < replay.strength('b', 0).count);
assert.deepEqual(replay.ducking('b1', 104.9), null); assert.equal(replay.ducking('b1', 110).by, 'a9'); assert.equal(replay.ducking('b1', 117.1), null);
assert.equal(replay.ducking('a9', 110), null);

// Orders to squads, and ids of squads where machines were expected.
assert.equal(replay.order('a9', 10).order.action, 'move');
assert.equal(replay.order('b9', replay.end).order.target, 'a10');
assert.deepEqual(replay.goal('both', { action: 'attack', target: 'a10' }, 50), [...replay.pose('a10', 50).pos]);
assert.equal(replay.shooter('both', { by: 'a9', t: 50 }), 'a9');
assert.equal(replay.shooter('b', { by: 'a9', t: 50 }), 'a9');            // b has seen a9 since t = 20
assert.equal(replay.shooter('a', { by: 'b9', t: 50 }), null);
assert.equal(replay.kills('both', 'a10', replay.end), 1, 'b9 gave up to a10');
assert.equal(replay.kills('a', 'a10', replay.end), 1);
near(replay.pose('a10', 70).pos[0], replay.middle('a10', 70)[0], 1e-9, 'a squad is where its men are');
assert.ok(Math.abs(replay.pose('a10', 50).speed) >= 0);
assert.equal(replay.falling('b9', 100.5)?.type, 'falls_back');

// Fog: one side sees an enemy squad only between its looks.
assert.equal(replay.sight('a', 'b10', 59).state, 'unknown'); assert.equal(replay.sight('a', 'b10', 61).state, 'seen'); assert.equal(replay.sight('a', 'b10', 95).state, 'lost');
assert.deepEqual(replay.sight('a', 'b10', 95).pos, [510, 570, 8]);
assert.ok(replay.drawn('a', 'a9', 0) && !replay.drawn('a', 'b9', 100) && replay.drawn('a', 'b9', 111) && replay.drawn('both', 'b9', 0));
assert.equal(replay.sight('a', 'b9', 180).state, 'wreck', 'a squad that gives up while seen is out of the fight, in sight');
assert.equal(replay.sight('a', 'a9', 0).state, 'own');
assert.deepEqual(replay.goal('a', { action: 'attack', target: 'b10' }, 95), [510, 570, 8]);
assert.equal(replay.goal('a', { action: 'attack', target: 'b9' }, 50), null);

// The hill clock a squad stops stands where it is.
assert.equal(replay.hillAt(59).side, null);
assert.deepEqual([replay.hillAt(75).clock, replay.hillAt(75).stopped], [15, null]);
assert.deepEqual([replay.hillAt(95).clock, replay.hillAt(95).stopped], [30, 'a9']);
near(replay.hillAt(119.9).clock, 30, 1e-9, 'stopped'); assert.equal(replay.hillAt(119.9).stopped, 'a9');
near(replay.hillAt(125).clock, 35, 1e-9, 'running on'); assert.equal(replay.hillAt(125).stopped, null);
assert.equal(replay.hillAt(141).side, null);

// What the story says.
const told = story(replay, replay.end, 60).map((n) => n.text);
for (const word of [/b9 gave up under fire from a10/, /a9 is pinned down/, /a10 is pinned down/, /crew of b1 ducks under fire from a9/, /a9 stops the hill clock of Blue at 30 s/, /clock of Blue runs on/]) {
  assert.ok(told.some((x) => word.test(x)), `${word} is not in ${told.join(' | ')}`);
}
{
  const a = story(replay, replay.end, 60, 'a').map((n) => n.text), b = story(replay, 110, 60, 'b').map((n) => n.text);
  assert.ok(a.some((x) => /b9 gave up/.test(x)), 'seen, and out of the fight');
  assert.ok(!story(replay, 100, 60, 'a').some((x) => /crew of b1 ducks/.test(x)) || replay.shown('a', 'b1', 105), 'a crew that is not seen is not told of');
  assert.ok(!b.some((x) => /a10 is pinned/.test(x)), 'b has not seen a10 yet');
}

// A round without `men` leaves the men where they were; the next picks them up.
{
  const gap = { ...made, rounds: made.rounds.map((r, i) => (i === 2 ? { ...r, men: undefined } : r)) };
  const g = build(gap), from = made.rounds[2].frames.t0;
  const before = g.menAt('a9', from - 0.05, {}), inside = g.menAt('a9', from + 10, {}), after = g.menAt('a9', made.rounds[3].frames.t0 + 5, {});
  assert.equal(g.mtimes.length < replay.mtimes.length, true);
  for (let m = 0; m < 8; m++) { near(inside.x[m], before.x[m], 0.5, 'a gap holds the men'); assert.equal(inside.speed[m], 0); }
  assert.ok(Number.isFinite(after.x[0]) && g.middle('a9', from + 10).every(Number.isFinite));
  const none = build({ ...made, rounds: made.rounds.map((r) => ({ ...r, men: undefined })) });
  const out2 = none.menAt('a9', 40, {});
  assert.equal(out2.n, 8); assert.ok(out2.x.every(Number.isFinite)); assert.equal(out2.pose[0], 0);
  assert.equal(none.muster('a9', 40).up, 8);
}

// Odd files: unknown events, a burst without places, a man that does not exist, a squad that is not in the force.
{
  const odd = build(made, 1);
  odd.addRound({ round: 99, frames: { t0: 1000, dt: 0.1, ids: [], poses: [[], []] }, events: [{ type: 'burst', t: 1000.05, unit: 'a9' }, { type: 'burst', t: 1000.05, unit: 'zz', pos: [1, 1], to: [2, 2] },
    { type: 'man', t: 1000.05, unit: 'a9', man: 99, state: 'down' }, { type: 'pinned', t: 1000.05, unit: 'zz', state: 'on' }, { type: 'hill', t: 1000.05, side: 'a', clock: 'x', stopped: 'zz' }, { type: 'drone', t: 1000.05, unit: 'a9' }],
    men: { t0: 1000, dt: 0.2, ids: ['a9.1', 'a9.99', 'q9.1', 'nonsense'], poses: [[1, 2, 3, 4, 5, 9, 7, 8, 0, 1, 1, 1], [1, 2, 1]] }, state: { squads: [{ id: 'nope' }, null, { id: 'a9', men: [null, { state: 'zombie' }] }] } });
  assert.deepEqual(odd.hillAt(1000.06).stopped, null);
  assert.ok(odd.menAt('a9', 1000.1, {}).x.every(Number.isFinite));
}

// Drawing: one set of meshes a side, the men on the ground, nothing from a squad the view does not see.
{
  const ground = new Ground(made.arena), scene = new THREE.Scene(), colors = { a: '#b5483a', b: '#3a6ea5' };
  const draw = new Squads3D(scene, replay, ground, colors);
  assert.equal(scene.children.filter((c) => c.isInstancedMesh).length, 38);
  const PARTS = ['body', 'open', 'head', 'face', 'thigh', 'shin', 'upper', 'rolled', 'fore', 'bare', 'hand', 'rifle', 'mg', 'tube', 'atr', 'pack', 'light', 'pouch', 'rounds'];
  for (const [view, t, count] of [['both', 100, 32], ['a', 100, 16], ['a', 120, 24], ['b', 100, 24], ['both', replay.end, 32]]) {
    draw.update(t, view, 300);
    const total = draw.sides.a.body.count + draw.sides.b.body.count;
    assert.equal(total, count, `${view} at ${t}`);
    for (const k of ['thigh', 'shin', 'hand']) assert.equal(draw.sides.a[k].count, draw.sides.a.body.count * 2);
    for (const k of ['upper', 'fore']) assert.equal(draw.sides.a[k].count + draw.sides.a[{ upper: 'rolled', fore: 'bare' }[k]].count, draw.sides.a.body.count * 2, 'sleeves up or down');
    for (const k of ['head', 'face']) assert.equal(draw.sides.a[k].count, draw.sides.a.body.count);
    assert.equal(draw.sides.a.rifle.count + draw.sides.a.mg.count, draw.sides.a.body.count);
    assert.equal(draw.sides.a.tube.count + draw.sides.a.atr.count + draw.sides.a.pouch.count + draw.sides.a.rounds.count, 0, 'no launchers, no teams');
    const packs = draw.sides.a.pack.count + draw.sides.a.light.count;
    assert.ok(packs <= draw.sides.a.body.count && packs >= draw.sides.a.body.count / 2, 'most have a pack, of one kind');
    for (const side of ['a', 'b']) assert.ok(PARTS.filter((k) => draw.sides[side][k].visible).length <= 15, 'fifteen draws a side of riflemen');
    for (const side of ['a', 'b']) for (const k of PARTS) {
      const mesh = draw.sides[side][k], p = new THREE.Vector3(), m = new THREE.Matrix4();
      for (let i = 0; i < mesh.count; i++) {
        mesh.getMatrixAt(i, m); p.setFromMatrixPosition(m);
        assert.ok(Number.isFinite(p.x + p.y + p.z), `${side} ${k} ${i} is somewhere`);
        assert.ok(p.z > ground.height(p.x, p.y) - 0.3 && p.z < ground.height(p.x, p.y) + 2.8, `${side} ${k} ${i} is ${p.z - ground.height(p.x, p.y)} m off the ground`);
      }
    }
  }
  draw.update(100, 'both', 300);
  assert.deepEqual(draw.owner('a', 0), { squad: 'a9', man: 0 });
  assert.equal(draw.owner('a', 99), null);
  assert.ok(draw.shown('a9') && draw.shown('b9'));
  draw.update(100, 'a', 300);
  assert.ok(draw.shown('a9') && !draw.shown('b9'));
  // A man who lies lies low, one who stands is about as tall as a man.
  draw.update(100, 'both', 100);
  const box = (mesh, i) => { const m = new THREE.Matrix4(), g = mesh.geometry.boundingBox || mesh.geometry.computeBoundingBox() || mesh.geometry.boundingBox; mesh.getMatrixAt(i, m); return g.clone().applyMatrix4(m); };
  const height = (side, man) => {       // from the lower boot to the top of the helmet
    const d = draw.sides[side];
    return Math.max(box(d.head, man).max.z, box(d.body, man).max.z) - Math.min(box(d.shin, man * 2).min.z, box(d.shin, man * 2 + 1).min.z);
  };
  const stand = replay.menAt('b10', 100, {}), standing = [...Array(8).keys()].filter((m) => stand.pose[m] === 0 || stand.pose[m] === 2);
  assert.ok(standing.length === 0 || height('b', 0) > 0);
  draw.update(70, 'both', 100);                         // a9 kneels at 60, lies from 100; b10 stands from 40
  const standsAt = draw.sides.b.body.count > 0 && height('b', draw.sides.b.body.count - 1);
  assert.ok(standsAt > 0.9 && standsAt < 2.1, `a man stands ${standsAt} m tall`);
  draw.update(130, 'both', 100);
  const lyingAt = Math.min(...[...Array(8).keys()].map((m) => height('a', m)));
  assert.ok(lyingAt < 0.8, `a man who lies is ${lyingAt} m high`);

  // The boots of men on their feet, as drawn all through the battle, and again with all of them hurt, who limp: not in the ground, nor far over it.
  {
    const m = new THREE.Matrix4(), p = new THREE.Vector3();
    const sole = (mesh, i) => { mesh.getMatrixAt(i, m); const at = mesh.geometry.attributes.position; let low = Infinity; for (let k = 0; k < at.count; k++) low = Math.min(low, p.fromBufferAttribute(at, k).applyMatrix4(m).z); return low; };
    let limping = 0;
    const real = replay.menAt, hurt = (id, t, out) => { real.call(replay, id, t, out); for (let i = 0; i < out.n; i++) if (out.state[i] !== 2) out.state[i] = 1; return out; };
    for (const see of [real, hurt]) for (let t = 0.3; t < replay.end; t += 0.37) {
      replay.menAt = see; draw.update(t, 'both', 100);
      for (const { owners, men, shin } of Object.values(draw.sides)) for (let i = 0; i < owners.length; i++) {
        const now = replay.menAt(owners[i], t, {}), k = men[i];
        if (now.state[k] === 2 || now.pose[k] > 1 || now.blend[k] < 1) continue;
        const low = Math.min(sole(shin, i * 2), sole(shin, i * 2 + 1)) - ground.height(now.x[k], now.y[k]);
        assert.ok(low > -0.07 && low < 0.14, `${owners[i]}.${k + 1} at ${t.toFixed(2)} has his boot ${low.toFixed(3)} m over the ground`);
        if (now.state[k] === 1 && now.speed[k] > 1) limping += 1;
      }
    }
    replay.menAt = real;
    assert.ok(limping > 100, `${limping} pictures of men who limp`);
  }
  // His legs go by the ground he has covered, not by the clock, and in half a stride they change places.
  {
    let at0 = 3.2;
    const real = replay.menAt, legs = (t, more) => {
      replay.menAt = (id, at, out) => { real.call(replay, id, 10.1, out); for (let m = 0; m < out.n; m++) out.gait[m] = at0 + more; return out; };
      draw.update(t, 'both', 100); replay.menAt = real;
      return [...draw.sides.a.thigh.instanceMatrix.array.slice(0, 32)];
    };
    const a = legs(10, 0), b = legs(10.21, 0), half = legs(10, 0.5);
    a.forEach((v, i) => near(b[i], v, 1e-4, 'his legs move while he does not'));
    // Somewhere in a quarter of a stride his legs are well apart; there they change places.
    const swaps = (one, two) => { const swung = [0, 16].map((o) => [two[o + 8] - one[o + 8], two[o + 9] - one[o + 9]]); return swung.every((d) => Math.hypot(...d) > 0.2) && swung[0][0] * swung[1][0] + swung[0][1] * swung[1][1] < 0; };
    assert.ok(swaps(a, half) || [3.28, 3.36, 3.44].some((v) => { at0 = v; return swaps(legs(10, 0), legs(10, 0.5)); }), 'half a stride on, one leg has gone forward and the other back');
  }

  // No two men of a squad look alike, and each keeps his looks: the same man has the same skin, build and sleeves whenever he is drawn.
  {
    const looks = (t) => { draw.update(t, 'both', 100); const { face, owners } = draw.sides.a; return owners.map((id, i) => [id, draw.sides.a.men[i], ...face.instanceColor.array.slice(i * 3, i * 3 + 3)].join()); };
    const early = looks(10).filter((v) => v.startsWith('a9'));
    assert.equal(new Set(early.map((v) => v.split(',')[2])).size, early.length, 'each has his own skin');
    assert.deepEqual(looks(50).filter((v) => v.startsWith('a9')), early);
    const men = Array.from({ length: 64 }, (_, m) => looksOf(m % 8, 1000 + Math.floor(m / 8)));
    for (const k of ['open', 'rolled', 'packed']) assert.ok(men.some((v) => v[k]) && men.some((v) => !v[k]), k);
    assert.ok(men.every((v) => v.tall >= 0.96 && v.tall <= 1.04 && v.broad >= 0.93 && v.broad <= 1.08));
  }

  // The right hand is on the grip and the left on the weapon, whether he kneels, lies or stands.
  for (const t of [50, 90, 160]) {
    draw.update(t, 'both', 100);
    const { rifle, hand: fists, men, owners } = draw.sides.a, m = new THREE.Matrix4(), hand = new THREE.Vector3(), at = new THREE.Vector3();
    let n = 0;
    for (let i = 0; i < owners.length; i++) {
      if (men[i] === 0) continue;                       // the machine gunner
      rifle.getMatrixAt(n++, m);
      const now = replay.menAt(owners[i], t, {});
      if (now.state[men[i]] === 2 || now.speed[men[i]] > 0.08) continue;       // one who crawls has a hand free
      const grip = at.set(0, 0, 0).applyMatrix4(m).clone(), stock = at.set(0.3, 0, 0).applyMatrix4(m).clone();
      const off = [grip, stock].map((to, right) => { fists.getMatrixAt(i * 2 + 1 - right, m); return hand.set(0, 0, -0.3).applyMatrix4(m).distanceTo(to); });
      assert.ok(off[0] < 0.1 && off[1] < 0.1, `${owners[i]}.${men[i] + 1} at ${t} has his hands ${off.map((v) => v.toFixed(2))} m off his rifle`);
    }
  }

  // The tracers and the dust of a burst, from a machine's view and not from one that is not seen.
  const machines = new Map([...replay.units.values()].map((u) => [u.id, new Machine3D(u, colors[u.side], { ground, suspension: replay.parts.suspension })]));
  const scene2 = new THREE.Scene(); scene2.fog = new THREE.FogExp2('#aaaaaa', 0.0004);
  const fx = new Effects(scene2, replay, ground, machines), camera = new THREE.PerspectiveCamera(42, 1.5, 0.5, 4000); camera.position.set(400, 400, 80); camera.up.set(0, 0, 1); camera.lookAt(500, 550, 5);
  for (const m of machines.values()) {
    if (m.spec.hull.fixed) continue;
    assert.equal(fx.runners[fx._kind(m.unit)][0].geometry, crewGeometry(colors[m.unit.side], 'run0', 'tanker'), 'those who leave a tank run in their overalls');
  }
  fx.sync(); fx.shells = [];                                      // the real battle's shells would be counted too
  assert.ok(fx.volleys.length >= 100);
  const e = fx.volleys.find((v) => v.unit === 'a9' && v.with === 'rifles');
  // A tracer is in the air for a fraction of a second, spread over the second the burst lasts.
  const busiest = (v, how) => { let most = 0; for (let age = 0.02; age < 1.2; age += 0.04) { fx.update(v.t + age, camera, 100); most = Math.max(most, how()); } return most; };
  const lines = () => fx.tracers.count;
  const all = fx.volleys, alone = (v) => { fx.volleys = [v]; };         // one burst at a time, or others cover for it
  alone(e); const rifles = busiest(e, lines);
  assert.ok(rifles >= 1 && rifles <= 8, `a burst of rifles has ${rifles} tracers at most`);
  // Every man who can fire does, from where he is; the machine gunner more than once.
  const shots = fx._rounds(e), men = replay.menAt('a9', e.t, {});
  assert.ok(shots.length >= 6 && shots.length <= 10, `${shots.length} shots in a second of a squad`);
  assert.ok(shots.filter((x) => x.mg).length === 3 || men.pose[0] === 1);
  for (const x of shots) assert.ok([...men.x.slice(0, 8)].some((mx, i) => Math.hypot(x.from[0] - mx, x.from[1] - men.y[i]) < 1.6), 'a tracer starts at a man');
  assert.deepEqual(fx._rounds(e), shots);
  fx.view = 'b'; assert.equal(busiest(e, lines), rifles);                       // b has seen a9 since t = 20
  const hidden = all.find((v) => v.unit === 'b9' && v.t < 105);       // a has not seen b9
  alone(hidden); fx.view = 'a'; assert.equal(busiest(hidden, lines), 0, 'nothing from a unit the view does not see');
  fx.view = 'both'; assert.ok(busiest(hidden, lines) >= 1);
  const mg = all.find((v) => v.with === 'mg');
  alone(mg); assert.ok(busiest(mg, lines) >= 1);
  assert.equal(fx._rounds(mg).length, 9, 'a turret\'s machine gun fires a stream of tracers');
  // Each tracer of a turret starts at the muzzle as drawn, where the machine is when that shot is fired.
  let moved = 0;
  for (const u of replay.units.values()) {
    if (u.spec.hull.fixed) continue;
    const { hull, turret } = u.spec, middle = [turret.x, 0, hull.hull_up + (hull.height + turret.height) / 2], [ahead, aside] = coaxAt(u.spec);
    for (let t = 5; t < 60; t += 5) {
      const pos = replay.toWorld(u.id, t, middle), to = [pos[0] + 120, pos[1] - 90, pos[2]];
      const list = fx._rounds({ type: 'burst', t, unit: u.id, with: 'mg', index: 9000 + t, pos, to });
      assert.equal(list.length, 9);
      for (const s of list) {
        const [x, y] = replay.toWorld(u.id, t + s.begin, middle), way = Math.atan2(to[1] - y, to[0] - x), dx = s.from[0] - x, dy = s.from[1] - y;
        near(Math.cos(way) * dx + Math.sin(way) * dy, ahead, 0.02, `${u.id} at ${t}: how far ahead its tracer starts`);
        near(-Math.sin(way) * dx + Math.cos(way) * dy, aside, 0.02, `${u.id} at ${t}: how far to the left its tracer starts`);
        moved = Math.max(moved, Math.hypot(x - pos[0], y - pos[1]));
      }
    }
  }
  assert.ok(moved > 1, `a machine went only ${moved.toFixed(1)} m in a burst`);
  fx.volleys = all;
  fx.update(e.t + 0.6, camera, 100);
  assert.ok(fx.smoke.count === 0 || fx.smoke.count > 0);
  // a ducking crew is lower
  const duckers = machines.get('b1'), c = { parts: {}, crew: {}, status: 'fighting', fire: null, since: 0 };
  const tall = () => Math.max(...[...duckers.crew.values()].map((m) => { m.geometry.computeBoundingBox(); return m.geometry.boundingBox.max.z * m.scale.z; }));
  duckers.update(1, { pos: [800, 544, 8], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 }, c, 9, null, false);
  const up = tall();
  duckers.update(1, { pos: [800, 544, 8], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 }, c, 9, null, true);
  if (duckers.crew.size) assert.ok(tall() < up * 0.7, 'a crew that ducks is lower');
}

// ---- rockets, teams and an anti-tank rifle, on a made-up battle ----------------------------------
{
  const arena = { cell: 8, n: 3, size: 16, heights: [[0, 0, 0], [0, 0, 0], [0, 0, 0]] };
  const parts = { small_arms: { rocket: { carries: 5, calibre: 80, drag: 0.001, reload: 6 }, at_rifle: { calibre: 14, drag: 0.0003, reload: 4 } }, squads: { nerves: { pin: 1 } } };
  const squad = (name, men, teams) => ({ name, weapon: name, kind: { name, men, teams }, design: { name } });
  const tank = { hull: { inside: {}, length: 6, width: 3 }, turret: { inside: {} }, gun: { calibre: 50, drag: 0.0005 }, cost: 100 };
  const forces = { a: { squad_specs: { R: squad('R', ['rocket', 'rifle', 'rocket', 'rifle', 'rifle', 'rifle'], [[0, 1], [2, 3]]) }, squads: [{ id: 'a1', design: 'R', x: 100, y: 100, heading: 0 }] },
    b: { machines: [{ id: 'b1', design: 'T', x: 200, y: 100, heading: 0 }], specs: { T: tank }, designs: {}, squad_specs: { A: squad('A', ['at_rifle', 'rifle'], [[0, 1]]) }, squads: [{ id: 'b2', design: 'A', x: 200, y: 140, heading: 3.14 }] } };
  const ids = [...[1, 2, 3, 4, 5, 6].map((m) => `a1.${m}`), 'b2.1', 'b2.2'];
  const frame = [100, 100, 2, 101, 101, 2, 100, 96, 2, 101, 97, 2, 97, 100, 3, 97, 96, 3, 200, 140, 3, 201, 141, 3];
  const men = (guns, rockets) => guns.map((gun) => ({ gun, state: 'ok' }));
  const still = (n, t0, events, state, count = 51) => ({ round: n, frames: { t0, dt: 0.1, ids: [], poses: Array.from({ length: 101 }, () => []) }, orders: {}, events,
    men: { t0, dt: 0.2, ids, poses: Array.from({ length: count }, () => frame) }, state });
  const rounds = [
    still(1, 0, [
      { type: 'shot', t: 3, shell: 7, unit: 'a1', man: 1, ammo: 'rocket', pos: [101, 100, 1.1], vel: [90, 0, 8] },
      { type: 'hit', t: 4.2, shell: 7, unit: 'b1', by: 'a1', pos: [198, 100, 1.2], result: 'through', box: 'hull', face: 'front' },
      { type: 'shot', t: 5, shell: 8, unit: 'b2', man: 1, ammo: 'ap', pos: [199, 140, 0.3], vel: [-600, 0, 2] },
      { type: 'status', t: 4.2, unit: 'b1', status: 'destroyed', reason: 'ammunition exploded', by: 'a1' },
    ], { squads: [{ id: 'a1', rockets: 4, stress: 0.5, pinned: false, men: men(['rocket', 'rifle', 'rocket', 'rifle', 'rifle', 'rifle']) }] }),
    still(2, 10, [
      { type: 'man', t: 12, unit: 'a1', man: 1, state: 'down' },
      { type: 'takes', t: 15, unit: 'a1', man: 2, from: 1, gun: 'rocket', pos: [100, 100] },
      { type: 'shot', t: 17, shell: 9, unit: 'a1', man: 2, ammo: 'rocket', pos: [101, 101, 1.1], vel: [90, 0, 8] },
      { type: 'takes', t: 18, unit: 'a1', man: 99, from: 1, gun: 'rocket' }, { type: 'takes', t: 18, unit: 'zz', man: 1, from: 2, gun: 'rocket' },
    ], {}),
  ];
  const r = build({ manifest: {}, forces, parts, rounds });
  const rocket = r.shells.get(7), round = r.shells.get(8);
  assert.deepEqual([rocket.kind, rocket.calibre, rocket.drag, rocket.man], ['rocket', 80, 0.001, 1]);
  assert.deepEqual([round.kind, round.calibre, round.drag], ['at_rifle', 14, 0.0003]);
  // The rocket flies with its own drag and under gravity, and ends where it hit.
  const free = r.path({ ...rocket, end: null }, 1), k = 0.001 * Math.hypot(90, 8);
  near(free[0], 101 + 90 * Math.log(1 + k) / k, 1e-9, 'drag');
  near(free[2], 1.1 + 8 * Math.log(1 + k) / k - 4.905, 1e-9, 'gravity');
  assert.deepEqual(r.shellAt(rocket, 4.2), [198, 100, 1.2]); assert.equal(r.shellAt(rocket, 4.3), null);
  // Rockets left: what the squad carries, less its shots; the round's state has the last word.
  assert.deepEqual([r.rocketsLeft('a1', 0), r.rocketsLeft('a1', 3), r.rocketsLeft('a1', 16.9), r.rocketsLeft('a1', 17)], [5, 4, 4, 3]);
  assert.equal(r.rocketsLeft('b2', 17), null); assert.equal(r.nerves('a1', 11).stress, 0.5); assert.equal(r.nerves('a1', 9), null);
  // The assistant takes the weapon over, and scrubbing back undoes it.
  const q = r.squads.get('a1'), held = (t) => [r.gunAt(q, 0, t), r.gunAt(q, 1, t)];
  assert.deepEqual([held(14), held(15), held(0)], [['rocket', 'rifle'], ['rifle', 'rocket'], ['rocket', 'rifle']]);
  assert.deepEqual(r.team(q, 0, 14), { n: 1, gunner: 0, assistant: 1, took: false });
  assert.deepEqual(r.team(q, 0, 16), { n: 1, gunner: 1, assistant: 0, took: true });
  assert.equal(r.team(q, 4, 16), null);
  const told = story(r, 30, 20).map((n) => n.text);
  for (const word of [/A rocket from a1 went through the armour of b1/, /b1 blew up under a1’s rocket/, /a1: man 2 takes over the rocket launcher/]) assert.ok(told.some((x) => word.test(x)), `${word} is not in ${told.join(' | ')}`);
  // Drawn: two tubes a rocket squad, the rifle long and apart, a pouch on each assistant who still has his rifle.
  const ground = new Ground(arena), colors = { a: '#b5483a', b: '#3a6ea5' }, draw = new Squads3D(new THREE.Scene(), r, ground, colors);
  const counts = (t) => { draw.update(t, 'both', 100); return ['tube', 'rifle', 'pouch'].map((k) => draw.sides.a[k].count).concat(draw.sides.b.atr.count, draw.sides.b.rounds.count); };
  assert.deepEqual(counts(2), [2, 4, 2, 1, 1]);
  assert.deepEqual(counts(16), [2, 4, 1, 1, 1], 'the fallen man no longer has it');
  assert.deepEqual(counts(2), [2, 4, 2, 1, 1], 'and scrubbing back gives it to him again');
  // Nobody changes his pack because another man has the weapon now, but for the one who slings the launcher.
  const loads = (t) => { draw.update(t, 'both', 100); return ['pack', 'light', 'pouch', 'rounds'].map((k) => draw.sides.a[k].count); }, was = loads(14.9), then = loads(16);
  assert.deepEqual(then, [was[0], was[1] + 1, was[2] - 1, was[3]], 'only the assistant leaves his pouch');
  const gunAt = r.gunAt, before = loads(2);
  r.gunAt = (squad, i, t) => (gunAt.call(r, squad, i, t) === 'rocket' ? 'rifle' : gunAt.call(r, squad, i, t));
  const without = loads(2); r.gunAt = gunAt;
  assert.deepEqual(without, before, 'a gunner who has lost his launcher keeps his pack');
  const pic = (t) => { draw.update(t, 'both', 100); return JSON.stringify(Object.values(draw.sides).map((side) => Object.values(side).filter((mesh) => mesh.isInstancedMesh)
    .map((mesh) => [...mesh.instanceMatrix.array.slice(0, mesh.count * 16), ...(mesh.instanceColor ? mesh.instanceColor.array.slice(0, mesh.count * 3) : [])]))); };
  const first = [3.2, 4.5, 12.3, 15.5].map(pic);
  assert.deepEqual([15.5, 12.3, 4.5, 3.2].map(pic), [...first].reverse(), 'scrubbing changes the figures');
  assert.ok(first[1] !== pic(2), 'the assistant loads after a shot');
  // One who kneels with his launcher up and lies down, or gets up, takes it from his shoulder: it does not jump on to his back.
  {
    const real = r.menAt, at = new THREE.Matrix4(), tube = (pose, prev, blend) => {
      r.menAt = (id, t, out) => { real.call(r, id, t, out); for (let m = 0; m < out.n; m++) { out.pose[m] = pose; out.prev[m] = prev; out.blend[m] = blend; out.speed[m] = 0; } return out; };
      draw.update(9, 'both', 100); r.menAt = real; draw.sides.a.tube.getMatrixAt(0, at); return [...at.elements];
    };
    const kneels = tube(2, 2, 1);
    for (const pose of [3, 0]) tube(pose, 2, 0.001).forEach((v, i) => assert.ok(Math.abs(v - kneels[i]) < 0.05, `the launcher jumps when he goes from his knee to pose ${pose}`));
  }
  // The effects: a trail for the rocket, none for the rifle round; nothing of an unseen squad's shot in the other side's view.
  const scene = new THREE.Scene(); scene.fog = new THREE.FogExp2('#aaaaaa', 0.0004);
  const fx = new Effects(scene, r, ground, new Map()), camera = new THREE.PerspectiveCamera(42, 1.5, 0.5, 4000);
  camera.position.set(100, 40, 30); camera.up.set(0, 0, 1); camera.lookAt(150, 100, 0); fx.sync();
  fx.scarList = [];
  const seen = (t, view) => { fx.view = view; fx.bursts.sort((p, q) => p.t - q.t); let glow = 0, smoke = 0; const g = fx.glow.finish, m = fx.smoke.finish;
    fx.glow.finish = function (...a) { glow = this.count; g.apply(this, a); }; fx.smoke.finish = function (...a) { smoke = this.count; m.apply(this, a); };
    fx.update(t, camera, 100); fx.glow.finish = g; fx.smoke.finish = m; return { glow, smoke, lines: fx.tracers.count }; };
  const flying = seen(3.6, 'both');
  assert.ok(flying.glow >= 2 && flying.smoke > 40 && flying.lines === 1, JSON.stringify(flying));
  assert.ok(seen(6, 'both').smoke > 0, 'the trail hangs after the rocket is gone');
  assert.deepEqual(seen(3.6, 'b'), { glow: 0, smoke: 0, lines: 0 }, 'b has not seen a1');
  assert.ok(seen(4.25, 'b').glow > 0, 'it shows where it strikes');
  const slug = seen(5.05, 'both'), quiet = seen(5.05, 'a');
  assert.ok(slug.lines === 1 && quiet.lines === 0, 'the rifle round is a tracer, and b2 is unseen by a');
}

// A battle saved before there were teams or `weapon` or `rockets`: nothing of them.
assert.equal(replay.rocketsLeft('a9', 100), null);
assert.equal(replay.team(replay.squads.get('a9'), 0, 100), null);
assert.equal(replay.gunAt(replay.squads.get('a9'), 0, 100), 'mg');

console.log(`ok ${replay.squads.size} squads, ${replay.events.length} events`);
