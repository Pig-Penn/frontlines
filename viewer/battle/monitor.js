// The armoured car of the second faction (vehicles.js), the light car's big relative: a long
// ribbed hood with a round nose, a plated cab, and behind it a drum as wide as the car, on which a
// turret of the same width turns, with a short gun beside its middle under a roof with a ridge.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { GLASS, LEATHER, RUST, SOOTY, along, pipe, prism, seat, slab, steering } from './coachwork.js';
import { bent, coax, collar, dishWheel, drum, laid, mudguard, plateDoor, ribs, rivetRing, rivets, roundBow, roundDoor, roundLamp, slit, slotPlate } from './riveted.js';
import { GUN, HULL, TURRET } from './weather.js';

const LOW = 0.58, FLOOR = 0.6, ROOF = 1.92, BACK = -0.42, COPPER = '#8a5a3a';
const PLAN = [[BACK, 0.82], [0.75, 0.82], [1.08, 0.7], [1.4, 0.58], [1.95, 0.47]];           // cab and hood from above: x, and half their width there
const HOOD = { rear: [1.08, 1.46], fore: [1.95, 1.28] }, SCREEN = [0.8, ROOF], SLOT = [1.62, 1.74], NOSE = { x: 1.95, r: 0.47, low: 0.6 };
const DRUM = { r: 0.92, low: 0.8, top: 1.98 }, TURRET_ = { low: 2.01, high: 2.6, ridge: 0.15 }, ARCH = 0.64;
const between = ([a, b], [c, d], x) => b + (d - b) * (x - a) / (c - a);
const wide = (x) => { const i = Math.max(1, PLAN.findIndex(([end]) => x <= end)); return between(PLAN[i - 1], PLAN[i], x); };
const top = (x) => between(HOOD.rear, HOOD.fore, x);

/** The hood and its round nose with upright slots, the bar in front, and one lamp on it. */
function hood(kit, m, c, line) {
  const cut = (x, w = wide(x), z = top(x)) => [[-w, LOW], [w, LOW], [w, z - 0.05], [w - 0.05, z], [0.05 - w, z], [-w, z - 0.05]], xs = [1.05, 1.4, 1.95];
  for (let i = 0; i < 2; i++) kit.add(along(xs[i], cut(xs[i]), xs[i + 1], cut(xs[i + 1])), c(1.0));
  const { x, r, low } = NOSE, high = top(x);
  roundBow(kit, x, r, low, high, c(0.96), 0.45);
  for (let i = -3; i <= 3; i++) { const a = i * 0.36; kit.box(0.03, 0.05, 0.4, SOOTY, at(x + (r - 0.008) * Math.cos(a), (r - 0.008) * Math.sin(a), 0.98, 0, 0, a)); }
  for (const z of [0.73, 1.215]) rivetRing(kit, x, 0, z, r - 0.002, 13, line, -1.45, 1.7);
  ribs(kit, c, [-0.68, -0.34, 0, 0.34, 0.68], [1.14, 1.4, 1.92], wide, top);
  rivets(kit, [[1.11, -wide(1.11) + 0.08, top(1.11)], [1.11, wide(1.11) - 0.08, top(1.11)]], [0.2, 0, 1], line, 0.12, 0.024);
  for (const s of [1, -1]) {
    // A lid over the engine in each side, and under it slots for its warm air.
    const [a, b] = [1.46, 1.88], y = (px) => s * wide(px), turn = Math.atan2(wide(a) - wide(b), b - a) * -s, mid = (a + b) / 2;
    laid(kit, [[a, y(a), 0.98], [b, y(b), 0.98], [b, y(b), 1.2], [a, y(a), 1.22]], 0.02, c(1.06), [0.2, s, 0], 0.13, 0.024);
    for (const z of [0.72, 0.8, 0.88]) kit.box(0.36, 0.03, 0.03, SOOTY, at(mid, y(mid) + s * 0.004, z, 0, 0, turn));
    rivets(kit, [[1.14, y(1.14), 1.36], [1.36, y(1.36), 1.33]], [0.3, s, 0], line, 0.11, 0.022);
    // The bar on two arms, and a hook beside each.
    kit.add(prism([[1.95, 0.54], [2.56, 0.5], [2.66, 0.54], [2.66, 0.62], [2.3, 0.7], [1.95, 0.7]], s * 0.34 - 0.022, s * 0.34 + 0.022), c(1.08));
    hook(kit, 2.38, s * 0.16, 0.66, 1, c(0.8));
    kit.rod(0.052, 0.052, 0.06, DARK, at(2.63, s * 0.93, 0.58, 0, 0, Math.PI / 2), 8);
  }
  kit.rod(0.04, 0.04, 1.86, c(1.12), at(2.63, 0, 0.58, 0, 0, Math.PI / 2), 8);
  kit.box(0.07, 0.07, 0.2, DARK, at(2.55, 0.34, 0.7)); roundLamp(kit, 2.55, 0.34, 0.87, 0.125, c(0.95), c(0.75));
}

/** The cab: two sides with a door each, the plates that fold in to the hood, the roof with the driver's hatch, and what is seen through the slot. */
function cab(kit, c, paint, line, [driver]) {
  const Y = PLAN[0][1], [d0, d1] = [-0.18, 0.66], [s0, s1] = [1.6, 1.67];
  slotPlate(kit, c, { low: HOOD.rear, high: SCREEN, slot: SLOT, wide, half: 0.56 });
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[BACK, LOW], [0.75, LOW], [0.75, ROOF], [BACK, ROOF]].map(([x, z]) => new THREE.Vector2(x, z)));
    shape.holes.push(new THREE.Path([[-0.04, s0], [0.52, s0], [0.52, s1], [-0.04, s1]].map(([x, z]) => new THREE.Vector2(x, z))));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.03, bevelEnabled: false }).translate(0, 0, -0.015).rotateX(Math.PI / 2), paint, at(0, s * (Y - 0.015), 0));
    const [fx, fy] = PLAN[2];
    slab(kit, [[0.75, s * Y, LOW], [fx, s * fy, LOW], [fx, s * fy, HOOD.rear[1]], [SCREEN[0], s * wide(SCREEN[0]), ROOF], [0.75, s * Y, ROOF]].map(([x, y, z]) => [x, y - s * 0.03, z]), 0.03, c(0.97), [0.3, s, 0]);
    plateDoor(kit, c, s, { x0: d0, x1: d1, y: Y, z0: 0.7, z1: 1.86, slot: [s0, s1] });
    // The step under it, and a rail to climb on by.
    kit.handled(() => kit.box(0.5, 0.2, 0.03, DARK, at(0.24, s * 0.94, 0.38)));
    for (const x of [0.06, 0.42]) pipe(kit, [[x, s * 0.4, 0.55], [x, s * 0.78, 0.55], [x, s * 0.88, 0.39]], 0.018, DARK, 5);
  }
  // The roof, with a rim that stands out a little, and a round hatch over the driver.
  kit.box(0.75 - BACK, 2 * Y, 0.03, c(1.02), at((0.75 + BACK) / 2, 0, ROOF)).box(0.09, 2 * Y - 0.03, 0.034, c(1.12), at(0.785, 0, ROOF + 0.002));
  for (const s of [1, -1]) rivets(kit, [[-0.05, s * (Y - 0.06), ROOF + 0.015], [0.76, s * (Y - 0.06), ROOF + 0.015]], [0, 0, 1], line, 0.13, 0.024);
  kit.post(0.23, 0.23, 0.02, c(0.7), at(0.45, 0.42, ROOF + 0.022), 16).post(0.2, 0.19, 0.025, c(1.12), at(0.45, 0.42, ROOF + 0.04), 16).box(0.05, 0.14, 0.03, DARK, at(0.24, 0.42, ROOF + 0.035));
  kit.box(1.5, 2 * Y - 0.04, 0.03, c(0.55), at(0.33, 0, FLOOR - 0.015));
  const { x, y } = driver;
  seat(kit, x, y, 0.93, 0.44, LEATHER, 0.36); kit.box(0.32, 0.38, 0.12, c(0.5), at(x, y, 0.65));
  kit.box(0.1, 1.3, 0.2, c(0.6), at(0.95, 0, 1.33)); steering(kit, x + 0.25, y, 1.3, 0.18, 0.24);
  for (const [dy, r] of [[0.0, 0.05], [0.13, 0.036], [-0.13, 0.036]]) kit.rod(r, r, 0.014, GLASS, at(0.893, 0.1 + dy, 1.36), 10);
}

/** Behind the drum: a locker with its corners taken off, a lid on its slope and one in its rear, a cylinder across the tail, and one low pipe. */
function tail(kit, c, line) {
  const plan = (zs, k) => [[-2.5, 0.42], [-2.5, -0.42], [-2.26, -0.68], [-1.3, -0.68], [-1.3, 0.68], [-2.26, 0.68]].map(([x, y], i) => [x + (x < -2.4 ? k : 0), y * (1 - k), zs[i < 2 ? 0 : i === 2 || i === 5 ? 1 : 2]]);
  kit.add(loft([plan([0.64, 0.64, 0.64], 0), plan([1.32, 1.42, 1.66], 0.04)]), c(1.0));
  const slope = (x) => 1.32 + (x + 2.46) * 0.29;
  laid(kit, [[-2.36, -0.3, slope(-2.36)], [-1.86, -0.3, slope(-1.86)], [-1.86, 0.3, slope(-1.86)], [-2.36, 0.3, slope(-2.36)]], 0.025, c(1.1), [-0.29, 0, 1], 0.13, 0.024);
  pipe(kit, [[-2.28, -0.08, slope(-2.28) + 0.02], [-2.29, -0.08, slope(-2.28) + 0.08], [-2.29, 0.08, slope(-2.28) + 0.08], [-2.28, 0.08, slope(-2.28) + 0.02]], 0.012, STEEL, 5);
  laid(kit, [[-2.495, -0.34, 0.7], [-2.495, 0.34, 0.7], [-2.485, 0.34, 0.94], [-2.485, -0.34, 0.94]], 0.022, c(1.06), [-1, 0, 0], 0.13, 0.024);
  for (const s of [1, -1]) {
    rivets(kit, [[-2.24, s * 0.68, 0.72], [-2.24, s * 0.655, 1.36], [-1.74, s * 0.655, 1.5]], [0, s, 0], line, 0.12, 0.022);
    rivets(kit, [[-2.49, s * 0.39, 0.98], [-2.465, s * 0.375, 1.27]], [-1, 0, 0], line, 0.1, 0.022);
    kit.box(0.16, 0.05, 0.05, DARK, at(-2.53, s * 0.24, 1.0)).box(0.05, 0.05, 0.3, STEEL, at(-2.47, s * 0.24, 1.13));
  }
  // The cylinder, as on the tankette, its ends of copper.
  kit.rod(0.115, 0.115, 0.76, c(0.62), at(-2.6, 0, 1.13, 0, 0, Math.PI / 2), 16);
  for (const s of [1, -1]) kit.rod(s > 0 ? 0.12 : 0.07, s > 0 ? 0.07 : 0.12, 0.09, COPPER, at(-2.6, s * 0.42, 1.13, 0, 0, Math.PI / 2), 16).rod(0.126, 0.126, 0.05, DARK, at(-2.6, s * 0.24, 1.13, 0, 0, Math.PI / 2), 16);
  pipe(kit, [[-2.6, 0.44, 1.13], [-2.6, 0.55, 1.13], [-2.6, 0.6, 1.07], [-2.6, 0.6, 0.62], [-2.56, 0.6, 0.55], [-2.3, 0.5, 0.52]], 0.034, COPPER, 8);
  // The engine's exhaust: under the floor on the right, and out below the rear beam.
  pipe(kit, [[1.3, -0.24, 0.47], [-1.36, -0.24, 0.47], [-1.5, -0.24, 0.68], [-1.76, -0.24, 0.68], [-1.94, -0.24, 0.52], [-2.62, -0.24, 0.48]], 0.032, RUST, 8);
  kit.rod(0.08, 0.08, 0.6, RUST, at(-0.6, -0.24, 0.47), 12).rod(0.021, 0.021, 0.01, SOOTY, at(-2.632, -0.24, 0.479), 8);
}

/** The turret: a low drum of plates, a roof that falls to both sides from a flat ridge, a hatch, the gun's collar in a block, and a lamp beside it. */
function turret(m, c, line) {
  const { gun, seats } = m.size, [tx, , tz] = gun.at, t = new Kit(), R = DRUM.r, low = TURRET_.low - tz, high = TURRET_.high - tz, ridge = high + TURRET_.ridge, side = gun.side;
  drum(t, R, low, high, c(0.95), { belt: 0.1, foot: 1.025 });
  for (const [from, to, thick, k] of [[3, 5, 0.022, 1.0], [6, 8, 0.045, 1.07], [-6, -4, 0.022, 1.0], [-9, -7, 0.045, 1.07], [10, 13, 0.022, 1.02]]) bent(t, R, low + 0.13, high - 0.06, from, to, thick, c(k));
  const round = (f) => Array.from({ length: 24 }, (_, i) => f(Math.cos(i * Math.PI / 12), Math.sin(i * Math.PI / 12)));
  t.add(loft([round((x, y) => [x * R * 0.985, y * R * 0.985, high - 0.01]), round((x, y) => [0.74 * Math.sign(Math.round(x * 100)), 0.27 * Math.sign(Math.round(y * 100)), ridge])]), c(1.04));
  t.box(1.46, 0.46, 0.025, c(1.14), at(-0.02, 0, ridge + 0.008));
  for (const s of [1, -1]) rivets(t, [[-0.7, s * 0.19, ridge + 0.02], [0.72, s * 0.19, ridge + 0.02]], [0, 0, 1], line, 0.13, 0.024);
  const [cx, cy] = [seats[2].x - tx, seats[2].y];
  t.post(0.33, 0.33, 0.07, c(0.9), at(cx, cy, ridge + 0.03), 18).post(0.29, 0.28, 0.1, c(1.06), at(cx, cy, ridge + 0.09), 18).post(0.235, 0.235, 0.01, SOOTY, at(cx, cy, ridge + 0.142), 14);
  rivetRing(t, cx, cy, ridge + 0.1, 0.285, 10, line);
  t.add(new THREE.CylinderGeometry(0.25, 0.25, 0.035, 14).rotateX(Math.PI / 2), c(1.14), at(cx - 0.42, cy, ridge + 0.13, 0, -0.35)).box(0.1, 0.16, 0.05, DARK, at(cx - 0.28, cy, ridge + 0.11));
  t.post(0.05, 0.05, 0.08, DARK, at(0.42, 0, ridge + 0.04), 8).post(0.14, 0.08, 0.06, c(1.0), at(0.42, 0, ridge + 0.1), 14);                                     // the ventilator
  // The gun's block and collar, the gunner's slit to the left of them, the lamp to the right, and slits to the sides and the rear.
  const front = new Kit(); collar(front, 0.66, 1.07, 0.19, c(0.98));
  t.box(0.3, 0.52, 0.46, c(1.04), at(0.83, side, 0.0)).box(0.32, 0.56, 0.03, c(1.14), at(0.83, side, 0.235)); t.merge(front.geometry(TURRET), at(0, side, 0));
  for (const e of [-0.215, 0.215]) rivets(t, [[0.98, side + e, -0.17], [0.98, side + e, 0.24]], [1, 0, 0], line, 0.12, 0.022);
  slit(t, at((R - 0.03) * Math.cos(0.4), (R - 0.03) * Math.sin(0.4), 0.08, 0, 0, 0.4), c(1.08), SOOTY, 0.24);
  for (const a of [1.96, -1.96, Math.PI]) slit(t, at((R + 0.02) * Math.cos(a), (R + 0.02) * Math.sin(a), 0.06, 0, 0, a), c(1.08), SOOTY, 0.26);
  roundLamp(t, 0.82, side - 0.4, 0.1, 0.078, c(0.95), c(0.75)); t.box(0.2, 0.05, 0.05, DARK, at(0.72, side - 0.4, 0.1));
  t.part('aerial').post(0.03, 0.03, 0.12, DARK, at(-0.62, 0.42, high + 0.12), 6).post(0.011, 0.006, 1.7, DARK, at(-0.62, 0.42, high + 1.0), 4).part();
  m._mesh(t, m.turret, TURRET);

  const g = new Kit(), r = gun.calibre / 2000, n = gun.length;
  g.add(new THREE.SphereGeometry(0.15, 14, 10), c(0.8), at(-0.03)).rod(0.1, 0.09, 0.45, c(0.88), at(0.16), 14).rod(0.099, 0.099, 0.05, c(0.7), at(0.37), 14);
  g.rod(r * 2.9, r * 2.4, n - 0.34, c(0.84), at((n + 0.34) / 2), 12).rod(r * 3.1, r * 3.1, 0.09, c(0.7), at(n - 0.045), 12).rod(r, r, 0.012, SOOTY, at(n + 0.002), 10);
  coax(g, gun.beside, 0.018);
  m._mesh(g, m.gun, GUN);
}

export function monitor(m, kit) {
  const { size } = m, { wheels, gun } = size, c = (k) => m._shade(k), line = c(1.3), [fore, aft] = wheels.axles, tx = gun.at[0];
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);
  hood(kit, m, c, line); cab(kit, c, m.paint, line, size.seats);

  // Frame, springs, and the floor under the drum.
  for (const s of [1, -1]) {
    kit.box(3.2, 0.08, 0.12, c(0.6), at(0.4, s * 0.38, 0.53)).box(1.5, 0.08, 0.1, c(0.6), at(-1.85, s * 0.38, 0.66)).box(0.08, 0.08, 0.2, c(0.6), at(-1.16, s * 0.38, 0.6));
    for (const [x, up] of [[fore, 0], [aft, 0.04]]) for (const [long, z] of [[0.9, 0.6], [0.56, 0.57]]) kit.box(long, 0.07, 0.025, DARK, at(x, s * 0.5, z + up));
  }
  kit.box(1.5, 1.24, 0.26, c(0.7), at(-0.92, 0, 0.74));

  // The drum the turret stands on, as wide as the car: plates over plates again, and a round hatch in each side.
  const d = new Kit(), R = DRUM.r;
  drum(d, R, DRUM.low, DRUM.top, c(0.92), { belt: 0.12, foot: 1.02 });
  for (const [from, to, thick, k] of [[5, 7, 0.045, 1.07], [8, 9, 0.022, 1.0], [-8, -6, 0.045, 1.07], [-10, -9, 0.022, 1.0]]) bent(d, R, DRUM.low + 0.16, DRUM.top - 0.08, from, to, thick, c(k));
  d.post(R - 0.06, R - 0.06, 0.05, DARK, at(0, 0, DRUM.top + 0.015), 24);
  kit.merge(d.geometry(HULL), at(tx));
  for (const s of [1, -1]) roundDoor(kit, [tx - 0.12, s * (R + 0.03), 1.48], s, 0.16, c(1.12), c(0.72));
  tail(kit, c, line);

  for (const s of [1, -1]) {
    mudguard(kit, c, s, { x: fore, z: wheels.r, r: ARCH, from: 0.72, to: 1.16 }); mudguard(kit, c, s, { x: aft, z: wheels.r, r: ARCH, from: 0.66, to: 1.18, covered: true });
    for (const a of [0.3, 0.72]) { const px = fore + ARCH * Math.cos(a * Math.PI), z = wheels.r + ARCH * Math.sin(a * Math.PI) - 0.01; pipe(kit, [[px, s * 0.42, z], [px, s * 0.92, z]], 0.022, DARK, 6); }
  }
  // The rear beam, a light and the hook.
  kit.box(0.07, 1.3, 0.12, c(0.85), at(-2.56, 0, 0.6)).box(0.04, 0.13, 0.08, DARK, at(-2.61, -0.5, 0.6)).box(0.012, 0.1, 0.05, '#7c2a20', at(-2.633, -0.5, 0.6));
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.8));
  turret(m, c, line);
  m._number(m.frame, 0.42, at(0.24, PLAN[0][1] + 0.03, 1.1), at(0.24, -PLAN[0][1] - 0.03, 1.1));
}
