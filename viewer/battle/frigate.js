// The medium tank of the second faction (vehicles.js): plates that cover the upper half of its
// wheels, a turret well forward with a tower for the commander, and behind it the engine
// under a long round cowl that lies along the deck.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, WOOD, hook } from './tanks.js';
import { RUST, SOOTY, pipe, prism } from './coachwork.js';
import { chute, coax, collar, drum, laid, loopTracks, rivet, rivetRing, rivets, roundDoor, roundLamp, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const HORN = [2.95, 0.9, 0.34], TAIL = [-2.92, 0.78, 0.34], ROUND = [[-2.2, 0.42, 0.34], [1.95, 0.62, 0.54], HORN, TAIL];         // circles the track lies round, [x, z, r]
const HULL = { low: 0.44, top: 1.34, bow: 1.98, tail: -2.96, nose: [[2.56, 0.44], [2.9, 0.66], [2.86, 1.06]] }, HOUSE = { rear: -0.82, side: 1.24, front: 1.92, wide: 1.44, brow: 0.78, low: 1.33, roof: 1.68 };
const DRUM = { r: 1.02, foot: 1.1, low: 1.74, high: 2.42 }, COWL = { from: -0.95, to: -2.98, z: 1.18, r: 0.58 };

/** The engine's cowl: a round back along the deck, hoops over it, slots down its sides, a grille at its end. */
function longCowl(kit, c, line) {
  const { from, to, z, r } = COWL, long = from - to, mid = (from + to) / 2;
  kit.rod(r, r, long, c(1.0), at(mid, 0, z), 28).rod(r, r - 0.14, 0.14, c(0.9), at(from + 0.07, 0, z), 28);
  for (const x of [from - 0.12, mid + 0.36, mid - 0.36, to + 0.1]) {
    kit.rod(r + 0.02, r + 0.02, 0.1, c(1.12), at(x, 0, z), 28);
    for (let i = 0; i < 11; i++) { const a = 0.25 + i * (Math.PI - 0.5) / 10; rivet(kit, [x, (r + 0.02) * Math.cos(a), z + (r + 0.02) * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], line, 0.028); }
  }
  for (const x of [mid + 0.73, mid, mid - 0.71]) for (const s of [1, -1]) for (const a of [0.42, 0.68, 0.94]) {
    const place = at(x, s * r * Math.cos(a), z + r * Math.sin(a), s * (Math.PI / 2 - a) * -1);
    kit.box(0.42, 0.09, 0.02, SOOTY, place).box(0.44, 0.05, 0.03, c(1.1), place.clone().multiply(at(0, s * -0.045, 0.025, s * 0.35)));
  }
  kit.rod(r * 0.82, r * 0.82, 0.014, SOOTY, at(to - 0.004, 0, z), 24).rod(0.12, 0.12, 0.05, c(1.0), at(to - 0.02, 0, z), 12);
  for (let i = 0; i < 4; i++) kit.box(0.025, 0.035, r * 1.66, c(1.1), at(to - 0.018, 0, z, i * Math.PI / 4));
}

/** Its hull with the tracks and the cowl, up to the deck at HULL.top; the assault gun has the same. */
export function frigateHull(m, kit, c, line) {
  const { size } = m, W = size.tracks.gauge / 2, out = W + size.tracks.width + 0.06;
  loopTracks(m, ROUND, { out: W + size.tracks.width / 2 + 0.02, width: size.tracks.width, drive: 3, pitch: 0.21, deep: 0.8, rollers: [...[-2.2, -1.46, -0.72, 0.02, 0.76, 1.5].map((x) => [x, 0.42, 0.31]), [2.11, 0.46, 0.31]] });

  // The hull between the tracks, its nose flat, with a lamp in the middle and two round covers on the slope over it.
  const { low, top, bow: B, tail, nose } = HULL, [foot0, chin, lip] = nose, fall = Math.atan2(top - lip[1], lip[0] - B), facing = [Math.sin(fall), 0, Math.cos(fall)];
  kit.add(prism([[tail, low + 0.2], [tail + 0.25, low], foot0, chin, lip, [B, top], [tail, top]], -W, W), c(0.94));
  const slope = (x, y, up = 0) => at(x + facing[0] * up, y, lip[1] + (lip[0] - x) * Math.tan(fall) + facing[2] * up, 0, fall);
  for (const s of [1, -1]) {
    const y = s * 0.48, x = 2.44;
    kit.post(0.33, 0.33, 0.02, c(0.5), slope(x, y, 0.004), 20).post(0.3, 0.285, 0.05, c(1.08), slope(x, y, 0.03), 20).post(0.09, 0.08, 0.05, c(0.9), slope(x, y, 0.07), 12).box(0.05, 0.42, 0.03, DARK, slope(x, y, 0.065));
    for (let i = 0; i < 10; i++) { const a = (i + 0.5) * Math.PI / 5; rivet(kit, [0, 1, 2].map((k) => new THREE.Vector3().setFromMatrixPosition(slope(x + 0.24 * Math.cos(a) * Math.cos(fall), y + 0.24 * Math.sin(a), 0.055)).getComponent(k)), facing, line, 0.026); }
    hook(kit, 2.8, s * 0.72, 0.62, 1, c(0.8));
  }
  laid(kit, [[chin[0], -W + 0.05, chin[1] + 0.02], [chin[0], W - 0.05, chin[1] + 0.02], [lip[0], W - 0.05, lip[1] - 0.03], [lip[0], -W + 0.05, lip[1] - 0.03]], 0.035, c(1.05), [1, 0, 0.1], 0.14, 0.03);
  roundLamp(kit, chin[0] + 0.12, 0, 0.87, 0.12, c(0.95), c(0.75));

  // Boxes inside the tracks, and plates over the upper half of the wheels.
  const ridge = (x) => 1.18 + 0.0204 * x, upper = (x) => [x, ridge(x) - 0.06];
  for (const s of [1, -1]) {
    const y = s * out, on = (points, depth = y) => points.map(([x, z]) => [x, depth, z]), plate = (points, thick, k) => laid(kit, on(points), thick, c(k), [0, s, 0], 0.16, 0.032);
    kit.add(prism([[-2.5, 0.78], [2.35, 0.78], [2.9, 0.68], [3.08, 0.74], [3.19, 0.9], [3.12, 1.08], [2.95, 1.14], [-2.5, 1.04]], Math.min(s * (W - 0.01), y), Math.max(s * (W - 0.01), y)), c(0.86));
    plate([[-2.5, 0.5], [-1.3, 0.5], upper(-1.3), upper(-2.5)], 0.025, 0.98);
    plate([[-1.24, 0.47], [-0.02, 0.47], upper(-0.02), upper(-1.24)], 0.05, 1.08);
    plate([[0.04, 0.5], [1.22, 0.5], upper(1.22), upper(0.04)], 0.025, 0.98);
    plate([[1.28, 0.47], [2.3, 0.47], [2.55, 0.6], upper(2.55), upper(1.28)], 0.05, 1.08);
    plate([[2.62, 0.66], [2.95, 0.66], [3.15, 0.78], [3.21, 0.93], [3.1, 1.12], upper(2.62)], 0.025, 0.98);
    for (const x of [-2.2, -1.6, 0.34, 0.92]) roundDoor(kit, [x, y + s * 0.025, 0.78], s, 0.14, c(1.12), c(0.72));
    for (const x of [-2.15, -1.6, -0.9, -0.35, 0.35, 0.92, 1.65, 2.2]) chute(kit, x, y + s * ((x > -1.25 && x < 0) || x > 1.25 ? 0.05 : 0.025), ridge(x) - 0.14, s, c(0.8), 0.6);
  }

  // Behind: the cowl, one exhaust beside it on the right, a box and a beam's end on the left, a plate over the tail.
  longCowl(kit, c, line);
  const e = -0.84;
  pipe(kit, [[-0.95, -0.5, 1.45], [-0.95, e + 0.06, 1.5], [-1.05, e, 1.5], [-2.95, e, 1.5], [-3.1, e, 1.44], [-3.14, e, 1.2]], 0.045, RUST, 8);
  kit.rod(0.115, 0.115, 1.0, c(0.62), at(-1.75, e, 1.5), 14);
  for (const x of [-1.35, -2.15]) kit.box(0.05, 0.26, 0.05, DARK, at(x, e, 1.375)).rod(0.128, 0.128, 0.04, DARK, at(x, e, 1.5), 14);
  kit.box(1.0, 0.34, 0.24, c(1.04), at(-1.5, 0.83, 1.45)).box(1.03, 0.37, 0.03, c(1.16), at(-1.5, 0.83, 1.58));
  for (const x of [-1.8, -1.2]) kit.box(0.06, 0.03, 0.1, DARK, at(x, 1.01, 1.53));
  kit.handled(() => kit.box(0.7, 0.2, 0.16, WOOD, at(-2.45, 0.85, 1.42))); for (const x of [-2.65, -2.25]) kit.box(0.05, 0.23, 0.19, DARK, at(x, 0.85, 1.42));
  laid(kit, [[tail, -0.75, 0.7], [tail, 0.75, 0.7], [tail, 0.75, 1.12], [tail, -0.75, 1.12]], 0.03, c(1.05), [-1, 0, 0], 0.16, 0.03);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));
  return { out };
}

export function frigate(m, kit) {
  const { gun, seats } = m.size, c = (k) => m._shade(k), line = c(1.3), { out } = frigateHull(m, kit, c, line), { roof } = HOUSE;
  // The house stands out over the tracks, its corners cut off in front.
  const { rear, side, front, wide: O, brow, low: foot } = HOUSE, plan = (d, z) => [[rear + d * 0.5, -O + d, z], [side, -O + d, z], [front - d, -brow, z], [front - d, brow, z], [side, O - d, z], [rear + d * 0.5, O - d, z]];
  kit.add(loft([plan(0.03, foot), plan(0, foot + 0.03), plan(0.03, roof - 0.03), plan(0.07, roof)]), m.paint);
  for (const s of [1, -1]) {
    laid(kit, [[rear + 0.06, s * (O - 0.004), foot + 0.05], [0.16, s * (O - 0.004), foot + 0.05], [0.16, s * (O - 0.03), roof - 0.05], [rear + 0.06, s * (O - 0.03), roof - 0.05]], 0.02, c(1.0), [0, s, 0.08], 0.15, 0.028);
    laid(kit, [[0.22, s * (O - 0.004), foot + 0.05], [side - 0.05, s * (O - 0.004), foot + 0.05], [side - 0.05, s * (O - 0.03), roof - 0.05], [0.22, s * (O - 0.03), roof - 0.05]], 0.035, c(1.08), [0, s, 0.08], 0.15, 0.028);
    const nx = O - brow, ny = front - side, turn = Math.atan2(ny, nx);                 // the cut corner faces `turn` to the side
    slit(kit, at((side + front) / 2 - 0.02, s * ((O + brow) / 2 - 0.02), 1.51, 0, 0, s * turn), c(1.02), SOOTY, 0.24);
    for (const z of [foot + 0.07, roof - 0.07]) rivets(kit, [[side + 0.03, s * (O - 0.02), z], [front - 0.02, s * (brow + 0.02), z]], [nx, s * ny, 0], line, 0.14, 0.028);
  }
  for (const z of [foot + 0.07, roof - 0.07]) rivets(kit, [[front - 0.02, -brow + 0.06, z], [front - 0.02, brow - 0.03, z]], [1, 0, 0], line, 0.14, 0.028);
  const [driver] = seats, dy = driver.y;
  slit(kit, at(front - 0.03, dy, 1.5), c(1.1), SOOTY, 0.36); kit.box(0.14, 0.44, 0.022, c(1.15), at(front + 0.03, dy, 1.65, 0, 0.12));
  kit.add(new THREE.CylinderGeometry(0.13, 0.13, 0.04, 14).rotateZ(Math.PI / 2), c(1.1), at(front, -0.36, 1.5)); kit.rod(0.04, 0.04, 0.07, DARK, at(front + 0.03, -0.36, 1.5), 8);
  kit.post(0.22, 0.21, 0.03, c(0.85), at(1.62, dy, roof + 0.012), 16).post(0.185, 0.175, 0.03, c(1.12), at(1.62, dy, roof + 0.035), 16).box(0.05, 0.2, 0.025, DARK, at(1.62, dy, roof + 0.06));

  // The turret: a drum, a collar, a box behind, and the commander's tower on the left at the back.
  const [tx, , tz] = gun.at, t = new Kit(), z0 = DRUM.low - tz, high = DRUM.high - tz, R = DRUM.r;
  kit.post(DRUM.foot - 0.04, DRUM.foot, DRUM.low - roof, c(0.9), at(tx, 0, (roof + DRUM.low) / 2 - 0.005), 24); rivetRing(kit, tx, 0, roof + 0.03, DRUM.foot - 0.01, 32, line);
  drum(t, R, z0, high, c(0.97), { belt: 0.11, straps: [0.8, -0.8, 1.45, -1.45, 2.35, -2.35] });
  collar(t, R - 0.22, R + 0.16, 0.31, c(0.98)); t.box(0.44, 0.5, 0.04, c(1.12), at(R - 0.24, 0, high + 0.01));
  for (const s of [1, -1]) slit(t, at((R - 0.02) * Math.cos(0.56), s * (R - 0.02) * Math.sin(0.56), 0.05, 0, 0, s * 0.56), c(1.04), SOOTY, 0.22);
  const X = R + 0.42, back = (hw, x, z) => [[-x, hw, z], [-x, -hw, z], [0.15 - R, -hw - 0.07, z], [0.15 - R, hw + 0.07, z]];
  t.add(loft([back(0.46, X - 0.05, z0 + 0.14), back(0.49, X, high - 0.13)]), c(0.96)).add(loft([back(0.505, X + 0.015, high - 0.13), back(0.49, X, high - 0.09)]), c(1.13));
  for (const y of [-0.38, 0.38]) rivets(t, [[-X + 0.035, y, z0 + 0.2], [-X + 0.002, y, high - 0.16]], [-1, 0, 0], line, 0.11, 0.028);
  const chief = seats.find((q) => q.who === 'commander'), hx = chief.x - tx + 0.02, hy = chief.y, tower = 0.27;
  t.post(0.4, 0.4, 0.05, c(0.88), at(hx, hy, high + 0.02), 18).post(0.36, 0.34, tower, c(1.05), at(hx, hy, high + tower / 2), 18).post(0.365, 0.365, 0.035, c(1.16), at(hx, hy, high + tower - 0.01), 18).post(0.24, 0.24, 0.01, SOOTY, at(hx, hy, high + tower + 0.012), 14);
  for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3; t.box(0.02, 0.15, 0.055, SOOTY, at(hx + 0.35 * Math.cos(a), hy + 0.35 * Math.sin(a), high + 0.16, 0, 0, a)); }
  t.add(new THREE.CylinderGeometry(0.27, 0.27, 0.035, 16).rotateX(Math.PI / 2), c(1.16), at(hx - 0.4, hy, high + tower + 0.12, 0, -1.1));
  t.post(0.28, 0.28, 0.04, c(0.88), at(-0.15, -0.5, high + 0.015), 16).post(0.24, 0.23, 0.035, c(1.12), at(-0.15, -0.5, high + 0.045), 16).box(0.2, 0.05, 0.025, DARK, at(-0.15, -0.5, high + 0.07));     // the loader's lid
  t.post(0.14, 0.075, 0.06, c(1.0), at(0.42, -0.36, high + 0.04), 12);
  t.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-0.7, -0.55, high + 0.04), 6).post(0.012, 0.007, 1.8, DARK, at(-0.7, -0.55, high + 0.94), 4).part();
  m._mesh(t, m.turret, TURRET);

  // The gun: a ball in the collar, a jacket, a long tube with a heavy ring at its end.
  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  g.add(new THREE.SphereGeometry(0.24, 14, 9), c(0.8)).rod(0.15, 0.125, 0.8, c(0.9), at(0.44), 14).rod(0.14, 0.14, 0.06, c(0.7), at(0.83), 14);
  g.rod(r * 2.4, r * 1.8, n - 0.8, c(0.84), at((n + 0.8) / 2), 12).rod(r * 2.4, r * 2.4, 0.16, c(0.7), at(n - 0.08), 12).rod(r, r, 0.012, SOOTY, at(n + 0.002), 10);
  coax(g, gun.beside, 0.024);
  m._mesh(g, m.gun, GUN);

  m._number(m.frame, 0.42, at(-0.63, out + 0.06, 0.76), at(-0.63, -out - 0.06, 0.76));
  const turn = 0.33, side2 = (s) => at(-R * Math.sin(turn), s * (R + 0.012) * Math.cos(turn), 0.03, 0, 0, s * turn);
  m._number(m.turret, 0.36, side2(1), side2(-1));
}
