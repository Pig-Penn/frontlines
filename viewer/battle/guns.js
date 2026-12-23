// Guns: the barrel and breech every machine has, and the field gun on its
// mount. A gun up to 75 mm stands on wheels with two trails; a heavier one on a
// cross-shaped platform. Shield and carriage keep to the hit boxes, and a hole
// (`toMountPlate`) lies on one of them.
// Every function takes the Machine3D it builds.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { round } from './crew.js';
import { GUN } from './weather.js';
import { DARK, PLATE, RUBBER, STEEL, WOOD, wheelShape } from './tanks.js';

const BRIGHT = '#6e706a', SOOTY = '#0c0b0a', BRASS = '#b08a3c';
const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? Math.max(lo, hi) : x);
export const heavyGun = (gun) => gun.calibre >= 80 || gun.length >= 4.5;

/** The barrel (which runs back when it fires) with its breech, where that can be seen. */
export function gunBarrel(m) {
  const { gun, turret, hull } = m.spec, c = gun.calibre / 1000, kit = new Kit(), n = gun.length;
  const r = Math.max(0.035, c * 0.95), inside = turret.open ? 0.9 : 0.25, paint = m._shade(0.85), dull = m._shade(0.68);
  kit.rod(r * 1.7, r * 1.45, n * 0.32 + inside, paint, at(n * 0.16 - inside / 2), 12);
  kit.rod(r * 1.5, r * 1.5, 0.07, dull, at(n * 0.32), 12);
  if (gun.calibre < 30) {               // an autocannon: a thin barrel with a flash hider
    kit.rod(r * 0.8, r * 0.72, n * 0.7, DARK, at(n * 0.65), 10);
    kit.rod(r * 0.8, r * 1.5, 0.2, STEEL, at(n - 0.1), 10);
  } else {
    kit.rod(r * 1.25, r * 0.95, n * 0.7, paint, at(n * 0.65), 12);
  }
  if (gun.pen >= 90) {                  // a muzzle brake
    const wide = r * (gun.calibre >= 70 ? 1.9 : 1.7), long = 0.1 + c * 1.6, x = n - long / 2;
    kit.rod(r * 1.05, r * 1.05, long, paint, at(x), 12);
    for (const e of [-0.36, 0.36]) kit.rod(wide, wide, long * 0.26, dull, at(x + e * long), 12);
    for (const y of [-1, 1]) kit.box(long * 0.35, r * 0.3, r * 1.1, SOOTY, at(x, y * r * 0.98, 0));
  } else {
    kit.rod(r * 1.22, r * 1.22, 0.08, dull, at(n - 0.045), 12);
  }
  kit.rod(c * 0.5, c * 0.5, 0.02, SOOTY, at(n + 0.005), 8);
  if (turret.open) breech(m, kit, c, hull.fixed);
  m._mesh(kit, m.barrel, GUN);
}

function breech(m, kit, c, onMount) {
  const wide = 0.17 + c * 1.3, high = 0.2 + c * 1.6, x = -0.93;
  kit.box(0.26, wide, high, STEEL, at(x, 0, 0));
  kit.box(0.06, wide + 0.04, high + 0.04, BRIGHT, at(x + 0.13, 0, 0));
  kit.add(new THREE.CylinderGeometry(c * 0.62, c * 0.62, 0.012, 10).rotateZ(Math.PI / 2), SOOTY, at(x - 0.133, 0, 0));
  kit.rod(c * 0.72, c * 0.72, 0.014, BRASS, at(x - 0.128, 0, 0), 10);
  kit.box(0.035, 0.05, high * 0.9, BRIGHT, at(x - 0.05, wide / 2 + 0.035, -0.02, 0, 0.35, 0));      // the handle of the block
  kit.rod(0.022, 0.022, 0.07, DARK, at(x - 0.11, wide / 2 + 0.035, -high * 0.42), 6);
  if (onMount) {                        // the guard that keeps the crew clear of the recoil
    for (const s of [1, -1]) kit.box(0.34, 0.025, 0.035, DARK, at(x - 0.3, s * (wide / 2 + 0.02), -high * 0.2));
    kit.box(0.03, wide + 0.065, 0.1, DARK, at(x - 0.47, 0, -high * 0.2));
  }
}

/** A carriage on the ground and a shield the crew works behind. */
export function mount(m) {
  const [, , H] = m.half, kit = new Kit(), { gun } = m.spec, heavy = heavyGun(gun);
  // What a hit on the carriage marks: its middle block.
  m.base = { x0: -0.46, x1: 0.46, y: 0.72, z0: -H + 0.18, z1: H };
  const { x0, x1, y, z0, z1 } = m.base;
  m.heavy = heavy;
  kit.part('block');
  kit.box(x1 - x0, 2 * y, z1 - z0, m._shade(0.8), at((x0 + x1) / 2, 0, (z0 + z1) / 2));
  for (const s of [1, -1]) {
    kit.box(0.5, 0.3, 0.025, m._shade(1.02), at(0.02, s * 0.52, z1 + 0.004));
    for (const x of [-0.34, 0.34]) kit.box(0.05, 0.02, 0.05, DARK, at(x, s * (y + 0.005), z1 - 0.08));
  }
  if (heavy) platform(m, kit);
  else trails(m, kit);
  ammunition(m, kit);
  kit.part();
  const bag = new THREE.Matrix4().makeScale(0.55, 1, 0.42);
  for (let i = 0; i < 18; i++) {                                                    // sandbags, two rows
    const k = i % 2, a = ((i >> 1) / 8 - 0.5) * 2.1 + k * 0.1;
    kit.part('bag', { i, x: 2.05 * Math.cos(a), y: 2.05 * Math.sin(a) });
    kit.cloth(() => kit.add(new THREE.SphereGeometry(0.34, 7, 5), k ? '#a08c62' : '#8f7c55', at(2.05 * Math.cos(a), 2.05 * Math.sin(a), -H + 0.14 + k * 0.22, 0, 0, a).multiply(bag)));
  }
  m.vents = [[-0.6, 0.4, 0.3, 0.8]];
  m.body = m._mesh(kit, m.root);
  works(m, heavy);
  cradle(m, heavy);
  m.enginePlace = [-0.6, 0.4, 0.3];
}

/** Two wheels on an axle and two trails spread behind, each with its spade. */
function trails(m, kit) {
  const [, W, H] = m.half, size = clamp((m.spec.gun.calibre - 20) / 55, 0, 1);
  const r = 0.33 + 0.13 * size, wide = 0.15 + 0.07 * size, thick = 0.11 + 0.08 * size, hub = -H + r;
  m.hub = hub;
  kit.add(new THREE.CylinderGeometry(0.06 + 0.02 * size, 0.06 + 0.02 * size, 2 * W + 0.2, 8), STEEL, at(0.1, 0, hub));
  const shape = wheelShape('spoked', m._shade(1.2));
  for (const s of [1, -1]) {
    kit.part(`wheel${s}`).merge(shape, at(0.1, s * (W + 0.1), hub).multiply(new THREE.Matrix4().makeScale(r, wide, r)));
    kit.part(`tyre${s}`).add(new THREE.TorusGeometry(r * 0.96, r * 0.07, 5, 18).rotateX(Math.PI / 2), RUBBER, at(0.1, s * (W + 0.1), hub));
    // The trail, from the carriage back to the spade.
    kit.part('trail');
    const a = [-0.3, s * 0.55, -H + 0.3], b = [-2.0, s * 1.12, -H + 0.1];
    beam(kit, a, b, thick, thick * 1.25, m._shade(0.92));
    beam(kit, [a[0] - 0.05, a[1], a[2] + thick * 0.62], [b[0] + 0.5, b[1] - s * 0.17, b[2] + thick * 0.9], 0.05, 0.035, m._shade(1.1));
    const turn = Math.atan2(b[1] - a[1], b[0] - a[0]);
    kit.box(0.09, 0.42 + 0.12 * size, 0.34, STEEL, at(b[0] - 0.05, b[1] + s * 0.02, -H + 0.12, 0, -0.2, turn + Math.PI));
    kit.add(new THREE.TorusGeometry(0.1, 0.024, 4, 10), DARK, at(b[0] + 0.14, b[1] - s * 0.05, b[2] + thick * 0.75, 0, 0, turn));     // the handle
  }
}

/** A heavy gun's platform: four arms in a cross, each on its jack. */
function platform(m, kit) {
  const [, , H] = m.half, z = -H + 0.16, color = m._shade(0.9);
  kit.post(0.68, 0.6, 0.2, m._shade(0.86), at(0, 0, z + 0.06), 16);
  for (const [end, thick] of [[[1.8, 0], 0.23], [[-2.15, 0], 0.27], [[0, 1.36], 0.2], [[0, -1.36], 0.2]]) {
    const [x, y] = end, far = Math.hypot(x, y), ux = x / far, uy = y / far;
    beam(kit, [ux * 0.4, uy * 0.4, z + 0.02], [x, y, z - 0.05], thick * 1.15, thick * 0.8, color);
    beam(kit, [ux * 0.45, uy * 0.45, z + thick * 0.45], [x - ux * 0.2, y - uy * 0.2, z + 0.02], thick * 0.45, 0.05, m._shade(1.08));
    kit.post(0.06, 0.06, 0.34, STEEL, at(x, y, -H + 0.2), 8);
    kit.post(0.2, 0.16, 0.06, DARK, at(x, y, -H + 0.03), 10);                                  // the jack's foot
    kit.box(0.26, 0.05, 0.03, BRIGHT, at(x, y, -H + 0.38, 0, 0, Math.atan2(y, x) + 0.6));      // and its handle
  }
  for (const s of [1, -1]) kit.box(0.6, 0.22, 0.16, m._shade(1.02), at(-0.82, s * 0.26, z + 0.07));          // lockers on the rear arm
}

/** A square beam from a to b. */
export function beam(kit, a, b, wide, high, color) {
  const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2], flat = Math.hypot(dx, dy);
  kit.box(Math.hypot(flat, dz), wide, high, color, at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, 0, -Math.atan2(dz, flat), 0)
    .premultiply(around((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.atan2(dy, dx))));
}
/** A turn about the upright through (x, y). */
function around(x, y, turn) {
  return new THREE.Matrix4().makeTranslation(x, y, 0).multiply(new THREE.Matrix4().makeRotationZ(turn)).multiply(new THREE.Matrix4().makeTranslation(-x, -y, 0));
}

/** An open box of rounds beside the loader, and the cases already fired. */
function ammunition(m, kit) {
  const [, , H] = m.half, c = m.spec.gun.calibre, one = new Kit(), x = -1.18, y = -0.4;
  const long = round(one, c, at()), shell = one.geometry();
  const thick = Math.max(0.022, c * 0.00062), step = thick * 2.7, wall = 0.2, across = Math.max(0.36, step * 3 + 0.08), deep = Math.max(0.3, step * 2 + 0.1);
  kit.part('ammo');
  kit.box(deep, across, 0.04, WOOD, at(x, y, -H + 0.02));
  for (const e of [1, -1]) {
    kit.box(0.035, across, wall, WOOD, at(x + e * deep / 2, y, -H + wall / 2));
    kit.box(deep, 0.035, wall, '#7d6540', at(x, y + e * across / 2, -H + wall / 2));
  }
  kit.box(0.03, across, deep, '#7d6540', at(x - deep / 2 - 0.1, y, -H + deep * 0.42, 0, -0.6, 0));            // its lid, thrown back
  for (let i = 0; i < 2; i++) {
    for (let j = 0; j < 3; j++) {
      if (i === 1 && j === 2) continue;                    // one taken
      kit.merge(shell, at(x + (i - 0.5) * step, y + (j - 1) * step, -H + 0.04 + long * 0.52, 0, -Math.PI / 2, 0));
    }
  }
  kit.part();
  for (const [px, py, turn] of [[-1.35, 0.05, 0.4], [-1.55, -0.15, 2.0], [-1.05, 0.22, 1.1]]) {
    kit.rod(thick, thick, long * 0.62, BRASS, at(px, py, -H + thick, 0, 0, turn), 8);
  }
}

/** Behind the shield: the saddle that turns, the wheels that lay the gun, the sight and the shield itself. */
export function works(m, heavy) {
  const t = m.spec.turret, [TL, TW, TH] = m.turretHalf, top = new Kit(), lean = t.slope.front;
  const thick = Math.max(0.02, m.spec.armour.turret.front * PLATE), tall = 2 * TH / Math.cos(lean);
  const face = (z) => TL - (z + TH) * Math.tan(lean);
  const floor = -m.turretAt[2] + m.half[2];                    // the top of the carriage
  // Pedestal, saddle and the cheeks that hold the cradle.
  top.post(heavy ? 0.34 : 0.2, heavy ? 0.24 : 0.17, -0.24 - floor, m._shade(0.82), at(0.25, 0, (floor - 0.24) / 2), 12);
  top.box(0.72, heavy ? 0.52 : 0.4, 0.12, m._shade(0.9), at(0.34, 0, -0.27));
  for (const s of [1, -1]) {
    top.box(0.34, 0.045, heavy ? 0.42 : 0.34, m._shade(1.0), at(0.56, s * (heavy ? 0.22 : 0.18), -0.1));
    top.add(new THREE.CylinderGeometry(0.075, 0.075, 0.06, 10), DARK, at(0.66, s * (heavy ? 0.26 : 0.21), 0));
  }
  // The gunner's two hand wheels, and the shaft of each.
  const wheel = (x, y, z, r) => {
    top.add(new THREE.TorusGeometry(r, 0.018, 5, 14).rotateY(Math.PI / 2), DARK, at(x, y, z));
    for (const a of [0, Math.PI / 3, -Math.PI / 3]) top.box(0.016, 0.022, r * 1.9, STEEL, at(x, y, z, a));
    top.rod(0.02, 0.02, 0.24, STEEL, at(x + 0.13, y, z), 6);
    top.box(0.05, 0.03, 0.03, BRIGHT, at(x - 0.025, y, z + r));
  };
  wheel(0.46, 0.37, -0.09, 0.12);
  wheel(0.46, 0.64, -0.11, 0.1);
  top.box(0.08, 0.5, 0.07, m._shade(0.85), at(0.7, 0.42, -0.2));
  // The sight: a tube through the shield, with its eyepiece at the gunner's eye.
  top.rod(0.035, 0.035, 0.56, STEEL, at(0.62, 0.44, 0.22), 8);
  top.rod(0.052, 0.052, 0.09, DARK, at(0.33, 0.44, 0.22), 8);
  top.box(0.13, 0.11, 0.12, DARK, at(0.6, 0.44, 0.21));
  // The shield.
  m.shieldAt = face(0);
  for (const s of [1, -1]) {
    top.part(`shield${s}`);
    top.box(thick, TW * 0.72, tall, m.paint, at(face(0), s * TW * 0.53, 0, 0, -lean));
    top.box(thick, TW * 0.4, tall * 0.85, m._shade(0.93), at(face(0) - 0.12, s * TW * 1.03, -0.03, 0, -lean, s * 0.7));
    // A rolled upper edge, rivets, and struts that hold it from behind.
    top.box(thick + 0.035, TW * 0.72, 0.045, m._shade(1.2), at(face(TH), s * TW * 0.53, TH - 0.01, 0, -lean));
    for (let i = 0; i < 5; i++) {
      for (const z of [-TH + 0.09, TH - 0.11]) top.box(0.02, 0.03, 0.03, m._shade(0.65), at(face(z) + thick / 2, s * (TW * 0.23 + i * TW * 0.14), z));
    }
    beam(top, [face(0.05) - 0.04, s * TW * 0.62, 0.05], [0.28, s * 0.24, -0.27], 0.04, 0.04, m._shade(0.8));
    // The apron under it, which hangs before the carriage.
    top.box(thick, TW * 0.7, 0.2, m._shade(0.88), at(face(-TH) + 0.02, s * TW * 0.53, -TH - 0.1, 0, 0.12));
    for (const y of [0.3, 0.75]) top.rod(0.02, 0.02, 0.07, DARK, at(face(-TH) + 0.02, s * TW * y, -TH, 0, 0, Math.PI / 2), 6);       // hinges
  }
  top.part();
  top.box(thick, TW * 0.4, tall * 0.3, m.paint, at(face(TH * 0.72), 0, TH * 0.72, 0, -lean));
  top.part('shield-1');
  top.box(0.012, 0.2, 0.055, SOOTY, at(face(0.18) + thick / 2 + 0.001, -TW * 0.62, 0.18, 0, -lean));       // the loader's vision slit
  top.box(0.04, 0.24, 0.025, m._shade(1.2), at(face(0.23) + thick / 2 + 0.01, -TW * 0.62, 0.23, 0, -lean));
  if (heavy) {                              // a heavier gun has a shield built up with strips
    for (const s of [1, -1]) {
      top.part(`shield${s}`);
      for (const y of [0.19, 0.87]) top.box(thick + 0.03, 0.05, tall * 0.96, m._shade(1.12), at(face(0), s * TW * y, 0, 0, -lean));
      top.box(thick + 0.025, TW * 0.68, 0.05, m._shade(1.12), at(face(0), s * TW * 0.53, 0, 0, -lean));
    }
  }
  m.vent = [0, 0, -0.5, 0.7];
  m.top = m._mesh(top, m.turret);
  m._number(m.turret, 0.7, at(face(0.1) + thick + 0.012, -TW * 0.55, 0.12, 0, -lean, -Math.PI / 2)).forEach((mesh) => m.riders.push({ part: 'shield-1', mesh }));
}

/** What rises with the barrel but does not run back with it: the cradle and the recoil gear. */
export function cradle(m, heavy) {
  const c = m.spec.gun.calibre / 1000, r = Math.max(0.035, c * 0.95), kit = new Kit();
  const deep = r * 1.5 + 0.03;
  kit.box(1.15, r * 2.4 + 0.06, 0.06, m._shade(0.8), at(-0.42, 0, -deep - 0.01));
  for (const s of [1, -1]) kit.box(1.15, 0.03, r * 1.7, m._shade(0.88), at(-0.42, s * (r * 1.7 + 0.04), -deep + r * 0.6));
  const tube = (x0, x1, y, z, radius) => {
    kit.rod(radius, radius, x1 - x0, m._shade(0.96), at((x0 + x1) / 2, y, z), 10);
    kit.rod(radius * 1.18, radius * 1.18, 0.06, DARK, at(x1, y, z), 10);
    kit.rod(radius * 0.45, radius * 0.45, 0.14, BRIGHT, at(x1 + 0.09, y, z), 8);
  };
  tube(-0.8, 0.4, 0, -deep - 0.07 - c * 0.4, 0.045 + c * 0.35);                    // the recoil brake, below
  if (heavy) {
    for (const s of [1, -1]) tube(-0.55, 0.6, s * 0.075, r * 1.7 + 0.085, 0.062);   // two recuperators above
    for (const s of [1, -1]) tube(-0.5, 0.2, s * (r * 1.7 + 0.12), -deep + 0.02, 0.055);
    kit.box(0.16, 0.28, 0.1, m._shade(0.85), at(0.45, 0, r * 1.7 + 0.04));
  } else if (c >= 0.045) {
    tube(-0.55, 0.42, 0, r * 1.7 + 0.04 + c * 0.25, 0.03 + c * 0.35);
  }
  m._mesh(kit, m.gun, GUN);
}

/** Move a point on a mount's hit box on to what is drawn there: [x, y, z, lean, turn, the way the face points]. */
export function toMountPlate(m, box, face, [x, y, z]) {
  if (box === 'hull') {
    const b = m.base;
    const px = clamp(x, b.x0 + 0.06, b.x1 - 0.06), py = clamp(y, 0.08 - b.y, b.y - 0.08), pz = clamp(z, b.z0 + 0.06, b.z1 - 0.06);
    if (face === 'front') return [b.x1, py, pz];
    if (face === 'rear') return [b.x0, py, pz];
    if (face === 'left') return [px, b.y, pz];
    if (face === 'right') return [px, -b.y, pz];
    if (face === 'top') return [px, (py < 0 ? -1 : 1) * Math.max(0.4, Math.abs(py)), b.z1 + 0.02];      // beside the saddle
    return [x, y, z];
  }
  // Only the shield has armour: every hit on the turret's box is shown on it.
  const [TL, TW, TH] = m.turretHalf, lean = m.spec.turret.slope.front, thick = Math.max(0.02, m.spec.armour.turret.front * PLATE);
  const h = clamp(face === 'top' ? TH : z, -TH + 0.1, TH - 0.14);
  let w = clamp(y, -TW * 0.82, TW * 0.82);
  if (h < TH * 0.6 && Math.abs(w) < TW * 0.27) w = (w < 0 ? -1 : 1) * TW * 0.27;          // not in the gap the barrel passes through
  const plate = TL - (h + TH) * Math.tan(lean), back = face === 'rear';
  return [plate + (back ? -1 : 1) * (thick / 2 + 0.006), w, h, back ? -lean : lean, 0, back ? 'rear' : 'front'];
}
