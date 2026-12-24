// The light tank of the second faction (vehicles.js), short and stout: tracks right round
// closed sides with rounded ends, a nose like a barrel lying across between them, the driver
// in an upright post beside it, a wide round turret with one big hatch over both, and a long
// falling deck with the silencer lying across its end under a mesh.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, hook } from './tanks.js';
import { RUST, SOOTY, along, band, pipe, prism, slab } from './coachwork.js';
import { above, ahead, around, axleEnd, behind, below, chute, coax, cut, laid, loopTracks, rivet, rivetRing, rivets, roundLamp, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';

const REAR = [-1.92, 0.54, 0.4], ROUND = [[-1.3, 0.46, 0.4], [1.2, 0.46, 0.4], [1.84, 0.62, 0.46], REAR];       // circles the track lies round, [x, z, r]
const GAP = { from: -0.42, to: 0.5, low: 0.62, high: 0.88 };                   // the opening in a side where the mud falls out
const HULL = { low: 0.36, waist: 1.0, tail: -2.1, wide: 0.9, roof: 1.36, step: 1.32, deck: -0.45, end: 1.12 };       // `step`: where the narrow part in front begins; `deck` and `end`: where the roof begins to fall, and how low
const FORE = { front: 1.6, wide: 0.66, roof: 1.32 }, NOSE = { x: 1.7, z: 0.66, r: 0.34 }, POST = { x: 1.7, r: 0.3, top: 1.42 };
const BOWL = [[0.78, 1.4], [0.805, 1.5], [0.8, 1.63], [0.775, 1.73], [0.72, 1.82], [0.64, 1.89], [0.56, 1.93]], TOP = 1.945;       // the turret's side from its foot to its roof, [r, z]
const DRUM = { x: -2.17, z: 1.19, r: 0.15, half: 0.46 };

/** One closed side inside its track up to the toothed wheel, with the opening, its plates and what is on them.
 * The track lies round `circles`, the last two of them behind; `dx` is how much farther ahead its front is than the light tank's. */
export function flank(kit, c, s, W, { circles = ROUND, gap = GAP, axles = [-1.36, 8], chutes = [-1.3, 0.95], dx = 0 } = {}) {
  const whole = around(circles, 0.075, 0.2), y = s * (W + 0.35), solid = (outline, k, from = s * (W - 0.01), to = y) => kit.add(prism(outline, Math.min(from, to), Math.max(from, to)), c(k)), { from, to, low, high } = gap, eye = circles[3][0] + 0.4;
  solid(cut(cut(whole, ahead(eye)), behind(from)), 0.86); solid(cut(whole, ahead(to)), 0.86);
  for (const part of [below(low), above(high)]) solid(cut(cut(cut(whole, ahead(from - 0.01)), behind(to + 0.01)), part), 0.86);
  // The mud slides out over a floor that falls to the outside.
  slab(kit, [[from, s * W, high - 0.04], [to, s * W, high - 0.04], [to, y, low], [from, y, low]], 0.02, c(0.7), [0, s, 1]);
  const skin = around(circles, 0.1, 0.2), plate = (outline, thick, k) => laid(kit, outline.map(([x, z]) => [x, y, z]), thick, c(k), [0, s, 0], 0.15, 0.026);
  plate(cut(skin, ahead(to + 0.04)), 0.022, 1.06); plate(cut(cut(skin, ahead(eye + 0.03)), behind(from - 0.04)), 0.022, 1.06); plate(cut(cut(cut(skin, ahead(from)), behind(to)), below(low - 0.03)), 0.014, 0.98);
  for (let i = 0; i < axles[1]; i++) axleEnd(kit, axles[0] + i * 0.36, y, 0.24, s, 0.05, c(1.0));
  for (const z of [0.6, 0.78]) pipe(kit, [[1.68, y, z], [1.68, y + s * 0.07, z], [1.9, y + s * 0.07, z + 0.02], [1.9, y, z + 0.02]].map(([x, b, h]) => [x + dx, b, h]), 0.014, STEEL, 6);
  for (const x of chutes) chute(kit, x, y + s * 0.022, 0.72, s, c(0.8), 0.7);
}

/** The nose across between the tracks, with bands, the lamp and hooks; the driver's post at y0, up to `top`. */
function front(kit, c, line, W, y0, top, dx) {
  const { z, r } = NOSE, x = NOSE.x + dx, across = (y, radius, long, k, n = 26) => kit.rod(radius, radius, long, c(k), at(x, y, z, 0, 0, Math.PI / 2), n);
  across(0, r, 2 * W - 0.01, 1.0);
  for (const y of [-0.7, -0.13, 0.7]) { across(y, r + 0.014, 0.1, 1.1); for (let i = 0; i < 9; i++) { const a = -0.9 + i * 0.27; rivet(kit, [x + (r + 0.014) * Math.cos(a), y, z + (r + 0.014) * Math.sin(a)], [Math.cos(a), 0, Math.sin(a)], line, 0.024); } }
  const ly = -0.42, lz = 1.08; roundLamp(kit, x + 0.1, ly, lz, 0.1, c(0.95), c(0.75));
  kit.box(0.24, 0.2, 0.14, c(0.82), at(x + 0.05, ly, 0.96)).add(along(x - 0.02, [[-0.125, 0], [0.125, 0], ...Array.from({ length: 7 }, (_, i) => [0.125 * Math.cos(i * Math.PI / 6), 0.06 + 0.125 * Math.sin(i * Math.PI / 6)])].map(([a, b]) => [a + ly, b + lz - 0.06]), x + 0.09, [[-0.125, 0], [0.125, 0], ...Array.from({ length: 7 }, (_, i) => [0.125 * Math.cos(i * Math.PI / 6), 0.06 + 0.125 * Math.sin(i * Math.PI / 6)])].map(([a, b]) => [a + ly, b + lz - 0.06])), c(0.9));
  for (const s of [1, -1]) hook(kit, x + r * 0.86, s * 0.5, z - r * 0.62, 1, c(0.8));

  const { r: R } = POST, px = POST.x + dx;
  kit.post(R, R, top - 0.6, c(1.04), at(px, y0, (top + 0.6) / 2), 24).box(0.3, 2 * R, top - 1.1, c(1.04), at(px - 0.15, y0, (top + 1.1) / 2)).post(R + 0.012, R + 0.012, 0.035, c(1.18), at(px, y0, top - 0.012), 24);
  kit.add(new THREE.SphereGeometry(R - 0.035, 18, 5, 0, Math.PI * 2, 0, Math.PI / 2).scale(1, 0.32, 1).rotateX(Math.PI / 2), c(1.12), at(px, y0, top)).box(0.16, 0.06, 0.05, c(0.75), at(px, y0 + R - 0.03, top + 0.012));
  rivetRing(kit, px, y0, top - 0.07, R, 9, line, -1.35, 1.6); rivetRing(kit, px, y0, 1.06, R, 9, line, -1.35, 1.6);
  slit(kit, at(px + R - 0.03, y0, top - 0.18), c(1.1), SOOTY, 0.32);
  for (const s of [1, -1]) kit.box(0.07, 0.05, 0.12, c(1.0), at(px + R * Math.cos(1.0) - 0.01, y0 + s * R * Math.sin(1.0), top - 0.18, 0, 0, s * 1.0)).box(0.012, 0.03, 0.05, SOOTY, at(px + (R + 0.028) * Math.cos(1.0), y0 + s * (R + 0.028) * Math.sin(1.0), top - 0.18, 0, 0, s * 1.0));
}

/** All in front of the hull: a narrow part between bent guards over the tracks, the nose, the lamp and the driver's post at y0. The tank destroyer has it too, `dx` farther ahead and lower. */
export function fore(kit, c, line, { gauge, width }, y0, { dx = 0, roof: G = FORE.roof, top = POST.top } = {}) {
  const W = gauge / 2, mid = W + width / 2 + 0.02, { wide: N } = FORE, { waist } = HULL, F = FORE.front + dx, step = HULL.step + dx;
  kit.add(prism([[step - 0.02, waist - 0.02], [F, waist - 0.02], [F, G], [step - 0.02, G]], -N, N), c(1.02));
  for (const s of [1, -1]) {
    rivets(kit, [[step + 0.04, s * (N - 0.05), G], [F - 0.04, s * (N - 0.05), G]], [0, 0, 1], line, 0.1, 0.024);
    for (const z of [1.1, G - 0.09]) pipe(kit, [[step + 0.09, s * N, z], [step + 0.09, s * (N + 0.07), z], [step + 0.29, s * (N + 0.07), z], [step + 0.29, s * N, z]], 0.014, STEEL, 6);
    // A bent guard over the front of the track.
    kit.handled(() => band(kit, [[F - 0.06, 1.2], [1.84 + dx, 1.215], [2.24 + dx, 1.08]], s * mid, width + 0.03, c(1.04), 0.028));
    for (const y of [mid - 0.16, mid + 0.16]) { rivets(kit, [[F, s * y, 1.216], [1.82 + dx, s * y, 1.229]], [0, 0, 1], line, 0.12, 0.024); rivets(kit, [[1.9 + dx, s * y, 1.21], [2.22 + dx, s * y, 1.102]], [0.32, 0, 0.95], line, 0.12, 0.024); }
    kit.box(0.05, 0.14, 0.06, c(0.8), at(F - 0.03, s * (W - 0.05), 1.18)).box(0.24, 0.06, 0.2, c(0.8), at(1.72 + dx, s * (W - 0.02), 1.1));
  }
  laid(kit, [[F, -0.6, 1.04], [F, 0.03, 1.04], [F, 0.03, G - 0.03], [F, -0.6, G - 0.03]], 0.02, c(1.08), [1, 0, 0], 0.13, 0.024);
  front(kit, c, line, W, y0, top, dx);
}

/** The silencer across the end of the deck: between two brackets, under a mesh, fed by a bent pipe on the left and open on the right. */
function silencer(kit, c, line, deck) {
  const { x, z, r, half: H } = DRUM, across = (y, radius, long, color, n = 18) => kit.rod(radius, radius, long, color, at(x, y, z, 0, 0, Math.PI / 2), n);
  across(0, r, 2 * H, RUST);
  for (const y of [-0.3, 0, 0.3]) across(y, r + 0.012, 0.035, DARK);
  for (const s of [1, -1]) {
    const y = s * (H + 0.02);
    kit.add(prism([[-2.36, 1.02], [-2.1, 0.96], [-1.72, deck(-1.72) - 0.02], [-1.8, deck(-1.8) + 0.05], [-2.02, z + r + 0.06], [-2.24, z + r + 0.06], [-2.36, z + 0.1]], y - 0.02, y + 0.02), c(1.04));
    across(s * (H + 0.06), 0.1, 0.05, c(0.8), 14);
    pipe(kit, [[-1.72, y, deck(-1.72) + 0.01], [-2.02, y, z + r + 0.065], [-2.24, y, z + r + 0.065], [-2.36, y, z + 0.1]], 0.022, c(1.16), 6);
  }
  // The mesh: thin bars both ways on two flats, in a frame.
  const flats = [[[-2.0, z + r + 0.055], [-2.24, z + r + 0.065]], [[-2.24, z + r + 0.065], [-2.37, z + 0.1]]];
  for (const [[ax, az], [bx, bz]] of flats) {
    const long = Math.hypot(bx - ax, bz - az), lean = Math.atan2(bz - az, ax - bx), n = Math.round(2 * H / 0.085), step = 2 * H / n;
    for (let i = 0; i < n; i++) for (const s of [1, -1]) kit.box(Math.hypot(long, step), 0.013, 0.013, STEEL, at((ax + bx) / 2, -H + (i + 0.5) * step, (az + bz) / 2, 0, lean).multiply(at(0, 0, 0, 0, 0, s * Math.atan2(step, long))));
  }
  for (const [px, pz] of [flats[0][0], flats[0][1], flats[1][1]]) kit.rod(0.016, 0.016, 2 * H, c(1.1), at(px, 0, pz, 0, 0, Math.PI / 2), 6);
  const y = H + 0.08;
  pipe(kit, [[-1.62, y + 0.12, deck(-1.62) - 0.02], [-1.62, y + 0.12, z + 0.05], [-1.68, y + 0.12, z + 0.1], [-1.98, y + 0.12, z + 0.08], [-2.1, y + 0.1, z + 0.04], [x, y + 0.05, z], [x, y - 0.03, z]], 0.045, RUST, 9);
  kit.post(0.075, 0.075, 0.03, c(0.8), at(-1.62, y + 0.12, deck(-1.62) + 0.01), 12);
  pipe(kit, [[x, 0.03 - y, z], [x, -y - 0.08, z], [x - 0.05, -y - 0.14, z + 0.02], [x - 0.16, -y - 0.17, z + 0.06]], 0.045, RUST, 9);
  kit.rod(0.034, 0.034, 0.012, SOOTY, at(x - 0.178, -y - 0.176, z + 0.067, 0, 0.35, 0.28), 9);
}

export function sloop(m, kit) {
  const { size } = m, { gun, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, mid = W + size.tracks.width / 2 + 0.02, line = c(1.3);
  loopTracks(m, ROUND, { out: mid, width: size.tracks.width, drive: 3, pitch: 0.165, deep: 0.6 });
  for (const s of [1, -1]) flank(kit, c, s, W);

  // The hull: a box between the tracks, over it a body that stands out over them and falls to the rear, and a narrower part in front.
  const { low, waist, tail, wide: O, roof, step, deck: D, end } = HULL, fall = Math.atan2(roof - end, D - tail), up = [-Math.sin(fall), 0, Math.cos(fall)], deck = (x) => roof - (D - x) * Math.tan(fall);
  kit.add(prism([[tail, 0.52], [tail + 0.2, low], [NOSE.x, low], [NOSE.x, waist], [tail, waist]], -W + 0.004, W - 0.004), c(0.92));
  kit.add(prism([[tail, waist - 0.02], [step, waist - 0.02], [step, roof], [D, roof], [tail, end]], -W, W), c(0.98)).add(prism([[tail, 1.05], [step, 1.178], [step, roof], [D, roof], [tail, end]], -O, O), c(0.98));
  fore(kit, c, line, size.tracks, seats[0].y);
  for (const s of [1, -1]) {
    laid(kit, [[D + 0.06, s * O, 1.12], [step - 0.03, s * O, 1.185], [step - 0.03, s * O, roof - 0.02], [D + 0.06, s * O, roof - 0.02]], 0.022, c(1.08), [0, s, 0], 0.15, 0.024);
    laid(kit, [[tail + 0.12, s * O, 1.065], [D, s * O, 1.115], [D, s * O, roof - 0.02], [tail + 0.12, s * O, deck(tail + 0.12) - 0.015]], 0.014, c(1.0), [0, s, 0], 0.15, 0.024);
    rivets(kit, [[D, s * (O - 0.05), roof], [tail, s * (O - 0.05), end]], up, line, 0.13, 0.024); rivets(kit, [[step, s * (O - 0.05), roof], [D, s * (O - 0.05), roof]], [0, 0, 1], line, 0.13, 0.024);
    rivets(kit, [[step, s * (O - 0.05), 1.2], [step, s * (FORE.wide + 0.05), 1.2]], [1, 0, 0], line, 0.1, 0.024);
  }

  // The deck: a wide cover, louvres behind it, a filler cap; the silencer at its end, a plate and a hook below.
  const on = (x, y, lift = 0) => [x + up[0] * lift, y, deck(x) + up[2] * lift], flat = (x, y, lift) => at(...on(x, y, lift), 0, -fall);
  laid(kit, [on(-0.53, -0.6), on(-0.53, 0.6), on(-1.03, 0.6), on(-1.03, -0.6)], 0.02, c(1.08), up, 0.14, 0.024);
  for (const y of [-0.42, 0.42]) kit.box(0.05, 0.16, 0.03, DARK, flat(-0.55, y, 0.02));
  for (let i = 0; i < 4; i++) kit.box(0.055, 0.7, 0.014, SOOTY, flat(-1.15 - i * 0.09, -0.08, 0.004)).box(0.06, 0.74, 0.02, c(1.1), flat(-1.115 - i * 0.09, -0.08, 0.022).multiply(at(0, 0, 0, 0, -0.4)));
  kit.post(0.075, 0.07, 0.05, c(1.12), flat(-1.5, -0.66, 0.02), 12).box(0.12, 0.025, 0.025, DARK, flat(-1.5, -0.66, 0.05));
  silencer(kit, c, line, deck);
  laid(kit, [[tail, -0.55, 0.56], [tail, 0.55, 0.56], [tail, 0.55, 0.94], [tail, -0.55, 0.94]], 0.025, c(1.04), [-1, 0, 0], 0.13, 0.026);
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));

  // The turret: a wide bowl of bent plates turned upside down, a flat riveted roof, one big round hatch.
  const [tx, , tz] = gun.at, t = new Kit(), rim = BOWL[BOWL.length - 1][0], high = TOP - tz;
  kit.post(0.85, 0.85, 0.05, c(0.8), at(tx, 0, roof + 0.02), 28); rivetRing(kit, tx, 0, roof + 0.02, 0.846, 30, line);
  t.add(new THREE.LatheGeometry(BOWL.map(([r, z]) => new THREE.Vector2(r, z - tz)), 32).rotateX(Math.PI / 2), c(0.98)).post(0.77, 0.77, 0.02, c(0.7), at(0, 0, BOWL[0][1] - tz + 0.004), 28);
  t.post(rim + 0.012, rim - 0.006, 0.03, c(1.12), at(0, 0, high), 32);
  for (let i = 0; i < 24; i++) { const a = i * Math.PI / 12; rivet(t, [(rim - 0.05) * Math.cos(a), (rim - 0.05) * Math.sin(a), high + 0.014], [0, 0, 1], line, 0.024); }
  rivetRing(t, 0, 0, BOWL[0][1] - tz + 0.05, 0.795, 28, line, 0.75, 2 * Math.PI - 0.95);
  for (const a of [1.15, -1.3, 2.5, -2.5]) for (let i = 0; i + 1 < BOWL.length; i++) {
    const [[r0, z0], [r1, z1]] = [BOWL[i], BOWL[i + 1]], long = Math.hypot(r1 - r0, z1 - z0), lean = Math.atan2(r0 - r1, z1 - z0), place = at(((r0 + r1) / 2) * Math.cos(a), ((r0 + r1) / 2) * Math.sin(a), (z0 + z1) / 2 - tz, 0, 0, a).multiply(at(0, 0, 0, 0, -lean));
    t.box(0.024, 0.11, long + 0.008, c(1.08), place);
    if (i % 2 === 0) for (const y of [-0.035, 0.035]) { const p = new THREE.Vector3(0.012, y, 0).applyMatrix4(place); rivet(t, p.toArray(), [Math.cos(a) * Math.cos(lean), Math.sin(a) * Math.cos(lean), Math.sin(lean)], line, 0.022); }
  }

  // On its face the gun's housing, an arch open in front, and beside it a block with a slot and the ball of the machine gun.
  const arch = (w, foot, spring) => [[w, foot], ...Array.from({ length: 9 }, (_, i) => [w * Math.cos(i * Math.PI / 8), spring + w * Math.sin(i * Math.PI / 8)]), [-w, foot]], big = arch(0.18, -0.22, 0.1), small = arch(0.09, -0.22, 0.1), X = gun.out + 0.2;
  for (let i = 0; i + 1 < big.length; i++) t.add(along(0.5, [big[i], big[i + 1], small[i + 1], small[i]], X, [big[i], big[i + 1], small[i + 1], small[i]]), c(1.02));
  t.box(X - 0.5, 0.2, 0.05, c(1.02), at((X + 0.5) / 2, 0, -0.195)).box(0.02, 0.2, 0.46, SOOTY, at(gun.out - 0.1, 0, -0.02));
  const wide = arch(0.2, -0.22, 0.1); for (let i = 0; i + 1 < big.length; i++) t.add(along(X - 0.05, [wide[i], wide[i + 1], small[i + 1], small[i]], X + 0.012, [wide[i], wide[i + 1], small[i + 1], small[i]]), c(1.14));
  for (let i = 1; i + 1 < big.length; i += 2) rivet(t, [X + 0.012, big[i][0] * 0.82, i > 0 && i < 10 ? 0.1 + (big[i][1] - 0.1) * 0.82 : big[i][1]], [1, 0, 0], line, 0.022);
  const block = (z, d = 0) => [[0.3, -0.66 - d, z], [0.56 + d, -0.66 - d, z], [gun.out + 0.07 + d, -0.17, z], [0.3, -0.17, z]];
  t.add(loft([block(-0.215), block(0.16)]), c(1.0)).add(loft([block(0.15, 0.014), block(0.18, 0.014)]), c(1.14));
  const skew = -Math.atan2(gun.out + 0.07 - 0.56, 0.49), mgY = gun.beside[1];
  slit(t, at(0.65, -0.52, 0.05, 0, 0, skew), c(1.08), SOOTY, 0.24);
  t.rod(0.088, 0.088, 0.07, c(0.85), at(gun.out + 0.02, mgY, 0), 14);

  // Its roof: the hatch with its lid thrown back, a ventilator, handles; the aerial behind.
  const chief = seats.find((q) => q.who === 'commander'), hx = chief.x - tx + 0.03, hy = chief.y;
  t.post(0.36, 0.35, 0.04, c(0.9), at(hx, hy, high + 0.02), 22).post(0.32, 0.31, 0.05, c(1.1), at(hx, hy, high + 0.045), 22).post(0.265, 0.265, 0.01, SOOTY, at(hx, hy, high + 0.068), 18);
  const lid = at(hx - 0.36, hy, high + 0.09, 0, 0.3), lie = (x, y, z) => lid.clone().multiply(at(x, y, z));
  t.post(0.3, 0.3, 0.03, c(1.16), lie(-0.29, 0, 0), 22).post(0.22, 0.21, 0.025, c(1.0), lie(-0.29, 0, 0.025), 20);
  for (const y of [-0.11, 0.11]) t.box(0.16, 0.05, 0.035, DARK, at(hx - 0.35, hy + y, high + 0.075)).box(0.05, 0.03, 0.03, DARK, lie(-0.29, y * 0.6, 0.045));
  pipe(t, [[-0.36, -0.05, 0.03], [-0.36, -0.05, 0.08], [-0.36, 0.05, 0.08], [-0.36, 0.05, 0.03]].map((p) => new THREE.Vector3(...p).applyMatrix4(lid).toArray()), 0.011, STEEL, 5);
  for (const s of [1, -1]) pipe(t, [[0.02, s * 0.44, high], [0.02, s * 0.44, high + 0.07], [0.17, s * 0.41, high + 0.07], [0.17, s * 0.41, high]], 0.012, STEEL, 6);
  t.post(0.05, 0.05, 0.04, DARK, at(0.4, 0.1, high + 0.02), 8).post(0.09, 0.05, 0.045, c(1.0), at(0.4, 0.1, high + 0.055), 12);
  t.part('aerial').box(0.09, 0.07, 0.03, DARK, at(-0.62, 0.42, 0.16)).post(0.028, 0.028, 0.08, DARK, at(-0.64, 0.42, 0.2), 6).post(0.011, 0.006, 1.5, DARK, at(-0.64, 0.42, 0.95), 4).part();
  m._mesh(t, m.turret, TURRET);

  // The gun, short and thin, in a sleeve; its shield fills the arch as it tips.
  const g = new Kit(), n = gun.length, q = gun.calibre / 2000;
  g.add(new THREE.CylinderGeometry(0.15, 0.15, 0.17, 18), c(0.82)).rod(0.066, 0.056, 0.44, c(0.92), at(0.3), 14).rod(0.066, 0.066, 0.045, c(0.7), at(0.5), 14);
  g.rod(q * 2.3, q * 1.8, n - 0.48, DARK, at((n + 0.48) / 2), 10).rod(q * 2.5, q * 2.5, 0.08, STEEL, at(n - 0.04), 10).rod(q, q, 0.012, SOOTY, at(n + 0.002), 8);
  g.add(new THREE.SphereGeometry(0.075, 12, 8), c(0.75), at(0.02, mgY, 0)); coax(g, gun.beside, 0.017);
  m._mesh(g, m.gun, GUN);

  m._number(m.frame, 0.34, at(0.98, W + 0.38, 0.52), at(0.98, -W - 0.38, 0.52));
  const side = (s) => at(-0.8 * Math.sin(0.3), s * 0.8 * Math.cos(0.3), -0.08, 0, 0, s * 0.3).multiply(at(0, s * 0.01, 0, s * 0.02));
  m._number(m.turret, 0.27, side(1), side(-1));
}
