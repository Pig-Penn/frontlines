// The list of runs: a card for each, with a small picture of its ground, who met whom and how it ended. Names and
// messages in a run are written by models, so everything goes in as text.

import { h, clear, plural, safeColor } from './util.js';
import { fetchRuns, runFile } from './data.js';
import { thinkSetting } from './panels.js';

const POLL_MS = 5000, W = 320, H = 150, HIDE = 'frontlines.hide-results';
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
  const all = [run.run_id, titleOf(run.run_id), isBattle(run) ? 'battle' : 'war', ...factsOf(run), ...nationsOf(run).flatMap((n) => [str(n.name), leaderText(n.leader)])].join(' ').toLowerCase();
  return text.toLowerCase().split(/\s+/).every((word) => all.includes(word));
}

/** Games being played come first; the server's order, newest first, does the rest. */
export const inOrder = (runs) => [...runs.filter((r) => r.status === 'running'), ...runs.filter((r) => r.status !== 'running')];

function dateText(iso) {
  const d = new Date(str(iso));
  if (Number.isNaN(d.getTime())) return '';
  const old = d.getFullYear() !== new Date().getFullYear();
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'long', ...(old ? { year: 'numeric' } : { hour: '2-digit', minute: '2-digit' }) });
}

// ---- the small pictures -------------------------------------------------------

/** A battlefield from above: its relief, woods, houses, hill, and where both sides begin. */
function drawArena(g, arena, colors) {
  const { heights, n, size } = arena, k = W / size, hill = arena.hill, mid = Math.min(size - H / k / 2, Math.max(H / k / 2, hill.y)), top = mid + H / k / 2;
  const px = (x) => x * k, py = (y) => (top - y) * k, img = g.createImageData(W, H), sea = arena.sea ? arena.sea.level : -Infinity;
  const at = (i, j) => heights[Math.min(n - 1, Math.max(0, j))][Math.min(n - 1, Math.max(0, i))], cell = size / (n - 1);
  const height = (x, y) => {
    const u = x / cell, v = y / cell, i = Math.floor(u), j = Math.floor(v), p = u - i, q = v - j;
    return (at(i, j) * (1 - p) + at(i + 1, j) * p) * (1 - q) + (at(i, j + 1) * (1 - p) + at(i + 1, j + 1) * p) * q;
  };
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const X = x / k, Y = top - y / k, up = height(X, Y), o = (y * W + x) * 4;
    const lit = Math.max(-1, Math.min(1, (height(X + 6, Y) - height(X - 6, Y)) * -0.35 + (height(X, Y + 6) - height(X, Y - 6)) * -0.35)), light = 1 + lit * 0.45 + Math.min(0.25, up * 0.008);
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

/** A war's map as it was before the first turn. */
function drawMap(g, map, colors) {
  const w = Number(map.width) || 1000, tall = Number(map.height) || 700, k = Math.min(W / w, H / tall) * 1.12, x0 = (W - w * k) / 2, y0 = (H - tall * k) / 2;
  g.fillStyle = map.sea ? '#a9c4cc' : '#d8c9a3'; g.fillRect(0, 0, W, H);
  g.lineJoin = 'round';
  const path = (points) => { g.beginPath(); points.forEach(([x, y], i) => g[i ? 'lineTo' : 'moveTo'](x0 + x * k, y0 + y * k)); };
  for (const r of map.regions || []) {
    if (!Array.isArray(r.polygon)) continue;
    path(r.polygon); g.closePath();
    g.fillStyle = '#e6dbbb'; g.fill();
    g.globalAlpha = 0.62; g.fillStyle = colors[r.owner] || '#b9ad8c'; g.fill(); g.globalAlpha = 1;
    g.strokeStyle = '#2a2118'; g.lineWidth = 0.8; g.stroke();
  }
  for (const river of map.rivers || []) if (river && Array.isArray(river.path)) { path(river.path); g.strokeStyle = '#2a6d96'; g.lineWidth = 1.6; g.stroke(); }
}

// ---- the list -------------------------------------------------------------------

export class RunList {
  /** `root` gets the bar with the filters and the cards. */
  constructor(root) {
    Object.assign(this, { root, runs: [], cards: new Map(), kind: 'all', text: '' });
    try { this.hide = localStorage.getItem(HIDE) === '1'; } catch (e) { this.hide = false; }
    this.eye = typeof IntersectionObserver === 'function' ? new IntersectionObserver((seen) => { for (const e of seen) if (e.isIntersecting) { this.eye.unobserve(e.target); this._draw(e.target.dataset.run); } }, { rootMargin: '200px' }) : null;
    this.kinds = [['all', 'All'], ['battle', 'Battles'], ['war', 'Wars']].map(([kind, label]) => {
      const b = h('button', { type: 'button', onclick: () => { this.kind = kind; this.show(); } }, label);
      return [kind, label, b];
    });
    this.search = h('input', { type: 'search', placeholder: 'Search by name or leader', 'aria-label': 'Search the list', oninput: () => { this.text = this.search.value; this.show(); } });
    this.box = h('input', { type: 'checkbox', onchange: () => { this.hide = this.box.checked; try { localStorage.setItem(HIDE, this.hide ? '1' : '0'); } catch (e) { /* it is only forgotten */ } this.show(); } });
    this.box.checked = this.hide;
    this.list = h('div', { class: 'runlist' });
    clear(root).append(h('div', { class: 'rl-bar' }, h('span', { class: 'seg', role: 'group', 'aria-label': 'Which runs' }, this.kinds.map((k) => k[2])), this.search,
      h('label', { class: 'chk', title: 'So that a run can be watched without knowing how it ends' }, this.box, ' Hide results')), this.list);
  }

  async start() {
    try { this.set(await fetchRuns()); } finally { setInterval(() => fetchRuns().then((runs) => this.set(runs), () => { /* keep the old list */ }), POLL_MS); }
  }

  set(runs) {
    const key = JSON.stringify(runs);
    if (key === this.key) return;           // nothing new: what one is reading or has the focus on stays as it is
    this.key = key; this.runs = inOrder(runs);
    this.show();
  }

  show() {
    this.root.classList.toggle('hide-results', this.hide);
    for (const [kind, label, b] of this.kinds) {
      b.textContent = `${label} ${this.runs.filter((r) => matches(r, kind, '')).length}`;
      b.classList.toggle('on', kind === this.kind); b.setAttribute('aria-pressed', String(kind === this.kind));
    }
    const shown = this.runs.filter((r) => matches(r, this.kind, this.text));
    clear(this.list).append(...shown.map((r) => this._card(r)));
    if (!shown.length) this.list.append(h('p', { class: 'none' }, this.runs.length ? 'No run fits. Try other words, or All.' : 'No runs yet. Play one with "python -m frontlines battle" or "run", and it appears here.'));
  }

  _card(run) {
    const key = JSON.stringify([run, this.hide]), old = this.cards.get(run.run_id);
    if (old && old.key === key) return old.node;
    const pic = old ? old.pic : h('canvas', { width: W, height: H, 'data-run': run.run_id, 'aria-hidden': 'true' }), { won, text } = resultOf(run), live = run.status === 'running';
    const said = this.hide && !live && run.status !== 'aborted' ? null : text;
    const node = h('a', { class: 'runcard', href: runHref(run) },
      h('div', { class: 'rc-pic' }, pic, h('span', { class: 'rc-kind' }, isBattle(run) ? 'Battle' : 'War'), live ? h('span', { class: 'chip status-running' }, h('span', { class: 'live-dot' }), 'Live') : null),
      h('div', { class: 'rc-text' }, h('h2', null, titleOf(run.run_id)),
        nationsOf(run).map((n) => h('div', { class: 'rc-side', style: { '--nc': safeColor(n.color) } }, h('span', { class: 'sw' }), h('b', null, str(n.name) || str(n.id)), h('span', { class: 'by' }, leaderText(n.leader).replace(/^local model /, '')),
          !this.hide && won === n.id ? h('span', { class: 'won' }, 'won') : null)),
        h('p', null, h('span', null, [said, ...factsOf(run)].filter(Boolean).join(', ')), h('time', null, dateText(run.created)))));
    this.cards.set(run.run_id, { key, node, pic, run });
    if (!old) { if (this.eye) this.eye.observe(pic); else this._draw(run.run_id); }
    return node;
  }

  /** The picture of a run, once its card is near: a run whose ground cannot be read keeps a plain one. */
  async _draw(id) {
    const { run, pic } = this.cards.get(id), battle = isBattle(run), colors = Object.fromEntries(nationsOf(run).map((n) => [n.id, safeColor(n.color)]));
    try {
      const ground = await runFile(id, battle ? 'arena.json' : 'map.json'), g = pic.getContext('2d');
      if (battle) drawArena(g, ground, colors); else drawMap(g, ground, colors);
      pic.classList.add('drawn');
    } catch (e) { /* no picture */ }
  }
}
