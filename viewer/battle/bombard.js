// The assault gun of the second faction (vehicles.js), the medium tank's (frigate.js) sister on the same
// tracks: in place of the turret an eight-sided house in steps, with a sloped edge to its roof, and in
// front of it, beside the driver's post, a very short and very thick gun in a tall round-topped hood.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD } from './tanks.js';
import { GLASS, RUST, SOOTY, along, pipe, prism, slab } from './coachwork.js';
import { SIDE, arch, between, chassis, faces, post, rail, sheets, shelf, shield } from './frigate.js';
import { laid, rivet, rivetRing, rivets, roundDoor, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const HOUSE = { front: 1.5, brow: 0.8, fore: 1.02, wide: 1.32, aft: -0.72, rear: -1.14, back: 0.9, step: 1.79, eaves: 2.35, roof: 2.5 }, IN = 0.075;    // IN: how far the upper storey stands back
const HOODED = { y: -0.25, half: 0.46, slot: 0.36, spring: 2.07, sill: 1.3, back: 0.7, inner: 1.78, front: 2.4 };
const CHEST = { front: -1.78, rear: -2.5, wide: 1.32, foot: 1.5, edge: 1.88, top: 2.0 };       // trial b

/** The house: a step over the tracks, an upright storey, a slope all round, and the roof. */
function house(kit, c, line, W, rungs = [1.72, 1.94, 2.17]) {
  const { front: F, brow, fore, wide: O, aft, rear, back, step, eaves, roof } = HOUSE;
  const plan = (d, z) => [[rear + d, -back + d * 0.4], [aft + d * 0.4, -O + d], [fore - d * 0.4, -O + d], [F - d, -brow + d * 0.4], [F - d, brow - d * 0.4], [fore - d * 0.4, O - d], [aft + d * 0.4, O - d], [rear + d, back - d * 0.4]].map(([x, y]) => [x, y, typeof z === 'function' ? z(x) : z]);
  kit.add(loft([plan(0, (x) => shelf(x) - 0.012), plan(0, step - 0.02), plan(0.02, step)]), c(1.05));
  kit.add(loft([plan(IN, step - 0.01), plan(IN, eaves), plan(0.3, roof - 0.01), plan(0.315, roof)]), c(0.98));
  faces(kit, c, line, plan(IN, 0), plan(0.036, step), () => step + 0.05, eaves - 0.04);
  const rim = plan(0.355, roof); rivets(kit, [...rim, rim[0]], [0, 0, 1], line, 0.17, 0.026);
  // Over each corner of the storey a strap, bent round it.
  const low = plan(IN, 0).map((p) => p.slice(0, 2));
  for (const i of [1, 2, 5, 6]) for (const k of [i - 1, i + 1]) {
    const [a, b] = [low[i], low[k]], long = Math.hypot(b[0] - a[0], b[1] - a[1]), t = 0.1 / long, n = [Math.abs(b[1] - a[1]) / long * Math.sign(a[0]), Math.abs(b[0] - a[0]) / long * Math.sign(a[1]), 0], q = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    slab(kit, [[...a, step], [...q, step], [...q, eaves - 0.01], [...a, eaves - 0.01]].map(([x, y, z]) => [x + n[0] * 0.03, y + n[1] * 0.03, z]), 0.03, c(1.14), n);
    rivets(kit, [[a[0] + (b[0] - a[0]) * t * 0.55 + n[0] * 0.03, a[1] + (b[1] - a[1]) * t * 0.55 + n[1] * 0.03, step + 0.06], [a[0] + (b[0] - a[0]) * t * 0.55 + n[0] * 0.03, a[1] + (b[1] - a[1]) * t * 0.55 + n[1] * 0.03, eaves - 0.06]], n, line, 0.12, 0.024);
  }
  sheets(kit, c, line, W, O, [0.96, 0.2, -0.6]);

  // Slots: one ahead over the driver, one in each side, and behind that a round port.
  laid(kit, [[F - IN, 0.27, step + 0.05], [F - IN, 0.74, step + 0.05], [F - IN, 0.74, eaves - 0.04], [F - IN, 0.27, eaves - 0.04]], 0.024, c(1.04), [1, 0, 0], 0.15, 0.026); slit(kit, at(F - IN + 0.02, 0.5, 2.13), c(1.14), SOOTY, 0.26);
  for (const s of [1, -1]) {
    const y = s * (O - IN + 0.02);
    slit(kit, at(0.62, y, 2.13, 0, 0, s * Math.PI / 2), c(1.14), SOOTY, 0.26); roundDoor(kit, [-0.36, y + s * 0.004, 2.08], s, 0.14, c(1.14), c(0.72));
    for (const x of [0.1, -0.68]) rail(kit, [x, s * (O + 0.005), 1.7], [x + 0.26, s * (O + 0.005), 1.7], [0, s * 0.06, 0]);
  }
  // Behind: a door in two leaves for the rounds, and rungs.
  for (const s of [1, -1]) {
    laid(kit, [[rear + IN, s * 0.015, step + 0.04], [rear + IN, s * 0.4, step + 0.04], [rear + IN, s * 0.4, eaves - 0.04], [rear + IN, s * 0.015, eaves - 0.04]], 0.028, c(1.1), [-1, 0, 0], 0.14, 0.024);
    for (const z of [1.93, 2.22]) kit.box(0.05, 0.1, 0.05, c(0.72), at(rear + IN - 0.03, s * 0.42, z));
    rail(kit, [rear + IN - 0.03, s * 0.07, 2.0], [rear + IN - 0.03, s * 0.07, 2.16], [-0.05, 0, 0], 0.012);
  }
  for (const z of rungs) rail(kit, [rear + (z > step ? IN : 0), -0.8, z], [rear + (z > step ? IN : 0), -0.55, z], [-0.07, 0, 0]);
}

/** The hood of the gun: round above, open in front in an arch in which the shield turns, dying away over the roof. */
function hood(kit, c, line) {
  const { y, half: w, slot: q, spring, sill, back, inner, front: X } = HOODED, put = (points) => points.map(([a, z]) => [a + y, z]), foot = 1.12, big = put(arch(w, foot, spring, 16)), hole = put(arch(q, sill, spring, 16));
  kit.add(along(back, big, inner, big), c(1.02)).add(along(back - 0.3, put(arch(w - 0.02, foot, spring - 0.09, 16)), back, big), c(1.02));
  between(kit, big, put(arch(q, foot, spring, 16)), inner - 0.01, X, c(1.02));
  kit.box(X - inner, 2 * q + 0.01, sill - 1.0, c(0.95), at((X + inner) / 2, y, (sill + 1.0) / 2)).box(0.012, 2 * q + 0.02, spring - sill + 0.2, SOOTY, at(inner + 0.004, y, (spring + sill) / 2 + 0.1));
  // A thick rim round the opening, and two bands over the hood where its plates meet.
  between(kit, put(arch(w + 0.03, foot, spring, 16)), hole, X - 0.06, X + 0.02, c(1.14));
  for (const x of [1.42, 2.02]) between(kit, put(arch(w + 0.018, foot, spring, 16)), put(arch(w - 0.01, foot, spring, 16)), x, x + 0.1, c(1.12));
  const mid = (w + q) / 2 + 0.01;
  for (let i = 0; i <= 8; i++) { const a = i * Math.PI / 8; rivet(kit, [X + 0.02, y + mid * Math.cos(a), spring + mid * Math.sin(a)], [1, 0, 0], line, 0.03); for (const x of [1.47, 2.07]) rivet(kit, [x, y + (w + 0.014) * Math.cos(a), spring + (w + 0.014) * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], line, 0.026); }
  for (const s of [1, -1]) { rivets(kit, [[X + 0.02, y + s * mid, 1.3], [X + 0.02, y + s * mid, spring - 0.13]], [1, 0, 0], line, 0.14, 0.03); for (const x of [1.47, 2.07]) rivets(kit, [[x, y + s * (w + 0.018), 1.78], [x, y + s * (w + 0.018), spring - 0.1]], [0, s, 0], line, 0.13, 0.026); }
}

/** On the roof: the commander's low tower with its lid laid over, a lid for the loader, a sight, a ventilator. */
function roofed(kit, c, line, chief) {
  const { roof: Z } = HOUSE, [hx, hy] = [chief.x + 0.02, chief.y], high = 0.15;
  kit.post(0.41, 0.41, 0.04, c(0.88), at(hx, hy, Z + 0.015), 22).post(0.36, 0.345, high, c(1.05), at(hx, hy, Z + high / 2), 22).post(0.365, 0.365, 0.03, c(1.16), at(hx, hy, Z + high - 0.005), 22).post(0.27, 0.27, 0.01, SOOTY, at(hx, hy, Z + high + 0.012), 18);
  rivetRing(kit, hx, hy, Z + 0.045, 0.358, 16, line);
  for (let i = 0; i < 8; i++) { const a = (i + 0.5) * Math.PI / 4; kit.box(0.02, 0.13, 0.04, SOOTY, at(hx + 0.35 * Math.cos(a), hy + 0.35 * Math.sin(a), Z + 0.1, 0, 0, a)); }
  const lid = (x, y, up, lean = 0) => { const place = at(x, y, Z + up, 0, lean), on = (dz) => place.clone().multiply(at(0, 0, dz)); kit.post(0.29, 0.285, 0.035, c(1.14), on(0), 22).post(0.2, 0.19, 0.025, c(0.98), on(0.025), 20); };
  lid(hx - 0.6, hy - 0.06, 0.1, 0.28); for (const y of [-0.1, 0.1]) kit.box(0.2, 0.05, 0.05, DARK, at(hx - 0.36, hy + y, Z + 0.13));
  kit.post(0.32, 0.32, 0.03, c(0.8), at(-0.45, -0.5, Z + 0.01), 22); lid(-0.45, -0.5, 0.03); rail(kit, [-0.52, -0.58, Z + 0.06], [-0.52, -0.42, Z + 0.06], [0, 0, 0.05], 0.012);
  kit.post(0.13, 0.12, 0.03, c(0.8), at(0.86, 0.52, Z + 0.01), 16).box(0.17, 0.15, 0.13, c(1.05), at(0.86, 0.52, Z + 0.08)).box(0.012, 0.1, 0.06, GLASS, at(0.946, 0.52, Z + 0.09));
  kit.post(0.055, 0.055, 0.06, DARK, at(0.35, 0.05, Z + 0.02), 10).post(0.13, 0.06, 0.055, c(1.05), at(0.35, 0.05, Z + 0.065), 16);
}

/** Spare links of the track, one on the other, strapped down at [x, y] on a deck of height D. */
function links(kit, x, y, D) {
  for (let i = 0; i < 4; i++) kit.box(0.17, 0.46, 0.05, STEEL, at(x + i * 0.012, y, D + 0.03 + i * 0.055)).box(0.05, 0.46, 0.03, DARK, at(x + i * 0.012, y, D + 0.065 + i * 0.055));
  kit.box(0.24, 0.04, 0.24, DARK, at(x + 0.02, y, D + 0.12));
}
/** A round lid on such a deck. */
function filler(kit, c, line, x, y, D) {
  kit.post(0.22, 0.22, 0.02, c(0.7), at(x, y, D + 0.005), 20).post(0.2, 0.195, 0.035, c(1.12), at(x, y, D + 0.02), 20); rivetRing(kit, x, y, D + 0.02, 0.2, 10, line);
}

/** Trial A of a tail of her own: the engine in a tall upright block with cut corners, like the house, two heavy doors in its back under one long slot; one fat silencer along its left edge. */
function blockish(kit, c, line) {
  const O = 0.92, X = -2.98, D = 1.785, edge = 1.68;
  const plan = (d, z) => [[X + d, -0.68 + d * 0.4], [-2.74 + d * 0.4, -O + d], [-1.02, -O + d], [-1.02, O - d], [-2.74 + d * 0.4, O - d], [X + d, 0.68 - d * 0.4]].map(([x, y]) => [x, y, z]);
  kit.add(loft([plan(0, 1.04), plan(0, edge), plan(0.09, D - 0.01), plan(0.1, D)]), c(0.98));
  // Its back: a slot for the air in a block right across, and below it a door in two leaves on long straps.
  kit.box(0.09, 1.26, 0.17, c(1.1), at(X - 0.035, 0, 1.575)).box(0.012, 1.02, 0.075, SOOTY, at(X - 0.082, 0, 1.565)).box(0.15, 1.3, 0.03, c(1.18), at(X - 0.06, 0, 1.672));
  for (const s of [1, -1]) {
    rivets(kit, [[X - 0.08, s * 0.575, 1.52], [X - 0.08, s * 0.575, 1.68]], [-1, 0, 0], line, 0.1, 0.026);
    laid(kit, [[X, s * 0.02, 1.09], [X, s * 0.6, 1.09], [X, s * 0.6, 1.46], [X, s * 0.02, 1.46]], 0.035, c(1.05), [-1, 0, 0], 0.14, 0.026);
    for (const z of [1.17, 1.38]) { kit.box(0.025, 0.42, 0.06, c(0.72), at(X - 0.045, s * 0.42, z)).post(0.03, 0.03, 0.09, DARK, at(X - 0.04, s * 0.625, z), 8); for (const y of [0.27, 0.42, 0.55]) rivet(kit, [X - 0.057, s * y, z], [-1, 0, 0], line, 0.022); }
    rail(kit, [X - 0.035, s * 0.1, 1.2], [X - 0.035, s * 0.1, 1.35], [-0.055, 0, 0], 0.014);
  }
  for (const s of [1, -1]) {
    laid(kit, [[-2.66, s * O, 1.44], [-1.36, s * O, 1.46], [-1.36, s * O, edge - 0.03], [-2.66, s * O, edge - 0.03]], 0.018, c(1.05), [0, s, 0], 0.16, 0.024);
    const n = [-0.24, s * 0.24, 0], on = (u, z) => [X + 0.24 * u, s * (0.68 + 0.24 * u), z];
    laid(kit, [on(0.12, 1.1), on(0.88, 1.1), on(0.88, edge - 0.03), on(0.12, edge - 0.03)], 0.018, c(1.05), n, 0.14, 0.024);
    rivets(kit, [[-2.66, s * (O - 0.14), D], [-1.24, s * (O - 0.14), D]], [0, 0, 1], line, 0.16, 0.026);
  }
  // On it a hatch in two leaves over the engine.
  for (const [a, b] of [[-2.66, -2.21], [-2.19, -1.74]]) { laid(kit, [[a, -0.34, D], [a, 0.34, D], [b, 0.34, D], [b, -0.34, D]], 0.024, c(1.1), [0, 0, 1], 0.15, 0.024); rail(kit, [(a + b) / 2, -0.11, D + 0.02], [(a + b) / 2, 0.11, D + 0.02], [0, 0, 0.055], 0.014); }
  links(kit, -2.4, -0.58, D); filler(kit, c, line, -1.55, -0.52, D);
  // The silencer: up out of the deck, back along the edge, and out to the left over the track.
  const y = 0.58, h = D + 0.17, r = 0.058;
  kit.post(0.09, 0.09, 0.03, DARK, at(-1.5, y, D + 0.01), 12); pipe(kit, [[-1.5, y, D], [-1.5, y, h - 0.06], [-1.56, y, h], [-1.7, y, h]], r, RUST, 10);
  kit.rod(0.14, 0.14, 1.0, RUST, at(-2.16, y, h), 18); for (const x of [-1.68, -2.64]) kit.rod(0.15, 0.15, 0.04, DARK, at(x, y, h), 18);
  for (const x of [-1.9, -2.42]) kit.rod(0.148, 0.148, 0.05, DARK, at(x, y, h), 18).box(0.05, 0.22, 0.1, DARK, at(x, y, D + 0.045));
  pipe(kit, [[-2.62, y, h], [-2.74, y, h], [-2.82, y + 0.08, h], [-2.82, y + 0.24, h - 0.02], [-2.82, y + 0.36, h - 0.09]], r, RUST, 10); pipe(kit, [[-2.82, y + 0.365, h - 0.093], [-2.82, y + 0.378, h - 0.1]], 0.044, SOOTY, 10);
}

/** Trial B: a low deck, and across it, over both tracks, a wide chest for the rounds, whose lids open towards the doors of the house. */
function chested(kit, c, line) {
  const O = 0.92, D = 1.5, [ax, az, bx, bz] = [-2.3, D, -2.98, 1.12], fall = Math.atan2(az - bz, ax - bx), long = Math.hypot(ax - bx, az - bz), n = [(bz - az) / long, 0, (ax - bx) / long];
  kit.add(prism([[-2.9, 1.04], [-2.42, 1.0], [-1.0, 1.0], [-1.0, D], [ax, az], [bx, bz]], -O, O), c(0.96));
  const down = (u, y, lift = 0) => [ax + (bx - ax) * u + n[0] * lift, y, az + (bz - az) * u + n[2] * lift], lie = (u, y, lift) => at(...down(u, y, lift), 0, -fall);
  filler(kit, c, line, -1.46, 0.5, D); laid(kit, [[-1.68, -0.6, D], [-1.68, 0.16, D], [-1.24, 0.16, D], [-1.24, -0.6, D]], 0.022, c(1.1), [0, 0, 1], 0.15, 0.024); rail(kit, [-1.46, -0.35, D + 0.02], [-1.46, -0.09, D + 0.02], [0, 0, 0.055], 0.014);

  // The chest, with cut corners like the house, on a foot plate; two lids, behind a plate to each side of a strap.
  const { front: F, rear: R, wide: Y, foot, edge, top } = CHEST, k = 0.16;
  const plan = (d, z) => [[R + d, -Y + k + d * 0.4], [R + k + d * 0.4, -Y + d], [F - k - d * 0.4, -Y + d], [F - d, -Y + k + d * 0.4], [F - d, Y - k - d * 0.4], [F - k - d * 0.4, Y - d], [R + k + d * 0.4, Y - d], [R + d, Y - k - d * 0.4]].map(([x, y]) => [x, y, z]);
  kit.add(loft([plan(-0.03, foot), plan(-0.03, foot + 0.04)]), c(1.14)).add(loft([plan(0, foot + 0.03), plan(0, edge), plan(0.11, top - 0.01), plan(0.12, top)]), c(1.0));
  const w = 0.06; slab(kit, [[R, -w, foot + 0.04], [R, w, foot + 0.04], [R, w, edge], [R, -w, edge]], 0.03, c(1.14), [-1, 0, 0]);
  slab(kit, [[R, -w, edge], [R, w, edge], [R + 0.11, w, top], [R + 0.11, -w, top]], 0.03, c(1.14), [-1, 0, 1]); rivets(kit, [[R - 0.03, 0, foot + 0.1], [R - 0.03, 0, edge]], [-1, 0, 0], line, 0.12, 0.026);
  for (const s of [1, -1]) {
    laid(kit, [[R, s * 0.09, foot + 0.07], [R, s * 1.12, foot + 0.07], [R, s * 1.12, edge - 0.03], [R, s * 0.09, edge - 0.03]], 0.02, c(1.05), [-1, 0, 0], 0.14, 0.024);
    laid(kit, [[R + 0.17, s * 0.03, top], [R + 0.17, s * 1.12, top], [F - 0.15, s * 1.12, top], [F - 0.15, s * 0.03, top]], 0.026, c(1.12), [0, 0, 1], 0.18, 0.026);
    for (const y of [0.3, 0.86]) kit.box(0.12, 0.12, 0.05, DARK, at(R + 0.15, s * y, top + 0.02));
    rail(kit, [F - 0.22, s * 0.46, top + 0.02], [F - 0.22, s * 0.7, top + 0.02], [0, 0, 0.055], 0.014); rail(kit, [(F + R) / 2 - 0.12, s * Y, 1.76], [(F + R) / 2 + 0.12, s * Y, 1.76], [0, s * 0.06, 0]);
  }

  // Under it on the slope: one fat silencer to the left, an opening behind bars to the right.
  const y = 0.52, h = 0.15;
  pipe(kit, [down(0.2, y), down(0.26, y, h - 0.03), down(0.4, y, h)], 0.055, RUST, 10);
  kit.rod(0.125, 0.125, 0.42, RUST, lie(0.64, y, h), 18); for (const u of [0.4, 0.88]) kit.rod(0.135, 0.135, 0.04, DARK, lie(u, y, h), 18).box(0.05, 0.2, 0.1, DARK, lie(u, y, 0.04));
  kit.rod(0.055, 0.055, 0.16, RUST, lie(1.0, y, h), 10).rod(0.042, 0.042, 0.012, SOOTY, lie(1.104, y, h), 10);
  laid(kit, [down(0.12, -0.74), down(0.12, 0.22), down(0.95, 0.22), down(0.95, -0.74)], 0.022, c(1.1), n, 0.14, 0.024);
  kit.box(0.5 * long, 0.76, 0.012, SOOTY, lie(0.6, -0.26, 0.024)); for (let i = 0; i < 7; i++) kit.box(0.54 * long, 0.045, 0.04, c(1.18), lie(0.6, -0.59 + i * 0.11, 0.04));
}

export function bombard(m, kit) {
  const { size } = m, { gun, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, line = c(1.3), chief = seats.find((q) => q.who === 'commander');
  const own = { a: blockish, b: chested }[m.version];      // trials; without one she has her sister's tail
  chassis(m, kit, c, line, { y: HOODED.y, wide: 0.9 }, own); post(kit, c, line, seats[0].y, -0.86); house(kit, c, line, W, m.version === 'a' ? [1.94, 2.17] : undefined); hood(kit, c, line); roofed(kit, c, line, chief);

  // On the sheets: the rammer of the gun on the left, a locker and a coil of cable on the right; behind the house, unless the tail has its own, spare links.
  const { wide: O } = HOUSE, y = O + 0.15, up = (x, h) => shelf(x) + h;
  kit.handled(() => pipe(kit, [[-1.1, y, up(-1.1, 0.08)], [0.9, y, up(0.9, 0.08)]], 0.024, WOOD, 8)); kit.rod(0.066, 0.066, 0.24, WOOD, at(1.0, y, up(1.0, 0.08), 0, -0.025), 14).rod(0.07, 0.07, 0.03, STEEL, at(0.87, y, up(0.87, 0.08), 0, -0.025), 14);
  for (const x of [-0.8, 0.02, 0.62]) kit.box(0.05, 0.12, 0.11, DARK, at(x, y, up(x, 0.045)));
  kit.box(0.8, 0.24, 0.17, c(1.02), at(-0.6, -y, up(-0.6, 0.08), 0, -0.025)).box(0.83, 0.27, 0.025, c(1.16), at(-0.6, -y, up(-0.6, 0.175), 0, -0.025)); for (const x of [-0.85, -0.35]) kit.box(0.045, 0.02, 0.08, DARK, at(x, -y - 0.13, up(x, 0.14)));
  for (let i = 0; i < 3; i++) kit.add(new THREE.TorusGeometry(0.115 - i * 0.006, 0.017, 5, 18).scale(2.2, 1, 1), STEEL, at(0.42, -y, up(0.42, 0.02 + i * 0.028), 0, -0.025));
  kit.box(0.04, 0.24, 0.1, DARK, at(0.42, -y, up(0.42, 0.045)));
  if (!own) { links(kit, -1.6, 0.34, 1.62); filler(kit, c, line, -1.45, -0.32, 1.62); }
  kit.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-0.62, 0.05, HOUSE.roof + 0.03), 6).post(0.012, 0.007, 1.8, DARK, at(-0.62, 0.05, HOUSE.roof + 0.95), 4).part();

  // The shield, which turns, and the gun: a ball, a jacket as thick as a barrel, two hoops, a blunt muzzle.
  const t = new Kit(), g = new Kit(), S = HOODED.slot - 0.018, [, , gz] = gun.at, n = gun.length, r = gun.calibre / 2000;
  shield(t, c, S, HOODED.sill + 0.008 - gz, HOODED.spring - gz); m._mesh(t, m.turret, TURRET);
  g.add(new THREE.SphereGeometry(0.29, 20, 12), c(0.82), at(0.1)).rod(0.25, 0.235, 0.62, c(0.96), at(0.5), 24);
  for (const x of [0.5, 0.79]) g.rod(0.262, 0.262, 0.06, c(0.74), at(x), 24);
  for (const [x, k] of [[0.5, 0.262], [0.79, 0.262]]) for (let i = 0; i < 8; i++) { const a = (i + 0.5) * Math.PI / 4; rivet(g, [x, k * Math.cos(a), k * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], line, 0.024); }
  g.rod(0.19, 0.18, n - 0.8, c(0.86), at((n + 0.8) / 2), 24).rod(0.205, 0.215, 0.17, c(0.76), at(n - 0.085), 24).rod(r * 1.5, r * 1.5, 0.012, c(0.5), at(n + 0.001), 20).rod(r, r, 0.012, SOOTY, at(n + 0.004), 18);
  m._mesh(g, m.gun, GUN);
  m._number(m.frame, 0.5, at(-0.42, W + SIDE + 0.052, 0.74), at(-0.42, -W - SIDE - 0.052, 0.74));
}
