// The bodies of the two tankettes (vehicles.js), each for two men: one so low that
// they sit in the open with their heads out, its machine gun in the front plate; and a
// narrow closed one with a one-man turret. Their running gear is a tank's, made smaller.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { gunBarrel } from './guns.js';
import { DARK, PLATE, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

// Running gear, as in tanks.js; in metres before it is made smaller.
const LOW = { wheels: 2, road: 0.21, face: 'dish', ends: 1.2, bogie: 0.26, rollers: 2, sprocket: 0.25, idler: 0.2, drive: 'front', top: 0.4 };
const TALL = { wheels: 4, road: 0.335, face: 'plain', ends: 0.82, sprocket: 0.25, idler: 0.22, drive: 'rear', top: 0.38 };
const thick = (mm) => Math.max(0.018, mm * PLATE);

/** Fenders, towing shackles and lamps, which both have. */
function trim(m, kit, L, fender, nose, lampAt) {
  const { gauge, width } = m.size.tracks, W = gauge / 2, c = (k) => m._shade(k);
  for (const s of [1, -1]) {
    kit.handled(() => kit.box(2 * L - 0.1, width + 0.04, 0.022, c(0.84), at(0, s * (W + width / 2), fender)));
    for (const e of [1, -1]) kit.box(0.16, width + 0.04, 0.02, c(0.78), at(e * (L + 0.01), s * (W + width / 2), fender - 0.045, 0, e * 0.6));
    hook(kit, L - 0.08, s * W * 0.6, nose, 1, c(0.8));
    lamp(kit, lampAt[0], s * lampAt[1], lampAt[2], c(0.84), 0.065);
  }
  hook(kit, m.size.hook[0] + 0.06, 0, m.size.hook[1], -1, c(0.75));
}

export function openTankette(m, kit) {
  const { size } = m, { gun, armour } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, L = size.tracks.length / 2, out = W + size.tracks.width;
  tracksUnder(m, LOW);
  const floor = 0.24, fender = 0.555, top = 0.98, Y = out - 0.05, deck = 0.9, wall = -0.42, tf = thick(armour.front), ts = thick(armour.side);
  // A tub between the tracks, open where the men sit, with the engine shut in behind them.
  kit.box(2 * L - 0.4, 2 * W, 0.04, c(0.8), at(-0.04, 0, floor - 0.02));
  kit.add(prism([[0.78, floor - 0.045], [L - 0.24, floor - 0.045], [L - 0.06, floor + 0.12], [L - 0.2, 0.52], [0.78, 0.62]], -W, W), c(0.92));
  kit.add(prism([[-L + 0.04, floor], [wall, floor], [wall, deck], [-L + 0.22, deck], [-L + 0.02, 0.62]], -W, W), m.paint);
  // Front: a nose plate that rises gently, then the upright plate with the gun in it.
  slab(kit, [[L - 0.19, -W, 0.52], [L - 0.19, W, 0.52], [0.72, W, 0.63], [0.72, -W, 0.63]], tf, c(1.12), [0.2, 0, 1]);
  const X = (z) => 0.74 - (z - 0.55) * 0.42, [, gy, gz] = gun.at, hole = 0.13;
  const face = (y0, y1, z0, z1, k = 1.06) => slab(kit, [[X(z0), y0, z0], [X(z0), y1, z0], [X(z1), y1, z1], [X(z1), y0, z1]], tf, c(k), [1, 0, 0.4]);
  face(gy + hole, Y - 0.12, 0.55, top); face(-Y + 0.12, gy - hole, 0.55, top); face(gy - hole, gy + hole, 0.55, gz - 0.09);
  for (const s of [1, -1]) {
    slab(kit, [[-0.44, s * W, floor], [0.8, s * W, floor], [0.8, s * W, 0.58], [-0.44, s * W, 0.58]], 0.018, c(0.72), [0, -s, 0]);
    slab(kit, [[X(0.55), s * (Y - 0.12), 0.55], [X(0.55) - 0.22, s * Y, 0.55], [X(top) - 0.22, s * (Y - 0.03), top], [X(top), s * (Y - 0.14), top]], tf, c(1.0), [0.6, s, 0.2]);
    slab(kit, [[-L + 0.3, s * Y, 0.56], [X(0.55) - 0.22, s * Y, 0.56], [X(top) - 0.22, s * (Y - 0.03), top], [wall - 0.05, s * (Y - 0.03), top], [-L + 0.42, s * (Y - 0.02), 0.82]], ts, c(1.05), [0, s, 0.1]);
    pipe(kit, [[X(top), s * (Y - 0.14), top], [X(top) - 0.22, s * (Y - 0.02), top], [wall - 0.05, s * (Y - 0.02), top], [-L + 0.42, s * (Y - 0.01), 0.82]], 0.016, c(1.15));
    for (let i = 0; i < 6; i++) kit.box(0.022, 0.014, 0.022, c(0.68), at(0.36 - i * 0.24, s * (Y + ts), 0.62));
    kit.box(1.2, Y - W, 0.018, c(0.74), at(0.12, s * (W + Y) / 2, 0.575));
  }
  // The driver's flap in the plate, and the slit in it.
  kit.box(0.03, 0.34, 0.15, c(0.95), at(X(0.85) + 0.04, 0.33, 0.85, 0, -0.4)).box(0.012, 0.24, 0.03, SOOTY, at(X(0.86) + 0.062, 0.33, 0.86, 0, -0.4));
  for (const dy of [-0.12, 0.12]) kit.box(0.05, 0.05, 0.03, DARK, at(X(0.77) + 0.045, 0.33 + dy, 0.77, 0, -0.4));
  // The engine deck: louvres, the silencer along the left, a box on the right, a rolled sheet.
  kit.box(0.76, 2 * W - 0.1, 0.03, c(0.92), at(-0.8, 0, deck + 0.012));
  for (let i = 0; i < 6; i++) kit.box(0.05, W * 1.4, 0.018, SOOTY, at(-1.1 + i * 0.11, 0, deck + 0.028)).box(0.04, W * 1.44, 0.014, c(1.1), at(-1.07 + i * 0.11, 0, deck + 0.038, 0, 0.5));
  kit.rod(0.065, 0.065, 0.6, RUST, at(-1.0, 0.7, 0.66), 10).rod(0.028, 0.028, 0.2, RUST, at(-1.34, 0.7, 0.66), 7);
  kit.cloth(() => kit.rod(0.075, 0.075, 0.96, CANVAS, at(-1.3, 0, 0.84, 0, 0, Math.PI / 2), 8));
  for (const y of [-0.3, 0.3]) kit.box(0.17, 0.025, 0.17, LEATHER, at(-1.3, y, 0.84));
  chest(kit, -1.05, -0.7, 0.57, [0.44, 0.17, 0.18], c(0.8), c(1.0));
  kit.rod(0.015, 0.015, 0.5, WOOD, at(0.94, -0.71, fender + 0.03), 6).box(0.13, 0.1, 0.02, STEEL, at(1.2, -0.71, fender + 0.03));
  trim(m, kit, L, fender, 0.42, [1.0, 0.7, 0.75]);
  // Inside: two seats, levers, ammunition for the gun.
  kit.box(1.2, 2 * W - 0.02, 0.02, '#3f4039', at(0.16, 0, floor + 0.01)).box(0.02, 2 * W, deck - floor, c(0.7), at(wall + 0.01, 0, (deck + floor) / 2));
  for (const s of [1, -1]) kit.cloth(() => kit.box(0.36, 0.4, 0.09, LEATHER, at(-0.12, s * 0.3, floor + 0.05)).box(0.07, 0.4, 0.3, LEATHER, at(wall + 0.06, s * 0.3, floor + 0.4)));
  for (const [y, foot] of [[0.2, 0.03], [0.42, 0.575]]) pipe(kit, [[0.56, foot, floor], [0.5, foot, 0.66], [0.4, y, 0.84]], 0.012, STEEL);        // past his knees
  for (const x of [0.3, 0.1, -0.1]) kit.box(0.16, 0.1, 0.16, '#4d5338', at(x, -Y + 0.1, 0.665));
  // The gun, in a ball in the plate.
  const ball = new Kit(), mg = new Kit();
  ball.add(new THREE.SphereGeometry(0.135, 12, 9), c(0.86)).add(new THREE.TorusGeometry(0.14, 0.024, 6, 14).rotateY(Math.PI / 2), c(1.16), at(0.035));
  m._mesh(ball, m.turret, TURRET);
  machineGun(mg, gun.length, STEEL);
  mg.box(0.1, 0.12, 0.13, '#4d5338', at(-0.16, -0.1, -0.04));
  m._mesh(mg, m.gun, GUN);
  m._number(m.frame, 0.42, at(-0.12, Y + ts + 0.012, 0.79), at(-0.12, -Y - ts - 0.012, 0.79));
}

/** A machine gun fed by a belt: its jacket ahead of the origin, the receiver and two grips behind it. */
export function machineGun(kit, long, color) {
  kit.rod(0.034, 0.034, long * 0.72, color, at(long * 0.42), 10).rod(0.014, 0.014, long * 0.24, DARK, at(long * 0.88), 7).rod(0.016, 0.028, 0.06, DARK, at(long - 0.03), 8);
  for (let i = 0; i < 5; i++) kit.rod(0.037, 0.037, 0.012, DARK, at(long * (0.16 + i * 0.13)), 10);
  kit.box(0.34, 0.066, 0.11, color, at(-0.16)).box(0.16, 0.074, 0.022, DARK, at(-0.12, 0, 0.062)).box(0.03, 0.08, 0.13, DARK, at(-0.335));
  for (const s of [1, -1]) kit.box(0.09, 0.02, 0.018, DARK, at(-0.37, s * 0.04, 0.04)).post(0.014, 0.014, 0.11, WOOD, at(-0.41, s * 0.04), 7);
  kit.rod(0.009, 0.009, 0.06, DARK, at(-0.1, -0.055, 0.02, 0, 0, Math.PI / 2), 6).box(0.012, 0.012, 0.05, DARK, at(-0.22, 0, 0.09)).box(0.01, 0.008, 0.03, DARK, at(long * 0.75, 0, 0.045));
}

export function turretTankette(m, kit) {
  const { size } = m, { gun, armour, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, L = size.tracks.length / 2, out = W + size.tracks.width;
  m.spec = { gun, turret: { open: false }, hull: { fixed: false } };
  tracksUnder(m, TALL);
  const fender = 0.62, roof = 1.2, Y = out - 0.08, y = Y - 0.09, tf = thick(armour.front), ts = thick(armour.side);
  // Hull: a tub, and above the tracks a box whose sides lean in, higher in front.
  kit.add(prism([[-L + 0.14, 0.26], [L - 0.3, 0.26], [L - 0.05, 0.46], [L - 0.1, fender], [-L + 0.05, fender], [-L + 0.03, 0.42]], -W, W), c(0.85));
  const ring = (x0, x1, hw, z) => [[x0, -hw, z], [x1, -hw, z], [x1, hw, z], [x0, hw, z]];
  kit.add(loft([ring(-L + 0.05, 0.98, Y, fender), ring(-L + 0.2, 0.83, y, 0.94)]), m.paint);
  kit.add(loft([ring(-0.55, 0.86, y + 0.02, 0.88), ring(-0.48, 0.68, y - 0.06, roof)]), c(1.02));
  slab(kit, [[L - 0.1, -W, fender - 0.02], [L - 0.1, W, fender - 0.02], [0.9, W, 0.74], [0.9, -W, 0.74]], tf, c(1.12), [0.3, 0, 1]);
  slab(kit, [[0.965, -Y + 0.05, 0.66], [0.965, Y - 0.05, 0.66], [0.69, y - 0.08, roof - 0.02], [0.69, -y + 0.08, roof - 0.02]], tf, c(1.12), [1, 0, 0.5]);
  for (const s of [1, -1]) for (let i = 0; i < 7; i++) kit.box(0.022, 0.02, 0.022, c(0.68), at(0.7 - i * 0.3, s * (Y - 0.012), 0.68));
  // The driver's flap on the left, and the round hole over his seat with its lid thrown outwards.
  const [driver] = seats, hx = driver.x + 0.02, hy = driver.y;
  kit.box(0.05, 0.36, 0.2, c(1.0), at(0.82, hy, 1.0, 0, -0.45)).box(0.015, 0.24, 0.035, SOOTY, at(0.85, hy, 1.0, 0, -0.45));
  kit.post(0.23, 0.22, 0.07, c(0.95), at(hx, hy, roof + 0.02), 14).post(0.195, 0.195, 0.01, SOOTY, at(hx, hy, roof + 0.056), 14);
  kit.box(0.36, 0.3, 0.035, c(1.12), at(hx, hy + 0.35, roof + 0.03, -0.35));                                       // low, so that the gun swings over it
  // Behind: the engine deck with its grille, an exhaust on the right, a box and a can across the tail.
  kit.box(0.82, 2 * y - 0.12, 0.03, c(0.9), at(-0.96, 0, 0.95));
  for (let i = 0; i < 7; i++) kit.box(0.045, y * 1.2, 0.02, SOOTY, at(-1.26 + i * 0.1, 0.06, 0.972));
  kit.rod(0.07, 0.07, 0.72, RUST, at(-0.85, -Y, 0.8), 10).rod(0.03, 0.03, 0.2, RUST, at(-1.3, -Y, 0.8), 7);
  for (const x of [-1.1, -0.62]) kit.rod(0.08, 0.08, 0.035, DARK, at(x, -Y, 0.8), 10);
  chest(kit, -L, 0.2, 0.63, [0.18, 0.46, 0.22], c(0.82), c(1.05));
  kit.box(0.13, 0.26, 0.3, c(0.7), at(-L, -0.26, 0.77)).box(0.14, 0.05, 0.03, DARK, at(-L, -0.26, 0.935));
  kit.rod(0.016, 0.016, 0.7, WOOD, at(-0.2, out - 0.03, fender + 0.04), 6).box(0.16, 0.08, 0.02, STEEL, at(0.18, out - 0.04, fender + 0.04));
  trim(m, kit, L, fender, 0.45, [1.16, 0.44, 0.88]);

  // The turret: a short cone for one man, with the gun in a rounded shield.
  const [tx, ty, tz] = gun.at, low = roof - tz, high = size.height - 0.28 - tz, mid = (high + low) / 2, t = new Kit();
  kit.post(0.5, 0.49, 0.03, c(0.8), at(tx, ty, roof + 0.01), 20);
  t.post(0.47, 0.38, high - low, m.paint, at(0, 0, mid), 12).post(0.385, 0.36, 0.022, c(1.1), at(0, 0, high + 0.01), 12);
  t.box(0.14, 0.42, high - low - 0.05, c(1.05), at(0.37, 0, mid, 0, -0.1));
  t.post(0.25, 0.23, 0.05, c(0.92), at(-0.08, 0, high + 0.035), 14).post(0.2, 0.2, 0.01, SOOTY, at(-0.08, 0, high + 0.061), 14);
  t.box(0.035, 0.36, 0.34, c(1.14), at(-0.4, 0, high + 0.13, 0, -0.55));                                              // his lid, leaning back
  for (const s of [1, -1]) t.box(0.12, 0.03, 0.06, SOOTY, at(0.08, s * 0.415, mid + 0.03, s * 0.18));
  t.box(0.2, 0.44, 0.26, c(0.88), at(-0.49, 0, mid - 0.02)).box(0.21, 0.46, 0.025, c(1.1), at(-0.49, 0, mid + 0.12));           // a bin behind
  m._mesh(t, m.turret, TURRET);
  const shield = new Kit();
  shield.add(new THREE.CylinderGeometry(0.13, 0.13, 0.36, 12), c(0.92)).box(0.1, 0.36, 0.26, c(0.92), at(-0.05)).rod(0.026, 0.026, 0.26, DARK, at(0.2, -0.12, 0.02), 7);
  shield.box(0.012, 0.05, 0.03, GLASS, at(0.128, 0.12, 0.04));
  m._mesh(shield, m.gun, GUN);
  gunBarrel(m);
  m._number(m.turret, 0.34, at(-0.12, 0.45, mid, 0.2), at(-0.12, -0.45, mid, -0.2));
}
