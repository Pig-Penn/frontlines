// The light car of the second faction (vehicles.js): closed and plated, on four wheels. A long
// sloping hood with the tankette's ribs runs up into a front plate with one slot to see through;
// a padded canvas roof under straps; behind, a drum in a cage of bars, the spare wheel and the
// truck's pair of upright exhausts.

import * as THREE from '../vendor/three.module.min.js';
import { at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { CANVAS, LEATHER, SOOTY, along, band, cloth, pipe, prism, seat, slab, steering } from './coachwork.js';
import { dishWheel, laid, rivet, rivets, roundDoor, roundLamp, stack } from './riveted.js';

const LOW = 0.55, FLOOR = 0.58, WALL = 1.9, REAR = -1.2, COPPER = '#8a5a3a', STRAP = '#4d4732';
const PLAN = [[REAR, 0.76], [0.45, 0.76], [0.75, 0.665], [1.08, 0.56], [1.95, 0.5]];         // the body from above: x, and half its width there
const HOOD = { rear: [0.75, 1.4], fore: [1.9, 0.98] }, SCREEN = { low: HOOD.rear, high: [0.5, WALL] };        // [x, z] of the edges of the hood and of the plate above it
const SLOT = [1.6, 1.71], ARCH = 0.55;
const between = ([a, b], [c, d], x) => b + (d - b) * (x - a) / (c - a);
const wide = (x) => { const i = Math.max(1, PLAN.findIndex(([end]) => x <= end)); return between(PLAN[i - 1], PLAN[i], x); };
const top = (x) => between(HOOD.rear, HOOD.fore, x), screen = (z) => { const [[x0, z0], [x1, z1]] = [SCREEN.low, SCREEN.high]; return x0 + (x1 - x0) * (z - z0) / (z1 - z0); };

/** The hood, the round nose under it, its ribs, the lamp, and the bar in front. */
function hood(kit, c, line) {
  const cut = (w, z0, z1, r = 0.05) => [[-w, z0], [w, z0], [w, z1 - r], [w - r, z1], [r - w, z1], [-w, z1 - r]];
  const at_ = [[0.72, cut(wide(0.72), LOW, top(0.72))], [1.08, cut(wide(1.08), LOW, top(1.08))], [1.9, cut(0.503, 0.5, 0.98)], [1.99, cut(0.495, 0.53, 0.92)], [2.04, cut(0.48, 0.62, 0.81)]];
  for (let i = 0; i + 1 < at_.length; i++) kit.add(along(at_[i][0], at_[i][1], at_[i + 1][0], at_[i + 1][1]), c(i > 1 ? 0.92 : 1.0));
  for (const f of [-0.68, -0.34, 0, 0.34, 0.68]) for (const [x0, x1] of [[0.82, 1.08], [1.08, 1.82]]) for (const [half, thick, k] of [[0.04, 0.008, 0.62], [0.019, 0.042, 1.16]]) {
    const p = (x, e) => [x, f * wide(x) + e * half, top(x) - 0.002];
    slab(kit, [p(x0, -1), p(x1, -1), p(x1, 1), p(x0, 1)], thick, c(k), [0, 0, 1]);
  }
  for (const x of [0.785, 1.865]) rivets(kit, [[x, -wide(x) + 0.08, top(x)], [x, wide(x) - 0.08, top(x)]], [0.35, 0, 1], line, 0.11, 0.022);
  kit.box(0.05, 0.98, 0.03, c(1.14), at(1.915, 0, 0.985, 0, 0.36));
  for (const s of [1, -1]) {
    // A round lid to the engine in each side, and slots for its warm air.
    const x = 0.93, turn = Math.atan2(wide(0.75) - wide(1.08), 0.33) * -s, y = s * wide(x);
    kit.box(0.27, 0.02, 0.36, c(1.1), at(x, y, 1.06, 0, 0, turn));
    for (const z of [0.95, 1.03, 1.11, 1.19]) kit.box(0.19, 0.03, 0.028, SOOTY, at(x, y + s * 0.004, z, 0, 0, turn));
    rivets(kit, [[1.12, s * wide(1.12), 1.1], [1.84, s * wide(1.84), 0.88]], [0, s, 0], line, 0.11, 0.022);
    // The bar on its two arms, as on the tankette.
    kit.add(prism([[1.8, 0.5], [2.2, 0.45], [2.27, 0.48], [2.27, 0.55], [2.0, 0.66], [1.8, 0.66]], s * 0.32 - 0.02, s * 0.32 + 0.02), c(1.08));
    hook(kit, 2.0, s * 0.17, 0.58, 1, c(0.8));
  }
  kit.rod(0.032, 0.032, 1.5, c(1.12), at(2.245, 0, 0.51, 0, 0, Math.PI / 2), 8);
  for (const s of [1, -1]) kit.rod(0.042, 0.042, 0.05, DARK, at(2.245, s * 0.75, 0.51, 0, 0, Math.PI / 2), 8);
  roundLamp(kit, 1.86, 0.36, 1.1, 0.1, c(0.95), c(0.75)); kit.box(0.08, 0.06, 0.12, DARK, at(1.83, 0.36, 0.98));
}

/** The front plate with its slot, open right through, and a brow over it. */
function front(kit, c, line) {
  const [x0, z0] = SCREEN.low, [, z1] = SCREEN.high, out = [z1 - z0, 0, x0 - SCREEN.high[0]], w = (z) => wide(screen(z)), p = (y, z) => [screen(z), y, z], [a, b] = SLOT, S = 0.55;
  slab(kit, [p(-w(z0), z0), p(w(z0), z0), p(w(a), a), p(-w(a), a)], 0.035, c(1.0), out); slab(kit, [p(-w(b), b), p(w(b), b), p(w(z1), z1), p(-w(z1), z1)], 0.035, c(1.0), out);
  for (const s of [1, -1]) {
    slab(kit, [p(s * S, a), p(s * w(a), a), p(s * w(b), b), p(s * S, b)], 0.035, c(1.0), out);
    rivets(kit, [[screen(z0) + 0.036, s * (w(z0) - 0.05), z0 + 0.06], [screen(z1) + 0.036, s * (w(z1) - 0.05), z1 - 0.03]], out, line, 0.1, 0.022);
  }
  const lean = Math.atan2(x0 - SCREEN.high[0], z1 - z0);
  kit.box(0.03, 2 * S + 0.14, 0.03, c(1.14), at(screen(a - 0.02) + 0.04, 0, a - 0.02, 0, -lean)).box(0.1, 2 * S + 0.14, 0.022, c(1.14), at(screen(b) + 0.075, 0, b + 0.035, 0, 0.12));
  for (const y of [-0.5, 0, 0.5]) kit.box(0.09, 0.03, 0.05, c(0.8), at(screen(b) + 0.06, y, b + 0.055));
  kit.box(0.05, 0.03, b - a + 0.04, c(0.9), at(screen((a + b) / 2) + 0.012, 0, (a + b) / 2, 0, -lean));
}

export function skiff(m, kit) {
  const { size } = m, { wheels } = size, c = (k) => m._shade(k), line = c(1.3), Y = PLAN[0][1], [fore, aft] = wheels.axles;
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);
  hood(kit, c, line); front(kit, c, line);

  // Frame, springs and floor.
  for (const s of [1, -1]) {
    kit.box(1.0, 0.07, 0.09, c(0.6), at(-1.5, s * 0.36, 0.605)).box(2.3, 0.07, 0.1, c(0.6), at(0.0, s * 0.36, 0.52)).box(1.2, 0.07, 0.1, c(0.6), at(1.4, s * 0.36, 0.52));
    for (const x of [fore, aft]) for (const [long, z] of [[0.8, 0.53], [0.5, 0.505]]) kit.box(long, 0.06, 0.02, DARK, at(x, s * 0.45, z));
  }
  kit.box(1.94, 2 * Y - 0.02, 0.03, c(0.55), at(-0.22, 0, FLOOR - 0.015)).box(0.8, 2 * Y - 0.06, 0.05, c(0.75), at(-1.58, 0, 0.67));

  // The sides: a plate with a slot in it, a door each, and the plate that folds in to the hood.
  const [d0, d1] = [-0.46, 0.4], [s0, s1] = [1.56, 1.63];
  for (const s of [1, -1]) {
    const shape = new THREE.Shape([[REAR, LOW + 0.1], [-1.0, LOW], [0.45, LOW], [0.45, WALL], [REAR, WALL]].map(([x, z]) => new THREE.Vector2(x, z)));
    shape.holes.push(new THREE.Path([[-0.32, s0], [0.26, s0], [0.26, s1], [-0.32, s1]].map(([x, z]) => new THREE.Vector2(x, z))));
    kit.add(new THREE.ExtrudeGeometry(shape, { depth: 0.03, bevelEnabled: false }).translate(0, 0, -0.015).rotateX(Math.PI / 2), m.paint, at(0, s * (Y - 0.015), 0));
    const fold = PLAN[2];
    slab(kit, [[0.45, s * Y, LOW], [fold[0], s * fold[1], LOW], [fold[0], s * fold[1], SCREEN.low[1]], [0.5, s * wide(0.5), WALL], [0.45, s * Y, WALL]].map(([x, y, z]) => [x, y - s * 0.03, z]), 0.03, c(0.97), [0.3, s, 0]);
    const y = s * (Y + 0.004), seam = (x, z, long, high) => kit.box(long, 0.012, high, DARK, at(x, y, z));
    // The door is a plate of its own, laid on, in two parts with the slot between them.
    for (const [z0, z1] of [[0.68, s0 - 0.03], [s1 + 0.03, 1.84]]) laid(kit, [[d0, s * Y, z0], [d1, s * Y, z0], [d1, s * Y, z1], [d0, s * Y, z1]], 0.022, c(1.05), [0, s, 0], 0.16, 0.024);
    for (const x of [-0.39, 0.33]) kit.box(0.12, 0.022, s1 - s0 + 0.07, c(1.05), at(x, s * (Y + 0.011), (s0 + s1) / 2));
    seam(d0 - 0.012, 1.26, 0.016, 1.2); seam(d1 + 0.012, 1.26, 0.016, 1.2);
    kit.box(0.66, 0.05, 0.018, c(1.16), at(-0.03, s * (Y + 0.045), s1 + 0.035, s * -0.2));
    for (const z of [0.86, 1.72]) kit.box(0.09, 0.05, 0.06, c(0.72), at(d1 + 0.02, s * (Y + 0.02), z)).post(0.016, 0.016, 0.1, STEEL, at(d1 + 0.012, s * (Y + 0.045), z), 6);
    pipe(kit, [[-0.36, s * (Y + 0.02), 1.42], [-0.36, s * (Y + 0.07), 1.42], [-0.36, s * (Y + 0.07), 1.22], [-0.36, s * (Y + 0.02), 1.22]], 0.013, STEEL, 6);
    rivets(kit, [[-0.56, s * Y, 1.02], [-0.56, s * Y, 1.86]], [0, s, 0], line, 0.12, 0.022); rivets(kit, [[-1.15, s * Y, 1.86], [-0.6, s * Y, 1.86]], [0, s, 0], line, 0.12, 0.022);
    roundDoor(kit, [-0.86, s * Y, 1.3], s, 0.15, c(1.12), c(0.72));
    // The step.
    kit.handled(() => kit.box(0.52, 0.2, 0.028, DARK, at(-0.04, s * 0.86, 0.36)));
    for (const x of [-0.22, 0.14]) pipe(kit, [[x, s * 0.36, 0.5], [x, s * 0.7, 0.5], [x, s * 0.8, 0.37]], 0.016, DARK, 5);
  }
  // The rear plate, with a slot of its own.
  kit.box(0.03, 2 * Y - 0.04, WALL - 0.66, m.paint, at(REAR + 0.01, 0, (WALL + 0.66) / 2)); kit.box(0.03, 0.4, 0.06, SOOTY, at(REAR - 0.015, 0, 1.74)).box(0.05, 0.46, 0.018, c(1.16), at(REAR - 0.03, 0, 1.785));
  for (const s of [1, -1]) rivets(kit, [[REAR - 0.006, s * 0.7, 0.75], [REAR - 0.006, s * 0.7, 1.86]], [-1, 0, 0], line, 0.12, 0.022);

  // Inside: two seats, a bench over the axle, the dash and the wheel.
  for (const s of [1, -1]) { seat(kit, 0.05, s * 0.36, 0.91, 0.46, LEATHER, 0.44); kit.box(0.34, 0.4, 0.1, c(0.5), at(0.05, s * 0.36, 0.63)); }
  kit.cloth(() => kit.box(0.42, 1.3, 0.09, LEATHER, at(-0.88, 0, 0.865)).box(0.08, 1.3, 0.44, LEATHER, at(-1.12, 0, 1.13, 0, -0.1)));
  kit.box(0.4, 1.3, 0.24, c(0.5), at(-0.92, 0, 0.7)).box(0.1, 1.3, 0.18, c(0.6), at(0.62, 0, 1.3));
  steering(kit, 0.3, 0.36, 1.28, 0.18, 0.24);

  // The roof: padded canvas over a low arch, drawn in under three straps.
  const arch = (x, up, out = 0) => [[Y + 0.012, 1.82], [Y + 0.03 + out, 1.9], [0.68, 1.965], [0.42, 2.02], [0, 2.045], [-0.42, 2.02], [-0.68, 1.965], [-Y - 0.03 - out, 1.9], [-Y - 0.012, 1.82]].map(([y, z], i) => [x, y, z + (i > 0 && i < 8 ? up : 0)]);
  const straps = [0.36, -0.36, -1.08], rows = [arch(0.46, 0.03), arch(0.4, 0.03, 0.01)];
  straps.forEach((x, i) => { rows.push(arch(x, 0.03, 0.008)); if (i < 2) for (const u of [0.14, 0.32, 0.5, 0.68, 0.86]) rows.push(arch(x - 0.72 * u, 0.03 + 0.055 * Math.sin(Math.PI * u) ** 0.6, 0.008 + 0.022 * Math.sin(Math.PI * u) ** 0.6)); });
  rows.push(arch(-1.17, 0.025, 0.008), arch(-1.23, -0.02));
  const lip = SCREEN.high[0] + 0.05, ahead = rows[0].slice(1, -1).map(([, y]) => [lip, y * 0.97, WALL + 0.015]);
  cloth(kit, [ahead, rows[0].slice(1, -1)], CANVAS); cloth(kit, rows, CANVAS);
  const last = rows[rows.length - 1]; cloth(kit, [last, last.map(([x, y]) => [x + 0.02, y * 0.97, 1.82])], '#6d6748');
  kit.cloth(() => { for (const x of straps) { const s = arch(x, 0.036, 0.014); for (const e of [-0.02, 0, 0.02]) pipe(kit, s.map(([, y, z]) => [x + e, y, z]), 0.012, STRAP, 4); } });
  for (const x of straps) for (const s of [1, -1]) kit.box(0.08, 0.025, 0.06, STEEL, at(x, s * (Y + 0.02), 1.81));

  // Mudguards, round and standing clear; behind, a plate covers the upper half of the wheel, as on the truck.
  for (const x of [fore, aft]) {
    const arc = Array.from({ length: 11 }, (_, i) => { const a = i * Math.PI / 10; return [x + ARCH * Math.cos(a), wheels.r + ARCH * Math.sin(a)]; });
    for (const s of [1, -1]) {
      const [in_, out_] = [x === fore ? 0.7 : Y - 0.01, 1.072];
      kit.handled(() => band(kit, arc, s * (in_ + out_) / 2, out_ - in_, c(0.94), 0.026)); pipe(kit, arc.map(([px, z]) => [px, s * out_, z]), 0.016, c(1.12), 6);
      if (x === fore) { for (const a of [0.3, 0.72]) { const px = x + ARCH * Math.cos(a * Math.PI), z = wheels.r + ARCH * Math.sin(a * Math.PI) - 0.01; pipe(kit, [[px, s * 0.42, z], [px, s * 0.86, z]], 0.02, DARK, 6); } continue; }
      const y = s * out_, plate = prism([...arc, [x - ARCH, wheels.r - 0.02], [x + ARCH, wheels.r - 0.02]], y - 0.012, y + 0.012);
      kit.add(plate, c(1.02)).box(2 * ARCH + 0.03, 0.045, 0.03, c(1.14), at(x, y, wheels.r - 0.01));
      rivets(kit, arc.map(([px, z]) => [x + (px - x) * 0.9, y + s * 0.012, wheels.r + (z - wheels.r) * 0.9]), [0, s, 0], line, 0.13, 0.022);
    }
  }

  // Behind: the exhausts at the corners, the drum in its cage on the right, the spare wheel on the left.
  for (const s of [1, -1]) {
    stack(kit, [[-1.05, s * 0.3, 0.5], [-1.34, s * 0.5, 0.73], [-1.34, s * 0.8, 1.0], [-1.34, s * 0.8, 2.2]], 1.45, 0.06, 0.56, c(0.62));
    for (const z of [1.28, 1.62]) kit.box(0.2, 0.05, 0.035, DARK, at(-1.26, s * 0.75, z));
  }
  const [bx, by, br] = [-1.52, -0.36, 0.2], ring = (z, r = br + 0.045, high = 0.04) => kit.post(r, r, high, c(1.1), at(bx, by, z), 20);
  kit.post(br, br, 0.86, '#59544a', at(bx, by, 1.15), 20).post(br, br * 0.55, 0.1, COPPER, at(bx, by, 1.63), 20).post(0.06, 0.06, 0.1, COPPER, at(bx, by, 1.71), 10).post(br + 0.02, br + 0.02, 0.05, COPPER, at(bx, by, 1.57), 20);
  for (const z of [0.75, 1.13, 1.5]) ring(z);
  for (let i = 0; i < 14; i++) { const a = i * Math.PI / 7; kit.box(0.014, 0.03, 0.78, c(0.95), at(bx + (br + 0.04) * Math.cos(a), by + (br + 0.04) * Math.sin(a), 1.12, 0, 0, a)); }
  pipe(kit, [[bx, by, 1.72], [bx, by, 1.8], [bx + 0.04, by + 0.05, 1.86], [bx + 0.02, 0.02, 1.86], [bx + 0.02, 0.08, 1.8], [bx + 0.02, 0.08, 0.72]], 0.026, COPPER, 8);
  for (const z of [0.95, 1.4]) kit.box(0.16, 0.12, 0.05, DARK, at(REAR - 0.07, by, z));
  const [wx, wy, wz] = [-1.62, 0.44, 1.12];
  kit.merge(m.wheelShape, at(wx, wy, wz, 0, 0, Math.PI / 2)).box(0.34, 0.12, 0.12, DARK, at(-1.36, wy, wz));
  for (const s of [1, -1]) kit.box(0.4, 0.05, 0.05, DARK, at(-1.4, wy + s * 0.2, 0.71));
  // The locker between the spare wheel and the body, a rolled sheet on it, and the aerials.
  kit.box(0.27, 0.62, 0.62, c(0.92), at(-1.35, 0.4, 1.02)).box(0.3, 0.66, 0.03, c(1.1), at(-1.35, 0.4, 1.34));
  kit.cloth(() => kit.rod(0.085, 0.085, 0.6, CANVAS, at(-1.34, 0.4, 1.44, 0, 0, Math.PI / 2), 10)); for (const e of [-0.18, 0.18]) kit.rod(0.092, 0.092, 0.03, STRAP, at(-1.34, 0.4 + e, 1.44, 0, 0, Math.PI / 2), 10);
  kit.box(0.1, 0.14, 0.05, DARK, at(-1.23, 0.42, 1.72));
  kit.part('aerial').post(0.02, 0.02, 0.1, DARK, at(-1.24, 0.38, 1.76), 6).post(0.009, 0.005, 1.35, DARK, at(-1.24, 0.38, 2.4), 4).post(0.02, 0.02, 0.1, DARK, at(-1.24, 0.47, 1.76), 6).post(0.009, 0.005, 0.95, DARK, at(-1.24, 0.47, 2.2), 4).part();
  // The rear beam, lights and hook.
  kit.box(0.07, 1.5, 0.11, c(0.85), at(-1.98, 0, 0.62));
  for (const s of [1, -1]) kit.box(0.04, 0.12, 0.07, DARK, at(-2.02, s * 0.62, 0.62)).box(0.012, 0.09, 0.045, '#7c2a20', at(-2.043, s * 0.62, 0.62));
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.8));
  m._number(m.frame, 0.36, at(0.02, Y + 0.03, 1.08), at(0.02, -Y - 0.03, 1.08));
}
