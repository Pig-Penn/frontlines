// The gun carrier of the second faction (vehicles.js), a half-track (halftrack.js) with a flat deck and
// on it a quick-firing gun behind a shield, which turns all the way round with the two men who serve it.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { SOOTY, chest, pipe, slab } from './coachwork.js';
import { REAR, RIM, SIDE, chassis, sides, wall } from './halftrack.js';
import { rivetRing, rivets } from './riveted.js';
import { round } from './crew.js';
import { GUN, TURRET } from './weather.js';

const BACK = -0.2, EDGE = 1.07;

export function gunboat(m, kit, panes) {
  const { c, line } = chassis(m, kit, panes), { gun, seats } = m.size, [gx, , gz] = gun.at, deck = seats.find((s) => s.on).z;
  sides(m, kit, c, [[0.8, RIM], [-0.05, RIM], [BACK, 1.6]]);
  // The wall behind the cab, and the deck over the tracks with a rim of rivets, and boxes at its corners.
  const long = BACK - REAR, mid = (BACK + REAR) / 2;
  wall(m, kit, BACK + 0.015, 1.6);
  kit.handled(() => kit.box(long, 2 * EDGE, 0.04, c(0.8), at(mid, 0, deck - 0.02))); kit.box(long - 0.1, 1.3, deck - 0.7, c(0.6), at(mid, 0, (deck + 0.66) / 2));
  for (const s of [1, -1]) {
    kit.box(long, 0.025, 0.09, c(1.08), at(mid, s * (EDGE + 0.005), deck - 0.03)); rivets(kit, [[REAR + 0.06, s * (EDGE + 0.018), deck - 0.03], [BACK - 0.04, s * (EDGE + 0.018), deck - 0.03]], [0, s, 0], line, 0.17, 0.026);
    chest(kit, REAR + 0.13, s * 0.78, deck, [0.2, 0.5, 0.26], '#4d5338', '#565d40'); chest(kit, BACK - 0.12, s * 0.74, deck, [0.2, 0.5, 0.3], '#4d5338', '#565d40');
  }
  for (let i = 0; i < 7; i++) kit.box(long - 0.1, 0.02, 0.008, c(0.95), at(mid, (i - 3) * 0.3, deck - 0.003));
  kit.box(0.03, 2 * EDGE, 0.16, c(0.95), at(REAR, 0, deck - 0.08));
  // Rounds ready in a rack along the wall, and the ring the mount turns on.
  kit.box(0.14, 0.8, 0.06, DARK, at(BACK - 0.08, 0, deck + 0.03)); for (let i = -4; i <= 4; i++) round(kit, gun.calibre, at(BACK - 0.08, i * 0.085, deck + 0.2, 0, -Math.PI / 2, 0));
  kit.post(0.255, 0.25, 0.04, c(0.7), at(gx, 0, deck + 0.02), 22); rivetRing(kit, gx, 0, deck + 0.02, 0.25, 10, line);

  // The mount: a post, two cheeks, a shield with wings bent back, the gunner's wheel and his sight.
  const t = new Kit(), z = deck - gz, S = 0.42, foot = -0.66, head = 0.42, x = (h) => S - (h - foot) * 0.12;
  t.post(0.2, 0.13, 0.5, c(0.85), at(0, 0, z + 0.29), 16).box(0.3, 0.33, 0.05, c(0.8), at(0, 0, z + 0.55));
  for (const s of [1, -1]) {
    const on = (y, h, back = 0) => [x(h) - back, s * y, h], front = ([p, q, r]) => [p + 0.018, q, r];
    t.box(0.26, 0.035, -z - 0.46, c(0.95), at(0, s * 0.145, (z + 0.63) / 2)).add(new THREE.CylinderGeometry(0.075, 0.075, 0.05, 12), STEEL, at(0, s * 0.15, 0));
    slab(t, [on(0.13, foot), on(0.52, foot), on(0.52, head), on(0.13, head)], 0.018, c(1.02), [1, 0, 0]);
    slab(t, [on(0.52, foot), on(0.84, foot + 0.14, 0.18), on(0.84, head - 0.1, 0.18), on(0.52, head)], 0.018, c(0.96), [1, s * 0.6, 0]);
    for (const y of [0.18, 0.48]) rivets(t, [front(on(y, foot + 0.05)), front(on(y, head - 0.04))], [1, 0, 0], line, 0.13, 0.022);
    pipe(t, [[0.05, s * 0.16, -0.34], [x(-0.36), s * 0.4, -0.36]], 0.018, DARK, 5);
  }
  t.box(0.03, 0.3, 0.16, c(1.08), at(x(-0.57) + 0.01, 0, -0.57)).box(0.03, 0.2, 0.05, SOOTY, at(x(0.2) + 0.008, 0.34, 0.2));
  pipe(t, [[0.115, 0.16, -0.05], [0.115, 0.27, -0.05]], 0.016, STEEL, 6); t.add(new THREE.TorusGeometry(0.075, 0.012, 5, 14), DARK, at(0.115, 0.28, -0.05));
  t.box(0.14, 0.05, 0.05, DARK, at(0.12, 0.26, 0.2)).box(0.03, 0.14, 0.03, DARK, at(0.12, 0.2, 0.16)).box(0.03, 0.03, 0.2, DARK, at(0.12, 0.15, 0.08));
  m._mesh(t, m.turret, TURRET);

  // The gun: a square breech with a clip of rounds standing in it, a jacket with fins, a thin barrel with a cone at its end.
  const g = new Kit(), n = gun.length, r = gun.calibre / 2000;
  g.box(0.6, 0.14, 0.17, c(0.72), at(-0.1)).box(0.2, 0.17, 0.05, DARK, at(-0.14, 0, 0.1)).box(0.08, 0.12, 0.13, DARK, at(-0.43)).rod(0.045, 0.045, 0.7, c(0.6), at(0.45, 0, -0.08), 10);
  for (let i = 0; i < 4; i++) round(g, gun.calibre, at(-0.1, 0, 0.15 + i * 0.05));
  g.rod(0.062, 0.05, 0.46, c(0.8), at(0.43), 12); for (let i = 0; i < 7; i++) g.rod(0.07, 0.07, 0.014, DARK, at(0.26 + i * 0.055), 12);
  g.rod(r * 1.9, r * 1.5, n - 0.62, DARK, at((n + 0.62) / 2), 10).rod(r * 1.6, r * 3, 0.18, STEEL, at(n - 0.09), 12).rod(r * 1.5, r * 1.5, 0.012, SOOTY, at(n + 0.002), 10);
  m._mesh(g, m.gun, GUN);
  m._number(m.frame, 0.3, at(0.34, SIDE + 0.03, 1.42), at(0.34, -SIDE - 0.03, 1.42));
}
