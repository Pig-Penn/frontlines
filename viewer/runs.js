// The start: the newest run over the whole width, and under it a card for each, with a picture, who met whom and how it
// ended. Names and messages in a run are written by models, so everything goes in as text.

import { h, s, clear, plural, safeColor, shortLeader } from './util.js';
import { fetchRuns, runFile } from './data.js';
import { thinkSetting } from './panels.js';
import { Menu } from './menu.js';
import { cover } from './covers.js';

const POLL_MS = 5000, HIDE = 'frontlines.hide-results';
const str = (x, fallback = '') => (typeof x === 'string' || typeof x === 'number' ? String(x) : fallback);
const nationsOf = (run) => (Array.isArray(run.nations) ? run.nations : []).filter((n) => n && typeof n === 'object').slice(0, 2);

/** Battles (docs/battle-contracts.md) have a page of their own. */
export const isBattle = (run) => run.mode === 'battle';
export const runHref = (run) => `${isBattle(run) ? 'battle/index.html' : ''}?run=${encodeURIComponent(run.run_id)}`;

export function leaderText(l) {
  if (!l || typeof l !== 'object') return '';
  if (l.kind === 'scripted') return `scripted ${str(l.strategy).replaceAll('+', ', ')}`.trim();
  if (l.kind === 'ollama') {
    const think = thinkSetting(l);
    return `local model ${str(l.model)}${think ? ' (thinking ' + str(think) + ')' : ''}`.trim();
  }
  return `${str(l.kind)} ${str(l.model)}${l.effort ? ' (effort ' + str(l.effort) + ')' : ''}`.trim();
}

/** "larger-battle-two-models" as a person would write it. */
export function titleOf(id) {
  const words = str(id).replace(/[-_]+/g, ' ').trim();
  return words ? words[0].toUpperCase() + words.slice(1) : str(id);
}

/** What to call a run: a battle by its place, a war by the run's own name, since the same two nations fight nearly all of them. */
export const nameOf = (run) => (isBattle(run) && str(run.place)) || titleOf(run.run_id);
const by = (nation) => shortLeader(leaderText(nation.leader));

/** What kind of game it is, in a few words. */
export function factsOf(run) {
  const set = run.settings && typeof run.settings === 'object' ? run.settings : {}, n = Number(run.latest_turn) || 0;
  if (isBattle(run)) return [set.companies > 1 ? `${set.companies} companies a side` : null, set.field === 'coast' ? 'on a coast' : null, set.planes ? 'with planes' : null, plural(n, 'round')].filter(Boolean);
  const year = /^\d{4}/.exec(str(set.start_date));
  return [year ? `from ${year[0]}` : null, set.navy ? 'at sea too' : null, set.command ? 'with generals' : null, plural(n, 'turn')].filter(Boolean);
}

/** {won, text}: the id of the winner or null, and what to say if nobody won. */
export function resultOf(run) {
  const o = run.outcome && typeof run.outcome === 'object' ? run.outcome : null;
  if (o && o.winner) return { won: o.winner, text: '' };
  return { won: null, text: o ? 'A draw' : run.status === 'running' ? 'Being played now' : run.status === 'aborted' ? 'Broken off' : 'No result' };
}

/** Whether a run belongs in the list: `kind` is all, battle or war, and every word of `text` must be somewhere in it. */
export function matches(run, kind, text) {
  if (kind !== 'all' && (kind === 'battle') !== isBattle(run)) return false;
  const all = [run.run_id, titleOf(run.run_id), nameOf(run), isBattle(run) ? 'battle' : 'war', ...factsOf(run), ...nationsOf(run).flatMap((n) => [str(n.name), leaderText(n.leader)])].join(' ').toLowerCase();
  return text.toLowerCase().split(/\s+/).every((word) => all.includes(word));
}

/** Games being played come first; the server's order, newest first, does the rest. */
export const inOrder = (runs) => [...runs.filter((r) => r.status === 'running'), ...runs.filter((r) => r.status !== 'running')];

function dateText(iso, hour = false) {
  const d = new Date(str(iso));
  if (Number.isNaN(d.getTime())) return '';
  const old = d.getFullYear() !== new Date().getFullYear();
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'long', ...(old ? { year: 'numeric' } : hour ? { hour: '2-digit', minute: '2-digit' } : {}) });
}

// ---- the pictures --------------------------------------------------------------

/** A battlefield from above: its relief, woods, houses, hill, and where both sides begin. */
function drawArena(g, arena, colors) {
  const W = g.canvas.width, H = g.canvas.height;
  const { heights, n, size } = arena, k = W / size, hill = arena.hill, mid = Math.min(size - H / k / 2, Math.max(H / k / 2, hill.y)), top = mid + H / k / 2;
  const px = (x) => x * k, py = (y) => (top - y) * k, img = g.createImageData(W, H), sea = arena.sea ? arena.sea.level : -Infinity;
  const at = (i, j) => heights[Math.min(n - 1, Math.max(0, j))][Math.min(n - 1, Math.max(0, i))], cell = size / (n - 1);
  const height = (x, y) => {
    const u = x / cell, v = y / cell, i = Math.floor(u), j = Math.floor(v), p = u - i, q = v - j;
    return (at(i, j) * (1 - p) + at(i + 1, j) * p) * (1 - q) + (at(i, j + 1) * (1 - p) + at(i + 1, j + 1) * p) * q;
  };
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const X = x / k, Y = top - y / k, up = height(X, Y), o = (y * W + x) * 4;
    const lit = Math.max(-1, Math.min(1, (height(X + 6, Y) - height(X - 6, Y)) * -0.35 + (height(X, Y + 6) - height(X, Y - 6)) * -0.35)), light = 0.8 + lit * 0.4 + Math.min(0.25, up * 0.008);
    const [r, b, c] = up < sea ? [84, 124, 134] : [122, 128, 74];
    img.data[o] = r * light; img.data[o + 1] = b * light; img.data[o + 2] = c * light; img.data[o + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const dot = (x, y, r, fill) => { g.fillStyle = fill; g.beginPath(); g.arc(px(x), py(y), r, 0, 7); g.fill(); };
  for (const [x, y, tall] of arena.trees || []) dot(x, y, Math.max(1, tall * 0.13), '#3d4a26');
  for (const b of arena.houses || []) { g.fillStyle = '#8d4a35'; g.fillRect(px(b.x) - 2.5, py(b.y) - 2, 5, 4); }
  for (const [i, side] of ['a', 'b'].entries()) {
    const zone = arena.zones && arena.zones[side];
    if (!Array.isArray(zone)) continue;
    const wash = g.createLinearGradient(px(zone[0]), 0, px(zone[1]), 0);
    wash.addColorStop(i, colors[side]); wash.addColorStop(1 - i, `${colors[side]}00`);
    g.globalAlpha = 0.75; g.fillStyle = wash; g.fillRect(px(zone[0]), 0, px(zone[1] - zone[0]), H); g.globalAlpha = 1;
  }
  g.strokeStyle = '#fffbe9'; g.lineWidth = 2; g.beginPath(); g.arc(px(hill.x), py(hill.y), hill.r * k, 0, 7); g.stroke();
}

/** A war's map as it was before the first turn, in the theme's colours. */
function drawMap(g, map, colors) {
  const W = g.canvas.width, H = g.canvas.height, w = Number(map.width) || 1000, tall = Number(map.height) || 700, k = Math.min(W / w, H / tall) * (W > 1000 ? 1.35 : 0.96), x0 = (W - w * k) / 2, y0 = (H - tall * k) / 2;
  const css = getComputedStyle(document.documentElement), paint = (name, other) => css.getPropertyValue(`--${name}`).trim() || other, regions = (map.regions || []).filter((r) => Array.isArray(r.polygon));
  g.globalAlpha = 1; g.fillStyle = paint('sea', '#181825'); g.fillRect(0, 0, W, H);
  g.lineJoin = g.lineCap = 'round';
  const path = (points) => { g.beginPath(); points.forEach(([x, y], i) => g[i ? 'lineTo' : 'moveTo'](x0 + x * k, y0 + y * k)); }, line = (color, width) => { g.strokeStyle = color; g.lineWidth = width * k; g.stroke(); };
  g.globalAlpha = 0.5; for (const r of regions) { path(r.polygon); g.closePath(); line(paint('raised', '#313244'), 20); } g.globalAlpha = 1;
  for (const r of regions) {
    path(r.polygon); g.closePath();
    g.fillStyle = paint('panel', '#1e1e2e'); g.fill();
    if (colors[r.owner]) { g.globalAlpha = 0.72; g.fillStyle = colors[r.owner]; g.fill(); g.globalAlpha = 1; }
    line(paint('bg', '#11111b'), 3);
  }
  for (const river of map.rivers || []) if (river && Array.isArray(river.path)) { path(river.path); line(paint('river', '#74c7ec'), 3); }
}

/** The picture of a run: its ground drawn from above and, for a battle, one of the battle itself as soon as there is one. */
class Picture {
  constructor(run, width, height) {
    this.canvas = h('canvas', { width, height, 'aria-hidden': 'true' });
    this.photo = isBattle(run) ? h('img', { alt: '' }) : null;
    this.run = run;
  }

  async draw() {
    const { run, canvas, photo } = this, colors = Object.fromEntries(nationsOf(run).map((n) => [n.id, safeColor(n.color)]));
    try {
      this.ground = this.ground || await runFile(run.run_id, photo ? 'arena.json' : 'map.json');
      const g = canvas.getContext('2d');
      if (photo) drawArena(g, this.ground, colors); else drawMap(g, this.ground, colors);
      canvas.classList.add('drawn');
    } catch (e) { return; /* a run whose ground cannot be read keeps a plain one */ }
    if (!photo || photo.src || run.status === 'running') return;
    const url = await cover(run);
    if (url) { photo.onload = () => photo.classList.add('drawn'); photo.src = url; }
  }
}

// ---- the list -------------------------------------------------------------------

const DOTS = 'M2.2 10A1.8 1.8 0 1 1 5.8 10A1.8 1.8 0 1 1 2.2 10ZM8.2 10A1.8 1.8 0 1 1 11.8 10A1.8 1.8 0 1 1 8.2 10ZM14.2 10A1.8 1.8 0 1 1 17.8 10A1.8 1.8 0 1 1 14.2 10Z';
const icon = (d, size) => s('svg', { viewBox: '0 0 20 20', width: size, height: size }, s('path', { d, fill: 'currentColor' }));

export class RunList {
  /** `root` gets the newest run, the bar with the filters, and the cards. */
  constructor(root) {
    Object.assign(this, { root, runs: [], cards: new Map(), kind: 'all', text: '' });
    try { this.hide = localStorage.getItem(HIDE) === '1'; } catch (e) { this.hide = false; }
    this.eye = typeof IntersectionObserver === 'function' ? new IntersectionObserver((seen) => { for (const e of seen) if (e.isIntersecting) { this.eye.unobserve(e.target); this._draw(e.target.dataset.run); } }, { rootMargin: '200px' }) : null;
    this.kinds = [['all', 'All'], ['battle', 'Battles'], ['war', 'Wars']].map(([kind, label]) => [kind, label, h('button', { type: 'button', onclick: () => { this.kind = kind; this.show(); } })]);
    this.search = h('input', { type: 'search', placeholder: 'Search a place or a leader', 'aria-label': 'Search the list', oninput: () => { this.text = this.search.value; this.show(); } });
    this.box = h('input', { type: 'checkbox', onchange: () => { this.hide = this.box.checked; try { localStorage.setItem(HIDE, this.hide ? '1' : '0'); } catch (e) { /* it is only forgotten */ } this.show(); } });
    this.box.checked = this.hide;
    const dots = h('button', { type: 'button', class: 'icon', title: 'Theme', 'aria-label': 'Theme' }, icon(DOTS, 22));
    this.menu = new Menu(document.getElementById('help'), dots);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.menu.toggle(false); });
    if (typeof window !== 'undefined') window.addEventListener('themechange', () => { for (const p of [this.heroPicture, ...[...this.cards.values()].map((c) => c.pic)]) if (p && p.ground && !p.photo) p.draw(); });
    this.bar = h('header', null, h('h1', null, 'Frontlines'), dots); this.hero = h('section', { class: 'hero' }, this.bar); this.list = h('div', { class: 'runlist' });
    clear(root).append(this.hero, h('div', { class: 'rl-body' }, h('div', { class: 'rl-bar' }, h('div', { class: 'rl-kinds', role: 'group', 'aria-label': 'Which runs' }, this.kinds.map((k) => k[2])), this.search,
      h('label', { class: 'chk', title: 'So that a run can be watched without knowing how it ends' }, this.box, ' Hide who won')), this.list));
  }

  async start() {
    try { this.set(await fetchRuns()); } finally { setInterval(() => fetchRuns().then((runs) => this.set(runs), () => { /* keep the old list */ }), POLL_MS); }
  }

  set(runs) {
    const key = JSON.stringify(runs);
    if (key === this.key) return;           // nothing new: what one is reading or has the focus on stays as it is
    this.key = key; this.runs = inOrder(runs);
    this._hero(this.runs[0]);
    this.show();
  }

  show() {
    for (const [kind, label, b] of this.kinds) {
      clear(b).append(label, h('span', null, String(this.runs.filter((r) => matches(r, kind, '')).length)));
      b.classList.toggle('on', kind === this.kind); b.setAttribute('aria-pressed', String(kind === this.kind));
    }
    const shown = this.runs.filter((r) => matches(r, this.kind, this.text));
    clear(this.list).append(...shown.map((r) => this._card(r)));
    if (!shown.length) this.list.append(h('p', { class: 'none' }, this.runs.length ? 'No run fits. Try other words, or All.' : 'No runs yet. Play one with "python -m frontlines battle" or "run", and it appears here.'));
  }

  /** The newest run, or the one being played, ready to be watched. It does not say how it ended. */
  _hero(run) {
    const key = JSON.stringify(run || null);
    if (key === this.heroKey) return;
    if (!this.heroPicture || !run || this.heroPicture.run.run_id !== run.run_id) { this.heroPicture = run ? new Picture(run, 1440, 640) : null; }
    this.heroKey = key;
    clear(this.hero);
    if (!run) { this.hero.append(this.bar); return; }
    this.heroPicture.run = run;
    const live = run.status === 'running', kind = isBattle(run) ? 'battle' : 'war', facts = factsOf(run).join(', '), who = nationsOf(run).flatMap((n, i) => [i ? ' against ' : '', h('b', { style: { '--nc': safeColor(n.color) } }, str(n.name) || str(n.id)), ` ${by(n)}`]);
    this.hero.append(h('div', { class: 'rc-pic' }, this.heroPicture.canvas, this.heroPicture.photo), this.bar, h('div', { class: 'hero-foot' },
      h('div', null, h('p', null, live ? `A ${kind} is being played now` : [`Newest ${kind}`, dateText(run.created, true)].filter(Boolean).join(', ')), h('h2', null, nameOf(run)), h('p', null, who, facts ? `. ${facts[0].toUpperCase()}${facts.slice(1)}.` : '.')),
      h('a', { class: 'watch', href: runHref(run) }, icon('M5 3L17 10L5 17Z', 24), 'Watch')));
    this.heroPicture.draw();
  }

  _card(run) {
    const key = JSON.stringify([run, this.hide]), old = this.cards.get(run.run_id);
    if (old && old.key === key) return old.node;
    const pic = old ? old.pic : new Picture(run, 480, 270), { won, text } = resultOf(run), live = run.status === 'running', sides = nationsOf(run), known = this.hide ? null : won;
    pic.run = run; pic.canvas.setAttribute('data-run', run.run_id);
    const said = this.hide && !live && run.status !== 'aborted' ? null : text;
    const node = h('a', { class: 'runcard', href: runHref(run), title: run.run_id },
      h('div', { class: 'rc-pic' }, pic.canvas, pic.photo, live ? h('span', { class: 'chip status-running' }, h('span', { class: 'live-dot' }), 'Live') : null),
      h('div', { class: 'rc-front' }, sides.filter((n) => !known || n.id === known).map((n) => h('i', { style: { '--nc': safeColor(n.color) } }))),
      h('div', { class: 'rc-text' }, h('div', { class: 'rc-title' }, h('h2', null, nameOf(run)), h('span', null, isBattle(run) ? 'Battle' : 'War')),
        sides.map((n) => h('div', { class: 'rc-side', style: { '--nc': safeColor(n.color) } }, h('b', null, str(n.name) || str(n.id)), h('span', { class: 'by' }, by(n)), known === n.id ? h('span', { class: 'won' }, 'won') : null)),
        h('p', null, h('span', null, [said, ...factsOf(run)].filter(Boolean).join(', ')), h('time', null, dateText(run.created)))));
    this.cards.set(run.run_id, { key, node, pic });
    if (!old) { if (this.eye) this.eye.observe(pic.canvas); else pic.draw(); } else if (pic.ground && !live) pic.draw();
    return node;
  }

  _draw(id) { this.cards.get(id).pic.draw(); }
}
