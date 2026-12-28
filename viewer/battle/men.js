// What men wear and what they carry, on the bodies of bodies.js; those of the second
// faction are in men2.js. How they stand and move is in squads.js, which puts these
// parts on one skeleton; so a rifleman, a tank's crewman and a gunner share every pose
// and differ in dress.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { BOOT, BRASS, CANVAS, LEATHER, OLIVE, SKIN, STEEL, WOOD, across, along, belt, collar, down, dyes, face, fist, fore, headphones, onChest, openNeck, pockets, ring, shell, shin, sleeve, straps, strip, thigh, trunk, turned, upper } from './bodies.js';
import { secondFaction } from './men2.js';

// ---- heads ----------------------------------------------------------------------

/** The steel helmet: dome and rim are one turned solid, with a strip in the side's colour and a strap under the chin. */
function helmet(kit, dye) {
  const put = at(-0.004, 0, 0.128, 0, 0.05);
  kit.add(turned([[0.114, 0.002], [0.141, -0.007], [0.145, 0.002], [0.12, 0.026], [0.117, 0.058], [0.102, 0.093], [0.067, 0.119], [0, 0.129]], 14, 1.13), dye.helmet, put);
  kit.add(turned([[0.1215, 0.026], [0.1188, 0.059]], 14, 1.13), dye.band, put);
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

/** A commander's peaked cap, with headphones over it. */
function cap(kit, dye) {
  const put = at(-0.006, 0, 0.152, 0, -0.06);
  kit.add(turned([[0.1, -0.014], [0.1, 0.03]], 12, 1.12), dye.band, put);
  kit.add(turned([[0.1, 0.03], [0.136, 0.066], [0.128, 0.08], [0, 0.092]], 12, 1.1), dye.jacket, put);
  kit.add(shell([ring(0, 0.06, 0.084, 0.005), ring(0.008, 0.055, 0.082, 0)]), BOOT, at(0.098, 0, 0.142, 0, 0.34));      // the peak
  headphones(kit, 0.09);
  kit.add(new THREE.TorusGeometry(0.143, 0.009, 4, 12, Math.PI).rotateX(Math.PI / 2).rotateZ(Math.PI / 2), STEEL, at(-0.012, 0, 0.11));
}

function infantryBody(dye) {
  const kit = new Kit();
  trunk(kit, dye.jacket, dye.trousers, 0.06);
  collar(kit, dye.dark); belt(kit); straps(kit);
  down(kit, dye.dark, 0.016); pockets(kit, dye.dark, 0.03, 0.4);
  for (const s of [1, -1]) for (const y of [0.045, 0.1]) {                                  // ammunition pouches
    const x = 0.119 - y * y * 3.4, turn = s * y * 3.4;
    kit.box(0.05, 0.05, 0.085, LEATHER, at(x, s * y, 0.095, 0, 0, turn)).box(0.056, 0.054, 0.024, BOOT, at(x + 0.002, s * y, 0.136, 0, 0, turn));
  }
  return kit;
}

function overalls(dye, leader) {
  const kit = new Kit(), full = 1.05;
  trunk(kit, dye.overall, dye.overall, 0.03, full);
  collar(kit, dye.dark); belt(kit);
  down(kit, STEEL, 0.016, full); pockets(kit, dye.dark, 0.09, 0.34, full);                    // one long fastener
  kit.box(0.09, 0.045, 0.15, LEATHER, at(0.02, -0.168, 0.02, 0.1)).box(0.03, 0.028, 0.07, WOOD, at(-0.01, -0.164, 0.12, 0, -0.4));      // a pistol in its holster
  if (leader) kit.box(0.1, 0.03, 0.12, LEATHER, at(-0.02, 0.168, 0.02));                      // a map case
  return kit;
}

/** A gunner in shirt and braces, or their commander in his jacket with a map case. */
function gunnerBody(dye, leader) {
  const kit = new Kit();
  trunk(kit, leader ? dye.jacket : dye.shirt, dye.trousers, leader ? 0.06 : 0);
  collar(kit, leader ? dye.dark : dye.shirt); belt(kit);
  if (leader) {
    kit.box(0.11, 0.03, 0.14, LEATHER, at(-0.02, 0.172, 0));                                  // a map case, its strap from the other shoulder
    down(kit, dye.dark, 0.016); pockets(kit, dye.dark, 0.03, 0.4);
    const slant = [[0.12, 0.11], [0.2, 0.066], [0.3, 0.01], [0.4, -0.045], [0.49, -0.09]];
    strip(kit, LEATHER, [...slant.map(([z, y]) => onChest(1, y, z)), new THREE.Vector3(0.038, -0.1, 0.562), new THREE.Vector3(-0.052, -0.1, 0.562), ...slant.reverse().map(([z, y]) => onChest(-1, y, z))], 0.028, 0.014);
  } else straps(kit, 0.026);
  return kit;
}

// ---- what infantry has on its back ------------------------------------------------

function bottle(kit) {
  kit.add(shell([ring(-0.07, 0.03, 0.04), ring(-0.05, 0.036, 0.052), ring(0.03, 0.034, 0.05), ring(0.06, 0.014, 0.016), ring(0.085, 0.014, 0.016)]), OLIVE, at(-0.07, -0.188, 0.03));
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
  kit.box(0.02, 0.12, 0.16, STEEL, at(-0.09, 0.184, 0.02, 0, 0, 1.2)).post(0.013, 0.013, 0.24, WOOD, at(-0.09, 0.184, -0.1), 6);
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

/** Who a man can be dressed as; with ` 2` after it, as one of the second faction. */
export const DRESSES = ['infantry', 'tanker', 'tank commander', 'gunner', 'loader', 'gun commander'], DRESSES2 = DRESSES.map((dress) => `${dress} 2`);

const built = new Map();

/** The parts of a man of a side in a dress: body, head, thigh, shin, upper, fore; and for infantry all he may carry. A rifleman of the
 * first faction has some of them in pieces too, since no two in a squad look alike: `helmet` and `face` are his head, `sleeve` and `hand`
 * his forearm, `rolled` and `bare` his arm with the sleeves up, and `open` lies on his body if his collar is undone. */
export function partsOf(side, dress = 'infantry') {
  const key = `${side}|${dress}`;
  if (!built.has(key)) {
    const kits = dress.endsWith(' 2') ? secondFaction(side, dress.slice(0, -2)) : dress === 'infantry' ? soldier(dyes(side)) : dress.startsWith('tank') ? tankMan(dyes(side), dress === 'tank commander') : gunner(dyes(side), dress);
    built.set(key, Object.fromEntries(Object.entries(kits).map(([k, kit]) => [k, kit.geometry()])));
  }
  return built.get(key);
}

/** A load laid close against his back. */
const close = (kit) => new Kit().merge(kit.geometry(), at(0.018));

function soldier(dye) {
  const head = new Kit(), lid = new Kit(), bald = new Kit();
  face(head); helmet(head, dye); helmet(lid, dye); face(bald);
  return { helmet: lid, face: bald, sleeve: sleeve(dye.jacket), hand: fist(), rolled: upper(dye.jacket, dye.band, true), bare: sleeve(SKIN), open: openNeck(dye.shirt, dye.dark), body: infantryBody(dye), head, thigh: thigh(dye.trousers), shin: shin(dye.trousers, -0.215, CANVAS), upper: upper(dye.jacket, dye.band), fore: fore(dye.jacket),
    pack: close(fullPack()), light: close(lightPack()), pouch: close(rocketPack()), rounds: close(roundsPack()), rifle: rifle(), mg: machineGun(), tube: launcher(), atr: tankRifle() };
}

function tankMan(dye, leader) {
  const head = new Kit();
  face(head);
  if (leader) cap(head, dye); else crash(head, dye);
  return { body: overalls(dye, leader), head, thigh: thigh(dye.overall), shin: shin(dye.overall, -0.31, BOOT), upper: upper(dye.overall, dye.band), fore: fore(dye.overall) };
}

function gunner(dye, dress) {
  const head = new Kit(), leader = dress === 'gun commander';
  face(head); helmet(head, dye);
  return { body: gunnerBody(dye, leader), head, thigh: thigh(dye.trousers), shin: shin(dye.trousers, -0.285, BOOT),
    upper: upper(leader ? dye.jacket : dye.shirt, dye.band, !leader), fore: leader ? fore(dye.jacket) : fore(SKIN, dress === 'loader' ? LEATHER : null) };
}
