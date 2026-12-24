// The body of the assault gun (vehicles.js, and in a battle casemates.js): the medium
// hull's running gear under a broad, closed box without a turret, its short thick gun
// low in a heavy front plate. `assaultPlate` says where a hit on the engine's boxes lies
// on it; the plates of its sides and what stands on its roof are parts that a wreck
// can burst or carry off with its roof (wrecks.js).

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, PLATE, STEEL, STYLES, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN } from './weather.js';

const FENDER = 0.86, FLOOR = 0.45;
// The box: its roof and foot, where its front, its sides and its back are at a height, and what its corners have off.
const ROOF = 2.08, SILL = 0.9, TAN = 0.24, CUT = 0.34;
const X = (z) => 1.94 - (z - 1.1) * TAN, S = (z) => 1.76 - (z - SILL) * 0.13, R = (z) => -0.98 + (z - SILL) * 0.1;
/** The roof of a blown-up wreck: the outline of the box's top, and the two halves it splits into, each about its outer edge. */
export const ASSAULT_ROOF = {
  z: ROOF, floor: SILL + 0.06, rim: [[R(ROOF), -S(ROOF)], [X(ROOF) - CUT, -S(ROOF)], [X(ROOF), -S(ROOF) + CUT], [X(ROOF), S(ROOF) - CUT], [X(ROOF) - CUT, S(ROOF)], [R(ROOF), S(ROOF)]],
  halves: [
    { side: 1, angle: 1.95, outline: [[R(ROOF), 0.015], [X(ROOF), 0.015], [X(ROOF), S(ROOF) - CUT], [X(ROOF) - CUT, S(ROOF)], [R(ROOF), S(ROOF)]] },
    { side: -1, angle: 0.75, outline: [[R(ROOF), -S(ROOF)], [X(ROOF) - CUT, -S(ROOF)], [X(ROOF), -S(ROOF) + CUT], [X(ROOF), -0.015], [R(ROOF), -0.015]] },
  ],
};

/** Running gear, a tub between the tracks, guards over them, hooks and lamps. Parts have the names wrecks.js knows. */
function under(m, kit, c, nose, tail) {
  const { size } = m, W = size.tracks.gauge / 2, w = size.tracks.width, L = size.tracks.length / 2, y = W + w / 2;
  tracksUnder(m, STYLES.medium);
  kit.part('body').add(prism([[-L + 0.2, FLOOR], [nose - 0.42, FLOOR], [nose, 0.76], [nose - 0.2, FENDER + 0.06], [tail, FENDER + 0.06], [tail - 0.06, 0.78]], -W, W), c(0.9)).part();
  slab(kit, [[nose - 0.42, 0.04 - W, FLOOR + 0.01], [nose - 0.42, W - 0.04, FLOOR + 0.01], [nose - 0.01, W - 0.04, 0.75], [nose - 0.01, 0.04 - W, 0.75]], 0.1, c(1.0), [1, 0, -1]);
  for (const s of [1, -1]) {
    for (const e of [1, 0, -1]) {
      kit.part('guard', { x: e * L * 0.7, y: s * W, z: FENDER, half: L * 0.27, side: s, end: e });
      kit.handled(() => kit.box(e ? L * 0.56 : L * 0.86, w + 0.1, 0.035, c(0.85), at(e * L * 0.7, s * y, FENDER)));
      if (e) kit.box(0.3, w + 0.1, 0.03, c(0.8), at(e * (L + 0.015), s * y, FENDER - 0.085, 0, e * 0.7));
    }
    kit.part(); hook(kit, nose - 0.2, s * W * 0.62, 0.6, 1, c(0.85)); hook(kit, -L + 0.14, s * W * 0.62, 0.62, -1, c(0.85));
  }
  hook(kit, size.hook[0] + 0.05, 0, size.hook[1], -1, c(0.72));
}

/** The commander's cupola at [x, y] on a roof at height Z, its lid laid back. */
function cupola(kit, c, x, y, Z) {
  kit.part('cupola', { hole: [x, y, Z + 0.15, 0.26], roof: 1 });
  kit.post(0.37, 0.33, 0.15, c(0.95), at(x, y, Z + 0.07), 16).post(0.34, 0.34, 0.03, c(1.14), at(x, y, Z + 0.14), 16).post(0.26, 0.26, 0.01, SOOTY, at(x, y, Z + 0.154), 14);
  for (let i = 0; i < 7; i++) { const a = i * Math.PI * 2 / 7; kit.box(0.05, 0.14, 0.055, GLASS, at(x + 0.34 * Math.cos(a), y + 0.34 * Math.sin(a), Z + 0.085, 0, 0, a)); }
  kit.post(0.29, 0.28, 0.045, c(1.12), at(x - 0.6, y, Z + 0.12, 0, 0.2), 16).box(0.1, 0.18, 0.06, c(0.75), at(x - 0.36, y, Z + 0.11)).part();
}
/** The loader's hatch, two flaps that stand open. */
function flaps(kit, c, x, y, Z) {
  kit.part('hatch', { roof: -1 });
  kit.box(0.62, 0.62, 0.035, c(0.88), at(x, y, Z + 0.015)).box(0.5, 0.48, 0.01, SOOTY, at(x, y, Z + 0.036));
  for (const s of [1, -1]) kit.box(0.5, 0.035, 0.24, c(1.12), at(x, y + s * 0.36, Z + 0.07, -s * 1.1));
  kit.part();
}
/** A round lid that is shut, with its hinge. */
function lid(kit, c, x, y, Z) {
  kit.part('lid', { hinge: [x - 0.24, y, Z + 0.03], hole: [x, y, Z + 0.007, 0.23], roof: 1 });
  kit.post(0.27, 0.25, 0.045, c(1.12), at(x, y, Z + 0.022), 14).box(0.14, 0.26, 0.04, DARK, at(x - 0.21, y, Z + 0.035)).part();
}
/** A sight in a hood, and a fan under a dome. */
function sight(kit, c, x, y, Z) { kit.part('hatch', { roof: 1 }).box(0.22, 0.2, 0.14, c(1.06), at(x, y, Z + 0.06)).box(0.02, 0.14, 0.06, GLASS, at(x + 0.112, y, Z + 0.075)).part(); }
function fan(kit, c, x, y, Z) { kit.part('hatch', { roof: -1 }).post(0.2, 0.2, 0.04, c(0.85), at(x, y, Z + 0.01), 14).add(new THREE.SphereGeometry(0.16, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), c(1.04), at(x, y, Z + 0.02)).part(); }
function aerial(kit, x, y, z) { kit.part('aerial', { roof: 1 }).post(0.035, 0.035, 0.1, DARK, at(x, y, z + 0.03), 6).post(0.012, 0.007, 2.0, DARK, at(x, y, z + 1.04), 4).part(); }
function lamps(kit, c, x, y, z) { for (const s of [1, -1]) { kit.part('lamp'); lamp(kit, x, s * y, z, c(0.82), 0.09, 0.16); kit.part(); } }

/** Aprons outside the track on the side s: n plates, `tall`, hung from the guard. */
function skirt(kit, c, s, n, tall, long) {
  for (let i = 0; i < n; i++) {
    const x = (i - (n - 1) / 2) * (long + 0.05), y = s * 1.815, end = i === 0 ? -1 : i === n - 1 ? 1 : 0, a = long / 2, k = Math.min(0.2, tall * 0.5), z = FENDER + 0.03;
    const line = [[x - a, z], [x - a, z - tall + (end < 0 ? k : 0)], [x - a + (end < 0 ? k : 0), z - tall], [x + a - (end > 0 ? k : 0), z - tall], [x + a, z - tall + (end > 0 ? k : 0)], [x + a, z]];
    kit.part('skirt', { y, top: z, side: s }); slab(kit, line.map(([px, pz]) => [px, y - s * 0.015, pz]), 0.03, c(i % 2 ? 1.0 : 1.08), [0, s, 0]);
    for (const e of [1, -1]) kit.box(0.07, 0.05, 0.09, DARK, at(x + e * a * 0.62, y, z - 0.02));
    kit.part();
  }
}

/** The assault gun: an upright box as wide as the tracks, far forward, plate upon plate on its front, a broad shield on the gun; behind it a long flat deck. */
export function assaultGun(m, kit) {
  const { size } = m, { gun, armour, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, tf = armour.front * PLATE, ts = armour.side * PLATE, chief = seats.find((s) => s.who === 'commander'), loader = seats.find((s) => s.who === 'loader');
  under(m, kit, c, 2.86, -2.84);
  const Z = ROOF, low = SILL, tan = TAN, cut = CUT, lean = Math.atan(0.13), rake = Math.atan(tan);
  const ring = (z) => [[R(z), -S(z), z], [X(z) - cut, -S(z), z], [X(z), -S(z) + cut, z], [X(z), S(z) - cut, z], [X(z) - cut, S(z), z], [R(z), S(z), z]];
  kit.part('body').add(loft([ring(low), ring(Z)]), m.paint).part();
  // The nose: short, a thick plate that runs up under the box.
  kit.add(prism([[1.5, 0.9], [2.62, 0.9], [2.0, 1.06], [1.5, 1.06]], -W, W), c(0.95)); slab(kit, [[2.86, 0.03 - W, 0.77], [2.86, W - 0.03, 0.77], [2.0, W - 0.03, 1.04], [2.0, 0.03 - W, 1.04]], tf * 0.8, c(1.06), [0.3, 0, 1]);
  for (let i = -4; i <= 4; i++) kit.box(0.06, 0.07, 0.03, c(0.72), at(2.74, i * 0.28, 0.955, 0, 0.3));

  // Its front: the plate itself, thick at the corners too, and on it two more slabs, each a step smaller, left and right of the gun.
  const [gx, gy, gz] = gun.at, p = (y, z) => [X(z), y, z], n = [1, 0, tan], hole = 0.3, side = (z) => S(z) - cut, face = (y0, y1, z0, z1, t, k) => slab(kit, [p(y0, z0), p(y1, z0), p(y1, z1), p(y0, z1)], t, c(k), n), a = 1.02, b = Z + 0.02;
  const wing = tf * 0.414, cheek = (quad, k) => kit.add(loft([a, b].map((z) => quad(z))), c(k));
  cheek((z) => [[X(z), gy + hole, z], [X(z) + tf, gy + hole, z], [X(z) + tf, side(z) + wing, z], [X(z), side(z), z]], 1.08);
  cheek((z) => [[X(z), -side(z), z], [X(z) + tf, -side(z) - wing, z], [X(z) + tf, gy - hole, z], [X(z), gy - hole, z]], 1.08);
  face(gy - hole, gy + hole, a, gz - hole, tf, 1.08); face(gy - hole, gy + hole, gz + hole, b, tf, 1.08);
  const off = tf * 1.414 - 0.05;          // the corners, joined to it without a gap
  cheek((z) => [[X(z), side(z), z], [X(z) + tf, side(z) + wing, z], [X(z) - cut + off, S(z) + 0.05, z], [X(z) - cut, S(z), z]], 1.0);
  cheek((z) => [[X(z) - cut, -S(z), z], [X(z) - cut + off, -S(z) - 0.05, z], [X(z) + tf, -side(z) - wing, z], [X(z), -side(z), z]], 1.0);
  const more = (y0, y1, z0, z1, k) => { slab(kit, [p(y0, z0), p(y1, z0), p(y1, z1), p(y0, z1)].map(([x, y, z]) => [x + tf, y, z]), 0.09, c(k), n); for (const y of [y0 + 0.09, y1 - 0.09]) for (const z of [z0 + 0.09, z1 - 0.09]) kit.rod(0.036, 0.036, 0.04, c(0.68), at(X(z) + tf + 0.105, y, z, 0, -rake), 6); };
  more(gy + 0.62, side(b) - 0.05, 1.26, 1.96, 1.02); more(0.05 - side(b), gy - 0.62, 1.26, 1.96, 1.02);
  // The driver's slot, in the left one.
  const v = (z, up) => at(X(z) + tf + 0.09 + up, 0.84, z, 0, -rake);
  kit.box(0.1, 0.42, 0.22, c(0.94), v(1.66, 0.04)).box(0.02, 0.3, 0.045, SOOTY, v(1.65, 0.092)).box(0.17, 0.48, 0.045, c(1.18), v(1.79, 0.06));

  // Sides: two plates with a seam between them, rungs; skirts below that hide half the running gear.
  for (const s of [1, -1]) {
    const q = (x, z) => [x, s * S(z), z];
    kit.part('wall', { id: `side${s}`, burst: { at: [0, s * S(low), low], axis: [1, 0, 0], angle: -s * (s > 0 ? 0.6 : 0.45) } });
    for (const [x0, x1] of [[-0.9, 0.36], [0.42, 1.5]]) slab(kit, [q(x0, low + 0.06), q(x1, low + 0.06), q(x1 - (x1 > 1 ? 0.22 : 0), Z - 0.05), q(x0, Z - 0.05)], ts, c(1.06), [0, s, 0.1]);
    for (const z of [1.2, 1.5, 1.8]) pipe(kit, [[-0.72, s * (S(z) + ts), z], [-0.72, s * (S(z) + ts + 0.06), z], [-0.46, s * (S(z) + ts + 0.06), z], [-0.46, s * (S(z) + ts), z]], 0.016, STEEL, 6);
    kit.part();
    skirt(kit, c, s, 4, 0.46, 1.04);
  }
  lamps(kit, c, 2.52, W + 0.2, 1.08);

  // The deck: long and flat, two covers with slats, a bin on each guard, two pipes up the tail behind plates.
  const D = 1.3; kit.add(loft([[-2.82, 1.24, 0.9], [-2.7, 1.16, D]].map(([x, y, z]) => [[x, -y, z], [-0.9, -y, z], [-0.9, y, z], [x, y, z]])), c(0.9));
  kit.part('gear');
  for (const s of [1, -1]) { kit.box(1.34, 0.96, 0.045, c(1.02), at(-1.92, s * 0.55, D + 0.015)).box(1.16, 0.78, 0.012, SOOTY, at(-1.92, s * 0.55, D + 0.04)); for (let i = 0; i < 8; i++) kit.box(0.07, 0.8, 0.03, c(1.14), at(-2.43 + i * 0.146, s * 0.55, D + 0.052)); }
  kit.part();
  for (const s of [1, -1]) {
    kit.part('stow', { side: s }); chest(kit, -1.72, s * (W + 0.2), FENDER + 0.018, [1.2, 0.36, 0.34], c(0.92), c(1.12)); kit.part();
    kit.post(0.09, 0.09, 0.6, RUST, at(-2.98, s * 0.72, 1.12), 10).post(0.055, 0.055, 0.14, RUST, at(-2.98, s * 0.72, 1.48), 8).post(0.04, 0.04, 0.01, SOOTY, at(-2.98, s * 0.72, 1.552), 8);
    kit.box(0.03, 0.32, 0.36, c(1.0), at(-3.1, s * 0.72, 1.06)); for (const z of [0.95, 1.2]) kit.box(0.28, 0.05, 0.05, DARK, at(-2.96, s * 0.72 + 0.13, z));
  }
  // Behind the box a rolled sheet.
  kit.part('cloth').cloth(() => kit.rod(0.15, 0.15, 1.7, CANVAS, at(R(1.66) - 0.17, 0, 1.72, 0, 0, Math.PI / 2), 9)); for (const y of [-0.55, 0.55]) kit.box(0.32, 0.05, 0.32, LEATHER, at(R(1.66) - 0.17, y, 1.72)); kit.part();

  cupola(kit, c, chief.x, chief.y, Z); flaps(kit, c, loader.x, loader.y, Z); lid(kit, c, 1.12, 0.92, Z); sight(kit, c, 1.02, 0.36, Z); fan(kit, c, 0.86, -0.5, Z); aerial(kit, -0.62, 1.32, Z);

  // The gun: a broad shield with cut edges that moves with it, and a brake on the muzzle.
  const g = new Kit(), r = gun.calibre / 2000, L = gun.length, back = 0.2, shield = (x, y, z, k) => [[-y + k, -z], [y - k, -z], [y, -z + k], [y, z - k], [y - k, z], [k - y, z], [-y, z - k], [-y, k - z]].map(([h, u]) => [-u, h, x - u * 0.12]);
  g.add(new THREE.SphereGeometry(0.25, 16, 10), c(0.8)); g.add(loft([shield(back, 0.5, 0.36, 0.1), shield(back + 0.13, 0.5, 0.36, 0.1), shield(back + 0.24, 0.34, 0.25, 0.08)]).rotateY(Math.PI / 2), c(1.04));
  const tube = new Kit();
  g.rod(0.2, 0.155, 0.32, c(0.96), at(back + 0.38), 16);
  tube.rod(r * 2.35, r * 2.0, L - 0.75, c(0.88), at((L + 0.5) / 2), 16);
  tube.rod(r * 2.7, r * 2.7, 0.07, c(0.74), at(L - 0.31), 16).rod(r * 2.7, r * 2.7, 0.07, c(0.74), at(L - 0.18), 16).rod(r * 2.6, r * 2.3, 0.08, c(0.74), at(L - 0.04), 16).rod(r * 1.7, r * 1.7, 0.32, SOOTY, at(L - 0.18), 12).rod(r, r, 0.012, SOOTY, at(L + 0.001), 12);
  for (const s of [1, -1]) tube.box(0.3, 0.05, 0.09, c(0.74), at(L - 0.18, 0, s * r * 2.1));
  m._mesh(g, m.gun, GUN); m._mesh(tube, m.barrel, GUN);          // the barrel runs back when it fires
  const nz = 1.5, [left, right] = m._number(m.frame, 0.66, at(0.96, S(nz) + ts + 0.02, nz, lean), at(0.96, -S(nz) - ts - 0.02, nz, -lean));
  m.onParts = [[left, 'side1'], [right, 'side-1']];          // the numbers go where their plates go
}

/** Where a hit on the engine's boxes lies on the drawing: {at, normal}, both in the drawing's axes (z from the ground).
 * `box` is 'hull' or 'turret' (the casemate), `point` where the shell met that box. A box stands higher or further
 * out than the plates in places: the point is brought on to what is drawn. */
export function assaultPlate(size, box, face, [x, y, z]) {
  const tf = size.armour.front * PLATE, ts = size.armour.side * PLATE, W = size.tracks.gauge / 2, L = size.tracks.length / 2, gy = size.gun.at[1];
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v)), side = face === 'left' ? 1 : face === 'right' ? -1 : 0, s = y < 0 ? -1 : 1;
  const on = (p, n, t = 0) => { const l = Math.hypot(...n), u = n.map((v) => v / l); return { at: p.map((v, i) => v + u[i] * t), normal: u }; };
  // The thick plate that runs up from the nose to the box, at a height.
  const nose = (py, h) => { const zz = clamp(h, 0.915, 1.1); return on([2.86 - (zz - 0.91) / 0.314, py, zz], [0.3, 0, 0.954]); };
  if (face === 'bottom') return on([clamp(x, -2.6, 2.3), clamp(y, 0.1 - W, W - 0.1), FLOOR], [0, 0, -1]);
  if (box === 'hull') {
    if (face === 'front') {
      const py = clamp(y, 0.1 - W, W - 0.1);
      if (z >= 0.76) return nose(py, z);
      const h = clamp(z, 0.42, 0.66);          // the plate under the nose
      return on([2.44 + (h + 0.0815 - 0.46) * 1.414 + 0.058, py, h], [0.58, 0, -0.815]);
    }
    if (face === 'rear') {
      const h = clamp(z, 0.48, 1.18);
      let py = clamp(y, -1.1, 1.1);
      if (h > 0.76 && Math.abs(Math.abs(py) - 0.72) < 0.24) py = s * 0.42;          // beside the pipes
      if (Math.abs(py) < 0.14 && h < 0.9) py = s * 0.26;                             // and the hook
      if (h <= 0.78) return on([-2.7 - (h - 0.45) * (0.2 / 0.33), py, h], [-0.855, 0, -0.52]);
      return h <= 0.92 ? on([-2.9 + (h - 0.78) * (0.06 / 0.14), py, h], [-0.92, 0, 0.39]) : on([-2.82 + (h - 0.9) * 0.3, py, h], [-0.96, 0, 0.29]);
    }
    if (side) {
      const h = clamp(z, 0.52, 0.84);
      if (Math.abs(x) > 2.16) return on([clamp(x, 0.25 - L, 2.45), side * W, h], [0, side, 0]);
      const plate = (clamp(Math.floor(x / 1.09 + 2), 0, 3) - 1.5) * 1.09;          // on a skirt, which hangs outside the track
      return on([clamp(x, plate - 0.44, plate + 0.44), side * 1.83, h], [0, side, 0]);
    }
    if (x > 0.5) return nose(clamp(y, 0.1 - W, W - 0.1), 0.91 + (2.86 - clamp(x, 2.25, 2.75)) * 0.314);
    const px = clamp(x, -2.55, -1.36), py = clamp(y, -1.08, 1.08);
    return on([px, py, Math.abs(px + 1.92) < 0.66 && Math.abs(Math.abs(py) - 0.55) < 0.47 ? 1.366 : 1.3], [0, 0, 1]);
  }
  if (face === 'top') {
    let px = clamp(x, R(ROOF) + 0.12, X(ROOF) - 0.3), py = clamp(y, 0.12 - S(ROOF), S(ROOF) - 0.12);
    for (const [cx, cy, r] of [[-0.1, 0.62, 0.43], [-0.7, 0.62, 0.31], [0.05, -0.55, 0.5], [1.12, 0.92, 0.3], [1.02, 0.36, 0.2], [0.86, -0.5, 0.23]]) {
      const far = Math.hypot(px - cx, py - cy);          // not on the hatches and what else stands there
      if (far < r) { const k = (r + 0.03) / (far || 1); px = cx + (far ? (px - cx) * k : -r); py = cy + (py - cy) * k; }
    }
    return on([px, py, ROOF], [0, 0, 1]);
  }
  const h = clamp(z, 1.24, 2.02), wing = tf * 0.414, off = tf * Math.SQRT2 - 0.05, inner = S(h) - CUT + wing;
  // The front corners: a plate from the front's edge back to the side.
  const corner = (k, t) => on([X(h) + tf + k * (off - CUT - tf), t * (inner + k * (S(h) + 0.05 - inner)), h], [CUT + 0.05 - wing, t * (CUT + tf - off), 0.1]);
  if (face === 'front') {
    const a = Math.abs(y);
    if (a > inner - 0.03) return corner(clamp((a - inner) / (S(h) + 0.05 - inner), 0.12, 0.85), s);
    let py = y, pz = Math.min(h, 1.98);
    if (Math.abs(py - gy) < 0.6) py = py > gy ? gy + 0.6 : gy - 0.6;          // beside the gun's shield
    if (Math.abs(py - 0.84) < 0.27 && pz > 1.5 && pz < 1.86) pz = 1.47;      // and under the driver's slot
    const thicker = pz >= 1.27 && pz <= 1.95 && ((py > gy + 0.63 && py < S(2.1) - CUT - 0.06) || (py < gy - 0.63 && py > 0.06 - S(2.1) + CUT));
    return on([X(pz) + tf + (thicker ? 0.093 : 0), py, pz], [1, 0, TAN]);
  }
  if (face === 'rear') {
    let pz = clamp(z, 1.4, 2.0);
    const py = clamp(y, 0.12 - S(pz), S(pz) - 0.12);
    if (Math.abs(py) < 0.9 && pz > 1.5 && pz < 1.92) pz = 1.46;          // under the rolled sheet
    return on([R(pz), py, pz], [-1, 0, 0.1]);
  }
  if (x > X(h) - CUT) return corner(clamp((X(h) + tf - x) / (CUT + tf - off), 0.12, 0.85), side);
  const px = Math.max(x, R(h) + 0.14), plated = px > -0.86 && px < (h > 1.9 ? 1.28 : 1.36);
  return on([px, side * (S(h) + (plated ? ts : 0)), h], [0, side, 0.13]);
}
