// Sheets of every machine, crew pose and soldier, one row each and a column a
// view, all drawn by the battle viewer's own modules. See serve.py.

import * as THREE from './viewer/vendor/three.module.min.js';
import { Machine3D } from './viewer/battle/machines.js';
import { CREW_POSES, crewGeometry } from './viewer/battle/crew.js';
import { DRESSES } from './viewer/battle/men.js';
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

function soldier(row) {
  return figure(manGeometry(SIDE, manRow(row), { gun: row.gun, load: loadOf(row.gun, row.serves, row.extra.light) }));
}

/** Infantry in full and in light order, then every kind of crewman, all standing at ease. */
function lineup({ color }) {
  const P = manRow({ gun: 'rifle', pose: 0, extra: {} }), group = new THREE.Group();
  const men = DRESSES.flatMap((dress) => (dress === 'infantry' ? [{ gun: 'rifle', load: 'pack' }, { gun: 'rifle', load: 'light' }] : [{ dress }]));
  men.forEach((what, i) => {
    const mesh = new THREE.Mesh(manGeometry(color, P, what), cloth);
    mesh.castShadow = true;
    mesh.position.set(0, (men.length / 2 - 0.5 - i) * 0.8, 0);
    group.add(mesh);
  });
  scene.add(group);
  return { picture: (view) => shoot(view, { far: { front: 5.4, back: 5.4 }, at: 0.88, turn: { front: { yaw: 0.25, pitch: 0.12 }, back: { yaw: Math.PI - 0.25, pitch: 0.2 } } }), clear: () => scene.remove(group) };
}

/** A man of a dress, close enough to see his face and hands. */
function portrait({ color, what }) {
  const mesh = new THREE.Mesh(manGeometry(color, manRow({ gun: what.gun || 'rifle', pose: 0, extra: {} }), what), cloth);
  mesh.castShadow = true;
  scene.add(mesh);
  const near = { yaw: 0.55, pitch: 0.08 };
  return { picture: (view) => shoot(view, { far: { front: 1.9, back: 2.4, side: 2 }, at: 1.3, turn: { front: near, back: { yaw: Math.PI - 0.6, pitch: 0.2 } } }), clear: () => scene.remove(mesh) };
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
  for (const squad of list.squads) {
    const rows = squad.men.flatMap((man) => MAN_POSES.filter(([, , extra]) => !extra?.only || extra.only === man.gun)
      .map(([name, pose, extra]) => ({ ...man, pose, extra: extra || {}, label: `${man.gun}${man.serves ? `, serves ${man.serves}` : ''}, ${name}` })));
    sheets += await sheet(`squad-${squad.weapon}`, squad.name, views, rows, soldier);
  }
  const told = document.getElementById('told');
  told.textContent = `${list.machines.length} machines, ${list.squads.length} kinds of squad, ${sheets} sheets${asked.get('save') ? ' saved' : ''}.`
    + list.refused.map((r) => ` Not buildable: ${r.label} (${r.reason}).`).join('');
  if (asked.get('save')) await post('/done', '');
}

await main();            // index.html reports what goes wrong here or above
