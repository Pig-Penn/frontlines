// Vehicles that are drawn but not in the game yet: a utility truck, a prime
// mover, a light tank destroyer and a utility car. The engine and the parts
// catalog do not know them, and no battle shows them; the showroom does.
// SIZES has every measurement, for a catalog entry to be written from later.
// This module puts a vehicle together and moves it; the bodies are built in
// trucks.js, tractor.js and destroyer.js out of coachwork.js. Paint, dirt, wear,
// tracks, numbers and men are those of the machines.

import * as THREE from '../vendor/three.module.min.js';
import { Kit, at } from './shapes.js';
import { STRIDE, crewGeometry } from './crew.js';
import { Machine3D, paintOf } from './machines.js';
import { DARK, LINK, STEEL, rollTracks } from './tanks.js';
import { noise, wheelLift } from './replay.js';
import { HULL, WHEEL, grime, numberColor, trackColor, weatheredMaterial } from './weather.js';
import { roadWheel } from './coachwork.js';
import { truck, utilityCar } from './trucks.js';
import { primeMover } from './tractor.js';
import { destroyer } from './destroyer.js';
import { hauler } from './hauler.js';
import { openTankette, turretTankette } from './tankettes.js';
import { assaultGun } from './assault.js';
import { infantryGun } from './infantrygun.js';
import { landship } from './landship.js';
import { cutter } from './cutter.js';
import { sloop } from './sloop.js';
import { frigate } from './frigate.js';
import { launch } from './launch.js';
import { gunboat } from './gunboat.js';
import { tug } from './tug.js';
import { bombard } from './bombard.js';
import { culverin } from './culverin.js';
import { freighter } from './freighter.js';
import { barge } from './barge.js';
import { skiff } from './skiff.js';
import { monitor } from './monitor.js';

const NEW = { dirt: 0, wear: 0, powder: 0 };

/** Metres; x forward from the middle, y to the left, z up from the ground.
 *
 * length, width, height: all that is drawn but the men, the gun and the aerial; `heights` where a version differs.
 * up: how high the centre of mass is, which is the origin of `root` as on a machine.
 * wheels: r and w of a tyre, `out` the middle of a single wheel from the middle of the vehicle (a pair sits 0.4 w further
 *   in, so that its outer tyre is about in line), axles from front to rear, how
 *   many of them steer, how far a wheel moves up and down, and which axles have two tyres a side; `about`: the x it
 *   turns about if no axle is fixed, as on a half-track the middle of its tracks.
 * tracks: length and width of a track, `gauge` between their inner edges.
 * seats: x and y of a man's hips and the z of the floor under his boots; `only` for one version. A seat `inside` has a man
 *   who is not seen, one `on` the turret turns with it, and one who walks moves with the wheels; on foot, x and y are
 *   where he stands. hook: where something is towed, [x, z]. post: of a machine gun that is fixed ahead for now; if it is
 *   to turn, it must rise first: at 0 to 40 degrees left it would hit the men in front.
 *   Tracks with a `scale` are a tank's made that much smaller.
 * gun: where it turns and tips, how far each way (degrees), and the gun, as in the catalog; `out` is how far ahead of the
 *   point it turns about it tips, `side` how far to the left; `beside`: of the machine gun
 *   that tips with it, how far its muzzle is ahead of that point and how far left of the gun. `over`: its turret or shield is its highest part. `onFoot`: its crew stand about it.
 * second: a second turret with a gun, or a gun in the hull beside one in a turret, told as `gun` is; it turns and tips by `turret2` and `gun2` of a pose. faction: 2 for
 *   the second faction; all others are of the first.
 * as: what is different in a version, by its name; `sizeOf` puts it in.
 * team: a weapon men carry in pieces; teams.js has its pieces and its men, and the sizes are of the weapon standing. */
export const SIZES = {
  truck: {
    name: 'Utility truck (6 wheels)', versions: ['covered', 'open'],
    length: 6.47, width: 2.2, height: 2.8, up: 1.0,
    wheels: { r: 0.44, w: 0.24, out: 0.86, axles: [2.05, -1.15, -2.15], steer: 1, travel: 0.09, dual: [false, true, true] },
    seats: [{ who: 'driver', x: 0.82, y: 0.42, z: 0.92, pose: 'drive', dress: 'gunner' }, { who: 'mate', x: 0.82, y: -0.42, z: 0.92, pose: 'ride', dress: 'loader' }],
    bed: { from: -3.05, to: -0.1, wide: 2.06, floor: 1.1 }, hook: [-3.17, 0.72],
  },
  prime_mover: {
    name: 'Prime mover (tracked artillery tractor)', versions: ['standard'],
    length: 5.8, width: 2.68, height: 2.24, up: 0.95,
    tracks: { length: 5.1, width: 0.42, gauge: 1.7 },
    seats: [{ who: 'driver', x: 0.98, y: 0.5, z: 0.98, pose: 'drive', dress: 'gunner' }, { who: 'commander', x: 0.98, y: -0.5, z: 0.98, pose: 'ride', dress: 'gun commander' },
      ...[0.1, -0.78].flatMap((x, row) => [0.72, 0, -0.72].map((y, i) => ({ who: `gunner ${row * 3 + i + 1}`, x, y, z: 0.98, pose: 'ride', dress: i === 1 ? 'loader' : 'gunner' })))],
    hook: [-2.8, 0.72],
  },
  light_destroyer: {
    name: 'Light tank destroyer (open, fixed gun)', versions: ['standard'],
    length: 4.9, width: 2.82, height: 1.78, up: 0.85,
    tracks: { length: 4.6, width: 0.38, gauge: 2.0 },
    seats: [{ who: 'driver', x: 1.2, y: 0.56, z: 0.5, inside: true }, { who: 'gunner', x: -0.46, y: 0.56, z: 0.52, pose: 'lay', dress: 'tanker', on: 'turret' },
      { who: 'commander', x: -1.65, y: 0.45, z: 0.52, pose: 'look', dress: 'tank commander' }, { who: 'loader', x: -1.2, y: -0.6, z: 0.52, pose: 'serve', dress: 'tanker', turn: 0.35 }],
    gun: { at: [0.5, 0, 1.5], traverse: 12, elevation: [-6, 14], calibre: 75, length: 3.6, pen: 135, reload: 6 },
    armour: { front: 25, side: 12, rear: 10 }, hook: [-2.38, 0.6],
  },
  utility_car: {
    name: 'Utility car (4 seats)', versions: ['standard', 'gun', 'a', 'agun', 'b', 'bgun'],
    length: 3.52, width: 1.6, height: 1.62, heights: { gun: 1.78 }, up: 0.62,
    wheels: { r: 0.36, w: 0.16, out: 0.66, axles: [1.08, -1.06], steer: 1, travel: 0.08, dual: [false, false] },
    seats: [{ who: 'driver', x: 0.0, y: 0.31, z: 0.49, pose: 'drive', dress: 'gunner' }, { who: 'front seat', x: 0.0, y: -0.31, z: 0.49, pose: 'ride', dress: 'gun commander' },
      { who: 'rear left', x: -0.8, y: 0.31, z: 0.49, pose: 'ride', dress: 'gunner', only: 'standard' }, { who: 'rear right', x: -0.8, y: -0.31, z: 0.49, pose: 'ride', dress: 'gunner', only: 'standard' },
      { who: 'machine gunner', x: -0.98, y: 0, z: 0.49, pose: 'post', dress: 'gunner', only: 'gun' }],
    post: { x: -0.62, z: 1.6 }, hook: [-1.66, 0.5],
    as: Object.fromEntries(['a', 'agun', 'b', 'bgun'].map((v) => {
      const box = v[0] === 'b', armed = v.endsWith('gun'), z = box ? 0.62 : 0.47, x = box ? 0.62 : 0, y = box ? 0.328 : 0.33, back = box ? -0.4 : -0.8, post = box ? -0.5 : -0.72;
      return [v, { length: box ? 3.46 : 3.8, width: box ? 1.84 : 1.7, height: box ? (armed ? 1.93 : 1.76) : armed ? 1.78 : 1.61, heights: undefined, hook: box ? [-1.68, 0.5] : [-1.76, 0.42], post: { x: post, z: z + 1.13 },
        wheels: { r: box ? 0.38 : 0.37, w: 0.17, out: box ? 0.76 : 0.67, axles: box ? [0.98, -1.08] : [1.15, -1.1], steer: 1, travel: 0.08, dual: [false, false] },
        seats: [{ who: 'driver', x, y, z, pose: 'drive', dress: 'gunner' }, { who: 'front seat', x, y: -y, z, pose: 'ride', dress: 'gun commander' },
          ...(armed ? [{ who: 'machine gunner', x: post - 0.36, y: 0, z, pose: 'post', dress: 'gunner' }] : [1, -1].map((s) => ({ who: s > 0 ? 'rear left' : 'rear right', x: back, y: s * 0.29, z, pose: 'ride', dress: 'gunner' })))] }];
    })),
  },
  heavy_truck: {
    name: 'Heavy truck (6 wheels, long hood)', versions: ['empty', 'loaded'],
    length: 8.87, width: 2.62, height: 2.8, up: 1.3,
    wheels: { r: 0.58, w: 0.32, out: 1.03, axles: [3.0, -1.9, -3.2], steer: 1, travel: 0.09, dual: [false, true, true] },
    seats: [{ who: 'driver', x: 1.06, y: 0.44, z: 1.3, pose: 'drive', dress: 'gunner' }, { who: 'mate', x: 1.06, y: -0.44, z: 1.3, pose: 'ride', dress: 'loader' }],
    bed: { from: -4.26, to: -0.16, wide: 2.5, floor: 1.46, high: 0.92 }, hook: [-4.4, 0.86],
  },
  tankette: {
    name: 'Tankette (open, machine gun)', versions: ['standard', 'a', 'b'],
    length: 3.05, width: 1.7, height: 1.01, up: 0.5,
    tracks: { length: 2.7, width: 0.24, gauge: 1.18, scale: 0.62 },
    seats: [{ who: 'driver', x: -0.08, y: 0.31, z: 0.26, pose: 'levers', dress: 'tanker' }, { who: 'gunner', x: -0.2, y: -0.31, z: 0.26, pose: 'grip', dress: 'tanker' }],
    gun: { at: [0.66, -0.31, 0.86], traverse: 15, elevation: [-8, 15], calibre: 8, length: 0.62, pen: 8, reload: 0.1 },
    armour: { front: 12, side: 8, rear: 6 }, hook: [-1.45, 0.42],
    as: {
      a: { length: 3.1, width: 1.9, height: 1.05, tracks: { length: 2.8, width: 0.26, gauge: 1.34, scale: 0.62 }, hook: [-1.45, 0.42],
        seats: [{ who: 'driver', x: 0.06, y: 0.31, z: 0.26, pose: 'levers', dress: 'tanker' }, { who: 'gunner', x: -0.02, y: -0.3, z: 0.26, pose: 'grip', dress: 'tanker' }],
        gun: { at: [0.84, -0.3, 0.86], traverse: 15, elevation: [-8, 15], calibre: 8, length: 0.62, pen: 8, reload: 0.1 } },
      b: { length: 3.07, width: 1.89, height: 1.05, tracks: { length: 2.8, width: 0.26, gauge: 1.32, scale: 0.62 }, hook: [-1.42, 0.42],
        seats: [{ who: 'driver', x: -0.75, y: 0.31, z: 0.26, pose: 'levers', dress: 'tanker' }, { who: 'gunner', x: -0.76, y: -0.31, z: 0.26, pose: 'grip', dress: 'tanker' }],
        gun: { at: [0.1, -0.31, 0.86], traverse: 15, elevation: [-8, 15], calibre: 8, length: 0.62, pen: 8, reload: 0.1 } },
    },
  },
  turret_tankette: {
    name: 'Tankette (one-man turret)', versions: ['standard', 'a', 'b'],
    length: 3.31, width: 1.66, height: 2.01, up: 0.65, over: true,
    tracks: { length: 3.0, width: 0.25, gauge: 1.12, scale: 0.7 },
    seats: [{ who: 'driver', x: 0.42, y: 0.36, z: 0.32, pose: 'crouch', dress: 'tanker' }, { who: 'commander', x: -0.24, y: -0.2, z: 0.42, pose: 'look', dress: 'tank commander', on: 'turret' }],
    gun: { at: [-0.12, -0.2, 1.46], out: 0.42, traverse: 180, elevation: [-8, 25], calibre: 20, length: 1.15, pen: 38, reload: 1 },
    armour: { front: 14, side: 10, rear: 8 }, hook: [-1.56, 0.44],
    as: {
      a: { length: 3.4, width: 1.92, height: 1.95, tracks: { length: 3.1, width: 0.29, gauge: 1.3, scale: 0.7 }, hook: [-1.6, 0.46],
        seats: [{ who: 'driver', x: 0.5, y: 0.36, z: 0.32, inside: true }, { who: 'commander', x: -0.28, y: -0.08, z: 0.31, pose: 'look', dress: 'tank commander', on: 'turret' }],
        gun: { at: [-0.18, -0.08, 1.4], out: 0.42, traverse: 180, elevation: [-8, 25], calibre: 20, length: 1.15, pen: 38, reload: 1 } },
      b: { length: 3.4, width: 1.94, height: 2.1, tracks: { length: 3.1, width: 0.29, gauge: 1.3, scale: 0.7 }, hook: [-1.6, 0.46],
        seats: [{ who: 'driver', x: 0.5, y: 0.5, z: 0.32, inside: true }, { who: 'commander', x: 0.06, y: -0.2, z: 0.4, pose: 'look', dress: 'tank commander', on: 'turret' }],
        gun: { at: [0.16, -0.2, 1.48], out: 0.44, traverse: 180, elevation: [-8, 25], calibre: 20, length: 1.15, pen: 38, reload: 1 } },
    },
  },
  assault_gun: {
    name: 'Assault gun (closed, short gun)', versions: ['standard'],
    length: 6.14, width: 3.68, height: 2.27, up: 1.0,
    tracks: { length: 5.8, width: 0.42, gauge: 2.7 },
    seats: [{ who: 'driver', x: 1.2, y: 0.76, z: 0.5, inside: true }, { who: 'gunner', x: 0.6, y: 0.42, z: 0.5, inside: true },
      { who: 'commander', x: -0.1, y: 0.62, z: 0.88, pose: 'look', dress: 'tank commander' }, { who: 'loader', x: 0.05, y: -0.55, z: 0.8, pose: 'watch', dress: 'tanker' }],
    gun: { at: [2.02, -0.16, 1.56], traverse: 10, elevation: [-5, 20], calibre: 105, length: 1.5, pen: 60, reload: 8 },
    armour: { front: 120, side: 30, rear: 20 }, hook: [-2.98, 0.72],
  },
  infantry_gun: {
    name: 'Light infantry support gun', versions: ['firing', 'pushed'],
    length: 2.15, lengths: { pushed: 2.18 }, heights: { pushed: 0.97 }, width: 1.23, height: 1.1, up: 0.4, over: true, onFoot: true,
    wheels: { r: 0.4, w: 0.12, out: 0.55, axles: [0], steer: 0, travel: 0, dual: [false] }, trail: -1.62,
    seats: [{ who: 'gunner', x: -0.86, y: 0.41, z: 0, pose: 'sight', dress: 'gunner', only: 'firing' }, { who: 'loader', x: -0.98, y: -0.52, z: 0, pose: 'hold', dress: 'loader', only: 'firing', turn: 0.25 },
      { who: 'commander', x: -1.35, y: 0.95, z: 0, pose: 'peer', dress: 'gun commander', only: 'firing' }, { who: 'ammunition', x: -1.92, y: -1.16, z: 0, pose: 'reach', dress: 'gunner', only: 'firing' },
      { who: 'left wheel', x: -0.86, y: 0.55, z: 0, pose: 'shove', dress: 'gunner', only: 'pushed', walks: 0 }, { who: 'right wheel', x: -0.86, y: -0.55, z: 0, pose: 'shove', dress: 'loader', only: 'pushed', walks: 4 },
      { who: 'left trail', x: -1.82, y: 0.36, z: 0, pose: 'heave', dress: 'gunner', only: 'pushed', walks: 3 }, { who: 'right trail', x: -1.82, y: -0.36, z: 0, pose: 'heave', dress: 'gun commander', only: 'pushed', walks: 6 }],
    gun: { at: [0.04, 0, 0.72], traverse: 8, elevation: [-6, 45], calibre: 75, length: 0.72, pen: 40, reload: 4, shell: 45 },
    armour: { front: 5 }, hook: [-1.72, 0.32],
  },
  // Of the second faction; numbers of armour and guns are a suggestion.
  landship: {
    name: 'Heavy tank of the second faction (two turrets)', versions: ['standard'], faction: 2,
    length: 8.61, width: 4.75, height: 3.41, up: 1.2, over: true,
    tracks: { length: 8.6, width: 0.8, gauge: 2.7 },
    seats: [{ who: 'driver', x: 1.7, y: 0.66, z: 0.65, inside: true }, { who: 'machine gunner', x: 2.2, y: -0.66, z: 0.65, inside: true }, { who: 'gunner', x: 0.3, y: 0.5, z: 1.1, inside: true },
      { who: 'commander', x: -0.8, y: -0.6, z: 1.83, pose: 'look', dress: 'tank commander', on: 'turret' }, { who: 'loader', x: -0.6, y: 0.6, z: 1.81, pose: 'watch', dress: 'tanker', on: 'turret' }],
    gun: { at: [-0.3, 0, 2.5], out: 1.28, traverse: 180, elevation: [-5, 18], calibre: 105, length: 2.9, pen: 95, reload: 11 },
    second: { at: [2.35, -0.66, 1.86], out: 0.51, traverse: 75, elevation: [-1, 12], calibre: 8, length: 0.55, pen: 8, reload: 0.1 },
    armour: { front: 70, side: 60, rear: 45, turret: 70 }, hook: [-3.62, 0.78],
  },
  cutter: {
    name: 'Tankette of the second faction (cylinders across the tail)', versions: ['standard'], faction: 2,
    length: 3.95, width: 2.2, height: 2.26, up: 0.65, over: true,
    tracks: { length: 3.75, width: 0.36, gauge: 1.2 },
    seats: [{ who: 'driver', x: 0.55, y: 0.2, z: 0.36, inside: true }, { who: 'commander', x: -0.36, y: 0.08, z: 0.6, pose: 'look', dress: 'tank commander', on: 'turret' }],
    gun: { at: [-0.2, 0, 1.66], out: 0.46, traverse: 180, elevation: [-6, 20], calibre: 20, length: 1.25, pen: 38, reload: 1 },
    armour: { front: 20, side: 14, rear: 8, turret: 16 }, hook: [-1.72, 0.27],
  },
  sloop: {
    name: 'Light tank of the second faction (round turret, driver in a post)', versions: ['standard'], faction: 2,
    length: 4.74, width: 2.4, height: 2.23, up: 0.75, over: true,
    tracks: { length: 4.75, width: 0.38, gauge: 1.56 },
    seats: [{ who: 'driver', x: 1.48, y: 0.36, z: 0.42, inside: true }, { who: 'gunner', x: 0.65, y: 0.38, z: 0.5, inside: true }, { who: 'commander', x: 0.33, y: 0, z: 0.8, pose: 'look', dress: 'tank commander', on: 'turret' }],
    gun: { at: [0.45, 0, 1.66], out: 0.8, beside: [0.42, -0.28], traverse: 180, elevation: [-8, 20], calibre: 37, length: 1.2, pen: 55, reload: 3 },
    armour: { front: 28, side: 16, rear: 12, turret: 28 }, hook: [-2.2, 0.46],
  },
  frigate: {
    name: 'Medium tank of the second faction (a gun in the hull, a gun in the turret)', versions: ['standard'], faction: 2,
    length: 6.62, width: 3.26, height: 2.83, up: 1.0, over: true,
    tracks: { length: 6.6, width: 0.54, gauge: 2.0 },
    seats: [{ who: 'driver', x: 2.0, y: 0.52, z: 0.52, inside: true }, { who: 'hull gunner', x: 1.7, y: -0.2, z: 0.52, inside: true }, { who: 'hull loader', x: 1.2, y: -0.62, z: 0.52, inside: true },
      { who: 'gunner', x: 0.75, y: -0.45, z: 0.95, inside: true }, { who: 'commander', x: 0.19, y: 0.42, z: 1.45, pose: 'look', dress: 'tank commander', on: 'turret' }],
    gun: { at: [0.5, 0, 2.22], out: 1.0, beside: [0.42, -0.4], traverse: 180, elevation: [-8, 20], calibre: 47, length: 1.95, pen: 75, reload: 3 },
    second: { at: [2.46, -0.52, 1.42], traverse: 10, elevation: [-8, 15], calibre: 75, length: 1.05, pen: 60, reload: 6 },
    armour: { front: 50, side: 35, rear: 25, turret: 50 }, hook: [-2.95, 0.56],
  },
  barge: {
    name: 'Truck of the second faction (4 wheels, cab over the engine)', versions: ['covered', 'open'], faction: 2,
    length: 7.44, width: 2.51, height: 3.03, up: 1.15,
    wheels: { r: 0.52, w: 0.28, out: 1.02, axles: [2.35, -1.95], steer: 1, travel: 0.09, dual: [false, false] },
    seats: [{ who: 'driver', x: 2.15, y: 0.42, z: 0.98, pose: 'drive', dress: 'gunner' }, { who: 'mate', x: 2.15, y: -0.42, z: 0.98, pose: 'ride', dress: 'loader' }],
    bed: { from: -3.46, to: 0.96, wide: 2.3, floor: 1.36, high: 0.5 }, hook: [-3.6, 0.82],
  },
  skiff: {
    name: 'Light car of the second faction (plated)', versions: ['closed', 'gun'], faction: 2,
    length: 4.46, width: 2.17, height: 2.13, up: 0.8,
    wheels: { r: 0.42, w: 0.22, out: 0.92, axles: [1.5, -1.3], steer: 1, travel: 0.08, dual: [false, false] },
    seats: [{ who: 'driver', x: 0.05, y: 0.36, z: 0.58, pose: 'drive', dress: 'gunner' }, { who: 'front seat', x: 0.05, y: -0.36, z: 0.58, pose: 'ride', dress: 'gun commander' },
      { who: 'rear left', x: -0.86, y: 0.36, z: 0.58, inside: true }, { who: 'rear right', x: -0.86, y: -0.36, z: 0.58, inside: true }],
    armour: { front: 12, side: 9, rear: 6 }, hook: [-2.08, 0.62],
    as: { gun: {
      height: 1.95, seats: [{ who: 'driver', x: 0.05, y: 0.36, z: 0.58, pose: 'drive', dress: 'gunner' }, { who: 'front seat', x: 0.05, y: -0.36, z: 0.58, pose: 'ride', dress: 'gun commander' },
        { who: 'machine gunner', x: -1.385, y: 0, z: 0.69, pose: 'swing', dress: 'gunner', on: 'turret' }],
      gun: { at: [-0.92, 0, 2.11], traverse: 180, elevation: [-5, 35], calibre: 8, length: 0.89, pen: 8, reload: 0.1 },
    } },
  },
  monitor: {
    name: 'Armoured car of the second faction (4 wheels, drum turret)', versions: ['standard'], faction: 2,
    length: 5.52, width: 2.4, height: 2.98, up: 1.05, over: true,
    wheels: { r: 0.5, w: 0.26, out: 1.0, axles: [1.72, -1.62], steer: 1, travel: 0.08, dual: [false, false] },
    seats: [{ who: 'driver', x: 0.38, y: 0.42, z: 0.6, pose: 'drive', dress: 'tanker' }, { who: 'gunner', x: -0.62, y: 0.38, z: 0.82, inside: true },
      { who: 'commander', x: -1.12, y: 0, z: 1.72, pose: 'look', dress: 'tank commander', on: 'turret' }],
    gun: { at: [-0.75, 0, 2.31], out: 0.98, side: -0.2, beside: [0.47, -0.12], traverse: 180, elevation: [-10, 25], calibre: 47, length: 0.97, pen: 30, reload: 4 },
    armour: { front: 18, side: 14, rear: 10, turret: 18 }, hook: [-2.66, 0.6],
  },
  launch: {
    name: 'Troop carrier of the second faction (half-track)', versions: ['empty', 'loaded'], faction: 2,
    length: 6.52, width: 2.3, height: 1.97, up: 0.95,
    wheels: { r: 0.44, w: 0.22, out: 0.95, axles: [2.1], steer: 1, travel: 0.08, dual: [false], about: -1.46 }, tracks: { length: 3.3, width: 0.32, gauge: 1.36 },
    seats: [{ who: 'driver', x: 0.2, y: 0.36, z: 0.62, inside: true }, { who: 'commander', x: 0.2, y: -0.36, z: 0.62, inside: true }, { who: 'machine gunner', x: -0.4, y: 0, z: 0.88, pose: 'swing', dress: 'gunner', on: 'turret' },
      ...[1, -1].flatMap((s) => [-1.12, -1.7, -2.28, -2.86].map((x, i) => ({ who: `${s > 0 ? 'left' : 'right'} ${i + 1}`, x, y: s * 0.63, z: 0.88, turn: -s * Math.PI / 2, pose: 'ride', dress: 'infantry', only: 'loaded' })))],
    gun: { at: [-0.28, 0, 2.3], out: 0.345, traverse: 100, elevation: [-5, 35], calibre: 8, length: 0.89, pen: 8, reload: 0.1 },
    armour: { front: 12, side: 9, rear: 8 }, hook: [-3.32, 0.6],
  },
  gunboat: {
    name: 'Gun carrier of the second faction (half-track)', versions: ['standard'], faction: 2,
    length: 6.52, width: 2.44, height: 2.62, up: 1.0, over: true,
    wheels: { r: 0.44, w: 0.22, out: 0.95, axles: [2.1], steer: 1, travel: 0.08, dual: [false], about: -1.46 }, tracks: { length: 3.3, width: 0.32, gauge: 1.36 },
    seats: [{ who: 'driver', x: 0.2, y: 0.36, z: 0.62, inside: true }, { who: 'commander', x: 0.2, y: -0.36, z: 0.62, inside: true },
      { who: 'gunner', x: -2.3, y: 0.46, z: 1.08, pose: 'lay', dress: 'gunner', on: 'turret' }, { who: 'loader', x: -2.3, y: -0.47, z: 1.08, pose: 'hold', dress: 'loader', on: 'turret' }],
    gun: { at: [-1.85, 0, 2.2], traverse: 180, elevation: [-3, 70], calibre: 37, length: 2.0, pen: 50, reload: 0.6, shell: 37 },
    armour: { front: 12, side: 9, turret: 10 }, hook: [-3.32, 0.6],
  },
  tug: {
    name: 'Gun tractor of the second faction (half-track)', versions: ['standard'], faction: 2,
    length: 6.26, width: 2.27, height: 2.45, up: 1.0,
    wheels: { r: 0.46, w: 0.24, out: 0.94, axles: [2.0], steer: 1, travel: 0.08, dual: [false], about: -1.46 }, tracks: { length: 3.3, width: 0.32, gauge: 1.36 },
    seats: [{ who: 'driver', x: 0.38, y: 0.42, z: 0.72, pose: 'drive', dress: 'gunner' }, { who: 'commander', x: 0.38, y: -0.42, z: 0.72, pose: 'ride', dress: 'gun commander' },
      ...[0.62, 0, -0.62].map((y, i) => ({ who: `gunner ${i + 1}`, x: -0.66, y, z: 0.86, pose: 'ride', dress: i === 1 ? 'loader' : 'gunner' }))],
    hook: [-3.17, 0.66],
  },
  bombard: {
    name: 'Assault gun of the second faction (closed, a short heavy gun)', versions: ['standard'], faction: 2,
    length: 6.62, width: 3.26, height: 2.67, up: 1.0, over: true,
    tracks: { length: 6.6, width: 0.54, gauge: 2.0 },
    seats: [{ who: 'driver', x: 2.0, y: 0.52, z: 0.52, inside: true }, { who: 'gunner', x: 1.1, y: 0.5, z: 0.7, inside: true }, { who: 'loader', x: 0.5, y: -0.6, z: 0.6, inside: true },
      { who: 'commander', x: -0.05, y: 0.62, z: 1.31, pose: 'look', dress: 'tank commander' }],
    gun: { at: [2.14, -0.25, 1.84], traverse: 8, elevation: [-4, 18], calibre: 150, length: 1.34, pen: 60, reload: 12 },
    armour: { front: 70, side: 40, rear: 25 }, hook: [-2.95, 0.56],
  },
  culverin: {
    name: 'Tank destroyer of the second faction (open behind, long gun)', versions: ['standard'], faction: 2,
    length: 5.58, width: 2.43, height: 2.33, up: 0.85,
    tracks: { length: 5.48, width: 0.38, gauge: 1.56 },
    seats: [{ who: 'driver', x: 1.9, y: 0.36, z: 0.42, inside: true }, { who: 'gunner', x: -1.22, y: 0.36, z: 0.8, pose: 'lay', dress: 'tanker', on: 'turret' },
      { who: 'loader', x: -1.44, y: -0.42, z: 0.8, pose: 'hold', dress: 'tanker' }, { who: 'commander', x: -2.08, y: 0.38, z: 0.8, pose: 'look', dress: 'tank commander' }],
    gun: { at: [-0.24, 0, 1.84], traverse: 10, elevation: [-6, 14], calibre: 75, length: 4.2, pen: 145, reload: 6, shell: 75 },
    armour: { front: 28, side: 14, rear: 10 }, hook: [-2.68, 0.46],
  },
  freighter: {
    name: 'Heavy truck of the second faction (6 wheels, cab over the engine)', versions: ['covered', 'open'], faction: 2,
    length: 9.19, width: 2.76, height: 3.53, heights: { open: 3.09 }, up: 1.4,
    wheels: { r: 0.72, w: 0.38, out: 1.08, axles: [2.55, -1.7, -3.44], steer: 1, travel: 0.09, dual: [false, false, false] },
    seats: [{ who: 'driver', x: 2.3, y: 0.46, z: 1.29, pose: 'drive', dress: 'gunner' }, { who: 'mate', x: 2.3, y: -0.46, z: 1.29, pose: 'ride', dress: 'loader' }],
    bed: { from: -4.6, to: 1.24, wide: 2.64, floor: 1.62, high: 0.56 }, hook: [-5.02, 0.86],
  },
  mortar: {
    name: 'Light mortar (3 men)', versions: ['set up', 'changing', 'carried'], team: true, crew: 3,
    length: 1.5, width: 1.4, height: 0.9, gun: { calibre: 60, length: 0.68, elevation: [45, 80], traverse: 8, reload: 3 },
  },
  tripod_gun: {
    name: 'Machine gun on a tripod (3 men)', versions: ['set up', 'changing', 'carried'], team: true, crew: 3,
    length: 1.6, width: 1.1, height: 0.66, gun: { at: [0, 0, 0.55], calibre: 8, length: 0.66, elevation: [-10, 20], traverse: 40, reload: 0.1 },
  },
};
/** The sizes of one version. */
export const sizeOf = (kind, version) => ({ ...SIZES[kind], ...SIZES[kind].as?.[version] });
const BODIES = { truck, prime_mover: primeMover, light_destroyer: destroyer, utility_car: utilityCar, heavy_truck: hauler, tankette: openTankette, turret_tankette: turretTankette, assault_gun: assaultGun, infantry_gun: infantryGun, landship, cutter, sloop, frigate, barge, skiff, monitor, launch, gunboat, tug, bombard, culverin, freighter };

let glass = null;
/** The one glass of all windscreens. */
function glassMaterial() {
  glass ||= new THREE.MeshStandardMaterial({ color: '#9fb4b4', transparent: true, opacity: 0.26, roughness: 0.15, metalness: 0.1, depthWrite: false, side: THREE.DoubleSide });
  return glass;
}

/** What a vehicle and a gun on tow have in common: a frame whose z counts from the ground, and paint. */
export class Drawn3D {
  constructor(id, color, up) {
    Object.assign(this, { unit: { id }, side: color, paint: paintOf(color), up });
    this.root = new THREE.Group(); this.frame = new THREE.Group();
    this.frame.position.z = -up; this.root.add(this.frame);
    this.grime = grime();
    for (const spot of [...this.grime.uScar.value, ...this.grime.uOpen.value, this.grime.uLid.value]) spot.w = 0;          // no hits, no fire
    this.material = weatheredMaterial(this.grime);
    this.numbers = []; this.links = []; this.riders = []; this.axles = [];
    this.turret = new THREE.Group(); this.gun = new THREE.Group(); this.barrel = new THREE.Group();
    this.gun.add(this.barrel); this.turret.add(this.gun);
    this.grime.uSeed.value = noise((id.charCodeAt(0) || 0) * 53 + (parseInt(id.slice(1), 10) || 0), 1) * 50;
  }

  /** An axle across the vehicle at x, with its wheels: it tips and rises with them. `width` is of one side's wheel, or pair. */
  _axle(parent, x, r, width, out, { dual = false, steers = false, travel = 0, shape = null } = {}) {
    const group = new THREE.Group(), kit = new Kit(), geometry = shape || roadWheel(r, width, this._shade(1.1), dual);
    group.position.set(x, 0, r); parent.add(group);
    kit.add(new THREE.CylinderGeometry(r * 0.13, r * 0.13, 2 * out, 8), STEEL);
    if (!steers) kit.add(new THREE.SphereGeometry(r * 0.36, 10, 7), this._shade(0.6));
    for (const s of [1, -1]) kit.add(new THREE.CylinderGeometry(r * 0.3, r * 0.3, 0.07, 10), DARK, at(0, s * (out - width * 0.5 - 0.02), 0));
    this._mesh(kit, group, WHEEL);
    const wheels = [1, -1].map((s) => {
      const pivot = new THREE.Group(), mesh = new THREE.Mesh(geometry, this.material);
      mesh.castShadow = mesh.receiveShadow = true;
      pivot.position.y = s * out; pivot.add(mesh); group.add(pivot);
      return { pivot, mesh, side: s };
    });
    this.axles.push({ group, wheels, x, r, out, steers, travel });
  }

  /** Dirt and wear, each from 0 to 1, as on the machines. */
  _use({ dirt, wear, powder }) {
    const u = this.grime;
    u.uMud.value = dirt; u.uWear.value = wear; u.uPowder.value = powder;
    for (const m of this.links) trackColor(m.color, dirt, 0);
    for (const m of this.numbers) numberColor(m.color, dirt, 0);
  }
}
for (const name of ['_mesh', '_shade', '_number']) Drawn3D.prototype[name] = Machine3D.prototype[name];

export class Vehicle3D extends Drawn3D {
  /** `kind` and `version` are of SIZES; `land` is {ground}, for the wheels to follow; `empty` leaves the men out. */
  constructor(kind, color, { id = 'a1', version = SIZES[kind].versions[0], land = null, empty = false } = {}) {
    const size = sizeOf(kind, version);
    super(id, color, size.up);
    Object.assign(this, { kind, size, version, land });
    const kit = new Kit(), panes = new Kit();
    if (size.gun) this._gunAt(size.gun);
    if (size.second) {
      this.turret2 = new THREE.Group(); this.gun2 = new THREE.Group();
      this.turret2.position.set(...size.second.at); this.gun2.position.x = size.second.out || 0;
      this.turret2.add(this.gun2); this.frame.add(this.turret2);
    }
    BODIES[kind](this, kit, panes);
    if (kit.pos.length) this.body = this._mesh(kit, this.frame, HULL);
    if (panes.pos.length) { const pane = new THREE.Mesh(panes.geometry(), glassMaterial()); pane.name = 'glass'; this.frame.add(pane); }
    if (size.wheels) {
      const { r, w, out, axles, steer, travel, dual } = size.wheels;
      axles.forEach((x, i) => this._axle(this.frame, x, r, dual[i] ? w * 2.05 : w, out - (dual[i] ? w * 0.4 : 0), { dual: dual[i], steers: i < steer, travel, shape: this.wheelShape }));
      const fixed = axles.slice(steer);
      this.pivotAt = size.wheels.about ?? fixed.reduce((a, b) => a + b, 0) / fixed.length; this.wheelbase = axles[0] - this.pivotAt || 1;
    }
    this.grime.uLong.value = size.length / 2;
    this.crew = new Map();
    this.walkers = [];
    for (const { who, x, y, z, pose, dress: job, only, inside, on, turn = 0, walks } of empty ? [] : size.seats) {
      if (inside || (only && only !== version)) continue;
      const dress = size.faction === 2 ? `${job} 2` : job;
      const steps = walks === undefined ? null : Array.from({ length: STRIDE }, (_, i) => crewGeometry(color, `${pose}${(i + walks) % STRIDE}`, dress));
      const man = new THREE.Mesh(steps ? steps[0] : crewGeometry(color, pose, dress, size.gun?.shell), this.material);
      man.rotation.z = turn; man.castShadow = true; man.name = 'man';
      if (on) { const [gx, gy, gz] = size.gun.at; man.position.set(x - gx, y - gy, z - gz); } else man.position.set(x, y, z);
      (on ? this.turret : this.frame).add(man); this.crew.set(who, man);
      if (steps) this.walkers.push({ man, steps });
    }
    this.update({ pos: [0, 0, size.up], rot: [1, 0, 0, 0], turret: 0, gun: 0, left: 0, right: 0, steer: 0 });
  }

  /** The gun turns about an upright through `at`, and tips about the same point. */
  _gunAt({ at: [x, y, z], length, out = 0, side = 0 }) {
    this.turret.position.set(x, y, z); this.frame.add(this.turret);
    this.grime.uTurret.value.set(x, y, z); this.grime.uMuzzle.value = x + out + length; this.gun.position.set(out, side, 0); this.grime.uGun.value.set(out, side, 0);
  }

  /** Show it: `pose` as for a machine (Replay.pose), `use` how dirty and worn it is. */
  update(pose, use = NEW) {
    this.root.position.set(...pose.pos);
    this.root.quaternion.set(pose.rot[1], pose.rot[2], pose.rot[3], pose.rot[0]);
    if (this.size.gun) this.gun.rotation.y = this._aim(this.size.gun, this.turret, pose.turret, pose.gun) - (this.level || 0);
    if (this.size.second) this.gun2.rotation.y = this._aim(this.size.second, this.turret2, pose.turret2 || 0, pose.gun2 || 0);
    this.roll?.(pose.left, pose.right);
    if (this.belts) {
      const runs = [pose.left, pose.right].map((run) => run / (this.size.tracks.scale || 1));
      runs.forEach((run, i) => { this.belts[i].material.map.offset.y = (run / LINK) % 1; });
      if (runs[0] !== this.rolled[0] || runs[1] !== this.rolled[1]) rollTracks(this, ...runs);
    }
    const k = Math.tan(pose.steer || 0) / (this.wheelbase || 1);
    for (const { group, wheels, x, r, out, steers, travel } of this.axles) {
      const [l, rr] = wheels.map(({ side }) => (this.land ? wheelLift(this.land.ground, pose.pos, pose.rot, x, side * out, -this.up, travel, travel) : 0));
      group.position.z = r + (l + rr) / 2; group.rotation.x = Math.atan2(l - rr, 2 * out);
      for (const { pivot, mesh, side } of wheels) {
        pivot.rotation.z = steers ? Math.atan(k * (x - this.pivotAt) / (1 - k * side * out)) : 0;
        mesh.rotation.y = (side > 0 ? pose.left : pose.right) / r;
      }
    }
    for (const { man, steps } of this.walkers) man.geometry = steps[((Math.floor((pose.left + pose.right) / 2 / 1.3 * STRIDE) % STRIDE) + STRIDE) % STRIDE];
    this._use(use);
    if (this.towed) this._pull(pose, use);
  }

  /** Turn a turret as far as it goes, and say how its gun is tipped. */
  _aim({ traverse, elevation: [low, high] }, group, turn, rise) {
    const rad = Math.PI / 180, most = traverse * rad;
    group.rotation.z = traverse < 180 ? Math.min(most, Math.max(-most, turn)) : turn;
    return -Math.min(high * rad, Math.max(low * rad, rise));
  }

  /** Hang a gun (TowedGun3D) on the hook; `turn` is how far it swings out behind. */
  tow(gun, turn = 0) {
    this.towed = { gun, turn };
    this.frame.add(gun.root);
    this._pull({ left: 0, right: 0 }, NEW);
  }

  _pull({ left, right }, use) {
    const { gun, turn } = this.towed, [x, z] = this.size.hook;
    gun.follow(new THREE.Vector3(x, 0, z), turn, (left + right) / 2, use);
  }
}
