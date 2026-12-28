// Weapons that a team of infantry carries in pieces and puts up: a mortar and a machine
// gun on a tripod, each drawn in two ways for the owner to choose from (a, the light one,
// and b, the heavy one). Like the vehicles (vehicles.js, whose SIZES has their
// measurements) they are not in the game yet.
//
// Every man is a row of numbers on the infantry's skeleton (squads.js), and looks his own
// way, as in a squad (`looksOf`). Every piece has two places: where it stands when the
// weapon is up, and where it is on the man who carries it; his hand stays on it on the way.
//
// Everything drawn is worked out from what is passed in, so a replay may run backwards:
//
//   team.update(pose, use, up, how)
//
//   pose   pos, rot: where the team is; the weapon points along its x. left: metres walked.
//          turret, gun: the weapon turned to the left and raised, radians, kept within
//          SIZES[kind].gun.traverse and .elevation; gun 0 or left out is its rest (`gun.rest`).
//   use    dirt, wear, powder, as for a machine.
//   up     0, carried, to 1, ready to fire.
//   how    speed: m/s on the march (default 1.1; 0 stands). gait: strides walked, as a squad's
//          `men.gait`; without it, pose.left is counted in strides of `strideAt(speed)`.
//          since: seconds since the last round left. until: seconds until the next one does
//          (the mortar only: the loader starts 1.2 s before it). Both are left out when
//          there is no such shot, and count only at up 1.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { partsOf } from './men.js';
import { P_AT, Rig, looksOf, posture, settle, stride } from './squads.js';
import { noise, strideAt } from './replay.js';
import { Drawn3D, SIZES, sizeOf } from './vehicles.js';
import { GUN, TURRET } from './weather.js';
import { DARK, STEEL, WOOD } from './tanks.js';
import { LEATHER } from './coachwork.js';

const { HZ, LEAN, LYING, GX, GY, GZ, GP, GYAW, GROLL, LX, RX, HEAD, TURN, SIZE } = P_AT;
const OLIVE = '#565d42', BRASS = '#a8843c', BOX = '#4d5338', BRIGHT = '#6e706a', HOLE = '#14130d';

//  hips, lean, thighs (left, right), knees, roll, lying, splay, twist, head
const BODY = {
  walk: [0.865, 0.09, -0.1, 0.1, 0.2, 0.16, 0, 0, 0.07, 0, 0.03],
  laden: [0.855, 0.2, -0.12, 0.08, 0.26, 0.2, 0, 0, 0.08, 0, -0.02],
  kneel: [0.53, 0.2, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, 0.12],
  knees: [0.525, 0.3, 0.12, 0.06, 1.6, 1.6, 0, 0, 0.16, 0, 0.2],
  stoop: [0.53, 0.55, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, 0.3],
  crouch: [0.4, 0.75, -1.25, -1.1, 2.25, 2.15, 0, 0, 0.3, 0, 0.38],
  sit: [0.15, 0.72, -1.9, -1.86, 1.02, 0.98, 0, 0, 0.46, 0, 0.1],
  lie: [0.16, 1.32, 1.52, 1.56, 0.06, 0.1, 0, 1, 0.24, 0, 0.1],
};

const cloth = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });
const WORN = ['body', 'open', 'head', 'face', 'thigh', 'shin', 'upper', 'rolled', 'fore', 'bare', 'hand', 'pack', 'light', 'rifle'];
const PIECE = { head: 'helmet', fore: 'sleeve' };
const TWICE = ['thigh', 'shin', 'upper', 'rolled', 'fore', 'bare', 'hand'];
const HOW = { 'set up': 1, changing: 0.72, carried: 0 };
const FRESH = { dirt: 0, wear: 0, powder: 0 };
const RAD = Math.PI / 180;

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
/** How much of the time from `a` to `b` is over, without a jerk at either end. */
const part = (t, a, b) => { const k = clamp((t - a) / (b - a)); return k * k * (3 - 2 * k); };
const mix = (a, b, k) => a + (b - a) * k;
const M = new THREE.Matrix4(), N = new THREE.Matrix4(), V = new THREE.Vector3(), W = new THREE.Vector3();
const place = () => ({ p: new THREE.Vector3(), q: new THREE.Quaternion(), s: new THREE.Vector3() }), from = place(), to = place();

/** The way from one place to another, by a bow `lift` out of the straight line, so that a piece goes round a man and not through him. */
function between(a, b, k, out, lift = null) {
  a.decompose(from.p, from.q, from.s); b.decompose(to.p, to.q, to.s);
  from.p.lerp(to.p, k);
  if (lift) from.p.addScaledVector(lift, Math.sin(Math.PI * k));
  return out.compose(from.p, from.q.slerp(to.q, k), from.s.set(1, 1, 1));
}

// ---- the teams -------------------------------------------------------------------

/** A place at `p` with x the way of `axis`. */
function toward(p, axis) {
  return new THREE.Matrix4().compose(new THREE.Vector3(...p), new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(...axis).normalize()), new THREE.Vector3(1, 1, 1));
}
/** A turn of `by` radians about the upright through (x, y). */
const round = (x, y, by) => at(x, y, 0, 0, 0, by).multiply(at(-x, -y, 0));
const points = (...list) => list.map((p) => new THREE.Vector3(...p));

/** The pieces and the men of a team. The weapon stands at the origin and points along x.
 *
 * pieces: `make` draws one in axes of its own and may give further parts that move on it ({kit, name, pose}); `up(now)` is its
 *   place when the weapon stands; `on` is the man who carries it, `there` its place on his chest (hips at the origin, shoulders
 *   at 0.49), or `held` the hand (0 left, 1 right) it hangs from; `grips` are the points of it his hands take, `carried` the hands
 *   that are on it all the way; `off` is from and to which `up` it leaves him; `lift` bows its way out, round him.
 * men: `march` [x, y] on the move, `drop` where he sets his piece down, `post` [x, y, the way he faces] where he serves the
 *   weapon from; `go`, `down`, `shift` from and to which `up` he gets to each; `hands` [left, right] what each hand is on then. */
const TEAMS = {
  mortar(gun, weapon) {
    const b = weapon === 'b', r = b ? 0.047 : 0.033, long = gun.length, foot = [-0.24, 0, 0.05], reach = b ? 0.6 : 0.42;
    const rest = gun.rest * RAD, along = (d, a = rest) => [foot[0] + d * Math.cos(a), 0, foot[2] + d * Math.sin(a)];
    /** A point of the tube's own axes that is at (x, z) from the collar, as the world has it, when the tube rests. */
    const fromCollar = (x, y, z) => [reach + x * Math.cos(rest) + z * Math.sin(rest), y, z * Math.cos(rest) - x * Math.sin(rest)];
    const sight = fromCollar(-0.07, 0.14, (b ? 0.83 : 0.82) - along(reach)[2]), wheel = fromCollar(-0.07, 0.13, b ? -0.06 : -0.04);
    const kick = (now) => (now.since < 0.25 ? (1 - now.since / 0.25) ** 2 : 0);
    const swung = (now) => round(foot[0], foot[1], now.turn);
    const tubeAt = (now) => swung(now).multiply(at(...foot, 0, -now.rise)).multiply(at(-0.035 * kick(now)));
    const lx = b ? 0.3 : 0.1, ly = b ? -0.52 : -0.55;                  // the loader's place
    const third = b ? [-0.7, -0.62] : [-0.88, -0.66];
    const box = [third[0] + 0.42, third[1] - 0.22], spare = [third[0] + 0.04, third[1] - 0.42];
    const pieces = [
      { name: 'plate', make: (kit, paint) => plate(kit, paint, b), up: () => at(foot[0], 0, 0.012), on: 2, there: at(b ? -0.215 : -0.23, 0, 0.31, 0, Math.PI / 2), off: [0.32, 0.57], lift: [0.05, -0.45, 0.15], grips: { 0: [0, b ? 0.2 : 0.16, 0.02], 1: [0, b ? -0.2 : -0.16, 0.02] } },
      { name: 'tube', group: GUN, make: (kit, paint) => tube(kit, paint, gun, reach, sight, wheel, b), up: tubeAt, on: 0, there: at(b ? -0.6 : -0.32, -0.245, 0.565 + r, Math.PI, -0.04), off: [0.5, 0.68], lift: [0.15, -0.1, 0.12], carried: [1], grips: { 1: [b ? 0.86 : 0.6, 0, r + 0.012] } },
      { name: 'bipod', make: (kit, paint) => bipod(kit, paint, rest, along(reach), b), up: (now) => swung(now).multiply(at(...along(reach, now.rise))), on: 1, there: at(-0.2, -0.24, 0.59), off: [0.62, 0.78], lift: [0.1, -0.15, 0.1], carried: [1], grips: { 1: [0.44, 0, -0.035] } },
      { name: 'box', make: (kit) => bombs(kit, b), up: () => at(box[0], box[1], 0, 0, 0, 0.3), on: 2, held: 0, off: [0.74, 0.86], grips: { 0: [0, 0, 0.29] } },
      { name: 'spare box', make: (kit) => bombs(kit, b, true), up: () => at(spare[0], spare[1], 0, 0, 0, 1.0), on: 2, held: 1, off: [0.75, 0.87], grips: { 1: [0, 0, 0.29] } },
    ];
    // The loading: the next bomb goes over the muzzle and down; the loader ducks, and takes another from the third man.
    const team = { pieces, pivot: [foot[0], foot[1]], bomb: new THREE.Matrix4(), next: new THREE.Matrix4(), shown: true, k: null };
    pieces.push({ name: 'round', make: (kit) => bomb(kit, b), up: () => team.bomb, shows: (now) => now.up > 0.985 && team.shown });
    pieces.push({ name: 'next round', make: (kit) => bomb(kit, b), up: () => team.next, shows: (now) => now.up > 0.985 && team.k.next });
    const ready = [[lx - 0.02, ly + 0.4, 0.74], [0, 0.35, 1]], hand = [[(lx + third[0]) / 2 + 0.03, (ly + third[1]) / 2 + 0.02, 0.76], [0.6, 0.2, 0.75]];
    const held = [[third[0] + 0.45, third[1] + 0.02, 0.66], [0.7, 0.1, 0.7]], dip = [[box[0], box[1], 0.34], [0, 0, 1]];
    team.cycle = (now) => {
      const { since: s, until: u } = now, A = [Math.cos(now.rise), 0, Math.sin(now.rise)], m = along(long, now.rise);
      const muzzle = (d) => new THREE.Vector3(m[0] + A[0] * d, m[1], m[2] + A[2] * d).applyMatrix4(swung(now)).toArray();
      const axis = new THREE.Vector3(...A).applyAxisAngle(new THREE.Vector3(0, 0, 1), now.turn).toArray();
      const k = { duck: 0, hold: 1, twist: 0, give: 0, dip: 0, shown: true, next: true };
      let pose = toward(...ready), next = toward(...held);
      if (u < 1.2) {                          // over the muzzle, down it, and away
        const lift = part(-u, -1.2, -0.55), slide = part(-u, -0.36, -0.08);
        pose = between(toward(...ready), toward(muzzle(0.12), axis), lift, new THREE.Matrix4(), new THREE.Vector3(0, -0.05, 0.14));
        if (slide > 0) pose = toward(muzzle(mix(0.12, -0.26, slide)), axis);
        k.hold = 1 - part(-u, -0.3, -0.16); k.duck = part(-u, -0.24, -0.02); k.shown = u > 0.09;
      } else if (s < 3) {                     // up again; the third man hands him the next one and takes another out of the box
        k.duck = 1 - part(s, 0.3, 0.8);
        k.hold = part(s, 0.75, 1.1);
        k.twist = part(s, 0.55, 1.05) * (1 - part(s, 1.2, 1.8));
        k.give = part(s, 0.5, 1.05) * (1 - part(s, 1.2, 1.6));
        k.dip = part(s, 1.25, 1.75) * (1 - part(s, 1.95, 2.6));
        k.shown = s >= 1.15; k.next = s < 1.15 || s > 1.75;
        next = s < 1.2 ? between(toward(...held), toward(...hand), k.give, new THREE.Matrix4()) : between(toward(...held), toward(...dip), k.dip, new THREE.Matrix4());
        pose = between(toward(...hand), toward(...ready), part(s, 1.15, 1.8), new THREE.Matrix4());
      }
      team.bomb.copy(pose); team.next.copy(next); team.shown = k.shown; team.k = k;
    };
    const onBomb = (side, wide, what = team.bomb) => new THREE.Vector3(0.05, (side ? -1 : 1) * wide, 0).applyMatrix4(what);
    const wide = b ? 0.052 : 0.042;
    team.men = [
      { who: 'gunner', march: [0.45, 0.3], load: 'walk', drop: { at: [-0.44, 0.52, -0.95], body: 'stoop' }, post: [-0.45, 0.62, -0.98], body: 'crouch', go: [0, 0.3], down: [0.26, 0.45], shift: [0.74, 0.94],
        rifle: true, pack: 'light', swings: 1, hands: [{ on: 'tube', p: [sight[0] - 0.02, sight[1] + 0.035, sight[2] - 0.05] }, { on: 'tube', p: [wheel[0], wheel[1] + 0.045, wheel[2]] }] },
      { who: 'loader', march: [-0.75, -0.4], load: 'walk', drop: { at: [lx + 0.2, ly - 0.05, 1.9], body: 'knees' }, post: [lx, ly, 1.57], body: 'knees', go: [0.06, 0.45], down: [0.4, 0.58], shift: [0.8, 0.97],
        rifle: true, pack: 'light',
        adjust: (P, now) => {
          const k = team.k, live = part(now.up, 0.92, 1), low = k.duck * live;
          P[LEAN] += live * (k.twist * 0.05 - (b ? 0.18 : 0.04)) + low * (b ? 0.95 : 0.78);
          P[TURN] = live * (k.twist * 1.25) - low * 0.55;
          P[HEAD] += low * 0.35;
        },
        look: (man) => man.P[TURN] * 0.8,
        working: (side, man) => {
          const s = side ? -1 : 1, P = man.P, held = onBomb(side, wide);
          const knee = new THREE.Vector3(0.28, s * 0.2, P[HZ] + 0.14).applyMatrix4(man.root), away = new THREE.Vector3(0.3, s * 0.16, P[HZ] + 0.28).applyMatrix4(man.root);
          return { at: knee.lerp(held, team.k.hold).lerp(away, team.k.duck).toArray() };
        } },
      { who: 'ammunition', march: [-1.95, -0.15], load: 'laden', drop: { at: [-0.78, -0.12, 0.1], body: 'kneel' }, post: [third[0], third[1], 0.12], body: 'stoop', go: [0, 0.32], down: [0.24, 0.38], shift: [0.56, 0.74],
        adjust: (P, now) => { const live = part(now.up, 0.92, 1), down = now.since < 3 ? live * part(now.since, 0.02, 0.3) * (1 - part(now.since, 0.35, 0.7)) : 0; P[LEAN] += down * 0.45 + live * (team.k.dip * 0.6 - team.k.give * 0.12); P[HEAD] += live * team.k.dip * 0.15; },
        working: (side) => {
          // His hands are round the bomb he holds ready; they wait at the loader's while he gives it up.
          const on = onBomb(side, wide, team.next);
          return { at: on.toArray() };
        } },
    ];
    return team;
  },

  tripod_gun(gun, weapon) {
    const b = weapon === 'b', [, , z] = gun.at, head = [0, 0, z - (b ? 0.105 : 0.085)];
    const flash = (now) => (now.since < 0.07 ? 1 - now.since / 0.07 : 0);
    const gunAt = (now) => at(0, 0, z, 0, 0, now.turn).multiply(at(0, 0, 0, 0, -now.rise)).multiply(at(-0.016 * flash(now)));
    const box = [-0.1, 0.4], can = [-0.52, -0.74];
    const pieces = [
      { name: 'tripod', make: (kit, paint) => tripod(kit, paint, head, b), up: () => at(...head), on: 1, there: at(b ? -0.18 : -0.2, -0.245, 0.605), off: [0.4, 0.58], lift: [0.1, -0.2, 0.12], carried: [1], grips: { 1: [0.46, 0, -0.035] } },
      { name: 'gun', group: GUN, make: (kit, paint) => (b ? waterGun : airGun)(kit, paint, gun), up: gunAt, on: 0, there: at(b ? -0.02 : 0, b ? -0.265 : -0.232, b ? 0.63 : 0.605, 0, -0.03), off: [0.58, 0.74], lift: [0.1, -0.15, 0.14], carried: [1], grips: { 1: b ? [0.3, 0, -0.1] : [0.29, 0, -0.045] } },
      { name: 'box', make: (kit) => ammunition(kit), up: () => at(box[0], box[1], 0), on: 2, held: 0, off: [0.34, 0.46], grips: { 0: [0, 0, 0.245] } },
      b ? { name: 'water can', make: waterCan, up: () => at(can[0], can[1], 0, 0, 0, 0.35), on: 2, held: 1, off: [0.73, 0.84], grips: { 1: [0, 0, 0.305] } }
        : { name: 'spare box', make: (kit) => ammunition(kit, true), up: () => at(-1.3, -0.68, 0, 0, 0, -0.5), on: 2, held: 1, off: [0.73, 0.84], grips: { 1: [0, 0, 0.245] } },
      { name: 'belt', make: link, links: 30, pitch: 0.021, shows: (now) => now.up > 0.93, moves: (now) => -flash(now),
        curve: (now) => { const g = gunAt(now); return [...points([-0.1, 0.035, 0.004], [-0.1, 0.11, 0.012]).map((p) => p.applyMatrix4(g)), ...points([-0.105, 0.27, z * 0.72], [-0.1, box[1] - 0.05, 0.29], [-0.1, box[1] - 0.02, 0.17])]; } },
    ];
    if (b) pieces.push({ name: 'hose', make: (kit) => kit.rod(0.016, 0.016, 0.055, '#23221d', at(0, 0, 0, 0, 0, Math.PI / 2), 6), links: 56, shows: (now) => now.up > 0.93,
      curve: (now) => [...points([0.46, -0.035, -0.08], [0.45, -0.11, -0.16]).map((p) => p.applyMatrix4(gunAt(now))), ...points([0.3, -0.3, 0.03], [-0.1, -0.56, 0.045], [can[0] + 0.14, can[1] + 0.05, 0.34], [can[0] + 0.055, can[1], 0.27])] });
    const after = (now, man) => part(now.up, ...man.shift);
    return {
      pieces, pivot: [0, 0],
      men: [
        { who: 'gunner', march: [0.35, -0.25], load: 'walk', drop: { at: [-0.33, -0.39, 0.85], body: 'kneel' }, post: [-0.99, 0, 0], body: 'sit', go: [0.08, 0.5], down: [0.44, 0.6], shift: [0.76, 0.96],
          pack: 'pack', swings: 0.35, adjust: (P, now, man) => { const k = after(now, man); P[LEAN] += k * ((b ? 0.2 : 0.04) + now.rise * 0.9 - 0.012 * flash(now)); P[HEAD] += k * ((b ? 0.06 : 0) - 0.02 * flash(now)); },
          hands: [{ on: 'gun', p: [-0.41, 0.043, 0] }, { on: 'gun', p: [-0.41, -0.043, 0] }] },
        { who: 'loader', march: [-0.75, 0.35], load: 'laden', drop: { at: [0.1, 0.52, -2.2], body: 'kneel' }, post: [-0.8, 0.82, -0.72], body: 'lie', go: [0, 0.34], down: [0.26, 0.42], shift: [0.68, 0.94],
          pack: 'light', adjust: (P, now, man) => { P[HEAD] += after(now, man) * (0.06 + 0.08 * flash(now)); P[LEAN] -= after(now, man) * 0.05; },
          hands: [{ chain: 'belt', u: 0.66 }, { chain: 'belt', u: 0.24 }] },
        { who: 'ammunition', march: [-1.85, -0.2], load: 'walk', drop: { at: [-0.52, 0.66, -0.75], body: 'kneel' }, post: [-1.02, -0.98, -0.62], body: 'lie', go: [0, 0.28], down: [0.2, 0.34], shift: [0.36, 0.72], rest: [0.84, 0.97], takes: [0.84, 0.97], via: [-0.6, 0],
          rifle: true, watches: true, pack: 'light', adjust: (P, now, man) => { P[HEAD] += after(now, man) * 0.06; },
          hands: [{ rifle: 0.28 }, { rifle: 0 }] },
      ],
    };
  },
};

// ---- the pieces ------------------------------------------------------------------

/** The mortar's tube from its ball along x: the collar the bipod holds, the sight on its stalk and the wheel that lays it. */
function tube(kit, paint, { calibre, length }, reach, sight, wheel, b) {
  const r = calibre / 2000 * 1.18;
  kit.add(new THREE.SphereGeometry(b ? 0.052 : 0.038, 10, 8), STEEL).rod(r * 1.35, r * 1.3, 0.11, paint, at(0.085), 14).rod(r, r, length - 0.12, paint, at(length / 2 + 0.06), 14);
  kit.rod(r * 1.2, r * 1.2, 0.045, DARK, at(length - 0.025), 14).rod(r * 0.82, r * 0.82, 0.006, HOLE, at(length - 0.001), 12).rod(r * 1.14, r * 1.14, 0.02, DARK, at(length * 0.3), 14);
  kit.rod(r * 1.3, r * 1.3, b ? 0.09 : 0.065, DARK, at(reach), 14);
  // The sight: an arm out of the collar, a stalk that is upright when the tube rests, and on it a square head.
  const [sx, sy, sz] = sight, [wx, wy, wz] = wheel, lean = 65 * RAD - Math.PI / 2;
  const h = Math.hypot(sx - reach, sz);
  kit.rod(0.012, 0.012, sy, STEEL, at(reach, sy / 2, 0, 0, 0, Math.PI / 2), 7);
  kit.rod(0.011, 0.011, h, STEEL, toward([reach, sy, 0], [sx - reach, 0, sz]).multiply(at(h / 2)), 7);
  kit.box(0.055, 0.05, 0.085, DARK, at(sx, sy, sz, 0, lean)).rod(0.022, 0.022, 0.05, DARK, at(sx, sy, sz, 0, lean).multiply(at(-0.045, 0, 0.015)), 9);
  // The handwheel, flat to the gunner, on a stalk of its own.
  const w = Math.hypot(wx - reach, wz);
  kit.rod(0.012, 0.012, wy, STEEL, at(reach, wy / 2 - 0.01, 0, 0, 0, Math.PI / 2), 7).rod(0.011, 0.011, w, STEEL, toward([reach, wy - 0.03, 0], [wx - reach, 0, wz]).multiply(at(w / 2)), 7);
  kit.handled(() => kit.add(new THREE.TorusGeometry(0.045, 0.009, 6, 14).rotateX(Math.PI / 2), DARK, at(wx, wy, wz, 0, lean)));
  kit.box(0.09, 0.012, 0.012, STEEL, at(wx, wy, wz, 0, lean)).box(0.012, 0.012, 0.09, STEEL, at(wx, wy, wz, 0, lean)).rod(0.008, 0.008, 0.06, STEEL, at(wx, wy - 0.025, wz, 0, 0, Math.PI / 2), 6);
  if (!b) kit.box(0.022, 2.1 * r, 0.014, LEATHER, at(0.2, 0, r * 1.02));
}

/** The base plate: a thick slab with a raised rim and ribs across it, a socket for the tube's ball, spades beneath. Light: eight
 * corners; heavy: square and broad. */
function plate(kit, paint, b) {
  const w = b ? 0.23 : 0.17, c = b ? 0.05 : 0.08;
  const outline = (s, h) => [[-w, -w + c], [-w + c, -w], [w - c, -w], [w, -w + c], [w, w - c], [w - c, w], [-w + c, w], [-w, w - c]].map(([x, y]) => [x * s, y * s, h]);
  kit.add(loft([outline(0.93, -0.022), outline(1, -0.004), outline(1, 0.012), outline(0.94, 0.02)]), paint);
  for (const s of [1, -1]) {
    kit.box(2 * (w - c), 0.028, 0.03, paint, at(0, s * (w - 0.02), 0.028)).box(0.028, 2 * (w - c), 0.03, paint, at(s * (w - 0.02), 0, 0.028));
    kit.box(1.5 * w, 0.022, 0.026, paint, at(0, 0, 0.028, 0, 0, s * Math.PI / 4));                     // two ribs, crosswise
    kit.box(1.4 * w, 0.018, 0.05, DARK, at(0, s * w * 0.55, -0.045)).box(0.018, 0.9 * w, 0.05, DARK, at(s * w * 0.55, 0, -0.045));
  }
  kit.post(b ? 0.092 : 0.07, b ? 0.072 : 0.055, 0.042, DARK, at(0, 0, 0.04), 12).post(b ? 0.045 : 0.033, b ? 0.045 : 0.033, 0.006, HOLE, at(0, 0, 0.063), 10);
  kit.handled(() => { for (const s of [1, -1]) kit.box(0.014, 0.1, 0.014, STEEL, at(-w + 0.055, 0, 0.055)).box(0.014, 0.014, 0.04, STEEL, at(-w + 0.055, s * 0.05, 0.035)); });
}

/** The bipod, hinged at the collar (the origin): two legs that lie together when it is carried and spread when it stands. */
function bipod(kit, paint, rest, collar, b) {
  const thick = b ? 0.022 : 0.015, ahead = b ? 0.34 : 0.3, out = b ? 0.29 : 0.22;
  kit.box(0.075, 0.07, 0.055, DARK, at()).rod(0.016, 0.016, b ? 0.14 : 0.11, STEEL, at(0, 0, 0, 0, 0, Math.PI / 2), 8);
  const long = Math.hypot(ahead, out, collar[2]);
  return [1, -1].map((s) => {
    const leg = new Kit();
    leg.rod(thick, thick * 0.85, long * 0.62, paint, at(long * 0.31), 8).rod(thick * 0.7, thick * 0.7, long * 0.38, BRIGHT, at(long * 0.8), 7).rod(thick * 1.3, thick * 1.3, 0.045, DARK, at(long * 0.6), 8);
    // A shoe that lies flat when the leg stands.
    const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(ahead, s * out, -collar[2]).normalize());
    const flat = new THREE.Matrix4().makeRotationFromQuaternion(q.invert()).setPosition(long, 0, 0);
    leg.box(b ? 0.085 : 0.06, b ? 0.085 : 0.06, 0.016, STEEL, flat).post(thick * 0.9, thick * 0.6, 0.025, STEEL, flat.clone().multiply(at(0, 0, 0.018)), 7);
    return { kit: leg, name: 'leg', pose: (m, now, off) => {
      const zc = collar[2] + (b ? 0.6 : 0.42) * (Math.sin(now.rise) - Math.sin(rest));
      const to = new THREE.Vector3(ahead, s * out, -zc), stretch = mix(1, to.length() / long, off);
      const open = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), to.normalize());
      const shut = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), s * 0.02);
      m.compose(new THREE.Vector3(0, s * mix(0.026, 0.045, off), 0), shut.slerp(open, off), new THREE.Vector3(stretch, 1, 1));
    } };
  });
}

/** A mortar bomb with its nose along x, its middle at the origin. */
function bomb(kit, b) {
  const k = b ? 1.35 : 1, put = (x, r0, r1, l, color) => kit.rod(r0 * k, r1 * k, l * k, color, at(x * k), 10);
  put(0.012, 0.018, 0.029, 0.05, OLIVE); put(0.062, 0.029, 0.029, 0.05, OLIVE); put(0.11, 0.029, 0.013, 0.046, OLIVE); put(0.145, 0.012, 0.005, 0.025, BRASS); put(-0.045, 0.01, 0.01, 0.07, STEEL);
  for (const a of [0, Math.PI / 2]) kit.box(0.04 * k, 0.052 * k, 0.004, STEEL, at(-0.07 * k, 0, 0, a));
  put(0.064, 0.0305, 0.0305, 0.008, BRASS);
}

/** A box of mortar bombs, its foot at the origin: a lid that is shut on the move, and in it bombs with their noses up. */
function bombs(kit, b, spare = false) {
  kit.box(0.34, 0.17, 0.012, BOX, at(0, 0, 0.006));
  for (const s of [1, -1]) kit.box(0.34, 0.012, 0.23, BOX, at(0, s * 0.079, 0.12)).box(0.012, 0.17, 0.23, BOX, at(s * 0.164, 0, 0.12)).box(0.022, 0.182, 0.235, DARK, at(s * 0.12, 0, 0.12));
  kit.box(0.31, 0.14, 0.006, HOLE, at(0, 0, 0.15));
  for (const x of [-0.1, 0, 0.1]) for (const y of [-0.036, 0.036]) if (x !== 0 || y > 0) {
    const k = b ? 1.15 : 1;
    kit.post(0.026 * k, 0.026 * k, 0.05, OLIVE, at(x, y, 0.17), 8).post(0.026 * k, 0.011, 0.04, OLIVE, at(x, y, 0.213), 8).post(0.011, 0.005, 0.014, BRASS, at(x, y, 0.232), 7);
  }
  const lid = new Kit();
  lid.box(0.35, 0.18, 0.012, OLIVE, at(0, -0.09, 0.034)).box(0.35, 0.012, 0.04, BOX, at(0, -0.174, 0.02)).box(0.35, 0.012, 0.04, BOX, at(0, -0.006, 0.02));
  for (const s of [1, -1]) lid.box(0.012, 0.18, 0.04, BOX, at(s * 0.169, -0.09, 0.02));
  lid.handled(() => lid.box(0.11, 0.022, 0.016, LEATHER, at(0, -0.09, 0.052)));
  return [{ kit: lid, name: 'lid', pose: (m, now) => m.copy(at(0, 0.088, 0.232)).multiply(at(0, 0, 0, spare ? 0 : -2.0 * part(now.up, 0.9, 0.99))) }];
}

/** The head of the tripod with the arc the gun turns on, and its three legs, folded together along x when carried. */
function tripod(kit, paint, head, b) {
  const thick = b ? 0.029 : 0.02;
  kit.post(b ? 0.07 : 0.048, b ? 0.055 : 0.036, b ? 0.075 : 0.055, paint, at(0, 0, -0.012), 12).box(b ? 0.17 : 0.13, b ? 0.13 : 0.1, 0.018, DARK, at(0, 0, 0.022));
  for (const s of [1, -1]) kit.box(0.09, 0.014, b ? 0.07 : 0.066, paint, at(0, s * (b ? 0.062 : 0.045), 0.06));
  kit.rod(0.011, 0.011, b ? 0.155 : 0.12, STEEL, at(0, 0, b ? 0.092 : 0.078, 0, 0, Math.PI / 2), 7);
  const R = 0.15, half = 0.6;
  kit.add(new THREE.TorusGeometry(R, 0.01, 6, 14, half * 2).rotateZ(Math.PI - half), STEEL);
  for (const s of [1, -1]) kit.box(R, 0.016, 0.012, STEEL, at(-R / 2 * Math.cos(half), s * R / 2 * Math.sin(half), 0, 0, 0, -s * half));
  const legs = [[0.42, 0.37, [0, 0.036, 0]], [0.42, -0.37, [0, -0.036, 0]], [-0.38, 0, [0, 0, -0.042]]];
  return legs.map(([x, y, side]) => {
    const to = new THREE.Vector3(x, y, 0.028 - head[2]), long = to.length(), leg = new Kit();
    const yaw = Math.atan2(to.y, to.x), pitch = -Math.atan2(to.z, Math.hypot(to.x, to.y));
    const open = new THREE.Quaternion().setFromRotationMatrix(at(0, 0, 0, 0, 0, yaw).multiply(at(0, 0, 0, 0, pitch)));
    leg.rod(thick, thick * 0.9, long * 0.56, paint, at(long * 0.28), 8).rod(thick * 0.7, thick * 0.7, long * 0.44, BRIGHT, at(long * 0.77), 8).rod(thick * 1.3, thick * 1.3, 0.05, DARK, at(long * 0.55), 8);
    // A broad shoe that lies flat on the ground when the leg stands, with a spike under it.
    const flat = new THREE.Matrix4().makeRotationFromQuaternion(open.clone().invert().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), yaw))).setPosition(long, 0, 0);
    leg.box(b ? 0.14 : 0.095, b ? 0.11 : 0.08, 0.02, STEEL, flat.clone().multiply(at(0, 0, -0.016))).post(0.008, 0.016, 0.03, STEEL, flat.clone().multiply(at(0, 0, -0.038)), 6);
    return { kit: leg, name: 'leg', pose: (m, now, off) => {
      const k = part(off, 0.25, 0.95), shut = new THREE.Quaternion();
      m.compose(new THREE.Vector3(...side).multiplyScalar(b ? 1.4 : 1), shut.slerp(open, k), new THREE.Vector3(1, 1, 1));
    } };
  });
}

/** The receiver both guns are built round, its grips behind and its sights on top. */
function receiver(kit, paint, wide, high, sight) {
  kit.box(0.33, wide, high, paint, at(-0.155)).box(0.17, wide + 0.01, 0.022, DARK, at(-0.1, 0, high / 2 + 0.008)).box(0.028, wide + 0.02, high + 0.02, DARK, at(-0.33));
  kit.handled(() => { for (const s of [1, -1]) kit.box(0.085, 0.02, 0.02, DARK, at(-0.368, s * 0.043, 0.035)).box(0.085, 0.02, 0.02, DARK, at(-0.368, s * 0.043, -0.035)).post(0.017, 0.017, 0.1, WOOD, at(-0.41, s * 0.043), 8); });
  // The rear sight: a leaf with a slot. The line from it to the post in front is what the gunner looks along.
  for (const s of [1, -1]) kit.box(0.014, 0.012, 0.045, DARK, at(-0.29, s * 0.015, sight - 0.015));
  kit.box(0.02, 0.05, 0.012, DARK, at(-0.29, 0, sight - 0.043)).box(0.014, 0.012, sight - 0.035 - high / 2, DARK, at(-0.29, 0, (sight - 0.035 + high / 2) / 2));
  kit.rod(0.01, 0.01, 0.06, DARK, at(-0.1, -wide / 2 - 0.025, 0.02, 0, 0, Math.PI / 2), 7).box(0.02, 0.02, 0.028, WOOD, at(-0.1, -wide / 2 - 0.06, 0.02));
}

/** The light gun: a slim barrel in a sleeve with rows of holes, cooled by the air. */
function airGun(kit, paint, { length }) {
  receiver(kit, paint, 0.07, 0.11, 0.12);
  kit.rod(0.035, 0.035, length * 0.72, paint, at(length * 0.36 + 0.01), 12).rod(0.014, 0.014, length * 0.26, DARK, at(length * 0.84), 8).rod(0.018, 0.03, 0.065, DARK, at(length - 0.032), 10);
  for (const x of [0.03, length * 0.72]) kit.rod(0.042, 0.042, 0.026, DARK, at(x), 12);
  for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) {
    const a = j * Math.PI / 3 + (i % 2) * Math.PI / 6;
    kit.box(0.038, 0.016, 0.004, HOLE, at(0.085 + i * 0.066, -Math.sin(a) * 0.0345, Math.cos(a) * 0.0345, a));
  }
  kit.box(0.012, 0.01, 0.082, DARK, at(length * 0.72, 0, 0.08)).box(0.03, 0.02, 0.012, DARK, at(length * 0.72, 0, 0.043));
}

/** The heavy gun: a thick jacket full of water round its barrel. */
function waterGun(kit, paint, { length }) {
  receiver(kit, paint, 0.095, 0.14, 0.15);
  const end = length - 0.09;
  kit.rod(0.072, 0.072, end - 0.02, paint, at(end / 2 + 0.01), 16).rod(0.014, 0.014, 0.1, DARK, at(length - 0.05), 8).rod(0.022, 0.033, 0.055, DARK, at(length - 0.028), 10);
  for (const x of [0.02, end * 0.52, end]) kit.rod(0.081, 0.081, 0.028, DARK, at(x), 16);
  kit.post(0.02, 0.02, 0.03, DARK, at(0.09, 0, 0.082), 8).post(0.026, 0.026, 0.012, STEEL, at(0.09, 0, 0.1), 8);
  kit.post(0.018, 0.018, 0.035, STEEL, at(0.46, -0.035, -0.072), 8);                       // where the hose goes in
  kit.box(0.012, 0.01, 0.08, DARK, at(end, 0, 0.11)).box(0.035, 0.03, 0.02, DARK, at(end, 0, 0.075));
  kit.handled(() => kit.box(0.12, 0.028, 0.024, STEEL, at(0.3, 0, -0.103)));             // a grip under it, to carry it by
  for (const x of [0.25, 0.35]) kit.box(0.014, 0.022, 0.035, STEEL, at(x, 0, -0.08));
}

/** The can the heavy gun's water steams back into. */
function waterCan(kit, paint) {
  kit.box(0.2, 0.12, 0.24, paint, at(0, 0, 0.12)).box(0.206, 0.126, 0.02, DARK, at(0, 0, 0.05)).box(0.206, 0.126, 0.02, DARK, at(0, 0, 0.19));
  kit.post(0.024, 0.024, 0.04, DARK, at(0.055, 0, 0.26), 9);
  kit.handled(() => kit.box(0.11, 0.022, 0.016, STEEL, at(-0.02, 0, 0.298)).box(0.012, 0.022, 0.05, STEEL, at(-0.069, 0, 0.268)).box(0.012, 0.022, 0.05, STEEL, at(0.029, 0, 0.268)));
}

/** One round of the belt, pointing along x, with its piece of the belt; the belt runs the way of y. */
function link(kit) {
  kit.rod(0.0065, 0.0065, 0.05, BRASS, at(), 6).rod(0.006, 0.0015, 0.024, '#8a5a3a', at(0.037), 6).box(0.024, 0.019, 0.006, DARK, at(-0.008, 0, -0.006));
}

/** A box of belted rounds, its foot at the origin; its lid is shut on the move. */
function ammunition(kit, spare = false) {
  kit.box(0.28, 0.11, 0.012, BOX, at(0, 0, 0.006));
  for (const s of [1, -1]) kit.box(0.28, 0.012, 0.19, BOX, at(0, s * 0.049, 0.1)).box(0.012, 0.11, 0.19, BOX, at(s * 0.134, 0, 0.1));
  kit.box(0.288, 0.118, 0.016, OLIVE, at(0, 0, 0.04)).box(0.25, 0.085, 0.006, HOLE, at(0, 0, 0.16)).box(0.012, 0.04, 0.07, STEEL, at(0.146, 0, 0.14));
  for (let i = 0; i < 9; i++) kit.rod(0.0065, 0.0065, 0.06, BRASS, at(-0.02, -0.032 + i * 0.008, 0.168 + (i % 2) * 0.006), 6);
  const lid = new Kit();
  lid.box(0.29, 0.12, 0.016, OLIVE, at(0, -0.06, 0.012)).handled(() => lid.box(0.1, 0.022, 0.016, LEATHER, at(0, -0.06, 0.04)).box(0.012, 0.022, 0.03, STEEL, at(-0.05, -0.06, 0.03)).box(0.012, 0.022, 0.03, STEEL, at(0.05, -0.06, 0.03)));
  return [{ kit: lid, name: 'lid', pose: (m, now) => m.copy(at(0, 0.058, 0.196)).multiply(at(0, 0, 0, spare ? 0 : -2.3 * part(now.up, 0.9, 0.99))) }];
}

// ---- the team --------------------------------------------------------------------

export class Team3D extends Drawn3D {
  /** `kind` and `version` are of SIZES: a weapon with `team`. A version that starts with `b ` is the weapon's other drawing. */
  constructor(kind, color, { id = 'a1', version = SIZES[kind].versions[0] } = {}) {
    super(id, color, 0);
    const weapon = version.startsWith('b ') ? 'b' : 'a';
    this.size = sizeOf(kind, weapon); this.kind = kind; this.version = version; this.weapon = weapon;
    const paint = new THREE.Color(OLIVE).lerp(new THREE.Color(color), 0.16);
    Object.assign(this, TEAMS[kind](this.size.gun, weapon));
    this.byName = {};
    for (const p of this.pieces) {
      this.byName[p.name] = p;
      if (p.links) {                  // a belt or a hose: one link, laid along a curve
        const kit = new Kit();
        p.make(kit, paint);
        p.mesh = new THREE.InstancedMesh(kit.geometry(p.group ?? TURRET), this.material, p.links);
        p.mesh.frustumCulled = false; p.mesh.castShadow = true; this.frame.add(p.mesh);
      } else {
        const kit = new Kit(), more = p.make(kit, paint) || [];
        p.mesh = this._mesh(kit, this.frame, p.group ?? TURRET);
        p.turns = more.map(({ kit: k, name, pose }) => { const mesh = this._mesh(k, p.mesh, p.group ?? TURRET); mesh.name = name; mesh.matrixAutoUpdate = false; return { mesh, pose }; });
      }
      p.mesh.name = p.name; p.mesh.matrixAutoUpdate = false;
      p.now = p.mesh.matrix;
    }
    this.grime.uMuzzle.value = this.size.gun.length;
    this.rig = new Rig(); this.meshes = {};
    const shapes = partsOf(color);
    for (const name of WORN) {
      const mesh = new THREE.InstancedMesh(shapes[PIECE[name] || name], cloth, this.men.length * (TWICE.includes(name) ? 2 : 1));
      mesh.name = 'man'; mesh.castShadow = true; mesh.frustumCulled = false;
      this.frame.add(mesh); this.meshes[name] = mesh;
    }
    const seed = (id.charCodeAt(0) || 0) * 7 + (parseInt(id.slice(1), 10) || 0) * 31 + kind.length;
    this.men.forEach((man, i) => {
      man.looks = looksOf(i, seed);
      man.P = new Float32Array(SIZE); man.root = new THREE.Matrix4(); man.back = new THREE.Matrix4(); man.chest = new THREE.Matrix4(); man.holds = [null, null];
      man.worn = 0.9 + 0.2 * noise(i + 5, seed + 6); man.warm = 0.06 * (noise(i + 9, seed + 8) - 0.5);
    });
    this.row = new Float32Array(SIZE);
    this.update({ pos: [0, 0, 0], rot: [1, 0, 0, 0], left: 0 });
  }

  /** Show it: see the head of this file. */
  update(pose, use = FRESH, up = HOW[this.version.replace(/^b /, '')], how = {}) {
    how ||= {};
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    const { gun } = this.size, ready = up >= 1;
    const now = this.now = {
      up, turn: clamp(pose.turret || 0, -gun.traverse * RAD, gun.traverse * RAD) * part(up, 0.85, 1),
      rise: mix(gun.rest * RAD, pose.gun ? clamp(pose.gun, gun.elevation[0] * RAD, gun.elevation[1] * RAD) : gun.rest * RAD, part(up, 0.85, 1)),
      since: ready && how.since >= 0 ? how.since : Infinity, until: ready && how.until >= 0 ? how.until : Infinity,
      walked: pose.left || 0, speed: how.speed ?? 1.1, gait: how.gait,
    };
    this.cycle?.(now);
    this.men.forEach((man, i) => this._body(man, i));
    for (const p of this.pieces) if (!p.links) this._piece(p, now);
    for (const p of this.pieces) if (p.links) this._chain(p, now);
    for (const name of WORN) this.meshes[name].count = 0;
    this.men.forEach((man) => this._man(man));
    for (const name of WORN) {
      const mesh = this.meshes[name];
      mesh.instanceMatrix.needsUpdate = true; mesh.visible = mesh.count > 0;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    this._use(use);
  }

  /** Where a man stands and how, with his hands as they swing when empty. On the way up he walks to where he puts his piece down,
   * gets down, and then moves to where he serves the weapon from. */
  _body(man, i) {
    const { now } = this, P = man.P, { up } = now, tall = man.looks.tall;
    const [g0, g1] = man.go, [d0, d1] = man.down, [s0, s1] = man.shift;
    const go = part(up, g0, g1), down = part(up, d0, d1), shift = part(up, s0, s1);
    const a = BODY[man.load], b = BODY[man.drop.body], c = BODY[man.body];
    P.fill(0);
    const rest = part(up, ...(man.rest || man.shift));
    for (let k = 0; k < 11; k++) P[k] = mix(mix(a[k], b[k], down), c[k], rest);
    man.turned = now.turn * (man.swings || 0);
    man.adjust?.(P, now, man);
    let bow = 0;                              // over what he sets down
    for (const p of this.pieces) if (p.on === i && p.off) bow = Math.max(bow, Math.sin(Math.PI * part(up, p.off[0] - 0.05, p.off[1] + 0.06)));
    P[LEAN] += bow * 0.6 * (1 - P[LYING]);
    // Where he is, and how far along his stride.
    const [x0, y0] = man.march, [x1, y1, t1] = man.drop.at, [x2, y2, t2] = man.post;
    const [vx, vy] = man.via || [0, 0], bend = Math.sin(Math.PI * shift);      // a way round, where the straight one is through the weapon
    let x = mix(mix(x0, x1, go), x2, shift) + vx * bend, y = mix(mix(y0, y1, go), y2, shift) + vy * bend, yaw = mix(mix(0, t1, go), t2, shift);
    if (man.turned) {                        // round the weapon's pivot with it
      const [px, py] = this.pivot, co = Math.cos(man.turned), si = Math.sin(man.turned), dx = x - px, dy = y - py;
      x = px + dx * co - dy * si; y = py + dx * si + dy * co; yaw += man.turned;
    }
    const goes = clamp((now.speed - 0.15) / 0.5) * (1 - part(up, 0, 0.12));
    // Between his places he steps too, as far as he has come.
    const stepping = Math.max(Math.sin(Math.PI * go), Math.sin(Math.PI * shift) * (man.body === 'sit' ? 0 : 1)) * 0.8 * (1 - down);
    const own = Math.hypot(x1 - x0, y1 - y0) * go + Math.hypot(x2 - x1, y2 - y1) * shift;
    const speed = goes > 0 ? now.speed : 0.9, phase = (now.gait ?? now.walked / (strideAt(speed) * tall)) + own / strideAt(0.9) + i * 0.37;
    const k = Math.max(goes, stepping);
    if (k > 0) stride(P, phase, speed, k);
    settle(P, 0.03);
    man.swing = Math.cos(phase * Math.PI * 2) * (goes * (0.35 + 0.65 * clamp((now.speed - 0.4) / 3)));
    man.root.compose(V.set(x, y, 0), from.q.setFromAxisAngle(W.set(0, 0, 1), yaw), from.s.setScalar(tall));
    man.back.copy(man.root).invert();
    man.chest.copy(man.root).multiply(M.makeTranslation(0, 0, P[HZ])).multiply(N.makeRotationZ(P[TURN])).multiply(M.makeRotationY(P[LEAN]));
    // Empty hands.
    const walking = goes, sw = man.swing;
    [LX, RX].forEach((h, side) => {
      const s = side ? -1 : 1;
      P[h] = mix(0.3, 0.05 - s * 0.26 * sw, walking); P[h + 1] = s * mix(0.2, 0.3, walking); P[h + 2] = P[HZ] + mix(0.12, 0.02 + 0.06 * Math.abs(sw), walking);
    });
  }

  /** Where a piece is: on the man who carries it, standing where it belongs, or on the way. */
  _piece(p, now) {
    const off = p.off ? part(now.up, ...p.off) : 1, man = this.men[p.on];
    const stands = p.up(now, this);
    if (off < 1 && p.on !== undefined) {
      if (p.held !== undefined) {           // hangs from his hand
        const h = p.held ? RX : LX, P = man.P, s = p.held ? -1 : 1;
        P[h] = 0.02 + 0.05 * man.swing * -s; P[h + 1] = s * 0.285; P[h + 2] = P[HZ] - 0.075;
        V.set(P[h], P[h + 1], P[h + 2]).applyMatrix4(man.root);
        N.copy(man.root).multiply(M.makeTranslation(P[h], P[h + 1], P[h + 2])).decompose(from.p, from.q, from.s);
        N.compose(V, from.q, from.s.set(1, 1, 1)).multiply(M.makeTranslation(-p.grips[p.held][0], -p.grips[p.held][1], -p.grips[p.held][2]));
      } else { N.copy(man.chest).multiply(p.there); N.decompose(from.p, from.q, from.s); N.compose(from.p, from.q, from.s.set(1, 1, 1)); }
      if (p.lift) W.set(...p.lift).transformDirection(man.root).multiplyScalar(Math.hypot(...p.lift));
      between(N, stands, off, p.now, p.lift ? W.clone() : null);
    } else p.now.copy(stands);
    p.mesh.visible = p.shows ? p.shows(now) : true;
    for (const { mesh, pose } of p.turns) pose(mesh.matrix, now, off);
    p.mesh.matrixWorldNeedsUpdate = true;
  }

  /** A belt or a hose between two points that move. */
  _chain(p, now) {
    p.mesh.visible = p.shows(now);
    const points = p.curve(now, this), curve = p.path = new THREE.CatmullRomCurve3(points), length = curve.getLength(), step = p.pitch || length / p.links;
    const count = Math.min(p.links, Math.floor(length / step)), shift = p.moves ? p.moves(now) : 0;
    for (let i = 0; i < count; i++) {
      const u = clamp((i + shift) / count), at_ = curve.getPointAt(u), way = curve.getTangentAt(u);
      p.mesh.setMatrixAt(i, M.compose(at_, from.q.setFromUnitVectors(W.set(0, 1, 0), way), from.s.set(1, 1, 1)));
    }
    p.mesh.count = count; p.mesh.instanceMatrix.needsUpdate = true;
  }

  /** A point of a hold, in the team's frame: on a piece, on the ground of the team, or in the man's own frame. */
  _point(man, hold, out) {
    if (hold.on) return out.set(...hold.p).applyMatrix4(this.byName[hold.on].now);
    if (hold.chain) return out.copy(this.byName[hold.chain].path.getPointAt(hold.u));
    if (hold.at) return out.set(...hold.at);
    return out.set(...hold.own).applyMatrix4(man.root);
  }

  /** His hands, his rifle, and the man himself on the meshes. */
  _man(man) {
    const { now, rig } = this, P = man.P, { up } = now, shift = part(up, ...man.shift);
    // A slung rifle, and for one who watches with it, the rifle in his hands.
    if (man.rifle) {
      V.set(-0.17, 0.215, -0.1).applyMatrix4(M.copy(man.back).multiply(man.chest));
      const slung = [V.x, V.y, V.z, -1.47 + P[LEAN], 0, 0.3];
      if (man.watches) {
        const row = this.row;
        row.fill(0); posture(row, 3, 'rifle', 1, 0, false, { a: 0, b: 0 });
        const k = part(up, 0.72, 0.95);
        [GX, GY, GZ, GP, GYAW, GROLL].forEach((n, j) => { P[n] = mix(slung[j], row[n], k); });
        P[GY] -= 0.3 * Math.sin(Math.PI * k);
      } else [GX, GY, GZ, GP, GYAW, GROLL].forEach((n, j) => { P[n] = slung[j]; });
    }
    [LX, RX].forEach((h, side) => {
      const s = side ? -1 : 1;
      V.set(P[h], P[h + 1], P[h + 2]).applyMatrix4(man.root);                 // empty
      // The piece he carried in this hand, or lifts off: the hand stays on it until it stands.
      let held = 0;
      for (const p of this.pieces) {
        if (p.on === undefined || this.men[p.on] !== man || !p.grips?.[side]) continue;
        const [a, b] = p.off, on = (p.held !== undefined || p.carried?.includes(side) ? 1 : part(up, a - 0.1, a)) * (1 - part(up, b, b + 0.08));
        if (on > held) { held = on; W.set(...p.grips[side]).applyMatrix4(p.now); V.lerp(W, on); }
      }
      let work = man.working?.(side, man) || man.hands[side];
      const k = part(up, ...(man.takes || [man.shift[0], man.shift[1]]));
      man.holds[side] = held === 1 ? V.clone() : null;
      if (work.rifle !== undefined) {           // on his own rifle
        const along = work.rifle, c = Math.cos(P[GP]);
        W.set(P[GX] + Math.cos(P[GYAW]) * c * along, P[GY] + Math.sin(P[GYAW]) * c * along, P[GZ] - Math.sin(P[GP]) * along - 0.03).applyMatrix4(man.root);
      } else this._point(man, work, W);
      if (k > 0 && held < 1) V.lerp(W, k * (1 - held));
      if (k === 1 && held === 0) man.holds[side] = W.clone();
      V.applyMatrix4(man.back);
      P[h] = V.x; P[h + 1] = V.y; P[h + 2] = V.z;
      if (k > 0 && k < 1) P[h + 1] += s * 0.04 * Math.sin(Math.PI * k);
    });
    this._draw(man, shift);
  }

  _draw(man) {
    const { rig, meshes } = this, { looks } = man;
    rig.P.set(man.P); rig.root.copy(man.root); rig.broad = looks.broad;
    const worn = man.worn, warm = man.warm;
    COLOR.setRGB(worn + warm, worn, worn - warm); SKIN.setRGB(...looks.skin);
    const out = {
      body: looks.open ? [meshes.body, meshes.open] : meshes.body, head: [meshes.head, meshes.face], thigh: meshes.thigh, shin: meshes.shin,
      upper: looks.rolled ? meshes.rolled : meshes.upper, fore: [looks.rolled ? meshes.bare : meshes.fore, meshes.hand], rifle: meshes.rifle,
    };
    for (const set of [out.body, out.head, out.thigh, out.shin, out.upper, out.fore]) for (const mesh of Array.isArray(set) ? set : [set]) {
      const color = mesh === meshes.face || mesh === meshes.hand || mesh === meshes.bare ? SKIN : COLOR;
      mesh.setColorAt(mesh.count, color);
      if (set !== out.body && set !== out.head) mesh.setColorAt(mesh.count + 1, color);
    }
    rig._body(out, man.rifle ? 'rifle' : null, clamp(man.P[LYING]), man.look?.(man) || 0);
    if (man.pack && looks.packed) rig._put(meshes[man.pack], rig.trunk);
  }
}

const COLOR = new THREE.Color(), SKIN = new THREE.Color();
