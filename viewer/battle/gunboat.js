// The gun carrier of the second faction (vehicles.js), a half-track (halftrack.js): the troop carrier's
// nose and closed cab, and behind them a deck with a quick-firing gun behind a shield, which turns all
// the way round with the two men who serve it. The middle of the deck's sides is let down for them.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { SOOTY, along, chest, pipe, slab } from './coachwork.js';
import { FLOOR, OUT, REAR, ROOF, SILL, SILL1, bulkhead, front, running, shell, side, treads } from './halftrack.js';
import { laid, rivetRing, rivets } from './riveted.js';
import { round } from './crew.js';
import { GUN, TURRET } from './weather.js';

const BACK = -0.45, EDGE = 1.42, GAP = [-1.12, -2.58];

/** The deck, its sides in three parts, the middle one hanging down, and what stands on it out of the gunners' way. */
function platform(m, kit, c, line, deck) {
  const { gun } = m.size, gx = gun.at[0], long = BACK - REAR, mid = (BACK + REAR) / 2;
  bulkhead(kit, c, line, BACK);
  kit.handled(() => kit.box(long, 2 * SILL - 0.05, 0.04, c(0.72), at(mid, 0, deck - 0.02))); kit.box(long - 0.02, 2 * SILL - 0.08, deck - FLOOR - 0.03, c(0.6), at(mid, 0, (deck + FLOOR) / 2 - 0.015));
  treads(kit, REAR + 0.04, BACK - 0.04, SILL - 0.06, deck + 0.004, c(0.98));
  for (const s of [1, -1]) {
    for (const [x0, x1] of [[BACK, GAP[0]], [GAP[1], REAR]]) {
      shell(kit, [side(s, x0, SILL1), side(s, x1, SILL1), side(s, x1, EDGE), side(s, x0, EDGE)], m.paint, OUT(s));
      rivets(kit, [side(s, x0 - 0.06, SILL1 + 0.05), side(s, x1 + 0.06, SILL1 + 0.05), side(s, x1 + 0.06, EDGE - 0.05), side(s, x0 - 0.06, EDGE - 0.05), side(s, x0 - 0.06, SILL1 + 0.05)], OUT(s), line, 0.13, 0.022);
      const rim = side(s, 0, EDGE)[1] - s * 0.012; pipe(kit, [[x0, rim, EDGE + 0.01], [x1, rim, EDGE + 0.01]], 0.022, c(1.14), 6);
    }
    // The part let down: hinges at the deck, a frame round it, chains to the parts that stand.
    const y0 = SILL + 0.02, y1 = SILL + 0.1, [a, b] = [GAP[0] - 0.03, GAP[1] + 0.03], z0 = deck - 0.03, z1 = deck - 0.4;
    slab(kit, [[a, s * y0, z0], [b, s * y0, z0], [b, s * y1, z1], [a, s * y1, z1]], 0.022, c(0.96), [0, s, 0.2]);
    laid(kit, [[a - 0.07, s * (y0 + 0.037), z0 - 0.06], [b + 0.07, s * (y0 + 0.037), z0 - 0.06], [b + 0.07, s * (y1 + 0.01), z1 + 0.06], [a - 0.07, s * (y1 + 0.01), z1 + 0.06]], 0.014, c(1.05), [0, s, 0.2], 0.15, 0.022);
    shell(kit, [side(s, GAP[0], SILL1), side(s, GAP[1], SILL1), side(s, GAP[1], deck - 0.005), side(s, GAP[0], deck - 0.005)], m.paint, OUT(s));
    for (const x of [-1.3, -1.85, -2.4]) kit.box(0.1, 0.07, 0.05, DARK, at(x, s * (SILL + 0.01), deck - 0.02));
    for (const [x, way] of [[GAP[0], 1], [GAP[1], -1]]) pipe(kit, [side(s, x + way * 0.04, EDGE - 0.08, 0.01), [x, s * (SILL + 0.07), deck + 0.02], [x - way * 0.08, s * (y1 + 0.03), z1 + 0.05]], 0.01, STEEL, 4);
    for (const x of [BACK - 0.14, REAR + 0.15]) chest(kit, x, s * 0.74, deck, [0.2, 0.42, 0.27], '#4d5338', '#565d40');
    // The end of the side, seen from behind.
    const y = side(1, 0, EDGE)[1], rib = [[y - 0.06, deck], [SILL - 0.05, deck], [y, EDGE], [y - 0.06, EDGE]], turned = s > 0 ? rib : rib.map(([q, z]) => [-q, z]).reverse();
    kit.add(along(REAR, turned, REAR + 0.05, turned), c(1.02));
  }
  // The board at the rear, a bar over it, and the rounds along the wall of the cab.
  laid(kit, [[REAR, -0.88, SILL1 - 0.06], [REAR, 0.88, SILL1 - 0.06], [REAR, 0.88, 1.24], [REAR, -0.88, 1.24]], 0.028, c(1.02), [-1, 0, 0], 0.16, 0.026);
  kit.box(0.03, 1.94, 0.26, c(0.9), at(REAR + 0.015, 0, 1.1)); pipe(kit, [[REAR + 0.02, -0.94, EDGE + 0.01], [REAR + 0.02, 0.94, EDGE + 0.01]], 0.022, c(1.14), 6);
  for (const y of [-0.45, 0.45]) kit.box(0.03, 0.04, 0.2, c(1.1), at(REAR + 0.02, y, 1.32));
  kit.box(0.14, 0.84, 0.06, DARK, at(BACK - 0.13, 0, deck + 0.03)); for (let i = -4; i <= 4; i++) round(kit, gun.calibre, at(BACK - 0.13, i * 0.085, deck + 0.2, 0, -Math.PI / 2, 0));
  kit.post(0.255, 0.25, 0.04, c(0.7), at(gx, 0, deck + 0.02), 22); rivetRing(kit, gx, 0, deck + 0.02, 0.25, 10, line);
  // On the roof the commander's lid, and a block ahead of it to look through.
  const [hx, hy] = [-0.12, -0.36]; kit.post(0.27, 0.27, 0.03, c(0.85), at(hx, hy, ROOF + 0.012), 18).post(0.24, 0.235, 0.05, c(1.05), at(hx, hy, ROOF + 0.025), 18).box(0.1, 0.03, 0.025, STEEL, at(hx, hy, ROOF + 0.06)); rivetRing(kit, hx, hy, ROOF + 0.03, 0.235, 10, line);
  kit.box(0.12, 0.28, 0.07, c(1.05), at(0.02, 0.36, ROOF + 0.03)).box(0.012, 0.2, 0.028, SOOTY, at(0.082, 0.36, ROOF + 0.034)).box(0.15, 0.31, 0.014, c(1.16), at(0.025, 0.36, ROOF + 0.068));                 // low, so that the gun swings over it
}

export function gunboat(m, kit) {
  const { c, line } = running(m, kit, { rear: REAR, belly: FLOOR - 0.03 }), { gun, seats } = m.size, deck = seats.find((s) => s.on).z, gz = gun.at[2];
  front(m, kit, { c, line }, BACK); platform(m, kit, c, line, deck);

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
  const [, ny, nz] = side(1, 0, 1.2, 0.02), lean = Math.atan(OUT(1)[2]);
  m._number(m.frame, 0.32, at(-0.16, ny, nz, lean), at(-0.16, -ny, nz, -lean));
}
