// The medium tank of the second faction (vehicles.js), the light tank's elder brother, with
// two guns: a short thick one in a riveted box beside the driver's post, and a long thin one
// in a low drum of a turret, which stands on an eight-sided platform over the tracks. Tall
// closed sides, and an engine deck with the exhaust lying round it and down over the tail.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { GLASS, RUST, SOOTY, along, pipe, prism, slab } from './coachwork.js';
import { ahead, around, axleEnd, behind, below, coax, cut, laid, loopTracks, rivet, rivetRing, rivets, roundLamp, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const REAR = [-2.86, 0.86, 0.44], ROUND = [[-1.9, 0.5, 0.42], [1.5, 0.68, 0.6], [2.72, 0.98, 0.46], REAR];       // circles the track lies round, [x, z, r]
export const crest = (x) => 1.44 + 0.0251 * (x - 2.72), shelf = (x) => crest(x) + 0.13;                                   // the upper run of the track, and the sheet over it
const GAPS = [[0.98, 1.2], [-1.44, -1.22]];                        // where the mud falls out of a side, from x to x
export const SIDE = 0.5;                       // how far a side stands out from the hull
const HULL = { low: 0.42, tail: -2.42, deck: 1.62, wide: 0.92, slope: [[-2.55, 1.62], [-2.98, 1.16]] };
const NOSE = { x: 2.35, z: 0.8, r: 0.42 }, POST = { x: 2.2, r: 0.31, top: 1.73 };
const BOX = { y: -0.52, half: 0.42, rear: 1.45, inner: 2.25, front: 2.6, top: 1.79, sill: 1.14 };
const PLATFORM = { front: 1.76, brow: 0.78, fore: 1.2, wide: 1.3, aft: -0.62, rear: -1.05, back: 0.86, step: 1.77, top: 1.86 };
const DRUM = { r: 1.02, low: 1.885, edge: 2.43, roof: 2.6 }, HOOD = { half: 0.19, slot: 0.1, spring: 0.36, back: 0.05 };

/** An arch [y, z], from its left foot over the top to its right one, in n flats. */
export const arch = (w, foot, spring, n = 8) => [[w, foot], ...Array.from({ length: n + 1 }, (_, i) => [w * Math.cos(i * Math.PI / n), spring + w * Math.sin(i * Math.PI / n)]), [-w, foot]];
/** What lies between two such lines, an outer and an inner one, from x0 to x1. */
export const between = (kit, outer, inner, x0, x1, color) => { for (let i = 0; i + 1 < outer.length; i++) { const ring = [outer[i], outer[i + 1], inner[i + 1], inner[i]]; kit.add(along(x0, ring, x1, ring), color); } };
/** A bar to hold on to: a flat arch from a to b, both on a face, `out` from it. */
export const rail = (kit, a, b, out, r = 0.016) => pipe(kit, [a, a.map((v, i) => v + out[i]), b.map((v, i) => v + out[i]), b], r, STEEL, 6);

/** A plate bent round an upright drum at [x, y], its middle at the angle `a` and `half` of an angle to each side, and on it a block with a slot. */
function visor(kit, c, line, [x, y], r, a, half, z0, z1, slot, wide = 0.27) {
  const n = 4, step = 2 * half / n, flat = 2 * (r + 0.03) * Math.tan(step / 2) + 0.002;
  for (let i = 0; i < n; i++) {
    const b = a - half + (i + 0.5) * step, on = (up, z) => at(x + (r + up) * Math.cos(b), y + (r + up) * Math.sin(b), z, 0, 0, b);
    kit.box(0.05, flat, z1 - z0, c(1.08), on(0.005, (z0 + z1) / 2)).box(0.02, flat * 1.06, z1 - z0 + 0.035, c(0.45), on(-0.004, (z0 + z1) / 2));
    if (i === 0 || i === n - 1) for (const z of [z0 + 0.05, (z0 + z1) / 2, z1 - 0.05]) rivet(kit, [x + (r + 0.03) * Math.cos(b), y + (r + 0.03) * Math.sin(b), z], [Math.cos(b), Math.sin(b), 0], line, 0.024);
    else rivet(kit, [x + (r + 0.03) * Math.cos(b), y + (r + 0.03) * Math.sin(b), z0 + 0.05], [Math.cos(b), Math.sin(b), 0], line, 0.024);
  }
  slit(kit, at(x + r * Math.cos(a), y + r * Math.sin(a), slot, 0, 0, a), c(1.14), SOOTY, wide);
}

/** One closed side inside its track up to the toothed wheel, in three plates, with a notch between each two of them. */
function flank(kit, c, s, W) {
  const whole = around(ROUND, 0.075, 0.2), skin = around(ROUND, 0.11, 0.34), y = s * (W + SIDE), eye = REAR[0] + 0.46, [[f0, f1], [r0, r1]] = GAPS;
  const solid = (outline) => kit.add(prism(outline, Math.min(s * (W - 0.01), y), Math.max(s * (W - 0.01), y)), c(0.86)), from = (shape, a, b) => cut(cut(shape, ahead(a)), behind(b));
  solid(from(whole, f1, 9)); solid(from(whole, r1, f0)); solid(from(whole, eye, r0));
  for (const [a, b] of GAPS) {
    const floor = crest(a) - 0.46;
    solid(cut(from(whole, a - 0.01, b + 0.01), below(floor)));
    slab(kit, [[a, s * W, floor + 0.3], [b, s * W, floor + 0.3], [b, y, floor], [a, y, floor]], 0.02, c(0.62), [0, s, 1]);
  }
  const plate = (outline, thick, k) => laid(kit, outline.map(([x, z]) => [x, y, z]), thick, c(k), [0, s, 0], 0.17, 0.028);
  plate(from(skin, f1 + 0.02, 9), 0.025, 1.0); plate(from(skin, r1 + 0.02, f0 - 0.02), 0.045, 1.08); plate(from(skin, eye + 0.03, r0 - 0.02), 0.025, 1.0);
  for (const [a, b] of GAPS) { const z = crest(a) - 0.5; plate([[a - 0.01, 0.2], [b + 0.01, 0.2], [b + 0.01, z], [a - 0.01, z]], 0.014, 0.94); }
  for (let i = 0; i < 9; i++) axleEnd(kit, -1.86 + i * 0.42, y + s * 0.02, 0.27, s, 0.055, c(1.0));
  for (const z of [0.5, 0.79, 1.08]) rail(kit, [0.42, y + s * 0.04, z], [0.68, y + s * 0.04, z], [0, s * 0.075, 0]);
  laid(kit, [[2.42, 0.86], [2.86, 0.94], [2.86, 1.18], [2.42, 1.18]].map(([x, z]) => [x, y + s * 0.02, z]), 0.03, c(1.1), [0, s, 0], 0.2, 0.026);
}

/** The nose across between the tracks, with a bar to tow by, `wide` metres of it at y0, under the gun. */
function nose(kit, c, line, W, { y: y0, wide }) {
  const { x, z, r } = NOSE, across = (y, radius, long, k, n = 28) => kit.rod(radius, radius, long, c(k), at(x, y, z, 0, 0, Math.PI / 2), n);
  across(0, r, 2 * W - 0.01, 1.0);
  for (const y of [-0.93, 0.05, 0.93]) { across(y, r + 0.014, 0.12, 1.1); for (let i = 0; i < 9; i++) { const a = -0.95 + i * 0.24; rivet(kit, [x + (r + 0.014) * Math.cos(a), y, z + (r + 0.014) * Math.sin(a)], [Math.cos(a), 0, Math.sin(a)], line, 0.028); } }
  for (const s of [1, -1]) hook(kit, x + r * 0.86, s * 0.66, z - r * 0.6, 1, c(0.8));
  for (const s of [-1, 1]) kit.box(0.16, 0.05, 0.09, c(0.8), at(2.75, y0 + s * (wide / 2 - 0.05), 0.94));
  kit.rod(0.024, 0.024, wide, STEEL, at(2.8, y0, 0.94, 0, 0, Math.PI / 2), 8);
}

/** On the nose the driver's post at y0, and the lamp in its hood at y1. */
export function post(kit, c, line, y0, y1) {
  const lz = 1.32, foot = arch(0.105, 1.1, lz); roundLamp(kit, 2.62, y1, lz, 0.085, c(0.95), c(0.75));
  kit.add(along(2.42, foot.map(([y, z]) => [y + y1 - 0.05, z]), 2.6, foot.map(([y, z]) => [y + y1 - 0.05, z])), c(1.02));

  const { x: px, r: R, top } = POST;
  kit.post(R, R, top - 0.85, c(1.04), at(px, y0, (top + 0.85) / 2), 26).box(px - 1.45, 2 * R, top - 1.2, c(1.0), at((px + 1.45) / 2, y0, (top + 1.2) / 2)).post(R + 0.014, R + 0.014, 0.04, c(1.18), at(px, y0, top - 0.015), 26);
  kit.post(R - 0.03, R - 0.045, 0.035, c(1.08), at(px, y0, top + 0.02), 24).box(0.05, 0.22, 0.03, c(0.78), at(px, y0, top + 0.05));
  for (const y of [-0.1, 0.1]) kit.box(0.2, 0.045, 0.03, c(0.78), at(px - 0.2, y0 + y, top + 0.045));
  rail(kit, [px + 0.14, y0 - 0.09, top + 0.03], [px + 0.14, y0 + 0.09, top + 0.03], [0, 0, 0.055], 0.012);
  rivetRing(kit, px, y0, top - 0.09, R, 12, line, 0.72, 2.6); rivetRing(kit, px, y0, top - 0.09, R, 9, line, -1.9, -0.6);
  visor(kit, c, line, [px, y0], R, 0, 0.78, 1.24, 1.67, 1.51);
}

/** The box of the gun in the hull: it opens in front in an upright arch, in which the gun's shield turns. */
function gunBox(kit, c, line) {
  const { y, half, rear, inner, front: X, top, sill } = BOX, spring = top - 0.29, w = 0.2, hole = arch(w, sill, spring), put = (points) => points.map(([a, z]) => [a + y, z]);
  // Its front is as thick as the shield is deep: what lies between a square and the arch.
  const square = hole.map(([a, z], i) => { if (i === 0 || i === hole.length - 1) return [Math.sign(a) * half, sill]; const u = (i - 1) * Math.PI / 8, k = Math.min(half / Math.abs(Math.cos(u) || 1e-9), (top - spring) / (Math.sin(u) || 1e-9)); return [k * Math.cos(u), spring + k * Math.sin(u)]; });
  between(kit, put(square), put(hole), inner, X, c(1.0));
  kit.box(X - 0.9 - 1.0, 2 * half, sill - 0.9, c(1.0), at((X + 1.9) / 2, y, (sill + 0.9) / 2)).box(0.012, 2 * w + 0.02, top - sill - 0.06, SOOTY, at(inner + 0.004, y, (top + sill) / 2 - 0.03));
  kit.box(inner - rear, 2 * half, top - 1.2, c(1.0), at((inner + rear) / 2, y, (top + 1.2) / 2));
  between(kit, put(arch(w + 0.045, sill - 0.03, spring)), put(hole), X - 0.01, X + 0.024, c(1.14));
  // Its roof stands out a little; on it a round plate.
  kit.box(X - rear + 0.02, 2 * half + 0.03, 0.03, c(1.08), at((X + rear) / 2 + 0.012, y, top + 0.012));
  kit.post(0.285, 0.285, 0.02, c(0.6), at(2.2, y, top + 0.03), 24).post(0.27, 0.262, 0.035, c(1.14), at(2.2, y, top + 0.04), 24);
  for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; rivet(kit, [2.2 + 0.225 * Math.cos(a), y + 0.225 * Math.sin(a), top + 0.057], [0, 0, 1], line, 0.022); }
  for (const s of [1, -1]) {
    rivets(kit, [[X, y + s * (half - 0.05), sill + 0.05], [X, y + s * (half - 0.05), top - 0.04]], [1, 0, 0], line, 0.12, 0.026);
    laid(kit, [[1.84, y + s * half, 1.42], [X - 0.05, y + s * half, 1.42], [X - 0.05, y + s * half, top - 0.03], [1.84, y + s * half, top - 0.03]], 0.018, c(1.06), [0, s, 0], 0.13, 0.026);
  }
  rivet(kit, [X, y, top - 0.045], [1, 0, 0], line, 0.026);
}

/** The sheets over the tracks, held by brackets at `xs` to a body that is `O` wide to each side. */
export function sheets(kit, c, line, W, O, xs) {
  for (const s of [1, -1]) {
    slab(kit, [[2.02, W - 0.03], [1.86, W + 0.6], [-1.3, W + 0.6], [-1.12, W - 0.03]].map(([x, y]) => [x, s * y, shelf(x) - 0.022]), 0.024, c(1.05), [0, 0, 1]);
    rivets(kit, [[1.8, s * (W + 0.56), shelf(1.8)], [-1.24, s * (W + 0.56), shelf(-1.24)]], [0, 0, 1], line, 0.2, 0.024);
    for (const x of xs) { const z = shelf(x), tri = [[s * (O - 0.01), z - 0.01], [s * (O + 0.13), z - 0.01], [s * (O - 0.01), z + 0.13]]; kit.add(along(x, s > 0 ? tri : [...tri].reverse(), x + 0.018, s > 0 ? tri : [...tri].reverse()), c(1.0)); }
  }
}

/** Plates on the faces of an eight-sided body whose outline is `low`, all but its front and rear, from z0(x) to z1, and rivets along `high`. */
export function faces(kit, c, line, low, high, z0, z1) {
  for (let i = 0; i < 8; i++) {
    const [a, b] = [low[i], low[(i + 1) % 8]], long = Math.hypot(b[0] - a[0], b[1] - a[1]), n = [(b[1] - a[1]) / long, (a[0] - b[0]) / long, 0], on = (u, z) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, z(a[0] + (b[0] - a[0]) * u)], e = 0.035 / long;
    if (i !== 3 && i !== 7) for (const [u0, u1] of long > 1 ? [[e, 0.49], [0.51, 1 - e]] : [[e, 1 - e]]) laid(kit, [on(u0, z0), on(u1, z0), on(u1, () => z1), on(u0, () => z1)], 0.018, c(1.04), n, 0.17, 0.028);
    rivets(kit, [high[i], high[(i + 1) % 8]], [0, 0, 1], line, 0.16, 0.026);
  }
}

/** The platform of the turret, eight-sided and in two steps, over sheets that cover the tracks beside it. */
function platform(kit, c, line, W) {
  const { front: F, brow, fore, wide: O, aft, rear, back, step, top } = PLATFORM;
  const plan = (d, z) => [[rear + d, -back + d * 0.4], [aft + d * 0.4, -O + d], [fore - d * 0.4, -O + d], [F - d, -brow + d * 0.4], [F - d, brow - d * 0.4], [fore - d * 0.4, O - d], [aft + d * 0.4, O - d], [rear + d, back - d * 0.4]].map(([x, y]) => [x, y, typeof z === 'function' ? z(x) : z]);
  kit.add(loft([plan(0, (x) => shelf(x) - 0.012), plan(0, step - 0.02), plan(0.02, step)]), c(0.98)).add(loft([plan(0.12, step - 0.01), plan(0.12, top - 0.015), plan(0.135, top)]), c(1.08));
  faces(kit, c, line, plan(0, 0), plan(0.07, step), (x) => shelf(x) + 0.03, step - 0.03);
  sheets(kit, c, line, W, O, [1.12, 0.28, -0.54]);
  for (const s of [1, -1]) {
    for (const x of [0.62, -0.36]) rail(kit, [x, s * (O + 0.01), 1.68], [x + 0.26, s * (O + 0.01), 1.68], [0, s * 0.07, 0]);
  }
  // What lies on the sheets: a locker on the right, a bar and a spade on the left.
  const y = O + 0.155, up = (x, h) => shelf(x) + h;
  kit.box(0.72, 0.24, 0.17, c(1.02), at(-0.12, -y, up(-0.12, 0.08), 0, -0.025)).box(0.75, 0.27, 0.025, c(1.16), at(-0.12, -y, up(-0.12, 0.175), 0, -0.025));
  for (const x of [-0.34, 0.1]) kit.box(0.045, 0.02, 0.08, DARK, at(x, -y - 0.13, up(x, 0.14)));
  pipe(kit, [[-0.98, y - 0.05, up(-0.98, 0.04)], [0.9, y - 0.05, up(0.9, 0.04)]], 0.018, STEEL, 6);
  kit.handled(() => pipe(kit, [[-0.72, y + 0.05, up(-0.72, 0.045)], [0.2, y + 0.05, up(0.2, 0.045)]], 0.02, WOOD, 6)); kit.box(0.28, 0.17, 0.02, STEEL, at(0.32, y + 0.04, up(0.32, 0.045), 0, -0.025)).box(0.03, 0.14, 0.03, WOOD, at(-0.72, y + 0.05, up(-0.72, 0.045)));
  for (const x of [-0.45, 0.02, 0.7]) kit.box(0.05, 0.22, 0.05, DARK, at(x, y - 0.01, up(x, 0.028)));
  laid(kit, [[-0.86, -0.3, top], [-0.86, 0.3, top], [-0.6, 0.3, top], [-0.6, -0.3, top]], 0.014, c(1.0), [0, 0, 1], 0.17, 0.022);
}

/** Behind the platform a lower half round with a hatch. */
function apse(kit, c, line) {
  const { deck: D } = HULL, { rear } = PLATFORM;
  const round = (r, z) => Array.from({ length: 17 }, (_, i) => { const a = Math.PI * (0.5 + i / 16); return [rear + 0.04 + r * Math.cos(a), r * Math.sin(a), z]; }), R = 0.72, up = 1.755;
  kit.add(loft([round(R, D - 0.02), round(R, up - 0.02), round(R - 0.02, up)]), c(1.02)); rivetRing(kit, rear + 0.04, 0, D + 0.05, R, 14, line, Math.PI * 0.55, Math.PI * 1.5);
  for (let i = 0; i < 13; i++) { const a = Math.PI * (0.54 + i * 0.92 / 12); rivet(kit, [rear + 0.04 + (R - 0.06) * Math.cos(a), (R - 0.06) * Math.sin(a), up], [0, 0, 1], line, 0.022); }
  laid(kit, [[-1.52, -0.27, up], [-1.52, 0.27, up], [-1.14, 0.27, up], [-1.14, -0.27, up]], 0.024, c(1.12), [0, 0, 1], 0.14, 0.022);
  for (const y of [-0.17, 0.17]) kit.box(0.14, 0.03, 0.035, DARK, at(-1.13, y, up + 0.035));
  kit.post(0.05, 0.045, 0.03, DARK, at(-1.36, 0, up + 0.035), 10);
}

/** The engine's deck, and the pipe that lies round it. */
function tail(kit, c, line) {
  const { deck: D, wide: O, slope: [[ax, az], [bx, bz]], tail: T } = HULL, long = Math.hypot(bx - ax, bz - az), n = [(bz - az) / long, 0, (ax - bx) / long], fall = Math.atan2(az - bz, ax - bx);
  kit.add(prism([[-2.9, 1.06], [T, 1.0], [-1.0, 1.0], [-1.0, D], [ax, az], [bx, bz]], -O, O), c(0.98));
  const down = (u, y, lift = 0) => [ax + (bx - ax) * u + n[0] * lift, y, az + (bz - az) * u + n[2] * lift], lie = (u, y, lift) => at(...down(u, y, lift), 0, -fall);
  for (const s of [1, -1]) {
    rivets(kit, [[-1.72, s * (O - 0.05), D], [ax, s * (O - 0.05), D]], [0, 0, 1], line, 0.14, 0.026); rivets(kit, [down(0.05, s * (O - 0.05)), down(1, s * (O - 0.05))], n, line, 0.13, 0.026);
    laid(kit, [[-2.5, s * O, 1.46], [-1.36, s * O, 1.48], [-1.36, s * O, D - 0.02], [-2.5, s * O, D - 0.02]], 0.014, c(1.05), [0, s, 0], 0.15, 0.022);
    for (let i = 0; i < 8; i++) kit.box(0.05, 0.012, 0.09, SOOTY, at(-2.42 + i * 0.1, s * (O + 0.012), 1.545)).box(0.022, 0.035, 0.1, c(1.14), at(-2.392 + i * 0.1, s * (O + 0.022), 1.545, 0, 0, s * -0.5));
  }
  // The deck: a hatch over the engine with a handle, a plate with slots on the slope.
  laid(kit, [[-2.5, -0.42, D], [-2.5, 0.42, D], [-2.06, 0.42, D], [-2.06, -0.42, D]], 0.022, c(1.1), [0, 0, 1], 0.14, 0.024);
  for (const y of [-0.24, 0.24]) kit.box(0.07, 0.1, 0.035, DARK, at(-2.05, y, D + 0.018));
  rail(kit, [-2.38, -0.13, D + 0.015], [-2.38, 0.13, D + 0.015], [0, 0, 0.06], 0.014);
  laid(kit, [down(0.14, -0.2), down(0.14, 0.2), down(0.4, 0.34), down(0.9, 0.34), down(0.9, -0.34), down(0.4, -0.34)], 0.022, c(1.1), n, 0.13, 0.022);
  for (const u of [0.5, 0.62, 0.74]) kit.box(0.035, 0.4, 0.012, SOOTY, lie(u, 0, 0.024)).box(0.045, 0.42, 0.012, c(1.2), lie(u - 0.05, 0, 0.034));

  // The exhaust: out of the deck, through a fat silencer across it, along both edges and down over the tail.
  const y = 0.67, h = D + 0.085, r = 0.05, e = 0.085, x = -1.92;
  const half = (s) => [[x, s * 0.3, h], [x, s * (y - 0.13), h], [x - 0.04, s * (y - 0.04), h], [x - 0.13, s * y, h], [ax - 0.02, s * y, h], down(0.07, s * y, e), down(0.86, s * y, e), [bx - 0.09, s * y, bz + 0.03], [bx - 0.09, s * y, bz - 0.07]];
  for (const s of [1, -1]) {
    pipe(kit, half(s), r, RUST, 10); kit.post(0.036, 0.036, 0.014, SOOTY, at(bx - 0.09, s * y, bz - 0.084), 10);
    for (const px of [-2.2, -2.48]) kit.box(0.045, 0.15, 0.1, DARK, at(px, s * y, D + 0.05)).rod(r + 0.012, r + 0.012, 0.045, DARK, at(px, s * y, h), 10);
    kit.box(0.05, 0.15, 0.09, DARK, lie(0.6, s * y, 0.045)).rod(r + 0.012, r + 0.012, 0.05, DARK, lie(0.6, s * y, e), 10);
    kit.post(0.04, 0.04, 0.1, RUST, at(x, s * 0.22, D + 0.04), 10).post(0.075, 0.075, 0.02, DARK, at(x, s * 0.22, D + 0.01), 12);
  }
  kit.rod(0.078, 0.078, 0.66, RUST, at(x, 0, h, 0, 0, Math.PI / 2), 16); for (const s of [-1, 0, 1]) kit.rod(0.088, 0.088, 0.035, DARK, at(x, s * 0.29, h, 0, 0, Math.PI / 2), 16);
}

/** Under the tail the axle of the toothed wheels, in three bearings, and the hook. */
function axle(kit, c, W, size) {
  const T = HULL.tail;
  kit.rod(0.05, 0.05, 2 * W - 0.02, STEEL, at(REAR[0], 0, REAR[1], 0, 0, Math.PI / 2), 10);
  for (const [q, w] of [[-0.68, 0.18], [0, 0.24], [0.68, 0.18]]) kit.rod(0.115, 0.115, w, c(0.95), at(REAR[0], q, REAR[1], 0, 0, Math.PI / 2), 16).rod(0.124, 0.124, 0.03, c(1.15), at(REAR[0], q, REAR[1], 0, 0, Math.PI / 2), 16).box(0.44, w * 0.7, 0.14, c(0.9), at(REAR[0] + 0.24, q, REAR[1]));
  laid(kit, [[T, -0.55, 0.62], [T, 0.55, 0.62], [T, 0.55, 0.76], [T, -0.55, 0.76]], 0.02, c(1.05), [-1, 0, 0], 0.16, 0.024);
  const [hx, hz] = size.hook; kit.box(T - hx - 0.06, 0.12, 0.09, c(0.75), at((T + hx + 0.1) / 2, 0, hz)); hook(kit, hx + 0.1, 0, hz, -1, c(0.7));
}

/** All below the platform, with the nose and the engine's deck. The assault gun has the same with a `deck` of its own. */
export function chassis(m, kit, c, line, bar = { y: -0.53, wide: 0.76 }, deck = tail) {
  const { size } = m, W = size.tracks.gauge / 2;
  loopTracks(m, ROUND, { out: W + size.tracks.width / 2 + 0.02, width: size.tracks.width, drive: 3, pitch: 0.21, deep: 0.8 });
  for (const s of [1, -1]) flank(kit, c, s, W);
  const { low, tail: T } = HULL;
  kit.add(prism([[T, low + 0.18], [T + 0.24, low], [NOSE.x, low], [NOSE.x, 1.2], [PLATFORM.front - 0.05, 1.5], [T, 1.5]], -W + 0.004, W - 0.004), c(0.92));
  nose(kit, c, line, W, bar); deck(kit, c, line); axle(kit, c, W, size);
}

/** What turns in the arch for a gun: an upright shield of radius S from z `base` to `up`, round above. */
export function shield(kit, c, S, base, up) {
  kit.post(S, S, up - base, c(0.94), at(0, 0, (up + base) / 2), 26).add(new THREE.SphereGeometry(S, 26, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), c(0.94), at(0, 0, up));
  for (const s of [1, -1]) kit.box(0.03, 0.025, up - base - 0.02, c(1.14), at(S * 0.86, s * S * 0.5676, (up + base) / 2));
}

export function frigate(m, kit) {
  const { size } = m, { gun, second, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, line = c(1.3);
  chassis(m, kit, c, line); post(kit, c, line, seats[0].y, 0.05); gunBox(kit, c, line); platform(kit, c, line, W); apse(kit, c, line);

  // The turret: a low drum with upright sides, a rounded edge and a flat roof.
  const [tx, , tz] = gun.at, t = new Kit(), { r: R, low: foot, edge, roof } = DRUM, high = roof - tz, z0 = foot - tz;
  kit.post(R - 0.07, R - 0.07, 0.05, c(0.6), at(tx, 0, PLATFORM.top + 0.01), 32);
  const wall = [[R, foot], [R, edge - 0.01], [R, edge], [R - 0.02, edge + 0.06], [R - 0.055, edge + 0.115], [R - 0.105, edge + 0.152], [R - 0.16, roof]];
  t.add(new THREE.LatheGeometry(wall.map(([r, z]) => new THREE.Vector2(r, z - tz)), 40).rotateX(Math.PI / 2), c(0.98)).post(R - 0.01, R - 0.01, 0.016, c(0.7), at(0, 0, z0 + 0.008), 32).post(R - 0.15, R - 0.155, 0.03, c(1.05), at(0, 0, high - 0.006), 40);
  const all = [0.3, 2 * Math.PI - 0.56];                          // round the drum but for the hood and the machine gun
  rivetRing(t, 0, 0, z0 + 0.05, R, 34, line, ...all); rivetRing(t, 0, 0, edge - tz - 0.02, R, 34, line, ...all);
  for (let i = 0; i < 26; i++) { const a = (i + 0.5) * Math.PI / 13; if (Math.abs(Math.sin(a)) > 0.24 || Math.cos(a) < 0) rivet(t, [(R - 0.21) * Math.cos(a), (R - 0.21) * Math.sin(a), high + 0.009], [0, 0, 1], line, 0.024); }
  for (const a of [1.25, -1.25, 2.55, -2.55]) {
    const h = edge - foot - 0.12; t.box(0.02, 0.13, h, c(1.07), at((R - 0.002) * Math.cos(a), (R - 0.002) * Math.sin(a), z0 + 0.09 + h / 2, 0, 0, a));
    for (const e of [-0.04, 0.04]) rivets(t, [[R * Math.cos(a) - e * Math.sin(a), R * Math.sin(a) + e * Math.cos(a), z0 + 0.12], [R * Math.cos(a) - e * Math.sin(a), R * Math.sin(a) + e * Math.cos(a), edge - tz - 0.05]].map(([x, y, z]) => [x + 0.008 * Math.cos(a), y + 0.008 * Math.sin(a), z]), [Math.cos(a), Math.sin(a), 0], line, 0.11, 0.024);
  }

  // The gun's housing: a tall arch, open in front in a slot, that runs back over the roof as a round hood.
  const { half: w, slot: q, spring, back } = HOOD, X = gun.out + 0.24, sole = z0 + 0.012, big = arch(w, sole, spring), small = arch(q, sole + 0.05, spring);
  between(t, big, small, 0.72, X, c(1.02)); t.box(X - 0.72, 2 * w, 0.05, c(1.02), at((X + 0.72) / 2, 0, sole + 0.025)).box(0.02, 2 * q + 0.02, spring - sole + 0.08, SOOTY, at(gun.out - 0.12, 0, (spring + sole) / 2 + 0.04));
  const ring = (points, x) => points.map(([y, z]) => [-z, y, x(z)]), cap = arch(w, high - 0.04, spring);
  t.add(loft([ring(cap, (z) => back + (z - high) * 2.4), ring(cap, () => 0.74)]).rotateY(Math.PI / 2), c(1.02));
  between(t, arch(w + 0.02, sole, spring), small, X - 0.045, X + 0.014, c(1.14));
  for (let i = 1; i + 1 < big.length; i += 2) { const a = (i - 1) * Math.PI / 8; rivet(t, [X + 0.014, 0.152 * Math.cos(a), spring + 0.152 * Math.sin(a)], [1, 0, 0], line, 0.022); }
  for (const s of [1, -1]) rivets(t, [[X + 0.014, s * 0.152, sole + 0.06], [X + 0.014, s * 0.152, spring - 0.06]], [1, 0, 0], line, 0.13, 0.022);

  // To its left a plate with a slot, to its right the machine gun in a round port.
  visor(t, c, line, [0, 0], R, 0.5, 0.22, -0.26, 0.17, 0.02, 0.25);
  const mgY = gun.beside[1], port = Math.sqrt(R * R - mgY * mgY);
  t.rod(0.125, 0.125, 0.1, c(0.9), at(port - 0.02, mgY, 0), 18).rod(0.108, 0.108, gun.out + 0.03 - port, c(1.12), at((gun.out + 0.03 + port) / 2, mgY, 0), 18);

  // On its roof: the hatch to the left with its lid laid over to the right, a sight, a ventilator.
  const chief = seats.find((s) => s.who === 'commander'), hx = chief.x - tx + 0.03, hy = chief.y;
  t.post(0.37, 0.36, 0.035, c(0.92), at(hx, hy, high + 0.015), 24).post(0.32, 0.31, 0.06, c(1.1), at(hx, hy, high + 0.05), 24).post(0.26, 0.26, 0.01, SOOTY, at(hx, hy, high + 0.077), 20);
  const lid = at(hx, hy - 0.33, high + 0.1, 0.12, 0), lie = (x, y, z) => lid.clone().multiply(at(x, y, z));
  t.post(0.3, 0.3, 0.03, c(1.16), lie(0, -0.31, 0), 24).post(0.23, 0.22, 0.02, c(0.98), lie(0, -0.31, 0.02), 22);
  for (const x of [-0.1, 0.1]) t.box(0.05, 0.16, 0.05, DARK, at(hx + x, hy - 0.34, high + 0.075));
  rail(t, [0.0, -0.36, 0.03], [0.0, -0.22, 0.03], [0, 0, 0.05], 0.011); t.box(0.012, 0.012, 0.012, STEEL, lie(0, -0.31, 0.03));
  t.post(0.105, 0.1, 0.02, c(0.8), at(0.36, -0.44, high + 0.012), 18).post(0.066, 0.06, 0.035, c(1.14), at(0.36, -0.44, high + 0.02), 16).post(0.036, 0.036, 0.008, GLASS, at(0.36, -0.44, high + 0.04), 12);
  t.post(0.05, 0.05, 0.05, DARK, at(0.42, 0.42, high + 0.02), 8).post(0.095, 0.05, 0.045, c(1.0), at(0.42, 0.42, high + 0.06), 14);
  t.part('aerial').box(0.08, 0.08, 0.03, DARK, at(-R - 0.03, -0.12, 0.1)).post(0.03, 0.03, 0.09, DARK, at(-R - 0.035, -0.12, 0.15), 6).post(0.012, 0.007, 1.7, DARK, at(-R - 0.035, -0.12, 1.02), 4).part();
  m._mesh(t, m.turret, TURRET);

  // Its gun, long and thin, in a short sleeve; its shield fills the slot as it tips.
  const g = new Kit(), n = gun.length, b = gun.calibre / 2000;
  g.add(new THREE.CylinderGeometry(0.17, 0.17, 0.185, 20), c(0.8)).rod(0.082, 0.07, 0.62, c(0.92), at(0.38), 16).rod(0.08, 0.08, 0.05, c(0.7), at(0.67), 16);
  g.rod(b * 2.2, b * 1.7, n - 0.68, DARK, at((n + 0.68) / 2), 12).rod(b * 2.3, b * 2.3, 0.1, STEEL, at(n - 0.05), 12).rod(b, b, 0.012, SOOTY, at(n + 0.002), 10);
  g.add(new THREE.SphereGeometry(0.082, 12, 8), c(0.75), at(0.01, mgY, 0)); coax(g, gun.beside, 0.018);
  m._mesh(g, m.gun, GUN);

  // The gun in the hull: an upright shield, round above, that turns in its arch, and in it a ball that tips.
  const [, , sz] = second.at, u = new Kit(), k = new Kit(), S = 0.185, up = BOX.top - 0.29 - sz, base = BOX.sill + 0.008 - sz, long = second.length, j = second.calibre / 2000;
  shield(u, c, S, base, up);
  m._mesh(u, m.turret2, TURRET);
  k.add(new THREE.SphereGeometry(0.16, 16, 10), c(0.8), at(0.06)).rod(0.116, 0.108, 0.5, c(0.96), at(0.37), 20).rod(0.122, 0.122, 0.05, c(0.72), at(0.6), 20);
  k.rod(0.094, 0.086, long - 0.62, c(0.86), at((long + 0.6) / 2), 18).rod(0.1, 0.09, 0.14, c(0.74), at(long - 0.07), 18).rod(j, j, 0.012, SOOTY, at(long + 0.002), 14);
  m._mesh(k, m.gun2, GUN);

  m._number(m.frame, 0.5, at(-0.42, W + SIDE + 0.052, 0.74), at(-0.42, -W - SIDE - 0.052, 0.74));
  const side = (s) => at(-R * Math.sin(0.32), s * (R + 0.004) * Math.cos(0.32), -0.03, 0, 0, s * 0.32);
  m._number(m.turret, 0.36, side(1), side(-1));
}
