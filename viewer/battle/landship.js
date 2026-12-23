// The heavy tank of the second faction (vehicles.js): a hull hung between two tall
// frames that reach out ahead of its round bow, a wide drum of a turret on a round
// foot, and a small domed turret with a machine gun in front of it on the right.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at, loft } from './shapes.js';
import { DARK, STEEL, WOOD, hook } from './tanks.js';
import { RUST, SOOTY, pipe, prism, slab } from './coachwork.js';
import { bent, collar, drum, laid, loopTracks, rivet, rivetRing, rivets, roundDoor, roundLamp, sideFrame, slit } from './riveted.js';
import { GUN, TURRET } from './weather.js';
import { machineGun } from './tankettes.js';

// Everything that sets how big it is; men, hatches, steps, lamps, links and rivets keep the size that fits a man.
const FRAME = { wide: 0.88, foot: [[-2.65, 0.66, 0.56], [1.8, 1.21, 1.11]], horn: [3.68, 1.22, 0.52], tail: [-3.68, 0.94, 0.51] };   // circles the track lies round, [x, z, r]
const HULL = { low: 0.5, top: 1.84, fore: 1.56, bow: 2.3, round: 1.32, slope: 1.35, tail: -3.1, end: -3.5 };                  // `bow`: where its round front is struck from
const DRUM = { r: 1.5, foot: 1.6, up: 0.2, high: 0.93 };
const ROUND = [...FRAME.foot, FRAME.horn, FRAME.tail];

export function landship(m, kit) {
  const { size } = m, { gun, second, seats } = size, c = (k) => m._shade(k), W = size.tracks.gauge / 2, out = W + FRAME.wide, line = c(1.3);
  loopTracks(m, ROUND, { out: W + size.tracks.width / 2 + 0.02, width: size.tracks.width, drive: 3 });

  // The hull between the frames, its bow round like a ship's, with a band laid round it.
  const { low: bottom, top, fore, bow: B, round: Q, slope, tail, end } = HULL;
  kit.add(prism([[tail, bottom], [B, bottom], [B, fore], [slope, top], [tail, top], [end, top - 0.34], [end, bottom + 0.3]], -W, W), c(0.92));
  const bow = (r, z) => Array.from({ length: 13 }, (_, i) => { const a = (i / 12 - 0.5) * Math.PI; return [B + r * Math.cos(a), r * Math.sin(a), z]; });
  kit.add(loft([bow(Q - 0.3, bottom + 0.01), bow(Q, bottom + 0.27), bow(Q, fore - 0.12), bow(Q - 0.12, fore)]), m.paint);
  for (const [z, high] of [[0.95, 0.24], [1.36, 0.07]]) {
    kit.add(loft([bow(Q + 0.012, z - high / 2 - 0.025), bow(Q + 0.012, z + high / 2 + 0.025)]), c(0.42)).add(loft([bow(Q + 0.035, z - high / 2), bow(Q + 0.035, z + high / 2)]), c(1.08));
    for (const e of high > 0.1 ? [-0.07, 0.07] : [0]) rivetRing(kit, B, 0, z + e, Q + 0.03, 18, line, -1.48, 1.62);
  }
  for (const a of [-1.0, -0.5, 0.5, 1.0]) for (const e of [-0.04, 0.04]) for (const z of [0.79, 1.13, 1.25]) rivet(kit, [B + (Q - 0.005) * Math.cos(a + e), (Q - 0.005) * Math.sin(a + e), z], [Math.cos(a), Math.sin(a), 0], line);
  kit.rod(0.06, 0.06, 0.1, c(0.75), at(B + Q, 0, 1.2), 8); roundLamp(kit, B + Q + 0.13, 0, 1.2, 0.16, c(0.95), c(0.75));
  for (const s of [1, -1]) hook(kit, B + Q - 0.26, s * 0.55, bottom + 0.18, 1, c(0.8));
  // The deck behind the bow, and the driver's box on its left.
  const fall = (top - fore) / (B - slope), deck = (x) => top - (x - slope) * fall;
  laid(kit, [[slope + 0.04, -W + 0.06, deck(slope + 0.04)], [B - 0.04, -W + 0.06, deck(B - 0.04)], [B - 0.04, W - 0.06, deck(B - 0.04)], [slope + 0.04, W - 0.06, deck(slope + 0.04)]], 0.02, c(1.04), [fall, 0, 1], 0.2, 0.03);
  const [driver] = seats, dx = driver.x, dy = driver.y, box = (x0, x1, hw, z) => [[x0, dy - hw, z], [x1, dy - hw, z], [x1, dy + hw, z], [x0, dy + hw, z]], roof = 1.88;
  kit.add(loft([box(dx - 0.4, dx + 0.5, 0.4, fore - 0.02), box(dx - 0.4, dx + 0.42, 0.37, roof)]), c(1.04)).add(loft([box(dx - 0.42, dx + 0.48, 0.41, roof), box(dx - 0.4, dx + 0.46, 0.39, roof + 0.035)]), c(1.14));
  slit(kit, at(dx + 0.44, dy, roof - 0.15, 0, -0.2), c(1.0), SOOTY, 0.36);
  for (const y of [-0.32, 0.32]) rivets(kit, [[dx + 0.475, dy + y, fore + 0.09], [dx + 0.435, dy + y, roof - 0.04]], [1, 0, 0.2], line, 0.1);
  for (const s of [1, -1]) rivets(kit, [[dx - 0.3, dy + s * 0.38, roof - 0.08], [dx + 0.36, dy + s * 0.38, roof - 0.08]], [0, s, 0], line, 0.14);

  // The frames the tracks run round, and the plates laid over them: thick and thin in turn.
  const ridge = (x) => 1.52 + 0.0394 * x;                    // the upper edge of a frame
  for (const s of [1, -1]) {
    sideFrame(kit, ROUND, FRAME.tail[0] + FRAME.tail[2] + 0.02, Math.min(s * W, s * out), Math.max(s * W, s * out), c(0.86));
    const y = s * out, face = [0, s, 0], on = (points, depth = y) => points.map(([x, z]) => [x, depth, z]), upper = (x) => [x, ridge(x) - 0.07];
    laid(kit, on([[-3.08, 0.54], [-1.72, 0.54], upper(-1.72), upper(-3.08)]), 0.03, c(0.98), face);
    laid(kit, on([[-1.68, 0.5], [-0.06, 0.5], upper(-0.06), upper(-1.68)]), 0.065, c(1.08), face);
    laid(kit, on([[-0.02, 0.54], [1.46, 0.54], upper(1.46), upper(-0.02)]), 0.03, c(0.98), face);
    laid(kit, on([[1.5, 0.5], [2.4, 0.5], [2.8, 0.64], upper(2.8), upper(1.5)]), 0.065, c(1.08), face);
    laid(kit, on([[2.88, 0.72], [3.5, 0.88], [3.86, 1.08], [3.88, 1.36], [3.6, 1.55], upper(2.88)]), 0.03, c(0.98), face, 0.17);             // on the horn
    laid(kit, on([[2.7, 0.7], [3.5, 0.88], [3.86, 1.08], [3.88, 1.36], [3.6, 1.55], upper(2.7)], s * W), 0.025, c(0.96), [0, -s, 0], 0.17);
    for (const x of [-2.72, -2.12, 0.36, 1.06]) roundDoor(kit, [x, y + s * 0.03, 0.84], s, 0.2, c(1.12), c(0.72));
    [-2.75, -2.1, -1.35, -0.4, 0.35, 1.05, 1.9].forEach((x) => {                       // chutes for the mud, a lip over each
      const z = ridge(x) - 0.3, d = (x > -1.7 && x < 0) || x > 1.5 ? 0.065 : 0.03;
      kit.box(0.32, 0.02, 0.08, SOOTY, at(x, y + s * d, z, 0, -0.35)).box(0.36, 0.07, 0.022, c(0.8), at(x + 0.02, y + s * (d + 0.025), z + 0.06, 0, -0.35));
    });
    for (let i = 0; i < 3; i++) pipe(kit, [[2.3, y + s * 0.05, 0.72 + i * 0.25], [2.3, y + s * 0.13, 0.72 + i * 0.25], [2.58, y + s * 0.13, 0.72 + i * 0.25], [2.58, y + s * 0.05, 0.72 + i * 0.25]], 0.015, STEEL, 5);
    for (let i = 0; i < 9; i++) {                       // the ends of the rollers' axles, along the foot
      const x = -2.6 + i * 0.57;
      kit.add(new THREE.CylinderGeometry(0.1, 0.1, 0.05, 10), c(1.0), at(x, y + s * 0.02, 0.34)).add(new THREE.CylinderGeometry(0.04, 0.04, 0.08, 6), STEEL, at(x, y + s * 0.03, 0.34));
    }
  }

  // The round foot of the turret stands out over the tracks.
  const [tx, , tz] = gun.at, F = DRUM.foot;
  kit.post(F - 0.08, F, 0.06, c(0.8), at(tx, 0, top + 0.03), 24).post(F, F, 0.13, c(0.96), at(tx, 0, top + 0.12), 24);
  rivetRing(kit, tx, 0, top + 0.12, F - 0.008, 44, line);

  // Behind: slats over the engine, a beam to put under the tracks, and an exhaust at each corner of the tail.
  const beam = tail - 0.04, pipes = end - 0.17;
  kit.box(1.08, 2.0, 0.03, c(0.82), at(tail + 0.68, 0, top + 0.01));
  for (const s of [1, -1]) for (let i = 0; i < 7; i++) kit.box(0.09, 0.86, 0.02, SOOTY, at(tail + 0.24 + i * 0.15, s * 0.49, top + 0.022)).box(0.05, 0.88, 0.03, c(1.05), at(tail + 0.31 + i * 0.15, s * 0.49, top + 0.035, 0, 0.5));
  kit.handled(() => kit.box(0.25, 4.2, 0.18, WOOD, at(beam, 0, top + 0.13)));
  for (const s of [1, -1]) {
    kit.box(0.31, 0.07, 0.21, DARK, at(beam, s * 1.1, top + 0.115)).box(0.27, 0.05, 0.2, STEEL, at(beam, s * 1.99, top + 0.13));
    pipe(kit, [[end + 0.05, s * 0.8, 1.02], [pipes, s * 0.8, 1.1], [pipes, s * 0.8, 2.1]], 0.06, RUST, 8);
    kit.post(0.115, 0.115, 0.62, c(0.62), at(pipes, s * 0.8, 1.52), 10).post(0.045, 0.045, 0.012, SOOTY, at(pipes, s * 0.8, 2.135), 8);
    for (const z of [1.27, 1.77]) kit.post(0.13, 0.13, 0.04, DARK, at(pipes, s * 0.8, z), 10);
    kit.box(0.24, 0.05, 0.05, DARK, at(end - 0.09, s * 0.8, 1.38));
  }
  laid(kit, [[end, -0.62, 0.86], [end, 0.62, 0.86], [end, 0.62, 1.46], [end, -0.62, 1.46]], 0.03, c(1.05), [-1, 0, 0], 0.17);
  kit.box(0.05, 0.46, 0.3, c(0.85), at(end - 0.04, 0, 1.2)).box(0.05, 0.1, 0.03, STEEL, at(end - 0.07, 0, 1.2));
  hook(kit, size.hook[0] + 0.1, 0, size.hook[1], -1, c(0.7));

  // The main turret: a wide drum with a flat roof, a collar in front and a box behind.
  const t = new Kit(), low = top + DRUM.up - tz, high = low + DRUM.high, R = DRUM.r;
  drum(t, R, low, high, c(0.92));
  for (const [from, to, thick, k] of [[3, 6, 0.035, 1.0], [7, 9, 0.06, 1.08], [-7, -4, 0.035, 1.0], [-10, -8, 0.06, 1.08]]) bent(t, R, low + 0.2, high - 0.07, from, to, thick, c(k));       // three flats ahead are left for the collar and the slits
  collar(t, R - 0.3, R + 0.18, 0.47, c(0.98));
  t.box(0.6, 0.76, 0.05, c(1.12), at(R - 0.28, 0, high + 0.012));
  for (const s of [1, -1]) slit(t, at((R - 0.03) * Math.cos(0.6), s * (R - 0.03) * Math.sin(0.6), 0.08, 0, 0, s * 0.6), c(1.04), SOOTY, 0.26);
  const back = (hw, x, z) => [[-x, hw, z], [-x, -hw, z], [0.2 - R, -hw - 0.1, z], [0.2 - R, hw + 0.1, z]], X = R + 0.55;
  t.add(loft([back(0.6, X - 0.06, low + 0.16), back(0.64, X, high - 0.18)]), c(0.97)).add(loft([back(0.66, X + 0.02, high - 0.18), back(0.64, X, high - 0.13)]), c(1.12));
  t.box(0.05, 0.62, 0.36, c(0.42), at(-X + 0.02, 0, 0)).box(0.05, 0.56, 0.3, c(1.08), at(-X - 0.002, 0, 0)).box(0.05, 0.05, 0.12, STEEL, at(-X - 0.03, -0.18, 0));
  for (const y of [-0.52, 0.52]) rivets(t, [[-X + 0.05, y, low + 0.22], [-X + 0.005, y, high - 0.22]], [-1, 0, 0], line, 0.12);
  for (const s of [1, -1]) for (const [u, v] of [[0.12, 0.12], [0.88, 0.88]]) rivets(t, [[-X + 0.05 + (X - R) * u, s * (0.6 + 0.018 * v + 0.012), low + 0.22], [-X + 0.05 + (X - R) * u, s * (0.64 + 0.018 * v + 0.004), high - 0.22]], [0, s, 0], line, 0.12);
  const seat = (who) => { const s = seats.find((q) => q.who === who); return [s.x - tx, s.y]; }, [cx, cy] = seat('commander'), [lx, ly] = seat('loader');
  t.post(0.4, 0.4, 0.08, c(0.92), at(cx, cy, high + 0.03), 18).post(0.33, 0.31, 0.14, c(1.06), at(cx, cy, high + 0.1), 18).post(0.25, 0.25, 0.01, SOOTY, at(cx, cy, high + 0.172), 14);
  rivetRing(t, cx, cy, high + 0.12, 0.32, 10, line);
  t.add(new THREE.CylinderGeometry(0.27, 0.27, 0.04, 14).rotateX(Math.PI / 2), c(1.14), at(cx - 0.42, cy, high + 0.24, 0, -1.0));
  t.post(0.34, 0.34, 0.05, c(0.92), at(lx, ly, high + 0.02), 16).post(0.26, 0.26, 0.01, SOOTY, at(lx, ly, high + 0.048), 14);
  t.add(new THREE.CylinderGeometry(0.28, 0.28, 0.04, 14).rotateX(Math.PI / 2), c(1.14), at(lx - 0.42, ly, high + 0.14, 0, -0.45));
  t.post(0.05, 0.05, 0.08, DARK, at(0.5, -0.02, high + 0.03), 8).post(0.17, 0.09, 0.07, c(1.0), at(0.5, -0.02, high + 0.1), 14);                        // the ventilator
  roundLamp(t, 0.8, 0.66, high + 0.13, 0.1, c(0.95), c(0.75)); t.box(0.08, 0.05, 0.08, DARK, at(0.78, 0.66, high + 0.02));
  t.part('aerial').post(0.035, 0.035, 0.08, DARK, at(-0.95, 0.85, high + 0.04), 6).post(0.012, 0.007, 1.9, DARK, at(-0.95, 0.85, high + 0.98), 4).part();
  m._mesh(t, m.turret, TURRET);

  // The gun: a ball in the collar, a thick jacket in steps, a plain muzzle with a ring.
  const g = new Kit(), r = gun.calibre / 2000, n = gun.length;
  g.add(new THREE.SphereGeometry(0.36, 14, 10), c(0.8)).rod(0.26, 0.215, 1.0, c(0.9), at(0.7), 16).rod(0.235, 0.235, 0.08, c(0.7), at(1.2), 16);
  g.rod(r * 3.3, r * 2.6, n - 1.2, c(0.84), at((n + 1.2) / 2), 14).rod(r * 3.2, r * 3.2, 0.12, c(0.7), at(n - 0.06), 14).rod(r, r, 0.012, SOOTY, at(n + 0.002), 10);
  m._mesh(g, m.gun, GUN);

  // The small turret: a low drum under a dome, its machine gun in a collar of its own.
  const [, , sz] = second.at, small = new Kit(), mg = new Kit(), s0 = fore - 0.02 - sz;
  drum(small, 0.52, s0, 0.06, c(1.02), { belt: 0.08, foot: 1.05, straps: [1.2, -1.2, 2.3, -2.3] });
  small.add(new THREE.SphereGeometry(0.52, 18, 5, 0, Math.PI * 2, 0, Math.PI / 2).scale(1, 0.27, 1).rotateX(Math.PI / 2), c(1.1), at(0, 0, 0.05));
  small.post(0.13, 0.12, 0.03, c(0.85), at(-0.06, 0, 0.19), 12);
  collar(small, 0.44, 0.59, 0.125, c(0.9));
  m._mesh(small, m.turret2, TURRET);
  machineGun(mg, second.length, STEEL); mg.add(new THREE.SphereGeometry(0.09, 10, 7), DARK);
  m._mesh(mg, m.gun2, TURRET);

  m._number(m.frame, 0.72, at(-0.87, out + 0.075, 0.82), at(-0.87, -out - 0.075, 0.82));
  m._number(m.turret, 0.55, at(0.0, R + 0.05, 0.05), at(0.0, -R - 0.05, 0.05));
}
