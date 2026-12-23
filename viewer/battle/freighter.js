// The heavy truck of the second faction (vehicles.js), on eight wheels, the front four of which steer: the truck's
// flat-nosed cab (barge.js) made larger, with a broader grille, and a long bed with steel sides that fold down.

import { at } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, PLANK, RUST, SOOTY, band, chest, cloth, pipe, prism, seat, steering } from './coachwork.js';
import { cabin } from './barge.js';
import { dishWheel, rivet, rivets, roundDoor } from './riveted.js';
import { crate } from './trucks.js';

const K = 1.12, FLOOR = 1.1, ARCH = 0.71, ROPE = '#3f3a29';                 // K: how much larger the cab is than the truck's

/** Mudguards: round over the wheels that steer, and behind, one long plate over the upper half of both wheels. */
function guards(kit, c, line, { r, axles }) {
  const arc = (x, a0, a1, n = 8) => Array.from({ length: n + 1 }, (_, i) => { const a = (a0 + (a1 - a0) * i / n) * Math.PI; return [x + ARCH * Math.cos(a), r + ARCH * Math.sin(a)]; }), [first, second, third, last] = axles;
  for (const s of [1, -1]) {
    for (const x of [first, second]) { const over = arc(x, 0, 1, 10); kit.handled(() => band(kit, over, s * 1.03, 0.38, c(0.94), 0.028)); pipe(kit, over.map(([px, z]) => [px, s * 1.215, z]), 0.018, c(1.12), 6); }
    kit.box(0.05, 0.5, 0.05, DARK, at(second, s * 0.66, r + ARCH - 0.02));
    const over = [...arc(third, 0, 0.5, 5), ...arc(last, 0.5, 1, 5)], y = s * 1.255;
    kit.handled(() => band(kit, over, s * 0.95, 0.6, c(0.94), 0.028));
    kit.add(prism([...over, [last - ARCH, r - 0.06], [third + ARCH, r - 0.06]], y - 0.014, y + 0.014), c(1.02)).box(third - last + 2 * ARCH + 0.03, 0.05, 0.035, c(1.14), at((third + last) / 2, y, r - 0.05));
    const inner = over.map(([px, z]) => [px + (px > third ? -0.05 : px < last ? 0.05 : 0), y + s * 0.014, z - 0.06]); rivets(kit, inner, [0, s, 0], line, 0.17, 0.028);
    for (const x of [third + ARCH - 0.05, (third + last) / 2, last - ARCH + 0.05]) kit.box(0.05, 0.8, 0.05, DARK, at(x, s * 0.84, 0.98));
  }
}

/** What it carries: crates in front, barrels, and behind them something long under a sheet, tied down. */
function load(kit, F) {
  crate(kit, 0.62, 0.62, F, 0.95, 1.05, 0.8, 0.03); crate(kit, 0.6, -0.6, F, 1.0, 1.1, 0.7, -0.04); crate(kit, 0.62, 0.56, F + 0.83, 0.75, 0.8, 0.42, 0.12); crate(kit, 0.55, -0.62, F + 0.73, 0.5, 0.9, 0.34, -0.1);
  for (const [i, x] of [-0.35, -0.95].entries()) for (const y of [-0.92, -0.31, 0.3, 0.91]) {
    const px = x + (y * 7 % 1) * 0.02; kit.post(0.28, 0.28, 0.86, i ? '#4d5338' : '#555b3f', at(px, y, F + 0.43), 14); for (const z of [0.03, 0.29, 0.57, 0.83]) kit.post(0.292, 0.292, 0.03, '#3d4230', at(px, y, F + z), 14);
  }
  // The sheet hangs over the load in folds; ropes hold it at five places.
  const from = -4.6, to = -1.5, rows = Array.from({ length: 13 }, (_, i) => {
    const u = i / 12, x = from + (to - from) * u, end = Math.min(1, Math.min(u, 1 - u) * 9), sag = i % 3 ? 0.03 : 0, h = (0.78 + 0.3 * Math.sin(Math.PI * Math.min(1, u * 1.5))) * (0.5 + 0.5 * end) - sag, w = 0.98 - sag - (1 - end) * 0.06;
    return [[w + 0.12, 0.02], [w + 0.03, h * 0.45], [w - 0.06, h * 0.82], [0.62, h * 0.98], [0.2, h + 0.06], [-0.2, h + 0.05], [-0.62, h * 0.96], [0.06 - w, h * 0.82], [-w - 0.03, h * 0.45], [-w - 0.12, 0.02]].map(([y, z]) => [x, y, F + z]);
  });
  for (const [end, x] of [[rows[0], from - 0.05], [rows[12], to + 0.05]]) cloth(kit, [end, end.map(([, y]) => [x, y, F + 0.02])], '#6d6748');
  cloth(kit, rows, CANVAS);
  for (const i of [2, 4, 6, 8, 10]) pipe(kit, [[rows[i][0][0], 1.26, F + 0.06], ...rows[i].slice(1, -1).map(([x, y, z]) => [x, y * 1.015, z + 0.012]), [rows[i][0][0], -1.26, F + 0.06]], 0.012, ROPE, 4);
}

export function freighter(m, kit, panes) {
  const { size, version } = m, { bed, wheels } = size, c = (k) => m._shade(k), line = c(1.3), { axles } = wheels, first = axles[0], last = axles[3];
  m.wheelShape = dishWheel(wheels.r, wheels.w, c);
  // The cab is drawn as the truck's and then made larger, all but what fits the men.
  kit.larger(K, () => panes.larger(K, () => cabin(m, kit, panes, c, line, { grille: { w: 0.62, low: 0.72, spring: 1.36 }, lamps: 0.84, inside: false })));
  kit.box(1.9, 1.48, 0.05, c(0.6), at(2.54, 0, FLOOR - 0.025)).box(1.5, 0.32, 0.42, c(0.7), at(2.8, 0, FLOOR + 0.2)).box(0.14, 2.34, 0.22, c(0.68), at(3.24, 0, 1.76)); steering(kit, 2.74, 0.46, FLOOR + 0.7, 0.21, 0.4);
  for (const y of [0.34, 0.47, 0.6]) kit.rod(0.042, 0.042, 0.012, GLASS, at(3.165, y, 1.78), 8);
  for (const s of [1, -1]) { seat(kit, 2.49, s * 0.46, FLOOR + 0.33, 0.52, LEATHER, 0.54); kit.box(0.36, 0.44, 0.16, c(0.5), at(2.49, s * 0.46, FLOOR + 0.08)); }
  // On its roof a rail with a rolled sheet, and three small lamps.
  for (const y of [-0.5, 0, 0.5]) kit.box(0.07, 0.1, 0.07, DARK, at(3.12, y, 2.875)).box(0.012, 0.07, 0.045, '#d8a34a', at(3.16, y, 2.88));
  kit.cloth(() => kit.rod(0.13, 0.13, 1.7, CANVAS, at(1.98, 0, 2.97, 0, 0, Math.PI / 2), 10)); for (const y of [-0.55, 0.55]) kit.rod(0.138, 0.138, 0.04, '#4d4732', at(1.98, y, 2.97, 0, 0, Math.PI / 2), 10);

  // The frame, springs over each pair of axles, shafts, one exhaust low on the right.
  const long = bed.to - bed.from, mid = (bed.to + bed.from) / 2, F = bed.floor, W = bed.wide / 2, high = bed.high;
  for (const s of [1, -1]) {
    kit.box(8.4, 0.1, 0.22, c(0.6), at(-0.65, s * 0.44, 0.94)).box(long - 0.1, 0.09, 0.42, c(0.5), at(mid, s * 0.44, 1.23));
    for (const x of axles) for (const [l, z] of [[1.1, 0.79], [0.82, 0.755], [0.54, 0.72]]) kit.box(l, 0.09, 0.03, DARK, at(x, s * 0.44, z));
  }
  for (const x of [1.5, 0, -1.6, -3.38, -4.7]) kit.box(0.1, 0.88, 0.16, c(0.52), at(x, 0, 0.94));
  kit.rod(0.055, 0.055, first - last, STEEL, at((first + last) / 2, 0, 0.64), 8).box(0.9, 0.36, 0.36, c(0.5), at(1.75, 0, 0.8)).box(0.5, 0.3, 0.3, c(0.5), at(-0.6, 0, 0.72));
  pipe(kit, [[1.6, -0.3, 0.7], [1.0, -0.3, 0.52], [-1.5, -0.3, 0.52], [-1.78, -0.62, 0.52], [-1.86, -1.24, 0.5]], 0.04, RUST, 8); kit.rod(0.1, 0.1, 0.8, RUST, at(-0.9, -0.3, 0.52), 12).box(0.05, 0.09, 0.09, DARK, at(-1.4, -0.36, 0.64));
  kit.add(prism([[-1.9, 0.44], [-1.82, 0.44], [-1.82, 0.56], [-1.9, 0.56]], -1.27, -1.24), SOOTY);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.8)); kit.box(0.1, 2.1, 0.16, c(0.8), at(bed.from + 0.06, 0, 0.94));
  guards(kit, c, line, wheels);

  // The spare wheel behind the cab; between the wheels a locker with two round doors on the left, a drum of petrol and a box on the right.
  kit.merge(m.wheelShape, at(1.4, 0, 1.9, 0, 0, Math.PI / 2)).box(0.12, 0.34, 0.36, DARK, at(1.4, 0, 1.2));
  kit.box(1.76, 0.6, 0.62, c(0.92), at(-0.95, 0.94, 0.98)).box(1.8, 0.64, 0.035, c(1.1), at(-0.95, 0.94, 1.3)).box(0.012, 0.61, 0.63, DARK, at(-0.95, 0.94, 0.98)).box(1.2, 0.24, 0.1, DARK, at(-0.95, 0.56, 1.1));
  for (const x of [-1.39, -0.51]) { roundDoor(kit, [x, 1.24, 0.98], 1, 0.2, c(1.12), c(0.72)); for (const e of [-1, 1]) rivets(kit, [[x + e * 0.35, 1.24, 0.74], [x + e * 0.35, 1.24, 1.24]], [0, 1, 0], line, 0.13, 0.028); }
  kit.rod(0.3, 0.3, 1.1, c(0.92), at(-0.62, -0.92, 0.94), 18).post(0.055, 0.055, 0.08, STEEL, at(-0.62, -1.02, 1.24), 8);
  for (const e of [1, -1]) kit.rod(0.3, 0.18, 0.05, c(1.06), at(-0.62 + e * 0.57, -0.92, 0.94, 0, 0, e > 0 ? 0 : Math.PI), 18).rod(0.31, 0.31, 0.05, DARK, at(-0.62 + e * 0.33, -0.92, 0.94), 18).box(0.06, 0.5, 0.08, DARK, at(-0.62 + e * 0.33, -0.66, 1.17));
  chest(kit, -1.62, -0.96, 0.7, [0.52, 0.5, 0.48], c(0.9), c(1.1)); kit.box(0.2, 0.8, 0.07, DARK, at(-1.62, -0.76, 1.2));

  // The bed: planks on steel beams, sides in three leaves each with pressed ribs, hinges and catches, and a high frame behind the cab.
  for (let i = 0; i < 8; i++) kit.handled(() => kit.box(long, 2 * W / 8 - 0.012, 0.045, ['#6f5a38', PLANK, '#776038', '#87704a'][i % 4], at(mid, -W + (i + 0.5) * 2 * W / 8, F - 0.022)));
  for (let x = bed.from + 0.25; x < bed.to; x += 0.72) kit.box(0.09, 2 * W, 0.09, c(0.58), at(x, 0, F - 0.09));
  const leaf = (long, place) => {                                                 // one leaf, its middle at its foot, facing y
    const on = (x, y, z, ...turn) => place.clone().multiply(at(x, y, z, ...turn));
    kit.box(long - 0.03, 0.03, high, c(1.0), on(0, 0, high / 2)).box(long - 0.03, 0.05, 0.045, c(1.14), on(0, 0, high - 0.01));
    for (const z of [0.3, 0.62]) kit.box(long - 0.2, 0.022, 0.07, c(1.1), on(0, 0.022, high * z));
    for (const x of [-0.32, 0.32]) { kit.box(0.07, 0.04, 0.14, c(0.72), on(x * long, 0.02, 0.03)); for (const z of [0.12, 0.45, 0.8]) rivet(kit, new Array(3).fill(0).map((_, i) => on(x * long, 0.016, high * z + 0.03).elements[12 + i]), [0, 1, 2].map((i) => place.elements[4 + i]), line, 0.026); }
  };
  for (const s of [1, -1]) {
    kit.box(long, 0.06, 0.13, c(0.85), at(mid, s * W, F - 0.03));
    for (let i = 0; i < 3; i++) leaf(long / 3 - 0.06, at(bed.from + (i + 0.5) * long / 3, s * (W - 0.01), F, 0, 0, s > 0 ? 0 : Math.PI));
    for (let i = 0; i < 4; i++) kit.box(0.07, 0.07, high + 0.1, c(0.88), at(bed.from + 0.035 + i * (long - 0.07) / 3, s * (W - 0.005), F + high / 2)).box(0.09, 0.03, 0.09, STEEL, at(bed.from + 0.035 + i * (long - 0.07) / 3, s * (W + 0.03), F + high - 0.08));
    kit.box(0.05, 0.13, 0.09, DARK, at(bed.from - 0.01, s * 1.05, F - 0.12)).box(0.012, 0.1, 0.055, '#7c2a20', at(bed.from - 0.04, s * 1.05, F - 0.12));
  }
  leaf(2 * W - 0.1, at(bed.from, 0, F, 0, 0, Math.PI / 2)); leaf(2 * W - 0.1, at(bed.to, 0, F, 0, 0, -Math.PI / 2));
  for (const y of [-W + 0.06, -0.62, 0, 0.62, W - 0.06]) kit.box(0.05, 0.05, 1.2, c(0.9), at(bed.to - 0.05, y, F + 0.6)); for (const z of [0.75, 1.2]) kit.box(0.05, 2 * W - 0.08, 0.05, c(1.1), at(bed.to - 0.05, 0, F + z));
  if (version === 'loaded') load(kit, F);
  else {
    for (const s of [1, -1]) kit.handled(() => kit.box(3.2, 0.09, 0.09, WOOD, at(-0.9, s * 1.16, F + 0.045)));          // loose beams along the sides, a box and rope
    chest(kit, 0.82, 0.72, F, [0.5, 0.8, 0.36], '#4d5338', '#565d40'); kit.cloth(() => kit.rod(0.15, 0.15, 1.5, CANVAS, at(0.84, -0.45, F + 0.15, 0, 0, Math.PI / 2), 10));
  }
  m._number(m.frame, 0.56, at(2.35, 1.27 * 1.01, 1.59), at(2.35, -1.27 * 1.01, 1.59));
}
