// Before and after a battle: who meets whom, and what came of it.

import { h, clear, plural, shortLeader, titleCase } from '../util.js';
import { byKind, kindOf, kindWord, sign } from './icons.js';
import { leaderText } from './panels.js';
import { clock } from './replay.js';

const ENDS = {
  destroyed: 'the enemy has no machine left that can fight', hill: 'held the hill for a minute',
  time: 'time ran out with more left fighting', stalemate: 'nobody could move or fire; more left fighting',
  stranded: 'no machine on either side could drive any more; more left fighting',
};
const DRAWS = {
  destroyed: 'neither side has a machine left that can fight', time: 'time ran out with the sides even',
  stalemate: 'nobody could move or fire, and the sides were even',
  stranded: 'no machine on either side could drive any more, and the sides were even',
};
const SIDES = ['a', 'b'];

const force = (replay, side) => [...replay.sides[side].units, ...replay.sides[side].squads, ...replay.sides[side].planes].map((id) => replay.who(id));
const cost = (u) => Number(u.squad || u.plane ? u.cost : u.spec.cost) || 0;

/** The page before the first shot: the field, both sides, and how to watch. Through one side's eyes the other's force is not told. */
export function renderIntro(root, replay, { name, view, colors, watch, look }) {
  const side = (k) => {
    const { name: called, nation, plan } = replay.sides[k], known = replay.open(view, k, 0);
    return h('section', { style: { '--nc': colors[k] } }, h('h3', null, called), h('p', { class: 'by' }, shortLeader(leaderText(nation.leader))),
      known ? h('ul', { class: 'force' }, byKind(force(replay, k)).map(([kind, n]) => h('li', null, sign(kind, 28), `${n} ${kindWord(kind, n)}`))) : h('p', { class: 'by' }, 'Its force is not known yet.'),
      known && plan ? h('blockquote', { class: 'slip' }, h('p', null, `“${plan}”`)) : null);
  };
  const go = h('button', { type: 'button', class: 'btn main', onclick: watch }, 'Watch the battle');
  clear(root).append(h('div', { class: 'cd-head plain' }, h('h2', null, name), h('p', null, 'The camera goes where the fighting is, and quiet stretches pass faster. Touch the field to take over.')),
    h('div', { class: 'cd-body both' }, SIDES.map(side)), h('div', { class: 'acts' }, go, h('button', { type: 'button', class: 'btn', onclick: look }, 'Look around first')));
  root.hidden = false;
  return go;
}

/** Whoever put out the most, by what it cost: [{unit, kills, worth}]. */
export function best(replay, count = 3) {
  return SIDES.flatMap((k) => force(replay, k)).map((u) => ({ unit: u, kills: u.kills, worth: u.kills.reduce((sum, k) => sum + cost(replay.who(k.unit)), 0) }))
    .filter((x) => x.kills.length).sort((p, q) => q.worth - p.worth || p.unit.id.localeCompare(q.unit.id)).slice(0, count);
}

export function renderOutcome(root, replay, colors, { visit = () => {}, again = () => {}, close = () => {} } = {}) {
  const o = replay.outcome;
  clear(root);
  if (!o) return;
  const side = replay.sides[o.winner], left = o.left || {}, forces = SIDES.map((k) => force(replay, k));
  if (side) root.style.setProperty('--nc', colors[o.winner]);
  const why = titleCase((side ? ENDS : DRAWS)[o.type] || String(o.type || ''));
  const counts = forces.map((all) => new Map(byKind(all))), lost = forces.map((all) => new Map(byKind(all.filter((u) => replay.condition(u.id, o.t).status !== 'fighting'))));
  const kinds = byKind(forces.flat()).map(([kind]) => kind);
  const cell = (i, kind) => { const n = counts[i].get(kind) || 0; return h('td', null, n ? `${lost[i].get(kind) || 0} of ${n}` : ''); };
  const stars = best(replay);
  root.append(h('div', { class: `cd-head${side ? '' : ' plain'}` }, h('h2', null, side ? `${side.name} wins` : 'A draw'), h('p', null, `${why} (${clock(o.t)}).`),
    h('button', { type: 'button', class: 'x', title: 'Close', 'aria-label': 'Close', onclick: close }, '×')),
  h('div', { class: 'cd-body' },
    h('table', null, h('thead', null, h('tr', null, h('th', null, 'Lost'), SIDES.map((k) => h('th', { style: { '--nc': colors[k] } }, replay.sides[k].name)))),
      h('tbody', null, kinds.map((kind) => h('tr', null, h('th', null, sign(kind, 28), titleCase(kindWord(kind, 2))), cell(0, kind), cell(1, kind))),
        h('tr', null, h('th', null, `Points left${replay.planes.size ? ', without planes' : ''}`), SIDES.map((k) => h('td', null, String(left[k] ?? '-')))))),
    stars.length ? h('div', null, h('h3', null, 'Who did most'), h('ol', { class: 'stars' }, stars.map(({ unit, kills, worth }) => h('li', null,
      h('button', { type: 'button', style: { '--nc': colors[unit.side] }, title: 'Watch its first', onclick: () => visit(unit.id, kills[0].t) },
        sign(kindOf(unit), 34), h('b', null, unit.squad ? unit.name : unit.designName, ' ', h('span', null, unit.id)), h('small', null, `Put out ${plural(kills.length, 'unit')} worth ${worth}`)))))) : null),
  h('div', { class: 'acts' }, h('button', { type: 'button', class: 'btn main', onclick: again }, 'Watch it again'), h('a', { class: 'btn', href: '../index.html?picker=1' }, 'Another battle')));
}
