// node battle_panel_check.mjs VIEWER WHAT RUN: the panel of the selected unit (viewer/battle/panels.js) in a battle,
// on a page made of plain objects. WHAT is 'casemates', 'planes' or 'boats': what the battle is there for.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Element, page } from './viewer_dom.mjs';

const [viewer, what, run] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, 'battle', name)).href), read = (...name) => JSON.parse(readFileSync(join(run, ...name), 'utf8'));
page();
const { Replay } = await load('replay.js'), { SidePanel, UnitPanel, story, watchFrom } = await load('panels.js');
const replay = new Replay(read('run.json'), read('forces.json'), read('parts.json')), arena = read('arena.json');
replay.places = arena.places; replay.works = arena.works || [];
for (const name of readdirSync(join(run, 'rounds')).sort()) replay.addRound(read('rounds', name));
const times = Array.from({ length: Math.floor(replay.end * 2) }, (_, i) => i / 2);
const panel = (id) => { const p = new UnitPanel(new Element('section'), replay, { a: '#b5483a', b: '#3a6ea5' }, { close() {}, follow() {}, jump() {} }); p.show(id); return p; };
const button = (p) => p.root.querySelector('button.x'), folded = (p) => p.root.querySelectorAll('details').map((d) => d.open);

// Nothing is missing in any panel, whoever looks.
const machines = [...replay.units.values()], squads = [...replay.squads.values()], planes = [...replay.planes.values()];
const papers = ['a', 'b'].map((side) => new SidePanel(new Element('section'), replay, side, '#b5483a', () => {})), one = panel(null);
for (const t of times.filter((_, i) => i % 25 === 0)) for (const view of ['both', 'a', 'b']) {
  for (const p of papers) p.update(t, 'a1', view);
  for (const u of [...machines, ...squads, ...planes]) { one.show(u.id); one.update(t, false, view); assert.doesNotMatch(one.root.textContent, /undefined|NaN|\[object/, `${u.id} at ${t}`); }
  for (const p of papers) assert.doesNotMatch(p.root.textContent, /undefined|NaN|\[object/);
}

// A piece of news can be watched: it starts where what it is about is in sight, at most 2 s before, so that it can be selected.
let late = 0;
for (const view of ['both', 'a', 'b']) for (const n of story(replay, replay.end, 1e9, view)) {
  const t = watchFrom(replay, n, view), at = Math.max(0, t);
  assert.ok(t >= n.t - 2 && t <= n.t + 0.31);
  if (!n.unit || ![0, -0.3].some((s) => replay.drawn(view, n.unit, n.t - s))) continue;
  assert.ok(replay.drawn(view, n.unit, at), `${view}, ${n.text}: ${n.unit} is not there yet at ${at}`); late += t > n.t - 2;
}
assert.ok(late || what === 'casemates', 'all was in sight 2 s before');

let turned = 0, still = 0, seen = 0, kept = 0;
/** The turn an element of the drawing has, in degrees, by itself and all it lies in. */
const turn = (e) => { let sum = 0; for (; e; e = e.parentNode) sum += Number(/rotate\((-?[\d.]+)/.exec(e.attributes?.transform || '')?.[1] || 0); return sum; };
for (const u of machines.filter((m) => !m.boat && !m.spec.hull.fixed)) {
  const p = panel(u.id), casemate = ['tank_destroyer', 'assault_gun'].includes(u.spec.hull_id);
  for (const t of times) {
    const aim = -replay.pose(u.id, t).turret * 180 / Math.PI;
    if (Math.abs(aim) < 5) continue;
    p.update(t, false);
    const [barrel] = p.root.querySelectorAll('.barrel'), walls = p.root.querySelectorAll('rect.shell'), man = (who) => p.root.querySelectorAll('g.crew').find((g) => g.textContent.startsWith(who));
    assert.equal(walls.length, 2);           // the hull, and the turret or the walls
    assert.ok(Math.abs(turn(barrel) - aim) < 0.06, `the gun of ${u.id} at ${t}`); turned += 1;
    for (const [part, its] of [[walls[1], !casemate], [man('commander'), !casemate], [man('gunner'), u.spec.hull_id !== 'assault_gun']].filter(([x]) => x)) {
      assert.ok(Math.abs(turn(part) - (its ? aim : 0)) < 0.06, `${u.id} at ${t}: ${part.textContent || 'the walls'} ${its ? 'should turn' : 'should stand still'}`);
    }
    if (!casemate) continue;
    still += 1;
    // The gun turns where it leaves the walls: its foot stays in their front.
    const { turret } = u.spec, [, , y] = /rotate\((\S+) 0 (\S+)\)/.exec(p.turret.attributes.transform);
    assert.ok(Math.abs(-y - turret.length / 2) < 1e-9);
  }
}
assert.ok(what === 'boats' || turned > 20 && (what === 'casemates' ? still > 20 : still < turned), `casemates ${still}, all ${turned}`);

if (what === 'planes') {
  // An enemy plane over the field: its panel is not built anew at every moment, or no button of it can be pressed.
  for (const u of planes) for (const v of u.visits) {
    const p = panel(u.id), view = u.side === 'a' ? 'b' : 'a';
    for (const t of [0.5, 0.6, 0.7]) assert.equal(replay.sight(view, u.id, v.t + t).state, 'seen');
    p.update(v.t + 0.5, false, view);
    const x = button(p);
    p.update(v.t + 0.6, false, view); p.update(v.t + 0.7, false, view);
    assert.equal(button(p), x, `the panel of ${u.id} is built anew ten times a second`); seen += 1;
  }
  // What the reader folds out of a squad's panel stays open while the squad changes.
  for (const q of squads) {
    const p = panel(q.id); let last = null;
    p.update(0, false); assert.deepEqual(folded(p), [false]);
    p.root.querySelector('details').open = true;
    for (const t of times) { p.update(t, false); if (last && last !== button(p)) { assert.deepEqual(folded(p), [true], `${q.id} at ${t}`); kept += 1; } last = button(p); }
    // One of another kind does not take over what is open.
    const m = machines[0]; p.show(m.id); p.update(0, false); assert.deepEqual(folded(p), [true, false], 'after a squad, a machine');
    p.root.querySelectorAll('details')[1].open = true; p.show(machines[1].id); p.update(0, false); assert.deepEqual(folded(p), [true, true], 'after a machine, a machine');
    p.root.querySelectorAll('details')[1].open = false; p.show(planes[0].id); p.update(0, false); assert.deepEqual(folded(p), [false], 'after a machine, a plane');
  }
  assert.ok(seen && kept, `${seen} planes, ${kept} squads`);
}
if (what === 'boats') {
  // A craft that has put its men ashore goes home, and its panel says so.
  for (const u of machines.filter((b) => b.boat && b.lands.length)) {
    const p = panel(u.id), { t } = u.lands[0], says = (at) => { p.update(at, false); return p.root.querySelectorAll('p').find((x) => x.textContent.startsWith('Order ')).textContent; };
    if (replay.condition(u.id, t + 1).status !== 'fighting' || !says(t - 1).includes('Land at')) continue;
    assert.match(says(t + 1), /^Order Fall back/, `${u.id} at ${t + 1}`); seen += 1;
  }
  assert.ok(seen, 'nobody came ashore from a sound boat');
}
console.log('ok', turned, still, seen, kept);
