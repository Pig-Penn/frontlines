// Small DOM helpers. All dynamic text goes through text nodes / setAttribute,
// never innerHTML, because names and commentary are free text from AI models.

export const SVGNS = 'http://www.w3.org/2000/svg';

function applyAttrs(node, attrs, isSvg) {
  if (!attrs) return;
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'text') node.textContent = String(v);
    else if (k === 'class') node.setAttribute('class', v);
    else if (k === 'style' && typeof v === 'object') {
      for (const [p, val] of Object.entries(v)) {
        if (p.startsWith('--')) node.style.setProperty(p, String(val)); else node.style[p] = val;
      }
    }
    else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2), v);
    else if (isSvg && typeof v === 'string' && v.startsWith('var(--')) node.style.setProperty(k, v);       // an attribute cannot hold one of the theme's colours
    else node.setAttribute(k, v === true ? '' : String(v));
  }
}

function append(node, kids) {
  for (const k of kids) {
    if (k === null || k === undefined || k === false) continue;
    if (Array.isArray(k)) append(node, k);
    else if (k instanceof Node) node.appendChild(k);
    else node.appendChild(document.createTextNode(String(k)));
  }
}

/** HTML element builder: h('div', {class:'x'}, 'text', child, ...) */
export function h(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  applyAttrs(node, attrs, false);
  append(node, kids);
  return node;
}

/** SVG element builder, same shape as h(). */
export function s(tag, attrs, ...kids) {
  const node = document.createElementNS(SVGNS, tag);
  applyAttrs(node, attrs, true);
  append(node, kids);
  return node;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
  return node;
}

export function plural(n, word, pluralWord) {
  return `${n} ${n === 1 ? word : (pluralWord || word + 's')}`;
}

export function num(n, digits = 1) {
  if (typeof n !== 'number' || !isFinite(n)) return '-';
  return n.toFixed(digits);
}

export function int(n) {
  if (typeof n !== 'number' || !isFinite(n)) return '-';
  return Math.round(n).toLocaleString('en-US');
}

export function money(n) {
  if (typeof n !== 'number' || !isFinite(n)) return '-';
  const digits = n !== 0 && Math.abs(n) < 0.1 ? 4 : 2;
  return '$' + n.toFixed(digits);
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
  'August', 'September', 'October', 'November', 'December'];

export function dateLabel(d) {
  const m = /^(\d{4})-(\d{2})$/.exec(String(d || ''));
  if (!m) return d ? String(d) : '';
  return `${MONTHS[(+m[2] - 1 + 12) % 12] || m[2]} ${m[1]}`;
}

export function titleCase(str) {
  const t = String(str ?? '');
  return t.charAt(0).toUpperCase() + t.slice(1);
}

export function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v));
}

export function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

/** Perceived luminance 0..1 of a #rrggbb colour (0.5 if unparseable). */
export function luminance(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
  if (!m) return 0.5;
  const n = parseInt(m[1], 16);
  return (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
}

/** Only allow plain css colours into style/attribute values. */
export function safeColor(c, fallback = '#777777') {
  return /^#[0-9a-f]{3,8}$/i.test(String(c || '')) ? c : fallback;
}

/** Who leads in few words, from what `leaderText` says: "Claude Haiku 5.5", "gemma4:12b", "scripted hunter". */
export const shortLeader = (text) => text.replace(/^local model /, '').replace(/^claude(?:-code)? claude-([a-z])([a-z]*)-(\d+)-(\d{1,2})(?!\d)/, (_, a, rest, x, y) => `Claude ${a.toUpperCase()}${rest} ${x}.${y}`);
