// The bodies of the two tankettes (vehicles.js), each for two men: a low open one with its
// engine in front under a long hood, the men in a pen behind an upright shield with the
// machine gun in it; and an upright square one, its one-man turret on the right, its engine
// under a low flat deck behind. Their running gear is a tank's, made smaller.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { gunBarrel } from './guns.js';
import { DARK, PLATE, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

// Running gear, as in tanks.js; in metres before it is made smaller.
const LOW = { wheels: 2, road: 0.21, face: 'dish', ends: 1.2, bogie: 0.26, rollers: 2, sprocket: 0.25, idler: 0.2, drive: 'front', top: 0.4 };
const TALL = { wheels: 2, road: 0.23, face: 'dish', ends: 1.2, bogie: 0.28, rollers: 2, sprocket: 0.25, idler: 0.22, drive: 'rear', top: 0.38 };
const thick = (mm) => Math.max(0.018, mm * PLATE);

/** A machine gun fed by a belt: its jacket ahead of the origin, the receiver and two grips behind it. */
export function machineGun(kit, long, color) {
  kit.rod(0.034, 0.034, long * 0.72, color, at(long * 0.42), 10).rod(0.014, 0.014, long * 0.24, DARK, at(long * 0.88), 7).rod(0.016, 0.028, 0.06, DARK, at(long - 0.03), 8);
  for (let i = 0; i < 5; i++) kit.rod(0.037, 0.037, 0.012, DARK, at(long * (0.16 + i * 0.13)), 10);
  kit.box(0.34, 0.066, 0.11, color, at(-0.16)).box(0.16, 0.074, 0.022, DARK, at(-0.12, 0, 0.062)).box(0.03, 0.08, 0.13, DARK, at(-0.335));
  for (const s of [1, -1]) kit.box(0.09, 0.02, 0.018, DARK, at(-0.37, s * 0.04, 0.04)).post(0.014, 0.014, 0.11, WOOD, at(-0.41, s * 0.04), 7);
  kit.rod(0.009, 0.009, 0.06, DARK, at(-0.1, -0.055, 0.02, 0, 0, Math.PI / 2), 6).box(0.012, 0.012, 0.05, DARK, at(-0.22, 0, 0.09)).box(0.01, 0.008, 0.03, DARK, at(long * 0.75, 0, 0.045));
}

/** A ring for `loft`: half an outline, [x, y] or [x, y, z] from the rear to the front, and its mirror. */
const plan = (half, z) => [...half.map(([x, y, h = z]) => [x, -y, h]), ...half.slice().reverse().map(([x, y, h = z]) => [x, y, h])];
/** An eight-sided solid along the gun, through outlines [x, half width, bottom, top, corner, lean]. */
function snout(kit, rings, color) {
  kit.add(loft(rings.map(([x, y, lo, hi, k, lean = 0]) => [[lo, -y + k], [lo, y - k], [lo + k, y], [hi - k, y], [hi, y - k], [hi, k - y], [hi - k, -y], [lo + k, -y]].map(([z, h]) => [-z, h, x - z * lean]))).rotateY(Math.PI / 2), color);
}
/** Guards over the tracks in three lengths, with hooks and lamps; parts have the names wrecks.js knows. */
function guards(m, kit, c, z, nose, [lx, ly, lz]) {
  const { gauge, width, length } = m.size.tracks, W = gauge / 2, L = length / 2, y = W + width / 2;
  for (const s of [1, -1]) {
    for (const e of [1, 0, -1]) {
      kit.part('guard', { x: e * L * 0.7, y: s * W, z, half: L * 0.27, side: s, end: e });
      kit.handled(() => kit.box(e ? L * 0.56 : L * 0.86, width + 0.04, 0.024, c(0.84), at(e * L * 0.7, s * y, z)));
      if (e) kit.box(0.17, width + 0.04, 0.022, c(0.78), at(e * (L + 0.035), s * y, z - 0.05, 0, e * 0.6));
    }
    kit.part(); hook(kit, nose[0], s * W * 0.62, nose[1], 1, c(0.8));
    kit.part('lamp'); lamp(kit, lx, s * ly, lz, c(0.84), 0.07, lz - z - 0.03); kit.part();
  }
  hook(kit, m.size.hook[0] + 0.06, 0, m.size.hook[1], -1, c(0.75));
}
/** What two men sit on and among: floor, seats and levers; `back` is the wall behind them, `fore` where the floor ends. */
function pen(m, kit, c, floor, fore, back, high) {
  const W = m.size.tracks.gauge / 2, [d, g] = m.size.seats;
  kit.box(fore - back, 2 * W, 0.04, c(0.8), at((fore + back) / 2, 0, floor - 0.02)).box(fore - back, 2 * W - 0.02, 0.02, '#3f4039', at((fore + back) / 2, 0, floor + 0.01));
  for (const { x, y } of [d, g]) {
    kit.cloth(() => kit.box(0.36, 0.4, 0.09, LEATHER, at(x - 0.02, y, floor + 0.05)).box(0.07, 0.4, 0.3, LEATHER, at(x - 0.27, y, floor + 0.4)));
    kit.box(0.04, 0.05, 0.5, c(0.7), at(x - 0.31, y, floor + 0.25));
  }
  for (const [y, foot] of [[d.y - 0.11, 0.03], [d.y + 0.11, W - 0.02]]) pipe(kit, [[d.x + 0.64, foot, floor], [d.x + 0.58, foot, 0.66], [d.x + 0.48, y, 0.84]], 0.012, STEEL);
}
/** The machine gun in a pointed housing. */
function bowGun(m, c, lean) {
  const mg = new Kit(), g = new Kit(), { gun } = m.size;
  machineGun(mg, gun.length, STEEL); mg.box(0.1, 0.12, 0.13, '#4d5338', at(-0.16, -0.1, -0.04));
  snout(g, [[0, 0.17, -0.13, 0.13, 0.05, lean], [0.1, 0.17, -0.13, 0.13, 0.05, lean], [0.33, 0.065, -0.055, 0.06, 0.025]], c(1.0));
  m._mesh(mg, m.gun, GUN); m._mesh(g, m.gun, GUN);
}
function rolled(kit, x, z, long, r = 0.075) {
  kit.part('cloth').cloth(() => kit.rod(r, r, long, CANVAS, at(x, 0, z, 0, 0, Math.PI / 2), 9));
  for (const y of [-0.32, 0.32]) kit.box(r * 2.2, 0.03, r * 2.2, LEATHER, at(x, y * long, z));
  kit.part();
}
/** Slats over a dark hole on a deck that falls `fall` to the rear for each metre. */
export function grille(kit, c, x, y, z, long, wide, n, fall = 0) {
  const a = -Math.atan(fall), on = (dx, dz) => at(x, y, z, 0, a).multiply(at(dx, 0, dz));
  kit.part('gear').box(long, wide, 0.03, c(0.95), on(0, 0.005)).box(long - 0.08, wide - 0.08, 0.008, SOOTY, on(0, 0.022));
  for (let i = 0; i < n; i++) kit.box((long - 0.08) / n * 0.55, wide - 0.07, 0.018, c(1.12), on((i + 0.5) * (long - 0.08) / n - (long - 0.08) / 2, 0.03));
  kit.part();
}
/** A silencer along x with its two bands and its pipe to the rear. */
function silencer(kit, x, y, z, long, r) {
  kit.rod(r, r, long, RUST, at(x, y, z), 10).rod(r * 0.42, r * 0.42, 0.22, RUST, at(x - long / 2 - 0.1, y, z), 7);
  for (const e of [-0.34, 0.34]) kit.rod(r * 1.13, r * 1.13, 0.035, DARK, at(x + e * long, y, z), 10).box(0.035, 0.05, r * 1.4, DARK, at(x + e * long, y, z - r * 0.8));
}

export function openTankette(m, kit) {
  const { size } = m, { armour } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, L = size.tracks.length / 2, tf = thick(armour.front), ts = thick(armour.side);
  tracksUnder(m, LOW);
  const floor = 0.24, F = 0.57, T = 1.04, Y = 0.9, rake = 0.3, X = (z) => 0.2 - (z - F) * rake, back = -1.3, rim = 0.86, a = Math.atan(rake);
  pen(m, kit, c, floor, 0.2, back, 0.86);
  // The engine is in front, under a long low hood between the guards.
  kit.part('body').add(prism([[0.18, floor], [L - 0.3, floor], [L - 0.04, 0.42], [L - 0.12, 0.6], [0.18, 0.7]], -W, W), m.paint).part();
  slab(kit, [[L - 0.3, 0.03 - W, floor + 0.01], [L - 0.3, W - 0.03, floor + 0.01], [L - 0.04, W - 0.03, 0.41], [L - 0.04, 0.03 - W, 0.41]], tf, c(1.0), [1, 0, -1]);
  slab(kit, [[L - 0.04, 0.03 - W, 0.43], [L - 0.04, W - 0.03, 0.43], [L - 0.12, W - 0.03, 0.59], [L - 0.12, 0.03 - W, 0.59]], tf, c(1.12), [1, 0, 0.4]);
  grille(kit, c, 0.74, 0, 0.646, 0.6, 0.86, 6, -0.087);
  // The shield, upright and as wide as the tracks, and the low pen behind it.
  slab(kit, [[X(F), -Y, F], [X(F), Y, F], [X(rim), Y, rim], [X(T), Y - 0.24, T], [X(T), 0.24 - Y, T], [X(rim), -Y, rim]], tf, c(1.12), [1, 0, 0.3]);
  for (const s of [1, -1]) {
    slab(kit, [[back, s * W, floor], [0.2, s * W, floor], [0.2, s * W, F], [back, s * W, F]], 0.018, c(0.72), [0, -s, 0]);
    slab(kit, [[X(F), s * Y, F], [back, s * Y, F], [back, s * Y, 0.76], [-0.42, s * Y, rim], [X(rim), s * Y, rim]], ts, c(1.05), [0, s, 0]);
    pipe(kit, [[X(rim), s * Y, rim], [-0.42, s * Y, rim], [back, s * Y, 0.76]], 0.017, c(1.16));
    kit.box(1.44, Y - W, 0.02, c(0.74), at(-0.56, s * (Y + W) / 2, F + 0.01)).box(0.5, 0.18, 0.15, '#4d5338', at(-0.95, s * 0.78, F + 0.095));
    slab(kit, [[back, s * W, F], [back, s * Y, F], [back, s * Y, 0.76], [back, s * W, 0.76]], 0.02, c(1.0), [-1, 0, 0]);
  }
  slab(kit, [[back, -W, floor], [back, W, floor], [back, W, 0.76], [back, -W, 0.76]], 0.02, c(1.0), [-1, 0, 0]);
  kit.box(0.03, 0.62, 0.36, c(1.12), at(back - 0.03, 0, 0.5)).box(0.05, 0.1, 0.03, DARK, at(back - 0.05, 0.2, 0.58)); for (const z of [0.4, 0.6]) kit.box(0.05, 0.08, 0.05, DARK, at(back - 0.04, -0.3, z));
  rolled(kit, back - 0.05, 0.8, 1.3);
  const fz = 0.86, on = (dx, dz) => at(X(fz), 0.31, fz, 0, -a).multiply(at(dx, 0, dz));
  kit.box(0.035, 0.36, 0.2, c(0.98), on(tf + 0.012, 0)).box(0.012, 0.26, 0.032, SOOTY, on(tf + 0.032, 0.02)).box(0.045, 0.3, 0.03, DARK, on(tf + 0.018, 0.105));
  silencer(kit, 0.75, -0.79, 0.665, 0.56, 0.065);
  kit.part('cloth').rod(0.015, 0.015, 0.6, WOOD, at(0.62, 0.8, 0.585), 6).box(0.16, 0.12, 0.022, STEEL, at(0.96, 0.8, 0.58)).part();
  guards(m, kit, c, 0.555, [L - 0.08, 0.5], [1.26, 0.79, 0.74]);
  bowGun(m, c, rake);
  m._number(m.frame, 0.34, at(-0.5, Y + ts - 0.014, 0.71), at(-0.5, 0.014 - Y - ts, 0.71));
}

function driverLid(kit, c, x, y, z) {
  kit.part('lid', { hinge: [x - 0.18, y, z + 0.03], hole: [x, y, z + 0.007, 0.18] }).post(0.21, 0.195, 0.045, c(1.12), at(x, y, z + 0.02), 14).box(0.09, 0.18, 0.04, DARK, at(x - 0.18, y, z + 0.03)).part();
}

export function turretTankette(m, kit) {
  const { size } = m, { gun, armour } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, L = size.tracks.length / 2, tf = thick(armour.front);
  m.spec = { gun, turret: { open: false }, hull: { fixed: false } };
  tracksUnder(m, TALL);
  const F = 0.64, R = 1.22, rake = 0.24, X = (z) => 0.98 - (z - F) * rake, S = (z) => 0.92 - (z - F) * 0.1, back = -0.42, cut = 0.2, D = 0.94, a = Math.atan(rake);
  kit.part('body').add(prism([[-L + 0.14, 0.28], [L - 0.34, 0.28], [L - 0.06, 0.48], [L - 0.14, F], [-L + 0.05, F], [-L + 0.03, 0.44]], -W, W), c(0.88));
  // An upright box as wide as the tracks, far forward, and behind it a low flat deck.
  const ring = (z) => plan([[back, S(z)], [X(z) - cut, S(z)], [X(z), S(z) - cut]], z);
  kit.add(loft([ring(F), ring(R)]), m.paint).add(prism([[-L + 0.06, F], [back, F], [back, D], [-L + 0.1, D]], -0.86, 0.86), c(0.98)).part();
  slab(kit, [[L - 0.13, 0.02 - W, F - 0.02], [L - 0.13, W - 0.02, F - 0.02], [0.95, W - 0.02, 0.74], [0.95, 0.02 - W, 0.74]], tf * 1.5, c(1.08), [0.3, 0, 1]);
  const p = (y, z) => [X(z), y, z], b = S(R) - cut, t1 = tf * 1.6;
  slab(kit, [p(-b, 0.68), p(b, 0.68), p(b, R + 0.02), p(-b, R + 0.02)], t1, c(1.12), [1, 0, 0.2]);
  for (const s of [1, -1]) slab(kit, [[X(F), s * (S(F) - cut), F], [X(F) - cut, s * S(F), F], [X(R) - cut, s * S(R), R], [X(R), s * (S(R) - cut), R]], tf, c(1.0), [1, s, 0.2]);
  const on = (dx, y, z) => at(X(z), y, z, 0, -a).multiply(at(dx));
  kit.box(0.06, 0.4, 0.2, c(1.0), on(t1 + 0.02, 0.36, 1.0)).box(0.012, 0.28, 0.035, SOOTY, on(t1 + 0.052, 0.36, 1.0)).box(0.1, 0.4, 0.03, c(0.85), on(t1 + 0.04, 0.36, 1.11));
  driverLid(kit, c, 0.55, 0.55, R);
  grille(kit, c, -0.92, 0, D, 0.68, 1.16, 7);
  for (const s of [1, -1]) kit.box(0.03, 0.5, 0.24, c(1.1), at(-L + 0.07, s * 0.29, 0.79)).box(0.05, 0.04, 0.1, DARK, at(-L + 0.05, s * 0.08, 0.79));
  silencer(kit, -0.92, -0.9, 0.725, 0.66, 0.07);
  chest(kit, -0.86, 0.9, 0.64, [0.66, 0.1, 0.22], c(0.86), c(1.08));
  guards(m, kit, c, 0.625, [L - 0.1, 0.46], [1.36, 0.8, 0.82]);

  // The turret: a square box with a thick face, on the right.
  const [tx, ty, tz] = gun.at, low = R + 0.04 - tz, high = 1.7 - tz, mid = (low + high) / 2, t = new Kit(), box = (k, z) => plan([[-0.48 * k, 0.3 * k], [-0.36 * k, 0.45 * k], [0.36 * k, 0.45 * k], [0.46 * k, 0.33 * k]], z);
  kit.post(0.47, 0.46, 0.05, c(0.8), at(tx, ty, R + 0.017), 20);
  t.add(loft([box(1, low), box(0.93, high)]), m.paint).box(0.07, 0.64, high - low - 0.02, c(1.1), at(0.45, 0, mid, 0, -0.07));
  t.post(0.29, 0.27, 0.12, c(0.95), at(-0.1, 0, high + 0.05), 14).post(0.21, 0.21, 0.01, SOOTY, at(-0.1, 0, high + 0.112), 14);
  for (let i = 0; i < 5; i++) { const q = i * Math.PI * 2 / 5; t.box(0.04, 0.12, 0.05, GLASS, at(-0.1 + 0.275 * Math.cos(q), 0.275 * Math.sin(q), high + 0.055, 0, 0, q)); }
  t.box(0.035, 0.4, 0.38, c(1.14), at(-0.43, 0, high + 0.2, 0, -0.5)).box(0.06, 0.2, 0.05, DARK, at(-0.36, 0, high + 0.06));
  m._mesh(t, m.turret, TURRET);
  const g = new Kit();
  g.box(0.09, 0.56, 0.3, c(1.04), at(0.1)).box(0.16, 0.26, 0.22, c(0.95), at(0.19)).rod(0.024, 0.024, 0.2, DARK, at(0.2, -0.2, 0.02), 7).box(0.012, 0.06, 0.035, GLASS, at(0.15, 0.2, 0.05));
  m._mesh(g, m.gun, GUN); gunBarrel(m);
  m._number(m.turret, 0.32, at(-0.06, 0.42, mid, 0.07), at(-0.06, -0.42, mid, -0.07));
}
