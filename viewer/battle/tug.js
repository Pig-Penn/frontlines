// The gun tractor of the second faction (vehicles.js), a half-track (halftrack.js) without armour: a
// canvas roof over the driver and the men of the gun, behind them racks of shells and a small crane.

import * as THREE from '../vendor/three.module.min.js';
import { at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { CANVAS, LEATHER, PLANK, chest, cloth, pipe } from './coachwork.js';
import { FLOOR, REAR, SHELF, SIDE, chassis, sides, wall } from './halftrack.js';
import { crate } from './trucks.js';
import { rivets } from './riveted.js';
import { round } from './crew.js';

const CAB = -1.12, HEAD = 2.3, SILL = 1.42, STRAP = '#4d4732';

/** The roof on four hoops, drawn in under straps, open at the sides and shut behind. */
function roof(kit) {
  const hoop = (x, up = 0, out = 0) => [[SIDE + 0.01 + out, HEAD - 0.16], [SIDE + 0.01 + out, HEAD - 0.06], [0.8, HEAD + 0.02], [0.45, HEAD + 0.08], [0, HEAD + 0.1], [-0.45, HEAD + 0.08], [-0.8, HEAD + 0.02], [-SIDE - 0.01 - out, HEAD - 0.06], [-SIDE - 0.01 - out, HEAD - 0.16]].map(([y, z], i) => [x, y, z + (i > 0 && i < 8 ? up : 0)]);
  const bows = [0.78, 0.15, -0.48, CAB], rows = [hoop(bows[0], 0.03, 0.012)];
  for (let i = 1; i < 4; i++) rows.push(...[0.25, 0.5, 0.75].map((u) => hoop(bows[i - 1] + (bows[i] - bows[i - 1]) * u, 0.03 - 0.05 * Math.sin(Math.PI * u), 0.012)), hoop(bows[i], 0.03, 0.012));
  cloth(kit, rows, CANVAS);
  for (const x of bows) { pipe(kit, hoop(x), 0.02, STEEL, 5); kit.cloth(() => pipe(kit, hoop(x, 0.034, 0.016), 0.014, STRAP, 4)); }
  for (const s of [1, -1]) for (const [x, z] of [[0.8, 1.54], [CAB, SILL]]) pipe(kit, [[x, s * (SIDE - 0.012), z], [x - (x > 0 ? 0.02 : 0), s * (SIDE + 0.01), HEAD - 0.14]], 0.022, STEEL, 6);
  const end = hoop(CAB - 0.01, 0.02, 0.0).slice(1, -1);
  cloth(kit, [end, end.map(([x, y]) => [x, y, 1.64])], '#6d6748');
}

/** A post at the left rear corner, its arm laid forward over the bed, with a chain and a hook. */
function crane(kit, c, floor) {
  const px = -2.66, py = 0.66, tip = [-1.42, 0.1, floor + 1.32], foot = [px, py, floor + 0.78], [tx, ty, tz] = tip;
  kit.post(0.16, 0.14, 0.06, c(0.8), at(px, py, floor + 0.03), 16).post(0.065, 0.055, 1.1, c(0.95), at(px, py, floor + 0.58), 12).post(0.08, 0.08, 0.06, DARK, at(px, py, floor + 1.12), 12);
  pipe(kit, [foot, tip], 0.036, c(1.05), 8); pipe(kit, [[px, py, floor + 1.14], foot.map((v, i) => (v + tip[i] * 2) / 3 + (i > 1 ? 0.03 : 0))], 0.014, STEEL, 5);
  kit.add(new THREE.CylinderGeometry(0.06, 0.06, 0.04, 12), DARK, at(...tip)).box(0.05, 0.05, 0.08, DARK, at(tx, ty, floor + 0.92));
  pipe(kit, [tip, [tx, ty, floor + 0.94]], 0.009, STEEL, 4); pipe(kit, [[tx, ty, floor + 0.89], [tx + 0.05, ty, floor + 0.85], [tx, ty, floor + 0.81], [tx - 0.03, ty, floor + 0.84]], 0.011, STEEL, 5);
  kit.rod(0.06, 0.06, 0.14, DARK, at(px, py - 0.1, floor + 0.5, 0, 0, Math.PI / 2), 10); pipe(kit, [[px, py - 0.18, floor + 0.5], [px + 0.12, py - 0.18, floor + 0.56], [px + 0.12, py - 0.26, floor + 0.56]], 0.01, STEEL, 5);
}

export function tug(m, kit, panes) {
  const { c, line } = chassis(m, kit, panes, { glazed: true });
  sides(m, kit, c, [[0.8, 1.52], [0.72, SILL], [CAB, SILL]], false);
  for (const s of [1, -1]) {
    pipe(kit, [[0.8, s * (SIDE - 0.012), 1.54], [0.72, s * (SIDE - 0.012), SILL + 0.015], [CAB, s * (SIDE - 0.012), SILL + 0.015]], 0.022, c(1.16), 6);
    kit.box(0.014, 0.012, SILL - SHELF, DARK, at(-0.08, s * (SIDE + 0.004), (SILL + SHELF) / 2)).box(0.12, 0.03, 0.03, STEEL, at(0.02, s * (SIDE + 0.02), SILL - 0.1));
    rivets(kit, [[0.62, s * SIDE, SILL - 0.06], [CAB + 0.06, s * SIDE, SILL - 0.06]], [0, s, 0], line, 0.16, 0.024);
  }
  // The second row: a bench from side to side, on a box between the tracks.
  kit.box(1.3, 1.32, 0.04, c(0.55), at(-0.5, 0, FLOOR - 0.02)).box(0.36, 1.3, 0.2, c(0.5), at(-0.62, 0, 0.85));
  wall(m, kit, CAB, 1.68);
  for (const s of [1, -1]) crate(kit, -0.62, s * 0.86, SHELF, 0.5, 0.18, 0.2, 0);
  kit.cloth(() => kit.box(0.46, 1.5, 0.09, LEATHER, at(-0.66, 0, SHELF + 0.015)).box(0.08, 1.5, 0.42, LEATHER, at(-0.93, 0, SHELF + 0.26, 0, -0.16)));
  roof(kit);

  // The bed: planks over the tracks, low sides, and shells standing in two racks with a gangway between.
  const long = CAB - REAR - 0.03, mid = (CAB + REAR) / 2, W = 1.05, F = SHELF + 0.05;
  kit.box(long, 1.3, F - 0.7, c(0.6), at(mid, 0, (F + 0.62) / 2)); for (let i = 0; i < 7; i++) kit.handled(() => kit.box(long, 2 * W / 7 - 0.012, 0.045, ['#6f5a38', PLANK, '#776038'][i % 3], at(mid, -W + (i + 0.5) * 2 * W / 7, F - 0.022)));
  for (const s of [1, -1]) {
    [0.09, 0.25].forEach((z, i) => kit.box(long, 0.035, 0.145, i ? '#776038' : PLANK, at(mid, s * W, F + z)));
    for (const x of [CAB - 0.1, mid, REAR + 0.1]) { kit.box(0.07, 0.02, 0.42, c(0.95), at(x, s * (W + 0.025), F + 0.14)); rivets(kit, [[x, s * (W + 0.034), F], [x, s * (W + 0.034), F + 0.36]], [0, s, 0], line, 0.12, 0.022); }
    for (const z of [0.04, 0.42]) for (const y of [0.42, 0.68, 0.94]) kit.box(1.1, 0.025, 0.035, DARK, at(-1.75, s * y, F + z));
    for (const x of [-2.3, -1.2]) kit.box(0.03, 0.56, 0.44, DARK, at(x, s * 0.68, F + 0.22));
    for (let i = 0; i < 5; i++) for (const y of [0.55, 0.81]) round(kit, 88, at(-2.17 + i * 0.21, s * y, F + 0.31, 0, -Math.PI / 2, 0));
  }
  [0.09, 0.25].forEach((z, i) => kit.box(0.035, 2 * W, 0.145, i ? PLANK : '#6f5a38', at(REAR + 0.03, 0, F + z)));
  chest(kit, -2.66, -0.7, F, [0.42, 0.6, 0.3], c(0.85), c(1.05));
  crane(kit, c, F);
  m._number(m.frame, 0.3, at(-0.62, SIDE + 0.03, 1.24), at(-0.62, -SIDE - 0.03, 1.24));
}
