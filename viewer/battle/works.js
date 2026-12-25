// Field works (docs/battle-works-contracts.md): sandbag walls, trenches, bunkers, wire and tank
// obstacles, as PLAIN shapes that can be told apart, whole and broken. Finished models are to take their
// place. Everything follows from the time shown: `replay.workAt` says what state a part is in.
//
// A part is built in its own frame: x the way it faces, y to its left, z up, on the ground at its middle.
// `size` is [deep (x), long (y), high]. (fortifications.js has the long ones the other way: x along them.)

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { noise } from './replay.js';

const SACK = ['#b3a077', '#a59168', '#bda983'], EARTH = '#6e5637', CLAY = '#4c3a25', PLANK = '#7d6543', CONCRETE = '#9a988d', DARK = '#1d1c18', IRON = '#55463a', WIRE = '#6d655c';
const HOLES = 24;                  // pieces of trench the ground can be opened for

/** The pieces of trench of an arena: what the ground is opened for. */
export function trenchParts(arena) {
  return (arena.works || []).filter((w) => w.kind === 'trench').flatMap((w) => w.parts.map(([x, y, heading]) => ({ x, y, heading, deep: w.size[0], long: w.size[1] })));
}

/** Leaves out of a picture of the ground what lies over the trenches. `size` is the arena's; call it in `onBeforeCompile`. */
export function openTrenches(shader, arena) {
  const holes = trenchParts(arena).slice(0, HOLES);
  if (!holes.length) return;
  shader.uniforms.holeAt = { value: holes.map((h) => new THREE.Vector4(h.x, h.y, Math.cos(h.heading), Math.sin(h.heading))) };
  shader.uniforms.holeSize = { value: holes.map((h) => new THREE.Vector2(h.deep / 2, h.long / 2 + 0.12)) };
  shader.fragmentShader = shader.fragmentShader
    .replace('#include <common>', `#include <common>\nuniform vec4 holeAt[${holes.length}]; uniform vec2 holeSize[${holes.length}];`)
    .replace('#include <map_fragment>', `vec2 spot = vMapUv * ${arena.size.toFixed(1)};
      for (int i = 0; i < ${holes.length}; i++) { vec2 d = spot - holeAt[i].xy, r = holeAt[i].zw;
        if (abs(d.x * r.x + d.y * r.y) < holeSize[i].x && abs(d.y * r.x - d.x * r.y) < holeSize[i].y) discard; }
      #include <map_fragment>`);
}

/** The shapes of a part, one Kit for each state. `up(x, y)` is how high the ground is there, from its middle. */
const BUILD = {
  wall([deep, long, high], up, seed) {
    const whole = new Kit(), broken = new Kit(), n = 8, layers = 4;
    for (let k = 0; k < layers; k++) for (let i = 0; i < n - (k % 2); i++) {
      const y = (i + 0.5 + (k % 2) / 2) * long / n - long / 2, color = SACK[Math.floor(noise(seed + k, i) * 3)];
      whole.box(deep * (1 - k * 0.1), long / n * 0.96, high / layers, color, at(0, y, up(0, y) + (k + 0.5) * high / layers, 0, 0, (noise(seed, i + k * 9) - 0.5) * 0.12));
      const x = (noise(seed + k, i + 40) - 0.5) * 2.6, by = y + noise(seed + k, i + 60) - 0.5;
      broken.box(deep * 0.7, long / n * 0.96, 0.14, color, at(x, by, up(x, by) + 0.06 + 0.05 * k, 0, 0, noise(seed + k, i + 80) * 3));
    }
    return { whole, broken };
  },
  trench([deep, long, down], up) {
    const whole = new Kit(), n = 4, step = long / n;
    for (let i = 0; i < n; i++) {
      const y = (i + 0.5) * step - long / 2, z = up(0, y);
      whole.box(deep + 0.3, step + 0.3, 0.1, CLAY, at(0, y, z - down));
      for (const side of [-1, 1]) {
        whole.box(0.12, step + 0.05, down + 0.1, PLANK, at(side * (deep / 2 + 0.05), y, up(side * deep / 2, y) - down / 2 + 0.05));
        const x = side * (deep / 2 + 0.5);
        whole.box(0.8, step + 0.1, 0.5, EARTH, at(x, y, up(x, y) + 0.1));
      }
    }
    for (const end of [-1, 1]) whole.box(deep, 0.1, down, EARTH, at(0, end * (long / 2 + 0.12), up(0, end * long / 2) - down / 2 - 0.08));
    return { whole };
  },
  bunker([deep, long, high], up) {
    const low = Math.min(...[-1, 1].flatMap((i) => [-1, 1].map((j) => up(i * deep / 2, j * long / 2)))), make = (hurt) => {
      const kit = new Kit(), color = hurt ? '#7b7970' : CONCRETE;
      kit.box(deep, long, high - 0.35 - low, color, at(0, 0, (high - 0.35 + low) / 2)).box(deep + 0.4, long + 0.4, 0.35, color, at(0, 0, high - 0.175));
      kit.box(0.1, 2.4, 0.35, DARK, at(deep / 2 + 0.01, 0, 1.3)).box(0.1, 0.95, 1.75, DARK, at(-deep / 2 - 0.01, 0, 0.88));
      if (hurt) {
        for (const [x, y, z, l, turn] of [[1, -1.9, 1.2, 1.6, 0.5], [1, 1.7, 0.9, 1.3, -0.7], [1, -1.6, 0.5, 0.9, 1.3]]) kit.box(0.06, 0.14, l, DARK, at(x * deep / 2 + 0.02, y, z, turn));
        kit.box(1.3, 1.1, 0.12, DARK, at(deep / 2 - 0.5, long / 2 - 0.5, high + 0.01, 0, 0, 0.4));
        for (let i = 0; i < 7; i++) kit.box(0.35, 0.45, 0.25, CONCRETE, at(deep / 2 + 0.5 + noise(i, 1), (noise(i, 2) - 0.5) * long, 0.08, 0, 0, i));
      }
      return kit;
    };
    const broken = new Kit();
    for (let i = 0; i < 26; i++) broken.box(0.8 + noise(i, 3) * 1.4, 0.6 + noise(i, 4) * 1.2, 0.3 + noise(i, 5) * 0.3, i % 3 ? CONCRETE : '#75736a', at((noise(i, 6) - 0.5) * (deep + 1), (noise(i, 7) - 0.5) * (long + 1), 0.15 + noise(i, 8) * 0.6, noise(i, 9) - 0.5, noise(i, 10) - 0.5, i));
    broken.box(deep * 0.8, long * 0.55, 0.35, '#86847a', at(-0.3, -0.8, 0.75, 0.22, 0.2)).box(0.5, long * 0.5, 1.2, CONCRETE, at(-deep / 2 + 0.3, 1.2, 0.5));
    return { whole: make(false), cracked: make(true), broken };
  },
  wire([deep, long, high], up, seed) {
    const make = (flat) => {
      const kit = new Kit(), h = flat ? 0.1 : high;
      for (let i = 0; i <= 4; i++) {
        const y = (i / 4 - 0.5) * (long - 0.2), x = (i % 2 - 0.5) * deep * 0.6;
        if (flat) kit.rod(0.04, 0.04, 1.2, IRON, at(x, y, up(x, y) + 0.06, 0, 0, i), 5); else kit.post(0.05, 0.05, 1.25, IRON, at(x, y, up(x, y) + 0.5), 5);
      }
      for (const lane of [-0.35, 0.35]) for (let i = 0; i < 40; i++) {       // two coils, as short straight pieces
        const spot = (k) => { const a = k * 1.05 + seed, y = (k / 40 - 0.5) * long, x = lane * deep + Math.cos(a) * h * 0.45; return new THREE.Vector3(x, y, up(x, y) + h * 0.5 + Math.sin(a) * h * 0.45); };
        const a = spot(i), b = spot(i + 1), d = b.clone().sub(a), m = new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), d.clone().normalize())).setPosition(a.add(b).multiplyScalar(0.5));
        kit.box(d.length(), 0.035, 0.035, WIRE, m);
      }
      return kit;
    };
    return { whole: make(false), broken: make(true) };
  },
  hedgehogs([, , high]) {
    const make = (place) => {
      const kit = new Kit(), dirs = [[1, 1, 1], [1, -1, -1], [-1, 1, -1]];
      for (const d of dirs) {
        const m = new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(...d).normalize())).setPosition(0, 0, high / 2);
        kit.box(high * 1.65, 0.16, 0.16, IRON, m.premultiply(place));
      }
      return kit;
    };
    return { whole: make(at()), broken: make(at(-2.2, 0.6, -0.25, 0.7, 0.5, 0.4)) };
  },
  teeth([deep, , high], up) {
    return { whole: new Kit().post(deep * 0.7, deep * 0.36, high + 0.4, CONCRETE, at(0, 0, high / 2 - 0.2 + up(0, 0), 0, 0, Math.PI / 4), 4) };
  },
};

export class Works3D {
  constructor(scene, replay, ground, arena) {
    this.replay = replay; this.parts = [];
    const paint = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: true });
    (arena.works || []).forEach((work, w) => {
      const build = BUILD[work.kind];
      if (!build) return;                       // a kind this viewer does not know
      work.parts.forEach(([x, y, heading], n) => {
        const z = ground.height(x, y), c = Math.cos(heading), s = Math.sin(heading), shapes = {};
        const kits = build(work.size, (u, v) => ground.height(x + u * c - v * s, y + u * s + v * c) - z, w * 31 + n);
        for (const [state, kit] of Object.entries(kits)) {
          const mesh = shapes[state] = new THREE.Mesh(kit.geometry(), paint);
          mesh.position.set(x, y, z); mesh.rotation.z = heading; mesh.castShadow = mesh.receiveShadow = true; mesh.visible = state === 'whole';
          scene.add(mesh);
        }
        this.parts.push({ id: work.id, n, shapes, state: 'whole' });
      });
    });
  }

  update(t) {
    for (const part of this.parts) {
      const { state } = this.replay.workAt(part.id, part.n, t);
      if (state === part.state) continue;
      part.state = state;
      const shown = part.shapes[state] ? state : 'whole';
      for (const [name, mesh] of Object.entries(part.shapes)) mesh.visible = name === shown;
    }
  }
}
