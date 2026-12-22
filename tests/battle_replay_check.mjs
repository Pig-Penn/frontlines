// Run by test_battle_viewer.py: checks viewer/battle/replay.js against the
// files of a real battle. Arguments: the module's path, the run directory.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , modulePath, run] = process.argv;
const { Replay, Ground, CREW, clock, lastAt, noise } = await import(pathToFileURL(modulePath));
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

// Every shell that met something starts at its gun and ends where the file says.
let landed = 0;
for (const s of replay.shells.values()) {
  replay.path(s, 0).forEach((v, k) => near(v, s.pos[k], 1e-6, 'shell start'));
  if (!s.end) continue;
  landed += 1;
  replay.path(s, s.end.t - s.t).forEach((v, k) => near(v, s.end.pos[k], 1e-6, 'shell end'));
  assert.equal(replay.shellAt(s, s.end.t + 0.01), null);
  // The same flight worked out from the shot alone passes close by its end.
  const free = replay.path({ ...s, end: null }, s.end.t - s.t);
  assert.ok(Math.hypot(...free.map((v, k) => v - s.end.pos[k])) < 25, `shell ${s.id} flies elsewhere`);
}
assert.ok(landed > 3, 'too few shells to mean anything');

// Hull and world frames undo each other; the ground is under the machines.
const ground = new Ground(arena);
for (const id of replay.units.keys()) {
  const p = [500, 400, 12], back = replay.toWorld(id, 20, replay.toHull(id, 20, p));
  back.forEach((v, k) => near(v, p[k], 1e-6, 'frames'));
  const at = replay.pose(id, 20).pos;
  assert.ok(Math.abs(at[2] - ground.height(at[0], at[1])) < 3, `${id} is off the ground`);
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
console.log(`ok: ${rounds.length} rounds, ${landed} shells`);
