// The light anti-aircraft gun of the first faction, on its mount and on the back of the utility truck: `flak` and `flak_truck`
// in vehicles.js, where their sizes and the places of the crew are. A battle shows them by skyguns.js.
//
// m.turret is the whole upper mount, which goes all the way round with two gunners and the loader on it; m.gun is what rises,
// from 5 degrees down to 85 up; m.barrel is what recoils in it: its position.x from 0 back to -0.16. All turn about points
// that `gun` in SIZES names: `at` is the pivot, `out` how far the trunnions are ahead of it, `length` from there to the muzzle.
// The gunner on the left lays it for direction, the one on the right for height; the loader feeds it with clips from above.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { LEATHER, chest, pipe, prism, slab } from './coachwork.js';
import { round } from './crew.js';
import { truck } from './trucks.js';
import { GUN, TURRET } from './weather.js';

/** What turns, on a floor at height `floor`: a column, two cheeks with the gun between them, seats, wheels, a shield in two halves. */
export function gun(m, floor) {
  const { size: { gun: { at: [, , high], out, length, calibre } } } = m, c = (k) => m._shade(k), F = floor - high, kit = new Kit(), up = new Kit(), tube = new Kit();
  // z here counts from the trunnions; F is the floor.
  kit.post(0.34, 0.3, 0.12, c(0.75), at(0, 0, F + 0.09), 18).post(0.26, 0.24, 0.07, c(0.9), at(0, 0, F + 0.18), 14);
  for (const s of [1, -1]) {
    kit.box(0.66, 0.1, 0.32, c(0.85), at(0.02, s * 0.21, F + 0.29));
    kit.add(prism([[-0.22, F + 0.42], [0.34, F + 0.42], [out + 0.11, 0.06], [out - 0.11, 0.06]], s * 0.2 - 0.022, s * 0.2 + 0.022), c(1.0));
    kit.add(new THREE.CylinderGeometry(0.085, 0.085, 0.09, 14), c(0.8), at(out, s * 0.215, 0)).add(new THREE.CylinderGeometry(0.035, 0.035, 0.12, 8), STEEL, at(out, s * 0.22, 0));
    // A seat on an arm, a rest for his feet, and the handwheel before him.
    pipe(kit, [[-0.05, s * 0.24, F + 0.36], [-0.22, s * 0.3, F + 0.3], [-0.22, s * 0.54, F + 0.3]], 0.028, c(0.8), 7); kit.post(0.025, 0.025, 0.06, STEEL, at(-0.22, s * 0.54, F + 0.31), 6);
    kit.cloth(() => { kit.box(0.3, 0.34, 0.05, LEATHER, at(-0.23, s * 0.54, F + 0.33)); kit.box(0.04, 0.32, 0.16, LEATHER, at(-0.41, s * 0.54, F + 0.6, 0, -0.12)); }); pipe(kit, [[-0.34, s * 0.54, F + 0.3], [-0.44, s * 0.54, F + 0.36], [-0.43, s * 0.54, F + 0.56]], 0.016, STEEL, 5);
    const w = [0.16, s * 0.54, F + 0.69]; pipe(kit, [[0.2, s * 0.22, F + 0.69], [0.24, s * 0.54, F + 0.69], w], 0.02, STEEL, 6);
    kit.add(new THREE.TorusGeometry(0.13, 0.013, 5, 16).rotateY(Math.PI / 2), DARK, at(...w)); for (const a of [0, Math.PI / 2]) kit.box(0.012, 0.25, 0.018, STEEL, at(...w, a));
    // The shield: each half leans back, its outer edge drawn in, with room between them for the gun up to 85 degrees.
    const y0 = 0.17, y1 = 0.62, y2 = 0.86, z0 = F + 0.36, z1 = F + 1.55, x = (z) => 0.62 - (z - z0) * 0.12;
    slab(kit, [[x(z0), s * y0, z0], [x(z0), s * y1, z0], [x(z1), s * y1, z1], [x(z1), s * y0, z1]], 0.018, c(1.1), [1, 0, 0]);
    slab(kit, [[x(z0), s * y1, z0], [x(z0) - 0.16, s * y2, z0 + 0.1], [x(z1) - 0.16, s * y2, z1 - 0.16], [x(z1), s * y1, z1]], 0.018, c(1.05), [1, s * 0.6, 0]);
    kit.box(0.03, 0.14, 0.05, DARK, at(x(F + 1.27) + 0.016, s * 0.46, F + 1.27)).box(0.05, 0.2, 0.022, c(1.2), at(x(F + 1.31) + 0.03, s * 0.46, F + 1.32));          // a slot to look through
    for (const z of [z0 + 0.14, z0 + 0.62]) { pipe(kit, [[0.2, s * 0.22, z - 0.03], [x(z) - 0.01, s * 0.34, z]], 0.018, c(0.75), 6); for (const y of [0.24, 0.44, 0.58]) kit.rod(0.018, 0.018, 0.02, c(0.8), at(x(z) + 0.022, s * y, z), 6); }
  }
  // Where the loader stands, his spare clips on a rack behind the seats.
  pipe(kit, [[-0.2, 0.16, F + 0.42], [-0.62, 0.34, F + 0.24], [-0.92, 0.34, F + 0.24]], 0.02, c(0.8), 6); kit.box(0.34, 0.3, 0.03, c(0.8), at(-0.84, 0.44, F + 0.255)); clip(kit, at(-0.84, 0.44, F + 0.31), calibre, 4);
  // The gun: cradle with its springs, breech, feed with a clip in it, and the arc by which it rises.
  up.box(0.86, 0.2, 0.17, c(0.92), at(-0.02, 0, -0.02)).box(0.5, 0.24, 0.05, c(1.05), at(-0.02, 0, 0.085)).box(0.34, 0.19, 0.25, STEEL, at(-0.55, 0, 0.0)).box(0.05, 0.22, 0.28, c(0.8), at(-0.74, 0, 0.0));
  up.rod(0.045, 0.045, 0.7, c(0.75), at(0.62, 0, -0.1), 10).rod(0.05, 0.05, 0.05, STEEL, at(0.96, 0, -0.1), 10).box(0.06, 0.07, 0.16, c(0.8), at(0.93, 0, -0.045)); up.add(new THREE.CylinderGeometry(0.05, 0.05, 0.3, 12), STEEL);
  up.box(0.2, 0.2, 0.04, STEEL, at(-0.48, 0, 0.14)).box(0.16, 0.05, 0.14, STEEL, at(-0.48, 0.115, 0.17)).box(0.16, 0.05, 0.14, STEEL, at(-0.48, -0.115, 0.17)); clip(up, at(-0.48, 0, 0.18, 0, 0, 0), calibre, 4);
  up.add(new THREE.TorusGeometry(0.27, 0.022, 6, 14, Math.PI * 0.62).rotateX(Math.PI / 2), STEEL, at(0, 0.125, 0, 0, Math.PI * 0.05)); pipe(up, [[-0.62, 0.1, -0.13], [-0.86, 0.1, -0.2], [-0.86, -0.1, -0.2], [-0.62, -0.1, -0.13]], 0.012, DARK, 5);
  // The sights: two arms with a ring on each side of the feed, before the gunners' eyes.
  for (const s of [1, -1]) { pipe(up, [[0.26, s * 0.09, 0.03], [0.26, s * 0.5, 0.03]], 0.012, STEEL, 5); up.add(new THREE.TorusGeometry(0.06, 0.006, 4, 16).rotateY(Math.PI / 2), DARK, at(0.26, s * 0.54, 0.07)).add(new THREE.TorusGeometry(0.025, 0.005, 4, 12).rotateY(Math.PI / 2), DARK, at(0.26, s * 0.54, 0.07)).box(0.006, 0.12, 0.006, DARK, at(0.26, s * 0.54, 0.07)); }
  const r = calibre / 2000;
  tube.rod(r * 2.7, r * 2.7, 0.5, '#33342f', at(0.62), 12); for (let i = 0; i < 9; i++) tube.add(new THREE.TorusGeometry(r * 2.9, 0.007, 4, 14).rotateY(Math.PI / 2), STEEL, at(0.42 + i * 0.05));
  tube.rod(r * 2.2, r * 1.6, length - 1.0, '#2e2f2b', at((length + 0.72) / 2), 12).rod(r * 1.5, r * 2.9, 0.2, DARK, at(length - 0.1), 12).rod(r * 2.2, r * 2.2, 0.01, '#0c0c0b', at(length + 0.001), 12);
  m._mesh(kit, m.turret, TURRET); m._mesh(up, m.gun, GUN); m._mesh(tube, m.barrel, GUN);
}

/** Rounds side by side in a clip, standing one over the other, noses along +x. */
function clip(kit, place, calibre, count) {
  const long = 0.16 + calibre * 0.0042, step = calibre / 1000 * 1.5;
  for (let i = 0; i < count; i++) round(kit, calibre, place.clone().multiply(at(0.02, 0, i * step)));
  kit.box(0.03, calibre / 1000 * 1.7, count * step, DARK, place.clone().multiply(at(-long * 0.42, 0, (count - 1) * step / 2)));
}

/** On the ground: a round floor on four arms, each with a screw foot. */
export function flak(m, kit) {
  const c = (k) => m._shade(k), floor = 0.2, R = 0.9;
  kit.handled(() => kit.post(R, R, 0.03, c(0.85), at(0, 0, floor - 0.015), 28)).post(R - 0.05, R - 0.05, 0.05, c(0.6), at(0, 0, floor - 0.055), 28).post(0.42, 0.38, 0.03, STEEL, at(0, 0, floor + 0.012), 20);
  for (let i = 0; i < 16; i++) kit.box(0.24, 0.02, 0.008, c(1.05), at(0, 0, floor + 0.002, 0, 0, i * Math.PI / 8).multiply(at(0.68)));                // treads
  for (const s of [1, -1]) {
    kit.box(1.55, 0.13, 0.11, c(0.95), at(s * 1.06, 0, 0.105)).box(0.1, 0.17, 0.15, c(0.8), at(s * 0.93, 0, 0.12));
    foot(kit, c, s * 1.74, 0);
    // The short arms go slantwise, two on each side.
    for (const e of [1, -1]) { const a = Math.atan2(s * 0.72, e * 0.78); kit.box(1.0, 0.12, 0.1, c(0.95), at(0, 0, 0.1, 0, 0, a).multiply(at(0.5))); foot(kit, c, e * 0.72, s * 0.76, 0.13); }
  }
  hookEye(kit, -1.9); kit.box(0.06, 0.2, 0.1, STEEL, at(1.85, 0, 0.11));
  chest(kit, -1.42, 0.02, 0.16, [0.36, 0.5, 0.2], '#4d5338', '#565d40');
  gun(m, floor);
  m._number(m.frame, 0.2, at(-1.42, 0.275, 0.26, 0, 0, 0), at(-1.42, -0.235, 0.26, 0, 0, 0));
}
function foot(kit, c, x, y, r = 0.15) {
  if (r < 0.15) { kit.post(r, r * 0.75, 0.035, c(0.7), at(x, y, 0.0175), 14).post(0.055, 0.055, 0.14, c(0.85), at(x, y, 0.1), 10).post(0.03, 0.03, 0.03, STEEL, at(x, y, 0.18), 6); return; }
  kit.post(r, r * 0.75, 0.035, c(0.7), at(x, y, 0.0175), 14).post(0.032, 0.032, 0.34, STEEL, at(x, y, 0.19), 8).post(0.055, 0.055, 0.12, c(0.85), at(x, y, 0.15), 10); pipe(kit, [[x - 0.09, y, 0.35], [x + 0.09, y, 0.35]], 0.012, DARK, 5);
}
const hookEye = (kit, x) => kit.add(new THREE.TorusGeometry(0.05, 0.016, 6, 12), STEEL, at(x + 0.05, 0, 0.11));

/** On the truck: its bed without hoops, the sides let down so that the crew can go round. */
export function flakTruck(m, kit, panes) {
  const { bed, gun: { at: [x] } } = m.size, F = bed.floor, W = bed.wide / 2, c = (k) => m._shade(k);
  truck(m, kit, panes);
  kit.post(0.46, 0.42, 0.04, c(0.7), at(x, 0, F + 0.02), 22); for (let i = 0; i < 8; i++) { const a = (i + 0.5) * Math.PI / 4; kit.post(0.02, 0.02, 0.03, STEEL, at(x + 0.4 * Math.cos(a), 0.4 * Math.sin(a), F + 0.045), 6); }
  for (const s of [1, -1]) chest(kit, bed.to - 0.2, s * (W - 0.42), F, [0.26, 0.72, 0.24], '#4d5338', '#565d40');
  gun(m, F);
}
