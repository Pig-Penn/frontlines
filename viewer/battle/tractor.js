// The body of the prime mover (vehicles.js): a tracked tractor for heavy guns,
// open, with two benches behind the driver, ammunition lockers and a winch. It is
// fully tracked, so that it cannot be taken for a second truck, and because the
// engine has tracks and it has wheels, but nothing that runs on both.

import * as THREE from '../vendor/three.module.min.js';
import { at } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { CANVAS, GLASS, LEATHER, RUST, SOOTY, along, band, can, lamp, pipe, prism, seat, slab, steering, tracksUnder } from './coachwork.js';

const BRASS = '#b08a3c', LINKS = '#34342f';
/** Five big wheels a side that carry the track above as well, driven in front. */
const GEAR = { wheels: 5, road: 0.355, face: 'dish', ends: 0.98, sprocket: 0.28, idler: 0.24, drive: 'front', top: 0.41 };

export function primeMover(m, kit, panes) {
  const c = (k) => m._shade(k), W = m.size.tracks.gauge / 2, out = W + m.size.tracks.width, deck = 0.93;
  tracksUnder(m, GEAR);
  // Hull between the tracks, the deck over them, bumper, nose.
  kit.add(prism([[-2.42, 0.42], [2.05, 0.42], [2.5, 0.72], [2.5, deck], [-2.5, deck], [-2.5, 0.55]], -W + 0.05, W - 0.05), c(0.88));
  kit.handled(() => kit.box(4.74, 2 * out, 0.045, c(0.85), at(-0.12, 0, deck)));
  kit.box(0.3, 1.62, 0.03, c(0.8), at(2.58, 0, 0.77)).box(0.12, 2.0, 0.24, c(0.95), at(2.72, 0, 0.68)).box(0.02, 1.96, 0.05, c(1.2), at(2.785, 0, 0.76));
  for (const s of [1, -1]) {
    kit.box(0.3, 0.12, 0.16, c(0.7), at(2.55, s * 0.6, 0.66));
    kit.handled(() => band(kit, [[2.24, deck], [2.56, 0.9], [2.7, 0.78]], s * (W + 0.21), 0.42, c(0.92), 0.035));
    band(kit, [[-2.5, deck], [-2.68, 0.84]], s * (W + 0.21), 0.42, c(0.92), 0.035);
    hook(kit, 2.76, s * 0.72, 0.62, 1, c(0.85));
    lamp(kit, 2.36, s * 1.04, 1.2, c(0.86), 0.125, 0.18);
    for (let i = 0; i < 4; i++) kit.box(0.1, 0.06, 0.12, c(0.75), at(-1.55 + i * 0.95, s * (W - 0.03), 0.6));                 // brackets of the wheels
  }

  // Engine: bonnet, grille, exhaust stack and air cleaner.
  const bonnet = (wide, high) => [[-wide, deck], [wide, deck], [wide, high - 0.14], [wide * 0.7, high], [-wide * 0.7, high], [-wide, high - 0.14]];
  kit.add(along(1.62, bonnet(0.8, 1.58), 2.44, bonnet(0.74, 1.52)), m.paint);
  kit.box(0.06, 1.28, 0.44, SOOTY, at(2.44, 0, 1.18));
  for (let i = 0; i < 6; i++) kit.box(0.06, 1.32, 0.04, c(1.1), at(2.47, 0, 0.99 + i * 0.076, 0, 0.5));
  for (const y of [-0.67, 0, 0.67]) kit.box(0.07, 0.06, 0.48, c(1.0), at(2.48, y, 1.17));
  for (let i = 0; i < 5; i++) for (const s of [1, -1]) kit.box(0.05, 0.02, 0.24, c(0.6), at(1.82 + i * 0.11, s * (0.788 - i * 0.008), 1.2));
  kit.box(0.8, 0.03, 0.02, c(0.7), at(2.03, 0, 1.555, 0, 0.073)).post(0.05, 0.05, 0.05, STEEL, at(2.32, 0, 1.54), 8);
  kit.post(0.09, 0.09, 0.53, RUST, at(1.95, -0.96, 1.205), 10).post(0.05, 0.05, 0.72, RUST, at(1.95, -0.96, 1.78), 8);
  kit.post(0.045, 0.06, 0.05, SOOTY, at(1.95, -0.96, 2.15), 8).box(0.13, 0.11, 0.012, STEEL, at(1.985, -0.96, 2.2, 0, -0.5));
  kit.post(0.13, 0.13, 0.33, c(1.0), at(1.95, 0.98, 1.105), 12).post(0.15, 0.1, 0.07, DARK, at(1.95, 0.98, 1.3), 12);
  for (let i = 0; i < 4; i++) kit.box(0.05, 0.36, 0.16, LINKS, at(2.42 - i * 0.004, -0.6 + i * 0.4, 0.8, 0, 0.1));                 // spare links on the nose

  // The open body: cowl, sides that dip at each step, benches.
  kit.box(0.1, 2.44, 0.6, c(1.0), at(1.58, 0, 1.24)).box(0.22, 2.4, 0.05, c(1.1), at(1.525, 0, 1.55));
  for (const y of [0.32, 0.45, 0.58, 0.71]) kit.rod(0.036, 0.036, 0.014, GLASS, at(1.52, y, 1.44), 8);
  steering(kit, 1.24, 0.5, 1.66, 0.19, 0.34);
  for (const y of [0.18, 0.1]) pipe(kit, [[1.2, y, 0.95], [1.12, y, 1.45]], 0.013, STEEL);
  const rows = [m.size.seats[0].x, ...new Set(m.size.seats.slice(2).map((s) => s.x))];
  for (const s of [1, -1]) {
    const Y0 = s * 1.21, Y1 = s * 1.25, side = (points, k) => kit.add(prism(points, Math.min(Y0, Y1), Math.max(Y0, Y1)), c(k));
    side([[-1.14, deck], [1.6, deck], [1.6, 1.16], [-1.14, 1.16]], 1.05);
    side([[1.38, 1.16], [1.6, 1.16], [1.6, 1.56], [1.5, 1.56]], 1.05);
    // Beside each row a rest for the elbow; one rolled edge runs over them all.
    const rest = (x) => [[x + 0.2, 1.16], [x + 0.2, 1.28], [x - 0.04, 1.56], [x - 0.34, 1.56]];
    for (const x of rows) side([[x - 0.34, 1.16], ...rest(x)], 1.05);
    rows.forEach((x, i) => kit.handled(() => pipe(kit, [...(i ? [] : [[1.4, 1.17]]), ...rest(x), [x - 0.34, 1.16], ...(i + 1 < rows.length ? [[rows[i + 1] + 0.2, 1.16]] : [])].map(([a, z]) => [a, s * 1.23, z]), 0.026, c(1.16))));
    for (const x of rows) {                                         // a step and a grip for each row
      kit.box(0.34, 0.14, 0.025, DARK, at(x + 0.4, s * (out + 0.0), deck + 0.04));
      pipe(kit, [[x - 0.28, s * 1.27, 1.56], [x - 0.28, s * 1.27, 1.24]], 0.013, DARK, 5);
    }
    pipe(kit, [[1.5, s * 1.18, 1.56], [1.4, s * 1.16, 2.2]], 0.026, m.paint);
  }
  rows.forEach((x, i) => {
    for (const y of i ? [0.72, 0, -0.72] : [0.5, -0.5]) seat(kit, x + 0.05, y, 1.25, i ? 0.6 : 0.62, i ? CANVAS : LEATHER, 0.44);
    kit.box(0.05, 2.36, 0.5, c(0.8), at(x - 0.3, 0, 1.18));
    pipe(kit, [[x - 0.32, -1.1, 1.4], [x - 0.34, -1.1, 1.8], [x - 0.34, 1.1, 1.8], [x - 0.32, 1.1, 1.4]], 0.018, DARK);                 // a rail to hold on to
  });
  const screen = (z) => 1.5 - (z - 1.56) * 0.16;
  for (const z of [1.6, 2.2]) kit.box(0.045, 2.34, 0.045, m.paint, at(screen(z), 0, z));
  kit.box(0.045, 0.045, 0.6, m.paint, at(screen(1.9), 0, 1.9, 0, -0.16));
  for (const s of [1, -1]) slab(panes, [[screen(1.62), s * 0.03, 1.62], [screen(1.62), s * 1.13, 1.62], [screen(2.18), s * 1.13, 2.18], [screen(2.18), s * 0.03, 2.18]], 0.008, GLASS, [1, 0, 0]);
  // The hood, folded behind the last bench.
  kit.cloth(() => { kit.rod(0.09, 0.09, 2.3, CANVAS, at(-1.2, 0, 1.79, 0, 0, Math.PI / 2), 9).rod(0.065, 0.065, 2.24, '#6b6446', at(-1.3, 0, 1.72, 0, 0, Math.PI / 2), 8); });
  for (const y of [-0.85, 0, 0.85]) kit.box(0.24, 0.035, 0.22, LEATHER, at(-1.23, y, 1.77));

  // Ammunition lockers over the tracks, one door of the left one let down.
  const x0 = -2.46, x1 = -1.14, top = 1.64, y0 = 0.46, y1 = 1.23, wide = (x1 - x0) / 3;
  for (const s of [1, -1]) {
    kit.box(x1 - x0, y1 - y0, top - deck, m.paint, at((x0 + x1) / 2, s * (y0 + y1) / 2, (top + deck) / 2));
    kit.handled(() => kit.box(x1 - x0 + 0.03, y1 - y0 + 0.03, 0.035, c(1.15), at((x0 + x1) / 2, s * (y0 + y1) / 2, top)));
    for (let i = 0; i < 3; i++) {
      const x = x0 + (i + 0.5) * wide, z = (top + deck) / 2 - 0.01;
      if (s > 0 && i === 0) {
        kit.box(wide - 0.07, 0.012, 0.58, SOOTY, at(x, y1 + 0.002, z));
        for (let k = 0; k < 6; k++) kit.add(new THREE.CylinderGeometry(0.056, 0.056, 0.03, 10), BRASS, at(x + (k % 3 - 1) * 0.122, y1 + 0.012, z - 0.13 + Math.floor(k / 3) * 0.26));
        kit.box(wide - 0.06, 0.56, 0.025, c(1.0), at(x, y1 + 0.02, deck + 0.02, 1.5));               // it hangs over the track
        continue;
      }
      kit.box(wide - 0.05, 0.022, 0.6, c(1.08), at(x, s * (y1 + 0.006), z));
      for (const e of [1, -1]) kit.box(0.03, 0.03, 0.5, c(0.9), at(x + e * 0.12, s * (y1 + 0.012), z));
      kit.box(0.1, 0.03, 0.04, DARK, at(x, s * (y1 + 0.02), top - 0.12));
    }
    kit.box(0.02, 0.6, 0.55, c(1.08), at(x0 - 0.008, s * (y0 + y1) / 2, (top + deck) / 2));
    kit.box(0.045, 0.1, 0.07, DARK, at(-2.52, s * 1.1, 0.99)).box(0.012, 0.07, 0.04, '#7c2a20', at(-2.545, s * 1.1, 0.99));
  }
  for (const i of [0, 1, 2]) can(kit, -1.62 - i * 0.2, -0.84, top + 0.02, c(i % 2 ? 0.72 : 0.95), Math.PI / 2);
  kit.cloth(() => kit.rod(0.13, 0.13, 1.0, '#6d6848', at(-1.85, 0.72, top + 0.14), 10).rod(0.1, 0.1, 0.9, CANVAS, at(-1.85, 0.98, top + 0.11), 9));
  kit.rod(0.02, 0.02, 1.2, WOOD, at(-1.75, 0.5, top + 0.05), 6).box(0.22, 0.16, 0.03, STEEL, at(-1.05 - 0.1, 0.5, top + 0.05));

  // The winch between the lockers, its cable led out through rollers, and the hook under it.
  const wx = -1.98, wz = 1.26, lying = (r, long, color, y, sides = 16) => kit.add(new THREE.CylinderGeometry(r, r, long, sides), color, at(wx, y, wz));
  lying(0.13, 0.74, STEEL, 0);
  for (let i = -8; i <= 8; i++) kit.add(new THREE.TorusGeometry(0.17, 0.021, 5, 16).rotateX(Math.PI / 2), i % 2 ? '#77766c' : '#64635b', at(wx, i * 0.036, wz));
  for (const s of [1, -1]) { lying(0.27, 0.03, c(1.05), s * 0.33, 18); kit.box(0.34, 0.05, 0.52, c(0.9), at(wx, s * 0.42, 1.18)); lying(0.06, 0.08, DARK, s * 0.44, 8); }
  kit.box(0.3, 0.3, 0.24, c(0.7), at(-1.5, 0, 1.06)).rod(0.04, 0.04, 0.4, STEEL, at(-1.6, 0.3, 1.1), 8);
  pipe(kit, [[wx, 0.06, wz - 0.17], [-2.56, 0.03, 0.99], [-2.6, 0.03, 0.8]], 0.018, '#77766c');
  kit.box(0.1, 0.5, 0.34, c(0.95), at(-2.51, 0, 0.86));
  for (const s of [1, -1]) kit.post(0.035, 0.035, 0.26, STEEL, at(-2.59, 0.03 + s * 0.075, 0.95), 8);
  kit.add(new THREE.TorusGeometry(0.06, 0.02, 5, 12).rotateX(Math.PI / 2), STEEL, at(-2.63, 0.03, 0.8));
  const [hx, hz] = m.size.hook;
  kit.box(0.1, 0.42, 0.34, c(1.1), at(-2.53, 0, hz - 0.14)).rod(0.075, 0.06, 0.2, STEEL, at(hx + 0.2, 0, hz - 0.06), 10);
  kit.box(0.2, 0.13, 0.05, DARK, at(hx + 0.06, 0, hz - 0.06)).box(0.2, 0.13, 0.05, DARK, at(hx + 0.06, 0, hz + 0.07)).post(0.028, 0.028, 0.26, STEEL, at(hx, 0, hz), 8);
  m._number(m.frame, 0.6, at(-1.36 - wide, y1 + 0.032, 1.3), at(-1.36 - wide, -y1 - 0.032, 1.3));
}
