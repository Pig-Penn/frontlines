// The two machines of a battle whose gun sits in a casemate, without a turret, by
// their hull's id: the drawings of destroyer.js and assault.js put on a Machine3D
// (machines.js), and the men who are seen in them. Their shapes count from the
// ground, as vehicles.js has them, so they hang in a `frame` that far under the
// centre of mass. Only the gun turns with the engine's `turret` angle; on the tank
// destroyer its saddle and the gunner turn with it.

import * as THREE from '../vendor/three.module.min.js';
import { Kit } from './shapes.js';
import { crewGeometry } from './crew.js';
import { HULL, TURRET } from './weather.js';
import { ASSAULT_ROOF, assaultGun, assaultPlate } from './assault.js';
import { destroyer, destroyerPlate } from './destroyer.js';

/** `size`: what a drawing reads, as SIZES in vehicles.js has it under `drawing` (a test compares them; a battle does
 * not load that list, which knows many vehicles that are not in the game). The gun's calibre, length, penetration and
 * reload are the design's. `plate` puts a hit on the drawing; `vents`: where smoke and soot come out, (x, y, z, size)
 * from the ground; `pen`: the inside that a blown-up one shows, `roof`: the roof that splits, `within`: where fire then
 * comes out; `droop`: how far a lost one's gun sinks, in radians. */
export const CASEMATES = {
  tank_destroyer: {
    drawing: 'light_destroyer', body: destroyer, plate: destroyerPlate, droop: 0.19, within: () => [-0.8, 0, 1.1],
    pen: { floor: 0.52, outline: [[-2.05, -0.95], [0.15, -0.95], [0.15, 0.95], [-2.05, 0.95]] },
    size: {
      length: 4.9, up: 0.85, tracks: { length: 4.6, width: 0.38, gauge: 2.0 }, armour: { front: 25, side: 12, rear: 10 }, hook: [-2.38, 0.6],
      gun: { at: [0.5, 0, 1.5], traverse: 12, elevation: [-6, 14], calibre: 75, length: 3.6, pen: 135, reload: 6 },
      seats: [{ who: 'driver', x: 1.2, y: 0.56, z: 0.5, inside: true }, { who: 'gunner', x: -0.46, y: 0.56, z: 0.52, pose: 'lay', dress: 'tanker', on: 'turret' },
        { who: 'commander', x: -1.65, y: 0.45, z: 0.52, pose: 'look', dress: 'tank commander' }, { who: 'loader', x: -1.2, y: -0.6, z: 0.52, pose: 'serve', dress: 'tanker', turn: 0.35 }],
    },
    vents: [[1.14, -0.62, 1.11, 0.45], [1.24, 0.56, 1.1, 0.32], [-2.1, 0, 0.9, 0.3]],
  },
  assault_gun: {
    drawing: 'assault_gun', body: assaultGun, plate: assaultPlate, roof: ASSAULT_ROOF, droop: 0.11, within: () => [0.4, 0, 2.0],
    pen: { floor: ASSAULT_ROOF.floor, outline: ASSAULT_ROOF.rim },
    size: {
      length: 6.14, up: 1.0, tracks: { length: 5.8, width: 0.42, gauge: 2.7 }, armour: { front: 120, side: 30, rear: 20 }, hook: [-2.98, 0.72],
      gun: { at: [2.02, -0.16, 1.56], traverse: 10, elevation: [-5, 20], calibre: 105, length: 1.5, pen: 60, reload: 8 },
      seats: [{ who: 'driver', x: 1.2, y: 0.76, z: 0.5, inside: true }, { who: 'gunner', x: 0.6, y: 0.42, z: 0.5, inside: true },
        { who: 'commander', x: -0.1, y: 0.62, z: 0.88, pose: 'look', dress: 'tank commander' }, { who: 'loader', x: 0.05, y: -0.55, z: 0.8, pose: 'watch', dress: 'tanker' }],
    },
    vents: [[-1.92, 0.55, 1.36, 0.6], [-1.92, -0.55, 1.36, 0.6], [-0.1, 0.62, 2.23, 0.36], [0.05, -0.55, 2.1, 0.4]],
  },
};

/** Put a drawing on a machine: its hull, what turns, its running gear and its numbers. */
export function casemate(m, drawn) {
  const own = m.spec.gun, gun = { ...drawn.size.gun };
  for (const key of ['calibre', 'length', 'pen', 'reload']) if (Number.isFinite(own[key])) gun[key] = own[key];
  const size = { ...drawn.size, gun }, [x, y, z] = gun.at, kit = new Kit();
  Object.assign(m, { casemate: drawn, size, up: size.up, frame: new THREE.Group(), turretAt: [x, y, z - size.up] });
  m.frame.position.z = -size.up; m.root.add(m.frame);
  m.gun.position.set(gun.out || 0, gun.side || 0, 0);
  drawn.body(m, kit);
  m.body = m._mesh(kit, m.frame, HULL);
  m.top = m.turret.children.find((o) => o.isMesh) || m._mesh(new Kit(), m.turret, TURRET);          // the saddle, if it has one
  const parts = m.body.geometry.userData.parts;
  for (const [mesh, id] of m.onParts) {
    const part = parts.find((p) => p.info && p.info.id === id);
    if (part) m._carry(`body${part.from}`, mesh);
  }
  const root = ([px, py, pz]) => [px, py, pz - size.up];
  m.vents = drawn.vents;
  m.enginePlace = root(drawn.vents[0]);
  m.blastPlace = root(drawn.within());
  m.vent = [0, 0, 0, 0];
}

/** The men who are seen: not the driver, nor a gunner behind closed plate. */
export function casemateCrew(m) {
  for (const seat of m.size.seats) {
    if (seat.inside || !(seat.who in (m.spec.turret.inside || {}))) continue;
    const man = new THREE.Mesh(crewGeometry(m.side, seat.pose, seat.dress, m.size.gun.calibre), m.material);
    man.castShadow = true; man.name = 'man';
    (seat.on ? m.turret : m.frame).add(man);
    m.crew.set(seat.who, man);
    casemateMan(m, man, seat.who, { crew: {}, status: 'fighting' }, 99, false);
  }
}

/** One man at this moment: at work, loading after a shot, down under fire, hurt, or lost. */
export function casemateMan(m, man, who, state, sinceShot, ducking) {
  const lost = state.crew[who] === 'lost', hurt = state.crew[who] === 'hurt', closed = !m.spec.turret.open;
  man.visible = (lost || state.status === 'fighting') && m.look !== 'blown';          // nobody is left when it goes up
  if (!man.visible) return;
  const seat = m.size.seats.find((s) => s.who === who), [gx, gy, gz] = m.size.gun.at, { reload } = m.size.gun;
  let pose = seat.pose, turn = seat.turn || 0, pitch = hurt ? 0.22 : 0, back = 0, down = 0;
  // Behind closed plate only what is over the roof may move when he sags: he bends at the rim of his hatch, not at his feet.
  const rim = closed ? m.casemate.roof.z + (who === 'commander' ? 0.18 : 0.04) - seat.z : 0;
  if (lost) {
    if (closed) { pose = 'watch'; pitch = 1.3; }          // he hangs forward out of his hatch
    else pose = 'slump';
  } else if (ducking) {
    pose = 'duck';
  } else if (who === 'gunner') {
    back = sinceShot < 0.5 ? (1 - sinceShot / 0.5) * 0.05 : 0;          // thrown back from the sight
    pitch -= back * 3.6;
  } else if (who === 'loader' && sinceShot < 0.7) {
    pose = 'watch';          // clear of the breech
  } else if (who === 'loader' && sinceShot < reload * 0.82) {
    // In the closed one he is down inside; in the open one he takes a round from the rack and puts it in.
    if (closed) { pose = 'stoop'; down = 0.5; }
    else if (sinceShot < reload * 0.45) { pose = 'stoop'; turn = -1.25; }
    else { pose = 'thrust'; turn = 0.45; }
  }
  const geometry = crewGeometry(m.side, pose, seat.dress, m.size.gun.calibre);
  if (man.geometry !== geometry) man.geometry = geometry;
  const sag = closed && (lost || hurt) ? pitch : 0;
  man.position.set(seat.x - back - rim * Math.sin(sag), seat.y, seat.z - down + rim * (1 - Math.cos(sag)));
  if (seat.on) { man.position.x -= gx; man.position.y -= gy; man.position.z -= gz; }
  man.rotation.set(0, pitch, turn);
}
