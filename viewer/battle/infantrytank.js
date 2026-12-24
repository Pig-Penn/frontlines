// The body of the infantry tank (vehicles.js), which goes at the pace of the men it helps:
// broad and upright, in three steps. Thick plates hang the whole length of its sides, with
// openings where the mud falls out; on them a box with an upright face, on that a square
// turret, well forward, with a short gun in a broad round mount. Behind, a low flat deck
// with a bench along each edge and rails for men to ride on, and a telephone at the tail
// for those who walk.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { gunBarrel } from './guns.js';
import { DARK, PLATE, STEEL, WOOD, hook } from './tanks.js';
import { GLASS, PLANK, RUST, SOOTY, lamp, pipe, prism, slab, tracksUnder } from './coachwork.js';
import { grille } from './tankettes.js';
import { GUN, TURRET } from './weather.js';

// Running gear, as in tanks.js: ten small wheels a side, close together.
const GEAR = { wheels: 5, road: 0.243, face: 'dish', ends: 1.1, bogie: 0.25, sprocket: 0.27, idler: 0.24, drive: 'rear', top: 0.39 };
// Heights: the floor, the foot of the side plates, the shelf over the tracks, the deck behind and the roof of the box.
const FLOOR = 0.45, FOOT = 0.46, SHELF = 1.08, DECK = 1.36, ROOF = 1.76;
// The box: where its front is at a height, its back, half its width; and half the deck's width and its end.
const X = (z) => 1.9 - (z - SHELF) * 0.12, BACK = -0.95, SIDE = 1.36, EDGE = 1.24, TAIL = -2.95;

const plan = (half, z) => [...half.map(([x, y]) => [x, -y, z]), ...half.slice().reverse().map(([x, y]) => [x, y, z])];

/** The tub between the tracks with its thick nose, and what hangs on nose and tail. */
function tub(m, kit, c, tf) {
  const W = m.size.tracks.gauge / 2;
  kit.part('body').add(prism([[TAIL + 0.1, FLOOR], [2.45, FLOOR], [2.92, 0.76], [1.86, SHELF + 0.02], [TAIL, SHELF + 0.02], [TAIL, 0.72]], -W, W), c(0.92)).part();
  slab(kit, [[2.45, 0.02 - W, FLOOR], [2.45, W - 0.02, FLOOR], [2.92, W - 0.02, 0.75], [2.92, 0.02 - W, 0.75]], tf * 0.8, c(0.98), [1, 0, -1]);
  const top = (x) => 0.76 + (2.92 - x) * 0.34 / 1.06, a = Math.atan(0.34 / 1.06);
  slab(kit, [[2.92, 0.02 - W, 0.77], [2.92, W - 0.02, 0.77], [1.86, W - 0.02, top(1.86)], [1.86, 0.02 - W, top(1.86)]], tf * 0.8, c(1.1), [0.3, 0, 1]);
  for (let i = 0; i < 9; i++) {                            // spare links in a row on the nose
    const on = (dx, up) => at(2.34, -0.76 + i * 0.19, top(2.34) + tf * 0.84, 0, a).multiply(at(dx, 0, up));
    kit.box(0.44, 0.165, 0.05, '#34342f', on(0, 0.025)).box(0.05, 0.17, 0.035, STEEL, on(0, 0.06));
  }
  for (const s of [1, -1]) { hook(kit, 2.8, s * W * 0.66, 0.6, 1, c(0.85)); hook(kit, TAIL + 0.02, s * W * 0.7, 0.64, -1, c(0.85)); }
  hook(kit, m.size.hook[0] + 0.05, 0, m.size.hook[1], -1, c(0.72));
}

/** One side: the shelf over the track, the plates that hang outside it and their openings. */
function side(m, kit, c, s, ts) {
  const { gauge, width } = m.size.tracks, W = gauge / 2, inner = W + width + 0.05, outer = inner + ts, y = s * (W + outer) / 2, wide = outer - W;
  for (const [e, x0, x1] of [[-1, -2.62, -1], [0, -1, 1], [1, 1, 2.62]]) {
    kit.part('guard', { x: (x0 + x1) / 2, y: s * W, z: SHELF, half: (x1 - x0) / 2, side: s, end: e });
    kit.handled(() => kit.box(x1 - x0, inner - W, 0.2, c(0.9), at((x0 + x1) / 2, s * (W + inner) / 2, SHELF - 0.1)));
    if (e) for (const [a, b] of [[[2.6, SHELF - 0.02], [3.02, 0.9]], [[3.02, 0.9], [3.14, 0.66]]]) {
      kit.box(Math.hypot(b[0] - a[0], b[1] - a[1]) + 0.03, wide, 0.045, c(0.96), at(e * (a[0] + b[0]) / 2, y, (a[1] + b[1]) / 2, 0, e * Math.atan2(a[1] - b[1], b[0] - a[0])));
    }
  }
  kit.part('skirt', { y: s * inner, top: SHELF, side: s });
  const plate = (line, k) => slab(kit, line.map(([x, z]) => [x, s * inner, z]), ts, c(k), [0, s, 0]), up = 0.86, low = 0.66, half = 1.98;
  for (const e of [1, -1]) plate([[half, FOOT], [2.3, FOOT], [3.0, 0.72], [3.0, 0.89], [2.6, SHELF], [half, SHELF]].map(([x, z]) => [e * x, z]), 1.04);
  plate([[-half, up], [half, up], [half, SHELF], [-half, SHELF]], 1.04); plate([[-half, FOOT], [half, FOOT], [half, low], [-half, low]], 1.04);
  const holes = [-1.5, -0.5, 0.5, 1.5], h = 0.34, ends = [-half, ...holes.flatMap((x) => [x - h, x + h]), half];
  for (let i = 0; i < ends.length; i += 2) plate([[ends[i], low], [ends[i + 1], low], [ends[i + 1], up], [ends[i], up]], 1.04);
  for (const x of holes) {                                 // a chute in each opening, down and out
    slab(kit, [[x - h, s * (outer - 0.025), low], [x + h, s * (outer - 0.025), low], [x + h, s * (inner + 0.005), up], [x - h, s * (inner + 0.005), up]], 0.012, c(0.6), [0, s, 0.4]);
    kit.box(2 * h + 0.08, 0.03, 0.035, c(1.16), at(x, s * (outer + 0.01), up + 0.02));
  }
  for (const z of [FOOT + 0.07, SHELF - 0.07]) for (let i = 0; i < 12; i++) kit.box(0.05, 0.03, 0.05, c(0.78), at(-2.2 + i * 0.4, s * (outer + 0.005), z));
  kit.part('lamp'); lamp(kit, 2.42, s * (W + 0.3), SHELF + 0.24, c(0.84), 0.115, 0.17); kit.part();
}

/** The box the men sit in: a very thick upright face with a slot and a machine gun, thick sides. */
function box(m, kit, c, tf, ts) {
  const ring = (z) => [[BACK, -SIDE, z], [X(z), -SIDE, z], [X(z), SIDE, z], [BACK, SIDE, z]], b = SIDE + ts, lean = Math.atan(0.12);
  kit.part('body').add(loft([ring(SHELF - 0.02), ring(ROOF)]), m.paint).part();
  for (const s of [1, -1]) {
    slab(kit, [[BACK, s * SIDE, SHELF], [X(SHELF), s * SIDE, SHELF], [X(ROOF), s * SIDE, ROOF - 0.02], [BACK, s * SIDE, ROOF - 0.02]], ts, c(1.04), [0, s, 0]);
    pipe(kit, [[-0.75, s * b, 1.6], [-0.75, s * (b + 0.07), 1.6], [1.2, s * (b + 0.07), 1.6], [1.2, s * b, 1.6]], 0.018, DARK); pipe(kit, [[0.22, s * b, 1.6], [0.22, s * (b + 0.07), 1.6]], 0.016, DARK);
    kit.add(new THREE.CylinderGeometry(0.13, 0.13, 0.03, 14), c(0.86), at(0.95, s * (b + 0.01), 1.38)).box(0.12, 0.03, 0.03, DARK, at(0.95, s * (b + 0.03), 1.38));
  }
  slab(kit, [[X(SHELF), -b, SHELF], [X(SHELF), b, SHELF], [X(ROOF), b, ROOF + 0.02], [X(ROOF), -b, ROOF + 0.02]], tf, c(1.12), [1, 0, 0.1]);
  const on = (out, y, z) => at(X(z) + tf, y, z, 0, -lean).multiply(at(out));
  for (const s of [1, -1]) for (const z of [1.2, 1.42, 1.64]) kit.box(0.02, 0.18, 0.1, c(0.92), on(0.004, s * (b - 0.1), z));          // the sides lock into it
  // The driver's slot, between two thick bars, on the left; the machine gun in its ball on the right.
  const y = 0.74;
  for (const e of [1, -1]) kit.box(0.15, 0.62, 0.11, c(e > 0 ? 1.14 : 0.98), on(0.055, y, 1.5 + e * 0.085));
  kit.box(0.07, 0.52, 0.07, SOOTY, on(0.04, y, 1.5)); for (const e of [1, -1]) kit.box(0.16, 0.07, 0.28, c(1.04), on(0.055, y + e * 0.33, 1.5));
  const gun = on(0, -y, 1.44).elements;
  kit.box(0.08, 0.54, 0.44, c(1.0), on(0.03, -y, 1.44)); kit.add(new THREE.SphereGeometry(0.16, 14, 10), c(0.86), on(0.02, -y, 1.44)).add(new THREE.TorusGeometry(0.155, 0.028, 6, 18).rotateY(Math.PI / 2), c(1.16), on(0.072, -y, 1.44));
  kit.rod(0.06, 0.055, 0.2, STEEL, at(gun[12] + 0.22, -y, gun[14]), 10).rod(0.027, 0.027, 0.3, DARK, at(gun[12] + 0.43, -y, gun[14]), 7);
  for (const e of [1, -1]) for (const f of [1, -1]) kit.box(0.04, 0.05, 0.05, DARK, on(0.08, -y + e * 0.23, 1.44 + f * 0.18));
  // Hatches of the two in front, beside the turret, each with its periscope.
  for (const s of [1, -1]) {
    kit.part('lid', { hinge: [1.27, s * 1.06, ROOF + 0.03], hole: [1.5, s * 1.06, ROOF + 0.007, 0.2] });
    kit.post(0.22, 0.21, 0.045, c(1.12), at(1.5, s * 1.06, ROOF + 0.022), 14).box(0.12, 0.22, 0.04, DARK, at(1.31, s * 1.06, ROOF + 0.03)).part();
    kit.box(0.1, 0.18, 0.08, c(0.95), at(1.74, s * 1.06, ROOF + 0.04)).box(0.015, 0.14, 0.04, GLASS, at(1.795, s * 1.06, ROOF + 0.05));
  }
}

/** The deck behind: air for the engine in the middle, a bench along each edge with a rail behind it, and the tail. */
function deck(m, kit, c) {
  kit.part('body').add(prism([[TAIL, SHELF - 0.02], [BACK + 0.02, SHELF - 0.02], [BACK + 0.02, DECK], [TAIL + 0.06, DECK]], -EDGE, EDGE), c(0.94)).part();
  for (const x of [-1.5, -2.36]) grille(kit, c, x, 0, DECK, 0.76, 1.42, 6);
  for (const s of [1, -1]) {
    kit.part('stow', { side: s });
    for (const y of [1.0, 1.15]) kit.box(1.72, 0.13, 0.045, PLANK, at(-1.94, s * y, DECK + 0.075));
    for (const x of [-1.2, -1.94, -2.68]) kit.box(0.07, 0.3, 0.06, DARK, at(x, s * 1.075, DECK + 0.025));
    const z = DECK + 0.36, y = s * 0.86;
    pipe(kit, [[-1.1, y, DECK - 0.01], [-1.1, y, z], [-2.78, y, z], [-2.78, y, DECK - 0.01]], 0.021, DARK, 7); pipe(kit, [[-1.94, y, DECK - 0.01], [-1.94, y, z]], 0.018, DARK);
    kit.part();
    // Lamps and a step at the tail.
    kit.box(0.05, 0.1, 0.08, DARK, at(TAIL - 0.09, s * 1.1, 1.2)).box(0.02, 0.07, 0.05, '#8c2a20', at(TAIL - 0.12, s * 1.1, 1.2));
    pipe(kit, [[TAIL - 0.05, s * 0.16 - 0.38, 0.86], [TAIL - 0.17, s * 0.16 - 0.38, 0.86]], 0.018, DARK);
  }
  slab(kit, [[TAIL, 0.02 - EDGE, SHELF], [TAIL, EDGE - 0.02, SHELF], [TAIL + 0.05, EDGE - 0.02, DECK - 0.01], [TAIL + 0.05, 0.02 - EDGE, DECK - 0.01]], 0.07, c(1.06), [-1, 0, 0]);
  slab(kit, [[TAIL, 0.96, 0.74], [TAIL, -0.96, 0.74], [TAIL, -0.96, SHELF], [TAIL, 0.96, SHELF]], 0.07, c(1.0), [-1, 0, 0]);
  pipe(kit, [[TAIL - 0.17, -0.54, 0.86], [TAIL - 0.17, -0.22, 0.86]], 0.022, DARK);
  // The silencer on the left; the telephone in its box on the right, at the height of a man's hand.
  kit.add(new THREE.CylinderGeometry(0.13, 0.13, 0.86, 12), RUST, at(TAIL - 0.21, 0.5, 1.16));
  for (const y of [0.2, 0.8]) kit.add(new THREE.CylinderGeometry(0.142, 0.142, 0.05, 12), DARK, at(TAIL - 0.21, y, 1.16)).box(0.18, 0.05, 0.06, DARK, at(TAIL - 0.12, y, 1.16));
  kit.rod(0.05, 0.05, 0.2, RUST, at(TAIL - 0.4, 0.84, 1.18), 8).rod(0.036, 0.036, 0.012, SOOTY, at(TAIL - 0.502, 0.84, 1.18), 8);
  kit.box(0.17, 0.3, 0.36, c(0.86), at(TAIL - 0.14, -0.78, 1.17)).box(0.03, 0.26, 0.31, c(1.14), at(TAIL - 0.235, -0.78, 1.17)).box(0.22, 0.34, 0.03, c(1.1), at(TAIL - 0.16, -0.78, 1.365));
  kit.box(0.03, 0.04, 0.09, DARK, at(TAIL - 0.26, -0.68, 1.17)); for (const z of [1.07, 1.27]) kit.box(0.03, 0.05, 0.05, DARK, at(TAIL - 0.245, -0.9, z));
}

/** What lies on the shelves beside the box: a cable on the left, tools on the right. */
function stowage(kit, y) {
  const z = SHELF + 0.035;
  kit.part('cloth').rod(0.026, 0.026, 2.3, '#6e706a', at(0.6, y, z), 7);
  for (const x of [-0.6, 1.8]) kit.add(new THREE.TorusGeometry(0.075, 0.026, 5, 10), '#6e706a', at(x, y, z));
  for (const x of [-0.3, 0.6, 1.5]) kit.box(0.06, 0.12, 0.05, DARK, at(x, y, z));
  kit.rod(0.026, 0.026, 1.0, WOOD, at(0.95, -y, z), 7).box(0.26, 0.17, 0.03, STEEL, at(1.55, -y, z)).rod(0.026, 0.026, 0.8, WOOD, at(-0.35, -y, z), 7).box(0.06, 0.2, 0.05, STEEL, at(0.06, -y, z));
  for (const x of [-0.6, 0.6, 1.25]) kit.box(0.05, 0.1, 0.05, DARK, at(x, -y, z));
  kit.part();
}

function turret(m, c, tf, ts) {
  const { gun, seats } = m.size, [tx, , tz] = gun.at, low = ROOF + 0.05 - tz, high = 2.56 - tz, t = new Kit(), mid = (low + high) / 2, tall = high - low;
  const ring = (z, k) => plan([[-0.95 * k, 0.8 * k], [-0.78 * k, k], [0.62 * k, k], [k, 0.78 * k]], z);
  t.add(loft([ring(low, 1), ring(high, 0.965)]), m.paint);
  const lean = Math.atan(0.035 / tall);
  t.box(tf, 1.56, tall * 0.94, c(1.12), at(0.985 + tf / 2, 0, mid, 0, -lean));
  // Two jaws that hold the round mount of the gun between them.
  for (const s of [1, -1]) {
    t.add(prism([[1.05, -0.33], [1.24, -0.33], [1.38, -0.17], [1.38, 0.17], [1.24, 0.33], [1.05, 0.33]], s * 0.7 - 0.07, s * 0.7 + 0.07), c(1.02));
    for (const z of [-0.2, 0, 0.2]) t.add(new THREE.CylinderGeometry(0.035, 0.035, 0.03, 6), DARK, at(1.22, s * 0.775, z));
    t.box(1.3, ts, tall * 0.86, c(1.05), at(-0.08, s * (0.983 + ts / 2), mid, s * lean));
    t.add(new THREE.CylinderGeometry(0.1, 0.1, 0.02, 12), c(0.84), at(-0.52, s * (0.985 + ts), mid - 0.02));
    pipe(t, [[-0.6, s * (0.97 + ts), high - 0.1], [-0.6, s * (1.03 + ts), high - 0.1], [0.4, s * (1.03 + ts), high - 0.1], [0.4, s * (0.97 + ts), high - 0.1]], 0.016, DARK);
  }
  // The radio hangs out behind in a box of its own, a bin on its back.
  t.add(prism([[-1.44, mid - 0.14], [-0.85, mid - 0.24], [-0.85, high - 0.05], [-1.44, high - 0.09]], -0.72, 0.72), c(0.98)).box(0.02, 1.2, 0.03, DARK, at(-1.45, 0, mid + 0.12));
  for (const y of [-0.4, 0.4]) t.box(0.03, 0.06, 0.12, DARK, at(-1.45, y, mid + 0.1));
  // Three short tubes that throw smoke, on the right.
  t.box(0.34, 0.06, 0.12, c(0.86), at(0.38, -1.11, 0.02));
  for (let i = 0; i < 3; i++) t.rod(0.05, 0.05, 0.26, c(0.74), at(0.27 + i * 0.12, -1.175, 0.06, 0, -0.7, 0), 10).rod(0.038, 0.038, 0.012, SOOTY, at(0.27 + i * 0.12, -1.175, 0.06, 0, -0.7, 0).multiply(at(0.128)), 8);
  // On the roof: the commander's tower with its lid laid back, the loader's two flaps, a sight, a fan, eyes to lift it by.
  const chief = seats.find((q) => q.who === 'commander'), cx = chief.x - tx, cy = chief.y, up = 0.24;
  t.part('cupola', { hole: [cx, cy, high + up + 0.004, 0.27] }).post(0.38, 0.35, up, c(0.96), at(cx, cy, high + up / 2 - 0.01), 16).post(0.36, 0.36, 0.035, c(1.14), at(cx, cy, high + up - 0.015), 16).post(0.27, 0.27, 0.01, SOOTY, at(cx, cy, high + up + 0.006), 14);
  for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 + 0.2; t.box(0.05, 0.15, 0.07, GLASS, at(cx + 0.35 * Math.cos(a), cy + 0.35 * Math.sin(a), high + 0.13, 0, 0, a)); }
  t.post(0.3, 0.29, 0.045, c(1.12), at(cx - 0.6, cy, high + up - 0.03, 0, 0.22), 16).box(0.13, 0.2, 0.06, c(0.76), at(cx - 0.36, cy, high + up - 0.02)).part();
  for (const e of [1, -1]) { t.part('lid', { hinge: [-0.35, -0.45 + e * 0.23, high + 0.02], turn: [-e * 2.1, 0, 0], hole: [-0.35, -0.45 + e * 0.11, high + 0.006, 0.22, 0.1] }).box(0.5, 0.22, 0.035, c(1.12), at(-0.35, -0.45 + e * 0.115, high + 0.016)).box(0.1, 0.04, 0.03, DARK, at(-0.35, -0.45 + e * 0.22, high + 0.03)); }
  t.part().box(0.22, 0.2, 0.13, c(1.06), at(0.52, 0.45, high + 0.05)).box(0.015, 0.14, 0.055, GLASS, at(0.636, 0.45, high + 0.065));
  t.post(0.19, 0.19, 0.04, c(0.86), at(0.42, -0.4, high + 0.01), 14).add(new THREE.SphereGeometry(0.15, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), c(1.04), at(0.42, -0.4, high + 0.02));
  for (const [x, y] of [[0.78, 0.6], [0.78, -0.6], [-0.78, 0.74], [-0.78, -0.74]]) t.add(new THREE.TorusGeometry(0.055, 0.018, 5, 10), DARK, at(x, y, high + 0.03, Math.PI / 2));
  t.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-1.26, -0.52, high - 0.05), 6).post(0.012, 0.007, 2.1, DARK, at(-1.26, -0.52, high + 1.02), 4).part();
  m._mesh(t, m.turret, TURRET);
  m._number(m.turret, 0.72, at(0.02, 0.985 + ts + 0.004, mid - 0.04, lean), at(-0.22, -0.985 - ts - 0.004, mid - 0.04, -lean));

  // The mount: a broad drum lying across, a thick collar, the machine gun beside it and a hole for the sight.
  const g = new Kit(), [ahead, beside] = gun.beside;
  g.add(new THREE.CylinderGeometry(0.29, 0.29, 1.24, 22), c(1.0)).box(0.16, 0.5, 0.4, c(1.08), at(0.27)).rod(0.2, 0.16, 0.34, c(0.96), at(0.51), 18).rod(0.172, 0.172, 0.05, c(0.8), at(0.67), 18);
  for (const y of [-0.2, 0.2]) for (const z of [-0.15, 0.15]) g.box(0.03, 0.045, 0.045, DARK, at(0.355, y, z));
  g.rod(0.055, 0.055, 0.12, c(0.8), at(0.3, beside, 0.02), 10).rod(0.027, 0.027, ahead - 0.1, DARK, at((ahead + 0.1) / 2, beside, 0.02), 7);
  g.box(0.04, 0.12, 0.07, c(0.84), at(0.285, 0.42, 0.05)).box(0.012, 0.07, 0.035, SOOTY, at(0.306, 0.42, 0.05));
  m._mesh(g, m.gun, GUN); gunBarrel(m);
}

export function infantryTank(m, kit) {
  const { gun, armour, tracks } = m.size, c = (k) => m._shade(k), tf = armour.front * PLATE, ts = armour.side * PLATE;
  m.spec = { gun, turret: { open: false }, hull: { fixed: false } };
  tracksUnder(m, GEAR);
  tub(m, kit, c, tf);
  for (const s of [1, -1]) side(m, kit, c, s, ts);
  box(m, kit, c, tf, ts);
  deck(m, kit, c);
  kit.part('ring').post(1.0, 0.98, 0.06, c(0.8), at(gun.at[0], 0, ROOF + 0.02), 24).part();
  stowage(kit, (SIDE + ts + tracks.gauge / 2 + tracks.width + 0.05 + ts) / 2);
  turret(m, c, armour.turret * PLATE, ts);
}
