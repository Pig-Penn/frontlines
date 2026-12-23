// The light infantry support gun (vehicles.js): two spoked wheels, a short barrel, a
// low shield and one trail. Firing, its spade is dug in; pushed by hand, the trail is
// lifted and the barrel stays level.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { round } from './crew.js';
import { beam } from './guns.js';
import { DARK, PLATE, RUBBER, STEEL, WOOD, wheelShape } from './tanks.js';
import { SOOTY, pipe, slab } from './coachwork.js';
import { GUN, HULL, TURRET, WHEEL } from './weather.js';

const LIFT = 0.36;                    // how far the trail is raised to push it, in radians
const BRIGHT = '#6e706a';

export function infantryGun(m) {
  const { size, version } = m, { gun, wheels, armour, trail } = size, c = (k) => m._shade(k), kit = new Kit(), pushed = version === 'pushed';
  // All but the wheels tips about the axle.
  const tip = new THREE.Group(), bed = new THREE.Group(), r0 = wheels.r;
  tip.position.z = r0; bed.position.z = -r0; tip.add(bed); m.frame.add(tip);
  m.level = pushed ? LIFT : 0; tip.rotation.y = m.level;
  bed.add(m.turret);
  m.wheelShape = new Kit().merge(wheelShape('spoked', c(1.2)), new THREE.Matrix4().makeScale(r0, wheels.w, r0)).add(new THREE.TorusGeometry(r0 * 0.96, r0 * 0.06, 5, 20).rotateX(Math.PI / 2), RUBBER).geometry(WHEEL);

  // The carriage and its trail, a box that narrows to the spade, with the bar it is lifted by.
  kit.box(0.34, 0.5, 0.2, c(0.8), at(-0.04, 0, r0 + 0.05));
  for (const s of [1, -1]) {
    beam(kit, [-0.1, s * 0.2, r0 + 0.02], [trail + 0.14, s * 0.07, 0.17], 0.055, 0.12, c(0.94));
    beam(kit, [-0.25, s * 0.19, r0 + 0.075], [trail + 0.5, s * 0.1, 0.27], 0.03, 0.025, c(1.12));
    kit.rod(0.026, 0.026, 0.16, WOOD, at(trail + 0.24, s * 0.36, 0.27, 0, 0, Math.PI / 2), 7);
  }
  for (const [x, y, z] of [[-0.55, 0.3, 0.35], [-0.95, 0.24, 0.28], [-1.3, 0.17, 0.21]]) kit.box(0.06, y, 0.08, c(0.76), at(x, 0, z));
  kit.box(0.3, 0.2, 0.1, c(0.86), at(trail + 0.16, 0, 0.15)).box(0.06, 0.46, 0.3, STEEL, at(trail, 0, 0.15, 0, -0.25));
  kit.rod(0.02, 0.02, 0.9, STEEL, at(trail + 0.24, 0, 0.27, 0, 0, Math.PI / 2), 7);
  kit.add(new THREE.TorusGeometry(0.06, 0.018, 5, 12), STEEL, at(trail - 0.05, 0, 0.32, 0, 0.3));
  kit.rod(0.018, 0.018, 0.72, WOOD, at(-0.62, 0, 0.43, 0, -0.17), 6);                                          // the rammer, strapped on the trail
  if (!pushed) {                                          // beside the loader an open box of rounds
    const one = new Kit(), x = -1.12, y = -1.14;
    round(one, gun.shell, at());
    kit.part('stores').box(0.5, 0.34, 0.03, WOOD, at(x, y, 0.02));
    for (const e of [1, -1]) kit.box(0.5, 0.025, 0.18, '#7d6540', at(x, y + e * 0.17, 0.1)).box(0.025, 0.34, 0.18, WOOD, at(x + e * 0.25, y, 0.1));
    for (let i = 0; i < 4; i++) kit.merge(one.geometry(), at(x + 0.02, y - 0.115 + (i % 3) * 0.115, 0.09 + Math.floor(i / 3) * 0.09));
    kit.part();
  }
  m._mesh(kit, bed, HULL);

  // What turns: the cradle's cheeks, the low shield, the sight and the hand wheel.
  const top = new Kit(), tf = Math.max(0.016, armour.front * PLATE), gz = gun.at[2], X = (z) => 0.32 - z * 0.22, lo = 0.36 - gz, hi = size.height - 0.02 - gz;
  top.post(0.13, 0.11, 0.1, c(0.8), at(0, 0, -0.17), 12).box(0.42, 0.3, 0.05, c(0.9), at(0, 0, -0.12));
  for (const s of [1, -1]) {
    top.box(0.22, 0.03, 0.22, c(1.0), at(0, s * 0.125, -0.03)).add(new THREE.CylinderGeometry(0.045, 0.045, 0.04, 10), DARK, at(0, s * 0.15, 0));
    slab(top, [[X(lo), s * 0.13, lo], [X(lo), s * 0.37, lo], [X(hi), s * 0.37, hi], [X(hi), s * 0.13, hi]], tf, m.paint, [1, 0, 0.2]);
    slab(top, [[X(0.1), s * 0.37, 0.16], [X(0.1) - 0.12, s * 0.62, 0.18], [X(hi) - 0.12, s * 0.58, hi - 0.1], [X(hi), s * 0.37, hi]], tf, c(0.94), [1, s * 0.3, 0.2]);      // clear of the wheels
    pipe(top, [[X(hi) + 0.005, s * 0.02, hi], [X(hi) + 0.005, s * 0.37, hi], [X(hi) - 0.115, s * 0.58, hi - 0.1]], 0.014, c(1.18));
    beam(top, [X(0.05) - 0.02, s * 0.3, 0.05], [-0.02, s * 0.14, -0.1], 0.025, 0.025, c(0.8));
    for (let i = 0; i < 3; i++) for (const z of [lo + 0.05, hi - 0.06]) top.box(0.016, 0.022, 0.022, c(0.66), at(X(z) + tf + 0.004, s * (0.16 + i * 0.09), z));
  }
  slab(top, [[X(0.13), -0.13, 0.13], [X(0.13), 0.13, 0.13], [X(hi), 0.13, hi], [X(hi), -0.13, hi]], tf, m.paint, [1, 0, 0.2]);
  top.rod(0.014, 0.014, 0.26, STEEL, at(-0.02, 0.24, -0.07, 0, 0, Math.PI / 2), 6).rod(0.022, 0.022, 0.2, STEEL, at(0.02, 0.3, 0.17), 8).box(0.07, 0.06, 0.09, DARK, at(0.02, 0.3, 0.16)).rod(0.032, 0.032, 0.05, DARK, at(-0.28, 0.3, 0.2), 8).rod(0.02, 0.02, 0.24, STEEL, at(-0.17, 0.3, 0.19), 8);
  top.add(new THREE.TorusGeometry(0.075, 0.012, 5, 14).rotateY(Math.PI / 2), DARK, at(-0.37, 0.32, -0.02)).rod(0.012, 0.012, 0.38, STEEL, at(-0.18, 0.32, -0.04, 0, 0.13), 6);
  for (const a of [0, Math.PI / 3, -Math.PI / 3]) top.box(0.01, 0.014, 0.14, STEEL, at(-0.37, 0.32, -0.02, a));
  m._mesh(top, m.turret, TURRET);

  // The barrel: short, with a broad ring at the muzzle, over a flat recoil box.
  const g = new Kit(), r = gun.calibre / 2000, n = gun.length;
  g.box(0.86, 0.13, 0.09, c(0.88), at(0.16, 0, -0.095)).rod(0.03, 0.03, 0.1, STEEL, at(0.62, 0, -0.095), 8);
  g.rod(r * 1.95, r * 1.6, n + 0.2, c(0.85), at(n / 2 - 0.1), 14).rod(r * 1.95, r * 1.95, 0.08, c(0.7), at(n - 0.04), 14).rod(r, r, 0.012, SOOTY, at(n + 0.001), 10);
  g.box(0.17, 0.2, 0.22, STEEL, at(-0.27)).box(0.03, 0.21, 0.23, BRIGHT, at(-0.196)).rod(r * 1.1, r * 1.1, 0.01, SOOTY, at(-0.358), 10);
  g.box(0.025, 0.03, 0.17, BRIGHT, at(-0.3, -0.125, 0.02, 0, 0.4));
  m._mesh(g, m.gun, GUN);
  for (const y of [0.25, -0.25]) m._number(m.turret, 0.24, at(X(0.05) + tf + 0.012, y, 0.05, 0, -0.22, -Math.PI / 2));
}
