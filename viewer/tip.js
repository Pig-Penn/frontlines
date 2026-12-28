// One small label that says what is under the pointer. Text only.

import { h, clear, clamp } from './util.js';

let box = null;

/** Show it at a place of the window, above it if there is room: the first line stands out. */
export function showTip(x, y, lines, below = 14) {
  const said = lines.filter(Boolean);
  if (!said.length) { hideTip(); return; }
  if (!box) { box = h('div', { class: 'tip', role: 'status' }); document.body.appendChild(box); }
  clear(box).append(...said.map((line, i) => h(i ? 'span' : 'b', null, line)));
  box.hidden = false;
  const { width, height } = box.getBoundingClientRect(), W = window.innerWidth;
  const left = clamp(x - width / 2, 6, Math.max(6, W - width - 6)), top = y - height - 10 > 0 ? y - height - 10 : y + below;
  box.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
}

export function hideTip() { if (box) box.hidden = true; }

/** Say `lines()` while the pointer is on an element or it has the keyboard's focus. */
export function tipFor(node, lines) {
  const show = () => { const r = node.getBoundingClientRect(); showTip(r.left + r.width / 2, r.top, lines(), r.height + 8); };
  node.addEventListener('pointerenter', (e) => { if (e.pointerType !== 'touch') show(); });
  node.addEventListener('focus', () => { if (node.matches(':focus-visible')) show(); });
  for (const gone of ['pointerleave', 'blur', 'click']) node.addEventListener(gone, hideTip);
}
