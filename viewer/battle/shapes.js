// Low-poly building blocks: solids are collected in a Kit, each with its own
// colour, and become one mesh. World axes are the file's own: x east, y north, z up.

import * as THREE from '../vendor/three.module.min.js';

const m4 = new THREE.Matrix4(), v3 = new THREE.Vector3(), n3 = new THREE.Matrix3();

/** Placement of a solid: at (x, y, z), turned about x, y and z. */
export function at(x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  return new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, ry, rz)).setPosition(x, y, z);
}

const FAR = 8;                          // metres: farther from an edge than any wear reaches

/** How far each corner of a solid's triangles is from the four edges of its own face, so that wear can follow them. */
function edgesOf(kind, size, g) {
  if (g.attributes.edges) return (i) => { const e = g.attributes.edges; return [e.getX(i), e.getY(i), e.getZ(i), e.getW(i)]; };
  const uv = g.attributes.uv;
  if (kind === 'BoxGeometry' && Math.max(size.width, size.height, size.depth) > 0.1) {
    const { width: x, height: y, depth: z } = size, sides = [[z, y], [x, z], [x, y]];
    return (i) => { const [a, b] = sides[Math.floor(i / 12)], u = uv.getX(i), v = uv.getY(i); return [u * a, (1 - u) * a, v * b, (1 - v) * b]; };
  }
  if (kind === 'CylinderGeometry' && Math.max(size.radiusTop, size.radiusBottom) > 0.06) {
    const high = size.height, r = Math.min(size.radiusTop, size.radiusBottom), side = size.radialSegments * 6;
    return (i) => (i < side ? [FAR, FAR, uv.getY(i) * high, (1 - uv.getY(i)) * high] : [FAR, FAR, FAR, r * (1 - 2 * Math.hypot(uv.getX(i) - 0.5, uv.getY(i) - 0.5))]);
  }
  return () => [FAR, FAR, FAR, FAR];
}

export class Kit {
  constructor() { this.pos = []; this.nor = []; this.col = []; this.edge = []; this.paint = []; this.parts = []; this.rubbed = 0; this.grown = 1; }

  /** What is added from here on, up to the next call, is this part of the whole: a wreck may move or lose it. */
  part(name = '', info = null) { this.parts.push({ name, info, from: this.pos.length / 3 }); return this; }

  /** What `make` adds is trodden on or handled: its paint is worn in the middle too. */
  handled(make) { this.rubbed = 0.43; make(); this.rubbed = 0; return this; }

  /** What `make` adds is of cloth: fire only darkens it. */
  cloth(make) { this.rubbed = 0.7; make(); this.rubbed = 0; return this; }

  /** What `make` adds comes out k times as large, struck from the origin. */
  larger(k, make) { this.grown = k; make(); this.grown = 1; return this; }

  add(geometry, color, place = null) {
    const g = geometry.index ? geometry.toNonIndexed() : geometry;
    const c = new THREE.Color(color), p = g.attributes.position, n = g.attributes.normal;
    const edges = edgesOf(geometry.type, geometry.parameters, g), paint = color instanceof THREE.Color ? 1 : 0;       // steel, rubber and wood are given by name
    if (place) { m4.copy(place); n3.getNormalMatrix(m4); }
    for (let i = 0; i < p.count; i++) {
      v3.fromBufferAttribute(p, i); if (place) v3.applyMatrix4(m4); v3.multiplyScalar(this.grown); this.pos.push(v3.x, v3.y, v3.z);
      v3.fromBufferAttribute(n, i); if (place) v3.applyMatrix3(n3).normalize(); this.nor.push(v3.x, v3.y, v3.z);
      this.col.push(c.r, c.g, c.b); this.edge.push(...edges(i)); this.paint.push(paint, this.rubbed);
    }
    return this;
  }

  /** A solid made before, with the colours it has, put where `place` says. */
  merge(geometry, place) {
    const p = geometry.attributes.position, n = geometry.attributes.normal, c = geometry.attributes.color, w = geometry.attributes.grime;
    n3.getNormalMatrix(place);
    for (let i = 0; i < p.count; i++) {
      v3.fromBufferAttribute(p, i).applyMatrix4(place).multiplyScalar(this.grown); this.pos.push(v3.x, v3.y, v3.z);
      v3.fromBufferAttribute(n, i).applyMatrix3(n3).normalize(); this.nor.push(v3.x, v3.y, v3.z);
      this.col.push(c.getX(i), c.getY(i), c.getZ(i)); this.edge.push(FAR, FAR, FAR, FAR); this.paint.push(w ? w.getX(i) : 0, 0);
    }
    return this;
  }

  box(l, w, h, color, place) { return this.add(new THREE.BoxGeometry(l, w, h), color, place); }

  /** A cylinder lying along x, radius r0 behind and r1 in front. */
  rod(r0, r1, length, color, place, sides = 10) {
    return this.add(new THREE.CylinderGeometry(r1, r0, length, sides).rotateZ(-Math.PI / 2), color, place);
  }

  /** A cylinder standing on end, radius r0 below and r1 above. */
  post(r0, r1, height, color, place, sides = 10) {
    return this.add(new THREE.CylinderGeometry(r1, r0, height, sides).rotateX(Math.PI / 2), color, place);
  }

  /** The one mesh. Given the axes it is in (`group`, see weather.js), it can also get dirty: `low` is how much, 0 to 1. */
  geometry(group = null, low = 1) {
    const g = new THREE.BufferGeometry(), n = this.pos.length / 3;
    if (group !== null) {
      const edges = new Uint16Array(n * 4), grime = new Uint8Array(n * 4);
      for (let i = 0; i < n * 4; i++) edges[i] = Math.round(65535 * Math.min(1, Math.max(0, this.edge[i] / FAR)));
      for (let i = 0; i < n; i++) grime.set([255 * this.paint[i * 2], 85 * group, 255 * low, 255 * this.paint[i * 2 + 1]], i * 4);
      g.setAttribute('edges', new THREE.BufferAttribute(edges, 4, true));
      g.setAttribute('grime', new THREE.BufferAttribute(grime, 4, true));
    }
    g.userData.parts = this.parts.map((p, i) => ({ ...p, to: this.parts[i + 1]?.from ?? n }));
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(this.nor, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(this.col, 3));
    return g;
  }
}

/** A solid through rings of points, lowest first, each ring anticlockwise from above. */
export function loft(rings) {
  const pos = [], nor = [], edge = [], a = new THREE.Vector3(), b = new THREE.Vector3(), none = [FAR, FAR, FAR, FAR];
  const tri = (p, q, r, e = [none, none, none]) => {
    a.set(q[0] - p[0], q[1] - p[1], q[2] - p[2]); b.set(r[0] - p[0], r[1] - p[1], r[2] - p[2]);
    a.cross(b);
    if (a.lengthSq() < 1e-12) return;
    a.normalize();
    for (const v of [p, q, r]) { pos.push(...v); nor.push(a.x, a.y, a.z); }
    edge.push(...e[0], ...e[1], ...e[2]);
  };
  const n = rings[0].length, top = rings[rings.length - 1], low = rings[0];
  for (let k = 0; k + 1 < rings.length; k++) {
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, p = rings[k][i], q = rings[k][j], r = rings[k + 1][j], s = rings[k + 1][i];
      const far = (u, v) => Math.hypot(u[0] - v[0], u[1] - v[1], u[2] - v[2]), w = (far(p, q) + far(s, r)) / 2, h = (far(p, s) + far(q, r)) / 2;
      const [ep, eq, er, es] = [[0, w, 0, h], [w, 0, 0, h], [w, 0, h, 0], [0, w, h, 0]];
      tri(p, q, r, [ep, eq, er]); tri(p, r, s, [ep, er, es]);
    }
  }
  for (let i = 1; i + 1 < n; i++) { tri(top[0], top[i], top[i + 1]); tri(low[0], low[i + 1], low[i]); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('edges', new THREE.Float32BufferAttribute(edge, 4));
  return g;
}

/** A square picture made by `paint(x, y) -> [r, g, b, a?]`, 0 to 255. */
export function pixels(size, paint, { repeat = false, srgb = true } = {}) {
  const data = new Uint8Array(size * size * 4);
  for (let y = 0, o = 0; y < size; y++) {
    for (let x = 0; x < size; x++, o += 4) {
      const [r, g, b, a = 255] = paint(x, y);
      data[o] = Math.min(255, r); data[o + 1] = Math.min(255, g); data[o + 2] = Math.min(255, b); data[o + 3] = a;
    }
  }
  const t = new THREE.DataTexture(data, size, size);
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true; t.anisotropy = 8;
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.needsUpdate = true;
  return t;
}

/** Smooth noise from 0 to 1 that repeats every `period` cells (0: never). */
export function smooth(x, y, seed = 0, period = 0) {
  const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j;
  const wrap = (k) => (period ? ((k % period) + period) % period : k);
  const corner = (a, b) => {
    let h = Math.imul(wrap(a) + 374761, 668265263) ^ Math.imul(wrap(b) + seed * 7919 + 1274126, 2147483629);
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  };
  const s = u * u * (3 - 2 * u), t = v * v * (3 - 2 * v);
  const low = corner(i, j) * (1 - s) + corner(i + 1, j) * s, high = corner(i, j + 1) * (1 - s) + corner(i + 1, j + 1) * s;
  return low * (1 - t) + high * t;
}

/** A flat strip laid over the ground along a line of points, seen through everything. */
export class Ribbon {
  constructor(count, color, opacity = 0.8) {
    this.count = count;
    const g = new THREE.BufferGeometry(), index = [];
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 6), 3));
    for (let i = 0; i + 1 < count; i++) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
    g.setIndex(index);
    this.mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({
      color, transparent: true, opacity, depthTest: false, depthWrite: false, side: THREE.DoubleSide, fog: false }));
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 5;
  }

  /** `point(i)` gives [x, y, z]. A closed line's last point is its first. */
  lay(point, width, closed = false) {
    const a = this.mesh.geometry.attributes.position, n = this.count;
    let q = closed ? point(n - 2) : point(0), p = point(0);
    for (let i = 0; i < n; i++) {
      const r = i + 1 < n ? point(i + 1) : closed ? point(1) : p;
      const dx = r[0] - q[0], dy = r[1] - q[1], s = width / 2 / (Math.hypot(dx, dy) || 1);
      a.setXYZ(i * 2, p[0] - dy * s, p[1] + dx * s, p[2]);
      a.setXYZ(i * 2 + 1, p[0] + dy * s, p[1] - dx * s, p[2]);
      q = p; p = r;
    }
    a.needsUpdate = true;
  }
}
