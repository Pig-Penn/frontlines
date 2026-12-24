// The heavy truck of the second faction (vehicles.js), on six very big wheels with coarse lugs: an
// upright riveted box of a cab over the engine, flat in front, with a tall plain radiator and a small
// screen under raised shutters, and a high steel body, with arches cut for the wheels, under a canvas
// held by straps, or open with a load; on its tail the spare wheel in a round ribbed case.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, RUBBER, STEEL, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, RUST, SOOTY, band, cloth, pipe, seat, slab, steering } from './coachwork.js';
import { between, rail } from './frigate.js';
import { laid, rivet, rivets, roundDoor, roundLamp } from './riveted.js';
import { crate } from './trucks.js';
import { WHEEL } from './weather.js';

const CAB = { rear: 1.42, front: 3.5, wide: 1.14, foot: 1.06, roof: 2.98, tub: 0.67, floor: 1.29 }, SCREEN = { low: 2.2, high: 2.62, post: 0.05, side: 0.92 };
const ARCH = 0.86, SKIRT = 1.26, ROPE = '#3f3a29', STRAP = 0.035;

/** A big wheel: a fat tyre with coarse lugs that lie aslant, to each shoulder by turns, on a deep dish with bolts and a cap. */
function lugWheel(r, w, c) {
  const kit = new Kit(), rim = r * 0.54, disc = (radius, thick, color, n = 20, y = 0) => kit.add(new THREE.CylinderGeometry(radius, radius, thick, n), color, at(0, y, 0));
  const wall = [[rim, -0.4], [rim * 1.1, -0.48], [r * 0.8, -0.5], [r * 0.9, -0.42], [r * 0.915, 0], [r * 0.9, 0.42], [r * 0.8, 0.5], [rim * 1.1, 0.48], [rim, 0.4], [rim, -0.4]];
  kit.add(new THREE.LatheGeometry(wall.map(([a, y]) => new THREE.Vector2(a, y * w)), 28), RUBBER);
  for (let i = 0; i < 24; i++) {
    const a = i * Math.PI / 12, s = i % 2 ? 1 : -1;
    kit.box(r * 0.1, w * 0.56, r * 0.1, '#211f1d', at(r * 0.945 * Math.cos(a), s * w * 0.22, -r * 0.945 * Math.sin(a), 0, a, 0).multiply(at(0, 0, 0, s * 0.42)));
    kit.box(r * 0.13, w * 0.07, r * 0.085, '#211f1d', at(r * 0.87 * Math.cos(a), s * w * 0.475, -r * 0.87 * Math.sin(a), 0, a, 0));
  }
  disc(rim * 1.0, w * 0.5, c(0.6));
  for (const s of [1, -1]) {
    kit.add(new THREE.TorusGeometry(rim * 0.98, r * 0.035, 5, 24).rotateX(Math.PI / 2), c(1.1), at(0, s * w * 0.4, 0));
    // The dish falls from the rim to a flat middle, in which the hub stands out again.
    const dish = [[rim * 0.98, 0.38], [rim * 0.72, 0.27], [rim * 0.66, 0.27]].map(([a, y]) => new THREE.Vector2(a, y * w)); if (s < 0) dish.reverse().forEach((p) => { p.y *= -1; });
    kit.add(new THREE.LatheGeometry(dish, 24), c(0.92));
    for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; rivet(kit, [rim * 0.56 * Math.cos(a), s * w * 0.27, rim * 0.56 * Math.sin(a)], [0, s, 0], STEEL, 0.032); }
  }
  disc(rim * 0.7, w * 0.54, c(1.0)); disc(rim * 0.36, w * 0.8, c(0.86), 14); disc(rim * 0.24, w * 0.98, c(1.08), 12); disc(rim * 0.1, w * 1.06, STEEL, 6);
  return kit.geometry(WHEEL);
}

/** The line of a wheel arch at x, [x, z], from its rear end over the top to its front one, where it meets the height `foot`. */
const over = (x, r, R, foot, n = 12) => { const a = Math.asin((foot - r) / R); return Array.from({ length: n + 1 }, (_, i) => { const b = Math.PI - a - (Math.PI - 2 * a) * i / n; return [x + R * Math.cos(b), r + R * Math.sin(b)]; }); };

/** The cab: a box of plates with straps over its corners, its lower half cut away for the wheels that steer. */
function cab(kit, panes, c, line, m, { r, axles: [axle] }) {
  const { rear, front: X, wide: Y, foot, roof, tub, floor } = CAB, { low, high, post, side } = SCREEN, arch = over(axle, r, ARCH, foot), win = [1.72, 2.42];
  for (const s of [1, -1]) {
    // The side with its window and door.
    const shape = new THREE.Shape([[rear, foot], ...arch, [X, foot], [X, roof], [rear, roof]].map((p) => new THREE.Vector2(...p)));
    shape.holes.push(new THREE.Path([[win[0], low], [win[0], high], [win[1], high], [win[1], low]].map((p) => new THREE.Vector2(...p))));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.035, bevelEnabled: false }).translate(0, 0, -0.0175).rotateX(Math.PI / 2), m.paint, at(0, s * (Y - 0.0175), 0));
    kit.box(0.7, 0.006, 0.42, '#3c3d37', at(2.07, s * (Y - 0.034), 1.96)); panes.box(win[1] - win[0], 0.008, high - low, GLASS, at((win[0] + win[1]) / 2, s * (Y - 0.02), (low + high) / 2));
    const lie = (points, thick, k, step = 0.15) => laid(kit, points.map(([x, z]) => [x, s * Y, z]), thick, c(k), [0, s, 0], step, 0.026);
    lie([[1.6, 1.66], [2.54, 1.66], [2.54, low - 0.03], [1.6, low - 0.03]], 0.022, 1.06); lie([[2.66, 1.66], [X - 0.13, 1.66], [X - 0.13, 2.86], [2.66, 2.86]], 0.014, 1.0, 0.17);
    pipe(kit, [[win[0], low], [win[1], low], [win[1], high], [win[0], high], [win[0], low]].map(([x, z]) => [x, s * (Y + 0.004), z]), 0.018, c(1.14), 5);
    kit.box(1.02, 0.09, 0.025, c(1.08), at(2.07, s * (Y + 0.04), high + 0.06, s * -0.3));                              // a drip rail over the door
    for (const z of [1.78, 2.42]) kit.box(0.11, 0.035, 0.06, c(0.75), at(2.6, s * (Y + 0.02), z)); kit.box(0.16, 0.03, 0.03, STEEL, at(1.72, s * (Y + 0.045), 2.02)); rail(kit, [1.5, s * Y, 1.76], [1.5, s * Y, 2.3], [0, s * 0.065, 0]);
    // Steps under the door, a guard over the wheel, lamps.
    for (const [z, out] of [[0.68, 1.16], [0.98, 1.14]]) kit.handled(() => kit.box(0.26, 0.4, 0.03, c(0.9), at(1.56, s * (out - 0.2), z))); for (const x of [1.44, 1.68]) kit.box(0.025, 0.03, 0.52, DARK, at(x, s * 0.97, 0.9));
    kit.handled(() => band(kit, arch, s * (Y + 0.075), 0.22, c(0.96), 0.024)); pipe(kit, arch.map(([x, z]) => [x, s * (Y + 0.18), z]), 0.016, c(1.14), 5);
    kit.box(0.05, 0.05, 0.05, DARK, at(X + 0.02, s * 0.84, 1.36)); roundLamp(kit, X + 0.12, s * 0.84, 1.36, 0.135, c(0.95), c(0.75));
    // Straps over the upright corners.
    for (const [x, way] of [[X, 1], [rear, -1]]) {
      slab(kit, [[x, s * Y, foot], [x - way * 0.09, s * Y, foot], [x - way * 0.09, s * Y, roof - 0.01], [x, s * Y, roof - 0.01]], 0.016, c(1.12), [0, s, 0]); slab(kit, [[x, s * (Y + 0.016), foot], [x, s * (Y - 0.09), foot], [x, s * (Y - 0.09), roof - 0.01], [x, s * (Y + 0.016), roof - 0.01]], 0.016, c(1.12), [way, 0, 0]);
      rivets(kit, [[x - way * 0.045, s * (Y + 0.016), foot + 0.07], [x - way * 0.045, s * (Y + 0.016), roof - 0.03]], [0, s, 0], line, 0.13, 0.026); rivets(kit, [[x + way * 0.016, s * (Y - 0.045), foot + 0.07], [x + way * 0.016, s * (Y - 0.045), roof - 0.03]], [way, 0, 0], line, 0.13, 0.026);
    }
    // Under it a box between the wheels, narrower where they turn.
    kit.box(X - rear - 0.04, 0.03, 1.62 - floor + 0.02, c(0.72), at((X + rear) / 2, s * tub, (1.62 + floor) / 2 - 0.01)).box(X - rear - 0.04, 0.03, floor - 0.92, c(0.66), at((X + rear) / 2, s * 0.46, (floor + 0.92) / 2 - 0.02)).box(X - rear - 0.04, Y - tub, 0.025, c(0.7), at((X + rear) / 2, s * (Y + tub) / 2 - s * 0.01, 1.61));
    kit.box(0.03, Y - tub, 1.62 - foot, c(0.8), at(X - 0.04, s * (Y + tub) / 2 - s * 0.015, (1.62 + foot) / 2));
  }
  // The front: one plate below, another above, posts between; the rear with a small opening.
  const wall = (x, y0, y1, z0, z1, k = 1) => kit.box(0.035, y1 - y0, z1 - z0, c(k), at(x, (y0 + y1) / 2, (z0 + z1) / 2)), E = Y - 0.01;
  wall(X - 0.0175, -E, E, foot, low); wall(X - 0.0175, -E, E, high, roof); wall(X - 0.0175, -post, post, low, high); for (const s of [1, -1]) wall(X - 0.0175, Math.min(s * side, s * E), Math.max(s * side, s * E), low, high);
  wall(rear + 0.0175, -E, E, 0.94, 2.24); wall(rear + 0.0175, -E, E, 2.54, roof); for (const s of [1, -1]) wall(rear + 0.0175, Math.min(s * 0.36, s * E), Math.max(s * 0.36, s * E), 2.24, 2.54);
  for (const s of [1, -1]) {
    // Two panes; over each a shutter with a slot, held out by two stays.
    const [y0, y1] = [s * post, s * side], mid = (y0 + y1) / 2, wide = side - post, out = [0.35, 0, 0.94], up = (u, y, lift = 0) => [X + 0.03 + u * 0.34 + lift * 0.35, y, high + 0.075 - u * 0.125 + lift * 0.94];
    panes.box(0.008, wide, high - low, GLASS, at(X - 0.02, mid, (low + high) / 2));
    pipe(kit, [[X, y0, low], [X, y1, low], [X, y1, high], [X, y0, high], [X, y0, low]], 0.018, c(1.14), 5);
    slab(kit, [up(0, y0 + s * 0.01), up(1, y0 + s * 0.01), up(1, y1 + s * 0.02), up(0, y1 + s * 0.02)], 0.02, c(1.06), out); rivets(kit, [up(0.9, y0 + s * 0.06, 0.02), up(0.9, y1 - s * 0.02, 0.02)], out, line, 0.13, 0.024);
    kit.box(0.045, 0.44, 0.012, SOOTY, at(...up(0.5, mid, 0.02), 0, 0.353)).box(0.12, 0.54, 0.014, c(1.14), at(...up(0.5, mid, 0.014), 0, 0.353));
    for (const y of [y0 + s * 0.1, y1 - s * 0.08]) { kit.rod(0.02, 0.02, 0.12, DARK, at(X + 0.025, y, high + 0.075, 0, 0, Math.PI / 2), 8); pipe(kit, [[X + 0.01, y, high - 0.1], up(0.72, y, -0.004)], 0.009, STEEL, 5); }
  }
  laid(kit, [[X, -0.96, 2.76], [X, 0.96, 2.76], [X, 0.96, roof - 0.05], [X, -0.96, roof - 0.05]], 0.014, c(1.04), [1, 0, 0], 0.16, 0.024);
  // The roof: flat, with a lip all round and a hatch.
  kit.box(X - rear + 0.1, 2 * Y + 0.1, 0.035, c(1.05), at((X + rear) / 2, 0, roof + 0.012)); const rim = [[rear, -Y], [X, -Y], [X, Y], [rear, Y], [rear, -Y]].map(([x, y]) => [x, y, roof + 0.03]); rivets(kit, rim, [0, 0, 1], line, 0.17, 0.026);
  for (const y of [-0.62, 0.62]) kit.box(X - rear - 0.2, 0.05, 0.03, c(1.14), at((X + rear) / 2, y, roof + 0.04));
  laid(kit, [[1.9, -0.42, roof + 0.03], [2.7, -0.42, roof + 0.03], [2.7, 0.42, roof + 0.03], [1.9, 0.42, roof + 0.03]], 0.03, c(1.1), [0, 0, 1], 0.15, 0.024); for (const y of [-0.26, 0.26]) kit.box(0.08, 0.1, 0.05, DARK, at(1.89, y, roof + 0.05)); rail(kit, [2.55, -0.12, roof + 0.055], [2.55, 0.12, roof + 0.055], [0, 0, 0.05], 0.012);

  // Inside: a floor, the engine's cover between two seats, the dash and the wheel.
  kit.box(X - rear - 0.04, 2 * tub, 0.04, c(0.6), at((X + rear) / 2, 0, floor - 0.02)).box(1.9, 0.3, 0.46, c(0.7), at(2.5, 0, floor + 0.23)).box(0.14, 2 * Y - 0.1, 0.22, c(0.62), at(3.36, 0, 1.98)); steering(kit, 2.62, 0.46, floor + 0.7, 0.21, 0.6);
  for (const y of [0.34, 0.48, 0.62]) kit.rod(0.042, 0.042, 0.012, GLASS, at(3.285, y, 2.0), 8);
  for (const s of [1, -1]) { seat(kit, 2.37, s * 0.46, floor + 0.33, 0.5, LEATHER, 0.54); kit.box(0.36, 0.3, 0.16, c(0.5), at(2.37, s * 0.44, floor + 0.08)); }
}

/** The radiator, tall and plain, its corners round, before the flat front; the bumper under it. */
function radiator(kit, c, line) {
  const { front: X } = CAB, w = 0.5, R = 0.13, deep = 0.27, plan = (z, d = 0) => [[X - 0.02, -w - d], ...[-1, 1].flatMap((s) => Array.from({ length: 5 }, (_, i) => { const a = (s > 0 ? i : i - 4) * Math.PI / 8; return [X + deep - R + (R + d) * Math.cos(a), s * (w - R) + (R + d) * Math.sin(a)]; })), [X - 0.02, w + d]].map(([x, y]) => [x, y, z]);
  kit.add(loft([plan(0.84), plan(1.96)]), c(1.02)).add(loft([plan(1.94, 0.025), plan(2.0, 0.025), plan(2.04, -0.04)]), c(1.14)).add(loft([plan(0.8, 0.02), plan(0.9, 0.02)]), c(1.1));
  const x = X + deep, half = w - R - 0.02; kit.box(0.014, 2 * half, 0.86, SOOTY, at(x, 0, 1.44));
  for (let i = -5; i <= 5; i++) kit.box(0.03, 0.022, 0.86, c(1.08), at(x + 0.012, i * half / 5.6, 1.44)); for (const z of [1.0, 1.44, 1.88]) kit.box(0.036, 2 * half + 0.05, 0.045, c(1.14), at(x + 0.014, 0, z)); for (const s of [1, -1]) kit.box(0.036, 0.045, 0.92, c(1.14), at(x + 0.014, s * (half + 0.01), 1.44));
  for (const s of [1, -1]) rivets(kit, [[X + 0.07, s * w, 0.98], [X + 0.07, s * w, 1.92]], [0, s, 0], line, 0.14, 0.026);
  kit.post(0.07, 0.065, 0.07, STEEL, at(X + 0.13, 0, 2.06), 12).box(0.03, 0.17, 0.025, STEEL, at(X + 0.13, 0, 2.1)).rod(0.05, 0.05, 0.05, DARK, at(x + 0.02, 0, 0.9), 10);
  // The bumper, a deep beam, with hooks and plates to the frame.
  const B = X + 0.34; kit.box(0.1, 2.34, 0.24, c(0.85), at(B, 0, 0.72)).box(0.14, 2.38, 0.03, c(1.1), at(B, 0, 0.845)).box(0.14, 2.38, 0.03, c(1.1), at(B, 0, 0.595));
  for (const s of [1, -1]) { kit.box(0.5, 0.1, 0.2, c(0.62), at(B - 0.26, s * 0.46, 0.78)); hook(kit, B + 0.03, s * 0.62, 0.7, 1, c(0.7)); rivets(kit, [[B + 0.05, s * 0.78, 0.72], [B + 0.05, s * 1.12, 0.72]], [1, 0, 0], line, 0.12, 0.03); }
  kit.rod(0.022, 0.022, 0.5, STEEL, at(B + 0.07, 0, 0.72, 0, 0, Math.PI / 2), 8);
}

/** The body: a floor of planks, tall steel sides with arches cut for the wheels, ribs and rivets, and a tailgate. */
function body(kit, c, line, m, { bed, wheels: { r, axles: [, a, b] } }) {
  const { from, to, floor: F, high } = bed, W = bed.wide / 2, top = F + high, long = to - from, mid = (from + to) / 2, arches = [b, a].map((x) => over(x, r, ARCH - 0.03, SKIRT));
  for (let i = 0; i < 8; i++) kit.handled(() => kit.box(long - 0.05, 2 * (W - 0.03) / 8 - 0.01, 0.045, ['#6f5a38', PLANK, '#776038', '#87704a'][i % 4], at(mid, -W + 0.03 + (i + 0.5) * 2 * (W - 0.03) / 8, F - 0.022)));
  for (let x = from + 0.25; x < to; x += 0.71) kit.box(0.09, 2 * W - 0.05, 0.08, c(0.55), at(x, 0, F - 0.085));
  const stations = [from + 0.05, (b + a) / 2, a + 0.98, a + 1.95, to - 0.05];
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[from, SKIRT], ...arches[0], ...arches[1], [to, SKIRT], [to, top], [from, top]].map((p) => new THREE.Vector2(...p)));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.03, bevelEnabled: false }).translate(0, 0, -0.015).rotateX(Math.PI / 2), m.paint, at(0, s * (W - 0.015), 0));
    kit.box(long + 0.04, 0.07, 0.05, c(1.14), at(mid, s * (W - 0.005), top + 0.005)).box(long, 0.02, 0.06, c(1.1), at(mid, s * (W + 0.01), F + 0.02));
    for (const [z, step] of [[F + 0.02, 0.16], [top - 0.07, 0.16]]) rivets(kit, [[from + 0.12, s * (W + (z < F + 0.1 ? 0.02 : 0)), z], [to - 0.1, s * (W + (z < F + 0.1 ? 0.02 : 0)), z]], [0, s, 0], line, step, 0.028);
    for (const x of stations) { kit.box(0.09, 0.024, top - SKIRT, c(1.06), at(x, s * (W + 0.012), (top + SKIRT) / 2)); rivets(kit, [[x, s * (W + 0.024), SKIRT + 0.07], [x, s * (W + 0.024), top - 0.03]], [0, s, 0], line, 0.13, 0.028); }
    for (const arch of arches) { pipe(kit, arch.map(([x, z]) => [x, s * (W + 0.002), z]), 0.022, c(1.14), 5); kit.handled(() => band(kit, arch.slice(1, -1), s * (W - 0.22), 0.42, c(0.6), 0.02)); }
    for (const x of [from + 0.02, to - 0.02]) kit.box(0.03, 0.3, F - SKIRT, c(0.7), at(x, s * (W - 0.17), (F + SKIRT) / 2 - 0.02));
    kit.box(0.06, 0.14, 0.09, DARK, at(from - 0.03, s * 1.08, F - 0.12)).box(0.012, 0.1, 0.055, '#7c2a20', at(from - 0.064, s * 1.08, F - 0.12));
  }
  // The board in front, and the tailgate, a plate laid on each, hinges and pins.
  for (const [x, way] of [[to, 1], [from, -1]]) {
    kit.box(0.035, 2 * W - 0.04, high, m.paint, at(x - way * 0.02, 0, F + high / 2)).box(0.07, 2 * W, 0.05, c(1.14), at(x - way * 0.01, 0, top + 0.005)).box(0.05, 2 * W - 0.02, 0.14, c(0.8), at(x - way * 0.02, 0, F - 0.09));
    laid(kit, [[x, -W + 0.12, F + 0.06], [x, W - 0.12, F + 0.06], [x, W - 0.12, top - 0.06], [x, -W + 0.12, top - 0.06]], 0.016, c(1.05), [way, 0, 0], 0.17, 0.028);
  }
  for (const y of [-0.95, -0.4, 0.4, 0.95]) kit.box(0.07, 0.09, 0.08, c(0.72), at(from - 0.02, y, F));
  for (const s of [1, -1]) kit.box(0.05, 0.05, 0.12, STEEL, at(from - 0.03, s * (W - 0.05), top - 0.08));
}

/** The canvas on its hoops: upright at the sides, bent over above, hanging a little between straps of steel; laced behind. */
function tilt(kit, c, line, { from, to, floor, high, wide }) {
  const W = wide / 2 - 0.01, foot = floor + high - 0.05, half = [[1, foot], [1.0, foot + 0.4], [0.99, 2.94], [0.96, 3.12], [0.84, 3.29], [0.61, 3.41], [0.3, 3.48], [0, 3.5]];
  const hoop = (x, less = 0) => [...half, ...half.slice(0, -1).reverse().map(([y, z]) => [-y, z])].map(([y, z], i) => [x, y * W - Math.sign(y) * less * (z > foot + 0.1 ? 1 : 0), z - less * (Math.abs(y) < 0.9 ? 1 : 0)]);
  const n = 5, bows = Array.from({ length: n }, (_, i) => from + 0.06 + i * (to - from - 0.12) / (n - 1)), gap = bows[1] - bows[0];
  cloth(kit, bows.flatMap((x, i) => (i ? [hoop(x - gap * 0.8, 0.03), hoop(x - gap * 0.5, 0.05), hoop(x - gap * 0.2, 0.03), hoop(x)] : [hoop(x)])), CANVAS);
  const yz = hoop(0).map(([, y, z]) => [y, z]), out = yz.map(([y, z]) => { const s = Math.sign(y), k = Math.min(1, Math.max(0, (z - 2.95) / 0.38)); return [y + s * STRAP * (1 - k * 0.7), z + STRAP * k]; });
  for (const x of bows) {
    between(kit, out, yz, x - 0.04, x + 0.04, c(1.05));
    for (const s of [1, -1]) rivets(kit, [[x, s * (W + STRAP), foot + 0.14], [x, s * (W + STRAP), 2.9]], [0, s, 0], line, 0.17, 0.026);
  }
  for (const s of [1, -1]) {
    // One slat along the middle, and the rope along the foot.
    kit.box(to - from - 0.04, 0.02, 0.05, c(1.0), at((from + to) / 2, s * (W + 0.02), 2.66));
    const m = 12, eye = (i) => [from + 0.2 + i * (to - from - 0.4) / m, s * (W + 0.045), i % 2 ? foot - 0.08 : foot + 0.12]; pipe(kit, Array.from({ length: m + 1 }, (_, i) => eye(i)), 0.011, ROPE, 4);
  }
  for (const [x, way] of [[bows[0], -1], [bows[n - 1], 1]]) {
    const end = hoop(x + way * 0.02).map(([px, y, z]) => [px, y * 0.995, z - 0.004]); cloth(kit, [end, end.map(([px, y]) => [px, y, foot])], '#6d6748');
  }
  // Behind, two halves drawn together with a rope.
  const x = bows[0] - 0.035; kit.cloth(() => kit.box(0.02, 0.16, 3.44 - foot, '#77704f', at(x, 0.0, (3.44 + foot) / 2)));
  pipe(kit, Array.from({ length: 13 }, (_, i) => [x - 0.016, i % 2 ? 0.06 : -0.06, foot + 0.1 + i * 0.1]), 0.011, ROPE, 4);
}

/** What it carries when open: crates in front, barrels, and behind them something long under a sheet, tied down. */
function load(kit, F, W) {
  crate(kit, 0.66, 0.62, F, 0.95, 1.05, 0.8, 0.03); crate(kit, 0.64, -0.6, F, 1.0, 1.1, 0.7, -0.04); crate(kit, 0.66, 0.56, F + 0.83, 0.75, 0.8, 0.42, 0.12); crate(kit, 0.59, -0.62, F + 0.73, 0.5, 0.9, 0.34, -0.1);
  for (const [i, x] of [-0.31, -0.91].entries()) for (const y of [-0.92, -0.31, 0.3, 0.91]) {
    const px = x + (y * 7 % 1) * 0.02; kit.post(0.28, 0.28, 0.86, i ? '#4d5338' : '#555b3f', at(px, y, F + 0.43), 14); for (const z of [0.03, 0.29, 0.57, 0.83]) kit.post(0.292, 0.292, 0.03, '#3d4230', at(px, y, F + z), 14);
  }
  // The sheet hangs over the load in folds; ropes hold it at five places.
  const from = -4.32, to = -1.42, rows = Array.from({ length: 13 }, (_, i) => {
    const u = i / 12, x = from + (to - from) * u, end = Math.min(1, Math.min(u, 1 - u) * 9), sag = i % 3 ? 0.03 : 0, h = (0.78 + 0.3 * Math.sin(Math.PI * Math.min(1, u * 1.5))) * (0.5 + 0.5 * end) - sag, w = 0.98 - sag - (1 - end) * 0.06;
    return [[w + 0.12, 0.02], [w + 0.03, h * 0.45], [w - 0.06, h * 0.82], [0.62, h * 0.98], [0.2, h + 0.06], [-0.2, h + 0.05], [-0.62, h * 0.96], [0.06 - w, h * 0.82], [-w - 0.03, h * 0.45], [-w - 0.12, 0.02]].map(([y, z]) => [x, y, F + z]);
  });
  for (const [end, x] of [[rows[0], from - 0.05], [rows[12], to + 0.05]]) cloth(kit, [end, end.map(([, y]) => [x, y, F + 0.02])], '#6d6748');
  cloth(kit, rows, CANVAS);
  for (const i of [2, 4, 6, 8, 10]) pipe(kit, [[rows[i][0][0], W - 0.05, F + 0.06], ...rows[i].slice(1, -1).map(([x, y, z]) => [x, y * 1.015, z + 0.012]), [rows[i][0][0], 0.05 - W, F + 0.06]], 0.012, ROPE, 4);
}

/** On the tail: the spare wheel in its round case, rungs beside it, and the triangle to tow by. */
function tail(kit, c, line, { from, floor: F, high }, [hx, hz]) {
  const r = 0.75, deep = 0.38, y = 0.36, z = 1.78, x = from - 0.05 - deep / 2, end = x - deep / 2;
  kit.rod(r, r, deep, c(0.97), at(x, y, z), 30).rod(r - 0.07, r, 0.03, c(1.02), at(end - 0.014, y, z), 30).rod(r + 0.016, r + 0.016, 0.07, c(1.12), at(end + 0.05, y, z), 30).rod(r + 0.016, r + 0.016, 0.07, c(1.12), at(from - 0.09, y, z), 30);
  for (const q of [-0.5, -0.3, -0.1, 0.1, 0.3, 0.5]) kit.box(0.035, 0.05, 2 * Math.sqrt(0.6 * 0.6 - q * q), c(1.16), at(end - 0.035, y + q, z));
  for (let i = 0; i < 20; i++) { const a = i * Math.PI / 10; rivet(kit, [end + 0.05, y + (r + 0.016) * Math.cos(a), z + (r + 0.016) * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], line, 0.028); }
  kit.box(0.03, 1.46, 0.07, DARK, at(end - 0.055, y, z)).box(0.06, 0.12, 0.14, STEEL, at(end - 0.06, y, z)); for (const q of [-0.5, 0.5]) kit.box(deep + 0.08, 0.07, 0.07, c(0.7), at(x + 0.02, y + q, z - 0.6));
  for (const h of [F - 0.2, F + 0.1, F + high - 0.12]) rail(kit, [from - 0.01, -1.06, h], [from - 0.01, -0.72, h], [-0.1, 0, 0]);
  // The triangle: two arms from the frame to the hook, a tie across them.
  for (const s of [1, -1]) { pipe(kit, [[from + 0.1, s * 0.56, 0.9], [hx + 0.06, s * 0.05, hz]], 0.035, c(0.95), 7); kit.box(0.12, 0.12, 0.16, c(0.75), at(from + 0.03, s * 0.56, 0.9)); }
  kit.box(0.05, 0.5, 0.05, c(0.95), at((from + hx) / 2 + 0.05, 0, (0.9 + hz) / 2)); hook(kit, hx + 0.1, 0, hz, -1, c(0.8)); kit.box(0.1, 2.0, 0.18, c(0.75), at(from + 0.12, 0, 0.94));
}

export function freighter(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), line = c(1.3), { axles } = wheels, F = bed.floor, W = bed.wide / 2;
  m.wheelShape = lugWheel(wheels.r, wheels.w, c);
  cab(kit, panes, c, line, m, wheels); radiator(kit, c, line); body(kit, c, line, m, size); tail(kit, c, line, bed, size.hook);

  // The frame, its cross members, springs over the axles, shafts, one low exhaust out under the right side.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2;
  for (const s of [1, -1]) {
    kit.box(8.0, 0.1, 0.24, c(0.6), at(-0.5, s * 0.44, 0.98)).box(long - 0.1, 0.09, F - 1.2, c(0.5), at(mid, s * 0.44, (F + 1.08) / 2));
    for (const x of axles) for (const [l, z] of [[1.2, 0.84], [0.9, 0.805], [0.6, 0.77]]) kit.box(l, 0.09, 0.03, DARK, at(x, s * 0.44, z));
  }
  for (const x of [1.3, 0, -0.95, -2.55, -4.3]) kit.box(0.1, 0.88, 0.16, c(0.52), at(x, 0, 0.98));
  kit.rod(0.06, 0.06, axles[0] - axles[2], STEEL, at((axles[0] + axles[2]) / 2, 0, 0.76), 8).box(0.9, 0.4, 0.4, c(0.5), at(1.2, 0, 0.84));
  pipe(kit, [[1.7, -0.3, 0.76], [1.4, -0.3, 0.58], [-0.42, -0.3, 0.58], [-0.62, -0.5, 0.58], [-0.66, -1.12, 0.62]], 0.045, RUST, 8); kit.rod(0.105, 0.105, 0.8, RUST, at(0.35, -0.3, 0.58), 12).box(0.05, 0.09, 0.3, DARK, at(0.0, -0.36, 0.76)).rod(0.032, 0.032, 0.012, SOOTY, at(-0.661, -1.146, 0.622, 0, 0, Math.PI / 2), 8);

  // Under the body, ahead of the rear wheels: a locker with two round doors on the left, a drum of petrol on the right.
  const x0 = 0.18; kit.box(1.5, 0.5, 0.5, c(0.92), at(x0, 1.0, 0.98)).box(1.54, 0.54, 0.03, c(1.1), at(x0, 1.0, 1.235)).box(0.012, 0.51, 0.5, DARK, at(x0, 1.0, 0.98)).box(1.0, 0.3, 0.1, DARK, at(x0, 0.62, 1.1));
  for (const e of [-1, 1]) { roundDoor(kit, [x0 + e * 0.375, 1.25, 0.98], 1, 0.165, c(1.12), c(0.72)); for (const q of [-1, 1]) rivets(kit, [[x0 + e * 0.375 + q * 0.31, 1.25, 0.78], [x0 + e * 0.375 + q * 0.31, 1.25, 1.2]], [0, 1, 0], line, 0.13, 0.026); }
  kit.rod(0.27, 0.27, 1.3, c(0.92), at(x0 + 0.05, -0.98, 0.98), 20).post(0.055, 0.055, 0.1, STEEL, at(x0 + 0.05, -1.1, 1.24), 8);
  for (const e of [1, -1]) kit.rod(0.27, 0.16, 0.05, c(1.06), at(x0 + 0.05 + e * 0.67, -0.98, 0.98, 0, 0, e > 0 ? 0 : Math.PI), 20).rod(0.28, 0.28, 0.05, DARK, at(x0 + 0.05 + e * 0.4, -0.98, 0.98), 20).box(0.06, 0.56, 0.08, DARK, at(x0 + 0.05 + e * 0.4, -0.72, 1.2));

  if (version === 'covered') tilt(kit, c, line, bed);
  else { load(kit, F, W); for (const s of [1, -1]) for (const x of [-4.4, -3.0, -1.55, -0.1, 1.1]) kit.box(0.09, 0.03, 0.09, STEEL, at(x, s * (W + 0.03), F + bed.high - 0.12)); }
  m._number(m.frame, 0.46, at(-0.22, W + 0.03, F + 0.23), at(-0.22, -W - 0.03, F + 0.23));
}
