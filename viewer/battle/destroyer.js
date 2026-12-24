// The body of the light tank destroyer (vehicles.js): the light hull's running
// gear under a lower hull, the engine and the driver in front, and behind them a
// long gun in a fixed, open superstructure of thin sloped plate.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { round } from './crew.js';
import { cradle, gunBarrel } from './guns.js';
import { DARK, PLATE, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

const DECK = 1.05, FLOOR = 0.5, GUARD = 0.87, WALL = 0.2, REAR = -2.12;
const thick = (mm) => Math.max(0.02, mm * PLATE);

/** The hull: tub, nose, guards, lamps, hooks, the engine's cover and the exhaust. Parts have the names wrecks.js knows. */
function under(m, kit, c) {
  const { size } = m, W = size.tracks.gauge / 2, w = size.tracks.width, y = W + w / 2, tf = thick(size.armour.front);
  m.spec = { gun: size.gun, turret: { open: true }, hull: { fixed: false } };
  tracksUnder(m);
  kit.part('body').add(prism([[-2.12, 0.4], [2.0, 0.4], [2.25, FLOOR], [-2.25, FLOOR]], -W, W), c(0.85)).add(prism([[WALL, FLOOR], [2.25, FLOOR], [2.33, 0.66], [1.42, DECK], [WALL, DECK]], -W, W), m.paint).part();
  slab(kit, [[2.31, 0.03 - W, 0.68], [2.31, W - 0.03, 0.68], [1.44, W - 0.03, DECK - 0.01], [1.44, 0.03 - W, DECK - 0.01]], tf, c(1.12), [0.4, 0, 0.9]);
  kit.box(0.07, 2 * W, 0.07, c(0.78), at(2.31, 0, 0.65));
  for (const s of [1, -1]) {
    slab(kit, [[-2.25, s * W, FLOOR], [WALL, s * W, FLOOR], [WALL, s * W, GUARD], [-2.25, s * W, GUARD]], 0.02, c(0.9), [0, -s, 0]);
    for (const e of [1, 0, -1]) {
      kit.part('guard', { x: e * 1.6, y: s * W, z: GUARD, half: 0.62, side: s, end: e });
      kit.handled(() => kit.box(e ? 1.3 : 1.94, w + 0.05, 0.03, c(0.86), at(e * 1.6 - 0.02, s * y, GUARD)));
      if (e) kit.box(0.22, w + 0.05, 0.028, c(0.8), at(e * 2.27 - 0.02, s * y, GUARD - 0.06, 0, e * 0.6));
    }
    kit.part(); hook(kit, 2.24, s * 0.6, 0.52, 1, c(0.85)); hook(kit, -2.25, s * 0.6, 0.55, -1, c(0.85));
    kit.part('lamp'); lamp(kit, 2.02, s * 1.2, 1.06, c(0.84), 0.085, 0.16); kit.part();
  }
  kit.add(prism([[-2.27, FLOOR], [-2.21, FLOOR], [-2.21, GUARD + 0.02], [-2.27, GUARD + 0.02]], -W, W), c(0.95)); hook(kit, -2.27, 0, size.hook[1], -1, c(0.7));
  kit.box(0.2, 2 * W, 0.03, c(0.95), at(-2.17, 0, GUARD + 0.015));          // the ledge between the tail and the pen
  // The engine beside the driver breathes through slats; its exhaust lies on the guard.
  kit.part('gear').box(0.56, 0.6, 0.045, c(0.95), at(1.14, -0.62, DECK + 0.015)).box(0.46, 0.5, 0.01, SOOTY, at(1.14, -0.62, DECK + 0.04));
  for (let i = 0; i < 5; i++) kit.box(0.05, 0.52, 0.022, c(1.14), at(0.94 + i * 0.1, -0.62, DECK + 0.05));
  kit.part();
  kit.rod(0.1, 0.1, 0.8, RUST, at(1.3, -1.2, 1.0), 10).rod(0.045, 0.045, 0.24, RUST, at(1.8, -1.2, 1.0), 8); for (const x of [1.0, 1.58]) kit.rod(0.112, 0.112, 0.045, DARK, at(x, -1.2, 1.0), 10).box(0.045, 0.1, 0.1, DARK, at(x, -1.2, 0.91));
  kit.part('cloth').rod(0.022, 0.022, 0.9, WOOD, at(1.3, 1.12, GUARD + 0.045), 6).box(0.2, 0.14, 0.03, STEEL, at(1.78, 1.12, GUARD + 0.03)).rod(0.02, 0.02, 0.8, STEEL, at(1.3, 1.26, GUARD + 0.035), 6).part();
}

/** What the crew stands among: floor, wall to the engine, the gun's pedestal, ledges over the tracks with ready rounds on the right and the radio on the left. */
function inside(m, kit, c) {
  const { gun } = m.size, W = m.size.tracks.gauge / 2, [gx, , gz] = gun.at;
  kit.box(2.36, 2 * W - 0.04, 0.02, '#3f4039', at(-1.02, 0, FLOOR + 0.01)).box(0.03, 2 * W, DECK - FLOOR, c(0.78), at(WALL - 0.012, 0, (DECK + FLOOR) / 2));
  kit.post(0.24, 0.17, gz - 0.27 - FLOOR, c(0.85), at(gx - 0.42, 0, (gz - 0.27 + FLOOR) / 2), 12);
  for (const s of [1, -1]) kit.box(2.2, 0.3, 0.03, c(0.75), at(-1.0, s * (W + 0.14), GUARD + 0.025));
  const one = new Kit(), long = round(one, gun.calibre, at()), shell = one.geometry(), low = GUARD + 0.095;
  for (const x of [-0.62, -1.2, -1.75]) {
    for (let i = 0; i < 4; i++) kit.merge(shell, at(x, -1.065 - (i % 2) * 0.115 + (i > 1 ? 0.03 : 0), low + (i > 1 ? 0.105 : 0)));
    kit.box(0.03, 0.27, 0.16, DARK, at(x - long / 2 - 0.02, -1.13, GUARD + 0.11));
  }
  kit.box(2.0, 0.02, 0.07, DARK, at(-1.1, -1.0, GUARD + 0.07));          // the ledge's lip
  kit.box(0.42, 0.2, 0.26, c(0.55), at(-1.08, 1.13, GUARD + 0.16)).box(0.36, 0.012, 0.2, DARK, at(-1.08, 1.025, GUARD + 0.16));
  for (const x of [-1.2, -1.08, -0.96]) kit.add(new THREE.CylinderGeometry(0.025, 0.025, 0.02, 8), '#c9c2a0', at(x, 1.015, GUARD + 0.19));
}

/** The gun's saddle with the wheels and the sight that the gunner works, and the gun in its cradle. */
function saddle(m, c) {
  const top = new Kit();
  top.box(0.72, 0.44, 0.1, c(0.9), at(-0.3, 0, -0.28));
  for (const s of [1, -1]) top.box(0.34, 0.045, 0.36, c(1.0), at(-0.08, s * 0.2, -0.11)).add(new THREE.CylinderGeometry(0.075, 0.075, 0.06, 10), DARK, at(0, s * 0.23, 0));
  for (const [y, r] of [[0.34, 0.12], [0.52, 0.09]]) {
    top.add(new THREE.TorusGeometry(r, 0.017, 5, 14).rotateY(Math.PI / 2), DARK, at(-0.24, y, -0.14)).rod(0.018, 0.018, 0.2, STEEL, at(-0.15, y, -0.14), 6);
    for (const a of [0, Math.PI / 3, -Math.PI / 3]) top.box(0.014, 0.02, r * 1.9, STEEL, at(-0.24, y, -0.14, a));
  }
  top.box(0.06, 0.34, 0.06, c(0.85), at(-0.06, 0.38, -0.14)).box(0.05, 0.05, 0.26, c(0.8), at(-0.12, 0.34, 0.0));
  top.rod(0.032, 0.032, 0.32, STEEL, at(-0.21, 0.34, 0.12), 8).rod(0.048, 0.048, 0.08, DARK, at(-0.28, 0.34, 0.12), 8);
  m._mesh(top, m.turret, TURRET);
  cradle(m, false); gunBarrel(m);
}
/** A solid ahead of the gun from eight-sided outlines [x, half width, bottom, top, corner, lean]. */
function snout(kit, rings, color) {
  kit.add(loft(rings.map(([x, y, lo, hi, k, lean = 0]) => [[lo, -y + k], [lo, y - k], [lo + k, y], [hi - k, y], [hi, y - k], [hi, k - y], [hi - k, -y], [lo + k, -y]].map(([z, h]) => [-z, h, x - z * lean]))).rotateY(Math.PI / 2), color);
}
const aerial = (kit, x, y, z) => kit.part('aerial').post(0.035, 0.035, 0.1, DARK, at(x, y, z), 6).post(0.012, 0.007, 2.0, DARK, at(x, y, z + 1.0), 4).part();
function rolled(kit, x, z, long) {
  kit.part('cloth').cloth(() => kit.rod(0.11, 0.11, long, CANVAS, at(x, 0, z, 0, 0, Math.PI / 2), 9)); for (const y of [-0.32, 0.32]) kit.box(0.24, 0.04, 0.24, LEATHER, at(x, y * long, z)); kit.part();
}

/** The tank destroyer, an arrowhead: broad cheeks swept back from a narrow front, sides that fall in one line to the tail, the driver shut in, a wedge round the gun. */
export function destroyer(m, kit) {
  const { armour } = m.size, c = (k) => m._shade(k), tf = thick(armour.front), ts = thick(armour.side), tr = thick(armour.rear);
  under(m, kit, c); inside(m, kit, c); saddle(m, c);
  const foot = 0.88, top = 1.74, low = 1.34, lean = 0.3, S = (z) => 1.34 - (z - foot) * lean, t = (z) => (z - foot) / (top - foot), mix = (a, b, z) => a + (b - a) * t(z);
  const front = (z) => [mix(0.9, 0.5, z), mix(0.64, 0.6, z)], back = (z) => [mix(0.08, -0.14, z), S(z)], gap = 0.31, B = (z) => REAR + (z - foot) * 0.2;
  for (const s of [1, -1]) {
    const f = (z) => { const [x, y] = front(z); return [x, s * y, z]; }, b = (z) => { const [x, y] = back(z); return [x, s * y, z]; }, g = (z) => [front(z)[0], s * gap, z];
    slab(kit, [g(1.03), f(1.03), f(top), g(top)], tf, c(1.12), [1, 0, 0.4]);
    slab(kit, [f(foot), b(foot), b(top), f(top)], tf, c(1.04), [0.7, s, 0.3]);
    slab(kit, [b(foot), [B(foot), s * S(foot), foot], [B(low), s * S(low), low], b(top)], ts, c(1.06), [0, s, 0.3]);
    pipe(kit, [g(top), f(top), b(top), [B(low), s * S(low), low]], 0.026, c(1.16));
    chest(kit, -1.62, s * (S(1.0) + 0.045), GUARD + 0.02, [0.62, 0.1, 0.24], c(0.86), c(1.08));
  }
  slab(kit, [[0.84, -gap, 1.03], [0.84, gap, 1.03], [0.8, gap, 1.1], [0.8, -gap, 1.1]], tf, c(1.0), [1, 0, 0.3]);
  slab(kit, [[B(foot), -S(foot), foot], [B(foot), S(foot), foot], [B(low), S(low), low], [B(low), -S(low), low]], tr, c(0.98), [-1, 0, 0.2]); pipe(kit, [[B(low), -S(low), low], [B(low), S(low), low]], 0.026, c(1.16));
  kit.box(0.025, 0.66, 0.34, c(1.12), at(-2.1, 0, 1.06, 0, 0.2)).box(0.05, 0.12, 0.04, DARK, at(-2.115, 0.2, 1.1)); rolled(kit, -2.18, low - 0.02, 2.0);
  // Spare links across the nose.
  kit.part('stow', { side: 1 }); for (let i = 0; i < 7; i++) kit.box(0.17, 0.2, 0.05, '#34342f', at(2.08, -0.63 + i * 0.21, 0.83, 0, 0.4)).box(0.17, 0.035, 0.03, DARK, at(2.09, -0.63 + i * 0.21, 0.86, 0, 0.4)); kit.part();
  // The driver is shut in: a lid that turns, two blocks of glass before it.
  kit.part('lid', { hinge: [1.02, 0.56, DECK + 0.03], hole: [1.24, 0.56, DECK + 0.01, 0.22] }).post(0.27, 0.25, 0.06, c(1.12), at(1.24, 0.56, DECK + 0.02), 14).box(0.09, 0.22, 0.05, c(0.75), at(1.0, 0.56, DECK + 0.03)).part();
  for (const y of [0.42, 0.7]) kit.box(0.11, 0.15, 0.1, c(0.95), at(1.52, y, DECK + 0.03)).box(0.014, 0.11, 0.04, GLASS, at(1.58, y, DECK + 0.045));
  aerial(kit, -1.85, 1.22, 1.42);

  const g = new Kit(); snout(g, [[0.34, 0.42, -0.31, 0.27, 0.1, 0.42], [0.46, 0.42, -0.31, 0.27, 0.1, 0.42], [1.02, 0.16, -0.14, 0.15, 0.05]], c(1.06)); m._mesh(g, m.gun, GUN);
  const nz = 1.2, turn = Math.atan(lean); m._number(m.frame, 0.58, at(-0.8, S(nz) + ts + 0.015, nz, turn), at(-0.8, -S(nz) - ts - 0.015, nz, -turn));
}
