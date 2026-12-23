// The light tank of the second faction (vehicles.js): four big wheels a side with the track
// lying on them and nothing in front of them, a long ribbed wedge of a nose, and a small
// turret like a cone, set back, with a long thin gun.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { RUST, SOOTY, band, pipe, prism } from './coachwork.js';
import { chute, coax, collar, laid, loopTracks, rivetRing, rivets, roundLamp, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const FRONT = [2.02, 0.68, 0.27], REAR = [-2.05, 0.64, 0.27], ROUND = [[-1.32, 0.46, 0.4], [1.32, 0.46, 0.4], FRONT, REAR];       // circles the track lies round, [x, z, r]
const HULL = { low: 0.36, roof: 1.3, brow: 0.7, tip: [2.3, 0.62], deck: -1.3, tail: -2.08, wide: 0.98 };       // `brow` and `deck`: where the roof begins and ends
const CONE = { foot: 0.82, low: 0.76, top: 0.6, z0: 1.37, z1: 1.86 };

/** The front of its hull from the brow to the tip: ribs, rivets, the driver's hood at y0, a lamp and hooks. The tank destroyer has the same. */
export function sloopNose(kit, c, line, { roof, brow, tip }, W, y0) {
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

export function sloop(m, kit) {
  const { size } = m, { gun } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, mid = W + size.tracks.width / 2 + 0.02, line = c(1.3);
  loopTracks(m, ROUND, { out: mid, width: size.tracks.width, drive: 3, pitch: 0.165, deep: 0.6, rollers: [-1.32, -0.44, 0.44, 1.32].map((x) => [x, 0.46, 0.37]).concat([[FRONT[0], FRONT[1], 0.24]]) });

  // The hull: one wedge from the tip to the roof, a deck that falls away behind, and sides that stand out over the tracks.
  const { low, roof, brow, tip, deck, tail, wide: O } = HULL;
  kit.add(prism([[tail, low], [1.5, low], [2.2, 0.48], tip, [brow, roof], [deck, roof], [tail, 0.98]], -W + 0.004, W - 0.004), c(0.98));
  for (const s of [1, -1]) {
    kit.add(prism([[-1.72, 1.03], [1.2, 1.03], [brow, roof - 0.01], [deck + 0.02, roof - 0.01]], s > 0 ? W - 0.01 : -O, s > 0 ? O : 0.01 - W), c(0.94));
    laid(kit, [[-1.5, s * O, 1.055], [-0.42, s * O, 1.055], [-0.42, s * O, roof - 0.03], [-1.24, s * O, roof - 0.03]], 0.02, c(1.0), [0, s, 0], 0.13, 0.024);
    laid(kit, [[-0.36, s * O, 1.055], [1.08, s * O, 1.055], [0.72, s * O, roof - 0.03], [-0.36, s * O, roof - 0.03]], 0.03, c(1.08), [0, s, 0], 0.13, 0.024);
  }
  sloopNose(kit, c, line, HULL, W, size.seats[0].y);

  // Thin guards over the ends of the tracks, and round doors between the wheels.
  const arc = ([x, z, r], a, b) => Array.from({ length: 7 }, (_, i) => { const q = a + (b - a) * i / 6; return [x + (r + 0.1) * Math.cos(q), z + (r + 0.1) * Math.sin(q)]; });
  for (const s of [1, -1]) {
    kit.handled(() => { band(kit, [...arc(FRONT, 0.35, 1.6), [1.05, 1.05]], s * mid, size.tracks.width + 0.05, c(0.94), 0.02); band(kit, [[-1.6, 1.045], ...arc(REAR, 1.55, 2.7)], s * mid, size.tracks.width + 0.05, c(0.94), 0.02); });
    for (const x of [1.72, -1.78]) kit.box(0.05, size.tracks.width, 0.04, c(0.7), at(x, s * mid, 1.035));
    for (const x of [-0.88, 0, 0.88]) chute(kit, x, s * W, 0.72, s, c(0.8), 0.6);
  }

  // Behind: a round grille on the falling deck, and one exhaust along the right side.
  const fall = Math.atan2(roof - 0.98, deck - tail), rear = (u, y, up = 0) => at(deck + (tail - deck) * u - Math.sin(fall) * up, y, roof - (roof - 0.98) * u + Math.cos(fall) * up, 0, -fall);
  kit.post(0.38, 0.36, 0.05, c(1.1), rear(0.5, 0, 0.02), 20).post(0.31, 0.31, 0.01, SOOTY, rear(0.5, 0, 0.048), 18).post(0.08, 0.08, 0.03, c(1.0), rear(0.5, 0, 0.055), 10);
  for (let i = -2; i <= 2; i++) kit.box(0.6 - Math.abs(i) * 0.07, 0.025, 0.025, c(1.05), rear(0.5, i * 0.11, 0.055));
  for (const s of [1, -1]) rivets(kit, [[deck, s * (W - 0.05), roof], [tail, s * (W - 0.05), 0.98]], [-Math.sin(fall), 0, Math.cos(fall)], line, 0.13, 0.024);
  laid(kit, [[tail, -0.5, 0.5], [tail, 0.5, 0.5], [tail, 0.5, 0.88], [tail, -0.5, 0.88]], 0.025, c(1.04), [-1, 0, 0], 0.13, 0.026);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));
  pipe(kit, [[-0.52, -O + 0.02, 1.2], [-0.56, -O - 0.08, 1.2], [-0.7, -O - 0.09, 1.19], [-2.1, -O - 0.09, 1.13], [-2.28, -O - 0.09, 1.08]], 0.032, RUST, 8);
  kit.rod(0.075, 0.075, 0.62, c(0.62), at(-1.12, -O - 0.09, 1.172, 0, -0.043), 12);
  for (const x of [-0.88, -1.36]) kit.box(0.035, 0.18, 0.17, DARK, at(x, -O - 0.07, 1.17));

  // The turret: a cone of plates, a collar in front, a flat box behind, a lid thrown back.
  const [tx, , tz] = gun.at, t = new Kit(), z0 = CONE.z0 - tz, high = CONE.z1 - tz, taper = (CONE.low - CONE.top) / (high - z0), r = (z) => CONE.low - (z - z0) * taper, up = Math.atan(taper);
  kit.post(CONE.foot - 0.02, CONE.foot, CONE.z0 - roof, c(0.86), at(tx, 0, (roof + CONE.z0) / 2 - 0.005), 24); rivetRing(kit, tx, 0, roof + 0.035, CONE.foot - 0.006, 26, line);
  t.post(CONE.low, CONE.top, high - z0, c(0.98), at(0, 0, (z0 + high) / 2), 24).post(CONE.top + 0.012, CONE.top - 0.01, 0.03, c(1.14), at(0, 0, high + 0.004), 24);
  rivetRing(t, 0, 0, z0 + 0.05, r(z0 + 0.05), 24, line); rivetRing(t, 0, 0, high - 0.06, r(high - 0.06), 20, line);
  for (const a of [0.85, -0.85, 1.75, -1.75, 2.62, -2.62]) t.box(0.02, 0.1, high - z0 - 0.02, c(0.88), at(r(0) * Math.cos(a), r(0) * Math.sin(a), (z0 + high) / 2, 0, 0, a).multiply(at(0.012, 0, 0, 0, -up)));
  collar(t, 0.42, 0.84, 0.17, c(0.96));
  for (const s of [1, -1]) slit(t, at((r(0.09) - 0.02) * Math.cos(1.25), s * (r(0.09) - 0.02) * Math.sin(1.25), 0.09, 0, 0, s * 1.25).multiply(at(0, 0, 0, 0, -up)), c(1.04), SOOTY, 0.2);
  const back = (hw, x, z) => [[-x, hw, z], [-x, -hw, z], [-0.45, -hw - 0.03, z], [-0.45, hw + 0.03, z]];
  t.add(loft([back(0.3, 0.9, z0 + 0.12), back(0.3, 0.94, high - 0.1)]), c(0.95)).add(loft([back(0.315, 0.95, high - 0.1), back(0.3, 0.94, high - 0.07)]), c(1.14));
  const chief = size.seats.find((q) => q.who === 'commander'), hx = chief.x - tx + 0.02, hy = chief.y;
  t.post(0.29, 0.28, 0.05, c(0.9), at(hx, hy, high + 0.02), 18).post(0.25, 0.24, 0.05, c(1.1), at(hx, hy, high + 0.06), 18).post(0.205, 0.205, 0.01, SOOTY, at(hx, hy, high + 0.082), 14);
  for (const s of [1, -1]) t.box(0.4, 0.02, 0.2, c(1.16), at(hx, hy + s * 0.3, high + 0.14, s * -0.5));             // a lid in two halves
  t.post(0.1, 0.055, 0.05, c(1.0), at(0.3, -0.3, high + 0.04), 12);
  t.part('aerial').post(0.03, 0.03, 0.07, DARK, at(-0.36, -0.4, high + 0.04), 6).post(0.011, 0.006, 1.5, DARK, at(-0.36, -0.4, high + 0.8), 4).part();
  m._mesh(t, m.turret, TURRET);

  const g = new Kit(), n = gun.length, q = gun.calibre / 2000;
  g.add(new THREE.SphereGeometry(0.135, 12, 8), c(0.8)).rod(0.075, 0.06, 0.46, c(0.88), at(0.25), 12).rod(0.07, 0.07, 0.045, c(0.7), at(0.46), 12);
  g.rod(q * 2.3, q * 1.75, n - 0.4, DARK, at((n + 0.4) / 2), 10).rod(q * 2.5, q * 2.5, 0.07, STEEL, at(n - 0.035), 10).rod(q, q, 0.012, SOOTY, at(n + 0.002), 8);
  coax(g, gun.beside, 0.017);
  m._mesh(g, m.gun, GUN);

  m._number(m.frame, 0.2, at(0.3, O + 0.04, 1.155), at(0.3, -O - 0.04, 1.155));
  const s2 = (s) => at(-r(0) * Math.sin(0.62), s * r(0) * Math.cos(0.62), 0.0, 0, 0, s * 0.62).multiply(at(0, s * 0.03, 0, s * up));
  m._number(m.turret, 0.26, s2(1), s2(-1));
}
