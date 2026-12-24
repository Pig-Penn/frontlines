// The body of the assault gun (vehicles.js): the medium hull's running gear under a
// broad, closed box without a turret, its short thick gun low in a heavy front plate.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, PLATE, STEEL, STYLES, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

const FENDER = 0.86, FLOOR = 0.45;

/** Running gear, a tub between the tracks, guards over them, hooks and lamps: the same under both trials. Parts have the names wrecks.js knows. */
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
  kit.part('cupola', { hole: [x, y, Z + 0.15, 0.26] });
  kit.post(0.37, 0.33, 0.15, c(0.95), at(x, y, Z + 0.07), 16).post(0.34, 0.34, 0.03, c(1.14), at(x, y, Z + 0.14), 16).post(0.26, 0.26, 0.01, SOOTY, at(x, y, Z + 0.154), 14);
  for (let i = 0; i < 7; i++) { const a = i * Math.PI * 2 / 7; kit.box(0.05, 0.14, 0.055, GLASS, at(x + 0.34 * Math.cos(a), y + 0.34 * Math.sin(a), Z + 0.085, 0, 0, a)); }
  kit.post(0.29, 0.28, 0.045, c(1.12), at(x - 0.6, y, Z + 0.12, 0, 0.2), 16).box(0.1, 0.18, 0.06, c(0.75), at(x - 0.36, y, Z + 0.11)).part();
}
/** The loader's hatch, two flaps that stand open. */
function flaps(kit, c, x, y, Z) {
  kit.box(0.62, 0.62, 0.035, c(0.88), at(x, y, Z + 0.015)).box(0.5, 0.48, 0.01, SOOTY, at(x, y, Z + 0.036));
  for (const s of [1, -1]) kit.box(0.5, 0.035, 0.24, c(1.12), at(x, y + s * 0.36, Z + 0.07, -s * 1.1));
}
/** A round lid that is shut, with its hinge. */
function lid(kit, c, x, y, Z) {
  kit.part('lid', { hinge: [x - 0.24, y, Z + 0.03], hole: [x, y, Z + 0.007, 0.23] });
  kit.post(0.27, 0.25, 0.045, c(1.12), at(x, y, Z + 0.022), 14).box(0.14, 0.26, 0.04, DARK, at(x - 0.21, y, Z + 0.035)).part();
}
/** A sight in a hood, and a fan under a dome. */
function sight(kit, c, x, y, Z) { kit.box(0.22, 0.2, 0.14, c(1.06), at(x, y, Z + 0.06)).box(0.02, 0.14, 0.06, GLASS, at(x + 0.112, y, Z + 0.075)); }
function fan(kit, c, x, y, Z) { kit.post(0.2, 0.2, 0.04, c(0.85), at(x, y, Z + 0.01), 14).add(new THREE.SphereGeometry(0.16, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), c(1.04), at(x, y, Z + 0.02)); }
function aerial(kit, x, y, z) { kit.part('aerial').post(0.035, 0.035, 0.1, DARK, at(x, y, z + 0.03), 6).post(0.012, 0.007, 2.0, DARK, at(x, y, z + 1.04), 4).part(); }
function lamps(kit, c, x, y, z) { for (const s of [1, -1]) { kit.part('lamp'); lamp(kit, x, s * y, z, c(0.82), 0.09, 0.16); kit.part(); } }

/** Trial A, a wedge: one great plate from the nose to the roof, sides that lean in over the tracks, and a back that falls in one slope to the tail. */
function wedge(m, kit) {
  const { size } = m, { gun, armour, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, tf = armour.front * PLATE, ts = armour.side * PLATE, chief = seats.find((s) => s.who === 'commander'), loader = seats.find((s) => s.who === 'loader');
  under(m, kit, c, 2.8, -2.84);
  const Z = 2.0, low = 0.92, knee = 1.36, X = (z) => 2.8 - (z - 0.72) * 1.22, S = (z) => 1.68 - (z - low) * 0.55, end = [-2.86, -2.74, -0.6], lean = Math.atan(0.55), rake = Math.atan(1.22);
  const ring = (z, x) => [[x, -S(z), z], [X(z), -S(z), z], [X(z), S(z), z], [x, S(z), z]];
  kit.part('body').add(loft([ring(low, end[0]), ring(knee, end[1]), ring(Z, end[2])]), m.paint).part();

  // The front: a plate as thick as a hand is long, whose edges stand out all round; a narrower one below it down to the nose.
  const p = (y, z) => [X(z), y, z], n = [Math.cos(rake), 0, Math.sin(rake)], on = (y, z, up = 0, roll = 0) => at(X(z) + n[0] * (tf + up), y, z + n[2] * (tf + up), 0, -rake).multiply(at(0, 0, 0, roll));
  slab(kit, [p(-1.71, low), p(1.71, low), p(1.17, 1.93), p(-1.17, 1.93)], tf, c(1.1), n); slab(kit, [p(0.03 - W, 0.73), p(W - 0.03, 0.73), p(W - 0.03, low), p(0.03 - W, low)], tf, c(1.1), n);
  // On it the driver's slot under a brow, spare links across the foot, and a rail for them.
  kit.box(0.12, 0.5, 0.2, c(0.95), on(0.72, 1.36, 0.05)).box(0.02, 0.34, 0.045, SOOTY, on(0.72, 1.36, 0.112)).box(0.2, 0.56, 0.045, c(1.2), on(0.72, 1.36, 0.06).multiply(at(0, 0, 0.12)));
  kit.part('stow', { side: 1 }); for (let i = 0; i < 6; i++) kit.box(0.07, 0.17, 0.36, '#34342f', on(-0.5 + i * 0.19, 0.86, 0.03)).box(0.04, 0.05, 0.36, DARK, on(-0.5 + i * 0.19, 0.86, 0.075)); kit.part();
  lamps(kit, c, 2.52, 1.56, 1.24);

  // Sides: one long plate each, a rail with a cable under it; skirts below.
  for (const s of [1, -1]) {
    const q = (x, z) => [x, s * S(z), z], out = [0, s, 0.55];
    slab(kit, [q(-2.62, low + 0.05), q(X(low) - 0.12, low + 0.05), q(X(1.9) - 0.12, 1.92), q(-0.62, 1.92), q(-2.52, knee)], ts, c(1.05), out);
    const e = (x, z, up = 0.06) => [x, s * (S(z) + up * Math.cos(lean)), z + up * Math.sin(lean)];
    kit.part('cloth'); pipe(kit, [e(-1.9, 1.12), e(-1.7, 1.2), e(0.9, 1.2), e(1.1, 1.12)], 0.024, STEEL, 6); for (const [x, z] of [[-1.95, 1.09], [1.15, 1.09]]) kit.add(new THREE.TorusGeometry(0.07, 0.022, 5, 10).rotateX(Math.PI / 2), STEEL, at(...e(x, z), s * lean)); kit.part();
    for (const x of [-1.4, -0.4, 0.6]) kit.box(0.07, 0.07, 0.07, c(0.75), at(...e(x, 1.2, 0.05)));
    skirt(kit, c, s, 3, 0.34, 1.12);
  }

  // The back: two covers over the engine, a hump for the air between them and the roof, a roll of cloth above the tail.
  const fall = Math.atan2(Z - knee, end[2] - end[1]), lie = (x, y, up = 0) => at(x - Math.sin(fall) * up, y, Z + (x - end[2]) * Math.tan(fall) + up * Math.cos(fall), 0, -fall);
  kit.part('gear');
  for (const s of [1, -1]) {
    kit.box(1.24, 0.92, 0.05, c(0.92), lie(-1.62, s * 0.5, 0.02)).box(1.06, 0.76, 0.012, SOOTY, lie(-1.62, s * 0.5, 0.048));
    for (let i = 0; i < 8; i++) kit.box(0.075, 0.78, 0.03, c(1.12), lie(-2.09 + i * 0.135, s * 0.5, 0.062));
  }
  kit.part(); kit.box(0.24, 1.7, 0.1, c(1.02), lie(-0.86, 0, 0.04)).box(0.012, 1.5, 0.05, SOOTY, lie(-0.985, 0, 0.045));
  kit.part('cloth').cloth(() => kit.rod(0.13, 0.13, 2.0, CANVAS, lie(-2.5, 0, 0.13).multiply(at(0, 0, 0, 0, 0, Math.PI / 2)), 9)); for (const y of [-0.62, 0.62]) kit.box(0.28, 0.045, 0.28, LEATHER, lie(-2.5, y, 0.13)); kit.part();
  // The tail: a silencer across it behind a guard, its pipe to the right.
  slab(kit, [[-2.88, -1.2, 0.96], [-2.88, 1.2, 0.96], [-2.79, 1.2, 1.3], [-2.79, -1.2, 1.3]], 0.03, c(1.05), [-1, 0, 0.2]);
  kit.rod(0.13, 0.13, 1.5, RUST, at(-2.96, 0.1, 1.0, 0, 0, Math.PI / 2), 12); for (const y of [-0.5, 0.1, 0.7]) kit.rod(0.142, 0.142, 0.05, DARK, at(-2.96, y, 1.0, 0, 0, Math.PI / 2), 12).box(0.16, 0.05, 0.07, DARK, at(-2.9, y, 1.0));
  pipe(kit, [[-2.96, -0.62, 1.0], [-2.96, -0.86, 1.0], [-2.96, -0.94, 1.02]], 0.05, RUST, 8);

  // The roof.
  cupola(kit, c, chief.x, chief.y, Z); flaps(kit, c, loader.x, loader.y, Z); lid(kit, c, 0.92, 0.72, Z); sight(kit, c, 0.98, 0.26, Z); fan(kit, c, 0.8, -0.42, Z); aerial(kit, -0.75, 0.95, 1.95);

  // The gun: a ball in a heavy ring that lies on the plate.
  const [gx, gy, gz] = gun.at, ringAt = at(gx, gy, gz, 0, -rake), g = new Kit(), r = gun.calibre / 2000, L = gun.length;
  kit.rod(0.54, 0.47, 0.12, c(0.95), ringAt.clone().multiply(at(-0.0)), 20).rod(0.36, 0.36, 0.012, SOOTY, ringAt.clone().multiply(at(0.063)), 20);
  for (let i = 0; i < 10; i++) { const a = (i + 0.5) * Math.PI / 5; kit.rod(0.032, 0.032, 0.03, c(0.68), ringAt.clone().multiply(at(0.07, 0.425 * Math.cos(a), 0.425 * Math.sin(a))), 6); }
  g.add(new THREE.SphereGeometry(0.345, 20, 12), c(1.04)).rod(0.235, 0.165, 0.4, c(1.0), at(0.44), 18).rod(0.18, 0.18, 0.06, c(0.76), at(0.65), 18);
  g.rod(r * 2.35, r * 2.05, L - 0.66, c(0.88), at((L + 0.66) / 2), 16).rod(r * 2.6, r * 2.6, 0.16, c(0.74), at(L - 0.08), 16).rod(r, r, 0.012, SOOTY, at(L + 0.001), 12);
  m._mesh(g, m.gun, GUN);
  const nz = 1.56; m._number(m.frame, 0.6, at(-0.1, S(nz) + ts + 0.02, nz, lean), at(-0.1, -S(nz) - ts - 0.02, nz, -lean));
}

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

/** Trial B, a block: an upright box as wide as the tracks, far forward, plate upon plate on its front, a broad shield on the gun; behind it a long flat deck. */
function block(m, kit) {
  const { size } = m, { gun, armour, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, tf = armour.front * PLATE, ts = armour.side * PLATE, chief = seats.find((s) => s.who === 'commander'), loader = seats.find((s) => s.who === 'loader');
  under(m, kit, c, 2.86, -2.84);
  const Z = 2.08, low = 0.9, tan = 0.24, X = (z) => 1.94 - (z - 1.1) * tan, S = (z) => 1.76 - (z - low) * 0.13, R = (z) => -0.98 + (z - low) * 0.1, cut = 0.34, lean = Math.atan(0.13), rake = Math.atan(tan);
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
    for (const [x0, x1] of [[-0.9, 0.36], [0.42, 1.5]]) slab(kit, [q(x0, low + 0.06), q(x1, low + 0.06), q(x1 - (x1 > 1 ? 0.22 : 0), Z - 0.05), q(x0, Z - 0.05)], ts, c(1.06), [0, s, 0.1]);
    for (const z of [1.2, 1.5, 1.8]) pipe(kit, [[-0.72, s * (S(z) + ts), z], [-0.72, s * (S(z) + ts + 0.06), z], [-0.46, s * (S(z) + ts + 0.06), z], [-0.46, s * (S(z) + ts), z]], 0.016, STEEL, 6);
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
  g.rod(0.2, 0.155, 0.32, c(0.96), at(back + 0.38), 16).rod(r * 2.35, r * 2.0, L - 0.75, c(0.88), at((L + 0.5) / 2), 16);
  g.rod(r * 2.7, r * 2.7, 0.07, c(0.74), at(L - 0.31), 16).rod(r * 2.7, r * 2.7, 0.07, c(0.74), at(L - 0.18), 16).rod(r * 2.6, r * 2.3, 0.08, c(0.74), at(L - 0.04), 16).rod(r * 1.7, r * 1.7, 0.32, SOOTY, at(L - 0.18), 12).rod(r, r, 0.012, SOOTY, at(L + 0.001), 12);
  for (const s of [1, -1]) g.box(0.3, 0.05, 0.09, c(0.74), at(L - 0.18, 0, s * r * 2.1));
  m._mesh(g, m.gun, GUN);
  const nz = 1.5; m._number(m.frame, 0.66, at(0.96, S(nz) + ts + 0.02, nz, lean), at(0.96, -S(nz) - ts - 0.02, nz, -lean));
}

export function assaultGun(m, kit) {
  if (m.version !== 'standard') return { a: wedge, b: block }[m.version](m, kit);
  const { size } = m, { gun, armour, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, w = size.tracks.width, out = W + w, L = size.tracks.length / 2;
  const thick = (mm) => Math.max(0.02, mm * PLATE), tf = thick(armour.front), ts = thick(armour.side);
  tracksUnder(m, STYLES.medium);
  const floor = 0.45, fender = 0.86, deck = 1.32, roof = size.height - 0.16;
  // The hull, with a deep nose.
  kit.add(prism([[-L + 0.2, floor], [L - 0.42, floor], [L, 0.84], [L - 0.95, 1.22], [-L + 0.12, 1.22], [-L, 0.8]], -W, W), c(0.9));
  slab(kit, [[L - 0.02, -W + 0.03, 0.85], [L - 0.02, W - 0.03, 0.85], [L - 0.97, W - 0.03, 1.23], [L - 0.97, -W + 0.03, 1.23]], tf * 0.7, c(1.12), [0.4, 0, 1]);
  slab(kit, [[L - 0.41, -W + 0.03, 0.47], [L - 0.41, W - 0.03, 0.47], [L - 0.01, W - 0.03, 0.82], [L - 0.01, -W + 0.03, 0.82]], tf * 0.7, c(1.0), [1, 0, -1]);
  kit.box(0.08, 2 * W, 0.07, c(0.78), at(L + 0.02, 0, 0.84));
  for (let i = -5; i <= 5; i++) kit.box(0.045, 0.055, 0.05, c(0.7), at(L + 0.01, i * 0.23, 0.75));

  // The box: a thick front plate, thinner sides that lean in over the tracks, a flat roof.
  const X = (z) => 1.86 - (z - 1.15) * 0.3, B = (z) => -1.12 + (z - fender) * 0.25, S = (z) => out - 0.2 - (z - fender) * 0.24, low = 1.1;
  const ring = (z) => [[B(z), -S(z), z], [X(z) - 0.34, -S(z), z], [X(z), -S(z) + 0.3, z], [X(z), S(z) - 0.3, z], [X(z) - 0.34, S(z), z], [B(z), S(z), z]];
  kit.add(loft([ring(fender + 0.02), ring(roof)]), m.paint);
  const [, gy, gz] = gun.at, hole = 0.3, side = S(roof) - 0.32;
  const plate = (y0, y1, z0, z1, t, k) => slab(kit, [[X(z0), y0, z0], [X(z0), y1, z0], [X(z1), y1, z1], [X(z1), y0, z1]], t, c(k), [1, 0, 0.3]);
  plate(gy + hole, side, low, roof - 0.02, tf, 1.1); plate(-side, gy - hole, low, roof - 0.02, tf, 1.1); plate(gy - hole, gy + hole, gz + 0.3, roof - 0.02, tf, 1.1);
  for (const [y0, y1] of [[gy + hole + 0.1, side - 0.06], [-side + 0.06, gy - hole - 0.08]]) {                 // more plate, bolted on where it is hit
    plate(y0, y1, low + 0.12, roof - 0.12, tf * 1.7, 1.02);
    for (const y of [y0 + 0.08, y1 - 0.08]) for (const z of [low + 0.2, roof - 0.2]) kit.rod(0.03, 0.03, 0.03, c(0.68), at(X(z) + tf * 1.75, y, z, 0, -0.29), 6);
  }
  for (const s of [1, -1]) {
    const z0 = fender + 0.08, z1 = roof - 0.06;
    slab(kit, [[B(z0) + 0.05, s * S(z0), z0], [X(z0) - 0.4, s * S(z0), z0], [X(z1) - 0.4, s * S(z1), z1], [B(z1) + 0.05, s * S(z1), z1]], ts, c(1.06), [0, s, 0.2]);
    slab(kit, [[X(z0) - 0.31, s * (S(z0) - 0.03), z0], [X(z0) - 0.03, s * (S(z0) - 0.27), z0], [X(z1) - 0.03, s * (S(z1) - 0.27), z1], [X(z1) - 0.31, s * (S(z1) - 0.03), z1]], tf * 0.7, c(1.02), [1, s, 0.3]);
    kit.handled(() => kit.box(2 * L - 0.2, w + 0.1, 0.035, c(0.85), at(0, s * (W + w / 2), fender)));
    for (const e of [1, -1]) kit.box(0.28, w + 0.1, 0.03, c(0.8), at(e * L, s * (W + w / 2), fender - 0.075, 0, e * 0.7));
    hook(kit, L - 0.3, s * W * 0.6, 0.58, 1, c(0.85)); hook(kit, -L + 0.12, s * W * 0.6, 0.62, -1, c(0.85));
    lamp(kit, 2.42, s * (W + 0.12), 1.1, c(0.82), 0.085);
    for (let i = 0; i < 4; i++) {                       // aprons outside the return run
      const x = -1.74 + i * 1.16;
      kit.box(1.12, 0.03, 0.34, c(i % 2 ? 1.0 : 1.08), at(x, s * (out + 0.06), fender - 0.14));
      for (const e of [1, -1]) kit.box(0.06, 0.05, 0.08, DARK, at(x + e * 0.36, s * (out + 0.056), fender));
    }
  }
  // The driver's visor in the front plate, on the left.
  const on = (z, dx = 0) => at(X(z) + tf * 1.75 + dx, 0.76, z, 0, -0.29);
  kit.box(0.08, 0.46, 0.2, c(0.94), on(1.5)).box(0.02, 0.3, 0.04, SOOTY, on(1.49, 0.045)).box(0.13, 0.5, 0.04, c(1.2), on(1.62, 0.02));

  // The roof: the commander's cupola on the left, the loader's two flaps on the right, a sight and a fan.
  const [, , { x: cx, y: cy }, { x: lx, y: ly }] = seats;
  kit.post(0.36, 0.32, 0.13, c(0.95), at(cx, cy, roof + 0.06), 16).post(0.25, 0.25, 0.01, SOOTY, at(cx, cy, roof + 0.128), 14);
  for (let i = 0; i < 7; i++) { const a = i * Math.PI * 2 / 7; kit.box(0.05, 0.13, 0.05, GLASS, at(cx + 0.335 * Math.cos(a), cy + 0.335 * Math.sin(a), roof + 0.075, 0, 0, a)); }
  kit.add(new THREE.CylinderGeometry(0.29, 0.29, 0.045, 14).rotateX(Math.PI / 2), c(1.12), at(cx - 0.6, cy, roof + 0.06, 0, -0.1));                      // its lid, laid back
  kit.box(0.62, 0.62, 0.035, c(0.88), at(lx, ly, roof + 0.015)).box(0.5, 0.48, 0.01, SOOTY, at(lx, ly, roof + 0.036));
  for (const s of [1, -1]) kit.box(0.5, 0.035, 0.24, c(1.12), at(lx, ly + s * 0.36, roof + 0.07, -s * 1.1));
  kit.box(0.2, 0.18, 0.13, c(1.06), at(1.1, 0.36, roof + 0.05)).box(0.02, 0.13, 0.06, GLASS, at(1.205, 0.36, roof + 0.07));
  kit.add(new THREE.SphereGeometry(0.17, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), c(1.0), at(0.95, -0.3, roof));
  kit.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-0.62, 0.95, roof + 0.04), 6).post(0.012, 0.007, 2.0, DARK, at(-0.62, 0.95, roof + 1.04), 4).part();

  // The engine deck: two grilles, pipes up the tail, kit on the fenders.
  kit.add(loft([[-2.72, -1.0, 1.16, 1.2], [-2.66, -1.0, 1.1, deck]].map(([x0, x1, y, z]) => [[x0, -y, z], [x1, -y, z], [x1, y, z], [x0, y, z]])), c(0.88));
  for (const s of [1, -1]) {
    for (let i = 0; i < 8; i++) kit.box(0.06, 0.72, 0.022, SOOTY, at(-2.5 + i * 0.13, s * 0.58, deck + 0.006));
    kit.post(0.09, 0.09, 0.62, RUST, at(-L - 0.05, s * 0.78, 1.02), 10).post(0.055, 0.055, 0.14, RUST, at(-L - 0.05, s * 0.78, 1.38), 8).post(0.04, 0.04, 0.01, SOOTY, at(-L - 0.05, s * 0.78, 1.452), 8);
    chest(kit, -1.78, s * (W + 0.24), fender + 0.02, [0.9, 0.36, 0.26], c(0.92), c(1.12));
  }
  kit.box(1.0, 0.09, 0.03, c(1.1), at(-2.0, 0, deck + 0.014));
  kit.cloth(() => kit.rod(0.13, 0.13, 1.9, CANVAS, at(-1.24, 0, deck + 0.13, 0, 0, Math.PI / 2), 9));
  for (const y of [-0.6, 0.6]) kit.box(0.28, 0.04, 0.28, LEATHER, at(-1.24, y, deck + 0.13));
  for (let i = 0; i < 5; i++) kit.box(0.17, w * 0.9, 0.07, '#34342f', at(1.9 + i * 0.19, -(W + w / 2 + 0.03), fender + 0.05));                        // spare links
  kit.rod(0.026, 0.026, 0.9, WOOD, at(2.05, W + 0.33, fender + 0.05), 6).box(0.2, 0.15, 0.03, STEEL, at(2.56, W + 0.33, fender + 0.05));
  hook(kit, size.hook[0] + 0.05, 0, size.hook[1], -1, c(0.72));

  // The gun: short, thick, in a great cast block that closes the hole in the plate.
  const cast = new Kit(), g = new Kit(), r = gun.calibre / 2000, n = gun.length, front = X(gz) - gun.at[0] + tf;
  cast.box(0.1, 0.7, 0.66, c(0.9), at(front - 0.02, 0, 0, 0, -0.29));
  for (const y of [-0.29, 0.29]) for (const z of [-0.26, 0.26]) cast.rod(0.03, 0.03, 0.03, c(0.65), at(front + 0.045 - z * 0.3, y, z, 0, -0.29), 6);
  m._mesh(cast, m.turret, TURRET);
  g.add(new THREE.SphereGeometry(0.27, 16, 11), c(1.0), at(front)).rod(0.25, 0.16, 0.34, c(1.02), at(front + 0.3), 16);
  g.rod(r * 2.35, r * 2.05, n - front - 0.3, c(0.86), at((n + front + 0.3) / 2), 16).rod(r * 2.5, r * 2.5, 0.12, c(0.72), at(n - 0.08), 16);
  g.rod(r, r, 0.02, SOOTY, at(n - 0.006), 12).rod(0.05, 0.05, 0.42, c(0.8), at(front + 0.36, 0, 0.2), 9);
  m._mesh(g, m.gun, GUN);
  const nz = 1.42, lean = Math.atan(0.24);
  m._number(m.frame, 0.8, at(0.05, S(nz) + ts + 0.02, nz, lean), at(0.05, -S(nz) - ts - 0.02, nz, -lean));
}
