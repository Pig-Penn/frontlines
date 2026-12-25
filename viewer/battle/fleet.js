// The boats of a battle: boats.js draws them, this shows each as the files have it at any moment (contracts 15.10), with the
// torpedoes in the water and the sea they are in. A boat stands among the machines of the page and answers as they do.

import * as THREE from '../vendor/three.module.min.js';
import { Boat3D, torpedoMesh } from './boats.js';
import { Ribbon } from './shapes.js';
import { AFT } from './replay.js';
import { burnAt, lookAt } from './wrecks.js';

const UP = new THREE.Vector3(0, 0, 1), ACROSS = new THREE.Vector3(0, 1, 0), lying = new THREE.Quaternion();
const RUDDER = 0.55;                          // radians at full rudder
const STILL = Object.freeze({ list: 0, trim: 0, up: 0 });
const TRACK_S = 14, TORPEDOES = 16;            // how long the track of a torpedo stays, and how many are drawn at once at most
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const headingOf = ([w, x, y, z]) => Math.atan2(2 * (x * y + w * z), 1 - 2 * (y * y + z * z));

/** One boat, in place of a Machine3D. `pose` is Replay.pose of a boat. */
export class BoatShown extends Boat3D {
  constructor(unit, color, replay) {
    const { spec } = unit, kind = spec.hull_id, second = spec.aft;
    super(kind, color, {
      id: unit.id, version: kind === 'landing_craft' ? 'empty' : kind === 'armoured_gunboat' && second && second.turret.sky ? 'one turret' : undefined,
      turrets: [{ turret: spec.turret, gun: spec.gun, armour: spec.armour }, ...(second ? [{ turret: second.turret, gun: second.gun, armour: { turret: second.armour } }] : [])],
    });
    const { length, width, points } = this.size;
    for (const m of this.mounts) m.home = m.turret.position.clone();
    if (this.mounts[1] && !second) this.mounts[1].turret.visible = false;          // its place is left empty
    // What the effects ask of a machine.
    this.turret = this.mounts[0] ? this.mounts[0].turret : new THREE.Group();        // a landing craft has none
    this.turretAt = this.mounts[0] ? this.mounts[0].home.toArray() : [0, 0, 1]; this.turretHalf = [spec.turret.length / 2, spec.turret.width / 2, spec.turret.height / 2];
    this.enginePlace = points.engine; this.blastPlace = points.magazine;
    this.handle = new THREE.Mesh(new THREE.BoxGeometry(length + 2, width + 3, 6), new THREE.MeshBasicMaterial({ visible: false }));
    this.handle.position.z = 1.5; this.handle.userData.unit = unit.id; this.root.add(this.handle);
    Object.assign(this, { unit, spec, replay, look: 'whole', sway: null });
  }

  /** Its holes are the drawing's own: the more it has had, the more of them. */
  addMark() {}

  show(on) { this.shown = on; this.root.visible = on; this.turret.visible = on; }

  /** Each gun's bearing from the bow and how high it points. The files count the second gun's from astern. */
  _turns(pose) { return this.mounts.map((m, i) => (i ? { turn: Math.PI + (pose.aft || 0), rise: pose.aftGun || 0 } : { turn: pose.turret, rise: pose.gun })); }

  /** Where a muzzle is drawn, in the world, at a pose. */
  muzzleAt(pose, aft = false) {
    if (!this.mounts.length) return pose.pos;
    const i = aft ? 1 : 0, m = this.mounts[i], { turn, rise } = this._turns(pose)[i];
    const p = new THREE.Vector3(m.long - m.gun.position.x, 0, 0).applyAxisAngle(ACROSS, -rise).add(m.gun.position).applyAxisAngle(UP, turn).add(m.home)
      .applyQuaternion(lying.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]));
    return [p.x + pose.pos[0], p.y + pose.pos[1], p.z + pose.pos[2]];
  }

  /** As Machine3D.update; all of it follows from the moment. (The drawing's own constructor calls it with a pose alone.) */
  update(t, pose, state, sinceShot, flown, ducking, use) {
    if (!this.replay) { super.update(t, pose); return; }
    const { replay, unit } = this, out = state.status !== 'fighting', gone = out ? t - state.since : 0, sway = this.sway ? this.sway(t) : STILL;
    // One that only filled up and sank is not black, unless it burned.
    const plain = state.reason === 'sunk' && !unit.blasts.some((e) => e.t <= t), burn = burnAt(unit, plain ? { ...state, status: 'abandoned', turretOff: false } : state, t);
    this.look = lookAt(state, burn);
    if (this.mounts[0] && this.turret.parent !== this.frame) { this.frame.add(this.turret); this.turret.position.copy(this.mounts[0].home); this.turret.rotation.set(0, 0, 0); }
    const turrets = this._turns(pose).map(({ turn, rise }, i) => {
      const shot = replay.lastShot(unit.id, i > 0, t), since = shot ? t - shot.t : 99, drop = out ? Math.min(1, Math.max(0, gone) / 1.2) : 0;
      const kick = since < 0.06 ? since / 0.06 : Math.max(0, 1 - (since - 0.06) / 0.6);
      return { turn, rise: rise + (-0.05 - rise) * drop, back: kick * kick * 0.3 };
    });
    super.update({ pos: [pose.pos[0], pose.pos[1], pose.pos[2] + sway.up], rot: pose.rot, steer: (pose.rudder || 0) * RUDDER, prop: pose.screws || 0, turrets, ramp: pose.ramp || 0, wind: this._wind(pose) },
      { list: sway.list, trim: sway.trim, stores: replay.torpedoesLeft(unit.id, t), holes: 1 - Math.exp(-replay.holesMade(unit.id, t) / 5), burn, crew: !out, flag: !out, wear: use ? use.wear : 0 });
    if (!out) this._men(state);
    if (!flown || !this.mounts[0]) return;
    this.root.parent.add(this.turret);
    this.turret.position.copy(flown.pos); this.turret.quaternion.copy(flown.rot);
  }

  /** Who is lost is not at his place any more. */
  _men(state) {
    this.mounts.forEach((m, i) => { for (const [who, man] of m.crew) man.visible = state.crew[`${i ? AFT : ''}${who === 'layer' ? 'commander' : who}`] !== 'lost'; });
    for (const [who, man] of this.crew) man.visible = state.crew[who === 'helmsman' ? 'driver' : who] !== 'lost';
  }

  /** The flag streams with the wind and from the way it makes. */
  _wind(pose) {
    const heading = headingOf(pose.rot), v = pose.speed || 0;
    return Math.atan2(2 - Math.sin(heading) * v, 5 - Math.cos(heading) * v) - heading;
  }
}

/** Plain blue water with plain splashes. It answers as Sea of water.js does, and may be put aside for it. */
class Plain {
  constructor(scene, arena) {
    const size = arena.size * 6, m = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshStandardMaterial({ color: '#3f6272', roughness: 0.35, transparent: true, opacity: 0.86 }));
    m.position.set(arena.size / 2, arena.size / 2, arena.sea.level); m.receiveShadow = true; m.name = 'water';
    this.columns = new THREE.InstancedMesh(new THREE.ConeGeometry(0.5, 1, 9).rotateX(Math.PI / 2).translate(0, 0, 0.5), new THREE.MeshStandardMaterial({ color: '#e4ece8', transparent: true, opacity: 0.75, roughness: 1 }), 120);
    this.columns.frustumCulled = false; this.columns.count = 0;
    Object.assign(this, { scene, level: arena.sea.level, boats: [], torpedoes: [], splashes: [], tracks: [] });
    scene.add(m, this.columns);
  }

  splash(e) { this.splashes.push(e); }

  sway() { return STILL; }

  update(t) {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), k = new THREE.Vector3();
    let n = 0;
    for (const s of this.splashes) {
      const age = t - s.t, high = { bomb: 16, torpedo: 18 }[s.what] ?? 1 + (s.calibre || 50) * 0.07;
      if (age < 0 || age > 2.2 || n >= 120) continue;
      this.columns.setMatrixAt(n++, m.compose(p.set(s.pos[0], s.pos[1], this.level - 0.1), q, k.set(high * 0.3, high * 0.3, Math.max(0.02, high * (1 - (age / 1.1 - 1) ** 2)))));
    }
    this.columns.count = n; this.columns.instanceMatrix.needsUpdate = true;
    this.torpedoes.forEach((run, i) => {
      if (!this.tracks[i]) { this.tracks[i] = new Ribbon(12, '#e8f0ec', 0.5); this.tracks[i].mesh.material.depthTest = true; this.scene.add(this.tracks[i].mesh); }
      const last = Math.min(t, run.end ?? t), from = Math.max(run.t, t - TRACK_S), a = last > from ? run.at(last) : null, b = a && run.at(from), { mesh } = this.tracks[i];
      mesh.visible = !!b;
      if (b) this.tracks[i].lay((j) => [b[0] + (a[0] - b[0]) * j / 11, b[1] + (a[1] - b[1]) * j / 11, this.level + 0.05], 0.9);
    });
  }
}

/** The sea of a battle and what is on it. The boats are the BoatShown among the `machines`. */
export class Fleet {
  constructor(scene, replay, arena, machines) {
    Object.assign(this, { replay, view: 'both', read: 0, runs: 0, then: { pos: [0, 0, 0], rot: [1, 0, 0, 0] } });
    this.sea = new Plain(scene, arena);
    this.sea.boats = [...machines.values()].filter((m) => m instanceof BoatShown).map((model, seed) => {
      const own = { at: (t) => this._place(model.unit.id, t), size: model.size, model, sunk: null, seed };
      model.sway = (t) => (own.sunk !== null && t >= own.sunk ? STILL : this.sea.sway(own, t));          // on its way down it lies as the files have it
      return own;
    });
    this.meshes = Array.from({ length: TORPEDOES }, () => { const m = torpedoMesh(); m.visible = false; scene.add(m); return m; });
  }

  /** Where a boat is, [x, y, heading], or null when this view has none of it. */
  _place(id, t) {
    if (t < 0 || t > this.replay.end || !this.replay.drawn(this.view, id, t)) return null;
    const { pos, rot } = this.replay.pose(id, t, this.then);
    return [pos[0], pos[1], headingOf(rot)];
  }

  /** How high somebody stands at a place who may be in a landing craft or on its ramp at t, or null if there is none. */
  deck(x, y, t) {
    for (const { model } of this.sea.boats) {
      const { hold } = model.size;
      if (!hold || !model.shown) continue;
      const { pos: at, rot } = this.replay.pose(model.unit.id, t, this.then), way = headingOf(rot), c = Math.cos(way), s = Math.sin(way);
      const along = (x - at[0]) * c + (y - at[1]) * s, across = Math.abs((y - at[1]) * c - (x - at[0]) * s);
      if (across > hold.wide / 2 + 0.2 || along < hold.from || along > hold.to + 2) continue;
      const floor = at[2] + hold.floor;
      return along <= hold.to ? floor : [floor, (along - hold.to) / 2];
    }
    return null;
  }

  /** Read what has been loaded since the last call. */
  sync() {
    const { replay, sea } = this;
    for (; this.read < replay.events.length; this.read++) {
      const e = replay.events[this.read], shell = replay.shells.get(e.shell);
      if (!Array.isArray(e.pos)) continue;
      const fall = (what, calibre) => sea.splash({ t: e.t, pos: e.pos, what, calibre, seed: this.read });
      if (e.type === 'impact' && e.what === 'water') fall(shell && shell.kind === 'bomb' ? 'bomb' : 'shell', shell ? shell.calibre : 50);
      else if (e.type === 'sea' && e.what === 'struck') fall('torpedo');
      else if (e.type === 'air' && e.what === 'crash' && Math.abs(e.pos[2] - sea.level) < 0.05) fall('bomb');
    }
    for (const own of sea.boats) own.sunk = own.model.unit.sunk;
    for (; this.runs < replay.torpedoes.length; this.runs++) {
      const run = replay.torpedoes[this.runs];
      sea.torpedoes.push({ t: run.t, at: (t) => (this._sees(run) ? replay.torpedoAt(run, t) : null), get end() { return run.end; } });
    }
  }

  /** Whether this view has a torpedo: every one, or those of its own side and of boats it saw fire. */
  _sees(run) { return this.view === 'both' || String(run.by).startsWith(this.view) || this.replay.drawn(this.view, run.by, run.t); }

  /** After the boats have been updated for this picture. */
  update(t, camera) {
    let n = 0;
    for (const run of this.replay.torpedoes) {
      const at = n < TORPEDOES && this._sees(run) ? this.replay.torpedoAt(run, t) : null;
      if (!at) continue;
      const mesh = this.meshes[n++], since = t - run.t;                 // it leaves its rail above the water and dives in
      mesh.position.set(at[0], at[1], this.sea.level + clamp(0.9 - since * 2.4, -0.55, 0.9)); mesh.rotation.set(0, since < 0.6 ? 0.15 : 0, at[2], 'ZYX'); mesh.visible = true;
    }
    for (; n < TORPEDOES; n++) this.meshes[n].visible = false;
    this.sea.update(t, camera);
  }
}
