// The tankette of the second faction (vehicles.js), the heavy tank's little sibling: a nose
// plate with ribs between frames that reach ahead of it, a house on it with a round front, a
// drum of a turret for one man, and behind, a cowl with two cylinders across the tail.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { SOOTY, pipe, prism } from './coachwork.js';
import { axleEnd, chute, collar, drum, half, laid, loopTracks, rivetRing, rivets, roundDoor, roundLamp, sideFrame, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const FRAME = { wide: 0.42, foot: [[-1.1, 0.46, 0.4], [0.95, 0.56, 0.5]], horn: [1.47, 0.64, 0.335], tail: [-1.5, 0.5, 0.32] };   // circles the track lies round, [x, z, r]
const HULL = { low: 0.3, fore: 0.92, bow: 0.95, tail: -1.02 };
const HOUSE = { x: 0.3, r: 0.74, rear: -1.0, low: 1.05, roof: 1.4 };        // `x`: where its round front is struck from
const DRUM = { r: 0.58, foot: 0.66, low: 1.46, high: 1.86 };
const ROUND = [...FRAME.foot, FRAME.horn, FRAME.tail], COPPER = '#8a5a3a';

/** A sloped nose with ribs, a bar on two arms before the tracks, the lamp beside the driver's view. */
function ribbedNose(kit, c, W, line) {
  const foot = [1.55, 0.56], head = [1.0, 1.02], dx = foot[0] - head[0], dz = head[1] - foot[1], long = Math.hypot(dx, dz), lean = Math.atan2(dz, dx);
  const on = (u, y, up) => at(head[0] + dx * u + Math.sin(lean) * up, y, head[1] - dz * u + Math.cos(lean) * up, 0, lean), out = [Math.sin(lean), 0, Math.cos(lean)];
  kit.add(prism([[0.5, 0.31], [1.28, 0.31], [1.5, 0.42], foot, head, [0.5, 1.02]], -W + 0.004, W - 0.004), c(1.0));
  for (const y of [-0.4, -0.2, 0, 0.2, 0.4]) kit.box(long * 0.8, 0.035, 0.05, c(1.14), on(0.52, y, 0.02)).box(long * 0.84, 0.075, 0.012, c(0.9), on(0.52, y, 0.004));
  const row = (u) => [-1, 1].map((s) => new THREE.Vector3().setFromMatrixPosition(on(u, s * (W - 0.05), 0)).toArray());
  for (const u of [0.05, 0.96]) rivets(kit, row(u), out, line, 0.1, 0.024);
  for (const s of [1, -1]) {
    const [a, b] = [0.12, 0.92].map((u) => new THREE.Vector3().setFromMatrixPosition(on(u, s * (W - 0.05), 0)).toArray());
    rivets(kit, [a, b], out, line, 0.12, 0.024);
    kit.add(prism([[1.44, 0.4], [1.9, 0.4], [1.98, 0.45], [1.98, 0.5], [1.52, 0.56]], s * 0.42 - 0.022, s * 0.42 + 0.022), c(1.08));
    hook(kit, 1.5, s * 0.2, 0.42, 1, c(0.8));
  }
  kit.rod(0.028, 0.028, 1.96, c(1.12), at(1.96, 0, 0.475, 0, 0, Math.PI / 2), 8);
  roundLamp(kit, 1.13, -0.38, 1.03, 0.095, c(0.95), c(0.75)); kit.box(0.1, 0.05, 0.16, DARK, at(1.1, -0.38, 0.9));
}

/** A cylinder lying across the tail, with domed ends and bands. */
function lying(kit, x, z, r, long, color, dull) {
  kit.rod(r, r, long, color, at(x, 0, z, 0, 0, Math.PI / 2), 16);
  for (const s of [1, -1]) {
    kit.rod(r, r * 0.55, r * 0.45, color, at(x, s * (long / 2 + r * 0.22), z, 0, 0, s * Math.PI / 2), 16).rod(r * 0.24, r * 0.24, 0.05, STEEL, at(x, s * (long / 2 + r * 0.55), z, 0, 0, Math.PI / 2), 8);
    kit.rod(r * 1.07, r * 1.07, 0.035, dull, at(x, s * long * 0.44, z, 0, 0, Math.PI / 2), 16).rod(r * 1.07, r * 1.07, 0.035, dull, at(x, s * long * 0.2, z, 0, 0, Math.PI / 2), 16);
  }
}

/** A rounded cowl over the engine, thick bent pipes down its sides and thin ones over it, into the two cylinders. */
function closedTail(kit, c, W, line) {
  const z = 0.9, rear = HOUSE.rear;
  kit.add(prism([[-1.6, 0.35], [HULL.tail + 0.02, HULL.low], [HULL.tail + 0.02, 0.6], [-1.66, 0.6]], -0.46, 0.46), c(0.85)).box(0.03, 2 * W - 0.1, 0.52, c(0.9), at(rear - 0.01, 0, 1.11));
  kit.rod(0.37, 0.43, 0.56, c(1.0), at(-1.28, 0, z, 0, 0, Math.PI), 22).rod(0.4, 0.42, 0.13, c(1.35), at(-1.3, 0, z, 0, 0, Math.PI), 22);
  kit.rod(0.3, 0.3, 0.014, SOOTY, at(-1.562, 0, z), 20);
  for (let i = 0; i < 5; i++) kit.box(0.02, 0.03, 0.5, c(1.1), at(-1.57, (i - 2) * 0.1, z));
  for (let i = 0; i < 11; i++) { const a = i * Math.PI / 10, y = Math.cos(a), up = Math.sin(a); rivets(kit, [[-1.08, 0.418 * y, z + 0.418 * up], [-1.08, 0.42 * y, z + 0.42 * up]], [0, y, up], line, 0.2, 0.026); }
  for (const h of [1.0, 0.71]) lying(kit, -1.77, h, 0.13, 0.96, c(0.8), DARK);
  for (const s of [1, -1]) {
    kit.box(0.26, 0.04, 0.62, c(0.85), at(-1.68, s * 0.3, 0.74));
    pipe(kit, [[rear, s * 0.46, 1.26], [-1.08, s * 0.47, 1.27], [-1.16, s * 0.49, 1.23], [-1.52, s * 0.52, 0.8], [-1.6, s * 0.52, 0.73], [-1.77, s * 0.5, 0.71]], 0.048, COPPER, 9);
    for (const u of [0.15, 0.85]) kit.rod(0.06, 0.06, 0.035, DARK, at(-1.16 - 0.36 * u, s * (0.49 + 0.03 * u), 1.23 - 0.43 * u, 0, -Math.atan2(0.43, 0.36)), 10);
  }
  for (const y of [-0.07, 0, 0.07]) pipe(kit, [[rear, y, 1.365], [-1.66, y, 1.35], [-1.82, y, 1.31], [-1.92, y, 1.2], [-1.94, y, 0.8], [-1.88, y, 0.71]], 0.02, STEEL, 7);
  kit.box(0.2, 0.24, 0.07, c(1.08), at(-1.12, 0, 1.355)).box(0.04, 0.2, 0.03, DARK, at(-1.55, 0, 1.35));
}

export function cutter(m, kit) {
  const { size } = m, { gun } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, out = W + FRAME.wide, line = c(1.3);
  loopTracks(m, ROUND, { out: W + size.tracks.width / 2 + 0.02, width: size.tracks.width, drive: 3, pitch: 0.165, deep: 0.6 });

  // The hull between the frames, and its nose.
  const { low, fore, bow: B, tail } = HULL;
  kit.add(prism([[tail, low], [B, low], [B, fore], [tail, fore]], -W, W), c(0.92));
  ribbedNose(kit, c, W, line);

  // The house: round in front as the bow is, standing out over the tracks.
  const { x: X, r: R, rear, low: foot, roof } = HOUSE, plan = (r, z, back = rear) => [[back, -r, z], ...half(X, r, z), [back, r, z]];
  kit.add(loft([plan(W - 0.01, fore - 0.02), plan(W - 0.01, foot + 0.01)]), c(0.72));
  kit.add(loft([plan(R - 0.03, foot), plan(R, foot + 0.03), plan(R, roof - 0.05), plan(R - 0.04, roof, rear + 0.03)]), m.paint);
  for (const z of [foot + 0.07, roof - 0.08]) {
    rivetRing(kit, X, 0, z, R - 0.004, 16, line, -Math.PI / 2, Math.PI / 2);
    for (const s of [1, -1]) rivets(kit, [[rear + 0.05, s * R, z], [X, s * R, z]], [0, s, 0], line, 0.14, 0.026);
  }
  for (const s of [1, -1]) {
    laid(kit, [[-0.9, s * R, foot + 0.05], [-0.22, s * R, foot + 0.05], [-0.22, s * R, roof - 0.06], [-0.9, s * R, roof - 0.06]], 0.03, c(1.08), [0, s, 0], 0.13, 0.026);
    slit(kit, at(X + R * Math.cos(1.05), s * R * Math.sin(1.05), 1.24, 0, 0, s * 1.05), c(1.0), SOOTY, 0.2);
  }
  // The driver's slit, wider, under a brow, and the round lid over his head.
  slit(kit, at(X + R * Math.cos(0.3), R * Math.sin(0.3), 1.25, 0, 0, 0.3), c(1.1), SOOTY, 0.3);
  kit.box(0.13, 0.36, 0.022, c(1.15), at(X + (R + 0.04) * Math.cos(0.3), (R + 0.04) * Math.sin(0.3), 1.385, 0, 0.12, 0.3));
  kit.post(0.21, 0.2, 0.03, c(0.85), at(0.72, 0.18, roof + 0.012), 16).post(0.175, 0.165, 0.03, c(1.12), at(0.72, 0.18, roof + 0.035), 16);
  kit.box(0.05, 0.2, 0.025, DARK, at(0.72, 0.18, roof + 0.06)).box(0.07, 0.12, 0.05, DARK, at(0.54, 0.18, roof + 0.03));
  const [tx, , tz] = gun.at;
  kit.post(DRUM.foot - 0.03, DRUM.foot, DRUM.low - roof, c(0.9), at(tx, 0, (roof + DRUM.low) / 2 - 0.005), 24);

  // The frames of the tracks and the plates on them.
  const ridge = (x) => 0.823 + 0.0522 * x;                    // the upper edge of a frame
  for (const s of [1, -1]) {
    sideFrame(kit, ROUND, FRAME.tail[0] + FRAME.tail[2] + 0.02, Math.min(s * W, s * out), Math.max(s * W, s * out), c(0.86));
    const y = s * out, on = (points, depth = y) => points.map(([x, z]) => [x, depth, z]), upper = (x) => [x, ridge(x) - 0.04], plate = (points, thick, k) => laid(kit, on(points), thick, c(k), [0, s, 0], 0.13, 0.028);
    const horn = [[1.4, 0.4], [1.6, 0.52], [1.66, 0.66], [1.55, 0.83]];
    plate([[-1.12, 0.28], [-0.1, 0.28], upper(-0.1), upper(-1.12)], 0.025, 0.98);
    plate([[-0.06, 0.26], [0.98, 0.26], upper(0.98), upper(-0.06)], 0.045, 1.08);
    plate([[1.04, 0.28], ...horn, upper(1.04)], 0.025, 0.98);
    laid(kit, on([[1.2, 0.36], ...horn, upper(1.2)], s * W), 0.02, c(0.96), [0, -s, 0], 0.13, 0.026);
    for (const x of [-0.85, -0.4]) roundDoor(kit, [x, y + s * 0.025, 0.49], s, 0.13, c(1.12), c(0.72));
    for (const x of [-0.9, -0.38, 0.22, 0.74]) chute(kit, x, y + s * (x > 0 ? 0.045 : 0.025), ridge(x) - 0.13, s, c(0.8), 0.6);
    for (let i = 0; i < 7; i++) axleEnd(kit, -1.02 + i * 0.32, y, 0.2, s, 0.055, c(1.0));
  }

  closedTail(kit, c, W, line);
  kit.box(0.08, 0.1, 0.22, c(0.7), at(-1.59, 0, 0.36)); hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));

  // The turret: a drum with a flat roof, a collar in front, a box behind and a lid thrown back.
  const t = new Kit(), z0 = DRUM.low - tz, high = DRUM.high - tz, D = DRUM.r;
  drum(t, D, z0, high, c(0.98), { belt: 0.09, straps: [0.95, -0.95, 2.1, -2.1] });
  collar(t, D - 0.16, D + 0.12, 0.2, c(0.96));
  for (const s of [1, -1]) slit(t, at((D - 0.02) * Math.cos(1.5), s * (D - 0.02) * Math.sin(1.5), 0.05, 0, 0, s * 1.5), c(1.04), SOOTY, 0.2);
  const back = (hw, x, z) => [[-x, hw, z], [-x, -hw, z], [0.12 - D, -hw - 0.04, z], [0.12 - D, hw + 0.04, z]];
  t.add(loft([back(0.27, D + 0.16, z0 + 0.1), back(0.29, D + 0.19, high - 0.09)]), c(0.95)).add(loft([back(0.305, D + 0.2, high - 0.09), back(0.29, D + 0.19, high - 0.06)]), c(1.14));
  const [, chief] = size.seats, hx = chief.x - tx + 0.02, hy = chief.y;
  t.post(0.29, 0.28, 0.05, c(0.9), at(hx, hy, high + 0.02), 18).post(0.25, 0.24, 0.05, c(1.1), at(hx, hy, high + 0.06), 18).post(0.205, 0.205, 0.01, SOOTY, at(hx, hy, high + 0.082), 14);
  t.add(new THREE.CylinderGeometry(0.23, 0.23, 0.035, 16).rotateX(Math.PI / 2), c(1.16), at(hx - 0.31, hy, high + 0.19, 0, -1.1));
  t.post(0.035, 0.035, 0.06, DARK, at(0.32, -0.27, high + 0.02), 8).post(0.11, 0.06, 0.05, c(1.0), at(0.32, -0.27, high + 0.065), 12);                      // the ventilator
  m._mesh(t, m.turret, TURRET);

  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  g.add(new THREE.SphereGeometry(0.155, 12, 8), c(0.8)).rod(0.085, 0.066, 0.42, c(0.88), at(0.33), 12).rod(0.078, 0.078, 0.045, c(0.7), at(0.52), 12);
  g.rod(r * 3.1, r * 2.5, n - 0.5, DARK, at((n + 0.5) / 2), 10).rod(r * 3.6, r * 3.6, 0.07, STEEL, at(n - 0.035), 10).rod(r, r, 0.012, SOOTY, at(n + 0.002), 8);
  m._mesh(g, m.gun, GUN);

  m._number(m.frame, 0.38, at(0.47, out + 0.05, 0.5), at(0.47, -out - 0.05, 0.5));
  const turn = 0.41, side = (s) => at(-D * Math.sin(turn), s * D * Math.cos(turn), 0.03, 0, 0, s * turn);       // laid against the drum behind the slits
  m._number(m.turret, 0.25, side(1), side(-1));
}
