// Field works as finished models: sandbag walls, trenches, bunkers, barbed wire, steel
// hedgehogs and concrete teeth. They lie on uneven ground, so each is given `ground`,
// anything with height(x, y); its `root` goes into the scene as it is.
//
// Metres, z up. A work stands at `at` [x, y] and is turned by `heading`. For what is long (wall, wire, a row
// of obstacles) x runs along it and its front, where the enemy is, is on the left, +y. A bunker looks along +x.
//
//   sandbagWall({ at, heading, length = 6, bend = 0, seed }, ground)
//        `bend`: radians its line turns over its length; its ends then lie back from the enemy.
//        show({ flat, way, gaps }): flat 0 whole to 1 flattened, `way` the direction (world, radians) the bags went,
//        `gaps` [[from, to], ...] along x if only a part of it was, from the middle.
//   trench({ points, open = [false, false], step = 1, seed }, ground)
//        `points` [[x, y], ...] of its middle line in the world: two for a straight one, more with bends (up to 75 degrees).
//        `open`: ends without a wall, where another trench goes on. `step`: the side of the fire step, 1 left of the line,
//        -1 right, 0 none. It lasts, so it has no states. Its `mouths` go to openGround(), or the ground covers it.
//   bunker({ at, heading, long = 6, wide = 5, seed }, ground)
//        show({ state, door }): 'whole', 'cracked' or 'ruined'; the door from 0 shut to 1 open. `door` is a group.
//   barbedWire({ at, heading, length = 8, seed }, ground)
//        show({ flat, way, gaps }) as for a wall.
//   obstacles({ kind: 'hedgehog' | 'tooth', places: [[x, y, turn], ...], seed }, ground)
//        show([{ k, way, far }, null, ...]): one for each place; k 0 where it stood to 1 blown `far` metres `way`.
//
// Every state is a plain function of what `show` is given, so time can run back. Shapes and paint are shared by all works.
// `spots` of a work say where men stand: [x, y, z of the ground under their boots, the way they face], in the world.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft, smooth } from './shapes.js';
import { pipe } from './coachwork.js';
import { noise } from './replay.js';

/** What there is, for the tools that show it: metres, length along x. */
export const WORKS = {
  sandbag_wall: { name: 'Sandbag wall', versions: ['whole', 'curved', 'gap', 'flattened'], length: 6, width: 0.9, height: 1.1 },
  trench: { name: 'Trench', versions: ['straight', 'bend', 'line'], length: 8, width: 1.4, height: 0.35, deep: 1.5 },
  bunker: { name: 'Bunker', versions: ['whole', 'cracked', 'ruined'], length: 6, width: 5, height: 2.2 },
  barbed_wire: { name: 'Barbed wire', versions: ['whole', 'gap', 'flattened'], length: 8, width: 1.6, height: 0.9 },
  hedgehog: { name: 'Steel hedgehogs', versions: ['whole', 'blown aside'], length: 1.5, width: 1.5, height: 1.3 },
  tooth: { name: 'Concrete teeth', versions: ['whole', 'blown aside'], length: 1.2, width: 1.2, height: 1.0 },
};
/** Heights in a trench, from the ground beside it, and how far from its middle line men stand on them. */
export const TRENCH = { half: 0.7, floor: -1.5, step: -1.02, stepAt: 0.42, floorAt: -0.16, earth: 0.35 };

const EARTH = '#7a6544', TURF = '#6f7344', CLAY = '#54442e', DEEP = '#2e2519', PLANK = '#75603f', CONCRETE = '#a19f93', INSIDE = '#38372f', IRON = '#5a4c40', RUST = '#74492f', SACK = '#a3916a';
const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x), mix = (a, b, k) => a + (b - a) * k, ease = (k) => k * k * (3 - 2 * k);
const UP = new THREE.Vector3(0, 0, 1), dark = (color, k) => new THREE.Color(color).multiplyScalar(k).getStyle();
/** Numbers from 0 to 1 that belong to one work. */
const lots = (seed) => { let i = 0; return () => noise(seed * 7919 + 13, i++); };

// ---- paint ----------------------------------------------------------------------------

const GRAIN = `
  float wRand(vec3 p) { p = fract(p * vec3(0.1031, 0.1030, 0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
  float wNoise(vec3 p) { p += 300.0; vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(wRand(i), wRand(i + vec3(1, 0, 0)), f.x), mix(wRand(i + vec3(0, 1, 0)), wRand(i + vec3(1, 1, 0)), f.x), f.y),
      mix(mix(wRand(i + vec3(0, 0, 1)), wRand(i + vec3(1, 0, 1)), f.x), mix(wRand(i + vec3(0, 1, 1)), wRand(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`;
const ROUGH = {
  // Clods and crumbs.
  earth: 'c *= (0.72 + 0.56 * wNoise(vSpot * 2.3)) * mix(1.0, 0.62 + 0.76 * wNoise(vSpot * 17.0), near);',
  sack: 'c *= (0.84 + 0.32 * wNoise(vSpot * 3.1)) * mix(1.0, 0.82 + 0.36 * wNoise(vSpot * vec3(45.0, 45.0, 60.0)), near);',
  // The marks of the boards it was cast between, water running down from the edges, and patches.
  concrete: `float side = 1.0 - smoothstep(0.5, 0.8, abs(vWay.z)), along = vSpot.x * vWay.y - vSpot.y * vWay.x;
    float seam = abs(fract(vSpot.z / 0.23) - 0.5) * 0.23;
    c *= 0.8 + 0.34 * wNoise(vSpot * 1.3) + 0.16 * (wNoise(vSpot * 9.0) - 0.5);
    c *= 1.0 - 0.22 * side * near * smoothstep(0.107, 0.114, seam) - 0.07 * side * (wNoise(vec3(floor(vSpot.z / 0.23) * 7.1, along * 0.35, 3.0)) - 0.2);
    c *= 1.0 - 0.34 * side * smoothstep(0.52, 0.8, wNoise(vec3(along * 3.2, vSpot.z * 0.35, 9.0))) * smoothstep(0.0, 1.6, vSpot.z);
    c = mix(c, c * vec3(0.72, 0.78, 0.56), 0.6 * smoothstep(0.55, 0.05, vSpot.z + 0.4 * wNoise(vSpot * 2.0) - 0.2) * side);`,
};
const paints = new Map();
/** The one material of a kind of surface. */
function paint(kind) {
  if (paints.has(kind)) return paints.get(kind);
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: kind === 'wire' ? 0.6 : 1, metalness: kind === 'wire' ? 0.35 : 0, side: kind === 'wire' ? THREE.DoubleSide : THREE.FrontSide });
  if (ROUGH[kind]) {
    m.onBeforeCompile = (s) => {
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot, vWay;').replace('#include <begin_vertex>', `#include <begin_vertex>
        vSpot = position; vWay = normal;
        #ifdef USE_INSTANCING
          vSpot = (instanceMatrix * vec4(position, 1.0)).xyz;
        #endif`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vSpot, vWay;${GRAIN}`)
        .replace('#include <color_fragment>', `#include <color_fragment>\n{ vec3 c = diffuseColor.rgb; float near = 1.0 - smoothstep(0.02, 0.09, length(fwidth(vSpot))); ${ROUGH[kind]} diffuseColor.rgb = c; }`);
    };
    m.customProgramCacheKey = () => `works ${kind}`;
  }
  paints.set(kind, m);
  return m;
}

const shapes = new Map();
/** A shape made once and used by every work that has it. */
function shared(name, make) { if (!shapes.has(name)) shapes.set(name, make()); return shapes.get(name); }

/** Flat faces of four corners each, anticlockwise from outside. */
function sheet(quads) {
  const pos = [];
  for (const [a, b, c, d] of quads) pos.push(...a, ...b, ...c, ...a, ...c, ...d);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  return g;
}

/** A solid with smooth sides through rings of points, each anticlockwise from its far end, closed at both ends. */
function skin(rings, close = true) {
  const n = rings[0].length, index = [], pos = rings.flat(2);
  for (let k = 0; k + 1 < rings.length; k++) for (let i = 0; i < n; i++) { const j = (i + 1) % n, a = k * n; index.push(a + i, a + j, a + n + j, a + i, a + n + j, a + n + i); }
  if (close) for (let i = 1; i + 1 < n; i++) { const t = (rings.length - 1) * n; index.push(0, i + 1, i, t, t + i, t + i + 1); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(index); g.computeVertexNormals();
  return g;
}

function mesh(geometry, kind, parent, count = 0) {
  const m = count ? new THREE.InstancedMesh(geometry, paint(kind), count) : new THREE.Mesh(geometry, paint(kind));
  m.castShadow = m.receiveShadow = true;
  parent.add(m);
  return m;
}

/** A group at a place on the ground, and `spot(x, y)`: a point beside it, in the group's axes, on the ground. */
function site({ at: [x, y], heading = 0 }, ground) {
  const root = new THREE.Group(), z = ground.height(x, y), c = Math.cos(heading), s = Math.sin(heading);
  root.position.set(x, y, z); root.rotation.z = heading;
  const level = (u, v) => ground.height(x + u * c - v * s, y + u * s + v * c) - z;
  return { root, level, world: (u, v) => [x + u * c - v * s, y + u * s + v * c, z + level(u, v)] };
}

/** How far x lies in one of the gaps, 0 to 1 with a soft edge; everywhere if there are none. */
const inGap = (x, gaps, soft = 0.3) => (gaps ? Math.max(0, ...gaps.map(([a, b]) => clamp((Math.min(x - a, b - x) + soft) / (2 * soft), 0, 1))) : 1);

const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), E = new THREE.Euler();
const placed = (x, y, z, rx, ry, rz, sx = 1, sy = 1, sz = 1) => M.compose(P.set(x, y, z), Q.setFromEuler(E.set(rx, ry, rz, 'ZYX')), S.set(sx, sy, sz));

// ---- sandbags -------------------------------------------------------------------------

/** A full bag of size 1, its mouth tied at one end; it lies along x. `plain`: with a fifth of the triangles, for the distance. */
const bag = (plain = false) => shared(plain ? 'plain bag' : 'bag', () => {
  const shape = plain ? [[-0.47, 0.72, 0.72], [-0.1, 1.12, 1.12], [0.47, 0.72, 0.6]] : [[-0.5, 0.4, 0.42], [-0.41, 0.76, 0.76], [-0.12, 1, 1], [0.26, 0.98, 1], [0.42, 0.68, 0.7], [0.5, 0.6, 0.16]], sides = plain ? 4 : 8;
  const rings = shape.map(([x, w, h]) => Array.from({ length: sides }, (_, i) => {
    const a = (i + 0.5) * 2 * Math.PI / sides, round = (v) => Math.sign(v) * Math.abs(v) ** 0.72;
    return [x, 0.5 * w * round(Math.cos(a)), 0.5 * h * round(Math.sin(a)) * (Math.sin(a) < 0 ? 0.92 : 1)];
  }));
  const g = skin(rings), n = g.attributes.position.count;
  g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(n * 3).fill(1), 3));
  return g;
});
/** Loose sand: a flat round heap of size 1. */
const heap = () => shared('heap', () => {
  const g = skin([[1, -0.06], [0.72, 0.5], [0.35, 0.9], [0.05, 1]].map(([r, z]) => Array.from({ length: 9 }, (_, i) => { const a = i * Math.PI * 2 / 9; return [r * Math.cos(a) * (0.9 + 0.2 * noise(i, 4)), r * Math.sin(a) * (0.9 + 0.2 * noise(i, 5)), z]; })));
  g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(g.attributes.position.count * 3).fill(1), 3));
  return g;
});

const COURSE = 0.186, LONG = 0.62, BROAD = 0.35, PLAIN_FROM = 45;          // metres from the camera

export function sandbagWall({ at: place, heading = 0, length = 6, bend = 0, seed = 1 }, ground) {
  const { root, level, world } = site({ at: place, heading }, ground), k = bend / length, any = lots(seed), courses = 6, bags = [];
  /** A point `s` along the wall and `out` in front of its middle, and the way the wall runs there. */
  const line = (s, out) => { const a = k * s, x = k ? Math.sin(a) / k : s, y = k ? (Math.cos(a) - 1) / k : 0; return [x + out * Math.sin(a), y + out * Math.cos(a), -a]; };
  for (let c = 0; c < courses; c++) {
    const wide = mix(0.9, 0.6, c / (courses - 1)), heads = c % 2 === 0, step = heads ? BROAD * 0.97 : LONG * 0.96;
    const n = Math.max(1, Math.round(length / step)), rows = c === courses - 1 ? [0] : [1, -1];
    for (const row of rows) for (let i = 0; i < n; i++) {
      const s = ((i + 0.5) / n - 0.5) * (length - 0.04) + (any() - 0.5) * 0.04, out = row * (wide / 2 - (heads ? LONG / 2 - 0.06 : BROAD / 2)) + (any() - 0.5) * 0.05;
      // Bags along the wall and bags across it, course by course; those across show their ends.
      bags.push({ s, out, c, turn: (heads ? (row < 0 ? -1 : 1) * Math.PI / 2 : i % 2 ? Math.PI : 0) + (any() - 0.5) * 0.16, tip: (any() - 0.5) * 0.16, up: (any() - 0.5) * 0.035, l: (length / n) / step * LONG * (0.96 + any() * 0.08), w: (heads ? BROAD * (length / n) / step : BROAD) * (0.98 + any() * 0.08), low: any(), far: any(), spin: any(), burst: any() });
    }
  }
  const near = new THREE.LOD(), mine = mesh(bag(), 'sack', near, bags.length), far_ = mesh(bag(true), 'sack', near, bags.length), sand = mesh(heap(), 'earth', root, Math.ceil(length / 0.55)), color = new THREE.Color();
  mine.name = 'bags'; far_.name = 'bags from afar'; sand.name = 'sand'; near.addLevel(mine, 0); near.addLevel(far_, PLAIN_FROM); far_.visible = false; root.add(near);
  bags.forEach((b, i) => mine.setColorAt(i, color.set(SACK).multiplyScalar(0.62 + 0.42 * any() + b.c * 0.025)));
  far_.instanceMatrix = mine.instanceMatrix; far_.instanceColor = mine.instanceColor;          // the same bags in the same places
  for (let i = 0; i < sand.count; i++) sand.setColorAt(i, color.set('#93805a').multiplyScalar(0.8 + 0.3 * any()));
  function show({ flat = 0, way = heading - Math.PI / 2, gaps = null } = {}) {
    const wx = Math.cos(way - heading), wy = Math.sin(way - heading);
    bags.forEach((b, i) => {
      const [x, y, turn] = line(b.s, b.out), f = ease(clamp(flat * 1.4 - 0.4 * (1 - b.c / courses) + 0.1 * b.low - 0.1 * (1 - flat), 0, 1)) * inGap(b.s, gaps), far = (0.15 + 1.35 * b.far * (0.35 + b.c / courses));
      const nx = x + (wx * far + (b.spin - 0.5) * 0.5) * f, ny = y + (wy * far + (b.low - 0.5) * 0.7) * f, squash = b.burst < 0.4 ? 0.45 : 0.8;
      const z = mix(level(x, y) + (b.c + 0.5) * COURSE - 0.02 + b.up, level(nx, ny) + 0.06 + (b.low < 0.4 ? 0.12 * b.far : 0), f) + Math.sin(f * Math.PI) * 0.12;
      const slope = (level(nx + 0.4, ny) - level(nx - 0.4, ny)) / 0.8, across = (level(nx, ny + 0.4) - level(nx, ny - 0.4)) / 0.8, t = turn + (b.spin - 0.5) * 3 * f, cs = Math.cos(t), sn = Math.sin(t);
      mine.setMatrixAt(i, placed(nx, ny, z, Math.atan(across * cs - slope * sn) + b.tip + (b.low - 0.5) * 0.7 * f, -Math.atan(slope * cs + across * sn) + (b.far - 0.5) * 0.4 * f, t, b.l * (1 + 0.06 * f), b.w * (1 + (1 - squash) * 0.5 * f), COURSE * 1.3 * mix(1, squash, f)));
    });
    for (let i = 0; i < sand.count; i++) {
      const s = ((i + 0.5) / sand.count - 0.5) * length, [x, y] = line(s, 0), f = flat * inGap(s, gaps), dx = x + wx * 0.45 * f, dy = y + wy * 0.45 * f;
      sand.setMatrixAt(i, placed(dx, dy, level(dx, dy) - 0.05, 0, 0, i, 0.02 + (0.75 + 0.4 * noise(i, seed)) * f, 0.02 + (0.7 + 0.3 * noise(i, seed + 1)) * f, 0.01 + 0.2 * f));
    }
    for (const m of [mine, sand]) { m.instanceMatrix.needsUpdate = true; m.computeBoundingSphere(); m.computeBoundingBox(); }
    far_.boundingSphere = mine.boundingSphere; far_.boundingBox = mine.boundingBox;
    sand.visible = flat > 0;
  }
  show();
  const spots = Array.from({ length: Math.max(1, Math.floor(length / 1.2)) }, (_, i, n = Math.max(1, Math.floor(length / 1.2))) => { const [x, y, turn] = line(((i + 0.5) / n - 0.5) * length, -0.85); return [...world(x, y), heading + turn + Math.PI / 2]; });
  return { kind: 'sandbag_wall', root, bags: mine, sand, spots, mouths: [], show };
}

// ---- trenches -------------------------------------------------------------------------

/** The middle line with a point at least every metre, and at each of them the way across, stretched at a bend. */
function stations(points) {
  const line = [];
  points.forEach((p, i) => {
    const q = points[i + 1];
    if (!q) { line.push(p); return; }
    const n = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1])));
    for (let k = 0; k < n; k++) line.push([mix(p[0], q[0], k / n), mix(p[1], q[1], k / n)]);
  });
  const way = (a, b) => { const d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [(b[0] - a[0]) / d, (b[1] - a[1]) / d]; };
  return line.map((p, i) => {
    const t0 = way(line[Math.max(0, i - 1)], line[Math.max(1, i)]), t1 = i + 1 < line.length ? way(p, line[i + 1]) : t0, tx = t0[0] + t1[0], ty = t0[1] + t1[1], d = Math.hypot(tx, ty) || 1, t = [tx / d, ty / d];
    const wide = 1 / Math.max(0.6, t[0] * t0[0] + t[1] * t0[1]);
    return { p, t, n: [-t[1] * wide, t[0] * wide] };
  });
}

/** A closed line round a trench, anticlockwise, `d` from its middle line and `e` past its ends: [x, y, the station it belongs to, whether the next side is an end]. */
function around(line, d, e, round = 0) {
  const last = line.length - 1, on = ({ p, t, n }, side, out) => [p[0] + n[0] * side + t[0] * out, p[1] + n[1] * side + t[1] * out], out = [];
  const end = (i, way) => { const s = line[i], cut = round * 0.3; out.push([...on(s, -way * (d - cut), way * (e - cut * 0.4)), i, true], [...on(s, 0, way * e), i, true], [...on(s, way * (d - cut), way * (e - cut * 0.4)), i, true]); };
  line.forEach((s, i) => out.push([...on(s, -d, 0), i, i === last])); end(last, 1);
  for (let i = last; i >= 0; i--) out.push([...on(line[i], d, 0), i, i === 0]);
  end(0, -1);
  return out;
}

export function trench({ points, open = [false, false], step = 1, seed = 1 }, ground) {
  const line = stations(points), [ox, oy] = points[Math.floor(points.length / 2)], oz = ground.height(ox, oy), last = line.length - 1, { half, floor, earth } = TRENCH;
  const middle = line.map(({ p }) => ground.height(p[0], p[1]) - oz), root = new THREE.Group(), pos = [], col = [], index = [], color = new THREE.Color(), any = lots(seed);
  root.position.set(ox, oy, oz); root.name = 'trench';
  const rough = (x, y, s) => smooth(x * 1.1, y * 1.1, seed + s) * 0.65 + smooth(x * 3.1, y * 3.1, seed + s + 1) * 0.35;
  /** Rings of points, the outermost first: `z` counts from the ground there, or `deep` from the ground in the middle. */
  const strips = (rings) => {
    const from = pos.length / 3, n = 2 * line.length + 6;
    for (const { d, e, z, deep, paint: c, wild = 0, to } of rings) {
      for (const [px, py, i] of around(line, d, e, Math.max(0, e))) {
        // The earth lies as it was thrown: its foot runs in and out, its top is uneven.
        const r = rough(px, py, 3), { p } = line[i], out = Math.hypot(px - p[0], py - p[1]) || 1, more = wild * (r - 0.5) * 2, x = px + (px - p[0]) / out * more, y = py + (py - p[1]) / out * more;
        const high = deep !== undefined ? middle[i] + deep : ground.height(x, y) - oz + (z > 0.1 ? z * (0.72 + 0.5 * rough(px, py, 9)) : z);
        pos.push(x - ox, y - oy, high); color.set(c); if (to) color.lerp(new THREE.Color(to), rough(px, py, 21)); col.push(color.r, color.g, color.b);
      }
    }
    const ends = around(line, half, 0);
    for (let k = 0; k + 1 < rings.length; k++) for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, a = from + k * n, b = a + n, [, , at_, end] = ends[i];
      if (end && open[at_ === 0 ? 0 : 1]) continue;
      index.push(a + i, a + j, b + j, a + i, b + j, b + i);
    }
  };
  strips([{ d: 1.95, e: 1.25, z: -0.1, paint: TURF, wild: 0.28 }, { d: 1.6, e: 0.9, z: 0.12, paint: TURF, to: EARTH, wild: 0.2 }, { d: 1.24, e: 0.55, z: earth, paint: EARTH, wild: 0.08 }, { d: 0.94, e: 0.25, z: earth * 0.94, paint: EARTH, to: CLAY, wild: 0.03 }, { d: half + 0.04, e: 0.04, z: 0.05, paint: CLAY }, { d: half, e: 0, z: 0.0, paint: CLAY }]);
  strips([{ d: half, e: 0, z: 0.0, paint: CLAY }, { d: half - 0.02, e: -0.02, deep: -0.7, paint: dark(CLAY, 0.72) }, { d: half - 0.05, e: -0.05, deep: floor, paint: DEEP }]);
  // The floor, from the right side to the left.
  const base = pos.length / 3, bare = new THREE.Color(DEEP);
  line.forEach(({ p, n }, i) => { for (const s of [-1, 1]) { pos.push(p[0] + n[0] * s * half - ox, p[1] + n[1] * s * half - oy, middle[i] + floor); col.push(bare.r, bare.g, bare.b); } });
  for (let i = 0; i < last; i++) { const a = base + i * 2; index.push(a, a + 2, a + 3, a, a + 3, a + 1); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setIndex(index); g.computeVertexNormals();
  mesh(g, 'earth', root).name = 'earth';

  // Boards hold its sides, laid between posts; walking boards on the floor and a step to fire from.
  const kit = new Kit();
  /** A board from a to b, points [x, y, z] in the root's axes. */
  const board = (a, b, wide, high, c, more = 0) => {
    const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2], flat = Math.hypot(dx, dy);
    kit.box(Math.hypot(flat, dz) + more, wide, high, c, at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, 0, 0, Math.atan2(dy, dx)).multiply(at(0, 0, 0, 0, -Math.atan2(dz, flat))));
  };
  const spot = (i, d, z, e = 0) => { const { p, n, t } = line[i]; return [p[0] + n[0] * d + t[0] * e - ox, p[1] + n[1] * d + t[1] * e - oy, middle[i] + z]; };
  const wood = (z, k = 1) => dark(any() < 0.5 ? PLANK : '#6a583c', k * mix(1.05, 0.5, clamp(-z / 1.5, 0, 1)) * (0.85 + 0.3 * any()));
  const low = half - 0.045;          // just inside the earth of the side
  for (const s of [1, -1]) {
    for (let i = 0; i < last; i++) for (let r = 0; r < 6; r++) { const z = -0.13 - r * 0.235 + (any() - 0.5) * 0.03; board(spot(i, s * low, z), spot(i + 1, s * low, z), 0.035, 0.2, wood(z), 0.02); }
    for (let i = 0; i <= last; i++) kit.box(0.09, 0.08, 1.62, wood(-0.45), at(...spot(i, s * (low - 0.05), -0.69 + any() * 0.05, i === 0 ? 0.08 : i === last ? -0.08 : 0), 0, 0, Math.atan2(line[i].t[1], line[i].t[0])));
  }
  for (const [i, e] of [[0, 1], [last, -1]]) {
    if (open[i ? 1 : 0]) continue;
    for (let r = 0; r < 6; r++) { const z = -0.13 - r * 0.235; board(spot(i, -low, z, e * 0.045), spot(i, low, z, e * 0.045), 0.035, 0.2, wood(z)); }
    kit.box(0.08, 0.09, 1.6, wood(-0.45), at(...spot(i, 0, -0.68, e * 0.1), 0, 0, Math.atan2(line[i].t[1], line[i].t[0])));
  }
  const walk = step ? TRENCH.floorAt * step : 0;
  for (const s of [1, -1]) for (let i = 0; i < last; i++) board(spot(i, walk + s * 0.24, floor + 0.03, i ? 0 : 0.1), spot(i + 1, walk + s * 0.24, floor + 0.03, i + 1 === last ? -0.1 : 0), 0.06, 0.06, wood(-1.3));
  for (let i = 0; i < last; i++) for (let k = 0; k < 5; k++) {
    const a = spot(i, walk, floor + 0.075), b = spot(i + 1, walk, floor + 0.075), u = (k + 0.5) / 5;
    if ((i === 0 && k === 0) || (i === last - 1 && k === 4) || any() < 0.04) continue;
    kit.box(0.13, 0.62, 0.03, wood(-0.75), at(mix(a[0], b[0], u), mix(a[1], b[1], u), mix(a[2], b[2], u), 0, 0, Math.atan2(b[1] - a[1], b[0] - a[0]) + (any() - 0.5) * 0.08));
  }
  if (step) {
    const z = TRENCH.step - 0.02;
    for (let i = 0; i < last; i++) {
      const e0 = i ? 0 : 0.05, e1 = i + 1 === last ? -0.05 : 0;
      for (const d of [0.34, 0.51]) board(spot(i, step * d, z, e0), spot(i + 1, step * d, z, e1), 0.16, 0.04, wood(-0.4), 0.01);
      for (const h of [0.13, 0.34]) board(spot(i, step * 0.28, z - h, e0), spot(i + 1, step * 0.28, z - h, e1), 0.03, 0.18, wood(z - h));
      kit.box(0.07, 0.05, 0.46, wood(-1), at(...spot(i, step * 0.25, z - 0.25, 0.3), 0, 0, Math.atan2(line[i].t[1], line[i].t[0])));
    }
  }
  mesh(kit.geometry(), 'earth', root).name = 'boards';
  const outline = around(line, half + 0.03, 0.03).map(([x, y]) => [x, y]), spots = [];
  for (let i = 0; i < last; i++) if (step) { const [x, y, z] = spot(i, step * TRENCH.stepAt, TRENCH.step, 0.5); spots.push([x + ox, y + oy, z + oz, Math.atan2(line[i].t[1], line[i].t[0]) + step * Math.PI / 2]); }
  return { kind: 'trench', root, spots, mouths: [outline], show() {} };
}

/** The ground with holes in it: `geometry` as given, but where a triangle lies over one of `mouths` (outlines [[x, y], ...]
 * in its own axes) it is cut into small ones and those over the hole are left out. The earth thrown up beside a
 * trench covers the ragged edge. Everything else keeps its triangles. The old geometry is not changed. */
export function openGround(geometry, mouths) {
  if (!mouths.length) return geometry;
  const names = Object.keys(geometry.attributes), sizes = names.map((name) => geometry.attributes[name].itemSize), data = names.map((name) => Array.from(geometry.attributes[name].array)), spot = data[names.indexOf('position')];
  const old = geometry.index ? geometry.index.array : Uint32Array.from({ length: geometry.attributes.position.count }, (_, i) => i), index = [], halves = new Map();
  const boxes = mouths.map((mouth) => { const x = mouth.map((p) => p[0]), y = mouth.map((p) => p[1]); return { mouth, x0: Math.min(...x) - 0.4, x1: Math.max(...x) + 0.4, y0: Math.min(...y) - 0.4, y1: Math.max(...y) + 0.4 }; });
  /** How far a point is from an outline, 0 inside it. */
  const away = (x, y, mouth) => {
    let inside = false, best = Infinity;
    for (let i = 0, j = mouth.length - 1; i < mouth.length; j = i++) {
      const [ax, ay] = mouth[i], [bx, by] = mouth[j], dx = bx - ax, dy = by - ay, k = clamp(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1), 0, 1);
      if ((ay > y) !== (by > y) && x < ax + (y - ay) * dx / dy) inside = !inside;
      best = Math.min(best, Math.hypot(ax + dx * k - x, ay + dy * k - y));
    }
    return inside ? 0 : best;
  };
  const half = (a, b) => {
    const key = a < b ? `${a},${b}` : `${b},${a}`;
    if (!halves.has(key)) { halves.set(key, spot.length / 3); data.forEach((list, k) => { for (let i = 0; i < sizes[k]; i++) list.push((list[a * sizes[k] + i] + list[b * sizes[k] + i]) / 2); }); }
    return halves.get(key);
  };
  const cut = (a, b, c) => {
    const x = [a, b, c].map((i) => spot[i * 3]), y = [a, b, c].map((i) => spot[i * 3 + 1]), x0 = Math.min(...x), x1 = Math.max(...x), y0 = Math.min(...y), y1 = Math.max(...y);
    const near = boxes.filter((m) => m.x1 > x0 && m.x0 < x1 && m.y1 > y0 && m.y0 < y1);
    if (near.length) {
      const mx = (x[0] + x[1] + x[2]) / 3, my = (y[0] + y[1] + y[2]) / 3, reach = Math.max(...x.map((v, i) => Math.hypot(v - mx, y[i] - my)));
      if (near.some((m) => away(mx, my, m.mouth) < reach)) {
        if (reach < 0.22) return;
        const ab = half(a, b), bc = half(b, c), ca = half(c, a);
        cut(a, ab, ca); cut(ab, b, bc); cut(ca, bc, c); cut(ab, bc, ca);
        return;
      }
    }
    index.push(a, b, c);
  };
  for (let i = 0; i < old.length; i += 3) cut(old[i], old[i + 1], old[i + 2]);
  const g = new THREE.BufferGeometry();
  names.forEach((name, k) => g.setAttribute(name, new THREE.Float32BufferAttribute(data[k], sizes[k])));
  g.setIndex(index);
  return g;
}

// ---- bunkers --------------------------------------------------------------------------

const SLIT = { half: 1.2, low: 1.125, high: 1.475 }, DOOR = { half: 0.46, high: 1.72 }, ROOF = 1.86, TOP = 2.2, SOLE = -1.5, FLOOR = -0.3;

/** Its outline and that of its room, anticlockwise from the right side of the slit, corner for corner; which side is the slit and which the door. */
function plan(long, wide) {
  const X = long / 2, Y = wide / 2, x = X - 0.8, y = Y - 0.8, s = SLIT.half, d = DOOR.half;
  return {
    outer: [[X, -s], [X, s], [X, Y - 0.8], [X - 0.8, Y], [-X + 0.25, Y], [-X, Y - 0.25], [-X, d], [-X, -d], [-X, -Y + 0.25], [-X + 0.25, -Y], [X - 0.8, -Y], [X, -Y + 0.8]],
    inner: [[x, -s * 0.85], [x, s * 0.85], [x, y - 0.35], [x - 0.35, y], [-x + 0.1, y], [-x, y - 0.1], [-x, d], [-x, -d], [-x, -y + 0.1], [-x + 0.1, -y], [x - 0.35, -y], [x, -y + 0.35]],
    slit: 0, door: 6,
  };
}

/** Walls between two outlines from z0 up to z1 (a number, or one for each corner), without the sides `skip` names; both faces, the top, and the cheeks of the gaps. */
function walls(kit, { outer, inner }, z0, z1, color, within, skip = () => false) {
  const n = outer.length, top = (i) => (Array.isArray(z1) ? z1[i] : z1), out = [], ins = [], up = (p, z) => [p[0], p[1], z];
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n, [a, b, c, d] = [outer[i], outer[j], inner[j], inner[i]];
    if (!skip(i)) {
      out.push([up(a, z0), up(b, z0), up(b, top(j)), up(a, top(i))], [up(a, top(i)), up(b, top(j)), up(c, top(j)), up(d, top(i))], [up(d, z0), up(c, z0), up(b, z0), up(a, z0)]);
      ins.push([up(c, z0), up(d, z0), up(d, top(i)), up(c, top(j))]);
    }
    const before = skip((i + n - 1) % n);
    if (before !== skip(i)) { const q = [up(a, z0), up(d, z0), up(d, top(i)), up(a, top(i))]; out.push(before ? [q[1], q[0], q[3], q[2]] : q); }
  }
  kit.add(sheet(out), color); kit.add(sheet(ins), within);
}

/** A crack down a wall: `place` has x out of the wall and z up; it wanders from `points` to `points`, thinner towards its end. */
function crack(kit, place, points, wide) {
  const v = new THREE.Vector3(), out = [], put = (y, z) => v.set(0.012, y, z).applyMatrix4(place).toArray();
  for (let i = 0; i + 1 < points.length; i++) {
    const [[y0, z0], [y1, z1]] = [points[i], points[i + 1]], a = 0.65 * wide * (1 - i / points.length), b = 0.65 * wide * (1 - (i + 1) / points.length) * (i + 2 === points.length ? 0.1 : 1), d = Math.hypot(y1 - y0, z1 - z0) || 1, ny = -(z1 - z0) / d, nz = (y1 - y0) / d;
    out.push([put(y0 + ny * a, z0 + nz * a), put(y0 - ny * a, z0 - nz * a), put(y1 - ny * b, z1 - nz * b), put(y1 + ny * b, z1 + nz * b)]);
  }
  kit.add(sheet(out), '#1d1c19');
  kit.add(sheet(out.map(([a, b, c, d]) => [d, c, b, a])), '#1d1c19');
}
const wander = (any, y, z, down, sway, n = 6) => Array.from({ length: n }, (_, i) => [y + (i ? (any() - 0.5) * sway : 0) + sway * 0.5 * i / n, z - down * i / (n - 1)]);

/** A broken lump about 1 across. */
const lump = () => shared('lump', () => {
  const g = new THREE.IcosahedronGeometry(0.55, 0), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const k = 0.72 + 0.5 * noise(Math.round(p.getX(i) * 60), Math.round(p.getY(i) * 60 + p.getZ(i) * 131)); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k, p.getZ(i) * k); }
  g.computeVertexNormals();
  return g;
});

const roofRings = (outer, z0, z1, over) => [[z0, over], [z1 - 0.12, over], [z1, over - 0.14]].map(([z, by]) => outer.map(([x, y]) => { const d = Math.hypot(x, y); return [x * (1 + by / d), y * (1 + by / d), z]; }));

function bunkerShape(state, long, wide) {
  return shared(`bunker ${state} ${long} ${wide}`, () => {
    const kit = new Kit(), p = plan(long, wide), X = long / 2, Y = wide / 2, any = lots(5);
    kit.box(long - 1.4, wide - 1.4, 0.2, INSIDE, at(0, 0, FLOOR - 0.1)).box(0.7, 2 * DOOR.half, 0.16, dark(CONCRETE, 0.7), at(-long / 2 + 0.42, 0, FLOOR + 0.06));          // a step down behind the door
    if (state !== 'ruined') {
      const slit = (i) => i === p.slit, door = (i) => i === p.door;
      walls(kit, p, SOLE, SLIT.low, CONCRETE, INSIDE, door); walls(kit, p, SLIT.low, SLIT.high, CONCRETE, INSIDE, (i) => slit(i) || door(i));
      walls(kit, p, SLIT.high, DOOR.high, CONCRETE, INSIDE, door); walls(kit, p, DOOR.high, ROOF, CONCRETE, INSIDE);
      kit.add(loft(roofRings(p.outer, ROOF, TOP, 0.07)), dark(CONCRETE, 1.04)); kit.box(long - 1.3, wide - 1.3, 0.02, INSIDE, at(0, 0, ROOF - 0.012));
      // A hood over the slit and a sill under it, so that it can be found from afar; the frame of the door.
      kit.add(loft([[1.5, 0.1, 1.5], [1.56, 0.3, 1.55], [1.7, 0.3, 1.55], [1.8, 0.04, 1.45]].map(([z, d, w]) => [[X - 0.05, -w, z], [X + d, -w, z], [X + d, w, z], [X - 0.05, w, z]])), dark(CONCRETE, 1.08));
      kit.add(loft([[0.94, 0.02, 1.32], [1.02, 0.12, 1.36], [1.1, 0.12, 1.36]].map(([z, d, w]) => [[X - 0.05, -w, z], [X + d, -w, z], [X + d, w, z], [X - 0.05, w, z]])), dark(CONCRETE, 0.96));
      kit.box(0.62, 2 * SLIT.half - 0.3, 0.03, dark(CONCRETE, 0.4), at(X - 0.4, 0, SLIT.low + 0.012));
      for (const s of [1, -1]) kit.box(0.1, 0.12, DOOR.high + 0.4, dark(CONCRETE, 0.92), at(-X - 0.03, s * (DOOR.half + 0.06), (DOOR.high - 0.4) / 2));
      kit.box(0.24, 2 * DOOR.half + 0.5, 0.16, dark(CONCRETE, 1.05), at(-X - 0.08, 0, DOOR.high + 0.1));
      // On the roof an air pipe with its cap, a periscope, and the eyes it was lifted by.
      kit.post(0.07, 0.07, 0.2, IRON, at(-1.1, 0.8, TOP + 0.08), 8).post(0.13, 0.05, 0.07, IRON, at(-1.1, 0.8, TOP + 0.2), 8);
      kit.post(0.09, 0.09, 0.1, IRON, at(0.7, -0.5, TOP + 0.04), 8).box(0.12, 0.13, 0.12, IRON, at(0.7, -0.5, TOP + 0.13)).box(0.01, 0.09, 0.06, '#0d0d0c', at(0.765, -0.5, TOP + 0.14));
      for (const x of [1, -1]) for (const y of [1, -1]) kit.add(new THREE.TorusGeometry(0.07, 0.016, 4, 8, Math.PI), IRON, at(x * (X - 0.9), y * (Y - 0.75), TOP - 0.01, Math.PI / 2));
    }
    if (state === 'cracked') {
      const face = at(X, 0, 0), left = at(0, Y, 0, 0, 0, Math.PI / 2), right = at(0, -Y, 0, 0, 0, -Math.PI / 2);
      for (const [place, y, z, down, sway, w] of [[face, 1.35, 1.84, 1.7, 0.35, 0.05], [face, -0.6, 1.1, 1.1, -0.5, 0.035], [face, 0.3, 1.1, 0.8, 0.4, 0.025], [left, -0.8, 1.84, 1.8, 0.8, 0.045], [left, -0.2, 1.1, 0.9, -0.7, 0.025], [right, 0.9, 1.84, 1.6, -0.6, 0.05], [right, 0.5, 1.2, 1.0, 0.8, 0.03]]) crack(kit, place, wander(any, y, z, down, sway), w);
      const flatRoof = at(0, 0, TOP, 0, -Math.PI / 2);
      crack(kit, flatRoof, wander(any, 0.4, 2.0, 3.6, 0.7, 9), 0.05); crack(kit, flatRoof, wander(any, 0.7, 0.4, 1.4, 1.7, 6), 0.035);
      // Where shells struck: a bowl of dark, broken concrete with paler edges, and what fell out of it.
      for (const [x, y, z, r, turn] of [[X + 0.01, -1.55, 0.72, 0.36, 0], [X + 0.3, 0.75, 1.63, 0.2, 0], [0.9, Y + 0.01, 1.2, 0.3, Math.PI / 2], [X - 0.39, -Y + 0.39, 1.4, 0.32, -Math.PI / 4]]) scar(kit, x, y, z, r, turn, any);
      for (let i = 0; i < 16; i++) { const y = (any() - 0.5) * 3.4, s = 0.09 + any() * 0.2; kit.add(lump(), dark(CONCRETE, 0.75 + any() * 0.25), at(X + 0.25 + any() * 0.8, y, 0.05, any() * 6, any() * 6).scale(new THREE.Vector3(s, s, s))); }
    }
    if (state === 'ruined') ruin(kit, p, X, Y, any);
    return kit.geometry();
  });
}

function scar(kit, x, y, z, r, turn, any) {
  const on = at(x, y, z, 0, 0, turn), rim = Array.from({ length: 11 }, (_, i) => { const a = i * Math.PI * 2 / 11, q = r * (0.72 + 0.5 * any()); return [q * Math.cos(a), q * Math.sin(a)]; }), v = new THREE.Vector3(), put = (d, k) => (_, i) => { const [a, b] = rim[i % 11]; return v.set(d, a * k, b * k).applyMatrix4(on).toArray(); };
  const [far, near, deep] = [[0.008, 1.25], [0.016, 1], [0.02, 0.6]].map(([d, k]) => rim.map(put(d, k))), mid = [on.elements[12] + on.elements[0] * 0.02, on.elements[13] + on.elements[1] * 0.02, z];
  for (const [a, b, c] of [[far, near, dark(CONCRETE, 1.12)], [near, deep, '#5e5c54']]) kit.add(sheet(a.map((q, i) => [q, a[(i + 1) % 11], b[(i + 1) % 11], b[i]])), c);
  kit.add(sheet(deep.map((q, i) => [mid, q, deep[(i + 1) % 11], mid])), '#2c2a26');
}

/** What is left when the roof has come down: broken walls, the slab in two pieces, bent iron and rubble. */
function ruin(kit, whole, X, Y, any) {
  // Shorter sides, so that their tops can be broken off unevenly.
  const outer = [], inner = [], kinds = [], high = [];
  whole.outer.forEach((a, i) => {
    const b = whole.outer[(i + 1) % whole.outer.length], c = whole.inner[i], d = whole.inner[(i + 1) % whole.inner.length], n = i === whole.door ? 1 : Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.42));
    for (let k = 0; k < n; k++) { const u = k / n; outer.push([mix(a[0], b[0], u), mix(a[1], b[1], u)]); inner.push([mix(c[0], d[0], u), mix(c[1], d[1], u)]); kinds.push(i); }
  });
  outer.forEach(([x, y], i) => {          // the front took it, and most of the right side
    const hurt = clamp((x + 0.8) / X, 0, 1) * (y < 0 ? 1 : 0.62), top = mix(1.86, 0.55, hurt) + (any() - 0.5) * mix(0.12, 0.75, hurt);
    high.push(clamp(kinds[i] === whole.slit || kinds[i] === whole.slit + 1 ? Math.min(top, SLIT.low - any() * 0.4) : top, 0.25, 1.86));
  });
  const p = { outer, inner };
  walls(kit, p, SOLE, high, dark(CONCRETE, 0.82), dark(INSIDE, 0.7), (i) => kinds[i] === whole.door);
  outer.forEach(([x, y], i) => {
    if (high[i] > 1.7) return;
    const [u, v] = inner[i], mx = (x + u) / 2, my = (y + v) / 2;
    if (any() < 0.55) { const l = 0.25 + any() * 0.45, a = any() * 6.3, k = any() * 0.35; pipe(kit, [[mx, my, high[i] - 0.05], [mx + 0.04, my, high[i] + l * 0.6], [mx + k * Math.cos(a), my + k * Math.sin(a), high[i] + l]], 0.012, RUST, 4); }
    if (any() < 0.6) { const s = 0.2 + any() * 0.32; kit.add(lump(), dark(CONCRETE, 0.62 + any() * 0.3), at(mx, my, high[i], any() * 6, any() * 6).scale(new THREE.Vector3(s, s, s * 0.8))); }
  });
  // The slab broke across: the rear half hangs on the walls behind, the front one has gone in at its edge.
  const slab = (points, z0, z1) => loft([[z0, 0], [z1 - 0.07, 0.03], [z1, -0.05]].map(([z, by]) => points.map(([x, y]) => { const d = Math.hypot(x, y); return [x * (1 + by / d), y * (1 + by / d), z]; })));
  const rear = [[0.25, -1.5], [-0.15, -0.6], [0.35, 0.3], [0.05, 1.1], [0.4, Y - 0.02], [-X + 0.25, Y - 0.02], [-X, Y - 0.27], [-X, -Y + 0.27], [-X + 0.25, -Y + 0.02], [0.0, -Y + 0.02]];
  kit.add(slab(rear, 0, 0.34), dark(CONCRETE, 0.86), at(0, 0, 1.84, 0.02, 0.05));
  const fore = [[1.5, -1.35], [1.62, -0.2], [1.35, 0.9], [1.15, 1.6], [-0.9, 1.75], [-1.2, 0.5], [-0.8, -0.4], [-1.1, -1.3], [0, -1.55]];
  kit.add(slab(fore, 0, 0.34), dark(CONCRETE, 0.74), at(1.05, -0.05, 0.86, -0.12, 0.5));
  for (const y of [-1.2, -0.7, -0.1, 0.5, 1.0, 1.5]) pipe(kit, [[0.1, y, 1.98], [0.5 + any() * 0.2, y + 0.05, 1.9], [0.7 + any() * 0.35, y + (any() - 0.5) * 0.3, 1.5 + any() * 0.2]], 0.012, RUST, 4);
  crack(kit, at(0, 0, 2.21, 0, -Math.PI / 2 + 0.05), wander(any, 0.9, -0.5, 1.6, 0.6, 6), 0.04);
  for (let i = 0; i < 46; i++) {
    const a = (any() - 0.62) * 3.4, r = 1.6 + any() * 2.8, s = 0.12 + 0.5 * any() * any(), x = r * Math.cos(a) * 1.05, y = r * Math.sin(a);
    if (x < -X + 0.6 && Math.abs(y) < 0.8) continue;
    kit.add(lump(), dark(CONCRETE, 0.55 + any() * 0.4), at(x, y, 0.05, any() * 6, any() * 6).scale(new THREE.Vector3(s, s * 0.8, s * 0.7)));
  }
}

/** An iron door, its hinge at the origin and its leaf along y. */
const doorShape = () => shared('door', () => {
  const kit = new Kit(), w = 2 * DOOR.half - 0.04, h = DOOR.high - FLOOR - 0.06, z = (DOOR.high + FLOOR) / 2;
  kit.box(0.05, w, h, IRON, at(0, w / 2, z));
  for (const k of [-0.32, 0.32]) kit.box(0.03, w - 0.08, 0.07, dark(IRON, 1.25), at(-0.035, w / 2, z + k * h)).box(0.07, 0.07, 0.16, dark(IRON, 0.8), at(-0.03, 0.03, z + k * h));
  kit.box(0.02, 0.24, 0.05, '#0d0d0c', at(-0.028, w / 2, z + 0.52 * h / 1.15)).rod(0.016, 0.016, 0.02, IRON, at(-0.05, w - 0.12, z), 6).box(0.03, 0.04, 0.2, dark(IRON, 1.4), at(-0.06, w - 0.12, z));
  return kit.geometry();
});

export function bunker({ at: place, heading = 0, long = 6, wide = 5, seed = 1 }, ground) {
  const { root, level, world } = site({ at: place, heading }, ground), body = mesh(bunkerShape('whole', long, wide), 'concrete', root), door = new THREE.Group(), X = long / 2;
  body.name = 'body'; door.name = 'door'; door.position.set(-X + 0.28, -DOOR.half + 0.02, 0);
  mesh(doorShape(), 'concrete', door); root.add(door);
  // Earth heaped against its foot, down to the ground wherever that lies.
  const { outer, door: gate } = plan(long, wide), line = outer.flatMap((a, i) => { const b = outer[(i + 1) % outer.length], n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.6)); return Array.from({ length: n }, (_, k) => [mix(a[0], b[0], k / n), mix(a[1], b[1], k / n), i === gate || (k === 0 && i === gate + 1)]); });
  const rings = [[0.95, -0.12, 0], [0.5, 0.18, 1], [0.02, 0.4, 1], [-0.1, 0.36, 1]].map(([out, up, heaped], k) => line.map(([x, y, low], i) => {
    const d = Math.hypot(x / long, y / wide), nx = x / long / d, ny = y / wide / d, r = out * (k < 2 ? 0.7 + 0.6 * smooth(i * 0.6, k, seed, 0) : 1), px = x + nx * r, py = y + ny * r;
    return [px, py, level(px, py) + (low && heaped ? -0.06 : up * (heaped ? 0.7 + 0.6 * smooth(i * 0.8, 5, seed) : 1))];
  }));
  const bank = skin(rings, false), color = [], turf = new THREE.Color(TURF), earth = new THREE.Color(EARTH);
  rings.forEach((ring, k) => ring.forEach((_, i) => { const c = turf.clone().lerp(earth, [0, 0.55, 1, 1][k] * (0.6 + 0.4 * noise(i, seed))); color.push(c.r, c.g, c.b); }));
  bank.setAttribute('color', new THREE.Float32BufferAttribute(color, 3));
  mesh(bank, 'earth', root).name = 'bank';
  function show({ state = 'whole', door: opened = 0 } = {}) {
    body.geometry = bunkerShape(state, long, wide);
    door.rotation.set(0, state === 'ruined' ? 0.12 : 0, state === 'ruined' ? 2.2 : opened * 2.0);
  }
  show();
  return { kind: 'bunker', root, body, door, spots: [-0.8, 0, 0.8].map((y) => [...world(X - 1.25, y).slice(0, 2), root.position.z + FLOOR, heading]), mouths: [], show };
}

// ---- barbed wire ----------------------------------------------------------------------

/** One metre of it along x, so made that the next one goes on from it: a coil on each side and strands between. */
const coils = () => shared('wire', () => {
  const kit = new Kit(), side = 3, thick = 0.0085;
  const wire = (points) => {
    const rings = points.map((p, i) => {
      const a = points[Math.max(0, i - 1)], b = points[Math.min(points.length - 1, i + 1)], t = new THREE.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize(), u = new THREE.Vector3(0.3, 0.5, 0.8).cross(t).normalize(), v = t.clone().cross(u);
      return Array.from({ length: side }, (_, k) => { const w = k * Math.PI * 2 / side; return [0, 1, 2].map((c) => p[c] + thick * (u.getComponent(c) * Math.cos(w) + v.getComponent(c) * Math.sin(w))); });
    });
    kit.add(skin(rings, false), IRON);
  };
  const barb = ([x, y, z], i) => { const a = i * 2.4, l = 0.036; kit.add(sheet([[[x - l, y - l * Math.cos(a), z - l * Math.sin(a)], [x + 0.005, y, z], [x + l, y + l * Math.cos(a), z + l * Math.sin(a)], [x, y, z + 0.007]], [[x + l * Math.cos(a), y, z - l], [x, y + 0.006, z], [x - l * Math.cos(a), y, z + l], [x, y, z - 0.004]]]), dark(IRON, 1.3)); };
  for (const [s, loops, phase] of [[1, 4, 0], [-1, 4, 2.1]]) {
    const n = loops * 13, points = Array.from({ length: n + 1 }, (_, i) => { const a = i / n * loops * Math.PI * 2 + phase, r = 0.385 + 0.03 * Math.sin(a * 0.5 + phase); return [i / n + 0.05 * Math.sin(a), s * 0.405 + r * Math.cos(a), 0.41 + (r + 0.02) * Math.sin(a) * 1.0]; });
    wire(points); points.forEach((p, i) => { if (i % 4 === 1) barb(p, i); });
  }
  for (const [y0, z0, y1, z1] of [[0, 0.86, 0, 0.86], [0, 0.5, 0, 0.5], [0, 0.16, 0, 0.16]]) { wire([[0, y0, z0], [0.5, y0, z0 - 0.02], [1, y1, z1]]); for (let i = 0; i < 6; i++) barb([i / 6 + 0.08, y0, z0 - 0.01], i); }
  return kit.geometry();
});
/** An iron post with eyes for the wire, a metre and a bit, its foot 0.3 in the ground. */
const picket = () => shared('picket', () => {
  const kit = new Kit();
  kit.box(0.045, 0.012, 1.2, RUST, at(0, 0, 0.3)).box(0.012, 0.045, 1.2, RUST, at(0.02, 0, 0.3));
  for (const z of [0.16, 0.5, 0.86]) kit.add(new THREE.TorusGeometry(0.032, 0.009, 4, 8), IRON, at(-0.02, 0, z, 0, Math.PI / 2));
  return kit.geometry();
});

export function barbedWire({ at: place, heading = 0, length = 8, seed = 1 }, ground) {
  const { root, level } = site({ at: place, heading }, ground), n = Math.round(length), long = length / n, posts = Math.round(length / 2) + 1;
  const wire = mesh(coils(), 'wire', root, n), pins = mesh(picket(), 'wire', root, posts), e = M.elements;
  wire.name = 'coils'; pins.name = 'pickets';
  function show({ flat = 0, way = heading - Math.PI / 2, gaps = null } = {}) {
    const wy = Math.sin(way - heading), wx = Math.cos(way - heading), down = (x) => ease(clamp(flat, 0, 1)) * inGap(x, gaps, 0.45);
    // Each metre is sheared, so that its two ends meet its neighbours' whatever the ground does and however flat they are.
    const edge = (i) => { const x = i * long - length / 2, f = down(x), y = (wy * 0.35 + (noise(i, seed) - 0.5) * 0.5) * f + (noise(i, seed + 9) - 0.5) * 0.08; return [x + wx * 0.25 * f, y, level(x, y) + 0.02 * f, f]; };
    for (let i = 0; i < n; i++) {
      const a = edge(i), b = edge(i + 1), f = (a[3] + b[3]) / 2, my = (a[1] + b[1]) / 2, across = (level((a[0] + b[0]) / 2, my + 0.7) - level((a[0] + b[0]) / 2, my - 0.7)) / 1.4, swap = noise(i, seed + 4) < 0.5 ? -1 : 1;
      M.identity(); [e[0], e[1], e[2]] = [b[0] - a[0], b[1] - a[1], b[2] - a[2]]; [e[4], e[5], e[6]] = [0.1 * f * swap, 1 + 0.18 * f, across + 0.03 * f * swap]; [e[8], e[9], e[10]] = [0.15 * f, 0.25 * f * wy, mix(1, 0.14, f)]; [e[12], e[13], e[14]] = [a[0], a[1], a[2]];
      wire.setMatrixAt(i, M);
    }
    for (let i = 0; i < posts; i++) {
      const x = (i / (posts - 1) - 0.5) * (length - 0.1), f = down(x), lean = (noise(i, seed + 2) - 0.5) * 0.14;
      pins.setMatrixAt(i, placed(x, 0, level(x, 0) + 0.03 * f, lean - wy * 1.4 * f, lean + wx * 1.4 * f, noise(i, seed + 3) * 0.6));
    }
    for (const m of [wire, pins]) { m.instanceMatrix.needsUpdate = true; m.computeBoundingSphere(); m.computeBoundingBox(); }
  }
  show();
  return { kind: 'barbed_wire', root, coils: wire, pickets: pins, spots: [], mouths: [], show };
}

// ---- what stops a tank ----------------------------------------------------------------

const RISE = 1.24, FLAT = 1.5;          // of each angle, from end to end
/** Three steel angles bolted across each other. It stands on three feet at z 0. */
const hedgehogShape = () => shared('hedgehog', () => {
  const kit = new Kit(), rise = RISE, flat = FLAT, long = Math.hypot(rise, flat), w = 0.13, t = 0.016;
  for (let i = 0; i < 3; i++) {
    // Each passes beside the two others, so that they touch where they are bolted.
    const on = at(0, 0, 0.63, 0, 0, i * Math.PI * 2 / 3 + 0.3).multiply(at(0, 0.075, 0)).multiply(at(0, 0, 0, 0, -Math.atan2(rise, flat))), c = [IRON, '#63503f', '#52483e'][i];
    kit.box(long, t, w, c, on.clone()).box(long, w, t, dark(c, 1.15), on.clone().multiply(at(0, w / 2 - t / 2, -w / 2))).box(long, w * 0.7, t, dark(c, 1.15), on.clone().multiply(at(0, w * 0.35, w / 2)));
    kit.box(0.4, 0.024, 0.24, dark(RUST, 0.95), on.clone().multiply(at(0, -0.02, 0)));
    for (const x of [-0.13, 0.13]) for (const z of [-0.06, 0.06]) kit.add(new THREE.CylinderGeometry(0.02, 0.02, 0.07, 6), dark(IRON, 1.3), on.clone().multiply(at(x, -0.02, z)));
    kit.box(0.26, w * 1.5, 0.03, RUST, on.clone().multiply(at(-long / 2 + 0.05, w * 0.3, 0)).multiply(at(0, 0, 0, 0, Math.atan2(rise, flat))));
  }
  return kit.geometry();
});
/** A stump of concrete on a broad foot, most of which is in the ground. */
const toothShape = () => shared('tooth', () => {
  const kit = new Kit(), ring = (z, h, c) => [[-h + c, -h, z], [h - c, -h, z], [h, -h + c, z], [h, h - c, z], [h - c, h, z], [-h + c, h, z], [-h, h - c, z], [-h, -h + c, z]];
  kit.add(loft([ring(-0.32, 0.6, 0.03), ring(0.12, 0.6, 0.03), ring(0.2, 0.55, 0.03)]), dark(CONCRETE, 0.8));
  kit.add(loft([ring(0.18, 0.5, 0.05), ring(0.92, 0.25, 0.04), ring(1.0, 0.18, 0.04)]), CONCRETE);
  kit.add(new THREE.TorusGeometry(0.06, 0.014, 4, 8, Math.PI), IRON, at(0, 0, 0.99, Math.PI / 2));
  return kit.geometry();
});

export function obstacles({ kind = 'hedgehog', places, seed = 1 }, ground) {
  const root = new THREE.Group(), [ox, oy] = places[0], oz = ground.height(ox, oy), geometry = kind === 'tooth' ? toothShape() : hedgehogShape(), all = mesh(geometry, kind === 'tooth' ? 'concrete' : 'wire', root, places.length), at_ = geometry.attributes.position, color = new THREE.Color(), v = new THREE.Vector3(), turn = new THREE.Quaternion(), tip = new THREE.Quaternion(), axis = new THREE.Vector3();
  root.position.set(ox, oy, oz); all.name = kind;
  places.forEach((_, i) => all.setColorAt(i, color.setScalar(0.85 + 0.3 * noise(i, seed))));
  /** How far its lowest point is below its middle point when it is turned so. */
  const under = (q) => { let low = 0; for (let i = 0; i < at_.count; i += 2) low = Math.min(low, v.fromBufferAttribute(at_, i).applyQuaternion(q).z); return -low; };
  const slope = (x, y) => new THREE.Vector3(ground.height(x - 0.5, y) - ground.height(x + 0.5, y), ground.height(x, y - 0.5) - ground.height(x, y + 0.5), 1).normalize();
  function show(states = []) {
    places.forEach(([x, y, heading = 0], i) => {
      const { k = 0, way = 0, far = 2 } = states[i] || {}, nx = x + Math.cos(way) * far * k, ny = y + Math.sin(way) * far * k, z = ground.height(nx, ny);
      turn.setFromAxisAngle(UP, heading); tip.setFromUnitVectors(UP, slope(nx, ny)); turn.premultiply(tip);
      let lift = 0;
      if (k) {          // it rolls over the way it was thrown and comes to rest on what is then lowest, a little into the ground
        if (kind === 'tooth') { const over = heading + Math.round((way - heading) / (Math.PI / 2)) * Math.PI / 2; tip.setFromAxisAngle(axis.set(-Math.sin(over), Math.cos(over), 0), ease(k) * 1.97); }          // on to one of its faces
        else {          // on to three of its ends again: over the edge that lies most that way
          let best = -9;
          for (let j = 0; j < 3; j++) {
            const [a, b, c] = [0, 1, 2].map((n) => { const w = n * Math.PI * 2 / 3 + 0.3, s = n === j ? 1 : -1; return new THREE.Vector3(s * FLAT * Math.cos(w), s * FLAT * Math.sin(w), s * RISE).applyQuaternion(turn); });
            const out = b.clone().sub(a).cross(c.clone().sub(a)).normalize(); if (out.dot(a) < 0) out.negate();
            const towards = out.x * Math.cos(way) + out.y * Math.sin(way);
            if (towards > best) { best = towards; tip.setFromUnitVectors(out, v.set(0, 0, -1)); }
          }
          tip.slerp(new THREE.Quaternion(), 1 - ease(k));
        }
        turn.premultiply(tip).premultiply(tip.setFromAxisAngle(UP, (noise(i, seed + 2) - 0.5) * 1.2 * k));
        lift = (under(turn) - (kind === 'tooth' ? 0.12 : 0.06)) * Math.min(1, k * 3) + Math.sin(k * Math.PI) * Math.min(1.6, far * 0.35);
      }
      M.compose(P.set(nx - ox, ny - oy, z - oz + lift - (kind === 'tooth' ? 0 : 0.02)), turn, S.set(1, 1, 1)); all.setMatrixAt(i, M);
    });
    all.instanceMatrix.needsUpdate = true; all.computeBoundingSphere(); all.computeBoundingBox();
  }
  show();
  return { kind, root, all, spots: [], mouths: [], show };
}

// ---- for the tools that show them -----------------------------------------------------

/** One work of WORKS as a version of it looks, at a place. */
export function workOf(kind, version, { at: place = [0, 0], heading = 0, seed = 1 } = {}, ground) {
  const c = Math.cos(heading), s = Math.sin(heading), to = (x, y, turn) => [place[0] + x * c - y * s, place[1] + x * s + y * c, ...(turn === undefined ? [] : [heading + turn])], where = { at: place, heading, seed };
  if (kind === 'trench') return trench({ points: { straight: [[-4, 0], [4, 0]], bend: [[-7, -2.2], [0, 0], [7, -2.2]], line: [[-15.2, 0], [-8, 0], [-4, 6.2], [3.6, 6.2], [7.6, 0], [15.2, 0]] }[version].map(([x, y]) => to(x, y)), seed }, ground);
  if (kind === 'bunker') { const b = bunker(where, ground); b.show({ state: version, door: version === 'cracked' ? 0.7 : 0 }); return b; }
  if (kind === 'sandbag_wall') { const w = sandbagWall({ ...where, bend: version === 'curved' ? 1.7 : 0 }, ground); w.show({ flat: version === 'flattened' || version === 'gap' ? 1 : 0, gaps: version === 'gap' ? [[-0.4, 2.2]] : null }); return w; }
  if (kind === 'barbed_wire') { const w = barbedWire(where, ground); w.show({ flat: version === 'whole' ? 0 : 1, gaps: version === 'gap' ? [[-1.4, 1.6]] : null }); return w; }
  const o = obstacles({ kind, places: [to(0, 0, 0.2), to(kind === 'tooth' ? 2 : 2.4, 0.35, 1.3), to(kind === 'tooth' ? -2 : -2.4, 0.2, 2.4)], seed }, ground);
  if (version !== 'whole') o.show([{ k: 1, way: heading - 1.2, far: 1.7 }, null, { k: 1, way: heading - 2.0, far: 1.4 }]);
  return o;
}
