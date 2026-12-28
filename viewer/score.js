// The score at the top of a war or a battle: both sides with a bar each that drains towards the middle, and between them
// what the time is and what is at stake.

import { h, clear } from './util.js';

const put = (node, text) => { if (node.textContent !== text) node.textContent = text; };

export class Score {
  /** `sides`: two of {name, by, color, title, onclick}. */
  constructor(root, sides) {
    this.sides = sides.map((side, i) => {
      const num = h('span', { class: 'sc-num' }), was = h('i', { class: 'was' }), now = h('i'), bar = h('span', { class: 'sc-bar' }, was, now);
      const node = h('button', { type: 'button', class: `sc-side ${i ? 'b' : 'a'}`, title: side.title || null, style: { '--nc': side.color }, onclick: side.onclick },
        h('span', { class: 'sc-name' }, i ? [h('small', null, side.by), side.name] : [side.name, h('small', null, side.by)]), num, bar);
      return { node, num, was, now, bar };
    });
    this.main = h('b'); this.sub = h('span');
    clear(root).append(this.sides[0].node, h('div', { class: 'sc-mid' }, this.main, this.sub), this.sides[1].node);
  }

  /** `share` is how much of the bar is left, 0 to 1, or null for what is not known. */
  side(i, text, share) {
    const side = this.sides[i], width = share === null ? '' : `${(Math.max(0, Math.min(1, share)) * 100).toFixed(1)}%`;
    put(side.num, text);
    if (width === side.width) return;
    side.width = width;
    side.bar.classList.toggle('unknown', share === null);
    side.now.style.width = side.was.style.width = width || '0%';
  }

  middle(main, sub) { put(this.main, main); put(this.sub, sub); }
}
