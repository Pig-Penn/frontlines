// Vehicles that are drawn but not in the game yet: a utility truck, a prime
// mover, a light tank destroyer and a utility car. The engine and the parts
// catalog do not know them, and no battle shows them; the showroom does.
// SIZES has every measurement, for a catalog entry to be written from later.
// This module puts a vehicle together and moves it; the bodies are built in
// trucks.js, tractor.js and destroyer.js out of coachwork.js. Paint, dirt, wear,
// tracks, numbers and men are those of the machines.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { crewGeometry } from './crew.js';
import { Machine3D, paintOf } from './machines.js';
import { DARK, LINK, STEEL, rollTracks } from './tanks.js';
import { noise, wheelLift } from './replay.js';
import { HULL, WHEEL, grime, numberColor, trackColor, weatheredMaterial } from './weather.js';
import { roadWheel } from './coachwork.js';
import { truck, utilityCar } from './trucks.js';
import { primeMover } from './tractor.js';
import { destroyer } from './destroyer.js';

const NEW = { dirt: 0, wear: 0, powder: 0 };

/** Metres; x forward from the middle, y to the left, z up from the ground.
 *
 * length, width, height: all that is drawn but the men, the gun and the aerial; `heights` where a version differs.
 * up: how high the centre of mass is, which is the origin of `root` as on a machine.
 * wheels: r and w of a tyre, `out` the middle of a single wheel from the middle of the vehicle (a pair sits 0.4 w further
 *   in, so that its outer tyre is about in line), axles from front to rear, how
 *   many of them steer, how far a wheel moves up and down, and which axles have two tyres a side.
 * tracks: length and width of a track, `gauge` between their inner edges.
 * seats: x and y of a man's hips and the z of the floor under his boots; `only` for one version; one `on` the turret
 *   turns with it. hook: where something is towed, [x, z]. post: of a machine gun that is fixed ahead for now; if it is to
 *   turn, it must rise first: at 0 to 40 degrees left it would hit the men in front.
 * gun: where it turns and tips, how far each way (degrees), and the gun, as in the catalog. */
export const SIZES = {
  truck: {
    name: 'Utility truck (6 wheels)', versions: ['covered', 'open'],
    length: 6.47, width: 2.2, height: 2.8, up: 1.0,
    wheels: { r: 0.44, w: 0.24, out: 0.86, axles: [2.05, -1.15, -2.15], steer: 1, travel: 0.09, dual: [false, true, true] },
    seats: [{ who: 'driver', x: 0.82, y: 0.42, z: 0.92, pose: 'drive', dress: 'gunner' }, { who: 'mate', x: 0.82, y: -0.42, z: 0.92, pose: 'ride', dress: 'loader' }],
    bed: { from: -3.05, to: -0.1, wide: 2.06, floor: 1.1 }, hook: [-3.17, 0.72],
  },
  prime_mover: {
    name: 'Prime mover (tracked artillery tractor)', versions: ['standard'],
    length: 5.8, width: 2.68, height: 2.24, up: 0.95,
    tracks: { length: 5.1, width: 0.42, gauge: 1.7 },
    seats: [{ who: 'driver', x: 0.98, y: 0.5, z: 0.98, pose: 'drive', dress: 'gunner' }, { who: 'commander', x: 0.98, y: -0.5, z: 0.98, pose: 'ride', dress: 'gun commander' },
      ...[0.1, -0.78].flatMap((x, row) => [0.72, 0, -0.72].map((y, i) => ({ who: `gunner ${row * 3 + i + 1}`, x, y, z: 0.98, pose: 'ride', dress: i === 1 ? 'loader' : 'gunner' })))],
    hook: [-2.8, 0.72],
  },
  light_destroyer: {
    name: 'Light tank destroyer (open, fixed gun)', versions: ['standard'],
    length: 4.9, width: 2.82, height: 1.74, up: 0.85,
    tracks: { length: 4.6, width: 0.38, gauge: 2.0 },
    seats: [{ who: 'driver', x: 1.24, y: 0.56, z: 0.5, pose: 'crouch', dress: 'tanker' }, { who: 'gunner', x: -0.36, y: 0.56, z: 0.52, pose: 'lay', dress: 'tanker', on: 'turret' },
      { who: 'commander', x: -1.2, y: -0.42, z: 0.52, pose: 'look', dress: 'tank commander' }],
    gun: { at: [0.5, 0, 1.46], traverse: 12, elevation: [-6, 14], calibre: 75, length: 3.6, pen: 135, reload: 6 },
    armour: { front: 25, side: 12, rear: 10 }, hook: [-2.38, 0.6],
  },
  utility_car: {
    name: 'Utility car (4 seats)', versions: ['standard', 'gun'],
    length: 3.52, width: 1.6, height: 1.62, heights: { gun: 1.78 }, up: 0.62,
    wheels: { r: 0.36, w: 0.16, out: 0.66, axles: [1.08, -1.06], steer: 1, travel: 0.08, dual: [false, false] },
    seats: [{ who: 'driver', x: 0.0, y: 0.31, z: 0.49, pose: 'drive', dress: 'gunner' }, { who: 'front seat', x: 0.0, y: -0.31, z: 0.49, pose: 'ride', dress: 'gun commander' },
      { who: 'rear left', x: -0.8, y: 0.31, z: 0.49, pose: 'ride', dress: 'gunner', only: 'standard' }, { who: 'rear right', x: -0.8, y: -0.31, z: 0.49, pose: 'ride', dress: 'gunner', only: 'standard' },
      { who: 'machine gunner', x: -0.98, y: 0, z: 0.49, pose: 'post', dress: 'gunner', only: 'gun' }],
    post: { x: -0.62, z: 1.6 }, hook: [-1.66, 0.5],
  },
};
const BODIES = { truck, prime_mover: primeMover, light_destroyer: destroyer, utility_car: utilityCar };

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

export class Vehicle3D extends Drawn3D {
  /** `kind` and `version` are of SIZES; `land` is {ground}, for the wheels to follow; `empty` leaves the men out. */
  constructor(kind, color, { id = 'a1', version = SIZES[kind].versions[0], land = null, empty = false } = {}) {
    const size = SIZES[kind];
    super(id, color, size.up);
    Object.assign(this, { kind, size, version, land });
    const kit = new Kit(), panes = new Kit();
    if (size.gun) this._gunAt(size.gun);
    BODIES[kind](this, kit, panes);
    this.body = this._mesh(kit, this.frame, HULL);
    if (panes.pos.length) { const pane = new THREE.Mesh(panes.geometry(), glassMaterial()); pane.name = 'glass'; this.frame.add(pane); }
    if (size.wheels) {
      const { r, w, out, axles, steer, travel, dual } = size.wheels;
      axles.forEach((x, i) => this._axle(this.frame, x, r, dual[i] ? w * 2.05 : w, out - (dual[i] ? w * 0.4 : 0), { dual: dual[i], steers: i < steer, travel }));
      const fixed = axles.slice(steer);
      this.wheelbase = axles[0] - fixed.reduce((a, b) => a + b, 0) / fixed.length;
    }
    this.grime.uLong.value = size.length / 2;
    this.crew = new Map();
    for (const { who, x, y, z, pose, dress, only, on } of empty ? [] : size.seats) {
      if (only && only !== version) continue;
      const man = new THREE.Mesh(crewGeometry(color, pose, dress), this.material);
      man.castShadow = true; man.name = 'man';
      if (on) { const [gx, gy, gz] = size.gun.at; man.position.set(x - gx, y - gy, z - gz); this.turret.add(man); } else { man.position.set(x, y, z); this.frame.add(man); }
       this.crew.set(who, man);
    }
    this.update({ pos: [0, 0, size.up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 });
  }

  /** The gun turns about an upright through `at`, and tips about the same point. */
  _gunAt({ at: [x, y, z], length }) {
    this.turret.position.set(x, y, z); this.frame.add(this.turret);
    this.grime.uTurret.value.set(x, y, z); this.grime.uMuzzle.value = x + length;
  }

  /** Show it: `pose` as for a machine (Replay.pose), `use` how dirty and worn it is. */
  update(pose, use = NEW) {
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    if (this.size.gun) {
      const { traverse, elevation: [low, high] } = this.size.gun, rad = Math.PI / 180, most = traverse * rad;
      this.turret.rotation.z = Math.min(most, Math.max(-most, pose.turret));
      this.gun.rotation.y = -Math.min(high * rad, Math.max(low * rad, pose.gun));
    }
    if (this.belts) {
      [pose.left, pose.right].forEach((run, i) => { this.belts[i].material.map.offset.y = (run / LINK) % 1; });
      if (pose.left !== this.rolled[0] || pose.right !== this.rolled[1]) rollTracks(this, pose.left, pose.right);
    }
    const k = Math.tan(pose.steer || 0) / (this.wheelbase || 1);
    for (const { group, wheels, x, r, out, steers, travel } of this.axles) {
      const [l, rr] = wheels.map(({ side }) => (this.land ? wheelLift(this.land.ground, pose.pos, pose.rot, x, side * out, -this.up, travel, travel) : 0));
      group.position.z = r + (l + rr) / 2; group.rotation.x = Math.atan2(l - rr, 2 * out);
      for (const { pivot, mesh, side } of wheels) {
        pivot.rotation.z = steers ? Math.atan(k * this.wheelbase / (1 - k * side * out)) : 0;
        mesh.rotation.y = (side > 0 ? pose.left : pose.right) / r;
      }
    }
    this._use(use);
    if (this.towed) this._pull(pose, use);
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
