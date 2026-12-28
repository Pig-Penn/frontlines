// What men of either faction are made of: solids turned and drawn through rings, the
// colours a side dyes its cloth, faces, trunks and limbs, and the belts and straps that
// lie on them. Who wears what is in men.js and, for the second faction, in men2.js.
//
// Each part has its origin at the joint it turns about, and hangs down from it
// (limbs) or stands up on it (body, head); a weapon has its own at the grip and
// points along x. A man looks along x, with his left at +y.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';

// A man of 1.70 m without his helmet: hips at 0.87 m, shoulders 0.49 m across his sleeves, chin a hand above them.
export const THIGH = 0.425, SOLE = 0.455, LIMB = 0.3;         // hip to knee, knee to the ground he stands on; upper arm, and forearm to the grip
export const SKIN = '#c4946f', LEATHER = '#3d3022', BOOT = '#29231c', STEEL = '#2e2f2c', WOOD = '#694628', CANVAS = '#6d6848', OLIVE = '#474d34', BRASS = '#a8843c';

// ---- solids ---------------------------------------------------------------------

/** A smooth solid through rings of points, lowest first, each anticlockwise from above. */
export function shell(rings) {
  const n = rings[0].length, pos = [], index = [], last = (rings.length - 1) * n;
  for (const r of rings) for (const p of r) pos.push(...p);
  for (let k = 0; k < last; k += n) for (let i = 0; i < n; i++) { const j = (i + 1) % n; index.push(k + i, k + j, k + n + j, k + i, k + n + j, k + n + i); }
  for (let i = 1; i + 1 < n; i++) index.push(last, last + i, last + i + 1, 0, i + 1, i);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

/** A ring at height z about (x, y): half as long as `rx`, half as wide as `ry`; `square` makes it boxier. */
export function ring(z, rx, ry, x = 0, y = 0, sides = 8, square = 0) {
  return Array.from({ length: sides }, (_, i) => {
    const a = (i + 0.5) / sides * Math.PI * 2, c = Math.cos(a), s = Math.sin(a), k = 1 + square * 2 * Math.abs(c * s);
    return [x + rx * c * k, y + ry * s * k, z];
  });
}

/** A solid along x through sections [x, height of its middle, height, width], with broken edges: a stock, a receiver. */
export function along(kit, color, sections) {
  return kit.add(shell(sections.map(([x, z, h, w]) => ring(x, h / 2, w / 2, -z, 0, 8, 0.22))).rotateY(Math.PI / 2), color);
}

/** A solid turned about the vertical through [radius, height] points, upwards for its outside; `deep` stretches it along x. */
export function turned(points, sides, deep = 1) {
  return new THREE.LatheGeometry(points.map(([r, h]) => new THREE.Vector2(r, h)), sides).rotateX(Math.PI / 2).scale(deep, 1, 1);
}

/** A roll lying across him. */
export function across(kit, r, long, color, x, y, z, sides = 8) { return kit.rod(r, r, long, color, at(x, y, z, 0, 0, Math.PI / 2), sides); }

// ---- colours --------------------------------------------------------------------

/** A side's cloth. The side is told by dull cloth of its hue, and by a small clear band on helmet and sleeve. Earth colours
 * turn a cold hue to grey, in warm sunlight above all: a cold side is dyed deeper, with less and colder grey in it. */
export function dyes(side) {
  const mix = (other, k, light = 1) => new THREE.Color(side).lerp(new THREE.Color(other), k).multiplyScalar(light);
  const { r, b } = new THREE.Color(side);
  if (b > r) {
    return {
      band: mix('#3f8fe8', 0.5, 1), jacket: mix('#46546a', 0.42, 0.82), dark: mix('#2c3848', 0.5, 0.55), trousers: mix('#434c5a', 0.72, 0.66),
      helmet: mix('#3f4f66', 0.35, 0.8), overall: mix('#3f4c60', 0.42, 0.72), shirt: mix('#8fa6c0', 0.62, 0.8), padding: mix('#262b33', 0.75, 0.8),
    };
  }
  return {
    band: mix('#ffffff', 0.04), jacket: mix('#6b6856', 0.6, 0.76), dark: mix('#57543f', 0.55, 0.5), trousers: mix('#8d8260', 0.86, 0.8),
    helmet: mix('#555a48', 0.5, 0.76), overall: mix('#5a5c58', 0.68, 0.7), shirt: mix('#ada083', 0.74, 0.8), padding: mix('#2f2b26', 0.82, 0.8),
  };
}

// ---- heads ----------------------------------------------------------------------

/** Neck and face, up to where headgear covers them. */
export function face(kit) {
  kit.add(shell([ring(-0.05, 0.05, 0.055, -0.005), ring(0.06, 0.047, 0.05, 0)]), SKIN);
  kit.add(shell([ring(0.006, 0.032, 0.03, 0.052), ring(0.03, 0.066, 0.052, 0.024), ring(0.075, 0.088, 0.07, 0.012), ring(0.13, 0.096, 0.077, 0.006), ring(0.19, 0.088, 0.072, 0)]), SKIN);
  kit.add(shell([ring(0.066, 0.02, 0.017, 0.106, 0, 4), ring(0.125, 0.008, 0.009, 0.096, 0, 4)]), SKIN);            // nose
  kit.box(0.02, 0.1, 0.014, '#8d6446', at(0.094, 0, 0.132));                                 // brow
  kit.box(0.012, 0.045, 0.008, '#8a5744', at(0.09, 0, 0.045));                               // mouth
  for (const s of [1, -1]) {
    kit.box(0.012, 0.022, 0.012, '#2a211b', at(0.092, s * 0.033, 0.112));                    // eyes
    kit.box(0.035, 0.016, 0.045, SKIN, at(0, s * 0.08, 0.1));                                // ears
  }
}

export function headphones(kit, y) {
  for (const s of [1, -1]) kit.add(new THREE.CylinderGeometry(0.042, 0.05, 0.045, 8), STEEL, at(-0.002, s * (y + 0.008), 0.1, s < 0 ? Math.PI : 0));
}

// ---- bodies ---------------------------------------------------------------------

// The chest from belt to collar: height, half its depth, half its width, how far it is set forward.
export const CHEST = [[0.08, 0.102, 0.136, 0], [0.2, 0.111, 0.147, 0], [0.34, 0.126, 0.163, 0.006], [0.43, 0.122, 0.168, 0.002], [0.49, 0.1, 0.168, -0.006], [0.535, 0.076, 0.134, -0.008], [0.575, 0.06, 0.07, -0.004]];

/** Hips to collar. `skirt` is how far a jacket hangs below the belt, `full` how thick its cloth is. */
export function trunk(kit, cloth, trousers, skirt, full = 1) {
  const r = (z, rx, ry, x = 0) => ring(z, rx * full, ry * full, x, 0, 10, 0.12);
  kit.add(shell([r(-0.075, 0.085, 0.122), r(-0.02, 0.108, 0.152, -0.006), r(0.1, 0.101, 0.135)]), trousers);
  if (skirt) kit.add(shell([r(-skirt, 0.142, 0.188, -0.004), r(0.02, 0.129, 0.175, -0.002), r(0.1, 0.104, 0.138)]), cloth);
  kit.add(shell(CHEST.map((c) => r(...c))), cloth);
}

/** A point on the chest (`way` 1) or the back (-1) at a height, `y` to the left of the middle. */
export function onChest(way, y, z, full = 1) {
  let i = 1;
  while (i < CHEST.length - 1 && z > CHEST[i][0]) i++;
  const a = CHEST[i - 1], b = CHEST[i], k = (z - a[0]) / (b[0] - a[0]), of = (n) => (a[n] + (b[n] - a[n]) * k) * (n < 3 ? full : 1);
  let sin = 0, cos = 1, wide = 1;
  for (let n = 0; n < 4; n++) { sin = Math.min(1, Math.abs(y) / (of(2) * wide)); cos = Math.sqrt(1 - sin * sin); wide = 1 + 0.24 * sin * cos; }      // as `ring` has it
  return new THREE.Vector3(of(3) + way * (of(1) * wide * cos + 0.003), y, z);
}

/** A flat strip of leather or cloth along points that lie on him. */
export function strip(kit, color, points, wide, thick = 0.012) {
  const d = new THREE.Vector3(), out = new THREE.Vector3(), side = new THREE.Vector3(), m = new THREE.Matrix4(), middle = new THREE.Vector3();
  for (let i = 0; i + 1 < points.length; i++) {
    d.subVectors(points[i + 1], points[i]);
    const long = d.length();
    d.divideScalar(long);
    middle.addVectors(points[i], points[i + 1]).multiplyScalar(0.5);
    out.set(middle.x * 2, middle.y, Math.max(0, middle.z - 0.5) * 6);                        // away from his middle
    side.crossVectors(d, out).normalize(); out.crossVectors(side, d);
    kit.box(long + thick * 0.6, wide, thick, color, m.makeBasis(d, side.negate(), out).setPosition(middle));
  }
}

/** Half the depth and half the width of a belt round his waist. */
export const WAIST = [0.112, 0.148];

export function belt(kit) {
  kit.add(shell([ring(0.082, ...WAIST, 0, 0, 10, 0.12), ring(0.122, ...WAIST, 0, 0, 10, 0.12)]), LEATHER);
  kit.box(0.012, 0.04, 0.034, BRASS, at(WAIST[0] + 0.001, 0, 0.102));
}

export function collar(kit, color) { kit.add(shell([ring(0.54, 0.074, 0.084, -0.004), ring(0.597, 0.058, 0.062, 0)]), color); }

/** Straps over both shoulders, from belt to belt. */
export function straps(kit, wide = 0.034) {
  const up = [0.12, 0.2, 0.34, 0.43, 0.49];
  for (const y of [0.08, -0.08]) {
    strip(kit, LEATHER, [...up.map((z) => onChest(1, y, z)), new THREE.Vector3(0.04, y, 0.562), new THREE.Vector3(-0.052, y, 0.562), ...up.reverse().map((z) => onChest(-1, y, z))], wide);
    up.reverse();
  }
}

export const down = (kit, color, wide, full = 1) => strip(kit, color, [0.12, 0.2, 0.34, 0.43, 0.51].map((z) => onChest(1, 0, z, full)), wide);      // where a front closes

/** The patch pockets on his chest. */
export function pockets(kit, color, high, z, full = 1) {
  for (const y of [0.07, -0.07]) strip(kit, color, [onChest(1, y, z - high / 2, full), onChest(1, y, z + high / 2, full)], 0.075, 0.014);
}

// ---- limbs ----------------------------------------------------------------------

export function thigh(cloth) {
  return new Kit().add(shell([ring(-THIGH - 0.03, 0.045, 0.045, 0.004), ring(-THIGH, 0.063, 0.06, 0.004), ring(-0.21, 0.079, 0.074), ring(-0.05, 0.089, 0.079, -0.004), ring(0.04, 0.062, 0.056, -0.006)]), cloth);
}

/** Shin and boot. `high` is where the boot or its gaiter ends, `cover` what that is made of. */
export function shin(cloth, high, cover) {
  const kit = new Kit();
  kit.add(shell([ring(high - 0.02, 0.055, 0.053, -0.006), ring(-0.15, 0.065, 0.061, -0.014), ring(-0.02, 0.062, 0.059, 0.002), ring(0.04, 0.044, 0.044, 0.004)]), cloth);
  kit.add(shell([ring(-0.374, 0.046, 0.043, -0.002), ring(-0.335, 0.049, 0.046, -0.004), ring(high, 0.06, 0.057, -0.008)]), cover);
  kit.add(shell([ring(-0.441, 0.133, 0.05, 0.06, 0, 8, 0.12), ring(-0.406, 0.13, 0.051, 0.058, 0, 8, 0.1), ring(-0.372, 0.088, 0.046, 0.022), ring(-0.33, 0.051, 0.048, -0.002)]), BOOT);
  kit.add(shell([ring(-SOLE, 0.137, 0.052, 0.06, 0, 8, 0.12), ring(-SOLE + 0.018, 0.139, 0.054, 0.06, 0, 8, 0.12)]), '#17140f');      // the sole
  return kit;
}

/** The upper arm, with the side's band round it; `rolled`: the sleeve ends in a roll above the elbow. */
export function upper(cloth, band, rolled = false) {
  const kit = new Kit();
  kit.add(shell([ring(-LIMB - 0.02, 0.036, 0.036), ring(-LIMB, 0.048, 0.047), ring(-0.14, 0.054, 0.052), ring(-0.04, 0.061, 0.057), ring(0.012, 0.054, 0.051), ring(0.046, 0.026, 0.026)]), cloth);
  kit.add(shell([ring(-0.18, 0.0565, 0.0545), ring(-0.105, 0.0605, 0.0575)]), band);
  if (rolled) kit.add(shell([ring(-0.31, 0.058, 0.058), ring(-0.25, 0.061, 0.06)]), cloth);
  return kit;
}

/** Forearm and closed hand. `glove` covers the hand and half the arm. */
export function fore(cloth, glove = null) {
  const kit = new Kit(), hand = glove || SKIN, k = glove ? 1.18 : 1;
  kit.add(shell([ring(-0.245, 0.036, 0.034), ring(-0.1, 0.047, 0.046), ring(0, 0.048, 0.047), ring(0.035, 0.034, 0.034)]), cloth);
  if (glove) kit.add(shell([ring(-0.26, 0.036, 0.036), ring(-0.15, 0.056, 0.055)]), glove);
  kit.add(shell([ring(-0.275, 0.025, 0.027), ring(-0.225, 0.026, 0.028)]), hand);
  kit.add(shell([ring(-0.352, 0.024 * k, 0.034 * k, 0.012), ring(-0.33, 0.034 * k, 0.042 * k, 0.01), ring(-0.295, 0.029 * k, 0.043 * k, 0.002), ring(-0.262, 0.024 * k, 0.028 * k)]), hand);
  kit.box(0.036 * k, 0.016 * k, 0.018 * k, hand, at(0.026, 0.026, -0.306, 0, 0.7));                // thumb
  return kit;
}
