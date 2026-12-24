// node battle_casemate_check.mjs VIEWER SPECS RUN: the two guns in casemates as a battle shows them, from their drawings.
// SPECS holds specs made from such designs, RUN a battle in which both kinds blow up.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file, run] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { Machine3D } = await load('battle', 'machines.js');
const { CASEMATES } = await load('battle', 'casemates.js');
const { SIZES } = await load('battle', 'vehicles.js');
const { Replay, Ground } = await load('battle', 'replay.js');
const { Effects } = await load('battle', 'effects.js');
const specs = JSON.parse(readFileSync(file, 'utf8'));

// What casemates.js says of a vehicle's size is what its drawing was drawn to.
for (const [hull, { drawing, size }] of Object.entries(CASEMATES)) {
  const theirs = SIZES[drawing], plain = (s) => JSON.parse(JSON.stringify(s));
  for (const key of ['length', 'up', 'tracks', 'armour', 'hook', 'gun']) assert.deepEqual(plain(size[key]), plain(theirs[key]), `${hull}: ${key} is not as ${drawing} has it`);
  for (const [i, seat] of size.seats.entries()) for (const [key, value] of Object.entries(seat)) assert.equal(value, theirs.seats[i][key], `${hull}: ${seat.who} ${key}`);
}

const fighting = { parts: {}, crew: { gunner: 'ok', driver: 'ok', commander: 'ok', loader: 'ok' }, status: 'fighting', reason: '', fire: null, since: 0, turretOff: false };
const pose = { pos: [3, 2, 1], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 };
let level = 0;
const flat = { ground: { height: () => level }, suspension: { sag: 0.4, travel: 0.4 } };
const LOST = {
  whole: {}, left: { status: 'abandoned', reason: 'one crew member left' }, knocked: { status: 'abandoned', parts: { breech: 'out' } },
  burnt: { status: 'abandoned', reason: 'fire', fire: 0 }, blown: { status: 'destroyed' },          // no turret comes off
};
const make = (spec, id = 'a1') => new Machine3D({ id, side: id[0], spec }, '#b5483a', flat);
const up = new THREE.Vector3(0, 0, 1);

/** Every solid thing of a machine that a mark could lie on. */
function solids(root) {
  const out = [];
  root.updateMatrixWorld(true);
  root.traverseVisible((o) => {
    if (!o.isMesh || !o.castShadow || o.name === 'man') return;
    if (o.isInstancedMesh) o.computeBoundingSphere();
    out.push(o);
  });
  return out;
}
/** How far the nearest surface lies from a mark or number, along the way it faces; Infinity: it hangs in the air. */
function off(mesh, solid) {
  const p = mesh.getWorldPosition(new THREE.Vector3()), out = up.clone().applyQuaternion(mesh.getWorldQuaternion(new THREE.Quaternion()));
  const hits = new THREE.Raycaster(p.clone().addScaledVector(out, 0.35), out.clone().negate(), 0, 0.6).intersectObjects(solid, false);
  return Math.min(Infinity, ...hits.map((h) => Math.abs(h.distance - 0.35)));
}
const verts = (g) => { const a = g.attributes.position.array; let h = 7; for (const v of a) { assert.ok(Number.isFinite(v)); h = (h * 31 + Math.round(v * 1e4)) | 0; } return `${g.attributes.position.count}:${h}`; };

let marks = 0, gone = 0;
for (const [name, spec] of Object.entries(specs)) {
  const { hull, turret } = spec, drawn = CASEMATES[spec.hull_id], m = make(spec), field = new THREE.Group();
  assert.ok(m.casemate === drawn && !m.gunner, `${name}: not drawn from its drawing`);
  level = pose.pos[2] - drawn.size.up;          // it stands on its tracks
  field.add(m.root);

  // Hits all over the engine's two boxes, at three angles of the gun.
  const tried = [];
  for (const [box, part, mid] of [['hull', hull, [0, 0, hull.hull_up]], ['turret', turret, m.turretAt]]) {
    const dims = [part.length / 2, part.width / 2, part.height / 2];
    for (const [face, axis, end] of [['front', 0, 1], ['rear', 0, -1], ['left', 1, 1], ['right', 1, -1], ['top', 2, 1]]) {
      for (const u of [-0.97, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 0.97]) for (const v of [-0.95, -0.6, -0.2, 0.2, 0.6, 0.95]) {
        const p = [u, v]; p.splice(axis, 0, end);
        const before = m.marks.length;
        m.addMark({ box, face, result: 'through', t: 0 }, p.map((k, a) => k * dims[a] + mid[a]), [-0.2, 0, 0.2][before % 3]);
        assert.equal(m.marks.length, before + 1, `${name}: a hit on the ${box} ${face} left no mark`);
        tried.push({ box, face, u, v });
      }
    }
  }

  const seen = new Map();
  for (const look of ['whole', 'left', 'knocked', 'burnt', 'blown', 'whole']) {
    m.update(100, pose, { ...fighting, ...LOST[look] }, 99, null);
    assert.equal(m.look, look, `${name}, ${look}`);
    const solid = solids(m.root);
    m.marks.forEach(({ mesh }, i) => {
      const { box, face, u, v } = tried[i], where = `${name}, ${look}: ${box} ${face} ${u} ${v} (mark at ${mesh.position.toArray().map((k) => k.toFixed(2))})`;
      if (!mesh.visible) { assert.equal(look, 'blown', `${where}: gone`); gone += 1; return; }          // with the roof or a stowage
      const far = off(mesh, solid);
      assert.ok(far < 0.12, `${where} is ${far.toFixed(2)} m from any surface`);
      marks += 1;
    });
    const numbers = [];
    field.traverseVisible((o) => { if (o.isMesh && m.numbers.includes(o.material)) numbers.push(o); });
    assert.ok(numbers.length === 2, `${name}, ${look}: ${numbers.length} numbers`);
    for (const o of numbers) assert.ok(off(o, solid) < 0.12, `${name}, ${look}: a number hangs in the air`);
    const now = `${verts(m.body.geometry)} ${verts(m.top.geometry)} ${m.gun.rotation.y.toFixed(3)} ${m.grime.uDull.value}`;
    if (seen.has(look)) assert.equal(now, seen.get(look), `${name}: whole again when one goes back in time`);
    seen.set(look, now);
  }
  assert.equal(new Set(seen.values()).size, 5, `${name}: two causes look the same`);

  // A blown-up one is torn open where it stands: wider or changed in shape, not without its casemate.
  const bounds = (g) => { g.computeBoundingBox(); return g.boundingBox; };
  const was = bounds(m.looks.get('whole').body).clone(), blown = bounds(m.looks.get('blown').body);
  assert.ok(Math.max(blown.max.y - was.max.y, was.min.y - blown.min.y, blown.max.z - was.max.z) > 0.2, `${name}: blown up it looks as tall and as wide as before`);
  assert.ok(blown.max.y - was.max.y < 1.3 && was.min.y - blown.min.y < 1.3 && blown.max.z - was.max.z < 1.3, `${name}: its plates fly far`);

  // The barrel sinks when it is lost, no further than to lie over the nose.
  const sink = (look) => { m.update(100, pose, { ...fighting, ...LOST[look] }, 99, null); return m.gun.rotation.y; };
  assert.ok(sink('knocked') > sink('whole') + 0.05 && sink('blown') > 0.05, `${name}: how the gun hangs`);

  // Only the gun (and what stands on the turning mount) turns with the engine's turret; the walls stay.
  const at = (yaw) => { m.update(100, { ...pose, turret: yaw }, fighting, 99, null); m.root.updateMatrixWorld(true); return [m.body.matrixWorld.clone(), m.gun.getWorldPosition(new THREE.Vector3()), new THREE.Box3().setFromObject(m.barrel, true).max.clone()]; };
  const [b0, g0, tip0] = at(0), [b1, g1, tip1] = at(0.2);
  assert.deepEqual(b1.elements, b0.elements, `${name}: the walls turn`);
  assert.ok(tip1.y - tip0.y > 0.1 && g1.distanceTo(g0) < 0.3, `${name}: the gun does not turn`);

  // The flash is where the barrel ends, however it is laid.
  for (const [yaw, elevation] of [[0, 0], [0.15, 0.2], [-0.2, -0.08]]) {
    const p = { ...pose, turret: yaw, gun: elevation };
    m.update(100, p, fighting, 99, null); m.root.updateMatrixWorld(true);
    const muzzle = new THREE.Vector3(...m.muzzleAt(p)), tip = new THREE.Vector3(m.size.gun.length, 0, 0).applyMatrix4(m.gun.matrixWorld);
    assert.ok(muzzle.distanceTo(tip) < 1e-6, `${name}: the muzzle is ${muzzle.distanceTo(tip).toFixed(2)} m from the flash`);
  }
  m.update(100, { ...pose }, fighting, 99, null); m.root.updateMatrixWorld(true);
  const box = new THREE.Box3(); m.barrel.children.forEach((o) => box.expandByObject(o, true));
  assert.ok(Math.abs(box.max.x - m.root.position.x - m.grime.uMuzzle.value) < 0.02, `${name}: soot counts from ${m.grime.uMuzzle.value}, its muzzle is at ${box.max.x - m.root.position.x}`);

  // Who is seen: at work, loading, down, lost and gone.
  const open = turret.open, men = () => Object.fromEntries([...m.crew].map(([who, man]) => [who, man.visible]));
  assert.deepEqual([...m.crew.keys()].sort(), open ? ['commander', 'gunner', 'loader'] : ['commander', 'loader'], `${name}: who is seen`);
  const picture = () => [...m.crew].map(([, man]) => { man.updateMatrixWorld(true); return `${man.visible} ${man.geometry.uuid} ${man.matrixWorld.elements.map((k) => k.toFixed(3))}`; }).join('|');
  const moment = (state, since = 99, duck = false) => { m.update(100, pose, { ...fighting, ...state }, since, null, duck); return picture(); };
  const loads = [99, 0.2, 2, 5].map((since) => moment({}, since));
  assert.ok(new Set(loads).size >= (open ? 3 : 2), `${name}: nobody is seen loading`);
  assert.notEqual(moment({}, 99, true), loads[0], `${name}: nobody ducks`);
  assert.notEqual(moment({ crew: { ...fighting.crew, loader: 'lost' } }), loads[0], `${name}: a lost man stands as before`);
  assert.notEqual(moment({ crew: { ...fighting.crew, commander: 'hurt' } }), loads[0], `${name}: a hurt man stands as before`);
  // Behind closed plate a man is still seen over the roof when he is hurt or lost.
  if (!open) for (const state of ['hurt', 'lost']) for (const who of ['commander', 'loader']) {
    moment({ crew: { ...fighting.crew, [who]: state } });
    const man = m.crew.get(who), top = new THREE.Box3().setFromObject(man, true).max.z - m.frame.getWorldPosition(new THREE.Vector3()).z;
    assert.ok(man.visible && top > drawn.roof.z + 0.12, `${name}: its ${state} ${who} is under the roof (${top.toFixed(2)})`);
  }
  moment({ status: 'abandoned', reason: 'one crew member left', crew: { ...fighting.crew, loader: 'lost' } });
  assert.deepEqual(men(), open ? { gunner: false, commander: false, loader: true } : { commander: false, loader: true }, `${name}: who is left in a lost one`);
  moment(LOST.blown);
  assert.ok(Object.values(men()).every((v) => !v), `${name}: somebody stands in a blown-up one`);
  // No machine gun is drawn, and nothing of one.
  assert.equal(spec.turret.mg, false);
}

// ---- a real battle in which both kinds blow up -----------------------------------------
{
  const read = (...n) => JSON.parse(readFileSync(join(run, ...n), 'utf8'));
  const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), ground = new Ground(read('arena.json'));
  const events = [];
  for (const n of readdirSync(join(run, 'rounds')).sort()) { const round = read('rounds', n); events.push(...round.events); replay.addRound(round); }
  const scene = new THREE.Scene(), machines = new Map([...replay.units.values()].map((u) => [u.id, new Machine3D(u, '#3a6ea5', { ground, suspension: replay.parts.suspension })]));
  for (const u of replay.units.values()) {
    scene.add(machines.get(u.id).root);
    for (const hit of u.hits) machines.get(u.id).addMark(hit, replay.toHull(u.id, hit.t, hit.pos), replay.pose(u.id, hit.t).turret);
  }
  const effects = new Effects(scene, replay, ground, machines);
  effects.sync();
  const blown = events.filter((e) => e.type === 'explode' && machines.get(e.unit).casemate);
  assert.deepEqual([...new Set(blown.map((e) => replay.units.get(e.unit).spec.hull_id))].sort(), ['assault_gun', 'tank_destroyer'], 'the battle blows up one of each');
  for (const e of blown) {
    const t = e.t + 3, m = machines.get(e.unit), state = replay.condition(e.unit, t);
    assert.ok(e.turret === null && !state.turretOff, `${e.unit}: a turret off a casemate`);
    assert.equal(effects.flight(e.unit, t), null, `${e.unit}: something is thrown`);
    m.update(t, replay.pose(e.unit, t), state, 99, effects.flight(e.unit, t));
    assert.equal(m.look, 'blown', e.unit);
    // The marks of the battle's own hits lie on something.
    const solid = solids(m.root);
    for (const { mesh } of m.marks) assert.ok(!mesh.visible || off(mesh, solid) < 0.12, `${e.unit}: a mark of the battle hangs in the air`);
  }
  const fired = events.filter((e) => e.type === 'shot' && machines.get(e.unit).casemate);
  assert.ok(fired.length > 3, 'they shoot');
  for (const e of fired) {
    const m = machines.get(e.unit), muzzle = m.muzzleAt(replay.pose(e.unit, e.t));
    const far = Math.hypot(...muzzle.map((v, i) => v - e.pos[i]));
    assert.ok(far < 0.6, `${e.unit} at ${e.t}: its flash is ${far.toFixed(2)} m from where the shell starts`);
  }
}
console.log(`ok ${marks} marks, ${gone} gone with what they were on`);
