// node sweep.mjs VIEWER ['hash'] KIND:VERSION...: what check.py asks about vehicles, as JSON on the output.
// VIEWER is a copy of viewer/ with a package.json beside it that makes its files modules.
//
// Every solid a body is built of is kept apart, with the functions that drew it, so that two that go through each
// other can be named. Two solids touch where an edge of one crosses a face of the other: one that is wholly inside
// another is not found. Parts that never move against each other are not looked at, since plates are laid into plates.
// What nothing holds, a part that floats in the air, is told with the touches.

import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, ...rest] = process.argv.slice(2), onlyHash = rest[0] === 'hash', wanted = rest.slice(onlyHash ? 1 : 0);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href);
const brush = new Proxy({}, { get: () => () => ({}), set: () => true });
globalThis.document = { createElement: () => ({ getContext: () => brush }) };
const THREE = await load('vendor', 'three.module.min.js'), { Kit } = await load('battle', 'shapes.js');

/** Which functions are drawing, without lines (`key`, which stays when a file is edited) and with them (`line`). */
function drawer() {
  const calls = new Error().stack.split('\n').map((row) => row.match(/^\s*at (?:(?:new |Object\.|async )?([\w$]+)(?: \[as \w+\])? \()?.*battle[/\\](\w+)\.js:(\d+)/)).filter((m) => m && !['shapes', 'vehicles', 'drawn', 'machines'].includes(m[2]));
  return { key: [...new Set(calls.filter((m) => m[1]).map((m) => `${m[2]}.${m[1]}`))].join('<') || 'body', line: calls.slice(0, 3).map((m) => `${m[2]}.js:${m[3]}`).join(' < ') };
}
Error.stackTraceLimit = 30;
if (!onlyHash) for (const name of ['add', 'merge']) {
  const old = Kit.prototype[name];
  Kit.prototype[name] = function (...args) { const from = this.pos.length / 3, out = old.apply(this, args); (this.adds ||= []).push({ from, to: this.pos.length / 3, ...drawer() }); return out; };
}
const { geometry } = Kit.prototype;
Kit.prototype.geometry = function (...args) { const g = geometry.apply(this, args); g.userData.adds = this.adds || []; return g; };
const { Vehicle3D, sizeOf } = await load('battle', 'vehicles.js');
const RAD = Math.PI / 180, pose = (up, more = {}) => ({ pos: [0, 0, up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0, ...more });

/** All solids of the meshes that `takes` accepts, as triangles in metres. */
function solids(root, name, takes = () => true) {
  root.updateWorldMatrix(true, true);
  const out = [], v = new THREE.Vector3(), M = new THREE.Matrix4();
  root.traverse((o) => {
    if (!o.isMesh || o.name === 'number' || !takes(o)) return;
    const p = o.geometry.attributes.position, index = o.geometry.index, n = index ? index.count : p.count, called = name(o), adds = o.geometry.userData.adds;
    const parts = called.whole || !adds?.length ? [{ from: 0, to: n, key: '', line: '' }] : adds;
    for (let k = 0; k < (o.isInstancedMesh ? o.count : 1); k++) {
      if (o.isInstancedMesh) { o.getMatrixAt(k, M); M.premultiply(o.matrixWorld); } else M.copy(o.matrixWorld);
      for (const part of parts) {
        const t = [], box = new THREE.Box3();
        for (let i = part.from; i < part.to; i++) { v.fromBufferAttribute(p, index ? index.getX(i) : i).applyMatrix4(M); t.push(v.x, v.y, v.z); box.expandByPoint(v); }
        if (t.length) out.push({ t, box, key: [called.name, part.key].filter(Boolean).join(' '), line: part.line, mesh: o });
      }
    }
  });
  return out;
}

const e1 = new THREE.Vector3(), e2 = new THREE.Vector3(), h = new THREE.Vector3(), s = new THREE.Vector3(), q = new THREE.Vector3();
/** How far along a-b, 0 to 1, it goes through triangle j of T; -1 if it does not. */
function through(ax, ay, az, bx, by, bz, T, j) {
  const dx = bx - ax, dy = by - ay, dz = bz - az;
  e1.set(T[j + 3] - T[j], T[j + 4] - T[j + 1], T[j + 5] - T[j + 2]); e2.set(T[j + 6] - T[j], T[j + 7] - T[j + 1], T[j + 8] - T[j + 2]);
  h.set(dy * e2.z - dz * e2.y, dz * e2.x - dx * e2.z, dx * e2.y - dy * e2.x); const a = e1.dot(h); if (Math.abs(a) < 1e-12) return -1;
  s.set(ax - T[j], ay - T[j + 1], az - T[j + 2]); const u = s.dot(h) / a; if (u < 0 || u > 1) return -1;
  q.crossVectors(s, e1); const w = (dx * q.x + dy * q.y + dz * q.z) / a; if (w < 0 || u + w > 1) return -1;
  const t = e2.dot(q) / a; return t >= 0 && t <= 1 ? t : -1;
}
/** Where the edges of each of two solids go through the faces of the other. */
function crossing(A, B) {
  const out = [], both = A.box.clone().intersect(B.box);
  if (both.isEmpty()) return out;
  both.expandByScalar(1e-4); const { min, max } = both;
  const off = (T, ...at) => [0, 1, 2].some((k) => { const l = ['x', 'y', 'z'][k], c = at.map((i) => T[i + k]); return Math.min(...c) > max[l] || Math.max(...c) < min[l]; });
  for (const [P, Q] of [[A.t, B.t], [B.t, A.t]]) {
    const faces = []; for (let j = 0; j < Q.length; j += 9) if (!off(Q, j, j + 3, j + 6)) faces.push(j);
    if (faces.length) for (let i = 0; i < P.length; i += 9) for (let k = 0; k < 3; k++) {
      const a = i + k * 3, b = i + ((k + 1) % 3) * 3; if (off(P, a, b)) continue;
      for (const j of faces) { const t = through(P[a], P[a + 1], P[a + 2], P[b], P[b + 1], P[b + 2], Q, j); if (t >= 0) out.push([0, 1, 2].map((n) => P[a + n] + (P[b + n] - P[a + n]) * t)); }
    }
  }
  return out;
}

/** The box round what is drawn, without what `skip` names, aerials and stores; and all triangles. */
function measure(root, skip = () => false) {
  const box = new THREE.Box3(), p = new THREE.Vector3(), m = new THREE.Matrix4(); let triangles = 0;
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || skip(o)) return;
    const g = o.geometry, at = g.attributes.position, gone = (g.userData.parts || []).filter((part) => ['aerial', 'stores'].includes(part.name));
    for (let n = 0; n < (o.isInstancedMesh ? o.count : 1); n++) {
      if (o.isInstancedMesh) o.getMatrixAt(n, m); else m.identity(); m.premultiply(o.matrixWorld);
      for (let i = 0; i < at.count; i++) if (!gone.some((part) => i >= part.from && i < part.to)) box.expandByPoint(p.fromBufferAttribute(at, i).applyMatrix4(m));
      triangles += (g.index ? g.index.count : at.count) / 3;
    }
  });
  return { box, triangles };
}

/** The same for the same drawing, in whatever order its solids were added. */
function hash(v) {
  const rows = [];
  v.root.traverse((o) => { if (!o.isMesh) return; const p = o.geometry.attributes.position.array, c = o.geometry.attributes.color?.array; for (let i = 0; i < p.length; i += 9) rows.push([...p.slice(i, i + 9), ...(c ? c.slice(i, i + 3) : [])].map((x) => (Math.round(x * 1e4) / 1e4 || 0)).join()); if (o.isInstancedMesh) rows.push([...o.instanceMatrix.array].map((x) => (Math.round(x * 1e4) / 1e4 || 0)).join()); });
  return createHash('sha256').update(rows.sort().join('\n')).digest('hex').slice(0, 12);
}

function touches(v, size) {
  const under = (group) => { const all = new Set(); group?.traverse((o) => all.add(o)); return all; }, turret = under(v.turret), gun = under(v.gun), turret2 = under(v.turret2), gun2 = under(v.gun2);
  const axles = new Set((v.axles || []).flatMap(({ group }) => [...under(group)])), wheels = new Set((v.axles || []).flatMap((a) => a.wheels.map((w) => w.mesh))), links = new Set([...(v.loops || []).map((l) => l.mesh), ...(v.belts || [])]), men = new Map([...v.crew].map(([who, man]) => [man, who]));
  const name = (o) => (men.has(o) ? { name: `the ${men.get(o)}`, whole: true } : links.has(o) ? { name: 'track', whole: true } : o === v.toothed?.mesh ? { name: 'toothed wheel', whole: true } : o.isInstancedMesh ? { name: 'road wheel', whole: true } : wheels.has(o) ? { name: 'wheel', whole: true } : { name: gun2.has(o) ? 'GUN 2' : turret2.has(o) ? 'TURRET 2' : gun.has(o) ? 'GUN' : turret.has(o) ? 'TURRET' : '' });
  const seen = new Map(), add = (a, b, when) => {
    if (!a.box.intersectsBox(b.box)) return; const points = crossing(a, b); if (!points.length) return;
    const key = `${a.key} X ${b.key}`, was = seen.get(key) || { key, line: `${a.line || a.key} X ${b.line || b.key}`, box: new THREE.Box3(), when: [] };
    for (const p of points) was.box.expandByPoint(new THREE.Vector3(...p)); if (was.when.at(-1) !== when) was.when.push(when); seen.set(key, was);
  };
  const man = (o) => men.has(o), up = size.up;
  // At rest: men against everything, tracks and wheels against the body.
  v.update(pose(up)); const rest = solids(v.root, name);
  rest.forEach((a, i) => { if (man(a.mesh)) rest.forEach((b, j) => { if (!man(b.mesh) || (i < j && a.mesh !== b.mesh)) add(a, b, 'at rest'); }); else if (a.mesh.isInstancedMesh) for (const b of rest) if (!b.mesh.isInstancedMesh && !links.has(b.mesh) && !man(b.mesh)) add(a, b, 'at rest'); });
  // Front wheels from lock to lock, against all but their axles.
  if (size.wheels?.steer) { const others = rest.filter((b) => !axles.has(b.mesh)); for (const steer of [-34, -23, -11, 0, 11, 23, 34]) { v.update(pose(up, { steer: steer * RAD })); for (const a of solids(v.root, name, (o) => wheels.has(o))) for (const b of others) add(a, b, `steer ${steer}`); } }
  // Each gun through its whole arc: it and its turret against the rest, and the gun against its turret.
  for (const [g, T, own, group, keys, words] of [[size.gun, turret, gun, v.turret, ['turret', 'gun'], ''], [size.second, turret2, gun2, v.turret2, ['turret2', 'gun2'], 'second: ']]) {
    if (!g) continue;
    const most = g.traverse >= 180 ? 175 : g.traverse, [low, high] = g.elevation, step = most > 20 ? 5 : most / 4 || 1; v.update(pose(up)); const still = solids(v.root, name, (o) => !T.has(o));
    for (let t = -most; t <= most + 1e-9; t += step) for (const e of [low, 0, high / 2, high]) {
      v.update(pose(up, { [keys[0]]: t * RAD, [keys[1]]: e * RAD })); const moving = solids(group, name), when = `${words}turned ${Math.round(t)} raised ${e}`;
      for (const a of moving) { for (const b of still) add(a, b, when); if (own.has(a.mesh)) for (const b of moving) if (!own.has(b.mesh)) add(a, b, when); }
    }
  }
  v.update(pose(up));
  return [...seen.values(), ...loose(v)].map(({ box, ...more }) => ({ ...more, box: [box.min.x, box.max.x, box.min.y, box.max.y, box.min.z, box.max.z].map((x) => +x.toFixed(3)) }));
}

const tri = new THREE.Triangle(), dot = new THREE.Vector3(), near = new THREE.Vector3();
/** How far point (x, y, z) is from triangle j of T, squared. */
function gapTo(x, y, z, T, j) { tri.a.fromArray(T, j); tri.b.fromArray(T, j + 3); tri.c.fromArray(T, j + 6); return tri.closestPointToPoint(dot.set(x, y, z), near).distanceToSquared(dot); }
const GAP = 0.015;                     // metres: what is no farther apart than this holds together
/** Whether two solids hold each other: they are close, cross, or one may lie inside the other. */
function holds(A, B) {
  const zone = A.box.clone().expandByScalar(GAP).intersect(B.box.clone().expandByScalar(GAP)); if (zone.isEmpty()) return false;
  const { min, max } = zone, off = (T, j) => [0, 1, 2].some((k) => { const l = 'xyz'[k]; return Math.min(T[j + k], T[j + 3 + k], T[j + 6 + k]) > max[l] || Math.max(T[j + k], T[j + 3 + k], T[j + 6 + k]) < min[l]; });
  for (const [P, Q] of [[A.t, B.t], [B.t, A.t]]) {
    const faces = []; for (let j = 0; j < Q.length; j += 9) if (!off(Q, j)) faces.push(j);
    if (faces.length) for (let i = 0; i < P.length; i += 3) if (zone.containsPoint(dot.set(P[i], P[i + 1], P[i + 2]))) for (const j of faces) if (gapTo(P[i], P[i + 1], P[i + 2], Q, j) < GAP * GAP) return true;
  }
  return crossing(A, B).length > 0 || A.box.containsBox(B.box) || B.box.containsBox(A.box);
}

/** Groups of solids that nothing holds to the rest of the vehicle, told as touches are. Men, glass, numbers, axles, wheels and tracks are left out. */
function loose(v) {
  const other = new Set([...v.crew.values(), ...(v.loops || []).map((l) => l.mesh), ...(v.belts || [])]), groups = [], seen = new Map();
  for (const { group } of v.axles || []) group.traverse((o) => other.add(o));
  const left = new Set(solids(v.root, () => ({ name: '' }), (o) => !o.isInstancedMesh && !other.has(o) && o.name !== 'glass' && o.geometry.userData.adds));
  while (left.size) {
    const [first] = left, group = [first]; left.delete(first);
    for (let i = 0; i < group.length; i++) for (const b of left) if (holds(group[i], b)) { group.push(b); left.delete(b); }
    groups.push(group);
  }
  for (const group of groups.sort((a, b) => b.length - a.length).slice(1)) {
    const key = `LOOSE ${group[0].key}`, was = seen.get(key) || { key, line: `LOOSE, nothing holds it: ${group[0].line || group[0].key}`, box: new THREE.Box3(), when: ['at rest'] };
    for (const g of group) was.box.union(g.box); seen.set(key, was);
  }
  return [...seen.values()];
}

/** By direction, how far down a gun can point with some air round its line of fire, 10 cm for a big one: [degrees left, lowest], null if it is blocked. */
function clear(v, size) {
  const out = {}, ray = new THREE.Raycaster(); ray.far = 8;
  for (const [what, g, turret, gun] of [['gun', size.gun, v.turret, v.gun], ['second', size.second, v.turret2, v.gun2]]) {
    if (!g || !v.body) continue;
    const ways = g.traverse >= 180 ? Array.from({ length: 24 }, (_, i) => i * 15 - 180) : [-1, -0.5, 0, 0.5, 1].map((k) => k * g.traverse), was = [turret.rotation.z, gun.rotation.y], from = Math.min(0.4, g.length * 0.5), air = Math.min(0.1, 0.03 + g.calibre / 1000);
    out[what] = ways.map((t) => {
      let lowest = null; turret.rotation.z = t * RAD;
      for (let e = 0; e >= g.elevation[0] - 8; e--) {
        gun.rotation.y = -e * RAD; v.root.updateMatrixWorld(true);
        const hit = [[0, 0], [air, 0], [-air, 0], [0, -air]].some(([y, z]) => { const a = gun.localToWorld(new THREE.Vector3(from, y, z)); ray.set(a, gun.localToWorld(new THREE.Vector3(from + 1, y, z)).sub(a)); return ray.intersectObjects([v.body, ...(v.loops || []).map((l) => l.mesh)], false).length; });
        if (hit) break; lowest = e;
      }
      return [t, lowest];
    });
    [turret.rotation.z, gun.rotation.y] = was;
  }
  return out;
}

const told = {};
for (const what of wanted) {
  const [kind, version] = what.split(':'), size = sizeOf(kind, version), v = new Vehicle3D(kind, '#b5483a', { version });
  v.update(pose(size.up));
  const { triangles } = measure(v.root);
  told[what] = { triangles, hash: hash(v) };
  if (onlyHash) continue;
  const inside = (group) => { const all = new Set(); group?.traverse((o) => all.add(o)); return all; }, gone = inside(size.over ? v.gun : v.turret), gone2 = inside(v.gun2);
  const { box } = measure(v.root, (o) => o.name === 'man' || (size.gun && gone.has(o)) || gone2.has(o)), long = box.getSize(new THREE.Vector3());
  Object.assign(told[what], { drawn: [long.x, long.y, long.z], ground: box.min.z, size: { length: size.lengths?.[version] ?? size.length, width: size.width, height: size.heights?.[version] ?? size.height, name: size.name, gun: size.gun, second: size.second, armour: size.armour, men: size.seats.filter((s) => !s.only || s.only === version).map((s) => s.who) }, touches: touches(v, size), clear: clear(v, size) });
}
console.log(JSON.stringify(told));
