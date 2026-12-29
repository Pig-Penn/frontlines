// node battle_crews_check.mjs VIEWER RUN: mortar and machine gun teams in the 3D viewer
// (docs/battle-teams-contracts.md 17.8), on the files of a real battle that has teams. The same time gives the same
// picture whether it is played forward, jumped to or played backwards, with the rounds loaded one by one or at once;
// no man is drawn twice; bombs fly their path; the feed, the cards and the director know the teams.

import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [viewer, run] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(join(viewer, name)).href);
const THREE = await load('vendor/three.module.min.js');
const { CREWED, Ground, Replay } = await load('battle/replay.js');
const { Crews3D } = await load('battle/crews.js');
const { Squads3D } = await load('battle/squads.js');
const { story, crewWord } = await load('battle/panels.js');
const { moments } = await load('battle/director.js');
const { squadKind } = await load('battle/icons.js');

const read = (name) => JSON.parse(readFileSync(join(run, name), 'utf8'));
const manifest = read('run.json'), arena = read('arena.json'), forces = read('forces.json'), parts = read('parts.json');
const rounds = readdirSync(join(run, 'rounds')).sort().map((f) => read(join('rounds', f)));
const ground = new Ground(arena), colors = { a: '#b5483a', b: '#3a6ea5' };

function open(count = rounds.length) {
  const replay = new Replay(manifest, forces, parts), scene = new THREE.Scene();
  replay.works = arena.works || [];
  for (const r of rounds.slice(0, count)) replay.addRound(r);
  return { replay, scene, crews: new Crews3D(scene, replay, ground, colors) };
}

const camera = { position: new THREE.Vector3(400, 400, 80) };
const round6 = (x) => Math.round(x * 1e5) / 1e5 + 0;

/** Everything that is seen of the teams and their bombs at t. */
function picture({ scene, crews }, t, view = 'both') {
  crews.update(t, view, 60);
  crews.flying(t, view, camera);
  scene.updateMatrixWorld(true);
  const out = [];
  const walk = (o) => {
    if (!o.visible) return;
    if (o.isInstancedMesh) out.push([o.count, ...Array.from(o.instanceMatrix.array.slice(0, o.count * 16), round6)]);
    else if (o.isMesh) out.push(Array.from(o.matrixWorld.elements, round6));
    o.children.forEach(walk);
  };
  walk(scene);
  return out;
}

const whole = open(), { replay } = whole;
const teams = [...replay.squads.values()].filter((q) => q.weapon);
assert.ok(teams.length >= 2 && teams.every((q) => CREWED.includes(q.weapon) && whole.crews.has(q.id)), 'every team is drawn by crews.js');
assert.ok(teams.every((q) => ['mortar', 'mg_team'].includes(squadKind(q))));

// ---- men stand in the drawing where the files have them (17.2) ----------------------
for (const [id, { q, team }] of whole.crews.teams) {
  const { posts, march } = parts.small_arms[q.weapon];
  team.men.forEach((man, i) => {
    const home = man.path.at(-1);
    assert.ok(Math.hypot(home[2] - posts[i][0], home[3] - posts[i][1]) < 0.3, `${id}: man ${i + 1} at the weapon is drawn elsewhere`);
    assert.ok(Math.hypot(man.march[0] - march[i][0], man.march[1] - march[i][1]) < 0.3, `${id}: man ${i + 1} on the march is drawn elsewhere`);
  });
}

// ---- in a trench the men of a mortar stand between its walls, however the tube points ------
const trench = arena.works.find((w) => w.kind === 'trench'), [tx, ty, turn] = trench.parts[1], tube = [...whole.crews.teams.values()].find(({ q }) => q.weapon.endsWith('mortar')).team;
for (const heading of [turn, turn + 0.8, turn + Math.PI / 2, turn + 3]) {
  const pose = { pos: [tx, ty, ground.floor(tx, ty)], rot: [Math.cos(heading / 2), 0, 0, Math.sin(heading / 2)], left: 0, turret: 0, gun: 0 };
  tube.update(pose, undefined, 1, { speed: 0, within: (x, y) => whole.crews._inTrench(x, y) });
  for (const man of tube.men) {
    const p = new THREE.Vector3(man.x, man.y, 0).applyQuaternion(tube.root.quaternion).add(tube.root.position);
    assert.ok(ground.height(p.x, p.y) - ground.floor(p.x, p.y) > 1, `a man stands on the edge of the trench, heading ${heading}`);
  }
}

// ---- the same time, the same picture ------------------------------------------------
const bombs = [...replay.shells.values()].filter((s) => s.bomb);
assert.ok(bombs.length > 0, 'no bomb was fired');
const times = [];
for (let t = 0.5; t < replay.end; t += replay.end / 23) times.push(t);
for (const b of bombs.slice(0, 3)) times.push(b.t + 0.02, b.t + b.flight / 2);
times.sort((a, b) => a - b);
const forward = times.map((t) => picture(whole, t));
const backward = [...times].reverse().map((t) => picture(whole, t)).reverse();
assert.deepEqual(backward, forward, 'played backwards');
for (const k of [3, times.length >> 1, times.length - 2]) assert.deepEqual(picture(open(), times[k]), forward[k], `jumped to ${times[k]}`);
const live = open(1);
for (const r of rounds.slice(1)) { picture(live, live.replay.end); live.replay.addRound(r); }
for (const k of [1, times.length >> 1, times.length - 1]) assert.deepEqual(picture(live, times[k]), forward[k], `loaded round by round, at ${times[k]}`);

// ---- nobody is drawn twice --------------------------------------------------------
const riflemen = new Squads3D(new THREE.Scene(), replay, ground, colors), mid = replay.end / 2;
riflemen.update(mid, 'both', 60);
whole.crews.update(mid, 'both', 60);
for (const q of teams) assert.ok(!riflemen.shown(q.id) && whole.crews.shown(q.id), `${q.id} is drawn once`);

// ---- bombs ------------------------------------------------------------------------
const bomb = bombs[0], when = bomb.t + Math.max(1.5, bomb.flight / 2);
whole.crews.flying(when, 'both', camera);
const at = replay.path(bomb, when - bomb.t), places = [], m = new THREE.Matrix4();
for (let i = 0; i < whole.crews.shells.count; i++) { whole.crews.shells.getMatrixAt(i, m); places.push(new THREE.Vector3().setFromMatrixPosition(m)); }
assert.ok(places.some((p) => p.distanceTo(new THREE.Vector3(...at)) < 0.05), 'a bomb in the air is on its path');
assert.ok(whole.crews.trails.count > 3, 'and has a trail');
whole.crews.flying(bomb.t - 0.5, 'both', camera);
assert.ok(bombs.some((b) => b.t < bomb.t) || whole.crews.shells.count === 0, 'and none before it is fired');
const muzzle = whole.crews.muzzle(bomb.by, bomb.t);
assert.ok(Math.hypot(muzzle[0] - bomb.pos[0], muzzle[1] - bomb.pos[1]) < 3, 'it leaves the muzzle of its own tube');

// ---- words and the director -------------------------------------------------------
const news = story(replay, replay.end, 1e9).map((n) => n.text);
assert.ok(news.some((text) => /has its (mortar|machine gun) up$/.test(text)), 'the feed says that a team is ready');
for (const q of teams) assert.match(crewWord(replay, q.id, 0.5), /^(carried|putting up|ready|packing)/);
const landed = bombs.filter((b) => b.end);
assert.ok(landed.length, 'no bomb came down');
const liked = moments(replay).filter((x) => x.pos);
assert.ok(landed.every((b) => liked.some((x) => Math.abs(x.t - b.end.t) < 1e-6 && x.by === b.by)), 'the director knows where bombs come down');

console.log(`ok ${teams.length} teams, ${bombs.length} bombs, ${times.length} times`);
