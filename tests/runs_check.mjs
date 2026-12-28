// node runs_check.mjs VIEWER: the list of runs (viewer/runs.js), on a page made of plain objects.

import assert from 'node:assert/strict';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Element, page } from './viewer_dom.mjs';

page();
const { RunList, factsOf, inOrder, matches, nameOf, resultOf, runHref, titleOf } = await import(pathToFileURL(join(process.argv[2], 'runs.js')).href);
const { shortLeader } = await import(pathToFileURL(join(process.argv[2], 'util.js')).href);
globalThis.fetch = async () => ({ ok: false, status: 404, json: async () => ({}) });          // no pictures here
const side = (id, name, leader) => ({ id, name, color: '#b5483a', leader });
const battle = { run_id: 'hill-at-dawn', mode: 'battle', status: 'finished', latest_turn: 12, max_turns: 24, created: '2026-12-27T22:43:02Z', settings: { companies: 4, planes: true, field: 'coast' },
  nations: [side('a', 'Red', { kind: 'ollama', model: 'gemma4:12b' }), side('b', 'Blue', { kind: 'scripted', strategy: 'hunter+raider' })], outcome: { winner: 'b' } };
const war = { run_id: 'old_war', mode: 'war', status: 'running', latest_turn: 1, created: '', nations: [side('ardenia', '<b>Ardenia</b>', null), null, 7], outcome: null };        // as an old run may be

assert.equal(titleOf('hill-at-dawn'), 'Hill at dawn');
// A battle is called by its place, if the server knows it, and a war by the run's own name; a battle is found by both.
assert.equal(nameOf(battle), 'Hill at dawn'); assert.equal(nameOf({ ...battle, place: 'Fenn Down' }), 'Fenn Down'); assert.equal(nameOf(war), 'Old war');
assert.ok(matches({ ...battle, place: 'Fenn Down' }, 'all', 'fenn hill'));
assert.equal(shortLeader('claude-code claude-haiku-5-5 (effort low)'), 'Claude Haiku 5.5 (effort low)'); assert.equal(shortLeader('local model gemma4:12b'), 'gemma4:12b'); assert.equal(shortLeader('scripted hunter'), 'scripted hunter');
assert.equal(runHref(battle), 'battle/index.html?run=hill-at-dawn'); assert.equal(runHref(war), '?run=old_war');
assert.deepEqual(factsOf(battle), ['4 companies a side', 'on a coast', 'with planes', '12 rounds']);
assert.deepEqual(factsOf(war), ['1 turn']);
assert.deepEqual(factsOf({ ...war, settings: { start_date: '1918-01', navy: true, command: true } }), ['from 1918', 'at sea too', 'with generals', '1 turn']);
assert.equal(resultOf(battle).won, 'b'); assert.equal(resultOf(war).text, 'Being played now');
assert.equal(resultOf({ status: 'finished', outcome: { winner: null } }).text, 'A draw'); assert.equal(resultOf({ status: 'aborted' }).text, 'Broken off');
assert.deepEqual(inOrder([battle, war]).map((r) => r.run_id), ['old_war', 'hill-at-dawn']);
assert.ok(matches(battle, 'battle', 'Gemma coast') && matches(war, 'all', '') && !matches(battle, 'war', '') && !matches(battle, 'all', 'gemma tundra'));

const root = new Element('main'), list = new RunList(root), cards = () => root.querySelectorAll('a.runcard'), won = () => root.querySelectorAll('.won').length;
list.set([battle, war]);
assert.deepEqual(cards().map((c) => c.getAttribute('href')), ['?run=old_war', 'battle/index.html?run=hill-at-dawn']);
assert.ok(root.textContent.includes('<b>Ardenia</b>'), 'a name is text'); assert.doesNotMatch(root.textContent, /undefined|NaN|null|\[object/);
assert.equal(won(), 1);
assert.deepEqual(cards().map((c) => c.querySelector('.rc-front').childNodes.length), [1, 1]);
assert.ok(root.querySelector('.hero').textContent.includes('being played now'));
// The same list again leaves the cards alone; one more turn changes one card, and its picture stays.
const [first, second] = cards(), picture = first.querySelector('canvas');
list.set([battle, war].map((r) => ({ ...r })));
assert.ok(cards()[0] === first);
list.set([battle, { ...war, latest_turn: 2 }]);
assert.ok(cards()[0] !== first && cards()[0].querySelector('canvas') === picture && cards()[1] === second && cards()[0].textContent.includes('2 turns'));
// How a run ended can be hidden, also what a draw would tell; that one is being played is no secret.
list.set([battle, war, { ...battle, run_id: 'even', outcome: { winner: null } }]);
assert.ok(root.textContent.includes('A draw'));
list.hide = true; list.show(); assert.equal(cards()[1].querySelector('.rc-front').childNodes.length, 2, 'the line under the picture does not tell either');
assert.equal(won(), 0); assert.ok(!root.textContent.includes('A draw') && root.textContent.includes('Being played now'));
list.kind = 'war'; list.show(); assert.equal(cards().length, 1);
list.text = 'nothing like it'; list.show(); assert.equal(cards().length, 0); assert.ok(root.textContent.includes('No run fits'));
list.set([]); assert.ok(root.textContent.includes('No runs yet'));
console.log('ok');
