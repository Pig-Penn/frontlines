// node battle_sea_check.mjs VIEWER ARENA [OLDER]: the sea of a coast (water.js) and what field.js does for it; with an OLDER viewer, that a dry field is as it was there.

import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

globalThis.document = { createElement: () => ({ getContext: () => new Proxy({}, { get: () => () => ({}), set: () => true }) }) };
const from = (root) => (...name) => import(pathToFileURL(join(root, ...name)).href), load = from(process.argv[2]);
const THREE = await load('vendor', 'three.module.min.js'), { Sea } = await load('battle', 'water.js'), { Ground } = await load('battle', 'replay.js'), { BOATS, Boat3D } = await load('battle', 'boats.js');
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a}, not ${b}`), arena = JSON.parse(readFileSync(process.argv[3], 'utf8'));

// A shore along y = 100 + a little, the sea on its low side, 5 m deep far out; the level is not zero.
const LEVEL = 3, coast = { sea: { level: LEVEL }, n: 65, cell: 8, size: 512, heights: Array.from({ length: 65 }, (_, j) => Array.from({ length: 65 }, () => Math.max(LEVEL - 5, LEVEL + (j * 8 - 200) * 0.05))) };
const ground = new Ground(coast), scene = Object.assign(new THREE.Scene(), { fog: new THREE.FogExp2('#ffffff', 0.0007) }), sea = new Sea(scene, coast, ground), eye = new THREE.PerspectiveCamera(42, 1.5, 0.5, 6000);
eye.up.set(0, 0, 1); eye.position.set(250, 0, 40); eye.lookAt(250, 80, LEVEL); eye.updateMatrixWorld();
near(sea.depth(100, 90), 5, 1e-6, 'depth at sea'); assert.ok(sea.depth(100, 300) < 0); assert.ok(Math.abs(sea.height(100, 60, 5) - LEVEL) < 0.12);

const line = (v) => (t) => [250 + v * (t - 60), 80, 0], turn = (v, r) => (t) => { const a = (t - 60) * v / r; return [250 + r * Math.sin(a), 80 + r * (1 - Math.cos(a)), a]; };
const boat = (kind, at, more = {}) => ({ at, size: BOATS[kind], sunk: null, seed: 1, ...more });
/** Over many waves, at one moment of its way. */
const mean = (b, what) => { let sum = 0; for (let i = 0; i < 200; i++) sum += sea.sway({ ...b, at: (t) => b.at(60 + (t - i * 0.7)) }, i * 0.7)[what]; return sum / 200; };
{ // How boats lie in the water: still ones rock a little; a fast light one leans into a turn to the left, a slow one out of it; one that goes fast lifts its bow; aground nothing moves.
  for (const kind of Object.keys(BOATS)) { const b = boat(kind, () => [250, 80, 0.4]); let most = 0; for (let t = 0; t < 60; t += 0.25) { const s = sea.sway(b, t); most = Math.max(most, Math.abs(s.list)); assert.ok(Math.abs(s.list) < 0.06 && Math.abs(s.trim) < 0.04 && Math.abs(s.up) < 0.15, kind); } assert.ok(most > 0.008, `${kind} rocks`); }
  assert.ok(mean(boat('torpedo_boat', turn(15, 60)), 'list') < -0.08); assert.ok(mean(boat('armoured_gunboat', turn(5.5, 30)), 'list') > 0.02); assert.ok(mean(boat('torpedo_boat', line(15)), 'trim') < -0.03);
  const dry = sea.sway(boat('landing_craft', () => [250, 192, Math.PI / 2]), 3); near(Math.abs(dry.list) + Math.abs(dry.trim) + Math.abs(dry.up), 0, 1e-9, 'aground');
  assert.deepEqual(sea.sway(boat('landing_craft', () => null), 3), { list: 0, trim: 0, up: 0 });
}
{ // Going down: from as it was to the sea bed, never through it.
  for (const kind of Object.keys(BOATS)) { const b = boat(kind, () => [250, 80, 0], { sunk: 10 }); assert.deepEqual(sea.sinking(b, 9), { list: 0, trim: 0, low: 0, done: 0 }); let was = 0; for (let t = 10; t < 60; t += 0.5) { const d = sea.sinking(b, t); assert.ok(d.low >= was - 0.05 && d.low <= 5 - b.size.draught + 1e-9, kind); was = d.low; } assert.ok(was > 2 && sea.sinking(b, 60).done === 1); }
}

const model = new Boat3D('landing_craft', '#b5483a', { version: 'empty' }), craft = boat('landing_craft', line(3), { model }), gun = boat('armoured_gunboat', (t) => (t > 20 ? [300 - 5 * (t - 60), 60, Math.PI] : null), { seed: 2 }), lost = boat('torpedo_boat', (t) => [200 + 14 * (Math.min(t, 40) - 60), 40, 0], { sunk: 40, seed: 3 });
sea.boats = [craft, gun, lost]; sea.torpedoes = [{ at: (t) => (t > 45 && t < 58 ? [100 + 18 * (t - 45), 30, 0] : null), end: 58 }];
const pose = (t) => { const [x, y, a] = craft.at(t); model.update({ pos: [x, y, LEVEL], rot: [Math.cos(a / 2), 0, 0, Math.sin(a / 2)] }); sea.update(t, eye); };
/** Everything that is given to the graphics card, as far as it is used. */
const shown = () => { const all = []; sea.root.traverse((o) => { if (!o.isMesh || !o.visible) return; const g = o.geometry, rows = g.isInstancedBufferGeometry ? g.instanceCount : null; all.push(o.name, rows, g.drawRange.count); if (o.isInstancedMesh) all.push(o.count, ...o.instanceMatrix.array.slice(0, o.count * 16)); else if (rows !== null) for (const a of Object.values(g.attributes)) { if (a.isInstancedBufferAttribute) all.push(...a.array.slice(0, rows * a.itemSize)); } else if (o.name === 'wash') { const n = [...g.index.array.slice(0, g.drawRange.count)]; for (const a of ['position', 'a', 'b']) for (const i of n) all.push(...g.attributes[a].array.slice(i * g.attributes[a].itemSize, (i + 1) * g.attributes[a].itemSize)); } }); all.push(sea.shared.t.value, sea.shared.held.value); assert.ok(all.every((v) => typeof v === 'string' || v === null || !Number.isNaN(v))); return JSON.stringify(all); };
sea.splash({ t: 50, pos: [240, 70], calibre: 75, seed: 1 }); sea.splash({ t: 30, pos: [260, 70], what: 'bomb', seed: 2 }); sea.splash({ t: 49.8, pos: [262, 70], what: 'bullet', seed: 3 }); sea.splash({ t: 49, pos: [262, 70], calibre: 37, seed: 4, seen: () => false });
{ // Forward, then back: the same pictures.
  const times = [0, 5, 21, 30.5, 39, 41.3, 50.1, 50.7, 57, 60, 61.4, 75, 90], first = times.map((t) => { pose(t); return shown(); }); assert.equal(new Set(first).size, times.length);
  times.map((t, i) => [t, i]).reverse().forEach(([t, i]) => { pose(t); assert.equal(shown(), first[i], `at ${t} s`); });
}
{ // Before a splash there is none; after it a few seconds of water in the air; one that is not to be seen never shows.
  const drops = (t) => { pose(t); return Array.from({ length: sea.spray.geometry.instanceCount }, (_, i) => sea.drops.lists[1].array[i * 4 + 1]).filter((k) => k < 1.5); };
  assert.deepEqual(drops(29.9), []); assert.deepEqual(drops(30.5), [0]); assert.deepEqual(drops(49.5), []); assert.deepEqual(drops(50.2).sort(), [0, 1]); assert.deepEqual(drops(62), []);
}
{ // The wash lies on the way the boat went, wider the older it is, and starts at its bow.
  sea.boats = [gun]; sea.torpedoes = []; pose(60); const p = sea.washPos.array, a = sea.washA.array; near(p[3], 300 - 23 * 0.46, 0.2, 'bow'); near(p[4], 60, 1e-4, 'bow');
  let wide = 0; for (let k = 0; k < sea.rows; k++) { const w = Math.abs(p[k * 9 + 1] - p[k * 9 + 7]); assert.ok(w >= wide - 0.01); wide = w; near(p[k * 9 + 4], 60, 1e-3, 'middle'); near(a[k * 12 + 3], 5, k ? 0.05 : 0.6, 'speed'); } assert.ok(wide > 40 && wide < 100);
  pose(24); assert.ok(sea.rows < 14, 'no wash from before it was there');
}
{ // The hold stays dry, and only the hold, however the boat leans; one that has gone down fills.
  sea.boats = [craft]; const inside = (t, p) => { const q = model.frame.localToWorld(new THREE.Vector3(...p)).applyMatrix4(sea.shared.holds.value[0]); return Math.max(Math.abs(q.x), Math.abs(q.y), Math.abs(q.z)) < 1; };
  model.update({ pos: [250, 80, LEVEL], rot: [Math.SQRT1_2, 0, 0, Math.SQRT1_2] }, { list: 0.25, trim: 0.05 }); sea.update(60, eye); assert.equal(sea.shared.held.value, 1);
  const { from: a, to: b, wide, floor } = BOATS.landing_craft.hold; for (const x of [a + 0.1, 0, b - 0.1]) for (const y of [-wide / 2 + 0.1, 0, wide / 2 - 0.1]) { assert.ok(inside(60, [x, y, floor + 0.05])); assert.ok(!inside(60, [x, y + Math.sign(y || 1) * 2, floor])); }
  assert.ok(!inside(60, [8, 0, 0]) && !inside(60, [-5, 0, 0])); sea.boats = [{ ...craft, sunk: 40 }]; sea.update(60, eye); assert.equal(sea.shared.held.value, 0);
}

// ---- the land ----
const fieldOf = async (root, what) => { const { Field } = await from(root)('battle', 'field.js'), g = new (await from(root)('battle', 'replay.js')).Ground(what), T = await from(root)('vendor', 'three.module.min.js'); return new Field(new T.Scene(), what, g, { a: '#b5483a', b: '#3a6ea5' }); };
const dry = await fieldOf(process.argv[2], arena), wet = await fieldOf(process.argv[2], { ...arena, sea: { level: 0 }, heights: arena.heights.map((row, j) => row.map((h) => (j < 24 ? (j - 20) * 0.4 : h + 1.6))) });
{ // Sand at the water, meadow as before away from it.
  const at = (f, x, y) => { const { data, width } = f.land.material.map.image, i = (Math.floor(y / arena.size * width) * width + Math.floor(x / arena.size * width)) * 4; return [...data.slice(i, i + 3)]; };
  let sand = 0, grass = 0; for (let x = 20; x < arena.size; x += 40) { const [r, , b] = at(wet, x, 168); if (r - b > 45 && r > 130) sand += 1; const p = at(wet, x, 700), q = at(dry, x, 700); if (p.every((v, i) => v === q[i])) grass += 1; } assert.ok(sand > 18, `${sand} of sand`); assert.ok(grass > 20, `${grass} as before`);
}
if (process.argv[4]) {        // a battlefield without a sea is painted and lined as in the older viewer
  const old = await fieldOf(process.argv[4], arena), all = (f) => { const list = [Buffer.from(f.land.material.map.image.data)]; f.scene.traverse((o) => { if (o.isMesh) list.push(Buffer.from(o.geometry.attributes.position.array.buffer)); }); return list; }, a = all(old), b = all(dry);
  assert.equal(a.length, b.length); a.forEach((x, i) => assert.ok(x.equals(b[i]), `part ${i} of the field`)); console.log('a dry field is as it was');
}
{ // Ruts lie on the ground and leave out the mouth of a trench.
  const { Field } = await load('battle', 'field.js'), low = { n: 17, cell: 8, size: 128, heights: Array.from({ length: 17 }, () => Array(17).fill(0)), works: [{ kind: 'trench', size: [1.4, 8, 1.5], parts: [[60, 60, 0]] }] };
  const f = Object.assign(Object.create(Field.prototype), { scene: new THREE.Scene(), ground: new Ground(low), ruts: new Map(), view: 'both' }), n = 60, frames = new Float32Array(n * 9); for (let i = 0; i < n; i++) frames.set([40 + i * 0.7, 60, 1, 1, 0, 0, 0, 0, 0], i * 9);
  f._rut({ times: Array.from({ length: n }, (_, i) => i * 0.1) }, { id: 'a1', frames, count: n, gauge: 2, spec: { tracks: { width: 0.4 } } });
  const { geometry: g } = f.ruts.get('a1'), p = g.attributes.position.array, ix = g.index.array; let laid = 0, left = 0; assert.equal(ix.length % 12, 0);
  for (let i = 0; i < ix.length; i += 3) { const [a, b, c] = [ix[i], ix[i + 1], ix[i + 2]]; if (a === b) { left += 1; continue; } laid += 1; for (const [u, v] of [[a, b], [b, c], [c, a]]) for (const k of [0, 0.5]) assert.ok(Math.abs(p[u * 3] * (1 - k) + p[v * 3] * k - 60) > 0.7, 'over the trench'); }
  assert.ok(left >= 4 && left <= 16 && laid > 80, `${laid} laid, ${left} left out`);
}
{ // And none lie on the bed of the sea, where they would show on top of the water.
  const { Field } = await load('battle', 'field.js'), heights = Array.from({ length: 17 }, () => Array.from({ length: 17 }, (_, i) => (i - 8) * 0.25)), low = { n: 17, cell: 8, size: 128, heights, sea: { level: 0 } };
  const f = Object.assign(Object.create(Field.prototype), { scene: new THREE.Scene(), arena: low, ground: new Ground(low), ruts: new Map(), view: 'both' }), n = 60, frames = new Float32Array(n * 9); for (let i = 0; i < n; i++) frames.set([40 + i * 0.7, 60, 1, 1, 0, 0, 0, 0, 0], i * 9);
  f._rut({ times: Array.from({ length: n }, (_, i) => i * 0.1) }, { id: 'a1', frames, count: n, gauge: 2, spec: { tracks: { width: 0.4 } } });
  const { geometry: g } = f.ruts.get('a1'), p = g.attributes.position.array, ix = [...g.index.array], laid = ix.filter((v, i) => ix[i - i % 3] !== ix[i - i % 3 + 1]);
  assert.ok(laid.length > 60 && laid.length < ix.length * 0.6 && laid.every((v) => p[v * 3] > 64), 'ruts under water');
}
console.log('the sea is well');
