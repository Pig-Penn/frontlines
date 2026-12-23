// The truck of the second faction (vehicles.js), on four wheels: a flat-nosed cab over the
// engine, its grille standing out in front, two upright exhausts behind it, and a bed with
// sides of planks under canvas round as a tunnel.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, SOOTY, along, band, chest, cloth, pipe, prism, roadWheel, seat, slab, steering } from './coachwork.js';
import { rivet, rivets, roundDoor, roundLamp, stack } from './riveted.js';
import { crate } from './trucks.js';
import { WHEEL } from './weather.js';

const CAB = { nose: 3.3, wide: 1.1, round: 0.3, rear: 1.42, foot: 0.72, belt: 1.68, head: 2.3, roof: 2.42, lean: 0.15 };       // `round`: of its corners; the windscreen leans back
const FLOOR = 0.98, ARCH = 0.64, DEG = Math.PI / 180;

/** The outline of the cab from its right side round the nose to its left at height z, `out` metres outside it. */
function outline(z, out = 0) {
  const { nose, wide, round, belt, lean } = CAB, x = nose - round - Math.max(0, z - belt) * lean, y = wide - round, r = round + out;
  const corner = (s) => Array.from({ length: 6 }, (_, i) => { const a = i * Math.PI / 10; return [x + r * Math.sin(a), s * (y + r * Math.cos(a)), z]; });
  return [...corner(-1), ...corner(1).reverse()];
}
const TIP = 5;                                  // the outline's flat front lies between this point and the next

/** Plates along it from z0 to z1; `flat` says whether the front is shut too. */
function skin(kit, z0, z1, color, flat = true, thick = 0.035, out = 0) {
  const low = outline(z0, out), high = outline(z1, out);
  for (let i = 0; i + 1 < low.length; i++) {
    if (i === TIP && !flat) continue;
    const a = low[i], b = low[i + 1], u = 0.007 / Math.hypot(b[0] - a[0], b[1] - a[1]), wider = (p, q) => p.map((v, k) => v - (q[k] - v) * u);        // so that no slit opens between two
    slab(kit, [wider(a, b), wider(b, a), wider(high[i + 1], high[i]), wider(high[i], high[i + 1])], thick, color, [(a[0] + b[0]) / 2 - CAB.rear - 1.2, a[1] + b[1], 0]);
  }
}

/** A tyre on a closed dish with a ring of rivets. */
function dishWheel(r, w, c) {
  const kit = new Kit(), disc = (radius, thick, color, n = 18) => kit.add(new THREE.CylinderGeometry(radius, radius, thick, n), color);
  kit.merge(roadWheel(r, w, c(1.1)), at());
  disc(r * 0.53, w * 0.6, c(1.0)); disc(r * 0.36, w * 0.68, c(0.82)); disc(r * 0.2, w * 0.98, c(1.05), 12); disc(r * 0.09, w * 1.1, STEEL, 6);
  for (const s of [1, -1]) for (let i = 0; i < 10; i++) { const a = i * Math.PI / 5; rivet(kit, [r * 0.445 * Math.cos(a), s * w * 0.3, r * 0.445 * Math.sin(a)], [0, s, 0], STEEL, 0.028); }
  return kit.geometry(WHEEL);
}

export function barge(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), F = bed.floor, W = bed.wide / 2, line = c(1.3), [front, back] = wheels.axles;
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);

  // The frame, its cross members, springs and shaft.
  for (const s of [1, -1]) {
    kit.box(6.3, 0.09, 0.18, c(0.6), at(-0.3, s * 0.42, 0.82)).box(bed.to - bed.from - 0.1, 0.08, 0.32, c(0.5), at((bed.to + bed.from) / 2, s * 0.42, 1.06));
    for (const x of wheels.axles) for (const [long, z] of [[1.0, 0.69], [0.74, 0.655], [0.48, 0.62]]) kit.box(long, 0.08, 0.03, DARK, at(x, s * 0.42, z));
  }
  for (const x of [1.3, 0, -1.2, -2.7, -3.4]) kit.box(0.1, 0.84, 0.14, c(0.52), at(x, 0, 0.82));
  kit.rod(0.05, 0.05, 3.2, STEEL, at(-0.4, 0, 0.6), 8).box(0.8, 0.34, 0.32, c(0.5), at(1.5, 0, 0.72));
  hook(kit, bed.from + 0.02, 0, size.hook[1], -1, c(0.8));

  // The bumper, and the box under the cab between the wheels.
  const { nose, wide: Y, rear, foot, belt, head, roof } = CAB, sill = 1.2, inner = 0.66;
  kit.box(0.07, 2.2, 0.2, c(0.8), at(3.6, 0, 0.6)).box(0.09, 2.2, 0.03, c(1.05), at(3.605, 0, 0.7));
  for (const s of [1, -1]) {
    kit.box(0.7, 0.08, 0.13, c(0.6), at(3.24, s * 0.42, 0.72)); hook(kit, 3.63, s * 0.62, 0.6, 1, c(0.7));
    rivets(kit, [[3.637, s * 0.75, 0.6], [3.637, s * 1.06, 0.6]], [1, 0, 0], line, 0.14, 0.026);
    for (const [x0, x1, z] of [[rear, 1.86, 0.62], [1.86, nose - 0.3, 0.96]]) slab(kit, [[x0, s * inner, z], [x1, s * inner, z], [x1, s * inner, sill], [x0, s * inner, sill]], 0.035, c(0.8), [0, s, 0]);          // cut away where the wheels turn
    slab(kit, [[rear, s * (inner - 0.03), sill], [nose - 0.28, s * (inner - 0.03), sill], [nose - 0.28, s * Y, sill], [rear, s * Y, sill]], 0.03, c(0.7), [0, 0, 1]);
  }
  kit.box(1.7, 2 * inner, 0.05, c(0.6), at(rear + 0.85, 0, FLOOR - 0.025));

  // The nose: flat, with round corners; the grille stands out from it in a housing with a round top.
  skin(kit, foot, belt, m.paint); skin(kit, belt - 0.05, belt + 0.015, c(1.12), true, 0.02, 0.033); skin(kit, foot, foot + 0.07, c(0.85), true, 0.02, 0.033);
  const arch = (w, z0, z1) => [[-w, z0], [w, z0], ...Array.from({ length: 9 }, (_, i) => { const a = i * Math.PI / 8; return [w * Math.cos(a), z1 + w * 0.55 * Math.sin(a)]; })];
  kit.add(along(nose, arch(0.47, 0.72, 1.24), nose + 0.17, arch(0.45, 0.72, 1.23)), c(1.0)).add(along(nose + 0.16, arch(0.45, 0.72, 1.23), nose + 0.21, arch(0.41, 0.75, 1.21)), c(1.14));
  kit.add(along(nose + 0.2, arch(0.36, 0.8, 1.19), nose + 0.216, arch(0.36, 0.8, 1.19)), SOOTY);
  for (let i = -5; i <= 5; i++) { const y = i * 0.062, up = 1.19 + 0.36 * 0.55 * Math.sqrt(1 - (y / 0.36) ** 2); kit.box(0.03, 0.026, up - 0.8, c(1.16), at(nose + 0.225, y, (up + 0.8) / 2)); }
  for (const s of [1, -1]) {
    rivets(kit, [[nose + 0.08, s * 0.462, 0.8], [nose + 0.08, s * 0.462, 1.2]], [0, s, 0], line, 0.13, 0.024);
    kit.rod(0.05, 0.05, 0.16, DARK, at(nose + 0.06, s * 0.74, 1.12), 8); roundLamp(kit, nose + 0.15, s * 0.74, 1.12, 0.125, c(0.95), c(0.75));
  }

  // The windscreen, in two halves that lean back, and the roof with its ribs.
  const screen = (z, out = 0) => nose - (z - belt) * CAB.lean + out;
  skin(kit, belt, head, m.paint, false); skin(kit, head, roof, c(1.02));
  for (const z of [belt + 0.035, head - 0.01]) kit.box(0.05, 1.62, 0.06, m.paint, at(screen(z, 0.012), 0, z, 0, -0.15));
  kit.box(0.05, 0.06, head - belt, m.paint, at(screen((belt + head) / 2, 0.012), 0, (belt + head) / 2, 0, -0.15));
  for (const s of [1, -1]) {
    slab(panes, [[screen(belt + 0.05), s * 0.02, belt + 0.05], [screen(belt + 0.05), s * 0.81, belt + 0.05], [screen(head - 0.03), s * 0.81, head - 0.03], [screen(head - 0.03), s * 0.02, head - 0.03]], 0.008, GLASS, [1, 0, 0]);
    pipe(kit, [[screen(head - 0.04, 0.045), s * 0.42, head - 0.04], [screen(belt + 0.14, 0.03), s * 0.27, belt + 0.14]], 0.009, DARK, 4);
  }
  kit.box(0.16, 1.66, 0.022, c(1.1), at(screen(head, 0.1), 0, head + 0.03, 0, 0.12));                             // a brow over it
  const plan = (z, out, d = 0) => { const o = outline(roof, out); return [[rear - 0.03 + d, -Y - out, z], ...o.map(([x, y]) => [x, y, z]), [rear - 0.03 + d, Y + out, z]]; };
  kit.add(loft([plan(roof - 0.02, 0.05), plan(roof + 0.03, 0.05), plan(roof + 0.1, -0.05, 0.07), plan(roof + 0.13, -0.2, 0.2)]), c(1.05));
  for (const y of [-0.6, -0.2, 0.2, 0.6]) kit.box(1.3, 0.045, 0.03, c(1.14), at(2.26, y, roof + 0.135));

  // The sides: cut out over the wheel, with a door each.
  const hub = wheels.r, cutR = 0.67, glass = (path) => path.moveTo(1.66, 1.75).lineTo(1.66, 2.25).lineTo(2.2, 2.25).quadraticCurveTo(2.55, 2.24, 2.58, 1.9).lineTo(2.58, 1.75).lineTo(1.66, 1.75);
  for (const s of [1, -1]) {
    const shape = new THREE.Shape(), a0 = Math.asin((0.86 - hub) / cutR), a1 = Math.asin((foot - hub) / cutR), X = nose - CAB.round;
    shape.moveTo(rear, 0.86).lineTo(front - cutR * Math.cos(a0), 0.86).absarc(front, hub, cutR, Math.PI - a0, a1, true).lineTo(X, foot).lineTo(X, belt).lineTo(X - (roof - belt) * CAB.lean, roof).lineTo(rear, roof).lineTo(rear, 0.86);
    shape.holes.push(glass(new THREE.Path()));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.04, bevelEnabled: false, curveSegments: 10 }).translate(0, 0, -0.02).rotateX(Math.PI / 2), m.paint, at(0, s * (Y + 0.014), 0));
    panes.add(new THREE.ExtrudeGeometry(glass(new THREE.Shape()), { depth: 0.008, bevelEnabled: false, curveSegments: 6 }).rotateX(Math.PI / 2), GLASS, at(0, s * (Y + 0.012), 0));
    pipe(kit, [...glass(new THREE.Path()).getPoints(6)].map(({ x, y: z }) => [x, s * (Y + 0.036), z]), 0.016, c(1.14), 5);
    const y = s * (Y + 0.036), seam = (x0, z0, x1, z1) => kit.box(Math.abs(x1 - x0) + 0.014, 0.01, Math.abs(z1 - z0) + 0.014, DARK, at((x0 + x1) / 2, y, (z0 + z1) / 2));
    seam(1.54, 1.0, 1.54, 2.34); seam(1.54, 2.34, 2.68, 2.34); seam(2.68, 1.24, 2.68, 2.34);
    kit.box(X - rear, 0.02, 0.05, c(1.12), at((X + rear) / 2, y, belt - 0.018));
    kit.box(0.16, 0.035, 0.035, STEEL, at(1.68, s * (Y + 0.055), 1.55));
    for (const z of [1.42, 2.18]) kit.box(0.1, 0.03, 0.055, c(0.75), at(2.68, s * (Y + 0.04), z));
    rivets(kit, [[1.47, s * (Y + 0.032), 0.94], [1.47, s * (Y + 0.032), 2.36]], [0, s, 0], line, 0.16, 0.024);
    // Steps, and a round mirror on a stalk.
    for (const [z, out] of [[0.62, 1.1], [0.84, 1.08]]) kit.handled(() => kit.box(0.2, 0.44, 0.03, DARK, at(1.55, s * (out - 0.2), z)));
    kit.box(0.04, 0.05, 0.56, DARK, at(1.63, s * 0.86, 0.9));
    const [mx, my] = [3.18, s * (Y + 0.06)];
    pipe(kit, [[3.1, s * (Y - 0.03), belt + 0.02], [mx, my, belt + 0.12], [mx, my, belt + 0.24]], 0.013, DARK, 5);
    kit.rod(0.06, 0.095, 0.05, DARK, at(mx, my, belt + 0.32, 0, 0, Math.PI), 14).rod(0.08, 0.08, 0.008, GLASS, at(mx - 0.028, my, belt + 0.32), 14);
  }
  kit.box(0.045, 2 * Y, 1.0, m.paint, at(rear, 0, 1.25)).box(0.045, 2 * Y, roof - 2.18, m.paint, at(rear, 0, (roof + 2.18) / 2));
  for (const s of [1, -1]) kit.box(0.045, Y - 0.3, 0.5, m.paint, at(rear, s * (Y + 0.3) / 2, 1.95));
  // Inside: the engine's cover between two seats, the dash and the wheel.
  kit.box(1.6, 0.3, 0.4, c(0.7), at(2.45, 0, FLOOR + 0.2)).box(0.14, 2.1, 0.2, c(0.68), at(2.92, 0, 1.58));
  for (const y of [0.32, 0.45, 0.58]) kit.rod(0.04, 0.04, 0.012, GLASS, at(2.845, y, 1.6), 8);
  steering(kit, 2.45, 0.42, 1.68, 0.21, 0.36);
  for (const s of [1, -1]) seat(kit, 2.2, s * 0.42, 1.31, 0.5, LEATHER, 0.52);

  // Mudguards: round over the front wheels; behind, a riveted plate also covers the upper half of the wheel.
  for (const x of [front, back]) {
    const arc = Array.from({ length: 11 }, (_, i) => { const a = i * Math.PI / 10; return [x + ARCH * Math.cos(a), wheels.r + ARCH * Math.sin(a)]; });
    for (const s of [1, -1]) {
      kit.handled(() => band(kit, arc, s * 1.02, 0.36, c(0.94), 0.028));
      if (x === front) { pipe(kit, arc.map(([px, z]) => [px, s * 1.195, z]), 0.018, c(1.12), 6); continue; }
      const y = s * 1.21, plate = prism([...arc, [x - ARCH, wheels.r - 0.06], [x + ARCH, wheels.r - 0.06]], y - 0.014, y + 0.014);
      kit.add(plate, c(1.02)).box(2 * ARCH + 0.03, 0.05, 0.035, c(1.14), at(x, y, wheels.r - 0.05));
      rivets(kit, arc.map(([px, z]) => [x + (px - x) * 0.91, y + s * 0.014, wheels.r + (z - wheels.r) * 0.91]), [0, s, 0], line, 0.16, 0.026);
      for (const [px, wide] of [[back + ARCH - 0.04, 0.05], [back - ARCH + 0.04, 0.05]]) kit.box(wide, 0.7, 0.05, DARK, at(px, s * 0.8, 0.86));
    }
  }

  // Behind the cab the spare wheel between the exhausts; under the bed a locker on the left and a drum of petrol on the right.
  kit.merge(m.wheelShape, at(1.21, 0, 1.72, 0, 0, Math.PI / 2)).box(0.12, 0.3, 0.32, DARK, at(1.21, 0, 1.04));
  for (const s of [1, -1]) {
    stack(kit, [[1.21, s * 0.44, 0.78], [1.21, s * 0.86, 0.8], [1.21, s * 0.97, 0.9], [1.21, s * 0.97, 2.86]], 1.95, 0.085, 0.86, c(0.62));
    kit.box(0.24, 0.05, 0.05, DARK, at(1.32, s * 0.97, 2.2));
  }
  kit.box(1.7, 0.5, 0.52, c(0.92), at(0.02, 0.88, 0.9)).box(1.74, 0.54, 0.035, c(1.1), at(0.02, 0.88, 1.17)).box(0.012, 0.51, 0.53, DARK, at(0.02, 0.88, 0.9));
  for (const x of [-0.4, 0.44]) { roundDoor(kit, [x, 1.13, 0.9], 1, 0.17, c(1.12), c(0.72)); for (const e of [-1, 1]) rivets(kit, [[x + e * 0.34, 1.13, 0.7], [x + e * 0.34, 1.13, 1.12]], [0, 1, 0], line, 0.13, 0.026); }
  kit.rod(0.27, 0.27, 1.24, c(0.92), at(0.06, -0.86, 0.88), 18);
  for (const e of [1, -1]) {
    kit.rod(0.27, 0.16, 0.05, c(1.06), at(0.06 + e * 0.64, -0.86, 0.88, 0, 0, e > 0 ? 0 : Math.PI), 18).rod(0.28, 0.28, 0.05, DARK, at(0.06 + e * 0.38, -0.86, 0.88), 18).box(0.06, 0.4, 0.07, DARK, at(0.06 + e * 0.38, -0.62, 1.08));
  }
  kit.post(0.05, 0.05, 0.07, STEEL, at(0.06, -0.98, 1.13), 8); chest(kit, -0.92, -0.9, 0.7, [0.36, 0.42, 0.36], c(0.9), c(1.1)); kit.box(0.2, 0.7, 0.06, DARK, at(-0.92, -0.76, 1.11));

  // The bed: planks, and sides of planks too, held by steel straps.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2, high = bed.high, boards = [0, 1, 2, 3].map((i) => F + 0.02 + high * (i + 0.5) / 4), tone = (i) => ['#6f5a38', PLANK, '#776038', '#87704a'][i % 4];
  for (let i = 0; i < 7; i++) kit.handled(() => kit.box(long, 2 * W / 7 - 0.012, 0.045, tone(i), at(mid, -W + (i + 0.5) * 2 * W / 7, F - 0.022)));
  for (let x = bed.from + 0.2; x < bed.to; x += 0.68) kit.box(0.09, 2 * W, 0.1, c(0.58), at(x, 0, F - 0.095));
  for (const s of [1, -1]) {
    kit.box(long, 0.055, 0.11, c(0.85), at(mid, s * W, F - 0.03)).box(long + 0.02, 0.06, 0.035, c(1.1), at(mid, s * W, F + high + 0.03));
    boards.forEach((z, i) => kit.box(long - 0.03, 0.04, high / 4 - 0.014, tone(i + (s > 0 ? 0 : 1)), at(mid, s * W, z)));
    for (let i = 0; i < 6; i++) {
      const x = bed.from + 0.08 + i * (long - 0.16) / 5;
      kit.box(0.08, 0.022, high + 0.08, c(0.95), at(x, s * (W + 0.03), F + high / 2));
      for (const z of boards) rivet(kit, [x, s * (W + 0.041), z], [0, s, 0], line, 0.024);
    }
  }
  for (const [x, way] of [[bed.to, 1], [bed.from, -1]]) {
    boards.forEach((z, i) => kit.box(0.04, 2 * W - 0.03, high / 4 - 0.014, tone(i + 2), at(x, 0, z)));
    kit.box(0.055, 2 * W, 0.035, c(1.1), at(x, 0, F + high + 0.03));
    for (const y of [-0.85, 0, 0.85]) { kit.box(0.022, 0.08, high + 0.08, c(0.95), at(x + way * 0.03, y, F + high / 2)); for (const z of boards) rivet(kit, [x + way * 0.041, y, z], [way, 0, 0], line, 0.024); }
  }
  for (const s of [1, -1]) {
    kit.box(0.07, 0.05, 0.1, STEEL, at(bed.from - 0.04, s * 0.85, F - 0.03)).box(0.05, 0.12, 0.08, DARK, at(bed.from - 0.01, s * 1.02, F - 0.1)).box(0.012, 0.09, 0.05, '#7c2a20', at(bed.from - 0.04, s * 1.02, F - 0.1));
  }
  // Hoops of half a circle, and the canvas on them, hanging in between.
  const zc = F + high - 0.02, hoop = (x, r, foot = 0) => [[x, W + 0.035, zc - foot], ...Array.from({ length: 13 }, (_, i) => { const a = i * Math.PI / 12; return [x, r * Math.cos(a), zc + 0.02 + r * Math.sin(a)]; }), [x, -W - 0.035, zc - foot]];
  const bows = Array.from({ length: 5 }, (_, i) => bed.from + 0.05 + i * (long - 0.1) / 4), gap = bows[1] - bows[0], H = W + 0.03;
  for (const x of bows) pipe(kit, hoop(x, W - 0.01).slice(1, -1), 0.022, STEEL, 6);
  if (version === 'covered') {
    const rows = bows.flatMap((x, i) => (i ? [hoop(x - gap * 0.8, H - 0.045, 0.1), hoop(x - gap * 0.5, H - 0.075, 0.06), hoop(x - gap * 0.2, H - 0.045, 0.1), hoop(x, H, 0.14)] : [hoop(x, H, 0.14)]));
    cloth(kit, rows, CANVAS);
    kit.cloth(() => { for (const x of bows) pipe(kit, hoop(x, H + 0.004).slice(1, -1), 0.022, '#696246', 5); });
    const end = hoop(bows[4], H).slice(1, -1);
    cloth(kit, [end, end.map(([x, y]) => [x, y, zc - 0.03])], '#6d6748');                                 // shut in front
    for (const s of [1, -1]) {                                                 // behind, two flaps, each tied back to its side
      const edge = [[90, 0, 1.0], [75, 0.09, 0.8], [60, 0.26, 0.58], [45, 0.5, 0.38], [30, 0.72, 0.24], [15, 0.8, 0.12], [0, 0.74, -0.06]], x = bows[0];
      cloth(kit, [edge.map(([a]) => [x, s * H * Math.cos(a * DEG), zc + 0.02 + H * Math.sin(a * DEG)]), edge.map(([, y, z], i) => [x - 0.03 * (i % 2), s * y, zc + 0.02 + z * H])], s > 0 ? '#736c4c' : '#6d6748');
      const n = 8, y = s * (W + 0.055), foot = (i) => [bed.from + 0.12 + i * (long - 0.24) / n, y, i % 2 ? F + 0.06 : zc - 0.08];
      pipe(kit, Array.from({ length: n + 1 }, (_, i) => foot(i)), 0.01, '#3f3a29', 4);                    // the rope, to and fro
      for (let i = 1; i < n; i += 2) kit.box(0.05, 0.03, 0.05, STEEL, at(foot(i)[0], s * (W + 0.04), F + 0.05));
    }
  } else {
    for (const s of [1, -1]) {                                                 // benches, and what lies between
      kit.handled(() => kit.box(3.0, 0.32, 0.04, WOOD, at(-1.85, s * 0.92, F + 0.44)));
      for (const x of [-3.2, -1.85, -0.5]) kit.box(0.05, 0.28, 0.42, DARK, at(x, s * 0.92, F + 0.21));
    }
    crate(kit, 0.45, 0.55, F, 0.8, 0.8, 0.6, 0.04); crate(kit, 0.45, -0.5, F, 0.75, 0.9, 0.5, -0.05); crate(kit, 0.45, 0.45, F + 0.63, 0.6, 0.5, 0.36, 0.15);
    for (const [x, y] of [[-0.35, 0.3], [-0.38, -0.32]]) { kit.post(0.27, 0.27, 0.84, '#4d5338', at(x, y, F + 0.42), 14); for (const z of [0.03, 0.28, 0.56, 0.81]) kit.post(0.282, 0.282, 0.03, '#3d4230', at(x, y, F + z), 14); }
    chest(kit, -1.4, 0.05, F, [0.7, 0.36, 0.28], '#4d5338', '#565d40');
    kit.cloth(() => kit.rod(0.15, 0.15, 1.2, CANVAS, at(-2.6, 0, F + 0.15, 0, 0, 1.45), 10));
  }
  m._number(m.frame, 0.5, at(2.1, Y + 0.04, 1.42), at(2.1, -Y - 0.04, 1.42));
}
