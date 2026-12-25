// node battle_works_check.mjs VIEWER ARENA: the state of field works at any moment, where men stand
// in a trench, and that every kind has its shapes.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, 'battle', name)).href);
const { Replay, Ground } = await load('replay.js');
const { Works3D, trenchParts, openTrenches } = await load('works.js');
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

const [piece] = trenchParts(arena);
assert.ok(Math.abs(ground.height(piece.x, piece.y) - ground.floor(piece.x, piece.y) - 1.05) < 1e-9);
assert.equal(ground.floor(5, 5), ground.height(5, 5));
const shader = { uniforms: {}, fragmentShader: '#include <common>\n#include <map_fragment>' };
openTrenches(shader, arena);
assert.equal(shader.uniforms.holeAt.value.length, trenchParts(arena).length); assert.ok(shader.fragmentShader.includes('discard'));
const old = { uniforms: {}, fragmentShader: 'x' };
openTrenches(old, { size: 1024 }); assert.equal(old.fragmentShader, 'x');           // a battle without works

const scene = { all: [], add(m) { this.all.push(m); } }, drawn = new Works3D(scene, replay, ground, arena);
assert.equal(drawn.parts.length, arena.works.reduce((n, w) => n + w.parts.length, 0));
for (const t of [9, 4, 30]) {
  drawn.update(t);
  for (const part of drawn.parts) assert.equal(Object.values(part.shapes).filter((m) => m.visible).length, 1, `${part.id} at ${t}`);
}
drawn.update(9); assert.ok(drawn.parts.find((p) => p.id === bunker).shapes.broken.visible);
drawn.update(5); assert.ok(drawn.parts.find((p) => p.id === bunker).shapes.cracked.visible);
for (const m of scene.all) assert.ok(m.geometry.attributes.position.array.every(Number.isFinite));
new Works3D(scene, replay, ground, { ...arena, works: [{ id: 'x', kind: 'moat', parts: [[1, 1, 0]], size: [1, 1, 1] }] });
new Works3D(scene, replay, ground, { size: 1024 });
console.log(`ok ${drawn.parts.length} parts`);
