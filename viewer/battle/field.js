// The battlefield from arena.json: ground, woods, houses, the hill and the
// start zones, with sun, sky and haze. Also what machines leave behind them on
// the ground: ruts and fallen trees. Those are for looks only.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, Ribbon, at, loft, pixels, smooth } from './shapes.js';
import { noise } from './replay.js';

export const HAZE = '#c3c6b8';
const SUN = new THREE.Vector3(-0.55, -0.62, 0.62).normalize();     // where the light comes from
const FALL_S = 1.3, LEAVES = ['#3c5227', '#47602c', '#33491f', '#5a6a2c', '#6d6a2a'], NEEDLES = ['#26402a', '#2d4a2f', '#213a27'];
const srgb = (c) => { const v = new THREE.Color(c).getRGB({}, THREE.SRGBColorSpace); return new THREE.Vector3(v.r, v.g, v.b); };

export class Field {
  constructor(scene, arena, ground, colors) {
    Object.assign(this, { scene, arena, ground, colors });
    scene.fog = new THREE.FogExp2(HAZE, 0.00068);
    this._sky(); this._light(); this._land(); this._trees(); this._houses(); this._lines();
    this.ruts = new Map();
    this.view = 'both';                 // whose eyes: 'a', 'b' or both (contracts 9.3)
  }

  // ---- light and air ---------------------------------------------------------
  _sky() {
    const mat = new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { low: { value: srgb(HAZE) }, high: { value: srgb('#7d9bb0') }, sun: { value: SUN } },
      vertexShader: 'varying vec3 d; void main() { d = position; gl_Position = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.0); gl_Position.z = gl_Position.w * 0.99999; }',
      fragmentShader: `varying vec3 d; uniform vec3 low, high, sun;
        void main() { vec3 n = normalize(d); float h = clamp(n.z, 0.0, 1.0);
          vec3 c = mix(low, high, pow(h, 0.55)); float s = max(dot(n, sun), 0.0);
          c += vec3(0.30, 0.22, 0.10) * pow(s, 8.0) * 0.6 + vec3(1.0, 0.9, 0.7) * pow(s, 700.0);
          gl_FragColor = vec4(c, 1.0); }`,
    });
    const dome = new THREE.Mesh(new THREE.IcosahedronGeometry(100, 3), mat);
    dome.frustumCulled = false; dome.renderOrder = -10;
    this.scene.add(dome);
  }

  _light() {
    this.scene.add(new THREE.HemisphereLight('#cfdcea', '#7d7552', 1.9));
    this.sun = new THREE.DirectionalLight('#ffe9c4', 3.1);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.bias = -0.0004; this.sun.shadow.normalBias = 0.05;
    this.scene.add(this.sun, this.sun.target);
  }

  /** Keep the shadows where the camera looks: sharp close by, wide from afar. */
  aim(target, distance) {
    const reach = Math.min(620, Math.max(28, distance * 0.95)), cam = this.sun.shadow.camera;
    if (Math.abs(reach - (this.reach || 0)) > this.reach * 0.08 || !this.reach) {
      this.reach = reach;
      cam.left = cam.bottom = -reach; cam.right = cam.top = reach; cam.near = 10; cam.far = 1800;
      cam.updateProjectionMatrix();
      this.sun.shadow.normalBias = reach * 0.0012;
      this.sun.shadow.bias = -Math.min(0.0004, reach * 1.2e-6);      // 6 cm close by, or shadows would start beside the boots
    }
    // Whole steps of the shadow picture, or its edges would crawl as the camera moves.
    const step = this.reach / 64, snap = (v) => Math.round(v / step) * step;
    this.sun.target.position.set(snap(target.x), snap(target.y), snap(target.z));
    this.sun.position.copy(this.sun.target.position).addScaledVector(SUN, 900);
  }

  // ---- ground -----------------------------------------------------------------
  _land() {
    const { arena, ground } = this, size = arena.size, step = arena.cell / 2;
    const lines = [-1600, -1000, -600, -350, -200, -110, -55, -24, -8];
    const axis = [...lines];
    for (let v = 0; v <= size + 1e-6; v += step) axis.push(v);
    axis.push(...lines.map((v) => size - v).reverse());
    const n = axis.length, pos = new Float32Array(n * n * 3), nor = new Float32Array(n * n * 3), uv = new Float32Array(n * n * 2), index = [];
    for (let j = 0, o = 0; j < n; j++) {
      for (let i = 0; i < n; i++, o++) {
        const x = axis[i], y = axis[j];
        pos.set([x, y, ground.height(x, y)], o * 3);
        nor.set(ground.normal(x, y, arena.cell * 0.75), o * 3);
        uv.set([x / size, y / size], o * 2);
        if (i + 1 < n && j + 1 < n) index.push(o, o + 1, o + n + 1, o, o + n + 1, o + n);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    g.setIndex(index);
    const map = this._landPicture();
    map.wrapS = map.wrapT = THREE.MirroredRepeatWrapping;
    const mat = new THREE.MeshStandardMaterial({ map, roughness: 1, metalness: 0 });
    const grain = pixels(256, (x, y) => {
      const v = 128 + (smooth(x / 4, y / 4, 1, 64) - 0.5) * 90 + (smooth(x / 1.6, y / 1.6, 2, 160) - 0.5) * 90 + (smooth(x / 16, y / 16, 3, 16) - 0.5) * 50;
      return [v, v, v];
    }, { repeat: true, srgb: false });
    mat.onBeforeCompile = (shader) => {        // close-up texture over the picture of the whole field
      shader.uniforms.grain = { value: grain };
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform sampler2D grain;')
        .replace('#include <map_fragment>', `#include <map_fragment>
          float fine = texture2D(grain, vMapUv * ${(size / 9).toFixed(1)}).r * texture2D(grain, vMapUv.yx * ${(size / 41).toFixed(1)}).r * 4.0;
          diffuseColor.rgb *= mix(1.0, fine, 0.42);`);
    };
    this.land = new THREE.Mesh(g, mat);
    this.land.receiveShadow = true;
    this.scene.add(this.land);
  }

  /** Meadow, fields in strips, the floor of the woods and the worn hill, one metre to a pixel. */
  _landPicture() {
    const { arena, ground } = this, size = arena.size, n = 1024, k = size / n, seed = arena.seed % 100000;
    const turn = noise(seed, 1) * Math.PI, c = Math.cos(turn), s = Math.sin(turn);
    const kinds = [[158, 141, 84], [112, 90, 62], [134, 136, 74], [96, 112, 56]], hill = arena.hill;
    const coast = arena.sea ? this._coast(arena.sea.level) : null;
    return pixels(n, (px, py) => {
      const x = (px + 0.5) * k, y = (py + 0.5) * k;
      const wide = smooth(x / 90, y / 90, seed), mid = smooth(x / 22, y / 22, seed + 1), fine = smooth(x / 5, y / 5, seed + 2);
      let r = 92 + wide * 34 + mid * 16, g = 104 + wide * 18 + mid * 14, b = 56 + wide * 12 + mid * 6;
      const u = x * c + y * s, w = y * c - x * s, col = Math.floor(u / 145), row = Math.floor(w / 92 + noise(col, seed) * 3);
      const lot = noise(col * 131 + row, seed + 5), up = Math.hypot(x - hill.x, y - hill.y) - hill.r;
      if (lot < 0.5 && up > 45) {
        const kind = kinds[Math.floor(lot * 8)], eu = u / 145 - col, ew = w / 92 + noise(col, seed) * 3 - row;
        const edge = Math.min(eu * 145, (1 - eu) * 145, ew * 92, (1 - ew) * 92) + (mid - 0.5) * 3;
        const furrow = 1 + 0.07 * Math.sin((lot < 0.25 ? w : u) * 2.1), a = Math.min(1, Math.max(0, edge / 2.5)) * Math.min(1, (up - 45) / 25) * 0.8;
        r += (kind[0] * furrow - r) * a; g += (kind[1] * furrow - g) * a; b += (kind[2] * furrow - b) * a;
        if (edge > -1 && edge < 1.6) { r *= 0.84; g *= 0.88; b *= 0.84; }
      }
      for (const wood of arena.woods) {
        const inside = wood.r + (mid - 0.5) * 14 - Math.hypot(x - wood.x, y - wood.y);
        if (inside > -4) { const a = Math.min(1, (inside + 4) / 9) * 0.85; r += (66 + fine * 26 - r) * a; g += (64 + fine * 20 - g) * a; b += (38 + fine * 12 - b) * a; }
      }
      const steep = 1 - ground.normal(x, y, 4)[2];
      const bare = Math.min(0.7, Math.max(0, steep * 14 - 0.35 + (fine - 0.5) * 0.4));
      r += (138 - r) * bare; g += (122 - g) * bare; b += (88 - b) * bare;
      if (coast) {                    // a beach: pale dry sand, dark where the waves reach, and a bed that turns green
        const up_ = ground.height(x, y) - arena.sea.level, off = Math.max((up_ - 0.9 - (mid - 0.35) * 1.6 - fine * 0.4) / 0.5, (coast(x, y) - 34 - (mid - 0.5) * 44 - fine * 8) / 7), a = 1 - Math.min(1, Math.max(0, off));
        const wet = Math.min(1, Math.max(0, (0.42 + (mid - 0.5) * 0.25 - up_) / 0.22)), deep = Math.min(1, Math.max(0, -up_ / 2.5)), sand = [178 - 56 * wet - 40 * deep, 159 - 53 * wet - 8 * deep, 117 - 39 * wet + 4 * deep];
        r += (sand[0] - r) * a; g += (sand[1] - g) * a; b += (sand[2] - b) * a;
      }
      const v = 0.92 + fine * 0.16;
      return [r * v, g * v, b * v];
    });
  }

  /** How far any place is from the sea, in metres, near enough for a beach. */
  _coast(level) {
    const { cell, n, h } = this.ground, far = Float32Array.from(h, (v) => (v < level ? 0 : 1e6)), near = (o, p, d) => { if (far[p] + d < far[o]) far[o] = far[p] + d; };
    for (const s of [1, -1]) for (let k = 0; k < n * n; k++) {
      const o = s > 0 ? k : n * n - 1 - k, i = o % n, j = (o - i) / n, back = s > 0 ? j > 0 : j < n - 1, left = s > 0 ? i > 0 : i < n - 1, right = s > 0 ? i < n - 1 : i > 0;
      if (left) near(o, o - s, cell); if (back) { near(o, o - s * n, cell); if (left) near(o, o - s * (n + 1), cell * 1.414); if (right) near(o, o - s * (n - 1), cell * 1.414); }
    }
    return (x, y) => { const u = Math.min(n - 1.001, x / cell), v = Math.min(n - 1.001, y / cell), i = Math.floor(u), j = Math.floor(v), o = j * n + i, a = u - i, b = v - j; return (far[o] * (1 - a) + far[o + 1] * a) * (1 - b) + (far[o + n] * (1 - a) + far[o + n + 1] * a) * b; };
  }

  // ---- woods ------------------------------------------------------------------
  _trees() {
    const broad = new Kit().post(0.028, 0.018, 0.5, '#5b4630', at(0, 0, 0.23), 6), pine = new Kit().post(0.024, 0.01, 0.9, '#54402c', at(0, 0, 0.42), 6);
    const ball = (r, x, y, z, shade) => {        // white here: each tree brings its own green
      const g = new THREE.IcosahedronGeometry(r, 1), p = g.attributes.position;
      for (let i = 0; i < p.count; i++) {
        const k = 0.84 + noise(Math.round(p.getX(i) * 997 / r), Math.round((p.getY(i) + p.getZ(i) * 3) * 991 / r)) * 0.3;
        p.setXYZ(i, p.getX(i) * k, p.getY(i) * k, p.getZ(i) * k);
      }
      g.computeVertexNormals();
      broad.add(g, shade, at(x, y, z));
    };
    ball(0.24, 0, 0, 0.7, '#ffffff'); ball(0.17, 0.14, 0.06, 0.52, '#d8d8d8'); ball(0.17, -0.12, 0.09, 0.56, '#e6e6e6'); ball(0.15, -0.02, -0.15, 0.5, '#cccccc');
    for (const [r, z, h, shade] of [[0.2, 0.3, 0.32, '#c8c8c8'], [0.16, 0.5, 0.3, '#e0e0e0'], [0.11, 0.7, 0.32, '#ffffff']]) pine.post(r, 0.005, h, shade, at(0, 0, z + 0.06), 7);
    const groups = [[], []];
    this.trees = this.arena.trees.map(([x, y, h], i) => {
      const wood = this.arena.woods.findIndex((w) => Math.hypot(w.x - x, w.y - y) <= w.r + 5);
      const kind = noise(wood + 3, this.arena.seed) < 0.45 ? +(noise(i, 1) < 0.8) : +(noise(i, 1) < 0.12);
      const tree = { x, y, z: this.ground.height(x, y) - 0.1, h, i, kind, slot: groups[kind].length, turn: noise(i, 2) * 6.28, wide: 0.85 + noise(i, 3) * 0.4, fall: null, shown: -1 };
      groups[kind].push(tree);
      return tree;
    });
    const leaf = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: true });
    this.treeMesh = [broad, pine].map((kit, k) => {
      const m = new THREE.InstancedMesh(kit.geometry(), leaf, Math.max(1, groups[k].length));
      m.count = groups[k].length; m.castShadow = m.receiveShadow = true; m.frustumCulled = false;
      const color = new THREE.Color(), set = k ? NEEDLES : LEAVES;
      for (const tree of groups[k]) {
        this._stand(m, tree, 0);
        m.setColorAt(tree.slot, color.set(set[Math.floor(noise(tree.i, 4) * set.length)]).multiplyScalar(1.5 + noise(tree.i, 5) * 0.7));
      }
      this.scene.add(m);
      return m;
    });
    this.grid = new Map();
    for (const tree of this.trees) {
      const key = (tree.x >> 3) * 4096 + (tree.y >> 3);
      if (!this.grid.has(key)) this.grid.set(key, []);
      this.grid.get(key).push(tree);
    }
    this.falling = [];
  }

  _stand(mesh, tree, down) {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), lean = new THREE.Quaternion();
    q.setFromAxisAngle(new THREE.Vector3(0, 0, 1), tree.turn);
    if (down) {
      const a = tree.fall.angle;
      lean.setFromAxisAngle(new THREE.Vector3(-Math.sin(a), Math.cos(a), 0), down * down * 1.5);
      q.premultiply(lean);
    }
    m.compose(new THREE.Vector3(tree.x, tree.y, tree.z), q, new THREE.Vector3(tree.h * tree.wide, tree.h * tree.wide, tree.h * (down ? 1 - down * 0.25 : 1)));
    mesh.setMatrixAt(tree.slot, m);
    mesh.instanceMatrix.needsUpdate = true;
    tree.shown = down;
  }

  /** New frames are here: which trees went down in them, and the ruts so far. */
  addFrames(replay, from) {
    // Frame by frame, not machine by machine: the first to reach a tree fells it,
    // however many rounds arrive at once.
    const drivers = [...replay.units.values()].filter((u) => u.gauge);
    for (let n = from; n < replay.times.length; n++) {
      for (const u of drivers) {
        if (n >= u.count) continue;
        const f = u.frames, L = u.spec.hull.length / 2 + 0.3, W = u.gauge / 2 + u.spec.tracks.width / 2 + 0.3, o = n * 9, x = f[o], y = f[o + 1], w = f[o + 3], qx = f[o + 4], qy = f[o + 5], qz = f[o + 6];
        if (n && Math.abs(x - f[o - 9]) + Math.abs(y - f[o - 8]) < 0.02) continue;
        const heading = Math.atan2(2 * (qx * qy + w * qz), 1 - 2 * (qy * qy + qz * qz)), c = Math.cos(heading), s = Math.sin(heading);
        for (let i = (x - 6) >> 3; i <= (x + 6) >> 3; i++) {
          for (let j = (y - 6) >> 3; j <= (y + 6) >> 3; j++) {
            for (const tree of this.grid.get(i * 4096 + j) || []) {
              if (tree.fall) continue;
              const dx = tree.x - x, dy = tree.y - y, a = dx * c + dy * s, b = dy * c - dx * s;
              if (Math.abs(a) > L || Math.abs(b) > W) continue;
              const back = n && (x - f[o - 9]) * c + (y - f[o - 8]) * s < 0 ? Math.PI : 0;
              tree.fall = { by: u.id, t: n ? replay.times[n] : -9, angle: heading + back + (b / W) * 0.6 * (back ? -1 : 1) };
              this.falling.push(tree);
            }
          }
        }
      }
    }
    for (const u of drivers) this._rut(replay, u);
  }

  /** Two strips a machine's tracks have pressed into the ground, up to any frame. */
  _rut(replay, u) {
    const f = u.frames, w = u.spec.tracks.width * 0.46, out = u.gauge / 2, pos = [], index = [], upTo = new Uint32Array(u.count);
    let px = 0, py = 0, rows = 0;
    // Nothing is pressed into the air over a trench, and what is on the bed of the sea would show on top of the water.
    const { ground } = this, wet = this.arena?.sea, sea = wet ? wet.level + 0.03 : -Infinity;
    const dug = ground.trenches?.length || wet ? (x, y) => ground.height(x, y) < sea || (!!ground.trenches?.length && ground.floor(x, y) < ground.height(x, y) - 0.05) : null;
    const segs = [];            // the time of each stretch: twelve indices
    const row = (o) => {
      const qz = f[o + 6], qw = f[o + 3], qx = f[o + 4], qy = f[o + 5], h = Math.atan2(2 * (qx * qy + qw * qz), 1 - 2 * (qy * qy + qz * qz));
      const c = Math.cos(h), s = Math.sin(h);
      for (const d of [out + w, out - w, -out + w, -out - w]) { const x = f[o] - s * d, y = f[o + 1] + c * d; pos.push(x, y, this.ground.height(x, y) + 0.05); }
      px = f[o]; py = f[o + 1]; rows += 1;
    };
    for (let n = 0; n < u.count; n++) {
      const o = n * 9;
      if (!n) row(o);
      else if (Math.hypot(f[o] - px, f[o + 1] - py) > 1.2) {
        const a = (rows - 1) * 4, b = a + 4;
        row(o);
        for (const s of [0, 2]) {
          const p = a + s, q = b + s, over = dug && [p, p + 1, q, q + 1].flatMap((k, i, all) => all.slice(i).map((m) => [(pos[k * 3] + pos[m * 3]) / 2, (pos[k * 3 + 1] + pos[m * 3 + 1]) / 2])).some(([x, y]) => dug(x, y));
          if (over) index.push(p, p, p, p, p, p); else index.push(p, p + 1, q, p + 1, q + 1, q);
        }
        segs.push(replay.times[n]);
      }
      upTo[n] = index.length;
    }
    let rut = this.ruts.get(u.id);
    if (!rut) {
      this.rutPaint ||= new THREE.MeshStandardMaterial({ color: '#4b3e2a', roughness: 1, transparent: true, opacity: 0.5, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4, side: THREE.DoubleSide });
      rut = { mesh: new THREE.Mesh(new THREE.BufferGeometry(), this.rutPaint) };
      rut.mesh.receiveShadow = true; rut.mesh.frustumCulled = false;
      this.scene.add(rut.mesh); this.ruts.set(u.id, rut);
    }
    rut.mesh.geometry.dispose();
    rut.unit = u.id; rut.index = index; rut.times = segs;
    const g = rut.mesh.geometry = new THREE.BufferGeometry(), nor = new Float32Array(pos.length);
    for (let i = 2; i < nor.length; i += 3) nor[i] = 1;
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    rut.upTo = upTo; rut.geometry = g;
    this._seen(rut, replay);
  }

  /** The strips a view saw laid: a stretch laid while its machine was not drawn is left out. */
  _seen(rut, replay) {
    const open = (this.view !== 'a' && this.view !== 'b') || replay.units.get(rut.unit).side === this.view;
    rut.geometry.setIndex(open ? rut.index : rut.index.map((v, i) => (replay.shown(this.view, rut.unit, rut.times[Math.floor(i / 12)]) ? v : 0)));
  }

  /** Another view: lay the ruts again. */
  setView(view, replay) {
    this.view = view;
    for (const rut of this.ruts.values()) this._seen(rut, replay);
  }

  // ---- houses -----------------------------------------------------------------
  _houses() {
    const walls = ['#cbbd9c', '#b9a98a', '#a9634b', '#d2c8ae'], roofs = ['#6e3f30', '#54483d', '#7a4a34', '#4d4b48'];
    this.arena.houses.forEach((h, i) => {
      const kit = new Kit(), wall = new THREE.Color(walls[Math.floor(noise(i, 11 + this.arena.seed) * 4)]), roof = roofs[Math.floor(noise(i, 12 + this.arena.seed) * 4)];
      const eaves = h.h * 0.62, W = h.w / 2, D = h.d / 2, low = -3;
      kit.box(h.w, h.d, eaves - low, wall, at(0, 0, (eaves + low) / 2));
      kit.box(h.w + 0.1, h.d + 0.1, 3.5, '#7d7768', at(0, 0, -1.25));                                     // footing
      kit.add(loft([[[-W, -D, eaves], [W, -D, eaves], [W, D, eaves], [-W, D, eaves]], [[-W, 0, h.h], [W, 0, h.h], [W, 0.01, h.h], [-W, 0.01, h.h]]]), wall.clone().multiplyScalar(0.94));
      const slope = Math.hypot(D, h.h - eaves), lean = Math.atan2(h.h - eaves, D);
      for (const s of [1, -1]) kit.box(h.w + 0.8, slope + 0.5, 0.16, roof, at(0, s * D * 0.53, eaves + (h.h - eaves) * 0.5 + 0.02, s * -lean));
      kit.box(0.7, 0.7, 1.5, '#8a5644', at(W * 0.55, D * 0.15, h.h + 0.2));
      const count = Math.max(2, Math.round(h.w / 3.4));
      for (const s of [1, -1]) {
        for (let k = 0; k < count; k++) {
          const x = -W + h.w * (k + 0.5) / count, door = s > 0 && k === count >> 1;
          kit.box(door ? 1.1 : 0.9, 0.12, door ? 2.1 : 1.1, door ? '#4a3524' : '#2b3034', at(x, s * D, door ? 1.4 : 1.95));
          if (!door) for (const e of [1, -1]) kit.box(0.35, 0.1, 1.15, '#5d6b4c', at(x + e * 0.66, s * (D + 0.05), 1.95));
        }
        kit.box(0.12, 0.9, 1.1, '#2b3034', at(s * W, 0, eaves + 0.3));
      }
      const m = new THREE.Mesh(kit.geometry(), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }));
      m.position.set(h.x, h.y, this.ground.height(h.x, h.y)); m.rotation.z = h.heading;
      m.castShadow = m.receiveShadow = true;
      this.scene.add(m);
    });
  }

  // ---- lines on the ground -------------------------------------------------------
  _lines() {
    const water = this.arena.sea ? this.arena.sea.level : -Infinity, over = (x, y, up = 0.35) => [x, y, Math.max(water, this.ground.height(x, y)) + up], { hill, zones, size } = this.arena;
    const seen = (ribbon) => { ribbon.mesh.material.depthTest = true; this.scene.add(ribbon.mesh); return ribbon; };
    this.hillRing = seen(new Ribbon(129, '#f4eedb', 0.75));
    this.hillRing.lay((i) => { const a = i / 128 * Math.PI * 2; return over(hill.x + hill.r * Math.cos(a), hill.y + hill.r * Math.sin(a)); }, 1.4, true);
    for (const side of ['a', 'b']) {
      const x = zones[side].find((v) => v > 0 && v < size);
      if (x !== undefined) seen(new Ribbon(200, this.colors[side], 0.45)).lay((i) => over(x, size * i / 199), 1.6);
    }
  }

  update(t, replay, camera) {
    for (const tree of this.falling) {
      const down = replay.shown(this.view, tree.fall.by, tree.fall.t) ? Math.min(1, Math.max(0, (t - tree.fall.t) / FALL_S)) : 0;
      if (down !== tree.shown) this._stand(this.treeMesh[tree.kind], tree, down);
    }
    const n = replay.frameAt(t);
    for (const rut of this.ruts.values()) rut.mesh.geometry.setDrawRange(0, rut.upTo[Math.min(n, rut.upTo.length - 1)] || 0);
    const { side } = replay.hillAt(t);
    this.hillRing.mesh.material.color.set(side ? this.colors[side] : '#f4eedb');
    this.hillRing.mesh.material.opacity = side ? 0.95 : 0.6;
  }
}
