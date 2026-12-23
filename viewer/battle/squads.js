// Infantry (contracts 12.10): every man of a side is drawn in one go, as a few
// instanced meshes (body, head, thighs, shins, arms and what he carries), so a
// side is at most a dozen draws however many squads it has. Where each man is,
// how he stands and which way he looks come from `replay.menAt`; everything else
// is worked out here from the time shown and the man's own number, so scrubbing
// gives the same picture.
//
// A man is built in his own frame: feet at the origin, x the way he looks, y to
// his left, z up. A pose is a row of numbers (`P` below): the hips, the chest,
// the legs, where his weapon is and where his hands are. A change of pose is the
// way from one row to another.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { HEAVY, lastAt, noise, shotDelay } from './replay.js';

const CAP = 128;                  // men a side can show
const THIGH = 0.4, LIMB = 0.3, HIP = 0.1, SHOULDER = 0.22, CHEST = 0.5, NECK = 0.58;

// The row of numbers. `P` names its places, for those who pose a man of their own.
const HZ = 0, LEAN = 1, THA = 2, THB = 3, KNA = 4, KNB = 5, ROLL = 6, LYING = 7, SPLAY = 8, TWIST = 9,
  GX = 10, GY = 11, GZ = 12, GP = 13, GYAW = 14, GROLL = 15, LX = 16, LY = 17, LZ = 18, RX = 19, RY = 20, RZ = 21, HEAD = 22, SIZE = 23;

//                hips  lean   thighs        knees       roll lying splay twist head
const STAND = [0.81, 0.05, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.09, 0, 0.05];
const RUN = [0.77, 0.36, -0.05, 0.05, 0.35, 0.35, 0, 0, 0.04, 0, 0.1];
const KNEEL = [0.5, 0.17, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, 0.08];
const PRONE = [0.16, 1.34, 1.52, 1.56, 0.06, 0.1, 0, 1, 0.24, 0, 0.15];
const CRAWL = [0.17, 1.43, 1.36, 1.58, 0.55, 0.1, 0, 1, 0.3, 0, 0.3];
const FALLEN = [        // on his face, on his back, on his side
  [0.14, 1.55, 1.55, 1.5, 0.05, 0.55, 0.12, 1, 0.42, 0.5, 1.5],
  [0.14, -1.52, -1.54, -2.1, 0.04, 1.4, -0.1, 1, 0.28, -0.6, -1.45],
  [0.2, 1.28, 1.0, 1.55, 1.25, 0.6, 1.35, 1, 0.05, 0.8, 1.1],
];
// Where the hands of the fallen lie, for each way of falling: left x, y, z, right x, y, z.
const SPRAWL = [[0.85, 0.36, 0.05, 0.2, -0.45, 0.05], [-0.25, 0.6, 0.05, -0.55, -0.5, 0.05], [0.45, -0.05, 0.08, 0.3, -0.4, 0.05]];

export const P_AT = { HZ, LEAN, THA, THB, KNA, KNB, ROLL, LYING, SPLAY, TWIST, GX, GY, GZ, GP, GYAW, GROLL, LX, LY, LZ, RX, RY, RZ, HEAD, SIZE };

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
    weapon(P, -0.1 + v.a * 0.7, (v.b < 0 ? -1 : 1) * (0.55 + Math.abs(v.a) * 0.25), 0.05, 0, v.b * 3.6, gun === 'mg' || gun === 'at_rifle' ? 1.35 : 1.57);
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
      weapon(P, -0.21 * c + 0.33 * s, 0, hz + 0.21 * s + 0.33 * c, -0.92, Math.PI / 2);
      left(P, 0.06 - 0.28 * v.sw, 0.3, hz + 0.02 + 0.08 * Math.abs(v.sw)); right(P, 0.06 + 0.28 * v.sw, -0.3, hz + 0.02 + 0.08 * Math.abs(v.sw));
    }
  } else if (gun === 'at_rifle' && pose !== 2) {        // over the right shoulder, the barrel behind him
    weapon(P, 0.3, -0.21, hz + 0.47, -0.3, Math.PI + v.a * 0.1);
    right(P, P[GX] - 0.02, P[GY] - 0.03, P[GZ] - 0.02); left(P, 0.08 - 0.25 * v.sw, 0.3, hz + 0.05);
  } else if (pose === 2) {
    const k = gun === 'at_rifle' ? 0 : 0.4 + 0.6 * aim;
    weapon(P, 0.17 + 0.08 * k, -0.1, 0.78 + 0.23 * k, 0.28 * (1 - k), 0.3 * (1 - k) + v.a * 0.08);
    hold(P, right, 0); hold(P, left, 0.3);
  } else if (pose === 1) {
    weapon(P, 0.2, -0.08, 1.02, -0.4 + v.b * 0.2, 0.75);
    hold(P, right, 0); hold(P, left, 0.3);
  } else {
    const k = aim, hip = gun === 'mg' ? 1 : 0;
    weapon(P, 0.13 + 0.1 * k, -0.12, 0.99 + (0.37 - 0.24 * hip) * k, (-0.45 + v.b * 0.3) * (1 - k), (0.5 + v.a * 0.4) * (1 - k));
    hold(P, right, 0); hold(P, left, 0.3);
  }
  return P;
}

/** One soldier's parts, each with its origin at the joint it turns about, and the weapons with theirs at the grip. */
function parts(side, cloth) {
  const col = new THREE.Color(side), khaki = new THREE.Color('#6b6345');
  const tunic = col.clone().multiplyScalar(0.55).lerp(khaki, 0.35), trousers = col.clone().multiplyScalar(0.28).lerp(khaki, 0.45);
  const helmet = col.clone().multiplyScalar(0.85), skin = '#c89b78', leather = '#3a3324', steel = '#2b2a26', wood = '#6a4a2e', canvas = '#575038';
  const torso = new Kit();
  torso.box(0.2, 0.27, 0.16, trousers, at(0, 0, 0.03));                                     // hips
  torso.box(0.23, 0.29, 0.2, tunic, at(0, 0, 0.19));                                        // waist
  torso.box(0.27, 0.4, 0.27, tunic, at(0.005, 0, 0.415));                                   // chest
  torso.box(0.25, 0.31, 0.06, leather, at(0, 0, 0.1));                                      // belt
  for (const s of [1, -1]) {
    torso.box(0.08, 0.09, 0.11, canvas, at(0.14, s * 0.09, 0.14));                          // pouches
    torso.box(0.03, 0.05, 0.36, leather, at(0.135, s * 0.09, 0.37));                        // straps
    torso.box(0.16, 0.13, 0.08, helmet, at(0, s * 0.2, 0.55));                              // shoulders, in the side's colour
  }
  torso.box(0.13, 0.28, 0.27, canvas, at(-0.2, 0, 0.36));                                   // pack
  torso.box(0.09, 0.32, 0.09, leather, at(-0.19, 0, 0.53));                                 // roll on top of it
  const head = new Kit();
  head.box(0.09, 0.09, 0.08, skin, at(0, 0, 0.02));
  head.add(new THREE.IcosahedronGeometry(0.115, 0), skin, at(0.01, 0, 0.11));
  head.add(new THREE.SphereGeometry(0.152, 9, 4, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), helmet, at(0, 0, 0.135));
  head.post(0.182, 0.155, 0.035, helmet, at(-0.01, 0, 0.13), 9);                            // the helmet's rim
  const thigh = new Kit().post(0.075, 0.1, THIGH + 0.04, trousers, at(0, 0, -THIGH / 2), 5);
  const shin = new Kit().post(0.062, 0.078, THIGH, trousers, at(0, 0, -THIGH / 2), 5);
  shin.box(0.16, 0.14, 0.14, leather, at(0.01, 0, -THIGH + 0.08)).box(0.27, 0.13, 0.09, '#2a2620', at(0.07, 0, -THIGH + 0.02));
  const upper = new Kit().post(0.052, 0.07, LIMB + 0.03, tunic, at(0, 0, -LIMB / 2), 5);
  const fore = new Kit().post(0.042, 0.056, LIMB, tunic, at(0, 0, -LIMB / 2), 5);
  fore.box(0.08, 0.08, 0.09, skin, at(0, 0, -LIMB - 0.01));                                 // the hand
  const rifle = new Kit();
  rifle.box(0.3, 0.055, 0.11, wood, at(-0.13, 0, -0.03)).box(0.42, 0.06, 0.08, wood, at(0.22, 0, 0.005));
  rifle.box(0.3, 0.035, 0.035, steel, at(0.56, 0, 0.02)).box(0.09, 0.04, 0.09, steel, at(0.1, 0, -0.06));
  const mg = new Kit();
  mg.box(0.3, 0.06, 0.13, wood, at(-0.17, 0, -0.03)).box(0.48, 0.09, 0.12, steel, at(0.2, 0, 0.01)).box(0.42, 0.05, 0.05, steel, at(0.65, 0, 0.02));
  mg.box(0.12, 0.08, 0.18, steel, at(0.22, 0, 0.14));                                       // magazine on top
  for (const s of [1, -1]) mg.box(0.035, 0.035, 0.28, steel, at(0.66, s * 0.09, -0.1, s * 0.55));    // bipod
  const tube = new Kit();
  tube.rod(0.078, 0.078, 1.0, '#4d5436', at(0.02, 0, 0)).rod(0.14, 0.078, 0.18, '#3c4230', at(-0.55, 0, 0)).rod(0.09, 0.09, 0.08, '#2f3426', at(0.5, 0, 0));
  tube.box(0.06, 0.05, 0.14, steel, at(0.15, 0, -0.12)).box(0.06, 0.05, 0.12, steel, at(0.4, 0, -0.11)).box(0.14, 0.05, 0.08, steel, at(0.22, 0.09, 0.08));
  const atr = new Kit();
  atr.box(0.34, 0.07, 0.14, wood, at(-0.22, 0, -0.03)).box(0.5, 0.09, 0.11, steel, at(0.2, 0, 0.01)).rod(0.033, 0.028, 1.0, steel, at(0.92, 0, 0.02), 6);
  atr.box(0.14, 0.11, 0.09, steel, at(1.45, 0, 0.02)).box(0.05, 0.04, 0.12, wood, at(0.05, 0, -0.08));
  for (const s of [1, -1]) atr.box(0.04, 0.04, 0.3, steel, at(0.8, s * 0.1, -0.11, s * 0.55));
  const pouch = new Kit();                                                                   // what an assistant carries for his gunner
  pouch.box(0.14, 0.34, 0.24, '#7a6a3e', at(-0.31, 0, 0.3));
  for (const s of [1, -1]) {
    pouch.post(0.045, 0.045, 0.36, '#4d5436', at(-0.31, s * 0.09, 0.5), 6);
    pouch.post(0.075, 0.0, 0.14, '#b08a3c', at(-0.31, s * 0.09, 0.73), 6);
  }
  return Object.fromEntries(Object.entries({ body: torso, head, thigh, shin, upper, fore, rifle, mg, tube, atr, pouch }).map(([k, kit]) => [k, kit.geometry()]));
}

const MESHES = ['body', 'head', 'thigh', 'shin', 'upper', 'fore', 'rifle', 'mg', 'tube', 'atr', 'pouch'];
const TWICE = ['thigh', 'shin', 'upper', 'fore'], SHADOWS = ['body', 'thigh', 'shin'];
const MESH_OF = { rifle: 'rifle', mg: 'mg', rocket: 'tube', at_rifle: 'atr' };

/** The joints of one man: puts his parts where a row of numbers says. */
class Rig {
  constructor() {
    const v = () => new THREE.Vector3(), m = () => new THREE.Matrix4(), q = () => new THREE.Quaternion();
    this.root = m(); this.hips = m(); this.chest = m(); this.local = m(); this.step = m(); this.world = m();
    this.quat = q(); this.tilt = q(); this.yaw = q(); this.p = v(); this.s = v(); this.one = new THREE.Vector3(1, 1, 1);
    this.up = new THREE.Vector3(0, 0, 1); this.down = new THREE.Vector3(0, 0, -1); this.dir = v();
    this.euler = new THREE.Euler(0, 0, 0, 'ZYX');
    this.P = new Float32Array(SIZE);
    this.shoulderAt = v(); this.handAt = v(); this.elbow = v(); this.neck = v();
  }

  /** The man `this.P` describes, standing at `this.root`: each of his parts is put on its mesh in `out`.
   * `look` turns his head; `gun` is the mesh of what he carries, or null. */
  _body(out, gun, lying, look) {
    const { P, hips, chest, local, step } = this;
    hips.makeTranslation(0, 0, P[HZ]).multiply(step.makeRotationX(P[ROLL]));
    chest.copy(hips).multiply(step.makeRotationY(P[LEAN]));
    this._put(out.body, chest);
    const neck = this.neck.set(0.01, 0, NECK).applyMatrix4(chest);
    this.euler.set(P[ROLL], P[HEAD], look);
    this._put(out.head, local.compose(neck, this.tilt.setFromEuler(this.euler), this.one));
    if (gun) {
      this.euler.set(P[GROLL], P[GP], P[GYAW]);
      this._put(out[gun], local.compose(this.elbow.set(P[GX], P[GY], P[GZ]), this.tilt.setFromEuler(this.euler), this.one));
    }
    // Legs.
    for (let side = 1; side >= -1; side -= 2) {
      local.copy(hips).multiply(step.makeTranslation(0, side * HIP, 0)).multiply(step.makeRotationZ(-side * P[SPLAY] * lying))
        .multiply(step.makeRotationX(side * P[SPLAY] * (1 - lying))).multiply(step.makeRotationY(side > 0 ? P[THA] : P[THB]));
      this._put(out.thigh, local);
      local.multiply(step.makeTranslation(0, 0, -THIGH)).multiply(step.makeRotationY(side > 0 ? P[KNA] : P[KNB]));
      this._put(out.shin, local);
    }
    // Arms, from the shoulder to where the hand is to be.
    for (let side = 1; side >= -1; side -= 2) {
      this.shoulderAt.set(0, side * SHOULDER, CHEST).applyMatrix4(chest);
      const h = side > 0 ? LX : RX;
      this.handAt.set(P[h], P[h + 1], P[h + 2]);
      this._arm(out, side, lying);
    }
  }

  /** Put an instance where `local` (in the man's frame) says. */
  _put(mesh, local) {
    mesh.setMatrixAt(mesh.count, this.world.multiplyMatrices(this.root, local));
    mesh.count += 1;
  }

  /** The arm from `shoulderAt` to `handAt`: upper arm and forearm, the elbow down and out. */
  _arm(out, side, lying) {
    const { shoulderAt: a, handAt: b, elbow, dir } = this;
    dir.subVectors(b, a);
    const long = dir.length() || 1e-6, reach = Math.min(long, LIMB * 1.98);
    dir.divideScalar(long);
    b.copy(a).addScaledVector(dir, reach);
    // The way the elbow sticks out, square to the arm.
    let px = -0.25, py = side * (0.6 + lying), pz = -1 + lying * 0.6;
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
    const d = this.dir.subVectors(b, a), long = d.length() || 1e-6;
    this.tilt.setFromUnitVectors(this.down, d.divideScalar(long));
    this._put(mesh, this.local.compose(a, this.tilt, this.s.set(1, 1, long / LIMB)));
  }
}

const kits = new Map();      // side colour -> a man's parts
let rig = null;

/** One man as a single solid, posed by the row `P`, feet at the origin and facing +x: for those who do not move as
 * squads do, such as the crew of a gun. He is made of the same parts as the infantry. `gun` is what he carries, if
 * anything, and `pouch` that he carries his gunner's ammunition. */
export function manGeometry(color, P, gun = null, pouch = false) {
  if (!kits.has(color)) kits.set(color, parts(color));
  rig ||= new Rig();
  const kit = new Kit(), shapes = kits.get(color), out = {};
  for (const name of Object.keys(shapes)) out[name] = { count: 0, setMatrixAt: (i, m) => kit.merge(shapes[name], m) };
  rig.P.set(P);
  rig.root.identity();
  rig._body(out, gun && (MESH_OF[gun] || 'rifle'), clamp01(P[LYING]), 0);
  if (pouch) rig._put(out.pouch, rig.chest);
  return kit.geometry();
}

export class Squads3D extends Rig {
  constructor(scene, replay, ground, colors) {
    super();
    Object.assign(this, { scene, replay, ground, colors });
    this.sides = {};
    this.shownIds = new Set();           // squads drawn in the last picture
    this.buffer = {};
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });
    for (const side of ['a', 'b']) {
      const geo = parts(colors[side]), out = { owners: [], men: [] };
      for (const name of MESHES) {
        const m = new THREE.InstancedMesh(geo[name], material, TWICE.includes(name) ? CAP * 2 : CAP);
        m.count = 0; m.visible = false; m.frustumCulled = false; m.castShadow = SHADOWS.includes(name);
        m.boundingSphere = new THREE.Sphere(new THREE.Vector3(ground.size / 2, ground.size / 2, 0), ground.size);      // a click may land anywhere
        scene.add(m);
        out[name] = m;
      }
      this.sides[side] = out;
    }
    this.color = new THREE.Color();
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
      if (!replay.drawn(view, q.id, t) || !q.n) continue;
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
      if (s.body.instanceColor) s.body.instanceColor.needsUpdate = true;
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
    const crawling = !down && pose === 3 ? clamp01((speed - 0.08) / 0.3) : 0;
    // The gait: how far along his stride he is, and how long it is.
    const crawl = crawling > 0;
    const amp = down ? 0 : crawl ? crawling * 0.4 : pose === 3 ? 0 : clamp01((speed - 0.4) / 3.6) * (state === 1 ? 0.7 : 1);
    const freq = crawl ? 1.1 : 1.7 + Math.min(1, speed / 5) * 1.3, ph = (t * freq + own.b * 3) * Math.PI * 2;
    const sn = Math.sin(ph), cs = Math.cos(ph);
    own.sw = sn * amp; own.stroke = crawl ? sn : 0;
    let fired = -1000, shoulder = false;
    if (gun === 'rocket') { fired = this._fired(q, m, t); shoulder = !down && speed < 0.6 && (pose === 2 || t - fired < 1.2); }

    if (down) {
      const was = pose === 4 ? prev : pose;
      own.way = Math.floor(noise(m + 7, seed + 2) * 3) % 3;
      if (was === 3 && own.way === 1) own.way = 0;           // a man who lies does not fall on his back
      const k = clamp01((t - men.fell[m]) / 0.7), fall = k * k;
      posture(to, 4, gun, 0, 0, false, own);
      if (fall < 1) { posture(from, was === 4 ? 0 : was, gun, aim, 0, false, own); for (let i = 0; i < SIZE; i++) P[i] = from[i] + (to[i] - from[i]) * fall; } else P.set(to);
    } else {
      posture(to, pose, gun, aim, crawling, shoulder, own);
      if (pose === 0 && speed > 0.5) this._jog(to, gun, aim, speed, shoulder);
      if (blend < 1) {
        posture(from, prev, gun, aim, 0, shoulder && prev === 2, own);
        for (let i = 0; i < SIZE; i++) P[i] = from[i] + (to[i] - from[i]) * blend;
      } else P.set(to);
    }

    // The stride, and a limp for one who is hurt.
    const swing = amp * (crawl ? 0.55 : 0.85), bend = amp * (crawl ? 0.8 : 1.0), lame = own.a < 0 ? -1 : 1;
    let bob = crawl || down ? 0 : Math.abs(sn) * 0.05 * amp;
    let limpA = 1, limpB = 1;
    if (state === 1) {
      P[LEAN] += pose < 3 ? 0.16 : 0.02; P[HZ] -= pose < 2 ? 0.03 : 0; P[HEAD] += 0.12;
      if (pose < 2 && amp > 0.02) {
        if (lame > 0) limpA = 0.25; else limpB = 0.25;
        const dip = Math.max(0, sn * lame);
        bob -= dip * 0.09; P[ROLL] += lame * dip * 0.14; P[lame > 0 ? KNA : KNB] += 0.22;
      }
    }
    P[THA] += swing * sn * limpA; P[THB] -= swing * sn * limpB;
    P[KNA] += bend * Math.max(0, cs) * limpA; P[KNB] += bend * Math.max(0, -cs) * limpB;
    if (!down) {
      // Each man holds himself a little his own way, and looks about when nothing happens.
      P[LEAN] += own.a * 0.08; P[TWIST] += own.b * 0.16;
      if (pose === 1) { P[GZ] += bob; P[LZ] += bob; P[RZ] += bob; }
      const kick = this._kick(q, m, gun, t, burst);
      if (kick > 0) {
        const back = 0.06 * kick;
        P[GX] -= back; P[LX] -= back; P[RX] -= back; P[GP] -= 0.07 * kick; P[LZ] += 0.02 * kick; P[LEAN] -= 0.05 * kick; P[HZ] += pose === 3 ? 0.012 * kick : 0;
      }
    }

    // The root stands on the ground, turned the way he looks; a man lying follows the slope.
    const lying = clamp01(P[LYING]);
    this.yaw.setFromAxisAngle(this.up, men.face[m] + P[TWIST]);
    if (lying > 0.01) {
      const d = 1.2, dx = (ground.height(x + d, y) - ground.height(x - d, y)) / (2 * d), dy = (ground.height(x, y + d) - ground.height(x, y - d)) / (2 * d);
      this.tilt.setFromUnitVectors(this.up, p.set(-dx * lying, -dy * lying, 1).normalize());
      quat.copy(this.tilt).multiply(this.yaw);
    } else quat.copy(this.yaw);
    const z = ground.height(x, y) + bob;
    if (team && !down && team.assistant === m) this._load(q, team, men, m, t);
    root.compose(p.set(x, y, z), quat, s.setScalar(big));

    this.color.setRGB(down ? 0.6 : 1, down ? 0.6 : state === 1 ? 0.84 : 1, down ? 0.58 : state === 1 ? 0.7 : 1);
    out.body.setColorAt(out.body.count, this.color);
    out.owners[out.body.count] = q.id; out.men[out.body.count] = m;
    this._body(out, MESH_OF[gun] || 'rifle', lying, down ? 0 : own.b * 0.25 * (1 - aim) * Math.sin(t * 0.6 + m));
    if (team && !team.took && team.assistant === m) this._put(out.pouch, this.chest);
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
