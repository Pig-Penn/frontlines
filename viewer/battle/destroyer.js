// The body of the light tank destroyer (vehicles.js): the light hull's running
// gear under a lower hull, the engine and the driver in front, and behind them a
// long gun in a fixed, open superstructure of thin sloped plate.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { round } from './crew.js';
import { beam, cradle, gunBarrel } from './guns.js';
import { DARK, PLATE, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { TURRET } from './weather.js';

export function destroyer(m, kit) {
  const { gun, armour, seats } = m.size, c = (k) => m._shade(k), W = m.size.tracks.gauge / 2, out = W + m.size.tracks.width, thick = (mm) => Math.max(0.02, mm * PLATE);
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
