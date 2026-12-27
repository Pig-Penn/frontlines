// node battle_company_check.mjs VIEWER RUN: the panels of a larger battle (contracts 16.4), on a page made of plain objects.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Element, page } from './viewer_dom.mjs';

const [viewer, run] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, 'battle', name)).href), read = (...name) => JSON.parse(readFileSync(join(run, ...name), 'utf8'));
page();
const { Replay } = await load('replay.js'), { SidePanel } = await load('panels.js');
const manifest = read('run.json'), forces = read('forces.json'), replay = new Replay(manifest, forces, read('parts.json')), arena = read('arena.json');
replay.places = arena.places; replay.works = arena.works || [];
for (const name of readdirSync(join(run, 'rounds')).sort()) replay.addRound(read('rounds', name));

for (const [i, side] of ['a', 'b'].entries()) {
  const panel = new SidePanel(new Element('section'), replay, side, '#b5483a', () => {}), tasks = forces[side].tasks;
  const styles = tasks ? tasks.map((task) => task.commander) : manifest.nations[i].leader.strategy.split('+');
  const heads = [...panel.companies.values()], units = [...forces[side].machines, ...(forces[side].squads || []), ...(forces[side].planes || [])];
  assert.equal(heads.length, manifest.settings.companies);
  panel.update(0, null, 'both');
  let all = 0;
  heads.forEach(({ item, ids }, n) => {
    assert.deepEqual(ids.slice().sort(), units.filter((u) => u.company === n + 1).map((u) => u.id).sort());
    assert.match(item.textContent, new RegExp(`Company ${n + 1}.*${styles[n % styles.length]}.*${ids.length} of ${ids.length} fighting`));
    assert.equal(item.hidden, false); all += ids.length;
  });
  assert.equal(all, units.length);
  for (const round of tasks ? replay.rounds : []) {
    panel.update(round.t + 1, null, 'both');
    round.tasks[side].forEach((task, n) => assert.equal(heads[n].task.textContent.toLowerCase(), [task.task, task.place].filter(Boolean).join(' ').toLowerCase()));
  }
  if (!tasks) assert.ok(heads.every(({ task }) => !task));
  panel.update(replay.end - 1, null, 'both');
  const fighting = heads.map(({ left }) => Number.parseInt(left.textContent, 10)).reduce((p, q) => p + q);
  assert.equal(fighting, units.filter((u) => replay.condition(u.id, replay.end - 1).status === 'fighting').length);
  panel.update(10, null, side === 'a' ? 'b' : 'a');
  assert.ok(heads.every(({ item, task }) => item.hidden && !(task && task.textContent)), 'the enemy does not see who belongs together');
}
console.log('ok');
