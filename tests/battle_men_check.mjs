// node battle_men_check.mjs VIEWER: men as they are drawn, in every dress and pose.
// Nobody is sunk in the ground or floats over it, with any weapon or halfway between
// two poses; and a crewman is told from a rifleman by more than his colour.

import assert from 'node:assert/strict';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const load = (name) => import(pathToFileURL(join(process.argv[2], 'battle', name)).href);
const { P_AT, manGeometry, posture, settle, stride } = await load('squads.js');
const { strideAt } = await load('replay.js'), { SOLE, THIGH } = await load('bodies.js');
const { CREW_POSES, crewGeometry, dressOf } = await load('crew.js');
const { DRESSES, DRESSES2, partsOf } = await load('men.js');
const SIDE = '#b5483a', box = (g) => { g.computeBoundingBox(); return g.boundingBox; };

// Infantry: the poses, and halfway from each to those it can change to. A dropped weapon may dig in a little, and so may a long coat under one who lies on it.
const row = (pose, gun, way, shoulder) => posture(new Float32Array(P_AT.SIZE), pose, gun, 0, 0, shoulder, { a: 0, b: 0, way, sw: 0, stroke: 0 });
const between = (a, b) => a.map((v, i) => (v + b[i]) / 2);
for (const dress of ['infantry', 'infantry 2']) for (const gun of ['rifle', 'mg', 'rocket', 'at_rifle']) {
  for (const [what, P] of [['stands', row(0, gun)], ['runs', row(1, gun)], ['kneels', row(2, gun)], ['has it on his shoulder', row(2, gun, 0, true)], ['lies', row(3, gun)],
    ...[0, 1, 2, 3].map((way) => [`is down, way ${way}`, row(4, gun, way)]), ['goes down on a knee', between(row(0, gun), row(2, gun))],
    ['lies down from a knee', between(row(2, gun), row(3, gun))], ['lies down from a run', between(row(1, gun), row(3, gun))]]) {
    const { min } = box(manGeometry(SIDE, settle(P), { dress }));
    assert.ok(min.z > (dress === 'infantry' ? -0.06 : -0.1) && min.z < 0.06, `${dress}: a man with ${gun} who ${what} has his lowest point ${min.z.toFixed(3)} m over the ground`);
    const armed = box(manGeometry(SIDE, P, { dress, gun, load: null }));
    assert.ok(armed.min.z > -0.12, `${gun} of a man who ${what} is ${armed.min.z.toFixed(3)} m deep`);
  }
  // Nor does the pack of a man who has fallen: on his back he lies over it.
  for (const way of [0, 2, 3]) for (const load of ['pack', 'light']) for (const a of [-0.5, 0, 0.5]) {
    const P = posture(new Float32Array(P_AT.SIZE), 4, gun, 0, 0, false, { a, b: 0, way, sw: 0, stroke: 0 }), { min } = box(manGeometry(SIDE, settle(P), { dress, load }));
    assert.ok(min.z > -0.1, `${dress}: ${load} of a man down, way ${way}, is ${min.z.toFixed(3)} m deep`);
  }
}

// Men who go, at every speed and all through a stride: on the ground, or at a run a little over it; and the foot that bears a man does not slide.
for (const speed of [0.6, 1.5, 2.5, 3.4, 4.2]) {
  const N = 60, far = strideAt(speed), at = (phase) => settle(stride(row(speed > 3 ? 1 : 0, 'rifle'), phase, speed), 0.06);
  // Where the point `on` of his left sole is, from the ankle forward, against the ground he goes over.
  const point = (P, phase, on) => { const a = P[P_AT.THA], s = a + P[P_AT.KNA]; return [phase * far - THIGH * Math.sin(a) - SOLE * Math.sin(s) + on * Math.cos(s), P[P_AT.HZ] - THIGH * Math.cos(a) - SOLE * Math.cos(s) - on * Math.sin(s)]; };
  let flies = 0, slid = 0, bears = 0;
  for (let i = 0; i < N; i++) {
    const P = at(i / N), next = at((i + 1) / N), { min } = box(manGeometry(SIDE, P));
    assert.ok(min.z > -0.06 && min.z < 0.08, `at ${speed} m/s his lowest point is ${min.z.toFixed(3)} m over the ground`);
    if (min.z > 0.01) flies += 1;
    if (i / N > 0.27) continue;                                // later in the stride he may be off this foot
    const slides = [-0.077, 0, 0.11, 0.15, 0.197].map((on) => [point(P, i / N, on), point(next, (i + 1) / N, on)]).filter(([a, b]) => a[1] < 0.02 && b[1] < 0.02).map(([a, b]) => Math.abs(b[0] - a[0]));
    if (slides.length) { bears += 1; slid = Math.max(slid, Math.min(...slides)); }
  }
  assert.ok(bears > 10 && slid < 0.4 * far / N, `at ${speed} m/s his foot slides ${slid.toFixed(3)} m of the ${(far / N).toFixed(3)} he goes`);
  assert.ok(speed > 3 ? flies > 3 : flies === 0 || speed > 2, `at ${speed} m/s he is off the ground in ${flies} pictures of ${N}`);
}

// Those who serve a gun are on the ground too; the men in a turret stand on its floor, and may sink behind its wall.
for (const [job, poses] of Object.entries(CREW_POSES)) for (const dress of [job, `${job} 2`]) {
  assert.ok([...DRESSES, ...DRESSES2].includes(dress), dress);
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

// The second faction: a coat to the knee and a helmet without a rim, and no crewman of it in either; every part the first's have, for a squad's meshes, but for the pieces that tell one rifleman from another.
const deep = (dress) => box(partsOf(SIDE, dress).thigh), flare = (dress) => { const { min, max } = deep(dress); return max.x - min.x; };
assert.ok(flare('infantry 2') > flare('infantry') + 0.08 && deep('infantry 2').min.z < deep('infantry').min.z - 0.05, 'a coat');
assert.ok(wide('infantry 2') < wide('infantry') - 0.02, `${wide('infantry 2')} against ${wide('infantry')}`);
const PIECES = ['helmet', 'face', 'sleeve', 'hand', 'rolled', 'bare', 'open'];
assert.deepEqual(Object.keys(partsOf(SIDE, 'infantry 2')), Object.keys(partsOf(SIDE, 'infantry')).filter((k) => !PIECES.includes(k)));
for (const k of PIECES) assert.ok(partsOf(SIDE, 'infantry')[k].attributes.position.count, k);
for (const dress of DRESSES2.slice(1)) {
  assert.ok(!partsOf(SIDE, dress).pack && flare(dress) < flare('infantry 2') - 0.05, dress);
  for (const g of Object.values(partsOf(SIDE, dress))) assert.ok(g.attributes.position.array.every(Number.isFinite), dress);
}

console.log('men ok');
