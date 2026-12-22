// node battle_field_check.mjs VIEWER RUN: which trees fall, and when, must not
// depend on how many rounds were loaded at once or on the order of the machines.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, run] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, 'battle', name)).href);
const { Field } = await load('field.js');
const { Replay } = await load('replay.js');
const read = (name) => JSON.parse(readFileSync(join(run, name), 'utf8'));
const manifest = read('run.json'), arena = read('arena.json'), forces = read('forces.json'), parts = read('parts.json');
const rounds = readdirSync(join(run, 'rounds')).sort().map((f) => read(join('rounds', f)));

// The arena's trees, and more along the way each machine takes, so that some
// stand where a second machine comes by later.
const spots = arena.trees.map(([x, y]) => [x, y]);
for (const { frames } of rounds) {
  for (let k = 0; k < frames.poses.length; k += 10) frames.ids.forEach((_, i) => spots.push([frames.poses[k][i * 9], frames.poses[k][i * 9 + 1] + 2]));
}

/** The falls, with rounds added in groups of `step`. Only the trees are needed, so no picture is made. */
function falls(step, reverse) {
  const replay = new Replay(manifest, forces, parts), field = Object.create(Field.prototype);
  if (reverse) replay.units = new Map([...replay.units].reverse());
  field.grid = new Map(); field.falling = []; field._rut = () => {};
  const trees = spots.map(([x, y]) => ({ x, y }));
  for (const tree of trees) {
    const key = (tree.x >> 3) * 4096 + (tree.y >> 3);
    if (!field.grid.has(key)) field.grid.set(key, []);
    field.grid.get(key).push(tree);
  }
  let seen = 0;
  rounds.forEach((r, i) => {
    replay.addRound(r);
    if ((i + 1) % step && i + 1 < rounds.length) return;
    field.addFrames(replay, seen);
    seen = replay.times.length;
  });
  return trees.map((t) => (t.fall ? t.fall.t : null));
}

const one = falls(1, false);
assert.ok(one.filter((t) => t > 0).length > 20, 'hardly a tree was driven down');
assert.deepEqual(falls(4, false), one, 'four rounds at a time');
assert.deepEqual(falls(100, true), one, 'all at once, machines the other way round');
// A view lays only the ruts it saw: the stretches laid while the machine was out of sight are left out.
{
  const fog = new Replay(manifest, forces, parts), field = Object.create(Field.prototype), foe = forces.b.machines[0].id;
  fog._note('a', foe, 10, 'seen', [1, 1, 1]); fog._note('a', foe, 20, 'lost', [1, 1, 1]); fog._note('a', foe, 30, 'seen', [1, 1, 1]);
  const rut = { unit: foe, index: Array.from({ length: 48 }, (_, i) => i + 1), times: [5, 15, 25, 35], geometry: { set(i) { this.index = i; }, setIndex(i) { this.index = i; } } };
  const lay = (view) => { field.view = view; field._seen(rut, fog); return [0, 1, 2, 3].map((k) => rut.geometry.index.slice(k * 12, k * 12 + 12).some((v) => v > 0)); };
  assert.deepEqual(lay('a'), [false, true, false, true], 'seen from 10 to 20 and from 30');
  assert.deepEqual(lay('both'), [true, true, true, true]);
  assert.deepEqual(lay('b'), [true, true, true, true], 'its own ruts are always laid');
}

console.log(`ok ${one.filter((t) => t !== null).length} trees`);
