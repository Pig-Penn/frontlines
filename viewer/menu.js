// The menu behind the three dots at the top right of every page: the theme, what else a page puts there, and its keys.

import { h, clear } from './util.js';
import { themePicker } from './theme.js';

export class Menu {
  /** `extra` are the page's own buttons; `keys` is [[what it does, the keys]]. */
  constructor(root, button, { extra = [], keys = [] } = {}) {
    Object.assign(this, { root, button });
    this.where = h('p', { class: 'where' });
    clear(root).append(h('header', null, h('h2', null, 'Theme'), h('button', { type: 'button', class: 'x', title: 'Close', 'aria-label': 'Close', onclick: () => this.toggle(false) }, '×')), themePicker(),
      ...(extra.length ? [h('h2', null, 'Show'), h('div', { class: 'show' }, extra)] : []),
      ...(keys.length ? [h('h2', null, 'Keys and mouse'), h('dl', null, keys.map(([what, key]) => h('div', null, h('dt', null, key), h('dd', null, what))))] : []), this.where);
    button.addEventListener('click', () => { this.toggle(); button.blur(); });
    document.addEventListener('pointerdown', (e) => { if (this.open && !root.contains(e.target) && !button.contains(e.target)) this.toggle(false); });
    this.toggle(false);
  }

  get open() { return !this.root.hidden; }
  toggle(on = !this.open) { this.root.hidden = !on; this.button.setAttribute('aria-expanded', String(on)); }
}
