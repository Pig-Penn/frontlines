// The planes of the game, all of the first faction: a fighter, a ground attack plane and a scout. A battle shows them by aircraft.js.
// Their shared parts are here too, for the planes that are drawn but not in the game: planes1.js, planes2.js, listed in hangar.js.
//
//   const p = new Plane3D(kind, color, { id = 'a1', version, empty });   scene.add(p.root);   p.update(pose, state);
//
// Metres; x forward, y left, z up. The origin is where a plane balances, on the line of its propeller. `size.up` is how high
// that is when it stands on its wheels, or for the fighter, whose wheels are folded away, when it lies on its belly.
//
// `pose`, all but pos and rot may be left out:
//   pos [x, y, z], rot [w, x, y, z]   as for a machine
//   prop      how far the propeller has turned, radians;   spin   0 stopped to 1 at full speed, when the blades are a blur
//   aileron   -1 to 1, 1 rolls it to the right;   elevator   -1 to 1, 1 lifts the nose;   rudder   -1 to 1, 1 turns the nose left
//   flaps     0 up to 1 down;   ramp   0 shut to 1 down on the ground, of a kind that has one;   rear, rearUp   the machine guns that look back, all together, radians from straight behind, left and up
// `state`, all of which may be left out; the same state always looks the same, so time may run back:
//   stores    how many bombs or rockets it still has (they go in the order of `stores`), or a list of true and false
//   holes     0 to 1, how shot about it is;   tips   the wing tips it has lost: '', 'left', 'right' or 'both'
//   bent      true: the propeller has hit the ground;   burn   0 to 1, how far it has burnt
//   crew      false: nobody is in it any more;   wear   0 to 1
//
// For the rules and for smoke: `p.at(name)` is a named point in the world: 'engine', 'tank left', 'tank right', 'tail',
// 'tip left', 'tip right', 'muzzle 1' ..., 'rear muzzle', 'store 1' ...; `p.size.points` has them in the plane's own axes.
// `stores` of a plane are { mesh, kind, at }; storeMesh(kind) is a bomb or rocket by itself, for one that falls, its nose along +x.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { crewGeometry } from './crew.js';
import { noise } from './replay.js';
import { DARK, RUBBER, STEEL } from './tanks.js';
import { GLASS, RUST, SOOTY, pipe, seat, slab } from './coachwork.js';
import { GUN, HULL, grime, weatheredMaterial } from './weather.js';
import { Drawn3D } from './drawn.js';
import { between, canopy, foil, hinged, holesIn, hoop, painted, skin, tub } from './skin.js';

/** What there is: metres; `width` is the span. `seats` as in SIZES of vehicles.js, z of the floor; one with `in` turns with the turret of that name (turrets2.js), and of one with `above` only what is higher than that is drawn. */
export const PLANES = {
  fighter: {
    name: 'Fighter', versions: ['standard'], length: 9.0, width: 10.5, height: 2.79, up: 0.91,
    prop: { x: 2.62, r: 1.45, blades: 3 }, seats: [{ who: 'pilot', x: -0.62, y: 0, z: -0.31, pose: 'drive', dress: 'tanker' }],
    points: { engine: [1.5, 0, 0.5], 'tank left': [0, 1.2, -0.3], 'tank right': [0, -1.2, -0.3], tail: [-5.4, 0, 0.3], 'tip left': [-0.2, 3.95, -0.1], 'tip right': [-0.2, -3.95, -0.1] },
  },
  attack_plane: {
    name: 'Ground attack plane', versions: ['bombs', 'rockets'], length: 11.5, width: 14.0, height: 3.16, up: 1.74,
    prop: { x: 3.55, r: 1.5, blades: 3 }, seats: [{ who: 'pilot', x: 0.5, y: 0, z: -0.24, pose: 'drive', dress: 'tanker' }, { who: 'gunner', x: -1.3, y: 0, z: -0.24, pose: 'drive', dress: 'tanker', turn: Math.PI }],
    points: { engine: [2.3, 0, 0.55], 'tank left': [-0.2, 1.7, -0.35], 'tank right': [-0.2, -1.7, -0.35], tail: [-7.0, 0, 0.4], 'tip left': [-0.5, 5.3, -0.1], 'tip right': [-0.5, -5.3, -0.1] },
  },
  scout_plane: {
    name: 'Scout plane', versions: ['standard'], length: 8.5, width: 13.0, height: 3.63, up: 1.98,
    prop: { x: 2.4, r: 1.15, blades: 2 }, seats: [{ who: 'pilot', x: 0.42, y: 0, z: -0.42, pose: 'drive', dress: 'tanker' }, { who: 'observer', x: -0.82, y: 0, z: -0.42, pose: 'peer', dress: 'tank commander', turn: 0.35 }],
    points: { engine: [1.9, 0, 0.3], 'tank left': [0, 1.2, 1.2], 'tank right': [0, -1.2, 1.2], tail: [-5.4, 0, 0.3], 'tip left': [-0.2, 4.9, 1.35], 'tip right': [-0.2, -4.9, 1.35] },
  },
};

export const INSIDE = '#3f4237', BARE = '#8d8c84';
const RAD = Math.PI / 180, SIDES = [['left', 1], ['right', -1]];
const lerp = (a, b, k) => a + (b - a) * k, clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);

// ---- parts they share -----------------------------------------------------------------

/** Paint above, a pale shade of it below, and the bright colour of the side for its bands. */
export function coats(m) {
  const pale = m.paint.clone().lerp(new THREE.Color('#a9b3b0'), 0.62), mark = new THREE.Color(m.side).lerp(new THREE.Color('#d8cfae'), 0.12);
  return { pale, mark, coat: (k = 1) => { const top = m._shade(k); return (n) => (n[2] < -0.42 ? pale : top); } };
}

/** A pair of wings. `inner` and `outer` are the wing at y = 0 and at its end (as `foil` takes them, for the left); outwards of `bend` it climbs by `rise` for each metre.
 * `flap` and `aileron` say from where to where they go, `cut` where the tip breaks off. */
export function wings(m, kit, { inner, outer, bend = 0, rise = 0, drop = 0, flap, aileron, cut, hinge = 0.75, round = false, ribs = 0 }) {
  const { coat, pale, mark } = coats(m), half = outer.at[1];
  m.tips ||= { left: [], right: [] };
  for (const [name, s] of SIDES) {
    const spot = (y) => { const f = between(inner, outer, y / half); return { ...f, at: [f.at[0], s * y, inner.at[2] - drop * Math.min(y, bend) + rise * Math.max(0, y - bend)] }; };
    const along = (y0, y1) => [y0, ...[bend].filter((y) => y > y0 + 0.05 && y < y1 - 0.05), y1];
    const piece = (k, y0, y1, a = 0, b = 1, shade = 1) => painted(k, skin(along(y0, y1).map((y) => foil(spot(y), a, b))), coat(shade));
    const move = (kind, parent, y0, y1) => {
      const edge = (y) => { const f = spot(y); return [f.at[0] - hinge * f.chord, f.at[1], f.at[2] + 0.014 * f.chord]; }, a = edge(y0), b = edge(y1);
      m.surfaces.push({ kind, side: s, ...hinged(m, parent, a, b.map((v, i) => s * (v - a[i])), HULL, (k) => piece(k, y0 + 0.012, y1 - 0.012, hinge + 0.012, 1, 0.95)) });
    };
    const tip = new THREE.Group(), out = new Kit(), mid = Math.min(aileron[1], cut);
    m.frame.add(tip);
    // The wing itself: whole at the root, cut away where flaps and ailerons are.
    piece(kit, 0, flap[0]); piece(kit, flap[0], flap[1], 0, hinge); piece(kit, flap[1], aileron[0]); piece(kit, aileron[0], mid, 0, hinge);
    piece(out, cut, aileron[1], 0, hinge);
    const reach = half - aileron[1], end = round ? [0, 0.3, 0.52, 0.7, 0.84, 0.94, 0.99].map((u) => { const f = spot(aileron[1] + reach * u), k = Math.sqrt(1 - u * u); return { at: [f.at[0] - f.chord * (1 - k) * 0.42, f.at[1], f.at[2]], chord: f.chord * k, thick: f.thick }; }) : [[aileron[1], 1, 1], [half - 0.3, 1, 1], [half - 0.12, 0.95, 0.85], [half - 0.03, 0.82, 0.5], [half, 0.62, 0.12]].map(([y, k, t]) => { const f = spot(y); return { at: [f.at[0] - f.chord * (1 - k) * 0.6, f.at[1], f.at[2]], chord: f.chord * k, thick: f.thick * t / k }; });
    const dipped = (n, q) => (!round || Math.abs(q[1]) < aileron[1] + 0.3 * reach ? coat()(n) : n[2] < -0.42 ? mark.clone().lerp(pale, 0.25) : mark); painted(out, skin(end.map((f) => foil(f)), { crease: 0.9 }), dipped);
    move('flap', m.frame, ...flap); move('aileron', m.frame, aileron[0], mid); move('aileron', tip, cut, aileron[1]);
    // Lines between the sheets, and a band of the side's colour towards the end.
    const seam = (into, y, wide, colorOf, up = 0.0025, to = 1) => { const f = (d) => { const o = spot(y + d); return foil({ ...o, thick: o.thick + 2 * up / o.chord }, 0, to); }; painted(into, skin([f(-wide / 2), f(wide / 2)], { caps: [false, false] }), colorOf); };
    const line = () => m._shade(0.62);
    for (const y of [flap[0], (flap[0] + flap[1]) / 2, flap[1]]) seam(kit, y, 0.014, line, 0.0025, hinge);
    if (ribs) for (let y = flap[0] + ribs / 2; y < aileron[1] - 0.05; y += ribs) if (Math.abs(y - cut) > 0.08) seam(y < cut ? kit : out, y, 0.045, coat(1.08), 0.012, hinge);
    if (!round) seam(out, (cut + aileron[1]) / 2, 0.44, (n) => (n[2] < -0.42 ? mark.clone().lerp(pale, 0.25) : mark), 0.003, hinge - 0.01);
    m._mesh(out, tip, HULL);
    // What is left when the tip has gone: the last rib, the spars, sheet that hangs in rags.
    const rag = new Kit(), rib = spot(cut), on = (u, h) => [rib.at[0] - u * rib.chord, rib.at[1], rib.at[2] + 0.02 * rib.chord + h];
    painted(rag, skin([foil({ ...rib, thick: rib.thick * 0.98 }, 0.004, hinge), foil({ ...rib, at: [rib.at[0], rib.at[1] + s * 0.015, rib.at[2]], thick: rib.thick * 0.9 }, 0.01, hinge)]), () => SOOTY);
    for (const [u, long] of [[0.22, 0.42], [0.62, 0.22]]) rag.box(0.05, long, 0.1, BARE, at(rib.at[0] - u * rib.chord, rib.at[1] + s * long / 2, rib.at[2] + 0.03, 0.12 * s, 0, 0.1));
    for (let i = 0; i < 9; i++) {
      const u = 0.03 + i * 0.079, up = i % 2 ? 1 : -1, h = up * rib.thick * rib.chord * 0.4, end_ = on(u + 0.05, h * 1.2 + 0.1 * (noise(i, 3) - 0.6)); end_[1] += s * (0.12 + 0.3 * noise(i, 5));
      slab(rag, [on(u, h), on(u + 0.1, h), end_], 0.006, i % 3 ? m._shade(0.85) : BARE, [0, 0, up]);
    }
    const torn = m._mesh(rag, m.frame, HULL); torn.visible = false;
    m.tips[name].push({ group: tip, torn });
  }
}

/** A fin or a half of a tail plane, whose rear part moves: `list` has foils from its root to its tip. */
export function tail(m, kit, list, { hinge = 0.58, upright = false, kind, side = 1 }) {
  const { coat, mark } = coats(m), last = list.length - 1, way = side, axis = upright ? 2 : 1;
  painted(kit, skin(list.map((f) => foil(f, 0, hinge, upright))), coat());
  const edge = (f) => [f.at[0] - hinge * f.chord, f.at[1], f.at[2]], a = edge(list[0]), b = edge(list[last]);
  const inset = list.map((f, i) => ({ ...f, at: f.at.map((v, c) => (c === axis && (i === 0 || i === last) ? v + (i ? -1 : 1) * 0.012 * way : v)) }));
  m.surfaces.push({ kind, side, ...hinged(m, m.frame, a, b.map((v, i) => way * (v - a[i])), HULL, (k) => painted(k, skin(inset.map((f) => foil(f, hinge + 0.015, 1, upright))), upright ? () => mark : coat(0.95))) });
}

/** The body: hoops from nose to tail, its sheets told apart by fine lines. `open` [ring from, ring to, first and last point] is the cockpit.
 * What it gives back paints a band round it at x. */
export function body(m, kit, hoops, { open = null, count = 20, lines = [], belly = null } = {}) {
  const crease = 0.7, opens = !open ? [] : Array.isArray(open[0]) ? open : [open];
  const hole = (k, i) => opens.some((o) => i >= o[2] && i < o[3] && k >= o[0] && k < o[1]), under = (i) => belly && i >= belly[0] && i < belly[1], rings = hoops.map((h) => hoop(h, count));
  painted(kit, skin(rings, { crease, skip: (k, i) => hole(k, i) || under(i) }), belly ? () => m._shade(1) : coats(m).coat());
  if (belly) painted(kit, skin(rings, { crease, caps: [false, false], skip: (k, i) => !under(i) }), () => coats(m).pale);
  const cut = (x) => {
    const k = Math.max(1, hoops.findIndex((h) => h[0] <= x)), a = hoops[k - 1], b = hoops[k], u = (x - a[0]) / (b[0] - a[0]), z = lerp(a[1], b[1], u), last = hoop(b, count);
    return hoop(a, count).map((p, i) => { const y = lerp(p[1], last[i][1], u), h = lerp(p[2], last[i][2], u) - z, long = Math.hypot(y, h) || 1, g = 1 + 0.006 / long; return [x, y * g, z + h * g]; });
  };
  const out = (x, i) => opens.some((o) => x < hoops[o[0]][0] && x > hoops[o[1]][0] && i >= o[2] && i < o[3]);
  const band = (x, wide, color) => { painted(kit, skin([cut(x - wide / 2), cut(x + wide / 2)], { caps: [false, false], crease, skip: (k, i) => out(x, i) }), () => color); };
  for (const x of lines) band(x, 0.014, m._shade(0.62));
  return Object.assign(band, { cut, out, xs: hoops.map((h) => h[0]) });
}

let blurs = null, glass = null;
const blurMaterial = () => (blurs ||= new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide }));
const glassMaterial = () => (glass ||= new THREE.MeshStandardMaterial({ color: '#a9bdbd', transparent: true, opacity: 0.24, roughness: 0.12, metalness: 0.1, depthWrite: false, side: THREE.DoubleSide }));

/** What is made of glass in `panes`, as a part of `parent`. */
export function glazed(parent, panes) { if (!panes.pos.length) return; const pane = new THREE.Mesh(panes.geometry(), glassMaterial()); pane.name = 'glass'; parent.add(pane); }

/** The propeller: blades that can be seen when it is still, a blur when it turns, and bent ones. */
export function propeller(m, spinner, place = [m.size.prop.x, 0, 0]) {
  const { r, blades } = m.size.prop, spin = new THREE.Group();
  const draw = (bent) => {
    const kit = new Kit(), stations = [0.12, 0.25, 0.5, 0.75, 0.92, 1], chord = [0.1, 0.17, 0.23, 0.21, 0.16, 0.06], twist = [1.1, 0.95, 0.62, 0.42, 0.33, 0.3];
    for (let b = 0; b < blades; b++) {
      const turn = at(0, 0, 0, b * 2 * Math.PI / blades), rings = stations.map((u, i) => {
        const over = bent ? Math.max(0, u - 0.4) : 0, back = -(over ** 1.6) * r * (0.75 + 0.25 * noise(b, 2)), c = chord[i], w = Math.max(0.012, 0.05 * (1 - u)), cos = Math.cos(twist[i]), sin = Math.sin(twist[i]);
        return [[c / 2, 0], [0, w], [-c / 2, 0], [0, -w]].map(([p, q]) => [p * sin + q * cos + back, p * cos - q * sin, u * r * (1 - 0.18 * over)]);
      });
      kit.add(skin(rings.slice(0, 5), { crease: 1.2 }), '#2a2b28', turn).add(skin(rings.slice(4), { crease: 1.2 }), '#b8953a', turn);
      kit.rod(0.06, 0.06, 0.12, STEEL, turn.clone().multiply(at(0, 0, 0.12 * r, 0, Math.PI / 2)), 8);
    }
    spinner(kit); return m._mesh(kit, spin, HULL);
  };
  spin.position.set(...place); m.frame.add(spin);
  // The blur: a disc whose sheen goes round with the blades.
  const pos = [], col = [], N = 60, R = [0.16, 0.6, 0.93, 1], thin = [0.32, 0.17, 0.16, 0.12], sheen = (i, k) => thin[k] * (0.55 + 0.9 * (0.5 + 0.5 * Math.cos(i / N * 2 * Math.PI * blades)) ** 3);
  for (let k = 0; k < 3; k++) for (let i = 0; i < N; i++) for (const [a, b] of [[i, k], [i + 1, k], [i + 1, k + 1], [i, k], [i + 1, k + 1], [i, k + 1]]) {
    const w = a / N * 2 * Math.PI; pos.push(0, R[b] * r * Math.cos(w), R[b] * r * Math.sin(w)); col.push(...(k === 2 ? [0.5, 0.36, 0.09] : [0.045, 0.045, 0.04]), sheen(a, b) * (k === 2 ? 1.6 : 1));
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 4));
  const blur = new THREE.Mesh(g, blurMaterial()), cap = new Kit(); blur.name = 'blur'; spin.add(blur); spinner(cap);
  m.props.push({ spin, still: draw(false), bent: draw(true), hub: m._mesh(cap, spin, HULL), blur });
}

/** Cylinders in a star round the shaft, at x. */
export function radial(kit, x, r, count) {
  kit.rod(r * 0.42, r * 0.34, 0.34, '#54564f', at(x + 0.02), 14).rod(r * 0.2, r * 0.14, 0.2, STEEL, at(x + 0.26), 12);
  for (let i = 0; i < count; i++) {
    const turn = at(x, 0, 0, i * 2 * Math.PI / count), on = (z, dx = 0) => turn.clone().multiply(at(dx, 0, z));
    kit.post(r * 0.15, r * 0.15, r * 0.5, '#3a3b37', on(r * 0.6), 9);
    for (let k = 0; k < 5; k++) kit.post(r * 0.18, r * 0.18, 0.014, '#6a6b63', on(r * (0.46 + k * 0.085)), 9);
    kit.box(0.2, r * 0.26, r * 0.12, '#4b4c46', on(r * 0.9));
    pipe(kit, [[0.14, -0.03, 0.4 * r], [0.12, -0.05, 0.92 * r]].map((p) => new THREE.Vector3(...p).applyMatrix4(turn).toArray()), 0.012, STEEL, 5);
  }
}

/** Bombs and rockets, nose along +x, their middle at the origin. */
const STORES = {
  bomb(kit) {          // 250 kg
    const shape = [[0, 0.82], [0.1, 0.76], [0.17, 0.6], [0.19, 0.4], [0.19, -0.15], [0.13, -0.5], [0.05, -0.82]].reverse();
    kit.add(new THREE.LatheGeometry(shape.map(([r, y]) => new THREE.Vector2(r, y)), 14).rotateZ(-Math.PI / 2), '#4b4f3c').rod(0.192, 0.192, 0.05, '#a48a3a', at(0.36), 14).rod(0.03, 0.02, 0.1, STEEL, at(0.85), 6);
    const fin = (i) => at(-0.68, 0, 0, i * Math.PI / 2 + Math.PI / 4), corner = (i) => at(-0.76, 0, 0, i * Math.PI / 2);
    for (let i = 0; i < 4; i++) kit.box(0.34, 0.012, 0.21, '#43473a', fin(i).multiply(at(0, 0, 0.13))).box(0.13, 0.27, 0.012, '#43473a', corner(i).multiply(at(0, 0, 0.14)));
  },
  'small bomb'(kit) { const big = new Kit(); STORES.bomb(big); kit.merge(big.geometry(), new THREE.Matrix4().makeScale(0.6, 0.6, 0.6)); },
  'heavy bomb'(kit) { const big = new Kit(); STORES.bomb(big); kit.merge(big.geometry(), new THREE.Matrix4().makeScale(1.35, 1.3, 1.3)); },
  'light bomb'(kit) { const big = new Kit(); STORES.bomb(big); kit.merge(big.geometry(), new THREE.Matrix4().makeScale(0.78, 0.78, 0.78)); },
  torpedo(kit) {
    kit.rod(0.225, 0.225, 3.7, '#5a5f58', at(0.1), 18).rod(0.225, 0.15, 0.32, '#a48a3a', at(2.11), 18).rod(0.15, 0.05, 0.12, '#a48a3a', at(2.33), 18).rod(0.06, 0.225, 0.8, '#4a4e47', at(-2.15), 18);
    for (let i = 0; i < 4; i++) kit.box(0.42, 0.014, 0.24, '#3f433c', at(-2.3, 0, 0, i * Math.PI / 2).multiply(at(0, 0, 0.17)));
    kit.box(0.05, 0.5, 0.3, '#7d6540', at(-2.58)); for (const x of [1.5, 0.2, -1.2]) kit.rod(0.229, 0.229, 0.03, '#43473a', at(x), 18);
  },
  rocket(kit) {
    kit.rod(0.041, 0.041, 1.1, '#5b5f4a', at(-0.12), 9).rod(0.075, 0.075, 0.26, '#4b4f3c', at(0.5), 10).rod(0.075, 0.012, 0.16, '#4b4f3c', at(0.71), 10).rod(0.077, 0.077, 0.03, '#a48a3a', at(0.42), 10);
    for (let i = 0; i < 4; i++) kit.box(0.2, 0.01, 0.13, '#43473a', at(-0.58, 0, 0, i * Math.PI / 2 + Math.PI / 4).multiply(at(0, 0, 0.1)));
  },
};
const made = new Map();
let plain = null;
const storeGeometry = (kind) => { if (!made.has(kind)) { const kit = new Kit(); STORES[kind](kit); made.set(kind, kit.geometry(HULL, 0)); } return made.get(kind); };
/** One by itself, on its way down. Geometry and material are shared: do not dispose of them. */
export function storeMesh(kind) { plain ||= weatheredMaterial(grime()); const mesh = new THREE.Mesh(storeGeometry(kind), plain); mesh.castShadow = true; return mesh; }

/** Hang one under the wing with its middle at `p`; `carrier` draws what holds it, which stays. */
export function hang(m, kit, kind, p, carrier) {
  const mesh = new THREE.Mesh(storeGeometry(kind), m.material); mesh.castShadow = mesh.receiveShadow = true; mesh.position.set(...p); m.frame.add(mesh);
  carrier(p); m.stores.push({ mesh, kind, at: p });
}
/** A machine gun or cannon let into the front of a wing. */
export function barrel(m, kit, [x, y, z], long, r, sleeve = 0.4) {
  kit.rod(r * 2.1, r * 1.7, long * sleeve, m._shade(0.8), at(x + long * sleeve / 2, y, z), 10).rod(r, r, long, STEEL, at(x + long / 2, y, z), 8).rod(r * 1.35, r * 1.35, Math.min(0.12, long * 0.2), DARK, at(x + long - 0.05, y, z), 8);
  m.size.points[`muzzle ${++m.muzzles}`] = [x + long, y, z];
}
export const mast = (kit, foot, top, back) => { kit.part('aerial'); pipe(kit, [foot, top], 0.018, DARK, 5); pipe(kit, [top, back], 0.005, DARK, 3); kit.part(); };
export const dials = (kit, x, list) => { for (const [y, z] of list) kit.rod(0.04, 0.04, 0.01, GLASS, at(x, y, z), 8); };
/** A wheel at p, `wide` across, on a stub of an axle. */
export const wheel = (m, kit, p, r, wide) => { for (const [rad, w, color, n] of [[r, wide, RUBBER, 20], [r * 0.56, wide + 0.02, m._shade(1.05), 14], [r * 0.16, wide + 0.18, STEEL, 8]]) kit.add(new THREE.CylinderGeometry(rad, rad, w, n), color, at(...p)); };
/** A smooth body through hoops, moved aside by y: a pod. */
export const pod = (hoops, y, count) => skin(hoops.map((h) => hoop(h, count).map(([x, q, z]) => [x, q + y, z])));

/** An air scoop with a round lip, from its mouth to where it runs out in the skin; `way` 1 on top, -1 below. */
export function scoop(kit, [x0, y, z0], [x1, , z1], wide, high, colorOf, way = 1) {
  const ring = (u, k) => { const x = lerp(x0, x1, u), z = lerp(z0, z1, u) + way * high * 0.3; return hoop([x, z, wide * k, high * k, high * k], 14).map(([a, b, c]) => [a, b + y, c]); };
  painted(kit, skin([ring(0, 0.92), ring(0.04, 1), ring(0.35, 1), ring(0.7, 0.8), ring(1, 0.15)], { crease: 0.9 }), colorOf);
  kit.add(skin([ring(-0.004, 0.76), ring(-0.012, 0.76)]), SOOTY);
}
/** The skin that sweeps from the back of the body up into the fin: from [x, z] to [x, z]. */
export function fillet(kit, [x0, z0], [x1, z1], base, thick, colorOf) {
  painted(kit, skin([0, 0.3, 0.6, 0.85, 1].map((u) => { const x = lerp(x0, x1, u), top = lerp(z0, z1, u ** 1.9), w = thick * (0.35 + 0.65 * u); return [[x, w * 1.6, base], [x, w, lerp(base, top, 0.6)], [x, 0, top + 0.01], [x, -w, lerp(base, top, 0.6)], [x, -w * 1.6, base]]; })), colorOf);
}
/** A round engine under a ring cowl, its back at [x, y, z]; the ring is `long` deep and `r` wide. */
export function cowled(m, kit, [x, y, z], long, r, count, coat, mark) {
  const from = kit.pos.length, own = new Kit(), cowl = [[-0.08, 0.93], [0.06, 0.99], [0.55, 1], [0.84, 0.96], [0.97, 0.87], [1, 0.79], [0.93, 0.75], [0.5, 0.83], [0, 0.83]].map(([u, k]) => hoop([u * long, 0, r * k, r * k, r * k], 24));
  painted(own, skin(cowl, { caps: [false, false], crease: 0.8 }), (n, p) => (Math.hypot(p[1], p[2]) < r * 0.81 ? SOOTY : p[0] > long * 0.82 ? mark : coat(1.05)(n)));
  own.rod(r * 0.84, r * 0.84, 0.05, SOOTY, at(0.03), 24); radial(own, long * 0.42, r * 0.76, count);
  for (let i = 0; i < 18; i++) own.box(0.18, r * 0.24, 0.012, m._shade(i % 2 ? 0.88 : 1.02), at(-0.12, 0, 0, i / 18 * 2 * Math.PI).multiply(at(0, 0, r * 0.95, 0, 0.12)));
  kit.merge(own.geometry(HULL), at(x, y, z));
}
/** The gunner's machine gun on its post at x, behind the last seat. */
export function rearGun(m, kit, x, sill) {
  const post = sill + 0.26, gun = new Kit().rod(0.045, 0.045, 0.5, STEEL, at(0.1), 8).rod(0.03, 0.03, 0.7, '#2a2b28', at(0.62), 8).rod(0.018, 0.018, 0.3, DARK, at(1.05), 6).box(0.2, 0.17, 0.2, '#4d5338', at(0.05, 0.12, -0.02)).box(0.05, 0.04, 0.16, DARK, at(-0.17, 0, -0.03)).box(0.01, 0.1, 0.1, STEEL, at(0.3, 0, 0.09));
  const turn = new THREE.Group(), rise = new THREE.Group(); m.rears.push({ turn, rise }); turn.position.set(x, 0, post); turn.add(rise); m.frame.add(turn); m._mesh(gun, rise, GUN);
  kit.post(0.03, 0.03, 0.26, STEEL, at(x, 0, sill + 0.13), 8); m.size.points['rear muzzle'] = [x - 1.2, 0, post];
}

// ---- the three of them ----------------------------------------------------------------

/** Blunt and square: a big round engine, a straight wing cut off at its ends, the cockpit far up with a ridge behind it. */
function fighter(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, pale, coat } = coats(m), under = (k) => pale.clone().multiplyScalar(k);
  const band = body(m, kit, [[1.32, 0, 0.62, 0.62, 0.62], [0.7, 0, 0.61, 0.63, 0.68, 0.92], [0.12, 0, 0.58, 0.64, 0.74, 0.86], [-0.1, 0, 0.575, 0.65, 0.755, 0.84], [-1.2, 0.0, 0.53, 0.7, 0.74, 0.84], [-1.9, 0.02, 0.46, 0.64, 0.66, 0.88],
    [-3.4, 0.1, 0.32, 0.46, 0.46, 0.92], [-5.0, 0.2, 0.17, 0.28, 0.24], [-6.0, 0.3, 0.07, 0.15, 0.1], [-6.22, 0.32, 0.03, 0.08, 0.05]], { open: [3, 4, 2, 8], lines: [0.55, -1.9, -2.7, -4.1] });
  band(-3.4, 0.4, mark);
  // The cowling: a ring with a rounded lip, open in front, gills behind, and the engine in it.
  const cowl = [[1.36, 0.67], [1.5, 0.71], [2.0, 0.72], [2.3, 0.69], [2.42, 0.63], [2.44, 0.57], [2.38, 0.54], [2.0, 0.6], [1.5, 0.6]].map(([x, r]) => hoop([x, 0, r, r, r], 24));
  painted(kit, skin(cowl, { caps: [false, false], crease: 0.8 }), (n, p) => (Math.hypot(p[1], p[2]) < 0.585 ? SOOTY : p[0] > 2.28 ? mark : coat(1.05)(n)));
  kit.rod(0.6, 0.6, 0.05, SOOTY, at(1.52), 24).rod(0.64, 0.64, 0.06, SOOTY, at(1.35), 24); radial(kit, 1.86, 0.55, 9);
  for (let i = 0; i < 22; i++) kit.box(0.2, 0.15, 0.012, c(i % 2 ? 0.9 : 1.02), at(1.3, 0, 0, i / 22 * 2 * Math.PI).multiply(at(0, 0, 0.682, 0, 0.12)));
  for (const s of [1, -1]) for (const z of [-0.42, -0.32]) pipe(kit, [[1.42, s * 0.52, z], [1.05, s * 0.62, z - 0.02], [0.86, s * 0.66, z - 0.02]], 0.042, RUST, 7);
  scoop(kit, [2.3, 0, 0.71], [0.55, 0, 0.6], 0.17, 0.17, coat(0.98)); scoop(kit, [1.2, 0, -0.7], [-0.7, 0, -0.62], 0.27, 0.17, () => pale, -1);

  // Cockpit: the glass runs into a ridge that falls away to the fin.
  tub(kit, [-1.19, -0.11], 0.43, [-0.38, 0.42], INSIDE); seat(kit, -0.66, 0, 0.07, 0.42); kit.box(0.05, 0.5, 0.75, '#4a4c42', at(-1.05, 0, 0.32, 0, -0.1)).box(0.1, 0.24, 0.16, '#4a3f2c', at(-1.0, 0, 0.8));
  kit.box(0.06, 0.74, 0.26, '#24251f', at(-0.14, 0, 0.42)); dials(kit, -0.175, [[-0.2, 0.45], [0, 0.45], [0.2, 0.45], [-0.1, 0.36], [0.1, 0.36]]);
  const bow = (x, z0, z1, z2) => [x, [[0.44, z0], [0.405, z1], [0.22, z2]]];
  canopy(kit, panes, [[0.2, [[0.42, 0.44], [0.38, 0.52], [0.16, 0.635]]], bow(-0.16, 0.42, 0.82, 1.03), bow(-0.62, 0.42, 0.86, 1.09), bow(-1.1, 0.43, 0.86, 1.08)], c(0.85), GLASS);
  const ridge = [[-1.08, 0.42, 1.08], [-1.5, 0.4, 1.04], [-2.4, 0.3, 0.9], [-3.6, 0.17, 0.7], [-4.9, 0.05, 0.5]].map(([x, w, z]) => { const h = lerp(0.3, z, 0.72); return [[x, w, 0.3], [x, w * 0.95, h], [x, w * 0.55, z], [x, 0, z + 0.012], [x, -w * 0.55, z], [x, -w * 0.95, h], [x, -w, 0.3]]; });
  painted(kit, skin(ridge), coat());
  fillet(kit, [-3.0, 0.76], [-4.95, 1.28], 0.42, 0.07, coat());
  mast(kit, [-1.7, 0, 1.02], [-1.75, 0, 1.5], [-5.35, 0, 1.86]);
  pipe(kit, [[0.42, 0, 0.62], [0.42, 0, 0.72]], 0.012, DARK, 5);

  const z = (y) => -0.46 + 0.085 * y;
  wings(m, kit, { inner: { at: [1.05, 0, -0.46], chord: 2.35, thick: 0.15 }, outer: { at: [0.62, 5.25, 0], chord: 1.5, thick: 0.1 }, rise: 0.085, flap: [0.62, 2.7], aileron: [2.74, 4.72], cut: 3.95 });
  for (const s of [1, -1]) {
    // A fillet where the wing meets the body; two guns; where the wheel is folded away.
    painted(kit, skin([[1.0, 0.5, 0.05], [0.4, 0.68, 0.2], [-0.6, 0.72, 0.22], [-1.6, 0.55, 0.1], [-2.0, 0.42, 0.02]].map(([x, w, h]) => [[x, s * 0.3, -0.1], [x, s * (w - 0.12), -0.42 + h], [x, s * w, -0.44], [x, s * 0.3, -0.62]])), coat());
    painted(kit, skin([[0.95, 0.03, 0.02], [0.75, 0.2, 0.09], [0.1, 0.24, 0.13], [-0.55, 0.13, 0.06], [-0.8, 0.02, 0.01]].map(([x, w, h]) => hoop([x, z(2.185) + 0.13 + (x > 0.7 ? -0.07 : 0), w, h, 0.12], 12).map(([a, b, d]) => [a, s * 2.185 + b, d]))), coat(1.04));          // the breeches of the guns
    for (const y of [2.05, 2.32]) { barrel(m, kit, [0.84 - (y - 2) * 0.08, s * y, z(y) + 0.015], 0.8, 0.026); }
    kit.add(new THREE.CylinderGeometry(0.4, 0.4, 0.02, 20).rotateX(Math.PI / 2), under(0.8), at(0.1, s * 1.0, z(1) - 0.13, s * 0.085)).box(0.24, 1.0, 0.02, under(0.86), at(0.15, s * 1.75, z(1.75) - 0.12, s * 0.085));
  }
  pipe(kit, [[0.6, -4.6, z(4.6)], [0.98, -4.6, z(4.6)]], 0.014, STEEL, 5);
  for (const s of [1, -1]) tail(m, kit, [{ at: [-4.72, s * 0.06, 0.34], chord: 1.25, thick: 0.1 }, { at: [-4.95, s * 1.85, 0.34], chord: 0.86, thick: 0.09 }, { at: [-5.02, s * 1.95, 0.34], chord: 0.7, thick: 0.04 }], { kind: 'elevator', side: s });
  tail(m, kit, [{ at: [-4.62, 0, 0.4], chord: 1.55, thick: 0.09 }, { at: [-5.0, 0, 1.45], chord: 1.1, thick: 0.08 }, { at: [-5.12, 0, 1.72], chord: 0.9, thick: 0.07 }, { at: [-5.3, 0, 1.88], chord: 0.6, thick: 0.04 }], { kind: 'rudder', upright: true });
  kit.add(new THREE.CylinderGeometry(0.09, 0.09, 0.05, 10), RUBBER, at(-5.5, 0, 0.04)); pipe(kit, [[-5.35, 0, 0.2], [-5.5, 0, 0.04]], 0.03, STEEL);
  propeller(m, (k) => k.rod(0.16, 0.15, 0.22, mark, at(-0.02), 14).rod(0.15, 0.06, 0.13, mark, at(0.155), 14));
  m._number(m.frame, 0.5, at(-2.5, 0.42, 0.12, 0, 0, -0.092), at(-2.5, -0.42, 0.12, 0, 0, 0.092));
}

/** Heavy and square: a flat nose with a grille, an armoured tub, wheels half out of their pods, two fins, and a man who looks back. */
function attackPlane(m, kit, panes) {
  const c = (k) => m._shade(k), { mark, coat } = coats(m);
  const band = body(m, kit, [[3.3, -0.12, 0.42, 0.52, 0.62, 0.5], [3.2, -0.12, 0.47, 0.57, 0.7, 0.5], [1.7, -0.05, 0.56, 0.64, 0.8, 0.5], [1.15, 0, 0.6, 0.62, 0.84, 0.5], [-0.3, 0, 0.62, 0.62, 0.84, 0.5], [-1.9, 0.02, 0.58, 0.62, 0.8, 0.52], [-2.6, 0.05, 0.52, 0.6, 0.68, 0.56],
    [-4.6, 0.15, 0.34, 0.46, 0.44, 0.66], [-6.6, 0.28, 0.2, 0.28, 0.24, 0.8], [-7.45, 0.34, 0.1, 0.14, 0.12, 0.9], [-7.65, 0.36, 0.04, 0.07, 0.06]], { open: [3, 5, 2, 8], lines: [2.45, -2.6, -3.6, -4.7, -5.6] });
  band(-4.3, 0.45, mark);
  // The face: a grille below the shaft; exhausts along both sides; the plates of the tub with their bolts.
  kit.box(0.02, 0.72, 0.62, SOOTY, at(3.3, 0, -0.32)); for (let i = -4; i <= 4; i++) kit.box(0.05, 0.03, 0.62, c(1.05), at(3.32, i * 0.084, -0.32)); for (const z of [-0.65, 0.01]) kit.box(0.07, 0.8, 0.05, c(1.1), at(3.32, 0, z));
  for (const s of [1, -1]) {
    kit.box(1.36, 0.03, 0.16, c(0.6), at(2.42, s * 0.535, 0.22, 0, 0, s * 0.045)).box(1.3, 0.02, 0.4, c(0.94), at(2.42, s * 0.538, -0.25, 0, 0, s * 0.045));
    for (let i = 0; i < 6; i++) pipe(kit, [[2.98, 0.5, 0.22], [2.92, 0.6, 0.21], [2.78, 0.645, 0.2]].map(([x, y, z]) => [x - i * 0.22, s * (y + i * 0.012), z]), 0.036, RUST, 6);
    for (const [x0, x1, y0, y1] of [[1.62, 0.36, 0.585, 0.635], [0.33, -0.96, 0.636, 0.635], [-0.99, -2.2, 0.634, 0.585]]) {
      slab(kit, [[x0, s * y0, -0.5], [x1, s * y1, -0.5], [x1, s * y1, 0.28], [x0, s * y0, 0.28]], 0.04, c(1.14), [0, s, 0]);
      for (const z of [-0.42, -0.1, 0.2]) for (const u of [0.06, 0.5, 0.94]) kit.rod(0.026, 0.026, 0.026, c(0.75), at(lerp(x0, x1, u), s * (lerp(y0, y1, u) + 0.05), z, 0, 0, Math.PI / 2), 6);
    }
  }
  scoop(kit, [2.75, 0, 0.54], [1.55, 0, 0.55], 0.17, 0.15, coat(0.98));
  // Where the wing meets the body, and the plate under the engine.
  for (const s of [1, -1]) painted(kit, skin([[1.25, 0.55, 0.05], [0.5, 0.78, 0.22], [-0.7, 0.86, 0.26], [-2.0, 0.66, 0.14], [-2.7, 0.46, 0.04]].map(([x, w, h]) => [[x, s * 0.3, -0.1], [x, s * (w - 0.14), -0.5 + h], [x, s * w, -0.53], [x, s * 0.3, -0.72]])), coat());
  slab(kit, [[3.18, 0.3, -0.74], [3.18, -0.3, -0.74], [1.85, -0.38, -0.85], [1.85, 0.38, -0.85]], 0.025, c(1.12), [0, 0, -1]);

  // Two men back to back under one long glass house, a plate between them.
  tub(kit, [-1.88, 1.13], 0.5, [-0.26, 0.42], INSIDE); seat(kit, 0.46, 0, 0.14, 0.44); seat(kit, -1.26, 0, 0.14, 0.4, undefined, 0);
  kit.box(0.05, 0.72, 1.3, '#4a4c42', at(-0.08, 0, 0.42)).box(0.08, 0.84, 0.26, '#24251f', at(1.05, 0, 0.42)); dials(kit, 1.005, [[-0.24, 0.46], [0, 0.46], [0.24, 0.46], [-0.12, 0.37], [0.12, 0.37]]);
  const w = 0.52, sill = 0.47, post = sill + 0.26, bow = (x, z1, z2) => [x, [[w, sill], [w * 0.95, z1], [w * 0.62, z2]]];
  canopy(kit, panes, [[1.5, [[w, sill], [w * 0.95, 0.55], [w * 0.6, 0.61]]], bow(1.05, 0.95, 1.14), bow(0.5, 0.99, 1.22), bow(-0.06, 0.99, 1.22), bow(-0.5, 0.98, 1.2), bow(-0.9, 0.95, 1.14)], c(0.85), GLASS, { r: 0.026 });
  pipe(kit, [[-0.9, w, sill + 0.03], [-1.7, w * 0.98, sill], [-1.98, 0.3, sill + 0.02], [-1.98, -0.3, sill + 0.02], [-1.7, -w * 0.98, sill], [-0.9, -w, sill + 0.03]], 0.03, c(0.85));
  mast(kit, [-0.06, 0, 1.22], [-0.1, 0, 1.75], [-6.7, 2.5, 1.42]);
  // His machine gun, on a post.
  const gun = new Kit().rod(0.045, 0.045, 0.5, STEEL, at(0.1), 8).rod(0.03, 0.03, 0.7, '#2a2b28', at(0.62), 8).rod(0.018, 0.018, 0.3, DARK, at(1.05), 6).box(0.2, 0.17, 0.2, '#4d5338', at(0.05, 0.12, -0.02)).box(0.05, 0.04, 0.16, DARK, at(-0.17, 0, -0.03)).box(0.01, 0.1, 0.1, STEEL, at(0.3, 0, 0.09));
  for (const e of [1, -1]) slab(gun, [[0.34, e * 0.06, -0.16], [0.26, e * 0.34, -0.12], [0.26, e * 0.3, 0.14], [0.34, e * 0.06, 0.2]], 0.014, c(0.9), [1, 0, 0]);
  const turn = new THREE.Group(), rise = new THREE.Group(); m.rears.push({ turn, rise }); turn.position.set(-1.98, 0, post); turn.add(rise); m.frame.add(turn); m._mesh(gun, rise, GUN);
  kit.post(0.03, 0.03, 0.26, STEEL, at(-1.98, 0, sill + 0.13), 8); m.size.points['rear muzzle'] = [-3.18, 0, post];

  wings(m, kit, { inner: { at: [1.2, 0, -0.56], chord: 3.1, thick: 0.17 }, outer: { at: [0.55, 7.0, 0], chord: 1.75, thick: 0.11 }, bend: 2.3, rise: 0.11, flap: [0.7, 3.9], aileron: [3.95, 6.4], cut: 5.3 });
  const under = (y) => -0.73 + 0.11 * Math.max(0, y - 2.3), gear = 2.3;
  for (const s of [1, -1]) {
    // A pod before and under the wing with the wheel half out of it; a long cannon beside it.
    painted(kit, pod([[1.75, -0.72, 0.05, 0.06, 0.06, 0.75], [1.6, -0.72, 0.16, 0.16, 0.16, 0.75], [1.0, -0.72, 0.25, 0.27, 0.27, 0.75], [-0.2, -0.72, 0.26, 0.3, 0.3, 0.75], [-1.3, -0.72, 0.17, 0.2, 0.2, 0.75], [-1.9, -0.72, 0.04, 0.05, 0.05, 0.75]], s * gear, 16), coat(0.98));
    wheel(m, kit, [0.72, s * gear, -1.3], 0.44, 0.24); for (const e of [1, -1]) kit.box(0.1, 0.045, 0.62, c(0.75), at(0.77, s * gear + e * 0.17, -1.03, 0, 0.12));
    const y = 3.05, z = under(y) - 0.03; painted(kit, pod([[1.35, z, 0.05, 0.06, 0.06], [1.2, z, 0.1, 0.11, 0.11], [0.2, z, 0.12, 0.13, 0.13], [-0.8, z, 0.05, 0.06, 0.06]], s * y, 12), coat(0.95)); barrel(m, kit, [1.25, s * y, z], 1.15, 0.032, 0.5);
  }
  // The tail: a straight plane with a fin at each end.
  for (const s of [1, -1]) {
    tail(m, kit, [{ at: [-6.2, s * 0.05, 0.42], chord: 1.45, thick: 0.11 }, { at: [-6.3, s * 2.46, 0.42], chord: 1.25, thick: 0.1 }], { kind: 'elevator', side: s });
    tail(m, kit, [{ at: [-6.42, s * 2.5, -0.38], chord: 0.8, thick: 0.05 }, { at: [-6.16, s * 2.5, -0.24], chord: 1.3, thick: 0.08 }, { at: [-6.1, s * 2.5, 0.42], chord: 1.5, thick: 0.08 }, { at: [-6.3, s * 2.5, 1.3], chord: 1.12, thick: 0.08 }, { at: [-6.45, s * 2.5, 1.42], chord: 0.85, thick: 0.04 }], { kind: 'rudder', upright: true });
  }
  kit.add(new THREE.CylinderGeometry(0.16, 0.16, 0.12, 12), RUBBER, at(-7.0, 0, -0.32)); for (const e of [1, -1]) kit.box(0.05, 0.02, 0.4, STEEL, at(-6.94, e * 0.08, -0.14, 0, 0.3));
  propeller(m, (k) => k.rod(0.27, 0.25, 0.26, mark, at(-0.08), 16).rod(0.25, 0.12, 0.2, mark, at(0.15), 16).rod(0.12, 0.03, 0.05, mark, at(0.275), 16));
  kit.rod(0.2, 0.2, 0.2, STEEL, at(3.36, 0, 0), 12);

  if (m.version === 'rockets') {
    const rail = ([, y, z]) => { kit.box(1.3, 0.05, 0.05, c(0.7), at(0.2, y, z + 0.1)); for (const x of [0.5, -0.2]) kit.box(0.1, 0.03, 0.2, c(0.7), at(x, y, z + 0.2)); };
    for (const y of [4.95, 4.55, 4.15, 3.75]) for (const s of [1, -1]) hang(m, kit, 'rocket', [0.35, s * y, under(y) - 0.12], rail);
  } else {
    const rack = (r) => ([x, y, z]) => { kit.box(0.5, 0.09, 0.3, c(0.7), at(x, y, z + r + 0.12)); for (const e of [0.2, -0.2]) for (const s of [1, -1]) pipe(kit, [[x + e, y, z + r], [x + e, y + s * r * 0.72, z + r * 0.72]], 0.012, STEEL, 5); };
    for (const y of [4.1, 1.35]) for (const s of [1, -1]) hang(m, kit, 'light bomb', [0.1, s * y, under(y) - 0.32], rack(0.15));
  }
  m._number(m.frame, 0.6, at(-3.3, 0.468, 0.12, 0, 0, -0.09), at(-3.3, -0.468, 0.12, 0, 0, 0.09));
}

/** Slow and light: a wing on top of a house of glass, an engine nobody covered, long legs. */
function scoutPlane(m, kit, panes) {
  const c = (k) => m._shade(k), { mark } = coats(m), strut = (a, b, r) => pipe(kit, [a, b], r, c(1.02), 7);
  const band = body(m, kit, [[1.72, 0, 0.3, 0.32, 0.34, 0.8], [1.6, 0, 0.36, 0.36, 0.42, 0.6], [1.08, 0, 0.49, 0.42, 0.52, 0.34], [-0.2, 0, 0.5, 0.42, 0.55, 0.32], [-1.5, 0.02, 0.48, 0.42, 0.52, 0.32], [-2.2, 0.06, 0.41, 0.42, 0.44, 0.36],
    [-4.0, 0.16, 0.24, 0.3, 0.27, 0.45], [-5.4, 0.25, 0.1, 0.17, 0.14, 0.6], [-5.95, 0.28, 0.04, 0.1, 0.08, 0.8]], { open: [2, 4, 1, 9], lines: [-2.2, -2.8, -3.8, -4.6] });
  band(-3.4, 0.36, mark);
  kit.rod(0.34, 0.34, 0.05, SOOTY, at(1.72), 18); radial(kit, 1.94, 0.6, 7);
  pipe(kit, Array.from({ length: 23 }, (_, i) => { const a = -0.6 + i / 22 * (Math.PI + 1.2); return [1.72, 0.47 * Math.cos(a), -0.47 * Math.sin(a)]; }), 0.035, RUST, 6); pipe(kit, [[1.72, 0.1, -0.47], [1.3, 0.14, -0.62], [0.9, 0.14, -0.66]], 0.04, RUST, 7);
  // The house: a slanting windscreen, upright windows, glass behind to look back through and in the roof between the wings.
  tub(kit, [-1.48, 1.02], 0.42, [-0.37, 0.26], INSIDE); seat(kit, 0.38, 0, -0.04, 0.42); kit.box(0.07, 0.8, 0.28, '#24251f', at(1.0, 0, 0.36)); dials(kit, 0.96, [-0.24, -0.08, 0.08, 0.24].map((y) => [y, 0.4]));
  const sill = 0.31, high = 1.06, w = 0.485, bow = (x, z) => [x, [[w, sill], [w * 0.97, lerp(sill, z, 0.55)], [0.4, z]]];
  canopy(kit, panes, [[1.3, [[0.42, sill + 0.02], [0.4, sill + 0.06], [0.28, sill + 0.09]]], bow(0.78, high), bow(0.05, high), bow(-0.65, high), bow(-1.4, high - 0.03), [-2.05, [[0.42, sill + 0.05], [0.4, sill + 0.11], [0.26, sill + 0.17]]]], c(0.9), GLASS, { r: 0.022 });

  // A bay to each side for the observer to look down from, up to the roof.
  canopy(kit, panes, [[-0.62, [[0.48, 0.34], [0.5, 0.36], [0.41, 1.03]]], [-0.72, [[0.49, 0.34], [0.66, 0.5], [0.42, 1.045]]], [-1.22, [[0.49, 0.34], [0.66, 0.5], [0.42, 1.03]]], [-1.32, [[0.47, 0.34], [0.49, 0.36], [0.41, 1.015]]]], c(0.9), GLASS, { r: 0.012 });
  const Z = 1.13;
  wings(m, kit, { inner: { at: [0.88, 0, Z], chord: 1.85, thick: 0.13 }, outer: { at: [0.88, 6.5, 0], chord: 1.75, thick: 0.12 }, rise: 0.025, flap: [0.55, 3.2], aileron: [3.25, 6.05], cut: 4.9, hinge: 0.76 });
  for (const s of [1, -1]) {
    // A slat along the front of the wing, and the V that holds it up.
    slab(kit, [[1.12, s * 0.7, Z - 0.03], [1.12, s * 4.8, Z + 0.07], [0.93, s * 4.8, Z + 0.24], [0.93, s * 0.7, Z + 0.14]], 0.022, c(1.12), [1, 0, 1]); for (let i = 0; i < 6; i++) kit.box(0.16, 0.02, 0.06, c(0.7), at(0.88, s * (0.9 + i * 0.75), Z + 0.05 + i * 0.019));
    strut([0.12, s * 0.48, -0.36], [0.45, s * 3.1, Z + 0.02], 0.038); strut([-0.05, s * 0.48, -0.36], [-0.5, s * 3.1, Z + 0.02], 0.034); strut([0.3, s * 1.8, 0.33], [0.42, s * 1.7, Z - 0.02], 0.016); strut([-0.28, s * 1.8, 0.33], [-0.4, s * 1.7, Z - 0.02], 0.016);
    // Long legs with springs: it lands on a field.
    const hub = [0.88, s * 1.22, -1.62]; strut([0.95, s * 0.44, -0.42], hub, 0.034); strut([-0.05, s * 0.44, -0.5], hub, 0.028); pipe(kit, [[0.5, s * 0.5, 0.2], hub], 0.026, STEEL, 6); pipe(kit, [[0.55, s * 0.64, -0.16], [0.77, s * 0.98, -1.03]], 0.055, c(0.8), 8);
    wheel(m, kit, [0.88, s * 1.36, -1.62], 0.36, 0.17);
    // A door with its handle, and a step.
    for (const x of [0.72, 0.02]) kit.box(0.012, 0.012, 0.6, c(0.6), at(x, s * 0.503, -0.04)); kit.box(0.12, 0.03, 0.03, STEEL, at(0.12, s * 0.515, 0.08)).box(0.18, 0.12, 0.03, DARK, at(0.4, s * 0.5, -0.5));
    tail(m, kit, [{ at: [-4.72, s * 0.05, 0.36], chord: 1.2, thick: 0.08 }, { at: [-4.85, s * 1.75, 0.36], chord: 1.0, thick: 0.07 }, { at: [-4.98, s * 1.95, 0.36], chord: 0.75, thick: 0.03 }], { kind: 'elevator', side: s });
    strut([-5.1, s * 0.1, 0.16], [-5.25, s * 1.2, 0.34], 0.018);
  }
  tail(m, kit, [{ at: [-4.3, 0, 0.4], chord: 1.75, thick: 0.07 }, { at: [-4.8, 0, 1.35], chord: 1.25, thick: 0.07 }, { at: [-5.1, 0, 1.65], chord: 0.9, thick: 0.03 }], { kind: 'rudder', upright: true });
  pipe(kit, [[-5.2, 0, 0.14], [-5.55, 0, -0.22]], 0.026, STEEL); kit.add(new THREE.CylinderGeometry(0.12, 0.12, 0.08, 12), RUBBER, at(-5.58, 0, -0.26));
  mast(kit, [-0.4, 0, 1.21], [-0.45, 0, 1.68], [-5.3, 0, 1.45]);
  propeller(m, (k) => k.rod(0.11, 0.1, 0.16, STEEL, at(-0.02), 12).rod(0.1, 0.03, 0.06, STEEL, at(0.09), 12)); kit.rod(0.06, 0.06, 0.3, STEEL, at(2.25), 8);
  m._number(m.frame, 0.46, at(-2.7, 0.36, 0.12, 0, 0, -0.095), at(-2.7, -0.36, 0.12, 0, 0, 0.095));
}


const BODIES = { fighter, attack_plane: attackPlane, scout_plane: scoutPlane }, SIZES = { ...PLANES };
/** The same for a kind without a list of its own: spread over its wings and its body, each moved until it meets something. */
function strikes({ length, width }, body) {
  const solid = new THREE.Mesh(body.geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide })), ray = new THREE.Raycaster(), from = new THREE.Vector3(), to = new THREE.Vector3();
  const meets = ([x, y, z], way) => { to.set(0, way === 'left' ? -1 : way === 'right' ? 1 : 0, way === 'up' ? -1 : 0); ray.set(from.set(x, y, z).addScaledVector(to, -9), to); return ray.intersectObject(solid, false).length > 0; };
  return HITS.attack_plane.map(([x, y, way, r]) => {
    const at = [x * length / 11.5, y * width / 14], tries = way === 'up' ? [1, 0.8, 0.6, 0.4, 0.2, 0].map((k) => [at[0], at[1] * k, 0.18]) : [1, 0.8, 0.6, 0.3, 0].flatMap((k) => [0.18, 0.5, 0.9, -0.3].map((z) => [at[0] * k, 0, z]));
    return [tries.find((p) => meets(p, way)) || [0, 0, 0.18], way, r];
  });
}

/** More kinds for Plane3D: hangar.js brings those that are drawn but not in the game, which no battle loads. */
export function enlist(sizes, bodies, loads = {}) { Object.assign(SIZES, sizes); Object.assign(BODIES, bodies); Object.assign(STORES, loads); }

const uppers = new WeakMap();
/** What of a man is higher than `above`, metres over his floor: the rest of him is under the floor of a turret, where nobody sees it. */
function upper(man, above) {
  if (above === undefined) return man;
  const made = uppers.get(man) || new Map(); uppers.set(man, made); if (made.has(above)) return made.get(above);
  const at = man.attributes.position, keep = [], out = new THREE.BufferGeometry();
  for (let i = 0; i < at.count; i += 3) if (Math.max(at.getZ(i), at.getZ(i + 1), at.getZ(i + 2)) > above) keep.push(i, i + 1, i + 2);
  for (const [name, a] of Object.entries(man.attributes)) { const to = new a.array.constructor(keep.length * a.itemSize); keep.forEach((from, k) => to.set(a.array.subarray(from * a.itemSize, (from + 1) * a.itemSize), k * a.itemSize)); out.setAttribute(name, new THREE.BufferAttribute(to, a.itemSize, a.normalized)); }
  made.set(above, out); return out;
}

/** Where it is hit first, second and so on: x, y, from where the shot came, how large. */
const HITS = {
  fighter: [[-2.9, 0, 'left', 0.07], [0.2, 1.7, 'up', 0.09], [-0.3, -1.5, 'up', 0.16], [-3.9, 0, 'right', 0.06], [-0.4, 3.3, 'up', 0.07], [-4.3, 0, 'left', 0.1], [0.3, -2.9, 'up', 0.19], [-2.2, 0, 'right', 0.12], [0.5, 0, 'left', 0.06], [-0.5, 1.0, 'up', 0.06], [0.0, 2.6, 'up', 0.2], [-3.6, 0, 'right', 0.14], [0.2, -1.3, 'up', 0.06], [-3.4, 0, 'left', 0.17]],
  attack_plane: [[-3.0, 0, 'left', 0.08], [0.2, 2.9, 'up', 0.1], [-0.9, -2.0, 'up', 0.2], [-4.9, 0, 'right', 0.07], [-0.4, 4.4, 'up', 0.08], [-5.6, 0, 'left', 0.12], [0.1, -4.2, 'up', 0.24], [-3.7, 0, 'right', 0.15], [-0.8, 1.4, 'up', 0.07], [0.2, 3.6, 'up', 0.24], [-4.7, 0, 'left', 0.19], [0.3, -2.8, 'up', 0.08], [-2.8, 0, 'right', 0.08], [-0.6, -3.4, 'up', 0.12]],
  scout_plane: [[-2.9, 0, 'left', 0.06], [0.2, 1.7, 'up', 0.08], [-0.2, -2.1, 'up', 0.15], [-3.7, 0, 'right', 0.06], [-0.2, 4.0, 'up', 0.08], [-4.2, 0, 'left', 0.09], [0.3, -3.6, 'up', 0.2], [-2.5, 0, 'right', 0.1], [0.1, 0.8, 'up', 0.06], [0.2, 3.0, 'up', 0.2], [-3.4, 0, 'left', 0.12], [-0.3, -1.1, 'up', 0.07], [-4.4, 0, 'right', 0.07], [-0.3, -4.3, 'up', 0.1]],
};

export class Plane3D extends Drawn3D {
  constructor(kind, color, { id = 'a1', version = SIZES[kind].versions[0], empty = false } = {}) {
    const size = { ...SIZES[kind], points: { ...SIZES[kind].points } };
    super(id, color, size.up);
    Object.assign(this, { kind, size, version, surfaces: [], stores: [], props: [], rears: [], posts: {}, tips: { left: [], right: [] }, muzzles: 0, crew: new Map() });
    this.frame.position.z = 0;
    const kit = new Kit(), panes = new Kit();
    BODIES[kind](this, kit, panes);
    this.stores.forEach(({ at: p }, i) => { size.points[`store ${i + 1}`] = p; });
    this.body = this._mesh(kit, this.frame, HULL);
    glazed(this.frame, panes);
    let n = 0; this.holes = holesIn(this, this.body, HITS[kind] ? HITS[kind].map(([x, y, from, r]) => [[x, y, 0.18], from, r]) : strikes(size, this.body), () => noise(97, n++));
    const fires = size.props?.length ? size.props.map(([, y, z]) => [size.points.engine[0], y, z + 0.4]) : [[size.points.engine[0], 0, size.points.engine[2]]];
    fires.forEach(([x, y, z], i) => this.grime.uOpen.value[i]?.set(x, y, z, 1.1)); this.grime.uFloor.value = -50; this.grime.uLong.value = size.length;
    for (const { who, x, y, z, pose, dress, turn = 0, in: post, above } of empty ? [] : size.seats) {
      const man = new THREE.Mesh(upper(crewGeometry(color, pose, dress), above), this.material); man.position.set(x, y, z); man.rotation.z = turn; man.castShadow = true; man.name = 'man'; (this.posts[post] || this.frame).add(man); this.crew.set(who, man);
    }
    this.update({ pos: [0, 0, size.up], rot: [1, 0, 0, 0] });
  }

  update({ pos, rot, prop = 0, spin = 0, aileron = 0, elevator = 0, rudder = 0, flaps = 0, ramp = 0, rear = 0, rearUp = 0 }, { stores = this.stores.length, holes = 0, tips = '', bent = false, burn = 0, crew = true, wear = 0 } = {}) {
    this.root.position.set(...pos); this.root.quaternion.set(rot[1], rot[2], rot[3], rot[0]);
    const fast = !bent && spin > 0.5;
    for (const { still, bent: broken, hub, blur, spin: turning } of this.props) { turning.rotation.x = prop; still.visible = !bent && !fast; broken.visible = bent; blur.visible = hub.visible = fast; }
    // Positive turns a rear edge up; a rudder's to the right, so a turn to the left takes a negative one.
    const angle = { aileron: (s) => -s * aileron * 22, elevator: () => elevator * 24, rudder: () => -rudder * 26, flap: () => -flaps * 42, ramp: () => -clamp(ramp, 0, 1) * this.size.ramp };
    for (const { kind, side, turn } of this.surfaces) turn(angle[kind](side) * RAD);
    for (const { turn, rise } of this.rears) { turn.rotation.z = Math.PI + clamp(rear, -1.05, 1.05); rise.rotation.y = -clamp(rearUp, -0.15, 1.1); }
    this.stores.forEach((s, i) => { s.mesh.visible = Array.isArray(stores) ? !!stores[i] : i >= this.stores.length - stores; });
    for (const [name] of SIDES) { const lost = tips === name || tips === 'both', all = this.tips[name]; for (const t of all) { t.group.visible = !lost; t.torn.visible = lost; } }
    this.holes.show(holes);
    for (const man of this.crew.values()) man.visible = crew;
    this.grime.uBurn.value = burn; this.grime.uDull.value = burn > 0.75 ? 1 : 0;
    this._use({ dirt: 0, wear, powder: 0 });
  }

  /** A named point of it, in the world as it was last shown. */
  at(name) { this.root.updateMatrixWorld(true); return this.frame.localToWorld(new THREE.Vector3(...this.size.points[name])); }
}
