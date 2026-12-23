// What the three half-tracks of the second faction share. All of them (launch.js, gunboat.js, tug.js): one
// wheel on each side in front, and behind it a long low track that hangs on one pin in the middle of a
// riveted beam, its small wheels hidden behind that. The two with armour: a round-cornered casing over
// the engine, a roller in front for ditches, spare wheels at its flanks and a closed cab with one slot.

import * as THREE from '../vendor/three.module.min.js';
import { at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { RUST, SOOTY, pipe, prism, slab } from './coachwork.js';
import { dishWheel, laid, loopTracks, mudguard, rivet, rivetRing, rivets, roundLamp, slotPlate } from './riveted.js';

const ROUND = [[-2.46, 0.2, 0.14], [-0.72, 0.2, 0.14], [-0.12, 0.45, 0.25], [-2.8, 0.4, 0.26]];     // circles the track lies round, [x, z, r]
const BEAM = [[-2.93, 0.33], [-2.82, 0.25], [-0.6, 0.25], [-0.04, 0.37], [-0.0, 0.43], [-0.04, 0.52], [-0.14, 0.55], [-2.8, 0.51], [-2.93, 0.45]];
const PIN = [-1.46, 0.39], INNER = 0.66, ARCH = 0.57, LOW = 0.6;

/** A plate that lies flat, its outline [x, y] with a round hole at x of radius r, from z down by `thick`. */
export function holed(kit, outline, [x, r], z, thick, color) {
  const shape = new THREE.Shape(outline.map((p) => new THREE.Vector2(...p)));
  shape.holes.push(new THREE.Path(Array.from({ length: 20 }, (_, i) => new THREE.Vector2(x + r * Math.cos(i * Math.PI / 10), r * Math.sin(i * Math.PI / 10)))));
  kit.add(new THREE.ExtrudeGeometry(shape, { depth: thick, bevelEnabled: false }), color, at(0, 0, z - thick));
}

/** A plate 3 cm thick whose outer face has these corners in turn; `out` as for a slab. */
export function shell(kit, corners, color, out) {
  const [a, b, d] = [0, 1, corners.length > 3 ? 3 : 2].map((i) => new THREE.Vector3(...corners[i])), n = b.sub(a).cross(d.sub(a)).normalize();
  if (n.dot(new THREE.Vector3(...out)) < 0) n.negate();
  slab(kit, corners.map((p) => new THREE.Vector3(...p).addScaledVector(n, -0.03).toArray()), 0.03, color, out);
}

/** Lozenges raised a little on a floor, lying one way and the other. */
export function treads(kit, x0, x1, half, z, color) {
  const out = [], nx = Math.round((x1 - x0) / 0.15), ny = Math.round(2 * half / 0.15);
  for (let i = 0; i < nx; i++) for (let k = 0; k < ny; k++) {
    const x = x0 + (i + 0.5) * (x1 - x0) / nx, y = -half + (k + 0.5) * 2 * half / ny, a = (i + k) % 2 ? 0.785 : -0.785, [cx, cy] = [0.05 * Math.cos(a), 0.05 * Math.sin(a)], [sx, sy] = [-cy * 0.3, cx * 0.3];
    out.push(x - cx, y - cy, z, x + sx, y + sy, z, x - sx, y - sy, z, x + cx, y + cy, z, x - sx, y - sy, z, x + sx, y + sy, z);
    for (const t of [out.length - 18, out.length - 9]) if ((out[t + 3] - out[t]) * (out[t + 7] - out[t + 1]) < (out[t + 4] - out[t + 1]) * (out[t + 6] - out[t])) for (let j = 0; j < 3; j++) [out[t + 3 + j], out[t + 6 + j]] = [out[t + 6 + j], out[t + 3 + j]];
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(out, 3)); g.computeVertexNormals();
  kit.handled(() => kit.add(g, color));
}

/** Wheels, tracks, frame, exhaust and hook: `rear` is where the body ends, `belly` how high the box between the tracks goes. */
export function running(m, kit, { rear, belly }) {
  const { size } = m, { wheels, tracks } = size, c = (k) => m._shade(k), line = c(1.3), [fore] = wheels.axles, mid = tracks.gauge / 2 + tracks.width / 2 + 0.02, skin = mid + tracks.width / 2 + 0.025;
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);
  loopTracks(m, ROUND, { out: mid, width: tracks.width, drive: 2, pitch: 0.165, deep: 0.6, rollers: [[-2.8, 0.4, 0.23]] });
  const [px, pz] = PIN, across = (x, z, r, half, color, n = 8) => kit.rod(r, r, 2 * half, color, at(x, 0, z, 0, 0, Math.PI / 2), n);
  for (const [x, z] of [[-0.12, 0.45], [-2.8, 0.4]]) across(x, z, 0.05, skin + 0.03, DARK);
  across(px, pz, 0.075, skin + 0.09, STEEL, 12); across(px, pz, 0.12, skin + 0.065, c(0.8), 14);
  for (const s of [1, -1]) {
    // The beam, a plate over its joint in the middle, blocks at its ends, and the small wheels and one roller behind it.
    const y = s * (skin + 0.045);
    kit.add(prism(BEAM, Math.min(s * skin, y), Math.max(s * skin, y)), c(0.9));
    laid(kit, [[px - 0.24, y, 0.27], [px + 0.24, y, 0.27], [px + 0.24, y, 0.51], [px - 0.24, y, 0.51]], 0.022, c(1.05), [0, s, 0], 0.13, 0.022);
    for (const x of [-2.3, -0.68]) kit.box(0.014, 0.01, 0.25, DARK, at(x, y + s * 0.002, 0.385));
    for (const z of [0.29, 0.485]) for (const [a, b] of [[-2.72, -1.76], [-1.16, -0.5]]) rivets(kit, [[a, y, z], [b, y, z]], [0, s, 0], line, 0.16, 0.022);
    for (const [x, z] of [[-0.14, 0.45], [-2.78, 0.39]]) kit.box(0.2, 0.05, 0.09, c(1.1), at(x, y + s * 0.012, z));
    for (let i = 0; i < 5; i++) kit.rod(0.105, 0.105, 0.26, c(0.7), at(-0.72 - i * 0.435, s * mid, 0.183, 0, 0, Math.PI / 2), 10);
    kit.rod(0.06, 0.06, 0.24, c(0.7), at(px, s * mid, 0.6, 0, 0, Math.PI / 2), 10).box(0.06, 0.05, 0.22, DARK, at(px, s * (mid - 0.15), 0.5));
    // The frame, the front springs, and the wheel's mudguard on two stays.
    kit.box(4.1, 0.08, 0.14, c(0.6), at(0.55, s * 0.38, 0.6));
    for (const [long, z] of [[0.9, 0.55], [0.56, 0.52]]) kit.box(long, 0.07, 0.025, DARK, at(fore, s * 0.5, z));
    mudguard(kit, c, s, { x: fore, z: wheels.r, r: ARCH, from: 0.76, to: 1.12 });
    for (const a of [0.28, 0.74]) { const x = fore + ARCH * Math.cos(a * Math.PI), z = wheels.r + ARCH * Math.sin(a * Math.PI) - 0.045; pipe(kit, [[x, s * 0.42, z], [x, s * 0.92, z]], 0.02, DARK, 6); }
  }
  kit.box(3.1, 2 * INNER - 0.04, belly - 0.36, c(0.66), at(-1.4, 0, (belly + 0.36) / 2));
  // One exhaust, low on the right, out under the rear beam.
  pipe(kit, [[1.2, -0.24, 0.5], [0.5, -0.24, 0.32], [rear + 0.1, -0.24, 0.32], [rear - 0.14, -0.24, 0.38]], 0.032, RUST, 8);
  kit.rod(0.075, 0.075, 0.7, RUST, at(-0.2, -0.24, 0.32), 12).rod(0.021, 0.021, 0.01, SOOTY, at(rear - 0.152, -0.24, 0.382), 8);
  kit.box(0.08, 1.3, 0.14, c(0.85), at(rear - 0.02, 0, 0.72)); hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.8));
  for (const s of [1, -1]) kit.box(0.04, 0.12, 0.07, DARK, at(rear - 0.07, s * 0.56, 0.72)).box(0.012, 0.09, 0.045, '#7c2a20', at(rear - 0.092, s * 0.56, 0.72));
  return { c, line };
}

// ---- The two with armour. The sides of the body lean inwards from a sill over the tracks.

/** The rear of the body, the floor, the roof of the cab; the sill: half its width, its lower and upper edge. */
export const REAR = -3.15, FLOOR = 0.88, ROOF = 1.96, SILL = 1.08, SILL0 = 0.82, SILL1 = 0.98;
const LEAN = 0.265, HOOD = [[0.8, 1.6], [2.76, 1.34]], FLANK = [[0.8, 0.6], [2.5, 0.47]], SCREEN = [0.68, 1.86], FLARE = 0.12;
const between = ([a, b], [c, d], x) => b + (d - b) * (x - a) / (c - a);
const top = (x) => between(...HOOD, x), wide = (x) => between(...FLANK, Math.min(x, 2.5));
/** A point of the leaning side at x and z, `out` proud of it. */
export const side = (s, x, z, out = 0) => [x, s * (SILL - (z - SILL1) * LEAN + out), z + out * LEAN];
export const OUT = (s) => [0, s, LEAN];

/** The casing over the engine: upright, blunt, its corners rounded, with a raised plate on it, under which the warm air comes out. */
function casing(kit, c, line) {
  const R = 0.26, [, [x1, w1]] = FLANK, corner = (s, less) => Array.from({ length: 5 }, (_, i) => { const a = (s > 0 ? i : i - 4) * Math.PI / 8; return [x1 + (R - less) * Math.cos(a), s * (w1 - R) + (R - less) * Math.sin(a)]; });
  const plan = (less = 0) => [[0.8, less - 0.6], ...corner(-1, less), ...corner(1, less), [0.8, 0.6 - less]], ring = (less, z) => plan(less).map(([x, y]) => [x, y, z(x)]), nose = plan();
  kit.add(loft([ring(0.05, () => LOW), ring(0, () => LOW + 0.07), ring(0, (x) => top(x) - 0.03), ring(0.03, top)]), c(1.0));
  // A bead round its upper edge with rivets below it, and round the corners the straps over the joints.
  pipe(kit, nose.map(([x, y]) => [x, y, top(x) - 0.03]), 0.016, c(1.14), 5);
  for (const s of [1, -1]) {
    const flank = (x, z, out = 0) => [x + out * 0.076, s * (wide(x) + out), z], face = [0.076, s, 0], turn = -s * Math.atan2(0.13, 1.7);
    rivets(kit, [flank(0.86, top(0.86) - 0.08), flank(2.44, top(2.44) - 0.08)], face, line, 0.13, 0.022); rivets(kit, [flank(0.86, LOW + 0.1), flank(2.44, LOW + 0.1)], face, line, 0.16, 0.022);
    slab(kit, [flank(2.36, LOW + 0.07), flank(2.48, LOW + 0.07), flank(2.48, top(2.48) - 0.05), flank(2.36, top(2.36) - 0.05)], 0.014, c(1.08), face);
    for (const x of [2.385, 2.455]) rivets(kit, [flank(x, LOW + 0.18, 0.014), flank(x, top(x) - 0.14, 0.014)], face, line, 0.13, 0.02);
    // A lid in the flank, its hinges above and a handle.
    laid(kit, [flank(1.66, 1.06), flank(2.28, 1.02), flank(2.28, 1.27), flank(1.66, 1.35)], 0.022, c(1.05), face, 0.13, 0.022);
    for (const x of [1.8, 2.14]) kit.box(0.09, 0.04, 0.035, c(0.72), at(...flank(x, top(x) - 0.125, 0.02), 0, 0, turn)); kit.box(0.12, 0.03, 0.022, STEEL, at(...flank(1.97, 1.09, 0.035), 0, 0, turn));
  }
  for (const s of [1, -1]) rivets(kit, [[2.758, s * 0.18, LOW + 0.2], [2.758, s * 0.18, 1.24]], [1, 0, 0], line, 0.13, 0.022);
  for (const a of [-0.8, -0.27, 0.27, 0.8]) { const y = a * 0.24; rivet(kit, [2.758, y, LOW + 0.1], [1, 0, 0], line, 0.024); rivet(kit, [2.758, y, 1.27], [1, 0, 0], line, 0.024); }
  // In the flat front a cap over the hole for the starting handle, and a slot in a raised block.
  kit.rod(0.075, 0.075, 0.03, c(0.86), at(2.77, 0, 0.82), 14).rod(0.032, 0.032, 0.05, STEEL, at(2.775, 0, 0.82), 6);
  // The raised plate, a dark gap under it.
  const raised = (d, up) => [[1.02, 0.43 + d], [1.72, 0.39 + d], [2.22 + d, 0.17 + d * 0.5]].flatMap(([x, y], i, all) => [[x - (i ? 0 : d), y, top(x) + up]]).concat([[2.22 + d, -0.17 - d * 0.5, top(2.22) + up], [1.72, -0.39 - d, top(1.72) + up], [1.02 - d, -0.43 - d, top(1.02) + up]]);
  slab(kit, raised(-0.02, -0.004), 0.034, SOOTY, [0.13, 0, 1]); slab(kit, raised(0, 0.03), 0.034, c(1.05), [0.13, 0, 1]);
  const lid = raised(-0.05, 0.063); rivets(kit, [...lid, lid[0]], [0.13, 0, 1], line, 0.15, 0.022);
  kit.box(1.18, 0.014, 0.012, DARK, at(1.62, 0, top(1.62) + 0.066, 0, 0.132));
  for (const s of [1, -1]) pipe(kit, [[1.12, s * 0.12, top(1.12) + 0.06], [1.12, s * 0.12, top(1.12) + 0.1], [1.12, s * 0.27, top(1.12) + 0.1], [1.12, s * 0.27, top(1.12) + 0.06]], 0.011, STEEL, 5);
  kit.box(0.05, 0.24, 0.05, DARK, at(2.34, 0.57, 1.1)); roundLamp(kit, 2.36, 0.69, 1.13, 0.11, c(0.95), c(0.75));
}

/** The roller below the nose, on two arms with a stay each. */
function roller(kit, c) {
  const [x, z, r, half] = [2.92, 0.46, 0.17, 0.42], lie = (radius, long, color, y = 0, n = 16) => kit.rod(radius, radius, long, color, at(x, y, z, 0, 0, Math.PI / 2), n);
  kit.handled(() => { lie(r, 2 * half, c(0.92)); for (const y of [0.4, 0.14, -0.14, -0.4]) lie(r + 0.012, 0.05, c(1.1), y); });
  lie(0.035, 2 * half + 0.22, STEEL, 0, 8);
  for (const s of [1, -1]) {
    kit.add(prism([[2.3, 0.53], [x + 0.02, z - 0.06], [x + 0.07, z], [x + 0.02, z + 0.06], [2.3, 0.67]], s * 0.475 - 0.02, s * 0.475 + 0.02), c(1.08));
    kit.box(0.1, 0.14, 0.13, c(0.6), at(2.36, s * 0.43, 0.6)); lie(0.05, 0.035, DARK, s * 0.52, 10); pipe(kit, [[2.86, s * 0.475, 0.5], [2.58, s * 0.43, 0.68]], 0.014, STEEL, 5);
  }
}

/** The front of an armoured one: casing, roller, spare wheels and the closed cab back to `back`; round `hole`, [x, r], a man stands in its roof. */
export function front(m, kit, { c, line }, back, hole = null) {
  casing(kit, c, line); roller(kit, c);
  const [sx, sz] = SCREEN, Y = side(1, 0, ROOF)[1], out = [ROOF - sz, 0, sx - FLARE];
  slotPlate(kit, c, { low: HOOD[0], high: SCREEN, slot: [1.7, 1.765], wide: () => 0.6, half: 0.44 });
  kit.box(0.02, 1.0, 0.16, SOOTY, at(0.6, 0, 1.73));
  // The roof: a slope ahead, then flat; a rim of rivets, and a lip where it meets the plate with the slot.
  shell(kit, [[sx, -0.6, sz], [sx, 0.6, sz], [FLARE, Y, ROOF], [FLARE, -Y, ROOF]], c(1.0), out); kit.box(0.05, 1.22, 0.03, c(1.14), at(sx + 0.01, 0, sz + 0.005));
  const flat = [[back, -Y], [FLARE, -Y], [FLARE, Y], [back, Y]];
  if (hole) holed(kit, flat, hole, ROOF, 0.03, c(1.0)); else slab(kit, flat.map(([x, y]) => [x, y, ROOF - 0.03]), 0.03, c(1.0), [0, 0, 1]);
  rivets(kit, [[FLARE, -Y + 0.05, ROOF], [FLARE, Y - 0.05, ROOF]], [0, 0, 1], line, 0.16, 0.022); rivets(kit, [[sx - 0.06, -0.52, sz + 0.012], [sx - 0.06, 0.52, sz + 0.012]], out, line, 0.15, 0.022);
  for (const s of [1, -1]) {
    // Facets from the casing out to the sides, then the side itself, one plate from the sill to the roof.
    const a = [0.8, s * 0.6, LOW + 0.05], b = [0.8, s * 0.6, 1.6], e = [sx, s * 0.6, sz], roof = [FLARE, s * Y, ROOF], sill = side(s, FLARE, SILL1), foot = [FLARE, s * SILL, SILL0];
    shell(kit, [b, e, roof], c(1.02), [0.4, s, 0.3]); shell(kit, [b, roof, sill], c(0.98), [0.5, s, 0.3]); shell(kit, [a, b, sill, foot], c(0.95), [0.5, s, 0]);
    shell(kit, [sill, side(s, back, SILL1), side(s, back, ROOF), roof], m.paint, OUT(s));
    // Rivets along the edges of the facets, and two long rails to hold on by.
    const inner = (p, q, r, d = 0.055) => { const g = [0, 1, 2].map((i) => (p[i] + q[i] + r[i]) / 3), n = (v) => v.map((w, i) => w + (g[i] - w) * d / 0.3); return [n(p), n(q), n(r)]; };
    const [i0, i1, i2] = inner(b, roof, sill); rivets(kit, [i0, i1, i2, i0], [0.6, s * 0.75, 0.25], line, 0.15, 0.022);
    rivets(kit, [side(s, FLARE - 0.05, SILL1 + 0.06), side(s, FLARE - 0.05, ROOF - 0.05), side(s, back + 0.05, ROOF - 0.05), side(s, back + 0.05, SILL1 + 0.06), side(s, FLARE - 0.05, SILL1 + 0.06)], OUT(s), line, 0.14, 0.022);
    for (const z of [1.42, 1.68]) { const [x0, x1] = [FLARE - 0.14, back + 0.14]; pipe(kit, [side(s, x0, z), side(s, x0 - 0.03, z, 0.055), side(s, x1 + 0.03, z, 0.055), side(s, x1, z)], 0.017, c(1.16), 6); }
    // A spare wheel in a bracket, a strap over it.
    const x = 1.15, y = s * (wide(x) + 0.17), z = 1.0;
    kit.merge(m.wheelShape, at(x, y, z)).rod(0.07, 0.07, 0.2, DARK, at(x, s * (wide(x) + 0.04), z, 0, 0, Math.PI / 2), 10);
    kit.box(0.98, 0.022, 0.06, c(0.8), at(x, y + s * 0.135, z, 0, 0.3)).rod(0.045, 0.045, 0.05, STEEL, at(x, y + s * 0.15, z, 0, 0, Math.PI / 2), 6);
    kit.box(0.3, 0.3, 0.03, c(0.8), at(x, s * (wide(x) + 0.12), 0.545)).box(0.06, 0.2, 0.14, c(0.7), at(x, s * 0.5, 0.6));
  }
  sillAndFloor(kit, c, line);
}

/** The floor over the tracks with the sills at its sides and the bent ends of the strip outside them. */
function sillAndFloor(kit, c, line) {
  const long = FLARE - REAR, mid = (FLARE + REAR) / 2;
  kit.box(long, 2 * SILL - 0.04, 0.04, c(0.62), at(mid, 0, FLOOR - 0.02));
  for (const s of [1, -1]) {
    kit.box(long, 0.03, SILL1 - SILL0, c(0.94), at(mid, s * (SILL - 0.015), (SILL0 + SILL1) / 2)); rivets(kit, [[FLARE - 0.05, s * SILL, SILL1 - 0.06], [REAR + 0.05, s * SILL, SILL1 - 0.06]], [0, s, 0], line, 0.17, 0.022);
    kit.handled(() => kit.box(long, 0.08, 0.025, c(1.06), at(mid, s * 1.095, SILL0)));
    const flap = (x0, x1, y0, y1, z) => kit.handled(() => slab(kit, [[x0, s * 0.7, SILL0], [x0, s * 1.13, SILL0], [x1, s * y1, z], [x1, s * y0, z]], 0.02, c(0.98), [x1 - x0 > 0 ? 1 : -1, 0, 1]));
    flap(FLARE, 0.36, 0.7, 1.13, 0.6); flap(REAR, REAR - 0.2, 0.7, 1.15, 0.6);
    for (const y of [0.8, 1.02]) kit.box(0.06, 0.05, 0.03, DARK, at(REAR - 0.02, s * y, SILL0 + 0.01));
  }
}

/** The wall behind the cab. */
export function bulkhead(kit, c, line, x) {
  const w = (z) => side(1, 0, z)[1] - 0.02;
  slab(kit, [[x, -w(SILL1), FLOOR - 0.02], [x, w(SILL1), FLOOR - 0.02], [x, w(ROOF), ROOF - 0.01], [x, -w(ROOF), ROOF - 0.01]], 0.03, c(0.96), [-1, 0, 0]);
  rivets(kit, [[x - 0.03, -w(ROOF) + 0.06, ROOF - 0.05], [x - 0.03, w(ROOF) - 0.06, ROOF - 0.05]], [-1, 0, 0], line, 0.15, 0.022);
}

/** A ring that lies flat round the origin, from r0 to r1, z to z + high. */
export function flatRing(kit, r0, r1, z, high, color, line) {
  const circle = Array.from({ length: 20 }, (_, i) => [r1 * Math.cos(i * Math.PI / 10), r1 * Math.sin(i * Math.PI / 10)]);
  holed(kit, circle, [0, r0], z + high, high, color); rivetRing(kit, 0, 0, z + high / 2, r1 * 0.99, 14, line);
}
