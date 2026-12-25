// The field works of a battle (docs/battle-works-contracts.md): puts the models of fortifications.js where the
// arena has them and shows what has become of them. Everything follows from the time shown.
//
// A part of a work is [x, y, heading], `heading` the way it faces; `size` is [deep, long, high]. The models of what is
// long run along x with their front on +y, so they are turned a quarter to the right of that; a bunker looks along +x as here.

import { barbedWire, bunker, obstacles, openGround, sandbagWall, trench } from './fortifications.js';

const TURN = Math.PI / 2, FALL_S = 0.7, FAR = 2.2, AJAR = 0.8;

/** The middle line of a trench, from its left end to its right one as one looks out of it, so that its front is on the left. */
export function trenchLine(work) {
  const half = work.size[1] / 2, end = ([x, y, a], left) => [x - left * half * Math.sin(a), y + left * half * Math.cos(a)], parts = [...work.parts].reverse();
  const line = [end(parts[0], 1)];
  for (let i = 1; i < parts.length; i++) {           // one point where two pieces meet
    const a = end(parts[i - 1], -1), b = end(parts[i], 1);
    line.push([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
  }
  line.push(end(parts[parts.length - 1], -1));
  return line;
}

/** The model of one part, or of all parts at once: {root, mouths, set(states)}; a state is {k, way, state}. */
const each = (make) => (work, seed, ground) => work.parts.map(([x, y, heading], n) => ({ parts: [n], ...make(work, { at: [x, y], heading, seed: seed + n }, ground) }));
const long = (build) => each((work, where, ground) => {
  const model = build({ ...where, heading: where.heading - TURN, length: work.size[1] }, ground);
  return { model, set: ([{ k, way }]) => model.show({ flat: k, way }) };
});
const row = (kind) => (work, seed, ground) => {
  const model = obstacles({ kind, places: work.parts, seed }, ground);
  return [{ parts: work.parts.map((_, n) => n), model, set: (states) => model.show(states.map(({ k, way }) => (k ? { k, way, far: FAR } : null))) }];
};
const BUILD = {
  wall: long(sandbagWall),
  wire: long(barbedWire),
  hedgehogs: row('hedgehog'),
  teeth: row('tooth'),
  trench: (work, seed, ground) => [{ parts: [], model: trench({ points: trenchLine(work), step: 1, seed }, ground), set() {} }],
  bunker: each((work, where, ground) => {
    const model = bunker({ ...where, long: work.size[0], wide: work.size[1] }, ground);
    return { model, set: ([{ state }]) => model.show({ state: state === 'broken' ? 'ruined' : state, door: AJAR }) };
  }),
};

export class Works3D {
  /** `land`: the mesh of the ground, which is opened over the trenches. */
  constructor(scene, replay, ground, arena, land = null) {
    this.replay = replay; this.pieces = [];
    (arena.works || []).forEach((work, w) => {
      if (!BUILD[work.kind]) return;                // a kind this viewer does not know
      for (const piece of BUILD[work.kind](work, w * 31 + 1, ground)) {
        scene.add(piece.model.root);
        this.pieces.push({ id: work.id, shown: null, ...piece });
      }
    });
    const mouths = this.pieces.flatMap((p) => p.model.mouths);
    if (land && mouths.length) land.geometry = openGround(land.geometry, mouths);
  }

  update(t) {
    for (const piece of this.pieces) {
      const states = piece.parts.map((n) => this._state(piece.id, n, t)), key = states.map((s) => `${s.state} ${s.k}`).join();
      if (key === piece.shown) continue;
      piece.shown = key; piece.set(states);
    }
  }

  /** What has become of a part: `k` from 0 whole to 1 down or blown aside, `way` the direction it went: away from the side whose doing it was. */
  _state(id, n, t) {
    const { state, t: since, by } = this.replay.workAt(id, n, t), who = by ? this.replay.who(by) : null;
    return { state, k: state === 'broken' ? Math.min(1, Math.max(0.05, (t - since) / FALL_S)) : 0, way: who && who.side === 'b' ? Math.PI : 0 };
  }
}
