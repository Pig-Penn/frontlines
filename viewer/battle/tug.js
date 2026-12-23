// The gun tractor of the second faction (vehicles.js), a half-track (halftrack.js) without armour: the
// light car's ribbed hood behind the truck's arched grille, a canvas roof over the driver and the men
// of the gun, behind them racks of shells and a small crane.

import * as THREE from '../vendor/three.module.min.js';
import { at } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, SOOTY, along, band, chest, cloth, pipe, prism, seat, slab, steering } from './coachwork.js';
import { running } from './halftrack.js';
import { archedGrille, laid, ribs, rivets, roundLamp } from './riveted.js';
import { round } from './crew.js';

// Half the width of the body, the floor between the tracks, the shelf over them, the seats in front, where the body ends behind.
const SIDE = 0.98, FLOOR = 0.72, SHELF = 0.86, BENCH = FLOOR + 0.325, RIM = 2.0, REAR = -3.0, LOW = 0.62, INNER = 0.66, SHELF_OUT = 1.07;
const PLAN = [[-4, SIDE], [0.8, SIDE], [1.12, 0.72], [1.45, 0.56], [2.52, 0.48]];                 // the body from above: x, and half its width there
const HOOD = { rear: [1.12, 1.48], fore: [2.52, 1.2] }, SCREEN = [0.84, RIM];
const between = ([a, b], [c, d], x) => b + (d - b) * (x - a) / (c - a);
const wide = (x) => { const i = Math.max(1, PLAN.findIndex(([end]) => x <= end)); return between(PLAN[i - 1], PLAN[i], x); };
const top = (x) => between(HOOD.rear, HOOD.fore, x);
const CAB = -1.12, HEAD = 2.3, SILL = 1.42, STRAP = '#4d4732';

/** The hood, its grille, the bar in front and one lamp. */
function hood(kit, c, line) {
  const cut = (x, w = wide(x), z = top(x)) => [[-w, LOW], [w, LOW], [w, z - 0.05], [w - 0.05, z], [0.05 - w, z], [-w, z - 0.05]], xs = [1.09, 1.45, 2.52];
  for (let i = 0; i < 2; i++) kit.add(along(xs[i], cut(xs[i]), xs[i + 1], cut(xs[i + 1])), c(1.0));
  ribs(kit, c, [-0.68, -0.34, 0, 0.34, 0.68], [1.18, 1.45, 2.46], wide, top);
  archedGrille(kit, c, line, 2.5, { w: 0.44, low: 0.64, spring: 0.94 });
  rivets(kit, [[1.15, -wide(1.15) + 0.08, top(1.15)], [1.15, wide(1.15) - 0.08, top(1.15)]], [0.2, 0, 1], line, 0.12, 0.024);
  for (const s of [1, -1]) {
    // A lid over the engine in each side, and slots under it.
    const y = (x) => s * wide(x), turn = -s * Math.atan2(wide(1.5) - wide(2.4), 0.9);
    laid(kit, [[1.6, y(1.6), 1.0], [2.32, y(2.32), 1.0], [2.32, y(2.32), 1.17], [1.6, y(1.6), 1.3]], 0.02, c(1.06), [0.1, s, 0], 0.13, 0.024);
    for (const z of [0.74, 0.82, 0.9]) kit.box(0.56, 0.03, 0.03, SOOTY, at(1.95, y(1.95) + s * 0.004, z, 0, 0, turn));
    kit.add(prism([[2.3, 0.52], [2.88, 0.5], [2.96, 0.54], [2.96, 0.61], [2.7, 0.68], [2.3, 0.68]], s * 0.34 - 0.022, s * 0.34 + 0.022), c(1.08));
    hook(kit, 2.72, s * 0.18, 0.64, 1, c(0.8)); kit.rod(0.05, 0.05, 0.06, DARK, at(2.94, s * 0.95, 0.57, 0, 0, Math.PI / 2), 8);
  }
  kit.box(0.4, 0.68, 0.12, c(0.6), at(2.48, 0, 0.61)).rod(0.038, 0.038, 1.9, c(1.12), at(2.94, 0, 0.57, 0, 0, Math.PI / 2), 8);
  kit.box(0.05, 0.26, 0.05, DARK, at(2.4, 0.56, 1.1)); roundLamp(kit, 2.42, 0.68, 1.13, 0.11, c(0.95), c(0.75));
}

/** The front of an unarmoured cab: a low plate, and over it a windscreen of two panes in a frame. */
function windscreen(kit, panes, c) {
  const [x0, z0] = HOOD.rear, foot = 1.56, screen = (z) => x0 + (SCREEN[0] - x0) * (z - z0) / (RIM - z0), out = [RIM - z0, 0, x0 - SCREEN[0]];
  const p = (y, z) => [screen(z), y, z], w = (z) => wide(screen(z));
  slab(kit, [p(-w(z0), z0), p(w(z0), z0), p(w(foot), foot), p(-w(foot), foot)], 0.035, c(1.0), out);
  for (const s of [1, -1]) {
    pipe(kit, [p(s * 0.02, foot), p(s * (w(foot) - 0.03), foot), p(s * (w(RIM) - 0.05), RIM), p(s * 0.02, RIM), p(s * 0.02, foot)], 0.024, c(1.1), 6);
    slab(panes, [p(s * 0.04, foot + 0.02), p(s * (w(foot) - 0.05), foot + 0.02), p(s * (w(RIM) - 0.07), RIM - 0.02), p(s * 0.04, RIM - 0.02)], 0.008, GLASS, out);
    pipe(kit, [[screen(RIM - 0.03) + 0.03, s * 0.45, RIM - 0.03], [screen(foot + 0.1) + 0.03, s * 0.28, foot + 0.1]], 0.009, DARK, 4);
  }
}

/** The shelf over the tracks, a step before each door, and the cab: floor, two seats, dash and wheel. */
function cab(kit, panes, c) {
  for (const s of [1, -1]) {
    kit.handled(() => band(kit, [[0.62, 0.66], [0.42, SHELF - 0.015], [REAR + 0.06, SHELF - 0.015], [REAR - 0.12, 0.7]], s * (INNER + SHELF_OUT) / 2, SHELF_OUT - INNER, c(0.94), 0.03));
    kit.box(3.42, 0.025, SHELF - FLOOR + 0.06, c(0.8), at(-1.28, s * INNER, (SHELF + FLOOR) / 2 - 0.03));
    kit.handled(() => kit.box(0.5, 0.22, 0.03, DARK, at(0.76, s * 0.92, 0.47)));
    for (const x of [0.58, 0.94]) pipe(kit, [[x, s * 0.38, 0.6], [x, s * 0.76, 0.6], [x, s * 0.88, 0.48]], 0.018, DARK, 5);
  }
  windscreen(kit, panes, c);
  kit.box(1.6, 2 * INNER, 0.04, c(0.55), at(0.32, 0, FLOOR - 0.02)).box(0.38, 1.9, 0.04, c(0.55), at(0.62, 0, FLOOR - 0.02));
  kit.box(0.1, 1.36, 0.2, c(0.6), at(0.98, 0, 1.38)); steering(kit, 0.62, 0.42, 1.42, 0.18, 0.26);
  for (const [dy, r] of [[0, 0.05], [0.13, 0.036], [-0.13, 0.036]]) kit.rod(r, r, 0.014, GLASS, at(0.923, 0.1 + dy, 1.4), 10);
  for (const s of [1, -1]) { seat(kit, 0.38, s * 0.42, BENCH, 0.46, LEATHER, 0.4); kit.box(0.34, 0.4, 0.14, c(0.5), at(0.38, s * 0.42, 0.79)); }
}

/** A wall across the body at x, up to `z`: as wide as the body over the tracks, narrower between them. */
const wall = (m, kit, x, z) => kit.box(0.03, 2 * SIDE - 0.02, z - SHELF + 0.02, m.paint, at(x, 0, (z + SHELF - 0.02) / 2)).box(0.03, 2 * INNER, SHELF - LOW, m.paint, at(x, 0, (SHELF + LOW) / 2));

/** The sides of the body: a plate each from the front plate back along `edge`, the [x, z] of its upper edge from ahead to the rear. */
function sides(m, kit, c, edge) {
  const last = edge[edge.length - 1][0], high = edge[0][1], [fx, fy] = PLAN[2];
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[last, SHELF - 0.01], [0.42, SHELF - 0.01], [0.42, 0.68], [0.8, 0.68], ...edge].map(([x, z]) => new THREE.Vector2(x, z)));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.03, bevelEnabled: false }).translate(0, 0, -0.015).rotateX(Math.PI / 2), m.paint, at(0, s * (SIDE - 0.015), 0));
    slab(kit, [[0.8, s * SIDE, 0.68], [fx, s * fy, LOW], [fx, s * fy, HOOD.rear[1]], [0.8, s * SIDE, high]].map(([x, y, z]) => [x, y - s * 0.03, z]), 0.03, c(0.97), [0.3, s, 0]);
  }
}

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
  const { c, line } = running(m, kit, { rear: REAR, belly: FLOOR - 0.02 });
  hood(kit, c, line); cab(kit, panes, c);
  sides(m, kit, c, [[0.8, 1.52], [0.72, SILL], [CAB, SILL]]);
  for (const s of [1, -1]) {
    pipe(kit, [[0.8, s * (SIDE - 0.012), 1.54], [0.72, s * (SIDE - 0.012), SILL + 0.015], [CAB, s * (SIDE - 0.012), SILL + 0.015]], 0.022, c(1.16), 6);
    kit.box(0.014, 0.012, SILL - SHELF, DARK, at(-0.08, s * (SIDE + 0.004), (SILL + SHELF) / 2)).box(0.12, 0.03, 0.03, STEEL, at(0.02, s * (SIDE + 0.02), SILL - 0.1));
    rivets(kit, [[0.62, s * SIDE, SILL - 0.06], [CAB + 0.06, s * SIDE, SILL - 0.06]], [0, s, 0], line, 0.16, 0.024);
  }
  // The second row, a step higher, over the tracks: a bench from side to side.
  kit.box(1.1, 2 * SIDE - 0.06, 0.04, c(0.55), at(-0.57, 0, SHELF - 0.02)).box(0.03, 2 * INNER, SHELF - FLOOR, c(0.6), at(-0.03, 0, (SHELF + FLOOR) / 2)).box(0.36, 1.8, 0.24, c(0.5), at(-0.66, 0, SHELF + 0.12));
  wall(m, kit, CAB, 1.68);
  kit.cloth(() => kit.box(0.46, 1.84, 0.09, LEATHER, at(-0.68, 0, SHELF + 0.285)).box(0.08, 1.84, 0.42, LEATHER, at(-0.95, 0, SHELF + 0.53, 0, -0.16)));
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
