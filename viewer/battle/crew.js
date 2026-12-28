// The men who serve a gun, in an open turret or behind a shield, and those who
// run from a machine they have left. They have the infantry's skeleton (squads.js)
// and clothes of their own (men.js), each pose baked into one solid and kept, so a
// man costs one draw whatever he does.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { P_AT, manGeometry, posture, settle, stride } from './squads.js';

const { HZ, LX, LY, LZ, RX, RY, RZ, SIZE, TWIST, HEAD } = P_AT;
const BRASS = '#b08a3c', STEEL = '#2b2a26';

// hips, lean, thighs (left, right), knees, roll, lying, splay, twist, head; then each hand [x, y, z].
const POSES = {
  // standing in an open turret
  look: [[0.81, 0.02, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.09, 0, -0.02], [0.17, 0.08, 1.465], [0.17, -0.08, 1.465], 'glasses'],
  lay: [[0.81, 0.3, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.1, 0, -0.12], [0.45, 0.13, 1.14], [0.45, -0.13, 1.1]],
  // kneeling behind a shield
  peer: [[0.53, 0.1, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.13, 0, -0.05], [0.21, 0.08, 1.185], [0.21, -0.08, 1.185], 'glasses'],
  sight: [[0.53, 0.34, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, -0.18], [0.44, 0.17, 0.86], [0.43, -0.1, 0.9]],
  hold: [[0.53, 0.14, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0, 0.1], [0.34, 0.1, 0.8], [0.22, -0.17, 0.82], 'shell'],
  reach: [[0.5, 0.95, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.16, 0, -0.2], [0.56, 0.12, 0.34], [0.54, -0.14, 0.34]],
  ram: [[0.53, 0.56, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.16, 0, -0.1], [0.66, 0.07, 0.86], [0.5, -0.14, 0.86], 'ramming'],
  flinch: [[0.49, 0.42, -1.4, 0.18, 1.4, 1.6, 0, 0, 0.14, 0.55, 0.45], [0.22, 0.17, 1.13], [0.22, -0.17, 1.13]],
  // under fire
  duck: [[0.27, 1.22, -1.75, -1.45, 2.55, 2.45, 0, 0, 0.22, 0, 0.1], [0.56, 0.14, 0.62], [0.56, -0.14, 0.62]],
  // lost in an open turret: sat against the wall
  slump: [[0.2, -0.3, -1.45, -1.25, 0.9, 0.5, 0.12, 0, 0.2, 0, 0.75], [0.2, 0.28, 0.12], [0.3, -0.24, 0.14]],
  // sitting in a vehicle, and standing at a machine gun on a post (vehicles.js)
  drive: [[0.38, -0.06, -1.62, -1.66, 1.66, 1.72, 0, 0, 0.12, 0, 0.02], [0.3, 0.15, 0.68], [0.3, -0.15, 0.68]],
  ride: [[0.38, -0.1, -1.64, -1.62, 1.8, 1.72, 0, 0, 0.1, 0, 0.04], [0.34, 0.12, 0.5], [0.36, -0.1, 0.5]],
  crouch: [[0.2, -0.02, -1.72, -1.72, 0.62, 0.62, 0, 0, 0.1, 0, 0.0], [0.32, 0.07, 0.34], [0.32, -0.07, 0.34]],          // on the floor of a low hull
  post: [[0.81, 0.12, -0.2, 0.2, 0.14, 0.06, 0, 0, 0.12, 0, -0.04], [0.52, 0.03, 1.19], [0.3, -0.03, 1.15]],
  serve: [[0.81, 0.12, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.12, 0, 0.0], [0.34, 0.1, 1.11], [0.22, -0.17, 1.13], 'shell'],          // standing with the next round
  swing: [[0.81, 0.06, -0.1, 0.12, 0.1, 0.04, 0, 0, 0.11, 0, -0.02], [0.33, 0.04, 1.42], [0.33, -0.04, 1.42]],          // close behind a gun that he walks round with
  grip: [[0.2, 0.1, -1.72, -1.72, 0.62, 0.62, 0, 0, 0.1, 0, 0.0], [0.45, 0.04, 0.62], [0.45, -0.04, 0.62]],
  levers: [[0.2, -0.06, -1.72, -1.72, 0.62, 0.62, 0, 0, 0.1, 0, 0.04], [0.47, 0.11, 0.58], [0.47, -0.11, 0.58]],
  watch: [[0.81, 0.06, -0.14, 0.14, 0.12, 0.04, 0, 0, 0.09, 0, 0.02], [0.27, 0.2, 1.2], [0.27, -0.2, 1.2]],
  // a loader standing in a casemate: down to the rounds, then in at the breech (casemates.js)
  stoop: [[0.74, 0.95, -0.55, -0.3, 0.9, 0.7, 0, 0, 0.16, 0, -0.45], [0.55, 0.12, 0.6], [0.55, -0.14, 0.6]],
  thrust: [[0.78, 0.5, -0.45, 0.2, 0.45, 0.1, 0, 0, 0.14, 0, -0.15], [0.66, 0.07, 0.9], [0.5, -0.14, 0.9], 'ramming'],
};
/** Who sits or stands in a machine: every seat, floor and ring is fitted to a man with legs this much shorter than an infantryman's. */
const INSIDE = new Set(['look', 'lay', 'drive', 'ride', 'crouch', 'post', 'serve', 'swing', 'grip', 'levers', 'watch', 'stoop', 'thrust', 'duck', 'slump']), SHORT = 0.94;
/** Moving a gun by hand, a whole stride each: at its wheels, and at its trail. */
export const STRIDE = 8;
for (const [name, lean, x, y, z] of [['shove', 0.62, 0.58, 0.05, 0.72], ['heave', 0.46, 0.48, 0.07, 0.77]]) {
  for (let i = 0; i < STRIDE; i++) {
    const a = i / STRIDE * Math.PI * 2, s = Math.sin(a), c = Math.cos(a);
    POSES[`${name}${i}`] = [[0.785, lean, 0.1 + 0.42 * s, 0.1 - 0.42 * s, 0.34 + 0.6 * Math.max(0, -c), 0.34 + 0.6 * Math.max(0, c), 0, 0, 0.06, 0, 0.06], [x, y, z], [x, -y, z]];
  }
}

/** Getting away from a machine at so many metres a second: a whole stride, one pose after the other. */
export const RUN_SPEED = 4.2;
export const RUN = Array.from({ length: 10 }, (_, i) => `run${i}`);
RUN.forEach((name, i) => {
  const c = Math.cos(i / RUN.length * Math.PI * 2), arm = (side, k) => [0.2 + 0.26 * k, side * 0.25, 1.02 + 0.08 * k];
  // His legs are put in place by `stride`; each arm swings against its leg, and his chest turns with them.
  POSES[name] = [[0.825, 0.3, 0, 0, 0, 0, 0, 0, 0.04, 0, -0.1, 0.24 * c], arm(1, -c), arm(-1, c)];
});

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

/** Who takes which pose: every figure `crewGeometry` is asked for. */
export const CREW_POSES = {
  tanker: ['lay', 'serve', 'stoop', 'thrust', 'watch', 'duck', 'slump', ...RUN, 'fallen'], 'tank commander': ['look', 'duck', 'slump'],
  gunner: ['sight', 'duck', 'fallen', ...RUN], loader: ['hold', 'reach', 'ram', 'flinch', 'duck', 'fallen_back'], 'gun commander': ['peer', 'duck', 'fallen'],
};

/** How the man in a seat is dressed: at a gun on its mount, or in a tank or car. */
export function dressOf(seat, fixed) {
  if (!fixed) return seat === 'commander' ? 'tank commander' : 'tanker';
  return seat === 'commander' ? 'gun commander' : seat === 'loader' ? 'loader' : 'gunner';
}

const cache = new Map(), row = new Float32Array(SIZE);

/** One man in `pose` and `dress` with his side's colours, as a solid with its feet at the origin, facing +x. */
export function crewGeometry(color, pose, dress, calibre = 75) {
  const holds = POSES[pose] && POSES[pose][3], key = `${color}|${pose}|${dress}|${holds ? calibre : ''}`;
  let out = cache.get(key);
  if (out) return out;
  if (pose === 'fallen' || pose === 'fallen_back') {
    posture(row, 4, 'rifle', 0, 0, false, { a: 0.15, b: 0.2, way: pose === 'fallen' ? 0 : 1 });
    out = manGeometry(color, row, { dress });
  } else {
    const [body, left, right] = POSES[pose], legs = INSIDE.has(pose) ? SHORT : 1;
    row.fill(0);
    posture(row, 0, 'rifle', 0, 0, false, { a: 0, b: 0 });
    row.set(body.slice(0, 9), HZ);
    row[TWIST] = body[9]; row[HEAD] = body[10];
    row[LX] = left[0]; row[LY] = left[1]; row[LZ] = left[2]; row[RX] = right[0]; row[RY] = right[1]; row[RZ] = right[2];
    if (RUN.includes(pose)) { row[P_AT.TURN] = body[11]; settle(stride(row, RUN.indexOf(pose) / RUN.length, RUN_SPEED), 0.06); }
    else if (/^(shove|heave)/.test(pose)) settle(row, 0.03, legs);
    else if (/^(stoop|thrust)$/.test(pose)) settle(row, Infinity, legs);          // bent legs, and the boots stay on the floor
    else if (!dress.startsWith('tank')) settle(row, Infinity, legs);       // he is on the ground, not on a turret's floor
    out = manGeometry(color, row, { dress, legs });
    if (holds) out = withThing(out, holds, calibre);
  }
  cache.set(key, out);
  return out;
}

/** What he has in his hands. */
function withThing(man, holds, calibre) {
  const kit = new Kit().merge(man, new THREE.Matrix4());
  if (holds === 'glasses') {
    const [x, z] = row[HZ] > 0.6 ? [0.2, 1.505] : [0.24, 1.225];
    for (const y of [0.042, -0.042]) kit.rod(0.028, 0.036, 0.11, STEEL, at(x, y, z), 6);
    kit.box(0.04, 0.09, 0.025, STEEL, at(x - 0.01, 0, z));
  } else if (holds === 'shell') round(kit, calibre, at(0.34, -0.03, row[HZ] > 0.6 ? 1.18 : 0.87, 0, -0.1, 0.25));
  else round(kit, calibre, at(0.76, -0.02, 0.89));
  return kit.geometry();
}
