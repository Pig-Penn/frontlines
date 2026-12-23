// The troop carrier of the second faction (vehicles.js), a half-track (halftrack.js): behind the closed
// cab an open bay for a squad of eight, on a bench along each side, with a step to climb in by; on the
// roof a machine gun between two tall shields, which turn with it.

import { Kit, at } from './shapes.js';
import { DARK, STEEL } from './tanks.js';
import { LAMP, PLANK, along, chest, pipe, slab } from './coachwork.js';
import { FLOOR, OUT, REAR, ROOF, SILL, SILL1, bulkhead, flatRing, front, running, shell, side, treads } from './halftrack.js';
import { laid, rivets } from './riveted.js';
import { machineGun } from './tankettes.js';
import { GUN, TURRET } from './weather.js';

const BACK = -0.8, WALL = 1.62, HOLE = 0.38, BENCH = FLOOR + 0.325;

/** The bay: leaning sides on struts, open behind; benches that fold up, a floor with a tread. */
function bay(kit, m, c, line) {
  treads(kit, REAR + 0.02, BACK - 0.05, 0.84, FLOOR + 0.004, c(0.95));
  for (const s of [1, -1]) {
    shell(kit, [side(s, BACK, SILL1), side(s, REAR, SILL1), side(s, REAR + 0.04, WALL), side(s, BACK, WALL)], m.paint, OUT(s)); shell(kit, [side(s, BACK, WALL), side(s, BACK - 0.16, WALL), side(s, BACK, WALL + 0.32)], m.paint, OUT(s));
    // Two plates on it, thick and thin, a strap over the joint behind the cab, and a cap along its upper edge.
    for (const [x0, x1, thick, k] of [[-1.08, -2.02, 0.022, 1.0], [-2.08, REAR + 0.07, 0.036, 1.05]]) laid(kit, [side(s, x0, SILL1 + 0.05), side(s, x1, SILL1 + 0.05), side(s, x1, WALL - 0.05), side(s, x0, WALL - 0.05)], thick, c(k), OUT(s), 0.16, 0.026);
    slab(kit, [side(s, BACK + 0.06, SILL1 + 0.02), side(s, BACK - 0.08, SILL1 + 0.02), side(s, BACK - 0.08, WALL + 0.14), side(s, BACK + 0.06, WALL + 0.3)], 0.016, c(1.08), OUT(s));
    for (const x of [BACK + 0.03, BACK - 0.05]) rivets(kit, [side(s, x, SILL1 + 0.07, 0.016), side(s, x, WALL + 0.1, 0.016)], OUT(s), line, 0.12, 0.022);
    const rim = side(s, 0, WALL)[1];
    kit.handled(() => kit.box(BACK - 0.16 - REAR - 0.04, 0.075, 0.03, c(1.1), at((BACK - 0.16 + REAR + 0.04) / 2, rim - s * 0.028, WALL + 0.012)));
    pipe(kit, [[BACK - 0.16, rim - s * 0.02, WALL + 0.012], [BACK - 0.01, side(s, 0, ROOF - 0.02)[1] - s * 0.02, ROOF - 0.02]], 0.02, c(1.1), 5);
    // The struts, the last of them the end of the wall.
    const rib = [[0.86, FLOOR - 0.01], [SILL - 0.02, FLOOR - 0.01], [SILL - 0.02, SILL1], [s * rim - 0.02, WALL], [0.86, WALL]], turned = s > 0 ? rib : rib.map(([y, z]) => [-y, z]).reverse();
    for (const [x, thick] of [[REAR + 0.03, 0.06], [-1.97, 0.035], [-1.39, 0.035], [-2.55, 0.035]]) kit.add(along(x - thick / 2, turned, x + thick / 2, turned), c(x < -3 ? 1.02 : 0.8));
    // The bench in two halves, each of three boards, on legs, and boxes under it.
    for (const x of [-1.42, -2.56]) {
      kit.handled(() => { for (let i = 0; i < 3; i++) kit.box(1.1, 0.125, 0.025, PLANK, at(x, s * (0.485 + i * 0.137), BENCH - 0.0125)); });
      for (const e of [-0.4, 0.4]) kit.box(0.035, 0.42, 0.03, DARK, at(x + e, s * 0.63, BENCH - 0.04)).box(0.03, 0.03, BENCH - FLOOR - 0.03, DARK, at(x + e, s * 0.5, (BENCH + FLOOR) / 2 - 0.015));
      chest(kit, x, s * 0.72, FLOOR, [0.52, 0.2, 0.2], '#4d5338', '#565d40');
    }
  }
  // The door from the cab, with a handle and hinges.
  bulkhead(kit, c, line, BACK);
  laid(kit, [[BACK - 0.03, -0.28, FLOOR + 0.08], [BACK - 0.03, 0.28, FLOOR + 0.08], [BACK - 0.03, 0.28, ROOF - 0.11], [BACK - 0.03, -0.28, ROOF - 0.11]], 0.022, c(1.05), [-1, 0, 0], 0.15, 0.024);
  for (const z of [1.12, 1.68]) kit.box(0.05, 0.09, 0.06, c(0.72), at(BACK - 0.05, 0.3, z)); kit.box(0.05, 0.03, 0.14, STEEL, at(BACK - 0.075, -0.2, 1.64));
  // Behind, a step with ribs and cut corners on two brackets.
  const tread = [[REAR + 0.02, 0.64], [REAR - 0.14, 0.64], [REAR - 0.22, 0.54]], edge = [...tread, ...tread.map(([x, y]) => [x, -y]).reverse()];
  kit.handled(() => slab(kit, edge.map(([x, y]) => [x, y, FLOOR - 0.07]), 0.035, c(1.0), [0, 0, 1]));
  for (const x of [0.06, 0.12, 0.18]) kit.handled(() => kit.box(0.025, 1.04, 0.012, c(1.2), at(REAR - x, 0, FLOOR - 0.03)));
  for (const s of [1, -1]) kit.box(0.2, 0.03, 0.09, c(0.8), at(REAR - 0.08, s * 0.5, FLOOR - 0.115));
}

/** The gun on a ring in the roof, between two halves of a tall round shield, open behind; a lamp on the right one. */
function mount(m, c, line) {
  const t = new Kit(), g = new Kit(), body = new Kit(), { gun } = m.size, foot = ROOF - gun.at[2], ahead = gun.length - 0.62;
  flatRing(t, HOLE, 0.5, foot + 0.002, 0.05, c(0.9), line);
  t.box(0.2, 0.2, 0.05, c(0.8), at(gun.out + 0.03, 0, foot + 0.03)).post(0.034, 0.026, -0.09 - foot, STEEL, at(gun.out, 0, (foot - 0.09) / 2), 10).box(0.07, 0.11, 0.022, STEEL, at(gun.out, 0, -0.09));
  for (const s of [1, -1]) {
    t.box(0.05, 0.014, 0.12, STEEL, at(gun.out, s * 0.046, -0.03));
    const tops = [0.24, 0.31, 0.33, 0.27, 0.12, -0.08], ways = tops.map((_, i) => 0.34 + i * 0.33), p = (i, r, z) => [r * Math.cos(ways[i]), s * r * Math.sin(ways[i]), z];
    for (let i = 0; i < 5; i++) {
      const a = (ways[i] + ways[i + 1]) / 2, face = [Math.cos(a), s * Math.sin(a), 0], z = -0.02;
      slab(t, [p(i, 0.46, foot + 0.03), p(i + 1, 0.46, foot + 0.03), p(i + 1, 0.47, Math.min(z, tops[i + 1])), p(i, 0.47, z)], 0.016, c(1.0), face);
      if (i < 4) slab(t, [p(i, 0.47, z), p(i + 1, 0.47, z), p(i + 1, 0.42, tops[i + 1]), p(i, 0.42, tops[i])], 0.016, c(1.04), face); else slab(t, [p(i, 0.47, z), p(i + 1, 0.47, tops[i + 1]), p(i, 0.42, tops[i])], 0.016, c(1.04), face);
    }
    pipe(t, tops.map((z, i) => p(i, i === 5 ? 0.478 : 0.428, z)), 0.012, c(1.16), 5);
    for (const i of [0, 2, 4]) { const a = ways[i] + 0.04; rivets(t, [[0.483 * Math.cos(a), s * 0.483 * Math.sin(a), foot + 0.1], [0.487 * Math.cos(a), s * 0.487 * Math.sin(a), -0.04]], [Math.cos(a), s * Math.sin(a), 0], line, 0.09, 0.02); }
  }
  t.rod(0.075, 0.095, 0.2, c(0.92), at(0.44, -0.42, foot + 0.13), 14).rod(0.08, 0.08, 0.012, LAMP, at(0.545, -0.42, foot + 0.13), 14).box(0.14, 0.17, 0.02, c(0.75), at(0.5, -0.42, foot + 0.225)).box(0.08, 0.08, 0.06, DARK, at(0.42, -0.4, foot + 0.05));
  m._mesh(t, m.turret, TURRET);
  machineGun(body, 0.62, STEEL);
  g.merge(body.geometry(GUN), at(ahead)).box(0.17, 0.09, 0.14, '#4d5338', at(ahead - 0.08, 0.085, -0.05)).box(0.18, 0.1, 0.02, '#565d40', at(ahead - 0.08, 0.085, 0.025)).rod(0.012, 0.012, 0.13, DARK, at(0, 0, 0, 0, 0, Math.PI / 2), 6);
  m._mesh(g, m.gun, GUN);
}

export function launch(m, kit) {
  const { c, line } = running(m, kit, { rear: REAR, belly: FLOOR - 0.03 });
  front(m, kit, { c, line }, BACK, [m.size.gun.at[0], HOLE]); bay(kit, m, c, line); mount(m, c, line);
  kit.part('aerial').post(0.02, 0.02, 0.1, DARK, at(1.0, -0.48, 1.62), 6).post(0.009, 0.005, 1.3, DARK, at(1.0, -0.48, 2.3), 4).part();
  const [, y, z] = side(1, 0, 1.3, 0.045), lean = Math.atan(OUT(1)[2]);
  m._number(m.frame, 0.32, at(-2.6, y, z, lean), at(-2.6, -y, z, -lean));
}
