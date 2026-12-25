// node battle_fields_check.mjs VIEWER: the field works, planes and boats, drawn but not in the game yet.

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

// ---- planes ---------------------------------------------------------------------------
globalThis.document = { createElement: () => ({ getContext: () => new Proxy({}, { get: () => () => ({}), set: () => true }) }) };
const { PLANES, Plane3D, storeMesh } = await load('battle', 'planes.js');
const RED = '#b5483a', level = (up) => ({ pos: [0, 0, up], rot: [1, 0, 0, 0] });
/** All that can be seen of a thing: where each mesh is, how much of it is drawn, and its colour of fire. */
function shown(thing) {
  const out = []; thing.root.updateMatrixWorld(true);
  const walk = (o) => { if (!o.visible) return; if (o.isMesh) out.push(...o.matrixWorld.elements.map((v) => Math.round(v * 1e6)), o.geometry.drawRange.count === Infinity ? -1 : o.geometry.drawRange.count); o.children.forEach(walk); };
  walk(thing.root); return JSON.stringify([out, thing.grime.uBurn.value, thing.grime.uWear.value]);
}
const seenOf = (root) => { const list = []; root.updateMatrixWorld(true); const walk = (o) => { if (!o.visible || (o.name === 'blur')) return; if (o.isMesh) list.push(o); o.children.forEach(walk); }; walk(root); return list; };
/** The box round what is seen of a thing, without its aerial. */
function boxSeen(root) {
  const b = new THREE.Box3(), p = new THREE.Vector3();
  for (const o of seenOf(root)) { const at = o.geometry.attributes.position, gone = (o.geometry.userData.parts || []).filter((q) => q.name === 'aerial'); for (let i = 0; i < Math.min(at.count, o.geometry.drawRange.count); i++) { if (gone.some((q) => i >= q.from && i < q.to)) continue; p.fromBufferAttribute(at, i).applyMatrix4(o.matrixWorld); assert.ok(Number.isFinite(p.x + p.y + p.z)); b.expandByPoint(p); } }
  return b;
}
const triangles = (root) => Math.round(seenOf(root).reduce((n, o) => n + o.geometry.attributes.position.count / 3, 0));
/** The heights of the rear edges of what turns, by kind and side. */
const edges = (p, kind, side, axis = 'z') => { p.root.updateMatrixWorld(true); const s = p.surfaces.find((q) => q.kind === kind && q.side === side), at = s.mesh.geometry.attributes.position, v = new THREE.Vector3(); let best = null; for (let i = 0; i < at.count; i++) { v.fromBufferAttribute(at, i).applyMatrix4(s.mesh.matrixWorld); if (!best || v.x < best.x) best = v.clone(); } return best[axis]; };

for (const [kind, size] of Object.entries(PLANES)) for (const version of size.versions) {
  const p = new Plane3D(kind, RED, { version }), what = `${kind}, ${version}`, still = level(size.up), box = boxSeen(p.root), long = box.getSize(new THREE.Vector3());
  near(long.x, size.length, 0.12, `${what}: length`); near(long.y, size.width, 0.06, `${what}: span`); near(box.min.y, -box.max.y, 0.06, `${what}: the same on both sides`);
  p.update({ ...still, spin: 1 }); near(boxSeen(p.root).min.z, 0, 0.05, `${what}: rests on the ground`); near(boxSeen(p.root).max.z, size.height, 0.1, `${what}: height`);
  const n = triangles(p.root); assert.ok(n < 30000, `${what}: ${n} triangles`); console.log(what, n, 'triangles');
  // What it does follows from what it is told alone.
  const states = [[{ ...still, spin: 1, prop: 2, aileron: 1, elevator: 1, rudder: 1, flaps: 1, rear: 0.5, rearUp: 0.3 }, {}], [still, { stores: 1, holes: 0.5, tips: 'left' }], [still, { stores: 0, holes: 1, tips: 'both', bent: true, burn: 1, crew: false, wear: 1 }]];
  p.update(still); const was = shown(p), once = states.map((s) => { p.update(...s); return shown(p); });
  assert.equal(new Set([was, ...once]).size, 4); states.toReversed().forEach((s, i) => { p.update(...s); assert.equal(shown(p), once[2 - i], what); }); p.update(still); assert.equal(shown(p), was);
  // Which way its controls go.
  const rest = { l: edges(p, 'aileron', 1), r: edges(p, 'aileron', -1), e: edges(p, 'elevator', 1), f: edges(p, 'flap', 1), y: edges(p, 'rudder', 1, 'y') };
  p.update({ ...still, aileron: 1, elevator: 1, rudder: 1, flaps: 1 });
  assert.ok(edges(p, 'aileron', 1) < rest.l - 0.05 && edges(p, 'aileron', -1) > rest.r + 0.05, `${what}: to roll right the left aileron goes down`);
  assert.ok(edges(p, 'elevator', 1) > rest.e + 0.1 && edges(p, 'flap', 1) < rest.f - 0.1 && edges(p, 'rudder', 1, 'y') > rest.y + 0.1, `${what}: elevator, flap and rudder`);
  // Bombs go one by one, a lost tip makes it narrower, and its points are where they should be.
  for (let k = p.stores.length; k >= 0; k--) { p.update(still, { stores: k }); assert.equal(p.stores.filter((s) => s.mesh.visible).length, k); }
  p.update(still, { tips: 'left' }); const cut = boxSeen(p.root); assert.ok(cut.max.y < size.width / 2 - 0.6 && cut.min.y < -size.width / 2 + 0.06, `${what}: the left tip is gone`);
  p.update(still, { holes: 1 }); assert.ok(p.holes.ends.every((e, i, all) => !i || e > all[i - 1]), `${what}: every shot hits it`);
  p.update({ pos: [10, 20, 30], rot: [Math.SQRT1_2, 0, 0, Math.SQRT1_2] });
  for (const [name, [x, y, z]] of Object.entries(p.size.points)) assert.ok(p.at(name).distanceTo(new THREE.Vector3(10 - y, 20 + x, 30 + z)) < 1e-6, `${what}: ${name}`);
}
for (const kind of ['bomb', 'small bomb', 'rocket']) { const b = new THREE.Box3().setFromObject(storeMesh(kind)); assert.ok(b.max.x > 0.4 && b.min.x < -0.4 && b.max.y < 0.3); }
