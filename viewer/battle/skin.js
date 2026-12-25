// Smooth sheet metal for planes and boats: a skin through rings of points, wings, and what holds them together.
// Axes as in coachwork.js: x forward, y left, z up.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { pipe, slab } from './coachwork.js';

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const mix = (a, b, k) => a + (b - a) * k;

function surface(pos, nor) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  return g;
}

/** A closed skin through rings of points `[x, y, z]`, all with the same number, whichever way round. Faces that meet at less than
 * `crease` radians are shaded as one. `skip(k, i)` leaves out the face from ring k to k + 1 behind point i: an opening. `caps`: which ends are shut. */
export function skin(rings, { crease = 0.6, skip = null, caps = [true, true] } = {}) {
  const faces = [], n = rings[0].length, last = rings.length - 1;
  let volume = 0;
  const tri = (a, b, c, out) => { volume += dot(a, cross(b, c)); if (out) return; const v = cross(sub(b, a), sub(c, a)); if (dot(v, v) > 1e-14) faces.push({ p: [a, b, c], v }); };
  for (let k = 0; k < last; k++) for (let i = 0; i < n; i++) {
    const j = (i + 1) % n, out = skip?.(k, i); tri(rings[k][i], rings[k][j], rings[k + 1][j], out); tri(rings[k][i], rings[k + 1][j], rings[k + 1][i], out);
  }
  for (const [ring, way, shut] of [[rings[0], 1, caps[0]], [rings[last], 0, caps[1]]]) {
    const mid = [0, 1, 2].map((c) => ring.reduce((s, p) => s + p[c], 0) / n);
    for (let i = 0; i < n; i++) { const p = ring[i], q = ring[(i + 1) % n]; if (way) tri(mid, q, p, !shut); else tri(mid, p, q, !shut); }
  }
  if (volume < 0) for (const f of faces) { f.p.reverse(); f.v = f.v.map((x) => -x); }
  const key = (p) => p.map((x) => Math.round(x * 2e3)).join(), about = new Map(), cos = Math.cos(crease);
  for (const f of faces) { f.u = f.v.map((x) => x / Math.hypot(...f.v)); for (const p of f.p) { const k = key(p); if (!about.has(k)) about.set(k, []); about.get(k).push(f); } }
  const pos = [], nor = [];
  for (const f of faces) for (const p of f.p) {
    const s = [0, 0, 0]; for (const g of about.get(key(p))) if (dot(g.u, f.u) > cos) for (let c = 0; c < 3; c++) s[c] += g.v[c];
    const long = Math.hypot(...s) || 1; pos.push(...p); nor.push(...s.map((x) => x / long));
  }
  return surface(pos, nor);
}

/** Add a skin in several colours: `colorOf(normal, middle)` is asked for each face. */
export function painted(kit, geometry, colorOf) {
  const p = geometry.attributes.position.array, q = geometry.attributes.normal.array, sorts = new Map();
  for (let i = 0; i < p.length; i += 9) {
    const a = [p[i], p[i + 1], p[i + 2]], n = cross(sub([p[i + 3], p[i + 4], p[i + 5]], a), sub([p[i + 6], p[i + 7], p[i + 8]], a)), long = Math.hypot(...n) || 1;
    const color = colorOf(n.map((x) => x / long), [0, 1, 2].map((c) => (p[i + c] + p[i + 3 + c] + p[i + 6 + c]) / 3)), name = color.getHexString ? `p${color.getHexString()}` : color;
    if (!sorts.has(name)) sorts.set(name, { color, pos: [], nor: [] });
    const s = sorts.get(name); s.pos.push(...p.slice(i, i + 9)); s.nor.push(...q.slice(i, i + 9));
  }
  for (const { color, pos, nor } of sorts.values()) kit.add(surface(pos, nor), color);
  return kit;
}

/** A cross-section of a body at x: `wide` to each side, `up` and `down` from z; `square` 1 is round, towards 0 a box. Point i is at i / count of a turn from the left, over the top. */
export function hoop([x, z, wide, up, down, square = 1], count = 20) {
  return Array.from({ length: count }, (_, i) => {
    const a = i / count * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a), bow = (v) => Math.sign(v) * Math.abs(v) ** square;
    return [x, wide * bow(c), z + (s > 0 ? up : down) * bow(s)];
  });
}

const thickAt = (u) => 5 * (0.2969 * Math.sqrt(u) - 0.126 * u - 0.3516 * u * u + 0.2843 * u ** 3 - 0.1036 * u ** 4);
/** The outline of a wing at one place: `at` is its leading edge, `thick` a share of `chord`, taken from `from` to `to` of the chord.
 * It is thick along z, or along y if `upright` (a fin). */
export function foil({ at: [x, y, z], chord, thick }, from = 0, to = 1, upright = false, steps = 7) {
  const us = Array.from({ length: steps + 1 }, (_, i) => mix(from, to, from ? i / steps : (i / steps) ** 1.8)), bend = (u) => (upright ? 0 : 0.02 * chord * Math.sin(Math.PI * Math.min(1, u)));
  const point = (u, s) => { const h = s * (thickAt(u) * thick * chord + 0.004) + bend(u); return upright ? [x - u * chord, y + h, z] : [x - u * chord, y, z + h]; };
  return [...us.toReversed().map((u) => point(u, 1)), ...us.map((u) => point(u, -1))];
}
/** A place between two such, k from 0 to 1. */
export const between = (a, b, k) => ({ at: a.at.map((v, i) => mix(v, b.at[i], k)), chord: mix(a.chord, b.chord, k), thick: mix(a.thick, b.thick, k) });

/** Panes in a frame. `bows` are cross-sections [x, [[y, z], ...]] of the left half, from the sill to the top. */
export function canopy(kit, panes, bows, color, glass, { r = 0.02 } = {}) {
  const whole = bows.map(([x, half]) => [...half.map(([y, z]) => [x, y, z]), ...half.toReversed().map(([y, z]) => [x, -y, z])]);
  whole.forEach((bow, k) => {
    pipe(kit, bow, r, color, 5);
    if (k + 1 === whole.length) return;
    const next = whole[k + 1];
    for (let i = 0; i < bow.length; i++) {
      pipe(kit, [bow[i], next[i]], r * 0.8, color, 5);
      if (i + 1 === bow.length) continue;
      const out = [0, (bow[i][1] + bow[i + 1][1]) / 2, 0.15];
      slab(panes, [bow[i], bow[i + 1], next[i + 1]], 0.004, glass, out); slab(panes, [bow[i], next[i + 1], next[i]], 0.004, glass, out);
    }
  });
}

/** The inside of a cockpit: a floor and four walls, seen from above. */
export function tub(kit, [x0, x1], wide, [z0, z1], color) {
  const mid = (x0 + x1) / 2, high = z1 - z0, t = 0.02;
  kit.box(x1 - x0, 2 * wide, t, color, at(mid, 0, z0 - t / 2));
  for (const s of [1, -1]) kit.box(x1 - x0, t, high, color, at(mid, s * wide, (z0 + z1) / 2));
  for (const x of [x0, x1]) kit.box(t, 2 * wide, high, color, at(x, 0, (z0 + z1) / 2));
}

/** A hole with torn edges at `p` in a surface that faces `n`, about `r` across; `lot()` gives numbers from 0 to 1. */
export function hole(kit, p, n, r, lot) {
  const N = new THREE.Vector3(...n).normalize(), side = Math.abs(N.x) > 0.8, U = new THREE.Vector3(side ? 0 : 1, side ? 1 : 0, 0).cross(N).normalize(), V = N.clone().cross(U), P = new THREE.Vector3(...p);
  const on = (a, far, up) => P.clone().addScaledVector(U, Math.cos(a) * far).addScaledVector(V, Math.sin(a) * far).addScaledVector(N, up), count = 9;
  const rim = Array.from({ length: count }, (_, i) => [i / count * 2 * Math.PI, r * (0.65 + 0.6 * lot())]);
  const put = (list, color) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(list.flatMap((v) => v.toArray()), 3)); g.computeVertexNormals(); kit.add(g, color); };
  const dark = [], bright = [];
  rim.forEach(([a, far], i) => {
    const b = (i + 1) / count * 2 * Math.PI, next = rim[(i + 1) % count][1]; dark.push(on(0, 0, 0.007), on(a, far, 0.007), on(b, next, 0.007));
    const tip = on((a + b) / 2, (far + next) / 2 * (0.8 + 0.7 * lot()), r * (0.08 + 0.25 * lot())), q = [on(a, far, 0.005), on(b, next, 0.005)]; bright.push(q[0], q[1], tip, q[1], q[0], tip);
  });
  put(dark, '#0b0b0a'); put(bright, '#8d8c84');
}

/** Bullet and shell holes in `body`, all in one mesh on m.frame: `hits` are [a point it comes past, from which side, how large]. `ends` is how much of the mesh the first k need. */
export function holesIn(m, body, hits, lot, group = 0) {
  const kit = new Kit(), ends = [0], solid = new THREE.Mesh(body.geometry, new THREE.MeshBasicMaterial()), ways = { up: [0, 0, 1], left: [0, 1, 0], right: [0, -1, 0] };
  for (const [p, from, r] of hits) {
    const way = new THREE.Vector3(...ways[from]), [hit] = new THREE.Raycaster(new THREE.Vector3(...p).addScaledVector(way, 9), way.clone().negate()).intersectObject(solid, false);
    if (hit) hole(kit, hit.point.toArray(), hit.face.normal.toArray(), r, lot);
    ends.push(kit.pos.length / 3);
  }
  const mesh = m._mesh(kit, m.frame, group); mesh.castShadow = false; mesh.name = 'holes';
  return { mesh, ends, show: (share) => { mesh.geometry.setDrawRange(0, ends[Math.round(Math.min(1, Math.max(0, share)) * (ends.length - 1))]); mesh.visible = share > 0; } };
}

/** The same skin with its faces cut along a level, so that each lies above or below it: where the colour changes. */
export function levelled(geometry, z) {
  const P = geometry.attributes.position.array, N = geometry.attributes.normal.array, pos = [], nor = [];
  for (let i = 0; i < P.length; i += 9) {
    const c = [0, 3, 6].map((k) => [...P.slice(i + k, i + k + 3), ...N.slice(i + k, i + k + 3)]), side = (v) => (Math.abs(v[2] - z) < 1e-5 ? 0 : Math.sign(v[2] - z));
    for (const way of c.some((v) => side(v) < 0) ? [1, -1] : [1]) {
      const out = [];
      c.forEach((a, k) => {
        const b = c[(k + 1) % 3]; if (side(a) !== -way) out.push(a);
        if (side(a) * side(b) < 0) { const t = (z - a[2]) / (b[2] - a[2]); out.push(a.map((v, j) => mix(v, b[j], t))); }
      });
      if (out.length > 2 && (way < 0 || out.some((v) => side(v) > 0) || c.every((v) => side(v) === 0))) for (let k = 1; k + 1 < out.length; k++) for (const v of [out[0], out[k], out[k + 1]]) { pos.push(...v.slice(0, 3)); nor.push(...v.slice(3)); }
    }
  }
  return surface(pos, nor);
}

/** Something that turns about a line through `a` along `axis`: what `draw(kit)` adds is in the axes of `parent`. */
export function hinged(m, parent, a, axis, group, draw) {
  const kit = new Kit(), pivot = new THREE.Group(), way = new THREE.Vector3(...axis).normalize();
  draw(kit); pivot.position.set(...a); parent.add(pivot);
  const mesh = m._mesh(kit, pivot, group); mesh.geometry.translate(-a[0], -a[1], -a[2]);
  return { pivot, mesh, turn: (angle) => pivot.quaternion.setFromAxisAngle(way, angle) };
}
