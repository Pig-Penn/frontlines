// The planes of a battle: planes.js draws them, this shows each as the files have it at any moment, with a shadow on the
// ground below it, the bombs that fall and what trails behind it. All of it follows from the time, as everything here.

import * as THREE from '../vendor/three.module.min.js';
import { Plane3D, storeMesh } from './planes.js';
import { pixels } from './shapes.js';
import { lastAt } from './replay.js';

const LAG = 0.12;              // seconds over which its turns are taken, for the rudders
const BOMBS = 12;              // that fall at once, at most
const SUN = [-0.35, -0.25];    // metres its shadow is off to a side for each metre up
const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);
const FORWARD = new THREE.Vector3(1, 0, 0);

/** The soft shadow of a plane as it stands: its own shape from above, on a sheet that lies where the plane has it. */
function shadowOf(model) {
  const N = 128, FINE = 2 * N, tris = [], box = new THREE.Box3(), v = new THREE.Vector3(), back = new THREE.Matrix4();
  model.root.updateMatrixWorld(true); back.copy(model.frame.matrixWorld).invert();
  model.frame.traverseVisible((o) => {
    if (!o.isMesh || o.name === 'blur') return;
    const at = o.geometry.attributes.position, thin = (o.geometry.userData.parts || []).filter((q) => q.name === 'aerial');
    for (let i = 0; i < Math.min(at.count, o.geometry.drawRange.count); i++) {
      if (thin.some((q) => i >= q.from && i < q.to)) continue;
      box.expandByPoint(v.fromBufferAttribute(at, i).applyMatrix4(o.matrixWorld).applyMatrix4(back)); tris.push(v.x, v.y);
    }
  });
  const size = box.getSize(new THREE.Vector3()).multiplyScalar(1.06), mid = box.getCenter(new THREE.Vector3()), full = new Uint8Array(FINE * FINE);
  const px = (k) => ((tris[k] - mid.x) / size.x + 0.5) * FINE, py = (k) => ((tris[k + 1] - mid.y) / size.y + 0.5) * FINE;
  for (let k = 0; k < tris.length; k += 6) {
    const a = [px(k), py(k)], b = [px(k + 2), py(k + 2)], c = [px(k + 4), py(k + 4)], side = (p, q, x, y) => (q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]);
    const [x0, x1, y0, y1] = [Math.min(a[0], b[0], c[0]), Math.max(a[0], b[0], c[0]), Math.min(a[1], b[1], c[1]), Math.max(a[1], b[1], c[1])].map(Math.floor);
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const e = side(a, b, x + 0.5, y + 0.5), f = side(b, c, x + 0.5, y + 0.5), g = side(c, a, x + 0.5, y + 0.5);
      if ((e >= 0 && f >= 0 && g >= 0) || (e <= 0 && f <= 0 && g <= 0)) full[y * FINE + x] = 1;
    }
  }
  const map = pixels(N, (i, j) => {
    let n = 0; for (let y = 2 * j - 2; y < 2 * j + 4; y++) for (let x = 2 * i - 2; x < 2 * i + 4; x++) if (x >= 0 && y >= 0 && x < FINE && y < FINE) n += full[y * FINE + x];
    return [12, 12, 10, 255 * n / 36];
  });
  return { map, sheet: new THREE.PlaneGeometry(size.x, size.y).translate(mid.x, mid.y, 0) };
}

export class Aircraft {
  constructor(scene, replay, ground, colors) {
    Object.assign(this, { scene, replay, ground, planes: new Map(), then: { pos: [0, 0, 0], rot: [1, 0, 0, 0] } });
    if (!replay.planes.size) return;
    const shadows = new Map();          // one for each kind of plane
    for (const u of replay.planes.values()) {
      const kind = u.spec.kind_id, size = u.spec.kind, model = new Plane3D(kind, colors[u.side], { id: u.id, version: u.spec.stores || 'standard' });
      if (!shadows.has(kind)) shadows.set(kind, shadowOf(model));
      const { map, sheet } = shadows.get(kind), shadow = new THREE.Mesh(sheet, new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -7, polygonOffsetUnits: -7 }));
      const handle = new THREE.Mesh(new THREE.BoxGeometry(size.length + 4, size.span + 4, 7), new THREE.MeshBasicMaterial({ visible: false }));
      handle.userData.unit = u.id; model.root.add(handle);
      scene.add(model.root, shadow);
      this.planes.set(u.id, { u, model, shadow, handle, shown: false });
    }
    this.bombs = Array.from({ length: BOMBS }, () => { const m = storeMesh('bomb'); m.visible = false; scene.add(m); return m; });
  }

  get handles() { return [...this.planes.values()].filter((p) => p.shown).map((p) => p.handle); }

  shown(id) { return !!this.planes.get(id)?.shown; }

  /** `poses`: id -> the pose object to fill, which the camera and the names use too. */
  update(t, view, poses) {
    const { replay, ground, then } = this;
    for (const [id, p] of this.planes) {
      const { u, model, shadow } = p, pose = replay.pose(id, t, poses.get(id)), c = replay.condition(id, t);
      p.shown = model.root.visible = shadow.visible = replay.drawn(view, id, t);
      if (!p.shown) continue;
      const wreck = u.crashed !== null && t >= u.crashed, before = replay.pose(id, Math.max(0, t - LAG), then), turn = wreck ? [0, 0, 0] : turned(before.rot, pose.rot);
      const engine = c.parts.engine, runs = !wreck && engine !== 'out';
      model.update({ pos: pose.pos, rot: pose.rot, prop: runs ? t * 47 : 0.6, spin: runs ? 1 : 0, aileron: clamp(turn[0] / LAG / 2, -1, 1), elevator: clamp(-turn[1] / LAG / 0.7, -1, 1), rudder: clamp(turn[2] / LAG / 0.5, -1, 1),
        ...this._rear(u, t, pose) }, {
        stores: replay.storesLeft(id, t), holes: clamp(replay.holesAt(id, t), 0, 1), bent: wreck, crew: !wreck,
        tips: [c.parts.wing_l === 'out', c.parts.wing_r === 'out'].reduce((s, lost, i) => (lost ? (s ? 'both' : ['left', 'right'][i]) : s), ''),
        burn: c.fire !== null && c.fire !== undefined ? clamp((t - c.fire) / 25, 0, wreck ? 1 : 0.5) : wreck ? clamp((t - u.crashed) / 12, 0, 1) : 0 });
      const high = pose.pos[2] - ground.height(pose.pos[0], pose.pos[1]), x = pose.pos[0] + SUN[0] * high, y = pose.pos[1] + SUN[1] * high;
      if (wreck) { shadow.visible = false; continue; }
      shadow.position.set(x, y, ground.height(x, y) + 0.25);
      const [w, a, b, d] = pose.rot, n = ground.normal(x, y);
      shadow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(...n)).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.atan2(2 * (a * b + w * d), 1 - 2 * (b * b + d * d))));
      const flat = Math.abs(1 - 2 * (a * a + b * b));          // seen from the sun, a banked plane is narrow
      shadow.scale.y = Math.max(0.25, flat);
      shadow.material.opacity = 0.62 - 0.27 * clamp(high / 220, 0, 1);
    }
    this._bombs(t, view);
  }

  /** The gunner at the back follows whom he fires at. */
  _rear(u, t, pose) {
    const e = u.rear[lastAt(u.rear, t)];
    if (!e || t - e.t > 1.5) return {};
    const [w, x, y, z] = pose.rot, v = this.replay.pose(e.at, t).pos.map((c, i) => c - pose.pos[i]);
    const tx = 2 * (-y * v[2] + z * v[1]), ty = 2 * (-z * v[0] + x * v[2]), tz = 2 * (-x * v[1] + y * v[0]);          // into its own axes
    const a = v[0] + w * tx - y * tz + z * ty, b = v[1] + w * ty - z * tx + x * tz, c = v[2] + w * tz - x * ty + y * tx;
    return { rear: Math.atan2(-b, -a), rearUp: Math.atan2(c, Math.hypot(a, b)) };
  }

  _bombs(t, view) {
    const { replay } = this;
    let n = 0;
    for (const shell of replay.bombs) {
      if (n >= BOMBS) break;
      const at = replay.shellAt(shell, t);
      if (!at || !replay.shown(view, shell.by, shell.t)) continue;
      const next = replay.path(shell, t - shell.t + 0.05), mesh = this.bombs[n++], carried = this.planes.get(shell.by)?.model.stores[0]?.kind || 'bomb', way = new THREE.Vector3(next[0] - at[0], next[1] - at[1], next[2] - at[2]);
      if (mesh.userData.kind !== carried) { mesh.geometry = storeMesh(carried).geometry; mesh.userData.kind = carried; }          // as large as those under its wings
      mesh.position.set(...at); mesh.quaternion.setFromUnitVectors(FORWARD, way.normalize()); mesh.visible = true;
    }
    for (; n < (this.bombs || []).length; n++) this.bombs[n].visible = false;
  }
}

/** How far one turned from q to r, about its own axes (radians: rolling right, nose down, nose left). */
function turned([a, b, c, d], [w, x, y, z]) {
  const s = a * w + b * x + c * y + d * z < 0 ? -2 : 2;
  return [s * (a * x - b * w - c * z + d * y), s * (a * y + b * z - c * w - d * x), s * (a * z - b * y + c * x - d * w)];
}
