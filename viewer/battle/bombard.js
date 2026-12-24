// The assault gun of the second faction (vehicles.js): plates that cover the upper half of its wheels, the engine
// behind under a long round cowl, and in front a closed house with a round front of flat plates, in it a short,
// very thick gun. Its hull is the one the medium tank had before it was drawn again.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { RUST, SOOTY, pipe, prism } from './coachwork.js';
import { chute, collar, laid, loopTracks, rivet, rivets, roundDoor, roundLamp, slit } from './riveted.js';
import { GUN } from './weather.js';

const HORN = [2.95, 0.9, 0.34], TAIL = [-2.92, 0.78, 0.34], ROUND = [[-2.2, 0.42, 0.34], [1.95, 0.62, 0.54], HORN, TAIL];         // circles the track lies round, [x, z, r]
const HULL = { low: 0.44, top: 1.34, bow: 1.98, tail: -2.96, nose: [[2.56, 0.44], [2.9, 0.66], [2.86, 1.06]] }, COWL = { from: -0.95, to: -2.98, z: 1.18, r: 0.58 };
const HOUSE = { rear: -0.84, middle: 0.5, low: 1.33, roof: 2.3, foot: 1.42, head: 1.24 }, FLATS = 12;           // `middle`: where its round front is struck from; half as wide as `foot` below and `head` above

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

/** Its hull with the tracks and the cowl, up to the deck at HULL.top. */
function chassis(m, kit, c, line) {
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

export function bombard(m, kit) {
  const { size } = m, { gun, seats } = size, c = (k) => m._shade(k), line = c(1.3), { out } = chassis(m, kit, c, line);
  const { rear, middle, low, roof, foot, head } = HOUSE, [gx, , gz] = gun.at, lean = (foot - head) / (roof - low), wide = (z) => foot - (z - low) * lean;
  // The house: upright behind, its sides leaning in, its front in flats round a half circle.
  const plan = (z, less = 0) => { const r = wide(z) - less, ring = Array.from({ length: FLATS + 1 }, (_, i) => { const a = (i / FLATS - 0.5) * Math.PI; return [middle + r * Math.cos(a), r * Math.sin(a), z]; }); return [[rear + less, -r, z], ...ring, [rear + less, r, z]]; };
  kit.add(loft([plan(low), plan(roof - 0.05), plan(roof, 0.06)]), m.paint).add(loft([plan(low - 0.01, -0.035), plan(low + 0.1, -0.035)]), c(0.86));
  const flat = (i, u, z, up = 0) => {                                             // a point on flat i, u from -1 to 1 across it, `up` over it
    const step = Math.PI / FLATS, a = (i + 0.5) * step - Math.PI / 2, r = wide(z), near = r * Math.cos(step / 2) + up, y = u * r * Math.sin(step / 2);
    return [middle + near * Math.cos(a) - y * Math.sin(a), near * Math.sin(a) + y * Math.cos(a), z + up * lean];
  };
  for (let i = 0; i < FLATS; i++) {
    const a = (i + 0.5) * Math.PI / FLATS - Math.PI / 2, facing = [Math.cos(a), Math.sin(a), lean], ahead = Math.abs(i - (FLATS - 1) / 2) < 2;
    // Plates on every other pair of flats; the gun's own plate takes the four in the middle.
    if (!ahead) laid(kit, [flat(i, -0.86, low + 0.15), flat(i, 0.86, low + 0.15), flat(i, 0.86, roof - 0.11), flat(i, -0.86, roof - 0.11)], i % 2 ? 0.045 : 0.025, c(i % 2 ? 1.08 : 1.0), facing, 0.17, 0.032);
    for (const u of [-0.5, 0.5]) rivet(kit, flat(i, u, low + 0.05, 0.036), facing, line, 0.032);
  }
  for (const s of [1, -1]) {
    const y = (z) => s * (wide(z) - 0.004), plate = (x0, x1, thick, k) => laid(kit, [[x0, y(low + 0.15), low + 0.15], [x1, y(low + 0.15), low + 0.15], [x1, y(roof - 0.11), roof - 0.11], [x0, y(roof - 0.11), roof - 0.11]], thick, c(k), [0, s, lean], 0.17, 0.032);
    plate(rear + 0.08, -0.2, 0.025, 1.0); plate(-0.13, middle - 0.06, 0.045, 1.08);
    rivets(kit, [[rear + 0.06, s * (foot + 0.03), low + 0.05], [middle, s * (foot + 0.03), low + 0.05]], [0, s, 0], line, 0.17, 0.032);
    const z = 1.86; roundDoor(kit, [-0.5, y(z) + s * 0.02, z], s, 0.17, c(1.12), c(0.72)); slit(kit, at(0.16, y(2.0) + s * 0.05, 2.0, 0, 0, s * Math.PI / 2), c(1.02), SOOTY, 0.24);
  }
  // In front a thick plate round the gun's collar, and the driver's slit beside it.
  const nose = middle + foot * Math.cos(Math.PI / 24) - 0.02, face = (z) => nose - (z - low) * lean;
  laid(kit, [[face(1.45), -0.62, 1.45], [face(1.45), 0.46, 1.45], [face(2.18), 0.46, 2.18], [face(2.18), -0.62, 2.18]].map(([x, y, z]) => [x + 0.02, y * 0.85, z]), 0.07, c(1.06), [1, 0, lean], 0.15, 0.036);
  const g0 = new Kit(); collar(g0, -0.42, 0.24, 0.4, c(0.98)); kit.merge(g0.geometry(), at(gx, 0, gz));
  const spot = (up) => flat(8, 0, 1.92, up), turn = (8.5) * Math.PI / FLATS - Math.PI / 2;
  slit(kit, at(...spot(0.0), 0, 0, turn), c(1.12), SOOTY, 0.26); kit.box(0.13, 0.32, 0.022, c(1.16), at(...spot(0.06), 0, 0.1, turn).multiply(at(0, 0, 0.13)));

  // The roof: a low tower for the commander, a lid for the loader, a sight's cover, and a dome that draws the smoke out.
  const chief = seats.find((q) => q.who === 'commander'), [hx, hy] = [chief.x + 0.02, chief.y], tower = 0.18, lid = (x, y, r) => kit.post(r + 0.04, r + 0.04, 0.04, c(0.88), at(x, y, roof + 0.015), 16).post(r, r - 0.01, 0.035, c(1.12), at(x, y, roof + 0.045), 16);
  kit.post(0.4, 0.4, 0.05, c(0.88), at(hx, hy, roof + 0.02), 18).post(0.36, 0.34, tower, c(1.05), at(hx, hy, roof + tower / 2), 18).post(0.365, 0.365, 0.035, c(1.16), at(hx, hy, roof + tower - 0.01), 18).post(0.24, 0.24, 0.01, SOOTY, at(hx, hy, roof + tower + 0.012), 14);
  for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3; kit.box(0.02, 0.15, 0.05, SOOTY, at(hx + 0.352 * Math.cos(a), hy + 0.352 * Math.sin(a), roof + 0.1, 0, 0, a)); }
  kit.add(new THREE.CylinderGeometry(0.27, 0.27, 0.035, 16).rotateX(Math.PI / 2), c(1.16), at(hx - 0.4, hy, roof + tower + 0.12, 0, -1.1));
  lid(-0.3, -0.55, 0.27); kit.box(0.2, 0.05, 0.025, DARK, at(-0.3, -0.55, roof + 0.07));
  kit.post(0.22, 0.2, 0.05, c(0.9), at(0.62, -0.42, roof + 0.02), 16).add(new THREE.SphereGeometry(0.19, 14, 5, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2).scale(1, 1, 0.55), c(1.08), at(0.62, -0.42, roof + 0.05));
  kit.box(0.26, 0.2, 0.12, c(1.0), at(0.86, 0.42, roof + 0.05)).box(0.02, 0.14, 0.06, SOOTY, at(0.992, 0.42, roof + 0.06));
  for (const [x, y] of [[1.1, 0.0], [-0.72, -1.0], [-0.72, 1.0]]) kit.post(0.035, 0.035, 0.07, DARK, at(x, y, roof + 0.02), 8);
  // Behind: a riveted plate and rungs beside it.
  laid(kit, [[rear, -0.95, low + 0.62], [rear, 0.95, low + 0.62], [rear, 0.95, roof - 0.1], [rear, -0.95, roof - 0.1]], 0.025, c(1.04), [-1, 0, 0], 0.17, 0.032);
  for (const z of [1.5, 1.72, 1.94, 2.16]) kit.box(0.06, 0.3, 0.03, DARK, at(rear - 0.03, 1.06 - (z - low) * lean, z));
  kit.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-0.62, -0.95, roof + 0.02), 6).post(0.012, 0.007, 1.8, DARK, at(-0.62, -0.95, roof + 0.92), 4).part();

  // The gun: a ball in the collar, a sleeve with hoops, a tube as wide as a bucket.
  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  g.add(new THREE.SphereGeometry(0.27, 14, 9), c(0.8)).rod(0.215, 0.2, 0.75, c(0.92), at(0.4), 18);
  for (const x of [0.44, 0.59, 0.74]) g.rod(0.225, 0.225, 0.05, c(0.74), at(x), 18);
  g.rod(r * 2.05, r * 1.85, n - 0.75, c(0.84), at((n + 0.75) / 2), 18).rod(r * 2.3, r * 2.3, 0.14, c(0.72), at(n - 0.07), 18).rod(r, r, 0.012, SOOTY, at(n + 0.002), 14);
  for (const s of [1, -1]) g.box(0.05, 0.05, 0.05, STEEL, at(0.68, s * 0.225, 0.0));
  m._mesh(g, m.gun, GUN);
  m._number(m.frame, 0.42, at(-0.63, out + 0.06, 0.76), at(-0.63, -out - 0.06, 0.76));
}
