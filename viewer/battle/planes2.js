// Planes of the second faction: riveted and ribbed sheet, noses like barrels on their side, drums for gunners, wheels in casings, wings with round ends
// whose tips have the side's colour. planes.js shows them and has the parts they share with the first faction's; hangar.js lists all planes. One of them carries a cask, another is a flying boat. Not in the game: no battle loads this file.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, RUBBER, STEEL } from './tanks.js';
import { GLASS, RUST, SOOTY, pipe, seat, slab } from './coachwork.js';
import { GUN, HULL } from './weather.js';
import { canopy, foil, hoop, painted, skin, tub } from './skin.js';
import { collar, dishWheel, drum, laid, mudguard, rivet, rivets, roundDoor, roundLamp, slit } from './riveted.js';
import { INSIDE, barrel, body, coats, cowled, dials, fillet, hang, mast, pod, propeller, tail, wheel, wings } from './planes.js';

const PAD = '#4a3f2c', lerp = (a, b, k) => a + (b - a) * k, SIDES = [1, -1];
const pilot = (x, z, y = 0, who = 'pilot') => ({ who, x, y, z, pose: 'drive', dress: 'tanker 2' });

export const PLANES2 = {
  cask_transport: {
    name: 'Transport', faction: 2, versions: ['standard'], length: 17.25, width: 24.0, height: 6.9, up: 3.75,
    props: [[4.46, 3.5, 0.3], [4.46, -3.5, 0.3]], prop: { x: 4.46, r: 1.8, blades: 3 }, seats: [pilot(4.86, -0.1, 0.31), pilot(4.86, -0.1, -0.31, 'second')],
    points: { engine: [3.4, 3.5, 0.7], 'engine right': [3.4, -3.5, 0.7], 'tank left': [0.4, 1.8, 0.3], 'tank right': [0.4, -1.8, 0.3], tail: [-8.8, 0, 0.6], 'tip left': [0, 8.9, 0.6], 'tip right': [0, -8.9, 0.6] },
  },
  flying_boat: {
    name: 'Flying boat', faction: 2, versions: ['standard'], length: 18.3, width: 26.0, height: 5.65, up: 1.8,
    props: [[4.2, 3.0, 2.5], [4.2, -3.0, 2.5]], prop: { x: 4.2, r: 1.7, blades: 3 }, seats: [pilot(3.9, 0.32, 0.38), pilot(3.9, 0.32, -0.38, 'second')],
    points: { engine: [3.1, 3.0, 2.9], 'engine right': [3.1, -3.0, 2.9], 'tank left': [0.4, 1.8, 2.4], 'tank right': [0.4, -1.8, 2.4], tail: [-9.8, 0, 1.3], 'tip left': [0, 9.6, 2.7], 'tip right': [0, -9.6, 2.7] },
  },
  light_fighter: {
    name: 'Light fighter', faction: 2, versions: ['standard'], length: 7.9, width: 10.6, height: 3.5, up: 1.85,
    prop: { x: 2.55, r: 1.35, blades: 2 }, seats: [pilot(-0.98, -0.36)],
    points: { engine: [1.6, 0, 0.4], 'tank left': [0, 1.2, 0.7], 'tank right': [0, -1.2, 0.7], tail: [-4.7, 0, 0.3], 'tip left': [0, 3.7, 0.7], 'tip right': [0, -3.7, 0.7] },
  },
  fast_fighter: {
    name: 'Fast fighter', faction: 2, versions: ['standard'], length: 9.6, width: 10.4, height: 2.87, up: 1.12,
    prop: { x: 3.08, r: 1.5, blades: 3 }, seats: [pilot(-0.82, -0.45)],
    points: { engine: [1.8, 0, 0.4], 'tank left': [0, 1.2, -0.3], 'tank right': [0, -1.2, -0.3], tail: [-5.2, 0, 0.3], 'tip left': [-0.2, 3.1, -0.1], 'tip right': [-0.2, -3.1, -0.1] },
  },
  heavy_fighter: {
    name: 'Heavy fighter', faction: 2, versions: ['standard'], length: 10.9, width: 14.6, height: 3.2, up: 1.8,
    props: [[3.0, 2.5, -0.1], [3.0, -2.5, -0.1]], prop: { x: 3.0, r: 1.4, blades: 3 }, seats: [pilot(1.2, -0.34)],
    points: { engine: [2.0, 2.5, 0.3], 'engine right': [2.0, -2.5, 0.3], 'tank left': [0, 1.3, 0], 'tank right': [0, -1.3, 0], tail: [-6.0, 0, 0.4], 'tip left': [-0.2, 5.5, 0.1], 'tip right': [-0.2, -5.5, 0.1] },
  },
  pulpit_scout: {
    name: 'Scout', faction: 2, versions: ['standard'], length: 8.4, width: 13.4, height: 4.3, up: 1.9,
    props: [[-1.72, 0, 2.05]], prop: { x: -1.72, r: 1.05, blades: 2 }, seats: [pilot(0.42, -0.42), { who: 'observer', x: 1.66, y: 0, z: -0.34, pose: 'peer', dress: 'tank commander 2', turn: 0.45 }],
    points: { engine: [-0.4, 0, 2.3], 'tank left': [0, 1.2, 1.4], 'tank right': [0, -1.2, 1.4], tail: [-5.0, 0, 0.4], 'tip left': [-0.4, 4.6, 1.5], 'tip right': [-0.4, -4.6, 1.5] },
  },
  cargo_glider: {
    name: 'Cargo glider', faction: 2, versions: ['standard'], length: 15.0, width: 21.0, height: 5.1, up: 1.65,
    props: [], prop: { x: 5, r: 1, blades: 2 }, seats: [pilot(2.32, 0.57, 0.36), pilot(2.32, 0.57, -0.36, 'second')],
    points: { engine: [4, 0, 0], 'tank left': [0, 1, 1], 'tank right': [0, -1, 1], tail: [-8.2, 0, 1], 'tip left': [0, 7.8, 1.4], 'tip right': [0, -7.8, 1.4] },
  },
  tactical_bomber: {
    name: 'Tactical bomber', faction: 2, versions: ['standard'], length: 15.4, width: 19.0, height: 5.4, up: 2.35,
    props: [[3.2, 3.1, 0.05], [3.2, -3.1, 0.05]], prop: { x: 3.2, r: 1.6, blades: 3 }, seats: [pilot(2.36, -0.1, 0.31), pilot(2.36, -0.1, -0.31, 'second')],
    points: { engine: [2.4, 3.1, 0.5], 'engine right': [2.4, -3.1, 0.5], 'tank left': [0, 1.7, 0.2], 'tank right': [0, -1.7, 0.2], tail: [-8.2, 0, 0.5], 'tip left': [-0.4, 7.3, 0.5], 'tip right': [-0.4, -7.3, 0.5] },
  },
  strategic_bomber: {
    name: 'Strategic bomber', faction: 2, versions: ['standard'], length: 23.5, width: 32.0, height: 7.0, up: 3.6,
    props: [[4.62, 4.4, 0.28], [4.62, -4.4, 0.28], [3.96, 8.8, 0.54], [3.96, -8.8, 0.54]], prop: { x: 4.6, r: 2.0, blades: 3 }, seats: [pilot(5.3, 0.62, 0.38), pilot(5.3, 0.62, -0.38, 'second')],
    points: { engine: [3.6, 4.4, 0.8], 'engine right': [3.6, -4.4, 0.8], 'tank left': [1, 2.4, 0.2], 'tank right': [1, -2.4, 0.2], tail: [-11.6, 0, 0.7], 'tip left': [-0.6, 12.6, 0.8], 'tip right': [-0.6, -12.6, 0.8] },
  },
};

// ---- what they share -----------------------------------------------------------------

/** A tail surface with a round end, as a list for `tail`: `root` is its leading edge, `span` how far it reaches along y (side s) or up. */
const oval = ([x, y, z], chord, span, { s = 1, upright = false, thick = 0.09, sweep = 0.12 } = {}) => [0, 0.35, 0.6, 0.79, 0.92, 0.99].map((u) => {
  const k = Math.sqrt(1 - u * u); return { at: [x - chord * (1 - k) * 0.55 - sweep * span * u, upright ? y : y + s * span * u, upright ? z + span * u : z], chord: chord * k, thick };
});
/** A fin that is round above and below, its middle at z. */
const disc = ([x, y, z], chord, half, thick = 0.08) => [-0.995, -0.94, -0.82, -0.6, -0.3, 0, 0.3, 0.6, 0.82, 0.94, 0.995].map((u) => { const k = Math.sqrt(1 - u * u); return { at: [x - chord * (1 - k) * 0.5, y, z + half * u], chord: chord * k, thick }; });

/** Rows of rivets round a body, at each x; not over an opening. */
function studs(m, kit, band, xs, r = 0.024) {
  const line = m._shade(1.28);
  for (const x of xs) { const ring = band.cut(x), mid = ring.reduce((s, p) => s + p[2], 0) / ring.length; ring.forEach((p, i) => { if (!band.out(x, i)) rivet(kit, p, [0, p[1], p[2] - mid], line, r); }); }
}
/** Ribs that run along a body from x0 to x1, over the points `which` of its hoops. */
function flutes(m, kit, band, x0, x1, which, r = 0.022) {
  const rings = [x0, ...band.xs.filter((x) => x < x0 - 0.02 && x > x1 + 0.02), x1].map(band.cut);          // straight between its hoops
  for (const i of which) pipe(kit, rings.map((ring) => ring[i]), r, m._shade(1.08), 4);
}
/** The back of a body, from behind a seat down to the tail: [x, half its width, top]. */
const ridge = (kit, list, base, colorOf) => painted(kit, skin(list.map(([x, w, z]) => { const h = lerp(base, z, 0.72); return [[x, w, base], [x, w * 0.95, h], [x, w * 0.55, z], [x, 0, z + 0.012], [x, -w * 0.55, z], [x, -w * 0.95, h], [x, -w, base]]; })), colorOf);
/** Where a wing meets the body: [x, how far out, how high it climbs]; `z` of the wing's top there. */
const joins = (kit, list, z, colorOf) => { for (const s of SIDES) painted(kit, skin(list.map(([x, w, h]) => [[x, s * 0.2, z + 0.3], [x, s * (w - 0.13), z + h], [x, s * w, z], [x, s * 0.2, z - 0.18]])), colorOf); };

/** An engine under a barrel that lies along x, its back at [x, y, z]: three straps with rivets, a lip in the side's colour, a radiator behind upright bars. */
function barrelNose(m, kit, [x, y, z], long, r, studsEach = 14) {
  const own = new Kit(), { mark, pale } = coats(m), c = (k) => m._shade(k), top = c(1.04), step = Math.min(0.1, long * 0.1);
  painted(own, skin([[0, 0.97], [step, 1], [long * 0.86, 1], [long - 0.04, 0.95], [long, 0.88], [long - 0.02, 0.82], [long - 0.14, 0.8]].map(([a, k]) => hoop([a, 0, r * k, r * k, r * k], 24)), { caps: [false, false], crease: 0.8 }),
    (n, p) => (Math.hypot(p[1], p[2]) < r * 0.825 ? SOOTY : p[0] > long * 0.87 ? mark : n[2] < -0.42 ? pale : top));
  own.rod(r * 0.82, r * 0.82, 0.03, SOOTY, at(long - 0.13), 24);
  const n = Math.max(2, Math.round(r / 0.13)); for (let i = -n; i <= n; i++) { const q = i / n * r * 0.72; own.box(0.05, r * 0.07, 2 * Math.sqrt((r * 0.8) ** 2 - q * q), c(1.12), at(long - 0.09, q, 0)); }
  own.rod(r * 0.26, r * 0.2, 0.2, STEEL, at(long - 0.03), 12);
  for (const u of [0.07, 0.45, 0.8]) {
    const w = Math.max(0.07, r * 0.13); painted(own, skin([-w / 2, w / 2].map((d) => hoop([long * u + d, 0, r * 1.025, r * 1.025, r * 1.025], 24)), { caps: [false, false] }), () => c(0.86));
    for (let i = 0; i < studsEach; i++) { const a = (i + 0.5) / studsEach * 2 * Math.PI; rivet(own, [long * u, r * 1.025 * Math.cos(a), r * 1.025 * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], c(1.28), 0.026); }
  }
  kit.merge(own.geometry(HULL), at(x, y, z));
}
/** One long pipe along each side of an engine. */
const exhausts = (kit, y0, x0, x1, side, z, r) => { for (const s of SIDES) pipe(kit, [[x0, y0 + s * side * 0.86, z + r], [x0 - 0.16, y0 + s * (side + r), z], [x1, y0 + s * (side + r * 1.2), z - 0.04]], r, RUST, 8); };

/** A wheel in a riveted casing; [x, y, z] is its hub. */
function spat(m, kit, [x, y, z], r, wide) {
  const k = r / 0.4, w = wide / 0.2, { coat } = coats(m), rings = [[0.62, 0.1, 0.05, 0.1, 0.08], [0.46, 0.12, 0.15, 0.31, 0.2], [0, 0.13, 0.2, 0.38, 0.26], [-0.5, 0.17, 0.17, 0.3, 0.21], [-1.0, 0.22, 0.08, 0.13, 0.08], [-1.2, 0.25, 0.02, 0.04, 0.02]];
  painted(kit, pod(rings.map(([a, b, c, d, e]) => [x + a * k, z + b * k, c * w, d * k, e * k, 0.9]), y, 16), coat(0.98)); wheel(m, kit, [x, y, z], r, wide);
  for (const s of SIDES) { kit.add(new THREE.CylinderGeometry(r * 0.3, r * 0.3, 0.03, 12), m._shade(1.12), at(x, y + s * 0.2 * w, z + 0.1 * k)); for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3; rivet(kit, [x + r * 0.22 * Math.cos(a), y + s * (0.2 * w + 0.015), z + 0.1 * k + r * 0.22 * Math.sin(a)], [0, s, 0], m._shade(1.3), 0.02); } }
}
/** A leg in a casing between two places, [x, y, z, chord]. */
const leg = (m, kit, a, b, thick = 0.2) => painted(kit, skin([a, b].map(([x, y, z, chord]) => foil({ at: [x, y, z], chord, thick }, 0, 1, true))), coats(m).coat(0.98));

/** A hole in the back to sit in: a padded edge, a small thick screen, a pad behind the head. */
function pit(m, kit, panes, [x0, x1], w, sill, floor) {
  tub(kit, [x0 + 0.02, x1 - 0.02], w * 0.92, [floor, sill], INSIDE); kit.box(0.06, w * 1.7, 0.22, '#24251f', at(x1 - 0.04, 0, sill - 0.04)); dials(kit, x1 - 0.075, [[-0.18, sill - 0.02], [0, sill - 0.02], [0.18, sill - 0.02]]);
  const ring = [[x1 + 0.02, 0, sill + 0.07], [x1 - 0.06, w * 0.8, sill + 0.05], [x1 - 0.3, w * 1.03, sill + 0.03], [x0 + 0.25, w * 1.02, sill + 0.03], [x0 + 0.02, w * 0.75, sill + 0.05], [x0 - 0.02, 0, sill + 0.08]];
  pipe(kit, [...ring, ...ring.slice(1, -1).toReversed().map(([a, b, d]) => [a, -b, d]), ring[0]], 0.045, PAD, 7);
  canopy(kit, panes, [[x1 + 0.2, [[w * 0.8, sill + 0.05], [w * 0.62, sill + 0.13], [w * 0.28, sill + 0.17]]], [x1 - 0.04, [[w * 0.86, sill + 0.05], [w * 0.7, sill + 0.38], [w * 0.32, sill + 0.5]]]], m._shade(0.85), GLASS, { r: 0.024 });
}

/** A drum of plates with a low domed lid, slits and a machine gun or two; it turns. `yaw` 0 looks ahead; the one that looks back follows its gunner. */
function turret(m, [x, y, z], r, high, { yaw = 0, guns = 2, long = 1.0 } = {}) {
  const c = (k) => m._shade(k), turn = new THREE.Group(), rise = new THREE.Group(), kit = new Kit(), gun = new Kit();
  drum(kit, r, 0, high, c(1), { belt: 0.12, straps: [Math.PI / 2, -Math.PI / 2, Math.PI] });
  kit.post(r * 0.97, r * 0.62, r * 0.24, c(1.05), at(0, 0, high + r * 0.12), 24).post(r * 0.4, r * 0.38, 0.05, c(0.9), at(-r * 0.1, 0, high + r * 0.26), 16);
  for (const s of SIDES) slit(kit, at(r * 0.75, s * r * 0.62, high * 0.62, 0, 0, s * 0.69), c(1.08), DARK, r * 0.4);
  const h = high * 0.56; rise.position.set(r * 0.5, 0, h); collar(gun, r * 0.2, r * 0.62, r * 0.24, c(1.02));
  for (const e of guns > 1 ? [1, -1] : [0]) gun.rod(0.04, 0.04, long * 0.55, DARK, at(r * 0.6 + long * 0.27, e * r * 0.1, 0), 8).rod(0.02, 0.02, long, '#2a2b28', at(r * 0.6 + long / 2, e * r * 0.1, 0), 8);
  turn.position.set(x, y, z); turn.rotation.z = yaw; turn.add(rise); m.frame.add(turn); m._mesh(kit, turn, HULL); m._mesh(gun, rise, GUN);
  if (yaw && !m.rear) { m.rear = { turn, rise }; m.size.points['rear muzzle'] = [x - r - long, y, z + h]; }
}
const instruments = (kit, x, w, z) => { kit.box(0.06, 2 * w, 0.26, '#24251f', at(x, 0, z)); dials(kit, x - 0.035, [-0.75, -0.5, -0.25, 0.25, 0.5, 0.75].map((f) => [f * w, z + 0.03])); };
const tailwheel = (kit, x, z, r = 0.12) => { kit.add(new THREE.CylinderGeometry(r, r, r * 0.8, 12), RUBBER, at(x, 0, z)); pipe(kit, [[x + 0.22, 0, z + r * 2.4], [x, 0, z]], 0.032, STEEL); };

// ---- the nine -----------------------------------------------------------------------

/** Small and light: wings that rise from the shoulders like a gull's, a pilot in the open behind them, wheels in casings. */
function lightFighter(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 7);
  const band = body(m, kit, [[1.3, 0, 0.56, 0.56, 0.6], [0.5, 0, 0.55, 0.6, 0.66, 0.92], [-0.55, 0, 0.52, 0.62, 0.68, 0.86], [-1.55, 0.02, 0.46, 0.6, 0.6, 0.9], [-3.0, 0.12, 0.3, 0.42, 0.4], [-4.5, 0.24, 0.12, 0.22, 0.16], [-4.95, 0.28, 0.04, 0.09, 0.06]], { belly: [12, 18], open: [2, 3, 2, 8], lines: [0.4, -1.75, -2.35] });
  band(-2.9, 0.4, mark); studs(m, kit, band, [0.46, -1.69, -2.29, -3.5]);
  barrelNose(m, kit, [1.25, 0, 0], 1.1, 0.58); exhausts(kit, 0, 1.35, -0.3, 0.55, -0.24, 0.055);
  pit(m, kit, panes, [-1.5, -0.58], 0.4, 0.42, -0.2); seat(kit, -1.02, 0, 0.02, 0.4); ridge(kit, [[-1.5, 0.3, 1.0], [-1.9, 0.27, 0.95], [-2.7, 0.18, 0.76], [-3.9, 0.05, 0.5]], 0.3, coat()); kit.box(0.08, 0.26, 0.2, PAD, at(-1.47, 0, 0.88));
  const Z = (y) => 0.4 + 0.36 * Math.min(1, y) - 0.02 * Math.max(0, y - 1);
  wings(m, kit, { inner: { at: [0.8, 0, 0.4], chord: 1.5, thick: 0.13 }, outer: { at: [0.7, 5.3, 0], chord: 1.55, thick: 0.1 }, bend: 1.0, drop: -0.36, rise: -0.02, flap: [1.05, 2.6], aileron: [2.65, 4.2], cut: 3.6, round: true, ribs: 0.4 });
  for (const s of SIDES) {
    strut([0.45, s * 0.5, -0.36], [0.42, s * 2.7, Z(2.7) - 0.05], 0.042); strut([-0.3, s * 0.48, -0.36], [-0.3, s * 2.7, Z(2.7) - 0.03], 0.036); strut([0.44, s * 1.6, 0.19], [0.4, s * 1.45, Z(1.45) - 0.05], 0.02);
    barrel(m, kit, [1.0, s * 0.2, 0.645], 1.32, 0.022, 0.3);
    leg(m, kit, [1.05, s * 0.42, -0.44, 0.62], [1.18, s * 1.05, -1.14, 0.46]); strut([0.1, s * 0.4, -0.56], [0.85, s * 1.02, -1.2], 0.028); spat(m, kit, [1.0, s * 1.08, -1.45], 0.38, 0.17);
    tail(m, kit, oval([-3.75, s * 0.06, 0.34], 1.25, 1.65, { s }), { kind: 'elevator', side: s }); strut([-4.2, s * 0.12, 0.1], [-4.35, s * 1.0, 0.31], 0.02); pipe(kit, [[-4.35, s * 1.0, 0.36], [-4.35, 0, 1.15]], 0.008, STEEL, 4);
  }
  tail(m, kit, oval([-3.75, 0, 0.4], 1.45, 1.3, { upright: true }), { kind: 'rudder', upright: true }); fillet(kit, [-3.0, 0.62], [-3.95, 0.95], 0.4, 0.05, coat());
  pipe(kit, [[-4.4, 0, 0.12], [-4.85, 0, -0.18]], 0.035, STEEL); kit.box(0.2, 0.07, 0.04, STEEL, at(-4.88, 0, -0.2, 0, 0.3));
  propeller(m, (k) => k.rod(0.15, 0.13, 0.16, STEEL, at(0), 12).rod(0.13, 0.05, 0.1, mark, at(0.13), 12)); kit.rod(0.07, 0.07, 0.3, STEEL, at(2.42), 8);
  m._number(m.frame, 0.46, at(-2.05, 0.43, 0.08, 0, 0, -0.12), at(-2.05, -0.43, 0.08, 0, 0, 0.12));
}

/** Long, thin and pointed, with round wings and one odd thing: the radiator in a barrel of its own under the belly. */
function fastFighter(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k);
  const band = body(m, kit, [[2.95, 0, 0.24, 0.24, 0.24], [2.4, 0, 0.35, 0.37, 0.38, 0.9], [1.4, 0, 0.42, 0.47, 0.52, 0.8], [0.2, 0, 0.46, 0.55, 0.62, 0.78], [-0.4, 0, 0.47, 0.58, 0.66, 0.78], [-1.4, 0.02, 0.43, 0.6, 0.62, 0.8], [-2.4, 0.07, 0.34, 0.5, 0.5], [-4.2, 0.2, 0.18, 0.3, 0.26], [-5.5, 0.3, 0.06, 0.12, 0.09], [-5.8, 0.32, 0.02, 0.05, 0.04]], { belly: [12, 18], open: [4, 5, 2, 8], lines: [2.4, 0.35, -1.6, -3.9] });
  band(-3.3, 0.42, mark); studs(m, kit, band, [2.3, 0.42, 0.28, -1.66, -2.6, -3.96]); flutes(m, kit, band, 2.2, 0.5, [3, 4, 5, 6, 7], 0.014);
  for (const s of SIDES) { for (let i = 0; i < 6; i++) pipe(kit, [[2.16 - i * 0.24, s * (0.34 + i * 0.013), 0.16], [2.1 - i * 0.24, s * (0.45 + i * 0.014), 0.15], [1.97 - i * 0.24, s * (0.49 + i * 0.014), 0.14]], 0.036, RUST, 6); kit.box(1.5, 0.02, 0.13, c(0.6), at(1.52, s * 0.4, 0.16, 0, 0, s * 0.055)); }
  painted(kit, skin([[0.6, -0.74, 0.35, 0.35, 0.35], [-0.3, -0.7, 0.31, 0.32, 0.31], [-1.2, -0.6, 0.18, 0.2, 0.17], [-1.8, -0.52, 0.04, 0.06, 0.04]].map((h) => hoop(h, 20))), coat(0.98)); barrelNose(m, kit, [0.5, 0, -0.74], 0.95, 0.37, 12);
  // Low heavy glass, faired into the back.
  tub(kit, [-1.38, -0.42], 0.36, [-0.24, 0.42], INSIDE); seat(kit, -0.86, 0, -0.07, 0.42); kit.box(0.05, 0.5, 0.72, '#4a4c42', at(-1.26, 0, 0.26, 0, -0.1)); instruments(kit, -0.45, 0.34, 0.38);
  canopy(kit, panes, [[0.02, [[0.41, 0.42], [0.35, 0.5], [0.17, 0.57]]], [-0.38, [[0.43, 0.43], [0.38, 0.78], [0.2, 0.96]]], [-0.86, [[0.43, 0.43], [0.39, 0.82], [0.2, 1.01]]], [-1.36, [[0.42, 0.43], [0.38, 0.81], [0.2, 0.99]]]], c(0.85), GLASS, { r: 0.034 });
  ridge(kit, [[-1.34, 0.41, 0.99], [-2.0, 0.33, 0.91], [-3.2, 0.18, 0.7], [-4.6, 0.05, 0.5]], 0.3, coat()); fillet(kit, [-3.0, 0.72], [-4.55, 1.1], 0.42, 0.06, coat()); mast(kit, [-1.7, 0, 0.93], [-1.75, 0, 1.4], [-5.2, 0, 1.6]);
  const z = (y) => -0.4 + 0.09 * y;
  wings(m, kit, { inner: { at: [0.95, 0, -0.4], chord: 2.55, thick: 0.13 }, outer: { at: [0.5, 5.2, 0], chord: 1.75, thick: 0.1 }, rise: 0.09, flap: [0.6, 2.2], aileron: [2.25, 3.55], cut: 3.0, round: true, ribs: 0.55 });
  joins(kit, [[0.95, 0.42, 0.05], [0.3, 0.6, 0.2], [-0.7, 0.6, 0.2], [-1.3, 0.48, 0.1], [-1.56, 0.42, 0.03]], -0.38, coat());
  for (const s of SIDES) {
    for (const y of [1.55, 1.8]) barrel(m, kit, [0.82 - y * 0.08, s * y, z(y) + 0.015], 0.62, 0.022);
    kit.add(new THREE.CylinderGeometry(0.36, 0.36, 0.05, 20).rotateX(Math.PI / 2), RUBBER, at(0.05, s * 0.95, z(0.95) - 0.14, s * 0.09)).add(new THREE.CylinderGeometry(0.15, 0.15, 0.03, 14).rotateX(Math.PI / 2), STEEL, at(0.05, s * 0.95, z(0.95) - 0.16, s * 0.09)); kit.box(0.3, 0.95, 0.03, c(0.8), at(0.05, s * 1.72, z(1.72) - 0.125, s * 0.09)); for (const e of [0.11, -0.11]) for (const y of [1.35, 1.7, 2.05]) rivet(kit, [0.05 + e, s * y, z(y) - 0.14], [0, 0, -1], c(1.28), 0.02);
    tail(m, kit, oval([-4.4, s * 0.05, 0.36], 1.3, 1.85, { s }), { kind: 'elevator', side: s });
  }
  tail(m, kit, oval([-4.25, 0, 0.42], 1.7, 1.3, { upright: true, sweep: 0.2 }), { kind: 'rudder', upright: true }); tailwheel(kit, -5.2, -0.02, 0.1);
  propeller(m, (k) => k.rod(0.245, 0.235, 0.2, mark, at(-0.04), 18).rod(0.235, 0.15, 0.24, mark, at(0.18), 18).rod(0.15, 0.06, 0.12, mark, at(0.36), 18).rod(0.035, 0.035, 0.2, DARK, at(0.48), 8)); m.size.points['muzzle 5'] = [3.7, 0, 0];
  m._number(m.frame, 0.46, at(-2.3, 0.395, 0.08, 0, 0, -0.085), at(-2.3, -0.395, 0.08, 0, 0, 0.085));
}

/** Two engines, each with a boom that runs back to a round fin, and between them a short body: guns in front, a man in a drum behind who sees out between the booms. */
function heavyFighter(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), N = 2.5, H = -0.1;
  const band = body(m, kit, [[3.3, -0.1, 0.14, 0.14, 0.14], [3.1, -0.1, 0.34, 0.33, 0.34, 0.9], [2.5, -0.06, 0.5, 0.48, 0.52, 0.8], [1.7, 0, 0.58, 0.6, 0.66, 0.72], [0.6, 0, 0.6, 0.62, 0.72, 0.7], [-1.2, 0, 0.6, 0.62, 0.7, 0.7], [-2.2, 0, 0.54, 0.56, 0.6, 0.75], [-3.0, 0, 0.36, 0.36, 0.38, 0.9], [-3.35, 0, 0.12, 0.14, 0.14]], { belly: [12, 18], open: [3, 4, 2, 8], lines: [2.4, 0.45, -0.8, -2.3] });
  studs(m, kit, band, [3.0, 2.34, 1.76, 0.39, -0.86, -2.36]); flutes(m, kit, band, 0.3, -0.7, [0, 1, 9, 10, 11, 19], 0.016);
  for (const s of SIDES) for (const z of [0.02, -0.24]) { kit.rod(0.075, 0.06, 0.2, c(0.8), at(3.05, s * 0.2, z), 10); barrel(m, kit, [3.0, s * 0.2, z], 0.95, 0.03, 0.4); }
  tub(kit, [0.62, 1.68], 0.5, [-0.36, 0.43], INSIDE); seat(kit, 1.16, 0, 0.04, 0.42); kit.box(0.05, 0.6, 0.9, '#4a4c42', at(0.72, 0, 0.42, 0, -0.1)); instruments(kit, 1.64, 0.4, 0.42);
  canopy(kit, panes, [[2.2, [[0.45, 0.42], [0.4, 0.48], [0.2, 0.52]]], [1.72, [[0.5, 0.45], [0.45, 0.88], [0.24, 1.06]]], [1.2, [[0.51, 0.45], [0.46, 0.93], [0.24, 1.13]]], [0.64, [[0.51, 0.45], [0.46, 0.92], [0.24, 1.11]]]], c(0.85), GLASS, { r: 0.034 });
  ridge(kit, [[0.68, 0.48, 1.11], [0.1, 0.46, 1.04], [-0.8, 0.42, 0.82]], 0.3, coat()); turret(m, [-1.55, 0, 0.5], 0.52, 0.42, { yaw: Math.PI, long: 0.85 }); mast(kit, [0.2, 0, 1.03], [0.15, 0, 1.45], [-5.8, 2.5, 1.35]);
  wings(m, kit, { inner: { at: [1.05, 0, -0.15], chord: 2.75, thick: 0.16 }, outer: { at: [0.55, 7.3, 0], chord: 1.65, thick: 0.1 }, bend: N, rise: 0.08, flap: [3.15, 4.6], aileron: [4.65, 5.9], cut: 5.3, round: true, ribs: 0.55 });
  joins(kit, [[1.1, 0.55, 0.05], [0.4, 0.74, 0.2], [-0.7, 0.76, 0.2], [-1.8, 0.56, 0.04]], -0.1, coat());
  for (const s of SIDES) {
    painted(kit, pod([[1.65, H, 0.55, 0.55, 0.55], [0.6, H, 0.52, 0.52, 0.56, 0.95], [-0.8, H + 0.04, 0.38, 0.38, 0.43], [-3.0, H + 0.16, 0.23, 0.25, 0.25], [-5.4, H + 0.33, 0.15, 0.17, 0.17], [-6.6, H + 0.4, 0.05, 0.07, 0.07], [-6.75, H + 0.41, 0.02, 0.03, 0.03]], s * N, 18), coat());
    barrelNose(m, kit, [1.6, s * N, H], 1.15, 0.57); exhausts(kit, s * N, 1.75, 0.3, 0.54, H - 0.16, 0.055);
    painted(kit, skin([-3.55, -3.95].map((x) => { const u = (x + 3.0) / -2.4, r = lerp(0.24, 0.16, u) + 0.012; return hoop([x, lerp(H + 0.16, H + 0.33, u), r, r + 0.01, r + 0.01], 18).map(([a, b, d]) => [a, b + s * N, d]); }), { caps: [false, false] }), () => mark);
    leg(m, kit, [1.3, s * N, -0.5, 1.0], [1.15, s * N, -1.05, 0.8]); spat(m, kit, [0.95, s * N, -1.36], 0.42, 0.24);
    tail(m, kit, [{ at: [-5.35, s * 0.012, 0.32], chord: 1.2, thick: 0.1 }, { at: [-5.35, s * 2.44, 0.32], chord: 1.2, thick: 0.1 }], { kind: 'elevator', side: s });
    tail(m, kit, disc([-5.2, s * N, 0.42], 1.75, 1.0), { kind: 'rudder', upright: true }); kit.add(new THREE.CylinderGeometry(0.1, 0.1, 0.09, 12), RUBBER, at(-5.1, s * N, -0.16));
  }
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.17, 0.15, 0.2, mark, at(-0.05), 14).rod(0.15, 0.06, 0.13, mark, at(0.115), 14), place);
  pipe(kit, [[0.15, 0, 1.45], [-5.8, -2.5, 1.35]], 0.008, STEEL, 4); m._number(m.frame, 0.46, at(-5.85, N + 0.075, 0.9), at(-5.85, -N - 0.075, 0.9));
}

/** The engine stands on the wing and pushes, so nothing is in the way in front: a man in a round pulpit in the bow, the pilot behind him, both in the open. */
function pulpitScout(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 7), wire = (a, b) => pipe(kit, [a, b], 0.008, STEEL, 4), E = 2.05;
  const band = body(m, kit, [[2.62, 0, 0.16, 0.12, 0.16], [2.5, 0, 0.34, 0.26, 0.34, 0.8], [2.1, 0, 0.46, 0.38, 0.48, 0.7], [1.3, 0, 0.48, 0.42, 0.54, 0.62], [0.86, 0, 0.47, 0.43, 0.55, 0.6], [-0.06, 0, 0.45, 0.45, 0.55, 0.6], [-1.2, 0.03, 0.4, 0.44, 0.5, 0.66], [-3.4, 0.2, 0.22, 0.3, 0.3], [-5.0, 0.36, 0.09, 0.16, 0.13], [-5.3, 0.38, 0.03, 0.07, 0.05]], { belly: [12, 18], open: [[2, 3, 2, 8], [4, 5, 2, 8]], lines: [1.08, -0.3, -1.4, -2.9] });
  band(-2.3, 0.38, mark); studs(m, kit, band, [2.3, 1.14, 1.02, -0.36, -1.46, -2.96]); flutes(m, kit, band, 2.3, -1.3, [0, 10, 12, 18], 0.016);
  // The pulpit: a padded ring on a rail that he can lean against.
  tub(kit, [1.34, 2.06], 0.36, [-0.24, 0.3], INSIDE); const ringAt = (z, r, thick, color) => pipe(kit, Array.from({ length: 25 }, (_, i) => { const a = i / 24 * 2 * Math.PI; return [1.7 + r * 1.02 * Math.cos(a), r * Math.sin(a), z]; }), thick, color, 7);
  ringAt(0.36, 0.45, 0.05, PAD); ringAt(0.56, 0.5, 0.02, STEEL); for (let i = 0; i < 8; i++) { const a = (i + 0.5) / 8 * 2 * Math.PI; pipe(kit, [[1.7 + 0.46 * Math.cos(a), 0.45 * Math.sin(a), 0.36], [1.7 + 0.51 * Math.cos(a), 0.5 * Math.sin(a), 0.56]], 0.014, STEEL, 5); }
  roundLamp(kit, 2.56, 0, 0.0, 0.1, c(1), c(0.7)); pit(m, kit, panes, [-0.03, 0.84], 0.38, 0.32, -0.22); seat(kit, 0.38, 0, -0.04, 0.4);
  const Z = (y) => 1.36 + 0.03 * y;
  wings(m, kit, { inner: { at: [0.2, 0, 1.36], chord: 1.85, thick: 0.12 }, outer: { at: [0.1, 6.7, 0], chord: 1.75, thick: 0.1 }, rise: 0.03, flap: [0.6, 3.0], aileron: [3.05, 5.35], cut: 4.6, round: true, ribs: 0.42 });
  for (const s of SIDES) {
    strut([-0.12, s * 0.42, 0.26], [-0.1, s * 0.62, Z(0.6) - 0.05], 0.032); strut([-1.1, s * 0.38, 0.32], [-1.15, s * 0.62, Z(0.6) - 0.02], 0.03); wire([-0.12, s * 0.42, 0.26], [-1.15, s * 0.62, Z(0.6)]);
    strut([-0.05, s * 0.45, -0.32], [-0.2, s * 3.1, Z(3.1) - 0.05], 0.036); strut([-1.05, s * 0.4, -0.3], [-1.1, s * 3.1, Z(3.1) - 0.02], 0.032);
    // Legs with a wheel each, a wire across.
    const hub = [0.35, s * 1.15, -1.5]; strut([0.95, s * 0.42, -0.4], hub, 0.036); strut([-0.4, s * 0.42, -0.42], hub, 0.03); pipe(kit, [[0.35, s * 0.46, -0.05], [0.35, s * 0.98, -1.15]], 0.045, c(0.8), 8); kit.merge(dishWheel(0.4, 0.17, c), at(0.35, s * 1.27, -1.5));
    tail(m, kit, oval([-4.1, s * 0.06, 0.46], 1.25, 1.9, { s, thick: 0.08 }), { kind: 'elevator', side: s }); strut([-4.5, s * 0.12, 0.2], [-4.7, s * 1.15, 0.44], 0.018); wire([-4.7, s * 1.15, 0.5], [-4.6, 0, 1.4]);
    strut([0.15, s * 0.1, E - 0.28], [0.0, s * 0.72, Z(0.7) + 0.1], 0.032); strut([-0.85, s * 0.1, E - 0.26], [-0.95, s * 0.72, Z(0.7) + 0.12], 0.032);
  }
  wire([0.35, 1.15, -1.5], [0.35, -1.15, -1.5]);
  painted(kit, skin([[-0.55, E, 0.36, 0.36, 0.36], [-1.05, E, 0.31, 0.31, 0.31], [-1.5, E, 0.17, 0.17, 0.17], [-1.58, E, 0.1, 0.1, 0.1]].map((h) => hoop(h, 20))), coat(1)); barrelNose(m, kit, [-0.6, 0, E], 0.98, 0.38, 12); exhausts(kit, 0, -0.1, -1.0, 0.36, E - 0.08, 0.036);
  painted(kit, skin([[-0.3, 0.13, Z(0) + 0.05, E - 0.3], [-0.3, 0.13, E - 0.3, 0]].slice(0, 1).flatMap(([x, w, a, b]) => [a, b].map((z) => foil({ at: [x + 0.45, 0, z], chord: 1.1, thick: w * 1.4 }, 0, 1, true)))), coat(0.95));
  tail(m, kit, oval([-3.95, 0, 0.5], 1.7, 1.45, { upright: true, thick: 0.07 }), { kind: 'rudder', upright: true }); pipe(kit, [[-4.7, 0, 0.24], [-5.1, 0, -0.12]], 0.032, STEEL);
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.04, 0.12, 0.2, mark, at(-0.07), 12), place); kit.rod(0.05, 0.05, 0.2, STEEL, at(-1.64, 0, E), 8);
  m._number(m.frame, 0.44, at(-0.75, 0.446, 0.02, 0, 0, -0.04), at(-0.75, -0.446, 0.02, 0, 0, 0.04));
}

/** A great barrel on four wheels, its nose a lid that swings open, the pilots in a house on its roof out of the way of the load. */
function cargoGlider(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 8), line = c(1.28);
  const band = body(m, kit, [[5.85, -0.12, 0.3, 0.3, 0.32], [5.7, -0.1, 0.62, 0.6, 0.62, 0.9], [5.25, -0.05, 1.0, 0.95, 0.95, 0.72], [4.6, 0, 1.25, 1.17, 1.1, 0.58], [3.8, 0, 1.35, 1.25, 1.15, 0.5], [3.1, 0, 1.35, 1.25, 1.15, 0.5], [1.7, 0, 1.35, 1.25, 1.15, 0.5], [-2.2, 0, 1.35, 1.25, 1.15, 0.5], [-3.6, 0.2, 1.15, 1.05, 1.0, 0.55], [-6.2, 0.62, 0.62, 0.62, 0.58, 0.7], [-8.2, 0.9, 0.24, 0.34, 0.3, 0.9], [-8.9, 1.0, 0.06, 0.1, 0.08]], { belly: [12, 18], open: [5, 6, 4, 6], lines: [3.76, -2.3, -3.7, -6.0] });
  band(-4.9, 0.55, mark); studs(m, kit, band, [4.9, 1.2, -0.5, -2.24, -2.38, -3.78, -5.6], 0.03); flutes(m, kit, band, 3.6, -2.2, [0, 1, 9, 10, 11, 12, 18, 19], 0.026);
  // The lid: straps on both sides of the joint, three hinges on the right, three clamps on the left.
  for (const x of [3.9, 3.64]) { band(x, 0.14, c(0.86)); studs(m, kit, band, [x], 0.03); }
  for (const z of [-0.62, 0.05, 0.7]) { kit.box(0.5, 0.09, 0.13, c(0.72), at(3.77, -1.36, z)).post(0.05, 0.05, 0.2, STEEL, at(3.77, -1.42, z), 8).box(0.34, 0.07, 0.07, STEEL, at(3.77, 1.38, z)).box(0.08, 0.12, 0.16, DARK, at(3.66, 1.4, z)); }
  roundLamp(kit, 5.82, 0, -0.12, 0.17, c(1), c(0.7)); kit.box(0.3, 0.1, 0.12, STEEL, at(5.72, 0, -0.62)); for (const s of SIDES) kit.rod(0.2, 0.2, 0.03, c(0.7), at(5.22, s * 1.0, 0.1, 0, 0, s * 1.05), 16).rod(0.15, 0.15, 0.036, '#3c4a4b', at(5.225, s * 1.005, 0.1, 0, 0, s * 1.05), 16);
  // The house on the roof.
  tub(kit, [1.72, 3.08], 0.72, [0.55, 1.16], INSIDE); for (const s of SIDES) seat(kit, 2.28, s * 0.36, 0.95, 0.4); instruments(kit, 3.0, 0.62, 1.16);
  canopy(kit, panes, [[3.62, [[0.72, 1.2], [0.6, 1.26], [0.3, 1.31]]], [3.1, [[0.78, 1.18], [0.72, 1.76], [0.38, 1.96]]], [2.45, [[0.79, 1.18], [0.74, 1.85], [0.39, 2.07]]], [1.72, [[0.79, 1.18], [0.74, 1.84], [0.39, 2.05]]]], c(0.88), GLASS, { r: 0.04 });
  ridge(kit, [[1.78, 0.77, 2.05], [0.8, 0.7, 1.95], [-1.0, 0.52, 1.66], [-3.4, 0.2, 1.3]], 1.0, coat());
  const Z = (y) => 1.22 + 0.04 * Math.max(0, y - 4);
  wings(m, kit, { inner: { at: [1.5, 0, 1.22], chord: 2.8, thick: 0.16 }, outer: { at: [1.0, 10.5, 0], chord: 1.75, thick: 0.11 }, bend: 4, rise: 0.04, flap: [1.6, 5.0], aileron: [5.1, 8.7], cut: 7.6, round: true, ribs: 0.6 });
  for (const s of SIDES) {
    strut([0.85, s * 1.33, -0.62], [0.95, s * 4.3, Z(4.3) - 0.06], 0.06); strut([-0.55, s * 1.33, -0.62], [-0.45, s * 4.3, Z(4.3) - 0.04], 0.05); strut([0.9, s * 2.8, 0.31], [0.92, s * 2.6, Z(2.6) - 0.08], 0.028);
    for (const x of [2.5, -1.3]) { kit.merge(dishWheel(0.5, 0.26, c), at(x, s * 1.6, -1.15)); mudguard(kit, c, s, { x, z: -1.12, r: 0.62, from: 1.3, to: 1.78, covered: true }); }
    laid(kit, [[1.55, s * 1.352, -0.62], [0.35, s * 1.352, -0.62], [0.35, s * 1.352, 0.72], [1.55, s * 1.352, 0.72]], 0.03, c(0.96), [0, s, 0], 0.18, 0.03); kit.box(0.2, 0.06, 0.04, STEEL, at(0.6, s * 1.41, 0.05)); roundDoor(kit, [-0.9, s * 1.355, 0.25], s, 0.27, c(1.02), c(0.6));
    tail(m, kit, oval([-6.6, s * 0.15, 1.12], 1.9, 3.1, { s }), { kind: 'elevator', side: s }); strut([-7.2, s * 0.35, 0.72], [-7.5, s * 1.9, 1.08], 0.034);
  }
  rivets(kit, [[3.5, 0, -1.17], [-2.2, 0, -1.17]], [0, 0, -1], line, 0.4, 0.03);
  tail(m, kit, oval([-6.1, 0, 1.15], 2.7, 2.35, { upright: true }), { kind: 'rudder', upright: true }); fillet(kit, [-4.0, 1.2], [-6.5, 1.95], 1.0, 0.09, coat()); pipe(kit, [[-7.7, 0, 0.7], [-8.2, 0, 0.32]], 0.05, STEEL);
  m._number(m.frame, 0.9, at(-3.0, 1.262, 0.25, 0, 0, -0.143), at(-3.0, -1.262, 0.25, 0, 0, 0.143));
}

/** A fat round body under ribbed sheet, a nose of glass in a heavy frame, a drum on its back and four bombs below. */
function tacticalBomber(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 7), N = 3.1, H = 0.05;
  const band = body(m, kit, [[4.3, -0.1, 0.64, 0.64, 0.64], [3.6, -0.04, 0.78, 0.8, 0.8, 0.9], [2.9, 0, 0.84, 0.9, 0.92, 0.85], [1.86, 0, 0.86, 0.95, 0.96, 0.8], [-2.4, 0, 0.84, 0.95, 0.94, 0.8], [-4.2, 0.1, 0.68, 0.82, 0.76, 0.88], [-7.2, 0.35, 0.32, 0.46, 0.4], [-9.0, 0.5, 0.1, 0.18, 0.15], [-9.3, 0.52, 0.04, 0.07, 0.06]], { belly: [12, 18], open: [2, 3, 2, 8], lines: [3.5, 1.7, -2.5, -4.3, -6.6] });
  band(-5.4, 0.55, mark); studs(m, kit, band, [4.2, 3.44, 1.62, -2.44, -2.56, -4.36, -6.66], 0.03); flutes(m, kit, band, 1.5, -2.35, [0, 1, 9, 10, 11, 12, 18, 19], 0.022); flutes(m, kit, band, -2.6, -4.9, [0, 1, 2, 8, 9, 10, 11, 19], 0.018);
  kit.rod(0.6, 0.6, 0.03, SOOTY, at(4.32, 0, -0.1), 20); const half = (r) => Array.from({ length: 7 }, (_, i) => { const a = (i / 6 - 0.5) * Math.PI; return [r * Math.cos(a), -0.1 + r * Math.sin(a)]; });
  canopy(kit, panes, [[4.3, half(0.64)], [4.78, half(0.58)], [5.14, half(0.41)], [5.32, half(0.16)]], c(0.9), GLASS, { r: 0.034 }); kit.rod(0.17, 0.15, 0.06, c(0.9), at(5.33, 0, -0.1), 14); barrel(m, kit, [5.2, 0, -0.1], 0.75, 0.024, 0.35);
  tub(kit, [1.9, 2.88], 0.66, [-0.12, 0.56], INSIDE); for (const s of SIDES) seat(kit, 2.32, s * 0.31, 0.28, 0.4); instruments(kit, 2.84, 0.56, 0.58);
  canopy(kit, panes, [[3.45, [[0.62, 0.55], [0.52, 0.66], [0.26, 0.73]]], [2.92, [[0.68, 0.57], [0.62, 1.1], [0.32, 1.28]]], [2.4, [[0.69, 0.57], [0.64, 1.18], [0.33, 1.38]]], [1.88, [[0.69, 0.57], [0.64, 1.17], [0.33, 1.36]]]], c(0.86), GLASS, { r: 0.038 });
  ridge(kit, [[1.94, 0.66, 1.36], [1.0, 0.6, 1.26], [-0.5, 0.5, 1.0]], 0.5, coat()); turret(m, [-1.45, 0, 0.82], 0.7, 0.48, { yaw: Math.PI }); mast(kit, [0.9, 0, 1.25], [0.85, 0, 1.75], [-8.0, 0, 2.6]);
  const z = (y) => 0.2 + 0.07 * Math.max(0, y - N);
  wings(m, kit, { inner: { at: [1.55, 0, 0.2], chord: 3.4, thick: 0.17 }, outer: { at: [0.75, 9.5, 0], chord: 2.0, thick: 0.1 }, bend: N, rise: 0.07, flap: [3.95, 6.0], aileron: [6.05, 7.7], cut: 6.9, round: true, ribs: 0.45 });
  joins(kit, [[1.6, 0.82, 0.05], [0.8, 1.04, 0.22], [-0.9, 1.06, 0.22], [-2.2, 0.84, 0.04]], 0.3, coat());
  for (const s of SIDES) {
    painted(kit, pod([[2.05, H, 0.68, 0.68, 0.68], [1.0, H, 0.64, 0.64, 0.7, 0.95], [-0.6, H + 0.02, 0.48, 0.44, 0.58], [-2.1, H + 0.08, 0.22, 0.2, 0.28], [-2.9, H + 0.12, 0.04, 0.05, 0.06]], s * N, 18), coat()); cowled(m, kit, [2.0, s * N, H], 1.0, 0.78, 7, coat, mark); exhausts(kit, s * N, 2.0, 0.9, 0.66, H - 0.24, 0.06);
    leg(m, kit, [1.75, s * N, -0.45, 1.5], [1.6, s * N, -1.35, 1.1], 0.2); spat(m, kit, [1.25, s * N, -1.78], 0.56, 0.3);
    tail(m, kit, oval([-6.7, s * 0.15, 0.62], 2.15, 3.6, { s }), { kind: 'elevator', side: s }); strut([-7.6, s * 0.25, 0.2], [-7.9, s * 2.0, 0.56], 0.034);
    for (const x of [0.75, -1.15]) hang(m, kit, 'bomb', [x, s * 0.34, -1.24], ([a, b, d]) => { kit.box(0.5, 0.08, 0.2, c(0.7), at(a, b, d + 0.24)); });
  }
  tail(m, kit, oval([-6.4, 0, 0.6], 3.0, 2.45, { upright: true }), { kind: 'rudder', upright: true }); fillet(kit, [-4.4, 0.86], [-6.8, 1.5], 0.6, 0.1, coat()); tailwheel(kit, -8.2, -0.1, 0.2);
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.2, 0.17, 0.24, mark, at(-0.04), 16).rod(0.17, 0.06, 0.14, mark, at(0.15), 16), place);
  m._number(m.frame, 0.7, at(-3.45, 0.785, 0.2, 0, 0, -0.09), at(-3.45, -0.785, 0.2, 0, 0, 0.09));
}

/** The largest thing that flies here: four barrels on a wing as thick as a man is long, three drums, three fins, a pair of wheels in each great boot. */
function strategicBomber(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 8);
  const band = body(m, kit, [[8.6, -0.2, 0.5, 0.5, 0.52], [8.3, -0.16, 0.82, 0.82, 0.86, 0.95], [7.3, -0.04, 1.08, 1.12, 1.18, 0.85], [6.0, 0, 1.18, 1.3, 1.35, 0.75], [4.6, 0, 1.18, 1.3, 1.35, 0.75], [-4.0, 0, 1.18, 1.3, 1.35, 0.75], [-7.5, 0.25, 0.9, 1.05, 1.0, 0.85], [-11.2, 0.6, 0.46, 0.6, 0.55], [-12.7, 0.75, 0.32, 0.36, 0.34]], { belly: [12, 18], open: [3, 4, 3, 7], lines: [7.1, 4.2, 1.8, -1.2, -4.1, -7.6, -10.0], });
  band(-8.7, 0.8, mark); studs(m, kit, band, [8.1, 7.04, 6.2, 4.14, 1.74, -1.26, -4.04, -4.16, -7.66, -10.06], 0.042); flutes(m, kit, band, 4.0, -4.0, [0, 1, 9, 10, 11, 12, 13, 17, 18, 19], 0.03); flutes(m, kit, band, -4.2, -8.2, [0, 1, 2, 8, 9, 10, 11, 19], 0.026);
  // The bow: a lamp, a row of windows for the man who aims, and a drum above him.
  roundLamp(kit, 8.58, 0, -0.2, 0.2, c(1), c(0.7)); for (const s of SIDES) for (const [x, y, a] of [[8.12, 0.86, 1.05], [7.6, 1.02, 1.32], [7.02, 1.11, 1.42]]) kit.box(0.05, 0.42, 0.36, c(0.72), at(x, s * y, 0.02, 0, 0, s * a)).box(0.056, 0.34, 0.28, '#3c4a4b', at(x + 0.005, s * (y + 0.003), 0.02, 0, 0, s * a));
  turret(m, [7.35, 0, 0.86], 0.62, 0.44, { long: 1.1 });
  tub(kit, [4.64, 5.94], 0.78, [0.6, 1.16], INSIDE); for (const s of SIDES) seat(kit, 5.26, s * 0.38, 1.0, 0.42); instruments(kit, 5.88, 0.66, 1.2);
  canopy(kit, panes, [[6.6, [[0.74, 1.12], [0.62, 1.22], [0.3, 1.28]]], [5.98, [[0.82, 1.14], [0.76, 1.78], [0.4, 2.0]]], [5.3, [[0.83, 1.14], [0.78, 1.88], [0.41, 2.12]]], [4.62, [[0.83, 1.14], [0.78, 1.87], [0.41, 2.1]]]], c(0.86), GLASS, { r: 0.05 });
  ridge(kit, [[4.7, 0.8, 2.1], [3.2, 0.74, 1.98], [0.8, 0.62, 1.7], [-1.0, 0.5, 1.42]], 0.9, coat()); turret(m, [-2.3, 0, 1.14], 0.82, 0.52, { yaw: Math.PI, long: 1.2 }); turret(m, [-12.75, 0, 0.42], 0.52, 0.52, { yaw: Math.PI, long: 1.0 }); mast(kit, [2.4, 0, 1.9], [2.3, 0, 2.7], [-10.9, 0, 3.3]);
  const z = (y) => 0.1 + 0.06 * Math.max(0, y - 1.4), front = (y) => 3.6 - 2.4 * y / 16;
  wings(m, kit, { inner: { at: [3.6, 0, 0.1], chord: 5.6, thick: 0.18 }, outer: { at: [1.2, 16, 0], chord: 2.9, thick: 0.11 }, bend: 1.4, rise: 0.06, flap: [1.6, 9.8], aileron: [9.9, 13.6], cut: 12.0, round: true, ribs: 0.8 });
  joins(kit, [[3.7, 1.14, 0.05], [2.4, 1.44, 0.3], [-0.6, 1.46, 0.3], [-3.0, 1.18, 0.05]], 0.45, coat());
  for (const s of SIDES) {
    for (const y of [4.4, 8.8]) {
      const x = front(y), h = z(y); painted(kit, pod([[x - 0.25, h, 0.72, 0.72, 0.72], [x - 1.4, h, 0.62, 0.62, 0.66], [x - 2.9, h, 0.34, 0.36, 0.4], [x - 3.8, h, 0.05, 0.06, 0.07]], s * y, 18), coat()); barrelNose(m, kit, [x - 0.3, s * y, h], 1.72, 0.76, 10); exhausts(kit, s * y, x + 0.3, x - 1.5, 0.73, h - 0.2, 0.075);
    }
    // A boot with two wheels, braced to the body.
    leg(m, kit, [3.0, s * 4.4, -0.35, 2.5], [2.75, s * 4.4, -2.1, 1.7], 0.24); for (const e of [0.3, -0.3]) spat(m, kit, [2.1, s * 4.4 + e, -2.76], 0.84, 0.36); strut([1.6, s * 1.15, -0.8], [2.1, s * 4.1, -2.0], 0.07);
    tail(m, kit, [{ at: [-10.2, s * 0.3, 1.0], chord: 2.7, thick: 0.1 }, { at: [-10.45, s * 4.55, 1.0], chord: 2.2, thick: 0.09 }], { kind: 'elevator', side: s }); tail(m, kit, disc([-10.2, s * 4.65, 1.35], 2.7, 1.55), { kind: 'rudder', upright: true }); strut([-11.0, s * 0.45, 0.4], [-11.3, s * 2.8, 0.92], 0.05);
    for (const y of [1.75, 2.45, 3.15]) hang(m, kit, 'heavy bomb', [1.5, s * y, -0.98], ([a, b, d]) => { kit.box(0.9, 0.1, 0.62, c(0.7), at(a, b, d + 0.5)); });
  }
  tail(m, kit, oval([-9.9, 0, 0.95], 3.0, 2.5, { upright: true }), { kind: 'rudder', upright: true }); fillet(kit, [-7.4, 1.25], [-10.3, 1.9], 0.9, 0.12, coat()); tailwheel(kit, -11.4, -0.35, 0.3);
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.24, 0.21, 0.26, mark, at(-0.05), 16).rod(0.21, 0.08, 0.18, mark, at(0.17), 16), place);
  m._number(m.frame, 1.1, at(-5.7, 1.09, 0.3, 0, 0, -0.08), at(-5.7, -1.09, 0.3, 0, 0, 0.08));
}

/** A thin body on three long legs, and between them a cask as big as a car: it lands, lets go of the load and leaves without it. */
function caskTransport(m, kit, panes) {
  const { mark, coat } = coats(m), c = (k) => m._shade(k), N = 3.5, H = 0.3;
  const band = body(m, kit, [[7.2, -0.1, 0.3, 0.3, 0.32], [7.02, -0.08, 0.58, 0.56, 0.6], [6.35, -0.02, 0.8, 0.8, 0.84, 0.92], [5.4, 0, 0.86, 0.92, 0.92, 0.82], [4.36, 0, 0.86, 0.95, 0.94, 0.8], [-2.6, 0, 0.84, 0.95, 0.9, 0.82], [-5.0, 0.15, 0.64, 0.78, 0.7, 0.9], [-8.0, 0.5, 0.3, 0.42, 0.36], [-9.4, 0.66, 0.06, 0.1, 0.08]], { belly: [12, 18], open: [3, 4, 2, 8], lines: [6.3, 4.2, 1.2, -2.7, -5.1, -7.2] });
  band(-6.1, 0.55, mark); studs(m, kit, band, [6.24, 4.14, 1.14, -2.64, -2.76, -5.16], 0.03); flutes(m, kit, band, 4.0, -2.5, [0, 1, 9, 10, 11, 19], 0.022); flutes(m, kit, band, -2.8, -5.6, [0, 1, 2, 8, 9, 10, 11, 19], 0.018);
  roundLamp(kit, 7.16, 0, -0.1, 0.16, c(1), c(0.7)); for (const s of SIDES) for (const x of [3.3, 2.3, -0.9, -3.4]) kit.rod(0.17, 0.17, 0.03, c(0.7), at(x, s * lerp(0.862, 0.79, x < -2.6 ? 1 : 0), 0.16, 0, 0, Math.PI / 2), 16).rod(0.13, 0.13, 0.036, '#3c4a4b', at(x, s * lerp(0.864, 0.792, x < -2.6 ? 1 : 0), 0.16, 0, 0, Math.PI / 2), 16);
  tub(kit, [4.4, 5.38], 0.66, [-0.12, 0.56], INSIDE); for (const s of SIDES) seat(kit, 4.82, s * 0.31, 0.28, 0.4); instruments(kit, 5.34, 0.56, 0.58);
  canopy(kit, panes, [[5.95, [[0.6, 0.55], [0.5, 0.66], [0.25, 0.73]]], [5.42, [[0.68, 0.57], [0.62, 1.1], [0.32, 1.28]]], [4.9, [[0.69, 0.57], [0.64, 1.18], [0.33, 1.38]]], [4.38, [[0.69, 0.57], [0.64, 1.17], [0.33, 1.36]]]], c(0.86), GLASS, { r: 0.038 });
  ridge(kit, [[4.44, 0.66, 1.36], [3.2, 0.6, 1.26], [1.2, 0.5, 0.98]], 0.5, coat()); turret(m, [-1.9, 0, 0.82], 0.68, 0.46, { yaw: Math.PI }); mast(kit, [2.6, 0, 1.2], [2.5, 0, 1.8], [-8.4, 0, 2.7]);
  wings(m, kit, { inner: { at: [2.2, 0, 0.3], chord: 3.9, thick: 0.17 }, outer: { at: [1.2, 12, 0], chord: 2.2, thick: 0.1 }, bend: N, rise: 0.06, flap: [4.4, 7.4], aileron: [7.5, 9.9], cut: 8.9, round: true, ribs: 0.55 });
  joins(kit, [[2.2, 0.82, 0.05], [1.2, 1.06, 0.24], [-0.8, 1.08, 0.24], [-2.0, 0.84, 0.04]], 0.42, coat());
  for (const s of SIDES) {
    painted(kit, pod([[2.55, H, 0.72, 0.72, 0.72], [1.4, H, 0.62, 0.62, 0.66], [-0.4, H, 0.42, 0.42, 0.48], [-2.0, H + 0.06, 0.2, 0.2, 0.24], [-2.7, H + 0.1, 0.04, 0.05, 0.06]], s * N, 18), coat()); barrelNose(m, kit, [2.5, s * N, H], 1.7, 0.76, 10); exhausts(kit, s * N, 3.1, 1.3, 0.73, H - 0.2, 0.07);
    leg(m, kit, [1.0, s * N, -0.2, 2.0], [0.5, s * N, -2.7, 1.2], 0.2); spat(m, kit, [0.0, s * N, -3.1], 0.65, 0.36); pipe(kit, [[-0.35, s * N, -2.4], [-1.3, s * N, -0.1]], 0.06, c(1.02), 8);
    tail(m, kit, oval([-7.0, s * 0.15, 0.8], 2.2, 3.9, { s }), { kind: 'elevator', side: s }); pipe(kit, [[-7.8, s * 0.3, 0.35], [-8.1, s * 2.2, 0.74]], 0.036, c(1.02), 7);
    // The claws that hold the cask stay with the plane.
    for (const x of [2.4, -1.2]) pipe(kit, [[x, s * 0.7, -0.5], [x, s * 1.24, -1.25], [x, s * 1.36, -1.85]], 0.075, c(0.76), 8);
  }
  leg(m, kit, [6.1, 0, -0.6, 1.2], [5.95, 0, -2.95, 0.85], 0.2); spat(m, kit, [5.6, 0, -3.27], 0.48, 0.28);
  hang(m, kit, 'cask', [0.6, 0, -2.12], ([x, y]) => { for (const u of [1.8, -1.8]) kit.box(0.3, 1.0, 0.2, c(0.72), at(x + u, y, -0.92)); });
  tail(m, kit, oval([-6.8, 0, 0.75], 3.0, 2.35, { upright: true }), { kind: 'rudder', upright: true }); fillet(kit, [-4.9, 0.9], [-7.1, 1.6], 0.7, 0.1, coat());
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.22, 0.19, 0.24, mark, at(-0.05), 14).rod(0.19, 0.07, 0.16, mark, at(0.15), 14), place);
  m._number(m.frame, 0.7, at(0.6, 0.868, 0.0), at(0.6, -0.868, 0.0));
}

/** A ship that flies: a riveted hull with an anchor, a bridge with upright windows, portholes and two drums; high above it a wing on a post, with an engine to each side and a float near each end. */
function flyingBoat(m, kit, panes) {
  const { mark, pale, coat } = coats(m), c = (k) => m._shade(k), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 8), N = 3.0, H = 2.5, W = 2.4, F = 9.0;
  const band = body(m, kit, [[8.0, 0.3, 0.22, 0.24, 0.3], [7.65, 0.22, 0.62, 0.5, 0.62, 0.9], [6.5, 0.08, 1.06, 0.8, 0.9, 0.78], [4.85, 0, 1.25, 1.0, 1.0, 0.7], [3.05, 0, 1.3, 1.04, 1.0, 0.68], [-2.4, 0, 1.25, 1.04, 1.0, 0.7], [-5.0, 0.3, 0.9, 0.86, 0.8, 0.8], [-8.2, 0.95, 0.42, 0.5, 0.45], [-10.0, 1.32, 0.13, 0.18, 0.16], [-10.3, 1.38, 0.04, 0.06, 0.05]], { belly: [12, 18], open: [3, 4, 3, 7], lines: [6.4, 2.7, 0.6, -1.5, -4.0, -6.0] });
  band(-6.9, 0.6, mark); studs(m, kit, band, [7.5, 6.34, 2.64, 0.54, -1.56, -4.06, -6.06], 0.034); flutes(m, kit, band, 2.5, -2.4, [1, 9], 0.026);
  // What lies in the water: a keel, a sharp edge to each side, and the step where it leaves the sea.
  const keel = (list) => painted(kit, skin(list.map(([x, w, edge, deep]) => [[x, w, edge], [x, 0, deep], [x, -w, edge], [x, -w * 0.9, edge + 0.4], [x, 0, edge + 0.5], [x, w * 0.9, edge + 0.4]]), { crease: 0.35 }), (n) => (n[2] < -0.1 ? pale : c(0.94)));
  keel([[7.75, 0.12, 0.05, -0.15], [7.1, 0.7, -0.25, -0.85], [5.6, 1.18, -0.6, -1.45], [3.4, 1.36, -0.78, -1.74], [-0.9, 1.34, -0.86, -1.8]]); keel([[-0.85, 1.22, -0.72, -1.42], [-3.2, 1.05, -0.5, -1.1], [-5.6, 0.55, 0.0, -0.45], [-7.4, 0.12, 0.5, 0.3]]);
  for (const s of SIDES) rivets(kit, [[5.6, s * 1.19, -0.5], [3.4, s * 1.37, -0.68], [-0.9, s * 1.35, -0.76]], [0, s, 0], c(1.28), 0.35, 0.03);
  turret(m, [6.35, 0, 0.74], 0.58, 0.42, { long: 1.0 }); turret(m, [-3.3, 0, 0.84], 0.7, 0.46, { yaw: Math.PI });
  // A rope fender round the bow, and a ring to tie her up by.
  pipe(kit, Array.from({ length: 17 }, (_, i) => { const a = i / 16 * 2 * Math.PI; return [7.86, 0.4 * Math.cos(a), 0.26 + (Math.sin(a) > 0 ? 0.36 : 0.44) * Math.sin(a)]; }), 0.07, PAD, 7); pipe(kit, Array.from({ length: 11 }, (_, i) => { const a = i / 10 * 2 * Math.PI; return [8.04, 0.11 * Math.cos(a), 0.2 + 0.11 * Math.sin(a)]; }), 0.025, STEEL, 5);
  // The bridge.
  tub(kit, [3.09, 4.81], 0.8, [0.3, 0.88], INSIDE); for (const s of SIDES) seat(kit, 3.86, s * 0.38, 0.7, 0.42); instruments(kit, 4.72, 0.68, 0.92);
  canopy(kit, panes, [[5.06, [[0.82, 0.8], [0.7, 0.86], [0.36, 0.9]]], [4.92, [[0.86, 0.84], [0.84, 1.56], [0.46, 1.74]]], [4.0, [[0.88, 0.85], [0.86, 1.6], [0.47, 1.8]]], [3.06, [[0.88, 0.85], [0.86, 1.6], [0.47, 1.8]]]], c(0.86), GLASS, { r: 0.046 });
  painted(kit, skin([[3.12, 0.88, 1.79], [2.5, 0.86, 1.76], [1.7, 0.7, 1.3], [1.0, 0.5, 1.0]].map(([x, w, z]) => { const h = lerp(0.7, z, 0.78); return [[x, w, 0.7], [x, w * 0.97, h], [x, w * 0.55, z], [x, -w * 0.55, z], [x, -w * 0.97, h], [x, -w, 0.7]]; })), coat());
  // The post, the wing on it, and what holds it out.
  painted(kit, skin([0.85, 1.6, W - 0.05].map((z, i) => foil({ at: [1.75 + 0.05 * i, 0, z], chord: 3.2, thick: 0.25 }, 0, 1, true))), coat(0.97)); mast(kit, [0.9, 0, W + 0.2], [0.85, 0, W + 0.95], [-8.2, 0, 2.5]);
  const Z = (y) => W + 0.045 * Math.max(0, y - N);
  wings(m, kit, { inner: { at: [2.0, 0, W], chord: 3.8, thick: 0.16 }, outer: { at: [1.1, 13, 0], chord: 2.2, thick: 0.1 }, bend: N, rise: 0.045, flap: [3.9, 7.4], aileron: [7.5, 10.8], cut: 9.7, round: true, ribs: 0.6 });
  for (const s of SIDES) {
    painted(kit, pod([[2.35, H, 0.72, 0.72, 0.72], [1.2, H, 0.62, 0.62, 0.62], [-0.7, H, 0.4, 0.42, 0.42], [-2.3, H + 0.04, 0.05, 0.06, 0.07]], s * N, 18), coat()); barrelNose(m, kit, [2.3, s * N, H], 1.66, 0.76, 10); exhausts(kit, s * N, 2.9, 1.0, 0.73, H - 0.2, 0.07);
    strut([1.1, s * 1.27, -0.3], [1.0, s * 4.6, Z(4.6) - 0.1], 0.07); strut([-1.0, s * 1.25, -0.3], [-0.9, s * 4.6, Z(4.6) - 0.08], 0.06); strut([1.05, s * 2.9, 0.9], [-0.95, s * 2.9, 0.88], 0.04);
    // A float on four struts.
    painted(kit, pod([[1.75, -0.3, 0.06, 0.08, 0.08], [1.4, -0.42, 0.3, 0.26, 0.3, 0.9], [0.2, -0.5, 0.4, 0.34, 0.44, 0.85], [-1.0, -0.44, 0.28, 0.26, 0.3, 0.9], [-1.9, -0.32, 0.04, 0.06, 0.06]], s * F, 16), coat(1.02));
    for (const [x, top] of [[0.85, 0.75], [-0.45, -0.55]]) for (const e of SIDES) strut([x, s * F + e * 0.14, -0.25], [top, s * F + e * 0.45, Z(F) - 0.08], 0.036);
    // Portholes, a door above the water with a rubbing strake under it, the anchor on the bow.
    for (const x of [2.3, 1.6, 0.35, -0.3, -2.3]) kit.rod(0.2, 0.2, 0.04, c(0.7), at(x, s * 1.275, 0.12, 0, 0, Math.PI / 2), 16).rod(0.15, 0.15, 0.05, '#3c4a4b', at(x, s * 1.278, 0.12, 0, 0, Math.PI / 2), 16);
    roundDoor(kit, [-1.62, s * 1.265, 0.1], s, 0.34, c(1.02), c(0.6));
    const bow = (x, z) => [x, s * lerp(1.09, 0.74, (x - 6.4) / 1.1), z]; pipe(kit, [bow(6.75, 0.35), bow(6.75, -0.2)], 0.035, DARK, 7); pipe(kit, [bow(6.45, -0.02), bow(6.6, -0.2), bow(6.75, -0.24), bow(6.9, -0.2), bow(7.05, -0.02)], 0.035, DARK, 7); pipe(kit, [bow(6.6, 0.3), bow(6.9, 0.3)], 0.025, DARK, 6);
    // A rail round the bow.
    pipe(kit, [[7.4, 0, 0.98], [7.2, s * 0.42, 0.98], [6.4, s * 0.86, 0.98], [5.5, s * 0.98, 1.05]], 0.016, STEEL, 5); for (const [x, y] of [[7.2, 0.42], [6.4, 0.86], [5.5, 0.98]]) pipe(kit, [[x, s * y, 0.98], [x, s * y, 0.5]], 0.014, STEEL, 5);
    tail(m, kit, [{ at: [-7.9, s * 0.1, 2.35], chord: 2.1, thick: 0.1 }, { at: [-8.05, s * 3.0, 2.35], chord: 1.8, thick: 0.09 }], { kind: 'elevator', side: s }); tail(m, kit, disc([-7.75, s * 3.08, 2.55], 2.3, 1.3), { kind: 'rudder', upright: true }); strut([-8.6, s * 0.3, 1.25], [-8.9, s * 1.9, 2.28], 0.045);
    for (const y of [5.5, 6.5]) hang(m, kit, 'bomb', [0.45, s * y, Z(y) - 0.66], ([a, b, d]) => { kit.box(0.5, 0.08, 0.34, c(0.7), at(a, b, d + 0.28)); });
  }
  painted(kit, skin([1.3, 1.8, 2.34].map((z, i) => foil({ at: [-7.7 - 0.08 * i, 0, z], chord: 2.4 - 0.15 * i, thick: 0.16 }, 0, 1, true))), coat(0.98));
  for (const place of m.size.props) propeller(m, (k) => k.rod(0.22, 0.19, 0.24, mark, at(-0.05), 14).rod(0.19, 0.07, 0.16, mark, at(0.15), 14), place);
  m._number(m.frame, 0.85, at(-3.75, 1.072, 0.28, 0, 0, -0.134), at(-3.75, -1.072, 0.28, 0, 0, 0.134));
}

/** What only these planes carry, as in STORES of planes.js: a cask on runners, with hoops round it, a double door behind and small round windows. Its paint is its own, whoever brings it. */
export const LOADS2 = {
  cask(kit) {
    const wood = new THREE.Color('#77734f'), dark = '#55523a', R = 1.24;
    painted(kit, skin([[3.3, 0.5], [3.18, 0.78], [2.8, 0.96], [2.2, 1], [-2.6, 1], [-3.1, 0.97], [-3.2, 0.9]].map(([x, k]) => hoop([x, 0, R * k, R * k, R * k], 24)), { crease: 0.5 }), () => wood);
    for (const x of [2.3, 0.75, -0.8, -2.4]) {
      painted(kit, skin([x - 0.09, x + 0.09].map((q) => hoop([q, 0, R * 1.025, R * 1.025, R * 1.025], 24)), { caps: [false, false] }), () => dark);
      for (let i = 0; i < 12; i++) { const a = (i + 0.5) / 12 * 2 * Math.PI; rivet(kit, [x, R * 1.025 * Math.cos(a), R * 1.025 * Math.sin(a)], [0, Math.cos(a), Math.sin(a)], '#8f8b66', 0.03); }
    }
    for (const s of SIDES) {
      kit.box(0.05, 0.86, 1.7, '#807c58', at(-3.22, s * 0.45, 0)).box(0.06, 0.12, 0.3, STEEL, at(-3.26, s * 0.1, 0)); for (const z of [-0.55, 0.55]) kit.box(0.06, 0.4, 0.09, dark, at(-3.26, s * 0.68, z));
      pipe(kit, [[2.9, s * 0.72, -1.2], [2.5, s * 0.72, -1.5], [-2.7, s * 0.72, -1.5]], 0.07, STEEL, 7); for (const x of [2.1, 0, -2.3]) kit.box(0.14, 0.1, 0.55, dark, at(x, s * 0.72, -1.24));
      for (const x of [1.25, 0, -1.3]) kit.rod(0.17, 0.17, 0.04, dark, at(x, s * R * 0.97, 0.3, 0, 0, Math.PI / 2), 14).rod(0.12, 0.12, 0.06, '#3c4a4b', at(x, s * R * 0.975, 0.3, 0, 0, Math.PI / 2), 14);
    }
  },
};

export const BODIES2 = { cask_transport: caskTransport, flying_boat: flyingBoat,  light_fighter: lightFighter, fast_fighter: fastFighter, heavy_fighter: heavyFighter, pulpit_scout: pulpitScout, cargo_glider: cargoGlider, tactical_bomber: tacticalBomber, strategic_bomber: strategicBomber };
