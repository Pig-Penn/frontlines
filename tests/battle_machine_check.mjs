// node battle_machine_check.mjs VIEWER RUN: cars as they are drawn. A hit mark must
// lie on the drawn body, and the wheels must follow the ground. RUN has both cars.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, run] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
// The number plates are painted on a canvas, which Node has not got: one that takes everything.
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { Machine3D } = await load('battle', 'machines.js');
const { Replay } = await load('battle', 'replay.js');
const read = (name) => JSON.parse(readFileSync(join(run, name), 'utf8'));
const parts = read('parts.json'), replay = new Replay(read('run.json'), read('forces.json'), parts);

const kinds = new Map([...replay.units.values()].filter((u) => u.spec.hull.axles).map((u) => [u.spec.hull.axles.length, u]));
assert.deepEqual([...kinds.keys()].sort(), [2, 3], 'the battle has both cars');
const flat = { height: () => 0 }, state = { parts: {}, crew: {}, status: 'fighting', fire: null, since: 0 };
let marks = 0;
for (const [axles, unit] of kinds) {
  const m = new Machine3D(unit, '#b5483a', { ground: flat, suspension: parts.suspension }), { hull } = unit.spec;
  const half = [hull.length / 2, hull.width / 2, hull.height / 2];
  const drawn = m.root.children.filter((c) => c.isMesh && c.castShadow);      // the body: no turret, number or handle
  m.root.updateMatrixWorld(true);
  for (const [face, axis, end] of [['front', 0, 1], ['rear', 0, -1], ['left', 1, 1], ['right', 1, -1], ['top', 2, 1]]) {
    for (const u of [-0.95, -0.6, -0.2, 0.2, 0.6, 0.95]) for (const v of [-0.9, -0.3, 0.3, 0.9]) {
      const p = [u, v];
      p.splice(axis, 0, end);
      const before = m.marks.length;
      m.addMark({ box: 'hull', face, result: 'through', t: 0 }, [p[0] * half[0], p[1] * half[1], p[2] * half[2] + hull.hull_up], 0);
      assert.equal(m.marks.length, before + 1);
      const { mesh } = m.marks.at(-1), out = new THREE.Vector3(0, 0, 1).applyQuaternion(mesh.quaternion);
      const ray = new THREE.Raycaster(mesh.position.clone().addScaledVector(out, 0.35), out.clone().negate(), 0, 0.6);
      const hit = ray.intersectObjects(drawn, false)[0], what = `${axles} axles, ${face} ${u} ${v}`;
      assert.ok(hit, `${what}: nothing drawn behind the mark`);
      assert.ok(hit.distance < 0.5, `${what}: the mark hangs ${(hit.distance - 0.35).toFixed(2)} m off the body`);
      marks += 1;
    }
  }

  const rest = -m.shape.floor, tyre = m.tyres[0], show = (z, broken = {}) => {
    m.update(1, { pos: [0, 0, z], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 }, { ...state, parts: broken }, 9, null);
    return tyre.pivot.position.z + z - tyre.r;                                 // the bottom of the tyre
  };
  for (const z of [rest, rest + 0.08, rest - 0.08]) assert.ok(Math.abs(show(z)) < 1e-6, `${axles} axles: the wheel is on the ground at ${z}`);
  assert.ok(show(rest + 2) > 1, 'a car in the air has its wheels in the air');
  show(rest, { [tyre.part]: 'out' });
  assert.ok(!tyre.pivot.visible && m.tyres[1].pivot.visible && tyre.link.visible, 'a lost wheel leaves its arm');
}
console.log(`ok ${marks} marks`);
