// The gunners' places in the second faction's planes (planes2.js), a shape for each place: a lantern on a broad back, a dome of
// glass in a heavy frame on a narrow one, an upright cabin at the end of a tail, a ball of glass between two tail booms, an open tub with a shield in a ship's bow.
// So does the number of guns: one machine gun where room or weight is short, two where a plane has nothing else behind, one `heavy` gun where the turret is broad enough for it.
// Each is made of a part that turns, with the gunner in it, and in that one that rises with the guns; in the ball he rises too. `yaw` 0 looks ahead, PI back; all that look back
// follow the plane's pose (`rear`, `rearUp`). `name` is how a seat says that its man turns with it: `in: name`, his place then counted from the middle of it.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { GLASS, SOOTY, cloth, pipe, slab } from './coachwork.js';
import { GUN, HULL } from './weather.js';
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
/** One machine gun or two side by side, from x0 on: a jacket with two rings and a thin barrel. `heavy` is one autocannon: a thick sleeve, the spring that takes its kick, a plain thick barrel. */
function guns(kit, x0, long, count, apart, heavy = false) {
  if (heavy) {
    kit.rod(0.066, 0.066, long * 0.34, DARK, at(x0 + long * 0.17), 10).rod(0.035, 0.031, long, '#2a2b28', at(x0 + long / 2), 10).rod(0.045, 0.045, 0.09, DARK, at(x0 + long - 0.045), 10).rod(0.072, 0.072, 0.03, STEEL, at(x0 + long * 0.34), 10);
    for (let i = 0; i < 6; i++) kit.rod(0.052, 0.052, long * 0.018, STEEL, at(x0 + long * (0.385 + i * 0.034)), 8);
    kit.rod(0.056, 0.056, 0.03, DARK, at(x0 + long * 0.6), 10); return;
  }
  for (const y of count > 1 ? [apart, -apart] : [0]) {
    kit.rod(0.042, 0.042, long * 0.6, DARK, at(x0 + long * 0.3, y, 0), 8).rod(0.021, 0.021, long, '#2a2b28', at(x0 + long / 2, y, 0), 8).rod(0.034, 0.028, 0.08, DARK, at(x0 + long - 0.04, y, 0), 8);
    for (const u of [0.18, 0.44]) kit.rod(0.046, 0.046, 0.02, STEEL, at(x0 + long * u, y, 0), 6);
  }
}
/** Half the width of the slot, as a part of the radius: no wider than the guns need, since the wind comes in by it. */
const slot = (count, heavy) => (heavy ? 0.2 : count > 1 ? 0.25 : 0.16);
/** What the lantern, the dome and the tail cabin share: walls and a roof with a slot in front, `w` to each side of the middle, from the sill up over the roof as far as `back`,
 * so that the guns can rise in it. A ring at radius q and height z runs from one edge of the slot round behind to the other, over n points. */
const ring = (w, q, z, n) => { const a = Math.asin(w / q), step = TURN / n; return [on(a, q, z), ...Array.from({ length: n - 2 }, (_, i) => on(Math.min(TURN - a, Math.max(a, (i + 1.5) * step)), q, z)), on(-a, q, z)]; };
/** Panes between the rings of `rows`, with bars up their edges and round all but the first. */
function windows({ kit, panes }, rows, color, r) {
  rows[0].forEach((_, i) => pipe(kit, rows.map((row) => row[i]), r, color, 5));
  rows.slice(1).forEach((row, k) => row.slice(1).forEach((q, i) => { const [a, b, c, d] = [rows[k][i], rows[k][i + 1], q, row[i]]; cloth(panes, [[a, b], [d, c]], GLASS); if (k < rows.length - 2) pipe(kit, [d, c], r * 0.85, color, 5); }));
}
/** The roof: `rows` of [radius, height] from its edge to the end of the slot, closed behind that; a rail in the side's colour along each edge of the slot, from `foot` on. */
function roof(kit, w, rows, foot, top, color, mark) {
  const n = 18, [q, z] = rows.at(-1); cloth(kit, rows.map(([a, b]) => ring(w, a, b, n)), color, true); cloth(kit, [[q, z], [0.001, top]].map(([a, b]) => Array.from({ length: n + 1 }, (_, i) => on((i + 0.5) / n * TURN, a, b))), color, true);
  for (const s of [1, -1]) pipe(kit, [...foot, ...rows].map(([a, b]) => [Math.sqrt(a * a - w * w), s * w, b]), 0.028, mark, 5);
  for (let i = 0; i < 8; i++) rivet(kit, on((i + 1) * TURN / 9, rows[1][0], rows[1][1] + 0.012), [Math.cos((i + 1) * TURN / 9) * 0.4, Math.sin((i + 1) * TURN / 9) * 0.4, 1], color.clone().multiplyScalar(1.22), 0.026);
}
/** The guns on their pivot inside the turret, and the bent shield that slides in the slot with them, `r` from the pivot. */
function cradle(gun, r, w, long, count, color, heavy) {
  const side = w - 0.016, e = (a, y) => [r * Math.cos(a), y, r * Math.sin(a)], from = -24 * RAD, step = 14 * RAD;
  for (let i = 0; i < 4; i++) { const a = from + i * step, b = a + step; slab(gun, [e(a, -side), e(a, side), e(b, side), e(b, -side)], 0.02, color, [Math.cos((a + b) / 2), 0, Math.sin((a + b) / 2)]); }
  const apart = 0.05; for (const y of count > 1 ? [apart, -apart] : [0]) gun.box(heavy ? 0.42 : 0.3, heavy ? 0.12 : 0.075, heavy ? 0.15 : 0.12, '#2f302b', at(0.04, y, 0)); gun.rod(0.024, 0.024, 2 * side, STEEL, at(0, 0, 0, 0, 0, Math.PI / 2), 8);
  guns(gun, 0.16, long - 0.16, count, apart, heavy);
}

/** A round turret for a broad back: a riveted wall, a ring of upright panes, a round roof. Whoever sits in it sees all round.
 * [x, y, z] is the foot of the wall; `floor` is how high above that the dark inside begins, above the back of the plane; `long` is how far the muzzles stand out. */
export function lantern(m, [x, y, z], r, { yaw = 0, count = 1, long = 1.0, high = 0.5, floor = 0.16, heavy = false, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), WALL = 0.3, top = WALL + high, N = 12, w = r * slot(count, heavy), px = r * 0.25, pz = WALL + high * 0.4, reach = r * 0.7 + long, p = post(m, name, [x, y, z], yaw, [px, pz], reach), { kit, gun } = p;
  drum(kit, r, 0, WALL, c(1), { belt: 0.12 }); kit.post(r * 0.96, r * 0.96, 0.012, INSIDE, at(0, 0, floor), 20); sill(kit, r, WALL + 0.012, c(0.86));
  windows(p, [ring(w, r * 0.98, WALL, N), ring(w, r * 0.95, top, N)], c(0.86), 0.02);
  roof(kit, w, [[r * 0.99, top - 0.02], [r * 0.99, top + 0.04], [r * 0.88, top + r * 0.17], [r * 0.68, top + r * 0.29], [r * 0.42, top + r * 0.37]], [[r * 0.98, WALL]], top + r * 0.4, c(1.05), mark);
  cradle(gun, r * 0.66, w, reach, count, c(0.98), heavy); p.done();
}

/** A dome of glass in a heavy frame on a low riveted ring, for a narrow back or a bow. [x, y, z] is the foot of the ring; `floor` and `long` as for the lantern. */
export function dome(m, [x, y, z], r, { yaw = 0, count = 1, long = 1.0, floor = 0.14, heavy = false, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), WALL = 0.2, N = 8, w = r * slot(count, heavy), px = r * 0.25, pz = WALL + r * 0.3, reach = r * 0.7 + long, p = post(m, name, [x, y, z], yaw, [px, pz], reach), { kit, gun } = p;
  const spot = (tilt) => [r * 0.97 * Math.cos(tilt * RAD), WALL + r * 1.06 * Math.sin(tilt * RAD)];
  drum(kit, r, 0, WALL, c(1), { belt: 0.1 }); kit.post(r * 0.95, r * 0.95, 0.012, INSIDE, at(0, 0, floor), 20); sill(kit, r, WALL + 0.01, mark);
  windows(p, [0, 34, 60].map((t) => ring(w, ...spot(t), N)), c(0.86), 0.026);
  roof(kit, w, [59, 70].map(spot).map(([a, b]) => [a, b + 0.02]), [0, 17, 34].map(spot), WALL + r * 1.1, c(1.02), c(0.95));
  cradle(gun, r * 0.66, w, reach, count, c(0.98), heavy); p.done();
}

/** A gunner's cabin at the end of the tail: a barrel that stands upright, plates below, tall panes between upright bars above, a flat lid. [x, y, z] is its foot. */
export function booth(m, [x, y, z], r, high, { yaw = Math.PI, count = 1, long = 0.8, heavy = false, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), SILL = high * 0.565, N = 10, top = high - 0.1, w = r * slot(count, heavy) * 1.16, px = r * 0.25, pz = SILL + 0.16, reach = r * 0.7 + long, p = post(m, name, [x, y, z], yaw, [px, pz], reach), { kit, gun } = p;
  drum(kit, r, 0.1, SILL, c(1), { belt: 0.1 }); kit.post(r * 0.62, r * 1.02, 0.12, c(0.92), at(0, 0, 0.05), 20); sill(kit, r, SILL + 0.01, c(0.86)); kit.post(r * 0.95, r * 0.95, 0.012, INSIDE, at(0, 0, SILL - 0.05), 20);
  windows(p, [ring(w, r * 0.98, SILL, N), ring(w, r * 0.98, top, N)], c(0.86), 0.02);
  roof(kit, w, [[r * 1.03, top - 0.01], [r * 1.03, top + 0.06], [r * 0.8, top + 0.13], [r * 0.42, top + 0.14]], [[r * 0.98, SILL]], top + 0.145, c(1.04), mark);
  cradle(gun, r * 0.66, w, reach, count, c(0.98), heavy); p.done();
}

/** A ball that closes the end of a body, hung there like a globe: a ring round it turns on a pin above and one below, and in the ring's two bearings the whole ball tips up and down
 * with the gun, its gunner strapped in it, so that he always looks along the gun and nothing moves past his legs. Glass before him and over him, plates behind and below, a box for his boots under the gun.
 * [x, y, z] is the middle of the ball, R its radius, `mouth` how far ahead of that the body ends in a round riveted rim. */
export function ball(m, kit0, [x, y, z], R, { yaw = Math.PI, count = 1, long = 0.95, mouth = 0.24, name = '' } = {}) {
  const c = (k) => m._shade(k), { mark } = coats(m), p = post(m, name, [x, y, z], yaw, [0, 0], R + long), { kit, gun } = p, END = 61, RING = R + 0.04, OVER = RING + 0.045;
  if (name) m.posts[name] = p.rise;          // he tips with the ball
  const spot = (up, side, q = R) => [q * Math.cos(side * RAD) * Math.cos(up * RAD), q * Math.sin(side * RAD), q * Math.cos(side * RAD) * Math.sin(up * RAD)];          // `up` from ahead over the crown and on round, `side` towards a bearing
  const fan = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + (b - a) * i / n), upright2 = (q, z0 = 0) => circle(q, 0).map(([a, b]) => [z0, a, b]);
  // What stays with the plane: the rim, dark inside, and two brackets that carry the pins.
  const way = -Math.sign(Math.cos(yaw)), ahead = way * mouth, rim = R + 0.045, stay = new Kit();
  stay.rod(rim + 0.012, rim + 0.012, 0.13, c(0.92), at(ahead + way * 0.065), 24).rod(rim - 0.02, rim - 0.02, 0.012, INSIDE, at(ahead - way * 0.004), 24); pipe(stay, upright2(rim - 0.004, ahead), 0.03, mark, 6);
  for (let i = 0; i < 20; i++) { const a = (i + 0.5) * TURN / 20; rivet(stay, [ahead + way * 0.075, (rim + 0.014) * Math.cos(a), (rim + 0.014) * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], c(1.28), 0.026); }
  for (const s of [1, -1]) {
    const root = ahead + way * 0.17, e = (h) => [[root, -0.17, h], [root, 0.17, h], [0, 0.075, h], [0, -0.075, h]].map(([a, b, d]) => [a, b, s * d]);
    slab(stay, e(OVER), 0.04, c(1.08), [0, 0, s]); stay.box(0.2, 0.34, 0.13, c(1.0), at(ahead + way * 0.08, 0, s * (OVER - 0.055)));
    stay.post(0.075, 0.075, 0.06, c(1.08), at(0, 0, s * (OVER + 0.02)), 14).post(0.036, 0.036, 0.1, STEEL, at(0, 0, s * (OVER + 0.03)), 8);
    for (const h of [-0.11, 0.11]) rivet(stay, [ahead + way * 0.1, h, s * (OVER + 0.04)], [0, 0, s], c(1.28), 0.026);
  }
  kit0.merge(stay.geometry(HULL), at(x, y, z));
  // The ring that turns, and the ball's bearings in it.
  const edge = (q, h) => Array.from({ length: 41 }, (_, i) => { const a = i * TURN / 40; return [h, q * Math.cos(a), q * Math.sin(a)]; });
  cloth(kit, [edge(RING, -0.045), edge(RING + 0.032, -0.045), edge(RING + 0.032, 0.045), edge(RING, 0.045), edge(RING, -0.045)], c(1.08), true);
  const flat = R * Math.sin(END * RAD);
  for (const s of [1, -1]) { upright(0.1, s * (RING - 0.02), s * (RING + 0.045), c(1.08), kit, 16); upright(0.042, s * flat, s * (RING + 0.062), STEEL, kit, 8); kit.post(0.075, 0.075, 0.03, c(1.08), at(0, 0, s * (RING + 0.022)), 12); }
  // The ball: glass from just over the gun to behind the crown, with a broad pane in the middle to aim through, and plates on round from there.
  const own = new Kit(), glass = new Kit(), SIDES = [-END, -40, -15, 15, 40, END], LOW = 13, HIGH = 133, ups = fan(LOW, HIGH, 5), dull = c(0.84);
  cloth(own, fan(HIGH, 360 + LOW, 12).map((u) => SIDES.map((v) => spot(u, v))), c(1.02), true);
  for (let i = 0; i < 5; i++) for (let k = 0; k < 5; k++) cloth(glass, [[spot(ups[i], SIDES[k]), spot(ups[i], SIDES[k + 1])], [spot(ups[i + 1], SIDES[k]), spot(ups[i + 1], SIDES[k + 1])]], GLASS);
  for (const v of SIDES.slice(1, -1)) pipe(own, ups.map((u) => spot(u, v)), 0.017, dull, 5);
  for (const [i, u] of ups.entries()) pipe(own, SIDES.map((v) => spot(u, v)), i % 5 ? 0.017 : 0.024, dull, 5);
  for (const u of [193, 313]) pipe(own, SIDES.map((v) => spot(u, v)), 0.014, c(0.9), 5);
  for (const u of [146, 180, 206, 326, 2]) for (const v of [-50, -27, 27, 50]) rivet(own, spot(u, v, R + 0.002), spot(u, v, 1), c(1.28), 0.026);
  for (const s of [1, -1]) {
    upright(R * Math.cos(END * RAD) + 0.012, s * (flat - 0.012), s * (flat + 0.012), c(0.86), own, 20); upright(0.13, s * flat, s * (flat + 0.04), c(1.0), own, 14);
    for (let i = 0; i < 8; i++) { const a = (i + 0.5) * TURN / 8; rivet(own, [0.27 * Math.cos(a), s * (flat + 0.012), 0.27 * Math.sin(a)], [0, s, 0], c(1.28), 0.026); }
  }
  // The box for his boots, which clears the ring when the gun points down, his seat and its back.
  const side = [[0.1, -R + 0.005], [0.4, -R - 0.025], [0.53, -0.4], [0.2, -0.4]], wall = (w) => side.map(([a, b]) => [a, w, b]);
  for (const w of [1, -1]) slab(own, wall(w * 0.2), 0.012, c(0.98), [0, w, 0]);
  for (const [k, out] of [[0, [0, 0, -1]], [1, [1, 0, 0]]]) slab(own, [wall(-0.21)[k], wall(-0.21)[k + 1], wall(0.21)[k + 1], wall(0.21)[k]], 0.012, c(0.94), out);
  for (const w of [-0.14, 0, 0.14]) rivet(own, [0.485, w, -0.53], [1, 0, -0.4], c(1.28), 0.026);
  own.box(0.34, 0.4, 0.05, PAD, at(-0.2, 0, -0.4)).box(0.06, 0.4, 0.5, PAD, at(-0.4, 0, -0.12, 0, -0.12));
  m._mesh(own, p.rise, HULL); glazed(p.rise, glass);
  const shaft = new Kit(); block(shaft, -0.03, 0.07, count > 1 ? 0.105 : 0.07, c(0.98)); guns(shaft, 0.02, long - 0.02, count, 0.05); gun.merge(shaft.geometry(GUN), at(R)); gun.box(0.36, 0.075, 0.12, '#2f302b', at(R - 0.2)); p.done();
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
