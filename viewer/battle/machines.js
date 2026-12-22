// One machine in 3D, built from its own design: the sizes of its hull, turret,
// gun and tracks, the slopes of its plates and how thick they are.
// Hull axes: x forward, y left, z up, the origin at the centre of mass.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft, pixels, smooth } from './shapes.js';
import { noise, wheelLift } from './replay.js';

const TRACK_HEIGHT = 0.8, LINK = 0.17;
const NOSE = 0.35;             // how far up the hull the sloped plates begin
const PLATE = 1.4 / 1000;      // metres drawn for a millimetre of armour
const LOCK = 0.7;              // radians: the most a front wheel is drawn turned (as in replay.js)
const TRAVEL = 0.17;           // metres a wheel is drawn to move, at most, either way from where it rests
const LOWER = 0.8, LOWER_REAR = 0.5;   // a car's lower nose and tail: metres in for each metre down
const STEEL = '#3b3c38', DARK = '#22231f', RUBBER = '#2b2a28', WOOD = '#6d5636';
const SOOT = new THREE.Color('#15120f');

/** Army paint with the side's colour in it. */
export function paintOf(color) {
  const hsl = {};
  new THREE.Color(color).getHSL(hsl);
  return new THREE.Color().setHSL(hsl.h, Math.min(0.5, hsl.s), 0.27).lerp(new THREE.Color('#5a5a3c'), 0.45);
}

let treads = null;
function treadTexture() {
  treads ||= pixels(32, (x, y) => {
    const v = (y < 3 ? 18 : y > 13 && y < 21 ? 128 : x < 3 || x > 28 ? 60 : 82) + smooth(x / 3, y / 3, 5) * 22;
    return [v, v * 0.97, v * 0.9];
  }, { repeat: true });
  const t = treads.clone();       // each track runs at its own speed
  t.needsUpdate = true;
  return t;
}

/** The closed line of a track in (x, z), from the middle of the bottom run forward. */
function trackLine(length) {
  const half = length / 2, r = 0.27, tall = TRACK_HEIGHT / 2, run = half - 0.85, out = [[0, -tall], [run, -tall]];
  const arc = (cx, cz, from, to) => {
    for (let i = 0; i <= 7; i++) { const a = from + (to - from) * i / 7; out.push([cx + r * Math.cos(a), cz + r * Math.sin(a)]); }
  };
  arc(half - r, tall - r - 0.06, -Math.PI * 0.32, Math.PI / 2);
  for (const k of [0.6, 0.2, -0.2, -0.6]) out.push([half * k, tall - 0.08 - 0.03 * Math.cos(k * 7)]);
  arc(-half + r, tall - r - 0.06, Math.PI / 2, Math.PI * 1.32);
  out.push([-run, -tall]);
  return out;
}

function trackGeometry(length, width) {
  const line = trackLine(length), n = line.length, pos = [], uv = [], index = [], thick = 0.07;
  const lengths = [0];
  for (let i = 1; i <= n; i++) lengths.push(lengths[i - 1] + Math.hypot(line[i % n][0] - line[i - 1][0], line[i % n][1] - line[i - 1][1]));
  const links = Math.round(lengths[n] / LINK) / lengths[n];
  for (let i = 0; i <= n; i++) {
    const p = line[i % n], q = line[(i + n - 1) % n], r = line[(i + 1) % n];
    const dx = r[0] - q[0], dz = r[1] - q[1], s = thick / (Math.hypot(dx, dz) || 1);
    const inner = [p[0] - dz * s, p[1] + dx * s];
    for (const [point, y, u] of [[p, width / 2, 0.02], [p, -width / 2, 0.98], [inner, width / 2, 0.05], [inner, -width / 2, 0.95]]) {
      pos.push(point[0], y, point[1]); uv.push(u, lengths[i] * links);
    }
    if (i === n) break;
    const a = i * 4, b = a + 4;
    for (const [c, d] of [[0, 1], [3, 2], [2, 0], [1, 3]]) index.push(a + c, a + d, b + c, a + d, b + d, b + c);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(index);
  const flat = g.toNonIndexed();
  flat.computeVertexNormals();
  return flat;
}

let wheel = null;
export function wheelGeometry() {     // radius 1, width 1, turning about y
  if (wheel) return wheel;
  const kit = new Kit(), disc = (r, w, color, n = 14) => kit.add(new THREE.CylinderGeometry(r, r, w, n), color);
  disc(1, 0.86, RUBBER); disc(0.78, 0.94, '#8a8a80'); disc(0.3, 1, '#5b5c55', 8);
  for (let i = 0; i < 6; i++) {
    const a = i * Math.PI / 3;
    kit.add(new THREE.CylinderGeometry(0.1, 0.1, 0.97, 6), DARK, at(0.55 * Math.cos(a), 0, 0.55 * Math.sin(a)));
  }
  wheel = kit.geometry();
  return wheel;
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

/** One soldier, standing, facing +x, feet at the origin. */
export function soldierGeometry(cloth) {
  const kit = new Kit();
  for (const s of [1, -1]) {
    kit.box(0.2, 0.15, 0.75, '#4a4433', at(0, s * 0.1, 0.38));
    kit.box(0.5, 0.12, 0.13, cloth, at(0.2, s * 0.24, 1.15, 0, 0.35));
  }
  kit.box(0.26, 0.46, 0.6, cloth, at(0, 0, 1.05));
  kit.add(new THREE.IcosahedronGeometry(0.13, 0), '#c89b78', at(0, 0, 1.48));
  kit.add(new THREE.SphereGeometry(0.17, 8, 4, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2), '#4d5238', at(0, 0, 1.52));
  return kit.geometry();
}

/** A hull on axles runs on wheels (and then `tracks` is its tyre). */
const onWheels = (spec) => spec.tracks && Array.isArray(spec.hull.axles) && spec.hull.axles.length > 0;

export class Machine3D {
  /** `land` is {ground, suspension}: what a car's wheels need to follow the ground. */
  constructor(unit, color, land = null) {
    Object.assign(this, { unit, spec: unit.spec, side: color, paint: paintOf(color), land });
    this.cloth = this.paint.clone().multiplyScalar(0.8).lerp(new THREE.Color('#6b6345'), 0.5);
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
    if (hull.fixed) this._mount(); else { if (this.car) { this._carHull(); this._wheels(); } else { this._hull(); this._tracks(); } if (turret.open) this._openTurret(); else this._turret(); }
    this._gun();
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

  _hull() {
    const { hull, tracks, armour, engine, turret } = this.spec, [L, W, H] = this.half, kit = new Kit();
    const { front, side, rear } = hull.slope, low = hull.hull_up - H, nose = low + 2 * H * NOSE, top = hull.hull_up + H, rise = top - nose;
    const xf = L - rise * Math.tan(front), xr = -L + rise * Math.tan(rear), y = W - rise * Math.tan(side);
    const ring = (a, b, w, z) => [[b, -w, z], [a, -w, z], [a, w, z], [b, w, z]];
    kit.add(loft([ring(L - (nose - low) * 0.8, -L + 0.3, W * 0.94, low), ring(L, -L, W, nose), ring(xf, xr, y, top)]), this.paint);

    const slab = rise / Math.cos(front), glacis = at((L + xf) / 2, 0, (nose + top) / 2, 0, -front);
    this._plate(kit, slab * 0.94, W * 1.86, armour.hull.front, glacis);
    const on = (up, across) => glacis.clone().multiply(at(armour.hull.front * PLATE + 0.02, across, up));
    kit.box(0.06, 0.55, 0.2, DARK, on(slab * 0.18, W * 0.42));                    // the driver's slit
    kit.add(new THREE.SphereGeometry(0.17, 8, 6), STEEL, on(slab * 0.1, -W * 0.42));

    const trackTop = low - hull.clearance + TRACK_HEIGHT, w = tracks.width;
    for (const s of [1, -1]) {
      const thick = Math.max(0.02, armour.hull.side * PLATE), from = Math.max(nose, trackTop + 0.06), mid = (from + top) / 2;
      const yy = W - (mid - nose) * Math.tan(side);
      if (top - from > 0.15) kit.box((xf - xr) * 0.9, thick, (top - from) * 0.92, this._shade(1.06), at((xf + xr) / 2, s * (yy + thick / 2), mid, s * side));
      kit.box(L * 1.97, w + 0.1, 0.035, this._shade(0.86), at(0, s * (W + w / 2), trackTop + 0.05));            // fender
      kit.box(0.04, w + 0.06, 0.22, this._shade(0.8), at(L * 0.985, s * (W + w / 2), trackTop - 0.05));
      kit.box(L * 0.5, w * 0.7, 0.24, this._shade(0.92), at(-L * 0.45, s * (W + w * 0.5), trackTop + 0.18));     // stowage
      kit.rod(0.05, 0.05, L * 0.55, WOOD, at(L * 0.3, s * (W + w * 0.5), trackTop + 0.12), 6);
      kit.rod(0.09, 0.09, 0.12, '#cfc9ab', at(L * 0.88, s * (W + w * 0.45), trackTop + 0.16), 8);                // lamp
      kit.rod(0.08, 0.1, 0.55, '#40332a', at(-L - 0.1, s * W * 0.55, nose + rise * 0.45), 8);                    // exhaust
    }
    const power = engine ? engine.size / 4 : 0.3, deck = -L * 0.62, tall = 0.05 + power * 0.14;
    kit.box(L * 0.55, y * 1.5, tall, this._shade(0.8), at(deck, 0, top + tall / 2));                             // engine deck
    for (let i = 0; i < 5; i++) kit.box(0.05, y * 1.25, 0.04, DARK, at(deck + (i - 2) * L * 0.1, 0, top + tall + 0.01));
    const hatch = Math.min(xf - 0.28, turret.x + this.turretHalf[0] + 0.3);
    kit.post(0.25, 0.25, 0.05, this._shade(0.9), at(hatch, W * 0.42, top + 0.02));
    this.enginePlace = [deck, 0, top + 0.1];
    this._mesh(kit, this.root);
    this._number(this.root, 0.5, at(-L * 0.45, W + w * 0.85, trackTop + 0.18), at(-L * 0.45, -W - w * 0.85, trackTop + 0.18));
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
    const vz = line + rise * 0.52, glacis = at(frontX(vz), 0, vz, 0, -front), seat = turret ? hull.inside.driver[1] * W : 0;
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

  _tracks() {
    const { hull, tracks } = this.spec, [L, W, H] = this.half, w = tracks.width;
    const z = hull.hull_up - H - hull.clearance + TRACK_HEIGHT / 2, geometry = trackGeometry(2 * L, w);
    this.belts = [1, -1].map((s) => {
      const mat = new THREE.MeshStandardMaterial({ map: treadTexture(), roughness: 0.7, metalness: 0.35, side: THREE.DoubleSide });
      const m = new THREE.Mesh(geometry, mat);
      m.position.set(0, s * (W + w / 2), z); m.castShadow = m.receiveShadow = true;
      this.tinted.push(mat); this.root.add(m);
      return m;
    });
    const span = 2 * L - 1.75, count = Math.max(4, Math.round(span / 0.72) + 1), r = 0.3;
    this.wheels = [];
    for (const s of [1, -1]) {
      for (let i = 0; i < count; i++) this.wheels.push([-span / 2 + span * i / (count - 1), s, z - TRACK_HEIGHT / 2 + 0.07 + r, r]);
      for (const e of [1, -1]) this.wheels.push([e * (L - 0.27), s, z + TRACK_HEIGHT / 2 - 0.33, 0.2]);
    }
    this.wheelMesh = new THREE.InstancedMesh(wheelGeometry(), this.material, this.wheels.length);
    this.wheelMesh.castShadow = this.wheelMesh.receiveShadow = true;
    this.wheelMesh.frustumCulled = false;
    this.wheelSize = [w * 0.86, W + w / 2];
    this.root.add(this.wheelMesh);
    this._roll(0, 0);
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

  /** The hull's turret without a roof: four plates, and two men to the chest in it. */
  _openTurret() {
    const { turret, armour, gun } = this.spec, [L, W, H] = this.turretHalf, kit = new Kit(), t = turret.slope, a = armour.turret;
    const fx = 2 * H * Math.tan(t.front), sy = 2 * H * Math.tan(t.side), rx = 2 * H * Math.tan(t.rear);
    const thick = (mm) => Math.max(0.03, mm * PLATE), c = gun.calibre / 1000;
    kit.post(W * 0.8, W * 0.8, 0.1, STEEL, at(0, 0, -H), 18);
    kit.box(thick(a.front), 2 * W, 2 * H / Math.cos(t.front), this.paint, at(L - fx / 2, 0, 0, 0, -t.front));
    kit.box(thick(a.rear), 2 * W, 2 * H / Math.cos(t.rear), this._shade(0.95), at(-L + rx / 2, 0, 0, 0, t.rear));
    for (const s of [1, -1]) kit.box(2 * L, thick(a.side), 2 * H / Math.cos(t.side), this._shade(1.06), at(0, s * (W - sy / 2), 0, s * t.side));
    kit.box(0.34 + c, Math.min(W * 1.1, 0.5 + c * 6), Math.min(H * 1.6, 0.34 + c * 3), this._shade(0.95), at(L - 0.02 - fx / 2));      // mantlet
    this._mesh(kit, this.turret);
    this._crew();
    const out = a.side * PLATE - sy / 2 + 0.01;
    this._number(this.turret, Math.min(0.8, L * 0.7), at(-L * 0.1, W + out, 0, t.side), at(-L * 0.1, -W - out, 0, -t.side));
  }

  /** The turret's men, standing so that the rim is at their chest. */
  _crew() {
    const [, , H] = this.turretHalf;
    for (const seat of Object.keys(this.spec.turret.inside)) {
      if (seat === 'breech' || seat === 'ring') continue;
      const m = new THREE.Mesh(soldierGeometry(this.cloth), this.material);
      m.castShadow = true; m.position.z = H - 1.1;
      this.turret.add(m); this.crew.set(seat, m);
    }
  }

  _roll(left, right) {
    const q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3(), m = new THREE.Matrix4(), axle = new THREE.Vector3(0, 1, 0);
    const [wide, out] = this.wheelSize;
    this.wheels.forEach(([x, side, z, r], i) => {
      q.setFromAxisAngle(axle, (side > 0 ? left : right) / r);
      this.wheelMesh.setMatrixAt(i, m.compose(p.set(x, side * out, z), q, s.set(r, wide, r)));
    });
    this.wheelMesh.instanceMatrix.needsUpdate = true;
    this.rolled = [left, right];
  }

  _turret() {
    const { turret, armour, gun } = this.spec, [L, W, H] = this.turretHalf, kit = new Kit(), t = turret.slope;
    const fx = 2 * H * Math.tan(t.front), sy = 2 * H * Math.tan(t.side), rx = 2 * H * Math.tan(t.rear), cut = Math.min(L, W) * 0.3;
    const ring = (a, b, w, z, c) => [[b + c * 1.5, -w, z], [a - c, -w, z], [a, -w + c, z], [a, w - c, z],
      [a - c, w, z], [b + c * 1.5, w, z], [b, w - c * 1.2, z], [b, -w + c * 1.2, z]];
    kit.post(W * 0.8, W * 0.8, 0.1, STEEL, at(0, 0, -H), 18);
    kit.add(loft([ring(L, -L, W, -H + 0.03, cut), ring(L - fx, -L + rx, W - sy, H, cut * 0.9)]), this.paint);
    this._plate(kit, 2 * H * 0.86, (W - cut) * 1.96, armour.turret.front, at(L - fx / 2, 0, 0, 0, -t.front));
    for (const s of [1, -1]) {
      const thick = Math.max(0.015, armour.turret.side * PLATE);
      kit.box((2 * L - cut * 2.6) * 0.95, thick, 2 * H * 0.8, this._shade(1.06), at(cut * 0.25, s * (W - sy / 2 + thick / 2), 0, s * t.side));
    }
    const c = gun.calibre / 1000, [sx, sideways] = turret.inside.commander, cx = sx * L, cy = sideways * W;
    kit.box(0.34 + c, Math.min(W * 1.1, 0.5 + c * 6), Math.min(H * 1.6, 0.34 + c * 3), this._shade(0.95), at(L - 0.02 - fx / 2));   // mantlet
    kit.post(0.33, 0.29, 0.2, this._shade(0.95), at(cx, cy, H + 0.08), 12);                                                         // cupola
    for (let i = 0; i < 6; i++) {
      const a = i * Math.PI / 3 + 0.3;
      kit.box(0.05, 0.13, 0.07, '#8fa3a3', at(cx + 0.31 * Math.cos(a), cy + 0.31 * Math.sin(a), H + 0.09, 0, 0, a));
    }
    kit.box(0.4, W * 1.1, H * 0.8, this._shade(0.88), at(-L - 0.12));                                                               // bin
    kit.post(0.012, 0.008, 2.2, DARK, at(-L * 0.7, -W * 0.55, H + 1.1), 4);                                                         // aerial
    this._mesh(kit, this.turret);
    this.hatch = this._mesh(new Kit().post(0.27, 0.27, 0.05, this._shade(1.05), at(0.27), 12), this.turret);
    this.hatch.position.set(cx - 0.27, cy, H + 0.2);
    const out = armour.turret.side * PLATE - sy / 2 + 0.01;
    this._number(this.turret, Math.min(1, L * 0.85), at(-L * 0.1, W + out, 0, t.side), at(-L * 0.1, -W - out, 0, -t.side));
  }

  /** A gun on a fixed mount: a carriage on the ground and a shield its crew works behind. */
  _mount() {
    const [L, W, H] = this.half, kit = new Kit(), t = this.spec.turret, [TL, TW, TH] = this.turretHalf;
    for (const s of [1, -1]) {
      kit.box(2.3, 0.16, 0.16, this._shade(0.9), at(-L * 0.75, s * 0.75, -H + 0.12, 0, 0, s * -0.35));
      kit.box(0.12, 0.5, 0.4, STEEL, at(-L * 1.55, s * 1.15, -H + 0.12));
      kit.add(new THREE.CylinderGeometry(0.42, 0.42, 0.16, 14), RUBBER, at(0.1, s * (W + 0.1), -H + 0.42));
      kit.add(new THREE.CylinderGeometry(0.26, 0.26, 0.2, 10), this._shade(0.95), at(0.1, s * (W + 0.1), -H + 0.42));
    }
    kit.box(0.7, 1.7, 0.3, this._shade(0.8), at(0, 0, -H + 0.35));
    kit.box(0.6, 0.45, 0.3, WOOD, at(-L * 0.75, W * 0.62, -H + 0.16));                // ammunition
    const bag = new THREE.Matrix4().makeScale(0.55, 1, 0.42);
    for (let i = 0; i < 18; i++) {                                                    // sandbags, two rows
      const k = i % 2, a = ((i >> 1) / 8 - 0.5) * 2.1 + k * 0.1;
      kit.add(new THREE.SphereGeometry(0.34, 7, 5), k ? '#a08c62' : '#8f7c55', at(2.05 * Math.cos(a), 2.05 * Math.sin(a), -H + 0.14 + k * 0.22, 0, 0, a).multiply(bag));
    }
    this._mesh(kit, this.root);
    const top = new Kit(), lean = t.slope.front, thick = Math.max(0.02, this.spec.armour.turret.front * PLATE), tall = 2 * TH / Math.cos(lean);
    const face = (z) => TL - (z + TH) * Math.tan(lean);
    for (const s of [1, -1]) {
      top.box(thick, TW * 0.72, tall, this.paint, at(face(0), s * TW * 0.53, 0, 0, -lean));
      top.box(thick, TW * 0.4, tall * 0.85, this._shade(0.93), at(face(0) - 0.12, s * TW * 1.03, -0.03, 0, -lean, s * 0.7));
    }
    top.box(thick, TW * 0.4, tall * 0.3, this.paint, at(face(TH * 0.72), 0, TH * 0.72, 0, -lean));
    top.box(0.9, 0.3, 0.3, STEEL, at(0.35, 0, -0.18));
    top.box(0.4, 0.5, 0.45, this._shade(0.85), at(0.1, 0, -0.45));
    this._mesh(top, this.turret);
    this.enginePlace = [-0.6, 0.4, 0.3];
    for (const seat of Object.keys(t.inside)) {
      if (seat === 'breech' || seat === 'ring') continue;
      const m = new THREE.Mesh(soldierGeometry(this.cloth), this.material);
      m.castShadow = true; m.scale.setScalar(0.82); m.position.z = -this.turretAt[2] - H;
      this.turret.add(m); this.crew.set(seat, m);
    }
    this._number(this.turret, 0.7, at(face(0.1) + thick, -TW * 0.55, 0.1, 0, -lean, -Math.PI / 2));
  }

  _gun() {
    const { gun, turret } = this.spec, c = gun.calibre / 1000, kit = new Kit(), n = gun.length;
    const r = Math.max(0.035, c * 0.95), inside = turret.open ? 0.9 : 0.25, paint = this._shade(0.85);
    kit.rod(r * 1.7, r * 1.45, n * 0.32 + inside, paint, at(n * 0.16 - inside / 2), 12);
    kit.rod(r * 1.25, r * 0.95, n * 0.7, paint, at(n * 0.65), 12);
    kit.rod(c * 0.5, c * 0.5, 0.02, '#050505', at(n + 0.005), 8);
    if (gun.pen >= 90) for (const x of [0.06, 0.24]) kit.rod(r * 1.6, r * 1.6, 0.11, this._shade(0.7), at(n - x - c), 12);   // a muzzle brake
    if (turret.open) kit.box(0.3, 0.22, 0.26, STEEL, at(-0.95));
    this._mesh(kit, this.barrel);
    if (!turret.open) this._mesh(new Kit().rod(r * 3.2, r * 2.1, 0.34, this._shade(0.98), at(0.1), 14), this.gun);
  }

  /** Move a point on a hit box in on to the plate as drawn. `p` is in that box's own frame. */
  _toPlate(box, face, [x, y, z]) {
    const part = this.spec[box], [L, W, H] = box === 'hull' ? this.half : this.turretHalf, s = part.slope, mm = this.spec.armour[box];
    if (box === 'hull' && this.car) return this._toCarPlate(face, [x, y, z]);
    if (this.spec.hull.fixed) return box === 'turret' && face === 'front' ? [L - (z + H) * Math.tan(s.front) + 0.03, y, z] : [x, y, z];
    const from = box === 'hull' ? -H + 2 * H * NOSE : -H, up = Math.max(0, z - from);
    const thick = (plate, slope) => Math.max(0.02, plate * PLATE) / Math.cos(slope);    // level, through a sloped plate
    if (face === 'front') return [z < from ? L - (from - z) * 0.8 : L - up * Math.tan(s.front) + thick(mm.front, s.front), y, z];
    if (face === 'rear') return [-L + up * Math.tan(s.rear), y, z];
    if (face === 'left') return [x, W - up * Math.tan(s.side) + thick(mm.side, s.side), z];
    if (face === 'right') return [x, -W + up * Math.tan(s.side) - thick(mm.side, s.side), z];
    return [x, y, z];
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
    const flat = { front: [1, 0, slope.front], rear: [-1, 0, slope.rear], left: [0, 1, slope.side], right: [0, -1, slope.side], top: [0, 0, Math.PI / 2], bottom: [0, 0, -Math.PI / 2] }[hit.face];
    if (!flat) return;
    const [, , , tilt = flat[2], yaw = 0] = q;       // a car's body says how its plate lies there
    const normal = new THREE.Vector3(flat[0] * Math.cos(tilt), flat[1] * Math.cos(tilt), Math.sin(tilt));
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
      if (Math.abs(pose.left - this.rolled[0]) + Math.abs(pose.right - this.rolled[1]) > 0.002) this._roll(pose.left, pose.right);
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
    for (const [seat, m] of this.crew) {
      const lost = state.crew[seat] === 'lost', box = this.spec.turret.inside[seat], [TL, TW] = this.turretHalf;
      m.visible = !flown && (lost || state.status === 'fighting');   // nobody is left when the mount goes up
      const base = (m.userData.base ||= m.scale.x), low = ducking && !lost ? 0.6 : 1;        // a crew that ducks crouches behind the shield or the wall
      m.scale.set(base, base, base * low);
      if (!this.spec.hull.fixed) {      // in an open turret: a lost man slumps down against the wall
        m.position.set(box[0] * TL - (lost ? 0.15 : 0), box[1] * TW, this.turretHalf[2] - (lost ? 1.45 : 1.1));
        m.rotation.set(0, lost ? -0.5 : state.crew[seat] === 'hurt' ? 0.3 : 0.05, 0);
        continue;
      }
      m.position.x = box[0] * TL - (lost ? 0.75 : 0.1); m.position.y = box[1] * TW * (lost ? 1.35 : 1);
      m.rotation.set(0, lost ? -1.45 : state.crew[seat] === 'hurt' ? 0.35 : 0.12, lost ? noise(seat.length, this.unit.id.charCodeAt(1)) * 2 - 1 : 0);
    }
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
}
