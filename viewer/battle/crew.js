// The men who serve a gun, in an open turret or behind a shield, and those who
// run from a machine they have left. They are the infantry's man (squads.js),
// each pose baked into one solid and kept, so a man costs one draw whatever he does.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { P_AT, manGeometry, posture } from './squads.js';

const { HZ, LX, LY, LZ, RX, RY, RZ, SIZE, TWIST, HEAD } = P_AT;
const BRASS = '#b08a3c', STEEL = '#2b2a26';

// hips, lean, thighs (left, right), knees, roll, lying, splay, twist, head; then each hand [x, y, z].
const POSES = {
  // standing in an open turret
  look: [[0.81, 0.02, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.09, 0, -0.02], [0.17, 0.08, 1.45], [0.17, -0.08, 1.45], 'glasses'],
  lay: [[0.81, 0.3, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.1, 0, -0.12], [0.45, 0.13, 1.14], [0.45, -0.13, 1.1]],
  // kneeling behind a shield
  peer: [[0.5, 0.1, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, -0.05], [0.21, 0.08, 1.14], [0.21, -0.08, 1.14], 'glasses'],
  sight: [[0.5, 0.34, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, -0.18], [0.44, 0.17, 0.86], [0.43, -0.1, 0.9]],
  hold: [[0.5, 0.14, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, 0.1], [0.34, 0.1, 0.8], [0.22, -0.17, 0.82], 'shell'],
  reach: [[0.47, 0.95, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.16, 0, -0.2], [0.56, 0.12, 0.34], [0.54, -0.14, 0.34]],
  ram: [[0.5, 0.56, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.16, 0, -0.1], [0.66, 0.07, 0.86], [0.5, -0.14, 0.86], 'ramming'],
  flinch: [[0.46, 0.42, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0.55, 0.45], [0.22, 0.17, 1.13], [0.22, -0.17, 1.13]],
  // under fire
  duck: [[0.27, 1.22, -1.75, -1.45, 2.55, 2.45, 0, 0, 0.22, 0, 0.1], [0.56, 0.14, 0.62], [0.56, -0.14, 0.62]],
  // lost in an open turret: sat against the wall
  slump: [[0.2, -0.3, -1.45, -1.25, 0.9, 0.5, 0.12, 0, 0.2, 0, 0.75], [0.2, 0.28, 0.12], [0.3, -0.24, 0.14]],
  // getting away from a machine: the two halves of a stride
  run0: [[0.77, 0.36, -0.85, 0.6, 0.45, 1.25, 0, 0, 0.04, 0, -0.1], [0.02, 0.29, 0.95], [0.5, -0.26, 1.05]],
  run1: [[0.77, 0.36, 0.6, -0.85, 1.25, 0.45, 0, 0, 0.04, 0, -0.1], [0.5, 0.26, 1.05], [0.02, -0.29, 0.95]],
};

/** A round of a calibre in millimetres: case and shot, lying along x with its middle at the origin. */
export function round(kit, calibre, place) {
  const c = calibre / 1000, r = Math.max(0.022, c * 0.62), long = 0.16 + c * 4.2;
  const put = (x, r0, r1, l, color) => kit.rod(r0, r1, l, color, place.clone().multiply(at(x)), 8);
  put(-long * 0.19, r, r, long * 0.62, BRASS);
  put(-long * 0.52, r * 1.15, r * 1.15, long * 0.06, BRASS);
  put(long * 0.2, r * 0.82, r * 0.82, long * 0.16, '#3d4032');
  put(long * 0.39, r * 0.82, r * 0.2, long * 0.22, '#3d4032');
  return long;
}

/** Every pose `crewGeometry` knows. */
export const CREW_POSES = [...Object.keys(POSES), 'fallen', 'fallen_back'];

const cache = new Map(), row = new Float32Array(SIZE);

/** One man in `pose` with his side's colour, as a solid with its feet at the origin, facing +x. */
export function crewGeometry(color, pose, calibre = 75) {
  const holds = POSES[pose] && POSES[pose][3], key = `${color}|${pose}|${holds ? calibre : ''}`;
  let out = cache.get(key);
  if (out) return out;
  if (pose === 'fallen' || pose === 'fallen_back') {
    posture(row, 4, 'rifle', 0, 0, false, { a: 0.15, b: 0.2, way: pose === 'fallen' ? 0 : 1 });
    out = manGeometry(color, row);
  } else {
    const [body, left, right] = POSES[pose];
    row.fill(0);
    posture(row, 0, 'rifle', 0, 0, false, { a: 0, b: 0 });
    row.set(body.slice(0, 9), HZ);
    row[TWIST] = body[9]; row[HEAD] = body[10];
    row[LX] = left[0]; row[LY] = left[1]; row[LZ] = left[2]; row[RX] = right[0]; row[RY] = right[1]; row[RZ] = right[2];
    out = manGeometry(color, row);
    if (holds) out = withThing(out, holds, calibre);
  }
  cache.set(key, out);
  return out;
}

/** What he has in his hands. */
function withThing(man, holds, calibre) {
  const kit = new Kit().merge(man, new THREE.Matrix4());
  if (holds === 'glasses') {
    const [x, z] = row[HZ] > 0.6 ? [0.2, 1.49] : [0.24, 1.18];
    for (const y of [0.042, -0.042]) kit.rod(0.028, 0.036, 0.11, STEEL, at(x, y, z), 6);
    kit.box(0.04, 0.09, 0.025, STEEL, at(x - 0.01, 0, z));
  } else if (holds === 'shell') round(kit, calibre, at(0.34, -0.03, 0.87, 0, -0.1, 0.25));
  else round(kit, calibre, at(0.76, -0.02, 0.89));
  return kit.geometry();
}
