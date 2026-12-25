// The light anti-aircraft gun of a battle, on the ground and on a truck: the drawings of flak.js, shown as machines.js shows
// a machine, with its crew, its losses and its fire. By their hull's id.

import * as THREE from '../vendor/three.module.min.js';
import { Carriage3D } from './drawn.js';
import { crewGeometry } from './crew.js';
import { flak, flakTruck } from './flak.js';
import { burnAt, lookAt } from './wrecks.js';

const RAD = Math.PI / 180, turned = new THREE.Quaternion(), UP = new THREE.Vector3(0, 0, 1), ACROSS = new THREE.Vector3(0, 1, 0);
const NEW = { dirt: 0, wear: 0, powder: 0 };

/** `size`: as SIZES in vehicles.js has it under `drawing` (a test compares them; a battle does not load that list). `up`: how high the engine
 * holds the middle of its hull. `fire` and `blast`: where it burns, and where when it has blown up, from the ground. */
export const SKY_GUNS = {
  flak_gun: {
    drawing: 'flak', body: flak, up: 0.15, fire: [-1.2, 0, 0.4], blast: [-1.2, 0, 0.4],
    size: {
      name: 'Light anti-aircraft gun', versions: ['standard'], over: true, still: true,
      length: 3.8, width: 1.8, height: 1.75, up: 0.4,
      seats: [{ who: 'gunner', x: -0.22, y: 0.54, z: 0.2, pose: 'drive', dress: 'gunner', on: 'turret' }, { who: 'layer', x: -0.22, y: -0.555, z: 0.2, pose: 'drive', dress: 'gunner', on: 'turret' },
        { who: 'loader', x: -0.76, y: -0.52, z: 0.2, pose: 'serve', dress: 'loader', on: 'turret', turn: 0.8 }],
      gun: { at: [0, 0, 1.3], out: 0.14, traverse: 180, elevation: [-5, 85], calibre: 37, length: 1.76, pen: 45, reload: 0.5, shell: 37 },
      armour: { front: 8 }, hook: [-1.9, 0.11],
    },
  },
  flak_truck: {
    drawing: 'flak_truck', body: flakTruck, up: 1.0, fire: [2.1, 0, 1.3], blast: [-0.6, 0, 1.4],
    size: {
      name: 'Utility truck with an anti-aircraft gun', versions: ['standard'],
      length: 6.47, width: 2.2, height: 2.37, up: 1.0,
      wheels: { r: 0.48, w: 0.27, out: 0.87, axles: [2.07, -1.12, -2.16], steer: 1, travel: 0.09, dual: [false, true, true] },
      seats: [{ who: 'driver', x: 0.82, y: 0.42, z: 0.92, pose: 'drive', dress: 'gunner' }, { who: 'gunner', x: -1.87, y: 0.54, z: 1.18, pose: 'drive', dress: 'gunner', on: 'turret' }, { who: 'layer', x: -1.87, y: -0.555, z: 1.18, pose: 'drive', dress: 'gunner', on: 'turret' },
        { who: 'loader', x: -2.41, y: -0.52, z: 1.18, pose: 'serve', dress: 'loader', on: 'turret', turn: 0.8 }],
      gun: { at: [-1.65, 0, 2.28], out: 0.14, traverse: 180, elevation: [-5, 85], calibre: 37, length: 1.76, pen: 45, reload: 0.5, shell: 37 },
      bed: { from: -3.05, to: -0.1, wide: 2.06, floor: 1.18, flat: true }, hook: [-3.17, 0.72],
    },
  },
};
const SEAT = { layer: 'commander' };           // the engine's name for the man on the right

export class SkyGun3D extends Carriage3D {
  constructor(unit, color, land = null) {
    const { size, body, up, fire, blast } = SKY_GUNS[unit.spec.hull_id];
    super(size, body, color, { id: unit.id, kind: unit.spec.hull_id, version: 'standard', land });
    Object.assign(this, { unit, spec: unit.spec, up, marks: [], look: 'whole' });
    this.frame.position.z = -up;
    const [x, y, z] = size.gun.at, { hull, turret } = unit.spec;
    this.turretAt = [x, y, z - up];                                   // these three are what the effects ask of a machine
    this.turretHalf = [turret.length / 2, turret.width / 2, turret.height / 2];
    this.enginePlace = [fire[0], fire[1], fire[2] - up]; this.blastPlace = [blast[0], blast[1], blast[2] - up];
    this.handle = new THREE.Mesh(new THREE.BoxGeometry(hull.length + 1.2, hull.width + 2, 3.6), new THREE.MeshBasicMaterial({ visible: false }));
    this.handle.position.set(0, 0, 1.6 - up);
    this.handle.userData.unit = unit.id;
    this.root.add(this.handle);
    if (!size.wheels) return;
    this.tyres = this.axles.flatMap(({ wheels, x: along, r, out }, i) => wheels.map(({ pivot, mesh, side }) => (
      { pivot: { position: { x: along } }, wheel: pivot, geometry: mesh.geometry, r, y: side * out, part: `wheel_${side > 0 ? 'l' : 'r'}${i + 1}` })));
  }

  /** Holes are not drawn on it: its plates are thin and few. */
  addMark() {}

  show(on) { this.shown = on; this.root.visible = on; this.turret.visible = on; }

  /** Where the muzzle is drawn, in the world, at a pose. */
  muzzleAt(pose) {
    const { length, out } = this.size.gun, p = new THREE.Vector3(length, 0, 0).applyAxisAngle(ACROSS, -pose.gun);
    p.x += out;
    p.applyAxisAngle(UP, pose.turret).add(new THREE.Vector3(...this.turretAt)).applyQuaternion(turned.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]));
    return [p.x + pose.pos[0], p.y + pose.pos[1], p.z + pose.pos[2]];
  }

  /** As Machine3D.update: all of it follows from what is given. The constructor calls it too, with a pose alone. */
  update(t, pose, state, sinceShot, flown, ducking = false, use = NEW) {
    if (pose === undefined) { super.update(t); return; }
    const burn = burnAt(this.unit, state, t), gone = state.status === 'fighting' ? 0 : t - state.since, dead = state.parts.breech === 'out' || gone > 0;
    this.look = lookAt(state, burn);
    super.update(dead ? { ...pose, gun: pose.gun + (-3 * RAD - pose.gun) * Math.min(1, gone > 0 ? gone / 1.2 : 1) ** 2 } : pose, use);
    if (flown) {
      if (this.turret.parent !== this.root.parent) this.root.parent.add(this.turret);
      this.turret.position.copy(flown.pos); this.turret.quaternion.copy(flown.rot);
    } else if (this.turret.parent !== this.frame) {
      this.frame.add(this.turret); this.turret.position.set(...this.size.gun.at); this.turret.rotation.set(0, 0, pose.turret);
    }
    this.barrel.position.x = -0.16 * (sinceShot < 0.05 ? sinceShot / 0.05 : Math.max(0, 1 - (sinceShot - 0.05) / 0.25));
    this.barrel.rotation.y = state.parts.barrel === 'out' ? 0.05 : 0;
    for (const tyre of this.tyres || []) tyre.wheel.visible = state.parts[tyre.part] !== 'out';
    for (const seat of this.size.seats) this._man(this.crew.get(seat.who), seat, state, ducking);
    this.grime.uBurn.value = burn;
    this.grime.uDull.value = this.look === 'whole' ? 0 : this.look === 'left' ? 0.25 : 0.75;
  }

  /** A man at his place, ducking, sunk over his wheel if he is lost, and not there once the others have left. */
  _man(man, seat, state, ducking) {
    const how = state.crew[SEAT[seat.who] || seat.who], lost = how === 'lost';
    man.visible = this.look !== 'blown' && (lost || state.status === 'fighting');
    if (!man.visible) return;
    const serves = seat.who === 'loader', geometry = crewGeometry(this.side, serves && lost ? 'fallen' : serves && ducking ? 'duck' : seat.pose, seat.dress, 37);
    if (man.geometry !== geometry) man.geometry = geometry;
    man.rotation.y = lost && !serves ? 0.75 : ducking && !serves ? 0.5 : how === 'hurt' ? 0.2 : 0;
  }
}
