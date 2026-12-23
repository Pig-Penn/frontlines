// The truck of the second faction (vehicles.js), on four wheels: a house of a cab over the
// engine, round in front like the bows of its tanks and with one lamp as they have, two
// upright exhausts behind it, and a bed with sides of planks under canvas round as a tunnel.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, SOOTY, band, chest, cloth, pipe, prism, roadWheel, seat, slab, steering } from './coachwork.js';
import { half, rivet, rivetRing, rivets, roundDoor, roundLamp, stack } from './riveted.js';
import { crate } from './trucks.js';
import { WHEEL } from './weather.js';

const CAB = { x: 2.4, r: 1.1, rear: 1.42, low: 1.2, belt: 1.72, head: 2.28, roof: 2.42 };       // `x`: where its round front is struck from
const NOSE = { x: 2.85, r: 0.66, low: 0.62 };                       // the narrow part between the front wheels
const FLOOR = 0.98, ARCH = 0.64, DEG = Math.PI / 180;

/** A wall round [x, 0] from angle `from` to `to` in degrees, 0 being ahead, in flats of 15 degrees. */
function wall(kit, { x, r }, z0, z1, from, to, color, thick = 0.035, out = 0) {
  const on = (a, z) => [x + (r + out) * Math.cos(a), (r + out) * Math.sin(a), z], lap = thick * 0.14;       // so that no slit opens between two flats
  for (let d = from; d < to; d += 15) {
    const a = d * DEG - lap, b = (d + 15) * DEG + lap;
    slab(kit, [on(a, z0), on(b, z0), on(b, z1), on(a, z1)], thick, color, [Math.cos((a + b) / 2), Math.sin((a + b) / 2), 0]);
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

  // The nose between the wheels: the radiator behind upright slats, and a bent bar before it.
  const { x: nx, r: nr, low } = NOSE, { x: X, r: R, rear, belt, head, roof } = CAB, sill = CAB.low;
  wall(kit, NOSE, low, sill, -90, 90, c(0.95));
  wall(kit, NOSE, 0.7, 1.13, -60, 60, SOOTY, 0.012, 0.035);
  for (let i = -8; i <= 8; i++) { const a = i * 0.122; kit.box(0.045, 0.03, 0.43, c(1.12), at(nx + (nr + 0.055) * Math.cos(a), (nr + 0.055) * Math.sin(a), 0.915, 0, 0, a)); }
  for (const z of [0.66, 1.13]) wall(kit, NOSE, z, z + 0.055, -75, 75, c(1.06), 0.055, 0.03);
  rivetRing(kit, nx, 0, 0.687, nr + 0.08, 15, line, -1.2, 1.36);
  pipe(kit, Array.from({ length: 11 }, (_, i) => { const a = (i - 5) * 14 * DEG; return [nx + 0.79 * Math.cos(a), 0.79 * Math.sin(a), 0.56]; }), 0.05, c(0.8), 8);
  for (const s of [1, -1]) {
    kit.box(0.2, 0.07, 0.1, c(0.6), at(nx + 0.65, s * 0.3, 0.6)); hook(kit, nx + 0.79, s * 0.3, 0.56, 1, c(0.8));
    for (const [x0, x1, z] of [[rear, 1.86, low], [1.86, nx, 0.96]]) slab(kit, [[x0, s * nr, z], [x1, s * nr, z], [x1, s * nr, sill], [x0, s * nr, sill]], 0.035, c(0.8), [0, s, 0]);          // cut away where the wheels turn
  }

  // The cab stands out over the wheels: its floor, the shelf round it, breast, windscreen and roof.
  kit.box(1.6, 2 * nr, 0.05, c(0.6), at(rear + 0.8, 0, FLOOR - 0.025));
  for (const s of [1, -1]) {
    slab(kit, [[rear, s * (nr - 0.03), sill], [X, s * (nr - 0.03), sill], [X, s * R, sill], [rear, s * R, sill]], 0.03, c(0.7), [0, 0, 1]);
    for (let i = 0; i < 6; i++) {
      const q = (r, x, k) => [x + r * Math.cos(k * 15 * DEG), s * r * Math.sin(k * 15 * DEG), sill], inner = (k) => (k > 5 ? [X, s * (nr - 0.03), sill] : q(nr - 0.04, nx, k));
      slab(kit, [inner(i), q(R, X, i), q(R, X, i + 1), inner(i + 1)], 0.03, c(0.7), [0, 0, 1]);
    }
  }
  wall(kit, CAB, sill, belt, -90, 90, m.paint);
  wall(kit, CAB, sill + 0.03, sill + 0.13, -90, 90, c(1.08), 0.03, 0.03); wall(kit, CAB, belt - 0.05, belt + 0.02, -90, 90, c(1.08), 0.03, 0.03);
  rivetRing(kit, X, 0, sill + 0.08, R + 0.055, 26, line, -1.5, 1.62);
  wall(kit, CAB, belt, head, -90, -60, m.paint); wall(kit, CAB, belt, head, 60, 90, m.paint);
  wall(kit, CAB, head, roof, -90, 90, c(1.02));
  wall(panes, CAB, belt + 0.02, head, -60, 60, GLASS, 0.008, 0.012);
  for (const d of [-60, -30, 0, 30, 60]) { const a = d * DEG, p = (z) => [X + (R + 0.018) * Math.cos(a), (R + 0.018) * Math.sin(a), z]; pipe(kit, [p(belt), p(head)], 0.03, m.paint); }
  for (const s of [1, -1]) { const p = (d, z) => [X + (R + 0.04) * Math.cos(d * DEG), s * (R + 0.04) * Math.sin(d * DEG), z]; pipe(kit, [p(18, head - 0.02), p(8, belt + 0.12)], 0.009, DARK, 4); }        // wipers
  roundLamp(kit, X + R + 0.07, 0, 1.47, 0.15, c(0.95), c(0.75));
  const plan = (r, z, d = 0) => [[rear - 0.03 + d, -r, z], ...half(X, r, z), [rear - 0.03 + d, r, z]];
  kit.add(loft([plan(R + 0.06, roof - 0.02), plan(R + 0.06, roof + 0.03), plan(R - 0.08, roof + 0.13, 0.12), plan(R - 0.45, roof + 0.18, 0.4)]), c(1.05));
  rivetRing(kit, X, 0, roof + 0.005, R + 0.055, 26, line, -1.55, 1.57);
  // A round lid in the roof, to look out for aircraft.
  kit.post(0.33, 0.32, 0.05, c(0.9), at(1.98, 0, roof + 0.195), 18).post(0.28, 0.25, 0.04, c(1.14), at(1.98, 0, roof + 0.235), 18).box(0.05, 0.24, 0.03, DARK, at(1.98, 0, roof + 0.265)).box(0.08, 0.16, 0.06, DARK, at(1.66, 0, roof + 0.2));

  // The sides: a door each, with a round window as a ship has.
  const wx = 1.95, wz = 2.02, wr = 0.27;
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[rear, sill], [X, sill], [X, roof], [rear, roof]].map(([x, z]) => new THREE.Vector2(x, z)));
    shape.holes.push(new THREE.Path().absarc(wx, wz, wr, 0, Math.PI * 2, true));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.04, bevelEnabled: false, curveSegments: 10 }).translate(0, 0, -0.02).rotateX(Math.PI / 2), m.paint, at(0, s * (R + 0.012), 0));
    kit.add(new THREE.TorusGeometry(wr + 0.015, 0.03, 6, 20).rotateX(Math.PI / 2), c(1.14), at(wx, s * (R + 0.035), wz));
    panes.add(new THREE.CylinderGeometry(wr + 0.01, wr + 0.01, 0.008, 20), GLASS, at(wx, s * (R + 0.012), wz));
    for (let i = 0; i < 10; i++) { const a = (i + 0.5) * Math.PI / 5; rivet(kit, [wx + (wr + 0.075) * Math.cos(a), s * (R + 0.032), wz + (wr + 0.075) * Math.sin(a)], [0, s, 0], line, 0.024); }
    const y = s * (R + 0.034);
    for (const x of [1.53, X - 0.06]) kit.box(0.014, 0.012, 1.06, DARK, at(x, y, 1.82));
    for (const z of [1.29, 2.35]) kit.box(X - 0.06 - 1.53, 0.012, 0.014, DARK, at((X + 1.47) / 2, y, z));
    kit.box(0.15, 0.03, 0.035, STEEL, at(1.64, s * (R + 0.05), 1.66));
    for (const z of [1.4, 2.24]) kit.box(0.1, 0.025, 0.055, c(0.75), at(X - 0.06, s * (R + 0.04), z));
    rivets(kit, [[1.47, y - s * 0.002, sill + 0.05], [1.47, y - s * 0.002, roof - 0.04]], [0, s, 0], line, 0.14, 0.026);
    // Steps, a rail to climb by, and a round mirror.
    for (const [z, out] of [[0.68, 1.1], [0.94, 1.08]]) kit.handled(() => kit.box(0.2, 0.44, 0.03, DARK, at(1.55, s * (out - 0.2), z)));
    kit.box(0.04, 0.05, 0.56, DARK, at(1.63, s * 0.86, 0.94));
    const [mx, my] = [X + 0.42, s * (R + 0.06)];
    pipe(kit, [[X + 0.3, s * (R - 0.03), belt + 0.02], [mx, my, belt + 0.12], [mx, my, belt + 0.24]], 0.013, DARK, 5);
    kit.rod(0.06, 0.095, 0.05, DARK, at(mx, my, belt + 0.32, 0, 0, Math.PI), 14).rod(0.08, 0.08, 0.008, GLASS, at(mx - 0.028, my, belt + 0.32), 14);
  }
  kit.box(0.045, 2 * R, sill - FLOOR + 0.5, m.paint, at(rear, 0, (belt + FLOOR) / 2)).box(0.045, 2 * R, roof - 2.18, m.paint, at(rear, 0, (roof + 2.18) / 2));
  for (const s of [1, -1]) kit.box(0.045, R - 0.3, 0.5, m.paint, at(rear, s * (R + 0.3) / 2, 1.95));
  // Inside: the engine's cover between two seats, the dash and the wheel.
  kit.box(1.5, 0.3, 0.4, c(0.7), at(2.55, 0, FLOOR + 0.2)).box(0.12, 2.04, 0.2, c(0.68), at(2.78, 0, 1.6));
  for (const y of [0.32, 0.45, 0.58]) kit.rod(0.04, 0.04, 0.012, GLASS, at(2.71, y, 1.62), 8);
  steering(kit, 2.25, 0.42, 1.68, 0.21, 0.3);
  for (const s of [1, -1]) seat(kit, 2.0, s * 0.42, 1.31, 0.5, LEATHER, 0.52);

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
  m._number(m.frame, 0.5, at(2.02, R + 0.04, 1.5), at(2.02, -R - 0.04, 1.5));
}
