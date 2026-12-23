// The gun carrier for tanks of the second faction (vehicles.js): five big wheels a side with the track
// lying on them, a long ribbed nose, the engine in the middle, and behind that three men and a very long gun in a
// pen of plates with a front like a plough, open above.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { RUST, SOOTY, band, pipe, prism, slab } from './coachwork.js';
import { chute, laid, loopTracks, rivets, roundDoor, roundLamp, slit } from './riveted.js';
import { round } from './crew.js';
import { GUN, TURRET } from './weather.js';

const FRONT = [2.46, 0.68, 0.27], REAR = [-2.5, 0.64, 0.27], WHEELS = [-1.76, -0.88, 0, 0.88, 1.76], ROUND = [[-1.76, 0.46, 0.4], [1.76, 0.46, 0.4], FRONT, REAR];       // circles the track lies round, [x, z, r]
const HULL = { low: 0.36, roof: 1.3, brow: 1.14, tip: [2.74, 0.62], tail: -2.56, wide: 0.98 }, PEN = { front: -0.42, prow: -0.06, slit: 0.32, high: 2.16, rear: 1.56, fall: [-0.72, -1.5] };       // `fall`: where its sides come down

/** The front of its hull from the brow to the tip: ribs, rivets, the driver's hood at y0, a lamp and hooks. */
function ribbedNose(kit, c, line, { roof, brow, tip }, W, y0) {
  const dx = tip[0] - brow, dz = roof - tip[1], long = Math.hypot(dx, dz), lean = Math.atan2(dz, dx), out = [Math.sin(lean), 0, Math.cos(lean)];
  const spot = (u, y, up = 0) => [brow + dx * u + out[0] * up, y, roof - dz * u + out[2] * up], on = (u, y, up) => at(...spot(u, y, up), 0, lean);
  for (const y of [-0.54, -0.36, -0.18, 0, 0.18, 0.36, 0.54]) { const from = y > 0 ? 0.42 : 0.06; kit.box(long * (0.95 - from), 0.075, 0.012, c(0.8), on((from + 0.95) / 2, y, 0.004)).box(long * (0.93 - from), 0.03, 0.045, c(1.14), on((from + 0.95) / 2, y, 0.022)); }
  for (const s of [1, -1]) rivets(kit, [spot(0.03, s * (W - 0.05)), spot(0.97, s * (W - 0.05))], out, line, 0.12, 0.024);
  rivets(kit, [spot(0.975, -W + 0.08), spot(0.975, W - 0.08)], out, line, 0.12, 0.024);
  const box = (x0, x1, hw, z) => [[brow + x0, y0 - hw, z], [brow + x1, y0 - hw, z], [brow + x1, y0 + hw, z], [brow + x0, y0 + hw, z]];
  kit.add(loft([box(-0.12, 0.58, 0.27, 1.05), box(-0.12, 0.45, 0.24, 1.37)]), c(1.05)).add(loft([box(-0.13, 0.5, 0.265, 1.37), box(-0.11, 0.48, 0.25, 1.395)]), c(1.18));
  slit(kit, at(brow + 0.485, y0, 1.255, 0, -0.35), c(1.0), SOOTY, 0.32);
  roundLamp(kit, brow + 0.96, -0.6, 1.0, 0.09, c(0.95), c(0.75)); kit.box(0.09, 0.05, 0.16, DARK, at(brow + 0.93, -0.6, 0.93));
  for (const s of [1, -1]) hook(kit, tip[0] - 0.06, s * 0.42, 0.54, 1, c(0.8));
}

export function culverin(m, kit) {
  const { size } = m, { gun, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, mid = W + size.tracks.width / 2 + 0.02, line = c(1.3), floor = seats[1].z;
  loopTracks(m, ROUND, { out: mid, width: size.tracks.width, drive: 3, pitch: 0.165, deep: 0.6, rollers: WHEELS.map((x) => [x, 0.46, 0.37]).concat([[FRONT[0], FRONT[1], 0.24]]) });

  // The hull: a long wedge, a short roof over the engine, and behind it a trough for the men.
  const { low, roof, brow, tip, tail, wide: O } = HULL, { front, prow, slit: S, high, rear, fall } = PEN, w = W - 0.004;
  kit.add(prism([[front, low], [tip[0] - 0.8, low], [tip[0] - 0.1, 0.48], tip, [brow, roof], [front, roof]], -w, w), c(0.98)).add(prism([[tail, low], [front + 0.01, low], [front + 0.01, floor], [tail, floor]], 0.02 - w, w - 0.02), c(0.9));
  ribbedNose(kit, c, line, HULL, W, seats[0].y);
  for (const s of [1, -1]) {
    const y0 = Math.min(s * (W - 0.01), s * O), y1 = Math.max(s * (W - 0.01), s * O);
    kit.add(prism([[front, 1.03], [brow + 0.5, 1.03], [brow, roof - 0.01], [front, roof - 0.01]], y0, y1), c(0.94));
    laid(kit, [[0.4, s * O, 1.055], [brow + 0.38, s * O, 1.055], [brow + 0.02, s * O, roof - 0.03], [0.4, s * O, roof - 0.03]], 0.03, c(1.08), [0, s, 0], 0.13, 0.024);
    laid(kit, [[front + 0.06, s * O, 1.055], [0.34, s * O, 1.055], [0.34, s * O, roof - 0.03], [front + 0.06, s * O, roof - 0.03]], 0.02, c(1.0), [0, s, 0], 0.13, 0.024);
    kit.box(front - tail, 0.03, 1.06 - floor + 0.05, c(0.8), at((front + tail) / 2, s * (W - 0.015), (1.06 + floor) / 2 - 0.02)); kit.handled(() => kit.box(front - tail, O - W + 0.02, 0.03, c(0.75), at((front + tail) / 2, s * (O + W) / 2, 1.045)));
  }
  // The engine's round grille on the roof, and louvres beside it.
  kit.post(0.36, 0.34, 0.05, c(1.1), at(0.42, 0, roof + 0.02), 20).post(0.29, 0.29, 0.01, SOOTY, at(0.42, 0, roof + 0.048), 18).post(0.08, 0.08, 0.03, c(1.0), at(0.42, 0, roof + 0.055), 10);
  for (let i = -2; i <= 2; i++) kit.box(0.56 - Math.abs(i) * 0.07, 0.025, 0.025, c(1.05), at(0.42, i * 0.105, roof + 0.055));
  for (const s of [1, -1]) for (let i = 0; i < 4; i++) kit.box(0.05, 0.3, 0.02, SOOTY, at(0.2 + i * 0.14, s * 0.64, roof + 0.004)).box(0.05, 0.32, 0.018, c(1.1), at(0.23 + i * 0.14, s * 0.64, roof + 0.016, 0, -0.4));

  // The pen: sides over the tracks, a prow of two plates that part for the gun, a low plate behind with a door.
  const lean = 0.14, x = (at0, z) => at0 - (z - roof) * lean;
  for (const s of [1, -1]) {
    const y = s * (O - 0.015), edge = [[front, 1.05], [front, high], [fall[0], high], [fall[1], rear], [tail, rear], [tail, 1.05]].map(([px, pz]) => [pz > roof ? px - (px === front ? (pz - roof) * lean : 0) : px, y, pz]);
    slab(kit, edge, 0.025, m.paint, [0, s, 0]);
    laid(kit, [[-1.42, s * (O + 0.012), 1.1], [-0.56, s * (O + 0.012), 1.1], [-0.6, s * (O + 0.012), high - 0.06], [-0.76, s * (O + 0.012), high - 0.06], [-1.42, s * (O + 0.012), 1.67]], 0.03, c(1.08), [0, s, 0], 0.15, 0.026);
    laid(kit, [[tail + 0.06, s * (O + 0.012), 1.1], [-1.5, s * (O + 0.012), 1.1], [-1.5, s * (O + 0.012), rear - 0.05], [tail + 0.06, s * (O + 0.012), rear - 0.05]], 0.018, c(1.0), [0, s, 0], 0.15, 0.026);
    pipe(kit, [[x(front, high), y, high], [fall[0], y, high], [fall[1], y, rear], [tail, y, rear]], 0.02, c(1.16), 6);
    // A half of the prow, a plate laid on it, ribs where it meets the side and the gun.
    const on = (u, z, up = 0) => { const nx = O - S, ny = front - prow, n = Math.hypot(nx, ny); return [x(prow + (front - prow) * u, z) + up * nx / n, s * (S + (O - S) * u - up * ny / n), z]; }, out = [O - S, s * (prow - front), lean * (O - S)];
    slab(kit, [on(0, roof - 0.02), on(1, roof - 0.02), on(1, high), on(0, high)], 0.025, m.paint, out);
    laid(kit, [on(0.1, roof + 0.06, 0.014), on(0.88, roof + 0.06, 0.014), on(0.88, high - 0.07, 0.014), on(0.1, high - 0.07, 0.014)], 0.035, c(1.06), out, 0.14, 0.028);
    pipe(kit, [on(0, high), on(1, high)], 0.02, c(1.16), 6); pipe(kit, [on(1, roof), on(1, high)], 0.022, c(1.1), 6);
    const at1 = on(0.55, 1.95, 0.052); kit.box(0.02, 0.22, 0.05, SOOTY, at(...at1, 0, 0, s * Math.atan2(prow - front, O - S)));
  }
  for (const [z0, z1] of [[roof - 0.02, 1.52], [2.0, high]]) slab(kit, [[x(prow, z0), -S - 0.01, z0], [x(prow, z0), S + 0.01, z0], [x(prow, z1), S + 0.01, z1], [x(prow, z1), -S - 0.01, z1]], 0.03, c(1.04), [1, 0, lean]);
  pipe(kit, [[x(prow, high), -S, high], [x(prow, high), S, high]], 0.02, c(1.16), 6);
  kit.box(0.025, 2 * O - 0.03, rear - 1.03, m.paint, at(tail + 0.012, 0, (rear + 1.03) / 2)).box(0.025, 2 * W - 0.05, 0.7, m.paint, at(tail + 0.012, 0, 0.75));
  laid(kit, [[tail, -0.34, 0.86], [tail, 0.34, 0.86], [tail, 0.34, rear - 0.05], [tail, -0.34, rear - 0.05]], 0.03, c(1.08), [-1, 0, 0], 0.14, 0.026);
  for (const z of [1.0, 1.4]) kit.box(0.05, 0.1, 0.06, c(0.72), at(tail - 0.035, 0.36, z)); kit.box(0.04, 0.035, 0.16, STEEL, at(tail - 0.045, -0.26, 1.2));
  pipe(kit, [[tail + 0.012, 0.03 - O, rear], [tail + 0.012, O - 0.03, rear]], 0.02, c(1.16), 6);

  // On the floor: treads, and rounds in a rack behind on the right.
  for (let i = 0; i < 5; i++) kit.box(1.9, 0.02, 0.008, c(1.05), at((front + tail) / 2, (i - 2) * 0.28, floor - 0.003));
  for (const z of [0.05, 0.3]) kit.box(0.5, 0.36, 0.025, DARK, at(-2.24, -0.52, floor + z)); for (const px of [-2.48, -2.0]) kit.box(0.025, 0.36, 0.34, DARK, at(px, -0.52, floor + 0.17));
  for (let i = 0; i < 4; i++) for (const y of [-0.62, -0.44]) round(kit, gun.calibre, at(-2.4 + i * 0.11, y, floor + 0.32, 0, -Math.PI / 2, 0));

  // Guards over the ends of the tracks, chutes between the wheels, one exhaust along the right side, a box and a hook.
  const arc = ([ax, az, r], a, b) => Array.from({ length: 7 }, (_, i) => { const q = a + (b - a) * i / 6; return [ax + (r + 0.1) * Math.cos(q), az + (r + 0.1) * Math.sin(q)]; });
  for (const s of [1, -1]) {
    kit.handled(() => { band(kit, [...arc(FRONT, 0.35, 1.6), [1.5, 1.05]], s * mid, size.tracks.width + 0.05, c(0.94), 0.02); band(kit, [[-2.1, 1.045], ...arc(REAR, 1.55, 2.7)], s * mid, size.tracks.width + 0.05, c(0.94), 0.02); });
    kit.box(0.05, size.tracks.width, 0.04, c(0.7), at(2.16, s * mid, 1.035)); for (const px of [-1.32, -0.44, 0.44, 1.32]) chute(kit, px, s * W, 0.72, s, c(0.8), 0.6);
  }
  pipe(kit, [[0.1, -O + 0.02, 1.16], [0.06, -O - 0.08, 1.16], [-0.1, -O - 0.1, 1.16], [-2.5, -O - 0.1, 1.16], [-2.68, -O - 0.1, 1.1]], 0.032, RUST, 8); kit.rod(0.07, 0.07, 0.7, c(0.62), at(-0.62, -O - 0.1, 1.16), 12);
  for (const px of [-0.34, -0.9, -2.1]) kit.box(0.035, 0.14, 0.05, DARK, at(px, -O - 0.05, 1.16));
  roundDoor(kit, [-2.0, O + 0.026, 1.33], 1, 0.14, c(1.12), c(0.72)); hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));
  kit.part('aerial').post(0.03, 0.03, 0.07, DARK, at(tail + 0.12, 0.87, 1.09), 6).post(0.011, 0.006, 1.7, DARK, at(tail + 0.12, 0.87, 1.95), 4).part();

  // The mount, on the end of the engine's roof: a post, two cheeks, the gunner's wheel and sight.
  const [gx, , gz] = gun.at, t = new Kit(), z = roof - gz;
  kit.box(0.5, 0.5, 0.06, c(0.8), at(gx, 0, roof - 0.02));
  t.post(0.14, 0.12, 0.16, c(0.85), at(0, 0, z + 0.08), 14).box(0.2, 0.36, 0.05, c(0.8), at(0, 0, z + 0.17));
  for (const s of [1, -1]) t.box(0.18, 0.035, -z - 0.1, c(0.95), at(0, s * 0.165, (z + 0.2) / 2)).add(new THREE.CylinderGeometry(0.07, 0.07, 0.05, 12), STEEL, at(0, s * 0.17, 0));
  pipe(t, [[-0.1, 0.18, -0.2], [-0.3, 0.22, -0.2]], 0.016, STEEL, 6); t.rod(0.09, 0.09, 0.016, DARK, at(-0.31, 0.24, -0.2), 14);
  t.box(0.2, 0.05, 0.06, DARK, at(-0.16, 0.24, 0.16)).box(0.03, 0.03, 0.22, DARK, at(-0.12, 0.21, 0.06)).box(0.08, 0.08, 0.03, DARK, at(-0.1, 0.19, -0.02));
  m._mesh(t, m.turret, TURRET);

  // The gun: a square breech, a cradle under it, a plate that fills the gap in the prow, and a long tube in three steps with a plain ring.
  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  g.box(0.3, 0.24, 0.26, c(0.72), at(-0.39)).box(0.05, 0.17, 0.18, DARK, at(-0.55)).box(0.5, 0.17, 0.2, c(0.8), at(-0.02)).box(0.9, 0.12, 0.08, c(0.66), at(-0.1, 0, -0.16)).box(0.12, 0.03, 0.03, STEEL, at(-0.46, -0.16, 0.08));
  g.box(0.035, 0.68, 0.5, c(1.06), at(0.29, 0, 0.02)).box(0.02, 0.1, 0.06, SOOTY, at(0.3, 0.24, 0.16)); for (const y of [-0.31, 0.31]) rivets(g, [[0.308, y, -0.19], [0.308, y, 0.24]], [1, 0, 0], line, 0.12, 0.026);
  g.rod(0.15, 0.13, 0.12, c(0.86), at(0.35), 16).rod(0.115, 0.1, 0.9, c(0.92), at(0.66), 14).rod(0.115, 0.115, 0.05, c(0.72), at(1.1), 14);
  g.rod(r * 2.05, r * 1.75, 1.5, c(0.86), at(1.85), 12).rod(r * 1.95, r * 1.95, 0.05, c(0.72), at(2.6), 12).rod(r * 1.6, r * 1.4, n - 2.6, c(0.84), at((n + 2.6) / 2), 12).rod(r * 1.9, r * 1.9, 0.12, c(0.7), at(n - 0.06), 12).rod(r, r, 0.012, SOOTY, at(n + 0.002), 10);
  m._mesh(g, m.gun, GUN);
  m._number(m.frame, 0.34, at(-1.0, O + 0.06, 1.42), at(-1.0, -O - 0.06, 1.42));
}
