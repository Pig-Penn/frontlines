// node battle_wreck_check.mjs VIEWER SPECS RUN: what is left of a machine, by what happened to it, and the dirt on a live one.
// SPECS holds specs made from designs, RUN a battle in which machines are lost.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file, run] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
// The number plates are painted on a canvas, which Node has not got: one that takes everything.
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { Machine3D } = await load('battle', 'machines.js');
const { Replay, Ground } = await load('battle', 'replay.js');
const { Effects } = await load('battle', 'effects.js');
const { burnAt, burntFor, holeOf, lookAt } = await load('battle', 'wrecks.js');
const { grime, weatheredMaterial } = await load('battle', 'weather.js');
const specs = JSON.parse(readFileSync(file, 'utf8'));

const fighting = { parts: {}, crew: { gunner: 'ok', driver: 'ok' }, status: 'fighting', reason: '', fire: null, since: 0, turretOff: false };
const pose = { pos: [3, 2, 1], rot: [1, 0, 0, 0], turret: 0, gun: 0.02, left: 0, right: 0, steer: 0 };
let level = 0;
const flat = { ground: { height: () => level }, suspension: { sag: 0.4, travel: 0.4 } };
const LOST = {
  whole: {}, left: { status: 'abandoned', reason: 'one crew member left' }, knocked: { status: 'abandoned', parts: { breech: 'out' } },
  burnt: { status: 'abandoned', reason: 'fire', fire: 0 }, blown: { status: 'destroyed', turretOff: true },
};
const LOOKS = Object.keys(LOST);

// ---- what happened is read from the state ----------------------------------------------
{
  const look = (s, burn = 0) => lookAt({ ...fighting, ...s }, burn);
  assert.equal(look({}), 'whole');
  assert.equal(look({}, 0.9), 'whole', 'a machine that burns and fights on keeps its shape');
  assert.equal(look({ parts: { track_l: 'out' } }), 'whole', 'a broken track is no wreck');
  assert.equal(look({ status: 'abandoned', parts: { engine: 'damaged' } }), 'left');
  assert.equal(look({ status: 'abandoned', parts: { engine: 'out' } }), 'knocked');
  assert.equal(look({ status: 'abandoned', crew: { gunner: 'lost', driver: 'lost' } }), 'knocked');
  assert.equal(look({ status: 'abandoned', crew: { gunner: 'lost', driver: 'hurt' } }), 'left');
  assert.equal(look({ status: 'abandoned' }, 0.9), 'burnt');
  assert.equal(look({ status: 'destroyed' }, 0.9), 'blown');
  assert.equal(look({ status: 'abandoned', turretOff: true }), 'blown');
  const unit = { fires: [{ t: 10, end: 20 }, { t: 50, end: null }] };
  assert.deepEqual([5, 15, 30, 60].map((t) => burntFor(unit, fighting, t)), [0, 5, 10, 20]);
  let was = 0;
  for (let t = 0; t < 200; t += 1) { const now = burnAt(unit, fighting, t); assert.ok(now >= was && now <= 1, 'soot never goes away again'); was = now; }
  assert.ok(burnAt({}, { ...fighting, status: 'destroyed', since: 7 }, 7) > 0.5, 'black at once under the fireball');
}

// ---- every hull, turret and gun, in every look -----------------------------------------
/** All that is drawn of a machine: where, with what shapes, in what colours. */
const shapes = new Map();
function shapeOf(g) {
  if (!shapes.has(g)) { let h = 7; for (const v of g.attributes.position.array) { assert.ok(Number.isFinite(v)); h = (h * 31 + Math.round(v * 1e4)) | 0; } shapes.set(g, `${g.attributes.position.count}:${h}`); }
  return shapes.get(g);
}
function picture(m) {
  const out = [];
  const add = (o) => {
    if (!o.visible) return;                  // where something hidden is does not matter
    o.updateMatrix();
    const all = [...o.matrix.elements];
    if (o.isMesh) all.push(shapeOf(o.geometry), o.material.color.getHexString());
    if (o.isInstancedMesh) all.push(...o.instanceMatrix.array);
    if (o.isMesh && o.material.map) all.push(o.material.map.offset.y);
    out.push(all.join(' '));
  };
  m.root.traverseVisible(add);
  if (m.turret.parent !== m.root) m.turret.traverseVisible(add);
  for (const [k, { value }] of Object.entries(m.grime)) out.push(`${k} ${JSON.stringify(value)}`);
  return out.sort().join('\n');              // sorted: a turret put back is the last of its parent's children
}
const make = (spec, id = 'a1') => new Machine3D({ id, side: id[0], spec }, '#b5483a', flat);
const size = (g) => { g.computeBoundingBox(); return g.boundingBox; };
let marks = 0, torn = 0;
for (const [name, spec] of Object.entries(specs)) {
  const { hull, turret } = spec, fixed = hull.fixed, m = make(spec), field = new THREE.Group();
  level = pose.pos[2] - (hull.height / 2 - hull.hull_up + (hull.clearance ?? 0));          // it stands on its wheels
  field.add(m.root);
  const seen = new Map(), up = new THREE.Vector3(0, 0, 1);
  // The marks of half of the hits are there before it is lost, the others come after.
  const strike = (half) => {
    for (const box of ['hull', 'turret']) {
      const part = spec[box], mid = box === 'hull' ? [0, 0, hull.hull_up] : m.turretAt, dims = [part.length / 2, part.width / 2, part.height / 2];
      let i = 0;
      for (const [face, axis, end] of [['front', 0, 1], ['rear', 0, -1], ['left', 1, 1], ['right', 1, -1], ['top', 2, 1]]) {
        for (const u of [-0.9, -0.5, 0, 0.5, 0.9]) for (const v of [-0.6, 0.6]) {
          if (i++ % 2 !== half) continue;
          const p = [u, v]; p.splice(axis, 0, end);
          m.addMark({ box, face, result: 'through', t: 0 }, p.map((k, a) => k * dims[a] + mid[a]), 0);
          Object.assign(m.marks.at(-1), { box, face, u, v });
        }
      }
    }
  };
  strike(0);
  for (const look of [...LOOKS, 'whole']) {
    const state = { ...fighting, ...LOST[look] }, what = `${name}, ${look}`;
    // A turret blown off lies apart, so that nothing covers the hole it left.
    const flown = look === 'blown' ? { pos: new THREE.Vector3(3, 12, 1), rot: new THREE.Quaternion(1, 0, 0, 0) } : null;
    m.update(100, pose, state, 99, flown);
    if (look === 'knocked') strike(1);
    m.update(100, pose, state, 99, flown);
    assert.equal(m.look, look, what);
    field.updateMatrixWorld(true);
    const solid = [];
    field.traverse((o) => { if (o.isMesh && o.castShadow && o.visible && ![...m.crew.values()].includes(o)) { if (o.isInstancedMesh) o.computeBoundingSphere(); solid.push(o); } });
    for (const mark of m.marks) {
      const { mesh } = mark, at = `${what}: ${mark.box} ${mark.face} ${mark.u} ${mark.v}`;
      const ring = look === 'blown' && !fixed && mark.box === 'hull' && mark.face === 'top';
      if (!mesh.visible) { const off = m.riders.some((r) => r.mesh === mesh && /^(body|top)/.test(r.part) && m.wreck.hidden.has(r.part));         // with what it was on
        assert.ok(off || ring, `${at}: the mark is gone`); assert.ok(off || Math.hypot(mesh.position.x - turret.x, mesh.position.y) < holeOf(m) + 0.2, `${at}: hidden beside the hole`); torn += off; continue; }
      const p = mesh.getWorldPosition(new THREE.Vector3()), out = up.clone().applyQuaternion(mesh.getWorldQuaternion(new THREE.Quaternion()));
      const ray = new THREE.Raycaster(p.clone().addScaledVector(out, 0.35), out.clone().negate(), 0, 0.6), hits = ray.intersectObjects(solid, false);
      const off = Math.min(...hits.map((h) => Math.abs(h.distance - 0.35)));
      assert.ok(off < 0.12, `${at}: the mark is ${off.toFixed(2)} m from any surface`);
      marks += 1;
    }
    // Whose it was can still be read, and the number is on something.
    const numbers = [];
    field.traverse((o) => { if (o.isMesh && m.numbers.includes(o.material) && o.visible) numbers.push(o); });
    assert.ok(numbers.length > 0, `${what}: no number is left`);
    for (const o of numbers) {
      const p = o.getWorldPosition(new THREE.Vector3()), out = up.clone().applyQuaternion(o.getWorldQuaternion(new THREE.Quaternion()));
      const ray = new THREE.Raycaster(p.clone().addScaledVector(out, 0.1), out.clone().negate(), 0, 0.3);
      assert.ok(ray.intersectObjects(solid, false).length, `${what}: a number hangs in the air`);
    }
    const kept = seen.get(look), now = [...[m.body.geometry, m.top.geometry].map(shapeOf), m.gun.rotation.y.toFixed(3), m.grime.uDull.value].join('/');
    if (kept) assert.equal(now, kept, `${name}: whole again when one goes back in time`);
    seen.set(look, now);
    assert.equal(m.grime.uBurn.value > 0.7, look === 'burnt' || look === 'blown', `${what}: ${m.grime.uBurn.value} burnt`);
    // It has not grown: what is torn up stands out by a hand or two.
    const was = size(m.looks.get('whole').body), is = size(m.body.geometry);
    if (!fixed) for (const k of ['x', 'y', 'z']) assert.ok(is.max[k] < was.max[k] + 0.55 && is.min[k] > was.min[k] - 0.3, `${what}: larger along ${k}`);
    if (!fixed) {
      // Where the turret was one looks into the hull; with it on, on a roof.
      const down = new THREE.Raycaster(new THREE.Vector3(turret.x + 0.01, 0.012, 20).add(m.root.position), new THREE.Vector3(0, 0, -1)), z = down.intersectObject(m.body, false)[0].point.z - m.root.position.z;
      const deep = hull.hull_up + hull.height / 2 - z;
      assert.ok(look === 'blown' ? deep > 0.15 : deep < 0.05, `${what}: the ring is ${deep.toFixed(2)} m deep`);
    }
    if (m.tyres) assert.ok(m.tyres.every((w) => w.pivot.visible), `${what}: all wheels are on`);
    if (m.tyres) {
      // On rubber, on a flat or on its rims, a wheel stands on the same ground; the hull of a burnt car has come down with it.
      const foot = m.tyres.map((w) => new THREE.Box3().setFromObject(w.pivot, true).min.z), stand = seen.foot ||= foot, settled = pose.pos[2] - m.root.position.z;
      foot.forEach((z, i) => assert.ok(Math.abs(z - stand[i]) < 0.05, `${what}: wheel ${i} stands ${(z - stand[i]).toFixed(2)} m over where it stood`));
      const burnt = look === 'burnt' || look === 'blown';
      assert.ok(burnt ? settled > 0.1 && settled < 0.3 : look === 'knocked' ? settled > 0.03 && settled < 0.08 : settled === 0, `${what}: ${settled} m lower`);
    }
    if (m.tyres && look === 'knocked') assert.ok(m.tyres.some((w) => w.pivot.scale.z < 1), `${what}: no flat tyre`);
  }
  assert.equal(new Set([...seen.values()]).size, LOOKS.length, `${name}: two causes look the same`);
  // The gun sinks when it is knocked out, no lower than it can be laid.
  const gun = (look) => { m.update(100, pose, { ...fighting, ...LOST[look] }, 99, null); return m.gun.rotation.y; };
  assert.ok(gun('knocked') > gun('whole') + 0.05 && gun('knocked') <= 0.3, `${name}: how the gun hangs`);
  if (!fixed) {           // however the turret stands, the barrel lies on the roof and not in it
    const corners = m.roof.outline, over = (x, y) => { const s = corners.map(([x0, y0], i) => { const [x1, y1] = corners[(i + 1) % corners.length]; return (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0); }); return s.every((v) => v >= 0) || s.every((v) => v <= 0); };
    for (let yaw = 0; yaw < 6.28; yaw += 0.35) {
      m.update(100, { ...pose, turret: yaw }, { ...fighting, ...LOST.knocked }, 99, null);
      const p = new THREE.Vector3(), into = new THREE.Matrix4();
      m.root.updateMatrixWorld(true); into.copy(m.root.matrixWorld).invert().multiply(m.gun.matrixWorld);
      for (let x = 0.2; x < m.grime.uMuzzle.value - m.turretHalf[0] - m.turretAt[0]; x += 0.1) { p.set(x, 0, 0).applyMatrix4(into); if (over(p.x, p.y)) assert.ok(p.z > m.roof.z, `${name}: its gun goes into the hull at ${yaw.toFixed(2)}`); }
    }
  }
  // The open lid is joined to the cupola, and the shut one lies on it.
  if (m.hatch) {
    const cup = m.looks.get('whole').top.userData.parts.find((p) => p.name === 'cupola'), z = m.looks.get('whole').top.attributes.position;
    let rim = -9; for (let i = cup.from; i < cup.to; i++) rim = Math.max(rim, z.getZ(i));
    for (const look of ['whole', 'left', 'knocked', 'burnt']) {
      m.update(100, pose, { ...fighting, ...LOST[look] }, 99, null); m.hatch.updateMatrix();
      const box = new THREE.Box3().setFromBufferAttribute(m.hatch.geometry.clone().applyMatrix4(m.hatch.matrix).attributes.position), [x, y, , r] = cup.info.hole;
      assert.ok(box.min.z < rim && box.max.z > rim, `${name}, ${look}: the lid is ${(box.min.z - rim).toFixed(3)} m over the cupola`);
      assert.ok(box.max.x > x - r * 1.4 && box.min.x < x && Math.abs((box.min.y + box.max.y) / 2 - y) < 0.01, `${name}, ${look}: the lid is beside the cupola`);
    }
  }
  if (!fixed) assert.ok(gun('knocked') > gun('left') + 0.03, `${name}: a gun that was knocked out hangs lower than one that was left`);
  // One knocked out heels over to its lost track or wheel; one that was left does not.
  if (!fixed) {
    const part = (s) => (spec.hull.axles && m.tyres ? `wheel_${s}1` : `track_${s}`), roll = (state) => { m.update(100, pose, { ...fighting, ...state }, 99, null); return new THREE.Vector3(0, 1, 0).applyQuaternion(m.root.quaternion).z; };
    assert.equal(roll(LOST.left), 0); assert.equal(roll(LOST.blown), 0);
    assert.ok(roll({ status: 'abandoned', parts: { [part('l')]: 'out' } }) < -0.03 && roll({ status: 'abandoned', parts: { [part('r')]: 'out' } }) > 0.03, `${name} heels over the wrong way`);
  }

  // Hits all over the upper sides, some on a mudguard or a skirt: none hangs in the air when that is torn off.
  if (!fixed) for (const id of ['a1', 'b2', 'a4', 'b7']) {
    const other = make(spec, id), all = new THREE.Group();
    all.add(other.root);
    for (const [face, s] of [['left', 1], ['right', -1]]) for (let u = -0.98; u < 1; u += 0.07) for (const v of [-0.2, 0.2, 0.5, 0.8, 0.98]) other.addMark({ box: 'hull', face, result: 'through', t: 0 }, [u * hull.length / 2, s * hull.width / 2, hull.hull_up + v * hull.height / 2], 0);
    for (const s of [1, -1]) for (const u of [0.7, 0.8, 0.9, 0.98]) for (const v of [-0.5, -0.2, 0, 0.2, 0.5, 0.8]) for (const [face, end] of [['front', 1], ['rear', -1]]) other.addMark({ box: 'hull', face, result: 'through', t: 0 }, [end * hull.length / 2, s * u * hull.width / 2, hull.hull_up + v * hull.height / 2], 0);
    const lay = new Map();              // how far each was from a surface on the whole machine
    for (const look of ['whole', 'burnt', 'blown']) {
      other.update(100, pose, { ...fighting, ...LOST[look] }, 99, null); all.updateMatrixWorld(true);
      const solid = []; other.root.traverse((o) => { if (o.isMesh && o.castShadow && o.visible) { if (o.isInstancedMesh) o.computeBoundingSphere(); solid.push(o); } });
      for (const { mesh } of other.marks) {
        if (!mesh.visible) { torn += 1; continue; }
        const p = mesh.getWorldPosition(new THREE.Vector3()), out = up.clone().applyQuaternion(mesh.getWorldQuaternion(new THREE.Quaternion()));
        const hits = new THREE.Raycaster(p.clone().addScaledVector(out, 0.35), out.clone().negate(), 0, 0.6).intersectObjects(solid, false);
        const far = Math.min(...hits.map((h) => Math.abs(h.distance - 0.35)));
        if (look === 'whole') lay.set(mesh, far);
        else assert.ok(lay.get(mesh) > 0.1 || far < 0.13, `${name} as ${id}, ${look}: a mark at ${mesh.position.toArray().map((k) => k.toFixed(2))} hangs in the air`);
      }
    }
  }
  // Those who are lost lie where they are, however the gun has tipped over or the hull heels.
  if (m.crew.size) {
    const dead = { crew: Object.fromEntries(Object.keys(turret.inside).map((s) => [s, 'lost'])) }, low = (look, yaw) => {
      m.update(100, { ...pose, turret: yaw }, { ...fighting, ...LOST[look], ...dead }, 99, null); m.root.updateMatrixWorld(true);
      return [...m.crew].map(([seat, man]) => [seat, new THREE.Box3().setFromObject(man, true), new THREE.Vector3().setFromMatrixPosition(man.matrixWorld), new THREE.Box3().setFromObject(m.top, true)]);
    };
    for (const look of ['whole', 'left', 'knocked', 'burnt']) for (const yaw of [0, 0.5, -1.2]) {
      const where = low('whole', yaw);
      low(look, yaw).forEach(([seat, box, p, top], i) => {
        const what = `${name}, ${look}, turned ${yaw}: its ${seat}`;
        if (fixed) { assert.ok(p.distanceTo(where[i][2]) < 1e-6 && box.min.distanceTo(where[i][1].min) + box.max.distanceTo(where[i][1].max) < 1e-5, `${what} has moved`); assert.ok(box.min.z - level > -0.12, `${what} is ${(level - box.min.z).toFixed(2)} m in the ground`); }
        else assert.ok(box.min.z > top.min.z - 0.35 && box.min.x > top.min.x - 0.3 && box.max.x < top.max.x + 0.3, `${what} is not in the turret`);
      });
    }
  }
  // Soot from firing begins a little behind the muzzle as drawn, on every gun.
  {
    m.update(100, { ...pose, gun: 0 }, fighting, 99, null); m.root.updateMatrixWorld(true);
    const box = new THREE.Box3(); m.barrel.children.forEach((o) => box.expandByObject(o, true));
    assert.ok(Math.abs(box.max.x - m.root.position.x - m.grime.uMuzzle.value) < 0.01, `${name}: soot counts from ${m.grime.uMuzzle.value}, its muzzle is at ${box.max.x - m.root.position.x}`);
  }
  // Every painted surface reads this machine's own values.
  let bound = 0;
  field.traverse((o) => {
    if (!o.isMesh || o.material.customProgramCacheKey() !== 'weathered') return;
    const shader = { uniforms: {}, vertexShader: '', fragmentShader: '' };
    o.material.onBeforeCompile(shader); bound += 1;
    for (const k of Object.keys(m.grime)) assert.equal(shader.uniforms[k], m.grime[k], `${name}: ${k} is another machine's`);
  });
  assert.ok(bound > 3);
  if (m.hatch) {
    m.update(100, pose, { ...fighting, ...LOST.blown }, 99, { pos: new THREE.Vector3(3, 12, 1), rot: new THREE.Quaternion(1, 0, 0, 0) });
    assert.ok(!m.hatch.visible, `${name}: the lid stays on a turret that was blown off`);
  }

  // ---- the same moment is the same picture, whichever way one comes to it ----
  const unit = { id: 'b3', side: 'b', spec, fires: [{ t: 10, end: 14 }, { t: 20, end: null }] };
  const at = (t) => ({ ...fighting, fire: t >= 20 ? 20 : t >= 10 && t < 14 ? 10 : null,
    ...(t >= 90 ? { status: 'destroyed', turretOff: true, since: 90, parts: { breech: 'out', engine: 'out' } } : t >= 30 ? { status: 'abandoned', since: 30, parts: { engine: 'out' } } : {}) });
  const lies = { pos: new THREE.Vector3(9, 4, 0.5), rot: new THREE.Quaternion(1, 0, 0, 0) };
  const show = (machine, world, t) => {
    machine.update(t, { ...pose, pos: [t / 9, 1, 2], left: t, right: t * 0.9, gun: 0.03, turret: 0.4 }, at(t), t % 7, t >= 90 ? lies : null, false, { dirt: t / 150, wear: t / 200, powder: t / 300 });
    return picture(machine);
  };
  const place = () => { const machine = new Machine3D(unit, '#3a6ea5', flat), world = new THREE.Group(); world.add(machine.root); machine.addMark({ box: 'turret', face: 'left', result: 'through', t: 25 }, [turret.x, 9, m.turretAt[2]], 0); return [machine, world]; };
  const times = [0, 9.9, 12, 19, 25, 30.1, 30.4, 30.8, 33, 60, 89.9, 90, 91.5, 120], [one, two] = [place(), place()];
  const first = new Map(times.map((t) => [t, show(...one, t)]));
  assert.equal(new Set(first.values()).size, times.length, `${name}: something changes all the time`);
  for (const t of [120, 30.4, 91.5, 0, 90, 33, 89.9, 25, 60, 12, 30.1, 9.9, 30.8, 19]) {
    assert.equal(show(...one, t), first.get(t), `${name} at ${t}, back and forth`);
    assert.equal(show(...two, t), first.get(t), `${name} at ${t}, never seen before`);
  }
}

// ---- dirt and wear on live machines ------------------------------------------------------
{
  // It draws the numbers it is given, and nothing of them when it is new, whatever its own number is.
  const spec = Object.values(specs)[0], ids = ['a1', 'a2', 'a3', 'b1', 'b2', 'b3'];
  const values = (id, use, hits = 0) => {
    const m = make(spec, id);
    for (let i = 0; i < hits; i++) m.addMark({ box: i % 2 ? 'hull' : 'turret', face: 'left', result: 'stopped', t: i }, [i * 0.1, 9, m.turretAt[2] * (1 - i % 2)], 0);
    m.update(5, pose, fighting, 99, null, false, use);
    return m;
  };
  for (const id of ids) {
    const g = values(id).grime;
    assert.deepEqual([g.uMud, g.uWear, g.uPowder, g.uBurn, g.uDull].map((u) => u.value), [0, 0, 0, 0, 0], `${id} is new`);
    assert.ok(g.uScar.value.every((v) => v.w === 0));
    const h = values(id, { dirt: 0.3, wear: 0.6, powder: 0.9 }).grime;
    assert.deepEqual([h.uMud, h.uWear, h.uPowder].map((u) => u.value), [0.3, 0.6, 0.9], 'how much does not hang on its number');
  }
  assert.equal(new Set(ids.map((id) => values(id).grime.uSeed.value)).size, ids.length, 'the dirt sits elsewhere on each');
  // The paint is chipped where the marks are, on the hull and on the turret: at most eight, and only those there already.
  const hit = values('a1', undefined, 12), scars = hit.grime.uScar.value;
  hit.marks.slice(0, 6).forEach(({ mesh }, i) => {
    const [x, y, z] = i % 2 ? [0, 0, 0] : hit.turretAt, p = mesh.position;
    assert.ok(scars[i].w * (i % 2 ? 1 : -1) > 0.2 && Math.hypot(scars[i].x - p.x - x, scars[i].y - p.y - y, scars[i].z - p.z - z) < 1e-6, `scar ${i}`);
  });
  assert.ok(scars[6].w === 0 && scars.length === 8);
  hit.update(50, pose, fighting, 99, null); assert.ok(scars.every((v) => v.w !== 0));
  hit.update(-1, pose, fighting, 99, null); assert.ok(scars.every((v) => v.w === 0));
  assert.ok(hit.grime.uMuzzle.value > spec.turret.length / 2 + 0.5, 'the muzzle is at the end of the barrel');
  // The shader fits the library's own, and every value it reads is there.
  const uniforms = grime(), { vertexShader, fragmentShader } = THREE.ShaderLib.physical, shader = { uniforms: {}, vertexShader, fragmentShader };
  weatheredMaterial(uniforms).onBeforeCompile(shader);
  for (const word of ['vEdge = edges', 'ofTurret']) assert.ok(shader.vertexShader.includes(word), word);
  for (const word of ['float gNoise', 'max(uBurn, stained) > 0.0', 'roughnessFactor = mix', 'metalnessFactor *=']) assert.ok(shader.fragmentShader.includes(word), word);
  const read = new Set((shader.vertexShader + shader.fragmentShader).match(/\bu[A-Z]\w+/g));
  for (const u of read) assert.ok(u in shader.uniforms, `${u} is read and never set`);
  for (const text of [shader.vertexShader, shader.fragmentShader]) {
    const told = (text.match(/^uniform [^;]+;.*$/gm) || []).join(' ');
    for (const u of new Set(text.match(/\bu[A-Z]\w+/g))) assert.ok(new RegExp(`\\b${u}\\b`).test(told), `${u} is not declared`);
  }
  for (const u of Object.keys(uniforms)) assert.ok(read.has(u), `${u} is set and never read`);
}

// ---- a real battle, its turrets thrown by the effects --------------------------------------
{
  const read = (...name) => JSON.parse(readFileSync(join(run, ...name), 'utf8'));
  const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), ground = new Ground(read('arena.json'));
  for (const n of readdirSync(join(run, 'rounds')).sort()) replay.addRound(read('rounds', n));
  const world = () => {
    const scene = new THREE.Scene(), machines = new Map([...replay.units.values()].map((u) => [u.id, new Machine3D(u, '#3a6ea5', { ground, suspension: replay.parts.suspension })]));
    for (const u of replay.units.values()) {
      scene.add(machines.get(u.id).root);
      for (const hit of u.hits) machines.get(u.id).addMark(hit, replay.toHull(u.id, hit.t, hit.pos), replay.pose(u.id, hit.t).turret);
    }
    const effects = new Effects(scene, replay, ground, machines);
    effects.sync();
    const use = {};
    return (t) => [...machines].map(([id, m]) => { m.update(t, replay.pose(id, t), replay.condition(id, t), 99, effects.flight(id, t), false, replay.use(id, t, use)); return picture(m); }).join('\n');
  };
  const [one, two] = [world(), world()], times = Array.from({ length: 12 }, (_, i) => replay.end * (i + 0.5) / 12), first = times.map(one), looks = new Set();
  for (const i of [11, 3, 8, 0, 6, 10, 1, 9, 5, 2, 7, 4]) { assert.equal(one(times[i]), first[i], `the battle at ${times[i]}`); assert.equal(two(times[i]), first[i], `the battle at ${times[i]}, come to at once`); }
  for (const u of replay.units.values()) {
    let sum = 0;
    for (let i = 1; i < u.count; i++) { const o = i * 9; sum += Math.hypot(u.frames[o] - u.frames[o - 9], u.frames[o + 1] - u.frames[o - 8]); }
    const way = u.run[u.count - 1], new_ = replay.use(u.id, 0), used = replay.use(u.id, replay.end);
    assert.ok(way <= sum + 0.5 && way >= sum * 0.9 - 1, `${u.id} has gone ${way.toFixed(0)} m, by its places ${sum.toFixed(0)}`);
    assert.deepEqual(new_, { dirt: 0, wear: 0, powder: 0 }, `${u.id} is not new when the battle starts`);
    assert.ok(way < 40 ? used.dirt < 0.12 : way < 300 || used.dirt > 0.55, `${u.id} is ${used.dirt} dirty after ${way} m`);
    assert.equal(used.powder > 0, u.shots.length > 0); assert.ok(u.hits.length < 3 || used.wear > 0.3, `${u.id}: ${used.wear} worn by ${u.hits.length} hits`);
    let was = new_;
    for (let t = 0; t <= replay.end; t += 1.7) { const now = replay.use(u.id, t); for (const k in now) assert.ok(now[k] >= was[k] && now[k] <= 1, `${u.id}: ${k} at ${t}`); was = now; }
    looks.add(lookAt(replay.condition(u.id, replay.end), burnAt(u, replay.condition(u.id, replay.end), replay.end)));
  }
  // What wears paint: bullets at it, blasts and explosions near by, not those far off; nothing else.
  {
    const some = [...replay.units.keys()], [me, other] = [some[0], some.at(-1)], after = (...events) => {
      const r = new Replay(read('run.json'), read('forces.json'), read('parts.json')), first = read('rounds', readdirSync(join(run, 'rounds')).sort()[0]);
      const at = [...r.units.values()].map((u) => u.start), poses = first.frames.poses.map(() => first.frames.ids.flatMap((id) => { const p = [...r.units.get(id).start]; if (id === other) p[0] = r.units.get(me).start[0] + 4, p[1] = r.units.get(me).start[1]; return p; }));
      r.addRound({ ...first, events: events.map((e) => ({ t: 2, ...e })), frames: { ...first.frames, poses }, state: {} }); void at;
      return r.use(me, 3);
    };
    const [x, y] = replay.units.get(me).start, shot = (ammo) => ({ type: 'shot', t: 1, shell: 1, unit: other, ammo, pos: [x + 99, y, 1], vel: [-9, 0, 0] }), lands = (d) => ({ type: 'impact', shell: 1, pos: [x + d, y, 0], what: 'ground' });
    assert.deepEqual(after(), { dirt: 0, wear: 0, powder: 0 });
    const near = [after({ type: 'burst', unit: other, with: 'mg', at: me, pos: [0, 0, 1], to: [x, y, 1] }), after(shot('he'), lands(3)), after(shot('he'), lands(8)), after({ type: 'explode', unit: other })].map((u) => u.wear);
    assert.ok(near.every((w) => w > 0 && w < 0.3) && near[1] > near[2], `${near}`);
    assert.deepEqual([after(shot('he'), lands(12)), after(shot('ap'), lands(3))].map((u) => u.wear), [0, 0]);
    assert.ok(after({ type: 'shot', shell: 1, unit: me, ammo: 'ap', pos: [x, y, 1], vel: [9, 0, 0] }).powder > 0.1);
    assert.ok(after({ type: 'shot', shell: 1, unit: me, ammo: 'ap', pos: [x, y, 1], vel: [9, 0, 0] }).wear > 0, 'its own shots wear it a little');
  }
  // Backwards is also a way driven.
  const back = new Replay(read('run.json'), read('forces.json'), read('parts.json')), round = read('rounds', readdirSync(join(run, 'rounds')).sort()[0]), ahead = new Replay(read('run.json'), read('forces.json'), read('parts.json'));
  ahead.addRound(round); back.addRound({ ...round, events: [], frames: { ...round.frames, poses: [...round.frames.poses].reverse() } });
  for (const u of ahead.units.values()) {
    const ways = [ahead, back].map((r) => r.units.get(u.id).run[u.count - 1]);
    assert.ok(Math.abs(ways[0] - ways[1]) < 1, `${u.id}: ${ways} m forwards and backwards`);
  }
  assert.ok(looks.has('blown') && looks.has('whole'), `the battle left ${[...looks]}`);
}
// The page hands each machine its own use.
assert.match(readFileSync(join(viewer, 'battle', 'main.js'), 'utf8'), /\bm\.update\(t, .*replay\.use\(id, t, this\.use\)\);/, 'main.js does not pass on how much a machine has been used');
console.log(`ok ${marks} marks, ${torn} gone with what they were on`);
