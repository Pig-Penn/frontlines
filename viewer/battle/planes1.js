// Planes of the first faction that are drawn but not in the game: a dive bomber, a tank hunter with two engines, a torpedo floatplane, an assault glider,
// a transport with a ramp and an observation airship. planes.js shows them and has the parts they share with its three; hangar.js lists all planes. No battle loads this file.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, RUBBER, STEEL } from './tanks.js';
import { GLASS, RUST, SOOTY, pipe, seat, slab } from './coachwork.js';
import { HULL } from './weather.js';
import { between, canopy, foil, hinged, hoop, painted, skin, tub } from './skin.js';
import { INSIDE, barrel, body, coats, cowled, dials, fillet, hang, mast, pod, propeller, radial, rearGun, scoop, tail, wheel, wings } from './planes.js';

export const PLANES1 = {
  dive_bomber: {
    name: 'Dive bomber', versions: ['standard'], length: 9.9, width: 13.0, height: 3.75, up: 1.95,
    prop: { x: 2.5, r: 1.65, blades: 3 }, seats: [{ who: 'pilot', x: -0.1, y: 0, z: -0.24, pose: 'drive', dress: 'tanker' }, { who: 'gunner', x: -1.5, y: 0, z: -0.24, pose: 'drive', dress: 'tanker', turn: Math.PI }],
    points: { engine: [1.7, 0, 0.4], 'tank left': [0, 1.4, -0.7], 'tank right': [0, -1.4, -0.7], tail: [-6.4, 0, 0.4], 'tip left': [-0.4, 5.0, -0.7], 'tip right': [-0.4, -5.0, -0.7] },
  },
  tank_hunter: {
    name: 'Tank hunter', versions: ['standard'], length: 10.6, width: 14.2, height: 3.3, up: 1.6,
    props: [[2.35, 2.35, -0.22], [2.35, -2.35, -0.22]], prop: { x: 2.35, r: 1.35, blades: 3 }, seats: [{ who: 'pilot', x: 0.78, y: 0, z: -0.36, pose: 'drive', dress: 'tanker' }],
    points: { engine: [1.6, 2.35, 0.2], 'engine right': [1.6, -2.35, 0.2], 'tank left': [-0.2, 1.3, -0.2], 'tank right': [-0.2, -1.3, -0.2], tail: [-6.2, 0, 0.4], 'tip left': [-0.2, 5.6, 0], 'tip right': [-0.2, -5.6, 0] },
  },
  torpedo_plane: {
    name: 'Torpedo floatplane', versions: ['standard'], length: 10.35, width: 13.6, height: 4.41, up: 2.56,
    prop: { x: 2.85, r: 1.6, blades: 2 }, seats: [{ who: 'pilot', x: -1.1, y: 0, z: -0.3, pose: 'drive', dress: 'tanker' }, { who: 'gunner', x: -2.3, y: 0, z: -0.3, pose: 'drive', dress: 'tanker', turn: Math.PI }],
    points: { engine: [2.2, 0, 0.4], 'tank left': [0, 1, 1.4], 'tank right': [0, -1, 1.4], tail: [-6.4, 0, 0.4], 'tip left': [0, 5.2, 1.5], 'tip right': [0, -5.2, 1.5] },
  },
  assault_glider: {
    name: 'Assault glider', versions: ['standard'], length: 11.75, width: 17.0, height: 3.4, up: 1.28,
    props: [], prop: { x: 4, r: 1, blades: 2 }, seats: [{ who: 'pilot', x: 2.35, y: 0.36, z: -0.3, pose: 'drive', dress: 'tanker' }, { who: 'second', x: 2.35, y: -0.36, z: -0.3, pose: 'drive', dress: 'tanker' }],
    points: { engine: [3, 0, 0], 'tank left': [0, 1, 1], 'tank right': [0, -1, 1], tail: [-6.8, 0, 0.6], 'tip left': [0, 6.5, 1.2], 'tip right': [0, -6.5, 1.2] },
  },
  transport_plane: {
    name: 'Transport', versions: ['standard'], length: 14.7, width: 21.0, height: 4.9, up: 1.85, ramp: 36,
    props: [[3.42, 3.15, 0.95], [3.42, -3.15, 0.95]], prop: { x: 3.42, r: 1.75, blades: 3 }, seats: [{ who: 'pilot', x: 3.56, y: 0.42, z: 0, pose: 'drive', dress: 'tanker' }, { who: 'second', x: 3.56, y: -0.42, z: 0, pose: 'drive', dress: 'tanker' }],
    points: { engine: [2.5, 3.15, 1.3], 'engine right': [2.5, -3.15, 1.3], 'tank left': [0.4, 1.8, 1.2], 'tank right': [0.4, -1.8, 1.2], tail: [-8.6, 0, 1.0], 'tip left': [0, 8.4, 1.4], 'tip right': [0, -8.4, 1.4] },
  },
  airship: {
    name: 'Observation airship', versions: ['standard'], length: 26.2, width: 10.4, height: 10.1, up: 5.1,
    props: [[-1.15, 3.0, -3.3], [-1.15, -3.0, -3.3]], prop: { x: -1.15, r: 1.05, blades: 2 }, seats: [],
    points: { engine: [0, 3.0, -3.2], 'tank left': [0, 1, 0], 'tank right': [0, -1, 0], tail: [-11, 0, 0], 'tip left': [-9, 5, 0], 'tip right': [-9, -5, 0] },
  },
};

const lerp = (a, b, k) => a + (b - a) * k;

/** Wings bent down and up again on legs in trousers, slats that hold it back in the dive, one great bomb on a crutch. */
function diveBomber(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat } = coats(m);
  const band = body(m, kit, [[1.5, 0, 0.6, 0.6, 0.62], [0.95, 0, 0.58, 0.62, 0.74, 0.88], [0.55, 0, 0.58, 0.62, 0.78, 0.7], [-0.6, 0, 0.58, 0.62, 0.78, 0.64], [-2.1, 0.02, 0.52, 0.62, 0.7, 0.66], [-2.7, 0.05, 0.46, 0.6, 0.6, 0.72],
    [-4.4, 0.16, 0.28, 0.43, 0.4, 0.85], [-6.0, 0.28, 0.13, 0.25, 0.2], [-6.9, 0.36, 0.05, 0.12, 0.08], [-7.05, 0.38, 0.02, 0.05, 0.03]], { open: [2, 4, 2, 8], lines: [0.75, -2.7, -3.4, -4.9] });
  band(-4.1, 0.42, mark); cowled(m, kit, [1.45, 0, 0], 0.95, 0.72, 9, coat, mark);
  for (const s of [1, -1]) for (const z of [-0.4, -0.29]) pipe(kit, [[1.45, s * 0.5, z], [1.1, s * 0.6, z - 0.03], [0.8, s * 0.65, z - 0.03]], 0.042, RUST, 7);
  scoop(kit, [1.35, 0, -0.68], [-0.2, 0, -0.66], 0.24, 0.17, coat(0.95), -1);
  // Two men back to back under tall glass.
  tub(kit, [-2.08, 0.53], 0.46, [-0.26, 0.42], INSIDE); seat(kit, -0.14, 0, 0.14, 0.42); seat(kit, -1.46, 0, 0.14, 0.4, undefined, 0);
  kit.box(0.05, 0.7, 1.3, '#4a4c42', at(-0.72, 0, 0.42)).box(0.08, 0.8, 0.26, '#24251f', at(0.45, 0, 0.42)); dials(kit, 0.405, [[-0.24, 0.46], [0, 0.46], [0.24, 0.46], [-0.12, 0.37], [0.12, 0.37]]);
  const w = 0.49, sill = 0.45, bow = (x, z1, z2) => [x, [[w, sill], [w * 0.95, z1], [w * 0.6, z2]]];
  canopy(kit, panes, [[0.95, [[w, sill], [w * 0.95, 0.53], [w * 0.6, 0.6]]], bow(0.5, 1.0, 1.24), bow(-0.05, 1.05, 1.34), bow(-0.66, 1.04, 1.33), bow(-1.12, 0.98, 1.24)], c(0.85), GLASS, { r: 0.026 });
  pipe(kit, [[-1.12, w, sill + 0.03], [-1.9, w * 0.96, sill], [-2.16, 0.3, sill + 0.03], [-2.16, -0.3, sill + 0.03], [-1.9, -w * 0.96, sill], [-1.12, -w, sill + 0.03]], 0.03, c(0.85)); rearGun(m, kit, -2.16, sill);
  mast(kit, [-0.66, 0, 1.33], [-0.7, 0, 1.8], [-5.85, 0, 1.8]);

  const Y = 2.2, z = (y) => -0.55 - 0.24 * Math.min(y, Y) + 0.15 * Math.max(0, y - Y);
  wings(m, kit, { inner: { at: [0.85, 0, -0.55], chord: 2.55, thick: 0.17 }, outer: { at: [0.3, 6.5, 0], chord: 1.35, thick: 0.1 }, bend: Y, drop: 0.24, rise: 0.15, flap: [2.26, 3.95], aileron: [4.0, 5.95], cut: 5.0 });
  for (const s of [1, -1]) {
    const leg = (x, zz, chord, thick) => foil({ at: [x, s * Y, zz], chord, thick }, 0, 1, true);
    painted(kit, skin([leg(0.72, z(Y) + 0.05, 1.5, 0.2), leg(0.62, z(Y) - 0.25, 1.15, 0.24)]), coat(0.98));
    painted(kit, pod([[0.86, -1.48, 0.05, 0.08, 0.05], [0.72, -1.46, 0.15, 0.22, 0.14], [0.3, -1.44, 0.2, 0.28, 0.2], [-0.25, -1.4, 0.17, 0.24, 0.16], [-0.75, -1.33, 0.08, 0.12, 0.06], [-0.95, -1.3, 0.02, 0.04, 0.02]], s * Y, 14), coat(0.98));
    wheel(m, kit, [0.3, s * Y, -1.55], 0.4, 0.2);
    // Slats against the air, out in the dive.
    for (const y of [2.75, 3.6, 4.45]) kit.box(0.3, 0.03, 0.05, c(0.7), at(0.28, s * y, z(y) - 0.17, 0, 0.5));
    for (const [x, d] of [[0.42, 0.17], [0.33, 0.26], [0.24, 0.35]]) kit.box(0.02, 2.0, 0.055, mark, at(x, s * 3.6, z(3.6) - d, s * 0.15, 0.25));
    barrel(m, kit, [0.72, s * 2.6, z(2.6) + 0.02], 0.7, 0.024);
    tail(m, kit, [{ at: [-5.1, s * 0.06, 0.52], chord: 1.4, thick: 0.1 }, { at: [-5.3, s * 2.1, 0.52], chord: 1.05, thick: 0.09 }, { at: [-5.42, s * 2.3, 0.52], chord: 0.8, thick: 0.04 }], { kind: 'elevator', side: s });
    pipe(kit, [[-5.5, s * 0.14, 0.1], [-5.65, s * 1.3, 0.49]], 0.026, c(0.95), 6);
  }
  tail(m, kit, [{ at: [-4.95, 0, 0.5], chord: 1.95, thick: 0.08 }, { at: [-5.35, 0, 1.4], chord: 1.4, thick: 0.08 }, { at: [-5.6, 0, 1.8], chord: 0.95, thick: 0.05 }], { kind: 'rudder', upright: true });
  fillet(kit, [-3.5, 0.55], [-5.2, 1.1], 0.4, 0.06, coat());
  kit.add(new THREE.CylinderGeometry(0.13, 0.13, 0.1, 12), RUBBER, at(-6.5, 0, -0.05)); pipe(kit, [[-6.3, 0, 0.2], [-6.5, 0, -0.05]], 0.032, STEEL);
  // The bomb hangs in a fork that swings it clear of the propeller.
  hang(m, kit, 'heavy bomb', [-0.05, 0, -1.2], ([x, , zz]) => { for (const s of [1, -1]) pipe(kit, [[-0.9, s * 0.36, -0.74], [-0.1, s * 0.31, zz + 0.02], [x + 0.5, s * 0.27, zz]], 0.028, STEEL, 6); kit.box(0.7, 0.12, 0.24, c(0.7), at(x, 0, -0.86)); });
  propeller(m, (k) => k.rod(0.2, 0.18, 0.24, mark, at(-0.04), 16).rod(0.18, 0.06, 0.2, mark, at(0.18), 16));
  m._number(m.frame, 0.52, at(-3.2, 0.42, 0.14, 0, 0, -0.1), at(-3.2, -0.42, 0.14, 0, 0, 0.1));
}

/** Two engines and one man, all of it round a gun as long as the body: made to fly home on one of them. */
function tankHunter(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat } = coats(m), N = 2.35, H = -0.22;
  const band = body(m, kit, [[3.0, -0.3, 0.1, 0.1, 0.12], [2.88, -0.28, 0.28, 0.26, 0.3, 0.8], [2.3, -0.16, 0.44, 0.46, 0.5, 0.66], [1.75, -0.06, 0.52, 0.58, 0.62, 0.6], [1.2, 0, 0.55, 0.65, 0.7, 0.6], [0.2, 0, 0.55, 0.65, 0.7, 0.6], [-0.9, 0.02, 0.5, 0.62, 0.64, 0.66],
    [-3.2, 0.12, 0.33, 0.45, 0.44, 0.8], [-5.4, 0.26, 0.16, 0.26, 0.2], [-6.7, 0.36, 0.06, 0.13, 0.09], [-6.9, 0.38, 0.02, 0.05, 0.04]], { open: [4, 5, 2, 8], lines: [2.3, -0.9, -1.8, -4.2] });
  band(-3.3, 0.42, mark);
  // Plates round the man, bolted on.
  for (const s of [1, -1]) for (const [x0, x1, y0, y1] of [[2.2, 1.24, 0.47, 0.565], [1.2, 0.2, 0.568, 0.568], [0.16, -0.8, 0.566, 0.525]]) {
    slab(kit, [[x0, s * y0, -0.48], [x1, s * y1, -0.48], [x1, s * y1, 0.28], [x0, s * y0, x0 > 2 ? 0.1 : 0.28]], 0.022, c(1.1), [0, s, 0]);
    for (const z of [-0.4, -0.12, 0.08]) for (const u of [0.07, 0.5, 0.93]) kit.rod(0.02, 0.02, 0.02, c(0.8), at(lerp(x0, x1, u), s * (lerp(y0, y1, u) + 0.025), z, 0, 0, Math.PI / 2), 6);
  }
  tub(kit, [0.21, 1.19], 0.43, [-0.38, 0.42], INSIDE); seat(kit, 0.74, 0, 0.02, 0.42); kit.box(0.05, 0.6, 0.9, '#4a4c42', at(0.32, 0, 0.4, 0, -0.1)); kit.box(0.06, 0.74, 0.26, '#24251f', at(1.16, 0, 0.42)); dials(kit, 1.125, [[-0.2, 0.45], [0, 0.45], [0.2, 0.45], [-0.1, 0.36], [0.1, 0.36]]);
  const bow = (x, z1, z2) => [x, [[0.44, 0.46], [0.41, z1], [0.24, z2]]];
  canopy(kit, panes, [[1.85, [[0.4, 0.42], [0.36, 0.47], [0.2, 0.5]]], bow(1.3, 0.88, 1.06), bow(0.78, 0.94, 1.14), bow(0.26, 0.93, 1.12)], c(0.85), GLASS, { r: 0.028 });
  const ridge = [[0.28, 0.42, 1.12], [-0.3, 0.38, 1.04], [-1.4, 0.26, 0.82], [-2.7, 0.1, 0.58]].map(([x, w, z]) => { const h = lerp(0.3, z, 0.7); return [[x, w, 0.3], [x, w * 0.95, h], [x, w * 0.55, z], [x, 0, z + 0.012], [x, -w * 0.55, z], [x, -w * 0.95, h], [x, -w, 0.3]]; });
  painted(kit, skin(ridge), coat()); mast(kit, [-0.7, 0, 0.95], [-0.75, 0, 1.45], [-5.7, 0, 1.68]);
  // The gun: a long tub under the belly, a barrel past the nose, a brake at its muzzle.
  painted(kit, skin([[2.1, -0.92, 0.1, 0.1, 0.1], [1.95, -0.92, 0.19, 0.2, 0.19, 0.8], [0.4, -0.9, 0.24, 0.3, 0.24, 0.7], [-1.2, -0.84, 0.21, 0.28, 0.22, 0.7], [-2.3, -0.66, 0.05, 0.12, 0.06]].map((h) => hoop(h, 16))), coat(0.94));
  barrel(m, kit, [2.0, 0, -0.92], 1.75, 0.05, 0.42); kit.rod(0.095, 0.095, 0.2, DARK, at(3.68, 0, -0.92), 12); for (const x of [3.63, 3.72]) kit.box(0.03, 0.22, 0.06, SOOTY, at(x, 0, -0.92));

  wings(m, kit, { inner: { at: [1.1, 0, -0.4], chord: 2.7, thick: 0.17 }, outer: { at: [0.55, 7.1, 0], chord: 1.25, thick: 0.1 }, bend: N, rise: 0.1, flap: [3.0, 4.6], aileron: [4.65, 6.5], cut: 5.6 });
  for (const s of [1, -1]) {
    painted(kit, pod([[1.35, H, 0.56, 0.56, 0.56], [0.7, H, 0.53, 0.52, 0.6, 0.9], [-0.6, H - 0.04, 0.42, 0.36, 0.54, 0.85], [-1.9, H - 0.02, 0.2, 0.16, 0.28], [-2.6, H + 0.02, 0.04, 0.04, 0.06]], s * N, 18), coat());
    cowled(m, kit, [1.3, s * N, H], 0.85, 0.65, 7, coat, mark);
    for (const e of [1, -1]) pipe(kit, [[1.32, s * N + e * 0.5, H - 0.22], [0.95, s * N + e * 0.58, H - 0.24], [0.6, s * N + e * 0.6, H - 0.24]], 0.045, RUST, 7);
    scoop(kit, [1.55, s * N, H + 0.6], [0.4, s * N, H + 0.48], 0.14, 0.13, coat(0.98));
    wheel(m, kit, [0.25, s * N, -1.17], 0.43, 0.26); for (const e of [1, -1]) kit.box(0.1, 0.045, 0.6, c(0.75), at(0.3, s * N + e * 0.18, -0.95, 0, 0.1));
    painted(kit, skin([[1.05, 0.5, 0.05], [0.4, 0.7, 0.2], [-0.7, 0.72, 0.22], [-1.9, 0.46, 0.06]].map(([x, w, h]) => [[x, s * 0.3, -0.05], [x, s * (w - 0.12), -0.36 + h], [x, s * w, -0.38], [x, s * 0.3, -0.56]])), coat());
    tail(m, kit, [{ at: [-5.45, s * 0.05, 0.92], chord: 1.25, thick: 0.1 }, { at: [-5.6, s * 2.2, 0.92], chord: 0.95, thick: 0.09 }, { at: [-5.72, s * 2.4, 0.92], chord: 0.7, thick: 0.04 }], { kind: 'elevator', side: s });
  }
  tail(m, kit, [{ at: [-4.95, 0, 0.42], chord: 1.75, thick: 0.1 }, { at: [-5.3, 0, 1.2], chord: 1.35, thick: 0.1 }, { at: [-5.52, 0, 1.7], chord: 0.9, thick: 0.05 }], { kind: 'rudder', upright: true });
  fillet(kit, [-3.4, 0.55], [-5.2, 1.0], 0.4, 0.07, coat());
  kit.add(new THREE.CylinderGeometry(0.14, 0.14, 0.11, 12), RUBBER, at(-6.2, 0, -0.08)); pipe(kit, [[-6.0, 0, 0.2], [-6.2, 0, -0.08]], 0.032, STEEL);
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.16, 0.15, 0.2, mark, at(-0.03), 14).rod(0.15, 0.05, 0.16, mark, at(0.15), 14), place);
  m._number(m.frame, 0.5, at(-2.3, 0.45, 0.1, 0, 0, -0.08), at(-2.3, -0.45, 0.1, 0, 0, 0.08));
}

/** Two wings one over the other, wires between them, two floats, and a torpedo as long as half the plane. */
function torpedoPlane(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat, pale } = coats(m), strut = (a, b, r = 0.04) => pipe(kit, [a, b], r, c(1.02), 7), wire = (a, b) => pipe(kit, [a, b], 0.008, STEEL, 4);
  const band = body(m, kit, [[2.0, 0, 0.52, 0.52, 0.54, 0.9], [1.4, 0, 0.55, 0.55, 0.62, 0.6], [-0.5, 0, 0.56, 0.56, 0.62, 0.5], [-1.7, 0.02, 0.54, 0.56, 0.6, 0.5], [-2.95, 0.06, 0.46, 0.52, 0.54, 0.52], [-5.2, 0.22, 0.24, 0.34, 0.31, 0.62], [-6.8, 0.36, 0.07, 0.16, 0.12, 0.8], [-7.0, 0.38, 0.03, 0.06, 0.05]],
    { open: [2, 4, 2, 8], lines: [0.9, -2.95, -3.8, -4.7] });
  band(-4.2, 0.4, mark);
  kit.rod(0.4, 0.4, 0.06, SOOTY, at(2.02), 18); radial(kit, 2.28, 0.64, 9);
  painted(kit, skin([[2.12, 0.74], [2.2, 0.76], [2.46, 0.74], [2.52, 0.7], [2.44, 0.69], [2.14, 0.71]].map(([x, r]) => hoop([x, 0, r, r, r], 26)), { caps: [false, false] }), (n, p) => (p[0] > 2.44 ? mark : coat(0.95)(n)));
  for (const s of [1, -1]) pipe(kit, [[2.1, s * 0.5, -0.35], [1.7, s * 0.62, -0.42], [0.9, s * 0.66, -0.42]], 0.055, RUST, 8);
  // Two holes in the back to sit in, each with a padded edge and a small screen.
  tub(kit, [-2.93, -0.52], 0.44, [-0.32, 0.4], INSIDE); seat(kit, -1.12, 0, 0.08, 0.42); seat(kit, -2.26, 0, 0.08, 0.38, undefined, 0); kit.box(0.06, 0.74, 0.24, '#24251f', at(-0.6, 0, 0.4)); dials(kit, -0.635, [[-0.2, 0.42], [0, 0.42], [0.2, 0.42]]);
  for (const [x0, x1] of [[-0.48, -0.72], [-1.5, -1.92]]) for (const e of [1, -1]) slab(kit, [[x0, e * 0.46, 0.47], [x1, e * 0.45, 0.47], [x1, 0, 0.6], [x0, 0, 0.6]], 0.02, c(1), [0, 0, 1]);
  for (const s of [1, -1]) for (const [a, b] of [[-0.72, -1.5], [-1.92, -2.9]]) pipe(kit, [[a, s * 0.47, 0.47], [b, s * 0.44, 0.47]], 0.035, '#4a3f2c', 6);
  canopy(kit, panes, [[-0.5, [[0.34, 0.52], [0.28, 0.6], [0.12, 0.64]]], [-0.74, [[0.36, 0.52], [0.3, 0.82], [0.14, 0.9]]]], c(0.85), GLASS, { r: 0.014 }); rearGun(m, kit, -2.95, 0.46);

  const U = 1.42, L = -0.5, up = (y) => U + 0.025 * y, low = (y) => L + 0.045 * y;
  wings(m, kit, { inner: { at: [1.25, 0, U], chord: 1.9, thick: 0.1 }, outer: { at: [1.25, 6.8, 0], chord: 1.75, thick: 0.09 }, rise: 0.025, flap: [0.6, 3.6], aileron: [3.65, 6.3], cut: 5.2 });
  wings(m, kit, { inner: { at: [0.75, 0, L], chord: 1.8, thick: 0.1 }, outer: { at: [0.75, 6.3, 0], chord: 1.6, thick: 0.09 }, rise: 0.045, flap: [0.7, 3.4], aileron: [3.45, 5.8], cut: 5.2 });
  for (const s of [1, -1]) {
    for (const y of [2.3, 4.7]) { strut([1.0, s * y, up(y)], [0.5, s * y, low(y) + 0.05]); strut([-0.2, s * y, up(y)], [-0.65, s * y, low(y) + 0.05]); }
    for (const [a, b] of [[0.55, 2.3], [2.3, 4.7]]) for (const [x, q] of [[1.0, 0.5], [-0.2, -0.65]]) { wire([x, s * a, up(a)], [q, s * b, low(b) + 0.06]); wire([q, s * a, low(a) + 0.06], [x, s * b, up(b)]); }
    strut([1.05, s * 0.55, up(0.5)], [1.15, s * 0.46, 0.45], 0.034); strut([-0.2, s * 0.55, up(0.5)], [-0.35, s * 0.46, 0.45], 0.034); wire([1.05, s * 0.55, up(0.5)], [-0.35, s * 0.46, 0.45]);
    // A float, with its step, on four legs.
    const F = 1.4; painted(kit, pod([[3.35, -1.95, 0.04, 0.04, 0.06], [3.0, -2.02, 0.22, 0.17, 0.26, 0.8], [2.1, -2.1, 0.38, 0.25, 0.4, 0.72], [0.6, -2.12, 0.42, 0.26, 0.44, 0.7], [-0.6, -2.12, 0.42, 0.26, 0.42, 0.7], [-0.62, -2.12, 0.42, 0.26, 0.26, 0.7], [-2.4, -2.06, 0.3, 0.22, 0.2, 0.75], [-3.5, -1.95, 0.05, 0.07, 0.05]], s * F, 18), (n) => (n[2] < -0.3 ? pale : c(1)));
    kit.box(3.4, 0.14, 0.02, '#33352e', at(0.4, s * F, -1.855)); for (const x of [2.1, -1.6]) kit.box(0.14, 0.05, 0.08, STEEL, at(x, s * F, -1.84)); painted(kit, skin([foil({ at: [-3.0, s * F, -2.0], chord: 0.45, thick: 0.12 }, 0, 1, true), foil({ at: [-3.08, s * F, -2.42], chord: 0.36, thick: 0.12 }, 0, 1, true)]), () => c(0.9));
    strut([1.6, s * F, -1.86], [1.35, s * 0.46, -0.5], 0.052); strut([-1.2, s * F, -1.86], [-1.0, s * 0.46, -0.52], 0.052); strut([1.6, s * F, -1.86], [0.4, s * 2.3, low(2.3) - 0.06], 0.036); strut([-1.2, s * F, -1.86], [-0.55, s * 2.3, low(2.3) - 0.04], 0.036); wire([1.6, s * F, -1.86], [-1.0, s * 0.46, -0.52]); wire([-1.2, s * F, -1.86], [1.35, s * 0.46, -0.5]);
    tail(m, kit, [{ at: [-5.35, s * 0.05, 0.5], chord: 1.35, thick: 0.08 }, { at: [-5.45, s * 2.0, 0.5], chord: 1.15, thick: 0.07 }, { at: [-5.62, s * 2.25, 0.5], chord: 0.8, thick: 0.03 }], { kind: 'elevator', side: s });
    strut([-5.8, s * 0.12, 0.12], [-5.85, s * 1.35, 0.47], 0.022); wire([-5.9, s * 1.4, 0.52], [-5.8, 0, 1.75]);
  }
  tail(m, kit, [{ at: [-5.1, 0, 0.48], chord: 1.85, thick: 0.07 }, { at: [-5.45, 0, 1.35], chord: 1.5, thick: 0.07 }, { at: [-5.65, 0, 1.85], chord: 1.05, thick: 0.04 }], { kind: 'rudder', upright: true });
  mast(kit, [0.2, 0, U + 0.12], [0.18, 0, U + 0.5], [-5.95, 0, 1.86]);
  hang(m, kit, 'torpedo', [-0.1, 0, -1.02], ([x, , z]) => { kit.box(1.9, 0.14, 0.16, c(0.7), at(x, 0, -0.7)); for (const e of [0.75, -0.75]) for (const s of [1, -1]) pipe(kit, [[x + e, s * 0.3, -0.58], [x + e, s * 0.24, z + 0.06]], 0.018, STEEL, 5); });
  kit.rod(0.08, 0.08, 0.32, STEEL, at(2.65), 10); propeller(m, (k) => k.rod(0.13, 0.12, 0.18, STEEL, at(-0.02), 12).rod(0.12, 0.04, 0.08, STEEL, at(0.11), 12));
  m._number(m.frame, 0.54, at(-3.45, 0.43, 0.14, 0, 0, -0.1), at(-3.45, -0.43, 0.14, 0, 0, 0.1));
}

/** A box for a squad under a very long wing: no engine, a skid to land on, a door as wide as two men on each side. */
function assaultGlider(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat } = coats(m), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 7);
  const band = body(m, kit, [[4.1, -0.38, 0.26, 0.2, 0.24, 0.7], [3.9, -0.33, 0.5, 0.36, 0.38, 0.55], [3.35, -0.16, 0.74, 0.55, 0.62, 0.42], [2.95, -0.04, 0.82, 0.68, 0.78, 0.38], [1.75, 0, 0.86, 0.86, 0.84, 0.34], [-1.9, 0, 0.86, 0.92, 0.84, 0.34], [-2.9, 0.14, 0.72, 0.78, 0.74, 0.38],
    [-5.0, 0.44, 0.38, 0.46, 0.44, 0.5], [-6.8, 0.68, 0.14, 0.24, 0.22, 0.7], [-7.4, 0.74, 0.05, 0.1, 0.1]], { open: [3, 4, 2, 8], lines: [1.7, -1.9, -2.9, -3.9, -5.6] });
  band(-4.4, 0.45, mark);
  tub(kit, [1.78, 2.92], 0.7, [-0.32, 0.56], INSIDE); for (const s of [1, -1]) seat(kit, 2.31, s * 0.36, 0.08, 0.4); kit.box(0.06, 1.3, 0.24, '#24251f', at(2.86, 0, 0.5)); dials(kit, 2.825, [[-0.4, 0.54], [-0.2, 0.54], [0.2, 0.54], [0.4, 0.54]]);
  canopy(kit, panes, [[3.55, [[0.6, 0.3], [0.52, 0.34], [0.25, 0.38]]], [2.9, [[0.74, 0.54], [0.66, 0.98], [0.34, 1.12]]], [2.35, [[0.77, 0.62], [0.7, 1.1], [0.36, 1.26]]], [1.72, [[0.79, 0.7], [0.74, 1.12], [0.38, 1.3]]]], c(0.88), GLASS, { r: 0.026 });
  painted(kit, skin([[1.76, 0.78, 1.28], [1.2, 0.78, 1.3], [-0.6, 0.72, 1.24], [-2.4, 0.4, 0.98]].map(([x, w, z]) => [[x, w, 0.6], [x, w * 0.95, lerp(0.6, z, 0.75)], [x, w * 0.6, z], [x, -w * 0.6, z], [x, -w * 0.95, lerp(0.6, z, 0.75)], [x, -w, 0.6]])), coat());
  const Z = 1.2;
  wings(m, kit, { inner: { at: [1.35, 0, Z], chord: 2.3, thick: 0.15 }, outer: { at: [1.05, 8.5, 0], chord: 1.15, thick: 0.1 }, bend: 3.4, rise: 0.05, flap: [0.9, 4.0], aileron: [4.1, 7.8], cut: 6.5 });
  for (const s of [1, -1]) {
    strut([0.75, s * 0.86, -0.55], [0.85, s * 3.4, Z + 0.0], 0.05); strut([-0.35, s * 0.86, -0.55], [-0.2, s * 3.4, Z + 0.02], 0.042); strut([0.8, s * 2.1, 0.33], [0.85, s * 2.0, Z], 0.022);
    // The door slides back on a rail; round windows; steps.
    slab(kit, [[0.62, s * 0.868, -0.66], [-1.02, s * 0.868, -0.66], [-1.02, s * 0.868, 0.66], [0.62, s * 0.868, 0.66]], 0.02, c(0.88), [0, s, 0]);
    pipe(kit, [[0.7, s * 0.9, 0.72], [-2.0, s * 0.89, 0.72]], 0.022, STEEL, 6); pipe(kit, [[0.62, s * 0.892, -0.68], [0.62, s * 0.892, 0.68]], 0.014, c(0.6), 5); pipe(kit, [[-1.02, s * 0.892, -0.68], [-1.02, s * 0.892, 0.68]], 0.014, c(0.6), 5); kit.box(0.2, 0.05, 0.04, STEEL, at(0.38, s * 0.91, 0.0));
    for (const x of [1.25, 0.1, -0.5, -1.5]) kit.rod(0.17, 0.17, 0.03, c(0.7), at(x, s * 0.885, 0.32, 0, 0, Math.PI / 2), 16).rod(0.13, 0.13, 0.036, '#3c4a4b', at(x, s * 0.886, 0.32, 0, 0, Math.PI / 2), 16);
    kit.box(1.2, 0.12, 0.03, DARK, at(-0.2, s * 0.92, -0.78));
    tail(m, kit, [{ at: [-5.55, s * 0.05, 0.92], chord: 1.4, thick: 0.08 }, { at: [-5.7, s * 2.3, 0.92], chord: 1.1, thick: 0.07 }, { at: [-5.85, s * 2.5, 0.92], chord: 0.8, thick: 0.03 }], { kind: 'elevator', side: s }); strut([-6.0, s * 0.18, 0.5], [-6.1, s * 1.5, 0.89], 0.026);
  }
  tail(m, kit, [{ at: [-5.2, 0, 0.85], chord: 2.2, thick: 0.08 }, { at: [-5.75, 0, 1.6], chord: 1.7, thick: 0.08 }, { at: [-6.05, 0, 2.1], chord: 1.15, thick: 0.05 }], { kind: 'rudder', upright: true });
  // An ash skid under the floor on rubber blocks, one more under the tail, and the hook for the rope.
  pipe(kit, [[3.6, 0, -0.78], [3.0, 0, -1.14], [2.0, 0, -1.22], [-1.6, 0, -1.22], [-2.2, 0, -1.08]], 0.075, '#7d6540', 8); for (const x of [2.4, 1.2, 0, -1.2]) kit.box(0.16, 0.12, 0.32, RUBBER, at(x, 0, -1.02)); pipe(kit, [[-6.6, 0, 0.46], [-7.0, 0, 0.2]], 0.04, '#7d6540');
  kit.box(0.24, 0.08, 0.1, STEEL, at(4.14, 0, -0.34)).rod(0.05, 0.05, 0.06, DARK, at(4.27, 0, -0.34), 10);
  m._number(m.frame, 0.7, at(-3.55, 0.665, 0.3, 0, 0, -0.16), at(-3.55, -0.665, 0.3, 0, 0, 0.16));
}

/** The inside of a body, seen through an opening: the same hoops, a little smaller, their faces turned inwards. */
function lining(kit, hoops, skip, color) {
  const g = skin(hoops.map((h) => hoop(h, 20)), { skip, crease: 0.5 }), p = g.attributes.position.array, q = g.attributes.normal.array;
  for (let i = 0; i < p.length; i += 9) for (let c = 0; c < 3; c++) { [p[i + c], p[i + 3 + c]] = [p[i + 3 + c], p[i + c]]; [q[i + c], q[i + 3 + c]] = [q[i + 3 + c], q[i + c]]; }
  for (let i = 0; i < q.length; i++) q[i] = -q[i];
  kit.add(g, color);
}

/** A van with wings: a square box with a flat face and square windows, the wing on its roof out of the way, wheels in long boxes at its feet, and a tail held high so that a car can drive in up the ramp. */
function transportPlane(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat } = coats(m), N = 3.15, H = 0.95, Q = 0.25;
  const hoops = [[5.62, -0.3, 0.8, 0.42, 0.62, 0.35], [5.42, -0.28, 1.02, 0.62, 0.8, 0.3], [4.75, -0.1, 1.2, 0.72, 1.02, 0.27], [4.3, 0, 1.25, 0.72, 1.15, Q], [2.86, 0, 1.25, 0.72, 1.15, Q], [2.7, 0, 1.25, 1.15, 1.15, Q], [-2.6, 0, 1.25, 1.15, 1.15, Q], [-5.5, 0.6, 1.02, 0.6, 0.6, 0.3], [-8.0, 0.96, 0.5, 0.3, 0.3, 0.5], [-8.7, 1.02, 0.2, 0.16, 0.16, 0.7]];
  const back = (k, i) => i >= 12 && i < 18 && k === 1, band = body(m, kit, hoops, { open: [[3, 4, 2, 8], [6, 7, 12, 18]], lines: [4.5, 1.6, 0.2, -1.2, -2.55, -4.2, -5.6, -7.0] });
  band(-6.4, 0.5, mark);
  // The hold: lined, boxes tied down at its front, and the ramp behind.
  lining(kit, [[2.6, 0, 1.2, 0.86, 1.09, Q], [-2.6, 0, 1.2, 0.86, 1.09, Q], [-5.45, 0.6, 0.97, 0.52, 0.56, 0.3]], back, INSIDE);
  for (const [x, y, z, l, w, h] of [[1.9, 0.45, -0.7, 1.0, 1.0, 0.7], [1.9, -0.6, -0.8, 0.9, 0.8, 0.5], [1.95, 0.35, -0.1, 0.7, 0.7, 0.45]]) kit.box(l, w, h, '#7d6540', at(x, y, z)).box(l + 0.02, 0.07, h + 0.02, '#4a3f2c', at(x, y + w * 0.25, z)).box(l + 0.02, 0.07, h + 0.02, '#4a3f2c', at(x, y - w * 0.25, z));
  const leaf = (h) => { const low = hoop(h, 20).slice(12, 19); return [...low, ...low.toReversed().map(([x, y, z]) => [x, y * 0.97, z + 0.08])]; };
  m.surfaces.push({ kind: 'ramp', side: 1, ...hinged(m, m.frame, [-2.6, 0, -1.12], [0, 1, 0], HULL, (k) => {
    painted(k, skin([leaf(hoops[6]), leaf(hoops[7])]), (n) => (n[2] > 0.3 ? new THREE.Color(INSIDE) : coat()(n)));
    for (let i = 1; i < 9; i++) { const u = i / 9; k.box(0.05, 2 * lerp(1.02, 0.84, u), 0.04, DARK, at(lerp(-2.6, -5.5, u), 0, lerp(-1.07, 0.08, u), 0, 0.38)); }
  }) });

  // The house in front: a windscreen as in a van, and a roof that runs back into the wing.
  tub(kit, [2.88, 4.28], 0.98, [0, 0.66], INSIDE); for (const s of [1, -1]) seat(kit, 3.52, s * 0.42, 0.38, 0.42); kit.box(0.06, 1.8, 0.26, '#24251f', at(4.2, 0, 0.66)); dials(kit, 4.165, [-0.65, -0.42, -0.2, 0.2, 0.42, 0.65].map((y) => [y, 0.7]));
  canopy(kit, panes, [[4.72, [[1.08, 0.6], [0.9, 0.66], [0.45, 0.68]]], [4.36, [[1.17, 0.65], [1.02, 1.28], [0.56, 1.5]]], [3.6, [[1.19, 0.65], [1.06, 1.36], [0.58, 1.6]]], [2.82, [[1.19, 0.65], [1.06, 1.36], [0.58, 1.6]]]], c(0.88), GLASS, { r: 0.034 });
  painted(kit, skin([[2.86, 1.08, 1.58], [2.1, 1.08, 1.58], [0.6, 0.95, 1.5], [-1.9, 0.6, 1.16]].map(([x, w, z]) => [[x, w, 0.8], [x, w * 0.97, lerp(0.8, z, 0.72)], [x, w * 0.55, z], [x, -w * 0.55, z], [x, -w * 0.97, lerp(0.8, z, 0.72)], [x, -w, 0.8]])), coat());
  for (const s of [1, -1]) kit.rod(0.13, 0.13, 0.04, STEEL, at(5.62, s * 0.5, -0.34), 14).rod(0.1, 0.1, 0.05, '#d8d2b0', at(5.63, s * 0.5, -0.34), 14);
  mast(kit, [1.6, 0, 1.55], [1.5, 0, 2.15], [-7.8, 0, 1.3]);

  const Z = (y) => 1.28 + 0.03 * Math.max(0, y - N);
  wings(m, kit, { inner: { at: [1.95, 0, 1.28], chord: 3.3, thick: 0.16 }, outer: { at: [1.4, 10.5, 0], chord: 1.9, thick: 0.1 }, bend: N, rise: 0.03, flap: [4.1, 6.6], aileron: [6.7, 9.6], cut: 8.4 });
  for (const s of [1, -1]) {
    painted(kit, pod([[2.25, H, 0.66, 0.66, 0.66], [1.4, H, 0.62, 0.6, 0.62, 0.8], [-0.4, H + 0.08, 0.46, 0.36, 0.5, 0.75], [-1.9, H + 0.2, 0.22, 0.12, 0.24, 0.8], [-2.6, H + 0.26, 0.04, 0.03, 0.05]], s * N, 18), coat());
    cowled(m, kit, [2.2, s * N, H], 0.98, 0.74, 7, coat, mark); scoop(kit, [2.6, s * N, H - 0.7], [1.0, s * N, H - 0.56], 0.17, 0.15, coat(0.98), -1);
    for (const e of [1, -1]) pipe(kit, [[2.24, s * N + e * 0.58, H - 0.24], [1.8, s * N + e * 0.68, H - 0.28], [1.2, s * N + e * 0.7, H - 0.28]], 0.055, RUST, 7);
    // Two wheels one behind the other in a box at the foot of the wall.
    painted(kit, pod([[2.0, -0.98, 0.14, 0.1, 0.1, 0.4], [1.5, -1.0, 0.4, 0.34, 0.3, 0.35], [-1.6, -1.0, 0.4, 0.34, 0.3, 0.35], [-2.3, -0.95, 0.14, 0.1, 0.1, 0.4]], s * 1.62, 16), coat(1.04));
    for (const x of [0.65, -0.7]) wheel(m, kit, [x, s * 1.62, -1.35], 0.5, 0.34);
    wheel(m, kit, [4.35, s * 0.2, -1.5], 0.35, 0.18);
    // Square windows, and a door for men in front of the wheels.
    for (const x of [1.95, 1.05, 0.15, -0.75, -1.65]) kit.box(0.5, 0.03, 0.42, c(0.72), at(x, s * 1.245, 0.34)).box(0.4, 0.04, 0.32, '#3c4a4b', at(x, s * 1.247, 0.34));
    slab(kit, [[3.35, s * 1.25, -0.95], [2.6, s * 1.25, -0.95], [2.6, s * 1.25, 0.5], [3.35, s * 1.25, 0.5]], 0.024, c(0.88), [0, s, 0]); kit.box(0.14, 0.05, 0.04, STEEL, at(3.22, s * 1.29, -0.2)).box(0.6, 0.3, 0.05, DARK, at(2.98, s * 1.24, -1.04));
    tail(m, kit, [{ at: [-7.0, s * 0.1, 1.12], chord: 1.75, thick: 0.1 }, { at: [-7.05, s * 3.5, 1.12], chord: 1.55, thick: 0.09 }], { kind: 'elevator', side: s });
    tail(m, kit, [{ at: [-7.15, s * 3.55, 0.3], chord: 1.7, thick: 0.05 }, { at: [-6.85, s * 3.55, 0.55], chord: 2.2, thick: 0.08 }, { at: [-6.95, s * 3.55, 2.65], chord: 2.0, thick: 0.08 }, { at: [-7.25, s * 3.55, 3.0], chord: 1.5, thick: 0.04 }], { kind: 'rudder', upright: true });
    pipe(kit, [[-7.6, s * 0.35, 0.86], [-7.7, s * 2.0, 1.08]], 0.035, c(1.02), 7);
  }
  pipe(kit, [[4.35, 0, -0.95], [4.35, 0, -1.5]], 0.08, STEEL, 10); pipe(kit, [[4.95, 0, -1.0], [4.4, 0, -1.4]], 0.04, STEEL, 7);
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.17, 0.16, 0.22, mark, at(-0.03), 14).rod(0.16, 0.06, 0.16, mark, at(0.15), 14), place);
  m._number(m.frame, 0.7, at(-2.27, 1.256, 0.34), at(-2.27, -1.256, 0.34));
}

/** A great bag of doped cloth over ribs, after the owner's own airship: a cabin under it, two engines that push. */
function airship(m, kit) {
  const c = (k) => m._shade(k), { mark } = coats(m), cloth = m.paint.clone().lerp(new THREE.Color('#cfc7a6'), 0.42), strut = (a, b, r = 0.04) => pipe(kit, [a, b], r, c(0.8), 6);
  const R = [[13.3, 0.22], [13.0, 0.72], [12.1, 1.44], [10.3, 2.3], [7.2, 2.99], [3.1, 3.3], [-1.4, 3.23], [-5.5, 2.75], [-8.9, 2.0], [-11.35, 1.2], [-12.9, 0.48], [-13.1, 0.12]], rAt = (x) => { const k = Math.max(1, R.findIndex(([q]) => q <= x)), a = R[k - 1], b = R[k]; return lerp(a[1], b[1], (x - a[0]) / (b[0] - a[0])); };
  const rings = Array.from({ length: 41 }, (_, i) => { const x = 13.1 - 26.0 * i / 40; let r = 0, w = 0; for (let d = -4; d <= 4; d++) { const q = Math.min(13.3, Math.max(-13.1, x + d * 0.3)); r += rAt(q); w++; } return hoop([x, 0, r / w, r / w, r / w], 32); });
  painted(kit, skin(rings, { crease: 0.6 }), () => cloth);
  const round = (x) => { const k = Math.min(39, Math.max(0, Math.floor((13.1 - x) / 0.65))), u = (13.1 - k * 0.65 - x) / 0.65; return lerp(Math.hypot(rings[k][0][1], rings[k][0][2]), Math.hypot(rings[k + 1][0][1], rings[k + 1][0][2]), u); };
  // The ribs show through the cloth.
  for (let i = 0; i < 16; i++) { const a = i / 16 * 2 * Math.PI; pipe(kit, Array.from({ length: 38 }, (_, k) => { const x = 12.45 - k * 0.65, r = round(x) + 0.02; return [x, r * Math.cos(a), r * Math.sin(a)]; }), 0.028, cloth.clone().multiplyScalar(0.82), 4); }
  for (const x of [10.4, 7.8, 5.2, 2.6, 0, -2.6, -5.2, -7.8]) { const r = round(x) + 0.008; kit.add(new THREE.TorusGeometry(r, 0.022, 4, 40).rotateY(Math.PI / 2), cloth.clone().multiplyScalar(0.8), at(x)); }
  const f = [-6.4, -5.6].map((x) => hoop([x, 0, round(x) + 0.03, round(x) + 0.03, round(x) + 0.03], 32)); painted(kit, skin(f, { caps: [false, false] }), () => mark);
  kit.rod(0.75, 0.2, 0.5, STEEL, at(13.05), 16);
  // Four fins, held by wires.
  for (const s of [1, -1]) {
    tail(m, kit, [{ at: [-7.3, s * 1.9, 0], chord: 4.3, thick: 0.06 }, { at: [-8.6, s * 4.6, 0], chord: 2.9, thick: 0.05 }, { at: [-9.1, s * 5.2, 0], chord: 2.1, thick: 0.03 }], { kind: 'elevator', side: s, hinge: 0.66 });
    tail(m, kit, [{ at: [-7.3, 0, s * 1.9], chord: 4.3, thick: 0.06 }, { at: [-8.6, 0, s * 4.4], chord: 2.9, thick: 0.05 }, { at: [-9.1, 0, s * 5.0], chord: 2.1, thick: 0.03 }], { kind: 'rudder', upright: true, side: s, hinge: 0.66 });
    for (const t of [1, -1]) pipe(kit, [[-9.6, s * 3.8, 0], [-9.6, 0, t * 3.8]], 0.012, STEEL, 4);
  }
  // The cabin: windows all round, a door, a bumper of cane below.
  const Z = -4.0; painted(kit, skin([[3.5, Z - 0.1, 0.3, 0.25, 0.3, 0.6], [3.2, Z, 0.62, 0.55, 0.6, 0.5], [2.5, Z, 0.8, 0.78, 0.74, 0.34], [-2.0, Z, 0.8, 0.78, 0.74, 0.34], [-2.9, Z + 0.1, 0.5, 0.6, 0.5, 0.5], [-3.2, Z + 0.15, 0.2, 0.35, 0.3, 0.6]].map((h) => hoop(h, 20))), () => c(1));
  for (const s of [1, -1]) { for (const x of [2.2, 1.55, 0.9, 0.25, -1.2, -1.7]) slab(kit, [[x + 0.26, s * 0.8, Z + 0.08], [x - 0.26, s * 0.8, Z + 0.08], [x - 0.26, s * 0.775, Z + 0.5], [x + 0.26, s * 0.775, Z + 0.5]], 0.02, '#b9c4bd', [0, s, 0]); slab(kit, [[-0.2, s * 0.8, Z - 0.6], [-0.85, s * 0.8, Z - 0.6], [-0.85, s * 0.79, Z + 0.52], [-0.2, s * 0.79, Z + 0.52]], 0.024, c(0.78), [0, s, 0]);
    slab(kit, [[3.24, s * 0.06, Z + 0.1], [2.72, s * 0.76, Z + 0.1], [2.62, s * 0.72, Z + 0.52], [3.1, s * 0.06, Z + 0.52]], 0.05, '#b9c4bd', [1, s * 0.7, 0.3]);
    for (const x of [2.4, 0.2, -1.9]) { strut([x, s * 0.7, Z + 0.7], [x + 0.5, s * 1.5, -2.9]); strut([x, s * 0.7, Z + 0.7], [x - 0.5, s * 1.5, -2.9]); } }
  painted(kit, skin([[2.6, 0.5], [1.5, 0.62], [-1.6, 0.62], [-2.6, 0.4]].map(([x, w]) => [[x, w, -2.8], [x, w, Z + 0.7], [x, -w, Z + 0.7], [x, -w, -2.8]])), () => c(0.9));
  pipe(kit, [[2.2, 0, Z - 0.7], [1.6, 0, Z - 1.05], [-1.2, 0, Z - 1.05], [-1.9, 0, Z - 0.7]], 0.07, '#7d6540', 8);
  for (const s of [1, -1]) {
    const Y = 3.0; painted(kit, pod([[1.1, -3.3, 0.12, 0.12, 0.12], [0.95, -3.3, 0.33, 0.34, 0.34], [0.2, -3.3, 0.4, 0.42, 0.42], [-0.7, -3.3, 0.28, 0.3, 0.3], [-1.05, -3.3, 0.14, 0.14, 0.14]], s * Y, 16), () => c(1)); kit.rod(0.27, 0.27, 0.03, SOOTY, at(1.02, s * Y, -3.3), 14);
    for (const x of [0.6, -0.4]) { strut([x, s * 2.7, -3.15], [x, s * 0.75, Z + 0.55], 0.05); strut([x, s * (Y - 0.1), -2.95], [x + 0.2, s * 2.45, -2.15], 0.05); }
    pipe(kit, [[0.5, s * 3.36, -3.1], [-0.2, s * 3.5, -3.05]], 0.05, RUST, 7);
  }
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.06, 0.13, 0.2, mark, at(-0.05), 12), place);
  m._number(m.frame, 1.5, at(1.2, 3.335, 0.1), at(1.2, -3.335, 0.1));
}

export const BODIES1 = { dive_bomber: diveBomber, tank_hunter: tankHunter, torpedo_plane: torpedoPlane, assault_glider: assaultGlider, transport_plane: transportPlane, airship };
