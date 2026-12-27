// What the vehicles of vehicles.js are put together from, besides the solids of
// shapes.js: bent sheets, plates between four corners, road wheels, seats.
// Axes: x forward, y left, z up from the ground.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, RUBBER, STEEL, tankTracks } from './tanks.js';
import { WHEEL } from './weather.js';

export const CANVAS = '#77704f', GLASS = '#8fa3a3', LAMP = '#d8d3b4', RUST = '#4a382c', SOOTY = '#0c0b0a', LEATHER = '#4a3f2c', PLANK = '#7d6540';

/** A solid with the outline `points` ([x, z], anticlockwise with x to the right and z up; convex) from y0 to y1. */
export function prism(points, y0, y1) {
  return loft([-y1, -y0].map((h) => points.map(([x, z]) => [x, z, h]))).rotateX(Math.PI / 2);
}

/** A flat plate between three or more corners in turn, `thick` outwards; `out` is roughly the way it faces. */
export function slab(kit, corners, thick, color, out) {
  const v = corners.map((c) => new THREE.Vector3(...c)), n = new THREE.Vector3().subVectors(v[1], v[0]).cross(new THREE.Vector3().subVectors(v[3] || v[2], v[0])).normalize();
  if (n.dot(new THREE.Vector3(...out)) < 0) { n.negate(); v.reverse(); }
  return kit.add(loft([v, v.map((p) => p.clone().addScaledVector(n, thick))].map((ring) => ring.map((p) => p.toArray()))), color);
}

/** A strip of sheet along points [x, z], `wide` across with its middle at y: a mudguard. */
export function band(kit, points, y, wide, color, thick = 0.03) {
  for (let i = 0; i + 1 < points.length; i++) {
    const [a, b] = points[i], [c, d] = points[i + 1];
    kit.box(Math.hypot(c - a, d - b) + thick * 0.6, wide, thick, color, at((a + c) / 2, y, (b + d) / 2, 0, -Math.atan2(d - b, c - a)));
  }
}

/** A round bar through points. */
export function pipe(kit, points, r, color, sides = 6) {
  const d = new THREE.Vector3(), x = new THREE.Vector3(1, 0, 0), turn = new THREE.Quaternion(), one = new THREE.Vector3(1, 1, 1);
  for (let i = 0; i + 1 < points.length; i++) {
    const a = new THREE.Vector3(...points[i]), b = new THREE.Vector3(...points[i + 1]), long = d.subVectors(b, a).length();
    kit.rod(r, r, long + r * 0.5, color, new THREE.Matrix4().compose(a.add(b).multiplyScalar(0.5), turn.setFromUnitVectors(x, d.normalize()), one), sides);
  }
  return kit;
}

/** Cloth over rows of points, seen from both sides; with `metal`, a thin sheet of that. */
export function cloth(kit, rows, color, metal = false) {
  const out = [], quad = (a, b, c, d) => out.push(...a, ...b, ...c, ...a, ...c, ...d);
  for (let i = 0; i + 1 < rows.length; i++) {
    for (let k = 0; k + 1 < rows[i].length; k++) {
      const [a, b, c, d] = [rows[i][k], rows[i][k + 1], rows[i + 1][k + 1], rows[i + 1][k]];
      quad(a, b, c, d); quad(d, c, b, a);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(out, 3));
  g.computeVertexNormals();
  if (metal) kit.add(g, color); else kit.cloth(() => kit.add(g, color));
}

/** A cushion and a back rest; `z` is the top of the cushion, the back leans at its rear edge. */
export function seat(kit, x, y, z, wide, color = LEATHER, back = 0.46) {
  kit.cloth(() => {
    kit.box(0.42, wide, 0.09, color, at(x, y, z - 0.045));
    if (back) kit.box(0.08, wide, back, color, at(x - 0.25, y, z + back / 2, 0, -0.16));
  });
  for (const s of [1, -1]) kit.box(0.34, 0.03, 0.18, DARK, at(x, y + s * wide * 0.4, z - 0.17));
}

/** A steering wheel, its middle at (x, y, z), on a column that ends `reach` ahead of it. */
export function steering(kit, x, y, z, r = 0.19, reach = 0.26) {
  const lean = 0.95;
  kit.add(new THREE.TorusGeometry(r, 0.014, 5, 16), DARK, at(x, y, z, 0, -lean + 0.3));
  for (const a of [0, Math.PI / 2]) kit.box(r * 1.9, 0.018, 0.012, STEEL, at(x, y, z, 0, -lean + 0.3).multiply(at(0, 0, 0, 0, 0, a)));
  pipe(kit, [[x, y, z], [x + reach, y, z - reach * 1.1]], 0.018, STEEL);
}

/** A lamp on a stalk of a length, facing ahead. */
export function lamp(kit, x, y, z, paint, r = 0.095, long = 0.12) {
  kit.post(0.02, 0.02, long, DARK, at(x - 0.03, y, z - r + 0.03 - long / 2), 6);
  kit.rod(r * 0.6, r, 0.13, paint, at(x, y, z), 12);
  kit.rod(r * 0.82, r * 0.82, 0.014, LAMP, at(x + 0.066, y, z), 12);
}

/** A petrol can, its long side along x (or across, with `turn`), standing on z. */
export function can(kit, x, y, z, color, turn = 0) {
  const on = (dx, dz) => at(x, y, z + dz, 0, 0, turn).multiply(at(dx));
  kit.box(0.33, 0.15, 0.4, color, on(0, 0.2)).box(0.24, 0.158, 0.03, DARK, on(0, 0.2));
  for (const e of [-0.07, 0.03]) kit.box(0.03, 0.05, 0.07, color, on(e, 0.43));
  kit.box(0.14, 0.03, 0.02, color, on(-0.02, 0.465)).rod(0.024, 0.024, 0.06, DARK, on(0.13, 0.42), 6);
}

/** Tracks as a tank has them, on the ground under the vehicle; `style` as in tanks.js, by default the light hull's. */
export function tracksUnder(m, style) {
  const { length, width, gauge, scale = 1 } = m.size.tracks;
  // A small vehicle has a tank's running gear made smaller: it is built full size on a stand, which is then shrunk.
  const stand = Object.create(m), root = new THREE.Group();
  root.position.z = -m.up; root.scale.setScalar(scale); m.root.add(root);
  Object.assign(stand, { root, half: [length / 2 / scale, gauge / 2 / scale, 0], spec: { hull_id: 'light', hull: { length, hull_up: 0, clearance: 0 }, tracks: { width: width / scale } } });
  tankTracks(stand, style);
  Object.assign(m, { belts: stand.belts, wheels: stand.wheels, rolled: stand.rolled });
}

/** A solid along x between two outlines ([y, z], anticlockwise from ahead of it with y to the right) at x0 and x1: a bonnet. */
export function along(x0, outline0, x1, outline1) {
  return loft([[x0, outline0], [x1, outline1]].map(([x, o]) => o.map(([y, z]) => [-z, y, x]))).rotateY(Math.PI / 2);
}

const wheels = new Map();
/** A road wheel turning about y: a pressed disc with holes on five nuts, in a tyre with a tread of blocks.
 * `dual`: two tyres side by side within the same width. */
export function roadWheel(r, wide, paint, dual = false) {
  const key = `${r}|${wide}|${dual}|${paint.getHexString()}`;
  if (wheels.has(key)) return wheels.get(key);
  const kit = new Kit(), w = dual ? wide * 0.47 : wide, rim = r * 0.58, dull = paint.clone().multiplyScalar(0.85);
  for (const y0 of dual ? [wide * 0.265, -wide * 0.265] : [0]) {
    const wall = [[rim, -0.42], [rim * 1.12, -0.5], [r * 0.86, -0.5], [r * 0.96, -0.4], [r * 0.975, 0], [r * 0.96, 0.4], [r * 0.86, 0.5], [rim * 1.12, 0.5], [rim, 0.42], [rim, -0.42]];
    kit.add(new THREE.LatheGeometry(wall.map(([a, y]) => new THREE.Vector2(a, y * w)), 20), RUBBER, at(0, y0, 0));
    for (let i = 0; i < 28; i++) {                               // blocks from the middle of the tread to its shoulders
      const a = i * Math.PI / 14, s = i % 2 ? 1 : -1;
      kit.box(r * 0.05, w * 0.5, r * 0.1, '#201f1d', at(r * 0.965 * Math.cos(a), y0 + s * w * 0.23, r * 0.965 * Math.sin(a), 0, -a, 0));
    }
    for (const s of [1, -1]) kit.add(new THREE.TorusGeometry(rim * 0.98, r * 0.03, 5, 20).rotateX(Math.PI / 2), dull, at(0, y0 + s * w * 0.42, 0));
  }
  const disc = (radius, thick, color, n = 16, place = null) => kit.add(new THREE.CylinderGeometry(radius, radius, thick, n), color, place);
  disc(rim * 0.99, w * 0.3, '#3c3d37', 18, at(0, 0, 0));
  if (dual) disc(rim * 0.99, wide * 0.66, '#3c3d37', 18);
  const face = dual ? wide * 0.36 : w * 0.24;
  disc(rim * 0.86, 2 * face, paint, 18);
  for (let i = 0; i < 6; i++) {
    const a = i * Math.PI / 3;
    disc(rim * 0.12, 2 * face + 0.008, SOOTY, 7, at(rim * 0.64 * Math.cos(a), 0, rim * 0.64 * Math.sin(a)));
    disc(rim * 0.045, 2 * face + 0.03, STEEL, 5, at(rim * 0.36 * Math.cos(a + 0.5), 0, rim * 0.36 * Math.sin(a + 0.5)));
  }
  disc(rim * 0.26, 2 * face + 0.05, dull, 12); disc(rim * 0.17, 2 * face + 0.09, paint, 10);
  const g = kit.geometry(WHEEL);
  wheels.set(key, g);
  return g;
}

/** A box with a lid, a hasp and a handle at each end, along x; its foot at z. */
export function chest(kit, x, y, z, [long, wide, high], color, lid = color) {
  kit.box(long, wide, high, color, at(x, y, z + high / 2));
  kit.box(long + 0.02, wide + 0.02, 0.03, lid, at(x, y, z + high));
  for (const e of [1, -1]) kit.box(0.012, wide * 0.5, 0.03, DARK, at(x + e * (long / 2 + 0.01), y, z + high * 0.66));
  for (const s of [1, -1]) kit.box(0.05, 0.016, 0.08, STEEL, at(x, y + s * (wide / 2 + 0.008), z + high - 0.04));
}
