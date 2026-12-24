// The body of the heavy truck (vehicles.js): a long, high hood behind an upright
// radiator, a narrow cab with a canvas top, six big wheels on a massive frame, and a
// bed between high boards.

import * as THREE from '../vendor/three.module.min.js';
import { at } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, RUST, SOOTY, along, band, can, cloth, lamp, pipe, roadWheel, seat, slab, steering } from './coachwork.js';
import { crate, mirror } from './trucks.js';

export function hauler(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), F = bed.floor, W = bed.wide / 2, R = 0.94, front = wheels.axles[0];
  // The frame, its cross members, the springs, the shafts, and what the bed lies on.
  for (const s of [1, -1]) {
    kit.box(8.4, 0.1, 0.26, c(0.6), at(-0.05, s * 0.46, R));
    kit.box(bed.to - bed.from - 0.1, 0.08, F - 0.18 - R - 0.12, c(0.5), at((bed.to + bed.from) / 2, s * 0.46, (F - 0.18 + R + 0.12) / 2));
    wheels.axles.forEach((x) => { for (const [long, z] of [[1.1, 0.78], [0.8, 0.74], [0.5, 0.7]]) kit.box(long, 0.09, 0.035, DARK, at(x, s * 0.46, z)); });
  }
  for (const x of [2.2, 0.6, -1.0, -2.55, -4.2]) kit.box(0.12, 0.92, 0.18, c(0.52), at(x, 0, R));
  kit.rod(0.06, 0.06, 4.6, STEEL, at(-0.6, 0, 0.62), 8).box(0.9, 0.4, 0.36, c(0.5), at(0.6, 0, 0.74));
  hook(kit, bed.from - 0.02, 0, size.hook[1], -1, c(0.8));

  // A heavy bumper on the ends of the frame, and behind it the winch.
  kit.box(0.14, 2.36, 0.32, c(0.8), at(4.2, 0, 0.88)).box(0.03, 2.36, 0.05, c(1.05), at(4.265, 0, 1.02));
  for (const s of [1, -1]) {
    kit.box(0.16, 0.08, 0.14, STEEL, at(4.32, s * 0.62, 0.86));
    kit.box(0.34, 0.05, 0.34, c(0.9), at(3.98, s * 0.42, 1.16));
  }
  const lying = (r, long, color, y = 0, sides = 14) => kit.add(new THREE.CylinderGeometry(r, r, long, sides), color, at(3.98, y, 1.2));
  lying(0.1, 0.86, STEEL);
  for (let i = -5; i <= 5; i++) kit.add(new THREE.TorusGeometry(0.115, 0.03, 5, 14).rotateX(Math.PI / 2), i % 2 ? '#77766c' : '#64635b', at(3.98, i * 0.056, 1.2));
  for (const s of [1, -1]) lying(0.18, 0.025, c(1.05), s * 0.33, 16);

  // The hood: long and high, with louvres in two groups; the radiator stands upright before it.
  const H0 = 1.68, H1 = 3.64, hull = (wide, low, mid, high) => [[-wide, low], [wide, low], [wide, mid], [wide * 0.62, high], [-wide * 0.62, high], [-wide, mid]];
  kit.add(along(H0, hull(0.62, 1.05, 1.8, 2.02), H1, hull(0.5, 1.05, 1.76, 1.96)), m.paint);
  kit.box(H1 - H0, 0.03, 0.025, c(0.7), at((H0 + H1) / 2, 0, 1.995, 0, 0.03));
  kit.add(along(H1 - 0.02, hull(0.57, 0.98, 1.82, 2.05), H1 + 0.13, hull(0.57, 0.98, 1.82, 2.05)), c(1.08));
  kit.box(0.02, 0.88, 0.78, SOOTY, at(H1 + 0.135, 0, 1.45));
  for (let i = -5; i <= 5; i++) kit.box(0.045, i ? 0.034 : 0.07, 0.8, c(i ? 1.12 : 1.0), at(H1 + 0.155, i * 0.083, 1.45));
  for (const z of [1.06, 1.85]) kit.box(0.05, 0.96, 0.05, c(1.0), at(H1 + 0.15, 0, z));
  kit.post(0.06, 0.06, 0.07, STEEL, at(H1 + 0.055, 0, 2.08), 9);
  for (const s of [1, -1]) {
    const lean = 0.12 / (H1 - H0), side = (x) => s * (0.62 - (x - H0) * lean);
    for (const x0 of [1.98, 2.82]) {
      for (let i = 0; i < 6; i++) kit.box(0.055, 0.025, 0.42, c(0.62), at(x0 + i * 0.11, side(x0 + i * 0.11), 1.52, 0, 0, -s * lean));
      kit.box(0.12, 0.035, 0.06, DARK, at(x0 + 0.28, side(x0 + 0.28), 1.82));
    }
    // A round wing over the wheel, as far in as the hood, and the running board behind it.
    const arc = Array.from({ length: 9 }, (_, i) => { const a = 0.22 + i * (Math.PI - 0.5) / 8; return [front + 0.85 * Math.cos(a), 0.66 + 0.83 * Math.sin(a)]; }), line = [...arc, [2.06, 0.72], [0.5, 0.72]];
    kit.handled(() => band(kit, line.slice(0, 10), s * 0.9, 0.74, c(0.94), 0.035));
    pipe(kit, line.map(([x, z]) => [x, s * 1.27, z + 0.01]), 0.03, c(1.1), 6);
    kit.handled(() => band(kit, line.slice(9), s * 1.08, 0.38, c(0.9), 0.035));
    for (let i = 0; i < 4; i++) kit.box(1.3, 0.035, 0.012, DARK, at(1.3, s * (0.95 + i * 0.085), 0.745));
    for (const x of [0.7, 1.75]) kit.box(0.07, 0.62, 0.05, DARK, at(x, s * 0.78, 0.7 + 0.1));
    lamp(kit, 3.66, s * 0.86, 1.62, c(0.86), 0.15, 0.2); kit.box(0.06, 0.62, 0.06, c(0.8), at(3.63, s * 0.72, 1.42));          // on a bar across the nose
    kit.box(0.98, 0.3, 0.46, c(0.86), at(1.13, s * 0.79, 1.02)).box(0.8, 0.02, 0.34, c(1.02), at(1.13, s * 0.945, 1.02)).box(0.1, 0.03, 0.04, DARK, at(1.13, s * 0.955, 1.13));    // a locker under the door
  }

  // The cab: narrow and upright, with doors of steel to the elbow and canvas above.
  const X0 = 0.6, X1 = 1.7, Y = 0.95, floor = 1.26, belt = 1.98, roof = 2.74, screen = (z) => X1 + 0.03 - (z - belt) * 0.05;
  kit.box(X1 - X0 + 0.06, 2 * Y - 0.06, 0.06, c(0.6), at((X0 + X1) / 2, 0, floor)).box(X1 - X0, 0.8, 0.2, c(0.5), at((X0 + X1) / 2, 0, 1.14));
  kit.box(0.14, 2 * Y, belt - 1.1, m.paint, at(X1 - 0.01, 0, (belt + 1.1) / 2)).box(0.24, 2 * Y - 0.02, 0.07, c(1.06), at(X1 - 0.02, 0, belt + 0.02));
  for (const s of [1, -1]) {
    kit.box(X1 - X0 - 0.1, 0.05, belt - 1.27, c(1.06), at((X0 + X1) / 2 - 0.04, s * Y, (belt + 1.27) / 2));                 // the door
    for (const x of [X0 + 0.1, X1 - 0.13]) kit.box(0.016, 0.058, belt - 1.33, DARK, at(x, s * Y, (belt + 1.27) / 2));
    kit.box(0.15, 0.03, 0.03, STEEL, at(X0 + 0.24, s * (Y + 0.036), belt - 0.13));
    for (const z of [1.42, 1.84]) kit.box(0.1, 0.02, 0.055, c(0.75), at(X1 - 0.17, s * (Y + 0.03), z));
    pipe(kit, [[screen(belt), s * (Y - 0.04), belt], [screen(roof), s * (Y - 0.04), roof - 0.05]], 0.034, m.paint);
    pipe(kit, [[X0, s * (Y - 0.03), 1.25], [X0, s * (Y - 0.03), roof - 0.05]], 0.026, c(0.8));
    mirror(kit, X1 - 0.02, s, 1.07, 2.2);
    slab(panes, [[screen(2.1), s * 0.03, 2.1], [screen(2.1), s * 0.88, 2.1], [screen(2.66), s * 0.88, 2.66], [screen(2.66), s * 0.03, 2.66]], 0.008, GLASS, [1, 0, 0]);
    pipe(kit, [[screen(2.65) + 0.03, s * 0.5, 2.65], [screen(2.22) + 0.03, s * 0.34, 2.22]], 0.009, DARK, 4);
  }
  for (const z of [2.08, roof - 0.05]) kit.box(0.05, 2 * Y - 0.1, 0.05, m.paint, at(screen(z), 0, z));
  kit.box(0.05, 0.05, roof - 2.08, m.paint, at(screen(2.38), 0, 2.38, 0, -0.05));
  kit.box(0.05, 2 * Y - 0.04, belt - 1.2, m.paint, at(X0, 0, (belt + 1.2) / 2));
  const over = (x, z) => [[x, -Y - 0.02, z - 0.17], [x, -Y - 0.02, z - 0.05], [x, -Y * 0.8, z + 0.03], [x, 0, z + 0.06], [x, Y * 0.8, z + 0.03], [x, Y + 0.02, z - 0.05], [x, Y + 0.02, z - 0.17]];
  cloth(kit, [over(X1 + 0.09, roof), over(X1 - 0.35, roof - 0.02), over(X0 + 0.35, roof - 0.02), over(X0 - 0.03, roof)], CANVAS);
  cloth(kit, [over(X0 - 0.03, roof), over(X0 - 0.03, roof).map(([x, y]) => [x, y, belt - 0.06])], '#6d6748');
  kit.box(0.02, 0.6, 0.24, '#3a3a30', at(X0 - 0.035, 0, 2.38));                                                             // a pane in the canvas behind
  kit.box(0.12, 2 * Y - 0.2, 0.18, c(0.68), at(X1 - 0.12, 0, 1.88));
  for (const y of [0.32, 0.45, 0.58]) kit.rod(0.04, 0.04, 0.012, GLASS, at(X1 - 0.185, y, 1.9), 8);
  steering(kit, 1.36, 0.44, 1.99, 0.22, 0.28);
  seat(kit, 1.12, 0, 1.58, 1.7, LEATHER, 0.52);

  // Behind the cab two spare wheels and a tall exhaust; on each side a big tank, on the running board cans.
  for (const s of [1, -1]) kit.merge(roadWheel(wheels.r, wheels.w, c(1.1)), at(0.22, s * 0.65, 1.14 + wheels.r, 0, 0, Math.PI / 2));
  kit.box(0.5, 2.3, 0.07, DARK, at(0.22, 0, 1.11));
  for (const s of [1, -1]) kit.box(0.05, 0.1, 1.1, STEEL, at(0.03, s * 0.62, 1.6));
  kit.post(0.07, 0.07, 1.4, RUST, at(0.4, 0, 1.85), 10).post(0.1, 0.1, 0.7, c(0.6), at(0.4, 0, 1.9), 10).post(0.05, 0.05, 0.02, SOOTY, at(0.4, 0, 2.56), 8);
  for (const s of [1, -1]) {
    kit.rod(0.3, 0.3, 1.2, c(0.88), at(-0.36, s * 0.95, 0.82), 16);
    for (const x of [-0.75, 0.03]) kit.rod(0.31, 0.31, 0.05, DARK, at(x, s * 0.95, 0.82), 16).box(0.05, 0.3, 0.06, DARK, at(x, s * 0.62, 0.95));
    kit.post(0.05, 0.05, 0.08, STEEL, at(-0.2, s * 1.02, 1.13), 8);
    kit.box(0.04, 0.6, 0.42, '#24231f', at(-4.14, s * 0.92, 0.72)).box(0.05, 0.76, 0.05, DARK, at(-4.14, s * 0.86, 0.93));
    kit.box(0.06, 0.12, 0.09, DARK, at(bed.from - 0.03, s * 1.0, F - 0.09)).box(0.012, 0.09, 0.05, '#7c2a20', at(bed.from - 0.065, s * 1.0, F - 0.09));
  }
  for (const i of [0, 1]) can(kit, 0.62 + i * 0.19, -1.09, 0.75, c(0.72 + i * 0.2), Math.PI / 2);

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
  m._number(m.frame, 0.62, at((X0 + X1) / 2 - 0.02, Y + 0.03, 1.6), at((X0 + X1) / 2 - 0.02, -Y - 0.03, 1.6));
}

/** What a heavy truck brings up: crates in front, drums in the middle, and a sheeted heap lashed down behind. */
function load(kit, bed, F, high) {
  for (const [x, y, z, ...size] of [[-0.61, 0.58, 0, 0.95, 0.95, 0.72, 0.03], [-0.61, -0.56, 0, 0.95, 0.98, 0.72, -0.02], [-0.66, 0.5, 0.75, 0.9, 0.8, 0.48, -0.08], [-0.58, -0.5, 0.75, 0.7, 0.72, 0.42, 0.12]]) crate(kit, bed.to + x, y, F + z, ...size);
  for (let i = 0; i < 2; i++) {
    for (let k = 0; k < 3; k++) {                          // drums, standing
      const x = bed.to - 1.42 - i * 0.62, y = (k - 1) * 0.7, z = F + 0.44;
      kit.post(0.28, 0.28, 0.88, (i + k) % 3 ? '#4d5338' : '#5b5d45', at(x, y, z), 14);
      for (const h of [-0.42, -0.14, 0.14, 0.42]) kit.post(0.292, 0.292, 0.03, '#3d4230', at(x, y, z + h), 14);
      kit.post(0.035, 0.035, 0.03, STEEL, at(x + 0.16, y, z + 0.45), 7);
    }
  }
  const from = bed.from + 0.18, to = bed.to - 2.4, n = 8, W = bed.wide / 2 - 0.08, top = high + 0.34;
  const rows = Array.from({ length: n + 1 }, (_, i) => {
    const u = i / n, x = from + (to - from) * u, end = Math.min(1, Math.min(u, 1 - u) * 5), h = 0.3 + (top - 0.3) * Math.sqrt(end) - 0.07 * (i % 2);
    return [[1, 0], [1, 0.62], [0.86, 0.9], [0.45, 1], [0, 1.03 - 0.05 * (i % 2)], [-0.45, 0.98], [-0.86, 0.88], [-1, 0.62], [-1, 0]].map(([y, z]) => [x, y * W, F + z * h]);
  });
  cloth(kit, rows, CANVAS);
  for (const i of [2, 4, 6]) pipe(kit, rows[i].map(([x, y, z]) => [x, y * 1.01, z + 0.015]), 0.014, '#3f3a29', 5);
}
