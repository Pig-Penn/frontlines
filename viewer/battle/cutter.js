// The tankette of the second faction (vehicles.js), the heavy tank's little sibling: the
// same round bow between frames that reach ahead of it, a house on it with a round front, a
// drum of a turret for one man, and behind, in the open, an aircraft's round engine in a cage.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { RUST, SOOTY, pipe, prism } from './coachwork.js';
import { axleEnd, bowBand, chute, collar, drum, half, laid, loopTracks, rivetRing, rivets, roundBow, roundDoor, roundLamp, sideFrame, slit, stack } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const FRAME = { wide: 0.42, foot: [[-1.1, 0.46, 0.4], [0.95, 0.56, 0.5]], horn: [1.47, 0.64, 0.335], tail: [-1.5, 0.5, 0.32] };   // circles the track lies round, [x, z, r]
const HULL = { low: 0.3, fore: 0.92, bow: 0.95, round: 0.58, tail: -1.02 };
const HOUSE = { x: 0.3, r: 0.74, rear: -1.0, low: 1.05, roof: 1.4 };        // `x`: where its round front is struck from
const DRUM = { r: 0.58, foot: 0.66, low: 1.46, high: 1.86 };
const ENGINE = { z: 0.93, x: -1.5, r: 0.44, cowl: 0.5 };
const ROUND = [...FRAME.foot, FRAME.horn, FRAME.tail], IRON = '#62635d', FIN = '#2f302d', COPPER = '#8a5a3a';

/** A round engine about a line along x, the shaft's end to the rear: nine cylinders with fins, and the ring that takes their smoke. */
function engine(kit) {
  const { x, z, r } = ENGINE, out = (a, d, dx = 0) => at(x + dx, d * Math.sin(a), z + d * Math.cos(a), -a);
  kit.rod(0.19, 0.19, 0.42, IRON, at(x + 0.06, 0, z), 18).rod(0.08, 0.17, 0.12, '#74756e', at(x - 0.21, 0, z), 18).rod(0.045, 0.045, 0.08, STEEL, at(x - 0.29, 0, z), 10);
  for (let i = 0; i < 9; i++) {
    const a = i * Math.PI * 2 / 9;
    kit.post(0.062, 0.062, r - 0.17, IRON, out(a, (r + 0.17) / 2 - 0.02), 10);
    for (let k = 0; k < 5; k++) kit.post(0.088, 0.088, 0.016, FIN, out(a, 0.21 + k * 0.038), 10);
    kit.box(0.17, 0.12, 0.05, '#74756e', out(a, r - 0.035)).box(0.05, 0.04, 0.03, DARK, out(a, r - 0.005, -0.05));
    kit.post(0.011, 0.011, 0.24, STEEL, out(a, 0.29, -0.115), 5);                                   // the rod that lifts the valve
    kit.rod(0.026, 0.026, 0.16, COPPER, out(a, r - 0.07, 0.12), 7);
  }
  kit.add(new THREE.TorusGeometry(r - 0.07, 0.036, 7, 27).rotateY(Math.PI / 2), COPPER, at(x + 0.19, 0, z));
}

export function cutter(m, kit) {
  const { size } = m, { gun } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, out = W + FRAME.wide, line = c(1.3);
  loopTracks(m, ROUND, { out: W + size.tracks.width / 2 + 0.02, width: size.tracks.width, drive: 3, pitch: 0.165, deep: 0.6 });

  // The hull between the frames, and its bow.
  const { low, fore, bow: B, round: Q, tail } = HULL;
  kit.add(prism([[tail, low], [B, low], [B, fore], [tail, fore]], -W, W), c(0.92));
  roundBow(kit, B, Q, low, fore, m.paint, 0.5);
  bowBand(kit, m, B, Q, 0.62, 0.15, [-0.04, 0.04], 14);
  kit.rod(0.05, 0.05, 0.1, c(0.75), at(B + Q, 0, 0.62), 8); roundLamp(kit, B + Q + 0.1, 0, 0.62, 0.115, c(0.95), c(0.75));
  for (const s of [1, -1]) hook(kit, B + Q - 0.1, s * 0.3, low + 0.11, 1, c(0.8));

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

  // Behind: the engine on a shelf, a cowl round its front, an exhaust up each side, and a cage of bars.
  const { z: ez, cowl } = ENGINE;
  kit.add(prism([[-1.66, 0.35], [tail + 0.02, low], [tail + 0.02, 0.46], [-1.74, 0.46]], -0.46, 0.46), c(0.85));
  kit.box(0.5, 0.3, 0.16, c(0.7), at(-1.4, 0, 0.53)).box(0.03, 2 * W - 0.1, roof - fore + 0.04, c(0.9), at(rear - 0.01, 0, (roof + fore) / 2 - 0.05));
  engine(kit);
  kit.rod(cowl - 0.04, cowl, 0.24, c(1.02), at(-1.12, 0, ez), 24).rod(cowl + 0.015, cowl + 0.015, 0.035, c(1.3), at(-1.235, 0, ez), 24).rod(cowl - 0.05, cowl - 0.05, 0.012, SOOTY, at(-1.256, 0, ez), 24);
  for (let i = 0; i < 16; i++) { const a = (i + 0.5) * Math.PI / 8; rivets(kit, [[-1.15, (cowl - 0.01) * Math.cos(a), ez + (cowl - 0.01) * Math.sin(a)], [-1.15, cowl * Math.cos(a), ez + cowl * Math.sin(a)]], [0, Math.cos(a), Math.sin(a)], line, 0.2, 0.026); }
  for (const s of [1, -1]) {
    stack(kit, [[-1.31, s * 0.36, 0.98], [-1.31, s * 0.54, 1.03], [-1.3, s * 0.72, 1.05], [-1.25, s * 0.82, 1.08], [-1.17, s * 0.85, 1.14], [-1.14, s * 0.85, 1.2], [-1.14, s * 0.85, 1.42]], 1.28, 0.075, 0.22, c(0.62));
    kit.box(0.2, 0.04, 0.04, DARK, at(-1.06, s * 0.73, 1.27)).box(0.04, 0.12, 0.04, DARK, at(-1.14, s * 0.77, 1.27));
    pipe(kit, [[rear, s * 0.3, 1.37], [-1.62, s * 0.3, 1.36], [-1.76, s * 0.3, 1.27], [-1.84, s * 0.3, 1.1], [-1.86, s * 0.3, 0.55], [-1.7, s * 0.3, 0.42]], 0.021, c(1.12), 7);
  }
  for (const z of [0.6, 1.1]) kit.rod(0.021, 0.021, z < 1 ? 1.0 : 0.64, c(1.12), at(z < 1 ? -1.86 : -1.84, 0, z, 0, 0, Math.PI / 2), 7);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));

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
