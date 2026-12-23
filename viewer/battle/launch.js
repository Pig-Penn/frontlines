// The troop carrier of the second faction (vehicles.js), a half-track (halftrack.js): an open tub of
// plates with a bench along each side for a squad of eight, a door behind, and a machine gun over the cab.

import { Kit, at } from './shapes.js';
import { DARK, STEEL, WOOD } from './tanks.js';
import { CANVAS, chest, pipe } from './coachwork.js';
import { FLOOR, REAR, RIM, SHELF, SIDE, chassis, sides, wall } from './halftrack.js';
import { laid, rivets, roundDoor, slit } from './riveted.js';
import { machineGun } from './tankettes.js';
import { GUN, TURRET } from './weather.js';

const WALL = 1.68, EDGE = [[0.8, RIM], [-0.1, RIM], [-0.42, WALL], [REAR, WALL]];

export function launch(m, kit, panes) {
  const { c, line } = chassis(m, kit, panes), { gun } = m.size, [gx, , gz] = gun.at, stand = gz - 1.42;
  sides(m, kit, c, EDGE);
  for (const s of [1, -1]) {
    // Plates laid on the tub, thick and thin, with round ports in the thin ones, and a rail round its rim.
    for (const [x0, x1, thick, k] of [[-1.2, -0.12, 0.022, 1.0], [-2.06, -1.26, 0.04, 1.08], [-2.94, -2.12, 0.022, 1.0]]) laid(kit, [[x0, s * SIDE, 1.1], [x1, s * SIDE, 1.1], [x1, s * SIDE, WALL - 0.05], [x0, s * SIDE, WALL - 0.05]], thick, c(k), [0, s, 0], 0.15, 0.026);
    for (const x of [-0.66, -2.53]) roundDoor(kit, [x, s * (SIDE + 0.022), 1.38], s, 0.13, c(1.12), c(0.72));
    pipe(kit, [[0.84, s * 0.92, RIM + 0.02], ...EDGE.map(([x, z]) => [x, s * (SIDE - 0.012), z + 0.02])], 0.024, c(1.16), 6);
    // A bench on the shelf, shut off from the gunner's place.
    kit.handled(() => kit.box(2.02, 0.36, 0.035, WOOD, at(-1.92, s * 0.78, SHELF + 0.017)));
    kit.box(0.03, 0.28, WALL - SHELF, c(0.9), at(-0.865, s * 0.82, (WALL + SHELF) / 2));
  }
  // The floor, the rear with its door, and the step the gunner stands on.
  kit.box(2.6, 1.32, 0.04, c(0.55), at(-1.7, 0, FLOOR - 0.02)); for (let i = 0; i < 5; i++) kit.box(2.0, 0.02, 0.008, c(0.85), at(-1.95, (i - 2) * 0.24, FLOOR - 0.003));
  kit.box(0.68, 1.3, 0.04, c(0.75), at(-0.54, 0, stand - 0.02)).box(0.03, 1.3, stand - FLOOR, c(0.6), at(-0.865, 0, (stand + FLOOR) / 2));
  wall(m, kit, REAR + 0.015, WALL);
  laid(kit, [[REAR, -0.36, 0.84], [REAR, 0.36, 0.84], [REAR, 0.36, WALL - 0.04], [REAR, -0.36, WALL - 0.04]], 0.03, c(1.08), [-1, 0, 0], 0.15, 0.026);
  slit(kit, at(REAR - 0.03, 0, 1.46, 0, 0, Math.PI), c(1.0), DARK, 0.3);
  for (const z of [1.0, 1.5]) kit.box(0.05, 0.1, 0.06, c(0.72), at(REAR - 0.04, 0.38, z));
  kit.box(0.04, 0.035, 0.18, STEEL, at(REAR - 0.05, -0.28, 1.2));
  for (const s of [1, -1]) rivets(kit, [[REAR, s * 0.93, 1.12], [REAR, s * 0.93, WALL - 0.03]], [-1, 0, 0], line, 0.13, 0.024);
  pipe(kit, [[REAR + 0.015, -SIDE + 0.02, WALL + 0.02], [REAR + 0.015, SIDE - 0.02, WALL + 0.02]], 0.024, c(1.16), 6);
  kit.cloth(() => { for (const s of [1, -1]) kit.rod(0.08, 0.08, 0.42, CANVAS, at(REAR - 0.075, s * 0.67, 1.5, 0, 0, Math.PI / 2), 10).box(0.12, 0.38, 0.3, s > 0 ? CANVAS : '#6a6345', at(REAR - 0.06, s * 0.67, 1.24)); });

  // The gun, on a bar across the back of the cab, and boxes of rounds under it.
  pipe(kit, [[gx, -SIDE + 0.03, RIM - 0.04], [gx, SIDE - 0.03, RIM - 0.04]], 0.034, c(0.8), 8); kit.post(0.05, 0.036, 0.24, c(0.8), at(gx, 0, RIM + 0.04), 12);
  for (const s of [1, -1]) chest(kit, -0.02, s * 0.79, SHELF, [0.2, 0.22, 0.24], '#4d5338', '#565d40');
  const t = new Kit(), g = new Kit(), body = new Kit(), ahead = gun.length - 0.62, low = RIM + 0.14 - gz;
  t.post(0.026, 0.026, -0.1 - low, STEEL, at(0, 0, (low - 0.1) / 2), 10).box(0.07, 0.11, 0.022, STEEL, at(0, 0, -0.09));
  for (const s of [1, -1]) t.box(0.05, 0.014, 0.12, STEEL, at(0, s * 0.046, -0.03));
  m._mesh(t, m.turret, TURRET);
  machineGun(body, 0.62, STEEL);
  g.merge(body.geometry(GUN), at(ahead)).box(0.17, 0.09, 0.14, '#4d5338', at(ahead - 0.08, 0.085, -0.05)).box(0.18, 0.1, 0.02, '#565d40', at(ahead - 0.08, 0.085, 0.025)).rod(0.012, 0.012, 0.13, DARK, at(0, 0, 0, 0, 0, Math.PI / 2), 6);
  m._mesh(g, m.gun, GUN);
  m._number(m.frame, 0.4, at(-1.66, SIDE + 0.05, 1.38), at(-1.66, -SIDE - 0.05, 1.38));
}
