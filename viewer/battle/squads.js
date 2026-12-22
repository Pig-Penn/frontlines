// Infantry (contracts 12.10): every man of a side is drawn in one go, as a few
// instanced boxes (body, thigh, shin, arms, gun), so a side is five draws however
// many squads it has. Where each man is, how he stands and which way he looks
// all come from `replay.menAt`, so scrubbing gives the same picture. A man is
// built like the small figures that leave a wreck (machines.js soldierGeometry):
// the same proportions, with a helmet and shoulder patches in his side's colour.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { noise } from './replay.js';

const CAP = 128;                 // men a side can show
const THIGH = 0.4, HIP = 0.1;    // leg and half the width of the hips, metres
// What a man's body does in each pose, as [hip height, lean forward, thigh back (leg A, leg B), knee bend (A, B), rifle down, lying (0 to 1), roll about the hip].
const BODY = [
  [0.78, 0.04, 0, 0, 0, 0, 0.12, 0, 0],            // stand
  [0.7, 0.34, 0, 0, 0.25, 0.25, 0.65, 0, 0],       // run
  [0.52, 0.14, -1.25, 0.15, 1.25, 1.65, 0, 0, 0],  // kneel
  [0.16, 1.5, 1.5, 1.54, 0.08, 0.14, 0, 1, 0],     // lie
  [0.25, 1.4, 1.2, 1.7, 0.1, 0.5, 0.15, 1, 1.25],  // down
];
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const ease = (k) => k * k * (3 - 2 * k);

/** One soldier's parts, each with its origin at the joint it turns about. */
function parts(side, cloth) {
  const col = new THREE.Color(side), tunic = col.clone().multiplyScalar(0.5).lerp(new THREE.Color('#6b6345'), 0.4), helmet = col.clone().lerp(new THREE.Color('#ffffff'), 0.12);
  const body = new Kit();
  body.box(0.26, 0.46, 0.6, tunic, at(0, 0, 0.3));                               // chest, from the hip up
  body.box(0.16, 0.34, 0.4, '#3d3a2a', at(-0.2, 0, 0.34));                       // pack
  for (const s of [1, -1]) body.box(0.13, 0.13, 0.12, helmet, at(0, s * 0.27, 0.56));          // shoulder patches
  body.add(new THREE.IcosahedronGeometry(0.13, 0), '#c89b78', at(0, 0, 0.73));
  body.add(new THREE.SphereGeometry(0.18, 8, 4, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), helmet, at(0, 0, 0.77));
  const thigh = new Kit().box(0.2, 0.17, THIGH, '#4a4433', at(0, 0, -THIGH / 2));
  const shin = new Kit().box(0.17, 0.15, THIGH, '#4a4433', at(0, 0, -THIGH / 2));
  shin.box(0.3, 0.14, 0.1, '#2a2620', at(0.07, 0, -THIGH + 0.03));
  const arms = new Kit();
  for (const s of [1, -1]) arms.box(0.5, 0.1, 0.12, tunic, at(0.24, s * 0.17, 0));
  const gun = new Kit().box(0.95, 0.05, 0.07, '#2b2a26', at(0.5, 0, -0.02)).box(0.25, 0.06, 0.1, '#6a4a2e', at(0.06, 0, -0.03));
  return { body: body.geometry(), thigh: thigh.geometry(), shin: shin.geometry(), arms: arms.geometry(), gun: gun.geometry() };
}

export class Squads3D {
  constructor(scene, replay, ground, colors) {
    Object.assign(this, { scene, replay, ground, colors });
    this.sides = {};
    this.shownIds = new Set();           // squads drawn in the last picture
    this.buffer = {};
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1 });
    for (const side of ['a', 'b']) {
      const geo = parts(colors[side]), make = (g, n, shadow) => {
        const m = new THREE.InstancedMesh(g, material, n);
        m.count = 0; m.frustumCulled = false; m.castShadow = shadow;
        m.boundingSphere = new THREE.Sphere(new THREE.Vector3(ground.size / 2, ground.size / 2, 0), ground.size);      // a click may land anywhere
        scene.add(m);
        return m;
      };
      this.sides[side] = { body: make(geo.body, CAP, true), thigh: make(geo.thigh, CAP * 2, true), shin: make(geo.shin, CAP * 2, true),
        arms: make(geo.arms, CAP, false), gun: make(geo.gun, CAP, true), owners: [], men: [] };
    }
    this.m = [0, 1, 2, 3, 4].map(() => new THREE.Matrix4());
    this.q = new THREE.Quaternion(); this.p = new THREE.Vector3(); this.s = new THREE.Vector3(); this.up = new THREE.Vector3(0, 0, 1);
    this.tilt = new THREE.Quaternion(); this.yaw = new THREE.Quaternion(); this.color = new THREE.Color();
  }

  /** Whether a squad was drawn in the last picture. */
  shown(id) { return this.shownIds.has(id); }

  /** The squad and man (from 0) under an instance of a side's body mesh, or null. */
  owner(side, instance) { const s = this.sides[side]; return s && s.owners[instance] ? { squad: s.owners[instance], man: s.men[instance] } : null; }

  /** All the men at time t, as the view sees them. `distance` is the camera's: far off the men are drawn larger, or they would be specks. */
  update(t, view, distance) {
    const { replay } = this, big = Math.min(3.5, Math.max(1, distance / 200));
    for (const s of Object.values(this.sides)) { s.owners.length = 0; s.men.length = 0; s.body.count = s.thigh.count = s.shin.count = s.arms.count = s.gun.count = 0; }
    this.shownIds.clear();
    for (const q of replay.squads.values()) {
      if (!replay.drawn(view, q.id, t) || !q.n) continue;
      this.shownIds.add(q.id);
      const men = replay.menAt(q.id, t, this.buffer[q.id] ||= {});
      const out = this.sides[q.side];
      for (let i = 0; i < men.n && out.body.count < CAP; i++) this._man(out, q, i, men, t, big);
    }
    for (const s of Object.values(this.sides)) {
      for (const k of ['body', 'thigh', 'shin', 'arms', 'gun']) { s[k].instanceMatrix.needsUpdate = true; s[k].visible = s[k].count > 0; }
      if (s.body.instanceColor) s.body.instanceColor.needsUpdate = true;
    }
  }

  _man(out, q, i, men, t, big) {
    const x = men.x[i], y = men.y[i], speed = men.speed[i], state = men.state[i], pose = men.pose[i], cur = BODY[pose] || BODY[0];
    const crawl = (pose === 3 && speed > 0.15) || (pose === 4 && speed > 0.15);
    // Standing and moving is a jog: it leans into it as it goes faster.
    const stance = (p) => (p === 0 && speed > 0.5 ? mix(BODY[0], BODY[1], Math.min(0.85, speed / 3.2)) : BODY[p] || BODY[0]);
    const P = mix(stance(men.prev[i]), stance(pose), ease(men.blend[i]));
    if (state === 1) { P[0] -= 0.04; P[1] += 0.2; }
    const amp = state === 2 ? 0 : crawl ? 0.35 : Math.min(1, Math.max(0, (speed - 0.4) / 3.6)) * (state === 1 ? 0.6 : 1) * (pose === 3 ? 0 : 1);
    const freq = crawl ? 1.1 : 1.7 + Math.min(1, speed / 5) * 1.3, ph = (t * freq + noise(i + 1, q.id.charCodeAt(1) * 7) * 3) * Math.PI * 2;
    const swing = amp * (crawl ? 0.4 : 0.85), bend = amp * (crawl ? 0.5 : 0.95), sn = Math.sin(ph), cs = Math.cos(ph);
    const bob = crawl ? 0 : Math.abs(sn) * 0.05 * amp * Math.min(1, P[0] / 0.6);
    const thighA = P[2] + swing * sn, thighB = P[3] - swing * sn, kneeA = P[4] + bend * Math.max(0, cs), kneeB = P[5] + bend * Math.max(0, -cs);
    const [root, step, joint, put, turn] = this.m, { p, q: quat, s, ground } = this;
    // The root stands on the ground, turned the way he looks; a man lying follows the slope.
    const n = ground.normal(x, y, 1.2), lying = P[7];
    this.tilt.setFromUnitVectors(this.up, p.set(n[0] * lying, n[1] * lying, 1 - lying + n[2] * lying).normalize());
    this.yaw.setFromAxisAngle(this.up, men.face[i]);
    quat.copy(this.tilt).multiply(this.yaw);
    root.compose(p.set(x, y, ground.height(x, y) + bob), quat, s.setScalar(big));
    root.multiply(step.makeTranslation(0, 0, P[0])).multiply(step.makeRotationX(P[8]));      // root is now the hip
    // The chest, from the hip up.
    put.copy(root).multiply(step.makeRotationY(P[1]));
    out.body.setMatrixAt(out.body.count, put);
    this.color.setRGB(state === 2 ? 0.7 : 1, state === 2 ? 0.7 : state === 1 ? 0.88 : 1, state === 2 ? 0.68 : state === 1 ? 0.78 : 1);
    out.body.setColorAt(out.body.count, this.color);
    out.owners[out.body.count] = q.id; out.men[out.body.count] = i;
    out.body.count += 1;
    // The arms and the rifle from the shoulder, held down by P[6] whatever the chest does.
    put.copy(root).multiply(step.makeTranslation(0.62 * Math.sin(P[1]), 0, 0.62 * Math.cos(P[1]))).multiply(step.makeRotationY(state === 2 ? 0.2 : P[6]));
    out.arms.setMatrixAt(out.arms.count, put); out.arms.count += 1;
    const mg = q.guns[i] === 'mg';
    put.multiply(step.makeScale(1, mg ? 2.2 : 1, mg ? 2.2 : 1));
    out.gun.setMatrixAt(out.gun.count, put); out.gun.count += 1;
    for (const [side, thigh, knee] of [[1, thighA, kneeA], [-1, thighB, kneeB]]) {
      joint.copy(root).multiply(step.makeTranslation(0, side * HIP, 0)).multiply(step.makeRotationY(thigh));
      out.thigh.setMatrixAt(out.thigh.count, joint); out.thigh.count += 1;
      turn.copy(joint).multiply(step.makeTranslation(0, 0, -THIGH)).multiply(step.makeRotationY(knee));
      out.shin.setMatrixAt(out.shin.count, turn); out.shin.count += 1;
    }
  }
}
