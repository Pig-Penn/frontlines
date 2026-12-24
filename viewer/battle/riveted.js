// What the vehicles of the second faction are made of: rows of rivets, plates laid
// over plates, tracks that run all the way round a tall frame, drum turrets, heavy
// collars round a gun, round hatches, round lamps, dished wheels,
// hoods with ribs, front plates with a slot, doors and mudguards. Any vehicle may use them.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, wheelShape } from './tanks.js';
import { GLASS, RUST, SOOTY, along, band, pipe, prism, roadWheel, slab } from './coachwork.js';
import { WHEEL } from './weather.js';

const LINKS = '#3a3a35', LAMP = '#d8d3b4', Z = new THREE.Vector3(0, 0, 1), ONE = new THREE.Vector3(1, 1, 1);

let head = null;
/** One rivet of four triangles, its head at [x, y, z] on a face that looks along `out`. */
export function rivet(kit, [x, y, z], out, color, r = 0.032) {
  if (!head) { head = new THREE.ConeGeometry(1, 0.6, 4, 1, true).rotateX(Math.PI / 2).translate(0, 0, 0.25); }
  const turn = new THREE.Quaternion().setFromUnitVectors(Z, new THREE.Vector3(...out).normalize());
  kit.add(head, color, new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), turn, ONE.clone().multiplyScalar(r)));
}

/** Rivets along a line of points, about `step` apart, without the last point if the line is closed. */
export function rivets(kit, points, out, color, step = 0.2, r = 0.032) {
  for (let i = 0; i + 1 < points.length; i++) {
    const a = points[i], b = points[i + 1], n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) / step));
    for (let k = 0; k < n; k++) rivet(kit, a.map((v, j) => v + (b[j] - v) * k / n), out, color, r);
  }
}

/** A ring of rivets round an upright drum of radius `r`, from angle `from` to `to`, 0 being ahead. */
export function rivetRing(kit, x, y, z, r, count, color, from = 0, to = Math.PI * 2) {
  for (let i = 0; i < count; i++) { const a = from + (to - from) * i / count; rivet(kit, [x + r * Math.cos(a), y + r * Math.sin(a), z], [Math.cos(a), Math.sin(a), 0], color); }
}

const inset = (corners, d) => {
  const mid = corners.reduce((a, p) => a.map((v, j) => v + p[j] / corners.length), [0, 0, 0]);
  return corners.map((p) => { const long = Math.hypot(...p.map((v, j) => v - mid[j])); return p.map((v, j) => v + (mid[j] - v) * d / long); });
};

/** A plate laid over another, riveted all round; corners in turn, `thick` along `out`, which the plate faces. A dark seam round it shows from afar. */
export function laid(kit, corners, thick, color, out, step = 0.2, r = 0.04) {
  const n = new THREE.Vector3(...out).normalize(), line = inset(corners, 0.1).map((p) => p.map((v, j) => v + n.getComponent(j) * thick));
  slab(kit, inset(corners, -0.03), Math.min(0.012, thick * 0.4), color.clone().multiplyScalar(0.42), out);
  slab(kit, corners, thick, color, out);
  rivets(kit, [...line, line[0]], out, color.clone().multiplyScalar(1.28), step, r);
}

/** Such a plate bent round a drum (see below) over its flats `from` to `to`, counted from ahead to the left. */
export function bent(kit, R, z0, z1, from, to, thick, color, flats = 24) {
  const step = Math.PI * 2 / flats, flat = R * Math.cos(step / 2), wide = 2 * (flat + thick) * Math.tan(step / 2), z = (z0 + z1) / 2, head = color.clone().multiplyScalar(1.28), dark = color.clone().multiplyScalar(0.42);
  const face = (i, y, up, out) => { const a = (i + 0.5) * step; return [(flat + out) * Math.cos(a) - y * Math.sin(a), (flat + out) * Math.sin(a) + y * Math.cos(a), up]; };
  for (let i = from; i <= to; i++) {
    const a = (i + 0.5) * step, facing = [Math.cos(a), Math.sin(a), 0];
    kit.box(thick, wide, z1 - z0, color, at(...face(i, 0, z, thick / 2), 0, 0, a)).box(0.012, wide, z1 - z0 + 0.05, dark, at(...face(i, 0, z, 0.004), 0, 0, a));
    for (const up of [z0 + 0.07, z1 - 0.07]) for (const y of [-0.25, 0.25]) rivet(kit, face(i, y * wide, up, thick), facing, head, 0.036);
    for (const [end, s] of [[from, -1], [to, 1]]) {
      if (i !== end) continue;
      kit.box(0.012, 0.03, z1 - z0 + 0.05, dark, at(...face(i, s * (wide / 2 + 0.012), z, 0.004), 0, 0, a));
      rivets(kit, [face(i, s * (wide / 2 - 0.06), z0 + 0.16, thick), face(i, s * (wide / 2 - 0.06), z1 - 0.07, thick)], facing, head, 0.14, 0.036);
    }
  }
}

/** A round hatch in an upright side at [x, y, z], `side` 1 or -1: a door with a bar across and a hinge. */
export function roundDoor(kit, [x, y, z], side, r, color, dark) {
  const lie = (radius, thick, c, dy, n = 14) => kit.add(new THREE.CylinderGeometry(radius, radius, thick, n), c, at(x, y + side * dy, z));
  lie(r * 1.18, 0.024, dark, 0.012); lie(r, 0.05, color, 0.025);
  kit.box(r * 1.5, 0.03, 0.05, dark, at(x, y + side * 0.06, z, 0, 0.5)).box(0.07, 0.05, 0.16, dark, at(x - r * 1.1, y + side * 0.025, z));
  lie(0.035, 0.09, STEEL, 0.04, 8);
}

/** A lamp in a round housing with a brow over it, facing ahead. */
export function roundLamp(kit, x, y, z, r, color, dark) {
  kit.rod(r * 0.7, r, r * 1.5, color, at(x, y, z), 14).rod(r * 1.12, r * 1.12, r * 0.28, dark, at(x + r * 0.7, y, z), 14);
  kit.rod(r * 0.86, r * 0.86, 0.012, LAMP, at(x + r * 0.85, y, z), 14).box(r * 1.1, r * 1.7, 0.02, dark, at(x + r * 1.15, y, z + r * 0.98));
}

/** An upright drum of plates, from z0 to z1: a belt round its foot, a rim, seams under straps, and rivets. */
export function drum(kit, r, z0, z1, color, { belt = 0.16, straps = [], foot = 1.03 } = {}) {
  const dull = color.clone().multiplyScalar(0.9), bright = color.clone().multiplyScalar(1.12), count = Math.round(r * 30);
  kit.post(r, r * 0.985, z1 - z0, color, at(0, 0, (z0 + z1) / 2), 24);
  kit.post(r * foot, r * foot, belt, dull, at(0, 0, z0 + belt / 2), 24).post(r * 1.012, r * 1.012, 0.05, bright, at(0, 0, z1 - 0.02), 24);
  rivetRing(kit, 0, 0, z0 + belt * 0.55, r * foot, count, bright);
  rivetRing(kit, 0, 0, z1 - 0.085, r * 0.99, count, bright);
  for (const a of straps) {
    const c = Math.cos(a), s = Math.sin(a), high = z1 - z0 - belt - 0.05;
    kit.box(0.03, 0.15, high, dull, at(r * 0.992 * c, r * 0.992 * s, z0 + belt + high / 2, 0, 0, a));
    for (const e of [-0.045, 0.045]) rivets(kit, [[(r + 0.007) * c - e * s, (r + 0.007) * s + e * c, z0 + belt + 0.05], [(r + 0.007) * c - e * s, (r + 0.007) * s + e * c, z1 - 0.12]], [c, s, 0], bright, 0.15);
  }
}

/** A heavy round collar for a gun to come out of, about the x axis, from x0 to x1. */
export function collar(kit, x0, x1, r, color) {
  const dull = color.clone().multiplyScalar(0.86), bright = color.clone().multiplyScalar(1.12), long = x1 - x0;
  kit.rod(r * 1.14, r * 1.14, long * 0.5, dull, at(x0 + long * 0.25), 20).rod(r, r, long, color, at((x0 + x1) / 2), 20).rod(r * 1.08, r * 1.08, 0.07, bright, at(x1 - 0.05), 20);
  kit.rod(r * 0.8, r * 0.8, 0.012, SOOTY, at(x1 + 0.002), 18);
  for (let i = 0; i < 12; i++) { const a = (i + 0.5) * Math.PI / 6; rivet(kit, [x1 - 0.015, r * 0.94 * Math.cos(a), r * 0.94 * Math.sin(a)], [1, 0, 0], bright, 0.03); }
}

/** The machine gun beside a gun, in the same collar: `beside` as in SIZES, its muzzle ahead of the point the gun tips about and how far to the left of the gun. */
export function coax(kit, [muzzle, y], r = 0.02) {
  kit.rod(r, r, muzzle, DARK, at(muzzle / 2, y, 0), 8).rod(r * 1.35, r * 1.35, 0.1, STEEL, at(muzzle - 0.13, y, 0), 8).rod(r * 0.5, r * 0.5, 0.01, SOOTY, at(muzzle + 0.002, y, 0), 6);
}

/** A hull's front, round like a ship's, struck from [x, 0] with radius `r`, from z0 to z1; `k` is how much its edges are taken off. */
export function roundBow(kit, x, r, z0, z1, color, k = 1) {
  kit.add(loft([half(x, r - 0.3 * k, z0 + 0.01), half(x, r, z0 + 0.27 * k), half(x, r, z1 - 0.12 * k), half(x, r - 0.12 * k, z1)]), color);
}
/** Points round such a front at height z, from the right to the left. */
export const half = (x, r, z) => Array.from({ length: 13 }, (_, i) => { const a = (i / 12 - 0.5) * Math.PI; return [x + r * Math.cos(a), r * Math.sin(a), z]; });

/** A band laid round it at height z, with a row of rivets at each height of `rows` from its middle. */
export function bowBand(kit, m, x, r, z, high, rows, count = 18) {
  kit.add(loft([half(x, r + 0.012, z - high / 2 - 0.025), half(x, r + 0.012, z + high / 2 + 0.025)]), m._shade(0.42)).add(loft([half(x, r + 0.035, z - high / 2), half(x, r + 0.035, z + high / 2)]), m._shade(1.08));
  for (const e of rows) rivetRing(kit, x, 0, z + e, r + 0.03, count, m._shade(1.3), -1.48, 1.62);
}

/** A chute for the mud in a side that faces `side`, a lip over it. */
export function chute(kit, x, y, z, side, color, k = 1) {
  kit.box(0.32 * k, 0.02, 0.08 * k, SOOTY, at(x, y, z, 0, -0.35)).box(0.36 * k, 0.07 * k, 0.022, color, at(x + 0.02, y + side * 0.025, z + 0.06 * k, 0, -0.35));
}

/** The end of a roller's axle in such a side. */
export function axleEnd(kit, x, y, z, side, r, color) {
  kit.add(new THREE.CylinderGeometry(r, r, 0.05, 10), color, at(x, y + side * 0.02, z)).add(new THREE.CylinderGeometry(r * 0.4, r * 0.4, 0.08, 6), STEEL, at(x, y + side * 0.03, z));
}

/** An upright exhaust: a pipe through `points` and, round the end of it, a silencer `long` high with its middle at z. */
export function stack(kit, points, z, r, long, color) {
  const [x, y, top] = points[points.length - 1], up = (r0, high, c, at_, n = 10) => kit.post(r0, r0, high, c, at(x, y, at_), n);
  pipe(kit, points, r * 0.52, RUST, 8);
  up(r, long, color, z); up(r * 0.39, 0.012, SOOTY, top + 0.035, 8);
  for (const s of [-1, 1]) up(r * 1.13, 0.04, DARK, z + s * (long / 2 - 0.06));
}

/** The line round circles [x, z, r], given anticlockwise with x to the right and z up: points [x, z], closed. */
export function around(circles, less = 0, bend = 0.12) {
  const n = circles.length, angle = circles.map(([x, z, r], i) => {
    const [x2, z2, r2] = circles[(i + 1) % n], dx = x2 - x, dz = z2 - z;
    return Math.atan2(dz, dx) - Math.acos((r - r2) / Math.hypot(dx, dz));       // which way the straight run after this circle faces
  }), out = [];
  circles.forEach(([x, z, r], i) => {
    const from = angle[(i + n - 1) % n];
    let turn = (angle[i] - from) % (Math.PI * 2); if (turn < 0) turn += Math.PI * 2;
    const steps = Math.max(1, Math.ceil(turn * r / bend));
    for (let k = 0; k <= steps; k++) { const a = from + turn * k / steps; out.push([x + (r - less) * Math.cos(a), z + (r - less) * Math.sin(a)]); }
  });
  return out;
}

/** What of an outline [x, z] lies where `keep`, positive inside, is not negative. */
export const cut = (outline, keep) => outline.flatMap((p, i) => {
  const q = outline[(i + 1) % outline.length], a = keep(p), b = keep(q), out = a >= 0 ? [p] : [];
  if (a * b < 0) out.push(p.map((v, k) => v + (q[k] - v) * a / (a - b)));
  return out;
});
export const ahead = (x) => ([px]) => px - x, behind = (x) => ([px]) => x - px, above = (z) => ([, pz]) => pz - z, below = (z) => ([, pz]) => z - pz;

/** A pressed wheel for a track to run over, 1 in radius and 1 wide, its axle along y: a rim, a dish with five holes and a cap. */
function rollerShape(c) {
  const kit = new Kit(), disc = (r, wide, color, n) => kit.add(new THREE.CylinderGeometry(r, r, wide, n), color);
  disc(1, 0.92, '#33322d', 22); disc(0.84, 0.96, c(1.12), 20); disc(0.74, 0.98, c(0.78), 20); disc(0.3, 1.08, c(1.05), 12); disc(0.13, 1.14, STEEL, 6);
  for (let i = 0; i < 5; i++) { const a = i * Math.PI * 0.4; kit.add(new THREE.CylinderGeometry(0.14, 0.14, 1.0, 8), SOOTY, at(0.52 * Math.cos(a), 0, 0.52 * Math.sin(a))); }
  return kit.geometry(WHEEL);
}

let link = null;
/** One link: a plate with a deep bar across it. x along the track, z away from the frame; 1 wide. */
function linkShape(pitch) {
  if (link) return link;
  const kit = new Kit();
  kit.box(pitch * 0.9, 1, 0.045, LINKS, at(0, 0, 0)).box(0.075, 1.04, 0.085, '#474741', at(-pitch * 0.14, 0, 0.0575)).box(pitch * 0.3, 0.2, 0.05, '#2c2c28', at(pitch * 0.2, 0, 0.04));
  link = kit.geometry(WHEEL);
  return link;
}
export const LINK_DEEP = 0.1, PITCH = 0.25;        // from the line of the track to the ground; how long a link is

/** Tracks of deep links round circles (see `around`), one on each side at `out`, and a toothed wheel in the circle `drive`.
 * A small vehicle has shorter and thinner links: `pitch`, and `deep` as a share of LINK_DEEP. `rollers`, [x, z, r], are
 * the wheels inside it, for one that shows them.
 * `m.roll(left, right)` moves them: forwards the links on the ground go to the rear. */
export function loopTracks(m, circles, { out, width, drive, pitch = PITCH, deep = 1, rollers = [] }) {
  const line = around(circles), run = [0];
  for (let i = 1; i <= line.length; i++) { const a = line[i - 1], b = line[i % line.length]; run.push(run[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1])); }
  const total = run[line.length], count = Math.round(total / pitch), step = total / count;
  const make = (shape, n) => { const mesh = new THREE.InstancedMesh(shape, m.material, n); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; m.frame.add(mesh); return mesh; };
  m.loops = [1, -1].map((side) => ({ side, mesh: make(linkShape(PITCH), count) }));
  const [dx, dz, dr] = circles[drive], teeth = make(wheelShape('sprocket', m._shade(1.2)), 2);
  const rolling = rollers.length ? make(rollerShape((k) => m._shade(k)), rollers.length * 2) : null;
  const mat = new THREE.Matrix4(), p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3(), axle = new THREE.Vector3(0, 1, 0);
  m.toothed = { mesh: teeth, r: dr };
  const spot = (d) => {
    d = ((d % total) + total) % total;
    let i = 0, j = line.length;
    while (j - i > 1) { const k = (i + j) >> 1; if (run[k] <= d) i = k; else j = k; }
    const a = line[i], b = line[(i + 1) % line.length], u = (d - run[i]) / (run[i + 1] - run[i] || 1);
    return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
  };
  m.roll = (left, right) => {
    if (m.rolled && m.rolled[0] === left && m.rolled[1] === right) return;
    m.rolled = [left, right];
    m.loops.forEach(({ side, mesh }, k) => {
      const gone = k ? right : left;
      for (let i = 0; i < count; i++) {
        const d = i * step - (((gone % total) + total) % total), a = spot(d - step * 0.45), b = spot(d + step * 0.45), t = Math.atan2(b[1] - a[1], b[0] - a[0]);
        q.setFromAxisAngle(axle, Math.PI - t);                // the link's x points against the line, so its z points outwards
        mesh.setMatrixAt(i, mat.compose(p.set((a[0] + b[0]) / 2, side * out, (a[1] + b[1]) / 2), q, s.set(pitch / PITCH, width, deep)));
      }
      mesh.instanceMatrix.needsUpdate = true;
      teeth.setMatrixAt(k, mat.compose(p.set(dx, side * out, dz), q.setFromAxisAngle(axle, gone / dr), s.set(dr * 0.86, width * 1.12, dr * 0.86)));
      rollers.forEach(([x, z, r], i) => rolling.setMatrixAt(k * rollers.length + i, mat.compose(p.set(x, side * out, z), q.setFromAxisAngle(axle, gone / r), s.set(r, width * 0.9, r))));
    });
    if (rolling) rolling.instanceMatrix.needsUpdate = true;
    teeth.instanceMatrix.needsUpdate = true;
  };
}

/** The frame inside such a track, a flat box as tall as the track lets it, cut off behind at `rear`: from y0 to y1. */
export function sideFrame(kit, circles, rear, y0, y1, color) {
  const line = around(circles, 0.075, 0.25), cut = [];
  line.forEach((p, i) => {
    const q = line[(i + 1) % line.length], inP = p[0] >= rear, inQ = q[0] >= rear;
    if (inP) cut.push(p);
    if (inP !== inQ) { const u = (rear - p[0]) / (q[0] - p[0]); cut.push([rear, p[1] + (q[1] - p[1]) * u]); }
  });
  const g = loft([-y1, -y0].map((h) => cut.map(([x, z]) => [x, z, h]))).rotateX(Math.PI / 2);
  kit.add(g, color);
}

/** A tyre on a closed dish with a ring of rivets. */
export function dishWheel(r, w, c) {
  const kit = new Kit(), disc = (radius, thick, color, n = 18) => kit.add(new THREE.CylinderGeometry(radius, radius, thick, n), color);
  kit.merge(roadWheel(r, w, c(1.1)), at());
  disc(r * 0.53, w * 0.6, c(1.0)); disc(r * 0.36, w * 0.68, c(0.82)); disc(r * 0.2, w * 0.98, c(1.05), 12); disc(r * 0.09, w * 1.1, STEEL, 6);
  for (const s of [1, -1]) for (let i = 0; i < 10; i++) { const a = i * Math.PI / 5; rivet(kit, [r * 0.445 * Math.cos(a), s * w * 0.3, r * 0.445 * Math.sin(a)], [0, s, 0], STEEL, 0.028); }
  return kit.geometry(WHEEL);
}

/** Ribs that run back over a hood through the stations `xs`, each at a share of its half width `wide(x)`; `top(x)` is its height. */
export function ribs(kit, c, shares, xs, wide, top) {
  for (const f of shares) for (let i = 0; i + 1 < xs.length; i++) for (const [half, thick, k] of [[0.04, 0.008, 0.62], [0.019, 0.042, 1.16]]) {
    const p = (x, e) => [x, f * wide(x) + e * half, top(x) - 0.002];
    slab(kit, [p(xs[i], -1), p(xs[i + 1], -1), p(xs[i + 1], 1), p(xs[i], 1)], thick, c(k), [0, 0, 1]);
  }
}

/** A front plate that leans back from `low` to `high`, [x, z], with a slot open right through it, `half` to each side, and a brow over that. */
export function slotPlate(kit, c, { low: [x0, z0], high: [x1, z1], slot: [a, b], wide, half: S }) {
  const screen = (z) => x0 + (x1 - x0) * (z - z0) / (z1 - z0), out = [z1 - z0, 0, x0 - x1], w = (z) => wide(screen(z)), p = (y, z) => [screen(z), y, z];
  slab(kit, [p(-w(z0), z0), p(w(z0), z0), p(w(a), a), p(-w(a), a)], 0.035, c(1.0), out); slab(kit, [p(-w(b), b), p(w(b), b), p(w(z1), z1), p(-w(z1), z1)], 0.035, c(1.0), out);
  for (const s of [1, -1]) {
    slab(kit, [p(s * S, a), p(s * w(a), a), p(s * w(b), b), p(s * S, b)], 0.035, c(1.0), out);
    rivets(kit, [[screen(z0) + 0.036, s * (w(z0) - 0.05), z0 + 0.06], [screen(z1) + 0.036, s * (w(z1) - 0.05), z1 - 0.03]], out, c(1.3), 0.1, 0.022);
  }
  const lean = Math.atan2(x0 - x1, z1 - z0);
  kit.box(0.03, 2 * S + 0.14, 0.03, c(1.14), at(screen(a - 0.02) + 0.04, 0, a - 0.02, 0, -lean)).box(0.1, 2 * S + 0.14, 0.022, c(1.14), at(screen(b) + 0.075, 0, b + 0.035, 0, 0.12));
  for (const y of [0.05 - S, 0, S - 0.05]) kit.box(0.09, 0.03, 0.05, c(0.8), at(screen(b) + 0.06, y, b + 0.055));
  kit.box(0.05, 0.03, b - a + 0.04, c(0.9), at(screen((a + b) / 2) + 0.012, 0, (a + b) / 2, 0, -lean));
}

/** A radiator's housing with a round top that stands out at x: `w` half its width, from `low` up to `spring`, where the arch begins. */
export function archedGrille(kit, c, line, x, { w, low, spring }) {
  const arch = (r, z0, z1) => [[-r, z0], [r, z0], ...Array.from({ length: 9 }, (_, i) => { const a = i * Math.PI / 8; return [r * Math.cos(a), z1 + r * 0.55 * Math.sin(a)]; })], open = w - 0.11, foot = low + 0.08;
  kit.add(along(x, arch(w, low, spring), x + 0.17, arch(w - 0.02, low, spring - 0.01)), c(1.0)).add(along(x + 0.16, arch(w - 0.02, low, spring - 0.01), x + 0.21, arch(w - 0.06, low + 0.03, spring - 0.03)), c(1.14));
  kit.add(along(x + 0.2, arch(open, foot, spring - 0.05), x + 0.216, arch(open, foot, spring - 0.05)), SOOTY);
  for (let n = Math.floor((open - 0.02) / 0.062), i = -n; i <= n; i++) { const y = i * 0.062, up = spring - 0.05 + open * 0.55 * Math.sqrt(1 - (y / open) ** 2); kit.box(0.03, 0.026, up - foot, c(1.16), at(x + 0.225, y, (up + foot) / 2)); }
  for (const s of [1, -1]) rivets(kit, [[x + 0.08, s * (w - 0.008), low + 0.08], [x + 0.08, s * (w - 0.008), spring - 0.04]], [0, s, 0], line, 0.13, 0.024);
}

/** A door laid on the side `s` at `y`, from x0 to x1 and z0 to z1, in two plates with a slot between them under a lip; hinges ahead, a handle behind. */
export function plateDoor(kit, c, s, { x0, x1, y: Y, z0, z1, slot: [s0, s1] }) {
  const mid = (z0 + z1) / 2, seam = (x) => kit.box(0.016, 0.012, z1 - z0 + 0.04, DARK, at(x, s * (Y + 0.004), mid));
  for (const [a, b] of [[z0, s0 - 0.03], [s1 + 0.03, z1]]) laid(kit, [[x0, s * Y, a], [x1, s * Y, a], [x1, s * Y, b], [x0, s * Y, b]], 0.022, c(1.05), [0, s, 0], 0.16, 0.024);
  for (const x of [x0 + 0.07, x1 - 0.07]) kit.box(0.12, 0.022, s1 - s0 + 0.07, c(1.05), at(x, s * (Y + 0.011), (s0 + s1) / 2));
  seam(x0 - 0.012); seam(x1 + 0.012);
  kit.box(x1 - x0 - 0.2, 0.05, 0.018, c(1.16), at((x0 + x1) / 2, s * (Y + 0.045), s1 + 0.035, s * -0.2));
  for (const z of [z0 + 0.18, z1 - 0.12]) kit.box(0.09, 0.05, 0.06, c(0.72), at(x1 + 0.02, s * (Y + 0.02), z)).post(0.016, 0.016, 0.1, STEEL, at(x1 + 0.012, s * (Y + 0.045), z), 6);
  pipe(kit, [[x0 + 0.1, s * (Y + 0.02), mid + 0.16], [x0 + 0.1, s * (Y + 0.07), mid + 0.16], [x0 + 0.1, s * (Y + 0.07), mid - 0.04], [x0 + 0.1, s * (Y + 0.02), mid - 0.04]], 0.013, STEEL, 6);
}

/** A round mudguard over a wheel whose hub is at x and z, from y `from` to `to`; `covered` by a riveted plate over the upper half of the wheel. */
export function mudguard(kit, c, s, { x, z, r, from, to, covered = false }) {
  const arc = Array.from({ length: 11 }, (_, i) => { const a = i * Math.PI / 10; return [x + r * Math.cos(a), z + r * Math.sin(a)]; }), y = s * to;
  kit.handled(() => band(kit, arc, s * (from + to) / 2, to - from, c(0.94), 0.026)); pipe(kit, arc.map(([px, pz]) => [px, y, pz]), 0.016, c(1.12), 6);
  if (!covered) return;
  kit.add(prism([...arc, [x - r, z - 0.02], [x + r, z - 0.02]], y - 0.012, y + 0.012), c(1.02)).box(2 * r + 0.03, 0.045, 0.03, c(1.14), at(x, y, z - 0.01));
  rivets(kit, arc.map(([px, pz]) => [x + (px - x) * 0.9, y + s * 0.012, z + (pz - z) * 0.9]), [0, s, 0], c(1.3), 0.13, 0.022);
}

/** A slit to look through, in a raised block; `place` has x out of the face. */
export function slit(kit, place, color, dark, wide = 0.3) {
  const on = (x, y, z) => place.clone().multiply(at(x, y, z));
  kit.box(0.09, wide, 0.24, color, on(0.03, 0, 0)).box(0.03, wide * 0.7, 0.07, dark, on(0.08, 0, 0)).box(0.012, wide * 0.55, 0.03, GLASS, on(0.094, 0, 0));
  for (const y of [-1, 1]) for (const z of [-1, 1]) kit.box(0.02, 0.03, 0.03, DARK, on(0.08, y * wide * 0.42, z * 0.09));
}
