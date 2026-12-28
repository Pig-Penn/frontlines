// node battle_vehicle_check.mjs VIEWER GUNS.json [KIND...]: the vehicles that are drawn but
// not in the game (vehicles.js), and field guns on tow. GUNS has a design of each.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, guns, ...only] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
// Every solid a kit is given is remembered, so that one that touches nothing can be found.
const { Kit } = await load('battle', 'shapes.js');
const { add, merge, geometry } = Kit.prototype, solids = new WeakMap();
for (const [name, old] of [['add', add], ['merge', merge]]) {
  Kit.prototype[name] = function (...args) {
    const from = this.pos.length, out = old.apply(this, args), box = new THREE.Box3();
    for (let i = from; i < this.pos.length; i += 3) box.expandByPoint(new THREE.Vector3().fromArray(this.pos, i));
    (this.solids ||= []).push(box);
    return out;
  };
}
Kit.prototype.geometry = function (...args) { const g = geometry.apply(this, args); solids.set(g, this.solids || []); return g; };
const { SIZES, Vehicle3D, sizeOf } = await load('battle', 'vehicles.js');
const { LINK } = await load('battle', 'tanks.js');
const { Team3D } = await load('battle', 'teams.js');
const { TowedGun3D } = await load('battle', 'towed.js');

const p = new THREE.Vector3(), step = new THREE.Matrix4();
/** The box round what is drawn, without what `skip` names; every number of it must be one. */
function boxOf(root, skip = () => false) {
  const box = new THREE.Box3();
  let triangles = 0;
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || skip(o)) return;
    const g = o.geometry, at = g.attributes.position, gone = (g.userData.parts || []).filter((part) => ['aerial', 'stores'].includes(part.name));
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

/** The lines from one solid that go through the other, as a list of points. */
function crossings(a, b) {
  const corners = (mesh) => {
    const at = mesh.geometry.attributes.position, index = mesh.geometry.index, out = [];
    mesh.updateWorldMatrix(true, false);
    for (let i = 0; i < (index ? index.count : at.count); i++) out.push(new THREE.Vector3().fromBufferAttribute(at, index ? index.getX(i) : i).applyMatrix4(mesh.matrixWorld));
    return out;
  };
  const A = corners(a), B = corners(b), both = new THREE.Box3().setFromPoints(A).intersect(new THREE.Box3().setFromPoints(B)), out = [];
  if (both.isEmpty()) return out;
  const faces = (list) => { const l = []; for (let i = 0; i < list.length; i += 3) if (new THREE.Box3().setFromPoints(list.slice(i, i + 3)).intersectsBox(both)) l.push(list.slice(i, i + 3)); return l; };
  const ray = new THREE.Ray(), hit = new THREE.Vector3(), FA = faces(A), FB = faces(B);
  for (const [from, onto] of [[FA, FB], [FB, FA]]) {
    for (const f of from) for (let k = 0; k < 3; k++) {
      const p0 = f[k], p1 = f[(k + 1) % 3], long = p0.distanceTo(p1);
      if (long < 1e-6) continue;
      ray.origin.copy(p0); ray.direction.subVectors(p1, p0).normalize();
      for (const [x, y, z] of onto) if (ray.intersectTriangle(x, y, z, false, hit) && hit.distanceTo(p0) <= long) out.push(hit.clone());
    }
  }
  return out;
}
/** The volume inside a mesh: negative if its faces look inwards. */
function volume(g) {
  const at = g.attributes.position, n = g.index ? g.index.count : at.count, v = [0, 1, 2].map(() => new THREE.Vector3());
  let sum = 0;
  for (let i = 0; i < n; i += 3) { v.forEach((q, k) => q.fromBufferAttribute(at, g.index ? g.index.getX(i + k) : i + k)); sum += v[0].dot(v[1].cross(v[2])) / 6; }
  return sum;
}
/** The solids of a mesh that do not hang together with the largest group; boxes nearer than `by` count as touching. */
function loose(g, by = 0.06) {
  const boxes = solids.get(g).map((b) => b.clone().expandByScalar(by / 2)), group = boxes.map((_, i) => i), of = (i) => { while (group[i] !== i) i = group[i] = group[group[i]]; return i; }, count = new Map();
  boxes.forEach((b, i) => { for (let k = 0; k < i; k++) if (of(i) !== of(k) && b.intersectsBox(boxes[k])) group[of(i)] = of(k); });
  boxes.forEach((_, i) => count.set(of(i), (count.get(of(i)) || 0) + 1));
  const most = [...count].sort((a, b) => b[1] - a[1])[0][0];
  return boxes.filter((_, i) => of(i) !== most);
}
/** How far below the boots of a man the vehicle's floor is drawn. */
function floorUnder(man, body) {
  const at = man.geometry.attributes.position, low = new THREE.Vector3(0, 0, Infinity), q = new THREE.Vector3();
  man.updateWorldMatrix(true, false);
  for (let i = 0; i < at.count; i++) if (q.fromBufferAttribute(at, i).applyMatrix4(man.matrixWorld).z < low.z) low.copy(q);
  const hits = new THREE.Raycaster(low.clone().setZ(low.z + 0.12), new THREE.Vector3(0, 0, -1), 0, 1).intersectObject(body, false);
  return hits.length ? low.z - hits[0].point.z : Infinity;
}
/** How far a mesh of `list` has turned about y since `before`, in radians. */
const turned = (now, before) => { const [a, q] = [before, now].map((m) => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(m))); q.premultiply(a.invert()); return 2 * Math.atan2(q.y, q.w); };
const instances = (mesh) => Array.from({ length: mesh.count }, (_, i) => { const m = new THREE.Matrix4(); mesh.getMatrixAt(i, m); return m; });

const told = [], closed = new Set(['turret_tankette', 'assault_gun', 'infantry_tank', 'landship', 'cutter', 'sloop', 'frigate', 'monitor', 'bombard']);         // men who stand in the hatch of a closed hull, whose inside is not drawn
for (const [kind, size] of Object.entries(SIZES)) {
  if (size.team || (only.length && !only.includes(kind))) continue;
  const covered = { truck: size.height, light_destroyer: 2.3, utility_car: 2.3, prime_mover: 2.4, heavy_truck: size.height, tankette: 1.7, turret_tankette: 2.6, assault_gun: 2.75, infantry_tank: 3.5, infantry_gun: 1.9, landship: 4.0, cutter: 2.6, sloop: 2.6, frigate: 3.4, flak: 2.05, flak_truck: 3.05, barge: 2.5, skiff: 1.95, monitor: 3.6, launch: 2.8, gunboat: 2.95, tug: 2.3, bombard: 3.1, culverin: 2.8, freighter: 2.9 };
  for (const version of size.versions) {
    const size = sizeOf(kind, version);
    if (size.as?.[version]?.gun) covered[kind] = 2.6;
    for (const color of ['#b5483a', '#3a6ea5']) {
      const v = new Vehicle3D(kind, color, { version, id: color === '#b5483a' ? 'a1' : 'b2' }), what = `${kind}, ${version}`;
      v.update(pose(size.up), { dirt: 1, wear: 1, powder: 1 });
      const gun = isOf(size.over ? v.gun : v.turret), hullGun = isOf(v.gun2), { box } = boxOf(v.root, (o) => o.name === 'man' || (size.gun && gun(o)) || (size.second && hullGun(o))), { triangles } = boxOf(v.root);
      near(box.min.z, 0, 0.02, `${what}: its lowest point is on the ground`);
      near(box.max.x - box.min.x, size.lengths?.[version] ?? size.length, 0.06, `${what}: length`);
      near(box.max.y - box.min.y, size.width, 0.06, `${what}: width`);
      near(box.max.z, size.heights?.[version] ?? size.height, 0.06, `${what}: height`);
      assert.ok(size.hook[0] > box.min.x - 0.1 && size.hook[0] < 0, `${what}: the hook is at its rear`);
      const seats = size.seats.filter((s) => !s.inside && (!s.only || s.only === version));
      assert.equal(v.crew.size, seats.length);
      for (const [who, man] of v.crew) {
        const { box: his } = boxOf(man);
        const good = size.onFoot ? his.min.z > -0.05 && his.min.z < 0.04 && his.max.z > 0.95 && his.min.x > -2.9 : his.min.z > 0.05 && his.max.z > (kind === 'tankette' ? size.height + 0.2 : closed.has(kind) || size.still ? 1.3 : size.gun ? 1.45 : 1.2) && his.max.x < box.max.x && his.min.x > box.min.x;
        assert.ok(good, `${what}: its ${who} is not in his place`);
        const seat = seats.find((s) => s.who === who);
        if (!size.onFoot) assert.ok(his.max.y < size.width / 2 + (size.still ? 0.06 : 0) && his.min.y > -size.width / 2 - (size.still ? 0.06 : 0), `${what}: its ${who} is outside`);
        assert.ok(his.max.z < covered[kind], `${what}: the head of its ${who} is too high`);
        assert.ok(his.min.z > seat.z - 0.06 && his.min.z < seat.z + 0.01, `${what}: the boots of its ${who} are ${(his.min.z - seat.z).toFixed(3)} m from the floor`);
      }
      assert.ok([...v.grime.uScar.value, ...v.grime.uOpen.value, v.grime.uLid.value].every((spot) => spot.w === 0), `${what}: a new one has no marks of hits or fire`);
      const single = v.body ? loose(v.body.geometry) : [], scale = size.tracks?.scale || 1;
      assert.equal(single.length, 0, `${what}: ${single.length} parts touch nothing, the first ${JSON.stringify(single[0])}`);
      if (!size.onFoot && !closed.has(kind)) for (const [who, man] of v.crew) near(floorUnder(man, v.body), 0, 0.045, `${what}: the floor under its ${who}`);
      if (size.gun && !v.level) near(v.gun.getWorldPosition(new THREE.Vector3()).distanceTo(new THREE.Vector3(...size.gun.at).add(new THREE.Vector3(size.gun.out || 0, size.gun.side || 0, 0))), 0, 1e-6, `${what}: its gun is not where it should be`);
      if (v.body) assert.ok(volume(v.body.geometry) > 0.1, `${what}: its plates face inwards`);
      for (const spot of v.frame.children.filter((o) => o.name === 'glass')) for (const [who, man] of v.crew) assert.equal(crossings(man, spot).length, 0, `${what}: its ${who} reaches through the glass`);
      for (const key of ['uMud', 'uWear', 'uPowder']) assert.equal(v.grime[key].value, 1);
      if (color === '#b5483a') told.push(`${what} ${triangles}`);
      // Wheels turn and steer, tracks roll, and coming back gives the same picture.
      const seen = () => { const out = []; v.root.updateMatrixWorld(true); v.root.traverse((o) => { out.push(...o.matrixWorld.elements); if (o.isInstancedMesh) out.push(...o.instanceMatrix.array); }); return JSON.stringify(out); };
      const before = seen(), wheels = v.belts && v.wheels.map(({ mesh }) => instances(mesh));
      v.update(pose(size.up, { left: 0.9, right: 0.7, steer: 0.4 }));
      if (!size.still) assert.notEqual(seen(), before, `${what}: nothing rolls`);
      if (size.wheels) {
        const [first] = v.axles, last = v.axles[v.axles.length - 1], [l, r] = first.wheels;
        if (size.wheels.steer && last === first) assert.ok(l.pivot.rotation.z > r.pivot.rotation.z && r.pivot.rotation.z > 0.3, `${what}: the front wheels steer, the inner one more`);
        else if (size.wheels.steer) assert.ok(l.pivot.rotation.z > r.pivot.rotation.z && r.pivot.rotation.z > 0.3 && last.wheels[0].pivot.rotation.z === 0, `${what}: the front wheels steer, the inner one more`);
        near(l.mesh.rotation.y * size.wheels.r, 0.9, 1e-9, `${what}: a wheel rolls as far as it goes`);
        near(r.mesh.rotation.y * size.wheels.r, 0.7, 1e-9, `${what}: a wheel on the right`);
      }
      if (v.loops) {
        // The links on the ground go to the rear by each side's own way, and the toothed wheel turns with them.
        v.loops.forEach(({ mesh }, k) => {
          const middle = size.wheels?.about ?? 0, xs = (list) => list.filter((m) => m.elements[14] < 0.11 && Math.abs(m.elements[12] - middle) < 1).map((m) => m.elements[12]), run = [0.05, 0.03][k];
          v.update(pose(size.up)); const [a] = xs(instances(mesh)).sort((p, q) => Math.abs(p - middle) - Math.abs(q - middle)), tooth = instances(v.toothed.mesh)[k];
          v.update(pose(size.up, { left: 0.05, right: 0.03 }));
          near(Math.min(...xs(instances(mesh)).map((x) => Math.abs(x - (a - run)))), 0, 1e-3, `${what}: how its links move`);
          near(turned(instances(v.toothed.mesh)[k], tooth), run / v.toothed.r, 1e-3, `${what}: how its toothed wheel turns`);
        });
      } else if (!size.wheels && !size.still) {
        // The left track by its own way and the right by its own, forwards, and the wheels with them.
        v.belts.forEach((belt, i) => near(belt.material.map.offset.y, ([0.9, 0.7][i] / LINK / scale) % 1, 1e-9, `${what}: how far a track runs`));
        v.wheels.forEach(({ mesh, list }, k) => instances(mesh).forEach((m, i) => {
          const run = m.elements[13] > 0 ? 0.9 : 0.7, r = list[i][3] * scale, full = 2 * Math.PI;
          const off = (((turned(m, wheels[k][i]) - run / r) % full) + 1.5 * full) % full - full / 2;
          near(off, 0, 1e-3, `${what}: a wheel rolls with its track`);
        }));
      }
      v.update(pose(size.up));
      assert.equal(seen(), before, `${what}: not the same again`);
    }
  }
  // Wheels follow the ground as far as their springs let them.
  if (size.wheels?.travel) {
    const v = new Vehicle3D(kind, '#b5483a', { land: { ground: { height: (x, y) => (y > 0 ? 0.05 : 0) } } }), [l, r] = v.axles[0].wheels, at = new THREE.Vector3();
    v.root.updateMatrixWorld(true);
    near(l.mesh.getWorldPosition(at).z - size.wheels.r, 0.05, 0.005, `${kind}: its left wheel is on the bank`);
    near(r.mesh.getWorldPosition(at).z - size.wheels.r, 0, 0.005, `${kind}: its right wheel is on the ground`);
  }
  if (size.second) {
    // The second turret goes its own way, as far as it can, and stands ahead if a pose does not name it.
    const v = new Vehicle3D(kind, '#b5483a'), most = size.second.traverse * Math.PI / 180;
    v.update(pose(size.up, { turret: 0.5, gun: 0.1 }));
    near(Math.abs(v.turret2.rotation.z) + Math.abs(v.gun2.rotation.y), 0, 1e-9, `${kind}: its second turret follows the first`);
    v.update(pose(size.up, { turret2: -3, gun2: 2 }));
    near(v.turret2.rotation.z, -most, 1e-9, `${kind}: how far its second turret turns`);
    near(-v.gun2.rotation.y, size.second.elevation[1] * Math.PI / 180, 1e-9, `${kind}: how far its second gun rises`);
    near(v.turret.rotation.z, 0, 1e-9, `${kind}: its first turret follows the second`);
  }
  for (const version of size.versions) {
    const size = sizeOf(kind, version);
    if (!size.gun || (version !== size.versions[0] && !size.as?.[version])) continue;
    const v = new Vehicle3D(kind, '#b5483a', { version }), most = size.gun.traverse * Math.PI / 180;
    v.update(pose(size.up, { turret: 2, gun: 1 }));
    near(v.turret.rotation.z, Math.min(2, most), 1e-9, `${kind}: how far its gun turns`);
    // At the ends of its swing nothing of it goes through a man.
    const parts = []; v.turret.traverse((o) => { if (o.isMesh && o.name !== 'man' && !v.numbers.includes(o.material)) parts.push(o); });
    for (const turret of size.as ? [-3, -2, -1, 0, 1, 2, 3] : [-1, 0, 1]) for (const gun of [-1, 0, 1]) {
      v.update(pose(size.up, { turret, gun }));
      for (const [who, man] of v.crew) for (const part of parts) {
        if (closed.has(kind) && man.parent === v.turret) continue;
        // A man who sits at the wheel of a gun that carries him touches his seat, which turns with him.
        if (man.parent === v.turret && part.parent === v.turret && size.seats.find((s) => s.who === who).pose === 'drive') continue;
        // Only his hands may touch it, on the grips of a machine gun.
        const { pose: how } = size.seats.find((s) => s.who === who), grips = v.gun.localToWorld(new THREE.Vector3(how === 'swing' ? size.gun.length - 1.03 : -0.41, 0, 0)), cut = crossings(man, part).filter((q) => !['grip', 'swing'].includes(how) || q.distanceTo(grips) > 0.2);
        assert.ok(!cut.length, `${kind}: its gun, at ${turret}, ${gun}, goes through its ${who} in ${cut.length} places`);
      }
    }
    v.update(pose(size.up, { turret: 2, gun: 2 }));
    near(-v.gun.rotation.y - (v.level || 0), size.gun.elevation[1] * Math.PI / 180, 1e-9, `${kind}: how far its gun rises`);
  }
}

for (const [name, spec] of Object.entries(only.length ? {} : JSON.parse(readFileSync(guns, 'utf8')))) {
  for (const turn of [0, 0.5, -0.5]) {
    const v = new Vehicle3D('prime_mover', '#3a6ea5'), gun = new TowedGun3D(spec, '#3a6ea5'), size = SIZES.prime_mover;
    v.tow(gun, turn);
    v.update(pose(size.up, { left: 2, right: 2 }), { dirt: 0.5, wear: 0.2, powder: 0 });
    const { box, triangles } = boxOf(gun.root), what = `the ${name} on tow, turned ${turn}`;
    near(box.min.z, 0, 0.03, `${what}: stands on the ground`);
    for (const { wheels, r } of gun.axles) for (const { mesh } of wheels) near(mesh.getWorldPosition(p).z, r, 1e-6, `${what}: a wheel`);
    assert.ok(gun.axles[0].wheels[0].mesh.rotation.y !== 0 && gun.grime.uMud.value === 0.5, `${what}: rolls and gets dirty`);
    // It stands with its muzzle to the rear, so its wheels turn backwards in its own frame, and forwards in the tractor's.
    for (const { wheels, r } of gun.axles) for (const { mesh } of wheels) near(mesh.rotation.y, -2 / r, 1e-9, `${what}: which way a wheel rolls`);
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
// The weapons of a team: from carried to ready to fire and back, every piece and man is somewhere sensible, without a leap; ready, he
// holds what he holds however the weapon is laid and wherever the firing round is.
for (const [kind, size] of Object.entries(SIZES)) {
  if (!size.team || (only.length && !only.includes(kind))) continue;
  for (const [color, version] of [['#b5483a', 'set up'], ['#3a6ea5', 'set up']]) {
    const t = new Team3D(kind, color, { version }), clean = { dirt: 0, wear: 0, powder: 0 }, name = `${kind}, ${version}`;
    // What is on screen: a hidden piece and a spare instance keep whatever they last had.
    const seen = () => {
      const list = [];
      t.root.traverseVisible((o) => { if (o.isMesh) list.push([...o.matrix.elements, ...(o.isInstancedMesh ? o.instanceMatrix.array.slice(0, 16 * o.count) : [])]); });
      return JSON.stringify(list);
    };
    assert.equal(t.men.length, size.crew);
    const before = seen(), pieces = isOf(t.frame);
    let last = null;
    for (let k = 0; k <= 160; k++) {
      const up = 1 - k / 160, what = `${name}, ${up.toFixed(3)} up`;
      t.update(pose(0), clean, up);
      const { box } = boxOf(t.root), { box: men } = boxOf(t.root, (o) => o.name !== 'man');
      assert.ok(box.min.z > -0.09 && box.max.z < 2.2 && box.max.z > 0.7 && box.min.x > -4 && box.max.x < 2.4 && Math.max(-box.min.y, box.max.y) < 2.2, `${what}: ${JSON.stringify(box)}`);
      assert.ok(men.min.z > -0.06 && men.min.z < 0.05, `${what}: a man stands ${men.min.z.toFixed(3)} from the ground`);
      const at = t.pieces.map((q) => new THREE.Vector3().setFromMatrixPosition(q.mesh.matrix));
      if (last) at.forEach((a, i) => { if (t.pieces[i].off) assert.ok(a.distanceTo(last[i]) < 0.25, `${what}: its ${t.pieces[i].name} leaps`); });
      last = at;
    }
    assert.ok(t.pieces.every((q) => pieces(q.mesh)));
    // Each forearm ends in the hand: that is where the thing it holds has to be.
    const tip = new THREE.Vector3(), m = new THREE.Matrix4(), rad = Math.PI / 180, { gun } = t.size;
    const held = (what) => {
      const count = { false: 0, true: 0 };
      t.men.forEach((man) => {
        const rolled = Boolean(man.looks.rolled), mesh = rolled ? t.meshes.bare : t.meshes.fore;
        for (const hold of man.holds) {
          mesh.getMatrixAt(count[rolled]++, m); tip.set(0, 0, -0.3).applyMatrix4(m);
          if (hold) assert.ok(tip.distanceTo(hold) < 0.035, `${name}, ${what}: a hand is ${tip.distanceTo(hold).toFixed(3)} m from what it holds`);
        }
      });
    };
    for (const [turn, rise] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) {
      t.update({ ...pose(0), turret: turn * gun.traverse * rad, gun: rise ? gun.elevation[rise > 0 ? 1 : 0] * rad : 0 }, clean, 1);
      held(`aim ${turn}, ${rise}`);
    }
    for (const how of [{ since: 0 }, { since: 0.4 }, { since: 0.9 }, { since: 1.6 }, { until: 0.9 }, { until: 0.4 }]) {
      t.update(pose(0), clean, 1, how); held(JSON.stringify(how));
      const first = seen();
      t.update(pose(0), clean, 0.5); t.update(pose(0), clean, 1, how);
      assert.equal(seen(), first, `${name}: not the same again at ${JSON.stringify(how)}`);
    }
    t.update(pose(0), clean, 0);
    const still = seen();
    t.update({ ...pose(0), left: 0.5 }, clean, 0);
    assert.notEqual(seen(), still, `${name}: nobody walks`);
    t.update(pose(0), clean, 1);
    assert.equal(seen(), before, `${name}: not the same again`);
    // Men lost: the same from the same arguments, whatever was shown before; with none left nothing is held or goes on.
    const down = { state: 'down', since: 9 };
    for (const men of [[down], ['up', down, 'hurt'], [down, down]]) {
      const how = { men, until: 0.5 };
      t.update(pose(0), clean, 1, how); held(JSON.stringify(men));
      const first = seen();
      assert.notEqual(first, before, `${name}: ${JSON.stringify(men)} does not show`);
      t.update(pose(0), clean, 0.4); t.update(pose(0), clean, 1, how);
      assert.equal(seen(), first, `${name}: not the same again with ${JSON.stringify(men)}`);
    }
    t.update(pose(0), clean, 1, { men: [down, down, down] });
    const nobody = seen();
    t.update(pose(0), clean, 1, { men: [down, down, down], since: 0, until: 0.5 });
    assert.equal(seen(), nobody, `${name}: fires with nobody left`);
    assert.ok(t.men.every((man) => !man.holds[0] && !man.holds[1]));
    // On a slope every man's feet stay by the ground, and the muzzle is a point of the world.
    const land = { height: (x, y) => 0.2 * x + 0.1 * y };
    t.update(pose(0), clean, 0, { ground: land });
    const carried = boxOf(t.root, (o) => o.name !== 'man').box;
    assert.ok(carried.min.z > -0.6 && carried.max.z < 2.6, `${name}: on a slope ${JSON.stringify(carried)}`);
    t.update(pose(0), clean, 1, { ground: land });
    const muzzle = t.at('muzzle');
    assert.ok(Math.abs(muzzle.x) < 1.2 && muzzle.z > 0.3 && muzzle.z < 1.6, `${name}: muzzle at ${muzzle.toArray()}`);
    if (kind.endsWith('tripod_gun')) {
      t.update(pose(0), clean, 1, { rounds: 3 });
      const belt = seen();
      t.update(pose(0), clean, 1, { rounds: 3.5 });
      assert.notEqual(seen(), belt, `${name}: the belt stands`);
      // The gunner's legs stay clear of the leg of the tripod behind, however far he swings the gun.
      const mount = t.pieces.find((q) => q.name === 'tripod').turns[2], shin = t.meshes.shin, p = new THREE.Vector3(), q = new THREE.Vector3();
      for (let turn = -1; turn <= 1; turn += 0.5) {
        t.update({ ...pose(0), turret: turn * gun.traverse * rad }, clean, 1);
        t.root.updateMatrixWorld(true);
        const leg = new THREE.Line3(new THREE.Vector3(), new THREE.Vector3(mount.length, 0, 0)).applyMatrix4(mount.mesh.matrixWorld);
        for (let i = 0; i < 2; i++) {
          shin.getMatrixAt(i, m); m.premultiply(shin.matrixWorld);
          const at = shin.geometry.attributes.position;
          for (let k = 0; k < at.count; k++) {
            p.fromBufferAttribute(at, k).applyMatrix4(m);
            assert.ok(leg.closestPointToPoint(p, true, q).distanceTo(p) > 0.035, `${name}: the gunner's boot in the tripod, turned ${turn}`);
          }
        }
      }
    }
    t.dispose();
    if (color === '#b5483a') { const full = new Team3D(kind, color); told.push(`${name} ${boxOf(full.root).triangles}`); }
  }
}
console.log(`ok; triangles: ${told.join(', ')}`);
