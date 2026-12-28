// Weapons that a team of infantry carries in pieces and puts up: a light mortar and
// a machine gun on a tripod. Like the vehicles (vehicles.js, whose SIZES has their
// measurements) they are not in the game yet.
//
// Every man is a row of numbers on the infantry's skeleton (squads.js), and every
// piece of the weapon has two places: where it stands when the weapon is up, and
// where it is on the man who carries it. `up`, from 0 (carried) to 1 (ready to fire),
// is how far a team is from the one to the other, so any moment between can be shown:
// first the men go to their places, then they get down, and last the pieces leave them.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { partsOf } from './men.js';
import { P_AT, Rig, settle } from './squads.js';
import { DARK, STEEL, WOOD } from './tanks.js';
import { LEATHER } from './coachwork.js';
import { machineGun } from './tankettes.js';
import { Drawn3D, SIZES } from './vehicles.js';
import { GUN, TURRET } from './weather.js';

const { HZ, LEAN, THA, THB, KNA, KNB, LYING, TWIST, GX, GY, GZ, GP, GYAW, GROLL, LX, RX, HEAD, SIZE } = P_AT;
const BRASS = '#a8843c', OLIVE = '#565d42', BOX = '#4d5338', BRIGHT = '#6e706a';

//  hips, lean, thighs (left, right), knees, roll, lying, splay, twist, head
const BODY = {
  walk: [0.845, 0.16, -0.1, 0.1, 0.2, 0.16, 0, 0, 0.06, 0, 0.04],
  laden: [0.835, 0.3, -0.12, 0.08, 0.26, 0.2, 0, 0, 0.07, 0, -0.06],
  kneel: [0.53, 0.2, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, 0.12],
  knees: [0.525, 0.3, 0.12, 0.06, 1.6, 1.6, 0, 0, 0.16, 0, 0.2],
  stoop: [0.53, 0.46, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, 0.3],
  sit: [0.15, 0.24, -1.88, -1.84, 1.02, 0.98, 0, 0, 0.42, 0, 0.02],
  lie: [0.16, 1.32, 1.52, 1.56, 0.06, 0.1, 0, 1, 0.24, 0, 0.1],
};

/** The pieces and the men of a team. The weapon stands at the origin and points along x.
 *
 * pieces: `make` draws one in axes of its own; `up` is its place when the weapon stands; `on` is the man who carries it and
 *   `there` its place on his chest (hips at the origin, shoulders at 0.49). `gone`: not to be seen while carried.
 * men: `post` [x, y, the way he faces] and `body` when it is up, `march` and `load` on the move; hands [left, right] are
 *   points of the weapon's when it is up, and of his chest on the move. `rifle`: slung on his back. */
const TEAMS = {
  mortar(gun) {
    const a = 65 * Math.PI / 180, foot = [-0.24, 0, 0.09], along = (d) => [foot[0] + d * Math.cos(a), 0, foot[2] + d * Math.sin(a)], collar = along(0.44), muzzle = along(gun.length);
    const leg = (s) => between(collar, [0.3, s * 0.24, 0.0]);
    return {
      pieces: [
        { name: 'tube', group: GUN, make: (kit, paint) => tube(kit, paint, gun), up: between(foot, muzzle), on: 0, there: at(-0.32, -0.19, 0.645, 0, 0.04, 0.05) },
        { name: 'plate', make: plate, up: at(foot[0], 0, 0.035), on: 2, there: at(-0.2, 0, 0.3, 0, -Math.PI / 2 - 0.05) },
        { name: 'left leg', make: (kit, paint) => leaf(kit, paint, 1), up: leg(1), on: 1, there: at(0.28, -0.15, 0.66, 0, Math.PI - 0.1, 0.05) },
        { name: 'right leg', make: (kit, paint) => leaf(kit, paint, -1), up: leg(-1), on: 1, there: at(0.28, -0.22, 0.66, 0, Math.PI - 0.1, 0.0) },
        { name: 'round', make: (kit) => bomb(kit, at()), up: between(along(gun.length - 0.05), along(gun.length + 0.2)), on: 2, there: at(0.08, -0.31, -0.18, 0, Math.PI / 2), gone: true },
        { name: 'open box', make: (kit) => bombs(kit, true), up: at(-0.66, -0.72, 0, 0, 0, 0.3), on: 2, there: at(0.06, -0.31, -0.3) },
        { name: 'shut box', make: (kit) => bombs(kit, false), up: at(-1.12, -0.95, 0, 0, 0, 1.2), on: 2, there: at(0.06, 0.31, -0.3) },
      ],
      men: [
        { who: 'gunner', post: [-0.6, 0.56, -0.72], body: 'stoop', hands: [[0.0, 0.1, 0.55], [-0.14, 0.09, 0.36]], march: [0.9, 0.1], load: 'walk', carry: [[0.22, 0.2, 0.16], [0.24, -0.19, 0.58]], rifle: true },
        { who: 'loader', post: [-0.36, -0.62, 0.98], body: 'knees', hands: [[0.03, -0.03, 0.88], [0.07, -0.05, 0.79]], march: [-0.7, 0.55], load: 'walk', carry: [[0.2, 0.22, 0.14], [0.2, -0.19, 0.57]], rifle: true },
        { who: 'ammunition', post: [-1.2, -0.62, -0.15], body: 'stoop', hands: [[-0.7, -0.62, 0.2], [-0.72, -0.78, 0.18]], march: [-2.2, -0.15], load: 'laden', carry: [[0.06, 0.31, -0.02], [0.06, -0.31, -0.02]] },
      ],
    };
  },
  tripod_gun(gun) {
    const [, , z] = gun.at, head = [0, 0, z - 0.075], leg = (x, y) => between([0, 0, z - 0.1], [x, y, 0.015]);
    const folded = (y, h) => at(-0.17, y, h, 0, 0, Math.PI / 2);          // across his shoulders, the head to his left
    return {
      pieces: [
        { name: 'gun', group: GUN, make: (kit, paint) => machineGun(kit, gun.length, paint), up: at(0, 0, z), on: 0, there: at(0.02, -0.19, 0.655, 0, 0.06, 0.04) },
        { name: 'head', make: cradle, up: at(...head), on: 1, there: at(-0.17, -0.36, 0.6, Math.PI / 2, 0, Math.PI / 2) },
        { name: 'left leg', make: (kit, paint) => strut(kit, paint, 0.66), up: leg(0.42, 0.38), on: 1, there: folded(-0.34, 0.645) },
        { name: 'right leg', make: (kit, paint) => strut(kit, paint, 0.66), up: leg(0.42, -0.38), on: 1, there: folded(-0.34, 0.585) },
        { name: 'rear leg', make: (kit, paint) => strut(kit, paint, 0.82), up: leg(-0.7, 0), on: 1, there: at(-0.215, -0.42, 0.61, 0, 0, Math.PI / 2) },
        { name: 'belt', make: belt, up: at(0, 0, z), on: 2, there: at(0.05, 0.31, -0.2), gone: true },
        { name: 'open box', make: (kit) => ammunition(kit, true), up: at(-0.12, 0.36, 0), on: 2, there: at(0.06, 0.31, -0.24) },
        { name: 'shut box', make: (kit) => ammunition(kit, false), up: at(-0.72, 0.42, 0, 0, 0, 0.4), on: 2, there: at(0.06, -0.31, -0.24) },
      ],
      men: [
        { who: 'gunner', post: [-1.0, 0, 0], body: 'sit', hands: [[-0.41, 0.045, z], [-0.41, -0.045, z]], march: [0.9, -0.1], load: 'walk', carry: [[0.22, 0.2, 0.16], [0.24, -0.19, 0.57]] },
        { who: 'loader', post: [-0.88, 0.92, -0.5], body: 'lie', hands: [[-0.1, 0.28, 0.33], [-0.12, 0.17, z - 0.06]], march: [-0.7, 0.5], load: 'laden', carry: [[0.02, 0.28, 0.6], [0.02, -0.28, 0.6]] },
        { who: 'ammunition', post: [-1.95, -0.85, 0.12], body: 'lie', hands: [[-1.18, -0.7, 0.2], [-1.2, -0.92, 0.2]], march: [-2.2, -0.1], load: 'walk', carry: [[0.06, 0.31, -0.02], [0.06, -0.31, -0.02]], rifle: true },
      ],
    };
  },
};

/** A place at `a` with x towards `b`. */
function between(a, b) {
  const from = new THREE.Vector3(...a), way = new THREE.Vector3(...b).sub(from);
  return at(0, 0, 0, 0, 0, Math.atan2(way.y, way.x)).multiply(at(0, 0, 0, 0, -Math.atan2(way.z, Math.hypot(way.x, way.y)))).setPosition(from);
}

// ---- the pieces ------------------------------------------------------------------

/** The mortar's tube from its ball along x, with the collar the legs hold it by. */
function tube(kit, paint, { calibre, length }) {
  const r = calibre / 2000;
  kit.add(new THREE.SphereGeometry(0.034, 10, 7), STEEL).rod(r * 1.5, r * 1.36, 0.1, paint, at(0.08), 14).rod(r * 1.22, r * 1.22, length - 0.1, paint, at(length / 2 + 0.05), 14);
  kit.rod(r * 1.4, r * 1.4, 0.03, DARK, at(length - 0.015), 14).rod(r, r, 0.004, '#0c0b0a', at(length + 0.001), 12);
  kit.rod(r * 1.55, r * 1.55, 0.06, DARK, at(0.44), 12).box(0.05, 0.05, 0.05, DARK, at(0.44, 0, -r * 1.5));
  kit.rod(0.009, 0.009, 0.13, STEEL, at(0.44, 0.09, -0.02, 0, 0, Math.PI / 2), 6).box(0.05, 0.03, 0.06, DARK, at(0.44, 0.16, 0.01)).rod(0.012, 0.012, 0.07, STEEL, at(0.45, 0.16, 0.055), 7);      // the sight
  kit.box(0.02, 2.2 * r, 0.012, LEATHER, at(0.26, 0, r * 1.26));
}

/** The base plate, flat, with ribs beneath, a socket on top and a handle. */
function plate(kit, paint) {
  kit.box(0.34, 0.27, 0.022, paint, at(0, 0, 0)).box(0.27, 0.34, 0.02, paint, at(0, 0, -0.001));
  for (const e of [-0.1, 0, 0.1]) kit.box(0.24, 0.014, 0.034, paint, at(0, e, -0.02)).box(0.014, 0.24, 0.034, paint, at(e, 0, -0.02));
  kit.post(0.055, 0.046, 0.04, DARK, at(0, 0, 0.028), 12).box(0.012, 0.11, 0.02, STEEL, at(-0.15, 0, 0.03));
}

/** One leg of the mortar's bipod, from the collar along x; the left one has the wheel that lays the tube. */
function leaf(kit, paint, side) {
  kit.rod(0.016, 0.013, 0.46, paint, at(0.24), 8).rod(0.02, 0.02, 0.05, DARK, at(0.2), 8).add(new THREE.SphereGeometry(0.02, 8, 6), DARK);
  kit.box(0.012, 0.07, 0.07, STEEL, at(0.475)).rod(0.012, 0.003, 0.05, STEEL, at(0.5), 6);
  if (side > 0) kit.add(new THREE.TorusGeometry(0.036, 0.007, 5, 12).rotateX(Math.PI / 2), DARK, at(0.06, 0.05, 0)).rod(0.006, 0.006, 0.05, STEEL, at(0.06, 0.025, 0, 0, 0, Math.PI / 2), 5);
}

/** A mortar bomb with its nose along x. */
function bomb(kit, place) {
  const put = (x, r0, r1, l, color) => kit.rod(r0, r1, l, color, place.clone().multiply(at(x)), 9);
  put(0.03, 0.017, 0.028, 0.05, OLIVE); put(0.08, 0.028, 0.028, 0.05, OLIVE); put(0.125, 0.028, 0.012, 0.04, OLIVE); put(0.155, 0.011, 0.005, 0.025, BRASS); put(-0.03, 0.01, 0.01, 0.08, STEEL);
  for (const a of [0, Math.PI / 2]) kit.box(0.035, 0.05, 0.004, STEEL, place.clone().multiply(at(-0.055, 0, 0, a)));
}

/** A box of mortar bombs, its foot at the origin. */
function bombs(kit, open) {
  kit.box(0.34, 0.17, 0.24, BOX, at(0, 0, 0.12));
  for (const x of [-0.12, 0.12]) kit.box(0.02, 0.178, 0.246, DARK, at(x, 0, 0.12));
  if (open) {
    kit.box(0.31, 0.14, 0.006, '#17160f', at(0, 0, 0.242)).box(0.34, 0.012, 0.17, BOX, at(0, 0.15, 0.27, -0.9));
    for (const x of [-0.1, 0, 0.1]) for (const y of [-0.035, 0.035]) if (x || y > 0) bomb(kit, at(x, y, 0.17, 0, -Math.PI / 2));
  } else kit.box(0.35, 0.18, 0.02, OLIVE, at(0, 0, 0.245));
  kit.box(0.11, 0.022, 0.016, LEATHER, at(0, open ? -0.09 : 0, open ? 0.2 : 0.275));
}

/** The head of the tripod, with the arc the gun turns on. */
function cradle(kit, paint) {
  kit.post(0.045, 0.035, 0.05, paint, at(0, 0, -0.02), 12).box(0.13, 0.1, 0.014, DARK, at(0, 0, 0.008));
  for (const s of [1, -1]) kit.box(0.09, 0.012, 0.09, paint, at(0, s * 0.045, 0.05));
  kit.rod(0.01, 0.01, 0.12, STEEL, at(0, 0, 0.075, 0, 0, Math.PI / 2), 6).add(new THREE.TorusGeometry(0.15, 0.009, 5, 12, 1.3).rotateZ(Math.PI - 0.65), STEEL, at(0.0, 0, 0.0));
}

/** A leg of the tripod along x, with a joint, a clamp and a spade. */
function strut(kit, paint, long) {
  kit.rod(0.02, 0.018, long * 0.55, paint, at(long * 0.275), 8).rod(0.014, 0.014, long * 0.5, BRIGHT, at(long * 0.72), 7).rod(0.026, 0.026, 0.05, DARK, at(long * 0.54), 8);
  kit.box(0.02, 0.1, 0.07, STEEL, at(long - 0.02)).box(0.05, 0.02, 0.05, DARK, at(long * 0.54, 0, 0.03));
}

/** The belt, from the gun down to its box on the left. */
function belt(kit) {
  const points = [[-0.1, 0.05, 0.0], [-0.1, 0.12, 0.015], [-0.11, 0.2, -0.03], [-0.115, 0.27, -0.12], [-0.12, 0.32, -0.22], [-0.12, 0.35, -0.34]].map((p) => new THREE.Vector3(...p)), curve = new THREE.CatmullRomCurve3(points), n = 22;
  for (let i = 0; i <= n; i++) {
    const p = curve.getPoint(i / n), t = curve.getTangent(i / n), lean = Math.atan2(-t.z, t.y);
    kit.rod(0.0065, 0.006, 0.05, BRASS, at(p.x, p.y, p.z, -lean), 5).rod(0.006, 0.001, 0.02, '#8a5a3a', at(p.x + 0.034, p.y, p.z, -lean), 5).box(0.02, 0.017, 0.006, DARK, at(p.x - 0.008, p.y, p.z, -lean));
  }
}

/** A box of belted rounds, its foot at the origin. */
function ammunition(kit, open) {
  kit.box(0.28, 0.11, 0.2, BOX, at(0, 0, 0.1)).box(0.286, 0.116, 0.014, OLIVE, at(0, 0, 0.04));
  if (open) {
    kit.box(0.26, 0.09, 0.006, '#17160f', at(0, 0, 0.202)).box(0.28, 0.01, 0.11, BOX, at(0, 0.075, 0.235, -0.7));
    for (let i = 0; i < 6; i++) kit.rod(0.007, 0.006, 0.075, BRASS, at(-0.02, -0.03 + i * 0.012, 0.208), 5);
  } else kit.box(0.288, 0.118, 0.018, OLIVE, at(0, 0, 0.205)).box(0.1, 0.02, 0.014, LEATHER, at(0, 0, 0.234));
  kit.box(0.012, 0.04, 0.07, STEEL, at(0.145, 0, 0.17));
}

// ---- the team --------------------------------------------------------------------

const cloth = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });
const WORN = ['body', 'head', 'thigh', 'shin', 'upper', 'fore', 'light', 'rifle'], TWICE = ['thigh', 'shin', 'upper', 'fore'];
const HOW = { 'set up': 1, changing: 0.72, carried: 0 };
/** How much of the time from `a` to `b` is over, without a jerk at either end. */
const part = (up, a, b) => { const k = Math.min(1, Math.max(0, (up - a) / (b - a))); return k * k * (3 - 2 * k); };
const mix = (a, b, k) => a + (b - a) * k;

export class Team3D extends Drawn3D {
  /** `kind` and `version` are of SIZES: a weapon with `team`. */
  constructor(kind, color, { id = 'a1', version = SIZES[kind].versions[0] } = {}) {
    super(id, color, 0);
    this.size = SIZES[kind]; this.kind = kind; this.version = version;
    Object.assign(this, TEAMS[kind](this.size.gun));
    const paint = new THREE.Color(OLIVE).lerp(new THREE.Color(color), 0.16);
    for (const p of this.pieces) {
      const kit = new Kit();
      p.make(kit, paint);
      p.mesh = this._mesh(kit, this.frame, p.group ?? TURRET);
      p.mesh.name = p.name; p.mesh.matrixAutoUpdate = false;
    }
    this.grime.uMuzzle.value = this.size.gun.length;
    this.rig = new Rig(); this.meshes = {};
    const shapes = partsOf(color);
    for (const name of WORN) {
      const mesh = new THREE.InstancedMesh(shapes[name], cloth, this.men.length * (TWICE.includes(name) ? 2 : 1));
      mesh.name = 'man'; mesh.castShadow = true; mesh.frustumCulled = false;
      this.frame.add(mesh); this.meshes[name] = mesh;
    }
    this.chests = this.men.map(() => new THREE.Matrix4());
    this.update({ pos: [0, 0, 0], rot: [1, 0, 0, 0], left: 0 });
  }

  /** `pose` as for a machine: `left` is the way walked. `use` is for the weapon. `up`: from 0, carried, to 1, ready to fire. */
  update(pose, use = { dirt: 0, wear: 0, powder: 0 }, up = HOW[this.version]) {
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    for (const name of WORN) this.meshes[name].count = 0;
    const there = part(up, 0, 0.55), down = part(up, 0.25, 0.85), off = part(up, 0.45, 1);
    this.men.forEach((man, i) => this._man(man, i, there, down, off, pose.left));
    for (const name of WORN) { this.meshes[name].instanceMatrix.needsUpdate = true; this.meshes[name].visible = this.meshes[name].count > 0; }
    for (const p of this.pieces) {
      M.multiplyMatrices(this.chests[p.on], p.there).decompose(from.p, from.q, from.s);
      p.up.decompose(to.p, to.q, to.s);
      p.mesh.matrix.compose(from.p.lerp(to.p, off), from.q.slerp(to.q, off), from.s.setScalar(1));
      p.mesh.visible = !p.gone || off > 0.95;
    }
    this._use(use);
  }

  /** `there`: how near he is to his place, `down`: to how he sits or lies in it, `off`: his load to where it belongs. */
  _man(man, i, there, down, off, walked) {
    const { rig } = this, { P } = rig, a = BODY[man.load], b = BODY[man.body];
    P.fill(0);
    for (let k = 0; k < 9; k++) P[HZ + k] = mix(a[k], b[k], down);
    P[TWIST] = 0; P[HEAD] = mix(a[10], b[10], down);
    // His stride, while he carries: each man in step with himself only.
    const amp = (1 - there) * 0.42, phase = (walked / 1.5 + i * 0.37) * Math.PI * 2, s = Math.sin(phase), c = Math.cos(phase);
    P[THA] += amp * s; P[THB] -= amp * s; P[KNA] += amp * Math.max(0, -c) * 1.1; P[KNB] += amp * Math.max(0, c) * 1.1;
    settle(P, 0.03);
    const [x1, y1, turn] = man.post, [x0, y0] = man.march;
    rig.root.copy(at(mix(x0, x1, there), mix(y0, y1, there), 0, 0, 0, turn * there));
    const chest = at(0, 0, P[HZ]).multiply(at(0, 0, 0, 0, P[LEAN], 0));
    this.chests[i].multiplyMatrices(rig.root, chest);
    // Hands: on his load, or on the weapon, seen from where he will be.
    M.copy(at(x1, y1, 0, 0, 0, turn)).invert();
    [LX, RX].forEach((h, side) => {
      V.set(...man.carry[side]).applyMatrix4(chest); W.set(...man.hands[side]).applyMatrix4(M);
      P[h] = mix(V.x, W.x, off); P[h + 1] = mix(V.y, W.y, off); P[h + 2] = mix(V.z, W.z, off);
    });
    if (man.rifle) {                 // slung, muzzle up, behind the shoulder that carries nothing
      V.set(-0.2, 0.1, 0.12).applyMatrix4(chest);
      P[GX] = V.x; P[GY] = V.y; P[GZ] = V.z; P[GP] = P[LEAN] - 1.42; P[GYAW] = 0; P[GROLL] = 0.3;
    }
    rig._body(this.meshes, man.rifle ? 'rifle' : null, Math.min(1, Math.max(0, P[LYING])), 0);
    if (!this.pieces.some((p) => p.on === i && (p.name === 'plate' || p.name === 'head'))) rig._put(this.meshes.light, rig.chest);      // no pack under a load on the back
  }
}

const M = new THREE.Matrix4(), V = new THREE.Vector3(), W = new THREE.Vector3();
const place = () => ({ p: new THREE.Vector3(), q: new THREE.Quaternion(), s: new THREE.Vector3() }), from = place(), to = place();
