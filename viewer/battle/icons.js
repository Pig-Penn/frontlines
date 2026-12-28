// The kinds of unit: their words, and which kind a unit is. Their signs are drawn in ../signs.js; the same sign stands on the
// field, in the rosters and in the reports.

import { sign as drawn } from '../signs.js';

const SIGN_OF = { mortar: 'artillery', mg_team: 'rifles' };          // the kinds that have no sign of their own

export const sign = (kind, width) => drawn(SIGN_OF[kind] || kind, width);

/** kind: [the word for one, for more]. In the order in which they are listed. */
export const KINDS = {
  tank: ['tank', 'tanks'], destroyer: ['tank destroyer', 'tank destroyers'], assault: ['assault gun', 'assault guns'], car: ['car', 'cars'],
  gun: ['gun', 'guns'], flak: ['anti-aircraft gun', 'anti-aircraft guns'], boat: ['gunboat', 'gunboats'], torpedo: ['torpedo boat', 'torpedo boats'],
  craft: ['landing craft', 'landing craft'], plane: ['plane', 'planes'], rifles: ['rifle squad', 'rifle squads'], rockets: ['rocket squad', 'rocket squads'],
  at_rifle: ['anti-tank rifle squad', 'anti-tank rifle squads'], mortar: ['mortar team', 'mortar teams'], mg_team: ['machine gun team', 'machine gun teams'],
};

/** The kind of squad, by what its men carried at the start. */
export function squadKind(q) { return q.weapon ? (q.weapon.endsWith('mortar') ? 'mortar' : 'mg_team') : q.guns.includes('rocket') ? 'rockets' : q.guns.includes('at_rifle') ? 'at_rifle' : 'rifles'; }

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

/** Units counted by kind: [[kind, how many]], in the order of KINDS. */
export function byKind(units) {
  const n = {};
  for (const u of units) { const k = kindOf(u); n[k] = (n[k] || 0) + 1; }
  return Object.keys(KINDS).filter((k) => n[k]).map((k) => [k, n[k]]);
}

export const kindWord = (kind, n) => KINDS[kind][n === 1 ? 0 : 1];
