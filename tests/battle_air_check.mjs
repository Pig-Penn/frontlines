// node battle_air_check.mjs VIEWER SPECS RUN...: planes and anti-aircraft guns as a battle shows them (contracts 14).
// SPECS holds {plane kinds of the catalog, specs of the two guns, muzzles by the engine}, RUNs are battles with both.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file, ...runs] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { SKY_GUNS, SkyGun3D } = await load('battle', 'skyguns.js');
const { PLANES } = await load('battle', 'planes.js');
const { SIZES } = await load('battle', 'vehicles.js');
const { Aircraft } = await load('battle', 'aircraft.js');
const { Machine3D } = await load('battle', 'machines.js');
const { Effects } = await load('battle', 'effects.js');
const { Replay, Ground } = await load('battle', 'replay.js');
const { orderText, planeWord, story } = await load('battle', 'panels.js');
const { kinds, guns, muzzles } = JSON.parse(readFileSync(file, 'utf8'));
const plain = (x) => JSON.parse(JSON.stringify(x));

// Sizes: as in the drawings, and as in the engine.
for (const [hull, { drawing, size }] of Object.entries(SKY_GUNS)) assert.deepEqual(plain(size), plain(SIZES[drawing]), `${hull} is not as ${drawing} has it`);
assert.deepEqual(Object.keys(kinds).sort(), Object.keys(PLANES).sort());
for (const [kind, k] of Object.entries(kinds)) {
  assert.ok(Math.abs(k.length - PLANES[kind].length) < 0.01 && Math.abs(k.span - PLANES[kind].width) < 0.01, `${kind}: not the size it is drawn`);
  if (Object.keys(k.stores).length) assert.deepEqual(Object.keys(k.stores).sort(), [...PLANES[kind].versions].sort());
}

// The guns: whole, hurt, burnt and blown up, forward and back; the flash is where the engine fires from.
const fighting = { parts: {}, crew: { gunner: 'ok', commander: 'ok', loader: 'ok', driver: 'ok' }, status: 'fighting', reason: '', fire: null, since: 0, turretOff: false };
for (const [name, spec] of Object.entries(guns)) {
  const m = new SkyGun3D({ id: 'b3', side: 'b', spec }, '#3a6ea5', { ground: { height: () => 0 } }), field = new THREE.Group();
  field.add(m.root);
  for (const { turret, gun, at } of muzzles[name]) {
    const pose = { pos: [0, 0, 0], rot: [1, 0, 0, 0], turret, gun, left: 0, right: 0, steer: 0 };
    m.update(5, pose, fighting, 99, null);
    m.root.updateMatrixWorld(true);
    const here = new THREE.Vector3(...m.muzzleAt(pose)), tip = new THREE.Vector3(m.size.gun.length, 0, 0).applyMatrix4(m.gun.matrixWorld);
    assert.ok(here.distanceTo(tip) < 1e-6, `${name}: the flash is ${here.distanceTo(tip).toFixed(2)} m off the barrel`);
    assert.ok(here.distanceTo(new THREE.Vector3(...at)) < 0.35, `${name}: the shell starts ${here.distanceTo(new THREE.Vector3(...at)).toFixed(2)} m from the drawn muzzle at ${turret}, ${gun}`);
  }
  const pose = { pos: [0, 0, 0], rot: [1, 0, 0, 0], turret: 0.4, gun: 0.7, left: 3, right: 3, steer: 0.1 }, seen = new Map();
  const looks = { whole: {}, lost: { crew: { ...fighting.crew, loader: 'lost' } }, left: { status: 'abandoned', since: 1 }, burnt: { status: 'abandoned', since: 1, fire: 0 }, blown: { status: 'destroyed', since: 1, turretOff: true } };
  for (const look of [...Object.keys(looks), 'whole', 'left']) {
    m.update(200, pose, { ...fighting, ...looks[look] }, 99, null);
    const now = [m.gun.rotation.y.toFixed(3), m.grime.uBurn.value.toFixed(3), m.grime.uDull.value, m.look, [...m.crew.values()].map((man) => man.visible && `true ${man.rotation.y.toFixed(2)} ${man.geometry.uuid}`)].join();
    if (seen.has(look)) assert.equal(now, seen.get(look), `${name}, ${look}: not the same again`);
    seen.set(look, now);
  }
  assert.equal(new Set(seen.values()).size, 5, `${name}: two states look alike`);
  assert.ok(!seen.get('blown').includes('true') && !seen.get('left').includes('true') && seen.get('lost').includes('true'), `${name}: who is seen`);
}

const happened = { drops: 0, bombsDown: 0, hits: 0, crashes: 0, hurt: 0, tracers: 0, airbursts: 0 };
for (const run of runs) {
  const read = (name) => JSON.parse(readFileSync(join(run, name), 'utf8')), arena = read('arena.json');
  const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), rounds = [];
  replay.places = arena.places; replay.works = arena.works || [];
  for (const name of readdirSync(join(run, 'rounds')).sort()) { const r = read(join('rounds', name)); if (r.round) { rounds.push(r); replay.addRound(r); } }
  assert.ok(replay.planes.size);
  for (const round of rounds) {
    const { t0, dt, ids, poses } = round.planes;
    for (let i = 3; i < poses.length; i += 7) ids.forEach((id, k) => {
      const t = t0 + i * dt, want = poses[i].slice(k * 8, k * 8 + 8), pose = replay.pose(id, t + 1e-7);
      assert.equal(replay.aloft(id, t + 1e-6), want[7] > 0, `${id} at ${t}`);
      if (want[7]) assert.ok(Math.hypot(...pose.pos.map((v, n) => v - want[n])) < 0.05, `${id} at ${t} is not where the file has it`);
    });
    for (const p of round.state.planes) {
      const c = replay.condition(p.id, replay.rounds.find((r) => r.n === round.round).end), t = replay.rounds.find((r) => r.n === round.round).end;
      assert.equal(c.status, p.status); assert.deepEqual(plain(c.parts), p.parts);
      const before = t - 1e-6;               // what is fired at the very end is told by the next round
      if (p.on && p.status === 'fighting') { assert.equal(replay.storesLeft(p.id, before), p.stores, `${p.id} after round ${round.round}: bombs`); assert.equal(replay.roundsLeft(p.id, before), p.rounds, `${p.id}: rounds`); }
    }
  }
  // The picture is a function of the time: forward, and back again.
  const scene = Object.assign(new THREE.Scene(), { fog: new THREE.FogExp2('#ffffff', 0.001) }), ground = new Ground(arena), poses = new Map([...replay.planes.keys()].map((id) => [id, { pos: [0, 0, 0], rot: [1, 0, 0, 0] }]));
  const planes = new Aircraft(scene, replay, ground, { a: '#b5483a', b: '#3a6ea5' }), machines = new Map([...replay.units.values()].map((u) => {
    const land = { ground, suspension: replay.parts.suspension };
    return [u.id, SKY_GUNS[u.spec.hull_id] ? new SkyGun3D(u, '#3a6ea5', land) : new Machine3D(u, '#3a6ea5', land)];
  }));
  const effects = new Effects(scene, replay, ground, machines);
  const drawAir = effects._airburst;
  effects._airburst = (...given) => { happened.airbursts += given[1] === 1; return drawAir.apply(effects, given); };
  effects.sync();
  const camera = new THREE.PerspectiveCamera(); camera.position.set(500, 300, 100); camera.updateMatrixWorld();
  const picture = (t, view) => {
    effects.view = view; planes.update(t, view, poses); effects.update(t, camera, 300);
    return [...planes.planes.values()].map(({ model, shadow, shown }) => `${shown} ${shown ? model.root.matrixWorld && [...model.root.position.toArray(), ...model.root.quaternion.toArray()].map((v) => v.toFixed(4)) : ''} ${shown ? [shadow.visible, shadow.material.opacity.toFixed(3), model.grime.uBurn.value.toFixed(3), model.stores.map((s) => s.mesh.visible)] : ''}`).join('|')
      + ` ${planes.bombs.filter((b) => b.visible).length} ${effects.smoke.geometry.instanceCount} ${effects.glow.geometry.instanceCount} ${effects.scars.count}`;
  };
  const times = Array.from({ length: Math.floor(replay.end * 2.5) }, (_, i) => i * 0.4), first = times.map((t) => picture(t, 'both'));
  assert.ok(first.every((p) => !p.includes('NaN')), 'a number is missing');
  for (let i = times.length - 1; i >= 0; i -= 3) assert.equal(picture(times[i], 'both'), first[i], `at ${times[i]}, back in time`);
  for (const view of ['a', 'b']) for (const t of times.filter((_, i) => i % 5 === 0)) picture(t, view);
  for (const u of replay.planes.values()) {
    happened.drops += u.drops.length; happened.hits += u.hits.length; happened.crashes += u.crashed !== null; happened.hurt += u.hurtAt !== null;
    assert.ok(times.every((t) => ['On its way', 'Re-arming', 'In the air', 'Damaged', 'On fire', 'Going home', 'Damaged, going home', 'On fire, going home', 'Home, damaged', 'Shot down', 'Crashed'].includes(planeWord(replay, u.id, t))));
    if (u.crashed !== null) assert.equal(replay.flying(u.id, u.crashed + 0.1), 'down');
    const other = u.side === 'a' ? 'b' : 'a', first = u.visits.length ? u.visits[0].t : Infinity;
    assert.equal(replay.sight(other, u.id, 1).state, 'unknown');
    if (first + 8 < replay.end) { assert.equal(replay.sight(other, u.id, first + 8).state, 'seen'); assert.ok(story(replay, first + 1, 40, 'both').some((n) => n.text.startsWith(`${u.id} comes in`))); }
  }
  for (const b of replay.bombs) {
    if (!b.end) continue;
    happened.bombsDown += 1;
    assert.ok(replay.shellAt(b, (b.t + b.end.t) / 2)[2] > ground.height(b.end.pos[0], b.end.pos[1]), 'a bomb falls through the ground');
  }
  happened.tracers += replay.events.filter((e) => e.type === 'air' && e.what === 'tracer').length;
  for (const t of times.filter((_, i) => i % 25 === 0)) for (const view of ['both', 'a', 'b']) assert.ok(story(replay, t, 12, view).every((n) => n.text && !/undefined|null|NaN/.test(n.text)));
}
for (const [what, n] of Object.entries(happened)) assert.ok(n > 0, `the battles have no ${what}`);
assert.equal(orderText({ action: 'strike', target: 'b2' }), 'Strike b2');
assert.match(orderText({ action: 'patrol', to: [10, 10] }, [{ name: 'Mill', x: 10, y: 10 }]), /^Patrol over Mill$/);

// A battle without them makes none of it, and a plane the file says nothing more of stays away.
const none = new Replay({}, { a: { planes: [{ id: 'a1', design: 'X' }], plane_specs: { X: { kind_id: 'fighter', kind: {} } } } }, {});
none.addRound({ round: 1, frames: { t0: 0, dt: 0.1, ids: [], poses: [[], []] }, events: [{ type: 'air', t: 0.05, unit: 'a1', what: 'unheard of' }, { type: 'air', t: 0.05, unit: 'zz', what: 'hit' }] });
assert.equal(none.aloft('a1', 0.05), false); assert.equal(none.flying('a1', 0.05), 'away'); none.pose('a1', 0.05);
console.log('ok', JSON.stringify(happened));
