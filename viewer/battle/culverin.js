// The tank destroyer of the second faction (vehicles.js), the light tank's (sloop.js) sister on a longer
// hull: the same closed sides, nose and driver's post, the engine behind him under a low deck, and behind that
// three men at a very long gun in an open pen, with nothing before them but a folded shield of thin plates.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, LEATHER, RUST, SOOTY, pipe, prism, slab } from './coachwork.js';
import { arch, between } from './frigate.js';
import { flank, fore } from './sloop.js';
import { laid, loopTracks, rivet, rivets, slit } from './riveted.js';
import { round } from './crew.js';
import { GUN, TURRET } from './weather.js';

const ON = 0.42, REAR = [-2.36, 0.56, 0.4], ROUND = [[-1.74, 0.46, 0.4], [1.62, 0.46, 0.4], [2.26, 0.62, 0.46], REAR];       // ON: how much farther ahead its front is than the light tank's; circles the track lies round, [x, z, r]
const HULL = { low: 0.36, waist: 1.0, tail: -2.54, wide: 0.9, deck: 1.3, step: 1.74, pen: -0.42, nose: 2.12 };       // `step`: where the narrow part in front begins; `pen`: where the engine's deck ends
const FOLD = 1.78, SHIELD = [[-0.07, 0.25, 2.27], [-0.17, 0.62, 2.31], [-0.44, 0.93, 2.27], [-0.88, 1.05, 2.12], [-1.34, 1.05, FOLD], [-1.68, 0.99, 1.36]];       // the edges of its left half, [x, y, how high]; above FOLD its plates lean inwards
const sheet = (x) => 1.1 + (x - HULL.pen) * 0.036;                             // the sheet over the track

/** The hull and the engine's deck: louvres, a lid, a low exhaust on the right, the folded rest for the gun. */
function engine(kit, c, line, W) {
  const { low, waist, wide: O, deck: D, step, pen, nose: N } = HULL;
  kit.add(prism([[pen, low], [N, low], [N, waist], [pen, waist]], -W + 0.004, W - 0.004), c(0.92));
  kit.add(prism([[pen, waist - 0.02], [step, waist - 0.02], [step, D], [pen, D]], -W, W), c(0.98)).add(prism([[pen, sheet(pen)], [step, 1.178], [step, D], [pen, D]], -O, O), c(0.98));
  for (const s of [1, -1]) {
    slab(kit, [[pen, s * (W - 0.02), sheet(pen) - 0.02], [1.6, s * (W - 0.02), sheet(1.6) - 0.02], [1.6, s * (W + 0.39), sheet(1.6) - 0.02], [pen, s * (W + 0.39), sheet(pen) - 0.02]], 0.02, c(1.05), [0, 0, 1]);
    laid(kit, [[pen + 0.03, s * O, 1.14], [step - 0.04, s * O, 1.2], [step - 0.04, s * O, D - 0.015], [pen + 0.03, s * O, D - 0.015]], 0.016, c(1.06), [0, s, 0], 0.15, 0.024);
    rivets(kit, [[step, s * (O - 0.05), D], [0.1, s * (O - 0.05), D]], [0, 0, 1], line, 0.13, 0.024); rivets(kit, [[1.56, s * (W + 0.35), sheet(1.56)], [pen, s * (W + 0.35), sheet(pen)]], [0, 0, 1], line, 0.17, 0.022);
    // A plate with louvres, a lid before it.
    laid(kit, [[0.2, s * 0.26, D], [0.2, s * 0.78, D], [0.98, s * 0.78, D], [0.98, s * 0.26, D]], 0.016, c(1.04), [0, 0, 1], 0.14, 0.022);
    for (let i = 0; i < 6; i++) kit.box(0.055, 0.4, 0.012, SOOTY, at(0.3 + i * 0.11, s * 0.52, D + 0.018)).box(0.075, 0.42, 0.016, c(1.12), at(0.335 + i * 0.11, s * 0.52, D + 0.036, 0, -0.45));
  }
  laid(kit, [[1.08, -0.78, D], [1.08, -0.26, D], [1.5, -0.26, D], [1.5, -0.78, D]], 0.02, c(1.08), [0, 0, 1], 0.14, 0.022); for (const y of [-0.66, -0.38]) kit.box(0.05, 0.1, 0.035, DARK, at(1.51, y, D + 0.02));
  pipe(kit, [[1.16, -0.6, D + 0.02], [1.16, -0.6, D + 0.07], [1.16, -0.44, D + 0.07], [1.16, -0.44, D + 0.02]], 0.012, STEEL, 5);
  kit.post(0.08, 0.075, 0.05, c(1.12), at(1.36, 0.6, D + 0.02), 14).box(0.13, 0.025, 0.025, DARK, at(1.36, 0.6, D + 0.055));

  // The exhaust comes out of the side, through a silencer that lies along the sheet, and ends short of the shield.
  const y = -O - 0.14, z = 1.32;
  pipe(kit, [[1.42, -O + 0.06, z - 0.06], [1.42, y + 0.05, z - 0.06], [1.37, y, z - 0.04], [1.26, y, z], [-0.16, y, z], [-0.26, y - 0.02, z], [-0.33, y - 0.07, z]], 0.04, RUST, 9);
  kit.rod(0.098, 0.098, 0.8, RUST, at(0.72, y, z), 16).rod(0.03, 0.03, 0.012, SOOTY, at(-0.334, y - 0.073, z, 0, 0, 0.62), 8); for (const x of [0.38, 0.72, 1.06]) kit.rod(0.108, 0.108, 0.035, DARK, at(x, y, z), 16);
  for (const x of [0.5, 0.94, 0.04]) kit.box(0.04, 0.16, z - sheet(x) - 0.02, DARK, at(x, y, (z + sheet(x)) / 2 - 0.02));
  // On the sheet at the left a crowbar and a shovel.
  const q = O + 0.1; pipe(kit, [[-0.2, q, sheet(-0.2) + 0.05], [1.3, q, sheet(1.3) + 0.05]], 0.016, STEEL, 6);
  kit.handled(() => pipe(kit, [[-0.1, q + 0.1, sheet(-0.1) + 0.05], [0.8, q + 0.1, sheet(0.8) + 0.05]], 0.018, WOOD, 6)); kit.box(0.26, 0.15, 0.018, STEEL, at(0.92, q + 0.09, sheet(0.92) + 0.045, 0, -0.036)); for (const x of [0.06, 0.62, 1.16]) kit.box(0.04, 0.24, 0.06, DARK, at(x, q + 0.04, sheet(x) + 0.02));

  // The rest for the barrel: two legs on a hinge and a fork with a strap, folded back flat while the gun is in use.
  const h = D + 0.045, x0 = 1.42, x1 = 0.92;
  kit.rod(0.022, 0.022, 0.46, STEEL, at(x0, 0, h, 0, 0, Math.PI / 2), 8);
  for (const s of [1, -1]) { kit.box(0.09, 0.05, 0.09, c(0.8), at(x0, s * 0.2, D + 0.03)); pipe(kit, [[x0, s * 0.15, h], [x1, s * 0.1, h]], 0.022, c(1.1), 7); pipe(kit, [[x1, s * 0.1, h], [x1 - 0.06, s * 0.125, h], [x1 - 0.17, s * 0.13, h]], 0.026, c(1.1), 7); }
  kit.box(0.045, 0.24, 0.045, c(1.1), at(x1, 0, h)).box(0.05, 0.17, 0.016, LEATHER, at(x1 - 0.035, 0, h)).box(0.04, 0.2, 0.05, DARK, at(0.86, 0, D + 0.02)).box(0.035, 0.2, 0.035, c(1.1), at(1.2, 0, h));
}

/** The pen: a floor between the tracks, sheets beside it, low plates behind the shield, a rack for rounds. */
function pen(kit, c, line, W, floor, calibre) {
  const { low, tail, pen: front } = HULL, long = front - tail, mid = (front + tail) / 2, Y = SHIELD[5][1], rim = 1.36;
  kit.add(prism([[tail, low + 0.14], [tail + 0.2, low], [front + 0.01, low], [front + 0.01, floor], [tail, floor]], 0.02 - W, W - 0.02), c(0.9));
  for (let i = 0; i < 5; i++) kit.box(long - 0.24, 0.02, 0.008, c(1.05), at(mid, (i - 2) * 0.28, floor - 0.003));
  for (const s of [1, -1]) {
    kit.box(long, 0.03, 1.1 - floor + 0.04, c(0.8), at(mid, s * (W - 0.015), (1.1 + floor) / 2 - 0.02)); kit.handled(() => kit.box(long, 0.41, 0.022, c(1.0), at(mid, s * (W + 0.185), 1.089)));
    rivets(kit, [[-1.7, s * (W + 0.35), 1.1], [tail + 0.05, s * (W + 0.35), 1.1]], [0, 0, 1], line, 0.15, 0.022);
    // A low plate from the end of the shield to the tail.
    slab(kit, [[-1.66, s * (Y - 0.02), 1.09], [tail + 0.03, s * (Y - 0.02), 1.09], [tail + 0.03, s * (Y - 0.02), rim - 0.08], [-1.66, s * (Y - 0.02), rim]], 0.018, c(0.98), [0, s, 0]);
    rivets(kit, [[-1.76, s * Y, 1.14], [tail + 0.07, s * Y, 1.14]], [0, s, 0], line, 0.14, 0.022); rivets(kit, [[-1.76, s * Y, rim - 0.05], [tail + 0.07, s * Y, rim - 0.12]], [0, s, 0], line, 0.14, 0.022);
    pipe(kit, [[-1.66, s * (Y - 0.012), rim], [tail + 0.03, s * (Y - 0.012), rim - 0.08], [tail + 0.03, s * (Y - 0.012), 1.1]], 0.014, c(1.16), 6);
    kit.box(0.02, 0.2, 0.2, c(0.98), at(tail + 0.03, s * (Y - 0.11), 1.19));
  }
  // Behind, a flap to climb in over, hung on hinges, with a rolled sheet strapped to it, and a hook under it.
  kit.box(0.024, 2 * W - 0.04, 1.2 - floor + 0.12, c(0.98), at(tail + 0.012, 0, (1.2 + floor) / 2 - 0.06)); pipe(kit, [[tail + 0.012, 0.03 - W, 1.2], [tail + 0.012, W - 0.03, 1.2]], 0.016, c(1.16), 6);
  laid(kit, [[tail, -0.62, 0.56], [tail, 0.62, 0.56], [tail, 0.62, 0.78], [tail, -0.62, 0.78]], 0.02, c(1.04), [-1, 0, 0], 0.14, 0.024);
  for (const y of [-0.5, 0.5]) { kit.box(0.04, 0.09, 0.07, DARK, at(tail - 0.015, y, 0.83)); kit.box(0.028, 0.045, 0.28, LEATHER, at(tail - 0.165, y, 1.0)).box(0.17, 0.045, 0.02, LEATHER, at(tail - 0.08, y, 1.135)).box(0.17, 0.045, 0.02, LEATHER, at(tail - 0.08, y, 0.865)); }
  kit.cloth(() => kit.rod(0.13, 0.13, 1.26, CANVAS, at(tail - 0.13, 0, 1.0, 0, 0, Math.PI / 2), 12)); kit.box(0.05, 0.6, 0.02, c(0.9), at(tail - 0.03, 0, 0.87));
  for (const z of [0.05, 0.3]) kit.box(0.5, 0.36, 0.025, DARK, at(-2.24, -0.52, floor + z)); for (const x of [-2.48, -2.0]) kit.box(0.025, 0.36, 0.34, DARK, at(x, -0.52, floor + 0.17));
  for (let i = 0; i < 4; i++) for (const y of [-0.62, -0.44]) round(kit, calibre, at(-2.4 + i * 0.11, y, floor + 0.32, 0, -Math.PI / 2, 0));
}

/** The shield: two halves of thin plates, folded round the men like a screen, open above and behind; between them the gun. */
function shield(kit, m, c, line) {
  const p = (s, i, z) => { const [x, y] = SHIELD[i], k = 1 - Math.max(0, z - FOLD) * 0.2; return [-1 + (x + 1) * k, s * y * k, z]; }, { pen: front, deck: D } = HULL;
  for (const s of [1, -1]) {
    for (let i = 0; i < 5; i++) {
      const [a, b] = [SHIELD[i], SHIELD[i + 1]], n = [b[1] - a[1], s * (a[0] - b[0]), 0], up = [n[0], n[1], 0.2 * Math.hypot(n[0], n[1])], foot = i < 2 ? D - 0.01 : 1.09, [za, zb] = [Math.min(FOLD, a[2]), Math.min(FOLD, b[2])], long = Math.hypot(n[0], n[1]), e = 0.05 / long;
      const lie = (u, z, out = 0) => { const q = p(s, i, z), r = p(s, i + 1, z); return q.map((v, j) => v + (r[j] - v) * u + n[j] / long * out); };
      slab(kit, [lie(0, foot), lie(1, foot), lie(1, zb), lie(0, za)], 0.016, i === 3 ? m.paint : c(1.0), n);
      if (a[2] > FOLD) slab(kit, [lie(0, FOLD), lie(1, FOLD), ...(b[2] > FOLD ? [lie(1, b[2])] : []), lie(0, a[2])], 0.016, c(1.05), up);
      // Rivets down both edges and along the fold.
      for (const [u, z] of [[e, a[2]], [1 - e, b[2]]]) rivets(kit, [lie(u, foot + 0.06, 0.002), lie(u, Math.min(FOLD, z) - 0.05, 0.002)], n, line, 0.13, 0.022);
      if (i < 4) rivets(kit, [lie(e, FOLD - 0.04, 0.002), lie(1 - e, FOLD - 0.04, 0.002)], n, line, 0.12, 0.022);
      if (i === 2 || i === 3) laid(kit, [lie(e * 1.8, 1.16), lie(1 - e * 1.8, 1.16), lie(1 - e * 1.8, 1.7), lie(e * 1.8, 1.7)], 0.014, c(1.06), n, 0.15, 0.022);
    }
    pipe(kit, SHIELD.map(([, , z], i) => p(s, i, z)), 0.014, c(1.18), 6); pipe(kit, [p(s, 0, D), p(s, 0, FOLD), p(s, 0, SHIELD[0][2])], 0.014, c(1.18), 6); pipe(kit, SHIELD.slice(0, 5).map((_, i) => p(s, i, FOLD)), 0.009, c(1.14), 5);
    // Behind it ribs that hold it up, each with a foot.
    for (const [i, foot] of [[1, D], [2, 1.1], [3, 1.1], [4, 1.1]]) {
      const [x, y, z] = p(s, i, FOLD - 0.04), d = Math.hypot(x + 1, y), back = (k, h) => [x - (x + 1) / d * k, y - y / d * k, h];
      pipe(kit, [back(0.028, z), back(0.028, foot + 0.26), back(0.13, foot)], 0.017, c(0.82), 6);
    }
    const [a, b] = [p(s, 0, 2.03), p(s, 1, 2.03)]; slit(kit, at((a[0] + b[0]) / 2 - 0.012, (a[1] + b[1]) / 2 + s * 0.02, 2.03, 0, 0, s * Math.atan2(a[0] - b[0], Math.abs(b[1] - a[1]))).multiply(at(0, 0, 0, 0, -0.2)), c(1.12), SOOTY, 0.22);
  }
  kit.box(0.42, 0.6, 0.03, c(0.86), at(front + 0.16, 0, D));
}

export function culverin(m, kit) {
  const { size } = m, { gun, seats, tracks } = size, c = (k) => m._shade(k), W = tracks.gauge / 2, line = c(1.3), [gx, , gz] = gun.at;
  loopTracks(m, ROUND, { out: W + tracks.width / 2 + 0.02, width: tracks.width, drive: 3, pitch: 0.165, deep: 0.6 });
  for (const s of [1, -1]) flank(kit, c, s, W, { circles: ROUND, gap: { from: -0.3, to: 0.62, low: 0.62, high: 0.88 }, axles: [-1.7, 10], chutes: [-1.6, -0.9, 1.3], dx: ON });
  fore(kit, c, line, tracks, seats[0].y, { dx: ON, roof: 1.26, top: 1.34 }); engine(kit, c, line, W); pen(kit, c, line, W, seats[1].z, gun.calibre); shield(kit, m, c, line);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));
  kit.part('aerial').post(0.03, 0.03, 0.07, DARK, at(HULL.tail + 0.14, 0.9, 1.13), 6).post(0.011, 0.006, 1.7, DARK, at(HULL.tail + 0.14, 0.9, 1.99), 4).part();

  // The mount, on the end of the engine's deck: a post, two cheeks, the gunner's wheel and sight; ahead the gun's housing, an arch that fills the gap in the shield and turns with it.
  const t = new Kit(), z = HULL.deck - gz;
  t.post(0.2, 0.2, 0.03, c(0.75), at(0, 0, z + 0.025), 16).post(0.14, 0.12, 0.16, c(0.85), at(0, 0, z + 0.09), 14).box(0.2, 0.36, 0.05, c(0.8), at(0, 0, z + 0.18));
  for (const s of [1, -1]) t.box(0.18, 0.035, -z - 0.1, c(0.95), at(0, s * 0.165, (z + 0.2) / 2)).add(new THREE.CylinderGeometry(0.07, 0.07, 0.05, 12), STEEL, at(0, s * 0.17, 0));
  pipe(t, [[-0.1, 0.18, -0.2], [-0.3, 0.22, -0.2]], 0.016, STEEL, 6); t.rod(0.09, 0.09, 0.016, DARK, at(-0.31, 0.24, -0.2), 14);
  t.box(0.2, 0.05, 0.06, DARK, at(-0.16, 0.24, 0.16)).box(0.03, 0.03, 0.22, DARK, at(-0.12, 0.21, 0.06)).box(0.08, 0.08, 0.03, DARK, at(-0.1, 0.19, -0.02));
  const sole = z + 0.05, spring = 0.13, w = 0.3, q = 0.145, x0 = 0.27, x1 = 0.52, small = arch(q, sole + 0.05, spring, 12);
  between(t, arch(w, sole, spring, 12), small, x0, x1, c(1.02)); between(t, arch(w + 0.02, sole, spring, 12), small, x1 - 0.045, x1 + 0.014, c(1.14)); t.box(x1 - 0.05, 0.3, 0.05, c(0.9), at((x1 + 0.05) / 2, 0, sole + 0.025));
  for (let i = 0; i <= 6; i++) { const a = i * Math.PI / 6; rivet(t, [x1 + 0.014, 0.235 * Math.cos(a), spring + 0.235 * Math.sin(a)], [1, 0, 0], line, 0.024); }
  for (const s of [1, -1]) rivets(t, [[x1 + 0.014, s * 0.235, sole + 0.06], [x1 + 0.014, s * 0.235, spring - 0.06]], [1, 0, 0], line, 0.13, 0.024);
  m._mesh(t, m.turret, TURRET);

  // The gun: a square breech, a cradle, a bent plate that fills the arch as it tips, and a long tube in three steps with a plain ring.
  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  for (let i = 0; i < 9; i++) { const [a, b] = [i, i + 1].map((k) => -1.1 + k * 0.24), on = (k, a0) => [k * Math.cos(a0), k * Math.sin(a0)]; g.add(prism([on(0.29, a), on(0.325, a), on(0.325, b), on(0.29, b)], -0.13, 0.13), c(0.8)); }
  g.box(0.3, 0.24, 0.26, c(0.72), at(-0.39)).box(0.05, 0.17, 0.18, DARK, at(-0.55)).box(0.56, 0.17, 0.2, c(0.8), at(0.03)).box(0.7, 0.12, 0.08, c(0.66), at(-0.2, 0, -0.16)).box(0.12, 0.03, 0.03, STEEL, at(-0.46, -0.16, 0.08));
  g.rod(0.118, 0.1, 0.84, c(0.92), at(0.7), 16).rod(0.118, 0.118, 0.05, c(0.72), at(1.12), 16).rod(0.128, 0.128, 0.05, c(0.72), at(0.72), 16);
  g.rod(r * 2.05, r * 1.75, 1.5, c(0.86), at(1.85), 14).rod(r * 1.95, r * 1.95, 0.05, c(0.72), at(2.6), 14).rod(r * 1.6, r * 1.4, n - 2.6, c(0.84), at((n + 2.6) / 2), 14).rod(r * 1.9, r * 1.9, 0.12, c(0.7), at(n - 0.06), 14).rod(r, r, 0.012, SOOTY, at(n + 0.002), 10);
  m._mesh(g, m.gun, GUN);
  const [, Y] = SHIELD[3]; m._number(m.frame, 0.32, at(-1.11, Y + 0.02, 1.43), at(-1.11, -Y - 0.02, 1.43));
}
