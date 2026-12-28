// What flies, burns and bursts. Every effect is worked out from the time since
// its event, never carried from one picture to the next, so it plays backwards,
// stands still on pause and slows down with the battle. All of it is for looks:
// shells follow the file, the rest is the viewer's own (contracts 9.2).

import * as THREE from '../vendor/three.module.min.js';
import { Kit, pixels, smooth } from './shapes.js';
import { CREWED, HEAVY, MG_PERIOD, MG_ROUNDS, lastAt, noise, shotDelay, strideAt } from './replay.js';
import { RUN, RUN_SPEED, crewGeometry, dressOf } from './crew.js';
import { coaxAt } from './machines.js';
import { weatheredMaterial } from './weather.js';

const G = 9.81, WIND = [1.3, 0.5];
const LONGEST = 12;                  // seconds the longest burst lasts
const RUN_S = [0.9, RUN_SPEED];            // seconds between men leaving, their speed
const FIRE_FADE = 100;               // seconds after which a wreck only smoulders
const MUZZLE_UP = [1.34, 1.08, 1.0, 0.24], MUZZLE_AHEAD = [0.85, 0.7, 0.85, 1.35];      // a rifle's muzzle by pose (stand, run, kneel, lie)
const MG_SHOTS = 3, TURRET_SHOTS = 9;      // tracers of one man's machine gun, and of a turret's, in the second a burst stands for
const TRAIL_S = 4.5, TRAIL_EVERY = 0.008;  // a rocket's smoke: how long it hangs, and a puff every so many seconds of flight

// ---- soft round puffs that face the camera -------------------------------------

class Puffs {
  constructor(scene, capacity, additive) {
    Object.assign(this, { capacity, additive, count: 0 });
    this.raw = new Float32Array(capacity * 9);           // x y z size turn r g b a
    this.depth = new Float32Array(capacity);
    this.order = new Uint32Array(capacity);
    const g = this.geometry = new THREE.InstancedBufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
    g.setIndex([0, 1, 2, 0, 2, 3]);
    this.place = new THREE.InstancedBufferAttribute(new Float32Array(capacity * 4), 4);
    this.paint = new THREE.InstancedBufferAttribute(new Float32Array(capacity * 4), 4);
    this.turn = new THREE.InstancedBufferAttribute(new Float32Array(capacity), 1);
    for (const [name, a] of [['place', this.place], ['paint', this.paint], ['turn', this.turn]]) { a.setUsage(THREE.DynamicDrawUsage); g.setAttribute(name, a); }
    const cloud = pixels(128, (x, y) => {
      const v = smooth(x / 16, y / 16, 21, 8) * 130 + smooth(x / 8, y / 8, 22, 16) * 80 + smooth(x / 4, y / 4, 23, 32) * 45;
      return [v, v, v];
    }, { repeat: true, srgb: false });
    this.material = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
      uniforms: { cloud: { value: cloud }, haze: { value: new THREE.Color() }, density: { value: 0 } },
      vertexShader: `attribute vec4 place; attribute vec4 paint; attribute float turn;
        varying vec2 at; varying vec4 tint; varying float seed; varying float far;
        void main() { at = position.xy; tint = paint; seed = turn;
          vec4 p = viewMatrix * vec4(place.xyz, 1.0); far = -p.z;
          float c = cos(turn), s = sin(turn);
          p.xy += vec2(c * at.x - s * at.y, s * at.x + c * at.y) * place.w;
          gl_Position = projectionMatrix * p; }`,
      fragmentShader: `uniform sampler2D cloud; uniform vec3 haze; uniform float density;
        varying vec2 at; varying vec4 tint; varying float seed; varying float far;
        void main() { float n = texture2D(cloud, at * 0.27 + vec2(seed * 0.37, seed * 0.71)).r;
          float r = length(at);
          ${additive ? 'float a = pow(max(0.0, 1.0 - r - (n - 0.5) * 0.5 * r), 1.6);'
    : 'float a = smoothstep(1.0, 0.25, r + (n - 0.5) * 0.9 * smoothstep(0.1, 0.8, r));'}
          float c = cos(seed), s = sin(seed); float up = s * at.x + c * at.y;
          float fog = 1.0 - exp(-density * density * far * far);
          vec3 color = ${additive ? 'tint.rgb * (1.0 - fog)' : 'mix(tint.rgb * (0.8 + 0.28 * up + (n - 0.5) * 0.4), haze, fog)'};
          gl_FragColor = vec4(color, a * tint.a);
          if (gl_FragColor.a < 0.004) discard; }`,
    });
    this.mesh = new THREE.Mesh(g, this.material);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = additive ? 9 : 8;
    scene.add(this.mesh);
  }

  add(x, y, z, size, turn, r, g, b, a) {
    if (this.count >= this.capacity || a <= 0.004 || size <= 0) return;
    this.raw.set([x, y, z, size, turn, r, g, b, a], this.count * 9);
    this.count += 1;
  }

  finish(camera, fog) {
    const { raw, count, depth, place, paint, turn } = this, p = camera.position, v = camera.getWorldDirection(new THREE.Vector3());
    for (let i = 0; i < count; i++) {
      this.order[i] = i;
      depth[i] = (raw[i * 9] - p.x) * v.x + (raw[i * 9 + 1] - p.y) * v.y + (raw[i * 9 + 2] - p.z) * v.z;
    }
    const order = this.order.subarray(0, count);
    if (!this.additive) order.sort((a, b) => depth[b] - depth[a]);       // the furthest first
    for (let k = 0; k < count; k++) {
      const o = order[k] * 9;
      place.array[k * 4] = raw[o]; place.array[k * 4 + 1] = raw[o + 1]; place.array[k * 4 + 2] = raw[o + 2]; place.array[k * 4 + 3] = raw[o + 3];
      turn.array[k] = raw[o + 4];
      paint.array[k * 4] = raw[o + 5]; paint.array[k * 4 + 1] = raw[o + 6]; paint.array[k * 4 + 2] = raw[o + 7]; paint.array[k * 4 + 3] = raw[o + 8];
    }
    for (const a of [place, paint, turn]) { a.clearUpdateRanges(); a.addUpdateRange(0, count * a.itemSize); a.needsUpdate = true; }
    this.geometry.instanceCount = count;
    this.mesh.visible = count > 0;
    this.material.uniforms.density.value = fog.density;
    fog.color.getRGB(this.material.uniforms.haze.value, THREE.SRGBColorSpace);
    this.count = 0;
  }
}

const norm = (v) => { const s = 1 / (Math.hypot(...v) || 1); return v.map((x) => x * s); };
const grown = (age, rate) => 1 - Math.exp(-age * rate);

export class Effects {
  constructor(scene, replay, ground, machines) {
    Object.assign(this, { scene, replay, ground, machines });
    this.smoke = new Puffs(scene, 6000, false);
    this.glow = new Puffs(scene, 2500, true);
    this.read = 0;                       // events taken in so far
    this.level = -Infinity;              // of the sea, if there is one
    this.view = 'both';                  // whose eyes: 'a', 'b' or both (contracts 9.3)
    this.bursts = [];                    // {t, who, draw(age)}, in order of time; `who` are the machines it is of
    this.shells = [];                    // in order of time
    this.flights = new Map();            // unit -> the way its turret flew
    this.men = [];
    this.volleys = [];                   // `burst` events of squads and turret machine guns, in order of time
    this.rounds = new Map();             // burst event -> the shots it is drawn as
    this.menBuffer = {};
    this.line3 = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
    this.belts = [];                     // tracks lying on the ground
    this.pose = { pos: [0, 0, 0], rot: [1, 0, 0, 0] };
    this._meshes();
  }

  _meshes() {
    const mesh = (geometry, material, count) => {
      const m = new THREE.InstancedMesh(geometry, material, count);
      m.count = 0; m.frustumCulled = false;
      this.scene.add(m);
      return m;
    };
    const line = new THREE.CylinderGeometry(1, 1, 1, 6, 1, true).rotateZ(-Math.PI / 2);
    this.tracers = mesh(line, new THREE.MeshBasicMaterial({ transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false }), 400);
    this.tracers.renderOrder = 10;
    this.chunks = mesh(new Kit().box(1, 0.7, 0.35, '#ffffff').geometry(), new THREE.MeshStandardMaterial({ roughness: 0.9 }), 1500);
    this.chunks.castShadow = true;
    const scorch = pixels(64, (x, y) => {
      const r = Math.hypot(x - 31.5, y - 31.5) / 32, a = Math.max(0, 1 - r - (smooth(x / 5, y / 5, 31) - 0.4) * 0.6);
      return [26, 21, 15, Math.min(255, a * 420)];
    });
    this.scars = mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshStandardMaterial({ map: scorch, transparent: true, depthWrite: false, roughness: 1, polygonOffset: true, polygonOffsetFactor: -6, polygonOffsetUnits: -6 }), 700);
    this.scars.receiveShadow = true;
    this.scarList = [];                  // {t, who, m}
    this.runners = {};
    for (const m of this.machines.values()) {
      const kind = this._kind(m.unit), dress = dressOf('gunner', m.spec.hull.fixed);
      if (this.runners[kind]) continue;
      const cloth = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1 });
      this.runners[kind] = [...RUN, 'fallen'].map((pose) => {       // a whole stride, and down
        const runner = mesh(crewGeometry(m.side, pose, dress), cloth, 40);
        runner.castShadow = true;
        return runner;
      });
    }
    this.lamps = [0, 1].map(() => { const l = new THREE.PointLight('#ffb35c', 0, 60, 1.6); this.scene.add(l); return l; });
  }

  // ---- taking in events ------------------------------------------------------------

  /** Read the events that have been loaded since the last call. */
  sync() {
    const { replay } = this;
    for (; this.read < replay.events.length; this.read++) this._event(replay.events[this.read], this.read);
    this.shells = [...replay.shells.values()].filter((s) => !s.bomb);        // crews.js flies a mortar's bombs
    this.rounds.clear();
  }

  _event(e, seed) {
    const add = (draw, who = null) => this.bursts.push({ t: e.t, draw, who });
    const shell = this.replay.shells.get(e.shell), size = Math.max(0.35, (shell ? shell.calibre : 50) / 75);
    const ok = Array.isArray(e.pos), unit = this.replay.units.get(e.unit);
    const mine = [e.unit];          // a shot, a hit and a blast are told only where their machine is drawn; a shell's landing always is
    const small = shell && shell.kind && shell.kind !== 'rocket';        // an anti-tank rifle's shot
    if (e.type === 'air') { this._airEvent(e, seed, add); return; }
    if (e.type === 'impact' && e.what === 'water') return;           // fleet.js has the sea splash
    if (e.type === 'sea') { if (e.what === 'struck' && ok) add(this._burst(e.pos, 2.2, seed, true, [0.75, 0.78, 0.76])); return; }
    if (shell && shell.air && this._fromAbove(e, shell, seed, add)) return;
    if (shell && shell.bomb && this._mortar(e, shell, seed, add)) return;
    if (e.type === 'shot' && ok && Array.isArray(e.vel)) {
      const way = norm(e.vel);
      // A gun in a casemate is drawn a little beside the engine's: its flash comes out of the muzzle that is seen.
      const drawn = this.machines.get(e.unit)?.muzzleAt(this.replay.pose(e.unit, e.t), !!e.aft);
      add(shell && shell.kind === 'rocket' ? this._backblast(e.pos, way, seed) : small ? this._puff(e.pos, way, seed) : this._muzzle(drawn || e.pos, way, size, seed), mine);
    } else if (e.type === 'impact' && ok && e.what === 'gone' && shell && shell.ammo === 'he' && this.replay.units.get(shell.by)?.spec.turret.sky) {
      add(this._airburst(e.pos, 1, seed));
    } else if (e.type === 'impact' && ok && e.what !== 'gone' && shell && shell.kind === 'rocket') {
      this._scar(e, 1.4, null); add(this._burst(e.pos, 0.95, seed, true, e.what === 'house' || e.what === 'work' ? [0.62, 0.52, 0.42] : [0.36, 0.3, 0.21]));
    } else if (e.type === 'impact' && ok && e.what !== 'gone') {
      const he = shell && shell.ammo === 'he';
      if (e.what === 'house' || e.what === 'work') add(this._burst(e.pos, he ? size * 1.3 : size * 0.7, seed, he, [0.62, 0.52, 0.42]));
      else { this._scar(e, he ? size * 2.4 : 0.8, null); add(this._burst(e.pos, he ? size * 1.4 : size * 0.75, seed, he, [0.36, 0.3, 0.21])); }
    } else if (e.type === 'hit' && ok) {
      const he = e.result === 'blast' || (shell && shell.ammo === 'he');
      if (shell && shell.kind === 'rocket') { add(this._burst(e.pos, 0.95, seed, true, [0.3, 0.27, 0.23]), mine); add(this._strike(e, 1.1, seed + 1, shell), mine); }
      else if (he) add(this._burst(e.pos, size, seed, true, [0.3, 0.27, 0.23]), mine);
      else add(this._strike(e, size, seed, shell), mine);
    } else if (e.type === 'explode' && ok) { this._scar(e, 5.5, mine); add(this._explosion(e, seed), mine); if (unit && e.turret !== null) this._throw(unit, e, seed); }
    else if (e.type === 'ram' && ok) add(this._burst(e.pos, Math.min(1, (e.speed || 3) / 8), seed, false, [0.45, 0.4, 0.3]), Array.isArray(e.units) ? e.units : null);
    else if (e.type === 'part' && unit && e.state === 'out' && /^(track_[lr]|wheel_[lr]\d+)$/.test(e.part)) this._shed(unit, e);
    else if (e.type === 'status' && unit && !unit.boat && e.status === 'abandoned') this._bail(unit, e, seed);
    else if (e.type === 'burst' && Array.isArray(e.pos) && Array.isArray(e.to) && [...e.pos.slice(0, 2), ...e.to.slice(0, 2)].every(Number.isFinite)) this.volleys.push(e);
  }

  /** What planes do among themselves and what is fired at them (contracts 14.2). */
  _airEvent(e, seed, add) {
    const ok = Array.isArray(e.pos) && e.pos.every(Number.isFinite);
    if (e.what === 'drop' && ok && e.arm === 'rocket' && Array.isArray(e.vel)) add(this._backblast(e.pos, norm(e.vel), seed), [e.unit]);
    else if (e.what === 'hit' && ok) add(this._airburst(e.pos, (this.replay.shells.get(e.shell)?.calibre || 37) < 30 ? 0.38 : 1.15, seed), [e.unit]);
    else if (e.what === 'crash' && ok) { this._scar(e, 6, [e.unit]); add(this._explosion(e, seed), [e.unit]); add(this._burst(e.pos, 1.8, seed + 1, true, [0.36, 0.3, 0.21]), [e.unit]); }
    else if (e.what === 'tracer' && ok && Array.isArray(e.to)) this.volleys.push({ ...e, sky: true, with: 'mg' });
  }

  /** A mortar: a thump at its muzzle, and where its bomb comes down a burst of high explosive sized by it. False for the rest. */
  _mortar(e, shell, seed, add) {
    const k = shell.calibre > 70 ? 1.6 : 0.95;
    if (e.type === 'shot' && Array.isArray(e.vel)) { add(this._thump(this.crews?.muzzle(e.unit, e.t) || e.pos, norm(e.vel), k, seed), [e.unit]); return true; }
    if (e.type !== 'impact' || !Array.isArray(e.pos) || e.what === 'gone') return false;
    const built = e.what === 'house' || e.what === 'work';
    if (!built) this._scar(e, k * 2.2, null);
    add(this._burst(e.pos, k, seed, true, built ? [0.62, 0.52, 0.42] : [0.36, 0.3, 0.21]));
    return true;
  }

  /** A mortar firing: a short flash at the muzzle, a puff that goes up after the bomb, dust about the plate. */
  _thump(p, d, k, seed) {
    const floor = this.ground.floor(p[0], p[1]);
    return (age) => {
      if (age < 0.1) { const f = 1 - age / 0.1; this.glow.add(p[0] + d[0] * 0.2, p[1] + d[1] * 0.2, p[2] + d[2] * 0.2, 0.55 * k * (0.6 + f), seed, 1, 0.72, 0.32, f); this._lamp(p, 6 * k * f); }
      if (age < 2.6) {
        const f = 1 - age / 2.6;
        for (let i = 0; i < 9; i++) {
          const n = noise(seed, i), out = grown(age, 4) * (0.2 + i * 0.2) * k, a = noise(seed, i + 40) * 6.28, wide = (0.12 + age * 0.25) * k;
          this.smoke.add(p[0] + d[0] * out + Math.cos(a) * wide * 0.5 + WIND[0] * age * 0.6, p[1] + d[1] * out + Math.sin(a) * wide * 0.5 + WIND[1] * age * 0.6, p[2] + d[2] * out + age * 0.3,
            (0.12 + grown(age, 1.8) * 0.6 * (0.6 + n)) * k, n * 6.28, 0.83, 0.82, 0.78, 0.5 * f * f);
        }
        for (let i = 0; i < 7; i++) {
          const a = i * 0.9 + noise(seed, i + 9), r = (0.3 + grown(age, 3) * 0.9) * k;
          this.smoke.add(p[0] - d[0] * 0.6 + Math.cos(a) * r, p[1] - d[1] * 0.6 + Math.sin(a) * r, floor + 0.12 + age * 0.2, (0.2 + grown(age, 1.4) * 0.5) * k, a, 0.62, 0.56, 0.43, 0.3 * f * f);
        }
      }
    };
  }

  /** Bombs, rockets and cannon of planes. False for what is drawn as any other shell. */
  _fromAbove(e, shell, seed, add) {
    if (!Array.isArray(e.pos) || e.what === 'gone') return true;
    const mine = [e.unit], cannon = shell.arm.startsWith('cannon');
    if (e.type === 'shot') { const p = e.pos; add((age) => { if (age < 0.06) this.glow.add(p[0], p[1], p[2], 0.9, seed, 1, 0.75, 0.35, 1.2 - age * 16); }, mine); return true; }
    if (cannon || !['impact', 'hit'].includes(e.type)) {
      if (e.type === 'impact') { add(this._burst(e.pos, 0.42, seed, shell.ammo === 'he', [0.5, 0.43, 0.32])); return true; }
      return false;
    }
    const k = shell.arm === 'bomb' ? 3.1 : 1.5;
    this._scar(e, k * 1.9, e.type === 'hit' ? mine : null);
    add(this._burst(e.pos, k, seed, true, [0.34, 0.29, 0.21]), e.type === 'hit' ? mine : null);
    if (shell.arm === 'bomb') add(this._ring(e.pos, seed), e.type === 'hit' ? mine : null);
    return true;
  }

  /** The dust that the blast of a bomb drives out over the ground, and earth that stands in the air. */
  _ring(p, seed) {
    return (age) => {
      if (age > 6) return;
      const f = 1 - age / 6, r = 3 + grown(age, 2.2) * 15;
      for (let i = 0; i < 26; i++) {
        const a = i * 0.2417, n = noise(seed, i + 70), x = p[0] + Math.cos(a) * r * (0.8 + 0.4 * n), y = p[1] + Math.sin(a) * r * (0.8 + 0.4 * n);
        this.smoke.add(x + WIND[0] * age, y + WIND[1] * age, this.ground.height(x, y) + 0.7 + age * 0.3, 1.3 + grown(age, 0.9) * 3, a, 0.58, 0.51, 0.39, 0.42 * f * f);
      }
      for (let i = 0; i < 22; i++) {
        const n = noise(seed, i + 110), a = noise(seed, i + 140) * 6.28, up = 26 * n * (1 - Math.exp(-age * 2.6)) - 1.1 * age * age, out = (1 - n * 0.6) * grown(age, 2) * 4.5;
        if (up > 0) this.smoke.add(p[0] + Math.cos(a) * out + WIND[0] * age, p[1] + Math.sin(a) * out + WIND[1] * age, p[2] + up, 1 + grown(age, 1) * 2.4, a, 0.2 + 0.12 * n, 0.17 + 0.1 * n, 0.12 + 0.08 * n, 0.72 * f * f);
      }
    };
  }

  /** A small shell that bursts in the air: a flash and a dark puff that hangs there. */
  _airburst(p, k, seed) {
    return (age) => {
      if (age < 0.09) this.glow.add(...p, 2.2 * k, seed, 1, 0.8, 0.45, 1.4 - age * 12);
      if (age > 7) return;
      const f = 1 - age / 7;
      for (let i = 0; i < 7; i++) {
        const n = noise(seed, i), a = noise(seed, i + 12) * 6.28, r = grown(age, 5) * (0.5 + n) * k;
        this.smoke.add(p[0] + Math.cos(a) * r + WIND[0] * age, p[1] + Math.sin(a) * r + WIND[1] * age, p[2] + (n - 0.5) * 2 * r, (0.7 + grown(age, 2.4) * 1.5) * k, a, 0.2, 0.19, 0.18, 0.7 * f * f);
      }
    };
  }

  /** Behind a plane: thin smoke from a hurt engine, a leak from a tank, black smoke and flames from a fire; of a wreck, a fire that dies. */
  _trails(t) {
    const { replay } = this, pose = this.pose, spot = (u, at) => { const [w, x, y, z] = pose.rot, [a, b, c] = at, p = 2 * (y * c - z * b), q = 2 * (z * a - x * c), r = 2 * (x * b - y * a); return [pose.pos[0] + a + w * p + y * r - z * q, pose.pos[1] + b + w * q + z * p - x * r, pose.pos[2] + c + w * r + x * q - y * p]; };
    for (const u of replay.planes.values()) {
      if (!u.hurtAt && u.crashed === null) continue;
      if (u.crashed !== null && t >= u.crashed) { this._pyre(u, t); if (t - u.crashed > 9) continue; }
      const life = 9, rate = 48;
      for (let k = Math.max(0, Math.ceil((t - life) * rate)); k <= t * rate; k++) {
        const born = k / rate, age = t - born;
        if (born < (u.hurtAt ?? Infinity) || (u.crashed !== null && born >= u.crashed) || !this.sees([u.id], born) || !replay.aloft(u.id, born)) continue;
        const c = replay.condition(u.id, born), fire = c.fire !== null && c.fire !== undefined, down = c.status !== 'fighting';
        const heavy = fire || (down && c.parts.engine === 'out') ? 1 : c.parts.engine === 'out' ? 0.75 : c.parts.engine === 'damaged' ? 0.4 : c.parts.tank !== 'ok' ? 0.22 : down ? 0.35 : 0;
        if (!heavy) continue;
        replay.pose(u.id, born, pose);
        const leak = !fire && c.parts.engine === 'ok' && c.parts.tank !== 'ok', p = spot(u, leak || fire ? [0, 1.3, -0.2] : [u.spec.kind.nose * 0.6, 0, 0]), n = noise(k, 5), m = noise(k, 6), f = 1 - age / life;
        const dark = leak ? 0.82 : fire ? 0.07 + age * 0.012 : 0.24 + age * 0.02;
        this.smoke.add(p[0] + WIND[0] * age + (n - 0.5) * age * 0.7, p[1] + WIND[1] * age + (m - 0.5) * age * 0.7, p[2] + age * 0.35, (0.95 + grown(age, 0.6) * 2.9) * (0.55 + heavy * 0.6), n * 6.28, dark, dark * 0.97, dark * 0.94, (0.16 + 0.42 * heavy) * f * f * Math.min(1, age * 8 + 0.3));
        if (fire && age < 0.32) { const g = 1 - age / 0.32; this.glow.add(p[0], p[1], p[2], 0.9 * g + 0.3, n * 6, 1, 0.35 + 0.3 * g, 0.08, g); }
      }
    }
  }

  /** The fire of a wreck. */
  _pyre(u, t) {
    if (!this.sees([u.id], t)) return;
    const since = t - u.crashed, at = this.replay.pose(u.id, u.crashed + 0.2, this.pose).pos, weak = 1 - 0.75 * Math.min(1, since / FIRE_FADE), seed = Math.round(u.crashed * 60);
    for (let k = Math.floor(t * 20) - 12; k <= t * 20; k++) {
      const age = t - k / 20, f = 1 - age / 0.6, a = noise(k, seed) * 6.28, r = noise(k, seed + 1) * 1.6 * weak;
      if (f > 0 && f <= 1 && k / 20 >= u.crashed) this.glow.add(at[0] + Math.cos(a) * r, at[1] + Math.sin(a) * r, at[2] + 0.2 + age * 3.5 * weak, (0.4 + 0.6 * f) * weak, a, 1, 0.3 + 0.35 * f, 0.07, 0.75 * f);
    }
    for (let k = Math.floor((t - 11) * 4); k <= t * 4; k++) {
      const born = k / 4, age = t - born, n = noise(k, seed + 2), f = 1 - age / 11, c = 0.09 + age * 0.016 + n * 0.05;
      if (age < 0 || born < u.crashed) continue;
      this.smoke.add(at[0] + WIND[0] * age * (0.7 + age * 0.05), at[1] + WIND[1] * age * (0.7 + age * 0.05), at[2] + 0.5 + grown(age, 0.22) * 15 * (0.5 + 0.5 * weak), (0.7 + grown(age, 0.35) * 3.6) * (0.5 + 0.5 * weak), n * 6.28, c, c * 0.97, c * 0.94, 0.62 * f * weak * Math.min(1, age * 3));
    }
  }

  _scar(e, size, who) {
    const [x, y] = e.pos, n = this.scarList.length;
    if (n >= 700 || this.ground.height(x, y) < this.level) return;
    const m = new THREE.Matrix4(), q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(...this.ground.normal(x, y)));
    q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), noise(n, 8) * 6.28));
    this.scarList.push({ t: e.t, who, m: m.compose(new THREE.Vector3(x, y, this.ground.height(x, y) + 0.06), q, new THREE.Vector3(size, size, 1)) });
  }

  /** Whether something of these machines, at t, is drawn in this view. */
  sees(who, t) {
    if (!who || (this.view !== 'a' && this.view !== 'b')) return true;
    return who.some((id) => this.replay.shown(this.view, id, t));
  }

  // Each of these returns a function that draws the effect at an age.

  _muzzle(p, d, k, seed) {
    const low = p[2] - this.ground.height(p[0], p[1]) < 4, floor = this.ground.height(p[0], p[1]);
    return (age) => {
      if (age < 0.1) {
        const f = 1 - age / 0.1;
        for (let i = 0; i < 5; i++) this.glow.add(p[0] + d[0] * i * 0.65 * k, p[1] + d[1] * i * 0.65 * k, p[2] + d[2] * i * 0.65 * k, (1.5 - i * 0.18) * k * (0.6 + f), seed + i, 1, 0.72, 0.32, f);
        this._lamp(p, 260 * k * f);
      }
      if (age < 2.8) {
        for (let i = 0; i < 12; i++) {
          const n = noise(seed, i), out = (i * 0.28 + grown(age, 4) * (1.2 + n * 3.4)) * k, side = (noise(seed, i + 40) - 0.5) * (0.5 + age) * k;
          this.smoke.add(p[0] + d[0] * out - d[1] * side + WIND[0] * age * 0.6, p[1] + d[1] * out + d[0] * side + WIND[1] * age * 0.6, p[2] + d[2] * out + age * 0.35 + (n - 0.5) * 0.5 * k,
            (0.35 + grown(age, 1.6) * 1.7) * k, n * 6, 0.83, 0.81, 0.75, 0.42 * (1 - age / 2.8) ** 1.5);
        }
        if (low) {
          for (let i = 0; i < 10; i++) {
            const a = i * 0.628 + noise(seed, i + 9), r = (0.8 + grown(age, 3) * 3.4) * k;
            this.smoke.add(p[0] + Math.cos(a) * r, p[1] + Math.sin(a) * r, floor + 0.35 + age * 0.4, (0.5 + grown(age, 1.4) * 1.5) * k, a, 0.62, 0.56, 0.43, 0.24 * (1 - age / 2.8));
          }
        }
      }
    };
  }

  /** A rocket leaving: a flash at both ends of the tube and a cloud thrown out behind the man. */
  _backblast(p, d, seed) {
    const floor = this.ground.height(p[0], p[1]);
    return (age) => {
      if (age < 0.18) {
        const f = 1 - age / 0.18;
        for (let i = 0; i < 6; i++) this.glow.add(p[0] - d[0] * (0.7 + i * 0.6), p[1] - d[1] * (0.7 + i * 0.6), p[2] - d[2] * (0.7 + i * 0.6), 0.45 + i * 0.12, seed + i, 1, 0.6, 0.24, f * (0.7 - i * 0.1));
        this.glow.add(p[0] + d[0] * 0.7, p[1] + d[1] * 0.7, p[2] + d[2] * 0.7, 0.5, seed, 1, 0.8, 0.45, 0.8 * f);
        this._lamp(p, 60 * f);
      }
      if (age < 4) {
        const f = 1 - age / 4;
        for (let i = 0; i < 18; i++) {
          const n = noise(seed, i + 20), out = 0.9 + grown(age, 3.5) * (0.6 + n * 6), side = (noise(seed, i + 60) - 0.5) * (0.4 + grown(age, 2) * 3);
          this.smoke.add(p[0] - d[0] * out - d[1] * side + WIND[0] * age * 0.6, p[1] - d[1] * out + d[0] * side + WIND[1] * age * 0.6,
            Math.max(floor + 0.3, p[2] - d[2] * out) + age * 0.3 * n, 0.4 + grown(age, 1.4) * 1.5 * (0.5 + n), n * 6.28, 0.8, 0.76, 0.66, 0.5 * f * f);
        }
      }
    };
  }

  /** The puff at an anti-tank rifle's muzzle, and the dust it blows off the ground. */
  _puff(p, d, seed) {
    const floor = this.ground.height(p[0], p[1]);
    return (age) => {
      if (age < 0.09) { const f = 1 - age / 0.09; this.glow.add(p[0] + d[0] * 0.3, p[1] + d[1] * 0.3, p[2] + d[2] * 0.3, 0.7, seed, 1, 0.75, 0.35, f); this._lamp(p, 50 * f); }
      if (age < 1.8) {
        const f = 1 - age / 1.8;
        for (let i = 0; i < 8; i++) {
          const n = noise(seed, i), out = grown(age, 4) * (0.3 + n * 1.8), side = (noise(seed, i + 30) - 0.5) * (0.4 + age);
          this.smoke.add(p[0] + d[0] * out - d[1] * side + WIND[0] * age * 0.5, p[1] + d[1] * out + d[0] * side + WIND[1] * age * 0.5,
            i < 4 ? p[2] + age * 0.3 : floor + 0.15 + age * 0.3, 0.2 + grown(age, 2) * 0.7, n * 6.28, 0.76, 0.71, 0.6, 0.4 * f * f);
        }
      }
    };
  }

  _sparks(p, d, count, speed, seed, spread, age, life = 0.75) {
    if (age > life) return;
    for (let i = 0; i < count; i++) {
      const n = noise(seed, i + 60), v = speed * (0.35 + n), a = noise(seed, i + 90) * 6.28, b = (noise(seed, i + 120) - 0.3) * spread;
      const vx = d[0] * v + Math.cos(a) * b * v, vy = d[1] * v + Math.sin(a) * b * v, vz = d[2] * v + Math.abs(b) * v * 0.7;
      const s = grown(age, 3) / 3, f = 1 - age / (life * (0.5 + n * 0.5));
      if (f > 0) this.glow.add(p[0] + vx * s, p[1] + vy * s, p[2] + vz * s - G / 2 * age * age, 0.05 + 0.05 * n, i, 1, 0.75, 0.35, f * 1.8);
    }
  }

  /** An armour-piercing shell against a machine. */
  _strike(e, k, seed, shell) {
    const p = e.pos, through = e.result === 'through', on = shell ? norm(shell.vel) : [0, 0, 1];
    const away = e.result === 'ricochet' && Array.isArray(e.vel) ? norm(e.vel) : on.map((v, i) => -v * 0.6 + (i === 2 ? 0.5 : 0));
    return (age) => {
      if (age < 0.16) {
        const f = 1 - age / 0.16;
        this.glow.add(...p, (through ? 2.6 : 1.7) * k * (0.5 + f * 0.7), seed, 1, through ? 0.6 : 0.85, through ? 0.25 : 0.6, f * 1.3);
        this._lamp(p, 160 * k * f);
      }
      this._sparks(p, away, e.result === 'track' || e.result === 'wheel' ? 10 : 22, 22, seed, e.result === 'ricochet' ? 0.25 : 0.9, age);
      if (through && age < 0.7) for (let i = 0; i < 4; i++) { const f = 1 - age / 0.7; this.glow.add(p[0] - on[0] * age * 2, p[1] - on[1] * age * 2, p[2] + age * (1 + i * 0.5), (0.5 + age) * k, seed + i, 1, 0.45, 0.12, f * 0.7); }
      if (age < 3) {
        const c = through ? 0.2 : 0.55;
        for (let i = 0; i < 6; i++) this.smoke.add(p[0] + (noise(seed, i) - 0.5) * 1.2 + WIND[0] * age, p[1] + (noise(seed, i + 7) - 0.5) * 1.2 + WIND[1] * age, p[2] + 0.2 + age * (0.6 + i * 0.15), (0.35 + grown(age, 1.2) * 1.6) * k, i, c, c * 0.95, c * 0.88, (through ? 0.5 : 0.3) * (1 - age / 3));
      }
    };
  }

  /** Earth, brick or blast thrown up where a shell lands. */
  _burst(p, k, seed, he, [r, g, b]) {
    const bits = this._bits(p, he ? 14 : 5, he ? 9 * Math.sqrt(k) : 5, seed, 0.09 + 0.05 * k, [r * 0.7, g * 0.7, b * 0.7], 6);
    return (age) => {
      if (he && age < 0.5) {
        const f = 1 - age / 0.5;
        if (age < 0.12) this.glow.add(...p, 4 * k, seed, 1, 0.8, 0.5, 1 - age / 0.12);
        for (let i = 0; i < 8; i++) { const a = i * 0.785 + seed; this.glow.add(p[0] + Math.cos(a) * age * 5 * k, p[1] + Math.sin(a) * age * 5 * k, p[2] + 0.4 + noise(seed, i) * 3 * age * k, (0.7 + age * 2) * k, a, 1, 0.5 * f + 0.1, 0.12 * f, f); }
        this._lamp(p, 320 * k * f * f);
      }
      const life = he ? 4.5 : 2.4;
      if (age < life) {
        const f = 1 - age / life, count = he ? 20 : 10;
        for (let i = 0; i < count; i++) {
          const a = noise(seed, i) * 6.28, n = noise(seed, i + 30), out = grown(age, 2.5) * (0.4 + n * 1.8) * k, up = grown(age, 1.8) * (he ? 1 + 4.5 * n : 0.8 + 2.4 * n) * k;
          const dark = he && i % 2 ? 0.45 : 1;
          this.smoke.add(p[0] + Math.cos(a) * out + WIND[0] * age * 0.8, p[1] + Math.sin(a) * out + WIND[1] * age * 0.8, p[2] + 0.2 + up - age * age * 0.05, (0.5 + grown(age, 1.3) * 1.8) * k, a, r * dark, g * dark, b * dark, 0.6 * f * f);
        }
      }
      bits(age);
    };
  }

  _explosion(e, seed) {
    const p = [e.pos[0], e.pos[1], e.pos[2] + 1];
    const bits = this._bits(p, 34, 13, seed, 0.28, [0.1, 0.1, 0.09], Infinity);
    return (age) => {
      if (age < 0.25) { const f = 1 - age / 0.25; this.glow.add(...p, 15 * (1.2 - f * 0.5), seed, 1, 0.85, 0.6, f * 1.5); }
      this._lamp(p, 700 * Math.max(0, 1 - age / 0.9) ** 2);
      if (age < 1.7) {
        for (let i = 0; i < 26; i++) {
          const n = noise(seed, i), a = noise(seed, i + 30) * 6.28, life = 0.7 + n, f = 1 - age / life, r = grown(age, 4) * (1 + n * 3.5);
          if (f > 0) this.glow.add(p[0] + Math.cos(a) * r, p[1] + Math.sin(a) * r, p[2] + grown(age, 2) * (1 + noise(seed, i + 60) * 7), 1.2 + grown(age, 3) * 2.4, a, 1, 0.25 + 0.4 * f, 0.08 + 0.1 * f, f * 0.85);
        }
      }
      this._sparks(p, [0, 0, 1], 40, 30, seed, 1.6, age, 1.6);
      if (age < LONGEST) {
        for (let i = 0; i < 34; i++) {
          const n = noise(seed, i + 200), a = noise(seed, i + 230) * 6.28, r = grown(age, 1.5) * (0.6 + n * 3.6), up = grown(age, 0.35) * (4 + noise(seed, i + 260) * 17), f = 1 - age / LONGEST, c = 0.07 + age * 0.012 + n * 0.05;
          this.smoke.add(p[0] + Math.cos(a) * r + WIND[0] * age * 1.2, p[1] + Math.sin(a) * r + WIND[1] * age * 1.2, p[2] + up, 1.2 + grown(age, 0.7) * 4, a, c, c * 0.96, c * 0.92, 0.72 * f * Math.min(1, age * 5));
        }
        for (let i = 0; i < 16; i++) {                      // the ring of dust it kicks up
          const a = i * 0.393, r = 2 + grown(age, 1.8) * 9;
          if (age < 4) this.smoke.add(p[0] + Math.cos(a) * r, p[1] + Math.sin(a) * r, this.ground.height(p[0] + Math.cos(a) * r, p[1] + Math.sin(a) * r) + 0.6, 1 + grown(age, 1) * 2.5, a, 0.6, 0.54, 0.42, 0.4 * (1 - age / 4));
        }
      }
      bits(age);
    };
  }

  /** Pieces that fly, land and lie there for `stay` seconds. */
  _bits(p, count, speed, seed, size, color, stay) {
    const bits = [];
    for (let i = 0; i < count; i++) {
      const a = noise(seed, i + 300) * 6.28, n = noise(seed, i + 330), v = [Math.cos(a) * speed * n * 0.7, Math.sin(a) * speed * n * 0.7, speed * (0.45 + noise(seed, i + 360) * 0.7)];
      let s = 0.1;
      const z = (time) => p[2] + v[2] * time - G / 2 * time * time;
      while (s < 6 && z(s) > this.ground.height(p[0] + v[0] * s, p[1] + v[1] * s)) s += 0.05;
      bits.push({ v, s, size: size * (0.4 + noise(seed, i + 390)), spin: 3 + n * 12, color: new THREE.Color(...color).multiplyScalar(0.7 + n * 0.6) });
    }
    return (age) => {
      for (const b of bits) {
        if (age > b.s + stay) continue;
        const s = Math.min(age, b.s), x = p[0] + b.v[0] * s, y = p[1] + b.v[1] * s;
        const z = age < b.s ? p[2] + b.v[2] * s - G / 2 * s * s : this.ground.height(x, y) + b.size * 0.15;
        this._chunk(x, y, z, b.size, s * b.spin, b.color);
      }
    };
  }

  _chunk(x, y, z, size, turn, color) {
    const m = this.chunks;
    if (m.count >= 1500) return;
    this.q ||= new THREE.Quaternion(); this.e ||= new THREE.Euler(); this.v ||= new THREE.Vector3(); this.s ||= new THREE.Vector3(); this.m ||= new THREE.Matrix4();
    m.setMatrixAt(m.count, this.m.compose(this.v.set(x, y, z), this.q.setFromEuler(this.e.set(turn, turn * 0.7, turn * 0.4)), this.s.setScalar(size)));
    m.setColorAt(m.count, color);
    m.count += 1;
  }

  _lamp(p, power) {
    const l = this.lamps[0].intensity <= this.lamps[1].intensity ? this.lamps[0] : this.lamps[1];
    if (power > l.intensity) { l.intensity = power; l.position.set(p[0], p[1], p[2] + 1); }
  }

  /** The way a turret flies when the ammunition goes up. */
  _throw(unit, e, seed) {
    const machine = this.machines.get(unit.id), pose = this.replay.pose(unit.id, e.t), root = new THREE.Quaternion(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    const from = new THREE.Vector3(...machine.turretAt).applyQuaternion(root).add(new THREE.Vector3(...pose.pos));
    const first = root.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), pose.turret));
    const v = Array.isArray(e.turret) && e.turret.length === 3 && e.turret.every(Number.isFinite) ? [...e.turret] : [0, 0, 8];
    const rest = machine.turretHalf[2] * 0.9, floor = (x, y) => this.ground.height(x, y) + rest;
    const clear = unit.spec.hull.length * 0.75 + 1, flat = Math.hypot(v[0], v[1]), time = 2 * v[2] / G + 0.15;
    const a = flat > 0.3 ? Math.atan2(v[1], v[0]) : noise(seed, 1) * 6.28, speed = Math.max(flat, clear / Math.max(0.5, time));
    v[0] = Math.cos(a) * speed; v[1] = Math.sin(a) * speed;
    const steps = [], dt = 1 / 30, p = from.clone();
    let landed = null;
    for (let n = 0; n < 240; n++) {
      steps.push(p.clone());
      v[2] -= G * dt;
      p.x += v[0] * dt; p.y += v[1] * dt; p.z += v[2] * dt;
      if (p.z < floor(p.x, p.y)) {
        p.z = floor(p.x, p.y);
        landed ??= n * dt;
        v[2] = v[2] < -2.5 ? -v[2] * 0.22 : 0; v[0] *= 0.45; v[1] *= 0.45;
        if (Math.hypot(...v) < 0.4) { steps.push(p.clone()); break; }
      }
    }
    // It tumbles about a level axis and comes down on its roof, lying as the ground lies.
    const axis = new THREE.Vector3(-Math.sin(a), Math.cos(a), 0), up = new THREE.Vector3(0, 0, 1).applyQuaternion(first);
    const last = new THREE.Quaternion().setFromUnitVectors(up, new THREE.Vector3(...this.ground.normal(p.x, p.y)).negate()).multiply(first);
    this.flights.set(unit.id, { t: e.t, steps, dt, first, last, axis, landed: landed || 1, turns: noise(seed, 2) < 0.5 ? 1 : 0, pos: new THREE.Vector3(), rot: new THREE.Quaternion() });
  }

  /** Where a thrown turret is, or null while it is still on. */
  flight(id, t) {
    const f = this.flights.get(id);
    if (!f || t < f.t) return null;
    const n = (t - f.t) / f.dt, i = Math.min(Math.floor(n), f.steps.length - 1), j = Math.min(i + 1, f.steps.length - 1);
    f.pos.lerpVectors(f.steps[i], f.steps[j], Math.min(1, n - i));
    const s = Math.min(1, (t - f.t) / f.landed);
    f.rot.slerpQuaternions(f.first, f.last, s * s * (3 - 2 * s));
    if (f.turns && s < 1) f.rot.premultiply(new THREE.Quaternion().setFromAxisAngle(f.axis, s * Math.PI * 2));
    return f;
  }

  /** A broken track, left lying behind its machine. */
  _shed(unit, e) {
    if (this.belts.some((b) => b.unit === unit.id && b.part === e.part)) return;
    if (e.part.startsWith('wheel')) return this._lose(unit, e);
    const machine = this.machines.get(unit.id), side = e.part === 'track_l' ? 1 : -1, L = unit.spec.hull.length, w = unit.spec.tracks.width * 0.48;
    if (!machine.belts || !machine.belts.length) return;
    const pos = [], uv = [], index = [], n = 16;
    for (let i = 0; i <= n; i++) {
      const s = i / n, bend = side * s * s * 0.9;
      for (const k of [1, -1]) {
        const [x, y] = this.replay.toWorld(unit.id, e.t, [L * (0.3 - 1.35 * s), side * unit.gauge / 2 + bend + k * w, 0]);
        pos.push(x, y, this.ground.height(x, y) + 0.09 + Math.max(0, Math.sin(s * 9)) * 0.05); uv.push(k > 0 ? 0 : 1, s * L * 1.35 / 0.17);
      }
      if (i < n) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(index); g.computeVertexNormals();
    const map = machine.belts[0].material.map.clone();
    map.needsUpdate = true; map.offset.set(0, 0);
    const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map, side: THREE.DoubleSide, roughness: 0.8, metalness: 0.3, polygonOffset: true, polygonOffsetFactor: -8, polygonOffsetUnits: -8 }));
    mesh.receiveShadow = true; mesh.visible = false;
    this.scene.add(mesh);
    this.belts.push({ unit: unit.id, part: e.part, t: e.t, mesh });
  }

  /** A wheel that came off, left lying on its side a little way off. */
  _lose(unit, e) {
    const machine = this.machines.get(unit.id), tyre = (machine.tyres || []).find((w) => w.part === e.part);
    if (!tyre) return;
    const own = tyre.geometry;         // of a truck: it has its size already
    const n = this.belts.length, [x, y] = this.replay.toWorld(unit.id, e.t, [tyre.pivot.position.x - (noise(n, 1) - 0.3) * 2.5, tyre.y * (1.5 + noise(n, 2) * 1.5), 0]);
    const w = unit.spec.tracks.width, mesh = new THREE.Mesh(own || machine.rims[0], weatheredMaterial({ ...machine.grime, uBurn: { value: 0 }, uDull: { value: 0 } }));
    if (!own) mesh.scale.set(tyre.r, w, tyre.r);
    mesh.rotation.set(Math.PI / 2 + (noise(n, 3) - 0.5) * 0.2, 0, noise(n, 4) * 6.28);
    mesh.position.set(x, y, this.ground.height(x, y) + w / 2 + 0.03);
    mesh.castShadow = mesh.receiveShadow = true; mesh.visible = false;
    this.scene.add(mesh);
    this.belts.push({ unit: unit.id, part: e.part, t: e.t, mesh });
  }

  /** Those who can still walk get out and run for their own lines. */
  _bail(unit, e, seed) {
    const crew = Object.values(this.replay.condition(unit.id, e.t).crew).filter((s) => s !== 'lost').length;
    for (let i = 0; i < crew; i++) {
      const [x, y] = this.replay.toWorld(unit.id, e.t, [-unit.spec.hull.length * 0.35, (i % 2 ? -1 : 1) * unit.spec.hull.width * 0.9, 0]);
      const home = (unit.side === 'a' ? Math.PI : 0) + (noise(seed, i) - 0.5) * 1.5;
      this.men.push({ unit: unit.id, kind: this._kind(unit), t: e.t + 0.5 + i * RUN_S[0], x, y, way: home, far: 18 + noise(seed, i + 5) * 16, turn: noise(seed, i + 9) - 0.5 });
    }
  }

  // ---- drawing a moment ------------------------------------------------------------

  update(t, camera, distance) {
    const { replay } = this;
    for (const l of this.lamps) l.intensity = 0;
    this.chunks.count = 0;
    for (let i = lastAt(this.bursts, t); i >= 0; i--) { const b = this.bursts[i]; if (this.sees(b.who, b.t)) b.draw(t - b.t); }
    if (replay.planes.size) this._trails(t);
    this._fires(t); this._dust(t); this._tracers(t, camera, distance); this._men(t);
    this.crews?.flying(t, this.view, camera);
    for (const b of this.belts) b.mesh.visible = t >= b.t && this.sees([b.unit], t);
    let n = 0;
    for (let i = 0, last = lastAt(this.scarList, t); i <= last; i++) { const c = this.scarList[i]; if (this.sees(c.who, c.t)) this.scars.setMatrixAt(n++, c.m); }
    this.scars.count = n; this.scars.instanceMatrix.needsUpdate = true;
    this.chunks.instanceMatrix.needsUpdate = true;
    if (this.chunks.instanceColor) this.chunks.instanceColor.needsUpdate = true;
    this.smoke.finish(camera, this.scene.fog); this.glow.finish(camera, this.scene.fog);
  }

  _fires(t) {
    for (const u of this.replay.units.values()) {
      if (!u.fires.length || !this.sees([u.id], t)) continue;
      const machine = this.machines.get(u.id), spot = machine.enginePlace, within = machine.blastPlace || [0.1, 0, 0.7];
      for (const fire of u.fires) {
        const end = fire.end ?? Infinity;
        if (t < fire.t || t > end + 11) continue;
        const seed = Math.round(fire.t * 60), blown = u.blasts.length && t >= u.blasts[0].t, tired = Math.min(1, (t - fire.t) / FIRE_FADE);
        if (t < end) {
          const at = this.replay.toWorld(u.id, t, blown ? within : spot), big = (blown ? 1.35 : 0.8) * (1 - 0.72 * tired);
          for (let k = Math.floor(t * 22) - 13; k <= t * 22; k++) {
            const age = t - k / 22, life = 0.6;
            if (age < 0 || age > life || k / 22 < fire.t) continue;
            const f = 1 - age / life, a = noise(k, seed) * 6.28, r = noise(k, seed + 1) * 0.7 * big;
            this.glow.add(at[0] + Math.cos(a) * r + WIND[0] * age * 0.5, at[1] + Math.sin(a) * r, at[2] + age * 3.2 * big, (0.35 + 0.5 * f) * big, a, 1, 0.3 + 0.35 * f, 0.07, 0.75 * f);
          }
          this._lamp(at, 14 * big * (0.8 + 0.4 * noise(Math.floor(t * 14), seed)));
        }
        const rate = 4.5;
        for (let k = Math.floor((t - 11) * rate); k <= t * rate; k++) {
          const born = k / rate, age = t - born;
          if (age < 0 || born < fire.t || born > end) continue;
          const weak = 1 - 0.65 * Math.min(1, (born - fire.t) / FIRE_FADE), at = this.replay.toWorld(u.id, born, spot), n = noise(k, seed + 2), f = 1 - age / 11, c = 0.09 + age * 0.016 + n * 0.05;
          this.smoke.add(at[0] + WIND[0] * age * (0.7 + age * 0.05) + (n - 0.5) * age * 0.5, at[1] + WIND[1] * age * (0.7 + age * 0.05) + (noise(k, seed + 3) - 0.5) * age * 0.5, at[2] + 0.4 + grown(age, 0.22) * 14 * (0.6 + 0.4 * weak), (0.5 + grown(age, 0.35) * 3.4) * (0.6 + 0.4 * weak), n * 6.28, c, c * 0.97, c * 0.94, 0.62 * f * weak * Math.min(1, age * 3));
        }
      }
    }
  }

  _dust(t) {
    const rate = 6, life = 2.6, pose = this.pose;
    for (const u of this.replay.units.values()) {
      if (!u.gauge) continue;
      for (let k = Math.max(1, Math.floor((t - life) * rate)); k <= t * rate; k++) {
        const born = k / rate, age = t - born;
        if (!this.sees([u.id], born)) continue;
        this.replay.pose(u.id, born, pose);
        if (pose.speed < 1.2 || this.replay.carried(u, born) || this.ground.height(pose.pos[0], pose.pos[1]) < this.level) continue;
        const [w, , , z] = pose.rot, h = 2 * Math.atan2(z, w), c = Math.cos(h), s = Math.sin(h), f = 1 - age / life;
        for (const side of [1, -1]) {
          const n = noise(k, side + 5), b = side * u.gauge / 2, x = pose.pos[0] - c * u.spec.hull.length * 0.45 - s * b, y = pose.pos[1] - s * u.spec.hull.length * 0.45 + c * b;
          this.smoke.add(x + WIND[0] * age * 0.6 + (n - 0.5) * age, y + WIND[1] * age * 0.6, this.ground.height(x, y) + 0.3 + age * (0.3 + n * 0.5), 0.45 + grown(age, 1.1) * 1.9, n * 6.28, 0.6, 0.54, 0.42, Math.min(0.34, pose.speed * 0.045) * f * Math.min(1, age * 6));
        }
      }
    }
  }

  _tracers(t, camera, distance) {
    const m = this.tracers, a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Quaternion(), x = new THREE.Vector3(1, 0, 0), color = new THREE.Color(), mat = new THREE.Matrix4();
    m.count = 0;
    const line = (p0, p1, wide, r, g, bl) => {
      if (m.count >= 400) return;
      if (p0.isVector3) a.copy(p0); else a.set(...p0);
      if (p1.isVector3) b.copy(p1); else b.set(...p1);
      d.subVectors(b, a);
      const long = d.length();
      if (long < 0.01) return;
      const near = Math.max(wide, a.distanceTo(camera.position) * wide * 0.022);
      m.setMatrixAt(m.count, mat.compose(a.add(b).multiplyScalar(0.5), q.setFromUnitVectors(x, d.divideScalar(long)), this.scale(long, near)));
      m.setColorAt(m.count, color.setRGB(r, g, bl)); m.count += 1;
    };
    for (let i = lastAt(this.shells, t); i >= 0; i--) {
      const s = this.shells[i], age = t - s.t;
      if (age > 7.5) break;
      if (!this.sees([s.by], s.t)) continue;           // from an unseen gun it shows only where it lands
      if (s.kind === 'bomb') continue;                 // aircraft.js lets it fall
      if (s.kind) { this._squadShell(s, age, i, line, distance); continue; }
      const stop = s.end ? s.end.t - s.t : 6, now = Math.min(age, stop), k = Math.max(0.5, s.calibre / 75), v = Math.hypot(...s.vel);
      // From a gun in a casemate the tracer leaves the muzzle that is drawn, and is on the file's line 25 m on.
      const muzzle = s.bounced ? null : this.machines.get(s.by)?.muzzleAt(this.replay.pose(s.by, s.t), !!s.aft);
      const path = !muzzle ? (at) => this.replay.path(s, at) : (at) => {
        const p = this.replay.path(s, at), near = Math.max(0, 1 - Math.hypot(...p.map((c, i) => c - s.pos[i])) / 25);
        return p.map((c, i) => c + (muzzle[i] - s.pos[i]) * near);
      };
      if (age <= stop) {
        const head = path(now);
        line(path(Math.max(0, now - 12 / v)), head, 0.09 * k, 1, 0.82, 0.45);
        this.glow.add(...head, Math.max(0.5, distance * 0.006) * k, i, 1, 0.8, 0.45, 0.9);
      }
      for (let n = 0; n < 10; n++) {                       // the streak it leaves in the air
        const from = stop * n / 10, to = Math.min(now, stop * (n + 1) / 10);
        if (to <= from) break;
        const f = Math.exp(-(age - (from + to) / 2) * 3.2) * 0.42;
        if (f > 0.02) line(path(from), path(to), 0.05 * k, f, f * 0.82, f * 0.58);
      }
    }
    this._volleys(t, line, distance);
    m.instanceMatrix.needsUpdate = true;
    if (m.instanceColor) m.instanceColor.needsUpdate = true;
    m.visible = m.count > 0;
  }

  /** What a squad sends: a rocket with its motor alight and a trail that hangs and drifts, or the flat fast tracer
   * of an anti-tank rifle. */
  _squadShell(shell, age, i, line, distance) {
    const stop = shell.end ? shell.end.t - shell.t : 6, now = Math.min(age, stop);
    if (shell.kind !== 'rocket') {
      if (age > stop) return;
      const head = this.replay.path(shell, now), v = Math.hypot(...shell.vel);
      line(this.replay.path(shell, Math.max(0, now - 18 / v)), head, 0.07, 1, 0.9, 0.6);
      this.glow.add(head[0], head[1], head[2], Math.max(0.3, distance * 0.004), i, 1, 0.85, 0.5, 0.9);
      return;
    }
    if (age <= stop) {
      const head = this.replay.path(shell, now), flicker = 0.85 + 0.3 * noise(Math.floor(age * 40), i);
      line(this.replay.path(shell, Math.max(0, now - 0.025)), head, 0.11, 1, 0.6, 0.2);
      this.glow.add(head[0], head[1], head[2], Math.max(0.75, distance * 0.008) * flicker, i, 1, 0.72, 0.3, 1.4);
      this.glow.add(head[0], head[1], head[2], 0.3, i, 1, 0.95, 0.8, 1.5);
    }
    const last = Math.floor(now / TRAIL_EVERY);
    for (let k = Math.max(1, Math.ceil((age - TRAIL_S) / TRAIL_EVERY)); k <= last; k++) {
      const born = k * TRAIL_EVERY, old = age - born, f = 1 - old / TRAIL_S;
      if (f <= 0) continue;
      const p = this.replay.path(shell, born), n = noise(k, i + 17), m = noise(k, i + 41);
      this.smoke.add(p[0] + WIND[0] * old * (0.5 + n * 0.5) + (n - 0.5) * old * 0.8, p[1] + WIND[1] * old * (0.5 + n * 0.5) + (m - 0.5) * old * 0.8,
        p[2] + old * 0.25 + (m - 0.5) * 0.15, 0.26 + grown(old, 1.5) * 0.9 + distance * 0.0006, n * 6.28, 0.86, 0.85, 0.82, 0.34 * f * f * Math.min(1, 0.35 + old * 4));
    }
  }

  /** The shots one `burst` is drawn as: {begin (seconds into it), from, to, mg, seed}. From a squad every man who can
   * fire a rifle or its machine gun does, from where he is; an `mg` burst is a turret's gun, from the event's `pos`. */
  _rounds(e) {
    let out = this.rounds.get(e);
    if (out) return out;
    if (e.sky) {          // at a plane, past it, a little wide
      out = [];
      for (let k = 0; k < 7; k++) {
        const seed = e.t * 60 + k * 7 + e.unit.length, aside = (j) => (noise(seed, j) - 0.5) * 9, far = 1.25;
        const to = e.to.map((c, j) => e.pos[j] + (c - e.pos[j]) * far + aside(j + 1));
        out.push({ begin: k * 0.12, from: e.pos, to, mg: true, seed, flight: Math.hypot(...to.map((c, j) => c - e.pos[j])) / 700, sky: true });
      }
      this.rounds.set(e, out);
      return out;
    }
    const { replay, ground } = this, q = replay.squads.get(e.unit);
    const mg = e.with === 'mg', goal = [e.to[0], e.to[1], Number.isFinite(e.to[2]) ? e.to[2] : ground.height(e.to[0], e.to[1]) + 0.5];
    out = [];
    const shot = (begin, from, spread, heavy) => {
      const seed = e.index * 31 + out.length;
      const x = goal[0] + (noise(seed, 2) - 0.5) * spread, y = goal[1] + (noise(seed, 3) - 0.5) * spread;
      const to = [x, y, Math.max(this.level, ground.height(x, y)) + 0.1], length = Math.hypot(x - from[0], y - from[1], to[2] - from[2]);
      out.push({ begin, from, to, mg: heavy, seed, flight: Math.min(0.45, Math.max(0.06, length / 380)) });
    };
    if (mg && q && q.weapon && this.crews) {          // a tripod's gun, from its own muzzle
      const from = this.crews.muzzle(q.id, e.t + 0.5);
      for (let k = 0; k < MG_ROUNDS; k++) shot(k * MG_PERIOD, from, 4, true);
    }
    if (q && q.n && !mg) {
      const men = replay.menAt(q.id, e.t, this.menBuffer);
      for (let m = 0; m < men.n; m++) {
        const gun = replay.gunAt(q, m, e.t), pose = men.pose[m];
        if (men.state[m] === 2 || pose === 1 || pose === 4 || men.speed[m] > 1.2 || HEAVY.includes(gun) || CREWED.includes(gun)) continue;
        const ahead = MUZZLE_AHEAD[pose], x = men.x[m] + Math.cos(men.face[m]) * ahead, y = men.y[m] + Math.sin(men.face[m]) * ahead;
        const from = [x, y, ground.floor(x, y) + MUZZLE_UP[pose]], begin = shotDelay(e.index, m);
        if (gun === 'mg') for (let k = 0; k < MG_SHOTS; k++) shot(begin * 0.5 + k * 0.11, from, 6, true);
        else shot(begin, from, 6, false);
      }
    }
    if (!out.length) {          // a turret's machine gun, or a squad whose men the files do not give
      const unit = mg && replay.units.get(e.unit), count = mg ? TURRET_SHOTS : 6;
      for (let k = 0; k < count; k++) {
        const begin = (k + noise(e.index, k) * 0.5) / count * 0.9;
        const from = [e.pos[0], e.pos[1], Number.isFinite(e.pos[2]) ? e.pos[2] : ground.height(e.pos[0], e.pos[1]) + 1.1];
        if (unit && replay.condition(unit.id, e.t + begin).status !== 'fighting') break;        // lost during the burst
        if (unit && !unit.boat) this._atMuzzle(unit, e, begin, from, goal);
        shot(begin, from, 7, mg);
      }
    }
    if (replay.end >= e.t + 1) this.rounds.set(e, out);       // in a battle that is being played, where a machine goes next may not be known yet
    return out;
  }

  /** Move `from`, the middle of a turret as the event of a burst has it, to the muzzle drawn beside the gun, on the way
   * to the men, and with the machine to where it is `begin` seconds later. */
  _atMuzzle(unit, e, begin, from, goal) {
    const { hull, turret } = unit.spec, middle = [turret.x, 0, hull.hull_up + (hull.height + turret.height) / 2];
    const then = this.replay.toWorld(unit.id, e.t, middle), now = this.replay.toWorld(unit.id, e.t + begin, middle);
    for (let i = 0; i < 3; i++) from[i] += now[i] - then[i];
    const [ahead, aside] = coaxAt(unit.spec), far = Math.hypot(goal[0] - from[0], goal[1] - from[1]) || 1;
    const dx = (goal[0] - from[0]) / far, dy = (goal[1] - from[1]) / far;
    from[0] += dx * ahead - dy * aside; from[1] += dy * ahead + dx * aside;
    from[2] += (goal[2] - from[2]) * ahead / far;
  }

  /** A burst of rifles or a machine gun: a flash at each muzzle, short tracers that cross the range in a fraction of a
   * second, spread over the second it lasts, and a puff of dust where each lands. Nothing from a unit the view does not see. */
  _volleys(t, line, distance) {
    const [a, b] = this.line3;
    for (let i = lastAt(this.volleys, t); i >= 0; i--) {
      const e = this.volleys[i], age = t - e.t;
      if (age > 2.6) break;
      if (!this.sees([e.unit], e.t)) continue;
      for (const s of this._rounds(e)) {
        const since = age - s.begin;
        if (since < 0) continue;
        const { from, to, flight, seed, mg } = s;
        if (since < 0.07) this.glow.add(from[0], from[1], from[2], Math.max(mg ? 0.55 : 0.36, distance * 0.0016), seed, 1, 0.78, 0.36, 1.2 - since * 10);
        const head = Math.min(1, since / flight), tail = Math.max(0, (since - 0.022) / flight);
        if (tail < 1) {
          a.set(from[0] + (to[0] - from[0]) * tail, from[1] + (to[1] - from[1]) * tail, from[2] + (to[2] - from[2]) * tail);
          b.set(from[0] + (to[0] - from[0]) * head, from[1] + (to[1] - from[1]) * head, from[2] + (to[2] - from[2]) * head);
          if (mg) line(a, b, 0.055, 1, 0.7, 0.2); else line(a, b, 0.032, 1, 0.9, 0.55);
          this.glow.add(b.x, b.y, b.z, Math.max(mg ? 0.17 : 0.12, distance * (mg ? 0.002 : 0.0014)), seed, 1, mg ? 0.7 : 0.85, 0.35, 0.8);      // a bright head, so that it shows from afar
        }
        const land = since - flight;
        if (land > 0 && land < 1.3 && !s.sky) {          // dust kicked up where it lands
          const f = 1 - land / 1.3, n = noise(seed, 5);
          if (land < 0.07) this.glow.add(to[0], to[1], to[2], 0.28, seed, 1, 0.85, 0.5, 1 - land / 0.07);
          const wet = this.ground.height(to[0], to[1]) < this.level ? 0.9 : 0;
          this.smoke.add(to[0] + WIND[0] * land * 0.5, to[1] + WIND[1] * land * 0.5, to[2] + 0.12 + land * 0.55, 0.18 + grown(land, 2.5) * (mg ? 0.8 : 0.55), n * 6.28, wet || 0.64, wet || 0.56, wet || 0.43, 0.55 * f * f);
        }
      }
    }
  }

  /** Which men run from a machine: a side's tank men, or its gunners. */
  _kind(unit) { return `${unit.side}${unit.spec.hull.fixed ? ' gun' : ''}`; }

  scale(long, wide) { this.size ||= new THREE.Vector3(); return this.size.set(long, wide, wide); }

  _men(t) {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(0, 0, 0, 'ZYX'), p = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
    const all = Object.values(this.runners).flat();
    for (const r of all) r.count = 0;
    for (const man of this.men) {
      const age = t - man.t;
      if (age < 0 || !this.sees([man.unit], t)) continue;
      const gone = Math.min(man.far, age * RUN_S[1]), way = man.way + man.turn * gone / man.far, x = man.x + Math.cos(way) * gone, y = man.y + Math.sin(way) * gone;
      const down = Math.min(1, Math.max(0, (age - man.far / RUN_S[1]) / 0.5)), step = gone / strideAt(RUN_S[1]) + noise(Math.round(man.t * 10), 3);
      // He pitches forward as he stops, and then lies.
      const mesh = this.runners[man.kind][down >= 0.6 ? RUN.length : Math.floor((step % 1) * RUN.length)];
      if (mesh.count >= 40) continue;
      p.set(x, y, this.ground.height(x, y));
      mesh.setMatrixAt(mesh.count, m.compose(p, q.setFromEuler(e.set(0, down < 0.6 ? down * 1.6 : 0, way)), one));
      mesh.count += 1;
    }
    for (const r of all) { r.instanceMatrix.needsUpdate = true; r.visible = r.count > 0; }
  }
}
