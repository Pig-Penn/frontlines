// The gunners' places in the second faction's planes (planes2.js), a shape for each place: a lantern like the top of a lighthouse on a broad back, a dome of
// glass in a heavy frame on a narrow one, an upright cabin at the end of a tail, a cable reel between two tail booms, an open tub with a shield in a ship's bow.
// Each is made of a part that turns, with the gunner in it, and in that one that rises with the guns. `yaw` 0 looks ahead, PI back; all that look back
// follow the plane's pose (`rear`, `rearUp`). `name` is how a seat says that its man turns with it: `in: name`, his place then counted from the middle of it.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { GLASS, SOOTY, pipe, slab } from './coachwork.js';
import { GUN, HULL } from './weather.js';
import { painted, skin } from './skin.js';
import { drum, rivet } from './riveted.js';
import { INSIDE, coats, glazed } from './planes.js';

const PAD = '#4a3f2c', RAD = Math.PI / 180, TURN = Math.PI * 2;
const on = (a, r, z) => [r * Math.cos(a), r * Math.sin(a), z];
const circle = (r, z, n = 24) => Array.from({ length: n + 1 }, (_, i) => on(i / n * TURN, r, z));
const upright = (r, y0, y1, color, kit, n = 24) => kit.add(new THREE.CylinderGeometry(r, r, Math.abs(y1 - y0), n), color, at(0, (y0 + y1) / 2, 0));          // a disc that stands, its axle along y

/** The rim a ring of panes stands on: a band with a bevel above. */
const sill = (kit, r, z, color) => kit.post(r * 1.045, r * 1.045, 0.04, color, at(0, 0, z - 0.01), 24).post(r * 1.045, r * 0.99, 0.022, color, at(0, 0, z + 0.021), 24);

/** The two parts, the inner one tipping about [gx, 0, gz]; `ahead` is how far the muzzle is from there. */
function post(m, name, [x, y, z], yaw, [gx, gz], ahead) {
  const turn = new THREE.Group(), rise = new THREE.Group(), looksBack = Math.abs(yaw) > 1;
  turn.position.set(x, y, z); turn.rotation.z = yaw; rise.position.set(gx, 0, gz); turn.add(rise); m.frame.add(turn);
  if (name) (m.posts ||= {})[name] = turn;
  if (looksBack) { m.rears.push({ turn, rise }); m.size.points['rear muzzle'] ||= [x - gx - ahead, y, z + gz]; }
  return { turn, rise, kit: new Kit(), gun: new Kit(), panes: new Kit(), done() { m._mesh(this.kit, turn, HULL); m._mesh(this.gun, rise, GUN); glazed(turn, this.panes); } };
}
/** The round block the guns come out of, from x0 to x1: `collar` of riveted.js with fewer corners, since a plane has several. */
function block(kit, x0, x1, r, color) {
  const long = x1 - x0; kit.rod(r * 1.16, r * 1.16, long * 0.5, color.clone().multiplyScalar(0.86), at(x0 + long * 0.25), 14).rod(r, r, long, color, at((x0 + x1) / 2), 14).rod(r * 0.8, r * 0.8, 0.012, SOOTY, at(x1 + 0.002), 12);
  for (let i = 0; i < 6; i++) { const a = (i + 0.5) * TURN / 6; rivet(kit, [x1 - 0.012, r * 0.92 * Math.cos(a), r * 0.92 * Math.sin(a)], [1, 0, 0], color.clone().multiplyScalar(1.2), 0.026); }
}
/** One machine gun or two side by side, from x0 on: a jacket with two rings and a thin barrel. */
function guns(kit, x0, long, count, apart) {
  for (const y of count > 1 ? [apart, -apart] : [0]) {
    kit.rod(0.042, 0.042, long * 0.6, DARK, at(x0 + long * 0.3, y, 0), 8).rod(0.021, 0.021, long, '#2a2b28', at(x0 + long / 2, y, 0), 8).rod(0.034, 0.028, 0.08, DARK, at(x0 + long - 0.04, y, 0), 8);
    for (const u of [0.18, 0.44]) kit.rod(0.046, 0.046, 0.02, STEEL, at(x0 + long * u, y, 0), 6);
  }
}
/** The top of a lighthouse: a riveted wall, a ring of upright panes, a round roof with a brim in the side's colour and a cowl on it. Whoever sits in it sees all round.
 * [x, y, z] is the foot of the wall; `floor` is how high above that the dark inside begins, above the back of the plane. */
export function lantern(m, [x, y, z], r, { yaw = 0, count = 2, long = 1.0, high = 0.5, floor = 0.16, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), WALL = 0.3, top = WALL + high, N = 12, half = TURN / N / 2, up = r * 0.94, p = post(m, name, [x, y, z], yaw, [r * 0.9, WALL + high * 0.3], long + 0.1), { kit, gun, panes } = p;
  drum(kit, r, 0, WALL, c(1), { belt: 0.12 }); kit.post(r * 0.96, r * 0.96, 0.012, INSIDE, at(0, 0, floor), 20); sill(kit, r, WALL + 0.012, c(0.86));
  for (let i = 0; i < N; i++) {
    const a = (i + 0.5) * TURN / N, b = a + TURN / N; pipe(kit, [on(a, r * 0.985, WALL), on(a, up, top)], 0.02, c(0.86), 5);
    if (i === N - 1) continue;          // ahead is the plate the guns come out of
    slab(panes, [on(a, r * 0.98, WALL), on(b, r * 0.98, WALL), on(b, up * 0.995, top), on(a, up * 0.995, top)], 0.004, GLASS, on((a + b) / 2, 1, 0));
  }
  const lean = (s, k, h) => on(s * half, r * k, h); slab(kit, [lean(-1, 0.985, WALL), lean(1, 0.985, WALL), lean(1, 0.985 - 0.045 * 0.72, WALL + high * 0.72), lean(-1, 0.985 - 0.045 * 0.72, WALL + high * 0.72)], 0.03, c(1.02), [1, 0, 0]);
  slab(panes, [lean(-1, 0.952, WALL + high * 0.72), lean(1, 0.952, WALL + high * 0.72), lean(1, 0.936, top), lean(-1, 0.936, top)], 0.004, GLASS, [1, 0, 0]);
  // The roof.
  painted(kit, skin([[r * 1.0, top - 0.03], [r * 1.1, top - 0.02], [r * 1.1, top + 0.035], [r * 0.98, top + 0.07], [r * 0.74, top + r * 0.24], [r * 0.4, top + r * 0.36], [r * 0.2, top + r * 0.39]].map(([q, h]) => circle(q, h).slice(0, -1)), { crease: 0.5 }), (n, [px, py]) => (Math.hypot(px, py) > r * 1.0 ? mark : n[2] < -0.5 ? INSIDE : c(1.05)));
  kit.post(r * 0.13, r * 0.13, 0.12, c(0.8), at(0, 0, top + r * 0.39 + 0.05), 12).post(r * 0.24, r * 0.08, 0.07, c(1.02), at(0, 0, top + r * 0.39 + 0.135), 14);
  for (let i = 0; i < 6; i++) { const a = i * TURN / 6; for (const k of [0.92, 0.62]) rivet(kit, on(a, r * k, top + (k > 0.8 ? 0.115 : r * 0.286)), [Math.cos(a) * 0.4, Math.sin(a) * 0.4, 1], c(1.28), 0.026); }
  block(gun, -0.02, 0.1, 0.105, c(0.98)); guns(gun, 0.06, long, count, 0.05); p.done();
}

/** A dome of glass in a heavy frame on a low riveted ring, a plate up its front that the guns come out of. [x, y, z] is the foot of the ring; `floor` as for the lantern. */
export function dome(m, [x, y, z], r, { yaw = 0, count = 2, long = 1.0, floor = 0.14, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), WALL = 0.2, N = 8, UP = r * 1.06, TILTS = [0, 34, 66], p = post(m, name, [x, y, z], yaw, [r * 0.88, WALL + r * 0.2], long + 0.1), { kit, gun, panes } = p;
  const spot = (a, tilt, k = 1) => on(a, r * 0.97 * k * Math.cos(tilt * RAD), WALL + UP * k * Math.sin(tilt * RAD));
  drum(kit, r, 0, WALL, c(1), { belt: 0.1 }); kit.post(r * 0.95, r * 0.95, 0.012, INSIDE, at(0, 0, floor), 20); sill(kit, r, WALL + 0.01, mark);
  for (let i = 0; i < N; i++) {
    const a = (i + 0.5) * TURN / N, b = a + TURN / N, out = on((a + b) / 2, 1, 0.5); pipe(kit, TILTS.map((t) => spot(a, t)), 0.026, c(0.86), 5); pipe(kit, [spot(a, 34), spot(b, 34)], 0.02, c(0.86), 5);
    TILTS.slice(1).forEach((t, k) => { const list = [spot(a, TILTS[k]), spot(b, TILTS[k]), spot(b, t), spot(a, t)]; if (i === N - 1 && k === 0) slab(kit, list, 0.03, c(1.02), [1, 0, 0.2]); else slab(panes, list, 0.004, GLASS, out); });
  }
  painted(kit, skin([[64, 1.02], [66, 1.05], [78, 1.05], [88, 1.05]].map(([t, k]) => Array.from({ length: 16 }, (_, i) => spot(i / 16 * TURN, t, k))), { crease: 0.6 }), () => c(1.02));
  block(gun, -0.03, 0.1, 0.105, c(0.98)); guns(gun, 0.06, long, count, 0.05); p.done();
}

/** A gunner's cabin at the end of the tail: a barrel that stands upright, plates below, tall panes between upright bars above, a flat lid. [x, y, z] is its foot. */
export function booth(m, [x, y, z], r, high, { yaw = Math.PI, count = 2, long = 0.8, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), SILL = high * 0.47, N = 10, half = TURN / N, top = high - 0.1, p = post(m, name, [x, y, z], yaw, [r * 0.86, SILL - 0.13], long + 0.1), { kit, gun, panes } = p;
  drum(kit, r, 0.1, SILL, c(1), { belt: 0.1 }); kit.post(r * 0.62, r * 1.02, 0.12, c(0.92), at(0, 0, 0.05), 20); sill(kit, r, SILL + 0.01, c(0.86)); kit.post(r * 0.95, r * 0.95, 0.012, INSIDE, at(0, 0, SILL - 0.05), 20);
  for (let i = 0; i < N; i++) {
    const a = (i + 0.5) * half, b = a + half; pipe(kit, [on(a, r * 0.98, SILL), on(a, r * 0.98, top)], 0.02, c(0.86), 5);
    slab(panes, [on(a, r * 0.97, SILL), on(b, r * 0.97, SILL), on(b, r * 0.97, top), on(a, r * 0.97, top)], 0.004, GLASS, on((a + b) / 2, 1, 0));
  }
  kit.post(r * 1.05, r * 1.05, 0.07, mark, at(0, 0, top + 0.03), 20).post(r * 1.0, r * 0.8, 0.07, c(1.04), at(0, 0, top + 0.095), 20);
  for (let i = 0; i < 10; i++) { const a = i * TURN / 10; rivet(kit, on(a, r * 0.72, top + 0.13), [0, 0, 1], c(1.28), 0.026); }
  block(gun, -0.02, 0.12, 0.12, c(0.98)); guns(gun, 0.06, long, count, 0.055); p.done();
}

/** A cable reel on a turntable: two round cheeks and between them a drum, half of it glass, that rolls up and down with the guns. [x, y, z] is its axle. */
export function reel(m, [x, y, z], r, wide, { yaw = 0, count = 2, long = 0.85, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), p = post(m, name, [x, y, z], yaw, [0, 0], r + long), { kit, gun } = p, R = r * 0.9, W = wide - 0.004, table = Math.hypot(r * 0.62, wide + 0.06);
  kit.post(table, table, 0.07, c(0.86), at(0, 0, -r - 0.01), 24); for (let i = 0; i < 16; i++) { const a = i * TURN / 16; rivet(kit, on(a, table * 0.93, -r + 0.025), [0, 0, 1], c(1.28), 0.024); }
  for (const s of [1, -1]) {
    upright(r, s * wide, s * (wide + 0.05), c(1.0), kit, 28); upright(r * 0.86, s * (wide + 0.045), s * (wide + 0.056), c(0.9), kit, 24); upright(r * 0.3, s * (wide + 0.04), s * (wide + 0.1), mark, kit, 16); upright(r * 0.1, s * (wide + 0.08), s * (wide + 0.14), STEEL, kit, 8);
    pipe(kit, Array.from({ length: 29 }, (_, i) => { const a = i / 28 * TURN; return [r * Math.cos(a), s * (wide + 0.025), r * Math.sin(a)]; }), 0.034, c(0.88), 6);
    for (let i = 0; i < 6; i++) { const a = (i + 0.5) * TURN / 6; kit.box(r * 0.52, 0.03, 0.06, c(1.06), at(r * 0.57 * Math.cos(a), s * (wide + 0.06), r * 0.57 * Math.sin(a), 0, -a)); }
    for (let i = 0; i < 14; i++) { const a = i * TURN / 14; rivet(kit, [r * 0.93 * Math.cos(a), s * (wide + 0.05), r * 0.93 * Math.sin(a)], [0, s, 0], c(1.28), 0.024); }
  }
  kit.box(r * 0.95, 2 * wide, r * 0.32, c(0.8), at(0, 0, -r * 0.85));          // the saddle it stands on, round the gunner's boots
  // The drum: plates below and behind, panes from over the guns to the crown.
  const own = new Kit(), glass = new Kit(), N = 20, spot = (a, k, s) => [k * Math.cos(a), s * W, k * Math.sin(a)];
  for (let i = 0; i < N; i++) {
    const a = (i - 0.5) * TURN / N, b = a + TURN / N, mid = (a + b) / 2 / RAD, clear = (mid > 10 && mid < 130), into = clear ? glass : own;
    slab(into, [spot(a, R, -1), spot(a, R, 1), spot(b, R, 1), spot(b, R, -1)], clear ? 0.004 : 0.02, clear ? GLASS : c(1.03), [Math.cos((a + b) / 2), 0, Math.sin((a + b) / 2)]);
    if (mid > -10 && mid < 145) pipe(own, [spot(a, R, -1), spot(a, R, 1)], 0.02, c(0.84), 5); else for (const s of [0.9, 0.3, -0.3, -0.9]) rivet(own, spot(a, R + 0.02, s), [Math.cos(a), 0, Math.sin(a)], c(1.28), 0.024);
  }
  for (const y of [-W / 3, W / 3]) pipe(own, Array.from({ length: 7 }, (_, i) => { const a = (0.5 + i) * TURN / N; return [R * Math.cos(a), y, R * Math.sin(a)]; }), 0.016, c(0.84), 5);
  m._mesh(own, p.rise, HULL); glazed(p.rise, glass);
  const shaft = new Kit(); block(shaft, 0, 0.12, 0.115, c(0.98)); guns(shaft, 0.06, long, count, 0.055); gun.merge(shaft.geometry(GUN), at(R)); p.done();
}

/** An open tub with a padded edge, and on a ring in it a machine gun behind a bent shield, which its gunner walks round with. [x, y, z] is the foot of its wall, `rim` how high that is. */
export function openTub(m, kit0, [x, y, z], r, { yaw = 0, long = 1.05, rim = 0.42, gunAt = 0.76, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), wall = new Kit(), p = post(m, name, [x, y, z], yaw, [r * 0.86, gunAt], long), { kit, gun } = p;
  drum(wall, r, 0, rim, c(1), { belt: 0.12, straps: [Math.PI / 3, -Math.PI / 3, Math.PI] }); wall.post(r * 0.9, r * 0.9, 0.012, INSIDE, at(0, 0, rim + 0.006), 20).post(r * 0.84, r * 0.84, 0.014, SOOTY, at(0, 0, rim + 0.008), 20);
  pipe(wall, circle(r * 0.98, rim + 0.03), 0.055, PAD, 7); kit0.merge(wall.geometry(HULL), at(x, y, z));
  // The shield: five plates, with a slot for the gun; its edge has the side's colour.
  const N = 6, S = 62 * RAD, low = rim + 0.1, high = gunAt + 0.3, R = r * 1.0;
  for (let i = 0; i < N; i++) {
    const a = -S + i * 2 * S / N, b = a + 2 * S / N, inner = i === 2 || i === 3, face = (h0, h1) => slab(kit, [on(a, R, h0), on(b, R, h0), on(b, R, h1), on(a, R, h1)], 0.022, c(1.02), [Math.cos((a + b) / 2), Math.sin((a + b) / 2), 0]);
    if (inner) { const gap = i === 2 ? [a, b - 0.13] : [a + 0.13, b]; slab(kit, [on(gap[0], R, low), on(gap[1], R, low), on(gap[1], R, high), on(gap[0], R, high)], 0.022, c(1.02), [1, 0, 0]); } else face(low, high - 0.06 * (i === 0 || i === N - 1 ? 1.6 : 0));
    for (const h of [low + 0.05, high - 0.15]) rivet(kit, on((a + b) / 2, R + 0.022, h), [Math.cos(a), Math.sin(a), 0], c(1.28), 0.024);
  }
  pipe(kit, [on(-S, R, high - 0.1), on(-S * 2 / 3, R, high - 0.02), on(-0.12, R, high)], 0.02, mark, 5); pipe(kit, [on(S, R, high - 0.1), on(S * 2 / 3, R, high - 0.02), on(0.12, R, high)], 0.02, mark, 5);
  for (const s of [1, -1]) { pipe(kit, [on(s * 0.5, R * 0.98, rim + 0.05), on(s * 0.5, R * 0.98, low + 0.05)], 0.026, STEEL, 6); pipe(kit, [on(s * 0.95, R * 0.98, rim + 0.05), on(s * 0.95, R * 0.98, low + 0.05)], 0.026, STEEL, 6); }
  kit.post(0.032, 0.032, gunAt - rim, STEEL, at(r * 0.86, 0, (gunAt + rim) / 2), 8);
  gun.box(0.34, 0.09, 0.13, '#2f302b', at(-0.1, 0, 0)).box(0.16, 0.14, 0.17, '#4d5338', at(-0.06, 0.115, -0.01)).box(0.03, 0.16, 0.03, DARK, at(-0.29, 0, 0)); for (const s of [1, -1]) gun.box(0.03, 0.03, 0.12, DARK, at(-0.31, s * 0.075, 0));
  guns(gun, 0.05, long - 0.05, 1, 0); p.done();
}
