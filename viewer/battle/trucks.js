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
    kit.box(6.1, 0.08, 0.16, c(0.62), at(0.02, s * 0.42, 0.72));                                   // they carry the bumper
    wheels.axles.forEach((x) => { for (const [long, z] of [[0.95, 0.6], [0.7, 0.57], [0.45, 0.54]]) kit.box(long, 0.07, 0.025, DARK, at(x, s * 0.42, z)); });
    kit.box(0.09, 0.12, 0.14, STEEL, at(3.16, s * 0.55, 0.68));
  }
  for (const x of [2.7, 1.2, 0, -1.65, -2.95]) kit.box(0.1, 0.84, 0.12, c(0.55), at(x, 0, 0.72));
  kit.rod(0.045, 0.045, 3.0, STEEL, at(-0.3, 0, 0.5), 8).box(0.7, 0.3, 0.3, c(0.5), at(1.2, 0, 0.62));
  kit.box(0.09, 2.0, 0.2, c(0.8), at(3.1, 0, 0.72)).box(0.03, 0.5, 0.12, c(1.1), at(3.135, 0, 0.72));
  for (const s of [1, -1]) kit.post(0.012, 0.012, 0.42, DARK, at(3.1, s * 0.93, 1.02), 5).add(new THREE.SphereGeometry(0.03, 7, 5), '#d8d3b4', at(3.1, s * 0.93, 1.24));      // width marks
  hook(kit, bed.from - 0.02, 0, 0.72, -1, c(0.8));

  // Bonnet, radiator and its guard.
  const bonnet = (wide, low, mid, high) => [[-wide, low], [wide, low], [wide, mid], [wide * 0.66, high], [-wide * 0.66, high], [-wide, mid]];
  kit.add(along(1.52, bonnet(0.58, 0.8, 1.42, 1.58), 2.92, bonnet(0.45, 0.8, 1.3, 1.44)), m.paint);
  kit.box(1.36, 0.025, 0.02, c(0.7), at(2.22, 0, 1.515, 0, 0.1));
  kit.box(0.07, 0.86, 0.6, c(0.9), at(2.94, 0, 1.08)).box(0.02, 0.72, 0.48, SOOTY, at(2.975, 0, 1.07));
  for (let i = -5; i <= 5; i++) kit.box(0.03, 0.025, 0.5, c(1.12), at(2.99, i * 0.066, 1.07));
  for (const z of [0.86, 1.28]) kit.box(0.035, 0.8, 0.035, c(1.0), at(3.0, 0, z));
  kit.post(0.05, 0.05, 0.05, STEEL, at(2.86, 0, 1.46), 8);
  for (const s of [1, -1]) {
    for (let i = 0; i < 7; i++) kit.box(0.045, 0.02, 0.26, c(0.62), at(1.86 + i * 0.12, s * (0.548 - i * 0.0112), 1.12, 0, 0, -s * 0.093));      // louvres
    kit.box(0.1, 0.03, 0.05, DARK, at(2.0, s * 0.55, 1.38)).box(0.1, 0.03, 0.05, DARK, at(2.6, s * 0.49, 1.31));
    // The wing over the front wheel, and the step below the door.
    kit.handled(() => band(kit, [[2.92, 0.84], [2.72, 1.05], [2.45, 1.13], [1.72, 1.13], [1.5, 0.98], [1.26, 0.66], [0.36, 0.62]], s * 0.81, 0.5, c(0.94), 0.035));
    slab(kit, [[1.62, s * 0.57, 0.8], [2.7, s * 0.5, 0.8], [2.7, s * 0.56, 1.1], [1.62, s * 0.57, 1.1]], 0.02, c(0.7), [0, s, 0]);
    lamp(kit, 2.86, s * 0.72, 1.24, c(0.86), 0.095, 0.28);
    for (let i = 0; i < 4; i++) kit.box(0.7, 0.035, 0.012, DARK, at(0.8, s * (0.65 + i * 0.1), 0.645));
  }

  // The cab.
  const X0 = 0.32, X1 = 1.42, Y = 0.96, belt = 1.56, roof = 2.28;
  kit.box(X1 - X0 + 0.1, 2 * Y - 0.06, 0.06, c(0.6), at((X0 + X1) / 2, 0, 0.86));
  kit.add(loft([[0.84, 0.05], [1.44, 0.05], [1.6, 0]].map(([z, d]) => [[X1 - 0.12, -Y + 0.03, z], [X1 + d, -Y + 0.03, z], [1.62, -0.6, z], [1.62, 0.6, z], [X1 + d, Y - 0.03, z], [X1 - 0.12, Y - 0.03, z]])), c(1.0));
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
  kit.box(0.14, 1.7, 0.16, c(0.7), at(X1 - 0.1, 0, 1.51));
  for (const y of [0.32, 0.45, 0.58]) kit.rod(0.035, 0.035, 0.012, GLASS, at(X1 - 0.18, y, 1.54), 8);
  steering(kit, 1.12, 0.42, 1.61, 0.22);
  seat(kit, 0.87, 0, 1.25, 1.7, LEATHER, 0.5);

  // Behind the cab the spare wheel, upright; beneath the bed tool boxes, petrol and the silencer.
  kit.merge(roadWheel(wheels.r, wheels.w, m._shade(1.1)), at(0.12, 0.42, 1.36, 0, 0, Math.PI / 2));
  kit.box(0.3, 0.7, 0.05, DARK, at(0.12, 0.42, 0.9)).box(0.06, 0.09, 0.8, STEEL, at(0.24, 0.42, 1.3));
  chest(kit, -0.18, 0.84, 0.64, [0.78, 0.36, 0.36], c(0.9), c(1.1));
  chest(kit, -0.36, -0.82, 0.66, [0.46, 0.4, 0.36], c(0.9), c(1.1));
  kit.box(0.46, 0.44, 0.03, DARK, at(0.12, -0.8, 0.64));
  for (const i of [0, 1]) can(kit, 0.02 + i * 0.18, -0.82, 0.655, c(i ? 0.72 : 1.0), Math.PI / 2);
  kit.rod(0.1, 0.1, 0.7, RUST, at(0.75, -0.3, 0.52), 10);
  pipe(kit, [[0.4, -0.3, 0.52], [-0.4, -0.3, 0.55], [-2.6, -0.24, 0.62], [-3.0, -0.6, 0.62]], 0.035, RUST);
  for (const s of [1, -1]) {
    kit.box(0.04, 0.34, 0.3, '#24231f', at(-2.92, s * 0.78, 0.82));                                                         // mud flaps
    kit.box(0.05, 0.1, 0.07, DARK, at(bed.from - 0.02, s * 0.8, 0.98)).box(0.012, 0.07, 0.04, '#7c2a20', at(bed.from - 0.05, s * 0.8, 0.98));
  }

  // The bed: planks on cross beams, boards at the sides, hoops above.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2;
  for (let i = 0; i < 7; i++) kit.handled(() => kit.box(long, 2 * W / 7 - 0.012, 0.045, i % 2 ? PLANK : '#87704a', at(mid, -W + (i + 0.5) * 2 * W / 7, F - 0.022)));
  for (let x = bed.from + 0.15; x < bed.to; x += 0.58) kit.box(0.08, 2 * W, 0.1, c(0.6), at(x, 0, F - 0.095));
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

export function utilityCar(m, kit, panes) {
  const { version, size } = m, c = (k) => m._shade(k), armed = version === 'gun', Y = 0.6;
  // Frame, bumpers and springs.
  for (const s of [1, -1]) {
    kit.box(3.26, 0.06, 0.09, c(0.6), at(0.05, s * 0.27, 0.41));
    for (const x of size.wheels.axles) for (const [long, z] of [[0.7, 0.33], [0.45, 0.31]]) kit.box(long, 0.05, 0.02, DARK, at(x, s * 0.27, z));
    kit.box(0.12, 0.1, 0.1, c(0.75), at(-1.6, s * 0.5, 0.45));
    kit.box(0.1, 0.035, 0.05, STEEL, at(1.7, s * 0.27, 0.46));
  }
  kit.box(0.07, 1.3, 0.13, c(0.85), at(1.69, 0, 0.44)).box(0.3, 0.24, 0.2, c(0.5), at(0.5, 0, 0.36)).rod(0.03, 0.03, 1.5, STEEL, at(-0.3, 0, 0.33), 8);
  hook(kit, -1.56, 0, 0.5, -1, c(0.8));
  // Bonnet and grille: low down the nose is narrow, so that the wheels can turn.
  const bonnet = (wide, low, high) => [[-wide, low], [wide, low], [wide, high - 0.05], [wide * 0.82, high], [-wide * 0.82, high], [-wide, high - 0.05]];
  kit.add(along(0.52, bonnet(0.5, 0.79, 1.0), 1.5, bonnet(0.42, 0.79, 0.93)), m.paint).box(1.0, 0.46, 0.38, c(0.62), at(1.02, 0, 0.62));
  kit.box(0.05, 0.96, 0.5, c(1.05), at(1.52, 0, 0.7)).box(0.012, 0.52, 0.34, SOOTY, at(1.55, 0, 0.7));
  for (let i = -3; i <= 3; i++) kit.box(0.02, 0.032, 0.36, c(1.05), at(1.556, i * 0.074, 0.7));
  for (const s of [1, -1]) {
    kit.rod(0.085, 0.085, 0.03, c(0.8), at(1.555, s * 0.375, 0.76), 14).rod(0.072, 0.072, 0.014, '#d8d3b4', at(1.575, s * 0.375, 0.76), 14);
    kit.box(0.02, 0.03, 0.06, STEEL, at(1.15, s * 0.465, 0.9, 0, 0, -s * 0.08));
    // Flat wings, and the sides with their low way in.
    kit.handled(() => band(kit, [[1.62, 0.74], [1.5, 0.84], [0.68, 0.84], [0.56, 0.7], [0.5, 0.47]], s * 0.63, 0.34, c(0.94), 0.028));
    const side = (points, k) => kit.add(prism(points, s > 0 ? Y - 0.02 : -Y - 0.02, s > 0 ? Y + 0.02 : -Y + 0.02), c(k));
    side([[0.32, 0.42], [0.55, 0.42], [0.55, 1.0], [0.38, 1.0], [0.32, 0.86]], 1.04);
    side([[-0.42, 0.42], [0.32, 0.42], [0.32, 0.6], [-0.36, 0.6]], 1.04);
    side([[-0.62, 0.42], [-0.42, 0.42], [-0.36, 0.6], [-0.5, 0.88], [-0.62, 0.94]], 1.04);
    side([[-1.5, 0.78], [-0.62, 0.78], [-0.62, 0.94], [-1.5, 0.94]], 1.04);
    side([[-1.5, 0.48], [-1.44, 0.48], [-1.44, 0.78], [-1.5, 0.78]], 1.0);
    kit.handled(() => band(kit, [[-0.62, 0.47], [-0.72, 0.76], [-0.8, 0.8], [-1.44, 0.8], [-1.56, 0.66]], s * 0.69, 0.22, c(0.92), 0.028));
    kit.box(0.88, 0.05, 0.03, c(1.15), at(-1.06, s * Y, 0.95));
    kit.box(0.035, 0.07, 0.05, DARK, at(-1.53, s * 0.5, 0.62)).box(0.01, 0.05, 0.03, '#7c2a20', at(-1.553, s * 0.5, 0.62));
    kit.box(0.42, 0.05, 0.02, STEEL, at(-0.02, s * (Y + 0.02), 0.44));
  }
  kit.handled(() => kit.box(2.04, 2 * Y - 0.05, 0.035, c(0.7), at(-0.46, 0, 0.44)));
  for (const s of [1, -1]) kit.box(0.84, 0.17, 0.34, c(0.8), at(-1.06, s * 0.5, 0.62));                 // inside: the wheel boxes
  kit.box(0.035, 2 * Y, 0.5, m.paint, at(-1.5, 0, 0.7)).box(0.05, 2 * Y - 0.06, 0.03, c(1.15), at(-1.5, 0, 0.95));
  // The dash, the wheel, the levers and the seats.
  kit.box(0.05, 2 * Y - 0.04, 0.2, c(0.9), at(0.42, 0, 0.9)).box(0.05, 2 * Y - 0.04, 0.4, c(0.7), at(0.52, 0, 0.62));
  for (const y of [-0.1, 0.02, 0.14]) kit.rod(0.034, 0.034, 0.012, GLASS, at(0.39, y, 0.91), 8);
  steering(kit, 0.28, 0.31, 1.16, 0.17, 0.2);
  for (const y of [0, 0.07]) pipe(kit, [[0.24, y, 0.46], [0.16, y, 0.8]], 0.011, STEEL).add(new THREE.SphereGeometry(0.022, 6, 5), DARK, at(0.16, y, 0.82));
  for (const s of [1, -1]) seat(kit, 0.07, s * 0.31, 0.78, 0.42, CANVAS, 0.42);
  if (armed) {
    chest(kit, -1.2, 0.455, 0.79, [0.42, 0.22, 0.24], '#4d5338', '#565d40'); chest(kit, -1.2, -0.455, 0.79, [0.42, 0.22, 0.24], '#4d5338', '#565d40');
  } else {
    seat(kit, -0.75, 0, 0.8, 0.8, CANVAS, 0.42);
    kit.cloth(() => kit.rod(0.06, 0.06, 1.1, '#6b6446', at(-1.42, 0, 1.0, 0, 0, Math.PI / 2), 8));                               // the hood, folded
  }
  // The windscreen: up, or lying on the bonnet where a gun fires over it.
  const base = [0.5, 1.02], frame = (u) => (armed ? [base[0] + 0.06 + u * 0.58, base[1] + 0.03 - u * 0.03] : [base[0] - u * 0.1, base[1] + u * 0.58]);
  const [x0, z0] = frame(0), [x1, z1] = frame(1), on = (y, u) => { const [x, z] = frame(u); return [x, y, z]; };
  pipe(kit, [on(-0.56, 0), on(-0.56, 0.93), on(-0.5, 1), on(0.5, 1), on(0.56, 0.93), on(0.56, 0), on(-0.56, 0)], 0.02, m.paint);
  pipe(kit, [on(0, 0), on(0, 1)], 0.014, m.paint);
  slab(panes, [[x0, -0.55, z0], [x0, 0.55, z0], [x1, 0.55, z1], [x1, -0.55, z1]], 0.006, GLASS, armed ? [0, 0, 1] : [1, 0, 0]);
  for (const s of [1, -1]) kit.box(0.07, 0.05, 0.05, DARK, at(base[0], s * 0.56, 1.01));
  // Behind: the spare wheel and a can, each on its bracket; along the side a spade.
  kit.merge(roadWheel(0.35, 0.16, m._shade(1.1)), at(-1.62, -0.22, 0.77, 0, 0, Math.PI / 2));
  can(kit, -1.61, 0.36, 0.56, c(0.78), Math.PI / 2);
  kit.box(0.2, 0.38, 0.03, DARK, at(-1.6, 0.36, 0.55)).box(0.17, 0.4, 0.03, LEATHER, at(-1.61, 0.36, 0.78));
  kit.rod(0.016, 0.016, 0.7, WOOD, at(0.0, Y + 0.05, 0.53), 6).box(0.2, 0.025, 0.14, STEEL, at(0.42, Y + 0.05, 0.53));
  pipe(kit, [[0.4, -0.24, 0.3], [-1.2, -0.24, 0.3], [-1.55, -0.42, 0.32]], 0.024, RUST);
  if (armed) {
    // The post, braced to the floor, with the infantry's machine gun in a fork.
    const { x, z } = size.post, low = z - 0.12;
    kit.post(0.045, 0.034, low - 0.46, c(0.8), at(x, 0, (low + 0.46) / 2), 10).post(0.12, 0.12, 0.03, STEEL, at(x, 0, 0.475), 10);
    for (const a of [0.7, -0.7, Math.PI]) pipe(kit, [[x, 0, 1.0], [x + 0.36 * Math.cos(a), 0.36 * Math.sin(a), 0.47]], 0.016, STEEL);
    for (const s of [1, -1]) kit.box(0.05, 0.014, 0.13, STEEL, at(x, s * 0.04, low + 0.05));
    kit.box(0.07, 0.09, 0.02, STEEL, at(x, 0, low));
    kit.merge(partsOf(m.side).mg, at(x - 0.12, 0, z - 0.05));
    kit.box(0.17, 0.09, 0.13, '#4d5338', at(x + 0.02, 0.1, z - 0.09));
  }
  m._number(m.frame, 0.36, at(-1.05, Y + 0.022, 0.865), at(-1.05, -Y - 0.022, 0.865));
}
