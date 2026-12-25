// node battle_works_check.mjs VIEWER ARENA: the state of field works at any moment, where men stand
// in a trench, and that every kind has its shapes.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, 'battle', name)).href);
const { Replay, Ground } = await load('replay.js');
const { Works3D, trenchLine } = await load('works.js');
const arena = JSON.parse(readFileSync(file, 'utf8')), ground = new Ground(arena);

const replay = new Replay({ nations: [] }, {}, {}), bunker = arena.works.find((w) => w.kind === 'bunker').id, wall = arena.works.find((w) => w.kind === 'wall').id;
const frames = { t0: 0, dt: 10, ids: [], poses: [[], [], [], []] };
replay.addRound({ round: 1, frames, orders: {}, state: { works: { [bunker]: [3], [wall]: [20, 0, 20] } }, events: [
  { type: 'work', t: 5, work: bunker, part: 0, state: 'cracked', by: 'a1', how: 'shell', pos: [0, 0, 0] },
  { type: 'work', t: 6, work: bunker, part: 0, state: 'moved', by: 'a1' },          // not a state it knows
  { type: 'work', t: 8, work: bunker, part: 0, state: 'broken', by: 'a1', how: 'shell', pos: [0, 0, 0] }] });
const at = (id, part, t) => replay.workAt(id, part, t).state;
assert.deepEqual([4.9, 5, 7.9, 8, 4].map((t) => at(bunker, 0, t)), ['whole', 'cracked', 'cracked', 'broken', 'whole']);
assert.equal(at(wall, 1, 29), 'whole'); assert.equal(at(wall, 1, 30), 'broken'); assert.equal(at(wall, 0, 30), 'whole');     // the state's word

const ditch = arena.works.find((w) => w.kind === 'trench'), [px, py, face] = ditch.parts[1], down = (u) => { const x = px + u * Math.cos(face), y = py + u * Math.sin(face); return ground.height(x, y) - ground.floor(x, y); };
assert.ok(Math.abs(down(0.42) - 1.02) < 1e-9, 'the step'); assert.ok(Math.abs(down(-0.2) - 1.47) < 1e-9, 'the floor');
assert.equal(ground.floor(5, 5), ground.height(5, 5));
const line = trenchLine(ditch);
assert.equal(line.length, ditch.parts.length + 1);
for (let i = 0; i + 1 < line.length; i++) {        // its front is on the left of the line
  const [a, b] = [line[i], line[i + 1]], heading = ditch.parts[ditch.parts.length - 1 - i][2], left = Math.atan2(b[1] - a[1], b[0] - a[0]) + Math.PI / 2;
  assert.ok(Math.cos(left - heading) > 0.99); assert.ok(Math.abs(Math.hypot(b[0] - a[0], b[1] - a[1]) - ditch.size[1]) < 0.4);
}

const THREE = await import(pathToFileURL(join(viewer, 'vendor', 'three.module.min.js')).href);
const land = new THREE.Mesh(new THREE.PlaneGeometry(1024, 1024, 128, 128).translate(512, 512, 0)), before = land.geometry;
const scene = { all: [], add(m) { this.all.push(m); } }, drawn = new Works3D(scene, replay, ground, arena, land);
assert.notEqual(land.geometry, before, 'the ground is open over the trenches');
const kinds = (kind) => drawn.pieces.filter((p) => arena.works.find((w) => w.id === p.id).kind === kind);
assert.equal(kinds('wall').length, arena.works.filter((w) => w.kind === 'wall').reduce((n, w) => n + w.parts.length, 0));
assert.equal(kinds('trench').length, arena.works.filter((w) => w.kind === 'trench').length);
// Every model lies where the game has it: the men's places in the game's part, and a wall's front the way it faces.
for (const { id, parts, model } of drawn.pieces) {
  const work = arena.works.find((w) => w.id === id);
  if (work.kind === 'trench') assert.ok(model.spots.every(([x, y]) => work.parts.some(([a, b, h]) => Math.abs((x - a) * Math.cos(h) + (y - b) * Math.sin(h) - 0.42) < 0.2)));
  if (work.kind === 'bunker') { model.root.updateMatrixWorld(true); const box = new THREE.Box3().setFromObject(model.body); assert.ok(box.containsPoint(new THREE.Vector3(...work.parts[0].slice(0, 2), model.root.position.z + 1))); }
  if (work.kind === 'wall') { const [x, y, h] = work.parts[parts[0]], [a, b] = model.spots[0]; assert.ok((a - x) * Math.cos(h) + (b - y) * Math.sin(h) < 0, 'men behind it'); }
}
const look = (p) => { p.model.root.updateMatrixWorld(true); const box = new THREE.Box3().setFromObject(p.model.root); return box.max.z - box.min.z; };
const fort = drawn.pieces.find((p) => p.id === bunker), sacks = drawn.pieces.find((p) => p.id === wall && p.parts[0] === 1);
drawn.update(4); const high = look(sacks), whole = fort.model.body.geometry;
drawn.update(6); const cracked = fort.model.body.geometry; assert.notEqual(cracked, whole);
drawn.update(9); assert.ok(![whole, cracked].includes(fort.model.body.geometry), 'ruined');
drawn.update(31); assert.ok(look(sacks) < 0.75 * high, 'flat');
drawn.update(4); assert.equal(fort.model.body.geometry, whole); assert.ok(Math.abs(look(sacks) - high) < 1e-6, 'and back again');
new Works3D(scene, replay, ground, { ...arena, works: [{ id: 'x', kind: 'moat', parts: [[1, 1, 0]], size: [1, 1, 1] }] });
new Works3D(scene, replay, ground, { size: 1024 }, land);           // a battle without works
console.log(`ok ${drawn.pieces.length} pieces`);
