// node battle_fields_check.mjs VIEWER: the field works of fortifications.js, drawn but not in the game yet.

import assert from 'node:assert/strict';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const load = (...name) => import(pathToFileURL(join(process.argv[2], ...name)).href);
const THREE = await load('vendor', 'three.module.min.js');
const { TRENCH, WORKS, barbedWire, bunker, obstacles, openGround, sandbagWall, trench, workOf } = await load('battle', 'fortifications.js');
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a.toFixed(3)}, not ${b}`);
const flat = { height: () => 0 }, hill = { height: (x, y) => 5 + 0.2 * x - 0.1 * y + 0.4 * Math.sin(x / 5) };

/** Every point drawn of a work, in the world. */
function points(root) {
  const out = [], m = new THREE.Matrix4(), one = new THREE.Matrix4();
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || !o.visible) return;
    const at = o.geometry.attributes.position;
    for (let n = 0; n < (o.isInstancedMesh ? o.count : 1); n++) {
      m.copy(o.matrixWorld); if (o.isInstancedMesh) { o.getMatrixAt(n, one); m.multiply(one); }
      for (let i = 0; i < at.count; i++) { const p = new THREE.Vector3().fromBufferAttribute(at, i).applyMatrix4(m); assert.ok(Number.isFinite(p.x + p.y + p.z), 'a point is no number'); out.push(p); }
    }
  });
  return out;
}
const box = (work) => new THREE.Box3().setFromPoints(points(work.root)), size = (work) => box(work).getSize(new THREE.Vector3());
const seen = (work) => JSON.stringify(points(work.root).map((p) => p.toArray().map((v) => Math.round(v * 1e4))));

for (const [kind, { versions }] of Object.entries(WORKS)) for (const version of versions) for (const ground of [flat, hill]) {
  const work = workOf(kind, version, { at: [30, 40], heading: 0.7 }, ground);
  for (const [x, y, , way] of work.spots) assert.ok(Math.hypot(x - 30, y - 40) < 20 && Number.isFinite(way), `${kind}: men stand by it`);
  // It follows the ground: nothing of it floats, nothing is buried deeper than it reaches.
  const over = points(work.root).map((p) => p.z - ground.height(p.x, p.y));
  assert.ok(Math.min(...over) < 0.02 && Math.min(...over) > (kind === 'bunker' ? -2.8 : -2.3), `${kind}, ${version}: its lowest point is ${Math.min(...over)}`);
  assert.ok(Math.max(...over) < (kind === 'bunker' ? 3.6 : 1.75), `${kind}, ${version}: its highest point is ${Math.max(...over)}`);
}

// Sizes, as the rules have them.
const wall = sandbagWall({ at: [0, 0] }, flat), wire = barbedWire({ at: [0, 0] }, flat);
near(size(wall).x, WORKS.sandbag_wall.length, 0.3, 'wall: length, its ends reaching a little into the next'); near(size(wall).y, WORKS.sandbag_wall.width, 0.2, 'wall: width'); near(box(wall).max.z, WORKS.sandbag_wall.height, 0.08, 'wall: height');
near(size(wire).x, WORKS.barbed_wire.length, 0.25, 'wire: length'); near(size(wire).y, WORKS.barbed_wire.width, 0.15, 'wire: width'); near(box(wire).max.z, WORKS.barbed_wire.height, 0.08, 'wire: height');
const house = bunker({ at: [0, 0] }, flat), solid = new THREE.Box3().setFromBufferAttribute(house.body.geometry.attributes.position);
near(solid.max.x - solid.min.x, WORKS.bunker.length, 0.55, 'bunker: length, with the hood over its slit'); near(solid.max.y - solid.min.y, WORKS.bunker.width, 0.2, 'bunker: width');
for (const [kind, by] of [['hedgehog', 0.3], ['tooth', 0.06]]) {
  const one = obstacles({ kind, places: [[0, 0, 0]] }, flat);
  near(size(one).x, WORKS[kind].length, by, `${kind}: length`); near(box(one).max.z, WORKS[kind].height, 0.1, `${kind}: height`);
}

// What a work shows follows from what it is told alone, whichever way one comes to it; flat is low.
for (const [work, states] of [[wall, [{ flat: 0.5, way: 1 }, { flat: 1, way: 1 }]], [wire, [{ flat: 1, way: 2 }, { flat: 1, way: 2, gaps: [[-1, 1]] }]], [house, [{ state: 'cracked', door: 1 }, { state: 'ruined' }]]]) {
  const was = seen(work);
  const once = states.map((s) => { work.show(s); return seen(work); });
  states.toReversed().forEach((s, i) => { work.show(s); assert.equal(seen(work), once[states.length - 1 - i], `${work.kind}: the same state looks the same`); });
  assert.ok(once.every((s) => s !== was)); work.show(); assert.equal(seen(work), was, `${work.kind}: whole again`);
}
wall.show({ flat: 1 }); assert.ok(box(wall).max.z < 0.5, 'a flattened wall is low');
wire.show({ flat: 1 }); assert.ok(box(wire).max.z < 0.45, 'flattened wire is low');
wire.show({ flat: 1, gaps: [[-1, 1]] }); assert.ok(box(wire).max.z > 0.8, 'wire stands beside its gap');
for (const kind of ['hedgehog', 'tooth']) for (let way = 0; way < 6.3; way += 0.7) {
  const o = obstacles({ kind, places: [[0, 0, 0.4], [4, 0, 1]] }, flat);
  o.show([{ k: 1, way, far: 2 }, null]); near(box(o).min.z, kind === 'tooth' ? -0.32 : -0.02, 0.08, `${kind}: rests on the ground`);
}

// The ground is opened over a trench, and nowhere else.
const land = new THREE.PlaneGeometry(80, 80, 10, 10), ditch = trench({ points: [[-8, 0], [0, 3], [8, 0]] }, flat), open = openGround(land, ditch.mouths), was = land.index.count;
const down = (g, x, y) => new THREE.Raycaster(new THREE.Vector3(x, y, 5), new THREE.Vector3(0, 0, -1)).intersectObject(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide })), false);
for (const [x, y] of [[-7.8, 0.1], [0, 3], [4, 1.5], [7.8, 0.6], [-4, 1.1]]) assert.equal(down(open, x, y).length, 0, `the ground is open at ${x}, ${y}`);
for (const [x, y] of [[-10.1, 0.3], [0.3, 6.1], [0.2, -1.3], [30.1, -20.3], [9.9, 0.2]]) assert.ok(down(open, x, y).length, `the ground is whole at ${x}, ${y}`);
assert.equal(land.index.count, was); assert.equal(openGround(land, []), land);
assert.ok(open.attributes.uv && open.attributes.normal && open.index.count / 3 < 6000);
const inside = down(ditch.root.getObjectByName('earth').geometry, 4 - ditch.root.position.x, 1.5 - ditch.root.position.y);
near(Math.min(...inside.map((h) => h.point.z)), TRENCH.floor - ditch.root.position.z, 0.01, 'the floor of the trench');

const count = (work) => { let n = 0; work.root.traverse((o) => { if (o.isMesh) n += (o.geometry.index || o.geometry.attributes.position).count / 3 * (o.isInstancedMesh ? o.count : 1); }); return Math.round(n); };
for (const [kind, { versions }] of Object.entries(WORKS)) { const n = count(workOf(kind, versions[0], {}, flat)); assert.ok(n < 16000, `${kind}: ${n} triangles`); console.log(kind, n, 'triangles'); }
