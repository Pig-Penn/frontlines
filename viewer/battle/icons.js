// The sign of every kind of unit, after the ones on staff maps: a cross for rifles, an oval for tracks, a chevron for guns
// against tanks, an arch for guns against planes. The same sign stands on the field, in the rosters and in the reports.

import { s } from '../util.js';

/** kind: [the word for one, for more, the lines of its sign in a frame of 24 by 16]. In the order in which they are listed. */
export const KINDS = {
  tank: ['tank', 'tanks', ['M8 4H16A4 4 0 0 1 16 12H8A4 4 0 0 1 8 4Z']],
  destroyer: ['tank destroyer', 'tank destroyers', ['M7 3H17A5 5 0 0 1 17 13H7A5 5 0 0 1 7 3Z', 'M7 12.5L12 5L17 12.5']],
  assault: ['assault gun', 'assault guns', ['M7 3H17A5 5 0 0 1 17 13H7A5 5 0 0 1 7 3Z', 'M10.5 8H13.5']],
  car: ['car', 'cars', ['M3 11L21 3', 'M7 13.5H7.1', 'M17 13.5H17.1']],
  gun: ['gun', 'guns', ['M4 14L12 3L20 14']],
  flak: ['anti-aircraft gun', 'anti-aircraft guns', ['M4 14C4 1 20 1 20 14', 'M12 14V7']],
  boat: ['gunboat', 'gunboats', ['M2 8H22L18 13.5H6Z', 'M12 8V3']],
  torpedo: ['torpedo boat', 'torpedo boats', ['M2 8H22L18 13.5H6Z', 'M7 4H17L14.5 2']],
  craft: ['landing craft', 'landing craft', ['M3 5V13H18L21 5']],
  plane: ['plane', 'planes', ['M12 1.5V14.5', 'M2 8L12 5.5L22 8', 'M9 14H15']],
  rifles: ['rifle squad', 'rifle squads', ['M2 2L22 14', 'M22 2L2 14']],
  rockets: ['rocket squad', 'rocket squads', ['M5 14L12 3L19 14', 'M12 3V14']],
  at_rifle: ['anti-tank rifle squad', 'anti-tank rifle squads', ['M3 8H21', 'M16 8L13 14', 'M16 8L19 14']],
};

/** The kind of squad, by what its men carried at the start. */
export function squadKind(q) { return q.guns.includes('rocket') ? 'rockets' : q.guns.includes('at_rifle') ? 'at_rifle' : 'rifles'; }

/** The kind of a unit, a key of KINDS. */
export function kindOf(u) {
  if (u.squad) return squadKind(u);
  if (u.plane) return 'plane';
  const { hull, turret } = u.spec;
  if (u.boat) return u.boat.hold ? 'craft' : Number(u.boat.torpedoes) ? 'torpedo' : 'boat';
  if (turret && turret.sky) return 'flak';
  if (u.spec.hull_id === 'tank_destroyer') return 'destroyer';
  if (u.spec.hull_id === 'assault_gun') return 'assault';
  return hull.fixed ? 'gun' : Array.isArray(hull.axles) && hull.axles.length ? 'car' : 'tank';
}

/** The sign as a drawing. Its colour is the text's around it. */
export function sign(kind, width = 21) {
  return s('svg', { class: 'sign', viewBox: '0 0 24 16', width, height: width * 2 / 3, 'aria-hidden': 'true' }, KINDS[kind][2].map((d) => s('path', { d })));
}

/** Units counted by kind: [[kind, how many]], in the order of KINDS. */
export function byKind(units) {
  const n = {};
  for (const u of units) { const k = kindOf(u); n[k] = (n[k] || 0) + 1; }
  return Object.keys(KINDS).filter((k) => n[k]).map((k) => [k, n[k]]);
}

export const kindWord = (kind, n) => KINDS[kind][n === 1 ? 0 : 1];
