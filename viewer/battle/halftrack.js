// What the three half-tracks of the second faction share (launch.js, gunboat.js, tug.js): the
// light car's ribbed hood behind the truck's arched grille, an open cab, one wheel on each side in
// front, and behind it a short track round three big wheels, with a shelf over it.

import * as THREE from '../vendor/three.module.min.js';
import { at } from './shapes.js';
import { DARK, hook } from './tanks.js';
import { GLASS, LEATHER, RUST, SOOTY, along, band, pipe, prism, seat, slab, steering } from './coachwork.js';
import { archedGrille, dishWheel, laid, loopTracks, mudguard, plateDoor, ribs, rivets, roundLamp, slotPlate } from './riveted.js';

/** Half the width of the body, the floor between the tracks, the shelf over them, the upper edge of the cab, where the body ends behind. */
export const SIDE = 0.98, FLOOR = 0.72, SHELF = 1.045, RIM = 2.0, REAR = -3.0;
const LOW = 0.62, INNER = 0.66, SHELF_OUT = 1.07, ARCH = 0.6;
const PLAN = [[-4, SIDE], [0.8, SIDE], [1.12, 0.72], [1.45, 0.56], [2.52, 0.48]];                 // the body from above: x, and half its width there
const HOOD = { rear: [1.12, 1.48], fore: [2.52, 1.2] }, SCREEN = [0.84, RIM], SLOT = [1.7, 1.82];
const ROUND = [[-2.1, 0.41, 0.35], [-0.62, 0.41, 0.35], [0.1, 0.66, 0.25], [-2.82, 0.6, 0.22]];     // circles the track lies round, [x, z, r]
const between = ([a, b], [c, d], x) => b + (d - b) * (x - a) / (c - a);
const wide = (x) => { const i = Math.max(1, PLAN.findIndex(([end]) => x <= end)); return between(PLAN[i - 1], PLAN[i], x); };
const top = (x) => between(HOOD.rear, HOOD.fore, x);

/** The hood, its grille, the bar in front and one lamp. */
function hood(kit, c, line) {
  const cut = (x, w = wide(x), z = top(x)) => [[-w, LOW], [w, LOW], [w, z - 0.05], [w - 0.05, z], [0.05 - w, z], [-w, z - 0.05]], xs = [1.09, 1.45, 2.52];
  for (let i = 0; i < 2; i++) kit.add(along(xs[i], cut(xs[i]), xs[i + 1], cut(xs[i + 1])), c(1.0));
  ribs(kit, c, [-0.68, -0.34, 0, 0.34, 0.68], [1.18, 1.45, 2.46], wide, top);
  archedGrille(kit, c, line, 2.5, { w: 0.44, low: 0.64, spring: 0.94 });
  rivets(kit, [[1.15, -wide(1.15) + 0.08, top(1.15)], [1.15, wide(1.15) - 0.08, top(1.15)]], [0.2, 0, 1], line, 0.12, 0.024);
  for (const s of [1, -1]) {
    // A lid over the engine in each side, and slots under it.
    const y = (x) => s * wide(x), turn = -s * Math.atan2(wide(1.5) - wide(2.4), 0.9);
    laid(kit, [[1.6, y(1.6), 1.0], [2.32, y(2.32), 1.0], [2.32, y(2.32), 1.17], [1.6, y(1.6), 1.3]], 0.02, c(1.06), [0.1, s, 0], 0.13, 0.024);
    for (const z of [0.74, 0.82, 0.9]) kit.box(0.56, 0.03, 0.03, SOOTY, at(1.95, y(1.95) + s * 0.004, z, 0, 0, turn));
    kit.add(prism([[2.3, 0.52], [2.88, 0.5], [2.96, 0.54], [2.96, 0.61], [2.7, 0.68], [2.3, 0.68]], s * 0.34 - 0.022, s * 0.34 + 0.022), c(1.08));
    hook(kit, 2.72, s * 0.18, 0.64, 1, c(0.8)); kit.rod(0.05, 0.05, 0.06, DARK, at(2.94, s * 0.95, 0.57, 0, 0, Math.PI / 2), 8);
  }
  kit.box(0.4, 0.68, 0.12, c(0.6), at(2.48, 0, 0.61)).rod(0.038, 0.038, 1.9, c(1.12), at(2.94, 0, 0.57, 0, 0, Math.PI / 2), 8);
  kit.box(0.05, 0.26, 0.05, DARK, at(2.4, 0.56, 1.1)); roundLamp(kit, 2.42, 0.68, 1.13, 0.11, c(0.95), c(0.75));
}

/** The front of an unarmoured cab: a low plate, and over it a windscreen of two panes in a frame. */
function windscreen(kit, panes, c) {
  const [x0, z0] = HOOD.rear, foot = 1.56, screen = (z) => x0 + (SCREEN[0] - x0) * (z - z0) / (RIM - z0), out = [RIM - z0, 0, x0 - SCREEN[0]];
  const p = (y, z) => [screen(z), y, z], w = (z) => wide(screen(z));
  slab(kit, [p(-w(z0), z0), p(w(z0), z0), p(w(foot), foot), p(-w(foot), foot)], 0.035, c(1.0), out);
  for (const s of [1, -1]) {
    pipe(kit, [p(s * 0.02, foot), p(s * (w(foot) - 0.03), foot), p(s * (w(RIM) - 0.05), RIM), p(s * 0.02, RIM), p(s * 0.02, foot)], 0.024, c(1.1), 6);
    slab(panes, [p(s * 0.04, foot + 0.02), p(s * (w(foot) - 0.05), foot + 0.02), p(s * (w(RIM) - 0.07), RIM - 0.02), p(s * 0.04, RIM - 0.02)], 0.008, GLASS, out);
    pipe(kit, [[screen(RIM - 0.03) + 0.03, s * 0.45, RIM - 0.03], [screen(foot + 0.1) + 0.03, s * 0.28, foot + 0.1]], 0.009, DARK, 4);
  }
}

/** The whole chassis, with the cab's front, floor and seats; `glazed` has a windscreen instead of a plate with a slot. */
export function chassis(m, kit, panes, { glazed = false } = {}) {
  const { size } = m, { wheels, tracks } = size, c = (k) => m._shade(k), line = c(1.3), [fore] = wheels.axles, mid = tracks.gauge / 2 + tracks.width / 2 + 0.02;
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);
  loopTracks(m, ROUND, { out: mid, width: tracks.width, drive: 2, pitch: 0.165, deep: 0.6, rollers: [...[-2.1, -1.36, -0.62].map((x) => [x, 0.41, 0.32]), [-2.82, 0.6, 0.19]] });
  hood(kit, c, line);

  // The frame, the front springs, the belly between the tracks and the axles of their wheels.
  for (const s of [1, -1]) {
    kit.box(5.5, 0.08, 0.14, c(0.6), at(-0.2, s * 0.38, 0.6));
    for (const [long, z] of [[0.9, 0.55], [0.56, 0.52]]) kit.box(long, 0.07, 0.025, DARK, at(fore, s * 0.5, z));
    kit.box(2.0, 0.1, 0.12, c(0.75), at(-1.36, s * (INNER - 0.03), 0.41));
  }
  kit.box(3.3, 2 * INNER - 0.04, 0.34, c(0.66), at(-1.25, 0, 0.53));
  for (const [x, z] of [[-2.1, 0.41], [-1.36, 0.41], [-0.62, 0.41], [0.1, 0.66], [-2.82, 0.6]]) kit.rod(0.05, 0.05, 2 * mid, DARK, at(x, 0, z, 0, 0, Math.PI / 2), 8);

  // The shelf over the tracks, bent down at both ends, and a step before the door.
  for (const s of [1, -1]) {
    kit.handled(() => band(kit, [[0.6, 0.84], [0.42, SHELF - 0.015], [REAR + 0.06, SHELF - 0.015], [REAR - 0.1, 0.88]], s * (INNER + SHELF_OUT) / 2, SHELF_OUT - INNER, c(0.94), 0.03));
    kit.box(3.42, 0.025, SHELF - FLOOR + 0.06, c(0.8), at(-1.28, s * INNER, (SHELF + FLOOR) / 2 - 0.03));
    kit.handled(() => kit.box(0.5, 0.22, 0.03, DARK, at(0.76, s * 0.92, 0.47)));
    for (const x of [0.58, 0.94]) pipe(kit, [[x, s * 0.38, 0.6], [x, s * 0.76, 0.6], [x, s * 0.88, 0.48]], 0.018, DARK, 5);
    mudguard(kit, c, s, { x: fore, z: wheels.r, r: ARCH, from: 0.74, to: 1.12 });
    for (const a of [0.3, 0.72]) { const px = fore + ARCH * Math.cos(a * Math.PI), z = wheels.r + ARCH * Math.sin(a * Math.PI) - 0.01; pipe(kit, [[px, s * 0.42, z], [px, s * 0.92, z]], 0.02, DARK, 6); }
  }

  // The cab: the plate in front, the floor, two seats, the dash and the wheel.
  if (glazed) windscreen(kit, panes, c); else slotPlate(kit, c, { low: HOOD.rear, high: SCREEN, slot: SLOT, wide, half: 0.6 });
  kit.box(1.6, 2 * INNER, 0.04, c(0.55), at(0.32, 0, FLOOR - 0.02)).box(0.38, 1.9, 0.04, c(0.55), at(0.62, 0, FLOOR - 0.02));
  kit.box(0.1, 1.36, 0.2, c(0.6), at(0.98, 0, 1.38)); steering(kit, 0.62, 0.42, 1.42, 0.18, 0.26);
  for (const [dy, r] of [[0, 0.05], [0.13, 0.036], [-0.13, 0.036]]) kit.rod(r, r, 0.014, GLASS, at(0.923, 0.1 + dy, 1.4), 10);
  for (const s of [1, -1]) { seat(kit, 0.38, s * 0.42, 1.05, 0.46, LEATHER, 0.4); kit.box(0.34, 0.4, 0.14, c(0.5), at(0.38, s * 0.42, 0.79)); }

  // One exhaust, low on the right, out under the rear beam.
  pipe(kit, [[1.2, -0.24, 0.5], [0.5, -0.24, 0.34], [-2.9, -0.24, 0.34], [REAR - 0.14, -0.24, 0.4]], 0.032, RUST, 8);
  kit.rod(0.075, 0.075, 0.7, RUST, at(-0.6, -0.24, 0.34), 12).rod(0.021, 0.021, 0.01, SOOTY, at(REAR - 0.152, -0.24, 0.402), 8);
  kit.box(0.08, 1.3, 0.14, c(0.85), at(REAR - 0.02, 0, 0.72)); hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.8));
  for (const s of [1, -1]) kit.box(0.04, 0.12, 0.07, DARK, at(REAR - 0.07, s * 0.56, 0.72)).box(0.012, 0.09, 0.045, '#7c2a20', at(REAR - 0.092, s * 0.56, 0.72));
  return { c, line };
}

/** A wall across the body at x, up to `z`: as wide as the body over the tracks, narrower between them. */
export const wall = (m, kit, x, z) => kit.box(0.03, 2 * SIDE - 0.02, z - SHELF + 0.02, m.paint, at(x, 0, (z + SHELF - 0.02) / 2)).box(0.03, 2 * INNER, SHELF - LOW, m.paint, at(x, 0, (SHELF + LOW) / 2));

/** The sides of the body: a plate each from the front plate back along `edge`, the [x, z] of its upper edge from ahead to the rear; with a door if `armoured`. */
export function sides(m, kit, c, edge, armoured = true) {
  const last = edge[edge.length - 1][0], high = edge[0][1], [s0, s1] = [1.7, 1.77];
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[last, SHELF - 0.01], [0.42, SHELF - 0.01], [0.42, 0.68], [0.8, 0.68], ...edge].map(([x, z]) => new THREE.Vector2(x, z)));
    if (armoured) shape.holes.push(new THREE.Path([[0.12, s0], [0.64, s0], [0.64, s1], [0.12, s1]].map(([x, z]) => new THREE.Vector2(x, z))));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.03, bevelEnabled: false }).translate(0, 0, -0.015).rotateX(Math.PI / 2), m.paint, at(0, s * (SIDE - 0.015), 0));
    const [fx, fy] = PLAN[2], corner = armoured ? [[SCREEN[0], s * wide(SCREEN[0]), RIM]] : [];
    slab(kit, [[0.8, s * SIDE, 0.68], [fx, s * fy, LOW], [fx, s * fy, HOOD.rear[1]], ...corner, [0.8, s * SIDE, high]].map(([x, y, z]) => [x, y - s * 0.03, z]), 0.03, c(0.97), [0.3, s, 0]);
    if (armoured) plateDoor(kit, c, s, { x0: 0.0, x1: 0.72, y: SIDE, z0: 1.12, z1: 1.94, slot: [s0, s1] });
  }
}
