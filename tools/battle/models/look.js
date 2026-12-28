// The page of look.py: draws vehicles of viewer/battle/vehicles.js with the viewer's own modules and
// sends the pictures back. A camera is a direction and a box to fill the picture with, so it suits any size.

const told = async (error) => { document.getElementById('told')?.append(error || ' done'); await fetch(`/done${error ? `?error=${encodeURIComponent(error)}` : ''}`, { method: 'POST', body: '' }); };
const stop = (e) => told(String(e && e.stack || e));
addEventListener('error', (e) => stop(e.error || e.message)); addEventListener('unhandledrejection', (e) => stop(e.reason));

const job = await (await fetch('/job.json')).json(), RED = '#b5483a', BLUE = '#3a6ea5', RAD = Math.PI / 180;
const THREE = await import('/viewer/vendor/three.module.min.js');
/** The modules that draw vehicles, of the checkout or, under /before, of an older commit. Each has a three.js of its own, of which only data is mixed. */
const drawers = async (root) => ({ ...await import(`${root}/viewer/battle/vehicles.js`), ...await import(`${root}/viewer/battle/teams.js`), ...await import(`${root}/viewer/battle/machines.js`) });
/** Machines of the game, built from parts, take the names look.py gives them beside the vehicles of SIZES. */
const withGame = (from) => {
  for (const [kind, { name, spec }] of Object.entries(job.machines || {})) {
    const { hull, turret } = spec, foot = hull.fixed ? hull.height / 2 : hull.height / 2 - hull.hull_up + hull.clearance;
    from.SIZES[kind] = { name, spec, foot, versions: ['standard'], length: hull.length, width: hull.width + 2 * (spec.tracks?.width ?? 0),
      gun: { at: [turret.x, 0, foot + hull.hull_up + (hull.height + turret.height) / 2], traverse: 180, elevation: turret.elevation.map((a) => a / RAD) } };
  }
  return from;
};
const now = withGame(await drawers('')), FIELD = await import('/viewer/battle/fortifications.js'), CREW = await import('/viewer/battle/crew.js'), FLY = await import('/viewer/battle/hangar.js'), FLOAT = await import('/viewer/battle/boats.js'), USED = { dirt: 0.7, wear: 0.7, powder: 0.5 };
FLOAT.Boat3D.vehicle = now.Vehicle3D;
for (const [kind, size] of Object.entries(FIELD.WORKS)) now.SIZES[kind] = { ...size, work: true };
for (const [kind, size] of Object.entries(FLY.HANGAR)) now.SIZES[kind] = { ...size, plane: true };
for (const [kind, size] of Object.entries(FLOAT.BOATS)) now.SIZES[kind] = { ...size, boat: true, gun: size.mounts.length ? { at: [size.mounts[0].x, 0, 1.5], traverse: 180, elevation: [-8, 20] } : undefined };
/** A field work, with men at its places if the job asks for them. */
function work({ kind, version }, { color, at, turn, ground, number }) {
  const o = FIELD.workOf(kind, version, { at, heading: turn, seed: number }, ground); o.update = () => {};
  if (job.men) o.spots.forEach(([x, y, z, way], i) => {
    const man = new THREE.Mesh(CREW.crewGeometry(color, 'watch', 'gunner'), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 })); man.castShadow = true;
    if (i % 3 === 0) { man.position.set(x, y, z).sub(o.root.position).applyAxisAngle(new THREE.Vector3(0, 0, 1), -o.root.rotation.z); man.rotation.z = way - o.root.rotation.z; o.root.add(man); }
  });
  return o;
}
const save = async (name, canvas) => { const done = await fetch(`/save?name=${name}.png`, { method: 'POST', body: canvas.toDataURL('image/png') }); if (!done.ok) throw new Error(`${name} was not saved: ${done.status}`); };
const split = (what) => { const [kind, version] = what.split(':'); return { kind, version: version || now.SIZES[kind].versions[0] }; };
const nameOf = ({ kind, version }) => (now.SIZES[kind].versions.length > 1 ? `${kind}, ${version}` : kind);

/** A plane in the air, its propeller turning; `job.state` is what has happened to it. */
function plane({ kind, version }, { color, at: [x, y], turn, ground, number, pose = {}, use }) {
  const o = new FLY.Plane3D(kind, color, { id: `${color === RED ? 'a' : 'b'}${number}`, version }), show = o.update.bind(o), high = job.look === 'grass' ? 9 : 5, { gun = 0, turret = 0, steer = 0 } = pose;
  o.update = (p, used) => show({ spin: job.still ? 0 : 1, prop: 0.5, aileron: turret, elevator: gun * 2, rudder: steer * 2, flaps: Math.max(0, turret), ramp: job.still ? 1 : 0, rear: turret, rearUp: gun, ...p }, { wear: used?.wear || 0, holes: used === USED ? 1 : 0, ...job.state });
  o.update({ pos: [x, y, ground.height(x, y) + high], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)] }, use);
  o.air = high;
  if (high === 9) { const plain = o.update; o.update = (p, used) => plain({ pos: [p.pos[0], p.pos[1], p.pos[2] + high], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)] }, used); }
  return o;
}

/** A boat afloat in a round pond above the ground, or without water with --still. */
function boat({ kind, version }, { color, at: [x, y], turn, ground, number, pose = {}, use }) {
  const o = new FLOAT.Boat3D(kind, color, { id: `${color === RED ? 'a' : 'b'}${number}`, version }), show = o.update.bind(o), high = o.size.draught + 0.25, { gun = 0, turret = 0, steer = 0 } = pose;
  const rot = [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)], { ramp = 0, ...state } = job.state || {};
  o.update = (p, used) => show({ steer, ramp, turrets: o.mounts.map((m) => ({ turn: m.face + turret, rise: gun })), pos: [p.pos[0], p.pos[1], ground.height(p.pos[0], p.pos[1]) + high], rot }, { wear: used?.wear || 0, holes: used === USED ? 1 : 0, ...state });
  o.update({ pos: [x, y, 0] }, use); o.air = high;
  if (!job.still) { const water = new THREE.Mesh(new THREE.CircleGeometry(o.size.length * 0.62, 48), new THREE.MeshStandardMaterial({ color: '#3c5a5c', roughness: 0.25, transparent: true, opacity: 0.8 })); water.name = 'water'; water.receiveShadow = true; o.root.add(water); }
  return o;
}

/** One vehicle or team, posed. `pose` in radians. */
function build({ kind, version }, { color = RED, number = 1, pose = {}, use, at = [0, 0], turn = 0, from = now, ground = { height: () => 0 }, up, how, walked = 0 } = {}) {
  const { SIZES, Vehicle3D, Team3D, Machine3D } = from, { spec, foot } = SIZES[kind];
  if (SIZES[kind].work) return work({ kind, version }, { color, at, turn, ground, number });
  if (SIZES[kind].plane) return plane({ kind, version }, { color, at, turn, ground, number, pose, use });
  if (SIZES[kind].boat) return boat({ kind, version }, { color, at, turn, ground, number, pose, use });
  if (spec) {
    const m = new Machine3D({ id: `${color === RED ? 'a' : 'b'}${number}`, spec }, color, { ground, suspension: job.suspension }), draw = m.update.bind(m);
    m.up = foot; m.update = (at_, used) => draw(100, at_, { parts: {}, crew: {}, status: 'fighting', fire: null, since: 0 }, 99, null, false, used);
    m.update({ pos: [at[0], at[1], foot], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)], turret: 0, gun: 0, left: 0, right: 0, steer: 0, ...pose }, use);
    return m;
  }
  const o = new (SIZES[kind].team ? Team3D : Vehicle3D)(kind, color, { id: `${color === RED ? 'a' : 'b'}${number}`, version, land: { ground } });
  o.update({ pos: [at[0], at[1], o.up], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)], turret: 0, gun: 0, left: 0, right: 0, steer: 0, ...pose }, use);
  // A team may be anywhere between carried and ready, on the march or firing (teams.js).
  // `how.slope` [x, y], metres of rise per metre, stands a team on a slope of that shape.
  if (SIZES[kind].team && (up !== undefined || how || walked)) {
    let z = 0, land;
    if (how?.slope) {
      const [sx, sy] = how.slope; z = 0.6; land = { height: (x, y) => 0.6 + sx * (x - at[0]) + sy * (y - at[1]) };
      const turf = new THREE.Mesh(new THREE.CircleGeometry(4.5, 64), new THREE.MeshStandardMaterial({ color: '#8a8460', roughness: 1 }));
      turf.name = 'water'; turf.receiveShadow = true; turf.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(-sx, -sy, 1).normalize()); o.root.add(turf); o.sunk = true;
    }
    o.update({ pos: [at[0], at[1], z], rot: [Math.cos(turn / 2), 0, 0, Math.sin(turn / 2)], turret: 0, gun: 0, left: walked, ...pose }, use, up, { ...how, ground: land });
  }
  return o;
}

/** The box round what is drawn of these, without aerials. */
function boxOf(things) {
  const box = new THREE.Box3(), p = new THREE.Vector3(), m = new THREE.Matrix4(), one = new THREE.Matrix4();
  for (const { root } of things) {
    root.updateMatrixWorld(true);
    root.traverse((o) => {
      if (!o.isMesh || !o.material.visible || o.name === 'water') return;
      const at = o.geometry.attributes.position, gone = (o.geometry.userData.parts || []).filter((part) => part.name === 'aerial');
      for (let n = 0; n < (o.isInstancedMesh ? o.count : 1); n++) {
        m.copy(o.matrixWorld); if (o.isInstancedMesh) { o.getMatrixAt(n, one); m.multiply(one); }
        for (let i = 0; i < at.count; i++) if (!gone.some((part) => i >= part.from && i < part.to)) box.expandByPoint(p.fromBufferAttribute(at, i).applyMatrix4(m));
      }
    });
  }
  return box;
}

// ---- the plain ground of the sheets ---------------------------------------------------

function studio() {
  const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }), scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 1.5, 0.05, 400);
  r.shadowMap.enabled = true; r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1.05; scene.background = new THREE.Color('#aab4ac'); cam.up.set(0, 0, 1);
  const sun = new THREE.DirectionalLight('#ffe9c4', 3.1), ground = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.MeshStandardMaterial({ color: '#8a8460', roughness: 1 }));
  sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03; ground.receiveShadow = true;
  const plain = ground.geometry, lamp = new THREE.DirectionalLight('#ffffff', 0.7);          // at the camera, so that no side is too dark to judge
  scene.add(new THREE.HemisphereLight('#cfdcea', '#7d7552', 1.9), sun, sun.target, lamp, lamp.target, ground);

  /** Things as seen from yaw and pitch, so near that `box` fills the picture; or `far` metres from the middle of `box`. */
  function shot(things, box, [yaw, pitch], W, H, far) {
    const all = boxOf(things), mid = all.getCenter(new THREE.Vector3()), reach = all.getSize(new THREE.Vector3()).length() / 2 + 3;
    sun.position.copy(mid).add(new THREE.Vector3(14, -18, 30).setLength(reach + 30)); sun.target.position.copy(mid);
    Object.assign(sun.shadow.camera, { left: -reach, right: reach, bottom: -reach, top: reach, near: 1, far: 2 * reach + 60 }); sun.shadow.camera.updateProjectionMatrix();
    const at = box.getCenter(new THREE.Vector3()), back = new THREE.Vector3(Math.cos(pitch) * Math.cos(yaw), Math.cos(pitch) * Math.sin(yaw), Math.sin(pitch));
    const right = new THREE.Vector3(-Math.sin(yaw), Math.cos(yaw), 0), up = back.clone().cross(right), high = Math.tan(cam.fov * RAD / 2) * 0.92, wide = high * W / H;
    let d = far || 0;
    if (!far) for (let i = 0; i < 8; i++) { const q = new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(at); d = Math.max(d, q.dot(back) + Math.max(Math.abs(q.dot(right)) / wide, Math.abs(q.dot(up)) / high)); }
    cam.aspect = W / H; cam.updateProjectionMatrix(); cam.position.copy(at).addScaledVector(back, d); cam.lookAt(at); lamp.position.copy(cam.position); lamp.target.position.copy(at);
    ground.position.z = things.some((o) => o.sunk) ? -5 : 0; r.setSize(W, H, false); ground.geometry = FIELD.openGround(plain, things.flatMap((o) => o.mouths || [])); for (const o of things) scene.add(o.root); r.render(scene, cam); for (const o of things) scene.remove(o.root);
    return r.domElement;
  }
  /** Pictures in rows of `cols`, each drawn by its own function, with a few words in the corner. */
  async function sheet(name, cols, W, H, cells) {
    const c = document.createElement('canvas'), g = c.getContext('2d'); c.width = W * cols; c.height = H * Math.ceil(cells.length / cols);
    cells.forEach(([words, draw], i) => { const x = (i % cols) * W, y = Math.floor(i / cols) * H; g.drawImage(draw(W, H), x, y); g.font = 'bold 15px sans-serif'; g.fillStyle = '#000'; g.fillText(words, x + 6, y + 17); });
    await save(name, c);
  }
  return { shot, sheet };
}

/** A part of a box: from and to, as shares of its length, width and height. */
const part = (box, [x0, x1], [y0, y1] = [0, 1], [z0, z1] = [0, 1]) => { const s = box.getSize(new THREE.Vector3()), v = (x, y, z) => new THREE.Vector3(x * s.x, y * s.y, z * s.z).add(box.min); return new THREE.Box3(v(x0, y0, z0), v(x1, y1, z1)); };
const rad = (pose) => Object.fromEntries(Object.entries(pose).map(([k, v]) => [k, v * RAD]));
const file = (what) => what.replace(':', '-').replace(/\W+/g, '_');

/** The two versions that the views of one kind share: the first and the last, or of a team the weapon standing and carried. */
function twoOf(kind, only) {
  const { versions, team } = now.SIZES[kind];
  if (team && (!only || only === 'set up')) return ['set up', 'carried'];
  return only ? [only, only] : [versions[0], versions[versions.length - 1]];
}

/** A team step by step: setting up, the firing round or the belt, the stride, men lost, or slopes. */
async function steps({ shot, sheet }, kind, only, what) {
  if (!now.SIZES[kind].team) throw new Error('--steps is for teams');
  const rows = [only || 'set up'];
  const down = (since) => ({ state: 'down', since }), view = [0.5, 0.5], level = (say, how, up = 1) => [say, { up, how }, view];
  const burst = [0, 0.25, 0.5, 0.75, 1, 3, 8, 20, 40].map((rounds) => [`${rounds} fired`, { up: 1, how: { rounds, since: rounds % 1 ? 0.05 : 0.3 } }, [2.2, 0.85]]);
  const frames = {
    up: [0, 0.12, 0.24, 0.33, 0.42, 0.5, 0.6, 0.68, 0.74, 0.8, 0.86, 0.92, 1].map((up) => [`up ${up}`, { up }, view]).concat([0.24, 0.42, 0.6, 0.8].map((up) => [`up ${up}, above`, { up }, [1.3, 1.1]])),
    fire: kind.endsWith('mortar') ? [['ready', {}], ['until 0.85', { until: 0.85 }], ['until 0.5', { until: 0.5 }], ['until 0.2', { until: 0.2 }], ['since 0', { since: 0 }], ['since 0.4', { since: 0.4 }], ['since 0.75', { since: 0.75 }], ['since 1.1', { since: 1.1 }], ['since 1.5', { since: 1.5 }], ['since 2', { since: 2 }]].map(([say, how]) => [say, { up: 1, how }, [0.55, 0.42]]) : burst,
    lost: [level('all up', { men: ['up', 'hurt', 'up'] }), level('gunner falls', { men: [down(0.45)] }), level('two left, changing places', { men: [down(2.2)] }), level('two left', { men: [down(9)] }),
      level('two left, loader down', { men: ['up', down(9)] }), level('one left', { men: [down(20), down(9)] }), level('one left, a round coming', { men: [down(20), down(9)], until: 0.5 }), level('one left, firing', { men: ['up', down(20), down(9)], rounds: 6.5, since: 0.02 }),
      level('none left', { men: [down(30), down(20), down(9)] }), level('gunner down on the march', { men: [down(9)] }, 0), level('two down while setting up', { men: ['up', down(9), down(9)] }, 0.5), level('none left, carried', { men: [down(9), down(9), down(9)] }, 0)],
    slope: [[0.25, 0], [-0.25, 0], [0, 0.25], [0, -0.25]].flatMap((slope, i) => [['set up', 1], ['carried', 0]].map(([say, up]) => [`${say}, ${['uphill ahead', 'downhill ahead', 'left side high', 'right side high'][i]}`, { up, how: { slope } }, i < 2 ? [-Math.PI / 2, 0.14] : [0.15, 0.2]])),
    march: Array.from({ length: 10 }, (_, i) => [`${i < 5 ? 'side' : 'quarter'}, ${(i % 5) / 5} of a stride`, { up: 0, walked: (i % 5) / 5 * 1.15 }, i < 5 ? [-Math.PI / 2, 0.06] : [0.75, 0.3]]),
  }[what];
  const cells = rows.flatMap((version) => {
    const still = boxOf([build({ kind, version }, what === 'march' ? { up: 0 } : what === 'slope' ? { up: 1, how: { slope: [0, 0] } } : {})]);
    if (what === 'lost') still.expandByScalar(0.25);
    if (what === 'fire') still.expandByScalar(-0.12);
    if (what === 'fire' && !kind.endsWith('mortar')) still.set(new THREE.Vector3(-0.3, -0.35, 0.1), new THREE.Vector3(0.1, 0.4, 0.6));
    const name = what === 'up' || what === 'march' ? kind : `${kind}, ${version}`;
    return frames.map(([say, more, dir]) => [`${name}: ${say}`, (W, H) => shot([build({ kind, version }, more)], still, dir, W, H)]);
  });
  await sheet(`${file(only ? `${kind}:${only}` : kind)}-${what}`, what === 'slope' ? 4 : what === 'lost' ? 4 : 5, 800, 600, cells);
}

/** The nine views everybody looks at first. The last version is on five of them. */
async function nine({ shot, sheet }, kind, only) {
  const { gun } = now.SIZES[kind], [v0, v1] = twoOf(kind, only), most = Math.min(gun?.traverse ?? 0, 60), up = Math.min(gun?.elevation[1] ?? 0, 30);
  const view = (words, dir, version, more = {}) => [`${nameOf({ kind, version })}: ${words}`, (W, H) => { const o = build({ kind, version }, more); return shot([o], boxOf([o]), dir, W, H); }];
  await sheet(only ? file(`${kind}:${only}`) : kind, 3, 900, 640, [
    view('front quarter', [0.6, 0.4], v0), view('rear quarter', [2.6, 0.45], v1), view('left side', [Math.PI / 2, 0.03], v0),
    view('ahead', [0, 0.06], v0, { color: BLUE }), view('behind', [Math.PI, 0.2], v1, { color: BLUE }), view('right side', [-Math.PI / 2, 0.03], v1, { color: BLUE }),
    view('above, gun turned and raised', [1.9, 0.95], v1, { pose: rad({ turret: -most, gun: up }) }), view('used, wheels steered', [-0.75, 0.3], v1, { use: USED, pose: rad({ turret: most / 2, steer: 28 }) }), view('front, low', [0.3, 0.1], v0, { color: BLUE })]);
}

/** Close up, where faults show: nose, tail, running gear, the top about the gun or the cab, the men's places, and a worn one. */
async function close({ shot, sheet }, kind, only) {
  const { seats = [], length, team } = now.SIZES[kind], gun = team ? null : now.SIZES[kind].gun, [v0, v1] = twoOf(kind, only), most = Math.min(gun?.traverse ?? 0, 180), [low, high] = gun?.elevation ?? [0, 0];
  const body = (o, pose) => { const box = boxOf([o]); if (!pose) return box; box.max.x = Math.min(box.max.x, length * 0.62); box.min.x = Math.max(box.min.x, -length * 0.62); return box; };
  const seen = seats.find((s) => !s.inside), x = gun ? gun.at[0] : seen?.x ?? 0, about = (box, half) => { const s = box.max.x - box.min.x, u = (x - box.min.x) / s; return [Math.max(0, u - half), Math.min(1, u + half)]; };
  const view = (words, dir, version, box, more = {}) => [`${nameOf({ kind, version })}: ${words}`, (W, H) => { const o = build({ kind, version }, more); return shot([o], box(body(o, true)), dir, W, H); }];
  await sheet(`${only ? file(`${kind}:${only}`) : kind}-close`, 3, 900, 640, [
    view('nose', [0.55, 0.28], v0, (b) => part(b, [0.66, 1], [0, 1], [0, 0.95])), view('tail', [2.7, 0.3], v1, (b) => part(b, [0, 0.34], [0, 1], [0, 0.95]), { color: BLUE }),
    view('running gear in front, wheels steered', [1.2, 0.08], v0, (b) => part(b, [0.55, 1], [0.6, 1], [0, 0.6]), { color: BLUE, pose: rad({ steer: 28 }) }), view('running gear behind', [1.9, 0.08], v1, (b) => part(b, [0, 0.45], [0.6, 1], [0, 0.6])),
    view(gun ? 'gun turned left and raised' : 'top', [0.5, 0.6], v0, (b) => part(b, about(b, 0.24), [0.1, 0.9], [0.45, 1]), { pose: rad({ turret: Math.min(most, 40), gun: high }) }), view(gun ? 'gun turned right and lowered' : 'top from behind', [2.5, 0.6], v1, (b) => part(b, about(b, 0.24), [0.1, 0.9], [0.45, 1]), { color: BLUE, pose: rad({ turret: -Math.min(most, 40), gun: low }) }),
    view('ahead, used', [0.08, 0.1], v0, (b) => part(b, [0.8, 1]), { use: USED }), view('the men from the left', [1.35, 0.3], v1, (b) => part(b, about(b, 0.2), [0.1, 0.9], [0.4, 1.05]), { color: BLUE }),
    view('straight behind', [Math.PI - 0.08, 0.12], v0, (b) => part(b, [0, 0.2])), view('the front from above', [0.3, 0.95], v0, (b) => part(b, [0.58, 1], [0, 1], [0.3, 1])), view('the rear from above', [2.85, 0.95], v0, (b) => part(b, [0, 0.42], [0, 1], [0.3, 1])), view('from the right behind', [-2.2, 0.4], v1, (b) => part(b, [0, 0.5], [0, 1], [0, 1]), { color: BLUE })]);
}

/** Several in a row, and in one line seen from the side. */
async function beside({ shot, sheet }, list, sides) {
  const row = (color) => { let y = 0; return list.map((what, i) => { const wide = now.SIZES[what.kind].width; y += i ? wide / 2 + 1.1 : 0; const o = build(what, { color, number: i + 1, at: [0, -y] }); y += wide / 2; return o; }); };
  const line = () => { let x = 0; return list.map((what, i) => { const o = build(what, { number: i + 1 }), b = boxOf([o]); x -= i ? b.max.x + 0.8 : 0; const pos = x; x += b.min.x; o.root.position.x += pos; return o; }); };
  const words = list.map(nameOf).join(' - '), view = (say, dir, make) => [`${words}: ${say}`, (W, H) => { const o = make(); return shot(o, boxOf(o), dir, W, H); }];
  const views = { front: view('front', [0.5, 0.3], () => row(RED)), ahead: view('ahead', [0, 0.06], () => row(RED)), rear: view('rear', [2.65, 0.3], () => row(BLUE)), behind: view('behind', [Math.PI, 0.12], () => row(BLUE)), side: view('from the side, the first in front', [Math.PI / 2, 0.03], line), above: view('from above', [0.01, 1.35], () => row(BLUE)) };
  const chosen = sides.length ? sides : Object.keys(views), one = chosen.length === 1;
  await sheet(`beside-${list.map((w) => file(w.version === now.SIZES[w.kind].versions[0] ? w.kind : `${w.kind}:${w.version}`)).join('-')}${sides.length ? `-${sides.join('-')}` : ''}`, one ? 1 : 2, one ? 2100 : 1400, one ? 900 : 600, chosen.map((side) => views[side]));
}

/** As it was in an older commit, over what it is now, with the same cameras. */
async function before({ shot, sheet }, kind, only) {
  const old = withGame(await drawers('/before'));
  if (!old.SIZES[kind]) throw new Error(`${kind} is not in the older commit`);
  const version = only || now.SIZES[kind].versions[0], was = old.SIZES[kind].versions.includes(version) ? version : old.SIZES[kind].versions[0], pair = () => [build({ kind, version: was }, { from: old }), build({ kind, version }, {})], both = boxOf(pair());
  const dirs = [['front quarter', [0.6, 0.4]], ['ahead', [0, 0.06]], ['left side', [Math.PI / 2, 0.03]], ['rear quarter', [2.6, 0.45]], ['behind', [Math.PI, 0.12]], ['above', [0.01, 1.35]]];
  await sheet(`${kind}-before`, 3, 900, 600, [[0, 0], [1, 0], [0, 3], [1, 3]].flatMap(([i, k]) => dirs.slice(k, k + 3).map(([say, dir]) => [`${['before', 'now'][i]}: ${kind}, ${[was, version][i]}, ${say}`, (W, H) => shot([pair()[i]], both, dir, W, H)])));
}

/** Pictures from anywhere: `shots` of [at, in metres; from, yaw and pitch in degrees], `far` metres away. */
async function one({ shot, sheet }, kind, only, { shots, far, pose, used, up, how, walked }) {
  const version = only || now.SIZES[kind].versions[0], o = build({ kind, version }, { pose: rad(pose), use: used ? USED : undefined, up: up ?? undefined, how, walked });
  await sheet(`${file(only ? `${kind}:${only}` : kind)}-at`, Math.min(2, shots.length), 1200, 860, shots.map(([at, from]) => [`${nameOf({ kind, version })}: at ${at.join(', ')}, from ${from.join(', ')} degrees, ${far} m away`, (W, H) => shot([o], new THREE.Box3(new THREE.Vector3(...at), new THREE.Vector3(...at)).translate(new THREE.Vector3(0, 0, o.air || 0)), from.map((d) => d * RAD), W, H, far)]));
}

// ---- on the grass of a real battle ----------------------------------------------------

/** On the battle page, with its light, grass and camera: the vehicles of both sides at 60 m, whole and cut out with names. */
async function grass(list) {
  while (!(window.battle?.replay && window.battle.store.complete && window.battle.renderer)) await new Promise((r) => setTimeout(r, 100));
  const b = window.battle, FAR = 60, W = 1800, H = 900; b.setView('both'); b.playing = false; b.renderer.setAnimationLoop(null);
  b.renderer.setPixelRatio(1); b.renderer.setSize(W, H, false); b.camera.resize(W, H);
  const g = b.ground, a = b.store.arena, near = 45, put = [], cam = b.camera, v = cam.view, T = v.position.constructor, Q = v.quaternion.constructor;
  // The flattest spot of meadow: no tree or house near it, and green in the picture of the land, where fields are brown.
  const { data, width } = b.field.land.material.map.image, green = (x, y) => { const i = (Math.floor(y / g.size * width) * width + Math.floor(x / g.size * width)) * 4; return data[i + 1] / data[i]; };
  let best = null;
  for (let x = 150; x < g.size - 150; x += 24) for (let y = 150; y < g.size - 150; y += 24) {
    if (a.trees.some(([tx, ty]) => Math.hypot(tx - x, ty - y) < near) || a.houses.some((q) => Math.hypot(q.x - x, q.y - y) < near)) continue;
    const zs = []; for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) zs.push(g.height(x + i * 9, y + j * 9));
    let brown = 0; for (let i = -7; i <= 7; i++) for (let j = -4; j <= 6; j++) if (green(x + i * 5, y + j * 5) < 1.02) brown++;
    const rough = Math.max(...zs) - Math.min(...zs) + brown; if (!best || rough < best[0]) best = [rough, x, y];
  }
  const [, px, py] = best, pz = g.height(px, py), gap = list.map(({ kind }) => now.SIZES[kind].length * 0.75 + now.SIZES[kind].width * 0.5 + 0.8), whole = gap.reduce((s, x) => s + x, 0);
  for (const [color, dy, turn] of [[RED, 7.5, -1.1], [BLUE, -7, 2.0]]) {
    let x = px - whole / 2;
    list.forEach((what, i) => {
      x += gap[i] / 2; const y = py + dy, o = build(what, { color, number: i + 1, ground: g, at: [x, y], turn, use: { dirt: 0.3, wear: 0.25, powder: 0.3 } });
      const tilt = new Q().setFromUnitVectors(new T(0, 0, 1), new T(...g.normal(x, y))).multiply(new Q(0, 0, Math.sin(turn / 2), Math.cos(turn / 2)));
      o.update({ pos: [x, y, g.height(x, y) + o.up], rot: [tilt.w, tilt.x, tilt.y, tilt.z], turret: 0, gun: 0, left: 3, right: 3, steer: 0.1 }, { dirt: 0.3, wear: 0.25, powder: 0.3 });
      o.label = nameOf(what); o.at = new T(x, y, g.height(x, y)); b.scene.add(o.root); put.push(o); x += gap[i] / 2;
    });
  }
  b.field.land.geometry = FIELD.openGround(b.field.land.geometry, put.flatMap((o) => o.mouths || []));
  cam.follow = null; cam.target.set(px, py, pz); cam.want.copy(cam.target); cam.distance = cam.wantDistance = FAR; b.draw(0);
  for (const m of b.machines.values()) m.root.visible = false; b.ring.mesh.visible = b.line.mesh.visible = false;
  const pitch = 0.5; v.position.set(px, py - FAR * Math.cos(pitch), pz + FAR * Math.sin(pitch)); v.up.set(0, 0, 1); v.lookAt(px, py, pz); v.updateMatrixWorld();
  b.renderer.render(b.scene, v);
  const src = b.renderer.domElement, cut = (name, share, high) => {
    const c = document.createElement('canvas'), k = c.getContext('2d'), h = src.height * share, w = h * W / high; c.width = W; c.height = high;
    k.drawImage(src, (src.width - w) / 2, (src.height - h) / 2, w, h, 0, 0, W, high);
    if (share < 1) { k.font = 'bold 20px sans-serif'; k.fillStyle = '#fff'; k.textAlign = 'center'; for (const o of put) { const q = o.at.clone().project(v); k.fillText(o.label, W / 2 + q.x * src.width / 2 * W / w, high / 2 - q.y * src.height / 2 * high / h + 74); } }
    return save(name, c);
  };
  const wide = Math.max(...put.map((o) => Math.abs(o.at.clone().project(v).x))) + 0.09;      // how much of the picture they take up
  await Promise.all([cut('grass-60m', 1, H), cut('grass-60m-cut', Math.min(1, Math.max(0.4, wide)) * 0.8, 720)]);
}

// ---- a battlefield with a coast ---------------------------------------------------------

/** Boats under way, landing, turning, hit and going down, all from what they are asked to do at a time; the page's own light, land and camera. */
async function coast(list) {
  while (!(window.battle?.replay && window.battle.store.complete && window.battle.renderer)) await new Promise((r) => setTimeout(r, 100));
  const { Sea } = await import('/viewer/battle/water.js'), b = window.battle, W = 1800, H = 1000, g = b.ground, size = g.size, level = b.store.arena.sea.level, T = b.camera.view.position.constructor, v = b.camera.view;
  let bad = ''; b.renderer.debug.onShaderError = (gl, program, vs, fs) => { bad ||= `${gl.getShaderInfoLog(vs)} ${gl.getShaderInfoLog(fs)}`; };
  b.setView('both'); b.playing = false; b.renderer.setAnimationLoop(null); b.renderer.setPixelRatio(1); b.renderer.setSize(W, H, false); b.camera.resize(W, H);
  const shore = (x) => { let y = size / 2; while (g.height(x, y) > level) y -= 0.5; return y; }, sea = b.sea || new Sea(b.scene, b.store.arena, g), TIME = 60, put = [];
  const line = (x, y, heading, speed) => (t) => [x + Math.cos(heading) * speed * (t - TIME), y + Math.sin(heading) * speed * (t - TIME), heading];
  const round = (x, y, r, speed, from = 0) => (t) => { const a = from + (t - TIME) * speed / r; return [x + r * Math.cos(a), y + r * Math.sin(a), a + Math.sign(speed) * Math.PI / 2]; };
  const beach = (x) => { const y = shore(x) - 7.5; return (t) => [x, y - Math.max(0, TIME - 6 - t) * 3.2, Math.PI / 2]; };
  /** One boat of each kind asked for, for each thing it can be seen doing. */
  const add = ({ kind, version }, at, more = {}) => { const o = new FLOAT.Boat3D(kind, put.length % 2 ? BLUE : RED, { id: `${put.length % 2 ? 'b' : 'a'}${put.length + 1}`, version }), boat = { at, size: o.size, model: o, sunk: null, seed: put.length, ...more }; put.push(boat); b.scene.add(o.root); return boat; };
  const mid = size * 0.5, off = shore(mid), spots = {};
  list.forEach((what, i) => {
    const { mounts, hold } = now.SIZES[what.kind], X = mid + (i - (list.length - 1) / 2) * 130, S = shore(X), fast = what.kind === 'torpedo_boat';
    spots[what.kind] = add(what, hold ? line(X, S - 60, 1.2, 3.6) : fast ? line(X, S - 95, 0.35, 15) : line(X, S - 85, 0.2, 5.5));
    if (hold) spots.beach = add(what, beach(X + 32), { ramp: 1 }); else spots[`${what.kind} turning`] = add(what, round(X - 40, S - 170, fast ? 60 : 38, fast ? 14 : 5, 1));
    if (mounts.length && !fast) spots.sunk = add(what, (t) => line(X + 60, S - 120, 2.6, 4)(Math.min(t, TIME - 14)), { sunk: TIME - 14, burn: 1 });
  });
  sea.boats = put; const run = line(mid + 60, off - 150, 2.2, 18), hit = spots.sunk || put[0], [hx, hy] = hit.at(TIME);
  sea.torpedoes = [{ at: (t) => (t > TIME - 14 ? run(t) : null), end: null }];
  const P = [mid - 20, off - 120]; [[37, 0.7], [75, 1.1], [105, 1.6], [75, 3.2], [105, 6]].forEach(([calibre, ago], i) => sea.splash({ t: TIME - ago, pos: [P[0] + i * 16, P[1] - i * 5], calibre, seed: i }));
  sea.splash({ t: TIME - 1.9, pos: [P[0] + 95, P[1] - 30], what: 'bomb', seed: 9 }); for (let i = 0; i < 9; i++) sea.splash({ t: TIME - 0.1 * i, pos: [P[0] - 12 - i * 1.7, P[1] + 8 + (i % 3)], what: 'bullet', seed: 20 + i });
  const wind = 0.4, show = (t) => {
    for (const boat of put) {
      const p = boat.at(t), sway = sea.sway(boat, t), down = sea.sinking(boat, t), q = [Math.cos(p[2] / 2), 0, 0, Math.sin(p[2] / 2)];
      boat.model.update({ pos: [p[0], p[1], level + sway.up], rot: q, prop: t * 20, ramp: boat.ramp || 0, wind: wind - p[2], turrets: boat.size.mounts.map((m) => ({ turn: m.face, rise: 0.05 })) }, { list: sway.list + down.list, trim: sway.trim + down.trim, low: down.low, burn: down.done ? 1 : 0, holes: down.done ? 1 : 0, crew: !down.done, wear: 0.2 });
    }
    sea.update(t, v);
  };
  const look = (x, y, far, yaw, pitch) => {        // yaw: where the camera stands, as seen from the place it looks at
    const z = Math.max(level, g.height(x, y)); b.camera.follow = null; b.camera.target.set(x, y, z); b.camera.want.copy(b.camera.target); b.camera.distance = b.camera.wantDistance = far; b.draw(0);
    for (const m of b.machines.values()) m.root.visible = false; b.ring.mesh.visible = b.line.mesh.visible = false;
    v.position.set(x + Math.cos(yaw) * Math.cos(pitch) * far, y + Math.sin(yaw) * Math.cos(pitch) * far, z + Math.sin(pitch) * far); v.up.set(0, 0, 1); v.lookAt(x, y, z + (far < 100 ? 1 : 0)); v.updateMatrixWorld();
  };
  const take = async (name, ...from) => { look(...from); show(TIME); b.renderer.render(b.scene, v); if (bad) throw new Error(`a shader of the sea: ${bad}`); await save(`coast-${name}`, b.renderer.domElement); };
  const near = async (key, name, far, yaw, pitch, dx = 0) => { const boat = spots[key]; if (!boat) return; const [x, y, a] = boat.at(TIME); await take(name, x + Math.cos(a) * dx, y + Math.sin(a) * dx, far, a + yaw, pitch); };
  if (job.shots) for (const [i, [at, [yaw, pitch]]] of job.shots.entries()) await take(`at-${i + 1}`, at[0], at[1], job.far, yaw * RAD, pitch * RAD);
  else {
    for (const { kind } of list) { await near(kind, `${kind}-near`, 24, 0.7, 0.24, 1); await near(kind, `${kind}-60m`, 60, 2.5, 0.42, -8); await near(`${kind} turning`, `${kind}-turning`, 75, 2.2, 0.6, -12); }
    await near('beach', 'beach-near', 24, 0.8, 0.5, 2); await near('beach', 'beach-60m', 60, -0.9, 0.45); await near('sunk', 'sunk-60m', 60, 0.9, 0.45);
    await take('splashes', P[0] + 32, P[1] - 10, 95, -1.3, 0.2); await take('torpedo', ...run(TIME - 3).slice(0, 2), 60, -1.2, 0.5);
    await take('sun', mid, off - 60, 260, 0.75, 0.2); await take('shore', mid - 40, off - 5, 150, -1.1, 0.3);
    await take('field', size / 2, size * 0.47, 900, -Math.PI / 2, 0.72); await take('far', mid, off - 200, 500, 1.4, 0.16);
  }
  // What it costs: the same picture with and without the sea, each drawn many times and waited for.
  const gl = b.renderer.getContext(), wait = new Uint8Array(4), timed = (draw) => { const all = []; for (let i = 0; i < 60; i++) { const s = performance.now(); draw(i); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, wait); all.push(performance.now() - s); } return all.sort((p, q) => p - q)[30]; }, says = [];
  for (const [name, from] of [['60 m', [mid, off - 90, 60, -1.2, 0.45]], ['the sea at 260 m', [mid, off - 120, 260, 0.75, 0.3]], ['the whole field', [size / 2, size * 0.47, 900, -Math.PI / 2, 0.72]]]) {
    look(...from); const work = timed((i) => show(TIME + i / 60)); sea.root.visible = true; const wet = timed(() => b.renderer.render(b.scene, v)); sea.root.visible = false; const dry = timed(() => b.renderer.render(b.scene, v)); sea.root.visible = true;
    const t0 = performance.now(); for (let i = 0; i < 60; i++) sea.update(TIME + i / 60, v); says.push(`${name}: ${wet.toFixed(1)} ms with the sea, ${dry.toFixed(1)} without; working it out ${((performance.now() - t0) / 60).toFixed(2)} ms, with ${put.length} boats posed ${work.toFixed(2)}`);
  }
  const info = gl.getExtension('WEBGL_debug_renderer_info'); await fetch('/say', { method: 'POST', body: [`${info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : ''}, ${W} x ${H}`, ...says].join('\n') });
}

// ---------------------------------------------------------------------------------------

const list = job.kinds.map(split);
if (job.look === 'grass') await grass(list);
else if (job.look === 'coast') await coast(list);
else {
  const room = studio();
  if (job.look === 'beside') await beside(room, list, job.sides);
  else for (const what of job.kinds) {
    const [kind, only] = what.split(':');
    if (job.look === 'at') await one(room, kind, only, job); else if (job.look === 'steps') await steps(room, kind, only, job.what); else await { nine, close, before }[job.look](room, kind, only);
  }
}
await told();
