// node battle_body_check.mjs VIEWER SPECS: tanks and field guns as they are drawn.
// A hit mark must lie on the drawn body: something drawn right behind it, and the
// mark not buried under the thing it marks. SPECS holds specs made from designs.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
// The number plates are painted on a canvas, which Node has not got: one that takes everything.
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { Machine3D, coaxAt } = await load('battle', 'machines.js');
const specs = JSON.parse(readFileSync(file, 'utf8'));

const state = { parts: {}, crew: {}, status: 'fighting', fire: null, since: 0 };
const pose = { pos: [0, 0, 0], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 };
let marks = 0;
for (const [name, spec] of Object.entries(specs)) {
  const m = new Machine3D({ id: 'a1', side: 'a', spec }, '#b5483a');
  m.update(1, pose, state, 99, null);
  m.root.updateMatrixWorld(true);
  const { hull, turret } = spec, fixed = hull.fixed;
  // What is drawn solid: not the men, the numbers, the handle or the marks.
  const solid = [];
  m.root.traverse((o) => { if (o.isMesh && o.castShadow && ![...m.crew.values()].includes(o)) solid.push(o); });
  for (const box of ['hull', 'turret']) {
    const part = spec[box], half = [part.length / 2, part.width / 2, part.height / 2];
    const middle = box === 'hull' ? [0, 0, hull.hull_up] : m.turretAt;
    for (const [face, axis, end] of [['front', 0, 1], ['rear', 0, -1], ['left', 1, 1], ['right', 1, -1], ['top', 2, 1]]) {
      // The sides of a tank's hull below its fenders are behind the tracks: no mark there is seen.
      for (const u of [-0.95, -0.6, -0.2, 0.2, 0.6, 0.95]) for (const v of [-0.9, -0.3, 0.3, 0.9]) {
        const p = [u, v];
        p.splice(axis, 0, end);
        const before = m.marks.length;
        m.addMark({ box, face, result: 'through', t: 0 }, p.map((k, i) => k * half[i] + middle[i]), 0);
        assert.equal(m.marks.length, before + 1);
        const { mesh } = m.marks.at(-1);
        mesh.updateWorldMatrix(true, false);
        const at = mesh.getWorldPosition(new THREE.Vector3()), out = new THREE.Vector3(0, 0, 1).applyQuaternion(mesh.quaternion);
        const ray = new THREE.Raycaster(at.clone().addScaledVector(out, 0.35), out.clone().negate(), 0, 0.6);
        const hit = ray.intersectObjects(solid, false)[0], what = `${name}: ${box} ${face} ${u} ${v}`;
        assert.ok(hit, `${what}: nothing drawn behind the mark`);
        assert.ok(hit.distance < 0.5, `${what}: the mark hangs ${(hit.distance - 0.35).toFixed(2)} m off the body`);
        marks += 1;
      }
    }
  }
  if (!fixed) {
    const [ahead, aside] = coaxAt(spec);
    assert.ok(ahead > turret.length / 2 && Math.abs(aside) < turret.width / 2, `${name}: the machine gun is on the turret's front`);
  }
  // A turret thrown off takes its marks with it, and its men are gone.
  const world = new THREE.Group();
  world.add(m.root);
  m.update(2, pose, { ...state, status: 'destroyed' }, 99, { pos: new THREE.Vector3(5, 0, 1), rot: new THREE.Quaternion() });
  assert.equal(m.turret.parent, world, `${name}: the turret is off`);
  assert.ok([...m.crew.values()].every((man) => !man.visible), `${name}: nobody is left on it`);
  m.update(1, pose, state, 99, null);
  assert.equal(m.turret.parent, m.root);
  // Every man has a figure in every condition.
  for (const [seat, man] of m.crew) {
    for (const [crew, since, ducking] of [['ok', 0.1, false], ['ok', 2, false], ['ok', spec.gun.reload * 0.7, false], ['hurt', 99, true], ['lost', 99, false]]) {
      m.update(3, pose, { ...state, crew: { [seat]: crew } }, since, null, ducking);
      assert.ok(man.visible && man.geometry.attributes.position.count > 100, `${name}: ${seat} ${crew}`);
    }
  }
}
console.log(`ok ${marks} marks`);
