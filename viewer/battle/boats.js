// The boats of the first faction: an armoured gunboat, a torpedo boat and a landing craft (BOATS). fleet.js shows those of a battle.
//
//   const b = new Boat3D('armoured_gunboat', color, { id: 'a1', version: 'two turrets' });   scene.add(b.root);   b.update(pose, state);
//
// Metres; x forward, y left, z up. The origin is amidships ON THE WATER LINE: z = 0 is the level of the water, the keel is at -draught.
// Everything that is shown follows from the last update alone, so a replay may run backwards.
//
// pose:   pos [x, y, z of the water], rot [w, x, y, z]
//         steer     the rudders, radians, positive to turn left           prop   the angle of the screws, radians
//         turrets   one {turn, rise, back} for each of `mounts`: turn in radians from the bow, positive to the left (at rest a mount points
//                   where `size.mounts[i].face` says), rise in radians, back how far the gun has recoiled, in metres
//         ramp      0 shut to 1 down on the beach (landing craft)         wind   where the flag blows to, radians from the bow (astern if left out)
// state:  list      how far it leans, radians, positive to the right      trim   positive with the bow down         low   metres it lies deeper than it should
//         stores    how many torpedoes are left, or a list of yes and no; the first to go is the one on the left
//         holes     0 to 1: how many of its holes are shown               burn   0 to 1: black and burnt out from 0.8
//         crew      false: nobody on deck                                 flag   false: struck                      wear   0 to 1
//
// With `turrets: [{ turret, gun, armour }]`, parts as in a machine's spec in a battle's files, the gunboat takes other tank turrets and guns than its own.
// b.mounts[i] has turret, gun and barrel, groups that turn as on a tank; b.at(name) is a named point in the world: 'bow', 'stern', 'bridge', 'engine',
// 'exhaust left', 'exhaust right', 'screw left', 'screw right', 'magazine', 'store 1'..., 'muzzle 1'... Smoke, fire and wash start there.
// The landing craft has `size.hold` {from, to, wide, floor}, what fits between its walls, and `size.places` for ten men [x, y, z, way they face].

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, RUBBER, STEEL, WOOD, mantlet, openTurret, tankTurret } from './tanks.js';
import { CANVAS, GLASS, RUST, SOOTY, pipe, prism, slab } from './coachwork.js';
import { HULL, grime, numberColor, weatheredMaterial } from './weather.js';
import { crewGeometry } from './crew.js';
import { gunBarrel } from './guns.js';
import { gun as flakGun } from './flak.js';
import { Machine3D } from './machines.js';
import { noise } from './replay.js';
import { Drawn3D } from './drawn.js';
import { SKY_GUNS } from './skyguns.js';
import { hinged, holesIn, levelled, painted, skin } from './skin.js';

const RAD = Math.PI / 180, UNDER = '#4b352c', DECK = '#5f625c', ROPE = '#8b7b58', BARE = '#8d8c84', BRASS = '#a5874a', FLOOR = '#6b5d43', ACROSS = Math.PI / 2;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** Tank parts for the gunboat if the battle names none: the numbers of battle.json, angles in radians as in a spec. */
export const MEDIUM = {
  turret: { ring: 2, length: 2.2, width: 1.9, height: 0.75, open: false, elevation: [-8 * RAD, 20 * RAD], slope: { front: 15 * RAD, side: 15 * RAD, rear: 10 * RAD }, inside: { gunner: [0.2, 0.55], commander: [-0.45, 0.5], loader: [-0.1, -0.5] } },
  gun: { calibre: 75, length: 1.8, pen: 56 }, armour: { turret: { front: 40, side: 25, rear: 25, top: 15 } },
};

/** Length, width, height above the water without mast; `mounts`: where guns stand, x, deck height, which way they point at rest, and how far they may turn from there. */
export const BOATS = {
  armoured_gunboat: {
    name: 'Armoured gunboat', versions: ['two turrets', 'one turret'], length: 23, width: 4.2, height: 3.5, side: 1.0, draught: 0.8,
    mounts: [{ what: 'tank', x: 5.0, z: 1.0, face: 0, arc: 2.45 }, { what: 'tank', x: -6.2, z: 1.0, face: Math.PI, arc: 2.3 }],
    as: { 'one turret': { mounts: [{ what: 'tank', x: 5.0, z: 1.0, face: 0, arc: 2.45 }, { what: 'flak', x: -6.4, z: 1.0, face: Math.PI, arc: Math.PI }] } },
    seats: [{ who: 'commander', x: 1.75, y: 0, z: 2.48, pose: 'look', dress: 'tank commander' }],
    points: { bow: [11.4, 0, 0], stern: [-11.5, 0, 0], bridge: [1.8, 0, 2.6], engine: [-2.6, 0, 1.9], magazine: [5.0, 0, 0.6], 'exhaust left': [-3.4, 1.55, 1.5], 'exhaust right': [-3.4, -1.55, 1.5], 'screw left': [-10.5, 0.95, -0.5], 'screw right': [-10.5, -0.95, -0.5] },
  },
  torpedo_boat: {
    name: 'Torpedo boat', versions: ['standard'], length: 20, width: 5.0, height: 3.2, side: 1.2, draught: 1.2,
    mounts: [{ what: 'flak', x: -6.9, z: 1.06, face: Math.PI, arc: Math.PI }],
    seats: [{ who: 'helmsman', x: 0.35, y: 0.4, z: 1.45, pose: 'lay', dress: 'gunner' }, { who: 'commander', x: 0.15, y: -0.42, z: 1.45, pose: 'look', dress: 'tank commander' }],
    points: { bow: [9.8, 0, 0], stern: [-10, 0, 0], bridge: [0.3, 0, 2.4], engine: [-3.6, 0, 1.6], magazine: [-1.0, 0, 0.5], 'exhaust left': [-10.05, 1.3, 0.4], 'exhaust right': [-10.05, -1.3, 0.4], 'screw left': [-9.2, 1.1, -0.9], 'screw right': [-9.2, -1.1, -0.9] },
  },
  landing_craft: {
    name: 'Landing craft', versions: ['empty', 'squad', 'car'], length: 13, width: 3.6, height: 2.35, side: 1.2, draught: 0.7, mounts: [],
    seats: [{ who: 'coxswain', x: -3.65, y: 0.78, z: 1.17, pose: 'lay', dress: 'gunner' }],
    hold: { from: -2.65, to: 5.6, wide: 2.7, floor: 0.12 },
    places: Array.from({ length: 10 }, (_, i) => [4.6 - Math.floor(i / 2) * 1.35, i % 2 ? -0.62 : 0.62, 0.13, 0]),
    points: { bow: [5.7, 0, 0], stern: [-6.5, 0, 0], bridge: [-3.6, 0.8, 1.9], engine: [-4.6, -0.3, 1.5], magazine: [-4.6, 0, 0.4], 'exhaust left': [-6.55, 1.0, 0.5], 'exhaust right': [-6.55, -1.0, 0.5], 'screw left': [-6.1, 0.6, -0.42], 'screw right': [-6.1, -0.6, -0.42] },
  },
};
/** A boat's sizes in one of its versions. */
export const boatOf = (kind, version) => ({ ...BOATS[kind], ...BOATS[kind].as?.[version] });

// ---- shared by all --------------------------------------------------------------------

/** Cross-sections from the stern to the bow: x, depth of the keel, half width and height of the chine, half width and height of the side at the deck. */
const LINES = {
  armoured_gunboat: [[-11.46, -0.18, 1.7, -0.12, 1.92, 1.0], [-9.4, -0.28, 1.86, -0.22, 2.03, 1.0], [-7.2, -0.8, 1.9, -0.55, 2.06, 1.0], [4.6, -0.8, 1.9, -0.55, 2.06, 1.0], [7.6, -0.8, 1.6, -0.5, 1.9, 1.06], [9.6, -0.72, 0.95, -0.36, 1.32, 1.18], [10.9, -0.5, 0.32, -0.16, 0.62, 1.3], [11.46, 0.0, 0.03, 0.2, 0.07, 1.36]],
  torpedo_boat: [[-9.96, -0.55, 2.05, -0.3, 2.28, 1.0], [-4, -0.82, 2.15, -0.28, 2.44, 1.1], [1.5, -0.95, 1.98, -0.16, 2.44, 1.28], [5, -0.98, 1.42, 0.1, 2.2, 1.5], [7.4, -0.86, 0.82, 0.4, 1.66, 1.7], [9.1, -0.4, 0.28, 0.75, 0.84, 1.88], [9.95, 0.85, 0.03, 1.3, 0.09, 1.98]],
  landing_craft: [[-6.42, -0.24, 1.6, -0.2, 1.74, 1.15], [-5.3, -0.34, 1.64, -0.3, 1.76, 1.15], [-4.2, -0.7, 1.66, -0.6, 1.76, 1.15], [-2.7, -0.7, 1.66, -0.6, 1.76, 1.15], [2.6, -0.7, 1.66, -0.6, 1.76, 1.24], [4.6, -0.42, 1.6, -0.36, 1.76, 1.46], [5.7, -0.04, 1.52, 0.0, 1.74, 1.62]],
};
/** What LINES say at any x: the half width at the deck, and the deck's height. */
function deckAt(kind, x) {
  const L = LINES[kind], k = clamp(L.findIndex((s) => s[0] > x), 1, L.length - 1), a = L[k - 1], b = L[k], u = clamp((x - a[0]) / (b[0] - a[0]), 0, 1);
  return [a[4] + (b[4] - a[4]) * u, a[5] + (b[5] - a[5]) * u];
}

/** The hull: paint above, a dark bottom below the water with a line where they meet, a rail along the deck. `open`: from which section on it has no deck. */
function hull(m, kit, { open = 99, rail = 0.05, caps = [true, true], deck = DECK } = {}) {
  const L = LINES[m.kind], c = (k) => m._shade(k), side = c(0.96), rings = L.map(([x, keel, cw, cz, w, z]) => {
    const half = [[w, z], [w + (cw - w) * 0.5 - (w - cw) * 0.06, z + (cz - z) * 0.5], [cw, cz], [cw * 0.5, (cz + keel) / 2 - 0.02]];
    return [...half.map(([y, h]) => [x, y, h]), [x, 0, keel], ...half.toReversed().map(([y, h]) => [x, -y, h])];
  });
  const LOW = 0.07, n = rings[0].length, solid = skin(rings, { crease: 0.32, caps, skip: (k, i) => i === n - 1 && k >= open });
  painted(kit, levelled(levelled(solid, LOW), LOW + 0.07), (q, p) => (q[2] > 0.85 && p[2] > 0.3 ? deck : p[2] < LOW ? UNDER : p[2] < LOW + 0.07 ? '#2b2b28' : side));
  for (const s of [1, -1]) pipe(kit, L.map(([x, , , , w, z]) => [x, s * (w - 0.01), z - 0.03]), rail, c(0.7), 6);
  pipe(kit, [[L[0][0], -L[0][4], L[0][5] - 0.03], [L[0][0], L[0][4], L[0][5] - 0.03]], rail, c(0.7), 6);
  return new THREE.Mesh(solid, new THREE.MeshBasicMaterial());
}

/** A house on a deck, half width `w` at its foot; front, back and sides lean in by so much at the top; `nose` takes off its front corners. */
function house(kit, [x0, x1], w, [z0, z1], [front, back, side], wall, roof, nose = 0) {
  const ring = (z, k) => { const a = x1 - front * k, b = x0 + back * k, h = w - side * k; return [[b, -h, z], [a - nose, -h, z], [a, -h + nose * 0.9, z], [a, h - nose * 0.9, z], [a - nose, h, z], [b, h, z]]; };
  painted(kit, skin([ring(z0, 0), ring(z1, 1)], { crease: 0.05, caps: [false, true] }), (n) => (n[2] > 0.9 ? roof : wall));
}

/** Posts with two ropes between them along both sides of a deck, from x to x. */
function rails(m, kit, from, to, high = 0.62, inset = 0.08) {
  const n = Math.max(1, Math.round(Math.abs(to - from) / 1.5));
  for (const s of [1, -1]) {
    const feet = Array.from({ length: n + 1 }, (_, i) => { const x = from + (to - from) * i / n, [w, z] = deckAt(m.kind, x); return [x, s * (w - inset), z]; });
    for (const [x, y, z] of feet) kit.post(0.014, 0.018, high, m._shade(0.75), at(x, y, z + high / 2), 5);
    for (const k of [0.55, 0.98]) pipe(kit, feet.map(([x, y, z]) => [x, y, z + high * k]), 0.008, '#5b5a52', 3);
  }
}
function bollard(kit, x, y, z) {
  kit.box(0.34, 0.13, 0.03, DARK, at(x, y, z + 0.015));
  for (const e of [1, -1]) kit.post(0.045, 0.045, 0.17, DARK, at(x + e * 0.1, y, z + 0.1), 8).post(0.06, 0.06, 0.025, STEEL, at(x + e * 0.1, y, z + 0.19), 8);
}
function anchor(kit, place) {
  const p = (x, y, z, turn = 0) => place.clone().multiply(at(x, y, z, 0, 0, turn));
  kit.box(0.72, 0.05, 0.05, STEEL, p(0, 0, 0)).box(0.07, 0.46, 0.05, STEEL, p(-0.34, 0, 0)).add(new THREE.TorusGeometry(0.06, 0.014, 5, 10), STEEL, p(0.4, 0, 0));
  for (const s of [1, -1]) kit.box(0.3, 0.1, 0.03, STEEL, p(-0.2, s * 0.2, 0.03, s * 0.25));
}
function coil(kit, x, y, z, r = 0.2) { for (let i = 0; i < 3; i++) kit.add(new THREE.TorusGeometry(r - i * 0.015, 0.024, 5, 14), ROPE, at(x, y, z + 0.024 + i * 0.045)); }
function lifebuoy(m, kit, x, y, z) {
  kit.add(new THREE.TorusGeometry(0.26, 0.06, 7, 18).rotateX(ACROSS), '#c9c4b2', at(x, y, z));
  for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + 0.78; kit.box(0.09, 0.135, 0.135, m.mark, at(x + 0.26 * Math.cos(a), y, z + 0.26 * Math.sin(a), 0, -a)); }
}
function grating(kit, x, y, z, long, wide, n = 7) {
  kit.box(long, wide, 0.03, '#1b1b19', at(x, y, z + 0.015));
  for (let i = 0; i < n; i++) kit.box(0.025, wide, 0.045, STEEL, at(x - long / 2 + (i + 0.5) * long / n, y, z + 0.02));
  for (const s of [1, -1]) kit.box(long + 0.04, 0.04, 0.055, STEEL, at(x, y + s * wide / 2, z + 0.022));
}
function hatch(m, kit, x, y, z, long = 0.62, wide = 0.62) {
  kit.box(long, wide, 0.12, m._shade(0.85), at(x, y, z + 0.06)).handled(() => kit.box(long + 0.05, wide + 0.05, 0.035, m._shade(1.08), at(x, y, z + 0.135)));
  kit.box(0.05, 0.2, 0.05, DARK, at(x + long * 0.3, y, z + 0.17));
}
function porthole(m, kit, x, y, z) { kit.rod(0.12, 0.12, 0.03, m._shade(0.7), at(x, y, z, 0, 0, ACROSS), 14).rod(0.085, 0.085, 0.045, GLASS, at(x, y, z, 0, 0, ACROSS), 14); }
function searchlight(m, kit, x, y, z, r = 0.2) {
  kit.post(0.05, 0.07, 0.22, m._shade(0.8), at(x, y, z + 0.11), 8).box(0.06, 2 * r + 0.1, 0.05, m._shade(0.8), at(x, y, z + 0.22));
  for (const s of [1, -1]) kit.box(0.05, 0.03, r + 0.06, m._shade(0.8), at(x, y + s * (r + 0.03), z + 0.22 + r / 2));
  kit.rod(r, r * 0.8, 0.26, m._shade(0.92), at(x, y, z + 0.26 + r), 14).rod(r * 0.88, r * 0.88, 0.012, GLASS, at(x + 0.135, y, z + 0.26 + r), 14);
}
function exhaust(kit, x, y, z, r = 0.075) { kit.rod(r, r, 0.16, STEEL, at(x, y, z), 12).rod(r * 0.8, r * 0.8, 0.012, SOOTY, at(x - 0.081, y, z), 12); }
/** A wheel to steer by, its rim facing the man behind it. */
function helm(kit, x, y, z, r, lean = 0) {
  const place = at(x, y, z, 0, lean); kit.add(new THREE.TorusGeometry(r, 0.016, 6, 18).rotateY(Math.PI / 2), WOOD, place);
  for (let i = 0; i < 3; i++) kit.box(0.014, 2 * r, 0.02, WOOD, place.clone().multiply(at(0, 0, 0, i * Math.PI / 3)));
  kit.rod(0.025, 0.025, 0.18, STEEL, place.clone().multiply(at(0.09)), 7);
}

/** Two screws on shafts, and a rudder behind each, in groups that turn. `z` is how deep the shafts are; the rudders hang from `top` to `deep`. */
function drive(m, kit, [x, y, z], r, [rx, top, deep, long], from) {
  m.screws = []; m.rudders = [];
  for (const s of [1, -1]) {
    pipe(kit, [[from[0], s * y * 0.9, from[1]], [x + 0.08, s * y, z]], 0.035, STEEL, 7);
    kit.rod(0.06, 0.05, 0.16, STEEL, at(x + 0.16, s * y, z), 8).box(0.07, 0.04, top - z + 0.12, STEEL, at(x + 0.16, s * y, (z + top + 0.12) / 2));
    const k = new Kit(), g = new THREE.Group(); g.position.set(x, s * y, z);
    k.rod(0.055, 0.03, 0.14, '#94793f', at(), 10);
    for (let i = 0; i < 3; i++) k.box(0.02, r * 0.62, r * 0.7, BRASS, at(0, 0, 0, i * 2 * Math.PI / 3).multiply(at(0, 0, r * 0.6, 0, 0, s * 0.55)));
    m._mesh(k, g, HULL); m.frame.add(g); m.screws.push({ group: g, side: s });
    m.rudders.push(hinged(m, m.frame, [rx, s * y, top], [0, 0, 1], HULL, (q) => q.box(long, 0.045, top - deep, UNDER, at(rx - long * 0.32, s * y, (top + deep) / 2)).post(0.03, 0.03, 0.24, STEEL, at(rx, s * y, top + 0.04), 7)));
  }
}

/** Plain cloth in the side's colour with a pale edge at the mast: a group that turns with the wind. */
function flagAt(m, [x, y, z], long) {
  const g = new THREE.PlaneGeometry(long, long * 0.62, 12, 4), p = g.attributes.position, high = long * 0.62;
  for (let i = 0; i < p.count; i++) {
    const u = p.getX(i) / long + 0.5, v = p.getY(i);
    p.setXYZ(i, u * long * 0.97 + 0.03, Math.sin(u * 7.5 + v * 1.2) * 0.09 * long * u, v - high / 2 - u * u * 0.1 * long);
  }
  const flat = g.toNonIndexed(), q = flat.attributes.position, color = new Float32Array(q.count * 3), pale = new THREE.Color('#d8cfae'), own = new THREE.Color(m.side);
  for (let i = 0; i < q.count; i++) { const k = i - i % 3; (q.getX(k) + q.getX(k + 1) + q.getX(k + 2) < long * 0.25 + 0.09 ? pale : own).toArray(color, i * 3); }
  flat.setAttribute('color', new THREE.BufferAttribute(color, 3)); flat.computeVertexNormals();
  const mesh = new THREE.Mesh(flat, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, side: THREE.DoubleSide })); mesh.castShadow = true; mesh.name = 'flag';
  m.flag = new THREE.Group(); m.flag.position.set(x, y, z); m.flag.add(mesh); m.frame.add(m.flag);
}
/** A mast with a yard, an aerial from its top to the bow, clear of the gun behind it, and the flag. */
function mast(m, kit, x, z0, z1, { yard = 0, back = null, flag = 1.0 } = {}) {
  const cross = z0 + (z1 - z0) * 0.72;
  kit.part('aerial'); kit.post(0.03, 0.055, z1 - z0, m._shade(0.8), at(x, 0, (z0 + z1) / 2), 8);
  if (yard) { kit.box(0.04, yard, 0.04, m._shade(0.75), at(x, 0, cross)); for (const s of [1, -1]) pipe(kit, [[x, s * yard * 0.48, cross], [x - 0.25, s * yard * 0.5, z0]], 0.006, DARK, 3); }
  if (back) pipe(kit, [[x, 0, z1 - 0.03], back], 0.006, DARK, 3);
  kit.part();
  flagAt(m, [x, 0, z1 - 0.08], flag);
}

/** The boat's number on both sides, lying on the hull as it is at x and z. */
function numbered(m, body, x, z, size) {
  const [hit] = new THREE.Raycaster(new THREE.Vector3(x, 9, z), new THREE.Vector3(0, -1, 0)).intersectObject(body, false);
  if (!hit) return;
  const { normal: n } = hit.face, y = hit.point.y, lean = Math.atan2(n.z, Math.hypot(n.x, n.y)), turn = -Math.atan2(n.x, n.y);
  m._number(m.frame, size, at(x, y, z, 0, 0, turn).multiply(at(0, 0, 0, lean)), at(x, -y, z, 0, 0, -turn).multiply(at(0, 0, 0, -lean)));
}

// ---- guns -----------------------------------------------------------------------------

/** What the drawings of guns need to know of who carries them: paint, number, and groups and grime of their own. */
function carrier(boat, more) {
  const m = Object.create(Machine3D.prototype);
  Object.assign(m, { unit: boat.unit, side: boat.side, paint: boat.paint, numbers: boat.numbers, riders: [], marks: [], crew: new Map(), turret: new THREE.Group(), gun: new THREE.Group(), barrel: new THREE.Group(), grime: grime() }, more);
  for (const spot of [...m.grime.uScar.value, ...m.grime.uOpen.value, m.grime.uLid.value]) spot.w = 0;
  m.grime.uSeed.value = boat.grime.uSeed.value + 7; m.grime.uFloor.value = -50; m.material = weatheredMaterial(m.grime);
  m.gun.add(m.barrel); m.turret.add(m.gun); boat.frame.add(m.turret);
  return m;
}
/** A tank's own turret on a low ring. */
function tankMount(boat, kit, { x, z }, { turret, gun, armour }) {
  const half = [turret.length / 2, turret.width / 2, turret.height / 2], ring = 0.2, r = half[1] * 0.98;
  const m = carrier(boat, { spec: { turret, gun, armour, hull: { fixed: false } }, turretHalf: half, turretAt: [x, 0, z + ring + half[2]] });
  if (turret.open) openTurret(m); else tankTurret(m);
  mantlet(m); gunBarrel(m); if (turret.open) m._crew();
  m.turret.position.set(...m.turretAt); m.gun.position.x = half[0]; m.long = half[0] + gun.length; [m.low, m.high] = turret.elevation;
  kit.post(r, r + 0.05, ring, m._shade(0.85), at(x, 0, z + ring / 2 - 0.03), 24);
  for (let i = 0; i < 16; i++) { const a = (i + 0.5) * Math.PI / 8; kit.box(0.05, 0.05, 0.05, DARK, at(x + (r + 0.045) * Math.cos(a), (r + 0.045) * Math.sin(a), z + 0.05, 0, 0, a)); }
  return m;
}
/** The light anti-aircraft gun, with its three men. */
function flakMount(boat, kit, { x, z }, empty) {
  const size = SKY_GUNS.flak_gun.size, high = size.gun.at[2] - 0.2, m = carrier(boat, { size });
  flakGun(m, 0.2); m.turret.position.set(x, 0, z + 0.05 + high); m.gun.position.x = size.gun.out; m.long = size.gun.out + size.gun.length; [m.low, m.high] = size.gun.elevation.map((a) => a * RAD);
  kit.post(1.0, 1.0, 0.09, m._shade(0.8), at(x, 0, z + 0.005), 28);
  for (const { who, x: sx, y, z: sz, pose, dress, turn = 0 } of empty ? [] : size.seats) {
    const man = new THREE.Mesh(crewGeometry(boat.side, pose, dress, size.gun.shell), m.material); man.position.set(sx, y, sz - size.gun.at[2]); man.rotation.z = turn; man.castShadow = true; man.name = 'man';
    m.turret.add(man); m.crew.set(who, man);
  }
  return m;
}

// ---- the three ------------------------------------------------------------------------

/** Low, long and flat: tank turrets at the ends, a plated house between them with an armoured tower. */
function gunboat(m, kit) {
  const c = (k) => m._shade(k), D = 1.0, body = hull(m, kit);
  // Plates bolted over the engines and the magazine.
  for (const s of [1, -1]) {
    slab(kit, [[-5.4, s * 2.0, 0.24], [3.6, s * 2.0, 0.24], [3.6, s * 2.065, 0.86], [-5.4, s * 2.065, 0.86]], 0.03, c(1.08), [0, s, 0]);
    for (let i = 0; i < 5; i++) kit.box(0.05, 0.025, 0.62, c(0.72), at(-5.4 + i * 2.25, s * 2.045, 0.55, s * 0.1));
  }
  // The house, and the tower on it with slits to look through.
  house(kit, [-4.2, 3.0], 1.42, [D - 0.02, 1.98], [0.42, 0.2, 0.2], c(1), c(1.12), 0.35);
  house(kit, [0.75, 2.62], 0.92, [1.96, 3.12], [0.36, 0.14, 0.16], c(1.02), c(1.14), 0.28);
  const slit = (x, y, z, turn, wide) => { const p = at(x, y, z, 0, 0, turn); kit.box(0.06, wide + 0.1, 0.17, c(0.9), p).box(0.075, wide, 0.05, SOOTY, p).box(0.12, wide + 0.12, 0.025, c(1.2), at(x, y, z + 0.1, 0, 0, turn)); };
  for (const s of [1, -1]) { slit(2.37, s * 0.28, 2.8, 0, 0.32); slit(1.75, s * 0.805, 2.8, s * ACROSS, 0.3); slit(1.15, s * 0.805, 2.8, s * ACROSS, 0.24); }
  kit.add(new THREE.CylinderGeometry(0.36, 0.38, 0.12, 18, 1, true).rotateX(Math.PI / 2), c(0.85), at(1.75, 0, 3.17)).add(new THREE.RingGeometry(0.29, 0.36, 18), c(1.1), at(1.75, 0, 3.23)).add(new THREE.CircleGeometry(0.3, 18), '#121211', at(1.75, 0, 3.135));
  kit.post(0.34, 0.34, 0.04, c(1.05), at(1.33, 0, 3.4, 0, -1.35), 16);
  // On the house: gratings over the engines, a searchlight, a raft; exhausts out of both sides.
  for (const s of [1, -1]) grating(kit, -1.0, s * 0.45, 1.98, 0.9, 0.6);
  hatch(m, kit, -3.4, 0.5, 1.98); searchlight(m, kit, 0.32, -0.62, 1.98);
  kit.add(new THREE.TorusGeometry(0.42, 0.1, 7, 18).scale(1.7, 1, 1), CANVAS, at(-2.55, -0.45, 2.08)); for (let i = 0; i < 5; i++) kit.box(0.05, 0.75, 0.025, WOOD, at(-2.95 + i * 0.2, -0.45, 2.06));
  for (const s of [1, -1]) {
    pipe(kit, [[-3.0, s * 1.2, 1.5], [-3.0, s * 1.48, 1.5], [-3.35, s * 1.55, 1.5]], 0.075, RUST, 9); lifebuoy(m, kit, -0.2, s * 1.38, 1.45); porthole(m, kit, 1.45, s * 1.335, 1.45);
    pipe(kit, [[2.2, s * 1.35, 1.78], [-3.8, s * 1.35, 1.78]], 0.014, DARK, 4); for (const x of [2.1, 0.7, -1.0, -2.4, -3.7]) kit.box(0.03, 0.12, 0.03, DARK, at(x, s * 1.31, 1.78));
  }
  mast(m, kit, 0.45, 1.96, 6.1, { yard: 1.8, back: [11.0, 0, 1.9], flag: 1.15 }); pipe(kit, [[11.0, 0, 1.28], [11.0, 0, 1.92]], 0.02, DARK, 5);
  // The ends of the deck.
  kit.post(0.17, 0.2, 0.34, STEEL, at(8.6, 0, 1.25), 12).post(0.22, 0.22, 0.05, DARK, at(8.6, 0, 1.43), 12); pipe(kit, [[8.75, 0, 1.2], [10.2, 0, 1.27]], 0.024, DARK, 5); anchor(kit, at(9.6, 0.38, 1.22, 0, -0.07, 0.1));
  for (const s of [1, -1]) { bollard(kit, 7.7, s * 1.45, 1.06); bollard(kit, -9.9, s * 1.6, D); }
  coil(kit, -9.6, -0.5, D); hatch(m, kit, -9.6, 0.5, D); hatch(m, kit, 7.4, -0.55, 1.04);
  rails(m, kit, -11.2, -8.2); rails(m, kit, 7.3, 10.8, 0.55);
  drive(m, kit, [-10.3, 0.95, -0.5], 0.28, [-10.75, -0.16, -0.76, 0.5], [-7.4, -0.45]);
  numbered(m, body, 8.35, 0.62, 1.05);
  return body;
}

/** A fast hull with a high sharp bow, a small open bridge, and one long torpedo on each side. */
function torpedoBoat(m, kit, panes) {
  const c = (k) => m._shade(k), body = hull(m, kit, { deck: '#75694f' }), z = (x) => deckAt('torpedo_boat', x)[1];
  // A low cabin that runs into the foredeck.
  kit.add(prism([[4.9, z(4.9) - 0.02], [3.9, 1.92], [1.2, 1.98], [1.2, 1.2], [4.9, 1.3]], -0.95, 0.95), c(1.02));
  for (const s of [1, -1]) for (const x of [3.6, 2.7, 1.8]) porthole(m, kit, x, s * 0.955, 1.7);
  hatch(m, kit, 2.9, 0, 1.94);
  // The bridge: walls round a floor, a windscreen, the wheel on the left and dials beside it.
  const B0 = -1.35, B1 = 1.25, W = 0.95, F = 1.45, T = 2.55, rim = c(0.75);
  kit.box(B1 - B0, 2 * W, 0.05, FLOOR, at((B0 + B1) / 2, 0, F - 0.025)).box(B1 - B0, 2 * W, 0.4, c(0.9), at((B0 + B1) / 2, 0, F - 0.25));
  for (const s of [1, -1]) {
    slab(kit, [[B0, s * W, F], [B1, s * W, F], [B1 - 0.18, s * W, T], [B0 + 0.5, s * W, T - 0.12], [B0, s * W, T - 0.55]], 0.03, c(1), [0, s, 0]);
    pipe(kit, [[B1 - 0.18, s * W, T], [B0 + 0.5, s * W, T - 0.12], [B0, s * W, T - 0.55]], 0.025, rim, 5);
  }
  slab(kit, [[B1, -W, F], [B1, W, F], [B1 - 0.18, W, T], [B1 - 0.18, -W, T]], 0.03, c(1.04), [1, 0, 0.1]); pipe(kit, [[B1 - 0.18, -W, T], [B1 - 0.18, W, T]], 0.025, rim, 5);
  const [low, high] = [[B1 - 0.2, T + 0.01], [B1 - 0.46, T + 0.42]];
  for (const [y0, y1] of [[-W, -0.32], [-0.32, 0.32], [0.32, W]]) slab(panes, [[low[0], y0, low[1]], [low[0], y1, low[1]], [high[0], y1, high[1]], [high[0], y0, high[1]]], 0.006, GLASS, [1, 0, 0.5]);
  for (const y of [-W, -0.32, 0.32, W]) pipe(kit, [[low[0], y, low[1] - 0.02], [high[0], y, high[1]]], 0.018, DARK, 5);
  pipe(kit, [[high[0], -W, high[1]], [high[0], W, high[1]]], 0.018, DARK, 5);
  kit.box(0.22, 1.8, 0.5, c(0.7), at(1.02, 0, 2.15, 0, -0.17)); for (const [y, r] of [[0.1, 0.07], [-0.12, 0.05], [-0.3, 0.05], [-0.5, 0.07]]) kit.rod(r, r, 0.03, GLASS, at(0.9, y, 2.27, 0, -0.17), 10);
  helm(kit, 0.81, 0.4, 2.56, 0.21, -0.3); kit.box(0.16, 0.14, 0.3, c(0.7), at(0.96, 0.4, 2.45, 0, -0.17));
  // The engine house, with two cowls for air.
  house(kit, [-5.5, -1.45], 0.98, [1.0, 1.68], [0.02, 0.35, 0.1], c(0.98), c(1.1));
  hatch(m, kit, -4.3, 0, 1.68, 0.8, 0.8);
  for (const s of [1, -1]) { grating(kit, -2.7, s * 0.4, 1.68, 0.8, 0.5); kit.post(0.1, 0.1, 0.38, c(0.85), at(-1.85, s * 0.62, 1.85), 10).add(new THREE.SphereGeometry(0.15, 10, 7), c(0.95), at(-1.83, s * 0.62, 2.05)).rod(0.12, 0.12, 0.012, SOOTY, at(-1.72, s * 0.62, 2.07), 12); }
  // The torpedoes on their cradles, which are left when they have gone.
  for (const s of [1, -1]) {
    const y = s * 1.62, Z = 1.62, x = -0.2;
    for (const e of [2.0, 0, -2.0]) {
      const foot = z(x + e) - 0.03, bed = Z - 0.27;
      kit.box(0.13, 0.72, 0.07, c(0.75), at(x + e, y, bed));
      for (const q of [1, -1]) kit.box(0.1, 0.1, bed - foot, c(0.75), at(x + e, y + q * 0.22, (bed + foot) / 2)).box(0.13, 0.06, 0.2, c(0.75), at(x + e, y + q * 0.31, bed + 0.08, q * -0.5));
    }
    const mesh = new THREE.Mesh(torpedo(), m.material); mesh.position.set(x, y, Z); mesh.castShadow = mesh.receiveShadow = true; m.frame.add(mesh); m.stores.push({ mesh, kind: 'torpedo', at: [x, y, Z] });
  }
  mast(m, kit, -1.15, 1.45, 5.3, { yard: 1.5, back: [9.4, 0, 2.4], flag: 1.0 }); pipe(kit, [[9.4, 0, 1.88], [9.4, 0, 2.42]], 0.02, DARK, 5);
  for (const s of [1, -1]) {             // two drums that make smoke, bollards, exhausts
    kit.rod(0.24, 0.24, 0.8, c(0.82), at(-9.25, s * 1.5, 1.3), 14).box(0.1, 0.52, 0.26, DARK, at(-9.05, s * 1.5, 1.12)).box(0.1, 0.52, 0.26, DARK, at(-9.45, s * 1.5, 1.12)).rod(0.06, 0.06, 0.12, STEEL, at(-9.7, s * 1.5, 1.38), 8);
    bollard(kit, 7.0, s * 0.9, z(7.0)); exhaust(kit, -9.96, s * 1.1, 0.4, 0.1); exhaust(kit, -9.96, s * 1.5, 0.42, 0.1);
  }
  anchor(kit, at(6.2, 0.35, z(6.2) + 0.03, 0, -0.08, 0.1)); hatch(m, kit, 5.6, -0.3, z(5.6) - 0.03); coil(kit, 7.9, 0, z(7.9) - 0.02, 0.17);
  rails(m, kit, 5.2, 9.2, 0.55);
  drive(m, kit, [-8.95, 1.1, -0.9], 0.3, [-9.5, -0.5, -1.15, 0.5], [-5.6, -0.55]);
  numbered(m, body, 5.4, 0.98, 0.95);
  return body;
}
let fish = null, plain = null;
function torpedo() {
  if (fish) return fish;
  const kit = new Kit(), r = 0.25, grey = '#5d625f';
  kit.rod(r, r, 3.9, grey, at(0), 18).rod(r, r, 0.95, BARE, at(2.4), 18).add(new THREE.SphereGeometry(r, 18, 9), BARE, at(2.87)).rod(0.045, 0.045, 0.14, BRASS, at(3.13), 8);
  for (const x of [1.94, -1.2]) kit.rod(r + 0.006, r + 0.006, 0.05, DARK, at(x), 18);
  kit.add(new THREE.CylinderGeometry(r, 0.07, 0.85, 18).rotateZ(-Math.PI / 2), grey, at(-2.375)).rod(0.05, 0.02, 0.2, STEEL, at(-2.95), 8);
  for (const a of [0, Math.PI / 2]) kit.box(0.4, 0.5, 0.018, grey, at(-2.68, 0, 0, a));
  for (let i = 0; i < 8; i++) kit.box(0.03, 0.05, 0.17, BRASS, at(i % 2 ? -2.93 : -2.99, 0, 0, i * Math.PI / 4).multiply(at(0, 0, 0.13, 0, 0, i % 2 ? 0.6 : -0.6)));
  return (fish = kit.geometry(HULL, 0));
}
/** One torpedo by itself, nose along +x, falling or running. Geometry and material are shared: do not dispose of them. */
export function torpedoMesh() { plain ||= weatheredMaterial(grime()); const mesh = new THREE.Mesh(torpedo(), plain); mesh.castShadow = true; return mesh; }

/** A steel box with a ramp for a bow and the engine at the stern. */
function landingCraft(m, kit) {
  const c = (k) => m._shade(k), { hold: { from, to, wide, floor } } = m.size, W = wide / 2, body = hull(m, kit, { open: 3, caps: [true, false] }), L = LINES.landing_craft.filter(([x]) => x >= -2.7);
  const topAt = (x) => deckAt('landing_craft', x)[1];
  // The well: floor, walls and their broad tops; the bow under the ramp.
  kit.box(to - from + 0.12, wide + 0.06, 0.05, '#5c594e', at((from + to) / 2 + 0.03, 0, floor - 0.025)); for (let x = from + 0.3; x < to; x += 0.42) kit.box(0.05, wide - 0.1, 0.018, '#6f6b5d', at(x, 0, floor + 0.004));
  kit.box(0.04, wide + 0.3, 1.16 - floor, c(0.86), at(-2.7, 0, (1.16 + floor) / 2)).box(0.08, 3.1, 0.2, c(0.8), at(5.68, 0, 0.03));
  for (const s of [1, -1]) {
    for (let i = 0; i + 1 < L.length; i++) {
      const [a, b] = [L[i], L[i + 1]];
      slab(kit, [[a[0], s * W, floor - 0.03], [b[0], s * W, floor - 0.03], [b[0], s * W, b[5]], [a[0], s * W, a[5]]], 0.03, c(0.86), [0, -s, 0]);
      slab(kit, [[a[0], s * (W - 0.02), a[5]], [b[0], s * (W - 0.02), b[5]], [b[0], s * (b[4] - 0.01), b[5]], [a[0], s * (a[4] - 0.01), a[5]]], 0.03, c(1.08), [0, 0, 1]);
    }
    for (let x = -1.9; x < 5.3; x += 0.95) kit.box(0.07, 0.05, topAt(x) - floor, c(0.78), at(x, s * (W - 0.035), (topAt(x) + floor) / 2));          // ribs
    // The posts at the bow, with the wheels the cables run over; tyres against the quay.
    kit.box(0.05, 1.76 - W, 1.62, c(0.92), at(5.7, s * (1.74 + W) / 2, 0.82)).box(0.34, 0.24, 0.34, c(0.85), at(5.4, s * 1.56, 1.72)).rod(0.12, 0.12, 0.28, STEEL, at(5.6, s * 1.5, 1.85, 0, 0, ACROSS), 12);
    slab(kit, [[5.7, s * 1.385, 0.0], [5.7, s * 1.385, 1.62], [6.42, s * 1.385, 1.98], [5.79, s * 1.385, 0.04]], 0.04, c(0.95), [0, s, 0]);          // cheeks beside the ramp
    for (const x of [3.4, 0.4]) { kit.add(new THREE.TorusGeometry(0.24, 0.07, 7, 16).rotateX(Math.PI / 2), RUBBER, at(x, s * 1.73, 0.72)); pipe(kit, [[x, s * 1.76, 0.98], [x, s * 1.74, 1.26]], 0.014, ROPE, 4); }
  }
  // The ramp turns about its foot.
  const H = [5.74, 0, 0.1], long = 2.1, tilt = 0.33, on = (u, y, d) => at(H[0], y, H[2], 0, tilt).multiply(at(d, 0, u));
  m.ramp = hinged(m, m.frame, H, [0, 1, 0], HULL, (k) => {
    k.handled(() => k.box(0.06, wide - 0.04, long, c(1), on(long / 2, 0, 0))); for (let i = 0; i < 6; i++) k.box(0.035, wide - 0.3, 0.05, c(0.75), on(0.25 + i * 0.32, 0, -0.045));
    for (const y of [-1.2, -0.4, 0.4, 1.2]) k.box(0.06, 0.08, long - 0.1, c(0.86), on(long / 2, y, 0.05));
    k.box(0.1, wide - 0.04, 0.08, c(0.8), on(long - 0.04, 0, 0)).add(new THREE.CylinderGeometry(0.05, 0.05, wide + 0.1, 10), STEEL, at(...H));
    for (const s of [1, -1]) k.box(0.1, 0.05, 0.12, STEEL, on(long - 0.2, s * 1.28, -0.06));
  });
  // The stern: engine cover, the box the coxswain stands in, a winch with an anchor to pull the boat off the beach.
  const D = 1.15, T = D + 1.2, box = [[-4.1, 0.3], [-4.1, 1.35], [-3.0, 1.35], [-3.0, 0.3]];
  house(kit, [-5.5, -4.15], 1.1, [D - 0.02, D + 0.34], [0.05, 0.1, 0.06], c(0.96), c(1.08)); grating(kit, -4.8, -0.4, D + 0.34, 0.9, 0.75); hatch(m, kit, -4.75, 0.5, D + 0.34, 0.6, 0.6); hatch(m, kit, -3.5, -0.6, D, 0.75, 0.75);
  kit.box(1.1, 1.05, 0.05, FLOOR, at(-3.55, 0.825, D - 0.005));
  for (const [i, j, nx, ny] of [[1, 2, 0, 1], [2, 3, 1, 0], [3, 0, 0, -1]]) { const a = box[i], b = box[j]; slab(kit, [[...a, D], [...b, D], [...b, T], [...a, T]], 0.035, c(1.04), [nx, ny, 0]); pipe(kit, [[...a, T], [...b, T]], 0.024, c(0.75), 5); }
  kit.box(0.06, 0.62, 0.1, SOOTY, at(-2.985, 0.825, T - 0.26)).box(0.12, 0.7, 0.025, c(1.2), at(-2.95, 0.825, T - 0.19)).box(0.4, 0.06, 0.09, SOOTY, at(-3.5, 1.35, T - 0.26));
  kit.box(0.14, 0.5, 1.02, c(0.7), at(-3.07, 0.78, D + 0.5)); helm(kit, -3.24, 0.78, D + 0.98, 0.2);
  for (const s of [1, -1]) { kit.box(0.4, 0.05, 0.34, c(0.8), at(-5.95, s * 0.36, D + 0.16)); bollard(kit, -5.9, s * 1.35, D); exhaust(kit, -6.42, s * 1.0, 0.5, 0.09); }
  kit.add(new THREE.CylinderGeometry(0.13, 0.13, 0.7, 14), ROPE, at(-5.95, 0, D + 0.2)); anchor(kit, at(-5.95, -0.85, D + 0.03, 0, 0, Math.PI / 2));
  rails(m, kit, -6.25, -4.4, 0.6);
  mast(m, kit, -4.25, D, 4.3, { flag: 0.85 });
  drive(m, kit, [-5.95, 0.6, -0.42], 0.25, [-6.2, -0.24, -0.68, 0.36], [-4.25, -0.5]);
  numbered(m, body, 1.9, 0.72, 0.8);
  return body;
}
const BODIES = { armoured_gunboat: gunboat, torpedo_boat: torpedoBoat, landing_craft: landingCraft };

/** Where it is hit first, second and so on: what the shot comes past, from which side, how large. */
const HITS = {
  armoured_gunboat: [[[-7.5, 0, 0.6], 'left', 0.12], [[6.4, 0, 0.5], 'right', 0.16], [[-2.0, 0, 1.6], 'left', 0.1], [[7.2, 0, 0.28], 'left', 0.2], [[0.2, 0, 1.55], 'right', 0.14], [[-8.8, 0, 0.35], 'right', 0.18], [[-3.8, 0, 1.55], 'right', 0.18], [[-9.0, 0.9, 1], 'up', 0.2], [[6.9, 1.2, 1], 'up', 0.16], [[2.3, 0, 1.5], 'left', 0.2], [[9.3, 0, 0.7], 'right', 0.14], [[-6.4, 0, 0.3], 'left', 0.24]],
  torpedo_boat: [[[-6.0, 0, 0.6], 'left', 0.1], [[6.6, 0, 1.2], 'right', 0.13], [[-0.6, 0, 2.2], 'left', 0.08], [[3.2, 0, 0.6], 'left', 0.18], [[-8.0, 0, 0.35], 'right', 0.16], [[2.4, 0, 0.9], 'right', 0.12], [[-3.4, 0, 0.5], 'right', 0.22], [[6.6, 0.5, 1], 'up', 0.18], [[-5.0, 1.8, 1], 'up', 0.16], [[7.6, 0, 1.2], 'left', 0.14], [[0.4, 0, 0.45], 'left', 0.24], [[-3.6, 0.0, 1], 'up', 0.2]],
  landing_craft: [[[3.0, 0, 0.8], 'left', 0.09], [[-4.8, 0, 0.6], 'right', 0.14], [[-3.8, 0, 1.6], 'left', 0.06], [[4.4, 0, 0.9], 'right', 0.12], [[-1.0, 0, 0.4], 'left', 0.18], [[-5.2, 0.75, 1], 'up', 0.1], [[1.6, 0, 0.35], 'right', 0.16], [[-5.4, 0, 0.35], 'left', 0.18], [[4.9, 0, 0.55], 'left', 0.12], [[-2.0, 0, 0.7], 'right', 0.16]],
};

export class Boat3D extends Drawn3D {
  /** Vehicle3D of vehicles.js, for pictures of a craft with a car in it: a battle does not load that list. */
  static vehicle = null;

  /** `kind` and `version` are of BOATS; `empty` leaves the men out; `turrets` as said at the top. */
  constructor(kind, color, { id = 'a1', version = BOATS[kind].versions[0], empty = false, turrets = [] } = {}) {
    const size = boatOf(kind, version); size.points = { ...size.points };
    super(id, color, 0);
    Object.assign(this, { kind, size, version, stores: [], crew: new Map(), mark: new THREE.Color(color).lerp(new THREE.Color('#d8cfae'), 0.12) });
    const kit = new Kit(), panes = new Kit();
    BODIES[kind](this, kit, panes);
    this.mounts = size.mounts.map((where, i) => { const m = where.what === 'flak' ? flakMount(this, kit, where, empty) : tankMount(this, kit, where, turrets[i] || MEDIUM); return Object.assign(m, { face: where.face, arc: where.arc }); });
    this.stores.forEach(({ at: p }, i) => { size.points[`store ${i + 1}`] = p; });
    this.body = this._mesh(kit, this.frame, HULL);
    if (panes.pos.length) {
      const pane = new THREE.Mesh(panes.geometry(), new THREE.MeshStandardMaterial({ vertexColors: true, transparent: true, opacity: 0.35, roughness: 0.15, metalness: 0.1, side: THREE.DoubleSide, depthWrite: false })); pane.name = 'glass'; this.frame.add(pane);
    }
    let n = 0; this.holes = holesIn(this, this.body, HITS[kind], () => noise(131, n++));
    const [ex, , ez] = size.points.engine; this.grime.uOpen.value[0].set(ex, 0, ez, 1.4); this.grime.uFloor.value = -50; this.grime.uLong.value = size.length;
    const man = (who, pose, dress, [x, y, z], turn = 0) => { const o = new THREE.Mesh(crewGeometry(color, pose, dress), this.material); o.position.set(x, y, z); o.rotation.z = turn; o.castShadow = true; o.name = 'man'; this.frame.add(o); this.crew.set(who, o); };
    if (!empty) for (const { who, x, y, z, pose, dress, turn } of size.seats) man(who, pose, dress, [x, y, z], turn);
    // Something to carry, for pictures: in a battle its passengers are drawn by themselves.
    if (version === 'squad') size.places.forEach(([x, y, z, turn], i) => man(`passenger ${i + 1}`, 'watch', 'gunner', [x, y, z], turn));
    if (version === 'car' && Boat3D.vehicle) { this.cargo = new Boat3D.vehicle('utility_car', color, { id: `${id[0]}7` }); this.cargo.update({ pos: [1.3, 0, size.hold.floor + this.cargo.up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 }); this.frame.add(this.cargo.root); }
    this.update({ pos: [0, 0, 0], rot: [1, 0, 0, 0] });
  }

  update({ pos, rot, steer = 0, prop = 0, turrets = [], ramp = 0, wind = Math.PI }, { list = 0, trim = 0, low = 0, stores = this.stores.length, holes = 0, burn = 0, crew = true, flag = true, wear = 0 } = {}) {
    this.root.position.set(...pos); this.root.quaternion.set(rot[1], rot[2], rot[3], rot[0]);
    this.frame.position.z = -low; this.frame.rotation.set(list, trim, 0);
    for (const { group, side } of this.screws) group.rotation.x = side * prop;
    for (const { turn } of this.rudders) turn(-clamp(steer, -0.6, 0.6));
    this.ramp?.turn(clamp(ramp, 0, 1) * 88 * RAD);
    this.mounts.forEach((m, i) => {
      const { turn = m.face, rise = 0, back = 0 } = turrets[i] || {}, off = Math.atan2(Math.sin(turn - m.face), Math.cos(turn - m.face));
      m.turret.rotation.z = m.face + clamp(off, -m.arc, m.arc); m.gun.rotation.y = -clamp(rise, m.low, m.high); m.barrel.position.x = -back;
      for (const man of m.crew.values()) man.visible = crew;
      this._sooty(m.grime, burn, wear);
    });
    this.stores.forEach((s, i) => { s.mesh.visible = Array.isArray(stores) ? !!stores[i] : i >= this.stores.length - stores; });
    this.holes.show(holes); this.flag.rotation.z = wind; this.flag.visible = flag && burn < 0.8;
    for (const man of this.crew.values()) man.visible = crew;
    this._use({ dirt: 0, wear, powder: 0 }); for (const n of this.numbers) numberColor(n.color, 0, burn); this._sooty(this.grime, burn, wear); if (this.cargo) this._sooty(this.cargo.grime, burn, wear);
  }
  _sooty(u, burn, wear) { u.uBurn.value = burn; u.uDull.value = burn > 0.75 ? 1 : 0; u.uWear.value = wear; }

  /** A named point of it, in the world as it was last shown. */
  at(name) {
    this.root.updateMatrixWorld(true);
    if (name.startsWith('muzzle')) { const m = this.mounts[+name.slice(7) - 1]; return m.gun.localToWorld(new THREE.Vector3(m.long - m.gun.position.x, 0, 0)); }
    return this.frame.localToWorld(new THREE.Vector3(...this.size.points[name]));
  }
}
