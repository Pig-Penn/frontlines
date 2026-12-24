// The body of the light tank destroyer (vehicles.js): the light hull's running
// gear under a lower hull, the engine and the driver in front, and behind them a
// long gun in a fixed, open superstructure of thin sloped plate.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { round } from './crew.js';
import { beam, cradle, gunBarrel } from './guns.js';
import { DARK, PLATE, RUBBER, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

const DECK = 1.05, FLOOR = 0.5, GUARD = 0.87, WALL = 0.2, REAR = -2.12;
const thick = (mm) => Math.max(0.02, mm * PLATE);

/** The hull under both trials: tub, nose, guards, lamps, hooks, the engine's cover and the exhaust. Parts have the names wrecks.js knows. */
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

/** Trial A, an arrowhead: broad cheeks swept back from a narrow front, sides that fall in one line to the tail, the driver shut in, a wedge round the gun. */
function arrow(m, kit) {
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

/** Trial B, a hood: a high square front with a roof over the breech, behind it a low open pen; the driver's head is out. */
function hood(m, kit) {
  const { armour, seats } = m.size, c = (k) => m._shade(k), tf = thick(armour.front), ts = thick(armour.side), tr = thick(armour.rear);
  under(m, kit, c); inside(m, kit, c); saddle(m, c);
  const foot = 0.88, top = 1.92, low = 1.46, lean = 0.13, S = (z) => 1.285 - (z - foot) * lean, X = (z) => 0.86 - (z - foot) * 0.2, gap = 0.27, cut = 0.24, back = 0.04, step = -0.62;
  for (const s of [1, -1]) {
    const f = (y, z) => [X(z), s * y, z], q = (x, z) => [x, s * S(z), z];
    slab(kit, [f(gap, foot + 0.16), f(S(foot + 0.16) - cut, foot + 0.16), f(S(top) - cut, top), f(gap, top)], tf, c(1.1), [1, 0, 0.2]);
    slab(kit, [f(S(foot) - cut, foot), q(X(foot) - cut, foot), q(X(top) - cut, top), f(S(top) - cut, top)], tf, c(1.0), [1, s, 0.2]);
    slab(kit, [q(step, foot), q(X(foot) - cut, foot), q(X(top) - cut, top), q(back, top), q(step, low)], ts, c(1.08), [0, s, 0.1]);
    slab(kit, [q(REAR, foot), q(step - 0.02, foot), q(step - 0.02, low), q(REAR + 0.08, low)], ts, c(1.02), [0, s, 0.1]);
    pipe(kit, [q(back, top), q(step, low), q(REAR + 0.08, low)], 0.026, c(1.16));
    kit.box(0.05, 0.03, low - foot - 0.06, c(0.84), at(step, s * (S(1.17) + ts + 0.005), 1.17, s * Math.atan(lean)));
  }
  // The roof, with a hatch over the sight, and the lintel over the gun.
  kit.add(loft([top, top + 0.03].map((z) => [[back, -S(top), z], [X(top) - cut, -S(top), z], [X(top), cut - S(top), z], [X(top), S(top) - cut, z], [X(top) - cut, S(top), z], [back, S(top), z]])), c(1.02));
  slab(kit, [[X(1.82), -gap, 1.82], [X(1.82), gap, 1.82], [X(top), gap, top], [X(top), -gap, top]], tf, c(1.1), [1, 0, 0.2]); slab(kit, [[X(1.04), -gap, 1.04], [X(1.04), gap, 1.04], [X(1.1), gap, 1.1], [X(1.1), -gap, 1.1]], tf, c(1.0), [1, 0, 0.2]);
  kit.part('lid', { hinge: [0.1, 0.52, top + 0.04], hole: [0.28, 0.52, top + 0.035, 0.16, 0.15] }).box(0.36, 0.34, 0.035, c(1.14), at(0.28, 0.52, top + 0.04)).box(0.05, 0.24, 0.04, DARK, at(0.1, 0.52, top + 0.045)).part();
  // Behind: the tailboard, a long bin on it and the sheet.
  slab(kit, [[REAR, -S(foot), foot], [REAR, S(foot), foot], [REAR + 0.08, S(low), low], [REAR + 0.08, -S(low), low]], tr, c(0.98), [-1, 0, 0.1]); pipe(kit, [[REAR + 0.08, -S(low), low], [REAR + 0.08, S(low), low]], 0.026, c(1.16));
  kit.part('stow', { side: 1 }).box(0.26, 1.7, 0.3, c(0.88), at(-2.25, 0, 1.06)).box(0.29, 1.74, 0.035, c(1.1), at(-2.25, 0, 1.22)); for (const y of [-0.5, 0.5]) kit.box(0.02, 0.07, 0.12, DARK, at(-2.39, y, 1.17)); kit.part(); rolled(kit, -2.2, 1.35, 1.7);
  // A spare road wheel on the left, two cans in a rack on the right.
  const wy = S(1.16) + ts; kit.part('stow', { side: 1 }).add(new THREE.CylinderGeometry(0.27, 0.27, 0.12, 18), RUBBER, at(-1.72, wy + 0.06, 1.17, 0.13)).add(new THREE.CylinderGeometry(0.21, 0.21, 0.13, 18), c(1.0), at(-1.72, wy + 0.062, 1.17, 0.13)).add(new THREE.CylinderGeometry(0.06, 0.06, 0.16, 8), DARK, at(-1.72, wy + 0.065, 1.17, 0.13)).part();
  kit.part('stow', { side: -1 }); for (const x of [-1.6, -1.9]) kit.box(0.26, 0.11, 0.36, c(x < -1.7 ? 0.72 : 0.84), at(x, -wy - 0.055, 1.08)).box(0.1, 0.05, 0.04, DARK, at(x, -wy - 0.055, 1.27)); kit.box(0.62, 0.02, 0.05, DARK, at(-1.75, -wy - 0.115, 1.08)); kit.part();
  // The driver's collar and his lid, thrown outwards, clear of the gun.
  const [driver] = seats, hx = driver.x + 0.02, hy = driver.y;
  kit.post(0.3, 0.28, 0.17, c(1.0), at(hx, hy, DECK - 0.03), 14).post(0.245, 0.245, 0.012, SOOTY, at(hx, hy, DECK + 0.056), 14).box(0.44, 0.045, 0.34, c(1.1), at(hx, hy + 0.37, DECK + 0.17, -0.35)).box(0.3, 0.09, 0.05, DARK, at(hx, hy + 0.29, DECK + 0.02));
  aerial(kit, 0.16, -0.95, top + 0.05);

  const g = new Kit(); snout(g, [[0.46, 0.36, -0.32, 0.33, 0.02, 0.22], [0.56, 0.36, -0.32, 0.33, 0.02, 0.22], [0.62, 0.3, -0.26, 0.3, 0.02, 0.22]], c(1.06)); g.rod(0.17, 0.14, 0.26, c(0.95), at(0.68), 14); m._mesh(g, m.gun, GUN);
  const nz = 1.42; m._number(m.frame, 0.62, at(0.02, S(nz) + ts + 0.015, nz, Math.atan(lean)), at(0.02, -S(nz) - ts - 0.015, nz, -Math.atan(lean)));
}

export function destroyer(m, kit) {
  if (m.version !== 'standard') return { a: arrow, b: hood }[m.version](m, kit);
  const { gun, armour, seats } = m.size, c = (k) => m._shade(k), W = m.size.tracks.gauge / 2, out = W + m.size.tracks.width;
  m.spec = { gun, turret: { open: true }, hull: { fixed: false } };
  tracksUnder(m);
  // The hull: a low tub, and in front the block under the long sloping plate, where the driver and the engine are.
  const deck = 1.05, floor = 0.5, fender = 0.87, wall = 0.2;
  kit.add(prism([[-2.12, 0.4], [2.0, 0.4], [2.25, floor], [-2.25, floor]], -W, W), c(0.85));
  kit.add(prism([[wall, floor], [2.25, floor], [2.33, 0.66], [1.42, deck], [wall, deck]], -W, W), m.paint);
  slab(kit, [[2.31, -W + 0.04, 0.68], [2.31, W - 0.04, 0.68], [1.44, W - 0.04, deck - 0.01], [1.44, -W + 0.04, deck - 0.01]], thick(armour.front), c(1.14), [0.4, 0, 0.9]);
  kit.box(0.06, 2 * W, 0.06, c(0.78), at(2.31, 0, 0.65));
  for (const s of [1, -1]) {
    slab(kit, [[-2.25, s * W, floor], [wall, s * W, floor], [wall, s * W, fender], [-2.25, s * W, fender]], 0.02, c(0.9), [0, -s, 0]);
    kit.handled(() => kit.box(4.44, out - W + 0.05, 0.03, c(0.86), at(-0.02, s * (W + out) / 2, fender)));
    for (const e of [1, -1]) kit.box(0.22, out - W + 0.05, 0.028, c(0.8), at(e * 2.27 - 0.02, s * (W + out) / 2, fender - 0.06, 0, e * 0.6));
    hook(kit, 2.24, s * 0.6, 0.52, 1, c(0.85)); hook(kit, -2.25, s * 0.6, 0.55, -1, c(0.85));
    lamp(kit, 2.02, s * 1.2, 1.06, c(0.84), 0.08, 0.16);
  }
  kit.add(prism([[-2.27, floor], [-2.21, floor], [-2.21, fender + 0.1], [-2.27, fender + 0.1]], -W, W), c(0.95));
  hook(kit, -2.27, 0, m.size.hook[1], -1, c(0.7));

  // The deck: the driver's hatch round his head, the engine's louvres beside him, exhaust and tools on the fenders.
  const [driver] = seats, hx = driver.x + 0.02, hy = driver.y;
  kit.post(0.3, 0.28, 0.17, c(1.0), at(hx, hy, deck - 0.03), 14).post(0.245, 0.245, 0.012, SOOTY, at(hx, hy, deck + 0.056), 14);
  kit.box(0.44, 0.045, 0.34, c(1.1), at(hx, hy + 0.37, deck + 0.17, -0.35)).box(0.3, 0.09, 0.05, DARK, at(hx, hy + 0.29, deck + 0.02));                 // its lid, thrown outwards, clear of the gun
  for (const dy of [-0.13, 0.13]) kit.box(0.09, 0.12, 0.07, c(0.9), at(hx + 0.35, hy + dy, deck - 0.05)).box(0.012, 0.09, 0.035, GLASS, at(hx + 0.4, hy + dy, deck - 0.04));
  kit.box(0.84, 0.62, 0.05, c(0.9), at(0.94, -0.6, deck + 0.02));
  for (let i = 0; i < 6; i++) kit.box(0.06, 0.52, 0.022, SOOTY, at(0.62 + i * 0.13, -0.6, deck + 0.05)).box(0.05, 0.54, 0.02, c(1.12), at(0.655 + i * 0.13, -0.6, deck + 0.06, 0, 0.5));
  kit.rod(0.1, 0.1, 0.86, RUST, at(1.12, -1.2, 1.02), 10).rod(0.045, 0.045, 0.4, RUST, at(0.98 - 0.38, -1.27, 1.0), 8);
  for (const x of [0.8, 1.44]) kit.rod(0.112, 0.112, 0.04, DARK, at(x, -1.2, 1.02), 10);
  kit.rod(0.022, 0.022, 1.0, WOOD, at(1.35, 1.12, fender + 0.05), 6).box(0.2, 0.14, 0.03, STEEL, at(1.86, 1.12, fender + 0.05));
  kit.rod(0.02, 0.02, 0.8, STEEL, at(1.3, 1.26, fender + 0.045), 6);
  // The lock that holds the barrel on the march, folded down on the nose.
  const nose = (x) => deck + 0.05 - (x - 1.44) * 0.414;
  for (const s of [1, -1]) pipe(kit, [[1.74, s * 0.26, nose(1.74) - 0.03], [2.02, s * 0.1, nose(2.02)]], 0.024, STEEL);
  kit.add(new THREE.TorusGeometry(0.11, 0.022, 5, 12, Math.PI).rotateZ(Math.PI / 2), STEEL, at(2.1, 0, nose(2.1), 0, 0.39));

  // The superstructure: thin plates that lean in over the tracks, open above and lower behind.
  const top = m.size.height - 0.03, F = 0.84, f = 0.52, B = -2.14, b = -2.02, Y = out - 0.04, y = 1.1, rear = 1.42, tf = thick(armour.front), ts = thick(armour.side), tr = thick(armour.rear);
  const plate = (corners, t, k, way) => slab(kit, corners, t, c(k), way);
  const up = (z) => (z - deck + 0.22) / (top - deck + 0.22), foot = deck - 0.22;                 // how far up the slope
  const X = (z) => F + (f - F) * up(z), S = (z) => Y + (y - Y) * up(z), gap = 0.46;
  for (const s of [1, -1]) {
    plate([[X(foot), s * gap, foot], [X(foot), s * (S(foot) - 0.16), foot], [X(top), s * (S(top) - 0.16), top], [X(top), s * gap, top]], tf, 1.1, [1, 0, 0.3]);
    plate([[X(foot), s * (S(foot) - 0.16), foot], [X(foot) - 0.3, s * S(foot), foot], [X(top) - 0.3, s * S(top), top], [X(top), s * (S(top) - 0.16), top]], tf, 1.02, [0.6, s, 0.3]);
    plate([[B, s * Y, foot], [X(foot) - 0.3, s * Y, foot], [X(top) - 0.3, s * y, top], [-1.2, s * y, top], [b, s * S(rear), rear]], ts, 1.05, [0, s, 0.3]);
    // Stiffening along the rim, rivets, a grab rail and kit hung outside.
    pipe(kit, [[X(top), s * gap, top], [X(top), s * (y - 0.16), top], [X(top) - 0.3, s * y, top], [-1.2, s * y, top], [b, s * S(rear), rear]], 0.024, c(1.15));
    for (let i = 0; i < 9; i++) { const z = foot + 0.08, x = 0.3 - i * 0.27; kit.box(0.03, 0.02, 0.03, c(0.7), at(x, s * (S(z) + ts), z)); }
    kit.box(1.9, 0.33, 0.02, c(0.75), at(-1.1, s * (W + 0.14), fender + 0.02));                                    // the sponson, seen from inside
  }
  plate([[B, -Y, foot], [B, Y, foot], [b, S(rear), rear], [b, -S(rear), rear]], tr, 0.98, [-1, 0, 0.2]);
  pipe(kit, [[b, -S(rear), rear], [b, S(rear), rear]], 0.024, c(1.15));
  kit.box(0.02, 0.7, 0.44, c(1.1), at(-2.115, 0, 1.1, 0, 0.19)).box(0.03, 0.12, 0.04, DARK, at(-2.13, 0.22, 1.15));                 // the door behind
  plate([[X(foot), -gap, foot], [X(foot), gap, foot], [X(1.07), gap, 1.07], [X(1.07), -gap, 1.07]], tf, 1.0, [1, 0, 0.3]);
  kit.cloth(() => kit.rod(0.1, 0.1, 1.9, CANVAS, at(-2.2, 0, 1.32, 0, 0, Math.PI / 2), 9));
  for (const v of [-0.6, 0.6]) kit.box(0.23, 0.035, 0.23, '#4a3f2c', at(-2.2, v, 1.32));
  chest(kit, -1.55, 1.24, fender + 0.02, [0.5, 0.2, 0.24], c(0.8), c(1.0));

  // Inside: the gun's pedestal, ready rounds on the right, the radio on the left, a floor to stand on.
  const [gx, , gz] = gun.at, fighting = c(0.78);
  kit.box(2.36, 2 * W - 0.04, 0.02, '#3f4039', at(-1.02, 0, floor + 0.01));
  kit.box(0.03, 2 * W, deck - floor, fighting, at(wall - 0.012, 0, (deck + floor) / 2));
  kit.post(0.24, 0.17, gz - 0.25 - floor, c(0.85), at(gx - 0.42, 0, (gz - 0.25 + floor) / 2), 12);
  const one = new Kit(), long = round(one, gun.calibre, at()), shell = one.geometry();
  kit.box(long * 0.9, 0.3, 0.04, WOOD, at(-1.38, -1.12, 1.0)).box(0.05, 0.3, 0.3, DARK, at(-1.0, -1.1, 1.05));
  for (let i = 0; i < 6; i++) kit.merge(shell, at(-1.42, -1.03 - (i % 2) * 0.12 + Math.floor(i / 2) * 0.03, 1.07 + Math.floor(i / 2) * 0.105));
  for (let i = 0; i < 4; i++) kit.merge(shell, at(-1.96, -0.2 - i * 0.13, floor + 0.44, 0, -Math.PI / 2));
  kit.box(0.42, 0.22, 0.26, c(0.55), at(-1.3, 1.08, 1.05)).box(0.36, 0.012, 0.2, DARK, at(-1.3, 0.965, 1.05));
  for (const x of [-1.42, -1.3, -1.18]) kit.add(new THREE.CylinderGeometry(0.025, 0.025, 0.02, 8), '#c9c2a0', at(x, 0.955, 1.08));
  kit.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-1.7, 1.13, 1.58), 6).post(0.012, 0.007, 2.0, DARK, at(-1.7, 1.13, 2.58), 4).part();

  // The gun on its saddle, with a shield of its own that closes the gap in front.
  const top_ = new Kit();
  top_.box(0.72, 0.44, 0.1, c(0.9), at(-0.26, 0, -0.26));
  for (const s of [1, -1]) {
    top_.box(0.34, 0.045, 0.34, c(1.0), at(-0.02, s * 0.2, -0.1));
    top_.add(new THREE.CylinderGeometry(0.075, 0.075, 0.06, 10), DARK, at(0, s * 0.23, 0));
    slab(top_, [[0.42, s * 0.12, -0.2], [0.42, s * 0.54, -0.2], [0.27, s * 0.5, 0.3], [0.27, s * 0.12, 0.3]], tf, c(1.08), [1, 0, 0.3]);
    slab(top_, [[0.42, s * 0.54, -0.2], [0.2, s * 0.62, -0.2], [0.08, s * 0.58, 0.3], [0.27, s * 0.5, 0.3]], tf, c(1.0), [0.5, s, 0.3]);
    beam(top_, [0.3, s * 0.4, 0.05], [-0.1, s * 0.2, -0.2], 0.035, 0.035, c(0.8));
  }
  slab(top_, [[0.32, -0.12, 0.13], [0.32, 0.12, 0.13], [0.27, 0.12, 0.3], [0.27, -0.12, 0.3]], tf, c(1.08), [1, 0, 0.3]);
  for (const [px, py, r] of [[-0.12, 0.34, 0.12], [-0.12, 0.52, 0.09]]) {
    top_.add(new THREE.TorusGeometry(r, 0.017, 5, 14).rotateY(Math.PI / 2), DARK, at(px, py, -0.12)).rod(0.018, 0.018, 0.3, STEEL, at(px + 0.14, py, -0.12), 6);
    for (const a of [0, Math.PI / 3, -Math.PI / 3]) top_.box(0.014, 0.02, r * 1.9, STEEL, at(px, py, -0.12, a));
  }
  top_.rod(0.032, 0.032, 0.5, STEEL, at(0.06, 0.4, 0.2), 8).rod(0.048, 0.048, 0.08, DARK, at(-0.2, 0.4, 0.2), 8);
  m._mesh(top_, m.turret, TURRET);
  cradle(m, false);
  gunBarrel(m);
  const lean = Math.atan2(Y - y, top - foot), nz = 1.27;
  m._number(m.frame, 0.7, at(-0.55, S(nz) + ts + 0.02, nz, lean), at(-0.55, -S(nz) - ts - 0.02, nz, -lean));
}
