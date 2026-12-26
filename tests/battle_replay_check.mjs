// Run by test_battle_viewer.py: checks viewer/battle/replay.js against the
// files of a real battle. Arguments: the module's path, the run directory.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , modulePath, run] = process.argv;
const { Replay, Ground, CREW, clock, lastAt, noise, wheelLift } = await import(pathToFileURL(modulePath));
const read = (...name) => JSON.parse(readFileSync(join(run, ...name), 'utf8'));
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a} is not ${b}`);
const manifest = read('run.json'), forces = read('forces.json'), arena = read('arena.json');
const rounds = readdirSync(join(run, 'rounds')).sort().map((name) => read('rounds', name));
const fresh = () => new Replay(manifest, forces, read('parts.json'));

// Before any round is there, every machine stands where its force put it.
const replay = fresh();
assert.equal(replay.end, 0);
assert.equal(replay.round(0), null);
for (const m of forces.a.machines) near(replay.pose(m.id, 5).pos[0], m.x, 0.01, 'start');

// The events alone account for every round's state: _settle has nothing to do.
let settled = 0;
const settle = replay._settle.bind(replay);
replay._settle = (state) => {
  const before = [...replay.units.values()].map((u) => u.states.length + ':' + JSON.stringify(u.states.at(-1)));
  settle(state);
  const after = [...replay.units.values()].map((u) => u.states.length + ':' + JSON.stringify(u.states.at(-1)));
  assert.deepEqual(after, before, 'events and state disagree');
  settled += 1;
};
for (const r of rounds) {
  replay.addRound(r);
  for (const m of r.state.machines) {
    const c = replay.condition(m.id, replay.end);
    assert.deepEqual([c.status, c.turretOff], [m.status, m.turret_off]);
    for (const [seat, state] of Object.entries(m.crew)) assert.equal(c.crew[seat], state);
    for (const [part, state] of Object.entries(m.parts)) assert.equal(c.parts[part], state);
    assert.equal(c.fire !== null, m.fire > 0, `${m.id} fire`);
    near(replay.pose(m.id, replay.end).pos[0], m.pos[0], 0.02, `${m.id} x`);
  }
}
assert.equal(settled, rounds.length);

// At a frame's own time a pose is the frame, and halfway it is between the two.
for (const r of rounds) {
  for (const i of [0, 7, r.frames.poses.length - 1]) {
    const t = r.frames.t0 + i * r.frames.dt;
    r.frames.ids.forEach((id, n) => {
      const want = r.frames.poses[i].slice(n * 9, n * 9 + 9), p = replay.pose(id, t);
      const size = Math.hypot(...want.slice(3, 7));
      [...p.pos, ...p.rot, p.turret, p.gun].forEach((v, k) => near(v, k > 2 && k < 7 ? want[k] / size : want[k], 0.002, `${id} at ${t} [${k}]`));
      const next = replay.pose(id, t + r.frames.dt / 2);
      assert.ok(Math.hypot(...next.pos.map((v, k) => v - p.pos[k])) < 3, `${id} jumps at ${t}`);
      near(Math.hypot(...next.rot), 1, 1e-6, 'attitude');
    });
  }
}

// A car's front wheels point into the curve it drives; a tank has none.
for (const u of replay.units.values()) {
  if (!u.axles.length) { assert.equal(replay.pose(u.id, 20).steer, 0); continue; }
  assert.equal(Object.keys(replay.condition(u.id, 0).parts).filter((p) => p.startsWith('wheel')).length, 2 * u.axles.length);
  assert.ok(!('track_l' in replay.condition(u.id, 0).parts));
  let turned = 0;
  for (let t = 1; t < Math.min(30, replay.end); t += 0.5) {
    const p = replay.pose(u.id, t), q = replay.pose(u.id, t - 0.3), yaw = (r) => Math.atan2(2 * (r[0] * r[3] + r[1] * r[2]), 1 - 2 * (r[2] ** 2 + r[3] ** 2));
    const way = [p.pos[0] - q.pos[0], p.pos[1] - q.pos[1]], gone = way[0] * Math.cos(yaw(p.rot)) + way[1] * Math.sin(yaw(p.rot));
    const turn = Math.atan2(Math.sin(yaw(p.rot) - yaw(q.rot)), Math.cos(yaw(p.rot) - yaw(q.rot)));
    assert.ok(Math.abs(p.steer) < 0.71);
    if (Math.abs(gone) > 1 && Math.abs(turn / gone) > 0.06 && Math.abs(p.steer) > 0.1) { turned += 1; assert.equal(Math.sign(p.steer), Math.sign(turn / gone), `${u.id} steers the wrong way at ${t}`); }
  }
  assert.ok(turned > 0, `${u.id} never turned`);
}

// Every shell that met something starts at its gun and ends where the file says.
let landed = 0;
for (const s of replay.shells.values()) {
  replay.path(s, 0).forEach((v, k) => near(v, s.pos[k], 1e-6, 'shell start'));
  if (!s.end) continue;
  landed += 1;
  replay.path(s, s.end.t - s.t).forEach((v, k) => near(v, s.end.pos[k], 1e-6, 'shell end'));
  assert.equal(replay.shellAt(s, s.end.t + 0.01), null);
  // Flown from the shot alone, tick by tick as physics.py does it, it comes to its end (which may lie within a tick, and
  // the time in the file is that of the tick), and it is drawn close to that way.
  const way = flight(s, Math.round((s.end.t - s.t) * 60) + 1);
  const miss = Math.min(...way.slice(-3).map((p, i, last) => (i ? aside(s.end.pos, last[i - 1], p) : Infinity)));
  assert.ok(miss < 1.5, `shell ${s.id} flies elsewhere: ${miss.toFixed(1)} m`);
  const off = Math.max(...way.slice(0, -2).map((p, i) => aside(p, replay.path(s, Math.max(0, i - 1) / 60), replay.path(s, Math.min(s.end.t - s.t, (i + 1) / 60)))));
  assert.ok(off < 6, `shell ${s.id} is drawn ${off.toFixed(1)} m off its way`);
}
assert.ok(landed > 3, 'too few shells to mean anything');

/** Where a shell is at every tick of 1/60 s: slowed by its drag and pulled down, the speed halfway through a tick deciding (physics._shells). */
function flight(s, ticks) {
  const dt = 1 / 60, g = 9.81, out = [s.pos];
  let p = s.pos, v = s.vel;
  for (let i = 0; i < ticks; i++) {
    const a = s.drag * Math.hypot(...v) * dt / 2, m = v.map((x, k) => x - x * a - (k === 2 ? g * dt / 2 : 0));
    const b = s.drag * Math.hypot(...m) * dt;
    p = p.map((x, k) => x + m[k] * dt); v = v.map((x, k) => x - m[k] * b - (k === 2 ? g * dt : 0));
    out.push(p);
  }
  return out;
}

/** How far a point is from the line between two others. */
function aside(p, a, b) {
  const d = b.map((v, k) => v - a[k]), l = d.reduce((n, v) => n + v * v, 0) || 1;
  const s = Math.min(1, Math.max(0, d.reduce((n, v, k) => n + v * (p[k] - a[k]), 0) / l));
  return Math.hypot(...p.map((v, k) => v - a[k] - d[k] * s));
}

// Hull and world frames undo each other; the ground is under the machines.
const ground = new Ground(arena);

// A car's wheel goes down or up to the ground under it, within its spring's travel.
{
  const flat = { height: () => 10 }, slope = { height: (x) => 10 + x / 10 }, level = [1, 0, 0, 0];
  const lift = (land, z, rot = level, x = 1.4) => wheelLift(land, [100, 100, 10 + z], rot, x, 0.9, -0.8, 0.16, 0.17);
  near(lift(flat, 0.8), 0, 1e-9, 'resting on flat ground');
  near(lift(flat, 0.9), -0.1, 1e-9, 'the body lifted: the wheel reaches down');
  near(lift(flat, 0.7), 0.1, 1e-9, 'the body pressed down: the wheel comes up');
  near(lift(flat, 3), -0.16, 1e-9, 'no further down than its travel');
  near(lift(flat, -1), 0.17, 1e-9, 'nor further up');
  near(wheelLift(slope, [0, 0, 10.8], level, 1, 0, -0.8, 0.16, 0.17), 0.1, 1e-9, 'uphill of the middle');
  near(lift(flat, 0.8, [0, 1, 0, 0]), -0.16, 1e-9, 'on its roof the wheels hang');
}

for (const id of replay.units.keys()) {
  const p = [500, 400, 12], back = replay.toWorld(id, 20, replay.toHull(id, 20, p));
  back.forEach((v, k) => near(v, p[k], 1e-6, 'frames'));
  const at = replay.pose(id, 20).pos;
  const { boat } = replay.units.get(id);
  assert.ok(Math.abs(at[2] - (boat ? arena.sea.level : ground.height(at[0], at[1]))) < (boat ? 5 : 3), `${id} is off the ground`);
}
near(ground.height(0, 8), arena.heights[1][0], 1e-3, 'a row runs west to east');
near(ground.height(8, 0), arena.heights[0][1], 1e-3, 'rows go south to north');

// Rounds follow the file's own times, whatever their length.
rounds.forEach((r, i) => {
  near(replay.rounds[i].end, r.frames.t0 + (r.frames.poses.length - 1) * r.frames.dt, 1e-6, 'round end');
  assert.equal(replay.round(replay.rounds[i].end).n, r.round);
  for (const side of ['a', 'b']) {
    for (const [id, order] of Object.entries(r.orders[side].accepted)) {
      assert.deepEqual(replay.order(id, replay.rounds[i].end).order, order);
    }
  }
});

// Files with odd contents: unknown events, unknown machines, no frames at all.
const odd = fresh();
odd.addRound({ round: 1, frames: { t0: 0, dt: 0.1, ids: ['a1'], poses: [[1, 2, 3, 1, 0, 0, 0, 3.1, 0], [2, 2, 3, 1, 0, 0, 0, -3.1, 0]] },
  events: [{ type: 'meteor', t: 0.05 }, { type: 'part', t: 0.05, unit: 'zz', part: 'engine', state: 'out' }, { type: 'shot', t: 0.05, shell: 1 }, 7, null,
    { type: 'hit', t: 0.06, shell: 99, unit: 'a1', pos: [1, 2, 3], result: 'ricochet', next: 100, vel: [100, 0, 0] }], state: null });
odd.addRound({ round: 2 });
assert.ok(Math.abs(odd.pose('a1', 0.05).turret) > 3.1, 'a turret turns the short way round');
assert.ok(odd.shellAt(odd.shells.get(100), 0.08));
assert.equal(odd.round(0.1).n, 1);
assert.deepEqual(CREW, ['driver', 'commander', 'gunner', 'loader']);
assert.equal(clock(127.9), '2:07');
assert.equal(lastAt([{ t: 1 }, { t: 2 }], 1.5), 0);
assert.equal(noise(3, 4), noise(3, 4));

// One put out between two looks: a wreck to those who see it so, but not to a side that lost sight of it without ever having looked again.
{
  const spec = { hull: { inside: {} }, turret: { inside: {} } }, force = { machines: [{ id: 'a1', design: 'T', x: 0, y: 0 }], specs: { T: spec } };
  const poses = Array.from({ length: 51 }, () => [1, 2, 3, 1, 0, 0, 0, 0, 0]), known = (status, seen) => ({ a: {}, b: { a1: { status, seen, t: 1, pos: [1, 2, 3] } } });
  const tell = (events, state, more = []) => {
    const r = new Replay({}, { a: force, b: {} }, {});
    r.addRound({ round: 1, frames: { t0: 0, dt: 0.1, ids: ['a1'], poses }, events: [{ type: 'spotted', t: 1, side: 'b', unit: 'a1', pos: [1, 2, 3] },
      { type: 'status', t: 2.05, unit: 'a1', status: 'destroyed', reason: '', by: null }, ...events], state: { known: state } });
    more.forEach((round, i) => r.addRound({ round: i + 2, frames: { t0: 5 * (i + 1), dt: 0.1, ids: ['a1'], poses }, ...round }));
    return r;
  };
  const lost = (t) => ({ type: 'lost_sight', t, side: 'b', unit: 'a1', pos: [1, 2, 3] });
  assert.equal(tell([], known('destroyed', false)).sight('b', 'a1', 2.1).state, 'wreck', 'they saw it go');
  const missed = tell([lost(4)], known('fighting', false));
  assert.equal(missed.sight('b', 'a1', 3).state, 'seen'); assert.equal(missed.sight('b', 'a1', 4).state, 'lost'); assert.equal(missed.drawn('b', 'a1', 5), false);
  const later = tell([], known('fighting', true), [{ events: [lost(5.5)], state: { known: known('fighting', false) } }, { events: [], state: { known: known('destroyed', false) } }]);
  assert.equal(later.sight('b', 'a1', 6).state, 'lost', 'told in the round after'); assert.equal(later.sight('b', 'a1', 15).state, 'wreck', 'and found at last');
}

// What a side knows of an enemy (contracts 9.3), against the real battle's own files.
{
  const seen = fresh();
  for (const r of rounds) seen.addRound(r);
  const end = seen.end, last = rounds.at(-1).state.known;
  let spots = 0;
  for (const e of seen.events) {
    if (e.type === 'spotted') { spots += 1; assert.equal(seen.sight(e.side, e.unit, e.t).state, 'seen'); assert.notEqual(seen.sight(e.side, e.unit, e.t - 0.01).state, 'seen'); }
    if (e.type === 'lost_sight') {          // (told only of one that nobody has seen out of the fight, even if it is)
      const s = seen.sight(e.side, e.unit, e.t);
      assert.equal(s.state, 'lost'); assert.deepEqual(s.pos, e.pos.slice(0, 3)); assert.equal(s.since, e.t);
    }
  }
  assert.ok(spots > 0, 'nobody was ever spotted');
  for (const side of ['a', 'b']) {
    for (const id of seen.units.keys()) {
      const mine = seen.units.get(id).side === side;
      assert.equal(seen.sight(side, id, end).state === 'own', mine);
      assert.equal(seen.drawn(side, id, 0), mine || seen.sight(side, id, 0).state !== 'unknown');
      if (mine) continue;
      assert.equal(seen.sight(side, id, 0).state, 'unknown', 'nothing is seen before the first look');
      const entry = (last[side] || {})[id], out = seen.condition(id, end).status !== 'fighting';
      // A wreck is known exactly when the round's own `known` says so, and never before the machine was out.
      // (or it went out in the last look's own tick, after `known` was taken)
      const wreck = seen.sight(side, id, end).state === 'wreck', known = !!entry && entry.status !== 'fighting';
      assert.ok(known ? wreck : !wreck || (entry.seen && seen.sight(side, id, end).since >= entry.t - 1e-9), `${side} knows of ${id}`);
      if (seen.sight(side, id, end).state === 'wreck') assert.ok(out && seen.sight(side, id, end).since <= end);
      // Asking about other times, in any order, changes no answer.
      const times = [end, 0, end / 2, 3.3], first = times.map((t) => ({ ...seen.sight(side, id, t) }));
      assert.deepEqual([...times].reverse().map((t) => ({ ...seen.sight(side, id, t) })), [...first].reverse());
      // An order's line ends where the side thinks the enemy is, and nowhere for one it never saw.
      for (const t of times) {
        const k = seen.sight(side, id, t), to = seen.goal(side, { action: 'attack', target: id }, t);
        assert.deepEqual(to, k.state === 'lost' ? k.pos : k.state === 'unknown' ? null : seen.pose(id, t).pos);
        assert.equal(seen.shooter(side, { by: id, t }), seen.shown(side, id, t) ? id : null);
        assert.deepEqual(seen.goal('both', { target: id }, t), seen.pose(id, t).pos);
      }
    }
  }
  for (const [id, u] of seen.units) {
    const known = u.kills.filter((k) => seen.sight(u.side, k.unit, end).state === 'wreck').length;
    assert.equal(seen.kills(u.side, id, end), known);
    assert.equal(seen.kills('both', id, end), u.kills.length);
  }
  // Seen, so drawn; the view of both sides draws everything.
  assert.ok(seen.drawn('both', 'b1', 0) && seen.drawn(undefined, 'b1', 0) && !seen.drawn('a', 'b1', 0));
}

// The cases one by one, on a made-up battle: unknown, seen, lost, seen again, a wreck while seen, a wreck found later.
{
  const spec = { hull: { inside: {} }, turret: { inside: {} }, gun: {}, cost: 1 };
  const force = (side) => ({ machines: [1, 2, 3].map((n) => ({ id: side + n, design: 'D', x: n, y: 0, heading: 0 })), specs: { D: spec }, designs: {}, plan: '' });
  const fog = new Replay({ nations: [] }, { a: force('a'), b: force('b') }, {});
  const round = (n, t0, events, known, count = 101) => ({ round: n, frames: { t0, dt: 1, ids: [], poses: Array.from({ length: count }, () => []) }, events, orders: {}, state: { known } });
  fog.addRound(round(1, 0, [
    { type: 'spotted', t: 10, side: 'a', unit: 'b1', pos: [1, 2, 3] },
    { type: 'lost_sight', t: 20, side: 'a', unit: 'b1', pos: [4, 5, 6] },
    { type: 'spotted', t: 30, side: 'a', unit: 'b1', pos: [7, 8, 9] },
    { type: 'spotted', t: 12, side: 'a', unit: 'b2', pos: [1, 1, 1] },
    { type: 'status', t: 40, unit: 'b2', status: 'destroyed', reason: 'ammunition exploded', by: 'a1' },
    { type: 'status', t: 50, unit: 'b1', status: 'abandoned', reason: 'fire', by: 'a1' },
    { type: 'lost_sight', t: 60, side: 'a', unit: 'b1', pos: [0, 0, 0] },       // so nobody saw it go: had they, there would be nothing to lose
    { type: 'status', t: 70, unit: 'b3', status: 'abandoned', reason: 'crew lost', by: 'a2' },
    { type: 'spotted', t: 5, side: 'b', unit: 'a1', pos: [1, 2, 3] },
  ], { a: { b3: { seen: false, status: 'abandoned' } }, b: {} }));
  const at = (id, t, side = 'a') => fog.sight(side, id, t);
  assert.equal(at('b1', 9.99).state, 'unknown');
  assert.equal(at('b1', 10).state, 'seen');
  assert.equal(at('b1', 19.9).state, 'seen');
  assert.equal(at('b1', 20).state, 'lost'); assert.deepEqual(at('b1', 25).pos, [4, 5, 6]); assert.equal(at('b1', 25).since, 20);
  assert.equal(at('b1', 30).state, 'seen');
  assert.equal(at('b1', 49.9).state, 'seen');
  assert.equal(at('b1', 50).state, 'seen'); assert.equal(at('b1', 60).state, 'lost'); assert.equal(at('b1', 80).state, 'lost');       // out, but not to them
  assert.equal(at('b2', 39.9).state, 'seen'); assert.equal(at('b2', 40).state, 'wreck'); assert.equal(at('b2', 80).state, 'wreck');      // out while seen: from that moment
  assert.equal(at('b3', 100).state, 'wreck'); assert.equal(at('b3', 100).since, 100);           // found out only at the round's end
  assert.equal(at('b3', 99).state, 'unknown'); assert.equal(at('b3', 70).state, 'unknown');
  assert.equal(at('a1', 0).state, 'own'); assert.equal(at('b1', 0, 'b').state, 'own');
  assert.equal(at('a1', 4.9, 'b').state, 'unknown'); assert.equal(at('a1', 5, 'b').state, 'seen');
  assert.equal(at('b1', 20, 'b').state, 'own');
  assert.equal(at('zz', 20).state, 'unknown');
  assert.ok(fog.drawn('a', 'b1', 10) && !fog.drawn('a', 'b1', 20) && fog.drawn('a', 'b1', 55) && !fog.drawn('a', 'b3', 99.5));
  assert.ok(fog.shown('a', 'b1', 29.9) && !fog.shown('a', 'b1', 29.5), 'a look is five a second');
  assert.ok(!fog.drawn('a', 'b3', 70) && fog.drawn('a', 'b3', 100) && fog.drawn('b', 'b3', 0));
  fog.addRound(round(2, 101, [{ type: 'spotted', t: 120, side: 'a', unit: 'b3', pos: [1, 1, 1] }], { a: {}, b: {} }, 30));     // a wreck stays a wreck
  assert.equal(at('b3', 125).state, 'wreck');
  assert.equal(fog.over(1e9), false);
  // falls_back lasts until the next order or the next arrival.
  const fall = new Replay({ nations: [] }, { a: force('a'), b: force('b') }, {});
  fall.addRound({ round: 3, frames: { t0: 20, dt: 0.1, ids: [], poses: [[], []] }, orders: { a: { accepted: { a1: { action: 'hold' }, a2: { action: 'hold' } } } },
    events: [{ type: 'falls_back', t: 20.05, unit: 'a1', pos: [0, 0, 0] }, { type: 'falls_back', t: 20.05, unit: 'a2', pos: [0, 0, 0] }, { type: 'arrived', t: 20.1, unit: 'a2', pos: [0, 0, 0] }], state: {} });
  assert.equal(fall.falling('a1', 20.04), null); assert.ok(fall.falling('a1', 20.05)); assert.ok(fall.falling('a1', 20.1));
  assert.ok(fall.falling('a2', 20.09)); assert.equal(fall.falling('a2', 20.1), null);
  fall.addRound({ round: 4, frames: { t0: 20.1, dt: 0.1, ids: [], poses: [[], []] }, orders: { a: { accepted: { a1: { action: 'hold' } } } }, events: [], state: {} });
  assert.equal(fall.falling('a1', 20.05 + 0.2), null, 'a new order ends it');
  // One in the very first look of a round breaks off that round's order, though it has the time of the round before's end.
  fall.addRound({ round: 5, frames: { t0: 20.3, dt: 0.1, ids: [], poses: [[], []] }, orders: { a: { accepted: { a1: { action: 'hold' } } } },
    events: [{ type: 'falls_back', t: 20.2, unit: 'a1', pos: [0, 0, 0] }], state: {} });
  assert.equal(fall.order('a1', 20.3).round, 5); assert.ok(fall.falling('a1', 20.3), 'falls back as the round begins');
  assert.equal(fall.falling('a1', 20.2), null, 'the order before was not broken off');
}

console.log(`ok: ${rounds.length} rounds, ${landed} shells`);
