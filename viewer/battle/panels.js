// The paper beside the battlefield: both sides with their plans, the selected
// machine cut open, and what has happened so far. Text from commanders goes in
// through text nodes only.

import { h, s, clear, num, plural, titleCase } from '../util.js';
import { CREW, clock, lastAt } from './replay.js';

export const RESULT = {
  through: 'Went through', stopped: 'Stopped by the armour', ricochet: 'Bounced off', track: 'Hit the track',
  barrel: 'Hit the barrel', blast: 'Burst outside',
};
const SHORT = { through: 'Penetrated', stopped: 'Stopped', ricochet: 'Bounced', track: 'Track hit', barrel: 'Barrel hit', blast: 'Blast' };
const PART = { track_l: 'left track', track_r: 'right track', ring: 'turret ring', ammo: 'ammunition', fuel: 'fuel tank' };
const ENDS = {
  destroyed: 'the enemy has no machine left that can fight', hill: 'held the hill',
  time: 'time ran out with more left fighting', stalemate: 'nobody could move or fire; more left fighting',
};
const DRAWS = {
  destroyed: 'neither side has a machine left that can fight', time: 'time ran out with the sides even',
  stalemate: 'nobody could move or fire, and the sides were even',
};
const partName = (p) => PART[p] || String(p);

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
export function orderText(order, places = []) {
  if (!order) return 'Hold (no order yet)';
  const place = order.place || (Array.isArray(order.to) ? whereabouts(order.to, places) : '');
  const what = order.target || place;
  const words = { attack: `Attack ${order.target || 'towards ' + (place || 'the enemy')}`, move: `Move to ${place}`, hold: 'Hold', cover: `Take cover${what ? ' near ' + what : ''}`, retreat: `Fall back${what ? ' to ' + what : ''}` };
  const extra = [order.fire === 'return' ? 'fire only when shot at' : order.fire === 'hold' ? 'hold fire' : '', order.speed === 'careful' ? 'careful' : ''];
  return [words[order.action] || String(order.action), ...extra].filter(Boolean).join(', ');
}

/** The word over a machine that has just been hit, or ''. */
export function hitWord(unit, t) {
  const hit = unit.hits[lastAt(unit.hits, t)];
  return hit && t - hit.t < 1.6 ? { text: SHORT[hit.result] || '', result: hit.result } : null;
}

export function statusText(state) {
  if (state.status === 'fighting') return state.fire !== null ? 'On fire' : 'Fighting';
  return `${titleCase(state.status)} at ${clock(state.since)}${state.reason ? ': ' + state.reason : ''}`;
}

/** What is worth telling, up to t, newest first: {t, text, side, unit}. */
export function story(replay, t, count) {
  const out = [];
  for (let i = lastAt(replay.events, t); i >= 0 && out.length < count; i--) {
    const e = replay.events[i], u = replay.units.get(e.unit), by = replay.units.get(e.by);
    if (e.type === 'status' && u) {
      const who = by && by !== u ? `${by.id} knocked out ${u.id}` : `${u.id} is out`;
      out.push({ t: e.t, unit: u.id, side: by ? by.side : u.side, text: e.status === 'destroyed' ? `${u.id} blew up` : `${who}: ${e.reason}` });
    } else if (e.type === 'hit' && u && (e.result === 'track' || e.result === 'ricochet')) {
      out.push({ t: e.t, unit: u.id, side: by ? by.side : u.side, text: e.result === 'track' ? `${e.by} hit a track of ${u.id}` : `A shell from ${e.by} bounced off ${u.id}` });
    } else if (e.type === 'ram' && Array.isArray(e.units)) {
      const first = replay.units.get(e.units[0]);
      if (first) out.push({ t: e.t, unit: first.id, side: first.side, text: `${e.units.filter(Boolean).join(' and ')} collided` });
    } else if (e.type === 'hill') {
      out.push({ t: e.t, unit: null, side: e.side, text: e.side ? `${replay.sides[e.side].name} took the hill` : 'The hill is nobody’s' });
    }
  }
  return out;
}

// ---- a side ----------------------------------------------------------------------

export function leaderText(l) {
  if (!l || typeof l !== 'object') return '';
  return l.kind === 'scripted' ? `scripted ${l.strategy || ''}` : l.kind === 'ollama' ? `local model ${l.model || ''}` : `${l.kind || ''} ${l.model || ''}`;
}

export class SidePanel {
  constructor(root, replay, side, color, pick) {
    Object.assign(this, { root, replay, side: replay.sides[side], pick });
    root.style.setProperty('--nc', color);
    this.count = h('span', { class: 'sd-count' });
    this.plan = h('p', { class: 'sd-plan' });
    this.refused = h('p', { class: 'sd-refused' });
    this.rows = new Map();
    const list = h('ul', { class: 'sd-units' });
    for (const id of this.side.units) {
      const u = replay.units.get(id);
      const state = h('span', { class: 'su-state' }), order = h('span', { class: 'su-order' });
      const row = h('button', { type: 'button', class: 'su', onclick: () => pick(id) },
        h('b', null, id), h('span', { class: 'su-name' }, u.designName), state, order);
      this.rows.set(id, { row, state, order });
      list.appendChild(h('li', null, row));
    }
    clear(root).append(h('header', null, h('span', { class: 'sw' }), h('h2', null, this.side.name), h('small', null, leaderText(this.side.nation.leader)), this.count),
      this.plan, this.refused, list);
  }

  update(t, selected) {
    const { replay, side } = this, { count, cost } = replay.strength(side.id, t);
    const round = replay.round(t), given = round && round.orders[side.id] ? round.orders[side.id] : {};
    put(this.count, `${count} of ${side.units.length} fighting, worth ${cost}`);
    put(this.plan, given.plan ? `“${given.plan}”` : side.plan ? `“${side.plan}”` : 'No plan given.');
    const refused = Array.isArray(given.rejections) ? given.rejections : [];
    put(this.refused, refused.length ? `${plural(refused.length, 'order')} refused: ${(refused[0] || {}).reason || ''}` : '');
    this.refused.hidden = !refused.length;
    for (const [id, { row, state, order }] of this.rows) {
      const c = replay.condition(id, t), last = replay.order(id, t), broken = Object.entries(c.parts).filter(([, v]) => v === 'out').length;
      const word = c.status !== 'fighting' ? titleCase(c.status) : c.fire !== null ? 'On fire' : broken ? 'Damaged' : Object.values(c.crew).some((v) => v !== 'ok') ? 'Hurt' : 'Ready';
      put(state, word); state.dataset.is = word;
      put(order, c.status === 'fighting' ? orderText(last && last.order, replay.places) : c.reason);
      row.classList.toggle('out', c.status !== 'fighting');
      row.classList.toggle('on', id === selected);
    }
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

  update(t, following) {
    if (!this.id) return;
    const { replay, id } = this, u = replay.units.get(id), c = replay.condition(id, t), hits = lastAt(u.hits, t) + 1, order = replay.order(id, t);
    const key = [id, u.states.indexOf(c), hits, order && order.round, following].join();
    if (key !== this.key) {
      this.key = key;
      const open = [...this.root.querySelectorAll('details')].map((d) => d.open);
      this._build(u, c, u.hits.slice(0, hits), order, following, t);
      this.root.querySelectorAll('details').forEach((d, i) => { if (open.length > i) d.open = open[i]; });
    }
    const pose = replay.pose(id, t);
    if (this.turret) this.turret.setAttribute('transform', `translate(0 ${-u.spec.turret.x}) rotate(${(-pose.turret * 180 / Math.PI).toFixed(1)})`);
    put(this.speed, u.spec.hull.fixed ? 'Fixed in place' : `${Math.round(pose.speed * 3.6)} km/h`);
    const shots = lastAt(u.shots, t) + 1, kills = lastAt(u.kills, t) + 1;
    put(this.tally, `${plural(shots, 'shot')}, ${plural(kills, 'machine')} knocked out`);
  }

  _build(u, c, hits, order, following, t) {
    const { spec } = u, act = this.actions, root = clear(this.root);
    root.style.setProperty('--nc', this.colors[u.side]);
    this.speed = h('span'); this.tally = h('span');
    const chip = (name, state) => h('li', { class: `pt ${state}` }, h('i'), partName(name), h('span', null, { ok: '', damaged: 'damaged', out: 'broken', hurt: 'hurt', lost: 'lost' }[state] ?? String(state)));
    const seats = CREW.filter((seat) => seat in c.crew);
    root.append(
      h('header', null, h('span', { class: 'sw' }), h('h2', null, u.id, ' ', h('span', null, u.designName)),
        h('button', { type: 'button', class: 'x', title: 'Close (Esc)', 'aria-label': 'Close', onclick: act.close }, '×')),
      h('p', { class: 'u-status', 'data-is': c.status !== 'fighting' || c.fire !== null ? 'out' : 'in' }, statusText(c)),
      h('p', { class: 'u-line' }, h('b', null, 'Order '), c.status === 'fighting' ? orderText(order && order.order, this.replay.places) : 'none, it is out of the battle'),
      h('p', { class: 'u-line dim' }, this.speed, ' · ', this.tally),
      h('div', { class: 'u-cut' }, this._cut(u, c, hits),
        h('div', { class: 'u-parts' }, h('h3', null, 'Crew'), h('ul', null, seats.map((seat) => chip(seat, c.crew[seat]))),
          h('h3', null, 'Parts'), h('ul', null, Object.keys(c.parts).sort().map((p) => chip(p, c.parts[p]))))),
      h('button', { type: 'button', class: 'u-follow', 'aria-pressed': String(following), onclick: act.follow }, following ? 'Stop following' : 'Follow with the camera (F)'),
      h('details', { open: true }, h('summary', null, hits.length ? `Hits taken (${hits.length})` : 'No hits taken yet'),
        h('ol', { class: 'u-hits', reversed: true }, hits.map((e, i) => this._hit(e, i + 1)).reverse())),
      h('details', null, h('summary', null, 'Design'), this._design(u)));
  }

  _hit(e, n) {
    const where = e.box === 'hull' || e.box === 'turret' ? `${e.box}, ${e.face}` : partName(e.box);
    const plain = e.result === 'track' || e.result === 'barrel';
    return h('li', { value: n, class: e.result }, h('button', { type: 'button', title: 'Watch this hit', onclick: () => this.actions.jump(e.t - 1.5) },
      h('b', null, RESULT[e.result] || String(e.result)), h('span', null, `${clock(e.t)} from ${e.by}: ${where}`),
      plain ? null : h('small', null, `${num(e.armour, 0)} mm at ${num(e.angle, 0)}° stands for ${num(e.effective, 0)} mm; the shell goes through ${num(e.pen, 0)}`)));
  }

  /** The machine from above, forward up, with what is inside it. */
  _cut(u, c, hits) {
    const { spec } = u, { hull, turret } = spec, L = hull.length, W = hull.width, tw = spec.tracks ? spec.tracks.width : 0;
    const reach = Math.max(L / 2, turret.x + turret.length / 2 + spec.gun.length) + 0.5, wide = W / 2 + tw + 1.1, back = L / 2 + 1;
    const box = (x, y, l, w, attrs) => s('rect', { x: -y - w / 2, y: -x - l / 2, width: w, height: l, ...attrs });
    const inside = (parts, half, ringOnly) => Object.entries(parts).filter(([p]) => (p === 'ring') === ringOnly).map(([p, b]) => {
      const state = (CREW.includes(p) ? c.crew : c.parts)[p] || 'ok';
      const title = s('title', null, `${partName(p)}: ${state}`);
      if (p === 'ring') return s('circle', { cx: 0, cy: 0, r: b[3] * half[1], class: `cp ring ${state}` }, title);
      if (CREW.includes(p)) return s('g', { class: `cp crew ${state}` }, title, s('circle', { cx: -b[1] * half[1], cy: -b[0] * half[0], r: 0.27 }), s('text', { x: -b[1] * half[1], y: -b[0] * half[0] + 0.11 }, p[0].toUpperCase()));
      return box(b[0] * half[0], b[1] * half[1], b[3] * half[0] * 2, b[4] * half[1] * 2, { class: `cp ${p} ${state}` , rx: 0.05 });
    });
    this.turret = s('g', { class: c.turretOff ? 'gone' : '' },
      box(turret.length / 2 + spec.gun.length / 2, 0, spec.gun.length, Math.max(0.12, spec.gun.calibre / 1000 * 1.8), { class: `cp barrel ${c.parts.barrel}` }),
      turret.open ? box(turret.length / 2, 0, 0.1, turret.width, { class: 'shell' }) : box(0, 0, turret.length, turret.width, { class: 'shell', rx: 0.3 }),
      inside(turret.inside, [turret.length / 2, turret.width / 2], true), inside(turret.inside, [turret.length / 2, turret.width / 2], false));
    const arrows = hits.slice(-6).map((e, i) => {
      const shell = this.replay.shells.get(e.shell), p = this.replay.toHull(u.id, e.t, e.pos), v = shell ? shell.vel : [0, 0, 0], size = Math.hypot(...v) || 1;
      const q = this.replay.toHull(u.id, e.t, e.pos.map((x, k) => x - v[k] / size)), dx = q[0] - p[0], dy = q[1] - p[1], far = 0.9 / (Math.hypot(dx, dy) || 1);
      const px = Math.max(-back + 0.3, Math.min(reach - 0.3, p[0])), py = Math.max(-wide + 0.3, Math.min(wide - 0.3, p[1])), n = hits.length - Math.min(6, hits.length) + i + 1;
      return s('g', { class: `ch ${e.result}` }, s('line', { x1: -(py + dy * far), y1: -(px + dx * far), x2: -py, y2: -px }), s('circle', { cx: -py, cy: -px, r: 0.13 }),
        s('text', { x: -(py + dy * far * 1.25), y: -(px + dx * far * 1.25) + 0.12 }, n));
    });
    return s('svg', { class: 'xray', viewBox: `${-wide} ${-reach} ${wide * 2} ${reach + back}`, role: 'img', 'aria-label': 'The machine from above with its parts and hits' },
      [1, -1].map((k) => (spec.tracks ? box(0, k * (W + tw) / 2, L, tw, { class: `cp track ${c.parts[k > 0 ? 'track_l' : 'track_r']}` }) : null)),
      box(0, 0, L, W, { class: 'shell', rx: 0.12 }), inside(hull.inside, [L / 2, W / 2], false), this.turret, arrows);
  }

  _design(u) {
    const { spec } = u, a = spec.armour, deg = (r) => `${Math.round(r * 180 / Math.PI)}°`, row = (k, v) => [h('dt', null, k), h('dd', null, v)];
    const plates = (box) => ['front', 'side', 'rear'].map((f) => h('td', null, `${a[box][f]}`, h('small', null, ` ${deg(spec[box].slope[f])}`)));
    return h('div', null, h('dl', null, row('Hull', spec.hull.name), spec.engine ? row('Engine', spec.engine.name) : null, spec.tracks ? row('Tracks', spec.tracks.name) : null,
      row('Turret', spec.turret.name), row('Gun', spec.gun.name), row('Goes through', `${spec.gun.pen} mm close by`), row('Reload', `${spec.gun.reload} s`),
      row('Weight', `${num(spec.mass / 1000, 1)} t`), spec.engine ? row('Power', `${num(spec.engine.power / spec.mass, 1)} kW a tonne`) : null, row('Cost', `${spec.cost}`)),
    h('table', null, h('thead', null, h('tr', null, h('th', null, 'Armour, mm'), h('th', null, 'Front'), h('th', null, 'Side'), h('th', null, 'Rear'))),
      h('tbody', null, spec.hull.fixed ? null : h('tr', null, h('th', null, 'Hull'), plates('hull')), h('tr', null, h('th', null, spec.turret.open ? 'Shield' : 'Turret'), plates('turret')))));
  }
}

// ---- the end ------------------------------------------------------------------------

export function renderOutcome(root, replay, colors) {
  const o = replay.outcome;
  clear(root);
  if (!o) return;
  const side = replay.sides[o.winner], left = o.left || {};
  root.style.setProperty('--nc', side ? colors[o.winner] : '#5a4b36');
  const why = o.type === 'hill' ? `${side ? side.name : ''} held the hill for a minute` : titleCase((side ? ENDS : DRAWS)[o.type] || String(o.type || ''));
  root.append(h('b', null, side ? `${side.name} wins` : 'A draw'), h('span', null, `${why} (${clock(o.t)}).`),
    h('small', null, `Left fighting, by cost: ${['a', 'b'].map((k) => `${replay.sides[k].name} ${left[k] ?? '-'}`).join(', ')}`));
}
