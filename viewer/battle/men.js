// What men look like: their bodies, what they wear and what they carry. How they
// stand and move is in squads.js, which puts these parts on one skeleton; so a
// rifleman, a tank's crewman and a gunner share every pose and differ in dress.
//
// Each part has its origin at the joint it turns about, and hangs down from it
// (limbs) or stands up on it (body, head); a weapon has its own at the grip and
// points along x. A man looks along x, with his left at +y.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';

export const THIGH = 0.4, LIMB = 0.3;         // thigh and shin; upper arm and forearm
const SKIN = '#c4946f', LEATHER = '#3d3022', BOOT = '#29231c', STEEL = '#2e2f2c', WOOD = '#694628', CANVAS = '#6d6848', OLIVE = '#474d34', BRASS = '#a8843c';

// ---- solids ---------------------------------------------------------------------

/** A smooth solid through rings of points, lowest first, each anticlockwise from above. */
function shell(rings) {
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
function ring(z, rx, ry, x = 0, y = 0, sides = 8, square = 0) {
  return Array.from({ length: sides }, (_, i) => {
    const a = (i + 0.5) / sides * Math.PI * 2, c = Math.cos(a), s = Math.sin(a), k = 1 + square * 2 * Math.abs(c * s);
    return [x + rx * c * k, y + ry * s * k, z];
  });
}

/** A solid along x through sections [x, height of its middle, height, width], with broken edges: a stock, a receiver. */
function along(kit, color, sections) {
  return kit.add(shell(sections.map(([x, z, h, w]) => ring(x, h / 2, w / 2, -z, 0, 8, 0.22))).rotateY(Math.PI / 2), color);
}

/** A solid turned about the vertical through [radius, height] points, upwards for its outside; `deep` stretches it along x. */
function turned(points, sides, deep = 1) {
  return new THREE.LatheGeometry(points.map(([r, h]) => new THREE.Vector2(r, h)), sides).rotateX(Math.PI / 2).scale(deep, 1, 1);
}

/** A roll lying across him. */
function across(kit, r, long, color, x, y, z, sides = 8) { return kit.rod(r, r, long, color, at(x, y, z, 0, 0, Math.PI / 2), sides); }

// ---- colours --------------------------------------------------------------------

/** A side's cloth. The side is told by dull cloth of its hue, and by a small clear band on helmet and sleeve. Earth colours
 * turn a cold hue to grey, in warm sunlight above all: a cold side is dyed deeper, with less and colder grey in it. */
function dyes(side) {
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
function face(kit) {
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

/** The steel helmet: dome and rim are one turned solid, with a strip in the side's colour and a strap under the chin. */
function helmet(kit, dye) {
  const put = at(-0.004, 0, 0.128, 0, 0.05);
  kit.add(turned([[0.126, 0.002], [0.158, -0.006], [0.162, 0.004], [0.133, 0.03], [0.129, 0.062], [0.112, 0.1], [0.074, 0.13], [0, 0.142]], 14, 1.12), dye.helmet, put);
  kit.add(turned([[0.1345, 0.03], [0.131, 0.064]], 14, 1.12), dye.band, put);
  for (const s of [1, -1]) strip(kit, LEATHER, [[0.012, 0.08, 0.14], [0.03, 0.058, 0.04], [0.05, 0.02, -0.003]].map(([x, y, z]) => new THREE.Vector3(x, s * y, z)), 0.014, 0.008);
}

/** A tank man's padded helmet, close to the skull, with headphones and goggles pushed up. */
function crash(kit, dye) {
  const put = at(-0.008, 0, 0.105, 0, -0.06);
  kit.add(turned([[0.09, -0.01], [0.103, 0], [0.108, 0.05], [0.094, 0.1], [0.055, 0.13], [0, 0.138]], 12, 1.12), dye.padding, put);
  for (const y of [-0.055, 0, 0.055]) {                                                       // the pads that run over the top
    const high = 0.126 - Math.abs(y) * 0.35, pad = (x, k, r) => ring(x, r, r, -high * k, y, 6);
    kit.add(shell([pad(-0.1, 0.68, 0.017), pad(-0.05, 1, 0.021), pad(0.05, 1, 0.021), pad(0.1, 0.68, 0.017)]).rotateY(Math.PI / 2), dye.padding, put);
  }
  headphones(kit, 0.1);
  kit.add(turned([[0.113, 0.026], [0.111, 0.046]], 12, 1.12), dye.band, put);                // the goggles' strap
  for (const s of [1, -1]) {
    kit.rod(0.036, 0.031, 0.034, STEEL, at(0.122, s * 0.038, 0.152, 0, -0.2, s * 0.28), 8);
    kit.rod(0.026, 0.026, 0.006, '#8fa3a0', at(0.141, s * 0.043, 0.156, 0, -0.2, s * 0.28), 8);
  }
}

function headphones(kit, y) {
  for (const s of [1, -1]) kit.add(new THREE.CylinderGeometry(0.042, 0.05, 0.045, 8), STEEL, at(-0.002, s * (y + 0.008), 0.1, s < 0 ? Math.PI : 0));
}

/** A commander's peaked cap, with headphones over it. */
function cap(kit, dye) {
  const put = at(-0.006, 0, 0.152, 0, -0.06);
  kit.add(turned([[0.1, -0.014], [0.1, 0.03]], 12, 1.12), dye.band, put);
  kit.add(turned([[0.1, 0.03], [0.136, 0.066], [0.128, 0.08], [0, 0.092]], 12, 1.1), dye.jacket, put);
  kit.add(shell([ring(0, 0.06, 0.084, 0.005), ring(0.008, 0.055, 0.082, 0)]), BOOT, at(0.098, 0, 0.142, 0, 0.34));      // the peak
  headphones(kit, 0.09);
  kit.add(new THREE.TorusGeometry(0.143, 0.009, 4, 12, Math.PI).rotateX(Math.PI / 2).rotateZ(Math.PI / 2), STEEL, at(-0.012, 0, 0.11));
}

// ---- bodies ---------------------------------------------------------------------

// The chest from belt to collar: height, half its depth, half its width, how far it is set forward.
const CHEST = [[0.08, 0.11, 0.15, 0], [0.2, 0.12, 0.162, 0], [0.34, 0.136, 0.18, 0.006], [0.44, 0.132, 0.19, 0.002], [0.51, 0.108, 0.192, -0.006], [0.555, 0.08, 0.148, -0.008], [0.585, 0.066, 0.075, -0.004]];

/** Hips to collar. `skirt` is how far a jacket hangs below the belt, `full` how thick its cloth is. */
function trunk(kit, cloth, trousers, skirt, full = 1) {
  const r = (z, rx, ry, x = 0) => ring(z, rx * full, ry * full, x, 0, 10, 0.12);
  kit.add(shell([r(-0.075, 0.085, 0.13), r(-0.02, 0.11, 0.16, -0.006), r(0.1, 0.108, 0.148)]), trousers);
  if (skirt) kit.add(shell([r(-skirt, 0.15, 0.206, -0.004), r(0.035, 0.138, 0.196, -0.002), r(0.1, 0.112, 0.152)]), cloth);
  kit.add(shell(CHEST.map((c) => r(...c))), cloth);
}

/** A point on the chest (`way` 1) or the back (-1) at a height, `y` to the left of the middle. */
function onChest(way, y, z, full = 1) {
  let i = 1;
  while (i < CHEST.length - 1 && z > CHEST[i][0]) i++;
  const a = CHEST[i - 1], b = CHEST[i], k = (z - a[0]) / (b[0] - a[0]), of = (n) => (a[n] + (b[n] - a[n]) * k) * (n < 3 ? full : 1);
  let sin = 0, cos = 1, wide = 1;
  for (let n = 0; n < 4; n++) { sin = Math.min(1, Math.abs(y) / (of(2) * wide)); cos = Math.sqrt(1 - sin * sin); wide = 1 + 0.24 * sin * cos; }      // as `ring` has it
  return new THREE.Vector3(of(3) + way * (of(1) * wide * cos + 0.003), y, z);
}

/** A flat strip of leather or cloth along points that lie on him. */
function strip(kit, color, points, wide, thick = 0.012) {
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

function belt(kit) {
  kit.add(shell([ring(0.082, 0.121, 0.163, 0, 0, 10, 0.12), ring(0.122, 0.121, 0.163, 0, 0, 10, 0.12)]), LEATHER);
  kit.box(0.012, 0.04, 0.034, BRASS, at(0.122, 0, 0.102));
}

function collar(kit, color) { kit.add(shell([ring(0.548, 0.08, 0.09, -0.004), ring(0.612, 0.062, 0.066, 0.002)]), color); }

/** Straps over both shoulders, from belt to belt. */
function straps(kit, wide = 0.034) {
  const up = [0.12, 0.2, 0.34, 0.44, 0.51];
  for (const y of [0.09, -0.09]) {
    strip(kit, LEATHER, [...up.map((z) => onChest(1, y, z)), new THREE.Vector3(0.045, y, 0.572), new THREE.Vector3(-0.055, y, 0.572), ...up.reverse().map((z) => onChest(-1, y, z))], wide);
    up.reverse();
  }
}

const down = (kit, color, wide, full = 1) => strip(kit, color, [0.12, 0.2, 0.34, 0.44, 0.52].map((z) => onChest(1, 0, z, full)), wide);      // where a front closes

/** The patch pockets on his chest. */
function pockets(kit, color, high, z, full = 1) {
  for (const y of [0.075, -0.075]) strip(kit, color, [onChest(1, y, z - high / 2, full), onChest(1, y, z + high / 2, full)], 0.075, 0.014);
}

function infantryBody(dye) {
  const kit = new Kit();
  trunk(kit, dye.jacket, dye.trousers, 0.06);
  collar(kit, dye.dark); belt(kit); straps(kit);
  down(kit, dye.dark, 0.016); pockets(kit, dye.dark, 0.03, 0.4);
  for (const s of [1, -1]) for (const y of [0.045, 0.108]) {                                  // ammunition pouches
    const x = 0.128 - y * y * 3.2, turn = s * y * 3.4;
    kit.box(0.05, 0.056, 0.085, LEATHER, at(x, s * y, 0.095, 0, 0, turn)).box(0.056, 0.06, 0.024, BOOT, at(x + 0.002, s * y, 0.136, 0, 0, turn));
  }
  return kit;
}

function overalls(dye, leader) {
  const kit = new Kit(), full = 1.05;
  trunk(kit, dye.overall, dye.overall, 0.03, full);
  collar(kit, dye.dark); belt(kit);
  down(kit, STEEL, 0.016, full); pockets(kit, dye.dark, 0.09, 0.34, full);                    // one long fastener
  kit.box(0.09, 0.045, 0.15, LEATHER, at(0.02, -0.18, 0.02, 0.1)).box(0.03, 0.028, 0.07, WOOD, at(-0.01, -0.176, 0.12, 0, -0.4));      // a pistol in its holster
  if (leader) kit.box(0.1, 0.03, 0.12, LEATHER, at(-0.02, 0.182, 0.02));                      // a map case
  return kit;
}

/** A gunner in shirt and braces, or their commander in his jacket with a map case. */
function gunnerBody(dye, leader) {
  const kit = new Kit();
  trunk(kit, leader ? dye.jacket : dye.shirt, dye.trousers, leader ? 0.06 : 0);
  collar(kit, leader ? dye.dark : dye.shirt); belt(kit);
  if (leader) {
    kit.box(0.11, 0.03, 0.14, LEATHER, at(-0.02, 0.188, 0));                                  // a map case, its strap from the other shoulder
    down(kit, dye.dark, 0.016); pockets(kit, dye.dark, 0.03, 0.4);
    const slant = [[0.12, 0.12], [0.2, 0.07], [0.3, 0.01], [0.4, -0.045], [0.51, -0.1]];
    strip(kit, LEATHER, [...slant.map(([z, y]) => onChest(1, y, z)), new THREE.Vector3(0.04, -0.11, 0.566), new THREE.Vector3(-0.055, -0.11, 0.566), ...slant.reverse().map(([z, y]) => onChest(-1, y, z))], 0.028, 0.014);
  } else straps(kit, 0.026);
  return kit;
}

// ---- limbs ----------------------------------------------------------------------

function thigh(cloth) {
  return new Kit().add(shell([ring(-THIGH - 0.03, 0.045, 0.045, 0.004), ring(-THIGH, 0.064, 0.062, 0.004), ring(-0.2, 0.079, 0.078), ring(-0.02, 0.09, 0.084, -0.004), ring(0.05, 0.062, 0.058, -0.006)]), cloth);
}

/** Shin and boot. `high` is where the boot or its gaiter ends, `cover` what that is made of. */
function shin(cloth, high, cover) {
  const kit = new Kit();
  kit.add(shell([ring(high - 0.02, 0.056, 0.054, -0.006), ring(-0.14, 0.066, 0.062, -0.012), ring(-0.02, 0.063, 0.061, 0.002), ring(0.04, 0.044, 0.044, 0.004)]), cloth);
  kit.add(shell([ring(-0.345, 0.046, 0.043, -0.002), ring(-0.31, 0.049, 0.046, -0.004), ring(high, 0.06, 0.057, -0.008)]), cover);
  kit.add(shell([ring(-0.412, 0.118, 0.048, 0.05, 0, 8, 0.12), ring(-0.38, 0.116, 0.049, 0.05, 0, 8, 0.1), ring(-0.35, 0.082, 0.045, 0.02), ring(-0.31, 0.049, 0.046, -0.002)]), BOOT);
  kit.add(shell([ring(-0.426, 0.122, 0.05, 0.05, 0, 8, 0.12), ring(-0.408, 0.124, 0.052, 0.05, 0, 8, 0.12)]), '#17140f');      // the sole
  return kit;
}

/** The upper arm, with the side's band round it; `rolled`: the sleeve ends in a roll above the elbow. */
function upper(cloth, band, rolled = false) {
  const kit = new Kit();
  kit.add(shell([ring(-LIMB - 0.02, 0.036, 0.036), ring(-LIMB, 0.049, 0.048), ring(-0.14, 0.056, 0.055), ring(-0.035, 0.065, 0.062), ring(0.02, 0.055, 0.053), ring(0.048, 0.028, 0.028)]), cloth);
  kit.add(shell([ring(-0.18, 0.0585, 0.0575), ring(-0.105, 0.0625, 0.0615)]), band);
  if (rolled) kit.add(shell([ring(-0.31, 0.058, 0.058), ring(-0.25, 0.061, 0.06)]), cloth);
  return kit;
}

/** Forearm and closed hand. `glove` covers the hand and half the arm. */
function fore(cloth, glove = null) {
  const kit = new Kit(), hand = glove || SKIN, k = glove ? 1.18 : 1;
  kit.add(shell([ring(-0.245, 0.036, 0.034), ring(-0.1, 0.047, 0.046), ring(0, 0.048, 0.047), ring(0.035, 0.034, 0.034)]), cloth);
  if (glove) kit.add(shell([ring(-0.26, 0.036, 0.036), ring(-0.15, 0.056, 0.055)]), glove);
  kit.add(shell([ring(-0.275, 0.025, 0.027), ring(-0.225, 0.026, 0.028)]), hand);
  kit.add(shell([ring(-0.352, 0.024 * k, 0.034 * k, 0.012), ring(-0.33, 0.034 * k, 0.042 * k, 0.01), ring(-0.295, 0.029 * k, 0.043 * k, 0.002), ring(-0.262, 0.024 * k, 0.028 * k)]), hand);
  kit.box(0.036 * k, 0.016 * k, 0.018 * k, hand, at(0.026, 0.026, -0.306, 0, 0.7));                // thumb
  return kit;
}

// ---- what infantry has on its back ------------------------------------------------

function bottle(kit) {
  kit.add(shell([ring(-0.07, 0.03, 0.04), ring(-0.05, 0.036, 0.052), ring(0.03, 0.034, 0.05), ring(0.06, 0.014, 0.016), ring(0.085, 0.014, 0.016)]), OLIVE, at(-0.07, -0.205, 0.03));
}

/** A full pack with a blanket strapped on top. */
function fullPack() {
  const kit = new Kit(), r = (z, rx, ry, x) => ring(z, rx, ry, x, 0, 8, 0.25);
  kit.add(shell([r(0.2, 0.062, 0.125, -0.2), r(0.24, 0.072, 0.13, -0.205), r(0.44, 0.066, 0.128, -0.2), r(0.475, 0.05, 0.115, -0.192)]), CANVAS);
  kit.box(0.016, 0.23, 0.12, '#5b573b', at(-0.288, 0, 0.4, 0, -0.06));                        // its flap
  across(kit, 0.05, 0.36, '#565a4c', -0.2, 0, 0.515);
  for (const s of [1, -1]) {
    kit.box(0.012, 0.018, 0.17, LEATHER, at(-0.298, s * 0.06, 0.36, 0, -0.03));
    across(kit, 0.053, 0.018, LEATHER, -0.2, s * 0.1, 0.515);
  }
  bottle(kit);
  return kit;
}

/** Light order: a haversack low on the back, a rolled sheet and a spade. */
function lightPack() {
  const kit = new Kit(), r = (z, rx, ry, x) => ring(z, rx, ry, x, 0, 8, 0.25);
  kit.add(shell([r(0.05, 0.042, 0.115, -0.185), r(0.1, 0.055, 0.12, -0.19), r(0.25, 0.045, 0.115, -0.18)]), CANVAS);
  kit.box(0.014, 0.2, 0.09, '#5b573b', at(-0.252, 0, 0.2, 0, -0.12));
  across(kit, 0.042, 0.3, '#5e5a45', -0.18, 0, 0.3);
  kit.box(0.02, 0.12, 0.16, STEEL, at(-0.1, 0.2, 0.02, 0, 0, 1.2)).post(0.013, 0.013, 0.24, WOOD, at(-0.1, 0.2, -0.1), 6);
  bottle(kit);
  return kit;
}

/** What an assistant carries for a rocket launcher: a frame with three rockets, points up. */
function rocketPack() {
  const kit = new Kit();
  kit.box(0.02, 0.28, 0.4, WOOD, at(-0.155, 0, 0.32)).box(0.13, 0.32, 0.07, CANVAS, at(-0.22, 0, 0.15)).box(0.135, 0.33, 0.026, LEATHER, at(-0.222, 0, 0.42));
  for (const y of [0.1, 0, -0.1]) {
    kit.post(0.03, 0.03, 0.24, OLIVE, at(-0.22, y, 0.3), 7);
    kit.add(turned([[0.03, 0], [0.047, 0.05], [0.047, 0.1], [0.026, 0.17], [0, 0.2]], 8), BRASS, at(-0.22, y, 0.41));
  }
  bottle(kit);
  return kit;
}

/** And for an anti-tank rifle: two boxes of long rounds, with a few on a bandolier. */
function roundsPack() {
  const kit = new Kit();
  for (const s of [1, -1]) {
    const y = s * 0.072;
    kit.box(0.1, 0.13, 0.24, OLIVE, at(-0.195, y, 0.29)).box(0.106, 0.136, 0.02, STEEL, at(-0.195, y, 0.37)).box(0.02, 0.06, 0.014, LEATHER, at(-0.195, y, 0.425));
  }
  kit.box(0.03, 0.26, 0.07, CANVAS, at(-0.262, 0, 0.27));
  for (let i = -2; i <= 2; i++) kit.add(turned([[0.014, -0.06], [0.014, 0.04], [0.008, 0.055], [0, 0.1]], 6), BRASS, at(-0.28, i * 0.045, 0.28));
  bottle(kit);
  return kit;
}

// ---- weapons: the right hand at the origin, the left about 0.3 in front -----------

function rifle() {
  const kit = new Kit();
  along(kit, WOOD, [[-0.31, -0.055, 0.115, 0.036], [-0.29, -0.054, 0.122, 0.042], [-0.12, -0.036, 0.074, 0.04], [-0.04, -0.018, 0.05, 0.038], [0.04, -0.004, 0.062, 0.046], [0.3, 0, 0.055, 0.044], [0.5, 0.004, 0.036, 0.034]]);
  kit.box(0.012, 0.04, 0.112, STEEL, at(-0.312, 0, -0.055));                                  // butt plate
  kit.box(0.2, 0.03, 0.026, STEEL, at(0.07, 0, 0.032)).rod(0.0105, 0.009, 0.56, STEEL, at(0.44, 0, 0.022), 7);
  kit.rod(0.007, 0.007, 0.055, STEEL, at(0.01, -0.035, 0.034, 0, 0, Math.PI / 2), 5).box(0.018, 0.018, 0.018, STEEL, at(0.01, -0.066, 0.03));      // bolt
  kit.box(0.075, 0.022, 0.05, STEEL, at(0.1, 0, -0.045)).box(0.07, 0.012, 0.008, STEEL, at(0.025, 0, -0.056));       // magazine, trigger guard
  kit.box(0.014, 0.008, 0.03, STEEL, at(0.7, 0, 0.042)).box(0.03, 0.02, 0.014, STEEL, at(0.2, 0, 0.046));            // sights
  kit.box(0.012, 0.047, 0.05, STEEL, at(0.38, 0, 0.003)).box(0.012, 0.038, 0.04, STEEL, at(0.49, 0, 0.004));
  kit.box(0.5, 0.02, 0.006, LEATHER, at(0.12, 0, -0.064, 0, -0.14));                          // sling
  return kit;
}

function bipod(kit, x, long) {
  for (const s of [1, -1]) kit.post(0.01, 0.01, long, STEEL, at(x, s * long * 0.27, -long * 0.4, s * 0.55), 5).box(0.05, 0.03, 0.014, STEEL, at(x, s * long * 0.53, -long * 0.82));
}

function machineGun() {
  const kit = new Kit(), y = 0.03;
  along(kit, WOOD, [[-0.33, -0.05, 0.13, 0.044], [-0.3, -0.05, 0.136, 0.05], [-0.14, -0.026, 0.08, 0.046], [-0.06, -0.012, 0.066, 0.044]]);
  along(kit, STEEL, [[-0.08, 0, 0.084, 0.056], [0.12, 0.002, 0.094, 0.062], [0.36, 0.006, 0.08, 0.054], [0.4, 0.012, 0.05, 0.044]]);
  along(kit, WOOD, [[0.22, -0.045, 0.036, 0.046], [0.38, -0.036, 0.034, 0.046]]);             // under the left hand
  kit.box(0.035, 0.03, 0.1, WOOD, at(-0.01, 0, -0.07, 0, 0.25));                              // pistol grip
  kit.rod(0.019, 0.017, 0.34, STEEL, at(0.55, 0, 0.022), 8).rod(0.013, 0.013, 0.16, STEEL, at(0.77, 0, 0.022), 7).rod(0.014, 0.026, 0.07, STEEL, at(0.85, 0, 0.022), 8);
  for (const x of [0.46, 0.53, 0.6]) kit.rod(0.025, 0.025, 0.014, STEEL, at(x, 0, 0.022), 8);   // cooling rings
  kit.box(0.075, 0.034, 0.1, STEEL, at(0.17, 0, 0.09, 0, 0.12)).box(0.072, 0.033, 0.1, STEEL, at(0.193, 0, 0.175, 0, 0.36));      // the curved magazine on top
  kit.box(0.09, 0.016, 0.016, WOOD, at(0.38, y, 0.095)).box(0.012, 0.012, 0.07, STEEL, at(0.38, y, 0.06)).box(0.012, 0.008, 0.035, STEEL, at(0.72, 0, 0.05));
  bipod(kit, 0.66, 0.27);
  return kit;
}

function launcher() {
  const kit = new Kit(), lying = (points) => turned(points, 12).rotateY(Math.PI / 2);
  kit.add(lying([[0.066, -0.52], [0.074, -0.5], [0.074, 0.44], [0.084, 0.46], [0.087, 0.53], [0.075, 0.54], [0.06, 0.5], [0.056, 0.2], [0, 0.2]]), OLIVE);
  kit.add(lying([[0, -0.44], [0.05, -0.45], [0.112, -0.635], [0.124, -0.64], [0.124, -0.62], [0.076, -0.49]]), '#3a3f2c');      // the blast's way out
  for (const x of [-0.32, 0.02, 0.3]) kit.rod(0.079, 0.079, 0.022, STEEL, at(x, 0, 0), 12);
  along(kit, LEATHER, [[-0.2, -0.08, 0.03, 0.1], [-0.04, -0.08, 0.03, 0.1]]);                  // shoulder rest
  kit.box(0.035, 0.032, 0.12, WOOD, at(0.14, 0, -0.13, 0, 0.18)).box(0.035, 0.032, 0.1, WOOD, at(0.42, 0.02, -0.12)).box(0.1, 0.02, 0.05, STEEL, at(0.17, 0, -0.085));
  kit.box(0.05, 0.03, 0.06, STEEL, at(0.2, 0.09, 0.06)).box(0.012, 0.05, 0.07, STEEL, at(0.4, 0.08, 0.075));          // sights, on his cheek's side
  kit.box(0.72, 0.022, 0.008, LEATHER, at(-0.05, -0.02, -0.105));                             // sling
  return kit;
}

function tankRifle() {
  const kit = new Kit();
  along(kit, LEATHER, [[-0.39, -0.035, 0.13, 0.066], [-0.35, -0.035, 0.14, 0.07]]);           // a padded butt
  along(kit, WOOD, [[-0.35, -0.035, 0.125, 0.056], [-0.2, -0.022, 0.1, 0.054], [-0.06, -0.012, 0.07, 0.048]]);
  along(kit, WOOD, [[-0.27, 0.045, 0.03, 0.044], [-0.1, 0.045, 0.026, 0.04]]);                // cheek rest
  along(kit, STEEL, [[-0.08, 0.002, 0.084, 0.06], [0.1, 0.006, 0.1, 0.068], [0.4, 0.01, 0.088, 0.06], [0.45, 0.016, 0.056, 0.05]]);
  along(kit, WOOD, [[0.22, -0.045, 0.036, 0.052], [0.44, -0.034, 0.034, 0.05]]);
  kit.box(0.036, 0.034, 0.11, WOOD, at(0, 0, -0.08, 0, 0.25));
  kit.rod(0.024, 0.016, 0.98, STEEL, at(0.92, 0, 0.02), 8).rod(0.031, 0.027, 0.16, STEEL, at(0.52, 0, 0.02), 8);
  kit.rod(0.034, 0.034, 0.05, STEEL, at(1.42, 0, 0.02), 8).rod(0.02, 0.02, 0.09, STEEL, at(1.46, 0, 0.02), 8).rod(0.036, 0.036, 0.04, STEEL, at(1.5, 0, 0.02), 8);      // muzzle brake
  kit.box(0.09, 0.036, 0.13, STEEL, at(0.2, 0, 0.11)).rod(0.008, 0.008, 0.07, STEEL, at(0.05, -0.055, 0.03, 0, 0, Math.PI / 2), 5).box(0.024, 0.024, 0.024, STEEL, at(0.05, -0.095, 0.025));
  kit.box(0.13, 0.02, 0.018, WOOD, at(0.5, 0, 0.11)).box(0.012, 0.012, 0.08, STEEL, at(0.45, 0, 0.075)).box(0.012, 0.012, 0.08, STEEL, at(0.55, 0, 0.075)).box(0.012, 0.008, 0.045, STEEL, at(1.34, 0, 0.055));
  bipod(kit, 0.8, 0.3);
  return kit;
}

// ---- men, whole -----------------------------------------------------------------

/** Who a man can be dressed as. */
export const DRESSES = ['infantry', 'tanker', 'tank commander', 'gunner', 'loader', 'gun commander'];

const built = new Map();

/** The parts of a man of a side in a dress: body, head, thigh, shin, upper, fore; and for infantry all he may carry. */
export function partsOf(side, dress = 'infantry') {
  const key = `${side}|${dress}`;
  if (!built.has(key)) {
    const kits = dress === 'infantry' ? soldier(dyes(side)) : dress.startsWith('tank') ? tankMan(dyes(side), dress === 'tank commander') : gunner(dyes(side), dress);
    built.set(key, Object.fromEntries(Object.entries(kits).map(([k, kit]) => [k, kit.geometry()])));
  }
  return built.get(key);
}

function soldier(dye) {
  const head = new Kit();
  face(head); helmet(head, dye);
  return { body: infantryBody(dye), head, thigh: thigh(dye.trousers), shin: shin(dye.trousers, -0.2, CANVAS), upper: upper(dye.jacket, dye.band), fore: fore(dye.jacket),
    pack: fullPack(), light: lightPack(), pouch: rocketPack(), rounds: roundsPack(), rifle: rifle(), mg: machineGun(), tube: launcher(), atr: tankRifle() };
}

function tankMan(dye, leader) {
  const head = new Kit();
  face(head);
  if (leader) cap(head, dye); else crash(head, dye);
  return { body: overalls(dye, leader), head, thigh: thigh(dye.overall), shin: shin(dye.overall, -0.29, BOOT), upper: upper(dye.overall, dye.band), fore: fore(dye.overall) };
}

function gunner(dye, dress) {
  const head = new Kit(), leader = dress === 'gun commander';
  face(head); helmet(head, dye);
  return { body: gunnerBody(dye, leader), head, thigh: thigh(dye.trousers), shin: shin(dye.trousers, -0.27, BOOT),
    upper: upper(leader ? dye.jacket : dye.shirt, dye.band, !leader), fore: leader ? fore(dye.jacket) : fore(SKIN, dress === 'loader' ? LEATHER : null) };
}
