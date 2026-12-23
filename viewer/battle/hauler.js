// The body of the heavy truck (vehicles.js): a flat-nosed cab over its engine,
// eight wheels of which four steer, and a long bed between high boards.

import * as THREE from '../vendor/three.module.min.js';
import { at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, RUST, SOOTY, band, can, chest, cloth, pipe, prism, roadWheel, seat, slab, steering } from './coachwork.js';
import { crate, mirror } from './trucks.js';

export function hauler(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), F = bed.floor, W = bed.wide / 2, R = 0.94;
  // The frame, its cross members, the springs and the shafts.
  for (const s of [1, -1]) {
    kit.box(8.0, 0.1, 0.24, c(0.6), at(-0.05, s * 0.46, R));
    wheels.axles.forEach((x) => { for (const [long, z] of [[1.1, 0.78], [0.8, 0.74], [0.5, 0.7]]) kit.box(long, 0.09, 0.035, DARK, at(x, s * 0.46, z)); });
    kit.box(0.14, 0.14, 0.18, STEEL, at(4.12, s * 0.66, 0.78));
  }
  for (const x of [3.7, 2.3, 0.6, -1.0, -2.6, -4.0]) kit.box(0.12, 0.92, 0.18, c(0.52), at(x, 0, R));
  kit.rod(0.06, 0.06, 4.8, STEEL, at(-0.6, 0, 0.62), 8).box(0.9, 0.4, 0.36, c(0.5), at(0.3, 0, 0.74));
  hook(kit, bed.from - 0.02, 0, size.hook[1], -1, c(0.8));

  // The cab: a nose down to the bumper, doors above the front wheels, a flat roof with a hatch.
  const X0 = 2.36, X1 = 3.98, Y = 1.2, sill = 1.26, belt = 2.0, roof = 2.78, screen = (z) => X1 - 0.02 - (z - belt) * 0.1;
  kit.box(0.14, 2.5, 0.3, c(0.8), at(4.1, 0, 0.76));
  for (const s of [1, -1]) kit.box(0.02, 0.34, 0.16, c(1.15), at(4.175, s * 0.98, 0.76));
  kit.add(prism([[3.72, 0.805], [4.0, 0.805], [4.03, 1.2], [3.98, belt], [3.6, belt], [3.6, 1.3]], -Y, Y), m.paint);
  kit.box(X1 - X0 - 0.3, 2 * Y - 0.08, 0.06, c(0.6), at((X0 + X1) / 2 - 0.15, 0, sill));
  kit.box(0.03, 1.1, 0.78, SOOTY, at(4.015, 0, 1.4, 0, -0.03));
  for (let i = 0; i < 8; i++) kit.box(0.05, 1.14, 0.034, c(1.1), at(4.035 - i * 0.002, 0, 1.07 + i * 0.095, 0, 0.35));                // a grille of bars that lie across
  for (const s of [1, -1]) {
    kit.box(0.06, 0.06, 0.86, c(0.95), at(4.03, s * 0.58, 1.4));
    kit.rod(0.13, 0.13, 0.05, c(0.8), at(4.03, s * 0.86, 1.2), 14).rod(0.105, 0.105, 0.016, '#d8d3b4', at(4.06, s * 0.86, 1.2), 14);
    kit.box(X1 - X0 - 0.36, 0.05, belt - sill, c(1.06), at((X0 + X1) / 2 - 0.16, s * Y, (belt + sill) / 2));                 // the door
    for (const x of [X0 + 0.14, X1 - 0.42]) kit.box(0.016, 0.058, belt - sill - 0.06, DARK, at(x, s * Y, (belt + sill) / 2));
    kit.box(0.15, 0.03, 0.03, STEEL, at(X0 + 0.28, s * (Y + 0.036), belt - 0.14));
    kit.handled(() => band(kit, [[3.76, 0.9], [3.7, 1.13], [3.5, 1.25], [2.7, 1.25], [2.48, 1.12], [2.4, 0.84]], s * 1.03, 0.44, c(0.86), 0.035));
    for (const z of [0.6, 0.92]) kit.box(0.24, 0.3, 0.03, DARK, at(2.28, s * 1.1, z));                                       // steps behind the wheel
    kit.box(0.02, 0.03, 0.5, DARK, at(2.2, s * 1.22, 0.78));
    kit.box(0.08, 0.06, roof - belt, m.paint, at(X0 + 0.04, s * (Y - 0.02), (roof + belt) / 2)).box(0.06, 0.06, roof - belt, c(0.92), at(X1 - 0.42, s * (Y - 0.02), (roof + belt) / 2));
    pipe(kit, [[screen(belt), s * (Y - 0.03), belt], [screen(roof), s * (Y - 0.04), roof]], 0.045, m.paint);
    mirror(kit, X1 - 0.08, s, 1.32, 2.25);
    slab(panes, [[screen(2.08), s * 0.04, 2.08], [screen(2.08), s * 1.12, 2.08], [screen(2.68), s * 1.12, 2.68], [screen(2.68), s * 0.04, 2.68]], 0.008, GLASS, [1, 0, 0]);
    pipe(kit, [[screen(2.68) + 0.03, s * 0.6, 2.68], [screen(2.2) + 0.03, s * 0.4, 2.2]], 0.009, DARK, 4);
    pipe(kit, [[4.08, s * 1.14, 0.9], [4.08, s * 1.14, 1.5]], 0.013, DARK, 5).add(new THREE.SphereGeometry(0.034, 7, 5), '#d8d3b4', at(4.08, s * 1.14, 1.52));
  }
  kit.box(0.07, 0.06, roof - belt, m.paint, at(screen(2.38), 0, 2.38, 0, -0.1));
  for (const z of [belt + 0.03, roof - 0.04]) kit.box(0.07, 2 * Y - 0.08, 0.08, m.paint, at(screen(z), 0, z));
  kit.box(0.05, 2 * Y - 0.04, 0.96, m.paint, at(X0, 0, 1.7)).box(0.05, 2 * Y - 0.04, 0.16, m.paint, at(X0, 0, 2.7));
  for (const y of [-0.92, 0, 0.92]) kit.box(0.05, y ? 0.52 : 0.6, 0.46, m.paint, at(X0, y, 2.4));
  const plate = (z, d) => [[X0 - 0.05 + d, -Y - 0.02 + d, z], [X1 - d, -Y - 0.02 + d, z], [X1 - d, Y + 0.02 - d, z], [X0 - 0.05 + d, Y + 0.02 - d, z]];
  kit.add(loft([plate(roof - 0.03, 0), plate(roof + 0.04, 0), plate(roof + 0.1, 0.1)]), c(1.05));
  kit.post(0.33, 0.33, 0.05, c(0.85), at(3.0, -0.5, roof + 0.115), 16).post(0.28, 0.27, 0.05, c(1.12), at(3.0, -0.5, roof + 0.14), 16);
  kit.box(0.16, 2 * Y - 0.14, 0.2, c(0.68), at(X1 - 0.26, 0, 1.94));
  for (const y of [0.42, 0.56, 0.7]) kit.rod(0.04, 0.04, 0.012, GLASS, at(X1 - 0.345, y, 1.97), 8);
  steering(kit, 3.28, 0.62, 1.99, 0.23, 0.38);
  for (const s of [1, -1]) seat(kit, 3.04, s * 0.62, 1.58, 0.62, LEATHER, 0.55);
  kit.box(0.9, 0.44, 0.5, c(0.6), at(3.0, 0, 1.52));                        // the engine, under its cover between the seats

  // Behind the cab two spare wheels and a tall exhaust; under the bed tanks, a locker and cans.
  for (const y of [0.48, -0.66]) kit.merge(roadWheel(wheels.r, wheels.w, c(1.1)), at(2.12, y, 1.66, 0, 0, Math.PI / 2));
  kit.box(0.4, 2.3, 0.06, DARK, at(2.12, 0, 1.09));
  kit.post(0.07, 0.07, 1.5, RUST, at(2.22, -0.06, 1.95), 10).post(0.1, 0.1, 0.7, c(0.6), at(2.22, -0.06, 1.95), 10).post(0.05, 0.05, 0.02, SOOTY, at(2.22, -0.06, 2.71), 8);
  for (const s of [1, -1]) {
    kit.rod(0.27, 0.27, 1.15, c(0.88), at(0.05, s * 0.92, 0.88), 14);
    for (const x of [-0.35, 0.45]) kit.rod(0.28, 0.28, 0.05, DARK, at(x, s * 0.92, 0.88), 14);
    for (const x of [-0.35, 0.45, -0.68, -1.06]) kit.box(0.05, 0.34, 0.05, DARK, at(x, s * 0.64, 0.95 - (s < 0 && x < -0.5 ? 0.2 : 0)));       // what hangs beside the frame hangs on brackets
    kit.post(0.05, 0.05, 0.08, STEEL, at(0.2, s * 1.0, 1.16), 8);
    kit.box(0.04, 0.6, 0.42, '#24231f', at(-3.98, s * 0.92, 0.72)).box(0.05, 0.76, 0.05, DARK, at(-3.98, s * 0.86, 0.93));
    kit.box(0.06, 0.12, 0.09, DARK, at(bed.from - 0.03, s * 1.0, F - 0.09)).box(0.012, 0.09, 0.05, '#7c2a20', at(bed.from - 0.065, s * 1.0, F - 0.09));
  }
  chest(kit, -0.88, 0.96, 0.62, [0.52, 0.42, 0.48], c(0.9), c(1.1));
  for (const i of [0, 1, 2]) can(kit, -1.06 + i * 0.19, -0.96, 0.7, c(0.72 + i * 0.16), Math.PI / 2);
  kit.box(0.66, 0.44, 0.03, DARK, at(-0.87, -0.96, 0.685));

  // The bed: planks on beams, and four boards high at the sides, on stakes.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2, high = bed.high;
  for (let i = 0; i < 8; i++) kit.handled(() => kit.box(long, 2 * W / 8 - 0.014, 0.05, i % 2 ? PLANK : '#87704a', at(mid, -W + (i + 0.5) * 2 * W / 8, F - 0.025)));
  for (let x = bed.from + 0.2; x < bed.to; x += 0.72) kit.box(0.1, 2 * W, 0.13, c(0.58), at(x, 0, F - 0.115));
  const boards = Array.from({ length: 4 }, (_, i) => F + high * (i + 0.5) / 4);
  for (const s of [1, -1]) {
    kit.box(long, 0.06, 0.15, c(0.82), at(mid, s * W, F - 0.05));
    boards.forEach((z, i) => kit.box(long - 0.06, 0.04, high / 4 - 0.045, c(i % 2 ? 1.07 : 0.98), at(mid, s * W, z)));
    for (let i = 0; i < 7; i++) kit.box(0.08, 0.06, high + 0.14, c(0.74), at(bed.from + 0.1 + i * (long - 0.2) / 6, s * (W + 0.03), F + high / 2 - 0.05));
    kit.box(long, 0.07, 0.04, c(1.15), at(mid, s * W, F + high + 0.01));
  }
  for (const [x, way] of [[bed.to, 1], [bed.from, -1]]) {
    boards.forEach((z, i) => kit.box(0.04, 2 * W - 0.04, high / 4 - 0.045, c(i % 2 ? 1.02 : 0.93), at(x, 0, z)));
    for (const y of [-1.1, -0.38, 0.38, 1.1]) kit.box(0.06, 0.08, high + 0.06, c(0.74), at(x + way * 0.02, y, F + high / 2));
  }
  if (version === 'loaded') load(kit, bed, F, high);
  m._number(m.frame, 0.72, at((X0 + X1) / 2 - 0.16, Y + 0.03, 1.62), at((X0 + X1) / 2 - 0.16, -Y - 0.03, 1.62));
}

/** What a heavy truck brings up: crates in front, drums in the middle, and a sheeted heap lashed down behind. */
function load(kit, bed, F, high) {
  for (const [x, y, z, ...size] of [[1.25, 0.58, 0, 0.95, 0.95, 0.72, 0.03], [1.25, -0.56, 0, 0.95, 0.98, 0.72, -0.02], [1.2, 0.5, 0.75, 0.9, 0.8, 0.6, -0.08], [1.28, -0.5, 0.75, 0.7, 0.72, 0.5, 0.12]]) crate(kit, x, y, F + z, ...size);
  for (let i = 0; i < 3; i++) {
    for (let k = 0; k < 3; k++) {                          // drums, standing
      const x = 0.32 - i * 0.62, y = (k - 1) * 0.7, z = F + 0.44;
      kit.post(0.28, 0.28, 0.88, (i + k) % 3 ? '#4d5338' : '#5b5d45', at(x, y, z), 14);
      for (const h of [-0.42, -0.14, 0.14, 0.42]) kit.post(0.292, 0.292, 0.03, '#3d4230', at(x, y, z + h), 14);
      kit.post(0.035, 0.035, 0.03, STEEL, at(x + 0.16, y, z + 0.45), 7);
    }
  }
  const from = bed.from + 0.18, to = -1.42, n = 8, W = bed.wide / 2 - 0.08, top = high + 0.34;
  const rows = Array.from({ length: n + 1 }, (_, i) => {
    const u = i / n, x = from + (to - from) * u, end = Math.min(1, Math.min(u, 1 - u) * 5), h = 0.3 + (top - 0.3) * Math.sqrt(end) - 0.07 * (i % 2);
    return [[1, 0], [1, 0.62], [0.86, 0.9], [0.45, 1], [0, 1.03 - 0.05 * (i % 2)], [-0.45, 0.98], [-0.86, 0.88], [-1, 0.62], [-1, 0]].map(([y, z]) => [x, y * W, F + z * h]);
  });
  cloth(kit, rows, CANVAS);
  for (const i of [2, 4, 6]) pipe(kit, rows[i].map(([x, y, z]) => [x, y * 1.01, z + 0.015]), 0.014, '#3f3a29', 5);
}
