// Infantry (contracts 12.10): every man of a side is drawn in one go, as a few
// instanced meshes (body, helmet, face, thighs, shins, arms, hands and what he
// carries), so a side is about fifteen draws however many squads it has. What the parts look
// like is in men.js. Where each man is, how he stands and which way he looks come
// from `replay.menAt`; everything else is worked out here from the time shown and
// the man's own number, so scrubbing gives the same picture.
//
// A man is built in his own frame: feet at the origin, x the way he looks, y to
// his left, z up. A pose is a row of numbers (`P` below): the hips, the chest,
// the legs, where his weapon is and where his hands are. A change of pose is the
// way from one row to another.

import * as THREE from '../vendor/three.module.min.js';
import { LIMB, SOLE, THIGH } from './bodies.js';
import { partsOf } from './men.js';
import { Kit } from './shapes.js';
import { HEAVY, lastAt, noise, shotDelay, strideAt } from './replay.js';

const CAP = 128;                  // men a side can show
const NOTHING = new Kit().geometry();                    // a piece that a dress does not have
const HIP = 0.092, SHOULDER = 0.185, CHEST = 0.487, NECK = 0.595;

// The row of numbers. `P` names its places, for those who pose a man of their own.
const HZ = 0, LEAN = 1, THA = 2, THB = 3, KNA = 4, KNB = 5, ROLL = 6, LYING = 7, SPLAY = 8, TWIST = 9,
  GX = 10, GY = 11, GZ = 12, GP = 13, GYAW = 14, GROLL = 15, LX = 16, LY = 17, LZ = 18, RX = 19, RY = 20, RZ = 21, HEAD = 22, TURN = 23, SIZE = 24;         // TURN: his chest against his hips, about the vertical

//                hips  lean   thighs        knees       roll lying splay twist head
const STAND = [0.865, 0.05, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.09, 0, 0.05];
const RUN = [0.825, 0.3, -0.05, 0.05, 0.35, 0.35, 0, 0, 0.04, 0, 0.1];
const KNEEL = [0.53, 0.17, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, 0.08];
const PRONE = [0.16, 1.34, 1.52, 1.56, 0.06, 0.1, 0, 1, 0.24, 0, 0.15];
const CRAWL = [0.17, 1.43, 1.36, 1.58, 0.55, 0.1, 0, 1, 0.3, 0, 0.3];
const FALLEN = [        // on his face, on his back, on his side, on his back over his pack
  [0.14, 1.55, 1.55, 1.5, 0.05, 0.55, 0.12, 1, 0.42, 0.5, 1.5],
  [0.14, -1.52, -1.54, -2.1, 0.04, 1.4, -0.1, 1, 0.28, -0.6, -1.45],
  [0.2, 1.28, 1.0, 1.55, 1.25, 0.6, 1.35, 1, 0.05, 0.8, 1.1],
  [0.14, -1.24, -1.54, -2.1, 0.04, 1.4, -0.1, 1, 0.28, -0.35, -1.75],
];
// Where the hands of the fallen lie, for each way of falling: left x, y, z, right x, y, z.
const SPRAWL = [[0.85, 0.36, 0.05, 0.2, -0.45, 0.05], [-0.25, 0.6, 0.05, -0.55, -0.5, 0.05], [0.45, -0.05, 0.08, 0.3, -0.4, 0.05], [-0.1, 0.55, 0.05, -0.35, -0.5, 0.05]];

export const P_AT = { HZ, LEAN, THA, THB, KNA, KNB, ROLL, LYING, SPLAY, TWIST, GX, GY, GZ, GP, GYAW, GROLL, LX, LY, LZ, RX, RY, RZ, HEAD, TURN, SIZE };

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const ease = (k) => k * k * (3 - 2 * k);

function body(P, row) {
  P[HZ] = row[0]; P[LEAN] = row[1]; P[THA] = row[2]; P[THB] = row[3]; P[KNA] = row[4]; P[KNB] = row[5];
  P[ROLL] = row[6]; P[LYING] = row[7]; P[SPLAY] = row[8]; P[TWIST] = row[9]; P[HEAD] = row[10];
}
function weapon(P, x, y, z, pitch, yaw, roll = 0) { P[GX] = x; P[GY] = y; P[GZ] = z; P[GP] = pitch; P[GYAW] = yaw; P[GROLL] = roll; }
function left(P, x, y, z) { P[LX] = x; P[LY] = y; P[LZ] = z; }
function right(P, x, y, z) { P[RX] = x; P[RY] = y; P[RZ] = z; }
/** A hand on the weapon: `along` from the grip, the way it points. */
function hold(P, hand, along, down = 0.03) {
  const c = Math.cos(P[GP]), x = P[GX] + Math.cos(P[GYAW]) * c * along, y = P[GY] + Math.sin(P[GYAW]) * c * along;
  hand(P, x, y, P[GZ] - Math.sin(P[GP]) * along - down);
}

/** The row for a man in pose `pose` (0 stand, 1 run, 2 kneel, 3 lie, 4 down) with `gun` in his hands. `aim` is how
 * much his squad is firing; `shoulder` that he has a launcher up; `v` is his own numbers: v.a, v.b from -0.5 to 0.5,
 * v.way the way he falls, v.sw the swing of a free arm, v.stroke of a crawl. */
export function posture(P, pose, gun, aim, crawl, shoulder, v) {
  if (pose === 4) {
    body(P, FALLEN[v.way]);
    P[TWIST] += v.a * 0.9;
    const h = SPRAWL[v.way];
    left(P, h[0] + v.b * 0.3, h[1] + v.a * 0.2, h[2]); right(P, h[3] + v.a * 0.3, h[4] - v.b * 0.2, h[5]);
    // What he carried lies beside him.
    const legs = gun === 'mg' || gun === 'at_rifle';          // it lies on one leg of its bipod
    weapon(P, -0.1 + v.a * 0.7, (v.b < 0 ? -1 : 1) * (0.55 + Math.abs(v.a) * 0.25), gun === 'rocket' ? 0.09 : legs ? 0.13 : 0.05, 0, v.b * 3.6, legs ? 1.35 : 1.57);
    return P;
  }
  if (pose === 3) {
    body(P, PRONE);
    if (crawl > 0) for (let i = 0; i < SIZE - 1; i++) { if (i < TWIST) P[i] += (CRAWL[i] - PRONE[i]) * crawl; }
    if (gun === 'rocket') {
      weapon(P, 0.15, -0.36, 0.1, 0, 0.08, 0.3);
      left(P, 0.82, 0.18, 0.07); right(P, 0.5, -0.33, 0.09);
    } else {
      const high = gun === 'mg' || gun === 'at_rifle' ? 0.26 : 0.21;
      weapon(P, 0.72 - 0.1 * crawl, -0.08 - 0.18 * crawl, high - (high - 0.1) * crawl, 0, 0.35 * crawl);
      hold(P, right, 0); hold(P, left, 0.28);
    }
    if (crawl > 0) {        // the free hand reaches forward in turn
      P[LX] += (0.88 + 0.14 * v.stroke - P[LX]) * crawl; P[LY] += (0.22 - P[LY]) * crawl; P[LZ] += (0.05 - P[LZ]) * crawl;
      P[RX] -= 0.1 * v.stroke * crawl;
    }
    return P;
  }
  body(P, pose === 1 ? RUN : pose === 2 ? KNEEL : STAND);
  const hz = P[HZ];
  if (gun === 'rocket') {
    if (shoulder) {
      weapon(P, 0.02, -0.19, hz + 0.66 + (pose === 1 ? -0.05 : 0), 0, 0);
      right(P, P[GX] + 0.14, P[GY], P[GZ] - 0.13); left(P, P[GX] + 0.42, P[GY] + 0.06, P[GZ] - 0.11);
    } else {                // slung across the back, the arms free
      const c = Math.cos(P[LEAN]), s = Math.sin(P[LEAN]);
      weapon(P, -0.3 * c + 0.33 * s, 0, hz + 0.3 * s + 0.33 * c, -0.92, Math.PI / 2);
      left(P, 0.06 - 0.28 * v.sw, 0.3, hz + 0.02 + 0.08 * Math.abs(v.sw)); right(P, 0.06 + 0.28 * v.sw, -0.3, hz + 0.02 + 0.08 * Math.abs(v.sw));
    }
  } else if (gun === 'at_rifle' && pose !== 2) {        // over the right shoulder, the barrel behind him
    weapon(P, 0.3, -0.21, hz + 0.47, -0.3, Math.PI + v.a * 0.1);
    right(P, P[GX] - 0.02, P[GY] - 0.03, P[GZ] - 0.02); left(P, 0.08 - 0.25 * v.sw, 0.3, hz + 0.05);
  } else if (pose === 2) {
    const k = gun === 'at_rifle' ? 0 : 0.4 + 0.6 * aim;
    weapon(P, 0.17 + 0.08 * k, -0.1, 0.81 + 0.27 * k, 0.28 * (1 - k), 0.3 * (1 - k) + v.a * 0.08);
    hold(P, right, 0); hold(P, left, 0.3);
  } else if (pose === 1) {
    weapon(P, 0.2, -0.08, 1.075, -0.4 + v.b * 0.2, 0.75);
    hold(P, right, 0); hold(P, left, 0.3);
  } else {
    const k = aim, hip = gun === 'mg' ? 1 : 0;
    weapon(P, 0.13 + 0.1 * k, -0.12, 1.045 + (0.4 - 0.27 * hip) * k, (-0.45 + v.b * 0.3) * (1 - k), (0.5 + v.a * 0.4) * (1 - k));
    hold(P, right, 0); hold(P, left, 0.3);
  }
  if (gun === 'rifle') P[HEAD] += 0.12 * aim;           // his cheek goes down to the stock
  return P;
}

const TIP = 0.197, HEEL = 0.077, TOE = Math.atan2(TIP, SOLE), FOOT = Math.hypot(TIP, SOLE), SOFT = 0.04;      // knee to toe; how far a boot sinks in

/** Keep a man's legs out of the ground, as halfway between two poses: a knee that is too low lifts him, with what he
 * holds, and a boot that is too low bends the knee, so that he goes down on his knees to lie. One who is on his feet is
 * lowered if both boots are more than `most` above the ground, as at full stride. `legs`: how long his are, 1 for a rifleman's. */
export function settle(P, most = Infinity, legs = 1) {
  const lift = (by) => { P[HZ] += by; P[GZ] += by; P[LZ] += by; P[RZ] += by; };
  const knee = (leg) => P[HZ] - THIGH * legs * Math.cos(P[leg ? THB : THA]);
  const deep = 0.06 - SOFT - Math.min(knee(0), knee(1));
  if (deep > 0) lift(deep);
  let low = Infinity;
  for (let leg = 0; leg < 2; leg++) {
    const a = P[leg ? THB : THA], bend = leg ? KNB : KNA, k = knee(leg), toe = () => k - FOOT * legs * Math.cos(a + P[bend] - TOE);
    const under = -SOFT - toe();
    if (under > 0) P[bend] += (TOE + Math.acos(Math.min(1, (k + SOFT) / (FOOT * legs))) - a - P[bend]) * Math.min(1, under / 0.08);
    low = Math.min(low, k - 0.06, toe(), k - SOLE * legs * Math.cos(a + P[bend]) + HEEL * Math.sin(a + P[bend]));
  }
  if (low < -SOFT) lift(-SOFT - low); else if (low > most) lift(most - low);
  return P;
}

// ---- legs that go ---------------------------------------------------------------

const BALL = 0.11, mix = (a, b, k) => a + (b - a) * k;             // from under his ankle to the ball of his foot

/** The leg that stands on the point `on` of its sole, counted forward from the ankle, when that is `x` in front of the hip and `high` below it:
 * how far the thigh is forward, how far the knee is bent, and how far the shin leans, over 0 if his toes are up. */
function reach(x, high, on, out) {
  const long = Math.hypot(on, SOLE), d = Math.min(Math.hypot(x, high), THIGH + long - 0.002), way = Math.atan2(x, high);
  const thigh = way + Math.acos((THIGH * THIGH + d * d - long * long) / (2 * THIGH * d));
  const shin = way - Math.acos((long * long + d * d - THIGH * THIGH) / (2 * long * d)) - Math.atan2(on, SOLE);
  out[0] = thigh; out[1] = Math.max(0.04, thigh - shin); out[2] = shin;
  return out;
}

const leg = [0, 0, 0], off = [0, 0, 0], land = [0, 0, 0];

/** Put a man's legs where they are at `phase` of a stride (0 to 1, his left heel coming down at 0) when he goes at `speed`. A foot on the
 * ground stays where it is, first on its heel, then on the ball and at last on the toes, while he goes over it; the other is brought forward, the knee bent. He
 * walks with a foot always down, and runs with both off the ground between two steps. His hips are high, for his boots do not bend at the ankle. `k`: how much of this there is, 0 to 1. */
export function stride(P, phase, speed, k = 1) {
  const run = clamp01((speed - 1.2) / 2.8), far = strideAt(speed), down = 0.58 - 0.28 * run;
  const height = (p) => 0.862 - 0.008 * run + (0.01 - 0.035 * run) * Math.cos(4 * Math.PI * (p - down / 2));
  const front = Math.min(Math.max(0, down * far - TIP - HEEL) * 0.4, Math.sqrt(0.88 ** 2 - height(0) ** 2));         // no farther than his leg reaches
  const stands = (p, out) => { const x = front - far * p + HEEL, on = mix(BALL, TIP, ease(clamp01(2 * p / down - 1))); return reach(x - HEEL, height(p), -HEEL, out)[2] > 0 ? out : reach(x + on, height(p), on, out); };
  for (let side = 0; side < 2; side++) {
    const p = (((phase + side / 2) % 1) + 1) % 1;
    if (p < down) stands(p, leg);
    else {
      const u = (p - down) / (1 - down), up = 0.62 + 0.38 * run, bent = 1.05 + 0.75 * run;
      stands(down, off); stands(0, land);
      leg[0] = u < 0.7 ? mix(off[0], up, ease(u / 0.7)) : mix(up, land[0], ease((u - 0.7) / 0.3));
      leg[1] = u < 0.4 ? mix(off[1], bent, ease(u / 0.4)) : mix(bent, land[1], ease((u - 0.4) / 0.6));
    }
    const a = side ? THB : THA, b = side ? KNB : KNA;
    P[a] = mix(P[a], -leg[0], k); P[b] = mix(P[b], leg[1], k);
  }
  const by = (height(phase) - P[HZ]) * k;
  P[HZ] += by; P[GZ] += by; P[LZ] += by; P[RZ] += by;
  return P;
}

/** Turn his chest against his hips, and with it his arms and what he holds. */
function turn(P, by) {
  const c = Math.cos(by), s = Math.sin(by);
  for (const h of [GX, LX, RX]) { const x = P[h], y = P[h + 1]; P[h] = x * c - y * s; P[h + 1] = x * s + y * c; }
  P[GYAW] += by; P[TURN] += by;
}

const MESHES = ['body', 'open', 'head', 'face', 'thigh', 'shin', 'upper', 'rolled', 'fore', 'bare', 'hand', 'rifle', 'mg', 'tube', 'atr', 'pack', 'light', 'pouch', 'rounds'];
const PIECE = { head: 'helmet', fore: 'sleeve' };           // of these parts he has only a piece here: his face and hands are apart
const TWICE = ['thigh', 'shin', 'upper', 'rolled', 'fore', 'bare', 'hand'], SHADOWS = ['body', 'head', 'thigh', 'shin', 'upper', 'rolled'];
const FAIR = [1.1, 1.12, 1.15], TANNED = [0.5, 0.4, 0.33];    // the ends of the range of skins, against SKIN
const MESH_OF = { rifle: 'rifle', mg: 'mg', rocket: 'tube', at_rifle: 'atr' };

/** What tells man `m` of a squad from the others, all through the battle: how tall and how broad he is, his skin, and how he wears his jacket. */
export function looksOf(m, seed) {
  const n = (k) => noise(m + 11 + k * 5, seed + 10 + k), dark = n(2) ** 2;
  return { tall: 0.96 + 0.08 * noise(m + 3, seed + 4), broad: 0.93 + 0.15 * n(1), skin: FAIR.map((v, i) => v + (TANNED[i] - v) * dark),
    open: n(3) < 0.4, rolled: n(4) < 0.35, packed: n(5) > 0.15 };
}

/** The joints of one man: puts his parts where a row of numbers says. */
export class Rig {
  constructor() {
    const v = () => new THREE.Vector3(), m = () => new THREE.Matrix4(), q = () => new THREE.Quaternion();
    this.root = m(); this.hips = m(); this.chest = m(); this.local = m(); this.step = m(); this.world = m();
    this.quat = q(); this.tilt = q(); this.yaw = q(); this.p = v(); this.s = v(); this.one = new THREE.Vector3(1, 1, 1);
    this.up = new THREE.Vector3(0, 0, 1); this.down = new THREE.Vector3(0, 0, -1); this.dir = v();
    this.euler = new THREE.Euler(0, 0, 0, 'ZYX');
    this.P = new Float32Array(SIZE);
    this.legs = 1; this.leg = m();                          // how long his legs are, 1 for a rifleman's
    this.broad = 1; this.trunk = m();                       // how broad he is; his chest, that much broader
    this.shoulderAt = v(); this.handAt = v(); this.elbow = v(); this.neck = v();
  }

  /** The man `this.P` describes, standing at `this.root`: each of his parts is put on its mesh in `out`.
   * `look` turns his head; `gun` is the mesh of what he carries, or null. */
  _body(out, gun, lying, look) {
    const { P, hips, chest, local, step } = this;
    hips.makeTranslation(0, 0, P[HZ]).multiply(step.makeRotationX(P[ROLL]));
    chest.copy(hips).multiply(step.makeRotationZ(P[TURN])).multiply(step.makeRotationY(P[LEAN]));
    this.trunk.copy(chest).multiply(step.makeScale(0.5 + this.broad / 2, this.broad, 1));
    this._put(out.body, this.trunk);
    const neck = this.neck.set(0.01, 0, NECK).applyMatrix4(chest);
    this.euler.set(P[ROLL], P[HEAD], look);
    this._put(out.head, local.compose(neck, this.tilt.setFromEuler(this.euler), this.one));
    if (gun) {
      this.euler.set(P[GROLL], P[GP], P[GYAW]);
      this._put(out[gun], local.compose(this.elbow.set(P[GX], P[GY], P[GZ]), this.tilt.setFromEuler(this.euler), this.one));
    }
    // Legs.
    for (let side = 1; side >= -1; side -= 2) {
      local.copy(hips).multiply(step.makeTranslation(0, side * HIP * this.broad, 0)).multiply(step.makeRotationZ(-side * P[SPLAY] * lying))
        .multiply(step.makeRotationX(side * P[SPLAY] * (1 - lying))).multiply(step.makeRotationY(side > 0 ? P[THA] : P[THB]));
      this._leg(out.thigh, local);
      local.multiply(step.makeTranslation(0, 0, -THIGH * this.legs)).multiply(step.makeRotationY(side > 0 ? P[KNA] : P[KNB]));
      this._leg(out.shin, local);
    }
    // Arms, from the shoulder to where the hand is to be.
    for (let side = 1; side >= -1; side -= 2) {
      this.shoulderAt.set(0, side * SHOULDER * this.broad, CHEST).applyMatrix4(chest);
      const h = side > 0 ? LX : RX;
      this.handAt.set(P[h], P[h + 1], P[h + 2]);
      this._arm(out, side, lying);
    }
  }

  /** Put an instance where `local` (in the man's frame) says; one of each, if the part comes in pieces. */
  _put(mesh, local) {
    if (Array.isArray(mesh)) { for (const piece of mesh) this._put(piece, local); return; }
    mesh.setMatrixAt(mesh.count, this.world.multiplyMatrices(this.root, local));
    mesh.count += 1;
  }

  _leg(mesh, local) { const k = 0.4 + 0.6 * this.broad; this._put(mesh, this.leg.copy(local).multiply(this.step.makeScale(k, k, this.legs))); }

  /** The arm from `shoulderAt` to `handAt`: upper arm and forearm, the elbow down and out. */
  _arm(out, side, lying) {
    const { shoulderAt: a, handAt: b, elbow, dir } = this;
    dir.subVectors(b, a);
    const long = dir.length() || 1e-6, reach = Math.min(long, LIMB * 1.98);
    dir.divideScalar(long);
    b.copy(a).addScaledVector(dir, reach);
    // The way the elbow sticks out, square to the arm.
    let px = -0.25, py = side * (0.32 + 1.28 * lying), pz = -1 + lying * 0.6;
    const d = px * dir.x + py * dir.y + pz * dir.z;
    px -= dir.x * d; py -= dir.y * d; pz -= dir.z * d;
    const n = Math.hypot(px, py, pz) || 1, out2 = Math.sqrt(Math.max(0, LIMB * LIMB - reach * reach / 4)) / n;
    elbow.copy(a).addScaledVector(dir, reach / 2);
    elbow.x += px * out2; elbow.y += py * out2; elbow.z += pz * out2;
    if (elbow.z < 0.05) elbow.z = 0.05;
    this._limb(out.upper, a, elbow);
    this._limb(out.fore, elbow, b);
  }

  _limb(mesh, a, b) {
    const d = this.dir.subVectors(b, a), long = d.length() || 1e-6, k = 0.4 + 0.6 * this.broad;
    this.tilt.setFromUnitVectors(this.down, d.divideScalar(long));
    this._put(mesh, this.local.compose(a, this.tilt, this.s.set(k, k, long / LIMB)));
  }
}

/** What is on a man's back: his gunner's ammunition (`serves` is the gunner's weapon), a full pack, or light order. */
export function loadOf(gun, serves, light) { return serves ? (serves === 'at_rifle' ? 'rounds' : 'pouch') : light || gun === 'rocket' ? 'light' : 'pack'; }

let rig = null;

/** One man as a single solid, posed by the row `P`, feet at the origin and facing +x: for those who do not move as
 * squads do, such as the crew of a gun. `dress` is one of men.js; `gun` and `load` are what an infantryman carries; `legs` how long his legs are, 1 for a rifleman's. */
export function manGeometry(color, P, { dress = 'infantry', gun = null, load = null, legs = 1 } = {}) {
  rig ||= new Rig();
  rig.legs = legs;
  const kit = new Kit(), shapes = partsOf(color, dress), out = {};
  for (const name of Object.keys(shapes)) out[name] = { count: 0, setMatrixAt: (i, m) => kit.merge(shapes[name], m) };
  rig.P.set(P);
  rig.root.identity();
  rig._body(out, gun && (MESH_OF[gun] || 'rifle'), clamp01(P[LYING]), 0);
  if (load) rig._put(out[load], rig.trunk);
  return kit.geometry();
}

export class Squads3D extends Rig {
  /** `dresses` is what the infantry of each side wears, by the names of men.js. */
  constructor(scene, replay, ground, colors, dresses = {}) {
    super();
    Object.assign(this, { scene, replay, ground, colors });
    this.sides = {};
    this.shownIds = new Set();           // squads drawn in the last picture
    this.buffer = {};
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });
    for (const side of ['a', 'b']) {
      const geo = partsOf(colors[side], dresses[side]), out = { owners: [], men: [], pieces: Boolean(geo.face) };
      for (const name of MESHES) {
        const m = new THREE.InstancedMesh((out.pieces && geo[PIECE[name]]) || geo[name] || NOTHING, material, TWICE.includes(name) ? CAP * 2 : CAP);
        m.count = 0; m.visible = false; m.frustumCulled = false; m.castShadow = SHADOWS.includes(name);
        m.boundingSphere = new THREE.Sphere(new THREE.Vector3(ground.size / 2, ground.size / 2, 0), ground.size);      // a click may land anywhere
        scene.add(m);
        out[name] = m;
      }
      this.sides[side] = out;
    }
    this.color = new THREE.Color(); this.tint = new THREE.Color(); this.skin = new THREE.Color(); this.wears = {};
    this.from = new Float32Array(SIZE); this.to = new Float32Array(SIZE); this.run = new Float32Array(SIZE);
    this.own = { a: 0, b: 0, way: 0, sw: 0, stroke: 0 };
  }

  /** Whether a squad was drawn in the last picture. */
  shown(id) { return this.shownIds.has(id); }

  /** The squad and man (from 0) under an instance of a side's body mesh, or null. */
  owner(side, instance) { const s = this.sides[side]; return s && s.owners[instance] ? { squad: s.owners[instance], man: s.men[instance] } : null; }

  /** All the men at time t, as the view sees them. `distance` is the camera's: far off the men are drawn larger, or they would be specks. */
  update(t, view, distance) {
    const { replay } = this, big = Math.min(3, Math.max(1, distance / 220));
    for (const s of Object.values(this.sides)) { s.owners.length = 0; s.men.length = 0; for (const k of MESHES) s[k].count = 0; }
    this.shownIds.clear();
    for (const q of replay.squads.values()) {
      if (!replay.drawn(view, q.id, t) || !q.n || q.weapon) continue;          // crews.js draws the men of a weapon's team
      this.shownIds.add(q.id);
      const men = replay.menAt(q.id, t, this.buffer[q.id] ||= {});
      const out = this.sides[q.side];
      const seed = q.id.length * 131 + q.id.charCodeAt(q.id.length - 1) * 7 + q.id.charCodeAt(0);
      const i = lastAt(q.bursts, t);
      let aim = 0;
      if (i >= 0) {             // rifles come up as the firing starts, and go down a little after it
        const since = t - q.bursts[i].t, going = i > 0 && q.bursts[i].t - q.bursts[i - 1].t < 1.6;
        aim = since < 1.6 ? (going ? 1 : clamp01(since / 0.25)) : clamp01(1 - (since - 1.6) / 0.5);
      }
      for (let m = 0; m < men.n && out.body.count < CAP; m++) this._man(out, q, m, men, t, big, seed, aim, i);
    }
    for (const s of Object.values(this.sides)) {
      for (const k of MESHES) { s[k].instanceMatrix.needsUpdate = true; s[k].visible = s[k].count > 0; }
      for (const k of MESHES) if (s[k].instanceColor) s[k].instanceColor.needsUpdate = true;
    }
  }

  /** The kick of a man's weapon, 0 to 1. */
  _kick(q, m, gun, t, last) {
    let kick = 0;
    if (HEAVY.includes(gun)) {
      if (gun === 'rocket') return 0;            // a rocket launcher does not kick
      for (let i = q.shots.length - 1; i >= 0; i--) { const s = q.shots[i], d = t - s.t; if (d >= 0.4) break; if (d >= 0 && Number(s.man) === m + 1) kick = Math.max(kick, 2.2 * (1 - d / 0.4)); }
      return kick;
    }
    for (let i = last; i >= 0; i--) {
      const b = q.bursts[i];
      if (t - b.t > 1.1) break;
      const d = t - b.t - shotDelay(b.index, m);
      if (d >= 0 && d < 0.16) kick = Math.max(kick, 1 - d / 0.16);
    }
    return kick;
  }

  /** When man `m` last sent a shell, or -1000. */
  _fired(q, m, t) {
    for (let i = lastAt(q.shots, t); i >= 0; i--) if (Number(q.shots[i].man) === m + 1) return q.shots[i].t;
    return -1000;
  }

  _man(out, q, m, men, t, big, seed, aim, burst) {
    const { replay, ground, from, to, P, own, root, p, s, quat } = this;
    const x = men.x[m], y = men.y[m], speed = men.speed[m], state = men.state[m], down = state === 2;
    const gun = replay.gunAt(q, m, t), team = q.teams.length ? replay.team(q, m, t) : null;
    own.a = noise(m + 1, seed) - 0.5; own.b = noise(m + 1, seed + 1) - 0.5;
    let pose = men.pose[m], prev = men.prev[m], blend = ease(men.blend[m]);
    const looks = looksOf(m, seed);
    // What he set out with stays on his back, whoever has the weapon now; only a launcher slung there leaves no room for more.
    const pair = gun === 'rocket' ? null : q.teams.find((k) => k[1] === m);
    const load = pair || gun === 'rocket' || looks.packed ? loadOf(gun === 'rocket' ? gun : q.guns[m], pair ? q.guns[pair[0]] : null, noise(m + 2, seed + 3) < 0.45) : null;
    const crawling = !down && pose === 3 ? clamp01((speed - 0.08) / 0.3) : 0;
    // The gait: how far along his stride he is, and how long it is.
    const crawl = crawling > 0;
    const upright = down ? 0 : (pose < 2 ? blend : 0) + (prev < 2 ? 1 - blend : 0), goes = upright * clamp01((speed - 0.15) / 0.5);
    const amp = goes * clamp01((speed - 0.4) / 3.6), phase = men.gait[m] + own.b * 3, ph = phase * Math.PI * 2;
    const sn = Math.sin(ph), cs = Math.cos(ph);              // of one who walks, cs is 1 when his left leg is in front, and his right arm with it
    own.sw = cs * (0.3 * goes + 0.7 * amp); own.stroke = crawl ? sn : 0;
    let fired = -1000, shoulder = false;
    if (gun === 'rocket') { fired = this._fired(q, m, t); shoulder = !down && speed < 0.6 && (pose === 2 || t - fired < 1.2); }

    if (down) {
      const was = pose === 4 ? prev : pose;
      own.way = Math.floor(noise(m + 7, seed + 2) * 3) % 3;
      if (was === 3 && own.way === 1) own.way = 0;           // a man who lies does not fall on his back
      if (own.way === 1 && load) own.way = 3;                 // and the pack holds up one who does
      const k = clamp01((t - men.fell[m]) / 0.7), fall = k * k;
      posture(to, 4, gun, 0, 0, false, own);
      if (fall < 1) { posture(from, was === 4 ? 0 : was, gun, aim, 0, false, own); for (let i = 0; i < SIZE; i++) P[i] = from[i] + (to[i] - from[i]) * fall; } else P.set(to);
    } else {
      posture(to, pose, gun, aim, crawling, shoulder, own);
      if (pose === 0 && speed > 0.5) this._jog(to, gun, aim, speed, shoulder);
      if (blend < 1) {
        posture(from, prev, gun, aim, 0, prev === 2, own);          // one who knelt had his launcher up, whatever he does next
        for (let i = 0; i < SIZE; i++) P[i] = from[i] + (to[i] - from[i]) * blend;
      } else P.set(to);
    }

    // The stride, and a limp for one who is hurt.
    const lame = own.a < 0 ? 1 : 0;                           // which leg it would be, 0 the left
    if (crawl) {
      P[THA] += 0.22 * crawling * sn; P[THB] -= 0.22 * crawling * sn;
      P[KNA] += 0.32 * crawling * Math.max(0, -cs); P[KNB] += 0.32 * crawling * Math.max(0, cs);         // the leg that comes forward bends
    } else if (goes > 0) {
      const hip = P[lame ? THB : THA], knee = P[lame ? KNB : KNA];
      stride(P, phase, speed, goes);
      if (state === 1) {      // the bad leg hardly swings, and he sinks on to it
        const a = lame ? THB : THA, b = lame ? KNB : KNA, dip = Math.max(0, Math.sin(ph + lame * Math.PI)) * goes;
        P[a] = mix(P[a], hip, 0.55); P[b] = mix(P[b], knee + 0.2, 0.55);
        for (const k of [HZ, GZ, LZ, RZ]) P[k] -= dip * 0.07;
        P[ROLL] += (lame ? 1 : -1) * dip * 0.1;
      }
      turn(P, cs * (0.05 * goes + 0.17 * amp));
      P[GP] += 0.06 * amp * Math.cos(2 * ph); P[HEAD] += 0.02 * amp * Math.cos(2 * ph + 1);          // what he holds, and his head, nod with each step
    }
    if (state === 1) { P[LEAN] += pose < 3 ? 0.16 : 0.02; P[HEAD] += 0.12; }
    if (!down) {
      // Each man holds himself a little his own way, and looks about when nothing happens.
      P[LEAN] += own.a * 0.08; P[TWIST] += own.b * 0.16;
      const kick = this._kick(q, m, gun, t, burst);
      if (kick > 0) {
        const back = 0.06 * kick;
        P[GX] -= back; P[LX] -= back; P[RX] -= back; P[GP] -= 0.07 * kick; P[LZ] += 0.02 * kick; P[LEAN] -= 0.05 * kick; P[HZ] += pose === 3 ? 0.012 * kick : 0;
      }
    }

    settle(P, upright > 0 ? 0.05 + 0.4 * (1 - upright) : Infinity);

    // The root stands on the ground, turned the way he looks; a man lying follows the slope.
    const lying = clamp01(P[LYING]);
    this.yaw.setFromAxisAngle(this.up, men.face[m] + P[TWIST]);
    if (lying > 0.01) {
      const d = 1.2, dx = (ground.height(x + d, y) - ground.height(x - d, y)) / (2 * d), dy = (ground.height(x, y + d) - ground.height(x, y - d)) / (2 * d);
      this.tilt.setFromUnitVectors(this.up, p.set(-dx * lying, -dy * lying, 1).normalize());
      quat.copy(this.tilt).multiply(this.yaw);
    } else quat.copy(this.yaw);
    let z = ground.floor(x, y);
    const deck = this.deck ? this.deck(x, y, t) : null;                 // in a boat, or on its ramp: down from its floor to the beach
    if (deck !== null) z = Array.isArray(deck) ? Math.max(z, deck[0] + (z - deck[0]) * deck[1]) : Math.max(z, deck);
    if (team && !down && team.assistant === m) this._load(q, team, men, m, t);
    root.compose(p.set(x, y, z), quat, s.setScalar(big * looks.tall));

    // No two uniforms have faded alike; one who is hurt is paler, one who is down darker.
    const worn = 0.88 + 0.24 * noise(m + 5, seed + 6), warm = 0.06 * (noise(m + 9, seed + 8) - 0.5);
    this.tint.setRGB(down ? 0.6 : 1, down ? 0.6 : state === 1 ? 0.84 : 1, down ? 0.58 : state === 1 ? 0.7 : 1);
    this.color.setRGB(worn + warm, worn, worn - warm).multiply(this.tint);
    this.skin.setRGB(...looks.skin).multiply(this.tint);
    const carried = MESH_OF[gun] || 'rifle', wears = this._dress(out, looks);
    for (const part of [wears.body, wears.head, wears.thigh, wears.shin, wears.upper, wears.fore]) for (const mesh of Array.isArray(part) ? part : [part]) {
      const color = mesh === out.face || mesh === out.hand || mesh === out.bare ? this.skin : this.color;
      mesh.setColorAt(mesh.count, color); if (part !== wears.body && part !== wears.head) mesh.setColorAt(mesh.count + 1, color);
    }
    out.owners[out.body.count] = q.id; out.men[out.body.count] = m;
    wears[carried] = out[carried]; this.broad = looks.broad;
    this._body(wears, carried, lying, down ? 0 : own.b * 0.25 * (1 - aim) * Math.sin(t * 0.6 + m));
    if (load) this._put(out[load], this.trunk);
  }

  /** The meshes that this man is made of, for one who looks as `looks` says. */
  _dress(out, looks) {
    const w = this.wears;
    w.thigh = out.thigh; w.shin = out.shin;
    if (!out.pieces) return Object.assign(w, { body: out.body, head: out.head, upper: out.upper, fore: out.fore });
    w.body = looks.open ? [out.body, out.open] : out.body;
    w.head = [out.head, out.face];
    w.upper = looks.rolled ? out.rolled : out.upper;
    w.fore = [looks.rolled ? out.bare : out.fore, out.hand];
    return w;
  }

  /** A man who stands and moves is at a jog: on the way to running as he goes faster. */
  _jog(P, gun, aim, speed, shoulder) {
    const k = Math.min(0.9, speed / 3.2), run = posture(this.run, 1, gun, aim, 0, shoulder, this.own);
    for (let i = 0; i < SIZE; i++) P[i] += (run[i] - P[i]) * k;
  }

  /** The assistant at the weapon after a shot, while it is loaded: both hands at its back end. */
  _load(q, team, men, m, t) {
    const g = team.gunner, fired = this._fired(q, g, t), since = t - fired;
    if (since < 0.4 || since > 4 || men.state[g] === 2) return;
    const gx = men.x[g] - men.x[m], gy = men.y[g] - men.y[m], far = Math.hypot(gx, gy);
    if (far > 4 || men.speed[m] > 0.6) return;
    const k = ease(clamp01(Math.min((since - 0.4) / 0.5, (4 - since) / 0.5))), P = this.P;
    // The back of the gunner's weapon, seen from here.
    const back = men.pose[g] === 3 ? 0.35 : -0.45, high = men.pose[g] === 3 ? 0.25 : 1.1;
    const bx = gx + Math.cos(men.face[g]) * back, by = gy + Math.sin(men.face[g]) * back;
    const c = Math.cos(men.face[m] + P[TWIST]), s = Math.sin(men.face[m] + P[TWIST]);
    const x = bx * c + by * s, y = -bx * s + by * c;
    P[TWIST] += Math.atan2(y, x) * 0.7 * k;
    const c2 = Math.cos(men.face[m] + P[TWIST]), s2 = Math.sin(men.face[m] + P[TWIST]), hx = bx * c2 + by * s2, hy = -bx * s2 + by * c2;
    const near = Math.min(1, 0.85 / (Math.hypot(hx, hy) || 1)), fiddle = Math.sin(t * 9 + m) * 0.05;
    for (let side = 0; side < 2; side++) {
      const h = side ? RX : LX;
      P[h] += (hx * near + (side ? -0.08 : 0.08) + fiddle - P[h]) * k;
      P[h + 1] += (hy * near - P[h + 1]) * k;
      P[h + 2] += (high + (side ? 0 : fiddle) - P[h + 2]) * k;
    }
    P[LEAN] += 0.2 * k;
  }
}
