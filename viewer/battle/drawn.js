// What everything drawn after the first tanks and cars has in common: a frame that counts from the ground, paint, axles, and a
// vehicle put together from a table of sizes. vehicles.js has the vehicles that are not in the game, planes.js the planes,
// skyguns.js the anti-aircraft guns of a battle.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { STRIDE, crewGeometry } from './crew.js';
import { Machine3D, paintOf } from './machines.js';
import { DARK, LINK, STEEL, rollTracks } from './tanks.js';
import { noise, wheelLift } from './replay.js';
import { HULL, WHEEL, grime, numberColor, trackColor, weatheredMaterial } from './weather.js';
import { roadWheel } from './coachwork.js';

const NEW = { dirt: 0, wear: 0, powder: 0 };

let glass = null;
/** The one glass of all windscreens. */
function glassMaterial() {
  glass ||= new THREE.MeshStandardMaterial({ color: '#9fb4b4', transparent: true, opacity: 0.26, roughness: 0.15, metalness: 0.1, depthWrite: false, side: THREE.DoubleSide });
  return glass;
}

/** What a vehicle and a gun on tow have in common: a frame whose z counts from the ground, and paint. */
export class Drawn3D {
  constructor(id, color, up) {
    Object.assign(this, { unit: { id }, side: color, paint: paintOf(color), up });
    this.root = new THREE.Group(); this.frame = new THREE.Group();
    this.frame.position.z = -up; this.root.add(this.frame);
    this.grime = grime();
    for (const spot of [...this.grime.uScar.value, ...this.grime.uOpen.value, this.grime.uLid.value]) spot.w = 0;          // no hits, no fire
    this.material = weatheredMaterial(this.grime);
    this.numbers = []; this.links = []; this.riders = []; this.axles = [];
    this.turret = new THREE.Group(); this.gun = new THREE.Group(); this.barrel = new THREE.Group();
    this.gun.add(this.barrel); this.turret.add(this.gun);
    this.grime.uSeed.value = noise((id.charCodeAt(0) || 0) * 53 + (parseInt(id.slice(1), 10) || 0), 1) * 50;
  }

  /** An axle across the vehicle at x, with its wheels: it tips and rises with them. `width` is of one side's wheel, or pair. */
  _axle(parent, x, r, width, out, { dual = false, steers = false, travel = 0, shape = null } = {}) {
    const group = new THREE.Group(), kit = new Kit(), geometry = shape || roadWheel(r, width, this._shade(1.1), dual);
    group.position.set(x, 0, r); parent.add(group);
    kit.add(new THREE.CylinderGeometry(r * 0.13, r * 0.13, 2 * out, 8), STEEL);
    if (!steers) kit.add(new THREE.SphereGeometry(r * 0.36, 10, 7), this._shade(0.6));
    for (const s of [1, -1]) kit.add(new THREE.CylinderGeometry(r * 0.3, r * 0.3, 0.07, 10), DARK, at(0, s * (out - width * 0.5 - 0.02), 0));
    this._mesh(kit, group, WHEEL);
    const wheels = [1, -1].map((s) => {
      const pivot = new THREE.Group(), mesh = new THREE.Mesh(geometry, this.material);
      mesh.castShadow = mesh.receiveShadow = true;
      pivot.position.y = s * out; pivot.add(mesh); group.add(pivot);
      return { pivot, mesh, side: s };
    });
    this.axles.push({ group, wheels, x, r, out, steers, travel });
  }

  /** Dirt and wear, each from 0 to 1, as on the machines. */
  _use({ dirt, wear, powder }) {
    const u = this.grime;
    u.uMud.value = dirt; u.uWear.value = wear; u.uPowder.value = powder;
    for (const m of this.links) trackColor(m.color, dirt, 0);
    for (const m of this.numbers) numberColor(m.color, dirt, 0);
  }
}
for (const name of ['_mesh', '_shade', '_number']) Drawn3D.prototype[name] = Machine3D.prototype[name];

/** A vehicle or a gun that stands, put together from its sizes and by the function that draws its body. */
export class Carriage3D extends Drawn3D {
  /** `size` as in SIZES of vehicles.js, `body` is (this, kit, panes); `land` is {ground}, for the wheels to follow; `empty` leaves the men out. */
  constructor(size, body, color, { id = 'a1', kind = '', version = '', land = null, empty = false } = {}) {
    super(id, color, size.up);
    Object.assign(this, { kind, size, version, land });
    const kit = new Kit(), panes = new Kit();
    if (size.gun) this._gunAt(size.gun);
    if (size.second) {
      this.turret2 = new THREE.Group(); this.gun2 = new THREE.Group();
      this.turret2.position.set(...size.second.at); this.gun2.position.x = size.second.out || 0;
      this.turret2.add(this.gun2); this.frame.add(this.turret2);
    }
    body(this, kit, panes);
    if (kit.pos.length) this.body = this._mesh(kit, this.frame, HULL);
    if (panes.pos.length) { const pane = new THREE.Mesh(panes.geometry(), glassMaterial()); pane.name = 'glass'; this.frame.add(pane); }
    if (size.wheels) {
      const { r, w, out, axles, steer, travel, dual } = size.wheels;
      axles.forEach((x, i) => this._axle(this.frame, x, r, dual[i] ? w * 2.05 : w, out - (dual[i] ? w * 0.4 : 0), { dual: dual[i], steers: i < steer, travel, shape: this.wheelShape }));
      const fixed = axles.slice(steer);
      this.pivotAt = size.wheels.about ?? fixed.reduce((a, b) => a + b, 0) / fixed.length; this.wheelbase = axles[0] - this.pivotAt || 1;
    }
    this.grime.uLong.value = size.length / 2;
    this.crew = new Map();
    this.walkers = [];
    for (const { who, x, y, z, pose, dress: job, only, inside, on, turn = 0, walks } of empty ? [] : size.seats) {
      if (inside || (only && only !== version)) continue;
      const dress = size.faction === 2 ? `${job} 2` : job;
      const steps = walks === undefined ? null : Array.from({ length: STRIDE }, (_, i) => crewGeometry(color, `${pose}${(i + walks) % STRIDE}`, dress));
      const man = new THREE.Mesh(steps ? steps[0] : crewGeometry(color, pose, dress, size.gun?.shell), this.material);
      man.rotation.z = turn; man.castShadow = true; man.name = 'man';
      if (on) { const [gx, gy, gz] = size.gun.at; man.position.set(x - gx, y - gy, z - gz); } else man.position.set(x, y, z);
      (on ? this.turret : this.frame).add(man); this.crew.set(who, man);
      if (steps) this.walkers.push({ man, steps });
    }
    this.update({ pos: [0, 0, size.up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 });
  }

  /** The gun turns about an upright through `at`, and tips about the same point. */
  _gunAt({ at: [x, y, z], length, out = 0, side = 0 }) {
    this.turret.position.set(x, y, z); this.frame.add(this.turret);
    this.grime.uTurret.value.set(x, y, z); this.grime.uMuzzle.value = x + out + length; this.gun.position.set(out, side, 0); this.grime.uGun.value.set(out, side, 0);
  }

  /** Show it: `pose` as for a machine (Replay.pose), `use` how dirty and worn it is. */
  update(pose, use = NEW) {
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    if (this.size.gun) this.gun.rotation.y = this._aim(this.size.gun, this.turret, pose.turret, pose.gun) - (this.level || 0);
    if (this.size.second) this.gun2.rotation.y = this._aim(this.size.second, this.turret2, pose.turret2 || 0, pose.gun2 || 0);
    this.roll?.(pose.left, pose.right);
    if (this.belts) {
      const runs = [pose.left, pose.right].map((run) => run / (this.size.tracks.scale || 1));
      runs.forEach((run, i) => { this.belts[i].material.map.offset.y = (run / LINK) % 1; });
      if (runs[0] !== this.rolled[0] || runs[1] !== this.rolled[1]) rollTracks(this, ...runs);
    }
    const k = Math.tan(pose.steer || 0) / (this.wheelbase || 1);
    for (const { group, wheels, x, r, out, steers, travel } of this.axles) {
      const [l, rr] = wheels.map(({ side }) => (this.land ? wheelLift(this.land.ground, pose.pos, pose.rot, x, side * out, -this.up, travel, travel) : 0));
      group.position.z = r + (l + rr) / 2; group.rotation.x = Math.atan2(l - rr, 2 * out);
      for (const { pivot, mesh, side } of wheels) {
        pivot.rotation.z = steers ? Math.atan(k * (x - this.pivotAt) / (1 - k * side * out)) : 0;
        mesh.rotation.y = (side > 0 ? pose.left : pose.right) / r;
      }
    }
    for (const { man, steps } of this.walkers) man.geometry = steps[((Math.floor((pose.left + pose.right) / 2 / 1.3 * STRIDE) % STRIDE) + STRIDE) % STRIDE];
    this._use(use);
    if (this.towed) this._pull(pose, use);
  }

  /** Turn a turret as far as it goes, and say how its gun is tipped. */
  _aim({ traverse, elevation: [low, high] }, group, turn, rise) {
    const rad = Math.PI / 180, most = traverse * rad;
    group.rotation.z = traverse < 180 ? Math.min(most, Math.max(-most, turn)) : turn;
    return -Math.min(high * rad, Math.max(low * rad, rise));
  }

  /** Hang a gun (TowedGun3D) on the hook; `turn` is how far it swings out behind. */
  tow(gun, turn = 0) {
    this.towed = { gun, turn };
    this.frame.add(gun.root);
    this._pull({ left: 0, right: 0 }, NEW);
  }

  _pull({ left, right }, use) {
    const { gun, turn } = this.towed, [x, z] = this.size.hook;
    gun.follow(new THREE.Vector3(x, 0, z), turn, (left + right) / 2, use);
  }
}
