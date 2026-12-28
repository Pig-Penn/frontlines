// The score at the top of a war or a battle. Over the whole window lies the front: one side's colour from the left, the
// other's from the right, and where they meet is how it stands. Under it both sides with their figure, and the time between.

import { h, clear } from './util.js';

const put = (node, text) => { if (node.textContent !== text) node.textContent = text; };

export class Score {
  /** `sides`: two of {name, by, color, title, onclick}. */
  constructor(root, sides) {
    this.values = [null, null];
    this.line = h('div', { class: 'sc-front unknown', role: 'img', style: { '--a': sides[0].color, '--b': sides[1].color } }, this.left = h('i', { style: { width: '50%' } }));
    this.sides = sides.map((side, i) => {
      const num = h('b', { class: 'sc-num' }), what = h('span', { class: 'sc-what' });
      const node = h('button', { type: 'button', class: `sc-side ${i ? 'b' : 'a'}`, title: [side.by, side.title].filter(Boolean).join('. ') || null, style: { '--nc': side.color }, onclick: side.onclick },
        h('b', { class: 'sc-name' }, side.name), num, what);
      return { node, num, what, name: side.name };
    });
    this.main = h('b'); this.sub = h('span');
    clear(root).append(this.line, this.sides[0].node, h('div', { class: 'sc-mid' }, this.main, this.sub), this.sides[1].node);
  }

  /** The figure of a side, what it counts, and its worth for the front: null if that is not known. */
  side(i, num, what, value) {
    put(this.sides[i].num, num); put(this.sides[i].what, what);
    if (value === this.values[i]) return;
    this.values[i] = value;
    const [a, b] = this.values, known = a !== null && b !== null && a + b > 0;
    this.line.classList.toggle('unknown', !known);
    this.left.style.width = known ? `${(a / (a + b) * 100).toFixed(2)}%` : '50%';
    this.line.setAttribute('aria-label', known ? this.sides.map((x) => `${x.name} ${x.num.textContent}`).join(', ') : 'How it stands is not known');
  }

  middle(main, sub) { put(this.main, main); put(this.sub, sub); }
}
