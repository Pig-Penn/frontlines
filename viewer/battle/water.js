// The sea of a battlefield with a coast, and what happens on it: waves, shallows, surf, the wash of boats, the tracks of
// torpedoes, splashes, and what a sinking boat leaves. For looks only. Everything follows from the time given, so it runs backwards.
//
//   if (arena.sea) sea = new Sea(scene, arena, ground);      // arena.sea.level: metres. Water is wherever ground.height(x, y) is lower
//   sea.boats = [...];  sea.torpedoes = [...];  sea.splash({...});
//   sea.update(t, camera);                                   // for every picture, after the boats, whose holds it keeps dry
//
// sea.boats, one for each boat:
//   at       (time) => [x, y, heading], or null when it is not to be seen (not there yet, or hidden from this view); asked for times past too
//   size     BOATS[kind] of boats.js; length and width are used, and `hold`, which is kept dry
//   model    its Boat3D, already updated for this picture; needed for the hold only
//   sunk     the time it began to go down, or null: bubbles, oil and debris       seed   a number of its own (its place in the list if left out)
// sea.torpedoes, one for each that was ever launched:
//   at       (time) => [x, y, heading], or null before its launch, after its end, and where it is not to be seen
//   end      the time it ended, or null: its track stays for half a minute after that
// sea.splash({ t, pos: [x, y], what, calibre, seed, seen })  something falls into the water at t; in any order; sea.dry() forgets them all
//   what     'shell' (the default), 'bomb', 'torpedo' (one that hits), 'bullet'       calibre   of a shell, mm
//   seen     (time) => boolean, if a view may not show it
//
// sea.sway(boat, t)    { list, trim, up }: how it rocks, heels in a turn and lifts its bow. Radians as in the state of a Boat3D, to be
//                      ADDED to its list and trim; `up` in metres, to be added to pos z. The rules know nothing of it. Aground it lies still.
// sea.sinking(boat, t) { list, trim, low, done }: a way to go down to the sea bed from `sunk` on, for the state of a Boat3D; done from 0 to 1.
// sea.level, sea.depth(x, y): metres of water, less than 0 on land.   sea.height(x, y, t): the surface with its waves.
//
// Cost: one large mesh drawn once, and one more each for wash, foam, bow waves, spray and debris, whatever the number of boats.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, pixels, smooth } from './shapes.js';
import { noise } from './replay.js';

export const HAZE = '#c3c6b8';
const G = 9.81, SUN = new THREE.Vector3(-0.55, -0.62, 0.62).normalize(), HIGH = '#7d9bb0';       // as in field.js
/** Waves: the way they run (radians), length and height in metres. Shorter ones are only painted. */
const WAVES = [[0.5, 11, 0.05], [1.25, 6.7, 0.032], [-0.35, 4.3, 0.02], [2.1, 2.9, 0.011]].map(([a, long, high]) => { const k = 2 * Math.PI / long; return [Math.cos(a) * k, Math.sin(a) * k, high, Math.sqrt(G * k)]; });
const ROWS = 60, EVERY = 0.4, TRACK_ROWS = 60, TRACK_EVERY = 0.5;      // how long wash and tracks are remembered: rows, seconds between them
const MOST_BOATS = 24, MOST_TRACKS = 24, MOST_HOLDS = 8, MOST_SPLASHES = 260, MOST_FOAM = 320, DROPS = 72, FLOTSAM = 11;
const LASTS = { shell: 9, bomb: 14, torpedo: 14, bullet: 3 }, LONGEST = 14;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), step = (a, b, v) => { const u = clamp((v - a) / (b - a), 0, 1); return u * u * (3 - 2 * u); };
const srgb = (c) => { const v = new THREE.Color(c).getRGB({}, THREE.SRGBColorSpace); return new THREE.Vector3(v.r, v.g, v.b); };
const turned = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/** What all shaders of the sea share: the bed, the waves, the haze, and the holds that stay dry. Colours are those of the screen, as in the sky. */
const COMMON = `
  uniform float t, level, density; uniform vec3 haze, sun; uniform vec2 bedAt; uniform sampler2D bed, ripple;
  uniform vec4 waves[${WAVES.length}];
  const mat2 ACROSS = mat2(0.829, 0.559, -0.559, 0.829);          // turned, or the squares of the ripples would line up with the field
  float depthAt(vec2 p) { return -texture2D(bed, p * bedAt.x + bedAt.y).r; }
  float calm(float deep) { return clamp(deep * 0.55 + 0.25, 0.0, 1.0); }
  float waveAt(vec2 p) { float h = 0.0; for (int i = 0; i < ${WAVES.length}; i++) h += waves[i].z * sin(dot(waves[i].xy, p) - waves[i].w * t); return h; }
  vec2 slopeAt(vec2 p) { vec2 s = vec2(0.0); for (int i = 0; i < ${WAVES.length}; i++) s += waves[i].xy * waves[i].z * cos(dot(waves[i].xy, p) - waves[i].w * t); return s; }
  float fogAt(float far) { return 1.0 - exp(-density * density * far * far); }`;
const HOLDS = `
  uniform mat4 holds[${MOST_HOLDS}]; uniform int held;
  bool inHold(vec3 p) { for (int i = 0; i < ${MOST_HOLDS}; i++) { if (i >= held) break; vec3 q = abs((holds[i] * vec4(p, 1.0)).xyz); if (max(q.x, max(q.y, q.z)) < 1.0) return true; } return false; }`;

export class Sea {
  constructor(scene, arena, ground) {
    Object.assign(this, { scene, ground, level: arena.sea.level, boats: [], torpedoes: [], splashes: [], sorted: true });
    this.root = new THREE.Group(); this.root.name = 'sea'; scene.add(this.root);
    this.shared = {
      t: { value: 0 }, level: { value: this.level }, density: { value: 0 }, haze: { value: srgb(HAZE) }, sun: { value: SUN }, bed: { value: this._bed() }, ripple: { value: ripples() },
      bedAt: { value: new THREE.Vector2(1 / (ground.cell * ground.n), 0.5 / ground.n) }, waves: { value: WAVES.map((w) => new THREE.Vector4(...w)) },
      holds: { value: Array.from({ length: MOST_HOLDS }, () => new THREE.Matrix4()) }, held: { value: 0 },
    };
    this._surface(); this._wash(); this._foam(); this._bows(); this._spray(); this._flotsam();
  }

  /** How high the ground is above the level, one point to a point of the field; it goes on beyond the edge as `ground` does. */
  _bed() {
    const { h, n } = this.ground, data = new Uint16Array(n * n);
    for (let i = 0; i < data.length; i++) data[i] = THREE.DataUtils.toHalfFloat(h[i] - this.level);
    const map = new THREE.DataTexture(data, n, n, THREE.RedFormat, THREE.HalfFloatType);
    map.magFilter = map.minFilter = THREE.LinearFilter; map.needsUpdate = true;
    return map;
  }

  // ---- what others may ask -------------------------------------------------------------

  depth(x, y) { return this.level - this.ground.height(x, y); }

  height(x, y, t) {
    let h = 0; for (const [kx, ky, high, w] of WAVES) h += high * Math.sin(kx * x + ky * y - w * t);
    return this.level + h * clamp(this.depth(x, y) * 0.55 + 0.25, 0, 1);
  }

  /** How fast a boat goes ahead, m/s, and turns, radians a second to the left, over the second about t. */
  _going(boat, t) {
    const now = boat.at(t);
    if (!now) return null;
    const a = boat.at(t - 0.6) || now, b = boat.at(t + 0.6) || now, s = (a === now ? 0 : 0.6) + (b === now ? 0 : 0.6);
    if (!s) return { now, ahead: 0, turn: 0 };
    return { now, ahead: ((b[0] - a[0]) * Math.cos(now[2]) + (b[1] - a[1]) * Math.sin(now[2])) / s, turn: turned(b[2] - a[2]) / s };
  }

  sway(boat, t) {
    const go = this._going(boat, t), still = { list: 0, trim: 0, up: 0 };
    if (!go) return still;
    const { now: [x, y, heading], ahead, turn } = go, { length, width, draught } = boat.size, seed = (boat.seed ?? this.boats.indexOf(boat)) * 2.4 + 1;
    const free = step(0.02, 0.45, this.depth(x, y) - draught), c = Math.cos(heading), s = Math.sin(heading), at_ = (a, b) => this.height(x + a * c - b * s, y + a * s + b * c, t) - this.level;
    // The waves under it, felt less by a long boat, and its own slow roll.
    const l = length * 0.3, w = width * 0.5, bow = at_(l, 0), stern = at_(-l, 0), left = at_(0, w), right = at_(0, -w), roll = 0.016 * Math.sin(t * 1.55 + seed) * (0.6 + 0.4 * Math.sin(t * 0.23 + seed * 3)) + 0.006 * Math.sin(t * 2.6 + seed * 2);
    // A fast light boat rides on the water: bow up, and it leans into a turn. A slow one leans out of it.
    const rides = step(0.5, 0.95, Math.abs(ahead) / Math.sqrt(G * length)), pull = clamp(ahead * turn / G, -0.35, 0.35);
    return {
      list: free * ((left - right) / width * 0.35 + roll + pull * (0.75 * (1 - rides) - 0.7 * rides)),
      trim: free * (-(bow - stern) / length * 0.9 + 0.004 * Math.sin(t * 1.1 + seed) - 0.055 * rides * (1 + 0.12 * Math.sin(t * 3.1 + seed)) - 0.012 * step(1, 5, ahead) * (1 - rides)),
      up: free * ((bow + stern) * 0.35 + 0.16 * rides),
    };
  }

  sinking(boat, t) {
    const since = boat.sunk === null || boat.sunk === undefined ? -1 : t - boat.sunk, now = since > 0 && (boat.at(t) || boat.at(boat.sunk));
    if (!now) return { list: 0, trim: 0, low: 0, done: 0 };
    const seed = (boat.seed ?? this.boats.indexOf(boat)) + 3, way = noise(seed, 1) < 0.5 ? -1 : 1, ends = noise(seed, 2) < 0.6 ? 1 : -1, { length, draught } = boat.size, room = Math.max(0, this.depth(now[0], now[1]) - draught);
    const over = step(0, 14, since), under = step(4, 26, since), rest = step(20, 30, since);                    // it leans, goes down by one end, and settles
    const trim = ends * Math.min(0.3, room / length * 1.6) * over * (1 - 0.75 * rest);
    return { list: way * (0.42 * over - 0.2 * rest), trim, low: Math.max(0, room - Math.abs(Math.sin(trim)) * length * 0.3 * under) * under, done: clamp(since / 30, 0, 1) };
  }

  splash(event) {
    const { t, pos, what = 'shell', calibre = 75, seed = this.splashes.length, seen = null } = event;
    // How high the water goes, in metres.
    const size = what === 'bullet' ? 0.75 : what === 'bomb' ? 24 : what === 'torpedo' ? 27 : 1.2 + calibre * 0.105;
    const last = this.splashes[this.splashes.length - 1];
    if (last && last.t > t) this.sorted = false;
    this.splashes.push({ t, x: pos[0], y: pos[1], what: LASTS[what] ? what : 'shell', size, seed, seen });
  }

  dry() { this.splashes = []; this.sorted = true; }

  // ---- the surface ---------------------------------------------------------------------

  _material(more) {
    const { uniforms = {}, ...rest } = more;
    return new THREE.ShaderMaterial({ transparent: true, depthWrite: false, ...rest, uniforms: { ...uniforms, ...this.shared } });
  }

  /** One mesh round the place looked at: fine there, wider and wider out to the horizon. */
  _surface() {
    const half = 88, n = 2 * half + 1, pos = new Float32Array(n * n * 3), index = [];
    for (let j = 0, o = 0; j < n; j++) for (let i = 0; i < n; i++, o++) {
      pos.set([(i - half) / half, (j - half) / half, 0], o * 3);
      if (i + 1 < n && j + 1 < n) index.push(o, o + 1, o + n + 1, o, o + n + 1, o + n);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(index);
    this.middle = { value: new THREE.Vector2() };
    const material = this._material({
      lights: true,
      uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.lights), middle: this.middle, high: { value: srgb(HIGH) }, deepC: { value: srgb('#2c4a4d') }, shoalC: { value: srgb('#6d8f7c') }, foamC: { value: srgb('#dfe0d3') } },
      vertexShader: `#include <common>
        #include <shadowmap_pars_vertex>
        ${COMMON}
        uniform vec2 middle; varying vec3 P;
        void main() {
          vec2 g = position.xy, s = abs(g); vec2 q = middle + sign(g) * (86.0 * s + 5200.0 * pow(s, vec2(7.0)));
          float near = 1.0 - smoothstep(28.0, 85.0, distance(q, middle));
          P = vec3(q, level + (near > 0.0 ? waveAt(q) * near * calm(depthAt(q)) : 0.0));
          vec3 transformedNormal = normalMatrix * vec3(0.0, 0.0, 1.0); vec4 worldPosition = vec4(P, 1.0);
          #include <shadowmap_vertex>
          gl_Position = projectionMatrix * viewMatrix * worldPosition; }`,
      fragmentShader: `#include <common>
        #include <packing>
        #include <lights_pars_begin>
        #include <shadowmap_pars_fragment>
        #include <shadowmask_pars_fragment>
        ${COMMON} ${HOLDS}
        uniform vec3 high, deepC, shoalC, foamC; varying vec3 P;
        void main() {
          float deep = depthAt(P.xy); if (deep < -0.25) discard;
          if (inHold(P)) discard;
          deep = max(0.0, deep + P.z - level);
          vec3 to = cameraPosition - P; float far = length(to); vec3 V = to / far;
          vec4 a = texture2D(ripple, ACROSS * P.xy / 7.3 + vec2(0.021, 0.034) * t), b = texture2D(ripple, P.xy * ACROSS / 21.0 + vec2(-0.016, 0.011) * t), c = texture2D(ripple, ACROSS * P.yx / 157.0 + vec2(0.002, -0.0013) * t);
          float gusts = 0.55 + 0.9 * c.a;                               // patches of rough and smooth
          vec2 s = slopeAt(P.xy) * calm(deep) / (1.0 + far * 0.004) + ((a.rg - 0.5) * 0.4 / (1.0 + far * 0.006) + (b.rg - 0.5) * 0.4 / (1.0 + far * 0.0016)) * gusts + (c.rg - 0.5) * 0.3;
          vec3 n = normalize(vec3(-s, 1.0)), R = reflect(-V, n); R.z = abs(R.z);
          float light = getShadowMask(), face = max(dot(n, V), 0.0), F = 0.03 + 0.62 * pow(1.0 - face, 4.0);
          vec3 sky = mix(haze, high, pow(R.z, 0.55));
          vec3 body = mix(shoalC, deepC, 1.0 - exp(-deep * 0.62)); body *= (0.86 + 0.5 * dot(n.xy, sun.xy) + 0.2 * (c.a - 0.5)) * mix(0.72, 1.0, light);
          vec3 color = mix(body, sky * mix(0.8, 1.0, light), F);
          float glint = pow(max(dot(R, sun), 0.0), 160.0); color += vec3(1.0, 0.92, 0.76) * glint * 0.6 * light;
          float alpha = max(1.0 - exp(-deep * 1.15), F * smoothstep(0.0, 0.3, deep));
          // Surf: lines that run in over the shallows and break up, and a lace of foam at the edge that comes and goes.
          if (deep < 1.7) {
            float torn = a.b * 0.55 + b.b * 0.45, run = sin(deep * 7.5 + t * 0.85 + (c.b + b.a) * 5.0);
            float line = pow(0.5 + 0.5 * run, 7.0) * smoothstep(1.5, 0.45, deep) * (0.45 + 0.55 * smoothstep(0.35, 0.6, c.a));
            float edge = smoothstep(0.2 + 0.07 * run, 0.02, deep) * 0.8, foam = max(line, edge);
            foam = smoothstep(1.0 - foam, 1.25 - foam * 0.7, torn + 0.22) * smoothstep(0.0, 0.05, deep);
            color = mix(color, foamC * mix(0.74, 1.0, light), foam); alpha = max(alpha, foam * 0.9);
          }
          gl_FragColor = vec4(mix(color, haze, fogAt(far)), alpha); }`,
    });
    this.surface = new THREE.Mesh(g, material);
    Object.assign(this.surface, { frustumCulled: false, receiveShadow: true, renderOrder: -5, name: 'water' });
    this.root.add(this.surface);
  }

  // ---- wash and tracks -----------------------------------------------------------------

  /** Strips laid along the way of each boat's bow, and of each torpedo: three points across, one row for every moment remembered. */
  _wash() {
    const rows = MOST_BOATS * (ROWS + 1) + MOST_TRACKS * (TRACK_ROWS + 1), g = this.washShape = new THREE.BufferGeometry();
    this.washPos = new THREE.BufferAttribute(new Float32Array(rows * 9), 3); this.washA = new THREE.BufferAttribute(new Float32Array(rows * 12), 4); this.washB = new THREE.BufferAttribute(new Float32Array(rows * 12), 4);
    for (const [name, a] of [['position', this.washPos], ['a', this.washA], ['b', this.washB]]) { a.setUsage(THREE.DynamicDrawUsage); g.setAttribute(name, a); }
    g.setIndex(new THREE.BufferAttribute(new Uint32Array(rows * 12), 1)); g.index.setUsage(THREE.DynamicDrawUsage);
    const material = this._material({                // a: metres from the middle line, where the bow wave has got to, age, speed; b: half the boat's width, metres back from the bow, strength, torpedo?
      side: THREE.DoubleSide, uniforms: { foamC: { value: srgb('#e2e3d8') }, darkC: { value: srgb('#24393b') } },
      vertexShader: `${COMMON} attribute vec4 a, b; varying vec4 A, B; varying vec3 P;
        void main() { A = a; B = b; P = vec3(position.xy, level + waveAt(position.xy) * calm(depthAt(position.xy)) + 0.03); gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0); }`,
      fragmentShader: `${COMMON} ${HOLDS} uniform vec3 foamC, darkC; varying vec4 A, B; varying vec3 P;
        void main() {
          float deep = depthAt(P.xy); if (deep < 0.03 || inHold(P)) discard;
          float off = abs(A.x), age = A.z, v = A.w, n = texture2D(ripple, P.xy / 5.1).b, m = texture2D(ripple, P.yx / 1.9 + 0.3).b, torn = n * 0.6 + m * 0.4;
          vec3 color = foamC; float alpha;
          if (B.w > 0.5) {                          // bubbles that come up behind a torpedo, and spread
            float wide = 0.3 + age * 0.055, core = smoothstep(wide, wide * 0.35, off);
            alpha = core * smoothstep(0.62 - core * 0.45 + age * 0.012, 0.95, torn + 0.3) * exp(-age / 9.0) * (0.35 + 0.6 * texture2D(ripple, P.xy / 11.0).a) + core * 0.16 * exp(-age / 14.0);
          } else {
            float going = smoothstep(0.8, 5.0, v), fast = smoothstep(5.0, 15.0, v), w = 0.34 + age * 0.17, x = (off - A.y) / w;
            // The wave that runs out from the bow: white while it breaks, then a swell with a dark side.
            float crest = exp(-x * x), white = crest * going * exp(-age / (1.6 + fast * 1.6));
            float swell = (exp(-(x + 1.0) * (x + 1.0)) - exp(-(x - 1.1) * (x - 1.1))) * going * exp(-age / 9.0) * 0.4;
            // The wash of the screws: a band behind the boat that widens slowly and falls asleep.
            float slow = texture2D(ripple, P.xy / 37.0).a, wide = (B.x * (0.72 + 0.2 * fast) + age * 0.16) * (0.75 + 0.6 * slow), band = smoothstep(wide * 1.1, wide * 0.25, off + (m - 0.4) * 0.8) * smoothstep(B.x * 0.8, B.x * 2.6, B.y), stir = smoothstep(0.3, 3.5, v);
            float wash = band * stir * (exp(-age / (3.8 + fast)) * 0.95 + 0.12 * exp(-age / 12.0)) * (0.7 + 0.7 * slow);
            white *= 0.55 + 0.9 * slow; float thick = clamp(max(white, wash), 0.0, 1.0), foam = smoothstep(1.0 - thick, 1.55 - thick * 0.75, torn + 0.27);
            float smooth_ = band * stir * exp(-age / 11.0) * 0.3;           // flat, pale water in between
            float shade = max(-swell, 0.0); float pale = max(swell, 0.0) * 0.55 + smooth_, under = max(shade, pale); alpha = 1.0 - (1.0 - foam * 0.9) * (1.0 - under);
            color = mix(shade > pale ? darkC : mix(darkC, foamC, 0.62), foamC, foam * 0.9 / max(alpha, 0.01));
          }
          alpha *= B.z * smoothstep(0.03, 0.2, deep); if (alpha < 0.01) discard;
          gl_FragColor = vec4(mix(color, haze, fogAt(distance(cameraPosition, P))), alpha); }`,
    });
    this.wash = new THREE.Mesh(g, material); Object.assign(this.wash, { frustumCulled: false, renderOrder: -4, name: 'wash' }); this.root.add(this.wash);
  }

  /** A strip for the way `at` went before t; `row` gives what is painted on it. */
  _strip(way, t, rows, every, lead, row) {
    const pos = this.washPos.array, A = this.washA.array, B = this.washB.array, index = this.washShape.index.array, first = this.rows, moments = [];
    // Now, and then whole steps of time, or the strip would crawl as the clock runs.
    for (let k = 0; k <= rows; k++) moments.push(k ? (Math.ceil(t / every) - k) * every : t);
    let before = null, back = 0, live = false;
    moments.forEach((time, k) => {
      const p = way(time), o = this.rows, age = t - time;
      if (!p) { before = null; return; }
      const [x, y, heading] = p, c = Math.cos(heading), s = Math.sin(heading), X = x + c * lead, Y = y + s * lead;
      let v = 0;
      if (before) { v = Math.hypot(before[0] - X, before[1] - Y) / Math.max(0.05, before[2] - time); back += Math.hypot(before[0] - X, before[1] - Y); }
      const { half, spread, beam, strength, torpedo } = row(v, age, k);
      for (let j = 0; j < 3; j++) {
        const off = (1 - j) * half, i = o * 3 + j;
        pos[i * 3] = X - s * off; pos[i * 3 + 1] = Y + c * off; pos[i * 3 + 2] = 0;
        A[i * 4] = off; A[i * 4 + 1] = spread; A[i * 4 + 2] = age; A[i * 4 + 3] = v; B[i * 4] = beam; B[i * 4 + 1] = back; B[i * 4 + 2] = strength; B[i * 4 + 3] = torpedo ? 1 : 0;
      }
      if (before && o === before[3] + 1) {
        if (o - 1 === first || !live) for (let j = 0; j < 3; j++) A[((o - 1) * 3 + j) * 4 + 3] = v;            // the newest row has no speed of its own yet
        live = true;
        const q = (o - 1) * 3, r = o * 3, n = this.corners;
        index.set([q, q + 1, r, q + 1, r + 1, r, q + 1, q + 2, r + 1, q + 2, r + 2, r + 1], n); this.corners += 12;
      }
      before = [X, Y, time, o]; this.rows += 1;
    });
  }

  _washes(t) {
    this.rows = this.corners = 0;
    for (const boat of this.boats.slice(0, MOST_BOATS)) {
      if (t - (boat.sunk ?? Infinity) > ROWS * EVERY) continue;
      const { length, width } = boat.size, last = ROWS * EVERY, go = this._going(boat, t), lead = length * (0.46 - 0.2 * step(6, 14, go ? go.ahead : 0));
      this._strip((time) => boat.at(time), t, ROWS, EVERY, lead, (v, age) => {
        const spread = width * 0.5 * Math.min(1, 0.12 + age * Math.max(v, 1) / (length * 0.3)) + age * (0.7 + Math.min(v, 16) * 0.13) * step(0.5, 3, v);
        return { half: spread + 1.2 + age * 0.45, spread, beam: width * 0.5, strength: 1 - step(last * 0.7, last, age) };
      });
    }
    const last = TRACK_ROWS * TRACK_EVERY;
    for (const { at: way, end } of this.torpedoes.filter((o) => t - (o.end ?? Infinity) < last && (o.at(t) || (o.end ?? null) !== null)).slice(0, MOST_TRACKS)) {
      this._strip((time) => (time > (end ?? Infinity) ? null : way(time)), t, TRACK_ROWS, TRACK_EVERY, -2.5, (v, age) => ({ half: 0.5 + age * 0.07, spread: 0, beam: 0.3, strength: 1 - step(last * 0.7, last, age), torpedo: true }));
    }
    for (const [a, size] of [[this.washPos, 9], [this.washA, 12], [this.washB, 12], [this.washShape.index, 0]]) { a.clearUpdateRanges(); a.addUpdateRange(0, size ? this.rows * size : this.corners); a.needsUpdate = true; }
    this.washShape.setDrawRange(0, this.corners); this.wash.visible = this.corners > 0;
  }

  // ---- foam, oil and bubbles that lie on the water ----------------------------------------

  _instances(shape, names, count) {
    const g = new THREE.InstancedBufferGeometry(); g.setIndex(shape.index); for (const [k, a] of Object.entries(shape.attributes)) g.setAttribute(k, a);
    const lists = names.map((name) => { const a = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4); a.setUsage(THREE.DynamicDrawUsage); g.setAttribute(name, a); return a; });
    g.instanceCount = 0;
    return { g, lists, n: 0, count, add(...values) { if (this.n < count) { lists.forEach((a, i) => a.array.set(values[i], this.n * 4)); this.n += 1; } },
      done(mesh) { g.instanceCount = this.n; mesh.visible = this.n > 0; for (const a of lists) { a.clearUpdateRanges(); a.addUpdateRange(0, this.n * 4); a.needsUpdate = true; } this.n = 0; } };
  }

  _foam() {
    this.patches = this._instances(new THREE.PlaneGeometry(2, 2, 6, 6), ['a', 'b'], MOST_FOAM);
    this.foam = new THREE.Mesh(this.patches.g, this._material({              // a: x, y, turn, radius; b: what (0 a splash, 1 oil, 2 bubbles), age as a share of its life, seed, strength
      uniforms: { foamC: { value: srgb('#e2e3d8') } },
      vertexShader: `${COMMON} attribute vec4 a, b; varying vec4 B; varying vec2 Q; varying vec3 P; varying float R;
        void main() { B = b; Q = position.xy; R = a.w; float c = cos(a.z), s = sin(a.z); vec2 q = a.xy + vec2(c * Q.x - s * Q.y, s * Q.x + c * Q.y) * a.w;
          P = vec3(q, level + waveAt(q) * calm(depthAt(q)) + 0.05); gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0); }`,
      fragmentShader: `${COMMON} ${HOLDS} uniform vec3 foamC; varying vec4 B; varying vec2 Q; varying vec3 P; varying float R;
        void main() {
          float r = length(Q); if (r > 1.0 || inHold(P)) discard;
          float deep = depthAt(P.xy), n = texture2D(ripple, P.xy / 4.3 + B.z * 0.37).b, m = texture2D(ripple, P.yx / 1.7 + B.z).b, k = B.y, alpha; vec3 color = foamC;
          float torn = n * 0.6 + m * 0.4 + 0.25;
          if (B.x < 0.5) {                          // a ring that runs out, and a patch that is torn to pieces
            float ring = exp(-pow((r - 0.86 + (n - 0.4) * 0.14) * 9.0, 2.0)) * (1.0 - smoothstep(0.0, 0.35, k)) * (0.25 + 1.1 * m), f = smoothstep(0.95, 0.1, r / (0.68 + 0.27 * k) + (n - 0.4) * 0.35) * (1.0 - k * 0.85);
            f = smoothstep(1.0 - f, 1.3 - 0.7 * f, torn); alpha = max(ring * 0.5, f * 0.95 * (1.0 - smoothstep(0.6, 1.0, k)));
          } else if (B.x < 1.5) {                   // oil: dark, smooth, with a faint play of colour at its thin edge
            float e = r + (texture2D(ripple, P.xy / 31.0 + B.z).a - 0.5) * 1.3 + (texture2D(ripple, P.yx / 9.0 + B.z).a - 0.5) * 0.35, thin = smoothstep(0.45, 0.85, e);
            vec3 play = 0.5 + 0.5 * cos(6.283 * (e * 2.2 + vec3(0.0, 0.33, 0.67)));
            color = mix(vec3(0.085, 0.085, 0.08), mix(vec3(0.36, 0.4, 0.4), play, 0.22), thin); alpha = smoothstep(1.0, 0.72, r) * smoothstep(0.98, 0.6, e) * mix(0.8, 0.34, thin);
          } else {                                  // bubbles that boil up where it goes down
            float u = texture2D(ripple, P.xy / 2.1 + vec2(0.13, -0.09) * t).b * 0.5 + texture2D(ripple, P.yx / 1.3 - vec2(0.11, 0.12) * t).b * 0.5, f = smoothstep(1.0, 0.3, r + (texture2D(ripple, P.xy / 13.0 + B.z).a - 0.5) * 1.5) * smoothstep(1.0, 0.8, r);
            alpha = smoothstep(1.04 - f * 0.5, 1.3 - f * 0.5, u + 0.24) * 0.85;
          }
          alpha *= B.w * smoothstep(0.02, 0.15, deep); if (alpha < 0.01) discard;
          gl_FragColor = vec4(mix(color, haze, fogAt(distance(cameraPosition, P))), alpha); }`,
    }));
    Object.assign(this.foam, { frustumCulled: false, renderOrder: -3, name: 'foam' }); this.root.add(this.foam);
  }

  // ---- the wave a boat pushes before it --------------------------------------------------------

  /** Two curling sheets from the stem along the sides; `u` runs aft along the hull, `v` from the hull out and over. */
  _bows() {
    const U = 16, V = 6, pos = [], index = [];
    for (const side of [1, -1]) for (let i = 0; i <= U; i++) for (let j = 0; j <= V; j++) {
      const o = pos.length / 3; pos.push(i / U, j / V, side);
      if (i < U && j < V) index.push(o, o + 1, o + V + 2, o, o + V + 2, o + V + 1);
    }
    const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); shape.setIndex(index);
    this.curls = this._instances(shape, ['a', 'b'], MOST_BOATS);
    this.bows = new THREE.Mesh(this.curls.g, this._material({                 // a: x, y, heading, speed; b: length, half width, blunt bow?, seed
      side: THREE.DoubleSide, uniforms: { foamC: { value: srgb('#e6e7dd') }, greenC: { value: srgb('#7d9a8c') } },
      vertexShader: `${COMMON} attribute vec4 a, b; varying vec2 Q; varying vec3 P; varying float K, S;
        void main() {
          float u = position.x, v = position.y, side = position.z, fast = smoothstep(5.0, 15.0, a.w); K = smoothstep(1.0, 5.0, a.w); S = b.w; Q = vec2(u, v);
          float run = b.x * mix(0.3, 0.42, fast), start = mix(0.485, 0.41 - fast * 0.1, 1.0 - b.z) * b.x, x = start - u * run;
          float hull = b.y * mix(pow(min(1.0, u * 1.15 + 0.02), 0.62), 0.97, b.z), high = K * (0.32 + 0.5 * fast) * pow(min(1.0, u * 4.5), 0.8) * exp(-u * 2.6) * (1.0 + 0.16 * sin(t * 5.0 + u * 9.0 + S * 3.0 + side));
          float out_ = v * (0.1 + min(u, 0.3) * 0.6 + 1.5 * high + u * 0.6), y = side * (hull - 0.06 + out_), z = high * sin(3.0 * pow(v, 0.8)) * 1.15 + 0.03;
          float c = cos(a.z), s = sin(a.z); vec2 q = a.xy + vec2(c * x - s * y, s * x + c * y);
          P = vec3(q, level + waveAt(q) * calm(depthAt(q)) + z); gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0); }`,
      fragmentShader: `${COMMON} uniform vec3 foamC, greenC; varying vec2 Q; varying vec3 P; varying float K, S;
        void main() {
          float n = texture2D(ripple, vec2(Q.x * 1.3 - t * 0.9, Q.y * 0.55 + S * 0.31)).b, f = (1.0 - Q.x) * smoothstep(1.0, 0.72, Q.y) * K;
          float white = smoothstep(0.75 - f * 0.62, 1.05 - f * 0.4, n + 0.22 + 0.3 * Q.y), alpha = max(white * 0.95, f * 0.4) * smoothstep(0.0, 0.06, depthAt(P.xy)); if (alpha < 0.02) discard;
          gl_FragColor = vec4(mix(mix(greenC, foamC, white), haze, fogAt(distance(cameraPosition, P))), alpha); }`,
    }));
    Object.assign(this.bows, { frustumCulled: false, renderOrder: 3, name: 'bow waves' }); this.root.add(this.bows);
  }

  // ---- water in the air ------------------------------------------------------------------------

  /** One instance for each splash: jets that rise and fall, mist that hangs, a skirt that runs out; where each drop is follows from its age. */
  _spray() {
    const pos = [], drop = [], index = [];
    for (let k = 0; k < DROPS; k++) { for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { pos.push(x, y, 0); drop.push(k); } const o = k * 4; index.push(o, o + 1, o + 2, o, o + 2, o + 3); }
    const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); shape.setAttribute('drop', new THREE.Float32BufferAttribute(drop, 1)); shape.setIndex(index);
    this.drops = this._instances(shape, ['a', 'b'], MOST_SPLASHES + MOST_BOATS);
    this.spray = new THREE.Mesh(this.drops.g, this._material({                // a: x, y, height, seed; b: age, what (0 splash, 1 bullet, 2 spray of a bow), heading, speed or half width
      uniforms: { foamC: { value: srgb('#e4e6de') }, darkC: { value: srgb('#93a29d') } },
      vertexShader: `${COMMON} attribute vec4 a, b; attribute float drop; varying vec2 Q; varying float K, S, L, far;
        vec4 hash(float p) { vec4 q = fract(vec4(p) * vec4(0.1031, 0.1030, 0.0973, 0.1099)); q += dot(q, q.wzxy + 33.33); return fract((q.xxyz + q.yzzw) * q.zywx); }
        void main() {
          vec4 r = hash(drop * 1.37 + a.w * 17.3 + 1.0), r2 = hash(drop * 2.71 + a.w * 5.1 + 40.0); float age = b.x, H = a.z, turn = drop * 2.39996 + r.x * 0.9 + a.w, floor_ = level; vec3 p; float wide, tall; K = 0.0; L = r.w; S = r.y;
          vec2 way = vec2(cos(turn), sin(turn));
          if (b.y > 1.5) {                          // thrown up by a bow, one drop after another for ever
            float life = 0.55 + 0.5 * r.y, u = age / life + r.z, one = fract(u), v = b.w; vec4 q = hash(floor(u) + drop * 3.1 + a.w); float side = q.x < 0.5 ? -1.0 : 1.0, fly = one * life, fast = smoothstep(6.0, 15.0, v);
            float c = cos(b.z), s = sin(b.z), out_ = 0.35 + fly * (1.4 + 2.6 * q.y) * (0.5 + fast), x = -fly * v * 0.5 - q.z * 2.5; vec2 f = vec2(c, s), l = vec2(-s, c);
            p = vec3(a.xy + f * x + l * side * (H * (0.35 + 0.65 * q.z) + out_), floor_ + 0.2 + (1.2 + 2.0 * q.w) * (0.45 + 0.75 * fast) * fly - 4.9 * fly * fly); wide = 0.07 + 0.3 * one * (0.35 + fast); tall = wide; K = (1.0 - one) * 0.75 * smoothstep(3.5, 9.0, v) * step(drop, 47.0);
          } else {
            float up = sqrt(19.6 * H), few = b.y > 0.5 ? step(drop, 9.0) : 1.0;
            if (drop < 40.0) {                      // jets: the middle ones go highest
              float in_ = pow(fract(drop * 0.75488 + r.y * 0.15), 1.7), v = up * (0.42 + 0.6 * in_), z = v * age - 4.9 * age * age, o = (0.006 + 0.17 * (1.0 - in_)) * v * age;
              p = vec3(a.xy + way * (o + H * 0.035 * (1.0 - in_)), floor_ + z); wide = H * (0.035 + 0.035 * r.z) * (1.0 + 0.9 * age / (0.45 * sqrt(H) + 0.2)); tall = clamp(z, wide, wide * (1.6 + 2.4 * abs(v - 9.8 * age) / up));          // not into the water
             
              K = step(-tall, z) * (0.95 - 0.35 * clamp(age * 9.8 / v - 0.7, 0.0, 1.0)) * smoothstep(-wide, wide, z + wide);
            } else if (drop < 56.0) {               // mist
              float g = 1.0 - exp(-age * 2.2), life = 1.6 + 0.55 * sqrt(H) * (0.6 + r.y); p = vec3(a.xy + way * H * 0.12 * g * r.z + vec2(1.3, 0.5) * age, floor_ + H * (0.12 + 0.6 * r2.x) * g - 0.35 * age * age * r2.y); wide = H * (0.06 + 0.12 * g); tall = wide * 1.3; K = 0.34 * max(0.0, 1.0 - age / life) * smoothstep(0.0, 0.25, age);
            } else {                                // the skirt
              float g = 1.0 - exp(-age * 3.0), life = 0.9 + 0.2 * sqrt(H); p = vec3(a.xy + way * H * (0.05 + 0.24 * g * (0.6 + 0.4 * r.z)), floor_ + H * 0.03); wide = H * (0.05 + 0.05 * g); tall = wide * 0.8; K = 0.7 * max(0.0, 1.0 - age / life);
            }
            K *= few; if (b.y > 0.5) { wide *= 1.7; }
          }
          vec4 q = viewMatrix * vec4(p, 1.0); far = -q.z; Q = position.xy;
          vec2 rise = normalize((viewMatrix * vec4(0.0, 0.0, 1.0, 0.0)).xy + vec2(0.0, 1e-4)); float seen = length((viewMatrix * vec4(0.0, 0.0, 1.0, 0.0)).xy);
          q.xy += vec2(rise.y, -rise.x) * Q.x * wide + rise * Q.y * mix(wide, tall, seen); if (K <= 0.004) q = vec4(0.0, 0.0, 1e5, 1.0);
          gl_Position = projectionMatrix * q; }`,
      fragmentShader: `${COMMON} uniform vec3 foamC, darkC; varying vec2 Q; varying float K, S, L, far;
        void main() { float n = texture2D(ripple, Q * vec2(0.16, 0.1) + vec2(S, L)).b, r = length(Q), a_ = smoothstep(1.0, 0.2, r + (n - 0.5) * 1.1 * smoothstep(0.05, 0.7, r)) * K; if (a_ < 0.01) discard;
          vec3 color = mix(darkC, foamC, clamp(0.55 + 0.35 * Q.y - 0.25 * Q.x + (n - 0.5) * 0.8, 0.0, 1.0)); gl_FragColor = vec4(mix(color, haze, fogAt(far)), a_); }`,
    }));
    Object.assign(this.spray, { frustumCulled: false, renderOrder: 7, name: 'spray' }); this.root.add(this.spray);
  }

  // ---- what floats when a boat is gone -----------------------------------------------------------

  _flotsam() {
    const plank = new Kit().box(1, 0.2, 0.06, '#ffffff').geometry(), barrel = new Kit().rod(0.28, 0.28, 0.85, '#ffffff', at(), 12).geometry(), crate = new Kit().box(0.7, 0.55, 0.45, '#ffffff').geometry();
    const ring = new Kit().add(new THREE.TorusGeometry(0.27, 0.07, 7, 16), '#ffffff').geometry(), paint = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.8 });
    this.floating = [[plank, ['#8b7651', '#6f5d3f', '#9a8560']], [barrel, ['#4d5049', '#6b4a35']], [crate, ['#7d6a48', '#6a6148']], [ring, ['#cfc9b6']]].map(([g, colors]) => {
      const m = new THREE.InstancedMesh(g, paint, MOST_BOATS * FLOTSAM); m.count = 0; m.frustumCulled = false; m.castShadow = true; m.name = 'flotsam'; m.userData.colors = colors.map((c) => new THREE.Color(c)); m.setColorAt(0, m.userData.colors[0]); this.root.add(m); return m;
    });
  }

  /** Oil and bubbles over a boat that has gone down, and what has come up from it. */
  _wrecks(t) {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), one = new THREE.Vector3();
    for (const f of this.floating) f.count = 0;
    this.boats.slice(0, MOST_BOATS).forEach((boat, i) => {
      const age = t - (boat.sunk ?? Infinity), now = age > 0 && boat.at(t);
      if (!now) return;
      const seed = (boat.seed ?? i) * 13 + 5, { length, width } = boat.size, c = Math.cos(now[2]), s = Math.sin(now[2]), spot = (u, v) => [now[0] + c * u * length - s * v * width, now[1] + s * u * length + c * v * width];
      const boil = step(0, 3, age) * (1 - step(24, 46, age));
      for (let k = 0; k < 5; k++) this.patches.add([...spot((k - 2) * 0.2, (noise(seed, k) - 0.5) * 0.5), noise(seed, k + 8) * 6, width * (0.55 + 0.5 * noise(seed, k + 5))], [2, 0, k * 0.21, boil * (0.6 + 0.4 * Math.sin(t * 0.7 + k * 2))]);
      const grown = 1 - Math.exp(-age / 45), [ox, oy] = spot(-0.12, 0.2);
      this.patches.add([ox + age * 0.02, oy, now[2], (length * 0.35 + length * 0.75 * grown) * step(1, 9, age)], [1, 0, noise(seed, 3), 0.9 * step(1, 10, age)]);
      for (let k = 0; k < FLOTSAM; k++) {
        const n = noise(seed, k + 20), r = noise(seed, k + 40), born = 3 + 16 * noise(seed, k + 60), old = age - born; if (old < 0) continue;
        const kind = this.floating[k < 6 ? 0 : k < 8 ? 1 : k < 10 ? 2 : 3], [x0, y0] = spot(n * 0.9 - 0.45, r * 1.6 - 0.8), far = (1 - Math.exp(-old / 25)) * 7, a = r * 6.28, x = x0 + Math.cos(a) * far, y = y0 + Math.sin(a) * far;
        if (this.depth(x, y) < 0.15) continue;
        const up = this.height(x, y, t) - 0.04 - 1.6 * Math.exp(-old * 2.2) + 0.25 * Math.exp(-old * 1.1) * Math.sin(old * 4), long = kind === this.floating[0] ? 0.8 + 1.8 * n : 1;
        e.set(0.12 * Math.sin(t * 1.3 + k), 0.1 * Math.sin(t * 1.1 + k * 2), a + old * 0.01 + 0.1 * Math.sin(t * 0.3 + k)); m.compose(p.set(x, y, up), q.setFromEuler(e), one.set(long, 1, 1));
        kind.setMatrixAt(kind.count, m); kind.setColorAt(kind.count, kind.userData.colors[Math.floor(n * 97) % kind.userData.colors.length]); kind.count += 1;
      }
    });
    for (const f of this.floating) { f.visible = f.count > 0; if (f.count) { f.instanceMatrix.needsUpdate = true; f.instanceColor.needsUpdate = true; } }
  }

  // ---- every picture -----------------------------------------------------------------------------

  update(t, camera) {
    const { shared } = this, eye = camera.position, look = camera.getWorldDirection(this.look ||= new THREE.Vector3());
    shared.t.value = t; shared.density.value = this.scene.fog ? this.scene.fog.density : 0;
    // The fine part of the surface lies where the camera looks, but never far from it.
    const down = look.z < -0.02 ? (eye.z - this.level) / -look.z : 1e9, out = Math.min(down, 60), flat = Math.hypot(look.x, look.y) || 1, reach = down < 60 ? down * flat : Math.min(60, out);
    this.middle.value.set(Math.round(eye.x + look.x / flat * reach), Math.round(eye.y + look.y / flat * reach));
    let held = 0;
    this.boats.forEach((boat, i) => {
      const { size, model, sunk } = boat, now = boat.at(t);
      if (!now || i >= MOST_BOATS) return;
      if (size.hold && model && held < MOST_HOLDS && t < (sunk ?? Infinity) + 5) {
        const { from, to, wide, floor } = size.hold, box = this.box ||= new THREE.Matrix4();
        model.frame.updateWorldMatrix(true, false);
        box.makeScale((to - from) / 2 + 0.12, wide / 2 + 0.1, 2).setPosition((from + to) / 2, 0, floor + 1.7);
        shared.holds.value[held].multiplyMatrices(model.frame.matrixWorld, box).invert(); held += 1;
      }
      const { ahead } = this._going(boat, t);
      if (ahead < 0.8 || t > (sunk ?? Infinity) + 8 || this.depth(now[0] + Math.cos(now[2]) * size.length * 0.5, now[1] + Math.sin(now[2]) * size.length * 0.5) < 0.1) return;
      const blunt = size.hold ? 1 : 0, bow = size.length * (blunt ? 0.45 : 0.34 - 0.1 * step(5, 15, ahead)), seed = boat.seed ?? i;
      this.curls.add([...now, ahead], [size.length, size.width / 2, blunt, seed]);
      if (ahead > 3.5) this.drops.add([now[0] + Math.cos(now[2]) * bow, now[1] + Math.sin(now[2]) * bow, size.width * 0.42, seed], [t, 2, now[2], ahead]);
    });
    shared.held.value = held;
    this._washes(t);
    if (!this.sorted) { this.splashes.sort((a, b) => a.t - b.t); this.sorted = true; }
    let lo = 0, hi = this.splashes.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (this.splashes[mid].t < t - LONGEST) lo = mid + 1; else hi = mid; }
    for (; lo < this.splashes.length && this.splashes[lo].t <= t; lo++) {
      const { t: when, x, y, what, size, seed, seen } = this.splashes[lo], age = t - when, life = LASTS[what], small = what === 'bullet';
      if (age > life || (seen && !seen(when))) continue;
      const share = age / life, wide = small ? 0.3 + 0.35 * share : size * (0.2 + 0.42 * (1 - Math.exp(-age * 1.1)));
      this.patches.add([x, y, seed * 1.7, wide], [0, share, noise(seed, 4), small ? 0.8 : 1]);
      if (age < (small ? 1 : 1.2 + 1.6 * Math.sqrt(size))) this.drops.add([x, y, size, noise(seed, 5) * 50], [age, small ? 1 : 0, 0, 0]);
    }
    this._wrecks(t);
    this.patches.done(this.foam); this.curls.done(this.bows); this.drops.done(this.spray);
  }
}

/** Small waves as slopes (red, green), foam (blue) and slow patches (alpha), the same again in both directions. */
function ripples() {
  const n = 256, high = new Float32Array(n * n), foam = new Float32Array(n * n);
  const drawn = (x, y, k, seed) => (smooth(x / k, y / k, seed, n / k) + smooth(x / k, y / k + 0.5, seed, n / k) + smooth(x / k, y / k + 1, seed, n / k)) / 2;      // longer than wide
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const bend = smooth(x / 32, y / 32, 5, 8) * 0.8, fold = (k, seed) => 1 - Math.abs(smooth(x / k + bend, y / k + bend, seed, n / k) * 2 - 1);
    high[y * n + x] = fold(32, 41) * 0.45 + drawn(x, y, 16, 42) * 1.0 + drawn(x, y, 8, 43) * 0.45 + drawn(x, y, 4, 48) * 0.12;
    // Foam is a net: bright along the edges of cells that are warped by slower noise.
    const u = x / 16 + smooth(x / 32, y / 32, 6, 8) * 1.6, v = y / 16 + smooth(x / 32, y / 32, 7, 8) * 1.6, i = Math.floor(u), j = Math.floor(v); let a = 9, b = 9;
    for (let q = -1; q <= 1; q++) for (let p = -1; p <= 1; p++) { const ci = ((i + p) % 16 + 16) % 16, cj = ((j + q) % 16 + 16) % 16, d = Math.hypot(i + p + noise(ci * 17 + cj, 8) - u, j + q + noise(ci * 17 + cj, 9) - v); if (d < a) { b = a; a = d; } else if (d < b) b = d; }
    foam[y * n + x] = clamp(1 - (b - a) * 2.1, 0, 1) * 0.55 + smooth(x / 8, y / 8, 44, 32) * 0.25 + smooth(x / 4, y / 4, 45, 64) * 0.2;
  }
  const h = (x, y) => high[((y + n) % n) * n + (x + n) % n];
  const map = pixels(n, (x, y) => [clamp(128 + (h(x + 1, y) - h(x - 1, y)) * 620, 0, 255), clamp(128 + (h(x, y + 1) - h(x, y - 1)) * 620, 0, 255), foam[y * n + x] * 255, (smooth(x / 32, y / 32, 46, 8) * 0.7 + smooth(x / 16, y / 16, 47, 16) * 0.3) * 255], { repeat: true, srgb: false });
  return map;
}
