// Sheets of every machine, crew pose and soldier, one row each and a column a
// view, all drawn by the battle viewer's own modules. See serve.py.

import * as THREE from './viewer/vendor/three.module.min.js';
import { Machine3D } from './viewer/battle/machines.js';
import { CREW_POSES, crewGeometry } from './viewer/battle/crew.js';
import { DRESSES, DRESSES2 } from './viewer/battle/men.js';
import { TowedGun3D } from './viewer/battle/towed.js';
import { SIZES, Vehicle3D } from './viewer/battle/vehicles.js';
import { Team3D } from './viewer/battle/teams.js';
import { WORKS, bunker, barbedWire, obstacles, openGround, sandbagWall, trench, workOf } from './viewer/battle/fortifications.js';
import { HANGAR, Plane3D } from './viewer/battle/hangar.js';
import { PLANES } from './viewer/battle/planes.js';
import { BOATS, Boat3D } from './viewer/battle/boats.js';
import { Sea } from './viewer/battle/water.js';
import { Ground } from './viewer/battle/replay.js';
import { P_AT, loadOf, manGeometry, posture, settle } from './viewer/battle/squads.js';

const asked = new URLSearchParams(location.search);
const SIDE = asked.get('side') === 'b' ? '#3a6ea5' : '#b5483a';
const COLORS = ['#b5483a', '#3a6ea5'];
const flat = { height: () => 0 };

// yaw: where the camera is, from the front; pitch: how high.
const VIEWS = {
  front: { yaw: 0.6, pitch: 0.32 }, back: { yaw: Math.PI - 0.6, pitch: 0.4 }, side: { yaw: Math.PI / 2, pitch: 0.05 },
  above: { yaw: 0.9, pitch: 1.3 }, usual: { yaw: 0.9, pitch: 0.5 },
};
const MACHINE = { far: { front: 15, back: 15, side: 18, above: 17, usual: 34 }, at: 1.1 };
const MAN = { far: { front: 4.6, back: 4.6, side: 4.6, above: 4.6, usual: 24 }, at: 0.7 };

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
scene.background = new THREE.Color('#aab4ac');
scene.add(new THREE.HemisphereLight('#cfdcea', '#7d7552', 1.9));
const sun = new THREE.DirectionalLight('#ffe9c4', 3.1);
sun.position.set(14, -18, 30);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -9, right: 9, bottom: -9, top: 9, far: 80 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.03;
const ground = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.MeshStandardMaterial({ color: '#8a8460', roughness: 1 }));
ground.receiveShadow = true;
scene.add(sun, ground);
const camera = new THREE.PerspectiveCamera(30, 1.5, 0.3, 500);
camera.up.set(0, 0, 1);

function shoot(view, how) {
  const { yaw, pitch } = { ...VIEWS[view], ...how.turn?.[view] }, d = how.far[view];
  camera.position.set(d * Math.cos(pitch) * Math.cos(yaw), d * Math.cos(pitch) * Math.sin(yaw), how.at + d * Math.sin(pitch));
  camera.lookAt(0, 0, how.at);
  renderer.render(scene, camera);
  return renderer.domElement;
}

/** A sheet: a row for each of `rows`, a column for each of `columns`; `draw(row)` sets the row up and gives its `picture(column)`. */
async function sheet(name, title, columns, rows, draw, W = 360, H = 240) {
  if (!rows.length || !name.includes(asked.get('only') || '')) return 0;
  renderer.setSize(W, H, false);
  camera.aspect = W / H;
  camera.updateProjectionMatrix();
  const canvas = document.createElement('canvas');
  canvas.width = W * columns.length;
  canvas.height = 22 + H * rows.length;
  const g = canvas.getContext('2d');
  g.fillStyle = '#1f2120';
  g.fillRect(0, 0, canvas.width, 22);
  g.fillStyle = '#fff';
  g.font = 'bold 14px sans-serif';
  columns.forEach((c, i) => g.fillText(c, i * W + 8, 16));
  for (let y = 0; y < rows.length; y++) {
    const cell = draw(rows[y]);
    columns.forEach((column, x) => g.drawImage(cell.picture(column), x * W, 22 + y * H));
    g.fillStyle = '#111';
    g.fillText(rows[y].label, 8, 22 + y * H + 18);
    cell.clear?.();
    await new Promise((ok) => setTimeout(ok, 0));       // let the page breathe
  }
  const head = document.createElement('h2');
  head.textContent = title;
  document.getElementById('sheets').append(head, canvas);
  if (asked.get('save')) await post(`/save?name=${name}.png`, canvas.toDataURL('image/png'));
  return 1;
}

async function post(to, body) {
  const answer = await fetch(to, { method: 'POST', body });
  if (!answer.ok) throw new Error(`${to}: ${answer.status}`);
}

function machine(spec, suspension, state = {}, ducking = false, { id = 'a1', color = SIDE, use = undefined, hits = [], flown = null } = {}) {
  const m = new Machine3D({ id, side: id[0], spec, gauge: 1 }, color, { ground: flat, suspension });
  const h = spec.hull, z = h.fixed ? h.height / 2 : h.height / 2 - h.hull_up + h.clearance;
  const pose = { pos: [0, 0, z], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 };
  for (const [box, face, x, y, z, result = 'through'] of hits) m.addMark({ box, face, result, t: 0 }, [x, y, z], 0);
  if (flown) scene.add(m.root);
  m.update(100, pose, { parts: {}, crew: {}, status: 'fighting', fire: null, since: 0, ...state }, 99, flown, ducking, use);
  return m;
}

/** A machine as a cell of a sheet, taken out of the scene again afterwards. */
function standing(m, views) {
  scene.add(m.root);
  return {
    picture: views,
    clear() {
      scene.remove(m.root, m.turret);
      for (const g of [m.root, m.turret]) g.traverse((x) => { x.geometry?.dispose(); x.material?.map?.dispose(); x.material?.dispose(); });
    },
  };
}

const STATES = ['fighting', 'lost track or wheel', 'crew hit', 'ducking', 'abandoned', 'destroyed'];

/** One machine in one state. */
function inState(spec, suspension, what) {
  const seats = Object.keys(spec.turret.inside), state = {};
  if (what === 'lost track or wheel') {
    const whole = machine(spec, suspension);
    const part = whole.tyres ? whole.tyres[0].part : whole.belts ? 'track_l' : 'breech';        // a mount has neither
    state.parts = { [part]: 'out' };
  }
  if (what === 'crew hit') state.crew = Object.fromEntries(seats.map((s, i) => [s, ['lost', 'hurt', 'ok'][i % 3]]));
  if (what === 'abandoned' || what === 'destroyed') state.status = what;
  return machine(spec, suspension, state, what === 'ducking');
}

// What is left of a machine, by what happened to it: the state in the files that gives each look (viewer/battle/wrecks.js).
const LOST = {
  'in the fight': {}, left: { status: 'abandoned' }, 'knocked out': { status: 'abandoned', parts: { engine: 'out', breech: 'out' } },
  'burnt out': { status: 'abandoned', fire: 0 }, 'blown up': { status: 'destroyed', turretOff: true },
};

function lost({ spec, color, id }, suspension, how) {
  const { hull, turret } = spec, up = hull.hull_up, [L, W] = [hull.length / 2, hull.width / 2], state = LOST[how];
  const z = up + hull.height / 2 + turret.height / 2, on = hull.fixed ? 0 : 1;
  const hits = how === 'in the fight' || how === 'left' ? [] : [['hull', 'front', L, 0.3, up + 0.1], ['hull', 'left', 0.2, W, up + 0.25], ['turret', 'front', turret.x + turret.length / 2, -0.4 - 0.1 * on, z],
    ['turret', 'left', turret.x - 0.1, turret.width / 2, z]].slice(0, hull.fixed ? 3 : 4);
  // A turret thrown off lies on its roof beside the hull.
  const flown = state.turretOff ? { pos: new THREE.Vector3(-0.6, W + 2.3, turret.height * 0.45), rot: new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.PI, 0, 0.7)) } : null;
  return machine(spec, suspension, state, false, { id, color, use: { dirt: hull.fixed ? 0 : 0.6, wear: hits.length ? 0.5 : 0.1, powder: 0.3 }, hits, flown });
}

// How far a machine is used, with the hits that go with it; a field gun does not drive, so it gets no dirt.
const USED = { new: [0, 0, 0, 0], 'half used': [0.5, 0.4, 0.4, 2], 'heavily used': [1, 1, 1, 5] };

function used({ spec, color, id }, suspension, how) {
  const { hull, turret } = spec, up = hull.hull_up, [L, W] = [hull.length / 2, hull.width / 2], [dirt, wear, powder, n] = USED[how];
  const z = up + hull.height / 2 + turret.height / 2, side = turret.width / 2;
  const hits = [['hull', 'front', L, 0.45, up + 0.1, 'stopped'], ['turret', 'left', turret.x - 0.3, side, z, 'ricochet'], ['hull', 'left', -0.6, W, up + 0.25, 'stopped'],
    ['turret', 'front', turret.x + turret.length / 2, -0.45, z, 'stopped'], ['hull', 'rear', -L, -0.4, up + 0.15, 'through']].slice(0, n);
  return machine(spec, suspension, {}, false, { id, color, use: { dirt: hull.fixed ? 0 : dirt, wear, powder }, hits });
}

function figure(geometry) {
  const mesh = new THREE.Mesh(geometry, cloth);
  mesh.castShadow = true;
  scene.add(mesh);
  return { picture: (view) => shoot(view, MAN), clear: () => scene.remove(mesh) };
}
const cloth = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });

// A man of a squad: the row of `posture` for each way he is seen. `shoulder` is a launcher up.
const MAN_POSES = [
  ['stand', 0], ['run', 1], ['kneel', 2], ['lie', 3], ['crawl', 3, { crawl: 1 }], ['aim standing', 0, { aim: 1 }],
  ['shoulder up', 2, { shoulder: true, only: 'rocket' }], ['stand to kneel', 2, { from: 0 }], ['kneel to lie', 3, { from: 2 }], ['run to lie', 3, { from: 1 }], ['stand to down', 4, { from: 0, way: 0 }], ['down on face', 4, { way: 0 }], ['down on back', 4, { way: 3 }], ['down on side', 4, { way: 2 }],
];

/** The row of numbers of a man of a squad; with `from`, he is halfway between that pose and this one. */
function manRow({ gun, pose, extra }) {
  const P = new Float32Array(P_AT.SIZE);
  posture(P, pose, gun, extra.aim || 0, extra.crawl || 0, !!extra.shoulder, { a: 0, b: 0.2, way: extra.way || 0, sw: 0, stroke: 0.6 });
  if (extra.from !== undefined) manRow({ gun, pose: extra.from, extra: {} }).forEach((v, i) => { P[i] = (P[i] + v) / 2; });
  return settle(P);
}

/** Every man of a squad in every pose. */
const posesOf = (squad) => squad.men.flatMap((man) => MAN_POSES.filter(([, , extra]) => !extra?.only || extra.only === man.gun)
  .map(([name, pose, extra]) => ({ ...man, pose, extra: extra || {}, label: `${man.gun}${man.serves ? `, serves ${man.serves}` : ''}, ${name}` })));

function soldier(row) {
  return figure(manGeometry(SIDE, manRow(row), { dress: row.dress, gun: row.gun, load: loadOf(row.gun, row.serves, row.extra.light) }));
}

/** Infantry in full and in light order, then every kind of crewman, all standing at ease; `faction` 2 for the second one's, 0 for riflemen and crews of both in turn. */
function lineup({ color, faction = 1 }) {
  const P = manRow({ gun: 'rifle', pose: 0, extra: {} }), group = new THREE.Group();
  const wearing = (dresses) => dresses.flatMap((dress) => (dress.startsWith('infantry') ? [{ dress, gun: 'rifle', load: 'pack' }, { dress, gun: 'rifle', load: 'light' }] : [{ dress }]));
  const [first, second] = [wearing(DRESSES), wearing(DRESSES2)], men = faction === 1 ? first : faction === 2 ? second : [0, 1, 2, 4].flatMap((i) => [first[i], second[i]]);
  men.forEach((what, i) => {
    const mesh = new THREE.Mesh(manGeometry(color, P, what), cloth);
    mesh.castShadow = true;
    mesh.position.set(0, (men.length / 2 - 0.5 - i) * 0.8, 0);
    group.add(mesh);
  });
  scene.add(group);
  return { picture: (view) => shoot(view, { far: { front: 5.4, back: 5.4 }, at: 0.88, turn: { front: { yaw: 0.25, pitch: 0.12 }, back: { yaw: Math.PI - 0.25, pitch: 0.2 } } }), clear: () => scene.remove(group) };
}

// A squad with every weapon at work: what each man has, how he is posed, and where he stands.
const AT_WORK = [
  [{ gun: 'rifle', pose: 0, extra: {} }, 0, 2.9], [{ gun: 'rifle', pose: 1, extra: {} }, 0.2, 2.0], [{ gun: 'rifle', pose: 2, extra: { aim: 1, light: true } }, 0.4, 1.1], [{ gun: 'mg', pose: 3, extra: {} }, 1.3, 0.1],
  [{ gun: 'rocket', pose: 2, extra: { shoulder: true } }, 0.4, -0.9], [{ gun: 'rifle', serves: 'rocket', pose: 2, extra: {} }, -0.4, -1.7], [{ gun: 'at_rifle', pose: 0, extra: {} }, 0, -2.6], [{ gun: 'rifle', serves: 'at_rifle', pose: 0, extra: {} }, 0, -3.4],
];
function atWork({ color, dress }) {
  const group = new THREE.Group();
  for (const [row, x, y] of AT_WORK) {
    const mesh = new THREE.Mesh(manGeometry(color, manRow(row), { dress, gun: row.gun, load: loadOf(row.gun, row.serves, row.extra.light) }), cloth);
    mesh.castShadow = true; mesh.position.set(x, y, 0); group.add(mesh);
  }
  scene.add(group);
  return { picture: (view) => shoot(view, { far: { front: 6.2, back: 6.2 }, at: 0.75, turn: { front: { yaw: 0.3, pitch: 0.2 }, back: { yaw: Math.PI - 0.3, pitch: 0.28 } } }), clear: () => scene.remove(group) };
}

/** A man of a dress, close enough to see his face and hands. */
function portrait({ color, what }) {
  const mesh = new THREE.Mesh(manGeometry(color, manRow({ gun: what.gun || 'rifle', pose: 0, extra: {} }), what), cloth);
  mesh.castShadow = true;
  scene.add(mesh);
  const near = { yaw: 0.55, pitch: 0.08 };
  return { picture: (view) => shoot(view, { far: { front: 1.9, back: 2.4, side: 2 }, at: 1.3, turn: { front: near, back: { yaw: Math.PI - 0.6, pitch: 0.2 } } }), clear: () => scene.remove(mesh) };
}

// ---- vehicles that are not in the game: viewer/battle/vehicles.js has the list ------

const HERE = (up, x = 0, y = 0, turn = 0) => ({ pos: [x, y, up], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)], turret: 0, gun: 0, left: 0, right: 0, steer: 0 });
const FIRST = ['truck', 'prime_mover', 'light_destroyer', 'utility_car'], SECOND = Object.keys(SIZES).filter((kind) => !FIRST.includes(kind) && !SIZES[kind].faction), FACTION2 = Object.keys(SIZES).filter((kind) => SIZES[kind].faction === 2);
const NOT_YET = Object.entries(SIZES).flatMap(([kind, size]) => size.versions.map((version) => ({ kind, version, label: `${size.name}${size.versions.length > 1 ? `, ${version}` : ''} - not in the game` })));

function vehicle({ kind, version }, { color = SIDE, id = 'a1', use, place = [0, 0, 0] } = {}) {
  const v = SIZES[kind].team ? new Team3D(kind, color, { id, version }) : new Vehicle3D(kind, color, { id, version, land: { ground: flat } });
  // The blue car's machine gun is turned to its left, to show that it can.
  v.update({ ...HERE(v.up, ...place), left: 0.3, right: 0.3, turret: kind === 'skiff' && version === 'gun' && color !== COLORS[0] ? 1.2 : 0, gun: kind === 'infantry_gun' && version === 'firing' ? 0.18 : 0 }, use);
  return v;
}

/** Things standing together for one picture: machines, vehicles and men. The sun lights `reach` metres round the middle. */
function together(things, picture, reach = 9) {
  const lit = (d) => { Object.assign(sun.shadow.camera, { left: -d, right: d, bottom: -d, top: d }); sun.shadow.camera.updateProjectionMatrix(); };
  const cells = things.map((thing) => standing(thing, null));
  lit(reach);
  return { picture, clear() { cells.forEach((cell) => cell.clear()); lit(9); } };
}

/** All four side by side with a medium tank, an armoured car and a rifleman, for their size. */
function besideOthers({ color, machines, suspension }) {
  const gap = 3.9, all = [...machines.map((spec, i) => ({ spec, id: `a${i + 1}` })), ...FIRST.map((kind, i) => ({ kind, version: SIZES[kind].versions[0], id: `a${i + 3}` }))];
  const row = [all[0], all[3], all[2], null, all[5], all[4], all[1]];             // the rifleman stands in the middle
  const things = row.map((what, i) => {
    const y = ((row.length - 1) / 2 - i) * gap;
    if (!what) {
      const mesh = new THREE.Mesh(manGeometry(color, manRow({ gun: 'rifle', pose: 0, extra: {} }), { gun: 'rifle', load: 'pack' }), cloth), root = new THREE.Group();
      mesh.castShadow = true; mesh.position.set(1.5, y, 0); root.add(mesh);
      return { root, turret: new THREE.Group() };
    }
    if (what.kind) return vehicle(what, { color, id: what.id, place: [0, y, 0] });
    const m = machine(what.spec, suspension, {}, false, { id: what.id, color });
    m.root.position.y = y;
    return m;
  });
  return together(things, (view) => shoot(view, { far: { front: 21, back: 21 }, at: 0.9, turn: { front: { yaw: 0.28, pitch: 0.24 }, back: { yaw: Math.PI - 0.28, pitch: 0.3 } } }), 19);
}

/** The second set, small things in front, with a rifleman, a light and a medium tank and the utility truck. */
function secondLineup({ color, machines, suspension }) {
  const letter = color === COLORS[0] ? 'a' : 'b', things = [];
  const row = [['infantry_tank', 0, 15.8], [machines[0], 0, 11.6], ['assault_gun', 0, 7.4], ['heavy_truck', 0, 3.6], ['truck', 0, 0.2], [machines[1], 0, -3.4], ['turret_tankette', 0, -6.7], ['tankette', 0, -9.3],
    ['infantry_gun', 5.4, 3.0], ['mortar', 5.4, 0.2], ['tripod_gun', 5.4, -2.8], ['heavy_mortar', 9.0, 0.2], ['heavy_tripod_gun', 9.0, -2.8]];
  row.forEach(([what, x, across], i) => {
    const id = `${letter}${i + 1}`, y = across - 4;
    if (typeof what === 'string') { things.push(vehicle({ kind: what, version: SIZES[what].versions[0] }, { color, id, place: [x, y, 0] })); return; }
    const m = machine(what, suspension, {}, false, { id, color });
    m.root.position.x = x; m.root.position.y = y; things.push(m);
  });
  const man = new THREE.Mesh(manGeometry(color, manRow({ gun: 'rifle', pose: 0, extra: {} }), { gun: 'rifle', load: 'pack' }), cloth), root = new THREE.Group();
  man.castShadow = true; man.position.set(5.4, -9.4, 0); root.add(man); things.push({ root, turret: new THREE.Group() });
  return together(things, (view) => shoot(view, { far: { front: 24, back: 24 }, at: 0.9, turn: { front: { yaw: 0.16, pitch: 0.3 }, back: { yaw: Math.PI - 0.16, pitch: 0.36 } } }), 24);
}

const LINES = { tanks: ['tankette', 'turret_tankette', 'cutter', null, 'landship', 'heavy'], trucks: ['cutter', 'landship', null, 'barge', 'truck', 'heavy_truck'], cars: ['utility_car', 'skiff', 'skiff:gun', null, 'cutter', 'barge', 'landship'], armour: ['scout_car', 'armoured_car', 'monitor', null, 'skiff', 'cutter', 'barge'], family: ['light', 'medium', null, 'cutter', 'sloop', 'frigate', 'landship'], sisters: ['launch:loaded', 'gunboat', 'tug', null], halftracks: ['prime_mover', 'launch:loaded', null, 'gunboat', 'tug', 'barge'], guns: ['light_destroyer', 'culverin', null, 'assault_gun', 'bombard'], heavies: ['truck', 'barge', null, 'heavy_truck', 'freighter:open'] };
const OTHERS = { heavy: [0, 4.04], armoured_car: [1, 1.95], scout_car: [2, 1.7], light: [3, 2.4], medium: [4, 3.0] };                // machines of the game in those rows: which of `machines`, and how wide

/** What the second faction has, beside its like in the first one, and a rifleman: a row of LINES. */
function faction2Lineup({ color, machines, suspension, line }) {
  const letter = color === COLORS[0] ? 'a' : 'b', row = LINES[line].map((what) => (OTHERS[what] ? machines[OTHERS[what][0]] : what)), things = [], yaw = line === 'trucks' || line === 'heavies' ? -0.3 : line === 'cars' || line === 'armour' || line === 'family' || line === 'halftracks' || line === 'sisters' || line === 'guns' ? 0.3 : 0, far = line === 'sisters' ? 13 : line === 'trucks' || line === 'heavies' ? 24 : 21;
  let y = line === 'sisters' ? 6.1 : 12.2;
  row.forEach((what, i) => {
    const [kind, version] = typeof what === 'string' ? what.split(':') : [], wide = !what ? 1 : kind ? SIZES[kind].width : OTHERS[LINES[line][i]][1], id = `${letter}${i + 1}`;
    y -= wide / 2;
    if (!what) {
      const man = new THREE.Mesh(manGeometry(color, manRow({ gun: 'rifle', pose: 0, extra: {} }), { gun: 'rifle', load: 'pack' }), cloth), root = new THREE.Group();
      man.castShadow = true; man.position.set(['trucks', 'halftracks', 'sisters', 'guns', 'heavies'].includes(line) ? 3 : 1.6, y, 0); root.add(man); things.push({ root, turret: new THREE.Group() });
    } else if (kind) things.push(vehicle({ kind, version: version || SIZES[kind].versions[0] }, { color, id, place: [0, y, 0] }));
    else { const m = machine(what, suspension, {}, false, { id, color }); m.root.position.y = y; things.push(m); }
    y -= wide / 2 + 1.5;
  });
  return together(things, (view) => shoot(view, { far: { front: far, back: far }, at: 1.2, turn: { front: { yaw, pitch: 0.2 }, back: { yaw: Math.PI - yaw, pitch: 0.3 } } }), 18);
}

/** The prime mover with a gun behind it; `turning` swings the gun out. */
function towing({ spec, color }) {
  const tractor = vehicle({ kind: 'prime_mover', version: 'standard' }, { color, id: color === COLORS[0] ? 'a1' : 'b1', place: [4.4, 0, 0] });
  const gun = new TowedGun3D(spec, color, color === COLORS[0] ? 'a2' : 'b2');
  return together([tractor], (view) => {
    if (gun.root.parent !== tractor.frame || view) tractor.tow(gun, view === 'turning' ? 0.55 : 0);
    return shoot(view, { far: { front: 18.5, back: 17, side: 16.5, turning: 17 }, at: 0.9, turn: { front: { yaw: 0.75, pitch: 0.3 }, back: { yaw: Math.PI - 0.75, pitch: 0.34 }, turning: { yaw: 1.9, pitch: 0.65 } } });
  }, 12);
}

async function notInTheGame(list) {
  const middling = (hull, turret, gun) => list.machines.find((m) => m.hull === hull && m.turret === turret && m.gun === gun).spec, near = { front: 10.5, back: 10.5, side: 13, above: 13.5 };
  const closer = { utility_car: [0.62, 0.8], heavy_truck: [1.2, 1.2], tankette: [0.5, 0.6], turret_tankette: [0.58, 0.8], infantry_gun: [0.46, 0.6], flak: [0.55, 0.9], flak_truck: [1, 1.4], mortar: [0.42, 0.55], heavy_mortar: [0.45, 0.6], tripod_gun: [0.44, 0.5], heavy_tripod_gun: [0.44, 0.5], cutter: [0.5, 0.85], barge: [0.95, 1.4], skiff: [0.62, 1.15], monitor: [0.76, 1.5], launch: [0.8, 1.3], gunboat: [0.8, 1.4], tug: [0.8, 1.3], bombard: [1, 1.5], culverin: [0.9, 1.3], freighter: [1.2, 1.4] };
  const closeUps = (kinds) => NOT_YET.filter((row) => kinds.includes(row.kind)).flatMap((row) => COLORS.map((color, k) => ({ ...row, color, id: `${'ab'[k]}${k + 1}` })));
  const closeUp = (row) => {
    const team = SIZES[row.kind].team, [near_, up] = closer[row.kind] || [1, 1.1], carried = row.version.endsWith('carried'), k = carried ? 0.58 : near_, thing = vehicle(row, { ...row, place: [carried ? 0.7 : row.kind === 'infantry_gun' || team ? 0.5 : 0, 0, 0] });
    return together([thing], (view) => shoot(view, { far: Object.fromEntries(Object.entries(near).map(([v, d]) => [v, d * k])), at: up }));
  };
  let sheets = await sheet('vehicles-lineup', 'Vehicles not in the game, beside a medium tank, an armoured car and a rifleman', ['front', 'back'], [{ label: '', color: COLORS[0] }, { label: '', color: COLORS[1] }].map((r) => ({ ...r, suspension: list.suspension,
    machines: [middling('medium', 'medium', '75l'), middling('armoured_car', 'small', '50')] })), besideOthers, 1500, 420);
  sheets += await sheet('vehicles-close', 'Vehicles not in the game, close up', ['front', 'back', 'side', 'above'], closeUps(FIRST), closeUp, 720, 480);
  sheets += await sheet('more-lineup', 'More that is not in the game, with a medium and a light tank, the utility truck and a rifleman', ['front', 'back'], COLORS.map((color) => ({ label: '', color, suspension: list.suspension,
    machines: [middling('medium', 'medium', '75l'), middling('light', 'small', '37')] })), secondLineup, 1600, 520);
  sheets += await sheet('more-close', 'More that is not in the game, close up', ['front', 'back', 'side', 'above'], closeUps(SECOND), closeUp, 720, 480);
  sheets += await sheet('vehicles-towing', 'The prime mover with field guns behind it, not in the game', ['front', 'back', 'side', 'turning'], ['88', '75l'].flatMap((gun) => COLORS.map((color) => ({ label: `Prime mover with the ${gun.replace('l', '')} mm field gun - not in the game`, color, spec: middling('mount', 'shield', gun) }))), towing, 720, 400);
  sheets += await sheet('vehicles-used', 'Vehicles not in the game, new and used', Object.keys(USED), NOT_YET.filter((row) => FIRST.includes(row.kind)).map((row, i) => ({ ...row, color: COLORS[i % 2], id: `${'ab'[i % 2]}${i + 1}` })), (row) => {
    let cell = null;
    return { picture(how) { cell?.clear(); const [dirt, wear, powder] = USED[how]; cell = together([vehicle(row, { ...row, use: { dirt, wear, powder } })]); return shoot('front', { far: { front: 12 }, at: 0.9 }); }, clear: () => cell?.clear() };
  }, 640, 420);
  sheets += await sheet('more-used', 'More that is not in the game, new and used', Object.keys(USED), NOT_YET.filter(({ kind, version }) => SECOND.includes(kind) && version === SIZES[kind].versions[0]).map((row, i) => ({ ...row, color: COLORS[i % 2], id: `${'ab'[i % 2]}${i + 1}` })), (row) => {
    let cell = null;
    return { picture(how) { cell?.clear(); const [dirt, wear, powder] = USED[how]; cell = together([vehicle(row, { ...row, use: { dirt, wear, powder } })]); return shoot('front', { far: { front: 11 * (closer[row.kind]?.[0] || 1) }, at: closer[row.kind]?.[1] || 1 }); }, clear: () => cell?.clear() };
  }, 640, 420);
  for (const [line, name, what] of [['tanks', 'faction2-lineup', 'heavy tank and tankettes'], ['trucks', 'faction2-trucks', 'trucks'], ['cars', 'faction2-cars', 'utility car'], ['armour', 'faction2-armoured-cars', 'scout and armoured cars'], ['family', 'faction2-tanks', 'light and medium tank'], ['halftracks', 'faction2-halftracks', 'prime mover'], ['sisters', 'faction2-three-halftracks', ''], ['guns', 'faction2-guns', 'tank destroyer and assault gun'], ['heavies', 'faction2-heavy-truck', 'trucks']]) sheets += await sheet(name, what ? `The second faction, not in the game, beside the ${what} of the first and a rifleman` : 'The three half-tracks of the second faction, not in the game, and a rifleman', ['front', 'back'], COLORS.map((color) => ({ label: '', line, color, suspension: list.suspension, machines: [middling('heavy', 'large', '88'), middling('armoured_car', 'small', '50'), middling('scout_car', 'small', '20'), middling('light', 'small', '37'), middling('medium', 'medium', '75l')] })), faction2Lineup, 1500, 480);
  sheets += await sheet('faction2-close', 'The second faction, not in the game', ['front', 'back', 'side', 'above', 'low'], closeUps(FACTION2), (row) => together([vehicle(row, row)], (view) => shoot(view === 'low' ? 'front' : view, {
    far: Object.fromEntries(Object.entries({ front: 12.8, back: 12.8, side: 14.5, above: 16.5 }).map(([v, d]) => [v, d * (closer[row.kind]?.[0] || 1)])), at: closer[row.kind]?.[1] || (view === 'low' ? 1.5 : 1.3), turn: view === 'low' ? { front: { yaw: 0.72, pitch: 0.02 } } : {} })), 800, 560);
  sheets += await sheet('faction2-used', 'The second faction, not in the game, new and used', Object.keys(USED), NOT_YET.filter(({ kind }) => FACTION2.includes(kind)).map((row, i) => ({ ...row, color: COLORS[i % 2], id: `${'ab'[i % 2]}${i + 1}` })), (row) => {
    let cell = null;
    return { picture(how) { cell?.clear(); const [dirt, wear, powder] = USED[how]; cell = together([vehicle(row, { ...row, use: { dirt, wear, powder } })]); return shoot('front', { far: { front: 12.5 * (closer[row.kind]?.[0] || 1) }, at: closer[row.kind]?.[1] || 1.3 }); }, clear: () => cell?.clear() };
  }, 800, 560);
  return sheets;
}

// ---- field works: viewer/battle/fortifications.js ------------

/** Works on a ground, with men where they stand, if there are to be any. The ground is opened where they need it. */
function dug(works, land, geometry, color, men, picture, reach) {
  const things = works.map((w) => ({ root: w.root, turret: new THREE.Group() })), was = ground.geometry;
  if (men) for (const [i, [x, y, z, way]] of works.flatMap((w) => w.spots).entries()) {
    if (i % 2) continue;
    const mesh = new THREE.Mesh(manGeometry(color, manRow({ gun: 'rifle', pose: i % 3 ? 0 : 2, extra: { aim: i % 3 ? 1 : 0 } }), { gun: 'rifle', load: 'light' }), cloth), root = new THREE.Group();
    mesh.castShadow = true; mesh.rotation.z = way; root.position.set(x, y, z); root.add(mesh); things.push({ root, turret: new THREE.Group() });
  }
  ground.geometry = openGround(geometry, works.flatMap((w) => w.mouths));
  for (const { root } of things) scene.add(root);
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, bottom: -reach, top: reach }); sun.shadow.camera.updateProjectionMatrix();
  // Shapes and paint are shared by all works, so nothing is thrown away here.
  return { picture, clear() { for (const { root } of things) scene.remove(root); ground.geometry = was; Object.assign(sun.shadow.camera, { left: -9, right: 9, bottom: -9, top: 9 }); sun.shadow.camera.updateProjectionMatrix(); } };
}

const hills = { height: (x, y) => 1.1 * Math.sin(x / 9) + 0.7 * Math.cos(y / 7) + 0.05 * x - 0.7 };
/** A position on uneven ground: trench, bunker, walls, wire and what stops a tank; `after` the fight. */
function position({ color, after }) {
  const g = new THREE.PlaneGeometry(200, 200, 100, 100), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) p.setZ(i, hills.height(p.getX(i), p.getY(i)));
  g.computeVertexNormals();
  const works = [trench({ points: [[-7, 15], [-1, 10.5], [-1, 4.5], [-6, 0.5], [-1.5, -5], [-6, -11]], step: -1 }, hills), bunker({ at: [-2, -16], heading: 0.1 }, hills),
    sandbagWall({ at: [3.4, 7.6], heading: -Math.PI / 2, bend: 1.5 }, hills), sandbagWall({ at: [1.5, -10.5], heading: -Math.PI / 2 }, hills), ...[14, 6, -2, -10].map((y, i) => barbedWire({ at: [11 + (i % 2) * 0.8, y], heading: -Math.PI / 2, seed: i + 2 }, hills)),
    obstacles({ kind: 'hedgehog', places: [[17, 13, 0.3], [17.5, 9.8, 1], [16.6, 6.6, 2], [17.2, 3.4, 0.7]] }, hills), obstacles({ kind: 'tooth', places: [[17, 0, 0], [18.4, -1.6, 0.2], [17, -3.2, 0], [18.4, -4.8, 0.1], [17, -6.4, 0], [18.4, -8, 0.3]] }, hills)];
  if (after) {
    works[1].show({ state: 'ruined' }); works[2].show({ flat: 1, way: Math.PI, gaps: [[-3.2, 0.4]] }); works[3].show({ flat: 1, way: Math.PI });
    works[5].show({ flat: 1, way: Math.PI, gaps: [[-2.5, 1.2]] }); works[6].show({ flat: 1, way: Math.PI });
    works[8].show([null, { k: 1, way: 2.5, far: 2 }, { k: 1, way: 3.6, far: 2.4 }]); works[9].show([null, null, { k: 1, way: 2.7, far: 1.5 }]);
  }
  const looks = { front: { yaw: 0.5, pitch: 0.3 }, back: { yaw: Math.PI - 0.6, pitch: 0.42 }, above: { yaw: 0.01, pitch: 1.25 } };
  return dug(works, hills, g, color, !after, (view) => shoot(view, { far: { front: 52, back: 48, above: 68 }, at: 0, turn: looks }), 32);
}

async function fieldWorks() {
  const rows = Object.entries(WORKS).flatMap(([kind, size]) => size.versions.map((version, i) => ({ kind, version, color: COLORS[i % 2], label: `${size.name}, ${version} - not in the game` }))), plain = ground.geometry;
  const far = { sandbag_wall: 11, trench: 17, bunker: 14, barbed_wire: 13, hedgehog: 10, tooth: 9 };
  let sheets = await sheet('works-close', 'Field works, not in the game', ['front', 'back', 'side', 'above'], rows, (row) => { const d = far[row.kind] * (row.version === 'line' ? 1.8 : 1); return dug([workOf(row.kind, row.version, {}, flat)], flat, plain, row.color, row.version === WORKS[row.kind].versions[0] && row.kind !== 'bunker',
    (view) => shoot(view, { far: { front: d, back: d, side: d, above: d }, at: 0.4, turn: { front: { yaw: 1.0, pitch: 0.36 }, side: { yaw: Math.PI / 2, pitch: 0.14 } } }), 10 * (row.version === 'line' ? 2 : 1)); }, 720, 440);
  sheets += await sheet('works-position', 'A position on uneven ground, before and after the fight, not in the game', ['front', 'back', 'above'], [{ label: 'before', color: COLORS[0] }, { label: 'after', color: COLORS[1], after: true }], position, 1300, 760);
  return sheets;
}

// ---- planes, in the game or not: viewer/battle/hangar.js -----------------------------

/** What is shown of each: flying, on the ground with the propeller still, and what a fight leaves of it. */
const FLOWN = [['flying', { aileron: 0.4, elevator: 0.3, rudder: 0.3 }, {}], ['hit, without a wing tip, all but one of its bombs gone if it had any, a ramp down', { aileron: -0.6, ramp: 1 }, { stores: 1, holes: 0.7, tips: 'left', wear: 0.6 }], ['crashed and burnt', {}, { stores: 0, holes: 1, tips: 'right', bent: true, burn: 1, crew: false, wear: 1 }]];
async function planes() {
  const rows = (which) => Object.entries(HANGAR).filter(([kind, size]) => which === (PLANES[kind] ? 'game' : size.faction === 2 ? 'second' : 'first')).flatMap(([kind, size]) => size.versions.flatMap((version, v) => FLOWN.slice(0, v ? 1 : 3).map(([words, pose, state], i) => ({ kind, version, pose, state, down: i === 2, color: COLORS[(i + v) % 2], label: `${size.name}${size.versions.length > 1 ? ` with ${version}` : ''}, ${words}${PLANES[kind] ? '' : ' - not in the game'}` }))));
  const show = (name, title, which) => sheet(name, title, ['front', 'back', 'side', 'above', 'under'], rows(which), ({ kind, version, color, pose, state, down }) => {
    const p = new Plane3D(kind, color, { id: color === COLORS[0] ? 'a1' : 'b1', version }), up = down ? p.size.up : 7, d = Math.max(HANGAR[kind].width, HANGAR[kind].length * 0.9) * 2.05;
    p.update({ pos: [1, 0, up], rot: [1, 0, 0, 0], spin: down ? 0 : 1, prop: 0.4, ...pose }, state);
    return dug([{ root: p.root, mouths: [], spots: [] }], flat, ground.geometry, color, false, (view) => shoot(view === 'under' ? 'front' : view, { far: { front: d, back: d, side: d, above: d * 1.05 }, at: up, turn: { side: { yaw: Math.PI / 2, pitch: 0.05 }, front: view === 'under' ? { yaw: 0.7, pitch: down ? 0.08 : -0.3 } : { yaw: 0.6, pitch: 0.3 } } }), 14);
  }, 760, 480);
  return await show('planes', 'Planes', 'game') + await show('planes-first', 'Planes of the first faction, not in the game', 'first') + await show('planes-second', 'Planes of the second faction, not in the game', 'second');
}

// ---- boats: viewer/battle/boats.js --------------------------------------------------
Boat3D.vehicle = Vehicle3D;

/** What is shown of each: afloat, with its ramp down or a torpedo gone and hit, and burnt out and leaning. */
const AFLOAT = [['afloat', {}, {}], ['hit', { ramp: 1, steer: 0.5 }, { stores: 1, holes: 0.6, wear: 0.6, list: 0.12 }], ['burnt out and sinking', {}, { stores: 0, holes: 1, burn: 1, crew: false, wear: 1, list: 0.4, trim: 0.05, low: 0.3 }]];
const POND = new THREE.MeshStandardMaterial({ color: '#3c5a5c', roughness: 0.25, transparent: true, opacity: 0.82 });
async function boats() {
  const rows = Object.entries(BOATS).flatMap(([kind, size]) => size.versions.flatMap((version, v) => AFLOAT.slice(0, v ? 1 : 3).map(([words, pose, state], i) => ({ kind, version, pose, state, color: COLORS[(i + v) % 2], label: `${size.name}${size.versions.length > 1 ? `, ${version}` : ''}, ${words}${i === 1 ? { torpedo_boat: ', one torpedo gone', landing_craft: ', the ramp down' }[kind] || '' : ''} - not in the game` }))));
  return sheet('boats', 'Boats, not in the game', ['front', 'back', 'side', 'above', 'ahead'], rows, ({ kind, version, color, pose, state }) => {
    const { length, draught } = BOATS[kind], b = new Boat3D(kind, color, { id: color === COLORS[0] ? 'a1' : 'b1', version }), up = draught + 0.3, d = length * 1.65;
    b.update({ pos: [0, 0, up], rot: [1, 0, 0, 0], turrets: b.mounts.map((m, i) => ({ turn: m.face + (i ? -0.5 : 0.4), rise: 0.12 })), ...pose }, state);
    const water = new THREE.Mesh(new THREE.CircleGeometry(length * 0.64, 48), POND); water.receiveShadow = true; b.root.add(water);
    return dug([{ root: b.root, mouths: [], spots: [] }], flat, ground.geometry, color, false, (view) => shoot(view === 'ahead' ? 'front' : view, { far: { front: view === 'ahead' ? d * 0.75 : d, back: d, side: d * 1.05, above: d * 1.05 }, at: up + 1, turn: { side: { yaw: Math.PI / 2, pitch: 0.05 }, front: view === 'ahead' ? { yaw: 0.02, pitch: 0.1 } : { yaw: 0.6, pitch: 0.3 } } }), 18);
  }, 760, 480);
}

/** The sea, viewer/battle/water.js, on a small coast of its own: boats under way and landing, one going down, and things that fall into the water. */
async function atSea() {
  if (!'sea sea-sinking sea-splashes'.includes(asked.get('only') || '')) return 0;
  const n = 33, cell = 8, C = [128, 90], land = new Ground({ n, cell, size: (n - 1) * cell, heights: Array.from({ length: n }, (_, j) => Array.from({ length: n }, (_, i) => Math.max(-6, (j * cell - 150 + 5 * Math.sin(i / 3)) * 0.05))) });
  const world = new THREE.Group(), g = new THREE.PlaneGeometry(256, 256, 64, 64).translate(128, 128, 0), p = g.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, land.height(p.getX(i), p.getY(i))); g.computeVertexNormals();
  const floor = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#a89565', roughness: 1 })); floor.receiveShadow = true;
  const sea = new Sea(world, { sea: { level: 0 } }, land); sea.scene = scene; world.add(floor); let sheets = 0, t = 50;
  const boat = (kind, color, at, more = {}) => { const model = new Boat3D(kind, color, { id: color === COLORS[0] ? 'a1' : 'b1', version: kind === 'landing_craft' ? 'squad' : undefined }), b = { at, size: model.size, model, sunk: null, seed: 1, ...more }; world.add(model.root); return b; };
  const show = (view, far, up = 1) => {
    for (const b of sea.boats) { const [x, y, a] = b.at(t), s = sea.sway(b, t), d = sea.sinking(b, t); b.model.update({ pos: [x, y, s.up], rot: [Math.cos(a / 2), 0, 0, Math.sin(a / 2)], prop: t * 20, ramp: b.ramp || 0, turrets: b.model.mounts.map((m) => ({ turn: m.face })) }, { list: s.list + d.list, trim: s.trim + d.trim, low: d.low, burn: d.done ? 1 : 0, holes: d.done ? 1 : 0, crew: !d.done }); }
    const { yaw, pitch } = view; camera.position.set(C[0] + far * Math.cos(pitch) * Math.cos(yaw), C[1] + far * Math.cos(pitch) * Math.sin(yaw), up + far * Math.sin(pitch)); camera.lookAt(C[0], C[1], up); camera.updateMatrixWorld();
    sea.update(t, camera); renderer.render(scene, camera); return renderer.domElement;
  };
  const set = (boats, splashes = []) => { for (const b of sea.boats) world.remove(b.model.root); sea.boats = boats; sea.dry(); splashes.forEach((s) => sea.splash(s)); };
  const was = sun.position.clone(); ground.visible = false; scene.add(world, sun.target); sun.position.set(C[0] + 28, C[1] - 36, 60); sun.target.position.set(C[0], C[1], 0); Object.assign(sun.shadow.camera, { left: -26, right: 26, bottom: -26, top: 26, far: 160 }); sun.shadow.camera.updateProjectionMatrix();
  const speeds = { armoured_gunboat: 5.5, torpedo_boat: 15, landing_craft: 3.6 }, line = (v) => (s) => [C[0] + v * (s - 50), C[1], 0], turn = (v, r) => (s) => { const a = (s - 50) * v / r; return [C[0] + r * Math.sin(a), C[1] + r * (1 - Math.cos(a)), a]; };
  const rows = Object.entries(speeds).flatMap(([kind, v], i) => [{ label: `${BOATS[kind].name}, ${v} m/s`, kind, at: line(v), color: COLORS[i % 2] }, { label: `${BOATS[kind].name}, turning to the left`, kind, at: turn(v, 20 + v * 2.5), color: COLORS[i % 2] }]);
  sheets += await sheet('sea', 'Boats at sea', ['front', 'back', 'side', 'above', 'ahead'], rows, (row) => { set([boat(row.kind, row.color, row.at)]); return { picture: (view) => show({ front: { yaw: 0.7, pitch: 0.2 }, back: { yaw: 2.6, pitch: 0.4 }, side: { yaw: Math.PI / 2, pitch: 0.06 }, above: { yaw: 2.2, pitch: 1.1 }, ahead: { yaw: 0.02, pitch: 0.1 } }[view], BOATS[row.kind].length * (view === 'above' ? 3 : 1.9)) }; }, 640, 420);
  const times = (list) => list.map((s) => `${s} s`), later = (view, far, up) => (column) => { t = 50 + parseFloat(column); const c = show(view, far, up); t = 50; return c; };
  sheets += await sheet('sea-sinking', 'Boats going down', times([1, 5, 10, 16, 24, 40]), Object.keys(speeds).map((kind, i) => ({ label: BOATS[kind].name, kind, color: COLORS[i % 2] })), ({ kind, color }) => { set([boat(kind, color, () => [...C, 0], { sunk: 50 })]); return { picture: later({ yaw: 0.9, pitch: 0.4 }, 48) }; }, 640, 420);
  sheets += await sheet('sea-splashes', 'What falls into the water', times([0.15, 0.4, 0.8, 1.5, 2.5, 4, 7]), [{ label: 'machine gun', what: 'bullet', far: 9 }, { label: '37 mm', calibre: 37, far: 22 }, { label: '75 mm', calibre: 75, far: 34 }, { label: '105 mm', calibre: 105, far: 44 }, { label: 'bomb', what: 'bomb', far: 80 }, { label: 'torpedo that hits', what: 'torpedo', far: 80 }], ({ what, calibre, far }) => { set([], Array.from({ length: what === 'bullet' ? 5 : 1 }, (_, i) => ({ t: 50 + i * 0.06, pos: [C[0] + i * 0.9 - (what === 'bullet' ? 1.8 : 0), C[1]], what, calibre, seed: i + 3 }))); return { picture: later({ yaw: -0.6, pitch: 0.22 }, far, far * 0.15) }; }, 480, 420);
  set([]); scene.remove(world, sun.target); sun.position.copy(was); sun.target.position.set(0, 0, 0); sun.target.updateMatrixWorld(); ground.visible = true; Object.assign(sun.shadow.camera, { left: -9, right: 9, bottom: -9, top: 9, far: 80 }); sun.shadow.camera.updateProjectionMatrix();
  return sheets;
}

async function main() {
  const list = await (await fetch('list.json')).json();
  const views = Object.keys(VIEWS);
  let sheets = 0;
  const groups = new Map();
  for (const m of list.machines) {
    const key = `${m.hull}-${m.turret}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(m);
  }
  for (const [key, rows] of groups) {
    sheets += await sheet(`machines-${key}`, key.replace('-', ' hull, turret '), views, rows,
      (row) => standing(machine(row.spec, list.suspension), (view) => shoot(view, MACHINE)));
  }
  // States: each hull under its largest turret, with a middling gun.
  const shown = [...new Set(list.machines.map((m) => m.hull))].map((hull) => {
    const mine = list.machines.filter((m) => m.hull === hull), turret = mine[mine.length - 1].turret;
    const under = mine.filter((m) => m.turret === turret);
    return under[Math.floor(under.length / 2)];
  });
  sheets += await sheet('states', 'States', STATES, shown, (row) => {
    let cell = null;
    return {
      picture(what) {
        cell?.clear();
        cell = standing(inState(row.spec, list.suspension, what), null);
        return shoot('usual', { far: { usual: 17 }, at: 1 });
      },
      clear: () => cell?.clear(),
    };
  });
  // Wrecks: every hull, and a light and a heavy gun, by what happened to it; then new and used machines of both sides.
  const guns = list.machines.filter((m) => m.spec.hull.fixed), some = [...shown.filter((m) => !m.spec.hull.fixed), guns[0], guns[guns.length - 1]];
  const changing = (make, view, far) => (row) => {
    let cell = null;
    return { picture(what) { cell?.clear(); cell = standing(make(row, what), null); return shoot(view, { far: { [view]: far }, at: 0.8 }); }, clear: () => cell?.clear() };
  };
  for (const [name, view, far] of [['front', 'front', 12], ['back', 'back', 12], ['usual', 'usual', 60]]) {       // `usual` is about as small as in a battle
    sheets += await sheet(`wrecks-${name}`, `Wrecks, ${name}`, Object.keys(LOST), some.map((m, i) => ({ ...m, id: `${'ab'[i % 2]}${i + 1}`, color: COLORS[i % 2] })), changing((row, how) => lost(row, list.suspension, how), view, far), ...(far > 20 ? [300, 200] : [480, 320]));
  }
  for (const [name, view, far] of [['front', 'front', 11], ['back', 'back', 11], ['usual', 'usual', 60]]) {
    sheets += await sheet(`used-${name}`, `New and used, ${name}`, Object.keys(USED), some.flatMap((m, i) => [0, 1].map((k) => ({ ...m, id: `${'ab'[k]}${i * 2 + k + 1}`, color: COLORS[k] }))),
      changing((row, how) => used(row, list.suspension, how), view, far), ...(far > 20 ? [300, 200] : [560, 370]));
  }
  sheets += await sheet('crew', 'Gun and turret crews, and those who run', views, Object.entries(CREW_POSES).flatMap(([dress, poses]) => poses.map((pose) => ({ label: `${dress}, ${pose}`, dress, pose }))),
    (row) => figure(crewGeometry(SIDE, row.pose, row.dress)));
  sheets += await sheet('lineup', 'Riflemen beside the men of tanks and guns', ['front', 'back'], [{ label: 'red', color: '#b5483a' }, { label: 'blue', color: '#3a6ea5' }], lineup, 1100, 480);
  sheets += await sheet('portraits', 'Close up', ['front', 'side', 'back'], DRESSES.map((dress, i) => ({ label: dress, color: i % 2 ? '#3a6ea5' : '#b5483a',
    what: dress === 'infantry' ? { gun: 'rifle', load: 'pack' } : { dress } })), portrait, 640, 560);
  for (const squad of list.squads) sheets += await sheet(`squad-${squad.weapon}`, squad.name, views, posesOf(squad), soldier);
  // The second faction's men: beside the first's, close up, and in every pose.
  const both = COLORS.map((color, i) => ({ label: ['red', 'blue'][i], color }));
  sheets += await sheet('faction2-men', 'The second faction: riflemen, and the men of machines and guns', ['front', 'back'], both.map((row) => ({ ...row, faction: 2 })), lineup, 1100, 480);
  sheets += await sheet('faction2-beside', 'Each of the first faction with his like of the second on his right', ['front', 'back'], both.map((row) => ({ ...row, faction: 0 })), lineup, 1100, 480);
  sheets += await sheet('faction2-squads', 'A squad of the second faction with every weapon, and the same of the first', ['front', 'back'], ['infantry 2', 'infantry'].flatMap((dress) => both.map((row) => ({ ...row, label: `${dress}, ${row.label}`, dress }))), atWork, 1100, 480);
  sheets += await sheet('faction2-portraits', 'The second faction, close up', ['front', 'side', 'back'], DRESSES2.map((dress, i) => ({ label: dress, color: COLORS[(i + 1) % 2], what: i ? { dress } : { dress, gun: 'rifle', load: 'pack' } })), portrait, 640, 560);
  sheets += await sheet('faction2-crew', 'The second faction: crews, and those who run', views, Object.entries(CREW_POSES).flatMap(([dress, poses]) => poses.map((pose) => ({ label: `${dress}, ${pose}`, dress: `${dress} 2`, pose }))), (row) => figure(crewGeometry(SIDE, row.pose, row.dress)));
  for (const squad of list.squads) sheets += await sheet(`faction2-squad-${squad.weapon}`, `The second faction: ${squad.name}`, views, posesOf(squad).map((row) => ({ ...row, dress: 'infantry 2' })), soldier);
  sheets += await notInTheGame(list);
  sheets += await fieldWorks();
  sheets += await planes();
  sheets += await boats();
  sheets += await atSea();
  const told = document.getElementById('told');
  told.textContent = `${list.machines.length} machines, ${list.squads.length} kinds of squad, ${sheets} sheets${asked.get('save') ? ' saved' : ''}.`
    + list.refused.map((r) => ` Not buildable: ${r.label} (${r.reason}).`).join('');
  if (asked.get('save')) await post('/done', '');
}

await main();            // index.html reports what goes wrong here or above
