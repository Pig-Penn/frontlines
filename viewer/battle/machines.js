// One machine in 3D, built from its own design: the sizes of its hull, turret,
// gun and tracks, the slopes of its plates and how thick they are.
// Hull axes: x forward, y left, z up, the origin at the centre of mass.
// Cars are built here; tanks in tanks.js, field guns and every barrel in
// guns.js, and the men that are seen in crew.js.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft, pixels, smooth } from './shapes.js';
import { crewGeometry, dressOf } from './crew.js';
import { gunBarrel, mount, toMountPlate } from './guns.js';
import { DARK, LINK, NOSE, PLATE, RUBBER, STEEL, WOOD, mantlet, openTurret, rollTracks, seatOf, tankHull, tankTracks, tankTurret, toTankPlate, turretCoax } from './tanks.js';
import { noise, wheelLift } from './replay.js';

const LOCK = 0.7;              // radians: the most a front wheel is drawn turned (as in replay.js)
const TRAVEL = 0.17;           // metres a wheel is drawn to move, at most, either way from where it rests
const LOWER = 0.8, LOWER_REAR = 0.5;   // a car's lower nose and tail: metres in for each metre down
const SOOT = new THREE.Color('#15120f');

/** Army paint with the side's colour in it. */
export function paintOf(color) {
  const hsl = {};
  new THREE.Color(color).getHSL(hsl);
  return new THREE.Color().setHSL(hsl.h, Math.min(0.5, hsl.s), 0.27).lerp(new THREE.Color('#5a5a3c'), 0.45);
}

const tyreKinds = new Map();
/** A car's wheel: radius 1, width 1, turning about y. A run-flat has a heavier wall and a smaller rim. */
function tyreGeometry(runflat, paint) {
  const key = `${runflat}${paint.getHexString()}`;
  if (tyreKinds.has(key)) return tyreKinds.get(key);
  const kit = new Kit(), rim = runflat ? 0.5 : 0.6, dull = paint.clone().multiplyScalar(0.9);
  const disc = (r, w, color, n = 16) => kit.add(new THREE.CylinderGeometry(r, r, w, n), color);
  const wall = [[rim, -0.4], [rim + 0.08, -0.5], [0.84, -0.5], [0.93, -0.42], [0.93, 0.42], [0.84, 0.5], [rim + 0.08, 0.5], [rim, 0.4]];
  kit.add(new THREE.LatheGeometry(wall.map(([r, y]) => new THREE.Vector2(r, y)), 20), RUBBER);
  for (let i = 0; i < 18; i++) {                                        // tread blocks, two staggered rows
    for (const row of [1, -1]) {
      const a = (i + (row > 0 ? 0.5 : 0)) * Math.PI / 9;
      kit.box(0.08, 0.4, 0.2, '#201f1d', at(0.955 * Math.cos(a), row * 0.22, 0.955 * Math.sin(a), 0, -a, 0));
    }
  }
  if (runflat) for (const y of [0.49, -0.49]) kit.add(new THREE.TorusGeometry(0.76, 0.055, 5, 20).rotateX(Math.PI / 2), '#1b1a19', at(0, y, 0));
  disc(rim + 0.01, 0.62, '#3c3d37');
  for (const y of [0.34, -0.34]) kit.add(new THREE.TorusGeometry(rim - 0.05, 0.06, 5, 20).rotateX(Math.PI / 2), dull, at(0, y, 0));
  disc(rim * 0.62, 0.72, dull); disc(0.2, 0.96, paint, 10); disc(0.09, 1.08, STEEL, 6);
  for (let i = 0; i < 6; i++) {
    const a = i * Math.PI / 3, r = rim * 0.46;
    kit.add(new THREE.CylinderGeometry(0.05, 0.05, 0.8, 5), DARK, at(r * Math.cos(a), 0, r * Math.sin(a)));
  }
  const g = kit.geometry();
  tyreKinds.set(key, g);
  return g;
}

/** A thin plate from (x1, z1) to (x2, z2), `wide` across, its middle at y. */
function strip(kit, x1, z1, x2, z2, y, wide, color, thick = 0.035) {
  kit.box(Math.hypot(x2 - x1, z2 - z1), wide, thick, color, at((x1 + x2) / 2, y, (z1 + z2) / 2, 0, -Math.atan2(z2 - z1, x2 - x1)));
}

function numberTexture(text, color) {
  const c = document.createElement('canvas'), g = c.getContext('2d');
  c.width = 128; c.height = 64;
  g.font = 'bold 50px "Arial Narrow", Arial, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.lineWidth = 8; g.strokeStyle = color; g.strokeText(text, 64, 34);
  g.fillStyle = '#f4eedb'; g.fillText(text, 64, 34);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

let hole = null;
function holeTexture() {
  hole ||= pixels(64, (x, y) => {
    const r = Math.hypot(x - 31.5, y - 31.5) / 32, a = Math.atan2(y - 31.5, x - 31.5);
    const rim = 0.42 + smooth(a * 3 + 20, 3, 9) * 0.16;
    const v = r < rim - 0.17 ? 5 : r < rim ? 225 : 40;
    return [v, v * 0.92, v * 0.82, r < rim ? 255 : Math.max(0, 190 * (1 - (r - 0.4) / 0.55))];
  });
  return hole;
}

/** Where a turret's machine gun ends and which way it lies from the middle of the turret: [ahead, to the left].
 * The effects start its tracers there. A mount has none. */
export function coaxAt(spec) {
  const coax = turretCoax(spec);
  return [spec.turret.length / 2 + coax.muzzle, coax.y];
}

/** A hull on axles runs on wheels (and then `tracks` is its tyre). */
const onWheels = (spec) => spec.tracks && Array.isArray(spec.hull.axles) && spec.hull.axles.length > 0;

export class Machine3D {
  /** `land` is {ground, suspension}: what a car's wheels need to follow the ground. */
  constructor(unit, color, land = null) {
    Object.assign(this, { unit, spec: unit.spec, side: color, paint: paintOf(color), land });
    this.root = new THREE.Group();
    this.turret = new THREE.Group(); this.gun = new THREE.Group(); this.barrel = new THREE.Group();
    this.material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.78, metalness: 0.18 });
    this.tinted = [this.material];         // everything soot darkens
    this.marks = [];                       // one per hit, shown from its time on
    this.crew = new Map();                 // seat -> figure, on an open mount
    const { hull, turret } = this.spec;
    this.half = [hull.length / 2, hull.width / 2, hull.height / 2];
    this.turretHalf = [turret.length / 2, turret.width / 2, turret.height / 2];
    this.turretAt = [turret.x, 0, hull.hull_up + hull.height / 2 + turret.height / 2];
    this.car = !!onWheels(this.spec);
    if (hull.fixed) mount(this);
    else {
      if (this.car) { this._carHull(); this._wheels(); } else { tankHull(this); tankTracks(this); }
      if (turret.open) openTurret(this); else tankTurret(this);
      mantlet(this);
    }
    gunBarrel(this);
    if (turret.open) this._crew();
    this.turret.position.set(...this.turretAt);
    this.gun.position.set(this.turretHalf[0], 0, 0);
    this.gun.add(this.barrel); this.turret.add(this.gun); this.root.add(this.turret);
    // An unseen box to click on: easier to hit than the shape itself.
    this.handle = new THREE.Mesh(new THREE.BoxGeometry(hull.length + 1.2, hull.width + 2, hull.height + turret.height + 1.4),
      new THREE.MeshBasicMaterial({ visible: false }));
    this.handle.position.set(0, 0, 0.6);
    this.handle.userData.unit = unit.id;
    this.root.add(this.handle);
    this.soot = -1;
  }

  _mesh(kit, parent) {
    const m = new THREE.Mesh(kit.geometry(), this.material);
    m.castShadow = m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  _shade(k) { return this.paint.clone().multiplyScalar(k); }

  /** A plate lying on a sloped face: `place` has x out of the face and z up along it. */
  _plate(kit, length, width, mm, place) {
    const thick = Math.max(0.015, mm * PLATE);
    kit.box(thick, width, length, this._shade(1.14), place.clone().multiply(at(thick / 2)));
  }

  /** The lines a car's body is drawn on, from its hit box, slopes and wheels. */
  _carShape() {
    const { hull, tracks } = this.spec, [L, W, H] = this.half, r = hull.wheel, w = tracks.width, axles = hull.axles;
    const low = hull.hull_up - H, top = hull.hull_up + H, floor = low - hull.clearance, hub = floor + r;
    const travel = this.land && this.land.suspension, down = travel ? Math.min(TRAVEL, travel.sag * travel.travel) : 0.16;
    const up = travel ? Math.min(TRAVEL, (1 - travel.sag) * travel.travel) : TRAVEL;
    const sill = Math.min(top - 0.2, hub + r + up + 0.05);      // the mudguards' height: a wheel right up stays under it
    const line = Math.min(hull.hull_up, sill);                   // where the upper and lower plates of nose and tail meet
    // Between the wheels the body is narrow enough for a front wheel on full lock.
    const tub = W - Math.max(0.2, r * Math.sin(LOCK) + w / 2 * Math.cos(LOCK) - w / 2 + 0.04);
    const small = axles.length < 3;      // a scout car: a pointed nose; the longer cars are boxier
    const { front, rear, side } = hull.slope, tan = (d) => Math.tan(d);
    const cut = Math.min(small ? 0.75 : 0.45, L * 0.36), nose = small ? 0.3 : 0.68, tail = 0.8, back = 0.22;
    const frontX = (z) => (z >= line ? L - (z - line) * tan(front) : L - (line - z) * LOWER);
    const rearX = (z) => (z >= line ? -L + (z - line) * tan(rear) : -L + (line - z) * LOWER_REAR);
    const wide = (z) => (z >= sill - 1e-6 ? W - (z - sill) * tan(side) : z >= line ? tub : tub * (0.82 + 0.18 * (z - low) / (line - low || 1)));
    return { L, W, low, top, floor, hub, sill, line, tub, small, cut, nose, tail, back, down, up, frontX, rearX, wide, front, rear, side };
  }

  _carHull() {
    const { hull, tracks, armour, engine, turret } = this.spec, kit = new Kit(), k = this.shape = this._carShape();
    const { L, W, low, top, sill, line, tub, small, cut, nose, tail, back, frontX, rearX, wide, front, rear, side } = k;
    const r = hull.wheel, w = tracks.width, axles = hull.axles, [TL, TW] = this.turretHalf;
    const thick = (mm) => Math.max(0.02, mm * PLATE), tf = thick(armour.hull.front), ts = thick(armour.hull.side), tr = thick(armour.hull.rear);
    // One ring of the body's outline at a height, set in by the plates' thickness.
    const ring = (z, hw = wide(z)) => {
      const a = frontX(z) - tf, b = rearX(z) + tr, y = hw - ts;
      return [[b + back, -y, z], [a - cut, -y, z], [a, -y * nose, z], [a, y * nose, z], [a - cut, y, z], [b + back, y, z], [b, y * tail, z], [b, -y * tail, z]];
    };
    const lower = [ring(low), ring(line, tub)];
    if (sill > line + 0.01) lower.push(ring(sill, tub));
    kit.add(loft(lower), this._shade(0.9));
    kit.add(loft([ring(sill, W), ring(top)]), this.paint);

    // Welded plates, their outer faces on the lines the armour is drawn to.
    const face = (x, z, angle, t, length, width, color) => kit.box(t, width, length, color, at(x, 0, z, 0, -angle).multiply(at(-t / 2)));
    const rise = top - line, drop = line - low;
    face((frontX(line) + frontX(top)) / 2, (line + top) / 2, front, tf, rise / Math.cos(front) * 0.95, 2 * (wide(top) - ts) * nose * 0.96, this._shade(1.15));
    face((frontX(low) + L) / 2, (low + line) / 2, -Math.atan(LOWER), tf, drop * Math.hypot(1, LOWER) * 0.92, 2 * (tub - ts) * nose * 0.9, this._shade(1.02));
    kit.box(tr, 2 * (wide(top) - ts) * tail * 0.95, rise / Math.cos(rear) * 0.92, this._shade(0.96), at((rearX(line) + rearX(top)) / 2 + tr / 2, 0, (line + top) / 2, 0, rear));
    const mid = (sill + top) / 2, from = rearX(mid) + back + 0.08, to = frontX(mid) - cut - 0.06, tall = (top - sill) * 0.86;
    for (const s of [1, -1]) kit.box(to - from, ts, tall, this._shade(1.07), at((from + to) / 2, s * (wide(mid) - ts / 2), mid, s * side));
    kit.box(0.09, 2 * tub * nose + 0.06, 0.05, this._shade(0.75), at(frontX(line) - 0.02, 0, line));             // the weld along the nose

    // The driver's visors, on the upper nose plate.
    const vz = line + rise * 0.52, glacis = at(frontX(vz), 0, vz, 0, -front), seat = turret ? seatOf(hull, 'driver')[1] * W : 0;
    const y = Math.min(seat, (wide(vz) - ts) * nose - 0.14);
    for (const [at_, size] of small ? [[y, 1]] : [[y, 1], [-y, 0.7]]) {
      const on = (x, z) => glacis.clone().multiply(at(x, at_, z));
      kit.box(0.07, 0.34 * size, 0.17 * size, this._shade(0.95), on(0.03, 0));
      kit.box(0.02, 0.24 * size, 0.045 * size, '#0c0d0c', on(0.072, -0.01));
      kit.box(0.09, 0.38 * size, 0.035, this._shade(1.2), on(0.05, 0.11 * size));
    }

    // Mudguards, lamps and what is stowed on them.
    const hubs = [...axles].sort((a, b) => a - b), fy = (tub - 0.02 + W + w) / 2, fw = W + w - tub + 0.02, fz = sill - 0.02;
    const flat = r * 0.75, end = r + 0.2;
    for (const s of [1, -1]) {
      hubs.forEach((x, i) => {
        const before = i > 0 && x - hubs[i - 1] < 2 * end + 0.1, after = i + 1 < hubs.length && hubs[i + 1] - x < 2 * end + 0.1;
        strip(kit, x - flat, fz, x + flat, fz, s * fy, fw, this._shade(0.84));
        if (before) strip(kit, hubs[i - 1] + flat, fz, x - flat, fz, s * fy, fw, this._shade(0.84));
        else strip(kit, x - end, fz - 0.2, x - flat, fz, s * fy, fw, this._shade(0.8));
        if (!after) strip(kit, x + flat, fz, x + end, fz - 0.2, s * fy, fw, this._shade(0.8));
      });
      const lx = frontX(sill) - cut * 0.3;
      kit.box(0.05, 0.05, 0.1, DARK, at(lx - 0.04, s * W * 0.87, sill + 0.04));
      kit.rod(0.07, 0.095, 0.13, this._shade(0.8), at(lx, s * W * 0.87, sill + 0.1), 10);
      kit.rod(0.075, 0.075, 0.015, '#d8d3b4', at(lx + 0.07, s * W * 0.87, sill + 0.1), 10);
      kit.box(0.16, 0.05, 0.09, STEEL, at(frontX(low + 0.1) + 0.02, s * tub * nose * 0.75, low + 0.1));      // towing hooks
      kit.box(0.14, 0.05, 0.09, STEEL, at(rearX(low + 0.12) - 0.02, s * tub * 0.6, low + 0.12));
    }
    const hind = hubs[0];
    for (let i = 0; i < 2; i++) {                                                     // petrol cans
      kit.box(0.17, 0.14, 0.3, i ? this._shade(0.75) : this._shade(0.9), at(hind - 0.1 + i * 0.21, -(W + 0.09), sill + 0.15));
      kit.box(0.09, 0.05, 0.04, DARK, at(hind - 0.1 + i * 0.21, -(W + 0.09), sill + 0.32));
    }
    if (small) kit.rod(0.035, 0.035, r * 1.9, WOOD, at(hind, W + 0.1, sill + 0.04), 6);                     // a pick
    else kit.rod(0.11, 0.11, r * 1.8, '#77704f', at(hind, W + 0.11, sill + 0.11), 8);                        // a rolled sheet

    // Between the first two axles: a locker on each side.
    this.lockers = [];
    let spare = null;
    if (axles.length > 1) {
      const a = axles[1] + r + 0.1, b = axles[0] - r - 0.25, zl = low + 0.04, zh = sill - 0.05, out = W - 0.01;
      if (b - a > 0.4) {
        for (const s of [1, -1]) {
          const long = b - a, cx = (a + b) / 2, yc = (tub * 0.85 + out) / 2;
          kit.box(long, out - tub * 0.85, zh - zl, this._shade(0.93), at(cx, s * yc, (zl + zh) / 2));
          for (const x of long > 0.8 ? [a + long * 0.27, b - long * 0.27] : [cx]) {
            kit.box(long * (long > 0.8 ? 0.4 : 0.8), 0.015, (zh - zl) * 0.74, this._shade(1.08), at(x, s * (out + 0.004), (zl + zh) / 2));
            kit.box(0.1, 0.025, 0.035, DARK, at(x, s * (out + 0.014), zh - (zh - zl) * 0.3));
          }
          this.lockers.push({ s, a, b, zl, zh, y: out });
        }
      }
    }

    // The roof: the turret's ring, the driver's hatch, the engine deck and its grille.
    kit.post(TW * 0.88, TW * 0.84, 0.05, this._shade(0.82), at(turret.x, 0, top + 0.012), 18);
    const room = frontX(top) - (turret.x + TL);
    if (room > 0.3) {
      const hx = turret.x + TL + room * 0.48, size = Math.min(0.23, room * 0.4);
      kit.post(size, size * 0.92, 0.045, this._shade(1.1), at(hx, wide(top) * 0.33, top + 0.022), 12);
      kit.box(0.05, size * 1.2, 0.04, DARK, at(hx - size, wide(top) * 0.33, top + 0.035));
      kit.box(0.14, 0.09, 0.07, this._shade(0.9), at(hx + size * 0.2, -wide(top) * 0.3, top + 0.035));          // a periscope
      kit.box(0.02, 0.07, 0.035, '#8fa3a3', at(hx + size * 0.2 + 0.075, -wide(top) * 0.3, top + 0.045));
    }
    const power = engine ? engine.size / 4 : 0.3, d0 = rearX(top) + 0.1, d1 = Math.max(d0 + 0.3, turret.x - TL - 0.1), deck = (d0 + d1) / 2;
    const high = 0.05 + power * 0.14, across = wide(top) * 1.45;
    kit.add(loft([[[d0, -across / 2, top], [d1, -across / 2, top], [d1, across / 2, top], [d0, across / 2, top]],
      [[d0 + 0.07, -across * 0.42, top + high], [d1 - 0.07, -across * 0.42, top + high], [d1 - 0.07, across * 0.42, top + high], [d0 + 0.07, across * 0.42, top + high]]]), this._shade(0.82));
    const slats = Math.max(3, Math.floor((d1 - d0 - 0.2) / 0.14));
    for (let i = 0; i < slats; i++) kit.box(0.055, across * 0.66, 0.02, DARK, at(d0 + 0.13 + (d1 - d0 - 0.26) * i / (slats - 1), 0, top + high + 0.006));
    kit.box(d1 - d0 - 0.16, 0.035, 0.03, this._shade(1.1), at(deck, 0, top + high + 0.018));
    this.enginePlace = [deck, 0, top + 0.1];

    if (small) {       // two pipes under the tail, and the spare wheel on the plate above them
      spare = [rearX(line + rise * 0.45) - w / 2 - 0.01, 0, line + rise * 0.45, r * 0.8, Math.PI / 2];
      for (const s of [1, -1]) {
        kit.rod(0.065, 0.065, 0.4, '#40332a', at(rearX(line - 0.14) - 0.1, s * tub * 0.55, line - 0.14), 8);
        kit.rod(0.042, 0.042, 0.02, '#0c0b0a', at(rearX(line - 0.14) - 0.305, s * tub * 0.55, line - 0.14), 8);
      }
    } else {           // a silencer across the tail, under the spare wheel
      const z = low + drop * 0.35, x = rearX(z) - 0.13;
      kit.add(new THREE.CylinderGeometry(0.11, 0.11, tub * 1.5, 10), '#40332a', at(x, 0, z));
      kit.rod(0.05, 0.05, 0.22, '#40332a', at(x - 0.1, -tub * 0.55, z), 8);
      spare = [rearX(line) - w / 2 - 0.02, 0, line + 0.1, r * 0.92, Math.PI / 2];
    }
    this._mesh(kit, this.root);
    if (spare) {
      const [x, y2, z, size, turn] = spare, m = new THREE.Mesh(tyreGeometry(this._runflat(), this.paint), this.material);
      m.position.set(x, y2, z); m.rotation.z = turn; m.scale.set(size, w, size);
      m.castShadow = m.receiveShadow = true;
      this.root.add(m);
    }
    const nx = (from + to) / 2, size = Math.min(0.62, (top - sill) * 1.75), out = wide(mid) + 0.012;
    this._number(this.root, size, at(nx, out, mid, side), at(nx, -out, mid, -side));
  }

  _runflat() { return (this.spec.tracks.break ?? 1) < 0.5; }

  /** The machine's number, on the left and then the right of a group. */
  _number(parent, size, ...places) {
    const mat = new THREE.MeshStandardMaterial({ map: numberTexture(this.unit.id.toUpperCase(), this.side), transparent: true, roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -2 });
    this.tinted.push(mat);
    places.forEach((place, i) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size / 2), mat);
      m.applyMatrix4(place.clone().multiply(i ? at(0, -0.03, 0, Math.PI / 2) : at(0, 0.03, 0, -Math.PI / 2, 0, Math.PI)));
      parent.add(m);
    });
  }

  /** One round wheel a side on every axle: a pivot (spring and steering) holding the tyre (rolling),
   * and the arm that carries it, which stays when the wheel is shot off. */
  _wheels() {
    const { hull, tracks } = this.spec, [, W] = this.half, w = tracks.width, r = hull.wheel, axles = hull.axles;
    const { hub, tub } = this.shape, rest = axles.slice(1);
    this.wheelbase = axles[0] - (rest.length ? rest.reduce((a, b) => a + b, 0) / rest.length : axles[0] - 1);
    this.tyres = [];
    const inner = tub * 0.7, span = W + w / 2 - inner, kit = new Kit();
    kit.box(0.1, span, 0.08, STEEL, at(0, span / 2, 0));                                   // the arm
    kit.box(0.16, span * 0.6, 0.035, DARK, at(0, span * 0.45, -0.06));                     // its spring
    const lean = Math.atan2(0.24, span * 0.45);
    kit.add(new THREE.CylinderGeometry(0.035, 0.035, Math.hypot(0.24, span * 0.45), 6), '#55564e', at(0, span * 0.5, 0.12, lean));
    kit.add(new THREE.CylinderGeometry(r * 0.24, r * 0.24, w * 0.55, 10), '#4a4b44', at(0, span, 0));     // the drum
    kit.add(new THREE.CylinderGeometry(r * 0.09, r * 0.09, w * 0.9, 6), STEEL, at(0, span, 0));
    const arm = kit.geometry(), tyre = tyreGeometry(this._runflat(), this.paint);
    axles.forEach((x, k) => {
      for (const side of [1, -1]) {
        const pivot = new THREE.Group(), mesh = new THREE.Mesh(tyre, this.material), link = new THREE.Mesh(arm, this.material);
        mesh.scale.set(r, w, r); mesh.castShadow = mesh.receiveShadow = true;
        pivot.position.set(x, side * (W + w / 2), hub); pivot.add(mesh);
        link.position.set(x, side * inner, hub); link.rotation.z = side > 0 ? 0 : Math.PI;
        link.castShadow = link.receiveShadow = true;
        this.root.add(pivot, link);
        this.tyres.push({ pivot, mesh, link, span, side, front: k === 0, r, part: `wheel_${side > 0 ? 'l' : 'r'}${k + 1}`, x, y: side * (W + w / 2) });
      }
    });
  }

  /** The men who are seen: those of an open turret, waist deep in it, or those behind a gun's shield. */
  _crew() {
    for (const seat of Object.keys(this.spec.turret.inside)) {
      if (seat === 'breech' || seat === 'ring') continue;
      const m = new THREE.Mesh(crewGeometry(this.side, this._poseOf(seat, false, false, 99), dressOf(seat, this.spec.hull.fixed), this.spec.gun.calibre), this.material);
      m.castShadow = true;
      this.turret.add(m); this.crew.set(seat, m);
    }
  }

  /** What a man does: by his seat, by how he is, and by how long ago the gun fired. */
  _poseOf(seat, lost, ducking, sinceShot) {
    const fixed = this.spec.hull.fixed;
    if (lost) return !fixed ? 'slump' : seat === 'loader' ? 'fallen_back' : 'fallen';
    if (ducking) return 'duck';
    if (seat === 'gunner') return fixed ? 'sight' : 'lay';
    if (seat !== 'loader') return fixed ? 'peer' : 'look';
    const { reload } = this.spec.gun;            // the loader: looks away, takes a round, puts it in, holds the next
    return sinceShot < 0.7 ? 'flinch' : sinceShot < reload * 0.5 ? 'reach' : sinceShot < reload * 0.82 ? 'ram' : 'hold';
  }

  /** Move a point on a hit box in on to the plate as drawn. `p` is in that box's own frame. */
  _toPlate(box, face, p) {
    if (this.spec.hull.fixed) return toMountPlate(this, box, face, p);
    if (box === 'hull' && this.car) return this._toCarPlate(face, p);
    return toTankPlate(this, box, face, p);
  }

  /** The same for a car's body: [x, y, z, how far the face there leans back, how far it is turned]. */
  _toCarPlate(face, [x, y, z]) {
    const k = this.shape, u = this.spec.hull.hull_up, h = Math.min(k.top, Math.max(k.low + 0.1, z + u));     // a whole hole, on the plate
    const upper = h >= k.line, hw = k.wide(h), flank = face === 'left' ? 1 : face === 'right' ? -1 : 0;
    if (face === 'front' || face === 'rear') {
      const fore = face === 'front', inner = hw * (fore ? k.nose : k.tail), cut = fore ? k.cut : k.back;
      const over = Math.min(1, Math.max(0, Math.abs(y) - inner) / (hw - inner)), side = Math.sign(y);
      const yaw = over > 0 ? side * Math.atan2(hw - inner, cut) : 0;
      const tilt = fore ? (upper ? k.front : -Math.atan(LOWER)) : (upper ? k.rear : -Math.atan(LOWER_REAR));
      const at_ = fore ? k.frontX(h) - over * cut : k.rearX(h) + over * cut;
      return [at_, side * Math.min(Math.abs(y), hw), h - u, tilt, fore ? yaw : -yaw];
    }
    if (!flank) {
      if (face !== 'top') return [x, y, z];
      // The roof is smaller than the hit box: a hit past its sides or its rear is moved in on to it,
      // and one in front of it lies on the sloped nose. Both narrow towards the front corners.
      const end = k.frontX(k.top), on = Math.min(1, Math.max(0, (x - end + k.cut) / k.cut));
      const most = k.wide(k.top) * (1 - on * (1 - k.nose)) - 0.1, w = Math.sign(y) * Math.min(Math.abs(y), most);
      if (x > end) return [x, w, k.line + (k.L - x) / Math.tan(k.front) - u, Math.PI / 2 - k.front, 0];
      return [Math.max(k.rearX(k.top) + k.back, x), w, z];
    }
    const locker = this.lockers.find((l) => l.s === flank && x >= l.a && x <= l.b && h >= l.zl && h <= l.zh);
    if (locker) return [x, locker.y * flank, h - u, 0, 0];
    const corner = k.frontX(h) - k.cut;
    if (x > corner) {       // on the chamfer of the nose
      const along = Math.min(1, (x - corner) / k.cut), inner = hw * k.nose;
      return [corner + along * k.cut, flank * (hw - along * (hw - inner)), h - u, 0, -flank * Math.atan2(k.cut, hw - inner)];
    }
    return [Math.max(k.rearX(h) + k.back, x), flank * hw, h - u, h >= k.sill ? k.side : 0, 0];
  }

  /** A hole or a scar where a shell struck. `p` is in the hull frame at the time of the hit. */
  addMark(hit, p, angle) {
    const onTurret = hit.box === 'turret';
    if (hit.box !== 'hull' && !onTurret) return;
    const middle = onTurret ? this.turretAt : [0, 0, this.spec.hull.hull_up];
    let q = [p[0] - middle[0], p[1], p[2] - middle[2]];
    if (onTurret) { const c = Math.cos(angle), s = Math.sin(angle); q = [c * q[0] + s * q[1], -s * q[0] + c * q[1], q[2]]; }
    q = this._toPlate(hit.box, hit.face, q);
    const slope = this.spec[hit.box].slope;
    const faces = { front: [1, 0, slope.front], rear: [-1, 0, slope.rear], left: [0, 1, slope.side], right: [0, -1, slope.side], top: [0, 0, Math.PI / 2], bottom: [0, 0, -Math.PI / 2] };
    if (!faces[hit.face]) return;
    const [, , , tilt, yaw = 0, way] = q, flat = faces[way || hit.face];       // the drawn body says how its plate lies there
    const lean = tilt ?? flat[2], normal = new THREE.Vector3(flat[0] * Math.cos(lean), flat[1] * Math.cos(lean), Math.sin(lean));
    normal.applyAxisAngle(new THREE.Vector3(0, 0, 1), yaw);
    const through = hit.result === 'through', size = through ? 0.36 : 0.27;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshStandardMaterial({
      map: holeTexture(), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3, roughness: 1,
      color: through ? '#ffffff' : '#9a948a', opacity: through ? 1 : 0.75 }));
    m.position.set(q[0], q[1], q[2] + (onTurret ? 0 : middle[2])).addScaledVector(normal, 0.015);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), normal);
    m.visible = false;
    (onTurret ? this.turret : this.root).add(m);
    this.marks.push({ t: hit.t, mesh: m });
  }

  /** A machine the view does not draw is not in the scene at all (its turret may have been thrown out of it). */
  show(on) {
    this.shown = on;
    this.root.visible = on; this.turret.visible = on;
  }

  /** Show the machine at a time. `flown` places a turret that has been thrown off; `ducking` is a crew under small arms fire. */
  update(t, pose, state, sinceShot, flown, ducking = false) {
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    if (flown) {
      if (this.turret.parent !== this.root.parent) this.root.parent.add(this.turret);
      this.turret.position.copy(flown.pos); this.turret.quaternion.copy(flown.rot);
    } else {
      if (this.turret.parent !== this.root) { this.root.add(this.turret); this.turret.position.set(...this.turretAt); }
      this.turret.rotation.set(0, 0, pose.turret);
    }
    const dead = state.parts.breech === 'out' || state.status !== 'fighting';
    this.gun.rotation.y = dead ? Math.max(-pose.gun, 0.06) : -pose.gun;
    const back = sinceShot < 0.06 ? sinceShot / 0.06 : Math.max(0, 1 - (sinceShot - 0.06) / 0.7);
    this.barrel.position.x = -back * back * Math.min(0.45, 0.12 + this.spec.gun.calibre / 220);
    const bent = state.parts.barrel === 'out' ? 0.05 : 0;
    this.barrel.rotation.set(0, bent, bent);
    if (this.belts) {
      [[pose.left, 'track_l'], [pose.right, 'track_r']].forEach(([run, part], i) => {
        this.belts[i].visible = state.parts[part] !== 'out';
        this.belts[i].material.map.offset.y = (run / LINK) % 1;
      });
      if (Math.abs(pose.left - this.rolled[0]) + Math.abs(pose.right - this.rolled[1]) > 0.002) rollTracks(this, pose.left, pose.right);
    }
    if (this.tyres) {
      // Both front wheels point about one centre: the inner one turns more (curvature k = tan(steer) / wheelbase).
      const k = Math.tan(pose.steer || 0) / this.wheelbase;
      for (const tyre of this.tyres) {
        const on = state.parts[tyre.part] !== 'out', { down, up, floor, hub } = this.shape;
        // Each wheel goes down or up on its spring to the ground under it; a bare arm hangs.
        const lift = !on ? -down : this.land ? wheelLift(this.land.ground, pose.pos, pose.rot, tyre.x, tyre.y, floor, down, up) : 0;
        tyre.pivot.visible = on;
        tyre.pivot.position.z = hub + lift;
        tyre.link.rotation.x = tyre.side * Math.atan2(lift, tyre.span);
        tyre.pivot.rotation.z = tyre.front ? Math.atan(k * this.wheelbase / (1 - k * tyre.y)) : 0;
        tyre.mesh.rotation.y = (tyre.side > 0 ? pose.left : pose.right) / tyre.r;
      }
    }
    if (this.hatch) this.hatch.rotation.y = state.status === 'abandoned' ? -1.9 : 0;
    for (const [seat, m] of this.crew) this._man(m, seat, state, sinceShot, flown, ducking);
    for (const mark of this.marks) mark.mesh.visible = t >= mark.t;
    // Soot: a blown-up wreck goes black in a few seconds, a fire blackens slowly.
    let soot = state.fire === null ? 0 : Math.min(0.5, (t - state.fire) / 40);
    if (state.status === 'abandoned') soot = Math.max(soot, 0.18);
    if (state.status === 'destroyed') soot = 0.5 + 0.38 * Math.min(1, (t - state.since) / 4);
    if (Math.abs(soot - this.soot) > 0.01 || (soot === 0 && this.soot !== 0)) {
      this.soot = soot;
      for (const m of this.tinted) m.color.set(1, 1, 1).lerp(SOOT, soot);
    }
  }

  /** One man of the crew as he is at this moment. */
  _man(m, seat, state, sinceShot, flown, ducking) {
    const lost = state.crew[seat] === 'lost', hurt = state.crew[seat] === 'hurt';
    m.visible = !flown && (lost || state.status === 'fighting');     // nobody is left when the mount goes up
    if (!m.visible) return;
    const geometry = crewGeometry(this.side, this._poseOf(seat, lost, ducking, sinceShot), dressOf(seat, this.spec.hull.fixed), this.spec.gun.calibre);
    if (m.geometry !== geometry) m.geometry = geometry;
    const [TL, TW, TH] = this.turretHalf, [sx, sy] = this.spec.turret.inside[seat];
    const kick = seat === 'gunner' && !lost && sinceShot < 0.5 ? 1 - sinceShot / 0.5 : 0;       // thrown back from the sight
    const lean = (hurt ? 0.22 : 0) - kick * 0.18;
    if (!this.spec.hull.fixed) {      // in an open turret, the rim at a standing man's chest
      m.position.set(sx * TL - (lost ? 0.12 : 0) - kick * 0.05, sy * TW, lost ? -TH : TH - 1.12);
      m.rotation.set(0, lean, 0);
      return;
    }
    m.scale.setScalar(0.94);
    m.position.set(sx * TL - (lost ? 0.8 : 0.1) - kick * 0.06, sy * TW * (lost ? 1.35 : 1), -this.turretAt[2] - this.half[2]);
    m.rotation.set(0, lost ? 0 : lean, lost ? noise(seat.length, this.unit.id.charCodeAt(1)) * 2 - 1 : 0);
  }
}
