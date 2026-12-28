// The strip at the bottom of a war or a battle: its time, and in it the front of the score laid out along that time, one side
// below and the other above. It is what one drags to go somewhere. What has not been watched yet is told without saying whom
// it befell: grey ticks, and no front.

import { s, clear } from './util.js';
import { showTip, hideTip } from './tip.js';

const W = 1000, H = 46, BAND = 6;        // the drawing's own measures: it is stretched to the page's

/** What a line of points [[t, value]] says at t: just before it, and from it on. */
function around(points, t) {
  const at = (i) => points[Math.max(0, Math.min(points.length - 1, i))], between = (p, q) => (q[0] > p[0] ? p[1] + (q[1] - p[1]) * (t - p[0]) / (q[0] - p[0]) : p[1]);
  const first = points.findIndex((p) => p[0] >= t), last = points.findLastIndex((p) => p[0] <= t);
  return [first < 0 ? at(points.length)[1] : points[first][0] === t ? points[first][1] : between(at(first - 1), at(first)),
    last < 0 ? at(0)[1] : points[last][0] === t ? points[last][1] : between(at(last), at(last + 1))];
}

/** The first side's share of both, 0 to 1, along the time: [[t, share]], twice at a moment where it jumps. */
export function shares(a, b) {
  const out = [], share = (p, q) => (p + q > 0 ? p / (p + q) : 0.5);
  for (const t of [...new Set([...a, ...b].map((p) => p[0]))].sort((p, q) => p - q)) {
    const [a0, a1] = around(a, t), [b0, b1] = around(b, t), was = share(a0, b0), now = share(a1, b1);
    out.push([t, was]);
    if (now !== was) out.push([t, now]);
  }
  return out;
}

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

  /** `lines`: [{color, points: [[t, value]]}], the front if there are two, else what is known of one side alone;
   * `ticks`: [{t, upper}], at the upper edge for the second side; `bands`: [{from, to, color, off}]; `rules`: [t]. */
  draw({ end, lines = [], ticks = [], bands = [], rules = [] }) {
    this.end = Math.max(end, 1e-6);
    const x = (t) => this.x(t).toFixed(1), floor = bands.length ? H - BAND : H, nc = (color) => ({ '--nc': color });
    this.shutter = s('rect', { x: 0, y: 0, width: 0, height: H });
    this.now = s('line', { class: 'tl-now', y1: 0, y2: H }); this.over = s('line', { class: 'tl-hover', y1: 0, y2: H, visibility: 'hidden' });
    const known = lines.filter((l) => l.points.length), both = known.length === 2, top = Math.max(1, ...known.flatMap((l) => l.points.map((p) => p[1]))) * 1.15;
    const course = both ? shares(known[0].points, known[1].points) : known.length ? known[0].points.map(([t, v]) => [t, v / top]) : [];
    const d = course.map(([t, v], i) => `${i ? 'L' : 'M'}${x(t)} ${((1 - v) * floor).toFixed(1)}`).join(''), ends = course.length ? [x(course[course.length - 1][0]), x(course[0][0])] : [];
    const area = (line, edge) => s('path', { class: 'tl-area', style: nc(line.color), d: `${d}L${ends[0]} ${edge}L${ends[1]} ${edge}Z` });
    const mark = (t, cls, y) => s('line', { class: cls, x1: x(t), x2: x(t), y1: y, y2: y + 9 });
    clear(this.svg).append(s('defs', null, s('clipPath', { id: 'tl-seen' }, this.shutter)),
      s('g', null, rules.map((t) => s('line', { class: 'tl-rule', x1: x(t), x2: x(t), y1: 0, y2: H })), ticks.map((k) => mark(k.t, 'tl-ahead', floor - 9))),
      s('g', { 'clip-path': 'url(#tl-seen)' }, s('rect', { class: 'tl-ground', x: 0, y: 0, width: W, height: H }),
        course.length ? [both ? area(known[1], 0) : null, area(known[0], floor), s('path', { class: 'tl-line', d })] : null,
        bands.length ? s('rect', { class: 'tl-ground', x: 0, y: floor, width: W, height: BAND }) : null,
        bands.map((b) => s('rect', { class: `tl-band${b.off ? ' off' : ''}`, style: nc(b.color), x: x(b.from), y: H - 4, width: Math.max(1, this.x(b.to) - this.x(b.from)), height: 4 })),
        ticks.map((k) => mark(k.t, 'tl-tick', k.upper ? 0 : floor - 9))),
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
