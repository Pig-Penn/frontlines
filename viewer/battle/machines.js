// One machine in 3D, built from its own design: the sizes of its hull, turret,
// gun and tracks, the slopes of its plates and how thick they are.
// Hull axes: x forward, y left, z up, the origin at the centre of mass.
// Cars are built here; tanks in tanks.js, field guns and every barrel in
// guns.js, the two with a gun in a casemate in casemates.js (from their
// drawings), and the men that are seen in crew.js.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft, pixels, smooth } from './shapes.js';
import { crewGeometry, dressOf } from './crew.js';
import { gunBarrel, mount, toMountPlate } from './guns.js';
import { DARK, GEARS, LINK, NOSE, PLATE, RUBBER, STEEL, WOOD, mantlet, openTurret, rollTracks, seatOf, styleOf, tankHull, tankTracks, tankTurret, toTankPlate, turretCoax } from './tanks.js';
import { noise, placeTurret, wheelLift } from './replay.js';
import { prism } from './coachwork.js';
import { HULL, SCARS, TURRET, WHEEL, grime, numberColor, trackColor, weatheredMaterial } from './weather.js';
import { CASEMATES, casemate, casemateCrew, casemateMan } from './casemates.js';
import { BURNT, burnAt, fallOf, flatTyres, heelOf, holeOf, lookAt, partUnder, wreckOf } from './wrecks.js';

const LOCK = 0.7;              // radians: the most a front wheel is drawn turned (as in replay.js)
const TRAVEL = 0.17;           // metres a wheel is drawn to move, at most, either way from where it rests
const LOWER = 0.8, LOWER_REAR = 0.5;   // a car's lower nose and tail: metres in for each metre down
const OPEN_S = 0.45, DROOP_S = 1.2;      // seconds: until the hatches of a lost machine are open, and until its gun has sunk
const NEW = { dirt: 0, wear: 0, powder: 0 }, ORIGIN = [0, 0, 0];
const FLAT = 0.16;                       // how much lower a wheel is on a flat tyre, as a share of its radius
const lying = new THREE.Quaternion();
const tilt = new THREE.Euler(), turned = new THREE.Quaternion(), lyingAt = new THREE.Vector3(), UP = new THREE.Vector3(0, 0, 1);

/** Army paint with the side's colour in it. */
export function paintOf(color) {
  const hsl = {};
  new THREE.Color(color).getHSL(hsl);
  return new THREE.Color().setHSL(hsl.h, Math.min(0.5, hsl.s), 0.27).lerp(new THREE.Color('#5a5a3c'), 0.45);
}

const tyreKinds = new Map();
/** A car's wheel: radius 1, width 1, turning about y. A run-flat has a heavier wall and a smaller rim.
 * `bare`: the rubber has burned away, down to the rim and the wires that were in it. */
function tyreGeometry(runflat, paint, bare = false) {
  const key = `${runflat}${paint.getHexString()}${bare}`;
  if (tyreKinds.has(key)) return tyreKinds.get(key);
  const kit = new Kit(), rim = runflat ? 0.5 : 0.6, dull = paint.clone().multiplyScalar(0.9);
  const disc = (r, w, color, n = 16) => kit.add(new THREE.CylinderGeometry(r, r, w, n), color);
  const wall = [[rim, -0.4], [rim + 0.08, -0.5], [0.84, -0.5], [0.93, -0.42], [0.93, 0.42], [0.84, 0.5], [rim + 0.08, 0.5], [rim, 0.4]];
  if (bare) for (const [r, y, turn] of [[rim + 0.05, 0.3, 0.1], [rim + 0.09, 0, -0.12], [rim + 0.05, -0.3, 0.05]]) kit.add(new THREE.TorusGeometry(r, 0.025, 4, 18).rotateX(Math.PI / 2 + turn), '#5a4334', at(0, y, 0));
  else kit.add(new THREE.LatheGeometry(wall.map(([r, y]) => new THREE.Vector2(r, y)), 20), RUBBER);
  for (let i = 0; i < 18 && !bare; i++) {                                        // tread blocks, two staggered rows
    for (const row of [1, -1]) {
      const a = (i + (row > 0 ? 0.5 : 0)) * Math.PI / 9;
      kit.box(0.08, 0.4, 0.2, '#201f1d', at(0.955 * Math.cos(a), row * 0.22, 0.955 * Math.sin(a), 0, -a, 0));
    }
  }
  if (runflat && !bare) for (const y of [0.49, -0.49]) kit.add(new THREE.TorusGeometry(0.76, 0.055, 5, 20).rotateX(Math.PI / 2), '#1b1a19', at(0, y, 0));
  disc(rim + 0.01, 0.62, '#3c3d37');
  for (const y of [0.34, -0.34]) kit.add(new THREE.TorusGeometry(rim - 0.05, 0.06, 5, 20).rotateX(Math.PI / 2), dull, at(0, y, 0));
  disc(rim * 0.62, 0.72, dull); disc(0.2, 0.96, paint, 10); disc(0.09, 1.08, STEEL, 6);
  for (let i = 0; i < 6; i++) {
    const a = i * Math.PI / 3, r = rim * 0.46;
    kit.add(new THREE.CylinderGeometry(0.075, 0.075, 0.8, 7), DARK, at(r * Math.cos(a), 0, r * Math.sin(a)));
  }
  const g = kit.geometry(WHEEL);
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
    placeTurret(unit.spec);
    Object.assign(this, { unit, spec: unit.spec, side: color, paint: paintOf(color), land });
    this.root = new THREE.Group();
    this.turret = new THREE.Group(); this.gun = new THREE.Group(); this.barrel = new THREE.Group();
    this.grime = grime();                  // mud, wear and soot, as numbers the paint reads (weather.js)
    this.material = weatheredMaterial(this.grime);
    this.numbers = []; this.links = [];    // the materials with pictures of their own: numbers and tracks
    this.looks = new Map(); this.look = 'whole'; this.wreck = null;      // see wrecks.js
    this.riders = [];                      // marks and numbers on a part that a wreck may have elsewhere
    this.marks = [];                       // one per hit, shown from its time on
    this.crew = new Map();                 // seat -> figure, on an open mount
    const { hull, turret } = this.spec;
    this.half = [hull.length / 2, hull.width / 2, hull.height / 2];
    this.turretHalf = [turret.length / 2, turret.width / 2, turret.height / 2];
    this.turretAt = [turret.x, 0, hull.hull_up + hull.height / 2 + turret.height / 2];
    this.car = !!onWheels(this.spec);
    const drawn = CASEMATES[this.spec.hull_id];          // the two whose drawings are used
    if (drawn) casemate(this, drawn);
    else if (hull.fixed) mount(this);
    else {
      if (this.car) { this._carHull(); this._wheels(); } else { tankHull(this); tankTracks(this, GEARS[styleOf(this.spec)]); }
      if (turret.open) openTurret(this); else tankTurret(this);
      mantlet(this);
    }
    if (!drawn) gunBarrel(this);
    if (drawn) casemateCrew(this);
    else if (turret.open) this._crew();
    this.turret.position.set(...this.turretAt);
    if (!drawn) this.gun.position.set(this.turretHalf[0], 0, 0);
    this.gun.add(this.barrel); this.turret.add(this.gun); this.root.add(this.turret);
    // An unseen box to click on: easier to hit than the shape itself.
    this.handle = new THREE.Mesh(new THREE.BoxGeometry(hull.length + 1.2, hull.width + 2, hull.height + turret.height + 1.4),
      new THREE.MeshBasicMaterial({ visible: false }));
    this.handle.position.set(0, 0, 0.6);
    this.handle.userData.unit = unit.id;
    this.root.add(this.handle);
    wreckOf(this, 'whole');
    this._weather();
  }

  /** What stays the same about the dirt on this machine: where its ground and its openings are, and what sets it apart from its like. */
  _weather() {
    const u = this.grime, { hull } = this.spec, id = String(this.unit.id), n = (id.charCodeAt(0) || 0) * 53 + (parseInt(id.slice(1), 10) || 0);
    u.uSeed.value = noise(n, 1) * 50;
    // The muzzle, in the axes the shader counts in: the barrel's own, moved out to the gun and the turret.
    const ends = this.barrel.children.map(({ geometry }) => { geometry.computeBoundingBox(); return geometry.boundingBox.max.x; });
    if (this.casemate) {          // its shapes count from the ground (casemates.js)
      const [x, y, z] = this.size.gun.at;
      u.uMuzzle.value = Math.max(...ends) + this.gun.position.x + x;
      u.uFloor.value = 0; u.uLong.value = this.size.length / 2;
      u.uTurret.value.set(x, y, z); u.uGun.value.copy(this.gun.position);
      this.vents.forEach((v, i) => u.uOpen.value[i].set(...v));
      this.ringOpen = u.uOpen.value[u.uOpen.value.length - 1].set(...this.casemate.within(), 0);
      return;
    }
    u.uMuzzle.value = Math.max(...ends) + this.turretHalf[0] + this.turretAt[0];
    u.uFloor.value = this.car ? this.shape.floor : hull.fixed ? -this.half[2] : hull.hull_up - this.half[2] - hull.clearance;
    u.uLong.value = this.half[0];
    u.uTurret.value.set(...this.turretAt); u.uGun.value.set(this.turretHalf[0], 0, 0);
    const open = u.uOpen.value, [x, y, z, size] = this.vent;
    this.vents.forEach((v, i) => open[i].set(...v));
    u.uLid.value.set(x + this.turretAt[0], y, z + this.turretAt[2], size);
    this.ringOpen = open[open.length - 1].set(this.spec.turret.x, 0, this.turretAt[2] - this.turretHalf[2], 0);        // shut until the turret is off
  }

  _mesh(kit, parent, group = parent === this.root ? HULL : TURRET) {
    const m = new THREE.Mesh(kit.geometry(group, group === HULL ? 1 : 0.7), this.material);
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
    const cut = Math.min(small ? 0.55 : 0.45, L * 0.36), nose = small ? 0.56 : 0.72, tail = 0.8, back = 0.22;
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
    kit.part('body').add(loft([ring(sill, W), ring(top)]), this.paint).part();
    this.roof = { outline: ring(top).map(([x, y]) => [x, y]), z: top, floor: low + 0.12, edge: wide(top), from: rearX(top) + back, to: frontX(top) - cut };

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
    for (const [at_, size] of [[y, small ? 0.92 : 1.12], [-y, small ? 0.92 : 1.12]]) {       // deep boxes under a hood
      const on = (x, z, over = 0) => glacis.clone().multiply(at(x, at_ + over, z));
      kit.box(0.11, 0.36 * size, 0.21 * size, this._shade(0.97), on(0.05, 0));
      kit.box(0.02, 0.24 * size, 0.05 * size, '#0c0d0c', on(0.102, 0.01));
      kit.box(0.17, 0.41 * size, 0.035, this._shade(1.2), on(0.075, 0.12 * size));
      for (const s of [1, -1]) kit.box(0.025, 0.035, 0.09 * size, DARK, on(0.108, 0.01, s * 0.148 * size));
    }
    const edge = (wide(top) - ts) * nose * 0.92;                      // bolts up both edges of the plate
    for (const s of [1, -1]) for (let i = 0; i < 6; i++) kit.box(0.03, 0.03, 0.03, this._shade(0.8), at(frontX(line + rise * (0.1 + i * 0.16)), s * edge, line + rise * (0.1 + i * 0.16), 0, -front));

    // Mudguards, lamps and what is stowed on them.
    const hubs = [...axles].sort((a, b) => a - b), fy = (tub - 0.02 + W + w) / 2, fw = W + w - tub + 0.02, fz = sill - 0.02;
    // Each bends down round its wheel as far as the hub of one that is right up, with a rolled outer edge.
    const round = r + 0.075, hz = k.hub + k.up, arch = [68, 40, 6].map((a) => a * Math.PI / 180).map((a) => [round * Math.cos(a), Math.min(fz - 0.01, hz + round * Math.sin(a))]);
    for (const s of [1, -1]) {
      hubs.forEach((x, i) => {
        kit.part('guard', { x, y: s * tub, z: fz, half: 0, side: s, end: 0 });
        const close = 2 * round + 0.5, before = i > 0 && x - hubs[i - 1] < close, after = i + 1 < hubs.length && hubs[i + 1] - x < close;
        const down = (e) => [[x + e * r * 0.3, fz], ...arch.map(([a, h]) => [x + e * a, h])], line_ = [...(before ? [[(hubs[i - 1] + x) / 2, fz]] : down(-1).reverse()), ...(after ? [[(hubs[i + 1] + x) / 2, fz]] : down(1))];
        kit.handled(() => line_.slice(1).forEach(([x1, z1], n) => {
          const [x0, z0] = line_[n], level = Math.abs(z1 - z0) < 0.02;
          strip(kit, x0, z0, x1, z1, s * fy, fw, this._shade(level ? 0.88 : 0.82)); strip(kit, x0, z0, x1, z1, s * (fy + fw / 2 + 0.012), 0.03, this._shade(1), 0.075);
        }));
        // Before the first wheel and behind the last the wing is solid, out to the nose or the tail.
        if (i === hubs.length - 1) this._wing(kit, s, x, 1, arch, fz, fy + fw / 2);
        if (i === 0) this._wing(kit, s, x, -1, arch, fz, fy + fw / 2);
      });
      const lx = axles[0] + 0.1, ly = s * (W + 0.03), lz = sill + 0.155;
      kit.part('lamp');
      kit.box(0.05, 0.05, 0.12, DARK, at(lx - 0.03, ly, sill + 0.05));
      kit.rod(0.085, 0.12, 0.15, this._shade(0.86), at(lx, ly, lz), 14);
      kit.rod(0.098, 0.098, 0.015, '#d8d3b4', at(lx + 0.08, ly, lz), 14);
      kit.part();
      // A stout bumper on two arms, as wide as the car, with the towing hooks on it.
      const bz = low + 0.17, bx = L - 0.01, arm = bx - frontX(bz) + 0.12;
      if (s > 0) kit.box(0.09, 2 * (W + w) + 0.04, 0.17, this._shade(0.98), at(bx, 0, bz)).box(0.13, 2 * (W + w) + 0.06, 0.03, this._shade(1.12), at(bx, 0, bz + 0.085));
      kit.box(arm, 0.07, 0.11, this._shade(0.7), at(bx - arm / 2, s * tub * nose * 0.7, bz));
      kit.box(0.12, 0.06, 0.1, STEEL, at(bx + 0.08, s * W * 0.62, bz));
      kit.box(0.05, 0.08, 0.07, DARK, at(rearX(sill + 0.06) - 0.01, s * wide(top) * tail * 0.8, sill + 0.06)).box(0.02, 0.055, 0.045, '#8c2a20', at(rearX(sill + 0.06) - 0.04, s * wide(top) * tail * 0.8, sill + 0.06));      // tail lamps
      kit.box(0.14, 0.05, 0.09, STEEL, at(rearX(low + 0.12) - 0.02, s * tub * 0.6, low + 0.12));
    }
    const hind = hubs[0];
    kit.part('cloth');
    for (let i = 0; i < 2; i++) {                                                     // petrol cans
      kit.box(0.17, 0.14, 0.3, i ? this._shade(0.75) : this._shade(0.9), at(hind - 0.1 + i * 0.21, -(W + 0.09), sill + 0.15));
      kit.box(0.09, 0.05, 0.04, DARK, at(hind - 0.1 + i * 0.21, -(W + 0.09), sill + 0.32));
    }
    if (small) kit.rod(0.03, 0.03, r * 1.7, WOOD, at(hind, W + 0.1, sill + 0.025), 6).box(0.05, 0.3, 0.045, STEEL, at(hind + r * 0.8, W + 0.1, sill + 0.03));                     // a pick
    else {                                                                                                   // a rolled sheet in its straps
      kit.rod(0.11, 0.11, r * 1.8, '#77704f', at(hind, W + 0.11, sill + 0.1), 10);
      for (const e of [1, -1]) kit.rod(0.117, 0.117, 0.04, DARK, at(hind + e * r * 0.5, W + 0.11, sill + 0.1), 10);
    }

    kit.part();
    // Between the first two axles: a locker on each side.
    this.lockers = [];
    let spare = null;
    if (axles.length > 1) {
      const a = axles[1] + round + 0.03, b = axles[0] - round - 0.03, zl = low + 0.04, zh = sill - 0.05, out = W - 0.01;
      if (b - a > 0.4) {
        for (const s of [1, -1]) {
          const long = b - a, cx = (a + b) / 2, yc = (tub * 0.85 + out) / 2;
          kit.box(long, out - tub * 0.85, zh - zl, this._shade(0.93), at(cx, s * yc, (zl + zh) / 2));
          for (const x of long > 0.8 ? [a + long * 0.27, b - long * 0.27] : [cx]) {
            kit.box(long * (long > 0.8 ? 0.4 : 0.8), 0.015, (zh - zl) * 0.74, this._shade(1.08), at(x, s * (out + 0.004), (zl + zh) / 2));
            kit.box(0.1, 0.025, 0.035, DARK, at(x, s * (out + 0.014), zh - (zh - zl) * 0.17));
            for (const e of [1, -1]) kit.box(0.07, 0.03, 0.05, this._shade(0.8), at(x + e * long * (long > 0.8 ? 0.13 : 0.26), s * (out + 0.008), zl + (zh - zl) * 0.13));
          }
          kit.box(long, 0.16, 0.03, this._shade(0.8), at(cx, s * (out + 0.075), zl + 0.02)).box(long, 0.02, 0.06, this._shade(0.95), at(cx, s * (out + 0.15), zl + 0.02));       // a step under it
          this.lockers.push({ s, a, b, zl, zh, y: out });
        }
      }
    }

    // The roof: the turret's ring, the driver's hatch, the engine deck and its grille.
    kit.part('ring').post(TW * 0.88, TW * 0.84, 0.05, this._shade(0.82), at(turret.x, 0, top + 0.012), 18).part();
    this.vents = [];
    const room = frontX(top) - (turret.x + TL);
    if (room > 0.3) {
      const hx = turret.x + TL + room * 0.48, size = Math.min(0.23, room * 0.4), hy = wide(top) * 0.33;
      this.vents.push([hx, hy, top, 0.3]);
      kit.part('lid', { hinge: [hx - size, hy, top + 0.03], hole: [hx, hy, top + 0.007, size * 0.9] });
      kit.handled(() => kit.post(size, size * 0.92, 0.045, this._shade(1.1), at(hx, hy, top + 0.022), 12));
      kit.box(0.13, size * 1.2, 0.04, DARK, at(hx - size + 0.03, hy, top + 0.035));
      kit.part();
      kit.box(0.14, 0.09, 0.07, this._shade(0.9), at(hx + size * 0.2, -wide(top) * 0.3, top + 0.035));          // a periscope
      kit.box(0.02, 0.07, 0.035, '#8fa3a3', at(hx + size * 0.2 + 0.075, -wide(top) * 0.3, top + 0.045));
    }
    const power = engine ? engine.size / 4 : 0.3, d0 = rearX(top) + 0.1, d1 = Math.max(d0 + 0.3, turret.x - TL - 0.1), deck = (d0 + d1) / 2;
    const high = 0.05 + power * 0.14, across = wide(top) * 1.45;
    kit.add(loft([[[d0, -across / 2, top], [d1, -across / 2, top], [d1, across / 2, top], [d0, across / 2, top]],
      [[d0 + 0.07, -across * 0.42, top + high], [d1 - 0.07, -across * 0.42, top + high], [d1 - 0.07, across * 0.42, top + high], [d0 + 0.07, across * 0.42, top + high]]]), this._shade(0.82));
    this.vents.push([deck, 0, top + high, across * 0.5]);
    kit.part('gear');
    // A dark opening each side of a hinge, under louvres in a frame.
    const long = d1 - d0, slats = Math.max(4, Math.round((long - 0.3) / 0.115)), leaf = across * 0.32;
    for (const s of [1, -1]) {
      kit.box(long - 0.2, leaf, 0.012, '#0c0b0a', at(deck, s * across * 0.19, top + high + 0.004));
      for (let i = 0; i < slats; i++) kit.box(0.07, leaf, 0.018, this._shade(1.08), at(d0 + 0.15 + (long - 0.3) * i / (slats - 1), s * across * 0.19, top + high + 0.026, 0, 0.45));
      for (const e of [1, -1]) kit.box(long - 0.17, 0.03, 0.04, this._shade(0.95), at(deck, s * across * (0.19 + e * 0.17), top + high + 0.016));
    }
    kit.part();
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
    this.body = this._mesh(kit, this.root);
    if (spare) {
      const [x, y2, z, size, turn] = spare, m = this.spare = new THREE.Mesh(tyreGeometry(this._runflat(), this.paint), this.material);
      m.position.set(x, y2, z); m.rotation.z = turn; m.scale.set(size, w, size);
      m.castShadow = m.receiveShadow = true;
      this.root.add(m);
    }
    const door = this.lockers[0];          // on the locker, where there is room, else on the side plate
    if (door) {
      const { a, b, zl, zh, y } = door, tall = zh - zl, nx = b - (b - a) * (b - a > 0.8 ? 0.27 : 0.5), nz = zl + tall * 0.46;
      this._number(this.root, Math.min(0.6, tall * 1.1, (b - a) * 0.5), at(nx, y + 0.024, nz), at(nx, -y - 0.024, nz));
    } else {
      const nx = (from + to) / 2, size = Math.min(0.62, (top - sill) * 1.75), out = wide(mid) + 0.012;
      this._number(this.root, size, at(nx, out, mid, side), at(nx, -out, mid, -side));
    }
  }

  /** The solid end of a wing, before the front wheel (`e` 1) or behind the rear one (-1): from the arch it bends round,
   * level out to the nose or the tail and then down to the bumper's height, the whole width of the mudguard. All of it lies
   * outside the arch, which leaves room for a wheel right up and on full lock. `arch` is [ahead of the axle, height] from the top. */
  _wing(kit, s, x, e, arch, fz, out) {
    const { L, low, tub, nose, tail, frontX, rearX } = this.shape, top = fz + 0.017;
    const end = e > 0 ? frontX(fz) : rearX(fz), foot = [e * (L - 0.06), low + 0.255], over = [end, top];
    const bend = arch.map(([a, h]) => [x + e * a, h]), inner = e > 0 ? tub * nose - 0.02 : tub * tail - 0.04;
    const y0 = s > 0 ? inner : -out, y1 = s > 0 ? out : -inner, color = this._shade(0.86);
    const turn = (p) => {          // anticlockwise, seen from the right
      const [[ax, az], [bx, bz], [cx, cz]] = p;
      return (bx - ax) * (cz - az) - (bz - az) * (cx - ax) > 0 ? p : [p[0], p[2], p[1]];
    };
    const fan = [[bend[0][0], top], ...bend, foot];
    for (let i = 0; i + 1 < fan.length; i++) kit.add(prism(turn([over, fan[i], fan[i + 1]]), y0, y1), color);
    const rim = s * (out + 0.012);              // the rolled edge goes on along the top and down the front
    strip(kit, bend[0][0], top - 0.017, end, top - 0.017, rim, 0.03, this._shade(1), 0.075);
    strip(kit, end, top - 0.017, foot[0], foot[1], rim, 0.03, this._shade(1), 0.075);
    kit.box(Math.abs(end - bend[0][0]) + 0.02, out - inner, 0.012, this._shade(0.92), at((end + bend[0][0]) / 2, s * (out + inner) / 2, top + 0.004));
  }

  _runflat() { return (this.spec.tracks.break ?? 1) < 0.5; }

  /** The machine's number, on the left and then the right of a group. */
  _number(parent, size, ...places) {
    const mat = new THREE.MeshStandardMaterial({ map: numberTexture(this.unit.id.toUpperCase(), this.side), transparent: true, roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -2 });
    this.numbers.push(mat);
    return places.map((place, i) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size / 2), mat);
      m.applyMatrix4(place.clone().multiply(i ? at(0, -0.03, 0, Math.PI / 2) : at(0, 0.03, 0, -Math.PI / 2, 0, Math.PI)));
      parent.add(m);
      return m;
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
    const arm = kit.geometry(WHEEL), tyre = tyreGeometry(this._runflat(), this.paint);
    this.rims = [tyre, tyreGeometry(this._runflat(), this.paint, true)];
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
      const out = Math.min(Math.abs(y), hw - 0.06), over = Math.max(0, out - inner) / (hw - inner), side = Math.sign(y);      // a whole hole, not one over the corner
      const yaw = over > 0 ? side * Math.atan2(hw - inner, cut) : 0;
      const tilt = fore ? (upper ? k.front : -Math.atan(LOWER)) : (upper ? k.rear : -Math.atan(LOWER_REAR));
      const at_ = fore ? k.frontX(h) - over * cut : k.rearX(h) + over * cut;
      return [at_, side * out, h - u, tilt, fore ? yaw : -yaw];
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
    if (this.casemate) return this._markCasemate(hit, p);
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
    const m = this._hole(hit, [q[0], q[1], q[2] + (onTurret ? 0 : middle[2])], normal, onTurret ? this.turret : this.root);
    const size = this.marks.at(-1).size;
    if (onTurret) this.marks.at(-1).size = -size;          // the paint round it is told where it is by the sign
    // What it is on, if a wreck may have that part elsewhere, or a hole there.
    let part = null;
    if (this.spec.hull.fixed) part = !onTurret ? 'block' : Math.abs(q[1]) > this.turretHalf[1] * 0.16 ? `shield${q[1] > 0 ? 1 : -1}` : null;
    else if (!onTurret && hit.face === 'top' && Math.hypot(q[0] - this.spec.turret.x, q[1]) < holeOf(this) + size * 0.4) part = 'hole';
    else part = partUnder(this, m.position, normal, onTurret);
    if (part) this._carry(part, m);
  }

  /** The picture of a hole, on a plate at `spot` which faces `normal`, both in the axes of `parent`. */
  _hole(hit, spot, normal, parent) {
    const through = hit.result === 'through', size = through ? 0.36 : 0.27;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshStandardMaterial({
      map: holeTexture(), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3, roughness: 1,
      color: through ? '#ffffff' : '#9a948a', opacity: through ? 1 : 0.75 }));
    m.position.set(...spot).addScaledVector(normal, 0.015);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), normal);
    m.visible = false;
    parent.add(m);
    this.marks.push({ t: hit.t, mesh: m, size });
    return m;
  }

  /** A mark or a number that goes where a part of the machine goes. */
  _carry(part, mesh) {
    this.riders.push({ part, mesh });
    if (this.wreck) this._ride(this.riders.at(-1), this.wreck);
  }

  /** A hit on a gun in a casemate: the drawing says where its plate is. The engine's box turns a few degrees with
   * the gun and the drawn walls do not, so the point is taken as the hull has it. */
  _markCasemate(hit, p) {
    if (!['front', 'rear', 'left', 'right', 'top', 'bottom'].includes(hit.face)) return;
    const { at: spot, normal } = this.casemate.plate(this.size, hit.box, hit.face, [p[0], p[1], p[2] + this.up]);
    const n = new THREE.Vector3(...normal), m = this._hole(hit, spot, n, this.frame);
    const roof = this.casemate.roof && hit.box === 'turret' && hit.face === 'top';          // gone when the roof splits
    const part = roof ? 'hole' : partUnder(this, m.position, n, false);
    if (part) this._carry(part, m);
  }

  /** Where the muzzle of a gun in a casemate is drawn, in the world, at a pose; null for every other machine. */
  muzzleAt(pose) {
    if (!this.casemate) return null;
    const p = new THREE.Vector3(this.size.gun.length, 0, 0).applyAxisAngle(new THREE.Vector3(0, 1, 0), -pose.gun).add(this.gun.position)
      .applyAxisAngle(UP, pose.turret).add(lyingAt.set(...this.turretAt))
      .applyQuaternion(lying.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]));
    return [p.x + pose.pos[0], p.y + pose.pos[1], p.z + pose.pos[2]];
  }

  /** A machine the view does not draw is not in the scene at all (its turret may have been thrown out of it). */
  show(on) {
    this.shown = on;
    this.root.visible = on; this.turret.visible = on;
  }

  /** Put a mark or a number where its part of the machine is now, or hide it with the part. */
  _ride(rider, wreck) {
    const { part, mesh } = rider;
    rider.home ||= { at: mesh.position.clone(), turn: mesh.quaternion.clone() };
    rider.lost = wreck.hidden.has(part);
    mesh.position.copy(rider.home.at); mesh.quaternion.copy(rider.home.turn);
    const move = wreck.moves[part];
    if (move) { mesh.position.applyMatrix4(move); mesh.quaternion.premultiply(lying.setFromRotationMatrix(move)); }
    mesh.visible = !rider.lost;
  }

  /** The machine as this look has it (wrecks.js): other shapes for the same meshes, and none more. */
  _become(look) {
    const wreck = this.wreck = wreckOf(this, look), bare = look === 'burnt' || look === 'blown' ? 1 : 0;
    this.look = look;
    this.body.geometry = wreck.body; this.top.geometry = wreck.top;
    for (const rider of this.riders) this._ride(rider, wreck);
    if (this.wheels) for (const w of this.wheels) w.mesh.geometry = bare ? w.bare : w.sound;
    if (this.tyres) for (const tyre of this.tyres) tyre.mesh.geometry = this.rims[bare];
    if (this.spare) this.spare.geometry = this.rims[bare];
    if (this.hatch) this.hatch.visible = look !== 'blown';
    this.ringOpen.w = look === 'blown' ? (this.casemate ? 1.4 : this.turretHalf[1] * 1.3) : 0;
  }

  /** Show the machine at a time. `flown` places a turret that has been thrown off; `ducking` is a crew under small arms fire;
   * `use` is how dirty and worn it is, and how sooty its muzzle, each from 0 to 1 (Replay.use).
   * All of it follows from these alone, so a moment looks the same whichever way one comes to it. */
  update(t, pose, state, sinceShot, flown, ducking = false, use = NEW) {
    const burn = burnAt(this.unit, state, t), gone = state.status === 'fighting' ? 0 : t - state.since;      // seconds it has been out of the fight
    let look = lookAt(state, burn);
    if (look !== 'blown' && gone < OPEN_S) look = 'whole';
    if (look !== this.look) this._become(look);
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    const fall = Math.min(1, Math.max(0, gone - OPEN_S) / DROOP_S) ** 2, heels = fall > 0 && !this.spec.hull.fixed && lookAt(state, 0) === 'knocked';
    if (heels) {          // it heels over on a broken track or a flat tyre, and what is on it goes along
      const [roll, pitch, low] = heelOf(this, state.parts);
      this.root.quaternion.multiply(lying.setFromEuler(tilt.set(roll * fall, pitch * fall, 0)));
      this.root.translateZ(-low * fall);
    }
    if (flown && !this.casemate) {          // a casemate is part of its hull
      if (this.turret.parent !== this.root.parent) this.root.parent.add(this.turret);
      this.turret.position.copy(flown.pos); this.turret.quaternion.copy(flown.rot);
    } else {
      if (this.turret.parent !== this.root) this.root.add(this.turret);
      this.turret.position.set(...this.turretAt); this.turret.rotation.set(0, 0, pose.turret);
      const lean = this.wreck && this.wreck.moves.lean;
      if (lean) { this.turret.position.applyMatrix4(lean); this.turret.quaternion.premultiply(lying.setFromRotationMatrix(lean)); }
    }
    // The gun of a machine that is out of the fight sinks on its mount; if it was knocked out, until it rests on the hull.
    const dead = state.parts.breech === 'out' || state.status !== 'fighting';
    const held = dead ? Math.max(-pose.gun, 0.06) : -pose.gun, sunk = look === 'knocked' || look === 'burnt' || (look === 'blown' && this.casemate) ? fallOf(this, pose.turret) : 0.06;
    this.gun.rotation.y = held + Math.max(0, sunk - held) * fall;
    const back = sinceShot < 0.06 ? sinceShot / 0.06 : Math.max(0, 1 - (sinceShot - 0.06) / 0.7);
    this.barrel.position.x = -back * back * Math.min(0.45, 0.12 + this.spec.gun.calibre / 220);
    const bent = state.parts.barrel === 'out' ? 0.05 : 0;
    this.barrel.rotation.set(0, bent, bent);
    if (this.belts) {
      [[pose.left, 'track_l'], [pose.right, 'track_r']].forEach(([run, part], i) => {
        this.belts[i].visible = state.parts[part] !== 'out';
        this.belts[i].material.map.offset.y = (run / LINK) % 1;
      });
      if (pose.left !== this.rolled[0] || pose.right !== this.rolled[1]) rollTracks(this, pose.left, pose.right);
    }
    // With the rubber burnt away a car comes down on to its rims.
    if (this.tyres) this._stand(pose, state.parts, look === 'blown' ? Math.min(1, gone / 0.6) : look === 'burnt' ? Math.min(1, (burn - BURNT) / 0.12) : 0);
    if (this.hatch) this.hatch.rotation.y = state.status === 'fighting' ? 0 : -1.9 * Math.min(1, gone / OPEN_S);
    for (const [seat, m] of this.crew) this._man(m, seat, state, sinceShot, flown, ducking, pose.turret);
    for (const mark of this.marks) mark.mesh.visible = t >= mark.t;
    for (const rider of this.riders) if (rider.lost) rider.mesh.visible = false;
    this._scars();
    // Dirt and wear as they are given, soot and rust with the fire.
    const u = this.grime, mud = use.dirt;
    u.uMud.value = mud; u.uWear.value = use.wear; u.uPowder.value = use.powder; u.uBurn.value = burn;
    u.uDull.value = look === 'whole' ? 0 : look === 'left' ? 0.25 : look === 'knocked' ? (this.spec.hull.fixed ? 0.5 : 1) : 0.75;
    for (const m of this.links) trackColor(m.color, mud, burn);
    for (const m of this.numbers) numberColor(m.color, mud, burn);
  }

  /** The paint is chipped round the marks that show, wherever a wreck has them. */
  _scars() {
    const scars = this.grime.uScar.value;
    let n = 0;
    for (const { mesh, size } of this.marks) {
      if (!mesh.visible || n === SCARS) continue;
      const { x, y, z } = mesh.position, [ax, ay, az] = size < 0 ? this.turretAt : ORIGIN;
      scars[n++].set(x + ax, y + ay, z + az, size);
    }
    for (; n < SCARS; n++) scars[n].set(0, 0, 0, 0);
  }

  /** The wheels of a car, on the ground under each; `settled` is how far a burnt one has come down on to its rims, from 0 to 1. */
  _stand(pose, parts, settled) {
    // Both front wheels point about one centre: the inner one turns more (curvature k = tan(steer) / wheelbase).
    const k = Math.tan(pose.steer || 0) / this.wheelbase, { down, up, floor, hub } = this.shape, rim = this._runflat() ? 0.6 : 0.7;
    const bare = this.look === 'burnt' || this.look === 'blown';
    if (this.look === 'knocked' && this.flatIn !== parts) { this.flatIn = parts; this.flat = flatTyres(this, parts); }
    const { x, y, z, w } = this.root.quaternion, stood = { pos: this.root.position.toArray(), rot: [w, x, y, z] };       // as it heels over
    const less = bare ? this.tyres[0].r * (1 - rim) : 0, sunk = settled * less;
    this.root.translateZ(-sunk);
    this.tyres.forEach((tyre, i) => {
      const on = parts[tyre.part] !== 'out', soft = on && this.look === 'knocked' && this.flat[i];
      // Each wheel goes down or up on its spring to the ground under it; a bare arm hangs. On its rim, or on a flat, a wheel hangs lower.
      const lift = (!on ? -down : this.land ? wheelLift(this.land.ground, stood.pos, stood.rot, tyre.x, tyre.y, floor, down, up) : 0)
        - (on && bare ? less - sunk : soft ? tyre.r * FLAT : 0);
      tyre.pivot.visible = on;
      tyre.pivot.position.z = hub + lift;
      tyre.link.rotation.x = tyre.side * Math.atan2(lift, tyre.span);
      tyre.pivot.rotation.z = tyre.front ? Math.atan(k * this.wheelbase / (1 - k * tyre.y)) : 0;
      tyre.pivot.scale.set(1, soft ? 1.12 : 1, soft ? 1 - FLAT : 1);
      tyre.mesh.rotation.y = (tyre.side > 0 ? pose.left : pose.right) / tyre.r;
    });
  }

  /** One man of the crew as he is at this moment. */
  _man(m, seat, state, sinceShot, flown, ducking, yaw) {
    if (this.casemate) return casemateMan(this, m, seat, state, sinceShot, ducking);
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
    if (lost && this.wreck && this.wreck.moves.lean) {        // the gun has tipped over, but he lies on the ground
      const { position, quaternion } = this.turret;
      m.position.applyAxisAngle(UP, yaw).add(lyingAt.set(...this.turretAt)).sub(position).applyQuaternion(lying.copy(quaternion).invert());
      m.quaternion.premultiply(turned.setFromAxisAngle(UP, yaw)).premultiply(lying);
    }
  }
}
