// What has happened: the newest news at the edge of the field, and all of it in a list. A click goes there.

import { h, clear } from '../util.js';
import { story } from './panels.js';
import { clock, lastAt } from './replay.js';

const LINES = 5, FRESH = 40, FRESH_MINOR = 12, ALL = 400;       // seconds that news stays, and how many the list holds

/** The news to show at t, oldest first: what cost somebody a unit before all else, then what there is room for. */
export function headlines(news, t, lines = LINES) {
  const main = news.filter((n) => !n.minor && t - n.t < FRESH).slice(0, lines);
  const rest = news.filter((n) => n.minor && t - n.t < FRESH_MINOR).slice(0, lines - main.length);
  return [...main, ...rest].sort((p, q) => p.t - q.t);
}

export class Feed {
  constructor(list, drawer, replay, colors, watch) {
    Object.assign(this, { list, drawer, replay, colors, watch, key: '', allKey: '', minor: false });
    this.all = h('ol', { class: 'lg-list' });
    const more = h('input', { type: 'checkbox', onchange: (e) => { this.minor = e.target.checked; this.allKey = ''; this.update(this.t, this.view); } });
    clear(drawer).append(h('header', null, h('h2', null, 'What has happened'), h('label', { class: 'chk' }, more, ' Small things too'),
      h('button', { type: 'button', class: 'x', title: 'Close (L)', 'aria-label': 'Close', onclick: () => { drawer.hidden = true; } }, '×')), this.all);
  }

  _line(n) {
    return h('li', { class: n.minor ? 'minor' : null }, h('button', { type: 'button', title: 'Watch this', onclick: () => this.watch(n) }, h('time', null, clock(n.t)), this._told(n.text)));
  }

  /** The words, with every unit and side in its colour. */
  _told(text) {
    const { sides } = this.replay, side = (word) => ['a', 'b'].find((k) => word === sides[k].name) || (/^[ab]\d+$/.test(word) && this.replay.who(word) ? word[0] : null);
    return text.split(/(\s+|[,.:;()]+)/).map((word) => { const k = side(word); return k ? h('span', { class: 'who', style: { '--nc': this.colors[k] } }, word) : word; });
  }

  update(t, view) {
    Object.assign(this, { t, view });
    const { replay } = this, now = `${lastAt(replay.events, t)} ${Math.floor(t)} ${view}`;
    if (now === this.now && (this.drawer.hidden || this.allKey)) return;
    this.now = now;
    const news = headlines(story(replay, t, 40, view), t), key = news.map((n) => n.t + n.text).join('|');
    if (key !== this.key) { this.key = key; clear(this.list).append(...news.map((n) => this._line(n))); }
    if (this.drawer.hidden) return;
    const all = story(replay, t, ALL, view).filter((n) => this.minor || !n.minor), allKey = `${all.length} ${all.length ? all[0].t + all[0].text : ''} ${view} ${this.minor}`;
    if (allKey === this.allKey) return;
    this.allKey = allKey;
    clear(this.all).append(...(all.length ? all.map((n) => this._line(n)) : [h('li', { class: 'none' }, 'Nothing yet.')]));
  }
}
