// The mortar and machine gun teams of a battle (docs/battle-teams-contracts.md 17.8): a `Team3D` (teams.js) for every
// team, put where the files have its weapon and its men at the time shown, and the mortar bombs on their way.
// Squads3D leaves these men out. main.js loads this file only for a battle that has a team in it. Everything follows
// from the time shown, so it plays backwards.

import * as THREE from '../vendor/three.module.min.js';
import { Team3D } from './teams.js';
import { Kit, at } from './shapes.js';
import { MG_PERIOD, MG_ROUNDS, lastAt } from './replay.js';

const KIND = { mortar: 'mortar', heavy_mortar: 'heavy_mortar', light_mg: 'tripod_gun', heavy_mg: 'heavy_tripod_gun' };       // of teams.js
const SLIT_GUN = 1.28;       // metres over the ground that a gun stands to fire through the slit of a bunker
const TRAIL_S = 2.4, TRAIL_FROM = 0.12, TRAIL_STEP = 0.08, TRAILS = 1600, BOMBS = 96;
const ROOM = 0.42;           // metres from the middle line of a trench to where a man still stands clear of its walls
const LIE_S = 0.55;          // seconds to lie down under fire, or to get up

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const part = (t, a, b) => { const k = clamp01((t - a) / (b - a)); return k * k * (3 - 2 * k); };

/** How far the men of a squad have gone down under fire at t, 0 to 1. */
export function pinnedAt(q, t) {
  let i = Math.max(0, lastAt(q.states, t));
  const pinned = q.states[i].pinned;
  while (i > 0 && q.states[i - 1].pinned === pinned) i -= 1;
  const k = i > 0 ? part(t - q.states[i].t, 0, LIE_S) : 1;
  return pinned ? k : 1 - k;
}

export class Crews3D {
  constructor(scene, replay, ground, colors) {
    Object.assign(this, { scene, replay, ground, colors });
    this.teams = new Map();             // squad id -> {q, team, shown}
    for (const q of replay.squads.values()) {
      if (!q.weapon) continue;
      const team = new Team3D(KIND[q.weapon], colors[q.side], { id: q.id });
      team.root.userData.unit = q.id; team.root.visible = false;
      scene.add(team.root);
      this.teams.set(q.id, { q, team, shown: false });
    }
    this.probes = new Map();            // weapon -> a team that is never shown, to ask where a muzzle was
    this.muzzles = new Map();
    this.crew = {}; this.men = {};
    this.bombs = []; this.known = -1;
    this._meshes();
  }

  has(id) { return this.teams.has(id); }
  shown(id) { return !!this.teams.get(id)?.shown; }

  /** The team that a ray meets first: {id, distance}, or null. */
  pick(ray) {
    const roots = [...this.teams.values()].filter((c) => c.shown).map((c) => c.team.root), hit = ray.intersectObjects(roots, true)[0];
    if (!hit) return null;
    let o = hit.object;
    while (o && !o.userData.unit) o = o.parent;
    return o ? { id: o.userData.unit, distance: hit.distance } : null;
  }

  update(t, view, distance) {
    const big = Math.min(3, Math.max(1, distance / 220));          // as Squads3D draws its men larger from far off
    for (const c of this.teams.values()) {
      c.shown = this.replay.drawn(view, c.q.id, t) && c.q.n > 0;
      c.team.root.visible = c.shown;
      if (!c.shown) continue;
      this._show(c.team, c.q, t);
      c.team.root.scale.setScalar(big);
    }
  }

  /** Put a team as it is at t. */
  _show(team, q, t) {
    const { replay, ground } = this, c = replay.crewAt(q.id, t, this.crew), men = replay.menAt(q.id, t, this.men);
    const mortar = q.weapon.endsWith('mortar'), co = Math.cos(c.heading), si = Math.sin(c.heading);
    const dug = (x, y) => ground.height(x, y) - ground.floor(x, y) > 0.3;
    const floor = (x, y) => ground.floor(x, y), top = (x, y) => ground.height(x, y);
    // A mortar stands on the floor of a trench. A gun stands on its edge or behind the slit of a bunker, its men
    // standing to it where they would sit and lie.
    let z = mortar || c.up <= 0 ? floor(c.x, c.y) : top(c.x, c.y), step = false, raise = 0;
    const level = mortar && dug(c.x, c.y);
    if (!mortar && c.up > 0) {
      step = dug(c.x - co, c.y - si);
      if (this._bunker(c.x, c.y)) { step = true; raise = (SLIT_GUN - team.size.gun.at[2]) * part(c.up, 0.5, 0.8); }
    }
    const under = { height: level ? floor : top, floor, level, base: z };

    const states = [];
    let gait;
    for (let i = 0; i < Math.min(3, q.n); i++) {
      const state = replay.manState(q, i, t);
      if (state === 'down' || men.pose[i] === 4) {
        const h = q.hist[i], k = h ? lastAt(h, t) : -1;
        states.push({ state: 'down', since: k >= 0 ? t - h[k].t : 1e4, at: [men.x[i], men.y[i], men.face[i]] });
      } else {
        states.push(state === 'hurt' ? 'hurt' : 'up');
        gait ??= men.gait[i];
      }
    }

    const pose = { pos: [c.x, c.y, z], rot: [Math.cos(c.heading / 2), 0, 0, Math.sin(c.heading / 2)], left: 0, turret: c.laid, gun: 0 };
    const how = { speed: c.speed, gait, men: states, ground: under, pinned: pinnedAt(q, t), step, raise, adopt: true, within: level ? (x, y) => this._inTrench(x, y) : undefined };
    if (mortar) {
      const i = lastAt(q.shots, t), last = q.shots[i], next = q.shots[i + 1], rest = team.size.gun.rest * Math.PI / 180;
      const rise = (e) => { const v = e && e.vel; return v ? Math.atan2(v[2], Math.hypot(v[0], v[1])) : rest; };
      if (last) how.since = t - last.t;
      if (next && next.t - t < 12) how.until = next.t - t;
      const from = last ? rise(last) : rest;          // the tube is laid for the next bomb shortly before it goes in
      pose.gun = from + (next ? (rise(next) - from) * part(t - next.t, -2.5, -1.2) : 0);
      how.empty = replay.bombsLeft(q.id, t) === 0 && !(how.since < 1);
    } else {
      const fire = this._bursts(q), i = lastAt(fire, t), age = i < 0 ? Infinity : t - fire[i].t;
      how.rounds = i < 0 ? 0 : i * MG_ROUNDS + Math.min(MG_ROUNDS, age / MG_PERIOD);
      if (age < MG_ROUNDS * MG_PERIOD) how.since = age % MG_PERIOD;
    }
    team.update(pose, undefined, c.up, how);
  }

  /** The bursts of a team's gun, without those of its men's rifles. */
  _bursts(q) {
    if (q.mgKnown !== q.bursts.length) { q.mgKnown = q.bursts.length; q.mgBursts = q.bursts.filter((b) => b.with === 'mg'); }
    return q.mgBursts;
  }

  _bunker(x, y) {
    return (this.replay.works || []).some((w) => w && w.kind === 'bunker' && w.parts.some(([px, py, a]) => {
      const dx = x - px, dy = y - py;
      return Math.abs(dx * Math.cos(a) + dy * Math.sin(a)) < w.size[0] / 2 && Math.abs(dy * Math.cos(a) - dx * Math.sin(a)) < w.size[1] / 2;
    }));
  }

  /** The place in the trench nearest to (x, y) where a man has room. */
  _inTrench(x, y) {
    let best = null;
    for (const w of this.replay.works || []) {
      if (!w || w.kind !== 'trench') continue;
      for (const [px, py, a] of w.parts) {
        const co = Math.cos(a), si = Math.sin(a), dx = x - px, dy = y - py, half = w.size[1] / 2;
        const u = Math.max(-ROOM, Math.min(ROOM, dx * co + dy * si)), v = Math.max(-half, Math.min(half, dy * co - dx * si));
        const at_ = [px + u * co - v * si, py + u * si + v * co], far = Math.hypot(at_[0] - x, at_[1] - y);
        if (!best || far < best.far) best = { far, at: at_ };
      }
    }
    return best ? best.at : [x, y];
  }

  /** Where the muzzle of a team's weapon was at t, in the world: [x, y, z], or null for one that is no team. */
  muzzle(id, t) {
    const c = this.teams.get(id);
    if (!c) return null;
    const key = `${id} ${t}`;
    let out = this.muzzles.get(key);
    if (out) return out;
    let probe = this.probes.get(c.q.weapon);
    if (!probe) this.probes.set(c.q.weapon, probe = new Team3D(KIND[c.q.weapon], this.colors[c.q.side], { id }));
    this._show(probe, c.q, t);
    out = probe.at('muzzle').toArray();
    if (this.replay.end >= t + 0.5) this.muzzles.set(key, out);           // a battle that is being played may not have said all yet
    return out;
  }

  // ---- the bombs on their way -------------------------------------------------

  _meshes() {
    const kit = new Kit();                  // a bomb a metre long, its nose along x
    kit.rod(0.13, 0.13, 0.3, '#3c4230', at(0.02), 8).rod(0.13, 0.03, 0.27, '#3c4230', at(0.3), 8).rod(0.05, 0.02, 0.08, '#c8a24c', at(0.46), 8)
      .rod(0.05, 0.11, 0.2, '#3c4230', at(-0.23), 8).rod(0.035, 0.035, 0.2, '#2c2c28', at(-0.38), 6);
    for (const a of [0, Math.PI / 2]) kit.box(0.18, 0.28, 0.02, '#2c2c28', at(-0.4, 0, 0, a));
    const make = (geometry, material, count) => {
      const m = new THREE.InstancedMesh(geometry, material, count);
      m.count = 0; m.visible = false; m.frustumCulled = false; this.scene.add(m);
      return m;
    };
    this.shells = make(kit.geometry(), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7 }), BOMBS);
    this.trails = make(new THREE.CylinderGeometry(1, 1, 1, 5, 1, true).rotateZ(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: '#e9e4d4', transparent: true, opacity: 0.45, depthWrite: false, toneMapped: false }), TRAILS);
  }

  /** Every bomb in the air at t, and the thin trail behind it. */
  flying(t, view, camera) {
    const { replay, shells, trails } = this, x = new THREE.Vector3(1, 0, 0);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3(), s = new THREE.Vector3();
    if (this.known !== replay.shells.size) { this.known = replay.shells.size; this.bombs = [...replay.shells.values()].filter((shell) => shell.bomb).sort((p, r) => p.t - r.t); }
    shells.count = trails.count = 0;
    for (let i = lastAt(this.bombs, t); i >= 0; i--) {
      const shell = this.bombs[i], age = t - shell.t;
      if (age > 40) break;
      if ((view === 'a' || view === 'b') && !replay.shown(view, shell.by, shell.t)) continue;       // from an unseen tube it shows only where it lands
      const stop = shell.end ? shell.end.t - shell.t : shell.flight + 1;
      if (age > stop + TRAIL_S) continue;
      const muzzle = this.muzzle(shell.by, shell.t) || shell.pos;
      const path = (when) => { const p = replay.path(shell, when), near = Math.max(0, 1 - when / 1.2); return p.map((v, k) => v + (muzzle[k] - shell.pos[k]) * near); };
      const big = shell.calibre > 70 ? 1.35 : 1;
      if (age <= stop && shells.count < BOMBS) {
        a.set(...path(age)); d.set(...path(age + 0.05)).sub(a);
        if (d.lengthSq() < 1e-8) d.set(0, 0, -1);
        const size = Math.max(0.42 * big, a.distanceTo(camera.position) * 0.007 * big);
        shells.setMatrixAt(shells.count++, m.compose(a, q.setFromUnitVectors(x, d.normalize()), s.setScalar(size)));
      }
      // The trail: what it has flown in the last few seconds, thinner the longer ago.
      for (let k = Math.floor(Math.min(age, stop) / TRAIL_STEP); k >= 0 && trails.count < TRAILS; k--) {
        const from = k * TRAIL_STEP, to = Math.min(age, stop, (k + 1) * TRAIL_STEP), old = age - (from + to) / 2;
        if (old > TRAIL_S) break;
        if (to - from < 1e-4 || from < TRAIL_FROM) continue;          // clear of the muzzle
        a.set(...path(from)); b.set(...path(to)); d.subVectors(b, a);
        const long = d.length(), f = 1 - old / TRAIL_S;
        if (long < 1e-3) continue;
        b.add(a).multiplyScalar(0.5);
        const wide = Math.max(0.012, b.distanceTo(camera.position) * 0.0008) * big * f;
        trails.setMatrixAt(trails.count++, m.compose(b, q.setFromUnitVectors(x, d.divideScalar(long)), s.set(long, wide, wide)));
      }
    }
    for (const mesh of [shells, trails]) { mesh.visible = mesh.count > 0; mesh.instanceMatrix.needsUpdate = true; }
  }
}
