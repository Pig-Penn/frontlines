// node battle_fields_check.mjs VIEWER: the field works, and every plane and boat that is drawn, in the game or not.

import { readFileSync } from 'node:fs';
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

const count = (work) => { let n = 0; work.root.traverse((o) => { if (o.isMesh && o.name !== 'bags from afar') n += (o.geometry.index || o.geometry.attributes.position).count / 3 * (o.isInstancedMesh ? o.count : 1); }); return Math.round(n); };
for (const [kind, { versions }] of Object.entries(WORKS)) { const n = count(workOf(kind, versions[0], {}, flat)); assert.ok(n < 16000, `${kind}: ${n} triangles`); console.log(kind, n, 'triangles'); }
{ // From afar a wall has plain bags in the same places.
  const w = workOf('sandbag_wall', 'flattened', {}, flat), plain = w.root.getObjectByName('bags from afar'); assert.ok(plain.geometry.attributes.position.count / 3 * plain.count < 4000 && plain.instanceMatrix === w.bags.instanceMatrix);
  const lod = plain.parent, eye = new THREE.PerspectiveCamera(); for (const [far, seen] of [[10, false], [80, true], [10, false]]) { eye.position.set(0, far, 0); eye.updateMatrixWorld(); w.root.updateMatrixWorld(true); lod.update(eye); assert.equal(plain.visible, seen); assert.equal(w.bags.visible, !seen); }
}

// ---- planes ---------------------------------------------------------------------------
globalThis.document = { createElement: () => ({ getContext: () => new Proxy({}, { get: () => () => ({}), set: () => true }) }) };
const { HANGAR, Plane3D, storeMesh } = await load('battle', 'hangar.js');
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

for (const [kind, size] of Object.entries(HANGAR)) for (const version of size.versions) {
  const p = new Plane3D(kind, RED, { version }), what = `${kind}, ${version}`, still = level(size.up), box = boxSeen(p.root), long = box.getSize(new THREE.Vector3());
  near(long.x, size.length, 0.12, `${what}: length`); near(long.y, size.width, 0.06, `${what}: span`); near(box.min.y, -box.max.y, 0.06, `${what}: the same on both sides`);
  p.update({ ...still, spin: 1 }); near(boxSeen(p.root).min.z, 0, 0.05, `${what}: rests on the ground`); near(boxSeen(p.root).max.z, size.height, 0.1, `${what}: height`);
  if (kind !== 'fighter') for (const [, , z] of size.props || [[0, 0, 0]]) assert.ok(size.up + z - size.prop.r > 0.2, `${what}: a propeller ${(size.up + z - size.prop.r).toFixed(2)} m over the ground`);          // the fighter's wheels are folded away
  const n = triangles(p.root); assert.ok(n < 30000, `${what}: ${n} triangles`); console.log(what, n, 'triangles');
  // What it does follows from what it is told alone.
  const states = [[{ ...still, spin: 1, prop: 2, aileron: 1, elevator: 1, rudder: 1, flaps: 1, rear: 0.5, rearUp: 0.3 }, {}], [still, { stores: 1, holes: 0.5, tips: 'left' }], [still, { stores: 0, holes: 1, tips: 'both', bent: true, burn: 1, crew: false, wear: 1 }]];
  p.update(still); const was = shown(p), once = states.map((s) => { p.update(...s); return shown(p); });
  assert.equal(new Set([was, ...once]).size, 4); states.toReversed().forEach((s, i) => { p.update(...s); assert.equal(shown(p), once[2 - i], what); }); p.update(still); assert.equal(shown(p), was);
  // Which way its controls go.
  const winged = kind !== 'airship', rest = { ...(winged && { l: edges(p, 'aileron', 1), r: edges(p, 'aileron', -1), f: edges(p, 'flap', 1) }), e: edges(p, 'elevator', 1), y: edges(p, 'rudder', 1, 'y') };
  p.update({ ...still, aileron: 1, elevator: 1, rudder: 1, flaps: 1 });
  assert.ok(!winged || edges(p, 'aileron', 1) < rest.l - 0.05 && edges(p, 'aileron', -1) > rest.r + 0.05, `${what}: to roll right the left aileron goes down`);
  assert.ok(edges(p, 'elevator', 1) > rest.e + 0.1 && (!winged || edges(p, 'flap', 1) < rest.f - 0.1) && edges(p, 'rudder', 1, 'y') > rest.y + 0.1, `${what}: elevator, flap and rudder`);
  // Bombs go one by one, a lost tip makes it narrower, and its points are where they should be.
  for (let k = p.stores.length; k >= 0; k--) { p.update(still, { stores: k }); assert.equal(p.stores.filter((s) => s.mesh.visible).length, k); }
  p.update(still, { tips: 'left' }); const cut = boxSeen(p.root); assert.ok(!winged || cut.max.y < size.width / 2 - 0.6 && cut.min.y < -size.width / 2 + 0.06, `${what}: the left tip is gone`);
  p.update(still, { holes: 1 }); assert.ok(p.holes.ends.every((e, i, all) => !i || e > all[i - 1]), `${what}: every shot hits it`);
  p.update({ pos: [10, 20, 30], rot: [Math.SQRT1_2, 0, 0, Math.SQRT1_2] });
  for (const [name, [x, y, z]] of Object.entries(p.size.points)) assert.ok(p.at(name).distanceTo(new THREE.Vector3(10 - y, 20 + x, 30 + z)) < 1e-6, `${what}: ${name}`);
}
{ // Everybody fits: his elbows are clear of the walls, his hands of the instruments, two pilots of each other, and his boots are inside the skin.
  const ray = new THREE.Raycaster(), Y = new THREE.Vector3(), of = (man) => { const at = man.geometry.attributes.position; return Array.from({ length: at.count }, (_, i) => new THREE.Vector3().fromBufferAttribute(at, i)); };
  for (const kind of Object.keys(HANGAR)) {
    const p = new Plane3D(kind, RED), walls = []; p.update({ pos: [0, 0, 0], rot: [1, 0, 0, 0] }); p.root.updateMatrixWorld(true); p.root.traverse((o) => { if (o.isMesh && o.visible && o.name !== 'man') { o.material.side = THREE.DoubleSide; walls.push(o); } });
    const first = (man, from, dir, far) => { ray.set(man.localToWorld(from.clone()), Y.copy(dir).transformDirection(man.matrixWorld)); ray.far = far; return ray.intersectObjects(walls, false)[0]; };
    for (const { who, in: post, pose } of p.size.seats) {
      if (post) continue; const man = p.crew.get(who), all = of(man), what = `${kind}: the ${who}`;
      if (pose === 'drive') {
        for (const s of [1, -1]) { const elbow = all.reduce((a, q) => (q.y * s > a.y * s ? q : a)); assert.ok(!first(man, new THREE.Vector3(elbow.x, 0, elbow.z), new THREE.Vector3(0, s, 0), Math.abs(elbow.y) + 0.015), `${what} has an elbow in the wall`); }
        const hand = all.filter((q) => q.z > 0.45 && q.z < 0.85).reduce((a, q) => (q.x > a.x ? q : a)); assert.ok(!first(man, new THREE.Vector3(0.22, hand.y, hand.z), new THREE.Vector3(1, 0, 0), hand.x - 0.22 + 0.02), `${what} has his hands in the instruments`);
      }
      for (const end of [(q) => q.x, (q) => -q.x, (q) => q.y, (q) => -q.y, (q) => -q.z]) {
        const boot = all.filter((q) => q.z < 0.2).reduce((a, q) => (end(q) > end(a) ? q : a)), y = Math.sign(man.localToWorld(Y.copy(boot)).y) || 1;
        ray.far = 4; for (const way of [[0, 0, -1], [0, y, 0]]) { ray.set(man.localToWorld(boot.clone()), new THREE.Vector3(...way)); assert.ok(ray.intersectObjects(walls, false).length, `${what} has a boot outside the skin`); }
      }
    }
    const [a, b] = ['pilot', 'second'].map((who) => p.crew.get(who) && new THREE.Box3().setFromObject(p.crew.get(who), true)); if (b) assert.ok(a.min.y - b.max.y > 0.02, `${kind}: the pilots ${(a.min.y - b.max.y).toFixed(2)} m apart`);
  }
}
{ // The transport's ramp comes down to the ground it stands on; the other's cask hangs clear of the ground and between the legs, and can be left behind.
  const still = { pos: [0, 0, 0], rot: [1, 0, 0, 0] }, van = new Plane3D('transport_plane', RED), ends = () => { van.root.updateMatrixWorld(true); return new THREE.Box3().setFromObject(van.surfaces.find((s) => s.kind === 'ramp').mesh, true); };
  van.update({ ...still, ramp: 0 }); assert.ok(ends().min.z > -1.3); van.update({ ...still, ramp: 1 }); near(ends().min.z, -van.size.up, 0.12, 'the ramp'); assert.ok(ends().max.y - ends().min.y > 1.9);
  const cask = new THREE.Box3().setFromObject(storeMesh('cask')), bearer = new Plane3D('cask_transport', RED), [{ mesh }] = bearer.stores;
  assert.ok(mesh.position.z + cask.min.z > -bearer.size.up + 0.03 && cask.max.y < 3.1 && bearer.stores.length === 1);
}
{ // The second faction's turrets: all that look back turn together, a gunner turns with his, and nowhere they may point does a barrel run into its own plane.
  const still = { pos: [0, 0, 0], rot: [1, 0, 0, 0] }, ray = new THREE.Raycaster(), from = new THREE.Vector3(), way = new THREE.Vector3();
  for (const [kind, behind, men] of [['heavy_fighter', 1, ['tail']], ['tactical_bomber', 1, ['back']], ['strategic_bomber', 2, ['back', 'bow', 'tail']], ['cask_transport', 1, ['back']], ['flying_boat', 1, ['back', 'bow']]]) {
    const p = new Plane3D(kind, RED); assert.equal(p.rears.length, behind, `${kind}: turrets that look back`); assert.deepEqual(p.size.seats.filter((s) => s.in).map((s) => s.in), men);
    for (const seat of p.size.seats) if (seat.in) assert.equal(p.crew.get(seat.who).parent, p.posts[seat.in], `${kind}: the ${seat.who} turns with his guns`);
    for (const rear of [-1, -0.5, 0, 0.5, 1]) for (const rearUp of [-0.15, 0.4, 1.1]) {
      p.update({ ...still, rear, rearUp }); p.root.updateMatrixWorld(true);
      for (const { rise } of p.rears) {
        const box = new THREE.Box3(); for (const m of rise.children) { m.geometry.computeBoundingBox(); box.union(m.geometry.boundingBox); }
        rise.localToWorld(from.set(box.max.x, 0, 0)); rise.localToWorld(way.set(box.max.x - 0.8, 0, 0)).sub(from).normalize(); ray.set(from, way); ray.far = 0.8;
        assert.equal(ray.intersectObject(p.body, false).length, 0, `${kind}: a barrel in its own plane, turned ${rear}, raised ${rearUp}`);
      }
    }
    // Nor through the walls, the glass or the roof of its own turret, from as low as they go to as high.
    for (const [name, place] of Object.entries(p.posts)) {
      const tips = place.children.every((o) => o.isMesh), turn = tips ? place.parent : place, rise = turn.children.find((o) => !o.isMesh), walls = turn.children.filter((o) => o.isMesh && o.name !== 'man'), box = new THREE.Box3(); for (const m of rise.children) box.union(m.geometry.boundingBox || (m.geometry.computeBoundingBox(), m.geometry.boundingBox));
      assert.ok(walls.length, `${kind}: the ${name} turret has walls`);
      if (tips) {          // a gunner who tips with his ball sits in it from his cap to his knees, with air to the glass
        const man = place.children.find((o) => o.name === 'man'), glass = place.children.find((o) => o.name === 'glass').geometry.attributes.position, at = man.geometry.attributes.position; let far = 0, pane = 0;
        for (let i = 0; i < at.count; i++) if (at.getZ(i) + man.position.z > -0.2) far = Math.max(far, Math.hypot(at.getX(i) + man.position.x, at.getY(i), at.getZ(i) + man.position.z));
        for (let i = 0; i < glass.count; i++) pane = Math.max(pane, Math.hypot(glass.getX(i), glass.getY(i), glass.getZ(i))); assert.ok(pane - far > 0.07, `${kind}: ${(pane - far).toFixed(2)} m from the ${man.name} to the glass`);
      }
      let wide = 0; for (const { geometry: { attributes: { position: at } } } of rise.children) for (let i = 0; i < at.count; i++) if (at.getX(i) > box.max.x - 0.1) wide = Math.max(wide, Math.abs(at.getY(i)) + 0.01);          // as wide as the muzzles
      for (let up = -0.15; up <= 1.101; up += 0.05) for (const y of [-wide, 0, wide]) for (const z of [-0.045, 0.045]) {
        rise.rotation.y = -up; p.root.updateMatrixWorld(true); rise.localToWorld(from.set(box.max.x, y, z)); rise.localToWorld(way.set(0.08, y, z)).sub(from); ray.far = way.length(); ray.set(from, way.normalize());
        assert.equal(ray.intersectObjects(walls, false).length, 0, `${kind}: the guns of the ${name} turret in its own walls, raised ${up.toFixed(2)}`);
      }
    }
  }
}
for (const kind of ['bomb', 'small bomb', 'rocket']) { const b = new THREE.Box3().setFromObject(storeMesh(kind)); assert.ok(b.max.x > 0.4 && b.min.x < -0.4 && b.max.y < 0.3); }

// ---- boats ----------------------------------------------------------------------------
const { BOATS, Boat3D, MEDIUM, boatOf, torpedoMesh } = await load('battle', 'boats.js');
const parts = JSON.parse(readFileSync(new URL('../frontlines/data/battle.json', import.meta.url), 'utf8')), rad = Math.PI / 180;
const specOf = (turret, gun) => { const t = parts.turrets[turret]; return { turret: { ...t, elevation: t.elevation.map((a) => a * rad), slope: Object.fromEntries(Object.entries(t.slope).map(([k, a]) => [k, a * rad])) }, gun: parts.guns[gun], armour: MEDIUM.armour }; };
{ // Its own turret is the game's.
  const { turret, gun } = specOf('medium', '75s');
  for (const [k, v] of Object.entries(MEDIUM.turret)) if (k !== 'inside') assert.deepEqual(v, turret[k], `turret: ${k}`);
  for (const [k, v] of Object.entries(MEDIUM.gun)) assert.equal(v, gun[k], `gun: ${k}`);
}
for (const kind of Object.keys(BOATS)) for (const version of BOATS[kind].versions) {
  const size = boatOf(kind, version), b = new Boat3D(kind, RED, { version }), what = `${kind}, ${version}`, still = { pos: [0, 0, 0], rot: [1, 0, 0, 0] };
  const deep = new THREE.Box3(), all = new THREE.Box3(); b.root.updateMatrixWorld(true); deep.setFromObject(b.body);
  for (const o of seenOf(b.root)) if (o.name !== 'flag' && !b.mounts.some((m) => { let up = o.parent; while (up && up !== m.turret) up = up.parent; return up; })) all.union(new THREE.Box3().setFromObject(o));
  near(all.max.x - all.min.x, size.length, 0.2, `${what}: length`); near(all.max.y - all.min.y, size.width, 0.12, `${what}: width`); near(all.min.z, -size.draught, 0.1, `${what}: draught`);
  const n = triangles(b.root); assert.ok(n < 42500, `${what}: ${n} triangles`); console.log(what, n, 'triangles');
  const states = [[{ ...still, steer: 0.4, prop: 1, ramp: 0.5, wind: 1, turrets: size.mounts.map((m) => ({ turn: m.face + 0.5, rise: 0.1, back: 0.1 })) }, {}], [still, { list: 0.3, trim: 0.1, low: 0.4, stores: 1, holes: 0.5 }], [still, { stores: 0, holes: 1, burn: 1, crew: false, wear: 1, flag: false }]];
  b.update(still); const was = shown(b), once = states.map((s) => { b.update(...s); return shown(b); });
  assert.equal(new Set([was, ...once]).size, 4); states.toReversed().forEach((s, i) => { b.update(...s); assert.equal(shown(b), once[2 - i], what); }); b.update(still); assert.equal(shown(b), was);
  // It leans to the right and dips its bow; the rudders push the stern away from the turn.
  const low = (state, p) => { b.update(still, state); return b.frame.localToWorld(new THREE.Vector3(...p)).z; };
  b.root.updateMatrixWorld(true); assert.ok((b.update(still, { list: 0.3 }), b.root.updateMatrixWorld(true), low({ list: 0.3 }, [0, -2, 0])) < -0.5, `${what}: leans to the right`);
  b.update(still, { trim: 0.1 }); b.root.updateMatrixWorld(true); assert.ok(b.at('bow').z < -0.4 && b.at('stern').z > 0.4, `${what}: bow down`);
  b.update({ ...still, steer: 0.4 }); b.root.updateMatrixWorld(true); const blade = new THREE.Box3().setFromObject(b.rudders[0].mesh), foot = b.rudders[0].pivot.position; assert.ok(blade.max.y - foot.y > foot.y - blade.min.y, `${what}: rudders to turn left`);
  assert.ok(b.holes.ends.every((e, i, list) => !i || e > list[i - 1]), `${what}: every shot hits it`);
  for (let k = b.stores.length; k >= 0; k--) { b.update(still, { stores: k }); assert.equal(b.stores.filter((s) => s.mesh.visible).length, k); }
  // Guns: as far as they may turn, nothing of the boat is before the muzzle, and they stop there.
  const ray = new THREE.Raycaster(); ray.far = 12;
  size.mounts.forEach((mount, i) => {
    const m = b.mounts[i], turrets = (turn, rise) => size.mounts.map((_, k) => (k === i ? { turn, rise } : undefined));
    b.update({ ...still, turrets: turrets(mount.face + mount.arc + 0.3, 0) }); if (mount.arc < 3) near(Math.abs(m.turret.rotation.z - mount.face), mount.arc, 1e-9, `${what}: gun ${i + 1} stops`);
    for (let a = -mount.arc; a <= mount.arc && mount.what === 'tank'; a += 0.1) {
      b.update({ ...still, turrets: turrets(mount.face + a, 0) }); b.root.updateMatrixWorld(true);
      const from = m.gun.localToWorld(new THREE.Vector3(0.6, 0, 0)), to = b.at(`muzzle ${i + 1}`); ray.set(from, to.clone().sub(from).normalize());
      assert.equal(ray.intersectObject(b.body, false).length, 0, `${what}: gun ${i + 1}, turned ${a.toFixed(1)}, points at its own boat`);
    }
  });
  b.update({ pos: [10, 20, 30], rot: [Math.SQRT1_2, 0, 0, Math.SQRT1_2] });
  for (const [name, [x, y, z]] of Object.entries(b.size.points)) assert.ok(b.at(name).distanceTo(new THREE.Vector3(10 - y, 20 + x, 30 + z)) < 1e-6, `${what}: ${name}`);
}
{ // The ramp comes down on a beach; ten men and the car find room between the walls.
  const size = BOATS.landing_craft, b = new Boat3D('landing_craft', RED), top = () => new THREE.Box3().setFromObject(b.ramp.mesh);
  assert.ok(top().max.z > 1.8); b.update({ pos: [0, 0, 0], rot: [1, 0, 0, 0], ramp: 1 }); b.root.updateMatrixWorld(true); assert.ok(top().max.z < 0.4 && top().min.z < -0.3 && top().max.x > 7.5);
  for (const [x, y] of size.places) assert.ok(x < size.hold.to - 0.4 && x > size.hold.from + 0.4 && Math.abs(y) < size.hold.wide / 2 - 0.3);
  const { SIZES } = await load('battle', 'vehicles.js'); assert.ok(SIZES.utility_car.width < size.hold.wide && SIZES.utility_car.length < size.hold.to - size.hold.from);
}
// It takes any turret of the game that fits its deck, open ones with their crews too.
for (const [turret, gun] of [['small', '37'], ['open', '20'], ['medium', '75l'], ['large', '88'], ['large', '105s']]) {
  const b = new Boat3D('armoured_gunboat', RED, { turrets: [specOf(turret, gun), specOf(turret, gun)] }); near(b.at('muzzle 1').x, 5.0 + parts.turrets[turret].length / 2 + parts.guns[gun].length, 1e-6, `${turret} turret`); assert.equal(b.mounts[0].crew.size, turret === 'open' ? 2 : 0);
}
{ const b = new THREE.Box3().setFromObject(torpedoMesh()); assert.ok(b.max.x > 3 && b.min.x < -2.9 && b.max.y < 0.35); }
