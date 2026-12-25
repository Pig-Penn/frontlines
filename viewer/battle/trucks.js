// The bodies of the utility truck and the utility car (vehicles.js). Each function
// adds to `kit`, in metres with z up from the ground; glass goes into `panes`.

import * as THREE from '../vendor/three.module.min.js';
import { at, loft } from './shapes.js';
import { partsOf } from './men.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, RUST, SOOTY, along, band, can, chest, cloth, lamp, pipe, prism, roadWheel, seat, slab, steering } from './coachwork.js';

export const mirror = (kit, x, s, y, z) => {
  pipe(kit, [[x, s * (y - 0.14), z - 0.24], [x + 0.03, s * y, z - 0.12], [x + 0.03, s * y, z]], 0.012, DARK, 5);
  kit.box(0.025, 0.1, 0.17, DARK, at(x + 0.03, s * y, z + 0.06)).box(0.006, 0.08, 0.15, GLASS, at(x + 0.015, s * y, z + 0.06));
};

export function truck(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), F = bed.floor, W = bed.wide / 2;
  // The frame: two rails, what crosses them, springs and the shaft to the rear axles.
  for (const s of [1, -1]) {
    kit.box(6.2, 0.08, 0.16, c(0.62), at(-0.03, s * 0.42, 0.72));                                   // they carry the bumper
    kit.box(bed.to - bed.from, 0.09, F - 0.94, c(0.55), at((bed.to + bed.from) / 2, s * 0.42, (F + 0.66) / 2));                    // and the bed
    wheels.axles.forEach((x) => { for (const [long, z] of [[0.95, 0.6], [0.7, 0.57], [0.45, 0.54]]) kit.box(long, 0.07, 0.025, DARK, at(x, s * 0.42, z)); });
    kit.box(0.09, 0.12, 0.14, STEEL, at(3.16, s * 0.55, 0.68));
  }
  for (const x of [2.7, 1.2, 0, -1.65, -2.95]) kit.box(0.1, 0.84, 0.12, c(0.55), at(x, 0, 0.72));
  kit.rod(0.045, 0.045, 3.0, STEEL, at(-0.3, 0, 0.5), 8).box(0.7, 0.3, 0.3, c(0.5), at(1.2, 0, 0.62));
  kit.box(0.1, 2.1, 0.25, c(0.82), at(3.1, 0, 0.73)).box(0.03, 2.1, 0.035, c(1.12), at(3.15, 0, 0.84)).box(1.2, 0.66, 0.34, c(0.5), at(2.2, 0, 0.9));
  hook(kit, bed.from - 0.02, 0, 0.72, -1, c(0.8));

  // Bonnet, radiator and its guard.
  const bonnet = (wide, low, mid, high) => [[-wide, low], [wide, low], [wide, mid], [wide * 0.66, high], [-wide * 0.66, high], [-wide, mid]];
  kit.add(along(1.52, bonnet(0.64, 1.0, 1.47, 1.63), 2.92, bonnet(0.57, 1.0, 1.41, 1.55)), m.paint);
  kit.box(1.36, 0.025, 0.02, c(0.7), at(2.22, 0, 1.592, 0, 0.057));
  kit.box(0.08, 1.14, 0.74, c(0.95), at(2.94, 0, 1.15)).box(0.02, 0.94, 0.56, SOOTY, at(2.98, 0, 1.14));
  for (let i = -5; i <= 5; i++) kit.box(0.045, 0.034, 0.58, c(1.12), at(3.0, i * 0.084, 1.14));
  for (const z of [0.85, 1.43]) kit.box(0.06, 1.06, 0.05, c(1.05), at(3.0, 0, z));
  kit.post(0.05, 0.05, 0.05, STEEL, at(2.78, 0, 1.57), 8);
  for (const s of [1, -1]) {
    for (let i = 0; i < 7; i++) kit.box(0.045, 0.02, 0.26, c(0.62), at(1.86 + i * 0.12, s * (0.625 - i * 0.006), 1.3, 0, 0, -s * 0.05));      // louvres
    kit.box(0.1, 0.03, 0.05, DARK, at(1.72, s * 0.63, 1.41)).box(0.1, 0.03, 0.05, DARK, at(2.76, s * 0.578, 1.36));
    // The wing over the front wheel with its rolled edge, and the step below the door.
    const wing = [[2.97, 0.88], [2.82, 1.08], [2.52, 1.17], [1.62, 1.17], [1.42, 1.02], [1.2, 0.68], [0.36, 0.62]];
    kit.handled(() => { band(kit, wing.slice(0, 5), s * 0.81, 0.52, c(0.94), 0.035); band(kit, wing.slice(4), s * 0.86, 0.42, c(0.94), 0.035); });
    kit.handled(() => pipe(kit, wing.map(([x, z]) => [x, s * 1.06, z]), 0.028, c(1.1)));
    slab(kit, [[1.62, s * 0.47, 0.8], [2.8, s * 0.47, 0.8], [2.8, s * 0.56, 1.15], [1.62, s * 0.6, 1.15]], 0.02, c(0.7), [0, s, 0]);
    lamp(kit, 2.76, s * 0.82, 1.3, c(0.86), 0.12, 0.12);
    for (let i = 0; i < 4; i++) kit.box(0.7, 0.035, 0.012, DARK, at(0.8, s * (0.65 + i * 0.1), 0.645));
  }

  // The cab.
  const X0 = 0.32, X1 = 1.42, Y = 0.96, belt = 1.56, roof = 2.28;
  kit.box(X1 - X0 + 0.1, 2 * Y - 0.06, 0.06, c(0.6), at((X0 + X1) / 2, 0, 0.86));
  kit.add(loft([[0.84, 0.05], [1.44, 0.05], [1.6, 0]].map(([z, d]) => [[X1 - 0.12, -Y + 0.03, z], [X1 + d, -Y + 0.03, z], [1.62, -0.66, z], [1.62, 0.66, z], [X1 + d, Y - 0.03, z], [X1 - 0.12, Y - 0.03, z]])), c(1.0));
  for (const s of [1, -1]) {
    kit.box(X1 - X0 - 0.06, 0.05, belt - 0.84, c(1.06), at((X0 + X1) / 2 - 0.03, s * Y, (belt + 0.84) / 2));                 // the door
    kit.box(0.014, 0.056, belt - 0.88, DARK, at(X1 - 0.1, s * Y, (belt + 0.84) / 2)).box(0.014, 0.056, belt - 0.88, DARK, at(X0 + 0.12, s * Y, (belt + 0.84) / 2));
    kit.box(0.13, 0.03, 0.03, STEEL, at(X0 + 0.24, s * (Y + 0.035), belt - 0.12));
    for (const z of [1.0, 1.42]) kit.box(0.09, 0.02, 0.05, c(0.75), at(X1 - 0.13, s * (Y + 0.03), z));
    pipe(kit, [[X1 + 0.02, s * (Y - 0.03), belt], [X1 - 0.1, s * (Y - 0.05), roof]], 0.034, m.paint);
    kit.box(0.09, 0.05, roof - belt, m.paint, at(X0 + 0.04, s * (Y - 0.02), (roof + belt) / 2));
    kit.box(0.05, 0.05, roof - belt, c(0.9), at(X1 - 0.24, s * (Y - 0.02), (roof + belt) / 2));                               // the quarter light's post
    mirror(kit, X1 - 0.02, s, 1.045, 1.8);
  }
  kit.box(0.05, 2 * Y - 0.04, 0.8, m.paint, at(X0, 0, 1.24)).box(0.05, 2 * Y - 0.04, 0.2, m.paint, at(X0, 0, 2.16));
  for (const y of [-0.68, 0, 0.68]) kit.box(0.05, y ? 0.5 : 0.24, 0.48, m.paint, at(X0, y, 1.84));
  kit.add(loft([[2.24, 0], [2.3, 0], [2.37, 0.12]].map(([z, d]) => [[X0 - 0.05 + d, -Y - 0.02 + d, z], [X1 - 0.02 - d, -Y - 0.02 + d, z], [X1 - 0.02 - d, Y + 0.02 - d, z], [X0 - 0.05 + d, Y + 0.02 - d, z]])), c(1.05));
  // The windscreen, in two halves, and wipers.
  const screen = (z) => X1 + 0.02 - (z - belt) * 0.19;
  for (const z of [1.62, 2.22]) kit.box(0.05, 2 * Y - 0.1, 0.05, m.paint, at(screen(z), 0, z));
  kit.box(0.05, 0.05, 0.62, m.paint, at(screen(1.92), 0, 1.92, 0, -0.19));
  for (const s of [1, -1]) {
    slab(panes, [[screen(1.63), s * 0.03, 1.63], [screen(1.63), s * 0.88, 1.63], [screen(2.2), s * 0.88, 2.2], [screen(2.2), s * 0.03, 2.2]], 0.008, GLASS, [1, 0, 0]);
    pipe(kit, [[screen(2.18) + 0.03, s * 0.5, 2.18], [screen(1.75) + 0.03, s * 0.34, 1.75]], 0.008, DARK, 4);
  }
  kit.box(0.22, 1.8, 0.03, c(1.0), at(X1 + 0.05, 0, 2.245, 0, 0.2));                                      // a peak over it
  kit.box(0.14, 1.7, 0.16, c(0.7), at(X1 - 0.1, 0, 1.51));
  for (const y of [0.32, 0.45, 0.58]) kit.rod(0.035, 0.035, 0.012, GLASS, at(X1 - 0.18, y, 1.54), 8);
  steering(kit, 1.12, 0.42, 1.61, 0.22);
  seat(kit, 0.87, 0, 1.25, 1.7, LEATHER, 0.5);

  // Behind the cab the spare wheel, upright; beneath the bed tool boxes, petrol and the silencer.
  kit.merge(roadWheel(wheels.r, wheels.w, m._shade(1.1)), at(0.12, 0.42, 0.92 + wheels.r, 0, 0, Math.PI / 2));
  kit.box(0.3, 0.7, 0.05, DARK, at(0.12, 0.42, 0.9)).box(0.06, 0.09, 0.8, STEEL, at(0.24, 0.42, 1.3));
  chest(kit, -0.18, 0.84, 0.64, [0.78, 0.36, 0.36], c(0.9), c(1.1));
  chest(kit, -0.36, -0.82, 0.66, [0.46, 0.4, 0.36], c(0.9), c(1.1));
  kit.box(0.46, 0.44, 0.03, DARK, at(0.12, -0.8, 0.64));
  for (const i of [0, 1]) can(kit, 0.02 + i * 0.18, -0.82, 0.655, c(i ? 0.72 : 1.0), Math.PI / 2);
  kit.rod(0.1, 0.1, 0.7, RUST, at(0.75, -0.3, 0.52), 10);
  pipe(kit, [[0.4, -0.3, 0.52], [-0.4, -0.3, 0.55], [-2.6, -0.24, 0.62], [-3.0, -0.6, 0.62]], 0.035, RUST);
  for (const s of [1, -1]) {
    kit.box(0.04, 0.5, 0.46, '#24231f', at(-2.87, s * 0.78, F - 0.33));                                                         // mud flaps
    kit.box(0.05, 0.1, 0.07, DARK, at(bed.from - 0.02, s * 0.8, F - 0.1)).box(0.012, 0.07, 0.04, '#7c2a20', at(bed.from - 0.05, s * 0.8, F - 0.1));
    if (bed.flat) continue;
    // The tail board hangs on two chains, and hooks hold it shut.
    pipe(kit, [[bed.from + 0.24, s * (W - 0.03), F + 0.4], [bed.from + 0.02, s * (W - 0.06), F + 0.22]], 0.011, DARK, 4).box(0.05, 0.05, 0.1, STEEL, at(bed.from - 0.035, s * (W - 0.05), F + 0.36));
  }

  // The bed: planks on cross beams, boards at the sides, hoops above.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2;
  for (let i = 0; i < 7; i++) kit.handled(() => kit.box(long, 2 * W / 7 - 0.012, 0.045, i % 2 ? PLANK : '#87704a', at(mid, -W + (i + 0.5) * 2 * W / 7, F - 0.022)));
  kit.box(0.06, 2 * W - 0.1, 0.1, c(0.6), at(bed.from + 0.02, 0, F - 0.095));
  for (let x = bed.from + 0.15; x < bed.to; x += 0.58) kit.box(0.08, 2 * W, 0.1, c(0.6), at(x, 0, F - 0.095));
  if (bed.flat) {                                                           // the boards let down, for a gun that turns on it (flak.js)
    for (const s of [1, -1]) {
      kit.box(long, 0.05, 0.1, c(0.85), at(mid, s * W, F - 0.02));
      for (const z of [0.14, 0.35]) kit.box(long - 0.06, 0.03, 0.19, z > 0.2 ? c(1.08) : m.paint, at(mid, s * (W + 0.045), F - z));
      for (let i = 0; i < 4; i++) kit.box(0.07, 0.04, 0.44, c(0.78), at(bed.from + 0.25 + i * (long - 0.5) / 3, s * (W + 0.045), F - 0.24)).box(0.1, 0.09, 0.04, STEEL, at(bed.from + 0.25 + i * (long - 0.5) / 3, s * (W + 0.02), F - 0.01));
    }
    kit.box(0.035, 2 * W - 0.02, 0.24, c(0.95), at(bed.to, 0, F + 0.12));
    m._number(m.frame, 0.56, at((X0 + X1) / 2 - 0.02, Y + 0.028, 1.2), at((X0 + X1) / 2 - 0.02, -Y - 0.028, 1.2));
    return;
  }
  const boards = (z0) => [0.1, 0.32].map((z) => z0 + z);
  for (const s of [1, -1]) {
    kit.box(long, 0.05, 0.1, c(0.85), at(mid, s * W, F - 0.02));
    for (const z of boards(F)) kit.box(long - 0.06, 0.035, 0.19, z > F + 0.2 ? c(1.08) : m.paint, at(mid, s * W, z));
    for (let i = 0; i < 5; i++) kit.box(0.07, 0.05, 0.5, c(0.78), at(bed.from + 0.1 + i * (long - 0.2) / 4, s * (W + 0.012), F + 0.2));
  }
  for (const [x, k] of [[bed.to, 0.95], [bed.from, 1.02]]) {
    for (const z of boards(F)) kit.box(0.035, 2 * W - 0.02, 0.19, c(k), at(x, 0, z));
    for (const y of [-0.9, 0, 0.9]) kit.box(0.05, 0.07, 0.46, c(0.78), at(x + (x < 0 ? -0.012 : 0.012), y, F + 0.19));
  }
  const top = size.height - 0.03, arch = [[W, F + 0.4], [W, 2.32], [W * 0.95, 2.52], [W * 0.78, 2.67], [W * 0.42, top - 0.025], [0, top]];
  const hoop = (x, out = 0, sag = 0) => [...arch.map(([y, z]) => [x, y + out - sag * 0.6, z + (z > 2 ? out - sag : 0)]), ...arch.slice(0, -1).reverse().map(([y, z]) => [x, -y - out + sag * 0.6, z + (z > 2 ? out - sag : 0)])];
  const bows = Array.from({ length: 5 }, (_, i) => bed.from + 0.08 + i * (long - 0.16) / 4);
  for (const x of bows) pipe(kit, hoop(x), 0.02, STEEL, 6);
  if (version === 'covered') {
    const rows = bows.flatMap((x, i) => (i + 1 < bows.length ? [hoop(x, 0.03), hoop(x + (bows[1] - bows[0]) * 0.35, 0.03, 0.035), hoop(x + (bows[1] - bows[0]) * 0.7, 0.03, 0.035)] : [hoop(x, 0.03)]));
    cloth(kit, rows, CANVAS);
    for (const s of [1, -1]) {                                              // lashed down over the boards
      for (let i = 0; i < 9; i++) pipe(kit, [[bed.from + 0.15 + i * 0.33, s * (W + 0.056), F + 0.46], [bed.from + 0.15 + i * 0.33, s * (W + 0.046), F + 0.02]], 0.008, '#4c4632', 4);
      kit.cloth(() => kit.box(long - 0.12, 0.012, 0.05, '#665f43', at(mid, s * (W + 0.046), F + 0.45)));
    }
    cloth(kit, [hoop(bows[4], 0.03), hoop(bows[4], 0.03).map(([x, y]) => [x, y * 0.98, F + 0.36])], CANVAS);                       // shut in front, rolled up behind
    kit.cloth(() => kit.rod(0.075, 0.075, 2 * W * 0.8, '#6b6446', at(bows[0] - 0.05, 0, 2.63, 0, 0, Math.PI / 2), 9));
    for (const y of [-0.5, 0.5]) kit.box(0.17, 0.035, 0.17, LEATHER, at(bows[0] - 0.05, y, 2.63));
  } else {
    // A bench along each side, and what it has loaded.
    for (const s of [1, -1]) {
      for (const y of [0.72, 0.9]) kit.handled(() => kit.box(2.2, 0.15, 0.035, WOOD, at(-1.92, s * y, F + 0.42)));
      for (const x of [-2.9, -1.95, -0.95]) kit.box(0.05, 0.3, 0.4, DARK, at(x, s * 0.81, F + 0.2));
    }
    crate(kit, -0.5, 0.5, F, 0.7, 0.6, 0.45, 0.05); crate(kit, -0.5, -0.42, F, 0.66, 0.8, 0.5, -0.04); crate(kit, -0.5, 0.45, F + 0.47, 0.55, 0.45, 0.32, 0.16);
    chest(kit, -1.35, -0.1, F, [0.7, 0.34, 0.26], '#4d5338', '#565d40'); chest(kit, -1.9, 0.12, F, [0.7, 0.34, 0.26], '#4d5338', '#565d40');
    kit.cloth(() => kit.rod(0.14, 0.14, 1.1, CANVAS, at(-2.55, -0.05, F + 0.14, 0, 0, 1.5), 10));
  }
  m._number(m.frame, 0.56, at((X0 + X1) / 2 - 0.02, Y + 0.028, 1.2), at((X0 + X1) / 2 - 0.02, -Y - 0.028, 1.2));
}

/** A crate of planks, its foot at z. */
export function crate(kit, x, y, z, long, wide, high, turn) {
  const on = (dx, dy, dz) => at(x, y, z, 0, 0, turn).multiply(at(dx, dy, dz));
  kit.box(long, wide, high, '#8a7148', on(0, 0, high / 2));
  for (const e of [1, -1]) {
    for (const h of [0.12, 0.88]) kit.box(long + 0.03, 0.02, 0.07, WOOD, on(0, e * (wide / 2 + 0.008), high * h)).box(0.02, wide + 0.03, 0.07, WOOD, on(e * (long / 2 + 0.008), 0, high * h));
    kit.box(0.07, wide + 0.02, 0.02, WOOD, on(e * long * 0.32, 0, high + 0.008));
  }
}

/** Rails, springs, shaft and exhaust. */
function rolling(m, kit, c, nose, tail) {
  const long = nose - tail, mid = (nose + tail) / 2;
  for (const s of [1, -1]) {
    kit.box(long, 0.06, 0.09, c(0.6), at(mid, s * 0.27, 0.42));
    for (const x of m.size.wheels.axles) for (const [l, z] of [[0.7, 0.36], [0.45, 0.335]]) kit.box(l, 0.05, 0.03, DARK, at(x, s * 0.27, z));
  }
  for (const x of [nose - 0.1, 0.35, tail + 0.1]) kit.box(0.08, 0.6, 0.07, c(0.55), at(x, 0, 0.42));
  kit.box(0.3, 0.24, 0.18, c(0.5), at(0.35, 0, 0.36)).rod(0.03, 0.03, 0.2 - tail, STEEL, at(tail / 2 + 0.2, 0, 0.36), 8);
  pipe(kit, [[0.3, -0.18, 0.34], [tail + 0.5, -0.18, 0.34], [tail + 0.02, -0.4, 0.36]], 0.024, RUST);
  hook(kit, m.size.hook[0] + 0.05, 0, m.size.hook[1], -1, c(0.8));
}
/** Side plates: outlines [x, z] on both sides, their outer face at Y. */
const sides = (kit, Y, color, list) => { for (const s of [1, -1]) for (const points of list) kit.add(prism(points, s > 0 ? Y - 0.035 : -Y, s > 0 ? Y : -Y + 0.035), color); };
/** The rounded edge of the sides, along points [x, z]. */
const edge = (kit, Y, color, line) => { for (const s of [1, -1]) kit.handled(() => pipe(kit, line.map(([x, z]) => [x, s * (Y - 0.02), z]), 0.02, color)); };
const across = (kit, x, Y, z, color) => kit.handled(() => pipe(kit, [[x, 0.02 - Y, z], [x, Y - 0.02, z]], 0.02, color));
/** A windscreen of two flat panes in a frame, upright on z0 at x0, leaning back. */
function screen(m, kit, panes, x0, z0, wide, high, lean) {
  const on = (y, u) => [x0 - u * lean, y, z0 + u * high];
  pipe(kit, [on(-wide, 0), on(-wide, 1), on(wide, 1), on(wide, 0), on(-wide, 0)], 0.024, m.paint);
  kit.box(0.045, 0.05, high, m.paint, at(x0 - lean / 2, 0, z0 + high / 2, 0, -Math.atan(lean / high)));
  for (const s of [1, -1]) slab(panes, [on(s * 0.03, 0.02), on(s * (wide - 0.02), 0.02), on(s * (wide - 0.02), 0.98), on(s * 0.03, 0.98)], 0.006, GLASS, [1, 0, 0]);
}
/** The post with the infantry's machine gun, braced to the floor. */
function gunPost(m, kit, c, floor) {
  const { x, z } = m.size.post, low = z - 0.12;
  kit.post(0.045, 0.034, low - floor, c(0.8), at(x, 0, (low + floor) / 2), 10).post(0.12, 0.12, 0.03, STEEL, at(x, 0, floor + 0.015), 10);
  for (const a of [0.7, -0.7, Math.PI]) pipe(kit, [[x, 0, floor + 0.52], [x + 0.36 * Math.cos(a), 0.36 * Math.sin(a), floor + 0.01]], 0.016, STEEL);
  for (const s of [1, -1]) kit.box(0.05, 0.014, 0.13, STEEL, at(x, s * 0.04, low + 0.05));
  kit.box(0.07, 0.09, 0.02, STEEL, at(x, 0, low)); kit.merge(partsOf(m.side).mg, at(x - 0.12, 0, z - 0.05)); kit.box(0.17, 0.09, 0.13, '#4d5338', at(x + 0.02, 0.1, z - 0.09));
}
/** A lamp let into a square block. */
function eye(kit, c, x, y, z) { kit.part('lamp').box(0.1, 0.24, 0.24, c(0.95), at(x, y, z)).rod(0.09, 0.09, 0.03, c(0.7), at(x + 0.05, y, z), 14).rod(0.078, 0.078, 0.014, '#d8d3b4', at(x + 0.067, y, z), 14).part(); }
const tailLamps = (kit, x, y, z) => { for (const s of [1, -1]) kit.box(0.05, 0.08, 0.06, DARK, at(x, s * y, z)).box(0.012, 0.055, 0.035, '#7c2a20', at(x - 0.028, s * y, z)); };
const spare = (m, kit, x, y, z) => kit.merge(roadWheel(m.size.wheels.r, m.size.wheels.w, m._shade(1.1)), at(x, y, z, 0, 0, Math.PI / 2));
function rolledHood(kit, x, z) {
  kit.part('cloth').cloth(() => kit.rod(0.08, 0.08, 1.5, CANVAS, at(x, 0, z, 0, 0, Math.PI / 2), 9)); for (const y of [-0.5, 0.5]) kit.box(0.18, 0.035, 0.18, LEATHER, at(x, y, z)); kit.part();
}
function levers(kit, x, floor) { for (const y of [0, 0.07]) pipe(kit, [[x, y, floor], [x - 0.08, y, floor + 0.34]], 0.011, STEEL).add(new THREE.SphereGeometry(0.022, 6, 5), DARK, at(x - 0.08, y, floor + 0.36)); }
function canOnTail(kit, c, T, y, z) { can(kit, T - 0.09, y, z, c(0.78), Math.PI / 2); kit.box(0.2, 0.38, 0.03, DARK, at(T - 0.08, y, z - 0.012)).box(0.18, 0.37, 0.03, LEATHER, at(T - 0.09, y, z + 0.2)); }

/** The utility car: a flat face with the spare wheel on it, the men over the front wheels, the engine between them. */
export function utilityCar(m, kit, panes) {
  const armed = m.version === 'gun', c = (k) => m._shade(k), Y = 0.86, B = 1.24, D = 1.06, floor = 0.62, N = 1.44, T = -1.6, top = 0.88;
  rolling(m, kit, c, N, T);
  sides(kit, Y, c(1.05), [
    [[0.98, top], [N, top], [N, B], [1.14, B], [0.98, 1.0]], [[1.4, 0.56], [N, 0.56], [N, top], [1.36, top]], [[0.16, top], [0.98, top], [0.98, 1.0], [0.16, 1.0]],
    [[0.02, 0.5], [0.44, 0.5], [0.6, top], [0.02, top]], [[0.02, top], [0.16, top], [0.16, 1.0], [0.1, D], [0.02, D]],
    [[-0.56, 0.5], [0.02, 0.5], [0.02, D], [-0.7, D], [-0.7, top]], [[T, top], [-0.7, top], [-0.7, D], [T, D]], [[T, 0.56], [-1.56, 0.56], [-1.46, top], [T, top]]]);
  edge(kit, Y, c(1.16), [[N - 0.02, B], [1.14, B], [0.98, 1.0], [0.16, 1.0], [0.1, D], [T + 0.02, D]]);
  for (const s of [1, -1]) {
    for (const x of [0.98, -1.08]) kit.box(0.92, 0.34, 0.04, c(0.7), at(x, s * 0.66, top)).box(0.92, 0.02, 0.32, c(0.7), at(x, s * (x > 0 ? 0.475 : 0.5), 0.74));
    kit.box(0.34, 0.08, 0.03, DARK, at(0.24, s * (Y + 0.02), 0.53));                                           // a step
    kit.box(0.46, 0.02, 0.24, c(0.95), at(-0.28, s * (Y + 0.004), 0.78)); for (let i = 0; i < 5; i++) kit.box(0.4, 0.03, 0.02, c(1.12), at(-0.28, s * (Y + 0.016), 0.69 + i * 0.044, s * 0.5));          // the engine breathes here
  }
  // The face: flat and upright, two lamps, the spare wheel hung on it.
  kit.box(0.05, 2 * Y, B - 0.52, c(1.1), at(N - 0.02, 0, (B + 0.52) / 2)); across(kit, N - 0.02, Y, B, c(1.16));
  spare(m, kit, N + 0.11, 0, 0.9); kit.box(0.08, 0.14, 0.14, STEEL, at(N + 0.02, 0, 0.9));
  for (const s of [1, -1]) { eye(kit, c, N + 0.03, s * 0.64, 0.98); kit.box(0.14, 0.08, 0.1, STEEL, at(N + 0.04, s * 0.27, 0.45)); for (let i = 0; i < 3; i++) kit.box(0.03, 0.26, 0.02, c(1.16), at(N + 0.014, s * 0.64, 0.66 + i * 0.055, 0, 0.5)); }
  kit.box(0.07, 1.66, 0.14, c(0.82), at(N + 0.11, 0, 0.45));
  // Inside: a floor over the wheels, the engine's box between the men.
  kit.handled(() => kit.box(N - T - 0.06, 0.96, 0.035, c(0.7), at((N + T) / 2, 0, floor - 0.02))); kit.box(1.16, 2 * Y - 0.06, 0.035, c(0.7), at(-0.04, 0, floor - 0.02));
  kit.box(0.04, 2 * Y - 0.04, D - 0.56, m.paint, at(T + 0.02, 0, (D + 0.56) / 2)); across(kit, T + 0.02, Y, D, c(1.16));
  kit.box(0.1, 2 * Y - 0.08, 0.14, c(0.85), at(N - 0.08, 0, 1.15)); for (const y of [0.2, 0.32, 0.44]) kit.rod(0.034, 0.034, 0.012, GLASS, at(N - 0.135, y, 1.16), 8);
  steering(kit, 0.92, 0.33, 1.31, 0.17, 0.2); pipe(kit, [[1.1, 0.33, 1.11], [N - 0.1, 0.33, 1.13]], 0.02, STEEL); levers(kit, 0.98, floor);
  for (const s of [1, -1]) seat(kit, 0.69, s * 0.32, 0.93, 0.4, CANVAS, 0.42);
  kit.box(0.44, 0.2, 0.3, c(0.6), at(0.62, 0, floor + 0.145));
  if (armed) { for (const s of [1, -1]) chest(kit, -1.12, s * 0.69, 0.898, [0.46, 0.24, 0.24], '#4d5338', '#565d40'); gunPost(m, kit, c, floor); } else {
    seat(kit, -0.35, 0, 0.94, 1.1, CANVAS, 0.42); crate(kit, -1.02, 0.22, floor, 0.5, 0.56, 0.36, 0); chest(kit, -1.02, -0.32, floor - 0.005, [0.6, 0.3, 0.26], '#4d5338', '#565d40');
    rolledHood(kit, T + 0.12, D + 0.06); screen(m, kit, panes, N - 0.03, B + 0.02, 0.78, 0.48, 0.06);
  }
  canOnTail(kit, c, T, 0.5, 0.62);
  tailLamps(kit, T - 0.02, 0.78, 0.66);
  m._number(m.frame, 0.4, at(-1.12, Y - 0.018, 0.965), at(-1.12, 0.018 - Y, 0.965));
}
