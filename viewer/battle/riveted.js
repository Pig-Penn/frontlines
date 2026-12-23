// What the vehicles of the second faction are made of: rows of rivets, plates laid
// over plates, tracks that run all the way round a tall frame, drum turrets, heavy
// collars round a gun, round hatches and round lamps. Any vehicle may use them.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, wheelShape } from './tanks.js';
import { GLASS, SOOTY, slab } from './coachwork.js';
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
 * `m.roll(left, right)` moves them: forwards the links on the ground go to the rear. */
export function loopTracks(m, circles, { out, width, drive }) {
  const line = around(circles), run = [0];
  for (let i = 1; i <= line.length; i++) { const a = line[i - 1], b = line[i % line.length]; run.push(run[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1])); }
  const total = run[line.length], count = Math.round(total / PITCH), step = total / count;
  const make = (shape, n) => { const mesh = new THREE.InstancedMesh(shape, m.material, n); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; m.frame.add(mesh); return mesh; };
  m.loops = [1, -1].map((side) => ({ side, mesh: make(linkShape(PITCH), count) }));
  const [dx, dz, dr] = circles[drive], teeth = make(wheelShape('sprocket', m._shade(1.2)), 2);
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
        mesh.setMatrixAt(i, mat.compose(p.set((a[0] + b[0]) / 2, side * out, (a[1] + b[1]) / 2), q, s.set(1, width, 1)));
      }
      mesh.instanceMatrix.needsUpdate = true;
      teeth.setMatrixAt(k, mat.compose(p.set(dx, side * out, dz), q.setFromAxisAngle(axle, gone / dr), s.set(dr * 0.86, width * 1.12, dr * 0.86)));
    });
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

/** A slit to look through, in a raised block; `place` has x out of the face. */
export function slit(kit, place, color, dark, wide = 0.3) {
  const on = (x, y, z) => place.clone().multiply(at(x, y, z));
  kit.box(0.09, wide, 0.24, color, on(0.03, 0, 0)).box(0.03, wide * 0.7, 0.07, dark, on(0.08, 0, 0)).box(0.012, wide * 0.55, 0.03, GLASS, on(0.094, 0, 0));
  for (const y of [-1, 1]) for (const z of [-1, 1]) kit.box(0.02, 0.03, 0.03, DARK, on(0.08, y * wide * 0.42, z * 0.09));
}
