// What is left of a machine. What happened to it is read from its state in the
// files (`lookAt`), and each look is the machine's own shape with some parts moved
// or gone and a few added: one mesh for another, made the first time it is seen.
// Hull axes, as in machines.js. Every function takes the Machine3D it changes.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { round } from './crew.js';
import { noise } from './replay.js';

const BLACK = '#0b0a09', CHAR = '#1d1a17', BRASS = '#b08a3c', RUSTY = '#4f3524';
export const BURNT = 0.75;              // how far a fire has come when what it leaves is a burnt-out wreck
const GONE = null;

/** Seconds a machine has burned by t, in all its fires. */
export function burntFor(unit, state, t) {
  if (!unit.fires || !unit.fires.length) return state.fire === null || state.fire === undefined ? 0 : Math.max(0, t - state.fire);
  let sum = 0;
  for (const f of unit.fires) if (t > f.t) sum += Math.min(t, f.end ?? Infinity) - f.t;
  return sum;
}

const blownUp = (state) => state.status === 'destroyed' || state.turretOff;

/** How far the fire has come, 0 to 1. A blown-up machine is black within a few seconds. */
export function burnAt(unit, state, t) {
  const slow = 1 - Math.exp(-burntFor(unit, state, t) / 22);
  return blownUp(state) ? Math.max(slow, 0.62 + 0.38 * Math.min(1, Math.max(0, t - state.since) / 4)) : slow;
}

/** What a machine looks like: 'whole' while it fights; 'left' by its crew, but sound; 'knocked' out; 'burnt' out; 'blown' up. */
export function lookAt(state, burn) {
  if (blownUp(state)) return 'blown';
  if (state.status !== 'abandoned') return 'whole';
  if (burn > BURNT) return 'burnt';
  const crew = Object.values(state.crew);
  return Object.values(state.parts).includes('out') || (crew.length > 0 && crew.every((s) => s === 'lost')) ? 'knocked' : 'left';
}

/** A number of the machine's own, and the side of it that came off worse. */
function lot(m) {
  const id = String(m.unit.id), seed = 17 + (id.charCodeAt(0) || 0) * 31 + (parseInt(id.slice(1), 10) || 0) * 7;
  return { seed, side: noise(seed, 1) < 0.5 ? 1 : -1 };
}

const turnAbout = (x, y, z, rx, ry, rz) => at(x, y, z, rx, ry, rz).multiply(at(-x, -y, -z));

/** A shape with its parts moved by `move(part)`: a matrix, GONE, or nothing. `drop(z, up)` leaves out single triangles
 * of the part called 'body', by their height and how far they face up. `extra` is a Kit of what is added. */
function changed(geometry, move, extra, drop = null) {
  const from = geometry.attributes, kept = [], parts = geometry.userData.parts, z = from.position, n0 = from.normal;
  for (const p of [{ name: '', from: 0, to: parts.length ? parts[0].from : z.count }, ...parts]) {
    const m = move(p);
    if (m === GONE) continue;
    for (let i = p.from; i < p.to; i += 3) {
      if (drop && p.name === 'body' && drop(Math.min(z.getZ(i), z.getZ(i + 1), z.getZ(i + 2)), n0.getZ(i))) continue;
      kept.push([i, m]);
    }
  }
  const more = extra.geometry(from.grime.getY(0) * 3).attributes, g = new THREE.BufferGeometry();
  for (const name of Object.keys(from)) {
    const a = from[name], size = a.itemSize, array = new a.array.constructor((kept.length * 3 + more.position.count) * size);
    kept.forEach(([i], k) => array.set(a.array.subarray(i * size, (i + 3) * size), k * 3 * size));
    array.set(more[name].array, kept.length * 3 * size);
    g.setAttribute(name, new THREE.BufferAttribute(array, size, a.normalized));
  }
  const v = new THREE.Vector3(), n3 = new THREE.Matrix3(), { position, normal } = g.attributes;
  kept.forEach(([, m], k) => {
    if (!m) return;
    n3.getNormalMatrix(m);
    for (let i = k * 3; i < k * 3 + 3; i++) {
      v.fromBufferAttribute(position, i).applyMatrix4(m); position.setXYZ(i, v.x, v.y, v.z);
      v.fromBufferAttribute(normal, i).applyMatrix3(n3).normalize(); normal.setXYZ(i, v.x, v.y, v.z);
    }
  });
  return g;
}

function triangles(kit, points, color) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(points.flat(), 3));
  g.computeVertexNormals();
  kit.add(g, color);
}

/** Torn metal along a line of points: from each one to the next a tooth, its tip where `out` says. */
function torn(kit, line, out, color) {
  for (let i = 0; i + 1 < line.length; i++) {
    const p = line[i], q = line[i + 1], tip = out(i, [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]);
    triangles(kit, [p, q, tip], color); triangles(kit, [q, p, tip], BLACK);
  }
}

/** From (cx, 0), how far a roof goes in the direction `a`. */
function reach(outline, cx, a) {
  const c = Math.cos(a), s = Math.sin(a);
  let best = Infinity;
  outline.forEach(([x0, y0], i) => {
    const [x1, y1] = outline[(i + 1) % outline.length], ex = x1 - x0, ey = y1 - y0, d = c * ey - s * ex;
    if (Math.abs(d) < 1e-9) return;
    const t = ((x0 - cx) * ey - y0 * ex) / d, u = ((x0 - cx) * s - y0 * c) / d;
    if (t > 0 && u >= -1e-6 && u <= 1 + 1e-6) best = Math.min(best, t);
  });
  return best;
}

/** How wide the hole is that a thrown turret leaves in this hull's roof. */
export function holeOf(m) {
  if (m.hole) return m.hole;
  let least = Infinity;
  for (let i = 0; i < 72; i++) least = Math.min(least, reach(m.roof.outline, m.spec.turret.x, i * Math.PI / 36));
  m.hole = Math.min(m.turretHalf[1] * 0.86, least * 0.9);
  return m.hole;
}

/** The roof with the ring open in it, the dark inside, and the metal torn up round it. */
function openRing(m, kit, seed) {
  const { outline, z, floor } = m.roof, cx = m.spec.turret.x, r = holeOf(m), n = 28, full = 2 * Math.PI, paint = m._shade(0.9);
  const turns = Array.from({ length: n }, (_, i) => i * full / n).concat(outline.map(([x, y]) => (Math.atan2(y, x - cx) + full) % full)).sort((a, b) => a - b);
  const roof = [], wall = [];
  turns.forEach((a, i) => {
    const b = i + 1 < turns.length ? turns[i + 1] : turns[0] + full;
    if (b - a < 1e-6) return;
    const on = (t, d, h) => [cx + d * Math.cos(t), d * Math.sin(t), h], ra = reach(outline, cx, a), rb = reach(outline, cx, b);
    roof.push(on(a, r, z), on(a, ra, z), on(b, rb, z), on(a, r, z), on(b, rb, z), on(b, r, z));
    wall.push(on(a, r, z), on(b, r, z), on(b, r, floor), on(a, r, z), on(b, r, floor), on(a, r, floor));
  });
  triangles(kit, roof, paint); triangles(kit, wall, BLACK);
  kit.post(r, r, 0.01, BLACK, at(cx, 0, floor), n);
  for (let i = 0; i < 6; i++) {             // what is left inside
    const a = noise(seed, i + 40) * full, d = r * 0.6 * noise(seed, i + 50);
    kit.box(0.16 + 0.3 * noise(seed, i + 60), 0.1, 0.12, i % 2 ? CHAR : RUSTY, at(cx + d * Math.cos(a), d * Math.sin(a), floor + 0.08, noise(seed, i) * 0.8, noise(seed, i + 9) * 0.8, a));
  }
  kit.add(new THREE.TorusGeometry(r, 0.035, 5, 24), CHAR, at(cx, 0, z + 0.02, 0.03, 0.04));             // the ring, buckled
  const line = Array.from({ length: 15 }, (_, i) => { const a = i * full / 14 + noise(seed, i % 14) * 0.25; return [cx + r * Math.cos(a), r * Math.sin(a), z]; });
  torn(kit, line, (i, [x, y]) => { const k = noise(seed, i + 70), o = 1.02 + k * 0.22; return [cx + (x - cx) * o, y * o, z + 0.05 + k * k * 0.34]; }, '#6e4a33');
}

/** An open hatch: the lid thrown back on its hinge, and the dark under it. */
const lidOpen = ({ hinge: [x, y, z], turn = [0, -1.95, 0] }) => turnAbout(x, y, z, ...turn);
function dark(kit, { info }) {
  const [x, y, z, r, wide] = info.hole;
  if (wide) kit.box(r * 2, wide * 2, 0.012, BLACK, at(x, y, z));
  else kit.post(r, r, 0.012, BLACK, at(x, y, z), 12);
}

/** Moves parts as `move` says, and keeps it for the marks on them, under the names `partUnder` gives. */
const noted = (out, on, move) => (p) => {
  const to = move(p);
  if (to === GONE) out.hidden.add(on + p.from); else if (to) out.moves[on + p.from] = to;
  return to;
};

/** The part of the hull or of the turret that a mark at `spot`, facing `normal`, lies on: a name for `wreckOf`, or null for the body itself. */
export function partUnder(m, spot, normal, onTurret) {
  const g = m.looks.get('whole')[onTurret ? 'top' : 'body'], from = spot.clone().addScaledVector(normal, 0.3);
  let best = 0.1, index = -1;
  for (const hit of new THREE.Raycaster(from, normal.clone().negate(), 0, 0.5).intersectObject(new THREE.Mesh(g), false)) {
    const far = Math.abs(hit.distance - 0.3);
    if (far < best) { best = far; index = hit.faceIndex * 3; }
  }
  const part = index < 0 ? null : g.userData.parts.find((p) => index >= p.from && index < p.to);
  return part && part.name && part.name !== 'body' ? (onTurret ? 'top' : 'body') + part.from : null;
}

/** The hull of a tank or a car. */
function hullOf(m, look, seed, side, out) {
  const g = m.looks.get('whole').body, kit = new Kit(), hard = look === 'burnt' || look === 'blown', blown = look === 'blown', { z, edge, from, to } = m.roof;
  for (const p of g.userData.parts) if (p.name === 'lid') dark(kit, p);
  if (blown) {
    openRing(m, kit, seed);
    // The upper edges of the sides, torn outwards beside the ring.
    const x0 = m.spec.turret.x - m.turretHalf[0] * 1.1, step = m.turretHalf[0] * 2.2 / 7;
    for (const s of [1, -1]) {
      const line = Array.from({ length: 8 }, (_, i) => [x0 + i * step, s * (edge - 0.005), z - 0.01]).filter(([x]) => x > from && x < to);
      torn(kit, line, (i, [x, y]) => { const k = noise(seed, i + (s > 0 ? 90 : 120)); return [x + (k - 0.5) * 0.12, y + s * (0.04 + 0.12 * k), z + 0.03 + 0.2 * k * k]; }, m._shade(1));
    }
  }
  return changed(g, noted(out, 'body', hullMove(look, seed, side)), kit, blown ? (low, up) => up > 0.99 && low > z - 1e-3 : null);
}

/** How the parts that hulls have are moved, or gone, in a look. */
function hullMove(look, seed, side) {
  const hard = look === 'burnt' || look === 'blown', blown = look === 'blown';
  return ({ name, info, from: first }) => {
    const k = noise(seed, first % 997);
    if (name === 'lid') return blown && k < 0.5 ? GONE : lidOpen(info);
    if (name === 'ring' || name === 'gear') return blown ? GONE : undefined;          // gear: grilles and fans, blown off the engine deck
    if (name === 'cloth') return hard ? GONE : undefined;
    if (name === 'lamp') return blown || (look === 'knocked' && k < 0.5) ? GONE : undefined;
    if (name === 'stow') return blown && info.side === side ? GONE : undefined;
    if (name === 'guard' && hard) {          // track guards: bent, and some torn away
      if (blown && info.side === side && k < 0.75) return GONE;
      return turnAbout(info.x - info.end * info.half, info.y, info.z, info.side * (k - 0.4) * 0.16, info.end * (blown ? -0.32 : 0.1) * (0.4 + k), 0);
    }
    if (name === 'skirt' && look !== 'left') {
      return k < (blown ? 0.5 : 0.18) ? GONE : turnAbout(0, info.y, info.top, info.side * (blown ? 0.55 : 0.16) * noise(seed, first % 991), 0, 0);
    }
    return undefined;
  };
}

/** A gun in a casemate. Blown up, nothing is thrown off: the box itself is torn open, its walls burst outwards or its
 * roof standing open in two halves, and what was inside is black. */
function casemateOf(m, look, seed, side, out) {
  const g = m.looks.get('whole').body, kit = new Kit(), blown = look === 'blown', { roof, pen } = m.casemate, hinges = {};
  for (const p of g.userData.parts) if (p.name === 'lid' && !(blown && p.info.roof)) dark(kit, p);
  if (blown) {
    const { outline, floor } = pen;
    // What burned out inside, seen through the burst walls or down through the open roof.
    kit.add(loft([floor, floor + 0.012].map((h) => outline.map(([x, y]) => [x, y, h]))), BLACK);
    for (let i = 0; i < 9; i++) {
      const [x, y] = outline[i % outline.length], k = 0.2 + 0.6 * noise(seed, i + 30);
      kit.box(0.2 + 0.45 * noise(seed, i + 60), 0.11, 0.12, i % 2 ? CHAR : RUSTY, at(x * k, y * k, floor + 0.09, noise(seed, i) * 0.8, noise(seed, i + 9) * 0.8, i * 2.3));
    }
  }
  if (blown && roof) {
    const { z, halves, rim } = roof, inward = [], edge = m._shade(0.9);
    rim.forEach(([x, y], i) => { const [x1, y1] = rim[(i + 1) % rim.length]; inward.push([x, y, z], [x1, y1, pen.floor], [x1, y1, z], [x, y, z], [x, y, pen.floor], [x1, y1, pen.floor]); });
    triangles(kit, inward, BLACK);          // the walls, from within
    for (const { side: s, angle, outline } of halves) {
      const hinge = hinges[s] = turnAbout(0, s * Math.max(...outline.map(([, y]) => Math.abs(y))), z, -s * angle, 0, 0);
      const sheet = (from, to, color) => kit.add(loft([from, to].map((h) => outline.map(([x, y]) => [x, y, h]))), color, hinge);
      sheet(z, z + 0.04, edge); sheet(z - 0.012, z - 0.001, CHAR);          // the plate, and its sooted underside
      const on = (x, y, h) => new THREE.Vector3(x, y, h).applyMatrix4(hinge).toArray(), x0 = outline[0][0];
      const line = Array.from({ length: 8 }, (_, i) => on(x0 + 0.1 + i * 0.33, s * 0.02, z + 0.02));
      torn(kit, line, (i) => on(x0 + 0.27 + i * 0.33, -s * (0.06 + 0.16 * noise(seed, i + 7)), z + 0.03), edge);
    }
  }
  const move = hullMove(look, seed, side);
  return changed(g, noted(out, 'body', (part) => {
    const { name, info } = part;
    if (!blown) return move(part);
    if (info && info.roof) return name === 'aerial' ? GONE : hinges[info.roof];          // what stood on the roof goes with its half
    if (info && info.burst) {
      const { at: [x, y, z], axis, angle, to = info.burst.at, yaw = 0 } = info.burst;          // `to`: where one that is torn off lies
      return new THREE.Matrix4().makeTranslation(...to).multiply(new THREE.Matrix4().makeRotationZ(yaw))
        .multiply(new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(...axis).normalize(), angle))
        .multiply(new THREE.Matrix4().makeTranslation(-x, -y, -z));
    }
    if (name === 'inner' || name === 'aerial') return GONE;
    return move(part);
  }), kit, blown && roof ? (low, up) => up > 0.99 && low > roof.z - 1e-3 : null);
}

function turretOf(m, look, out) {
  const g = m.looks.get('whole').top, kit = new Kit(), hard = look === 'burnt' || look === 'blown', [, W, H] = m.turretHalf;
  for (const p of g.userData.parts) if (p.info && p.info.hole) dark(kit, p);
  if (look === 'blown') {                    // it lies on its roof: its open underside is what one sees
    kit.post(W * 0.74, W * 0.74, 0.02, BLACK, at(0, 0, -H - 0.045), 18);
    kit.add(new THREE.TorusGeometry(W * 0.78, 0.04, 5, 20), CHAR, at(0, 0, -H - 0.05, 0.03));
    for (let i = 0; i < 4; i++) kit.box(0.3, 0.12, 0.14, i % 2 ? CHAR : RUSTY, at(W * 0.4 * Math.cos(i * 1.7), W * 0.4 * Math.sin(i * 1.7), -H - 0.08, 0.3, 0.2, i));
  }
  return changed(g, noted(out, 'top', ({ name, info }) => (name === 'lid' ? lidOpen(info) : hard && (name === 'cloth' || name === 'aerial') ? GONE : undefined)), kit);
}

/** What moves on a lost field gun, by part. A light one has lost a wheel and leans on that axle end. */
function gunMoves(m, look, seed, side) {
  if (look === 'left') return {};
  const [, W, H] = m.half, [, TW, TH] = m.turretHalf, blown = look === 'blown', x = m.shieldAt;
  const lean = m.heavy ? turnAbout(0, 0, -H, 0.03 * side, 0.05, 0) : turnAbout(0, -side * (W + 0.1), -H, -side * 0.17, 0, 0);
  const moves = { lean, block: lean, trail: lean, [`wheel${-side}`]: lean, [`tyre${-side}`]: lean };
  if (!m.heavy) moves[`wheel${side}`] = moves[`tyre${side}`] = at(0.45 + 0.5 * noise(seed, 3), side * (W + 0.75), -H + 0.13, Math.PI / 2 - side * 0.1).multiply(at(-0.1, -side * (W + 0.1), -m.hub));
  if (look !== 'knocked') moves.tyre1 = moves['tyre-1'] = moves.ammo = GONE;          // rubber and wood burn
  else moves.ammo = turnAbout(-1.18, -0.4, -H + 0.12, 1.5, 0, 0.5);
  // The shield: one half beaten in, the other sprung.
  moves[`shield${side}`] = turnAbout(x, side * TW * 0.17, -TH, side * 0.12, -0.16, side * (blown ? 0.62 : 0.5));
  moves[`shield${-side}`] = turnAbout(x, -side * TW * 0.17, -TH, 0, blown ? -0.3 : 0.07, -side * (blown ? 0.4 : 0.1));
  return moves;
}

function mountOf(m, look, seed, moves) {
  const kit = new Kit(), H = m.half[2], blown = look === 'blown', c = m.spec.gun.calibre;
  if (look !== 'left') {                     // rounds and empty cases thrown about behind it
    const one = new Kit(), thick = Math.max(0.022, c * 0.00062);
    round(one, c, at());
    const shell = one.geometry();
    for (let i = 0; i < (blown ? 5 : 9); i++) {
      const a = 2.1 + noise(seed, i + 20) * 2.4, d = 0.95 + noise(seed, i + 30) * 1.15, place = at(d * Math.cos(a) - 0.25, d * Math.sin(a), -H + thick * 1.1, 0, 0, noise(seed, i + 40) * 6.28);
      if (i % 3) kit.merge(shell, place); else kit.rod(thick, thick, thick * 9, BRASS, place, 8);
    }
  }
  if (blown) {                               // the box of rounds went up: a black pit, splinters, and the bags blown aside
    kit.post(0.62, 0.5, 0.02, BLACK, at(-1.18, -0.4, -H + 0.012), 14);
    for (let i = 0; i < 7; i++) kit.box(0.1 + 0.3 * noise(seed, i), 0.05, 0.03, i % 2 ? CHAR : RUSTY, at(-1.18 + (noise(seed, i + 5) - 0.5) * 2, -0.4 + (noise(seed, i + 6) - 0.5) * 2, -H + 0.03, 0, 0, i));
    kit.post(0.3, 0.3, 0.02, BLACK, at(0.2, 0, H + 0.02).premultiply(moves.lean), 14);
  }
  return changed(m.looks.get('whole').body, ({ name, info }) => {
    if (name !== 'bag' || !blown) return moves[name];
    const k = noise(seed, info.i + 11), o = 0.5 * k * k;
    return k < 0.2 ? GONE : at(info.x * o, info.y * o, info.i % 2 ? -0.2 : 0);
  }, kit);
}

/** Everything a look needs: the shapes, where a mark or a number on a moved part goes, and what is hidden. Made once. */
export function wreckOf(m, look) {
  if (m.looks.has(look)) return m.looks.get(look);
  const { seed, side } = lot(m), out = { moves: {}, hidden: new Set() };
  if (look === 'whole') Object.assign(out, { body: m.body.geometry, top: m.top.geometry });
  else if (m.spec.hull.fixed) {
    out.moves = gunMoves(m, look, seed, side);
    out.body = mountOf(m, look, seed, out.moves);
    out.top = changed(m.looks.get('whole').top, ({ name }) => out.moves[name], new Kit());
  } else if (m.casemate) {
    out.body = casemateOf(m, look, seed, side, out); out.top = m.looks.get('whole').top;
    if (look === 'blown') out.hidden.add('hole').add(`stow${side}`);
  } else {
    out.body = hullOf(m, look, seed, side, out); out.top = turretOf(m, look, out);
    if (look === 'blown') out.hidden.add('hole').add(`stow${side}`);
  }
  m.looks.set(look, out);
  return out;
}

/** How far down the gun of a knocked-out machine falls, its turret turned by `yaw`: until the barrel lies on the edge of the roof. */
export function fallOf(m, yaw) {
  if (m.casemate) return m.casemate.droop;          // until the barrel lies low over the nose
  if (m.spec.hull.fixed) return Math.min(0.16, -(m.spec.turret.elevation?.[0] ?? -0.1));
  const { outline, z } = m.roof, high = m.turretAt[2] + m.gun.position.z - z - 0.13 - (Math.cos(yaw) < 0 ? 0.16 : 0);       // behind it is the raised engine deck
  const edge = reach(outline, m.spec.turret.x, yaw) - m.gun.position.x;
  return Math.min(0.3, Math.max(0.06, edge > 0.05 ? Math.atan(high / edge) : 0.3));
}

/** How a knocked-out tank or car heels over: [roll, pitch, how much lower it stands]. To the side of a lost track or wheel, else of its own number. */
export function heelOf(m, parts) {
  const { seed, side } = lot(m), lost = Object.keys(parts).find((p) => parts[p] === 'out' && /^(track|wheel)_/.test(p));
  const to = lost ? (/^(track|wheel)_l/.test(lost) ? 1 : -1) : side;
  return [-0.055 * to, (noise(seed, 5) - 0.5) * 0.05, 0.05];
}

/** Which tyres of a knocked-out car are flat: all beside a lost wheel, else one or two. */
export function flatTyres(m, parts) {
  const { seed } = lot(m), first = Math.floor(noise(seed, 2) * m.tyres.length);
  return m.tyres.map((t, i) => i === first || noise(seed, i + 8) < 0.3 || m.tyres.some((o) => o.side === t.side && parts[o.part] === 'out'));
}
