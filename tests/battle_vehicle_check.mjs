// node battle_vehicle_check.mjs VIEWER GUNS.json: the vehicles that are drawn but
// not in the game (vehicles.js), and field guns on tow. GUNS has a design of each.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, guns] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { SIZES, Vehicle3D } = await load('battle', 'vehicles.js');
const { TowedGun3D } = await load('battle', 'towed.js');

const p = new THREE.Vector3(), step = new THREE.Matrix4();
/** The box round what is drawn, without what `skip` names; every number of it must be one. */
function boxOf(root, skip = () => false) {
  const box = new THREE.Box3();
  let triangles = 0;
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || skip(o)) return;
    const g = o.geometry, at = g.attributes.position, gone = (g.userData.parts || []).filter((part) => part.name === 'aerial');
    for (const a of Object.values(g.attributes)) for (const v of a.array) if (!Number.isFinite(v)) assert.fail(`${o.name || 'a mesh'} has ${v}`);
    for (let n = 0; n < (o.isInstancedMesh ? o.count : 1); n++) {
      if (o.isInstancedMesh) o.getMatrixAt(n, step); else step.identity();
      step.premultiply(o.matrixWorld);
      for (let i = 0; i < at.count; i++) if (!gone.some((part) => i >= part.from && i < part.to)) box.expandByPoint(p.fromBufferAttribute(at, i).applyMatrix4(step));
      triangles += (g.index ? g.index.count : at.count) / 3;
    }
  });
  return { box, triangles };
}
const isOf = (group) => (o) => { for (let q = o; q; q = q.parent) if (q === group) return true; return false; };
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a.toFixed(3)}, not ${b}`);
const pose = (up, more = {}) => ({ pos: [0, 0, up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0, ...more });

const told = [];
for (const [kind, size] of Object.entries(SIZES)) {
  for (const version of size.versions) {
    for (const color of ['#b5483a', '#3a6ea5']) {
      const v = new Vehicle3D(kind, color, { version, id: color === '#b5483a' ? 'a1' : 'b2' }), what = `${kind}, ${version}`;
      v.update(pose(size.up), { dirt: 1, wear: 1, powder: 1 });
      const gun = isOf(v.turret), { box } = boxOf(v.root, (o) => o.name === 'man' || (size.gun && gun(o))), { triangles } = boxOf(v.root);
      near(box.min.z, 0, 0.02, `${what}: its lowest point is on the ground`);
      near(box.max.x - box.min.x, size.length, 0.06, `${what}: length`);
      near(box.max.y - box.min.y, size.width, 0.06, `${what}: width`);
      near(box.max.z, size.heights?.[version] ?? size.height, 0.06, `${what}: height`);
      assert.ok(size.hook[0] > box.min.x - 0.05 && size.hook[0] < 0, `${what}: the hook is at its rear`);
      const seats = size.seats.filter((s) => !s.only || s.only === version);
      assert.equal(v.crew.size, seats.length);
      for (const [who, man] of v.crew) {
        const { box: his } = boxOf(man);
        assert.ok(his.min.z > 0.05 && his.max.z > (size.gun ? 1.45 : 1.2) && his.max.x < box.max.x && his.min.x > box.min.x, `${what}: its ${who} is not in his place`);
      }
      assert.ok([...v.grime.uScar.value, ...v.grime.uOpen.value, v.grime.uLid.value].every((spot) => spot.w === 0), `${what}: a new one has no marks of hits or fire`);
      for (const key of ['uMud', 'uWear', 'uPowder']) assert.equal(v.grime[key].value, 1);
      if (color === '#b5483a') told.push(`${what} ${triangles}`);
      // Wheels turn and steer, tracks roll, and coming back gives the same picture.
      const seen = () => { const out = []; v.root.updateMatrixWorld(true); v.root.traverse((o) => { out.push(...o.matrixWorld.elements); if (o.isInstancedMesh) out.push(...o.instanceMatrix.array); }); return JSON.stringify(out); };
      const before = seen();
      v.update(pose(size.up, { left: 0.9, right: 0.7, steer: 0.4 }));
      assert.notEqual(seen(), before, `${what}: nothing rolls`);
      if (size.wheels) {
        const [first, second] = v.axles, [l, r] = first.wheels;
        assert.ok(l.pivot.rotation.z > r.pivot.rotation.z && r.pivot.rotation.z > 0.3 && second.wheels[0].pivot.rotation.z === 0, `${what}: the front wheels steer, the inner one more`);
        near(l.mesh.rotation.y * size.wheels.r, 0.9, 1e-9, `${what}: a wheel rolls as far as it goes`);
      } else assert.ok(v.belts[0].material.map.offset.y > 0, `${what}: its tracks run`);
      v.update(pose(size.up));
      assert.equal(seen(), before, `${what}: not the same again`);
    }
  }
  // Wheels follow the ground as far as their springs let them.
  if (size.wheels) {
    const v = new Vehicle3D(kind, '#b5483a', { land: { ground: { height: (x, y) => (y > 0 ? 0.05 : 0) } } }), [l, r] = v.axles[0].wheels, at = new THREE.Vector3();
    v.root.updateMatrixWorld(true);
    near(l.mesh.getWorldPosition(at).z - size.wheels.r, 0.05, 0.005, `${kind}: its left wheel is on the bank`);
    near(r.mesh.getWorldPosition(at).z - size.wheels.r, 0, 0.005, `${kind}: its right wheel is on the ground`);
  }
  if (size.gun) {
    const v = new Vehicle3D(kind, '#b5483a'), most = size.gun.traverse * Math.PI / 180;
    v.update(pose(size.up, { turret: 2, gun: 1 }));
    near(v.turret.rotation.z, most, 1e-9, `${kind}: how far its gun turns`);
    near(-v.gun.rotation.y, size.gun.elevation[1] * Math.PI / 180, 1e-9, `${kind}: how far its gun rises`);
  }
}

for (const [name, spec] of Object.entries(JSON.parse(readFileSync(guns, 'utf8')))) {
  for (const turn of [0, 0.5, -0.5]) {
    const v = new Vehicle3D('prime_mover', '#3a6ea5'), gun = new TowedGun3D(spec, '#3a6ea5'), size = SIZES.prime_mover;
    v.tow(gun, turn);
    v.update(pose(size.up, { left: 2, right: 2 }), { dirt: 0.5, wear: 0.2, powder: 0 });
    const { box, triangles } = boxOf(gun.root), what = `the ${name} on tow, turned ${turn}`;
    near(box.min.z, 0, 0.03, `${what}: stands on the ground`);
    for (const { wheels, r } of gun.axles) for (const { mesh } of wheels) near(mesh.getWorldPosition(p).z, r, 1e-6, `${what}: a wheel`);
    assert.ok(gun.axles[0].wheels[0].mesh.rotation.y !== 0 && gun.grime.uMud.value === 0.5, `${what}: rolls and gets dirty`);
    // The eye of its drawbar is on the hook.
    const eye = gun.heavy ? gun.bar.localToWorld(new THREE.Vector3(-gun.reach, 0, 0)) : gun.bed.localToWorld(new THREE.Vector3(gun.eye[0], 0, gun.eye[1]));
    const hook = v.frame.localToWorld(new THREE.Vector3(size.hook[0], 0, size.hook[1]));
    assert.ok(eye.distanceTo(hook) < 1e-6, `${what}: its eye is ${eye.distanceTo(hook).toFixed(3)} m from the hook`);
    if (!turn) {
      assert.ok(box.max.x < size.hook[0] + 0.12, `${what}: runs into the tractor`);
      told.push(`${name} on tow ${triangles}`);
    }
  }
}
console.log(`ok; triangles: ${told.join(', ')}`);
