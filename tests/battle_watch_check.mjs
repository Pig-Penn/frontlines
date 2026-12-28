// node battle_watch_check.mjs VIEWER RUN: what guides the eye in a battle: where the camera looks and how fast time goes
// (viewer/battle/director.js), the news at the edge of the field (feed.js) and the strip at the bottom (viewer/timeline.js).

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Element, page } from './viewer_dom.mjs';

const [viewer, run] = process.argv.slice(2);
const load = (...name) => import(pathToFileURL(join(viewer, ...name)).href), read = (...name) => JSON.parse(readFileSync(join(run, ...name), 'utf8'));
page();
const { Replay } = await load('battle', 'replay.js'), { Director, moments } = await load('battle', 'director.js'), { headlines } = await load('battle', 'feed.js');
const { story } = await load('battle', 'panels.js'), { Timeline } = await load('timeline.js');
const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), arena = read('arena.json');
replay.places = arena.places; replay.works = arena.works || [];
for (const name of readdirSync(join(run, 'rounds')).sort()) replay.addRound(read('rounds', name));

// The camera goes only where there is something to be seen, and through one side's eyes only to what that side sees.
const all = moments(replay), paces = new Set(), director = new Director(replay);
assert.ok(all.length > 20, 'a battle has something to look at');
let looks = 0;
for (const view of ['both', 'a', 'b']) {
  const list = moments(replay, view);
  assert.ok(list.length <= all.length && list.every((m, i) => !i || m.t >= list[i - 1].t));
  for (const m of list) for (const id of [m.at, m.by]) assert.ok(!id || replay.shown(view, id, m.t), `${view} is led to ${id} at ${m.t}`);
  director.setView(view);
  for (let t = 0; t < replay.end; t += 1.3) for (const speed of [1, 4]) {
    paces.add(director.pace(t));
    const best = director.pick(t, speed);
    if (!best) continue;
    looks += 1;
    assert.ok(best.t >= t - 0.41 && best.t <= t + 5 * speed, `${best.t} from ${t}`);
    assert.ok(replay.drawn(view, best.at, t), `${view} looks at ${best.at} at ${t}, which is not there`);
  }
}
assert.ok(looks > 20 && all.some((m) => m.w >= 5));
assert.ok([...paces].every((p) => [1, 2, 4].includes(p)) && paces.has(1) && paces.size > 1, `time goes at ${[...paces]}`);
assert.equal(new Director(new Replay(read('run.json'), read('forces.json'), read('parts.json'))).pick(0), null, 'before the first round');

// The news: at most five, in order, and what cost somebody a unit is not pushed out by small things.
for (let t = 0; t <= replay.end; t += 2) {
  const news = story(replay, t, 40), shown = headlines(news, t);
  assert.ok(shown.length <= 5 && shown.every((n, i) => n.t <= t && t - n.t < 40 && (!i || n.t >= shown[i - 1].t)));
  const main = news.filter((n) => !n.minor && t - n.t < 40).slice(0, 5);
  assert.ok(main.every((n) => shown.includes(n)), `at ${t}`);
}

// The strip gives away nothing of what was not watched yet: lines and colours lie behind a shutter, before it are grey ticks.
const strip = new Timeline(new Element('div'), new Element('input'), () => []);
strip.draw({ end: 100, lines: [{ color: '#b5483a', points: [[0, 5], [100, 1]] }], ticks: [{ t: 70, color: '#b5483a' }], rules: [30, 60] });
strip.move(20, 40);
const [line] = strip.svg.querySelectorAll('.tl-line'), [tick] = strip.svg.querySelectorAll('.tl-tick'), [ahead] = strip.svg.querySelectorAll('.tl-ahead');
for (const node of [line, tick]) assert.equal(node.parentNode.getAttribute('clip-path'), 'url(#tl-seen)');
assert.equal(ahead.getAttribute('style'), null);
assert.equal(strip.shutter.getAttribute('width'), '401.0'); assert.equal(strip.now.getAttribute('x1'), '200.0');
strip.draw({ end: 200, lines: [], ticks: [] });              // a battle still being played grows: one stays where one is
assert.equal(strip.shutter.getAttribute('width'), '201.0'); assert.equal(strip.now.getAttribute('x1'), '100.0');
console.log('ok');
