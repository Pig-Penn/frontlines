// node war_viewer_check.mjs VIEWER RUN: the page of the war viewer (viewer/viewer.js) with the run in tests/fixtures,
// on a page made of plain objects.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { page } from './viewer_dom.mjs';

const [viewer, run] = process.argv.slice(2), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const document = page(), $ = (id) => document.getElementById(id);
Object.assign(globalThis, {
  window: { addEventListener() {}, dispatchEvent() {} }, location: { search: '?run=war', pathname: '/', hash: '' }, history: { replaceState() {} },
  requestAnimationFrame: (fn) => setTimeout(fn, 1), SVGElement: class {},
  fetch: async (url) => {
    const body = url === '/api/runs' ? [{ run_id: 'war', mode: 'war' }] : JSON.parse(readFileSync(join(run, url.replace('/runs/war/', '')), 'utf8'));
    // As under fog of war (contracts 7), and each side has a general who is told something (17.7).
    if (url.endsWith('turn_0003.json')) {
      for (const nation of ['ardenia', 'valmark']) {
        body.beliefs[nation] = { visible: [], recon: [], enemy_units: [] };
        body.record.events.push({ type: 'directive_set', nation, general: 'g1', directive: `for ${nation} alone` });
      }
    }
    return { ok: true, json: async () => body };
  },
});
$('maps').appendChild($('mapframe'));          // as in index.html
$('speed').value = '4';
await import(pathToFileURL(join(viewer, 'viewer.js')).href);
for (let i = 0; i < 200 && !(globalThis.window.frontlines?.view); i++) await sleep(10);
const game = window.frontlines;
assert.ok(game && game.view, $('error').textContent || 'no war on the page');

// The log leaves out what the other side tells its generals as soon as one side's view is chosen, not a turn later.
await game.goto(3);
const says = () => ['ardenia', 'valmark'].filter((n) => $('log').textContent.includes(`for ${n} alone`));
assert.deepEqual(says(), ['ardenia', 'valmark']);
game.chooseView('ardenia'); assert.deepEqual(says(), ['ardenia']);
game.chooseView('valmark'); assert.deepEqual(says(), ['valmark']);
game.toggleSide(); assert.deepEqual(says(), ['ardenia', 'valmark'], 'side by side with the truth');
game.chooseView('truth'); assert.deepEqual(says(), ['ardenia', 'valmark']);

// Through one side's eyes the enemy's strength is what that side knows of it: the strip has no share for it, and the front at the top says nothing.
const areas = () => $('track').querySelectorAll('.tl-area').length, dark = () => $('score').querySelector('.sc-front').classList.contains('unknown'), strengths = () => $('score').querySelectorAll('.sc-num').map((e) => e.textContent);
await sleep(20); assert.equal(areas(), 2); assert.ok(strengths().every((x) => /^[1-9]\d*$/.test(x)) && !dark(), strengths().join());
game.chooseView('ardenia'); await sleep(20);
assert.equal(areas(), 1); assert.match(strengths()[0], /^[1-9]/); assert.equal(strengths()[1], 'about 0'); assert.ok(dark());
// What is ahead stays untold: a turn one has not been to is only a number, and the end is told at the end.
assert.deepEqual(game.stripText(5), ['Turn 5']); assert.ok(game.stripText(2).length > 2);
assert.ok(!$('chips').textContent.includes('won') && !$('outcome').textContent);
game.chooseView('truth');

// What a panel folds out opens in both, one thing at a time, and shuts again.
const folded = () => ['np-0', 'np-1'].map((id) => $(id).querySelectorAll('.fold-body').length), press = (key) => $('np-0').querySelector(`[data-tab="${key}"]`).click();
assert.deepEqual(folded(), [0, 0]); press('economy'); assert.deepEqual(folded(), [1, 1]); press('costs'); assert.deepEqual(folded(), [1, 1]); press('costs'); assert.deepEqual(folded(), [0, 0]);
// The menu: shut at first, with the themes and where the run is saved; the choice holds for the whole page.
assert.ok($('help').hidden && $('help').textContent.includes('saved as war')); $('b-help').click(); assert.ok(!$('help').hidden);
const themes = $('help').querySelectorAll('.theme'); assert.deepEqual(themes.map((b) => b.textContent), ['Catppuccin', 'One Dark', 'Nord', 'Kanagawa']);
themes[2].click(); assert.equal(document.documentElement.dataset.theme, 'nord'); assert.deepEqual(themes.map((b) => b.getAttribute('aria-pressed')), ['false', 'false', 'true', 'false']);

// Pause and play again before the next turn: one playback goes on, and every turn is shown to its end.
await game.goto(0);
const shown = [], show = game.showTurn.bind(game);
game.showTurn = async (n, reveal) => { const done = await show(n, reveal); shown.push([n, done]); return done; };
game.play();
while (!shown.length) await sleep(5);
game.pause(); game.play();
while (game.playing) await sleep(20);
assert.deepEqual(shown, [1, 2, 3, 4, 5].map((n) => [n, true]));
assert.ok($('outcome').textContent.includes('Valmark'), 'the end of the war is told');
console.log('ok');
process.exit(0);          // the page would go on looking for turns
