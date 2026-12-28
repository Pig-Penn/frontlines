// Which theme the pages wear. What a theme is, themes.css says; the choice is kept in the browser. Every page puts it on in
// its head, before anything is drawn. `themechange` on the window tells whoever paints with the colours itself.

import { h } from './util.js';

const KEY = 'frontlines.theme';

/** [id, name, three of its colours for the picker]. The first is what one gets without choosing. */
export const THEMES = [
  ['catppuccin', 'Catppuccin', ['#1e1e2e', '#cdd6f4', '#cba6f7']],
  ['onedark', 'One Dark', ['#282c34', '#d7dae0', '#e5c07b']],
  ['nord', 'Nord', ['#2e3440', '#eceff4', '#88c0d0']],
  ['kanagawa', 'Kanagawa', ['#1f1f28', '#dcd7ba', '#e6c384']],
];

const known = (id) => (THEMES.some((t) => t[0] === id) ? id : THEMES[0][0]);

export function theme() {
  try { return known(localStorage.getItem(KEY)); } catch (e) { return known(document.documentElement?.dataset.theme); }
}

export function setTheme(id) {
  document.documentElement.dataset.theme = known(id);
  try { localStorage.setItem(KEY, known(id)); } catch (e) { /* it is only forgotten */ }
  window.dispatchEvent(new Event('themechange'));
}

/** The buttons to choose one with. */
export function themePicker() {
  const buttons = THEMES.map(([id, name, colors]) => h('button', { type: 'button', class: 'theme', onclick: () => { setTheme(id); mark(); } },
    h('span', { class: 'swatch', 'aria-hidden': 'true' }, colors.map((c) => h('i', { style: { background: c } }))), name));
  const mark = () => { const now = theme(); buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(THEMES[i][0] === now))); };
  mark();
  return h('div', { class: 'themes', role: 'group', 'aria-label': 'Theme' }, buttons);
}
