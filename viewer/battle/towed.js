// A field gun behind its tractor: the gun, shield and works of guns.js on a
// carriage made ready for the road. A light gun runs on its own two wheels with
// its trails closed into a drawbar; a heavy one hangs between two bogies, the side
// arms of its platform folded up. Like the vehicles it is not in the game yet.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { beam, cradle, gunBarrel, heavyGun, works } from './guns.js';
import { DARK, RUBBER, STEEL, wheelShape } from './tanks.js';
import { LEATHER, pipe } from './coachwork.js';
import { Drawn3D } from './vehicles.js';
import { HULL, WHEEL } from './weather.js';

const UP = new THREE.Vector3(0, 0, 1);
const LOW = 0.32;                                     // metres a heavy gun is lifted by its bogies

export class TowedGun3D extends Drawn3D {
  /** `spec` is a design on a gun mount, as the game has it. The barrel points along x, away from the tractor. */
  constructor(spec, color, id = 'a1') {
    super(id, color, 0);
    const { hull, turret, gun } = spec, heavy = heavyGun(gun);
    this.spec = spec; this.heavy = heavy;
    this.half = [hull.length / 2, hull.width / 2, hull.height / 2];
    this.turretHalf = [turret.length / 2, turret.width / 2, turret.height / 2];
    this.turretAt = [turret.x, 0, hull.hull_up + hull.height / 2 + turret.height / 2];
    // What tips with the trails: it turns about the axle of a light gun.
    this.pivot = heavy ? [0, 0] : [0.1, 0.33 + 0.13 * Math.min(1, Math.max(0, (gun.calibre - 20) / 55))];
    this.tip = new THREE.Group(); this.tip.position.set(this.pivot[0], 0, this.pivot[1]);
    this.bed = new THREE.Group(); this.bed.position.set(-this.pivot[0], 0, -this.pivot[1]);
    this.tip.add(this.bed); this.frame.add(this.tip);
    this.middle = this.half[2] + (heavy ? LOW : 0);                 // the middle of the carriage from the ground
    const kit = new Kit();
    this._block(kit);
    if (heavy) this._bogies(kit); else this._trails(kit);
    this.body = this._mesh(kit, this.bed, HULL);
    works(this, heavy); cradle(this, heavy); gunBarrel(this);
    this.turret.position.set(this.turretAt[0], 0, this.middle + this.turretAt[2]);
    this.gun.position.x = this.turretHalf[0];
    this.bed.add(this.turret);
    this.grime.uTurret.value.copy(this.turret.position); this.grime.uGun.value.set(this.turretHalf[0], 0, 0);
    this.grime.uMuzzle.value = turret.x + this.turretHalf[0] + gun.length; this.grime.uLong.value = 3;
  }

  /** The middle of the carriage, as it stands in the field. */
  _block(kit) {
    const z0 = this.middle - this.half[2] + 0.18, z1 = this.middle + this.half[2];
    kit.box(0.92, 1.44, z1 - z0, this._shade(0.8), at(0, 0, (z0 + z1) / 2));
    for (const s of [1, -1]) kit.box(0.5, 0.3, 0.025, this._shade(1.02), at(0.02, s * 0.52, z1 + 0.004));
  }

  _trails(kit) {
    const r = this.pivot[1], size = (r - 0.33) / 0.13, wide = 0.15 + 0.07 * size, thick = 0.11 + 0.08 * size, back = -2.02, z = 0.32;
    for (const s of [1, -1]) {
      beam(kit, [-0.3, s * 0.42, 0.3], [back, s * thick * 0.56, z], thick, thick * 1.25, this._shade(0.92));
      beam(kit, [-0.35, s * 0.42, 0.3 + thick * 0.62], [back + 0.4, s * (thick * 0.56 + 0.06), z + thick * 0.66], 0.05, 0.035, this._shade(1.1));
      kit.box(0.34, 0.06, 0.34, STEEL, at(back + 0.05, s * (thick * 1.1 + 0.05), z + 0.05, 0, 0, s * 0.1));                 // the spades, turned in against them
      kit.add(new THREE.TorusGeometry(0.1, 0.024, 4, 10), DARK, at(back + 0.45, s * (thick * 0.9 + 0.03), z + thick * 0.75));
    }
    for (const x of [back + 0.3, back + 0.85]) kit.box(0.07, thick * 2.5 + (x - back - 0.3) * 0.36, thick * 1.45, DARK, at(x, 0, z));      // clamped together
    this.eye = [back - 0.4, z];
    ring(kit, back - 0.1, this.eye[0], z, this._shade(0.9));
    kit.post(0.03, 0.03, 0.34, STEEL, at(back + 0.62, 0, z + 0.26), 6);
    // Its own wheels, which turn now.
    const wheel = new Kit().merge(wheelShape('spoked', this._shade(1.2)), new THREE.Matrix4().makeScale(r, wide, r)).add(new THREE.TorusGeometry(r * 0.96, r * 0.07, 5, 18).rotateX(Math.PI / 2), RUBBER);
    this._axle(this.frame, this.pivot[0], r, wide, this.half[1] + 0.1, { shape: wheel.geometry(WHEEL) });
  }

  _bogies(kit) {
    const z = this.middle - this.half[2] + 0.16, color = this._shade(0.9), r = 0.42, [front, rear] = [1.62, -1.92];
    kit.post(0.68, 0.6, 0.2, this._shade(0.86), at(0, 0, z + 0.06), 16);
    for (const [x, thick] of [[2.0, 0.23], [-2.25, 0.27]]) {
      beam(kit, [Math.sign(x) * 0.4, 0, z + 0.02], [x, 0, z + 0.02], thick * 1.15, thick * 0.8, color);
      beam(kit, [Math.sign(x) * 0.45, 0, z + thick * 0.45], [x * 0.9, 0, z + 0.09], thick * 0.45, 0.05, this._shade(1.08));
      kit.post(0.05, 0.05, 0.3, STEEL, at(x * 0.97, 0, z + 0.22), 8);
    }
    for (const s of [1, -1]) {                             // the side arms stand up, strapped to the carriage
      beam(kit, [0.0, s * 0.74, z + 0.06], [0.02, s * 0.9, z + 1.05], 0.2, 0.16, color);
      kit.post(0.2, 0.16, 0.06, DARK, at(0.02, s * 1.0, z + 0.98, s * 1.4), 10);
      kit.box(0.3, 0.16, 0.2, DARK, at(0, s * 0.72, z + 0.04));
      kit.cloth(() => kit.box(0.22, 0.2, 0.05, LEATHER, at(0.01, s * 0.86, z + 0.72, s * 0.15)));
      kit.box(0.6, 0.22, 0.16, this._shade(1.02), at(-0.82, s * 0.26, z + 0.07));
      // The rest that holds the barrel.
      pipe(kit, [[front, s * 0.24, z + 0.08], [front + 0.05, s * 0.09, this.middle + this.turretAt[2] - 0.12]], 0.03, STEEL);
    }
    kit.box(0.12, 0.3, 0.06, STEEL, at(front + 0.05, 0, this.middle + this.turretAt[2] - 0.13));
    for (const x of [front, rear]) kit.post(0.2, 0.2, 0.05, DARK, at(x, 0, r + 0.08), 12);
    this._axle(this.frame, front, r, 0.4, 0.74, { dual: true });
    // The bogie next to the tractor turns, with the drawbar.
    this.limber = new THREE.Group(); this.limber.position.set(rear, 0, 0); this.frame.add(this.limber);
    this._axle(this.limber, 0, r, 0.4, 0.74, { dual: true });
    this.bar = new THREE.Group(); this.bar.position.z = r; this.limber.add(this.bar);
    const bar = new Kit();
    for (const s of [1, -1]) beam(bar, [0.0, s * 0.4, 0], [-1.05, s * 0.05, 0], 0.09, 0.11, color);
    bar.box(0.1, 0.7, 0.09, color, at(-0.25, 0, 0));
    this.reach = 1.42;
    ring(bar, -1.0, -this.reach, 0, this._shade(0.9));
    this._mesh(bar, this.bar, HULL);
  }

  /** Put its eye on a hook at `hook` in the tractor's frame, swung out by `turn`; `run` is how far it has rolled. */
  follow(hook, turn, run, use) {
    const { root } = this, eye = new THREE.Vector3();
    if (this.heavy) {
      const up = Math.asin((hook.z - 0.42) / this.reach), flat = this.reach * Math.cos(up), half = turn / 2;
      this.bar.rotation.y = up; this.limber.rotation.z = -half;
      eye.set(this.limber.position.x - flat * Math.cos(half), flat * Math.sin(half), 0);
    } else {
      const [px, pz] = this.pivot, dx = px - this.eye[0], dz = this.eye[1] - pz, tilt = Math.asin((hook.z - pz) / Math.hypot(dx, dz)) - Math.atan2(dz, dx);
      this.tip.rotation.y = tilt; this.gun.rotation.y = -tilt - 0.02;
      eye.set(px - dx * Math.cos(tilt) + dz * Math.sin(tilt), 0, 0);
    }
    root.rotation.z = Math.PI + turn;
    root.position.set(hook.x, hook.y, 0).sub(eye.applyAxisAngle(UP, Math.PI + turn));
    for (const { wheels, r } of this.axles) for (const { mesh } of wheels) mesh.rotation.y = -run / r;
    this._use(use);
  }
}

/** The end of a drawbar: a bar from x0 and the eye that drops over the hook at x1. */
function ring(kit, x0, x1, z, color) {
  kit.rod(0.045, 0.05, x0 - x1 - 0.06, color, at((x0 + x1) / 2 + 0.04, 0, z), 8);
  kit.add(new THREE.TorusGeometry(0.07, 0.026, 6, 14), STEEL, at(x1, 0, z));
}
