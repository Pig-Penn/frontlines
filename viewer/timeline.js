// The strip at the bottom of a war or a battle: its time, and in it how strong both sides were. It is what one drags to
// go somewhere. What has not been watched yet is told without saying whom it befell: grey ticks, and no lines.

import { s, clear } from './util.js';
import { showTip, hideTip } from './tip.js';

const W = 1000, H = 46, TOP = 5, FLOOR = 40;        // the drawing's own measures: it is stretched to the page's

export class Timeline {
  /** `root` holds the range input `slider`; `tell(x)` gives the lines to say about the moment under the pointer. */
  constructor(root, slider, tell) {
    Object.assign(this, { root, slider, tell, end: 1, seen: -1, at: -1 });
    this.svg = s('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    root.prepend(this.svg);
    root.addEventListener('pointermove', (e) => this._hover(e));
    root.addEventListener('pointerleave', () => { hideTip(); if (this.over) this.over.setAttribute('visibility', 'hidden'); });
  }

  x(t) { return Math.max(0, Math.min(W, t / this.end * W)); }

  /** `lines`: [{color, points: [[t, value]]}]; `ticks`: [{t, color}]; `bands`: [{from, to, color, off}]; `rules`: [t]. */
  draw({ end, lines = [], ticks = [], bands = [], rules = [] }) {
    this.end = Math.max(end, 1e-6);
    const x = (t) => this.x(t).toFixed(1), top = Math.max(1, ...lines.flatMap((l) => l.points.map((p) => p[1]))), y = (v) => (FLOOR - (FLOOR - TOP) * v / top).toFixed(1);
    const nc = (color) => ({ '--nc': color });
    this.shutter = s('rect', { x: 0, y: 0, width: 0, height: H });
    this.now = s('line', { class: 'tl-now', y1: 0, y2: H }); this.over = s('line', { class: 'tl-hover', y1: 0, y2: H, visibility: 'hidden' });
    const mark = (t, cls, style) => s('line', { class: cls, style, x1: x(t), x2: x(t), y1: H - 11, y2: H });
    clear(this.svg).append(s('defs', null, s('clipPath', { id: 'tl-seen' }, this.shutter)),
      s('g', null, rules.map((t) => s('line', { class: 'tl-rule', x1: x(t), x2: x(t), y1: 0, y2: H })), ticks.map((k) => mark(k.t, 'tl-ahead'))),
      s('g', { 'clip-path': 'url(#tl-seen)' }, s('rect', { x: 0, y: H - 12, width: W, height: 12, fill: 'var(--steel-0)' }),
        bands.map((b) => s('rect', { class: `tl-band${b.off ? ' off' : ''}`, style: nc(b.color), x: x(b.from), y: 0, width: Math.max(1, this.x(b.to) - this.x(b.from)), height: 3 })),
        lines.filter((l) => l.points.length).map((l) => {
          const d = l.points.map((p, i) => `${i ? 'L' : 'M'}${x(p[0])} ${y(p[1])}`).join('');
          return [s('path', { class: 'tl-area', style: nc(l.color), d: `${d}L${x(l.points[l.points.length - 1][0])} ${FLOOR}L${x(l.points[0][0])} ${FLOOR}Z` }), s('path', { class: 'tl-line', style: nc(l.color), d })];
        }), ticks.map((k) => mark(k.t, 'tl-tick', nc(k.color)))),
      this.over, this.now);
    const { at, seen } = this;
    this.at = this.seen = -1;
    this.move(Math.max(0, at), Math.max(0, seen));
  }

  /** Where one is, and how far one has come at the most. */
  move(t, seen = t) {
    if (!this.now) return;
    if (t !== this.at) { this.at = t; const x = this.x(t).toFixed(1); this.now.setAttribute('x1', x); this.now.setAttribute('x2', x); }
    if (seen !== this.seen) { this.seen = seen; this.shutter.setAttribute('width', (this.x(seen) + 1).toFixed(1)); }
  }

  _hover(e) {
    if (e.pointerType === 'touch' || !this.over) return;
    const box = this.root.getBoundingClientRect(), k = Math.max(0, Math.min(1, (e.clientX - box.left) / Math.max(1, box.width))), x = (k * W).toFixed(1);
    this.over.setAttribute('x1', x); this.over.setAttribute('x2', x); this.over.setAttribute('visibility', 'visible');
    showTip(e.clientX, box.top, this.tell(k * this.end));
  }
}
