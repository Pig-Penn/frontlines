// What stands beside the battlefield: both sides with their plans and units, the
// selected machine cut open, and what has happened so far. Text from commanders
// goes in through text nodes only.

import { h, s, clear, num, plural, shortLeader, titleCase } from '../util.js';
import { tipFor } from '../tip.js';
import { kindOf, sign, squadKind } from './icons.js';
import { AFT, CREW, CREWED, HEAVY, clock, lastAt } from './replay.js';

export const RESULT = {
  through: 'Went through', stopped: 'Stopped by the armour', ricochet: 'Bounced off', track: 'Hit the track', wheel: 'Hit a wheel',
  barrel: 'Hit the barrel', blast: 'Burst outside',
};
const SHORT = { through: 'Penetrated', stopped: 'Stopped', ricochet: 'Bounced', track: 'Track hit', wheel: 'Wheel hit', barrel: 'Barrel hit', blast: 'Blast' };
const PART = { track_l: 'left track', track_r: 'right track', ring: 'turret ring', ammo: 'ammunition', fuel: 'fuel tank', wing_l: 'left wing', wing_r: 'right wing', control: 'controls', tank: 'fuel tank' };
const GUN_WORD = { rifle: 'rifle', mg: 'light machine gun', rocket: 'rocket launcher', at_rifle: 'anti-tank rifle', mortar: 'light mortar', heavy_mortar: 'heavy mortar', light_mg: 'machine gun', heavy_mg: 'heavy machine gun' };
const SQUAD_WORD = { rifles: 'Rifle squad', rockets: 'Rocket squad', at_rifle: 'Anti-tank squad', mortar: 'Mortar team', mg_team: 'Machine gun team' };
/** A team's weapon in a word. */
const weaponWord = (weapon) => (weapon.endsWith('mortar') ? 'mortar' : 'machine gun');

/** What a team is about, in few words: 'carried', 'putting up', 'ready, 14 bombs', 'gun hot'... */
export function crewWord(replay, id, t) {
  const s = replay.crewState(id, t);
  return [s.hot && s.phase === 'ready' ? 'gun hot' : s.phase, s.left === null ? null : plural(s.left, 'bomb')].filter(Boolean).join(', ');
}

/** The same for a row of the side's list, which is narrow: a ready mortar says its bombs, and men only when some are down. */
function rowWord(replay, id, t, m) {
  const s = replay.crewState(id, t), word = s.phase === 'ready' && s.left !== null ? plural(s.left, 'bomb') : crewWord(replay, id, t);
  return m.up < m.n ? `${word}, ${m.up} up` : word;
}

/** The news of a `team` event, in words, or ''. */
function teamNews(q, state) {
  const what = weaponWord(q.weapon), words = { up: `${q.id} has its ${what} up`, packed: `${q.id} packs up its ${what}`, hot: `The ${what} of ${q.id} runs hot`, cool: `The ${what} of ${q.id} has cooled`, abandoned: `${q.id} leaves its ${what}` };
  return Object.hasOwn(words, state) ? words[state] : '';
}
const gunWord = (g) => GUN_WORD[g] || 'rifle';
const table = (x) => (x && typeof x === 'object' ? x : {});
const BOXES = { bridge: 'bridge', aft: 'after turret' };
const partName = (p) => (p.startsWith(AFT) ? `after ${partName(p.slice(AFT.length))}` : BOXES[p] || PART[p] || wheelName(p) || String(p));
const wheelName = (p) => { const m = /^wheel_([lr])(\d+)$/.exec(p); return m ? `${m[1] === 'l' ? 'left' : 'right'} ${['front', 'second', 'third', 'fourth', 'fifth', 'sixth'][m[2] - 1] || `no. ${m[2]}`} wheel` : ''; };

const COMPASS = ['east', 'north-east', 'north', 'north-west', 'west', 'south-west', 'south', 'south-east'];

/** A point of the map in words: "Mill", or "120 m west of Mill". */
export function whereabouts([x, y], places) {
  let best = null, near = Infinity;
  for (const p of places) { const d = Math.hypot(x - p.x, y - p.y); if (d < near) { near = d; best = p; } }
  if (!best) return `${Math.round(x)}, ${Math.round(y)}`;
  if (near < 25) return best.name;
  return `${Math.round(near / 10) * 10} m ${COMPASS[(Math.round(Math.atan2(y - best.y, x - best.x) / (Math.PI / 4)) + 8) % 8]} of ${best.name}`;
}

/** An order in a few words. */
export function orderText(order, places = [], falling = null) {
  const text = orderWords(order, places);
  if (!falling) return text;
  return `${falling.type === 'backs_off' ? 'Backs out of sight' : 'Falls back out of the fire'} (order stands: ${text})`;
}

function orderWords(order, places) {
  if (!order) return 'Hold (no order yet)';
  const place = order.place || (Array.isArray(order.to) ? whereabouts(order.to, places) : '');
  const what = order.target || place;
  const words = { attack: `Attack ${order.target || 'towards ' + (place || 'the enemy')}`, move: `Move to ${place}`, hold: 'Hold', cover: `Take cover${what ? ' near ' + what : ''}`, strike: `Strike ${order.target || 'at ' + (place || 'the enemy')}`, patrol: `Patrol over ${place || 'the field'}`, retreat: `Fall back${what ? ' to ' + what : ''}`, scout: `Scout ${place || 'ahead'}`, land: `Land at ${place || 'the beach'}` };
  const extra = [order.fire === 'return' ? 'fire only when shot at' : order.fire === 'hold' ? 'hold fire' : '', order.speed === 'careful' ? 'careful' : ''];
  return [words[order.action] || String(order.action), ...extra].filter(Boolean).join(', ');
}

/** The word over a machine that has just been hit, or ''. */
export function hitWord(unit, t) {
  const hit = unit.hits[lastAt(unit.hits, t)];
  if (unit.plane) return hit && t - hit.t < 1.6 ? { text: 'Hit', result: 'through' } : null;
  return hit && t - hit.t < 1.6 ? { text: SHORT[hit.result] || '', result: hit.result } : null;
}

export function statusText(state) {
  if (state.status === 'fighting') return state.fire !== null ? 'On fire' : 'Fighting';
  return `${titleCase(state.status)} at ${clock(state.since)}${state.reason ? ': ' + state.reason : ''}`;
}

/** What a plane is doing, in a word or two. */
export function planeWord(replay, id, t) {
  const how = replay.flying(id, t), c = replay.condition(id, t), hurt = c.fire !== null ? 'On fire' : Object.values(c.parts).some((v) => v !== 'ok') ? 'Damaged' : '';
  return { down: 'Crashed', falling: 'Shot down', gone: 'Home, damaged', away: replay.planes.get(id).visits.some((v) => v.t <= t) ? 'Re-arming' : 'On its way', leaving: hurt ? `${hurt}, going home` : 'Going home', here: hurt || 'In the air' }[how];
}

/** What a side calls the thing: a hull, a squad or a plane. */
const sortOf = (u) => (u.squad ? 'Infantry squad' : u.plane ? u.name : String(u.spec.hull.name || 'machine'));

/** The heavy weapon by whose shell `by` last hit `unit`, within a moment of t: 'rocket', 'anti-tank rifle' or ''. */
function shellOf(replay, unit, by, t) {
  const u = replay.units.get(unit);
  if (!u) return '';
  for (let i = lastAt(u.hits, t); i >= 0 && t - u.hits[i].t < 1; i--) {
    const hit = u.hits[i];
    if (hit.by !== by) continue;
    const shell = replay.shells.get(hit.shell);
    return shell && shell.kind ? gunWord(shell.kind === 'rocket' ? 'rocket' : shell.kind).replace(' launcher', '') : '';
  }
  return '';
}

/** Who has left a landing craft, or what is left of them if the boat was lost; nothing if nobody is. */
function landed(replay, boat, e, sees) {
  const lost = replay.condition(boat.id, e.t).status !== 'fighting', after = replay.condition(e.cargo, e.t + 0.01);
  if (after.status !== 'fighting') return '';
  if (!sees(e.cargo, e.t)) return `${boat.id} puts somebody ashore`;
  return lost ? `${e.cargo} gets ashore from the wreck of ${boat.id}` : `${e.cargo} comes ashore from ${boat.id}`;
}

/** News one can do without when much is going on: nobody was put out by it. */
const isMinor = (e) => (e.type === 'team' && e.state !== 'abandoned') || ['pinned', 'duck', 'takes', 'falls_back', 'backs_off', 'ram', 'work'].includes(e.type) || (e.type === 'hit' && e.result !== 'through') || (e.type === 'air' && (e.what === 'comes' || e.what === 'goes'));

/** What is worth telling, up to t, newest first: {t, text, side, unit, minor}. Through one side's eyes
 * only what it saw, and an enemy's end once it is known to be out (contracts 9.3). */
export function story(replay, t, count, view = 'both') {
  const out = [], one = view === 'a' || view === 'b';
  const sees = (id, at) => replay.shown(view, id, at);
  const name = (id, at) => (id && sees(id, at) ? id : null);
  for (let i = lastAt(replay.events, t); i >= 0 && out.length < count; i--) {
    const e = replay.events[i], u = replay.who(e.unit), by = replay.who(e.by);
    if (u && u.plane && (e.type === 'air' || e.type === 'status')) {
      const told = planeNews(replay, u, by, e, name, !one || u.side === view);
      if (told && !out.some((o) => o.text === told && o.t - e.t < 3)) out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: e.type === 'status' && by ? by.side : u.side, text: told });
    } else if (e.type === 'sea' && u) {
      const who = by && name(by.id, e.t);
      if (one && u.side !== view && !sees(u.id, e.t)) continue;
      const text = { torpedo: `${u.id} fires a torpedo`, struck: `A torpedo${who ? ` of ${who}` : ''} strikes ${u.id}`, aground: `${u.id} runs aground`, sinks: `${u.id} goes down`, ashore: e.what === 'ashore' && landed(replay, u, e, sees) }[e.what];
      if (text) out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: e.what === 'struck' && who ? by.side : u.side, text });
    } else if (e.type === 'status' && u && u.squad) {
      if (one && u.side !== view && replay.sight(view, u.id, t).state !== 'wreck') continue;
      const who = by && by !== u && name(by.id, e.t);
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: by && who ? by.side : u.side, text: `${u.id} gave up${who ? ` under fire from ${who}` : ''}${(!one || u.side === view || sees(u.id, e.t)) && e.reason ? `: ${e.reason}` : ''}` });
    } else if (e.type === 'pinned' && e.state === 'on' && u && u.squad && sees(u.id, e.t)) {
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: u.side, text: `${u.id} is pinned down${by && name(by.id, e.t) ? ` by ${by.id}` : ''}` });
    } else if (e.type === 'duck' && e.state === 'on' && u && !u.squad && sees(u.id, e.t)) {
      const who = by && name(by.id, e.t);
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: u.side, text: `The crew of ${u.id} ducks under fire from ${who || 'men it cannot see'}` });
    } else if (e.type === 'status' && u) {
      if (one && u.side !== view && replay.sight(view, u.id, t).state !== 'wreck') continue;
      const known = !one || u.side === view || sees(u.id, e.t), who = by && by !== u && name(by.id, e.t);
      const why = known && e.reason ? `: ${e.reason}` : '';
      const weapon = who && by.squad ? shellOf(replay, u.id, by.id, e.t) : '';
      const doer = weapon ? `${who}’s ${weapon}` : who;
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: by && who ? by.side : u.side, text: e.status === 'destroyed' && e.reason === 'sunk' ? `${who ? `${who} sank ${u.id}` : `${u.id} is sunk`}` : e.status === 'destroyed' ? `${u.id} blew up${weapon ? ` under ${doer}` : ''}` : `${who ? `${doer} knocked out ${u.id}` : `${u.id} is out`}${why}` });
    } else if (e.type === 'hit' && u && !u.squad && e.result !== 'blast' && by && by.squad && replay.shells.get(e.shell)?.kind && sees(u.id, e.t)) {
      const word = replay.shells.get(e.shell).kind === 'rocket' ? 'A rocket' : CREWED.includes(replay.shells.get(e.shell).kind) ? 'A mortar bomb' : 'An anti-tank round', who = name(by.id, e.t), from = who ? ` from ${who}` : '';
      const what = { through: `went through the armour of ${u.id}`, stopped: `was stopped by the armour of ${u.id}`, ricochet: `bounced off ${u.id}`, track: `hit a track of ${u.id}`, wheel: `hit a wheel of ${u.id}`, barrel: `hit the gun of ${u.id}` }[e.result];
      if (what) out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: by.side, text: `${word}${from} ${what}` });
    } else if (e.type === 'team' && u && u.weapon && sees(u.id, e.t)) {
      const text = teamNews(u, e.state);
      if (text) out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: u.side, text });
    } else if (e.type === 'takes' && u && u.squad && (HEAVY.includes(e.gun) || CREWED.includes(e.gun)) && Number(e.man) >= 1 && Number(e.man) <= u.n && sees(u.id, e.t)) {
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: u.side, text: `${u.id}: man ${Number(e.man)} takes over the ${gunWord(e.gun)}` });
    } else if (e.type === 'hit' && u && !u.squad && (e.result === 'track' || e.result === 'wheel' || e.result === 'ricochet') && sees(u.id, e.t)) {
      const shooter = name(e.by, e.t);
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: by ? by.side : u.side, text: e.result === 'track' || e.result === 'wheel' ? `${shooter || 'An enemy'} hit a ${e.result} of ${u.id}` : `A shell from ${shooter || 'an unseen gun'} bounced off ${u.id}` });
    } else if (e.type === 'ram' && Array.isArray(e.units)) {
      const first = replay.units.get(e.units[0]);
      if (first && e.units.some((id) => sees(id, e.t))) out.push({ t: e.t, minor: isMinor(e), unit: first.id, side: first.side, text: `${e.units.filter((id) => id && sees(id, e.t)).join(' and ')} collided` });
    } else if ((e.type === 'falls_back' || e.type === 'backs_off') && u && sees(u.id, e.t)) {
      out.push({ t: e.t, minor: isMinor(e), unit: u.id, side: u.side, text: e.type === 'backs_off' ? `${u.id} was noticed and backs out of sight` : `${u.id} falls back out of the fire` });
    } else if (e.type === 'work' && (e.state === 'broken' || e.state === 'cracked')) {
      const work = replay.works.find((w) => w && w.id === e.work), who = name(e.by, e.t);
      if (!work || (one && !who)) continue;
      const word = work.kind === 'bunker' ? (e.state === 'cracked' ? 'cracks' : 'breaks open') : e.how === 'tracks' ? 'drives over' : 'breaks';
      const text = `${who || 'A shell'} ${word} the ${work.name}`;
      if (!out.some((o) => o.text === text && o.t - e.t < 3)) out.push({ t: e.t, minor: isMinor(e), unit: who, side: by ? by.side : null, text });
    } else if (e.type === 'hill') {
      const was = replay.hill[Math.max(0, lastAt(replay.hill, e.t) - 1)], same = !!e.side && was.side === e.side && e.t > was.t;       // the same holder, with the clock stopped or running on
      const who = name(e.stopped, e.t);
      const word = !e.side ? 'The hill is nobody’s' : same && e.stopped ? `${who || 'An unseen squad'} stops the hill clock of ${replay.sides[e.side].name} at ${Math.floor(e.clock || 0)} s`
        : same ? `The hill clock of ${replay.sides[e.side].name} runs on` : `${replay.sides[e.side].name} took the hill`;
      out.push({ t: e.t, minor: same, unit: same && who && replay.squads.has(who) ? who : null, side: e.side, text: word });
    }
  }
  return out;
}

/** From when to watch a piece of news: 2 s before, or when what it is about comes into this view, if that is later. */
export function watchFrom(replay, n, view = 'both') {
  if (!n.unit) return n.t - 2;
  const back = [2, 1.5, 1, 0.5, 0, -0.3].find((s) => replay.drawn(view, n.unit, Math.max(0, n.t - s)));
  return n.t - (back ?? 2);
}

/** The news of a plane, or ''. */
/** `all`: whether its own side reads it. The enemy is not told its load, its damage or why it was lost. */
function planeNews(replay, u, by, e, name, all) {
  const stores = u.spec.stores === 'rockets' ? 'rockets' : 'bombs', who = by && by !== u && name(by.id, e.t), why = all && e.reason ? `: ${e.reason}` : '';
  if (e.type === 'status') return who ? `${who} shot down ${u.id}${why}` : `${u.id} is lost${why}`;
  if (e.what === 'comes') return `${u.id} comes in${all && e.stores ? ` with ${e.stores} ${stores}` : ''}`;
  if (e.what === 'drop') return e.arm === 'bomb' ? `${u.id} drops its bombs` : `${u.id} fires rockets`;
  if (e.what === 'goes' && e.why === 'damaged' && all) return `${u.id} is damaged and turns for home`;
  return '';
}

// ---- a side ----------------------------------------------------------------------

export function leaderText(l) {
  if (!l || typeof l !== 'object') return '';
  return l.kind === 'scripted' ? `scripted ${l.strategy || ''}` : l.kind === 'ollama' ? `local model ${l.model || ''}` : `${l.kind || ''} ${l.model || ''}`;
}

/** Refused orders (or designs) as a list that stands being long: each is a path and a reason, as text. */
function refusals(list) {
  return h('ol', { class: 'sd-rej' }, list.map((r) => {
    const rej = r && typeof r === 'object' ? r : { reason: r };
    return h('li', null, rej.path ? h('code', null, String(rej.path)) : null, rej.path ? ' ' : null, String(rej.reason ?? '').slice(0, 800));
  }));
}

const rejects = (x) => (Array.isArray(x) ? x : []);

/** What the build came to: the plan, the corrections an AI commander needed, what was refused. */
function buildNotes(side) {
  const m = side.model && typeof side.model === 'object' ? side.model : null, out = [];
  const attempts = m && Array.isArray(m.attempts) ? m.attempts.filter((a) => a && typeof a === 'object') : [];
  const all = [...rejects(side.rejections), ...attempts.flatMap((a) => rejects(a.rejections))];
  if (side.plan) out.push(h('p', { class: 'sd-plan' }, `“${side.plan}”`));
  if (m) {
    const calls = Number(m.calls) || 0;
    out.push(h('p', null, calls ? `Asked ${plural(calls, 'time')}: ${plural(Math.max(0, calls - 1), 'correction')} needed.` : 'The model was not asked.'));
    if (m.missed) out.push(h('p', { class: 'sd-missed' }, `No usable build (${String(m.missed).slice(0, 400)}).`));
  }
  if (all.some((r) => r && r.path === 'force' && String(r.reason).includes('plays the standard force'))) out.push(h('p', { class: 'sd-missed' }, 'The standard force had to play.'));
  attempts.forEach((a, i) => {
    const rej = rejects(a.rejections);
    if (rej.length || a.missed) out.push(h('p', { class: 'sd-label' }, `Try ${i + 1}: ${a.missed ? `no usable answer (${String(a.missed).slice(0, 200)})` : ''}${a.missed && rej.length ? ', ' : ''}${rej.length ? plural(rej.length, 'refusal') : ''}`), rej.length ? refusals(rej) : null);
  });
  const own = rejects(side.rejections);
  if (own.length && !(attempts.length && JSON.stringify(own) === JSON.stringify(rejects(attempts[attempts.length - 1].rejections)))) out.push(h('p', { class: 'sd-label' }, `The force as it played: ${plural(own.length, 'refusal')}`), refusals(own));
  if (!all.length && !(m && m.missed)) out.push(h('p', { class: 'sd-label' }, 'Nothing refused.'));
  return out;
}

/** What an AI commander told a company to do, in words (contracts 16.5). */
export function taskText(task) {
  if (!task || typeof task !== 'object' || !task.task) return '';
  return task.place ? `${titleCase(String(task.task))} ${task.place}` : titleCase(String(task.task));
}

const MANY = 10;           // units from which on a side is shown as a board of signs, without the orders

export class SidePanel {
  /** `pick(id)` is called when a unit is chosen, `point(id or null)` when the pointer comes to one or leaves it. */
  constructor(root, replay, side, color, pick, point = () => {}) {
    Object.assign(this, { root, replay, side: replay.sides[side], pick, key: '' });
    root.style.setProperty('--nc', color);
    this.count = h('span', { class: 'sd-count' });
    this.plan = h('p', { class: 'sd-plan' });
    this.slip = h('div', { class: 'slip' }, this.plan);
    this.missed = h('p', { class: 'sd-missed' });
    this.refused = h('details', { class: 'sd-refused' }, h('summary'), h('div'));
    this.build = h('details', { class: 'sd-build' }, h('summary', null, 'How the force was built'), buildNotes(this.side));
    this.rows = new Map();
    this.list = h('ul', { class: 'sd-units' });
    // Machines and squads in the order of their ids, which are one series.
    const ids = [...this.side.units, ...this.side.squads, ...this.side.planes].sort((p, q) => Number(p.slice(1)) - Number(q.slice(1)));
    // In a larger battle under their companies, in whose order the ids are (contracts 16).
    this.companies = new Map();
    const leader = this.side.nation.leader, tasks = this.side.tasks, styles = tasks.length ? tasks.map((task) => String((task && task.commander) || '')) : String((leader && leader.strategy) || '').split('+');
    for (const id of ids) {
      const u = replay.who(id);
      if (u.company && !this.companies.has(u.company)) {
        const left = h('span', { class: 'sd-left' }), task = tasks.length ? h('span', { class: 'sd-task' }) : null;
        const item = h('li', { class: 'sd-company' }, h('b', null, `Company ${u.company}`), h('span', null, styles[(u.company - 1) % styles.length]), left, task);
        this.companies.set(u.company, { item, left, task, ids: [] });
        this.list.appendChild(item);
      }
      if (u.company) this.companies.get(u.company).ids.push(id);
      const name = h('span', { class: 'su-name' }), state = h('span', { class: 'su-state' }), order = h('span', { class: 'su-order' }), up = u.squad ? h('i', { class: 'su-up' }) : null;
      const row = h('button', { type: 'button', class: 'su', 'aria-label': id, onclick: () => pick(id), onpointerenter: () => point(id), onpointerleave: () => point(null) }, h('span', { class: 'su-sign' }, sign(kindOf(u), 28), up), name, h('b', null, id), state, order), item = h('li', null, row);
      tipFor(row, () => [`${id} ${name.textContent}`, state.textContent, order.textContent]);
      this.rows.set(id, { row, item, name, state, order, up, design: u.designName, squad: !!u.squad, plane: !!u.plane, hull: sortOf(u) });
      this.list.appendChild(item);
    }
    this.toggle = h('button', { type: 'button', class: 'plain sd-toggle', onclick: () => this.setCompact(!this.compact) });
    clear(root).append(h('header', null, h('small', { title: leaderText(leader) }, shortLeader(leaderText(leader))), this.toggle),
      this.slip, this.missed, this.refused, this.count, this.list, this.build);
    root.setAttribute('aria-label', this.side.name);
    this.setCompact(ids.length > MANY);
  }

  /** Whether the units are a board of signs, or a list with everyone's state and order. */
  setCompact(on) {
    this.compact = on;
    this.list.classList.toggle('board', on);
    this.toggle.textContent = on ? 'Show orders' : 'Show signs';
  }

  update(t, selected, view = 'both') {
    const { replay, side } = this, open = replay.open(view, side.id, t);
    this.build.hidden = !open;
    const round = replay.round(t), tasks = (round && round.tasks[side.id]) || side.tasks;
    for (const [number, { item, left, task, ids }] of this.companies) {      // how a company stands is its own side's to know
      item.hidden = !open;
      if (task) put(task, open ? taskText(tasks[number - 1]) : '');
      if (open) put(left, `${ids.filter((id) => replay.condition(id, t).status === 'fighting').length} of ${ids.length} fighting`);
    }
    this._words(t, open);
    open ? this._open(t, selected) : this._guess(t, selected, view);
  }

  /** The commander's words for the round at t: its plan, what was refused, an answer that did not come. */
  _words(t, open) {
    const { side } = this, round = this.replay.round(t), given = round && round.orders[side.id] && typeof round.orders[side.id] === 'object' ? round.orders[side.id] : {};
    const key = `${open}|${round ? round.n : 0}`;
    if (key === this.key) return;
    this.key = key;
    if (!open) {
      this.plan.textContent = 'Its plans, orders and refusals stay hidden until the battle is over.';
      this.slip.classList.add('none');
      this.missed.hidden = this.refused.hidden = true;
      return;
    }
    this.slip.classList.remove('none');
    const model = given.model && typeof given.model === 'object' ? given.model : null, missed = model && model.missed, plan = typeof given.plan === 'string' ? given.plan : '';
    this.slip.title = round ? `Plan for round ${round.n}` : 'Plan at the build';
    this.slip.classList.toggle('none', !plan && !(side.plan && !round));
    this.plan.textContent = plan ? `“${plan}”` : round ? (missed ? 'No plan this round.' : 'No plan given.') : side.plan ? `“${side.plan}”` : 'No plan given.';
    this.missed.hidden = !missed;
    this.missed.textContent = missed ? `No answer this round (${String(missed).slice(0, 400)}); the old ${side.tasks.length ? 'tasks' : 'orders'} stand.` : '';
    const rej = rejects(given.rejections);
    const refused = new Set(rej.map((r) => String((r && r.path) || '').split('.')[0])).size;
    this.refused.hidden = !rej.length;
    this.refused.firstChild.textContent = `${plural(refused, 'order')} refused, wholly or in part`;
    this.refused.lastChild.replaceChildren(rej.length ? refusals(rej) : '');
  }

  /** A side as its commander sees it: all its machines, orders and damage. */
  _open(t, selected) {
    const { replay } = this;
    this.count.hidden = true;           // the score says it
    for (const [id, { row, item, name, state, order, up, design, squad, plane }] of this.rows) {
      if (plane) { this._plane(id, t, selected, { row, item, name, state, order, design }); continue; }
      if (squad) { this._squad(id, t, selected, { row, item, name, state, order, up, design }); continue; }
      const c = replay.condition(id, t), last = replay.order(id, t), broken = Object.entries(c.parts).filter(([, v]) => v === 'out').length;
      const word = c.status !== 'fighting' ? titleCase(c.status) : c.fire !== null ? 'On fire' : broken ? 'Damaged' : Object.values(c.crew).some((v) => v !== 'ok') ? 'Hurt' : 'Ready';
      item.hidden = false; put(name, design);
      put(state, word); state.dataset.is = row.dataset.is = word;
      put(order, c.status === 'fighting' ? orderText(last && last.order, replay.places, replay.falling(id, t)) : c.reason);
      row.classList.toggle('out', c.status !== 'fighting');
      row.classList.toggle('on', id === selected);
    }
  }

  /** A squad's card: its name, the men up of all of them, pinned or given up, and its order in words. */
  _squad(id, t, selected, { row, item, name, state, order, up, design }) {
    const { replay } = this, c = replay.condition(id, t), last = replay.order(id, t), m = replay.muster(id, t);
    const word = c.status !== 'fighting' ? 'Gave up' : c.pinned ? 'Pinned' : m.hurt || m.down ? 'Hurt' : 'Ready';
    item.hidden = false; put(name, design);
    const rockets = replay.rocketsLeft(id, t);
    const crew = replay.squads.get(id).weapon && c.status === 'fighting' ? rowWord(replay, id, t, m) : '';
    put(state, `${word === 'Pinned' ? 'Pinned, ' : ''}${crew ? crew : rockets === null ? `${m.up} of ${m.n} up` : `${m.up}/${m.n} up, ${plural(rockets, 'rocket')}`}`);
    state.dataset.is = row.dataset.is = word;
    if (up) { const share = `${m.n ? Math.round(m.up / m.n * 100) : 0}%`; if (up.style.width !== share) up.style.width = share; }
    put(order, c.status === 'fighting' ? orderText(last && last.order, replay.places, replay.falling(id, t)) : `gave up at ${clock(c.since)}`);
    row.classList.toggle('out', c.status !== 'fighting');
    row.classList.toggle('on', id === selected);
  }

  /** A plane's card: what it is doing, what it still carries, and its order in words. */
  _plane(id, t, selected, { row, item, name, state, order, design }) {
    const { replay } = this, u = replay.planes.get(id), last = replay.order(id, t), c = replay.condition(id, t), word = planeWord(replay, id, t), here = replay.flying(id, t) === 'here', left = replay.storesLeft(id, t);
    item.hidden = false; put(name, design);
    put(state, here && u.full && word === 'In the air' ? `In the air, ${plural(left, u.spec.stores.slice(0, -1))}` : word);
    state.dataset.is = row.dataset.is = c.status !== 'fighting' ? 'Destroyed' : /fire/.test(word) ? 'On fire' : /amaged/.test(word) ? 'Damaged' : 'Ready';
    put(order, c.status === 'fighting' ? orderText(last && last.order, replay.places) : c.reason);
    row.classList.toggle('out', c.status !== 'fighting');
    row.classList.toggle('on', id === selected);
  }

  /** The other side through one side's eyes: only what has been seen of it, and no more. */
  _guess(t, selected, view) {
    const { replay, side } = this, n = { seen: 0, lost: 0, wreck: 0, unknown: 0 };
    for (const [id, { row, item, name, state, order, up, hull, plane }] of this.rows) {
      const k = replay.sight(view, id, t), sight = replay.who(id).side === view ? 'unknown' : k.state;
      n[sight] += 1;
      item.hidden = sight === 'unknown';
      if (item.hidden) continue;
      put(name, hull);
      const word = sight === 'seen' ? 'In sight' : sight === 'lost' && plane ? 'Away' : sight === 'lost' ? `Lost ${Math.round(t - k.since)} s` : 'Out';
      put(state, word); state.dataset.is = row.dataset.is = sight === 'seen' ? 'Ready' : sight === 'lost' ? 'Lost' : word;
      if (up) up.style.width = '0%';
      put(order, sight === 'lost' && !plane ? `last seen ${whereabouts(k.pos || [0, 0], replay.places)} at ${clock(k.since)}` : '');
      row.classList.toggle('out', sight === 'wreck');
      row.classList.toggle('on', id === selected);
    }
    this.known = n; this.count.hidden = false;
    put(this.count, `${n.seen} in sight, ${n.lost} out of sight, ${n.wreck} knocked out, ${n.unknown} not seen yet`);
  }
}

/** Change a text only when it differs: the page is asked ten times a second. */
export function put(node, text) { if (node.textContent !== text) node.textContent = text; }

// ---- the selected machine --------------------------------------------------------

export class UnitPanel {
  constructor(root, replay, colors, actions) {
    Object.assign(this, { root, replay, colors, actions, id: null, key: '' });
  }

  show(id) { this.id = id; this.key = ''; this.root.hidden = !id; }

  /** Which of the lists that fold are open, and the same in a panel just built anew; one of another kind starts as it is. */
  _opened() { return [...this.root.querySelectorAll('details')].map((d) => d.open); }
  _reopen(open) {
    const lists = [...this.root.querySelectorAll('details')];
    if (lists.length === open.length) lists.forEach((d, i) => { d.open = open[i]; });
  }

  update(t, following, view = 'both') {
    if (!this.id) return;
    if (this.replay.squads.has(this.id)) return this._squadUpdate(t, following, view);
    if (this.replay.planes.has(this.id)) return this._planeUpdate(t, following, view);
    const { replay, id } = this, u = replay.units.get(id), c = replay.condition(id, t), hits = lastAt(u.hits, t) + 1, order = replay.order(id, t);
    if (!replay.open(view, u.side, t)) return this._scout(u, t, following, view);
    const fall = replay.falling(id, t), key = [id, u.states.indexOf(c), hits, order && order.round, order && order.order && order.order.action, following, fall && fall.type, view].join();
    if (key !== this.key) {
      this.key = key;
      const open = this._opened();
      this._build(u, c, u.hits.slice(0, hits), order, following, t, fall, view);
      this._reopen(open);
    }
    const pose = replay.pose(id, t);
    if (this.turret) this.turret.setAttribute('transform', `translate(0 ${-u.spec.turret.x}) rotate(${(-pose.turret * 180 / Math.PI).toFixed(1)}${this.pivot})`);
    put(this.speed, u.spec.hull.fixed ? 'Fixed in place' : `${Math.round(pose.speed * 3.6)} km/h`);
    if (u.boat) this._floats(u, pose, t);
    const shots = lastAt(u.shots, t) + 1, kills = replay.kills(view, id, t);
    put(this.tally, `${plural(shots, 'shot')}, ${plural(kills, 'machine')} knocked out`);
  }

  /** A squad: its men one by one, with what each carries and how he is, its teams, what it fires at and has done. */
  _squadUpdate(t, following, view) {
    const { replay, id } = this, q = replay.squads.get(id), act = this.actions;
    if (!replay.open(view, q.side, t)) return this._scout(q, t, following, view);
    const c = replay.condition(id, t), m = replay.muster(id, t), order = replay.order(id, t), fall = replay.falling(id, t);
    const states = Array.from({ length: q.n }, (_, i) => replay.manState(q, i, t)), guns = states.map((_, i) => replay.gunAt(q, i, t));
    const rockets = replay.rocketsLeft(id, t), nerves = replay.nerves(id, t), done = replay.putOut(view, id, t);
    const target = this._target(q, c, t, view), rocket = this._lastRocket(q, t, view), crew = q.weapon ? crewWord(replay, id, t) : '';
    const key = [id, 'squad', states.join(''), guns.join(), c.pinned, c.status, order && order.round, following, fall && fall.type, view, rockets, nerves && nerves.t, done.length, target, rocket, crew].join();
    if (key !== this.key) {
      this.key = key;
      const open = this._opened(), root = clear(this.root);
      root.style.setProperty('--nc', this.colors[q.side]);
      this.speed = this.tally = this.turret = null;
      const word = c.status !== 'fighting' ? `Gave up at ${clock(c.since)}${c.reason ? ': ' + c.reason : ''}` : c.pinned ? 'Pinned down' : 'Fighting';
      const pin = Number(replay.parts.squads?.nerves?.pin) || 1;
      const shaken = nerves && c.status === 'fighting' ? `Nerves at ${clock(nerves.t)}: ${nerves.stress >= pin ? 'broken by the fire' : nerves.stress >= pin * 0.4 ? 'shaken' : 'steady'}` : '';
      const line = (label, text) => (text ? h('p', { class: 'u-line' }, h('b', null, label), text) : null);
      const man = (i) => {
        const st = states[i], team = replay.team(q, i, t);
        const role = team ? (team.gunner === i ? (team.took ? ', took over as gunner' : ', gunner') : team.took ? '' : ', assistant') : CREWED.includes(guns[i]) ? (i ? ', took over as gunner' : ', gunner') : '';
        return h('li', { class: `pt ${st === 'ok' ? 'ok' : st === 'hurt' ? 'hurt' : 'out'}` }, h('i'), `${i + 1}: ${gunWord(guns[i])}${role}`, h('span', null, st === 'ok' ? 'ok' : st));
      };
      // The teams first, gunner then assistant, then the others by number.
      const paired = new Set(), lists = [];
      for (let k = 0; k < q.teams.length; k++) {
        const team = replay.team(q, q.teams[k][0], t);
        if (!team || team.gunner >= q.n || team.assistant >= q.n) continue;
        paired.add(team.gunner); paired.add(team.assistant);
        lists.push(h('h3', null, `Team ${team.n}`), h('ul', null, man(team.gunner), man(team.assistant)));
      }
      const rest = states.map((_, i) => i).filter((i) => !paired.has(i));
      if (rest.length) lists.push(h('h3', null, lists.length ? 'Others' : 'Men'), h('ul', null, rest.map(man)));
      root.append(...[
        h('header', null, h('h2', null, q.id, ' ', h('span', null, q.name)),
          h('button', { type: 'button', class: 'x', title: 'Close (Esc)', 'aria-label': 'Close', onclick: act.close }, '×')),
        h('p', { class: 'u-status', 'data-is': c.status !== 'fighting' || c.pinned ? 'out' : 'in' }, word),
        h('p', { class: 'u-line' }, h('b', null, 'Order '), c.status === 'fighting' ? orderText(order && order.order, replay.places, fall) : 'none, it has given up'),
        h('p', { class: 'u-line dim' }, `${SQUAD_WORD[squadKind(q)]}: ${m.up} of ${m.n} men up${m.hurt ? `, ${m.hurt} hurt` : ''}${m.down ? `, ${m.down} down` : ''}`),
        crew ? line(`${q.weapon.endsWith('mortar') ? 'Mortar' : 'Machine gun'} `, c.status === 'fighting' ? crew : 'left where it stands') : null,
        rockets === null ? null : h('p', { class: 'u-line dim' }, `${plural(rockets, 'rocket')} left`),
        shaken ? h('p', { class: 'u-line dim' }, shaken) : null,
        line('Firing at ', target), line('Last rocket ', rocket),
        line('Put out ', done.length ? done.map((k) => `${k.unit} (${clock(k.t)})`).join(', ') : ''),
        h('p', { class: 'u-line dim' }, this.tally = h('span')),
        h('div', { class: 'u-parts u-men' }, lists),
        h('button', { type: 'button', class: 'u-follow', 'aria-pressed': String(following), onclick: act.follow }, following ? 'Stop following' : 'Follow with the camera (F)'),
        h('details', null, h('summary', null, 'Design'), h('dl', null, h('dt', null, 'Weapon'), h('dd', null, String(q.design.weapon || q.name)), h('dt', null, 'Men'), h('dd', null, String(q.n)), h('dt', null, 'Cost'), h('dd', null, String(q.cost))))].filter(Boolean));
      this._reopen(open);
    }
    const volleys = lastAt(q.bursts, t) + 1, shots = lastAt(q.shots, t) + 1;
    const fired = q.weapon && q.weapon.endsWith('mortar') ? [plural(shots, 'bomb'), volleys ? `${plural(volleys, 'burst')} from rifles` : ''] : [plural(volleys, 'burst'), shots ? plural(shots, 'shot') : ''];
    if (this.tally) put(this.tally, fired.filter(Boolean).join(' and ') + ' fired');
  }

  /** A plane: how it flies, what it carries, what is broken, and what it has done. */
  _planeUpdate(t, following, view) {
    const { replay, id } = this, u = replay.planes.get(id), act = this.actions;
    if (!replay.open(view, u.side, t)) return this._scout(u, t, following, view);
    const c = replay.condition(id, t), order = replay.order(id, t), word = planeWord(replay, id, t), left = replay.storesLeft(id, t), done = replay.putOut(view, id, t), hits = lastAt(u.hits, t) + 1, there = replay.aloft(id, t);
    const key = [id, 'plane', word, u.states.indexOf(c), order && order.round, following, view, left, done.length, hits, there].join();
    if (key !== this.key) {
      this.key = key;
      const open = this._opened(), root = clear(this.root), kind = u.spec.kind;
      root.style.setProperty('--nc', this.colors[u.side]);
      this.turret = null; this.speed = h('span'); this.tally = h('span');
      const chip = (name, state) => h('li', { class: `pt ${state}` }, h('i'), partName(name), h('span', null, { ok: '', damaged: 'damaged', out: 'lost' }[state] ?? String(state)));
      const from = [...new Set(u.hits.slice(0, hits).map((e) => replay.shooter(view, e) || 'an unseen gun'))];
      root.append(...[
        h('header', null, h('h2', null, u.id, ' ', h('span', null, u.designName)),
          h('button', { type: 'button', class: 'x', title: 'Close (Esc)', 'aria-label': 'Close', onclick: act.close }, '×')),
        h('p', { class: 'u-status', 'data-is': c.status !== 'fighting' || c.fire !== null ? 'out' : 'in' }, c.status !== 'fighting' ? `${word}${c.reason ? `: ${c.reason}` : ''}` : word),
        h('p', { class: 'u-line' }, h('b', null, 'Order '), c.status === 'fighting' ? orderText(order && order.order, replay.places) : 'none, it is out of the battle'),
        h('p', { class: 'u-line dim' }, this.speed),
        h('p', { class: 'u-line dim' }, this.tally),
        done.length ? h('p', { class: 'u-line' }, h('b', null, 'Put out '), done.map((k) => `${k.unit} (${clock(k.t)})`).join(', ')) : null,
        hits ? h('p', { class: 'u-line' }, h('b', null, `Hit ${plural(hits, 'time')} `), `by ${from.join(', ')}`) : null,
        h('div', { class: 'u-parts' }, h('ul', null, Object.keys(c.parts).map((p) => chip(p, c.parts[p])))),
        there ? h('button', { type: 'button', class: 'u-follow', 'aria-pressed': String(following), onclick: act.follow }, following ? 'Stop following' : 'Follow with the camera (F)') : null,
        h('details', null, h('summary', null, 'Design'), h('dl', null, [['Plane', u.name], ['Carries', u.full ? `${u.full} ${u.spec.stores}` : 'nothing under its wings'], ['Cannon', table(table(replay.parts.air).arms)[kind.gun]?.name || 'none'],
          ['Top speed', `${Math.round((Number(kind.top) || 0) * 3.6)} km/h`], ['Cost', String(u.cost)]].flatMap(([k, v]) => [h('dt', null, k), h('dd', null, v)])))].filter(Boolean));
      this._reopen(open);
    }
    const pose = replay.pose(id, t), rounds = replay.roundsLeft(id, t), stores = u.full ? `${plural(left, u.spec.stores.slice(0, -1))} left` : '';
    put(this.speed, there && c.status === 'fighting' ? `${Math.round(pose.speed * 3.6)} km/h, ${Math.round(pose.pos[2])} m up` : there ? '' : 'Not over the field');
    put(this.tally, [stores, u.spec.kind.gun ? `${plural(rounds, 'round')} for the cannon` : ''].filter(Boolean).join(', ') || 'Unarmed');
  }

  /** Whom a squad is firing at now, or ''. */
  _target(q, c, t, view) {
    if (c.status !== 'fighting') return '';
    const b = q.bursts[lastAt(q.bursts, t)];
    return b && t - b.t < 2.5 && this.replay.who(b.at) && this.replay.shown(view, b.at, t) ? b.at : '';
  }

  /** What came of the squad's last rocket, in words, or ''. */
  _lastRocket(q, t, view) {
    const { replay } = this, shot = q.shots[lastAt(q.shots, t)], shell = shot && replay.shells.get(shot.shell);
    if (!shell || shell.kind !== 'rocket') return '';
    const end = shell.end && shell.end.t <= t ? shell.last : null;
    let what = end ? (end.type === 'impact' ? 'missed' : `${(RESULT[end.result] || 'hit').toLowerCase()}${replay.shown(view, end.unit, t) ? ` (${end.unit})` : ''}`) : t - shell.t < 6 ? 'in the air' : 'lost';
    return `at ${clock(shot.t)}: ${what}`;
  }

  /** An enemy through one side's eyes: its type, whether it is in sight, where it was last seen. Nothing inside it. */
  _scout(u, t, following, view) {
    const { replay } = this, k = replay.sight(view, u.id, t), act = this.actions, drawn = replay.drawn(view, u.id, t);
    const key = [u.id, 'scout', k.state, k.state === 'seen' ? '' : k.since, drawn, k.state === 'lost' ? Math.floor(t - k.since) : '', following].join();
    this.speed = this.tally = this.turret = null;
    if (key === this.key) return;
    this.key = key;
    const root = clear(this.root), gone = k.state === 'wreck', age = Math.round(t - k.since);
    root.style.setProperty('--nc', this.colors[u.side]);
    const status = { seen: 'In sight', lost: u.plane ? 'Away' : `Out of sight for ${age} s`, wreck: 'Out of the fight', unknown: 'Not seen yet' }[k.state] || '';
    const line = k.state === 'lost' && !u.plane ? `Last seen ${whereabouts(k.pos || [0, 0], replay.places)} at ${clock(k.since)}.` : k.state === 'unknown' ? 'Nothing is known of it yet.' : '';
    root.append(
      h('header', null, h('h2', null, u.id, ' ', h('span', null, sortOf(u))),
        h('button', { type: 'button', class: 'x', title: 'Close (Esc)', 'aria-label': 'Close', onclick: act.close }, '×')),
      h('p', { class: 'u-status', 'data-is': gone ? 'out' : 'in' }, status), ...(line ? [h('p', { class: 'u-line' }, line)] : []),
      h('p', { class: 'u-line dim' }, 'Its orders, damage and design stay hidden until the battle is over.'),
      ...(drawn ? [h('button', { type: 'button', class: 'u-follow', 'aria-pressed': String(following), onclick: act.follow }, following ? 'Stop following' : 'Follow with the camera (F)')] : []));
  }

  /** How a boat floats, in a line, and where its second gun points. */
  _floats(u, pose, t) {
    const { replay } = this, holes = replay.holesOpen(u.id, t), full = Number(u.boat.floods) || 0, tonnes = Math.round(pose.water * full), torpedoes = Number(u.boat.torpedoes) || 0;
    put(this.floats, u.sunk !== null && t >= u.sunk ? 'It has sunk' : [tonnes || holes ? `${tonnes} t of water in it, ${full} t sink it` : 'Dry inside',
      replay.aboard(u.id, t) ? `${replay.aboard(u.id, t)} is aboard` : '', holes ? `${plural(holes, 'hole')} open` : '', torpedoes ? `${plural(replay.torpedoesLeft(u.id, t), 'torpedo', 'torpedoes')} left` : ''].filter(Boolean).join(', '));
    if (this.after) this.after.setAttribute('transform', `translate(0 ${-u.boat.mounts[1].x}) rotate(${(180 - pose.aft * 180 / Math.PI).toFixed(1)})`);
  }

  _build(u, c, hits, order, following, t, falling, view) {
    const { spec } = u, act = this.actions, root = clear(this.root);
    root.style.setProperty('--nc', this.colors[u.side]);
    this.speed = h('span'); this.tally = h('span'); this.after = null; this.floats = h('p', { class: 'u-line dim' });
    const chip = (name, state) => h('li', { class: `pt ${state}` }, h('i'), partName(name), h('span', null, { ok: '', damaged: 'damaged', out: 'broken', hurt: 'hurt', lost: 'lost' }[state] ?? String(state)));
    const seats = [...CREW, ...CREW.map((seat) => AFT + seat)].filter((seat) => seat in c.crew);
    root.append(
      h('header', null, h('h2', null, u.id, ' ', h('span', null, u.designName)),
        h('button', { type: 'button', class: 'x', title: 'Close (Esc)', 'aria-label': 'Close', onclick: act.close }, '×')),
      h('p', { class: 'u-status', 'data-is': c.status !== 'fighting' || c.fire !== null ? 'out' : 'in' }, statusText(c)),
      h('p', { class: 'u-line' }, h('b', null, 'Order '), c.status === 'fighting' ? orderText(order && order.order, this.replay.places, falling) : 'none, it is out of the battle'),
      h('p', { class: 'u-line dim' }, this.speed, ' · ', this.tally), ...(u.boat ? [this.floats] : []),
      h('div', { class: 'u-cut' }, this._cut(u, c, hits),
        h('div', { class: 'u-parts' }, h('h3', null, 'Crew'), h('ul', null, seats.map((seat) => chip(seat, c.crew[seat]))),
          h('h3', null, 'Parts'), h('ul', null, Object.keys(c.parts).filter((p) => !(u.boat && u.boat.hold) || !['barrel', 'breech'].includes(p)).sort().map((p) => chip(p, c.parts[p]))))),
      h('button', { type: 'button', class: 'u-follow', 'aria-pressed': String(following), onclick: act.follow }, following ? 'Stop following' : 'Follow with the camera (F)'),
      h('details', { open: true }, h('summary', null, hits.length ? `Hits taken (${hits.length})` : 'No hits taken yet'),
        h('ol', { class: 'u-hits', reversed: true }, hits.map((e, i) => this._hit(e, i + 1, view)).reverse())),
      h('details', null, h('summary', null, 'Design'), this._design(u)));
  }

  _hit(e, n, view) {
    const where = e.box === 'hull' || e.box === 'turret' ? `${e.box}, ${e.face}` : partName(e.box);
    const plain = ['track', 'wheel', 'barrel'].includes(e.result);
    return h('li', { value: n, class: e.result }, h('button', { type: 'button', title: 'Watch this hit', onclick: () => this.actions.jump(e.t - 1.5) },
      h('b', null, RESULT[e.result] || String(e.result)), h('span', null, `${clock(e.t)} from ${this.replay.shooter(view, e) || 'an unseen gun'}: ${where}`),
      plain ? null : h('small', null, `${num(e.armour, 0)} mm at ${num(e.angle, 0)}° stands for ${num(e.effective, 0)} mm; the shell goes through ${num(e.pen, 0)}`)));
  }

  /** The machine from above, forward up, with what is inside it. */
  _cut(u, c, hits) {
    const { spec } = u, { hull, turret } = spec, L = hull.length, W = hull.width, tw = spec.tracks ? spec.tracks.width : 0;
    const reach = Math.max(L / 2, turret.x + turret.length / 2 + spec.gun.length) + 0.5, wide = W / 2 + tw + 1.1, back = L / 2 + 1;
    const box = (x, y, l, w, attrs) => s('rect', { x: -y - w / 2, y: -x - l / 2, width: w, height: l, ...attrs });
    const inside = (parts, half, ringOnly, of = '', some = () => true) => Object.entries(parts).filter(([p]) => (p === 'ring') === ringOnly && some(p)).map(([p, b]) => {
      const state = (CREW.includes(p) ? c.crew : c.parts)[of + p] || 'ok';
      const title = s('title', null, `${partName(of + p)}: ${state}`);
      if (p === 'ring') return s('circle', { cx: 0, cy: 0, r: b[3] * half[1], class: `cp ring ${state}` }, title);
      if (CREW.includes(p)) return s('g', { class: `cp crew ${state}` }, title, s('circle', { cx: -b[1] * half[1], cy: -b[0] * half[0], r: 0.27 }), s('text', { x: -b[1] * half[1], y: -b[0] * half[0] + 0.11 }, p[0].toUpperCase()));
      return box(b[0] * half[0], b[1] * half[1], b[3] * half[0] * 2, b[4] * half[1] * 2, { class: `cp ${p} ${state}` , rx: 0.05 });
    });
    const casemate = turret.ring === 0 && !hull.fixed, half = [turret.length / 2, turret.width / 2];
    // In a casemate only the gun turns, at the front of its walls, and in the open one the gunner with it (contracts 9.2).
    const turns = (p) => !casemate || p === 'breech' || (p === 'gunner' && turret.open);
    this.pivot = casemate ? ` 0 ${-half[0]}` : '';
    const walls = hull.fixed ? box(half[0], 0, 0.1, turret.width, { class: 'shell' }) : box(0, 0, turret.length, turret.width, { class: 'shell', rx: 0.3 });
    this.turret = hull.boat && hull.boat.hold ? null : s('g', { class: c.turretOff ? 'gone' : '' },
      box(half[0] + spec.gun.length / 2, 0, spec.gun.length, Math.max(0.12, spec.gun.calibre / 1000 * 1.8), { class: `cp barrel ${c.parts.barrel}` }),
      casemate ? null : walls, inside(turret.inside, half, true), inside(turret.inside, half, false, '', turns));
    const still = casemate ? s('g', { transform: `translate(0 ${-turret.x})` }, walls, inside(turret.inside, half, false, '', (p) => !turns(p))) : null;
    const boat = hull.boat ? this._above(u, c, box, inside) : [];
    const arrows = hits.slice(-6).map((e, i) => {
      const shell = this.replay.shells.get(e.shell), p = this.replay.toHull(u.id, e.t, e.pos), v = shell ? shell.vel : [0, 0, 0], size = Math.hypot(...v) || 1;
      const q = this.replay.toHull(u.id, e.t, e.pos.map((x, k) => x - v[k] / size)), dx = q[0] - p[0], dy = q[1] - p[1], far = 0.9 / (Math.hypot(dx, dy) || 1);
      const px = Math.max(-back + 0.3, Math.min(reach - 0.3, p[0])), py = Math.max(-wide + 0.3, Math.min(wide - 0.3, p[1])), n = hits.length - Math.min(6, hits.length) + i + 1;
      return s('g', { class: `ch ${e.result}` }, s('line', { x1: -(py + dy * far), y1: -(px + dx * far), x2: -py, y2: -px }), s('circle', { cx: -py, cy: -px, r: 0.13 }),
        s('text', { x: -(py + dy * far * 1.25), y: -(px + dx * far * 1.25) + 0.12 }, n));
    });
    return s('svg', { class: 'xray', viewBox: `${-wide} ${-reach} ${wide * 2} ${reach + back}`, role: 'img', 'aria-label': 'The machine from above with its parts and hits' },
      [1, -1].map((k) => (!spec.tracks ? null : hull.axles && hull.axles.length ? hull.axles.map((x, i) => box(x, k * (W + tw) / 2, hull.wheel * 2, tw, { class: `cp track ${c.parts[`wheel_${k > 0 ? 'l' : 'r'}${i + 1}`]}`, rx: 0.1 }))
        : box(0, k * (W + tw) / 2, L, tw, { class: `cp track ${c.parts[k > 0 ? 'track_l' : 'track_r']}` }))),
      box(0, 0, L, W, { class: 'shell', rx: 0.12 }), inside(hull.inside, [L / 2, W / 2], false), boat, still, this.turret, arrows);
  }

  /** What a boat has above its deck besides: the bridge with its helmsman, and the second gun. */
  _above(u, c, box, inside) {
    const { bridge, mounts } = u.spec.hull.boat, second = u.spec.aft;
    const out = [s('g', { transform: `translate(0 ${-bridge.at[0]})` }, box(0, 0, bridge.size[0], bridge.size[1], { class: 'shell', rx: 0.2 }), inside(table(bridge.inside), [bridge.size[0] / 2, bridge.size[1] / 2], false))];
    if (!second) return out;
    const { turret, gun } = second, half = [turret.length / 2, turret.width / 2];
    this.after = s('g', { transform: `translate(0 ${-mounts[1].x}) rotate(180)` }, box(turret.length / 2 + gun.length / 2, 0, gun.length, Math.max(0.12, gun.calibre / 1000 * 1.8), { class: `cp barrel ${c.parts.aft_barrel}` }),
      box(0, 0, turret.length, turret.width, { class: 'shell', rx: 0.3 }), inside(turret.inside, half, true, AFT), inside(turret.inside, half, false, AFT));
    return [...out, this.after];
  }

  _design(u) {
    const { spec } = u, { hull } = spec, a = spec.armour, deg = (r) => `${Math.round(r * 180 / Math.PI)}°`, row = (k, v) => [h('dt', null, k), h('dd', null, v)];
    const plates = (box) => ['front', 'side', 'rear'].map((f) => h('td', null, `${a[box][f]}`, h('small', null, ` ${deg(spec[box].slope[f])}`)));
    return h('div', null, h('dl', null, row('Hull', spec.hull.name), spec.engine ? row('Engine', spec.engine.name) : null, spec.tracks ? row(spec.tracks.tyre ? 'Tyres' : 'Tracks', spec.tracks.name) : null,
      ...(hull.boat && hull.boat.hold ? [row('Guns', 'none')] : [row('Turret', spec.turret.name), row('Gun', spec.gun.name)]), spec.aft ? row('Second gun', spec.aft.gun.name) : null, u.boat && u.boat.torpedoes ? row('Torpedoes', String(u.boat.torpedoes)) : null, ...(hull.boat && hull.boat.hold ? [] : [row('Goes through', `${spec.gun.pen} mm close by`), row('Reload', `${spec.gun.reload} s`)]),
      row('Weight', `${num(spec.mass / 1000, 1)} t`), spec.engine ? row('Power', `${num(spec.engine.power / spec.mass, 1)} kW a tonne`) : null, row('Cost', `${spec.cost}`)),
    h('table', null, h('thead', null, h('tr', null, h('th', null, 'Armour, mm'), h('th', null, 'Front'), h('th', null, 'Side'), h('th', null, 'Rear'))),
      h('tbody', null, spec.hull.fixed ? null : h('tr', null, h('th', null, 'Hull'), plates('hull')), hull.boat && hull.boat.hold ? null : h('tr', null, h('th', null, spec.hull.fixed ? 'Shield' : 'Turret'), plates('turret')))));
  }
}
