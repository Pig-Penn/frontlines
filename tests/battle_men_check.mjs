// node battle_men_check.mjs VIEWER: men as they are drawn, in every dress and pose.
// Nobody is sunk in the ground or floats over it, with any weapon or halfway between
// two poses; and a crewman is told from a rifleman by more than his colour.

import assert from 'node:assert/strict';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const load = (name) => import(pathToFileURL(join(process.argv[2], 'battle', name)).href);
const { P_AT, manGeometry, posture, settle } = await load('squads.js');
const { CREW_POSES, crewGeometry, dressOf } = await load('crew.js');
const { DRESSES, partsOf } = await load('men.js');
const SIDE = '#b5483a', box = (g) => { g.computeBoundingBox(); return g.boundingBox; };

// Infantry: the poses, and halfway from each to those it can change to. A dropped weapon may dig in a little.
const row = (pose, gun, way, shoulder) => posture(new Float32Array(P_AT.SIZE), pose, gun, 0, 0, shoulder, { a: 0, b: 0, way, sw: 0, stroke: 0 });
const between = (a, b) => a.map((v, i) => (v + b[i]) / 2);
for (const gun of ['rifle', 'mg', 'rocket', 'at_rifle']) {
  for (const [what, P] of [['stands', row(0, gun)], ['runs', row(1, gun)], ['kneels', row(2, gun)], ['has it on his shoulder', row(2, gun, 0, true)], ['lies', row(3, gun)],
    ...[0, 1, 2, 3].map((way) => [`is down, way ${way}`, row(4, gun, way)]), ['goes down on a knee', between(row(0, gun), row(2, gun))],
    ['lies down from a knee', between(row(2, gun), row(3, gun))], ['lies down from a run', between(row(1, gun), row(3, gun))]]) {
    const { min } = box(manGeometry(SIDE, settle(P)));
    assert.ok(min.z > -0.06 && min.z < 0.06, `a man with ${gun} who ${what} has his lowest point ${min.z.toFixed(3)} m over the ground`);
    const armed = box(manGeometry(SIDE, P, { gun, load: null }));
    assert.ok(armed.min.z > -0.12, `${gun} of a man who ${what} is ${armed.min.z.toFixed(3)} m deep`);
  }
  // Nor does the pack of a man who has fallen: on his back he lies over it.
  for (const way of [0, 2, 3]) for (const load of ['pack', 'light']) for (const a of [-0.5, 0, 0.5]) {
    const P = posture(new Float32Array(P_AT.SIZE), 4, gun, 0, 0, false, { a, b: 0, way, sw: 0, stroke: 0 }), { min } = box(manGeometry(SIDE, settle(P), { load }));
    assert.ok(min.z > -0.1, `${load} of a man down, way ${way}, is ${min.z.toFixed(3)} m deep`);
  }
}

// At full stride both boots are off the ground, but not by much.
{
  const P = row(1, 'rifle');
  P[P_AT.THA] += 0.85; P[P_AT.THB] -= 0.85;
  const { min } = box(manGeometry(SIDE, settle(P, 0.05)));
  assert.ok(min.z > -0.02 && min.z < 0.08, `a runner is ${min.z.toFixed(3)} m over the ground`);
}

// Those who serve a gun are on the ground too; the men in a turret stand on its floor, and may sink behind its wall.
for (const [dress, poses] of Object.entries(CREW_POSES)) {
  assert.ok(DRESSES.includes(dress), dress);
  for (const pose of poses) {
    const { min } = box(crewGeometry(SIDE, pose, dress));
    if (!dress.startsWith('tank')) assert.ok(min.z > -0.06 && min.z < 0.06, `${dress} ${pose}: ${min.z.toFixed(3)} m`);
  }
}
for (const fixed of [true, false]) for (const seat of ['commander', 'gunner', 'loader', 'driver']) assert.ok(DRESSES.includes(dressOf(seat, fixed)));

// Outlines: no crewman wears a pack, and a tank man's headgear is narrower than a steel helmet.
const wide = (dress) => { const { min, max } = box(partsOf(SIDE, dress).head); return max.x - min.x; };
for (const dress of DRESSES.slice(1)) assert.ok(!partsOf(SIDE, dress).pack, dress);
assert.ok(wide('tanker') < wide('infantry') - 0.03, `${wide('tanker')} against ${wide('infantry')}`);

console.log('men ok');
