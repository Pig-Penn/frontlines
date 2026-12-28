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
  window: { addEventListener() {} }, location: { search: '?run=war', pathname: '/', hash: '' }, history: { replaceState() {} },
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

// Through one side's eyes the enemy's strength is what that side knows of it, and the strip has no line for it.
const lines = () => $('track').querySelectorAll('.tl-line').length, strengths = () => $('score').querySelectorAll('.sc-num').map((e) => e.textContent);
await sleep(20); assert.equal(lines(), 2); assert.ok(strengths().every((x) => /^strength \d/.test(x)), strengths().join());
game.chooseView('ardenia'); await sleep(20);
assert.equal(lines(), 1); assert.match(strengths()[0], /^strength \d/); assert.match(strengths()[1], /^about 0,/);
// What is ahead stays untold: a turn one has not been to is only a number, and the end is told at the end.
assert.deepEqual(game.stripText(5), ['Turn 5']); assert.ok(game.stripText(2).length > 2);
assert.ok(!$('chips').textContent.includes('won') && !$('outcome').textContent);
game.chooseView('truth');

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
