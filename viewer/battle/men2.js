// The men of the second faction, on the same skeleton and in the same poses as those of the
// first (men.js), and told from them by outline. Infantry wears a long split coat, which
// goes with the legs, a tall round helmet with a cloth over the neck, and a rolled
// blanket slung across the body; whoever serves a machine or a gun a short jacket, breeches,
// high boots and no steel helmet.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { BOOT, BRASS, CANVAS, LEATHER, LIMB, OLIVE, SKIN, STEEL, THIGH, WAIST, WOOD, across, along, collar, down, dyes, face, fore, headphones, onChest, pockets, ring, shell, shin, strip, thigh, trunk, turned, upper } from './bodies.js';

const WEB = '#8b7f5a', HIDE = '#5a4229', BLANKET = '#9a9479', LID = '#54583c';
const V = (x, y, z) => new THREE.Vector3(x, y, z);
/** A soft roll through points, closed if it goes round him. */
const roll = (kit, color, points, r, closed = true, steps = 16) => kit.add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points.map((p) => V(...p)), closed), steps, r, 6, closed), color);

// ---- heads ----------------------------------------------------------------------

/** The steel helmet: tall and without a rim, a short peak, and a cloth that falls over the neck. */
function helmet(kit, dye) {
  const put = at(-0.006, 0, 0.122, 0, 0.04);
  kit.add(turned([[0.104, -0.004], [0.113, 0], [0.116, 0.056], [0.108, 0.102], [0.085, 0.136], [0.046, 0.153], [0, 0.158]], 12, 1.13), dye.helmet, put);
  kit.add(turned([[0.1165, 0.012], [0.1172, 0.042]], 12, 1.13), dye.band, put);
  kit.add(shell([ring(-0.004, 0.05, 0.08, 0.01), ring(0.006, 0.048, 0.078, 0.006)]), dye.helmet, at(0.092, 0, 0.12, 0, 0.3));
  kit.add(shell([ring(-0.085, 0.066, 0.122, -0.08), ring(-0.02, 0.05, 0.104, -0.078), ring(0.06, 0.047, 0.097, -0.07), ring(0.14, 0.052, 0.1, -0.065)]), dye.cloth);
  for (const s of [1, -1]) strip(kit, LEATHER, [V(0.02, s * 0.079, 0.13), V(0.034, s * 0.058, 0.04), V(0.05, s * 0.02, -0.003)], 0.014, 0.008);
}

/** A leather hood with a padded ring round it, headphones, and one wide pair of goggles over the brow. */
function hood(kit, dye) {
  const put = at(-0.01, 0, 0.105, 0, -0.08);
  kit.add(turned([[0.09, -0.02], [0.1, 0], [0.102, 0.05], [0.088, 0.095], [0.05, 0.12], [0, 0.126]], 12, 1.12), HIDE, put);
  kit.add(new THREE.TorusGeometry(0.108, 0.024, 6, 14).scale(1.1, 1, 1), dye.padding, put.clone().multiply(at(0, 0, 0.055)));
  kit.add(turned([[0.105, 0.02], [0.104, 0.034]], 12, 1.12), dye.band, put);
  kit.add(shell([ring(-0.11, 0.05, 0.075, -0.05), ring(0.02, 0.05, 0.088, -0.05)]), HIDE);
  headphones(kit, 0.1);
  kit.box(0.03, 0.15, 0.045, STEEL, at(0.108, 0, 0.192, 0, -0.35)).box(0.008, 0.13, 0.03, '#8fa3a0', at(0.124, 0, 0.198, 0, -0.35));
}

/** A leader's beret, pulled down on the right; `phones` for one in a machine. */
function beret(kit, dye, phones) {
  kit.add(turned([[0.099, -0.012], [0.101, 0.026]], 12, 1.12), dye.band, at(-0.006, 0, 0.152, 0, -0.06));
  kit.add(turned([[0.1, 0], [0.152, 0.028], [0.148, 0.05], [0.09, 0.072], [0, 0.078]], 12, 1.04), dye.coat, at(-0.012, -0.022, 0.164, 0.13, -0.04));
  kit.box(0.012, 0.03, 0.036, BRASS, at(0.108, 0.045, 0.176, 0, -0.1));
  if (phones) headphones(kit, 0.092);
}

/** A cloth cap that folds flat, higher in front and behind than at its middle. */
function sideCap(kit, dye) {
  const wall = (z, k, x) => ring(z, 0.118 * k, 0.09 * k, x, 0, 10);
  kit.add(shell([wall(0.138, 1, -0.008), wall(0.175, 0.99, -0.008), wall(0.212, 0.84, -0.008)]), dye.coat).add(turned([[0.1, -0.012], [0.1, 0.018]], 10, 1.16), dye.band, at(-0.008, 0, 0.152));
  kit.add(shell([ring(0.19, 0.12, 0.05, -0.008, 0, 8), ring(0.24, 0.112, 0.014, -0.008, 0, 8)]), dye.dark);
}

// ---- bodies ---------------------------------------------------------------------

/** A web belt with a square buckle, and a brace that forks behind: nothing is crossed in front. */
function harness(kit, full = 1) {
  kit.add(shell([ring(0.08, WAIST[0] * full, WAIST[1] * full, 0, 0, 10, 0.12), ring(0.128, WAIST[0] * full, WAIST[1] * full, 0, 0, 10, 0.12)]), WEB);
  kit.box(0.012, 0.05, 0.05, STEEL, at((WAIST[0] + 0.002) * full, 0, 0.104));
}

function coatBody(dye) {
  const kit = new Kit(), full = 1.09;
  trunk(kit, dye.coat, dye.coat, 0.1, full); harness(kit, full);
  kit.add(shell([ring(0.52, 0.094, 0.115, -0.01), ring(0.565, 0.08, 0.092, -0.008), ring(0.625, 0.077, 0.081, -0.01)]), dye.dark);         // the collar stands up
  for (const y of [0.05, -0.05]) for (const z of [0.2, 0.3, 0.4]) { const p = onChest(1, y, z, full); kit.box(0.014, 0.02, 0.02, BRASS, at(p.x, p.y, p.z)); }      // two rows of buttons
  for (const s of [1, -1]) kit.box(0.07, 0.1, 0.12, HIDE, at(0.12, s * 0.095, 0.075, 0, 0, s * 0.34)).box(0.076, 0.106, 0.03, BOOT, at(0.122, s * 0.095, 0.128, 0, 0, s * 0.34));      // a box of rounds each side
  return kit;
}

/** A short jacket, `cloth`, with a wide fur or cloth collar; under it breeches of `lower`. */
function jacketBody(dye, cloth, lower, { leader = false, open = false } = {}) {
  const kit = new Kit(), full = 1.07;
  trunk(kit, cloth, lower, 0, full);
  kit.add(shell([ring(0.045, 0.12, 0.158, 0, 0, 10, 0.12), ring(0.12, 0.121, 0.159, 0, 0, 10, 0.12)]), open ? WEB : HIDE);                        // it ends in a band at the waist
  kit.add(shell([ring(0.51, 0.1, 0.135, -0.012), ring(0.555, 0.09, 0.106, -0.012), ring(0.6, 0.063, 0.069, -0.004)]), open ? cloth : dye.padding);
  if (open) { for (const y of [0.078, -0.078]) strip(kit, dye.dark, [0.13, 0.24, 0.36, 0.43, 0.5].map((z) => onChest(1, y, z, full)), 0.05, 0.016); } else { down(kit, STEEL, 0.018, full); pockets(kit, dye.dark, 0.06, 0.24, full); }
  if (leader) kit.box(0.12, 0.035, 0.13, LEATHER, at(-0.02, 0.176, -0.02)).box(0.016, 0.05, 0.05, '#8fa3a0', at(0.131, 0.04, 0.38));      // a map case, and a lamp on his chest
  else kit.box(0.1, 0.05, 0.06, LEATHER, at(0.03, -0.172, 0.03));
  return kit;
}

// ---- limbs ----------------------------------------------------------------------

/** The thigh under its half of the coat, which hangs to below the knee and swings with it. */
function coatTail(dye) {
  const r = (z, rx, ry) => ring(z, rx, ry, -0.01, 0, 8, 0.2);           // wide enough for the two halves to meet between the legs
  return new Kit().add(shell([ring(-THIGH - 0.03, 0.05, 0.05, 0.004), ring(-0.2, 0.079, 0.078)]), dye.trousers)
    .add(shell([r(-0.52, 0.13, 0.138), r(-0.3, 0.12, 0.118), r(-0.12, 0.105, 0.097), r(-0.02, 0.1, 0.087), r(0.06, 0.073, 0.062)]), dye.coat);
}

/** Breeches: wide over the thigh, close at the knee. */
function breeches(cloth) {
  return new Kit().add(shell([ring(-THIGH - 0.03, 0.045, 0.045, 0.004), ring(-THIGH + 0.02, 0.062, 0.06, 0.004), ring(-0.22, 0.092, 0.1, -0.004), ring(-0.1, 0.1, 0.106, -0.006), ring(-0.01, 0.092, 0.086, -0.004), ring(0.05, 0.062, 0.058, -0.006)]), cloth);
}

/** A forearm in a sleeve with a deep turned cuff. */
function cuffed(cloth, cuff, glove = null) {
  return fore(cloth, glove).add(shell([ring(-0.225, 0.052, 0.051), ring(-0.215, 0.06, 0.058), ring(-0.13, 0.058, 0.056), ring(-0.12, 0.05, 0.05)]), cuff);
}

// ---- what infantry has on its back ------------------------------------------------

/** The blanket slung over the left shoulder, tied at the right hip. */
function blanket(kit) {
  roll(kit, BLANKET, [[0.152, -0.085, 0.2], [0.178, 0.03, 0.35], [0.12, 0.112, 0.485], [-0.01, 0.13, 0.592], [-0.135, 0.095, 0.485], [-0.158, 0, 0.32], [-0.135, -0.11, 0.17], [-0.03, -0.195, 0.05], [0.085, -0.172, 0.09]], 0.044);
  for (const [x, y, z, a] of [[0.171, 0.0, 0.31, 0.9], [-0.158, 0.0, 0.32, 0.9]]) kit.box(0.09, 0.02, 0.1, LEATHER, at(x, y, z, a));
}
function flask(kit) { kit.add(new THREE.CylinderGeometry(0.062, 0.062, 0.05, 10), LID, at(-0.05, 0.188, 0.0)).box(0.02, 0.02, 0.04, STEEL, at(-0.05, 0.188, 0.075)); }

/** Full order: the blanket, and a hide box on the back with a spade upright beside it. */
function fullPack() {
  const kit = new Kit();
  blanket(kit); flask(kit);
  kit.box(0.1, 0.27, 0.25, HIDE, at(-0.198, 0, 0.245)).box(0.108, 0.278, 0.09, '#6d5232', at(-0.198, 0, 0.34)).box(0.012, 0.03, 0.19, LEATHER, at(-0.253, 0.07, 0.25)).box(0.012, 0.03, 0.19, LEATHER, at(-0.253, -0.07, 0.25));
  kit.box(0.02, 0.14, 0.18, STEEL, at(-0.26, -0.005, 0.2)).post(0.013, 0.013, 0.36, WOOD, at(-0.26, -0.005, 0.47), 6).box(0.022, 0.1, 0.024, WOOD, at(-0.26, -0.005, 0.65));
  return kit;
}
/** Light order: the blanket, a round mess tin on the back and a bag at the hip. */
function lightPack() {
  const kit = new Kit();
  blanket(kit); flask(kit);
  kit.add(new THREE.CylinderGeometry(0.085, 0.085, 0.07, 12).rotateZ(Math.PI / 2), LID, at(-0.188, -0.02, 0.15));
  kit.box(0.16, 0.07, 0.16, CANVAS, at(-0.09, -0.196, -0.03, 0.08)).box(0.166, 0.076, 0.06, '#5b573b', at(-0.09, -0.196, 0.025, 0.08));
  return kit;
}
/** An assistant's rockets: two tall round cases side by side, their lids over his shoulders. */
function rocketPack() {
  const kit = new Kit();
  flask(kit); kit.box(0.03, 0.2, 0.3, WOOD, at(-0.155, 0, 0.3));
  for (const s of [1, -1]) kit.post(0.068, 0.068, 0.56, OLIVE, at(-0.235, s * 0.076, 0.36), 9).post(0.075, 0.066, 0.07, LID, at(-0.235, s * 0.076, 0.665), 9).post(0.072, 0.072, 0.03, STEEL, at(-0.235, s * 0.076, 0.2), 9);
  kit.box(0.03, 0.33, 0.03, LEATHER, at(-0.3, 0, 0.44));
  return kit;
}
/** An assistant's long rounds: one flat upright case, and a few loose across it. */
function roundsPack() {
  const kit = new Kit();
  flask(kit); kit.box(0.1, 0.3, 0.42, LID, at(-0.21, 0, 0.3)).box(0.108, 0.308, 0.03, STEEL, at(-0.21, 0, 0.44)).box(0.108, 0.308, 0.03, STEEL, at(-0.21, 0, 0.17)).box(0.05, 0.1, 0.02, LEATHER, at(-0.21, 0, 0.525));
  for (const z of [0.26, 0.31, 0.36]) kit.rod(0.014, 0.014, 0.16, BRASS, at(-0.27, 0.03, z, 0, 0, Math.PI / 2), 6).rod(0.014, 0.004, 0.06, BRASS, at(-0.27, -0.08, z, 0, 0, -Math.PI / 2), 6);
  return kit;
}

// ---- weapons: held as those of men.js are, the right hand at the origin -----------

/** A rifle in wood to the muzzle, with a straight box of rounds under it. */
function rifle() {
  const kit = new Kit();
  along(kit, WOOD, [[-0.31, -0.06, 0.125, 0.038], [-0.28, -0.058, 0.13, 0.044], [-0.1, -0.03, 0.07, 0.04], [0.02, -0.004, 0.066, 0.048], [0.32, 0.002, 0.066, 0.05], [0.66, 0.008, 0.05, 0.04]]);
  kit.box(0.17, 0.034, 0.03, STEEL, at(0.05, 0, 0.036)).rod(0.012, 0.011, 0.13, STEEL, at(0.72, 0, 0.012), 7).box(0.06, 0.026, 0.12, STEEL, at(0.12, 0, -0.08, 0, 0.12));
  kit.rod(0.008, 0.008, 0.06, STEEL, at(0, -0.035, 0.03, 0, 0.5, Math.PI / 2), 5).box(0.05, 0.014, 0.012, STEEL, at(0.03, 0, -0.058));
  for (const x of [0.3, 0.63]) kit.box(0.022, 0.054, 0.062, STEEL, at(x, 0, 0.006));
  kit.box(0.014, 0.01, 0.034, STEEL, at(0.75, 0, 0.034)).box(0.02, 0.024, 0.016, STEEL, at(0.17, 0, 0.052)).box(0.46, 0.022, 0.006, WEB, at(0.12, 0, -0.07, 0, -0.15));
  return kit;
}
/** A machine gun with a thick jacket round its barrel and a flat drum on top. */
function machineGun() {
  const kit = new Kit();
  along(kit, WOOD, [[-0.33, -0.05, 0.14, 0.05], [-0.28, -0.05, 0.14, 0.054], [-0.08, -0.01, 0.07, 0.046]]); along(kit, STEEL, [[-0.1, 0, 0.09, 0.06], [0.3, 0, 0.09, 0.06], [0.34, 0.01, 0.07, 0.06]]);
  kit.box(0.036, 0.032, 0.11, WOOD, at(-0.01, 0, -0.075, 0, 0.25)).box(0.12, 0.04, 0.04, WOOD, at(0.3, 0, -0.055));
  kit.rod(0.037, 0.037, 0.4, STEEL, at(0.53, 0, 0.016), 9).rod(0.041, 0.041, 0.03, BOOT, at(0.35, 0, 0.016), 9).rod(0.041, 0.041, 0.03, BOOT, at(0.72, 0, 0.016), 9).rod(0.015, 0.015, 0.1, STEEL, at(0.78, 0, 0.016), 7).rod(0.02, 0.032, 0.06, STEEL, at(0.85, 0, 0.016), 8);
  kit.post(0.1, 0.1, 0.045, STEEL, at(0.13, 0, 0.075), 14).post(0.085, 0.08, 0.014, BOOT, at(0.13, 0, 0.103), 14).box(0.05, 0.02, 0.02, STEEL, at(0.13, 0, 0.115)).box(0.012, 0.01, 0.04, STEEL, at(0.72, 0, 0.07));
  for (const s of [1, -1]) kit.post(0.01, 0.01, 0.27, STEEL, at(0.66, s * 0.075, -0.108, s * 0.55), 5).box(0.05, 0.03, 0.014, STEEL, at(0.66, s * 0.145, -0.22));
  return kit;
}
/** A rocket launcher: a slim tube with a square shield to look through a slot in, and three fins at the back. */
function launcher() {
  const kit = new Kit();
  kit.rod(0.06, 0.06, 1.04, OLIVE, at(0, 0, 0), 10).rod(0.072, 0.072, 0.1, LID, at(0.48, 0, 0), 10).rod(0.05, 0.05, 0.012, '#0c0b0a', at(0.531, 0, 0), 10).rod(0.05, 0.05, 0.012, '#0c0b0a', at(-0.526, 0, 0), 10);
  for (const x of [-0.3, 0.12]) kit.rod(0.068, 0.068, 0.04, STEEL, at(x, 0, 0), 10);
  for (let i = 0; i < 3; i++) { const a = i * Math.PI * 2 / 3 + Math.PI / 6; kit.box(0.17, 0.012, 0.075, LID, at(-0.45, Math.cos(a) * 0.09, Math.sin(a) * 0.09, a - Math.PI / 2)); }
  for (const [y, z, w, h] of [[0.045, 0.165, 0.28, 0.05], [0.045, 0.0825, 0.03, 0.115], [0.17, 0.02, 0.03, 0.24], [0.105, 0.0, 0.1, 0.13], [-0.085, 0.02, 0.03, 0.24], [0.0, -0.085, 0.14, 0.05]]) kit.box(0.012, w, h, LID, at(0.33, y, z));
  kit.box(0.12, 0.09, 0.03, LEATHER, at(-0.1, 0, -0.07)).box(0.036, 0.034, 0.12, WOOD, at(0.14, 0, -0.12, 0, 0.18)).box(0.036, 0.034, 0.1, WOOD, at(0.42, 0.02, -0.11)).box(0.6, 0.024, 0.008, WEB, at(-0.05, -0.02, -0.095));
  return kit;
}
/** An anti-tank rifle with a ribbed barrel, its rounds in a box on the left, and a flat slotted muzzle. */
function tankRifle() {
  const kit = new Kit();
  kit.box(0.05, 0.075, 0.16, LEATHER, at(-0.36, 0, -0.03)); for (const z of [0.02, -0.07]) kit.rod(0.014, 0.014, 0.3, STEEL, at(-0.21, 0, z), 6);
  along(kit, STEEL, [[-0.1, 0, 0.1, 0.07], [0.42, 0.004, 0.1, 0.07], [0.47, 0.014, 0.07, 0.06]]); along(kit, WOOD, [[0.2, -0.062, 0.04, 0.054], [0.44, -0.056, 0.036, 0.052]]);
  kit.box(0.036, 0.034, 0.12, WOOD, at(0, 0, -0.095, 0, 0.25)).box(0.12, 0.13, 0.05, LID, at(0.14, 0.09, 0.02)).rod(0.022, 0.017, 1.0, STEEL, at(0.94, 0, 0.02), 8);
  for (let i = 0; i < 6; i++) kit.rod(0.034, 0.034, 0.018, STEEL, at(0.52 + i * 0.05, 0, 0.02), 8);
  kit.box(0.13, 0.085, 0.045, STEEL, at(1.47, 0, 0.02)); for (const x of [1.445, 1.495]) kit.box(0.018, 0.09, 0.028, BOOT, at(x, 0, 0.02));
  kit.rod(0.02, 0.02, 0.2, STEEL, at(0.2, 0, 0.1), 8); for (const x of [0.13, 0.27]) kit.box(0.02, 0.02, 0.05, STEEL, at(x, 0, 0.07));
  for (const s of [1, -1]) kit.post(0.011, 0.011, 0.3, STEEL, at(0.8, s * 0.081, -0.12, s * 0.55), 5).box(0.05, 0.03, 0.014, STEEL, at(0.8, s * 0.16, -0.245));
  return kit;
}

// ---- men, whole -----------------------------------------------------------------

/** The parts of a man in `dress`, one of men.js: as `partsOf` gives them, but still kits. */
export function secondFaction(side, dress) {
  const base = dyes(side), cold = base.jacket.b > base.jacket.r, tone = (c, k) => c.clone().multiplyScalar(k), dye = { ...base, coat: base.jacket.clone().lerp(new THREE.Color(cold ? '#8095ad' : '#9c5f3c'), cold ? 0.32 : 0.4), cloth: tone(base.trousers, 0.9) }, head = new Kit(), leader = dress.includes('commander');
  face(head);
  if (dress === 'infantry') {
    helmet(head, dye);
    return { body: coatBody(dye), head, thigh: coatTail(dye), shin: shin(dye.trousers, -0.08, BOOT), upper: upper(dye.coat, dye.band), fore: cuffed(dye.coat, dye.dark),
      pack: fullPack(), light: lightPack(), pouch: rocketPack(), rounds: roundsPack(), rifle: rifle(), mg: machineGun(), tube: launcher(), atr: tankRifle() };
  }
  const tank = dress.startsWith('tank'), top = tank ? new THREE.Color(HIDE).lerp(dye.dark, 0.35) : dye.shirt, legs = dye.overall;
  if (leader) beret(head, dye, tank); else if (tank) hood(head, dye); else sideCap(head, dye);
  if (!tank && !leader) return { body: jacketBody(dye, top, legs, { open: true }), head, thigh: breeches(legs), shin: shin(legs, -0.08, BOOT), upper: upper(top, dye.band, true), fore: fore(SKIN, dress === 'loader' ? LEATHER : null) };
  const cloth = tank ? top : dye.coat;
  return { body: jacketBody(dye, cloth, legs, { leader }), head, thigh: breeches(legs), shin: shin(legs, -0.08, BOOT), upper: upper(cloth, dye.band), fore: cuffed(cloth, dye.padding) };
}
