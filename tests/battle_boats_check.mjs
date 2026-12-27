// node battle_boats_check.mjs VIEWER SPECS RUN...: boats as a battle shows them (contracts 15).
// SPECS holds {hulls of the catalog, designs: {name: {spec, muzzles by the engine}}}, RUNs are battles with boats.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, file, ...runs] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js');
const { BOATS } = await load('battle', 'boats.js');
const { BoatShown, Fleet } = await load('battle', 'fleet.js');
const { SKY_GUNS, SkyGun3D } = await load('battle', 'skyguns.js');
const { Machine3D } = await load('battle', 'machines.js');
const { Effects } = await load('battle', 'effects.js');
const { Replay, Ground } = await load('battle', 'replay.js');
const { story } = await load('battle', 'panels.js');
const { hulls, designs } = JSON.parse(readFileSync(file, 'utf8'));

// Sizes: the engine's are the drawing's.
for (const [kind, hull] of Object.entries(hulls)) {
  const size = BOATS[kind];
  assert.ok(Math.abs(hull.length - size.length) < 0.01 && Math.abs(hull.width - size.width) < 0.01 && Math.abs(hull.boat.draught - size.draught) < 0.01, `${kind}: not the size it is drawn`);
  assert.deepEqual(hull.boat.mounts.map((m) => m.x), size.mounts.map((m) => m.x), `${kind}: where its guns stand`);
  hull.boat.mounts.forEach((m, i) => { const arc = m.arc > 6.3 ? m.arc * Math.PI / 180 : m.arc; assert.ok(Math.abs(arc - size.mounts[i].arc) < 0.02, `${kind}: how far gun ${i + 1} turns`); });
}

// The guns are drawn where the engine fires from; what has happened to a boat is seen, forward and back.
for (const [name, { spec, muzzles }] of Object.entries(designs)) {
  const replay = new Replay({}, { a: { machines: [{ id: 'a1', design: name, x: 0, y: 0, heading: 0 }], specs: { [name]: spec }, designs: {} } }, {}), unit = replay.units.get('a1');
  const boat = new BoatShown(unit, '#b5483a', replay), sea = new THREE.Group(); sea.add(boat.root);
  const still = { pos: [0, 0, 0], rot: [1, 0, 0, 0], turret: 0, gun: 0, aft: 0, aftGun: 0, rudder: 0, screws: 0, water: 0, speed: 0 }, state = replay.condition('a1', 0);
  for (const { aft, turret, gun, at } of muzzles) {
    const pose = { ...still, ...(aft ? { aft: turret, aftGun: gun } : { turret, gun }) };
    boat.update(1, pose, state, 99, null);
    const m = boat.mounts[aft ? 1 : 0], tip = boat.at(`muzzle ${aft ? 2 : 1}`), here = new THREE.Vector3(...boat.muzzleAt(pose, aft));
    assert.ok(here.distanceTo(tip) < 1e-6, `${name}: the flash is ${here.distanceTo(tip).toFixed(2)} m off the barrel`);
    assert.ok(here.distanceTo(new THREE.Vector3(...at)) < 0.75, `${name}, ${aft ? 'second' : 'first'} gun: the shell starts ${here.distanceTo(new THREE.Vector3(...at)).toFixed(2)} m from the drawn muzzle at ${turret}, ${gun}`);
    assert.ok(m.turret.visible);
  }
  const looks = { whole: {}, left: { status: 'abandoned', since: 1 }, burnt: { status: 'abandoned', since: 1, fire: 0 }, sunk: { status: 'destroyed', reason: 'sunk', since: 1 }, blown: { status: 'destroyed', since: 1, turretOff: true, reason: 'ammunition exploded' } };
  const seen = new Map(), show = (look) => { boat.update(200, still, { ...state, ...looks[look] }, 99, null); return [boat.look, boat.grime.uBurn.value.toFixed(3), [...boat.crew.values()].map((man) => man.visible), boat.flag.visible, boat.mounts[0].gun.rotation.y.toFixed(3)].join(); };
  for (const look of [...Object.keys(looks), 'whole', 'left']) { const now = show(look); if (seen.has(look)) assert.equal(now, seen.get(look), `${name}, ${look}: not the same again`); seen.set(look, now); }
  assert.equal(new Set(seen.values()).size, 5, `${name}: two states look alike`);
  assert.ok(Number(seen.get('sunk').split(',')[1]) < 0.1, `${name}: sunk without a fire, and black`);
  assert.equal(boat.mounts[1]?.turret.visible ?? false, !!spec.aft);
}

const happened = { ramps: 0, landed: 0, home: 0, aboard: 0, torpedoes: 0, holes: 0, closed: 0, sunk: 0, water: 0, second: 0, splashes: 0 };
for (const run of runs) {
  const read = (name) => JSON.parse(readFileSync(join(run, name), 'utf8')), arena = read('arena.json');
  const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), rounds = [];
  replay.places = arena.places; replay.works = arena.works || [];
  for (const name of readdirSync(join(run, 'rounds')).sort()) { const r = read(join('rounds', name)); if (r.round) { rounds.push(r); replay.addRound(r); } }
  const boats = [...replay.units.values()].filter((u) => u.boat);
  assert.ok(boats.length);
  for (const round of rounds) {
    const { t0, dt, ids, poses } = round.boats;
    for (let i = 3; i < poses.length; i += 7) ids.forEach((id, k) => {
      const want = poses[i].slice(k * 5, k * 5 + 5), pose = replay.pose(id, t0 + i * dt + 1e-7);
      for (const [n, name] of [[0, replay.units.get(id).boat.hold ? 'ramp' : 'aft'], [1, 'aftGun'], [2, 'rudder'], [4, 'water']]) assert.ok(Math.abs(pose[name] - want[n]) < 0.01, `${id}: ${name} at ${t0 + i * dt}`);
    });
    const end = replay.rounds.find((r) => r.n === round.round).end;
    for (const b of round.state.boats) {
      const c = replay.condition(b.id, end), u = replay.units.get(b.id);
      assert.equal(replay.holesOpen(b.id, end), b.holes.length, `${b.id} after round ${round.round}: holes`);
      assert.equal(replay.torpedoesLeft(b.id, end), b.torpedoes, `${b.id}: torpedoes`);
      assert.equal(u.sunk !== null && u.sunk <= end, b.sunk !== null, `${b.id}: sunk`);
      for (const [name, want] of Object.entries({ ...b.aft?.parts })) assert.equal(c.parts[`aft_${name}`], u.blasts.some((e) => e.t <= end) ? 'out' : want, `${b.id}: aft_${name}`);
      for (const [name, want] of Object.entries({ ...b.aft?.crew })) assert.equal(c.crew[`aft_${name}`], want, `${b.id}: aft_${name}`);
      happened.water += b.water > 1;
    }
  }
  // The picture is a function of the time: forward, and back again.
  const scene = Object.assign(new THREE.Scene(), { fog: new THREE.FogExp2('#ffffff', 0.001) }), ground = new Ground(arena);
  const machines = new Map([...replay.units.values()].map((u) => {
    const land = { ground, suspension: replay.parts.suspension }, m = u.boat ? new BoatShown(u, '#3a6ea5', replay) : SKY_GUNS[u.spec.hull_id] ? new SkyGun3D(u, '#3a6ea5', land) : new Machine3D(u, '#3a6ea5', land);
    scene.add(m.root); return [u.id, m];
  }));
  const effects = new Effects(scene, replay, ground, machines), fleet = new Fleet(scene, replay, arena, ground, machines), camera = new THREE.PerspectiveCamera(); effects.level = arena.sea.level;
  effects.sync(); fleet.sync(); camera.position.set(500, 300, 100); camera.updateMatrixWorld();
  assert.equal(fleet.sea.boats.length, boats.length);
  const picture = (t, view) => {
    effects.view = fleet.view = view;
    for (const u of boats) { const m = machines.get(u.id); m.show(replay.drawn(view, u.id, t)); if (m.shown) m.update(t, replay.pose(u.id, t), replay.condition(u.id, t), 99, effects.flight(u.id, t), false, replay.use(u.id, t)); }
    fleet.update(t, camera); effects.update(t, camera, 300);
    const of = (o) => [...o.position.toArray(), ...o.quaternion.toArray()].map((v) => v.toFixed(4)).join();
    return boats.map((u) => { const m = machines.get(u.id); return m.shown ? [of(m.root), of(m.frame), ...m.mounts.map((g) => `${of(g.turret)} ${of(g.gun)} ${g.barrel.position.x.toFixed(3)}`), m.grime.uBurn.value.toFixed(3), m.screws.map((s) => s.group.rotation.x.toFixed(3)), m.stores.map((s) => s.mesh.visible), m.turret.parent === scene, m.look].join(' ') : 'none'; }).join('|')
      + fleet.meshes.map((m) => (m.visible ? of(m) : '-')).join(' ') + ` ${effects.smoke.geometry.instanceCount} ${effects.glow.geometry.instanceCount} ${effects.scars.count}`;
  };
  const times = Array.from({ length: Math.floor(replay.end * 2.5) }, (_, i) => i * 0.4), first = times.map((t) => picture(t, 'both'));
  assert.ok(first.every((p) => !p.includes('NaN')), 'a number is missing');
  for (let i = times.length - 1; i >= 0; i -= 3) assert.equal(picture(times[i], 'both'), first[i], `at ${times[i]}, back in time`);
  for (const view of ['a', 'b']) for (const t of times.filter((_, i) => i % 5 === 0)) { picture(t, view); assert.ok(boats.every((u) => machines.get(u.id).shown === replay.drawn(view, u.id, t))); }
  for (const u of boats) {
    happened.holes += u.holes.length; happened.sunk += u.sunk !== null; happened.second += u.shots.some((e) => e.aft);
    happened.closed += replay.events.filter((e) => e.type === 'sea' && e.unit === u.id && e.what === 'closed').length;
    assert.ok(times.every((t) => replay.pose(u.id, t).pos[2] < arena.sea.level + 0.5), `${u.id} flies`);
    if (u.sunk !== null) assert.ok(story(replay, u.sunk + 0.1, 40, 'both').some((n) => n.text === `${u.id} goes down`));
  }
  for (const run_ of replay.torpedoes) {
    happened.torpedoes += 1;
    assert.equal(replay.torpedoAt(run_, run_.t - 0.1), null);
    const [x, y] = replay.torpedoAt(run_, run_.t + 0.5); assert.ok(ground.height(x, y) < arena.sea.level, 'a torpedo on land');
    if (run_.end !== null) { assert.equal(replay.torpedoAt(run_, run_.end + 0.1), null); assert.ok(replay.torpedoAt(run_, run_.end)); }
  }
  // Men stand in their boat until they come ashore, and nobody else does.
  for (const u of boats.filter((b) => b.boat.hold)) {
    for (const t of times) happened.ramps += replay.pose(u.id, t).ramp > 0.99;
    const who = replay.aboard(u.id, 0), q = replay.squads.get(who), land = u.lands[0];
    assert.ok(q, `${u.id} has nobody aboard`);
    assert.equal(replay.shown(u.side === 'a' ? 'b' : 'a', who, 0), false);
    for (const t of times.filter((_, i) => i % 9 === 0)) {
      if (land && t > land.t - 8) break;
      picture(t, 'both'); happened.aboard += 1;
      const at = replay.pose(who, t).pos, deck = fleet.deck(at[0], at[1], t), floor = replay.pose(u.id, t).pos[2] + BOATS.landing_craft.hold.floor;
      assert.ok(deck !== null && Math.abs(deck - floor) < 1e-6, `${who} is not in ${u.id} at ${t}`);
    }
    if (land) { happened.landed += 1; assert.equal(replay.aboard(u.id, land.t), null);
      // Then it goes home, as the file's own order says, and nothing sends it to the beach any more.
      if (replay.order(u.id, land.t - 0.1)?.order.action === 'land') happened.home += 1;
      for (const t of times) assert.ok(t < land.t || replay.order(u.id, t)?.order.action !== 'land', `${u.id} still lands at ${t}`);
      const lost = replay.condition(u.id, land.t).status !== 'fighting', told = story(replay, land.t + 0.1, 40, 'both').map((n) => n.text);
      const words = lost ? `${who} gets ashore from the wreck of ${u.id}` : `${who} comes ashore from ${u.id}`;
      assert.equal(told.includes(words), replay.condition(who, land.t + 0.01).status === 'fighting', `${words}: ${told}`);      // nothing of those who gave up on the way
    }
  }
  happened.splashes += fleet.sea.splashes.length;
  for (const t of times.filter((_, i) => i % 25 === 0)) for (const view of ['both', 'a', 'b']) assert.ok(story(replay, t, 12, view).every((n) => n.text && !/undefined|null|NaN/.test(n.text)));
}
for (const [what, n] of Object.entries(happened)) assert.ok(n > 0, `the battles have no ${what}`);

// Files that say less than they should, or something new, break nothing.
const [name, { spec }] = Object.entries(designs)[0], bare = new Replay({}, { a: { machines: [{ id: 'a1', design: name, x: 0, y: 0, heading: 0 }], specs: { [name]: spec } } }, {});
assert.equal(bare.pose('a1', 0).water, 0);
bare.addRound({ round: 1, frames: { t0: 0, dt: 0.1, ids: [], poses: [[], []] }, events: [{ type: 'sea', t: 0.05, unit: 'a1', what: 'unheard of' }, { type: 'sea', t: 0.05, unit: 'zz', what: 'sinks' }, { type: 'sea', t: 0.05, unit: 'a1', what: 'spent', shell: 99 }] });
assert.equal(bare.pose('a1', 0.05).aft, 0); assert.equal(bare.holesMade('a1', 1), 0);
// The file leaves the after gun of a boat that blew up whole: its panel does not mend it at the end of the round.
const whole = Object.fromEntries(Object.keys(spec.aft.turret.inside).map((part) => [part, 'ok']));
bare.addRound({ round: 2, frames: { t0: 0.2, dt: 0.1, ids: [], poses: [[], []] }, events: [{ type: 'explode', t: 0.25, unit: 'a1', pos: [0, 0, 0], turret: [0, 0, 9] }], state: { boats: [{ id: 'a1', aft: { parts: whole, crew: {} }, holes: [], torpedoes: 0, sunk: null }] } });
for (const t of [0.25, bare.end, 9]) assert.equal(bare.condition('a1', t).parts.aft_breech, 'out', `the after gun of a boat that blew up, at ${t}`);
console.log('ok', JSON.stringify(happened));
