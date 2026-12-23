// The body of the assault gun (vehicles.js): the medium hull's running gear under a
// broad, closed box without a turret, its short thick gun low in a heavy front plate.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, PLATE, STEEL, STYLES, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, chest, lamp, prism, slab, tracksUnder } from './coachwork.js';
import { GUN, TURRET } from './weather.js';

export function assaultGun(m, kit) {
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
