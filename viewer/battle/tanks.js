// Tanks: hull, running gear and turrets, built from the design's own sizes,
// armour, engine and tracks. Light, medium and heavy hulls have looks of their
// own. The hit boxes and the slopes of the plates decide every outline, so that
// a hit mark (`toTankPlate`) lies on what is drawn.
// Every function takes the Machine3D it builds.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft, pixels, smooth } from './shapes.js';
import { round } from './crew.js';
import { GUN, WHEEL } from './weather.js';

export const TRACK_HEIGHT = 0.8, LINK = 0.17;
export const NOSE = 0.35;             // how far up the hull the sloped plates begin
export const PLATE = 1.4 / 1000;      // metres drawn for a millimetre of armour
export const STEEL = '#3b3c38', DARK = '#22231f', RUBBER = '#2b2a28', WOOD = '#6d5636';
const BRIGHT = '#6e706a', RUST = '#4a382c', SOOTY = '#0c0b0a', LINKS = '#34342f', CANVAS = '#77704f', GLASS = '#8fa3a3';

/** What sets the three hulls apart. Heights are above the middle of the track. */
export const STYLES = {
  light: { wheels: 4, road: 0.31, face: 'spoked', ends: 0.85, sprocket: 0.24, idler: 0.2, drive: 'front', top: 0.37 },
  medium: { wheels: 3, road: 0.23, face: 'dish', ends: 1.2, bogie: 0.25, rollers: 3, sprocket: 0.26, idler: 0.21, drive: 'rear', top: 0.4 },
  heavy: { wheels: 9, road: 0.35, face: 'plain', ends: 0.95, layered: true, sprocket: 0.28, idler: 0.26, drive: 'front', top: 0.41 },
};
/** What the tanks themselves run on: wheels close together. The tank destroyer, the assault gun and others keep STYLES (coachwork.js). */
export const GEARS = {
  light: { ...STYLES.light, wheels: 5, road: 0.315, face: 'dish', ends: 0.86 },
  medium: { ...STYLES.medium, wheels: 4, road: 0.262, bogie: 0.29, sprung: true, over: [-2 / 3, 0, 2 / 3] },
  heavy: STYLES.heavy,
};
export const styleOf = (spec) => (STYLES[spec.hull_id] ? spec.hull_id : spec.hull.length < 5.2 ? 'light' : spec.hull.length < 6.4 ? 'medium' : 'heavy');

const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? Math.max(lo, hi) : x);

let treads = null;
function treadTexture() {
  treads ||= pixels(32, (x, y) => {
    const v = (y < 3 ? 18 : y > 13 && y < 21 ? 128 : x < 3 || x > 28 ? 60 : 82) + smooth(x / 3, y / 3, 5) * 22;
    return [v, v * 0.97, v * 0.9];
  }, { repeat: true });
  const t = treads.clone();       // each track runs at its own speed
  t.needsUpdate = true;
  return t;
}

/** The closed line of a track in (x, z), from the middle of the bottom run forward. */
function trackLine(length, style) {
  const half = length / 2, tall = TRACK_HEIGHT / 2, run = half - 0.85, out = [[0, -tall], [run, -tall]];
  const ends = style.drive === 'front' ? [style.sprocket, style.idler] : [style.idler, style.sprocket];
  const [rf, rr] = ends.map((r) => r + 0.07);
  const arc = (cx, r, from, to) => {
    for (let i = 0; i <= 7; i++) { const a = from + (to - from) * i / 7; out.push([cx + r * Math.cos(a), style.top - r + r * Math.sin(a)]); }
  };
  arc(half - rf, rf, -Math.PI * 0.32, Math.PI / 2);
  // With return rollers the top run hangs a little between them; without, it rides on the wheels.
  for (let i = 1; i < 8; i++) {
    const x = half - rf - (2 * half - rf - rr) * i / 8;
    out.push([x, style.top - (style.rollers ? (i % 2 ? 0.035 : 0) : 0.008)]);
  }
  arc(-half + rr, rr, Math.PI / 2, Math.PI * 1.32);
  out.push([-run, -tall]);
  return out;
}

function trackGeometry(length, width, style) {
  const line = trackLine(length, style), n = line.length, pos = [], uv = [], index = [], thick = 0.07;
  const lengths = [0];
  for (let i = 1; i <= n; i++) lengths.push(lengths[i - 1] + Math.hypot(line[i % n][0] - line[i - 1][0], line[i % n][1] - line[i - 1][1]));
  const links = Math.round(lengths[n] / LINK) / lengths[n];
  for (let i = 0; i <= n; i++) {
    const p = line[i % n], q = line[(i + n - 1) % n], r = line[(i + 1) % n];
    const dx = r[0] - q[0], dz = r[1] - q[1], s = thick / (Math.hypot(dx, dz) || 1);
    const inner = [p[0] - dz * s, p[1] + dx * s];
    for (const [point, y, u] of [[p, width / 2, 0.02], [p, -width / 2, 0.98], [inner, width / 2, 0.05], [inner, -width / 2, 0.95]]) {
      pos.push(point[0], y, point[1]); uv.push(u, lengths[i] * links);
    }
    if (i === n) break;
    const a = i * 4, b = a + 4;
    for (const [c, d] of [[0, 1], [3, 2], [2, 0], [1, 3]]) index.push(a + c, a + d, b + c, a + d, b + d, b + c);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(index);
  const flat = g.toNonIndexed();
  flat.computeVertexNormals();
  return flat;
}

const wheels = new Map();
/** A wheel of a track: radius 1, width 1, turning about y. `bare`: its rubber has burned away. */
export function wheelShape(kind, paint, bare = false) {
  const key = `${kind}${paint.getHexString()}${bare}`;
  if (wheels.has(key)) return wheels.get(key);
  const kit = new Kit(), dull = paint.clone().multiplyScalar(0.8), bright = paint.clone().multiplyScalar(1.15);
  const disc = (r, w, color, n = 16, place = null) => kit.add(new THREE.CylinderGeometry(r, r, w, n), color, place);
  const around = (count, r, f) => { for (let i = 0; i < count; i++) { const a = i * Math.PI * 2 / count; f(r * Math.cos(a), r * Math.sin(a), a); } };
  const tyre = (inner) => {
    if (bare) return;
    const wall = [[inner, -0.43], [1 - 0.05, -0.43], [1, -0.36], [1, 0.36], [1 - 0.05, 0.43], [inner, 0.43]];
    kit.add(new THREE.LatheGeometry(wall.map(([r, y]) => new THREE.Vector2(r, y)), 18), RUBBER);
  };
  if (kind === 'spoked') {           // the light hull's big wheel: deep spokes
    tyre(0.8); disc(0.82, 0.5, DARK);
    around(6, 0.52, (x, z, a) => kit.box(0.62, 0.84, 0.17, paint, at(x, 0, z, 0, -a, 0)));
    kit.add(new THREE.TorusGeometry(0.76, 0.07, 5, 18).rotateX(Math.PI / 2), bright, at(0, 0.4, 0));
    kit.add(new THREE.TorusGeometry(0.76, 0.07, 5, 18).rotateX(Math.PI / 2), bright, at(0, -0.4, 0));
    disc(0.3, 0.98, dull, 10); disc(0.13, 1.08, STEEL, 6);
  } else if (kind === 'dish') {      // the medium's: a small disc with holes
    tyre(0.73); disc(0.74, 0.8, paint);
    around(5, 0.48, (x, z) => disc(0.14, 0.83, DARK, 7, at(x, 0, z)));
    disc(0.3, 1, dull, 10); disc(0.13, 1.1, STEEL, 6);
  } else if (kind === 'plain') {     // the heavy's: a broad smooth dish and a ring of bolts
    tyre(0.87); disc(0.88, 0.76, dull);
    disc(0.66, 0.86, paint); disc(0.36, 0.94, dull, 12); disc(0.2, 1.02, paint, 10);
    around(8, 0.5, (x, z) => disc(0.06, 0.93, DARK, 5, at(x, 0, z)));
  } else if (kind === 'sprocket') {
    around(13, 1.02, (x, z, a) => kit.box(0.24, 0.9, 0.17, STEEL, at(x, 0, z, 0, -a, 0)));
    disc(0.9, 0.56, dull, 18); disc(0.66, 0.62, DARK); disc(0.3, 0.96, paint, 10); disc(0.13, 1.06, STEEL, 6);
    around(5, 0.47, (x, z, a) => kit.box(0.56, 0.72, 0.18, paint, at(x, 0, z, 0, -a, 0)));
  } else {                           // the idler: an open wheel
    for (const y of [0.3, -0.3]) kit.add(new THREE.TorusGeometry(0.86, 0.14, 5, 18).rotateX(Math.PI / 2), dull, at(0, y, 0));
    around(6, 0.46, (x, z, a) => kit.box(0.78, 0.6, 0.11, paint, at(x, 0, z, 0, -a, 0)));
    disc(0.27, 0.94, dull, 10); disc(0.11, 1.04, STEEL, 6);
  }
  const g = kit.geometry(WHEEL);
  wheels.set(key, g);
  return g;
}

/** `style`: the running gear, as one of STYLES. */
export function tankTracks(m, style = STYLES[styleOf(m.spec)]) {
  const { hull, tracks } = m.spec, [L, W, H] = m.half, w = tracks.width;
  const z = hull.hull_up - H - hull.clearance + TRACK_HEIGHT / 2, geometry = trackGeometry(2 * L, w, style);
  m.belts = [1, -1].map((s) => {
    const mat = new THREE.MeshStandardMaterial({ map: treadTexture(), roughness: 0.7, metalness: 0.35, side: THREE.DoubleSide });
    const belt = new THREE.Mesh(geometry, mat);
    belt.position.set(0, s * (W + w / 2), z); belt.castShadow = belt.receiveShadow = true;
    m.links.push(mat); m.root.add(belt);
    return belt;
  });
  // Each entry: [x, side, z, radius, how far out, how wide].
  const road = [], sprocket = [], idler = [], out = W + w / 2, run = L - style.ends;
  const low = z - TRACK_HEIGHT / 2 + 0.07, front = style.drive === 'front';
  for (const s of [1, -1]) {
    const spots = [];
    if (style.bogie) for (let i = 0; i < style.wheels; i++) for (const e of [-1, 1]) spots.push(-run + 2 * run * i / (style.wheels - 1) + e * style.bogie);
    else for (let i = 0; i < style.wheels; i++) spots.push(-run + 2 * run * i / (style.wheels - 1));
    spots.forEach((x, i) => {
      if (style.layered) road.push([x, s, low + style.road, style.road, out + (i % 2 ? -0.2 : 0.2) * w, w * 0.5]);     // interleaved
      else road.push([x, s, low + style.road, style.road, out, w * 0.86]);
    });
    for (let i = 0; i < (style.rollers || 0); i++) {
      road.push([style.over ? run * style.over[i] : -run + 0.35 + (2 * run - 0.7) * i / (style.rollers - 1), s, z + style.top - 0.15, 0.08, out, w * 0.6]);
    }
    for (const [list, r, e] of [[sprocket, style.sprocket, front ? 1 : -1], [idler, style.idler, front ? -1 : 1]]) {
      list.push([e * (L - r - 0.07), s, z + style.top - r - 0.07, r, out, w * 0.9]);
    }
  }
  m.wheels = [[road, style.face], [sprocket, 'sprocket'], [idler, 'idler']].map(([list, kind]) => {
    const mesh = new THREE.InstancedMesh(wheelShape(kind, m._shade(1.3)), m.material, list.length);      // lighter: wheels are in shadow
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    m.root.add(mesh);
    return { mesh, list, sound: mesh.geometry, bare: wheelShape(kind, m._shade(1.3), true) };
  });
  if (style.bogie) bogies(m, run, style, low);
  rollTracks(m, 0, 0);
}

/** The brackets that carry a bogie's two wheels, outside them. */
function bogies(m, run, style, low) {
  const [, W] = m.half, w = m.spec.tracks.width, kit = new Kit(), y = W + w * 0.94 + 0.02, hub = low + style.road;
  for (const s of [1, -1]) {
    for (let i = 0; i < style.wheels; i++) {
      const x = -run + 2 * run * i / (style.wheels - 1);
      if (style.sprung) {            // a stout casting: two arms from the axles to a block with its spring and pivot
        for (const e of [1, -1]) kit.box(0.36, 0.06, 0.12, m._shade(0.8), at(x + e * 0.15, s * y, hub + 0.09, 0, e * 0.55, 0)).rod(0.06, 0.06, 0.02, STEEL, at(x + e * style.bogie, s * (y + 0.035), hub, 0, 0, Math.PI / 2), 8);
        kit.box(0.26, 0.1, 0.24, m._shade(1.0), at(x, s * (y - 0.005), hub + 0.2)).box(0.3, 0.12, 0.04, m._shade(1.14), at(x, s * (y - 0.005), hub + 0.33));
        kit.rod(0.055, 0.055, 0.02, DARK, at(x, s * (y + 0.05), hub + 0.2, 0, 0, Math.PI / 2), 8);
        continue;
      }
      for (const e of [1, -1]) kit.box(0.33, 0.05, 0.09, m._shade(0.75), at(x + e * 0.13, s * y, hub + 0.07, 0, e * 0.5, 0));
      kit.box(0.2, 0.08, 0.2, m._shade(0.9), at(x, s * (y - 0.01), hub + 0.16));
    }
  }
  m._mesh(kit, m.root);
}

export function rollTracks(m, left, right) {
  const q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3(), mat = new THREE.Matrix4(), axle = new THREE.Vector3(0, 1, 0);
  for (const { mesh, list } of m.wheels) {
    list.forEach(([x, side, z, r, out, wide], i) => {
      q.setFromAxisAngle(axle, (side > 0 ? left : right) / r);
      mesh.setMatrixAt(i, mat.compose(p.set(x, side * out, z), q, s.set(r, wide, r)));
    });
    mesh.instanceMatrix.needsUpdate = true;
  }
  m.rolled = [left, right];
}

/** The lines a tank's body is drawn on, in heights from the middle of the hit box. */
function hullShape(m) {
  const { hull, armour } = m.spec, [L, W, H] = m.half, { front, side, rear } = hull.slope;
  const low = -H, nose = low + 2 * H * NOSE, top = H, rise = top - nose, lift = hull.hull_up;
  const thick = (mm) => Math.max(0.02, mm * PLATE);
  const xf = L - rise * Math.tan(front), xr = -L + rise * Math.tan(rear), yTop = W - rise * Math.tan(side);
  const trackTop = -H - hull.clearance + TRACK_HEIGHT;       // where the fenders are
  const frontX = (z) => (z >= nose ? L - (z - nose) * Math.tan(front) : L - (nose - z) * 0.8);
  const rearX = (z) => (z >= nose ? -L + (z - nose) * Math.tan(rear) : -L + 0.3 * (nose - z) / (nose - low));
  const wide = (z) => (z >= nose ? W - (z - nose) * Math.tan(side) : W * (0.94 + 0.06 * (z - low) / (nose - low)));
  const engine = m.spec.engine, power = engine ? engine.size / 4 : 0.3;
  const d0 = Math.max(xr + 0.07, -L * 0.9), d1 = -L * 0.34, deckY = yTop * 0.76, deckH = 0.05 + power * 0.14;
  return { L, W, H, low, nose, top, rise, lift, xf, xr, yTop, trackTop, frontX, rearX, wide, front, side, rear, power, d0, d1, deckY, deckH,
    tf: thick(armour.hull.front), ts: thick(armour.hull.side), from: Math.max(nose, trackTop + 0.06) };
}

/** A shackle to tow by, at x on the nose or tail. */
export function hook(kit, x, y, z, way, color) {
  kit.box(0.09, 0.13, 0.13, color, at(x + way * 0.02, y, z));
  kit.add(new THREE.TorusGeometry(0.075, 0.022, 5, 10), LINKS, at(x + way * 0.1, y, z, Math.PI / 2));
}

/** Where a man sits, [ahead, to the left] as shares of the half length and width, also when the files do not say. */
const SEATS = { driver: [0.6, 0.45], gunner: [0.1, 0.5], commander: [-0.4, -0.45] };
export const seatOf = (part, name) => part.inside?.[name] || SEATS[name];

export function tankHull(m) {
  const { hull, tracks, armour, engine, turret } = m.spec, k = m.shape = hullShape(m), kit = new Kit();
  const { L, W, low, nose, top, rise, lift, xf, xr, yTop, frontX, rearX, wide, front, rear, ts, tf } = k;
  const style = styleOf(m.spec), heavy = style === 'heavy', light = style === 'light', medium = !light && !heavy;
  const bolts = (n, place) => { for (let i = 0; i < n; i++) kit.box(0.035, 0.035, 0.035, m._shade(0.76), place(i / (n - 1))); };
  const [TL] = m.turretHalf, w = tracks.width, deckTop = lift + top;
  const ring = (a, b, hw, z) => [[b, -hw, z], [a, -hw, z], [a, hw, z], [b, hw, z]];
  kit.part('body').add(loft([ring(frontX(low), rearX(low), wide(low), lift + low), ring(L, -L, W, lift + nose), ring(xf, xr, yTop, deckTop)]), m.paint).part();
  m.roof = { outline: [[xr, -yTop], [xf, -yTop], [xf, yTop], [xr, yTop]], z: deckTop, floor: lift + low + 0.15, edge: yTop + ts, from: xr + 0.05, to: xf - 0.05 };

  // ---- the front --------------------------------------------------------------
  const slab = rise / Math.cos(front), glacis = at((L + xf) / 2, 0, lift + (nose + top) / 2, 0, -front);
  m._plate(kit, slab * 0.94, W * 1.86, armour.hull.front, glacis);
  const on = (out, across, up) => glacis.clone().multiply(at(armour.hull.front * PLATE + out, across, up));
  const [, seat] = seatOf(hull, 'driver'), narrow = wide(nose + rise * 0.7) - 0.3;
  const dy = Math.min(seat * W, narrow);                        // the driver's visor
  if (light) {                 // a deep box that stands out of the plate, under a hood
    kit.box(0.13, 0.54, 0.25, m._shade(0.97), on(0.045, dy, slab * 0.14));
    kit.box(0.02, 0.36, 0.05, SOOTY, on(0.108, dy, slab * 0.14 + 0.02));
    kit.box(0.2, 0.6, 0.045, m._shade(1.2), on(0.08, dy, slab * 0.14 + 0.145));
    for (const s of [1, -1]) kit.box(0.03, 0.05, 0.12, DARK, on(0.115, dy + s * 0.225, slab * 0.14 + 0.02));
    for (const s of [1, -1]) bolts(8, (i) => on(0.004, s * W * 0.885, slab * (0.82 * i - 0.41)));
  } else if (medium) {         // the same, broader, and bolts down both edges of the plate
    kit.box(0.15, 0.62, 0.28, m._shade(0.97), on(0.05, dy, slab * 0.14));
    kit.box(0.02, 0.42, 0.055, SOOTY, on(0.125, dy, slab * 0.14 + 0.02));
    kit.box(0.23, 0.68, 0.05, m._shade(1.2), on(0.09, dy, slab * 0.14 + 0.16));
    for (const s of [1, -1]) kit.box(0.03, 0.06, 0.14, DARK, on(0.13, dy + s * 0.26, slab * 0.14 + 0.02));
    for (const s of [1, -1]) bolts(9, (i) => on(0.006, s * W * 0.875, slab * (0.84 * i - 0.42)));
  } else {                     // two thick bars with the slit between them, and side plates that lock into the front one
    for (const e of [1, -1]) kit.box(0.17, 0.72, 0.13, m._shade(e > 0 ? 1.08 : 0.95), on(0.06, dy, slab * 0.14 + e * 0.1));
    kit.box(0.09, 0.6, 0.08, SOOTY, on(0.05, dy, slab * 0.14));
    for (const s of [1, -1]) kit.box(0.19, 0.08, 0.36, m._shade(1), on(0.065, dy + s * 0.37, slab * 0.14));
    for (const s of [1, -1]) for (const e of [-0.3, 0, 0.3]) kit.box(0.03, 0.17, slab * 0.15, m._shade(0.84), on(-0.005, s * (W * 0.93 - 0.08), slab * e));
  }
  // The bow gunner's machine gun, in a ball in the plate.
  const gy = -dy, gz = slab * 0.02;
  const ball = light ? 1 : medium ? 1.25 : 1.45;
  kit.add(new THREE.SphereGeometry(0.155 * ball, light ? 10 : 14, light ? 8 : 10), m._shade(0.88), on(-0.05, gy, gz));
  kit.add(new THREE.TorusGeometry(0.165 * ball, 0.032 * ball, 5, light ? 12 : 16).rotateY(Math.PI / 2), m._shade(1.2), on(0.012, gy, gz));
  const mount = new THREE.Vector3().setFromMatrixPosition(on(0.08, gy, gz));
  kit.rod(0.052 * ball, 0.05 * ball, 0.2, STEEL, at(mount.x + 0.1, mount.y, mount.z), 8);
  kit.rod(0.027, 0.027, 0.34, DARK, at(mount.x + 0.32, mount.y, mount.z), 6);
  for (const s of [1, -1]) {
    if (!light) kit.box(0.14, 0.2, 0.2, m._shade(0.92), at(frontX(low + 0.14) - 0.03, s * W * 0.56, lift + low + 0.14));
    hook(kit, frontX(low + 0.14) + (light ? 0 : 0.03), s * W * 0.56, lift + low + 0.14, 1, m._shade(0.85));
  }
  // A ridge where the plates of the nose meet, and on the lower plate of a heavier hull a row of bolts.
  kit.box(0.07, 2 * W * 0.99, 0.06, m._shade(0.78), at(L - 0.025, 0, lift + nose));
  if (!light) for (let i = -5; i <= 5; i++) kit.box(0.04, 0.05, 0.05, m._shade(0.72), at(frontX(nose - 0.09) - 0.005, i * W * 0.16, lift + nose - 0.09));

  // ---- the sides --------------------------------------------------------------
  const trackTop = lift + k.trackTop;
  for (const s of [1, -1]) {
    const from = k.from;
    if (top - from > 0.15) {       // the side plate, the whole length of the side
      const at_ = (z, out) => [[rearX(z) + 0.05, s * (wide(z) + out), lift + z], [frontX(z) - 0.05, s * (wide(z) + out), lift + z]];
      const [a, b] = at_(from, 0), [c, d] = at_(top - 0.04, 0), [e, f] = at_(from, ts), [g, h] = at_(top - 0.04, ts);
      kit.add(loft(s > 0 ? [[a, b, f, e], [c, d, h, g]] : [[e, f, b, a], [g, h, d, c]]), m._shade(1.06));
    }
    fender(m, kit, s, trackTop);
    sidePlate(m, kit, s, style, bolts);
    kit.part('lamp');
    // A lamp and its guard.
    const big = light ? 1.3 : 1.5, lz = trackTop + (light ? 0.215 : 0.235);
    kit.box(0.06, 0.06, 0.14, DARK, at(L * 0.86, s * (W + w * 0.3), trackTop + 0.12));
    kit.rod(0.07 * big, 0.095 * big, 0.13 * big, m._shade(0.82), at(L * 0.86, s * (W + w * 0.3), lz), 14);
    kit.rod(0.075 * big, 0.075 * big, 0.015, '#d8d3b4', at(L * 0.86 + 0.07 * big, s * (W + w * 0.3), lz), 14);
    kit.part();
  }
  skirts(m, kit, trackTop);
  stowage(m, kit, trackTop);
  kit.part();

  // ---- the roof and the engine deck ---------------------------------------------
  kit.part('ring').post(m.turretHalf[1] * 0.9, m.turretHalf[1] * 0.86, 0.05, m._shade(0.82), at(turret.x, 0, deckTop + 0.012), 18).part();
  const hx = Math.min(xf - 0.3, turret.x + TL + 0.3), room = xf - (turret.x + TL);
  if (room > 0.2) {
    for (const s of light ? [1] : [1, -1]) {
      const y = s * Math.min(seat * W, yTop - 0.3);
      kit.part('lid', { hinge: [hx - 0.21, y, deckTop + 0.03], hole: [hx, y, deckTop + 0.007, 0.21] });
      kit.handled(() => kit.post(0.23, 0.21, 0.045, m._shade(1.12), at(hx, y, deckTop + 0.022), 12));
      kit.box(0.13, 0.26, 0.04, DARK, at(hx - 0.18, y, deckTop + 0.035));
      kit.part();
      kit.box(0.12, 0.09, 0.06, m._shade(0.9), at(Math.min(xf - 0.08, hx + 0.2), y, deckTop + 0.03));          // a periscope
      kit.box(0.02, 0.07, 0.03, GLASS, at(Math.min(xf - 0.08, hx + 0.2) + 0.065, y, deckTop + 0.037));
    }
  }
  engineDeck(m, kit, deckTop, style);
  kit.part();

  // ---- the tail -----------------------------------------------------------------
  const rz = nose + rise * 0.46, tail = at(rearX(rz), 0, lift + rz, 0, rear, Math.PI);
  const flat = (l, wd, h, color, x, y, z) => kit.box(l, wd, h, color, tail.clone().multiply(at(x, y, z)));
  // Surface work on the plate is kept thin, so that a hole still shows on it.
  flat(0.008, wide(rz) * 1.74, rise * 0.8, m._shade(0.93), 0, 0, 0);
  kit.add(new THREE.CylinderGeometry(rise * 0.22, rise * 0.22, 0.012, 14).rotateZ(Math.PI / 2), m._shade(1.12), tail.clone().multiply(at(0.006)));
  flat(0.02, 0.05, rise * 0.18, DARK, 0.012, -rise * 0.14, 0);
  for (let i = -4; i <= 4; i++) for (const e of [1, -1]) flat(0.012, 0.035, 0.035, m._shade(0.7), 0.008, i * wide(rz) * 0.2, e * rise * 0.34);
  for (const s of [1, -1]) hook(kit, rearX(low + 0.14), s * W * 0.6, lift + low + 0.14, -1, m._shade(0.85));
  kit.box(0.16, 0.16, 0.08, LINKS, at(rearX(low + 0.1) - 0.08, 0, lift + low + 0.1));              // the towing hook
  kit.box(0.08, 0.08, 0.14, LINKS, at(rearX(low + 0.1) - 0.17, 0, lift + low + 0.14));
  exhausts(m, kit, style);
  for (const s of [1, -1]) {                             // lamps at the tail, and a grab handle over each where no pipe is
    flat(0.05, 0.09, 0.07, DARK, 0.02, s * wide(rz) * 0.86, -rise * 0.2);
    flat(0.02, 0.06, 0.045, '#8c2a20', 0.05, s * wide(rz) * 0.86, -rise * 0.2);
    if (medium) continue;
    const hold = s * wide(rz) * (light ? 0.62 : 0.76);
    flat(0.03, 0.2, 0.025, DARK, 0.05, hold, rise * 0.2);
    for (const e of [1, -1]) flat(0.05, 0.025, 0.025, DARK, 0.025, hold + e * 0.09, rise * 0.2);
  }

  m.enginePlace = [(k.d0 + k.d1) / 2, 0, deckTop + 0.1];
  m.vents = [[(k.d0 + k.d1) / 2, 0, deckTop + k.deckH, k.deckY * 0.8], ...(room > 0.2 ? [[hx, Math.min(seat * W, yTop - 0.3), deckTop, 0.34]] : []), [rearX(nose) - 0.1, 0, lift + nose, 0.3]];
  m.body = m._mesh(kit, m.root);
  const out = W + w * 0.85 + 0.012;
  m._number(m.root, medium ? 0.48 : 0.5, at(-L * 0.45, out, trackTop + 0.19), at(-L * 0.45, -out, trackTop + 0.19)).forEach((mesh, i) => m.riders.push({ part: `stow${i ? -1 : 1}`, mesh }));
}

/** A fender that bends down over both ends of the track, with a rolled edge, on brackets. */
function fender(m, kit, s, trackTop) {
  const { L, W } = m.shape, w = m.spec.tracks.width, y = s * (W + w / 2), edge = s * (W + w + 0.045), z = trackTop + 0.05;
  const sheet = ([x0, z0], [x1, z1], color) => {
    const place = (at_) => at((x0 + x1) / 2, at_, (z0 + z1) / 2, 0, -Math.atan2(z1 - z0, x1 - x0)), long = Math.hypot(x1 - x0, z1 - z0) + 0.02;
    kit.handled(() => kit.box(long, w + 0.1, 0.035, color, place(y))).box(long, 0.03, 0.075, m._shade(0.98), place(edge));
  };
  for (const e of [1, 0, -1]) {
    kit.part('guard', { x: e * L * 0.7, y: s * W, z, half: L * 0.27, side: s, end: e });
    if (!e) { sheet([-L * 0.43, z], [L * 0.43, z], m._shade(0.86)); continue; }
    const line = [[L * 0.43, z], [L * 0.955, z], [L + 0.07, z - 0.09], [L + 0.13, z - (e > 0 ? 0.27 : 0.2)]].map(([x, h]) => [x * e, h]);
    line.slice(1).forEach((q, i) => sheet(line[i], q, m._shade(0.86 - i * 0.03)));
  }
  kit.part();
  for (const x of [-0.62, -0.2, 0.2, 0.62]) kit.box(0.035, w * 0.8, 0.07, m._shade(0.7), at(x * L, s * (W + w * 0.4), z - 0.045));
}

/** What is on the plate of a hull's side. All of it is thin, so that a hole still shows. */
function sidePlate(m, kit, s, style, bolts) {
  const { L, lift, top, from, ts, wide } = m.shape;
  if (top - from <= 0.15) return;
  const out = (h, more) => s * (wide(h) + ts + more);
  const x = m.spec.turret.x + 0.32, lean = s * m.shape.side;
  if (style === 'heavy') {                 // rungs to climb by, welded on, and the seams of three plates
    for (const e of [-0.36, 0.3]) kit.box(0.03, 0.012, (top - from) * 0.86, m._shade(0.84), at(L * e, out((from + top) / 2, 0.002), lift + (from + top) / 2, lean));
    for (const e of [0.1, 0.4, 0.7]) {
      const h = from + (top - from) * e + 0.08;
      kit.box(0.34, 0.025, 0.03, DARK, at(x, out(h, 0.055), lift + h));
      for (const q of [1, -1]) kit.box(0.025, 0.06, 0.03, DARK, at(x + q * 0.16, out(h, 0.028), lift + h));
    }
    return;
  }
  const round = style === 'light', h = (from + top) / 2 + (round ? 0.03 : 0.08);          // the way out under the turret
  for (const h of [from + 0.05, top - 0.09]) bolts(round ? 15 : 17, (i) => at(-L * 0.88 + L * (round ? (h > 0.2 ? 1.6 : 1.72) : (h > 0.2 ? 1.5 : 1.68)) * i, out(h, 0), lift + h));
  if (!round) {                            // a door with two hinges and a handle
    const door = at(x, out(h, 0), lift + h, lean), on = (a, b, c) => door.clone().multiply(at(a, s * b, c));
    kit.box(0.62, 0.02, 0.44, m._shade(0.84), on(0, 0, 0)).box(0.56, 0.032, 0.38, m._shade(1.08), on(0, 0, 0));
    for (const e of [1, -1]) kit.box(0.14, 0.05, 0.06, DARK, on(0.27, 0.01, e * 0.12));
    kit.box(0.03, 0.04, 0.14, DARK, on(-0.2, 0.03, 0));
    return;
  }
  kit.add(new THREE.CylinderGeometry(0.2, 0.2, 0.03, 16), m._shade(1.0), at(x, out(h, 0.005), lift + h)).box(0.07, 0.03, 0.16, m._shade(0.8), at(x + 0.2, out(h, 0.006), lift + h)).box(0.12, 0.03, 0.03, DARK, at(x - 0.08, out(h, 0.03), lift + h));
}

/** Plates hung outside the tracks, on hulls armoured well enough at the side to carry them. */
function skirts(m, kit, trackTop) {
  const { tracks, armour } = m.spec, [L, W] = m.half, style = styleOf(m.spec);
  if (style === 'light' || armour.hull.side < 30) return;
  const heavy = style === 'heavy', count = heavy ? 5 : 3, span = heavy ? L - 0.45 : L * 0.56, tall = heavy ? 0.36 : 0.27;
  const long = 2 * span / count, thick = Math.max(0.02, Math.min(0.05, armour.hull.side * 0.0006));
  for (const s of [1, -1]) {
    const y = s * (W + tracks.width + 0.055);
    for (let i = 0; i < count; i++) {
      const x = -span + long * (i + 0.5), z = trackTop + 0.035 - tall / 2;
      const last = i === count - 1, first = i === 0;
      kit.part('skirt', { y, top: trackTop + 0.035, side: s });
      kit.box(long - 0.04, thick, tall, m._shade(i % 2 ? 1.0 : 1.08), at(x, y, z));
      if (first || last) kit.box(tall * 0.7, thick, tall * 0.7, m._shade(i % 2 ? 1.0 : 1.08), at(x + (last ? 1 : -1) * (long / 2 - 0.02), y, z + tall * 0.02, 0, Math.PI / 4, 0));
      for (const e of [1, -1]) kit.box(0.06, thick + 0.012, 0.05, DARK, at(x + e * long * 0.3, y, trackTop + 0.01));
    }
  }
}

/** What a tank carries on its fenders: each hull its own. */
function stowage(m, kit, trackTop) {
  const { tracks } = m.spec, [L, W] = m.half, style = styleOf(m.spec), w = tracks.width, z = trackTop + 0.068;
  const box = (x, s, long, high, color) => {
    kit.part('stow', { side: s });
    kit.box(long, w * 0.7, high, color, at(x, s * (W + w * 0.5), z + high / 2));
    kit.box(long + 0.02, w * 0.72, 0.025, m._shade(1.14), at(x, s * (W + w * 0.5), z + high));
    for (const e of [1, -1]) kit.box(0.05, 0.02, 0.07, DARK, at(x + e * long * 0.32, s * (W + w * 0.855), z + high - 0.05));
  };
  const tool = (x, s, long, y = 0.5) => {
    kit.part('cloth');
    kit.rod(0.028, 0.028, long, WOOD, at(x, s * (W + w * y), z + 0.035), 6);
    kit.box(0.2, 0.14, 0.035, STEEL, at(x + long / 2 + 0.06, s * (W + w * y), z + 0.035));
  };
  if (style === 'light') {
    for (const s of [1, -1]) box(-L * 0.4, s, L * 0.42, 0.28, m._shade(0.92));
    kit.part('cloth');
    kit.rod(0.1, 0.1, L * 0.3, CANVAS, at(-L * 0.77, -(W + w * 0.5), z + 0.1), 10);           // a rolled sheet in its straps
    for (const x of [-0.85, -0.69]) kit.rod(0.107, 0.107, 0.04, DARK, at(L * x, -(W + w * 0.5), z + 0.1), 10);
    for (let i = 0; i < 2; i++) {                                  // petrol cans
      const x = -L * 0.79 + i * 0.2;
      kit.box(0.17, w * 0.6, 0.3, m._shade(i ? 0.72 : 0.86), at(x, W + w * 0.5, z + 0.15));
      kit.box(0.09, 0.05, 0.035, DARK, at(x, W + w * 0.5, z + 0.32));
    }
    tool(L * 0.2, -1, L * 0.5);
    tool(L * 0.15, 1, L * 0.34);
  } else if (style === 'medium') {
    for (const s of [1, -1]) box(-L * 0.45, s, L * 0.48, 0.32, m._shade(0.92));
    for (const s of [1, -1]) box(-L * 0.81, s, L * 0.18, 0.24, m._shade(0.8));
    kit.part('cloth');
    kit.rod(0.12, 0.12, L * 0.8, WOOD, at(L * 0.24, -(W + w * 0.52), z + 0.12), 8);                 // a log for soft ground
    for (const x of [-0.05, 0.53]) kit.rod(0.13, 0.13, 0.05, DARK, at(L * x, -(W + w * 0.52), z + 0.12), 8);
    tool(L * 0.3, 1, L * 0.42);
    kit.rod(0.028, 0.028, L * 0.42, STEEL, at(L * 0.3, W + w * 0.25, z + 0.035), 6);
  } else {
    for (const s of [1, -1]) box(-L * 0.45, s, L * 0.44, 0.34, m._shade(0.92));
    for (const s of [1, -1]) box(-L * 0.8, s, L * 0.2, 0.26, m._shade(0.8));
    // A tow cable with its eyes, along the left side.
    kit.part('cloth');
    kit.rod(0.026, 0.026, L * 0.9, BRIGHT, at(L * 0.2, W + w * 0.4, z + 0.035), 6);
    for (const x of [-0.27, 0.68]) kit.add(new THREE.TorusGeometry(0.075, 0.026, 5, 10), BRIGHT, at(L * x, W + w * 0.4, z + 0.035));
    for (const x of [-0.1, 0.45]) kit.box(0.06, 0.14, 0.05, m._shade(0.8), at(L * x, W + w * 0.4, z + 0.04));
    for (let i = 0; i < 6; i++) kit.box(0.17, w * 0.92, 0.075, LINKS, at(L * 0.34 + i * 0.2, -(W + w * 0.5), z + 0.04));   // spare links
    tool(-L * 0.08, -1, L * 0.4, 0.4);
    kit.rod(0.04, 0.04, L * 0.36, WOOD, at(-L * 0.08, -(W + w * 0.7), z + 0.04), 6);
  }
}

function engineDeck(m, kit, deckTop, style) {
  const { engine } = m.spec, k = m.shape, { d0, d1, deckY, deckH, yTop } = k;
  const long = d1 - d0, mid = (d0 + d1) / 2, high = deckTop + deckH;
  kit.add(loft([[[d0, -deckY, deckTop], [d1, -deckY, deckTop], [d1, deckY, deckTop], [d0, deckY, deckTop]],
    [[d0 + 0.05, -deckY + 0.07, high], [d1 - 0.05, -deckY + 0.07, high], [d1 - 0.05, deckY - 0.07, high], [d0 + 0.05, deckY - 0.07, high]]]), m._shade(0.84));
  kit.part('gear');
  const slats = (x0, x1, y, wd) => {
    const n = Math.max(3, Math.floor((x1 - x0) / 0.13));
    for (let i = 0; i < n; i++) kit.box(0.05, wd, 0.02, DARK, at(x0 + (x1 - x0) * i / (n - 1), y, high + 0.006));
  };
  const fan = (x, y, r) => {
    kit.post(r, r, 0.035, m._shade(1.1), at(x, y, high + 0.014), 16);
    kit.post(r * 0.82, r * 0.82, 0.036, SOOTY, at(x, y, high + 0.017), 16);
    for (const a of [0, Math.PI / 3, -Math.PI / 3]) kit.box(r * 1.65, 0.035, 0.02, STEEL, at(x, y, high + 0.04, 0, 0, a));
    kit.post(r * 0.2, r * 0.2, 0.05, m._shade(0.9), at(x, y, high + 0.035), 8);
  };
  if (style === 'light') {
    // Two square hatches over the engine, side by side, and behind them one grille across the deck over the radiator.
    const split = d0 + long * 0.42, lid = (d1 - split) - 0.12, wd = deckY * 0.86;
    for (const s of [1, -1]) {
      const cx = (split + d1) / 2, cy = s * deckY * 0.47;
      kit.handled(() => kit.box(lid, wd - 0.05, 0.04, m._shade(1.16), at(cx, cy, high + 0.016)));
      kit.box(lid + 0.04, wd - 0.01, 0.012, DARK, at(cx, cy, high + 0.004));                                  // the seam round it
      kit.box(lid * 0.9, 0.04, 0.035, DARK, at(cx, cy - s * (wd / 2 - 0.06), high + 0.03));                  // its hinge, on the middle line
      kit.box(0.04, 0.14, 0.03, DARK, at(cx + lid * 0.3, cy + s * wd * 0.28, high + 0.04));
      kit.post(0.07, 0.07, 0.05, m._shade(1.05), at(d1 + 0.02, s * (deckY + 0.02), deckTop + 0.022), 10);   // a filler
    }
    const g0 = d0 + 0.1, g1 = split - 0.08, n = Math.max(4, Math.round((g1 - g0) / 0.1));
    kit.box(g1 - g0 + 0.04, deckY * 1.72, 0.012, SOOTY, at((g0 + g1) / 2, 0, high + 0.004));
    for (let i = 0; i < n; i++) kit.box(0.04, deckY * 1.7, 0.03, m._shade(1.08), at(g0 + (g1 - g0) * i / (n - 1), 0, high + 0.022, 0, 0.5));
    for (const e of [1, -1]) kit.box(g1 - g0 + 0.06, 0.04, 0.05, m._shade(0.95), at((g0 + g1) / 2, e * deckY * 0.87, high + 0.02));
    kit.box(0.05, deckY * 1.78, 0.05, m._shade(0.95), at(g1 + 0.04, 0, high + 0.02));
  } else if (style !== 'heavy') {
    // Two dark openings under louvres, with the hinge between them, and a round cap for each filler.
    const n = Math.max(4, Math.round((long - 0.4) / 0.115));
    for (const s of [1, -1]) {
      kit.box(long - 0.26, deckY * 0.7, 0.012, SOOTY, at(mid, s * deckY * 0.42, high + 0.004));
      for (let i = 0; i < n; i++) kit.box(0.075, deckY * 0.7, 0.018, m._shade(1.08), at(d0 + 0.2 + (long - 0.4) * i / (n - 1), s * deckY * 0.42, high + 0.028, 0, 0.45));
      for (const e of [1, -1]) kit.box(long - 0.22, 0.035, 0.045, m._shade(0.95), at(mid, s * deckY * (0.42 + e * 0.37), high + 0.016));
      kit.post(0.07, 0.07, 0.05, m._shade(1.05), at(d1 + 0.02, s * (deckY + 0.02), deckTop + 0.022), 10);
    }
    kit.box(long - 0.2, 0.05, 0.03, DARK, at(mid, 0, high + 0.012));
    if (style === 'medium' && engine && engine.size >= 3) fan(d0 + long * 0.3, 0, Math.min(0.3, deckY * 0.36));
  } else {
    const r = Math.min(0.42, deckY * 0.42, long * 0.24);
    for (const s of [1, -1]) {
      fan(d0 + r + 0.14, s * deckY * 0.5, r);
      kit.add(new THREE.TorusGeometry(r * 0.5, 0.014, 4, 14), STEEL, at(d0 + r + 0.14, s * deckY * 0.5, high + 0.045));      // its guard
      kit.post(0.09, 0.09, 0.05, m._shade(1.05), at(d1 + 0.02, s * (deckY + 0.04), deckTop + 0.022), 10);                    // a filler
    }
    slats(d0 + 2 * r + 0.3, d1 - 0.12, 0, deckY * 1.5);
  }
  // A diesel breathes through drums beside the deck; a big petrol engine has raised intakes.
  if (engine && engine.fire < 1) {
    for (const s of [1, -1]) {
      const y = s * (deckY + Math.min(0.16, (yTop - deckY) * 0.55));
      kit.rod(0.13, 0.13, long * 0.5, m._shade(1.04), at(mid, y, deckTop + 0.13), 10);
      for (const e of [1, -1]) kit.rod(0.14, 0.14, 0.05, DARK, at(mid + e * long * 0.18, y, deckTop + 0.13), 10);
    }
  } else if (engine && engine.size >= 4) {
    for (const s of [1, -1]) kit.box(long * 0.34, 0.2, 0.13, m._shade(0.95), at(d1 - long * 0.2, s * (deckY - 0.05), high + 0.05));
  }
  kit.part('cloth');
  if (style !== 'light') kit.rod(0.11, 0.11, deckY * 1.7, CANVAS, at(d1 + 0.12, 0, deckTop + 0.1, 0, 0, Math.PI / 2), 8);          // a rolled sheet
}

function exhausts(m, kit, style) {
  const { engine } = m.spec, k = m.shape, { W, low, nose, rise, lift, rearX, top } = k;
  const big = 0.85 + (engine ? engine.size : 1) * 0.08;
  if (style === 'light') {                        // one silencer across the tail
    const z = nose - (nose - low) * 0.15, x = rearX(z) - 0.15;
    kit.add(new THREE.CylinderGeometry(0.12 * big, 0.12 * big, W * 1.36, 10), RUST, at(x, 0, lift + z));
    for (const y of [-0.42, 0.42]) kit.add(new THREE.CylinderGeometry(0.135 * big, 0.135 * big, 0.06, 10), DARK, at(x, y * W, lift + z));
    kit.box(0.03, W * 1.0, 0.2, m._shade(0.9), at(x - 0.17 * big, 0, lift + z + 0.02));                 // a plate that keeps men off it
    for (const y of [-0.42, 0.42]) kit.box(0.3, 0.04, 0.05, DARK, at(x - 0.02, y * W, lift + z + 0.135 * big));
    kit.rod(0.055, 0.055, 0.24, RUST, at(x - 0.14, -W * 0.56, lift + z), 8);
    kit.rod(0.038, 0.038, 0.02, SOOTY, at(x - 0.265, -W * 0.56, lift + z), 8);
  } else if (style === 'medium') {                // two pipes up the plate, behind guards
    const z = nose + rise * 0.12, x = rearX(z) - 0.11, high = rise * 0.78;
    for (const s of [1, -1]) {
      kit.post(0.1 * big, 0.1 * big, high, RUST, at(x, s * W * 0.52, lift + z + high / 2 - 0.1), 12);
      kit.post(0.065, 0.065, 0.12, RUST, at(x, s * W * 0.52, lift + z + high - 0.06), 8);
      kit.rod(0.065, 0.065, 0.2, RUST, at(x - 0.08, s * W * 0.52, lift + z + high + 0.02), 8);             // it blows backwards
      kit.rod(0.048, 0.048, 0.012, SOOTY, at(x - 0.183, s * W * 0.52, lift + z + high + 0.02), 8);
      kit.box(0.04, 0.34, high * 0.62, m._shade(0.95), at(x - 0.14, s * W * 0.52, lift + z + high * 0.36));
      for (const e of [1, -1]) kit.box(0.24, 0.03, high * 0.62, m._shade(0.85), at(x - 0.03, s * W * 0.52 + e * 0.16, lift + z + high * 0.36));
    }
  } else {                                        // two great silencers in armoured collars
    const z = nose - 0.05, high = rise * 0.98, x = rearX(nose) - 0.16;
    for (const s of [1, -1]) {
      const y = s * W * 0.4;
      kit.post(0.15 * big, 0.15 * big, high, RUST, at(x, y, lift + z + high / 2), 12);
      kit.post(0.17 * big, 0.17 * big, 0.06, DARK, at(x, y, lift + z + high), 12);
      kit.post(0.06, 0.06, 0.12, SOOTY, at(x, y, lift + z + high + 0.07), 8);
      kit.post(0.19 * big, 0.19 * big, high * 0.3, m._shade(0.92), at(x, y, lift + z + high * 0.12), 12);
      kit.box(0.2, 0.3, 0.05, m._shade(0.92), at(x + 0.08, y, lift + Math.min(top - 0.05, z + high * 0.75)));
    }
  }
}

// ---- turrets -------------------------------------------------------------------------

/** The turret's outline at a height from its middle: front, rear, half width. */
/** The bin on the back of a closed turret: its size and its middle. */
function binOf(m) {
  const [L, W, H] = m.turretHalf, middling = m.spec.turret.ring === 2;
  if (m.spec.turret.ring <= 1) return { long: 0.3, across: W * 1.16, high: 0.21, x: -L - 0.05, z: 0.05 };
  const long = middling ? 0.34 : 0.55;
  return { long, across: W * (middling ? 1.1 : 1.35), high: H * 0.82, x: -L - long / 2 + 0.06, z: -0.02 };
}

function turretShape(m) {
  const { turret, armour } = m.spec, [L, W, H] = m.turretHalf, t = turret.slope, a = armour.turret;
  const thick = (mm) => Math.max(0.02, mm * PLATE);
  const front = (z) => L - (z + H) * Math.tan(t.front), back = (z) => -L + (z + H) * Math.tan(t.rear), half = (z) => W - (z + H) * Math.tan(t.side);
  return { L, W, H, t, front, back, half, cut: Math.min(L, W) * 0.3, tf: thick(a.front), ts: thick(a.side), tr: thick(a.rear) };
}

export function turretCoax(spec) {
  const { turret, gun } = spec, c = gun.calibre / 1000, fx = turret.height * Math.tan(turret.slope.front);
  const face = -0.02 - fx / 2 + (0.34 + c) / 2;                                  // the mantlet's front, from the gun's pivot
  return { from: face - 0.2, muzzle: face + 0.34, y: Math.min(0.19 + c * 0.9, Math.min(turret.width * 0.55, 0.5 + c * 6) / 2 - 0.05), z: 0.03 };
}

/** The mantlet and the machine gun beside the main gun, which rise with it. */
export function mantlet(m) {
  const { turret, gun } = m.spec, [, W, H] = m.turretHalf, c = gun.calibre / 1000, kit = new Kit();
  const fx = 2 * H * Math.tan(turret.slope.front), x = -0.02 - fx / 2;
  const small = turret.ring <= 1, deep = 0.34 + c, high = Math.min(H * 1.6, 0.34 + c * 3), coax = turretCoax(m.spec);
  const wide = small ? Math.min(W * 1.3, 0.66 + c * 6) : Math.min(W * 1.1, 0.5 + c * 6);       // a small turret's shield is broad for its size
  const color = m._shade(0.95);
  if (turret.ring <= 1) {                  // a small turret: a rounded shield
    kit.add(new THREE.CylinderGeometry(high / 2, high / 2, wide, 12), color, at(x, 0, 0));
    kit.box(deep / 2, wide, high, color, at(x - deep / 4, 0, 0));
    for (const s of [1, -1]) {              // its cheeks, bolted on, and a thick collar round the gun
      kit.add(new THREE.CylinderGeometry(high / 2 + 0.025, high / 2 + 0.025, 0.05, 14), m._shade(1.05), at(x, s * (wide / 2 - 0.02), 0));
      for (const a of [-0.7, 0, 0.7]) kit.box(0.03, 0.035, 0.035, DARK, at(x + (high / 2 + 0.03) * Math.cos(a), s * (wide / 2 - 0.02), (high / 2 + 0.03) * Math.sin(a), 0, -a));
    }
    kit.rod(c * 1.25 + 0.085, c * 1.1 + 0.045, 0.24, m._shade(1.02), at(x + high / 2 + 0.07, 0, 0), 12);
  } else if (turret.ring === 2) {          // a broad plate with its corners taken off
    const ring = (at_, wd, hg) => [[at_, -wd, -hg], [at_, wd, -hg], [at_, wd, hg], [at_, -wd, hg]];
    const solid = loft([ring(x - deep / 2, wide / 2, high / 2), ring(x + deep * 0.34, wide / 2, high / 2), ring(x + deep / 2 + 0.02, wide * 0.43, high * 0.39)].map((r) => r.map(([u, v, z]) => [-z, v, u])));
    kit.add(solid.rotateY(Math.PI / 2), color);      // lofted standing, then laid forward
    for (const y of [-0.37, 0.37]) for (const e of [1, -1]) kit.box(0.03, 0.045, 0.045, DARK, at(x + deep / 2 + 0.02, y * wide, e * high * 0.3));
    kit.rod(c * 1.3 + 0.09, c * 1.1 + 0.05, 0.26, m._shade(1.04), at(x + deep / 2 + 0.12, 0, 0), 14);
  } else {                                  // a large turret: a heavy cast mantlet round the gun
    const ring = (at_, wd, hg) => [[at_, -wd, -hg], [at_, wd, -hg], [at_, wd, hg], [at_, -wd, hg]], face = x + deep / 2 + 0.05;
    const solid = loft([ring(x - deep * 0.45, wide / 2, high / 2), ring(face - 0.09, wide / 2, high / 2), ring(face, wide * 0.45, high * 0.4)].map((r) => r.map(([u, v, z]) => [-z, v, u])));
    kit.add(solid.rotateY(Math.PI / 2), color);
    kit.rod(high * 0.4, c * 1.5 + 0.03, deep * 0.72, m._shade(1.02), at(face + deep * 0.34, 0, 0), 16);
  }
  // The coaxial machine gun.
  const long = coax.muzzle - coax.from;
  kit.rod(0.052, 0.052, 0.1, m._shade(0.8), at(x + deep / 2, coax.y, coax.z), 8);
  kit.rod(0.026, 0.026, long, DARK, at(coax.from + long / 2, coax.y, coax.z), 6);
  kit.rod(0.042, 0.042, 0.14, STEEL, at(coax.muzzle - 0.2, coax.y, coax.z), 8);
  m._mesh(kit, m.gun, GUN);
}

export function tankTurret(m) {
  const { turret, armour } = m.spec, k = turretShape(m), { L, W, H, t, cut } = k, kit = new Kit();
  const fx = 2 * H * Math.tan(t.front), sy = 2 * H * Math.tan(t.side), rx = 2 * H * Math.tan(t.rear);
  const ring = (a, b, w, z, c) => [[b + c * 1.5, -w, z], [a - c, -w, z], [a, -w + c, z], [a, w - c, z],
    [a - c, w, z], [b + c * 1.5, w, z], [b, w - c * 1.2, z], [b, -w + c * 1.2, z]];
  kit.post(W * 0.8, W * 0.8, 0.1, STEEL, at(0, 0, -H), 18);
  kit.add(loft([ring(L, -L, W, -H + 0.03, cut), ring(L - fx, -L + rx, W - sy, H, cut * 0.9)]), m.paint);
  m._plate(kit, 2 * H * 0.86, (W - cut) * 1.96, armour.turret.front, at(L - fx / 2, 0, 0, 0, -t.front));
  for (const s of [1, -1]) {
    const thick = Math.max(0.015, armour.turret.side * PLATE);
    kit.box((2 * L - cut * 2.6) * 0.95, thick, 2 * H * 0.8, m._shade(1.06), at(cut * 0.25, s * (W - sy / 2 + thick / 2), 0, s * t.side));
  }

  const size = turret.ring, [sx, sideways] = seatOf(turret, 'commander'), cx = sx * L, cy = sideways * W;
  const tall = [0.22, 0.21, 0.28][size - 1] ?? 0.2, wide = [0.33, 0.33, 0.37][size - 1] ?? 0.3;      // a one-man turret: a big cupola for its size
  kit.part('cupola', { hole: [cx, cy, H + tall - 0.016, wide * 0.74] });
  kit.handled(() => kit.post(wide, wide * 0.88, tall, m._shade(0.95), at(cx, cy, H + tall / 2 - 0.02), 14));
  kit.box(0.09, wide * 0.95, 0.09, m._shade(0.8), at(cx - wide * 0.9, cy, H + tall - 0.045));       // the lid's hinge
  const blocks = size === 3 ? 8 : 6;
  for (let i = 0; i < blocks; i++) {
    const a = i * Math.PI * 2 / blocks + 0.3;
    kit.box(0.05, 0.12, size === 1 ? 0.055 : 0.07, GLASS, at(cx + wide * 0.93 * Math.cos(a), cy + wide * 0.93 * Math.sin(a), H + tall / 2 - 0.01, 0, 0, a));
  }
  const roof = (seat) => [clamp(turret.inside[seat][0] * L, -L + rx + 0.25, L - fx - 0.25), clamp(turret.inside[seat][1] * W, -(W - sy - 0.22), W - sy - 0.22)];
  if (turret.inside.gunner) {             // the gunner's sight hood
    const [x, y] = roof('gunner');
    kit.box(0.2, 0.15, 0.1, m._shade(1.1), at(x + 0.12, y, H + 0.04));
    kit.box(0.02, 0.11, 0.05, GLASS, at(x + 0.225, y, H + 0.05));
  }
  if (turret.inside.loader) {             // the loader's hatch: two flaps
    const [x, y] = roof('loader');
    for (const e of [1, -1]) {
      kit.part('lid', { hinge: [x, y + e * 0.19, H + 0.02], turn: [-e * 2.1, 0, 0], hole: [x, y + e * 0.095, H + 0.006, 0.19, 0.09] });
      kit.handled(() => kit.box(0.4, 0.18, 0.035, m._shade(1.12), at(x, y + e * 0.095, H + 0.016)));
      kit.box(0.07, 0.03, 0.025, DARK, at(x, y + e * 0.19, H + 0.03));
    }
    kit.part();
  }
  if (size > 1) kit.add(new THREE.SphereGeometry(0.13, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), m._shade(1.02), at(L * 0.2, 0, H));       // ventilator
  for (const [x, y] of [[L - fx - 0.2, 0], [-L * 0.45, W - sy - 0.16], [-L * 0.45, -(W - sy - 0.16)]]) {
    kit.add(new THREE.TorusGeometry(size === 1 ? 0.04 : 0.06, 0.018, 4, 10), DARK, at(x, y, H + (size === 1 ? 0.015 : 0.03), Math.PI / 2));                  // lifting eyes
  }
  for (const s of [1, -1]) {              // a port in each side
    const thick = Math.max(0.015, armour.turret.side * PLATE);
    kit.add(new THREE.CylinderGeometry(H * 0.22, H * 0.22, 0.012, 10), m._shade(0.85), at(-L * 0.42, s * (W - sy / 2 + thick + 0.004), -H * 0.05, s * t.side));
    if (size === 1) continue;
    const side = at(cut * 0.25, s * (W - sy / 2 + thick), 0, s * t.side), on = (a, b, c) => side.clone().multiply(at(a, s * b, c)), long = (2 * L - cut * 2.6) * 0.95;
    kit.box(long * 0.86, 0.028, 0.032, DARK, on(0, 0.055, H * 0.64));                     // a rail for riders
    for (const e of [-0.4, 0, 0.4]) kit.box(0.03, 0.06, 0.03, DARK, on(long * e, 0.028, H * 0.64));
    if (size === 2) for (let i = 0; i < 9; i++) kit.box(0.032, 0.026, 0.032, m._shade(0.78), on(long * (i / 8 - 0.5) * 0.92, 0, -H * 0.7));
  }

  // A bin on the back; a small turret's is shallow and sits high, clear of an engine deck.
  const { long, across, high, x, z } = binOf(m);
  kit.box(long, across, high, m._shade(0.88), at(x, 0, z));
  kit.box(long + 0.03, across + 0.03, 0.035, m._shade(1.1), at(x, 0, size === 1 ? z + high / 2 : H * 0.4));
  for (const y of [-0.3, 0.3]) kit.box(long + 0.045, 0.05, high + (size === 1 ? 0.01 : H * 0.02), DARK, at(x, y * across, z));
  if (size === 1) {                        // bolts along the feet of the side plates
    for (const s of [1, -1]) for (let i = 0; i < 6; i++) kit.box(0.03, 0.025, 0.03, m._shade(0.78), at(-L * 0.62 + i * L * 0.24, s * (W - 0.13 * sy + Math.max(0.015, armour.turret.side * PLATE)), -H * 0.74));
  }
  kit.part('aerial');
  kit.post(0.035, 0.035, 0.06, DARK, at(-L * 0.72, -W * 0.55, H + 0.02), 6);
  kit.post(0.012, 0.008, 2.2, DARK, at(-L * 0.72, -W * 0.55, H + 1.1), 4);                                        // aerial
  m.vent = [cx, cy, H + tall, 0.42];
  m.top = m._mesh(kit, m.turret);
  // The commander's hatch, which stands open on a tank that has been left.
  // It turns about the cupola's rim, on a broad hinge that joins the two at any angle.
  const lid = wide * 0.88, rim = wide * 0.86;
  m.hatch = m._mesh(new Kit().post(lid, lid * 0.92, 0.05, m._shade(1.08), at(rim, 0, 0.025), 12)
    .box(0.09, 0.14, 0.035, DARK, at(rim * 0.95, 0, 0.06))
    .box(0.2, wide * 1.25, 0.045, m._shade(1), at(0.07, 0, 0.022)), m.turret);
  m.hatch.position.set(cx - rim, cy, H + tall - 0.02);
  const out = armour.turret.side * PLATE - sy / 2 + 0.012;
  m._number(m.turret, Math.min(1, L * 0.85), at(-L * 0.08, W + out, 0, t.side), at(-L * 0.08, -W - out, 0, -t.side));
}

/** The walls of a turret without a roof, closed at the corners: what is outside, what is inside, and the rim. */
function walls(k) {
  const { H, front, back, half, tf, ts, tr } = k;
  const ring = (z, out) => {
    const a = front(z) + tf - (out ? 0 : tf), b = back(z) + (out ? 0 : tr), w = half(z) + ts - (out ? 0 : ts);
    return [[b, -w, z], [a, -w, z], [a, w, z], [b, w, z]];
  };
  const low = -H + 0.02, sheets = [[], [], []];
  const [o0, o1, i0, i1] = [ring(low, true), ring(H, true), ring(low, false), ring(H, false)];
  for (let i = 0; i < 4; i++) {
    const j = (i + 1) % 4;
    sheets[0].push([o0[i], o0[j], o1[j], o1[i]]);
    sheets[1].push([i0[j], i0[i], i1[i], i1[j]]);
    sheets[2].push([o1[i], o1[j], i1[j], i1[i]]);
  }
  return sheets.map((quads) => {
    const pos = [];
    for (const [a, b, c, d] of quads) pos.push(...a, ...b, ...c, ...a, ...c, ...d);
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.computeVertexNormals();
    return g;
  });
}

export function openTurret(m) {
  const { turret, gun, armour } = m.spec, k = turretShape(m), { L, W, H, t, front, back, half } = k, kit = new Kit();
  const [outside, inside, rim] = walls(k), floor = -H + 0.05;
  kit.add(outside, m.paint); kit.add(inside, m._shade(0.78)); kit.add(rim, m._shade(1.18));
  kit.post(W * 0.82, W * 0.82, 0.1, STEEL, at(0, 0, -H), 18);
  // Inside: ready rounds along the back wall, the radio, seats and the gunner's wheel.
  const wall = back(floor + 0.2) + k.tr + 0.1, c = gun.calibre;
  const rounds = new Kit();
  round(rounds, c, at());
  const one = rounds.geometry(), up = 0.16 + c * 0.0042;
  for (let i = 0; i < 6; i++) kit.merge(one, at(wall, -W * 0.14 + i * W * 0.13, floor + up * 0.6, 0, -Math.PI / 2, 0));
  kit.box(0.1, W * 0.82, 0.05, STEEL, at(wall, W * 0.19, floor + 0.04));
  kit.box(0.18, 0.34, 0.2, m._shade(0.6), at(wall + 0.02, -W * 0.52, floor + 0.2));
  for (const y of [-0.06, 0.06]) kit.rod(0.028, 0.028, 0.02, '#c9c2a0', at(wall + 0.12, -W * 0.52 + y, floor + 0.22), 8);
  for (const seat of ['gunner', 'commander']) {
    const [x, y] = seatOf(turret, seat);
    kit.post(0.14, 0.14, 0.05, '#4a3f2c', at(x * L - 0.08, y * W, floor + 0.06), 10);
  }
  kit.add(new THREE.TorusGeometry(0.11, 0.018, 4, 10), DARK, at(front(0) - 0.24, half(0) - 0.14, -0.02, 0, Math.PI / 2 - 0.5, 0));
  for (const s of [1, -1]) {                // grab rails outside, under the rim
    kit.box(2 * L * 0.5, 0.025, 0.03, DARK, at(-L * 0.12, s * (half(H - 0.08) + k.ts + 0.03), H - 0.08));
  }
  // Outside: a hooded slit each side of the gun, bolts along the foot of the walls, a bin and the aerial at the back.
  for (const s of [1, -1]) {
    const face = at(front(0.02) + k.tf / Math.cos(t.front), s * (half(0) - 0.13), 0.02, 0, -t.front);
    kit.box(0.06, 0.17, 0.12, m._shade(0.97), face.clone().multiply(at(0.02))).box(0.02, 0.12, 0.03, SOOTY, face.clone().multiply(at(0.047))).box(0.1, 0.2, 0.03, m._shade(1.2), face.clone().multiply(at(0.035, 0, 0.07)));
    for (let i = 0; i < 7; i++) kit.box(0.03, 0.025, 0.03, m._shade(0.78), at(-L * 0.72 + i * L * 0.24, s * (half(-H * 0.76) + k.ts), -H * 0.76));
  }
  kit.part('cloth');
  for (const y of [-0.42, 0.42]) kit.box(0.2, 0.035, 0.035, DARK, at(back(0) - 0.08, y * W, 0.0));
  kit.rod(0.095, 0.095, W * 1.05, CANVAS, at(back(0.08) - 0.1, 0, 0.09, 0, 0, Math.PI / 2), 10);
  for (const y of [-0.42, 0.42]) kit.rod(0.102, 0.102, 0.04, DARK, at(back(0.08) - 0.1, y * W, 0.09, 0, 0, Math.PI / 2), 10);
  kit.part('aerial').box(0.09, 0.07, 0.06, DARK, at(back(H - 0.06) - 0.03, -half(H) + 0.1, H - 0.06)).post(0.012, 0.008, 2.0, DARK, at(back(H - 0.06) - 0.05, -half(H) + 0.1, H + 0.95), 4);
  m.vent = [0, 0, H, Math.min(L, W) * 0.8];
  m.top = m._mesh(kit, m.turret);
  const out = armour.turret.side * PLATE - Math.tan(t.side) * H + 0.012;
  m._number(m.turret, Math.min(0.8, L * 0.7), at(-L * 0.1, W + out, -0.05, t.side), at(-L * 0.1, -W - out, -0.05, -t.side));
}

// ---- where a hole lies ---------------------------------------------------------------

/** Move a point on a tank's hit box on to the body as drawn: [x, y, z, how far the face there leans back, how far it
 * is turned]. `[x, y, z]` is from the box's middle. */
export function toTankPlate(m, box, face, [x, y, z]) {
  if (box === 'turret') return toTurretPlate(m, face, [x, y, z]);
  const k = m.shape, { low, nose, top, frontX, rearX, wide } = k;
  const h = clamp(z, low + 0.1, top - 0.09), upper = h >= nose;
  if (face === 'front') {
    const foot = nose + k.tf * Math.sin(k.front) + 0.03 * k.rise + 0.04;       // the lowest of the glacis plate's outer face
    const whole = h > nose - 0.03 && h < foot ? Math.min(foot, top - 0.09) : h, plated = whole >= nose;
    return [frontX(whole) + (plated ? k.tf / Math.cos(k.front) : 0), clamp(y, 0.12 - wide(whole), wide(whole) - 0.12), whole, plated ? k.front : -Math.atan(0.8), 0];
  }
  if (face === 'rear') return [rearX(h), clamp(y, 0.12 - wide(h), wide(h) - 0.12), h, upper ? k.rear : -Math.atan(0.3 / (nose - low)), 0];
  if (face === 'left' || face === 'right') {
    const s = face === 'left' ? 1 : -1, plated = h >= k.from && top - k.from > 0.15;
    return [clamp(x, rearX(h) + 0.14, frontX(h) - 0.14), s * (wide(h) + (plated ? k.ts : 0)), h, upper ? k.side : -Math.atan(0.06 * k.W / (nose - low)), 0];
  }
  if (face !== 'top') return [x, y, z];
  const px = clamp(x, k.xr + 0.12, k.xf - 0.12), py = clamp(y, 0.12 - k.yTop, k.yTop - 0.12);
  if (px < k.d0 || px > k.d1 || Math.abs(py) > k.deckY) return [px, py, top];
  return [clamp(px, k.d0 + 0.07, k.d1 - 0.07), clamp(py, 0.09 - k.deckY, k.deckY - 0.09), top + k.deckH + 0.012];      // on the engine deck
}

function toTurretPlate(m, face, [x, y, z]) {
  const k = turretShape(m), { L, H, front, back, half, cut } = k, open = m.spec.turret.open;
  const h = clamp(z, -H + 0.08, H - 0.07), s = face === 'left' ? 1 : face === 'right' ? -1 : 0;
  if (face === 'front') {
    // The closed turret's front plate ends a little above the ring.
    const up = open ? h : clamp(h, -H + k.tf * Math.sin(k.t.front) + 0.14 * H + 0.04, H * 0.8);
    const wide = open ? half(up) - 0.08 : half(up) - cut - 0.05;
    return [front(up) + k.tf / (open ? 1 : Math.cos(k.t.front)), clamp(y, -wide, wide), up, k.t.front, 0];
  }
  if (face === 'rear') {
    const wide = open ? half(h) - 0.08 : half(h) - cut * 1.2 - 0.05;
    if (!open) {            // on the bin, if it is in front of the plate there
      const b = binOf(m), up = b.high / 2, side = b.across / 2, y0 = clamp(y, -wide, wide);
      if (Math.abs(y0) < side + 0.08 && Math.abs(h - b.z) < up + 0.08) return [b.x - b.long / 2 - 0.023, clamp(y0, 0.1 - side, side - 0.1), clamp(h, b.z - up + 0.1, b.z + up - 0.1), 0, 0];
    }
    return [back(h), clamp(y, -wide, wide), h, k.t.rear, 0];
  }
  if (s) {
    const length = (2 * L - cut * 2.6) * 0.95, mid = cut * 0.25;       // the side plate's own length
    const px = open ? clamp(x, back(h) + 0.1, front(h) - 0.1) : clamp(x, mid - length / 2 + 0.08, mid + length / 2 - 0.08);
    const hz = open ? h : clamp(h, -H * 0.7, H * 0.7);
    return [px, s * (half(hz) + k.ts / (open ? 1 : Math.cos(k.t.side))), hz, k.t.side, 0];
  }
  if (face !== 'top') return [x, y, z];
  // An open turret has no roof: the scar is on its floor.
  const roof = open ? -H + 0.06 : H, wide = half(H) - 0.16;
  const rear = open ? 0.16 : cut * 1.4 + 0.04, fore = open ? 0.16 : cut + 0.04;         // a closed roof has its corners off
  const px = clamp(x, back(H) + rear, front(H) - fore), py = clamp(y, -wide, wide);
  const on = open ? Math.min(1, (k.W * 0.82 - 0.1) / (Math.hypot(px, py) || 1)) : 1;       // the floor is round
  return [px * on, py * on, roof];
}
