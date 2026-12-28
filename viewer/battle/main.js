// The battle page: one clock drives everything on it. Each picture is the field,
// the machines, the effects and what stands around them, all asked for the same moment.

import * as THREE from '../vendor/three.module.min.js';
import { h, clear, clamp, safeColor, shortLeader } from '../util.js';
import { Score } from '../score.js';
import { Timeline } from '../timeline.js';
import { Menu } from '../menu.js';
import { BattleStore } from './data.js';
import { Ground, clock, lastAt } from './replay.js';
import { Director } from './director.js';
import { Feed } from './feed.js';
import { Field } from './field.js';
import { Machine3D } from './machines.js';
import { SKY_GUNS, SkyGun3D } from './skyguns.js';
import { Aircraft } from './aircraft.js';
import { BoatShown, Fleet } from './fleet.js';
import { Squads3D } from './squads.js';
import { Works3D } from './works.js';
import { Effects } from './effects.js';
import { Camera } from './camera.js';
import { Ribbon } from './shapes.js';
import { renderIntro, renderOutcome } from './report.js';
import { Tags } from './tags.js';
import { SidePanel, UnitPanel, leaderText, put, story, watchFrom } from './panels.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const POLL_MS = 2000, PAPER_MS = 100, HILL_S = 60, CLOSE = 26, CLOSE_PLANE = 48;
const LEAST_MS = 4500, EARLY_MS = 2200, LOOK_MS = 400;      // how long the camera stays with one thing at least, how long if something far better turns up, and how often it looks
const KEYS = [['Play or pause', 'Space'], ['2 seconds back or on', 'Left, Right'], ['A round back or on', 'Page up, Page down'], ['Let the camera follow the action', 'C'], ['Turn round', 'Drag'], ['Move over the field', 'Right drag, W A S D'], ['Closer or further off', 'Wheel'],
  ['Select a unit', 'Click'], ['Let it go', 'Esc'], ['Follow it', 'F'], ['The whole field', 'H'], ['Through whose eyes', 'V'], ['All that has happened', 'L'], ['Hide the panels', 'P'], ['Hide the names', 'N']];
const NARROW = '(max-width: 760px)';       // as in battle.css: a panel then covers the field
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

function showError(text) { $('error').hidden = !text; $('error').textContent = text || ''; }

class Battle {
  constructor(store) {
    this.store = store;
    this.replay = store.replay;
    this.replay.places = store.arena.places;
    this.replay.works = store.arena.works || [];
    this.t = 0; this.playing = false; this.selected = null; this.names = true;
    this.seen = 0;                       // how far one has watched: what is ahead stays a secret
    this.hot = null;                     // the unit the pointer is on in a panel
    this.rate = 1; this.directing = false; this.shot = null; this.director = new Director(this.replay);
    this.view = ['a', 'b'].includes(params.get('view')) ? params.get('view') : 'both';     // whose eyes (contracts 9.3)
    this.colors = { a: safeColor(this.replay.sides.a.nation.color, '#b5483a'), b: safeColor(this.replay.sides.b.nation.color, '#3a6ea5') };
    this.ground = new Ground(store.arena);
    const level = store.arena.sea ? store.arena.sea.level : -Infinity;
    this.top = { size: this.ground.size, height: (x, y) => Math.max(level, this.ground.height(x, y)) };       // of the ground, or of the water over it
    this.poses = new Map();
    this.use = {};
    this.loaded = 0;                     // frames the field and effects know of
    this.drawnRounds = -1;
  }

  start() {
    const box = $('scene');
    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    box.appendChild(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.camera = new Camera(this.renderer.domElement, this.top);
    this.field = new Field(this.scene, this.store.arena, this.ground, this.colors);
    this.machines = new Map();
    for (const u of this.replay.units.values()) {
      const land = { ground: this.ground, suspension: this.replay.parts.suspension };
      const m = u.boat ? new BoatShown(u, this.colors[u.side], this.replay) : SKY_GUNS[u.spec.hull_id] ? new SkyGun3D(u, this.colors[u.side], land) : new Machine3D(u, this.colors[u.side], land);
      this.scene.add(m.root); this.machines.set(u.id, m);
      this.poses.set(u.id, { pos: [0, 0, 0], rot: [1, 0, 0, 0] });
      u.marked = 0;
      // Until a frame is loaded, a machine stands on the ground where its force put it.
      u.start[2] = u.boat ? this.store.arena.sea.level : this.ground.height(u.start[0], u.start[1]) + (u.spec.hull.fixed ? 0.25 : u.spec.hull.height / 2 - u.spec.hull.hull_up + u.spec.hull.clearance);
    }
    this.squadView = new Squads3D(this.scene, this.replay, this.ground, this.colors);
    this.crews = this.Crews3D ? new this.Crews3D(this.scene, this.replay, this.ground, this.colors) : null;
    this.aircraft = new Aircraft(this.scene, this.replay, this.ground, this.colors);
    for (const id of [...this.replay.squads.keys(), ...this.replay.planes.keys()]) this.poses.set(id, { pos: [0, 0, 0], rot: [1, 0, 0, 0] });
    this.works = new Works3D(this.scene, this.replay, this.ground, this.store.arena, this.field.land);
    this.effects = new Effects(this.scene, this.replay, this.ground, this.machines);
    this.effects.crews = this.crews;
    this.effects.view = this.field.view = this.view;
    if (this.store.arena.sea) { this.fleet = new Fleet(this.scene, this.replay, this.store.arena, this.ground, this.machines); this.fleet.view = this.view; this.squadView.deck = (x, y, t) => this.fleet.deck(x, y, t); this.effects.level = this.store.arena.sea.level; }
    const paint = () => { this.accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#cba6f7'; };
    paint(); window.addEventListener('themechange', () => { paint(); this.ring.mesh.material.color.set(this.accent); });
    this.ring = new Ribbon(49, this.accent, 0.95); this.line = new Ribbon(60, this.accent, 0.55);
    this.ring.mesh.visible = this.line.mesh.visible = false;
    this.scene.add(this.ring.mesh, this.line.mesh);
    this._paper(); this._controls(); this._panels(matchMedia(NARROW).matches);
    new ResizeObserver(() => this._resize()).observe(box);
    this._resize();
    this.lastPaper = 0; this.slow = 0;
    this.renderer.setAnimationLoop((now) => this._tick(now));
  }

  _resize() {
    const box = $('scene');
    if (!box.clientWidth || !box.clientHeight) return;
    this.renderer.setSize(box.clientWidth, box.clientHeight, false);
    this.camera.resize(box.clientWidth, box.clientHeight);
  }

  // ---- the page -------------------------------------------------------------------

  _paper() {
    const { replay, colors } = this, arena = this.store.arena;
    document.title = `${arena.name} - Frontlines battle`;
    const visit = (id) => { this.direct(false); this.visit(id); };
    this.sides = ['a', 'b'].map((side) => new SidePanel($(`side-${side}`), replay, side, colors[side], visit, (id) => { this.hot = id; }));
    this.score = new Score($('score'), ['a', 'b'].map((side) => ({ name: replay.sides[side].name, by: shortLeader(leaderText(replay.sides[side].nation.leader)), color: colors[side], title: 'Show or hide its panel', onclick: () => this.togglePanel(side) })));
    this.unitPanel = new UnitPanel($('unit'), replay, colors, {
      close: () => this.select(null), follow: () => this.toggleFollow(), jump: (t) => { this.seek(t); if (this.selected) visit(this.selected); } });
    this.feed = new Feed($('story'), $('log'), replay, colors, (n) => { this.direct(false); this.seek(watchFrom(replay, n, this.view)); if (n.unit) this.visit(n.unit); });
    this.tags = new Tags($('labels'), this, (id) => (replay.units.has(id) ? this.select(id) : visit(id)));
    this.strip = new Timeline($('track'), $('slider'), (t) => this._moment(t));
  }

  _controls() {
    const blur = (fn) => (e) => { fn(e); e.currentTarget.blur(); };
    $('b-play').onclick = blur(() => this.togglePlay());
    $('b-prev').onclick = blur(() => this.stepRound(-1));
    $('b-next').onclick = blur(() => this.stepRound(1));
    this.nameBox = h('input', { type: 'checkbox', checked: true, onchange: () => { this.names = this.nameBox.checked; } });
    this.menu = new Menu($('help'), $('b-help'), { keys: KEYS, extra: [h('button', { type: 'button', class: 'btn', onclick: () => { this.menu.toggle(false); this.wholeField(); } }, 'The whole field'), h('label', { class: 'chk' }, this.nameBox, 'Names of units and places')] });
    this.menu.where.textContent = `${this.store.arena.name}, saved as ${this.store.runId}`;
    $('b-direct').onclick = blur(() => this.direct(!this.directing));
    $('b-log').onclick = blur(() => this.toggleLog());
    $('speed').onchange = (e) => e.target.blur();
    $('views').append(...[['both', 'Both sides'], ['a', `${this.replay.sides.a.name}’s eyes`], ['b', `${this.replay.sides.b.name}’s eyes`]].map(([v, label]) => h('option', { value: v }, label)));
    $('views').value = this.view; $('views').onchange = blur((e) => this.setView(e.target.value));
    $('slider').addEventListener('input', (e) => this.seek(Number(e.target.value)));
    this.camera.onLetGo = () => this.paperNow();
    this.camera.onHand = () => this.direct(false);
    this.camera.onClick = (e) => { const id = this._pick(e); if (id && !this.replay.units.has(id)) { this.direct(false); this.visit(id); } else this.select(id); };       // a click on a man follows his squad
    window.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target && /^(SELECT|TEXTAREA)$/.test(e.target.tagName))) return;
      const act = { ' ': () => this.togglePlay(), ArrowLeft: () => this.seek(this.t - 2), ArrowRight: () => this.seek(this.t + 2),
        PageUp: () => this.stepRound(-1), PageDown: () => this.stepRound(1), Home: () => this.seek(0), End: () => this.seek(this.replay.end),
        f: () => this.toggleFollow(), h: () => this.wholeField(), c: () => this.direct(!this.directing), l: () => this.toggleLog(), p: () => this.togglePanels(), '?': () => this.menu.toggle(),
        Escape: () => { if (this.menu.open) this.menu.toggle(false); else if (!$('log').hidden) this.toggleLog(); else if (!$('intro').hidden) this._begin(); else this.select(null); },
        n: () => { this.names = !this.names; this.nameBox.checked = this.names; },
        v: () => this.setView({ both: 'a', a: 'b', b: 'both' }[this.view]) }[e.key.length === 1 ? e.key.toLowerCase() : e.key];
      if (!act) return;
      e.preventDefault(); act();
    });
    // A button in focus must not also be pressed by the space bar that plays.
    window.addEventListener('keyup', (e) => { if (e.key === ' ') e.preventDefault(); });
  }

  _pick(e) {
    const box = this.renderer.domElement.getBoundingClientRect(), ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2((e.clientX - box.left) / box.width * 2 - 1, 1 - (e.clientY - box.top) / box.height * 2), this.camera.view);
    const hit = ray.intersectObjects([...[...this.machines.values()].filter((m) => m.shown).map((m) => m.handle), ...this.aircraft.handles], false)[0];
    const man = ray.intersectObjects(['a', 'b'].map((side) => this.squadView.sides[side].body), false)[0];       // a man of a squad
    const crew = this.crews?.pick(ray);          // or one of a weapon's team
    if (crew && (!hit || crew.distance < hit.distance) && (!man || crew.distance < man.distance)) return crew.id;
    if (man && (!hit || man.distance < hit.distance)) { const o = this.squadView.owner(man.object === this.squadView.sides.a.body ? 'a' : 'b', man.instanceId); if (o) return o.squad; }
    return hit ? hit.object.userData.unit : null;
  }

  /** What is chosen; on `auto` the pace of the battle, reached little by little. */
  get speed() { return $('speed').value === 'auto' ? this.rate : Number($('speed').value) || 1; }

  // ---- panels, list and help --------------------------------------------------------

  /** Which side's panel is folded away. In a small window one is open at most. */
  _panels(a, b = a) { this.shut = { a, b }; for (const side of ['a', 'b']) $(`col-${side}`).classList.toggle('shut', this.shut[side]); }
  togglePanel(side) { const open = this.shut[side], other = matchMedia(NARROW).matches && open ? true : this.shut[side === 'a' ? 'b' : 'a']; if (other && matchMedia(NARROW).matches) this.select(null); side === 'a' ? this._panels(!open, other) : this._panels(other, !open); }
  togglePanels() { if (matchMedia(NARROW).matches) { this.togglePanel('a'); return; } this._panels(!(this.shut.a && this.shut.b)); }
  toggleLog() { $('log').hidden = !$('log').hidden; $('b-log').setAttribute('aria-pressed', String(!$('log').hidden)); this.paperNow(); }

  /** Before the first shot: who meets whom. Whatever is done next takes it away. */
  intro() {
    renderIntro($('intro'), this.replay, { name: this.store.arena.name, view: this.view, colors: this.colors, look: () => this._begin(), watch: () => { this._begin(); $('speed').value = 'auto'; this.direct(true); this.playing = true; this.paperNow(); } }).focus({ preventScroll: true });
  }
  _begin() { $('intro').hidden = true; }

  // ---- the camera by itself -----------------------------------------------------------

  /** Let the camera go where the fighting is, or stop that. */
  direct(on) {
    if (on === this.directing) return;
    this.directing = on; this.shot = null;
    if (on) { this.camera.follow = null; this._begin(); }
    $('b-direct').setAttribute('aria-pressed', String(on));
  }

  /** What to look at now: stay with it for a while, unless something far better happens. */
  _look(now) {
    const { shot, t } = this, over = !shot || t < shot.from - 0.5 || (now > shot.least && t > shot.until);
    if (!over && now < shot.look) return;
    const next = this.director.pick(t, this.speed);
    if (shot) shot.look = now + LOOK_MS;
    if (next && shot && next.at === shot.at && next.pos === shot.pos && !shot.wide) { shot.until = Math.max(shot.until, Director.until(next)); if (next.by) shot.by = next.by; return; }
    if (next && (over || (now > shot.early && next.score > shot.score * 2.2))) this.shot = { ...next, from: t, until: Director.until(next), least: now + LEAST_MS, early: now + EARLY_MS, look: now + LOOK_MS, fresh: true };
    else if (over && !(shot && shot.wide)) this.shot = { wide: true, score: 0, from: t, until: t, least: now + EARLY_MS, early: now, look: now + LOOK_MS, fresh: true };
  }

  /** Hold the camera on both who fires and who is hit, from behind the one who fires; or on all who fight. */
  _aim() {
    const { shot, camera, replay, t, view } = this, size = this.store.arena.size, spot = (id) => (id && replay.drawn(view, id, t) ? replay.pose(id, t).pos.slice() : null);
    let x, y, distance, pitch = 0.4, yaw = null;
    if (shot.wide) {
      const all = [...this.poses.keys()].filter((id) => replay.condition(id, t).status === 'fighting' && !replay.planes.has(id)).map(spot).filter(Boolean);
      if (!all.length) return;
      const mean = (k) => all.reduce((sum, p) => sum + p[k], 0) / all.length;
      x = mean(0); y = mean(1); distance = clamp(Math.max(...all.map((p) => Math.hypot(p[0] - x, p[1] - y))) * 1.7, 160, 700); pitch = 0.62;
    } else {
      const at = shot.pos || spot(shot.at); let by = spot(shot.by);          // `pos`: where a mortar's bomb comes down
      if (!at) { shot.until = -1; shot.least = 0; return; }
      const apart = by ? Math.hypot(by[0] - at[0], by[1] - at[1]) : 0;
      if (by && apart > 4) yaw = Math.atan2(by[1] - at[1], by[0] - at[0]);
      if (apart > 170) { yaw += Math.PI; by = null; }          // too far apart for one picture: from behind the one that is hit, towards where it comes from
      [x, y] = by ? [at[0] * 0.55 + by[0] * 0.45, at[1] * 0.55 + by[1] * 0.45] : at;
      distance = by ? clamp(apart * 1.05 + 24, 40, 210) : replay.planes.has(shot.at) ? 60 : apart > 170 ? 30 : 40; pitch = apart > 170 ? 0.2 : apart > 90 ? 0.38 : 0.3;
      if (shot.pos) { distance = Math.max(distance, 55); pitch = Math.max(pitch, 0.36); }
    }
    camera.go(clamp(x, 0, size), clamp(y, 0, size), distance);
    if (!shot.fresh) return;
    shot.fresh = false;
    const far = Math.hypot(camera.target.x - x, camera.target.y - y) > Math.max(120, camera.distance * 1.1);
    if (yaw !== null) {          // a little to one side of the line of fire, whichever is the smaller turn
      const turn = (to) => { const d = (to - camera.yaw) % (2 * Math.PI); return d > Math.PI ? d - 2 * Math.PI : d < -Math.PI ? d + 2 * Math.PI : d; };
      const [p, q] = [turn(yaw + 0.5), turn(yaw - 0.5)];
      camera.wantYaw = camera.yaw + (Math.abs(p) < Math.abs(q) ? p : q);
    }
    camera.wantPitch = pitch;
    if (far) { camera.settle(); if (!still) camera.distance *= 1.14; }        // a cut, and then a little closer
  }

  paperNow() { this.lastPaper = 0; }

  /** Whether this view knows of a machine at all: an enemy not seen yet is no one's to select. */
  knows(id) {
    const u = this.replay.who(id);
    return !!u && (this.view === 'both' || u.side === this.view || this.replay.over(this.t) || this.replay.sight(this.view, id, this.t).state !== 'unknown');
  }

  setView(view) {
    view = view === 'a' || view === 'b' ? view : 'both';
    this.view = this.effects.view = view;
    if (this.fleet) this.fleet.view = view;
    this.field.setView(view, this.replay);
    $('views').value = view;
    if (this.selected && !this.knows(this.selected)) this.select(null);
    this.director.setView(view); this.shot = null;
    if (!$('intro').hidden) this.intro();
    this._strip(); this.paperNow(); this._address();
  }

  select(id) {
    if (id && !this.knows(id)) id = null;
    if (!id && this.camera.follow) this.camera.follow = null;
    if (id && this.camera.follow && this.camera.follow !== id) this.camera.follow = id;
    this.selected = id;
    if (id) {                 // its panel stands under its own side's
      const { side } = this.replay.who(id);
      $(`col-${side}`).appendChild($('unit'));
      if (matchMedia(NARROW).matches) this._panels(true);
    }
    this.unitPanel.show(id); this.paperNow(); this._address();
  }

  /** Select a machine and go to it. */
  visit(id) {
    this.select(id);
    if (!this.selected || !this.replay.drawn(this.view, id, this.t)) return;           // what is not in sight cannot be followed
    this.camera.follow = id;
    this.camera.wantDistance = this.replay.planes.has(id) ? Math.max(CLOSE, Math.min(this.camera.wantDistance, CLOSE_PLANE)) : Math.min(this.camera.wantDistance, this.replay.units.get(id)?.boat ? CLOSE_PLANE : CLOSE);
    this.camera.wantPitch = Math.min(this.camera.wantPitch, 0.42);
  }

  toggleFollow() {
    if (!this.selected) return;
    this.direct(false);
    if (this.camera.follow === this.selected) this.camera.follow = null; else this.visit(this.selected);
    this.paperNow();
  }

  wholeField() {
    const size = this.store.arena.size;
    this.direct(false); this.camera.follow = null;
    this.camera.go(size / 2, size * 0.47, 900); this.camera.wantPitch = 0.72; this.camera.wantYaw = -Math.PI / 2;
    this.paperNow();
  }

  // ---- the clock ----------------------------------------------------------------------

  seek(t) { this.t = clamp(t, 0, this.replay.end); this.shot = null; if (t > 0) this._begin(); $('slider').value = String(this.t); this.paperNow(); this._address(); }

  stepRound(d) {
    const { rounds } = this.replay;
    if (!rounds.length) return;
    const i = Math.max(0, rounds.findLastIndex((r) => r.t <= this.t + 0.01)), at = rounds[i];
    const into = (r) => (r.t ? r.t + 0.1 : 0);       // the exact moment still belongs to the round before
    if (d > 0) this.seek(i + 1 < rounds.length ? into(rounds[i + 1]) : this.replay.end);
    else this.seek(this.t > at.t + 1 || i === 0 ? into(at) : into(rounds[i - 1]));
  }

  togglePlay() {
    this.playing = !this.playing; this._begin();
    if (this.playing && this.t >= this.replay.end - 0.01 && this.store.manifest.status !== 'running') this.t = 0;
    this._address(); this.paperNow();
  }

  /** Keep the address in step while paused, so that a moment can be linked to. */
  _address() {
    if (this.playing) return;
    const q = new URLSearchParams(location.search);
    q.set('t', this.t.toFixed(1)); q.delete('autoplay');
    if (this.selected) q.set('unit', this.selected); else q.delete('unit');
    if (this.view !== 'both') q.set('view', this.view); else q.delete('view');
    clearTimeout(this.addressTimer);
    this.addressTimer = setTimeout(() => { if (!this.playing) history.replaceState(null, '', `${location.pathname}?${q}`); }, 250);
  }

  /** Take in what the store has loaded since the last picture. */
  _sync() {
    const { replay } = this;
    if (replay.rounds.length === this.drawnRounds) return;
    this.drawnRounds = replay.rounds.length;
    if (replay.times.length > this.loaded) this.field.addFrames(replay, this.loaded);
    this.loaded = replay.times.length;
    for (const u of replay.units.values()) {
      for (; u.marked < u.hits.length; u.marked++) {
        const hit = u.hits[u.marked];
        this.machines.get(u.id).addMark(hit, replay.toHull(u.id, hit.t, hit.pos), replay.pose(u.id, hit.t).turret);
      }
    }
    this.effects.sync();
    if (this.fleet) this.fleet.sync();
    renderOutcome($('outcome'), replay, this.colors, { close: () => { this.read = true; this.paperNow(); }, again: () => { this.seek(0); this.playing = true; }, visit: (id, t) => { this.playing = false; this.direct(false); this.seek(t - 2.5); this.visit(id); } });
    this._strip();
    $('slider').max = String(replay.end);
    this.paperNow();
  }

  /** What the strip at the bottom shows: how strong both sides were, who held the hill, and when somebody was put out.
   * Through one side's eyes the other's strength is not drawn before the end has been seen. */
  _strip() {
    const { replay, colors, view } = this, { end } = replay, one = view === 'a' || view === 'b', times = new Set([0]), ticks = [];
    for (const u of [...replay.units.values(), ...replay.squads.values(), ...replay.planes.values()]) {
      const out = u.states.find((c) => c.status !== 'fighting');
      if (out) times.add(out.since);
      if (one && u.side !== view) {       // an enemy is out when it is known to be, which may be after it was
        const k = replay.sight(view, u.id, Infinity);
        if (k.state === 'wreck') ticks.push({ t: k.since, upper: u.side === 'b' });
      } else if (out) ticks.push({ t: out.since, upper: u.side === 'b' });
    }
    const steps = [...times].sort((p, q) => p - q), hill = replay.hill;
    this.lines = ['a', 'b'].filter((side) => replay.open(view, side, this.seen)).map((side) => {
      const points = []; let was = replay.strength(side, 0).cost;
      for (const t of steps) { const now = replay.strength(side, t).cost; if (now !== was) points.push([t, was]); if (!t || now !== was) points.push([t, now]); was = now; }
      points.push([end, was]);
      return { side, color: colors[side], points };
    });
    const bands = hill.map((k, i) => ({ from: Math.max(0, k.t), to: i + 1 < hill.length ? hill[i + 1].t : end, side: k.side, off: !!k.stopped })).filter((b) => b.side && b.to > b.from).map((b) => ({ ...b, color: colors[b.side] }));
    this.strip.draw({ end, lines: this.lines, ticks, bands, rules: replay.rounds.filter((r) => r.t > 0).map((r) => r.t) });
    this.strip.move(this.t, this.seen);
  }

  /** What to say about a moment of the strip: only its time, if one has not been there yet. */
  _moment(t) {
    const { replay, view } = this, round = replay.round(t), when = `${clock(t)}${round ? `, round ${round.n}` : ''}`;
    if (t > this.seen + 0.5) return [when];
    const near = replay.end / 120, news = story(replay, t + near, 12, view).filter((n) => !n.minor && n.t > t - near).slice(0, 3).reverse();
    return [when, this.lines.map((l) => `${replay.sides[l.side].name} ${replay.strength(l.side, t).cost}`).join(', ') + ' points', ...news.map((n) => `${clock(n.t)} ${n.text}`)];
  }

  _tick(now) {
    const dt = Math.min(0.25, (now - (this.before ?? now)) / 1000);
    this.before = now;
    try {
      this._sync();
      if (this.playing) {
        this.rate += (this.director.pace(this.t) - this.rate) * Math.min(1, dt * 4);
        this.t = Math.min(this.replay.end, this.t + dt * this.speed);
        if (this.t >= this.replay.end && !this.store.running && this.store.complete) { this.playing = false; this._address(); this.paperNow(); }
      }
      if (this.directing) { this._look(now); if (this.shot) this._aim(); }
      this.draw(dt, now);
      if (now - this.lastPaper > PAPER_MS) { this.lastPaper = now; this._writePaper(); }
      this._ease(dt);
    } catch (e) {
      this.renderer.setAnimationLoop(null);
      showError(`The viewer hit a problem: ${e.message}`);
      console.error(e);
    }
  }

  /** A graphics card that cannot keep up gets fewer pixels. */
  _ease(dt) {
    if (document.hidden || dt > 0.2) return;
    this.slow = dt > 0.028 ? this.slow + 1 : Math.max(0, this.slow - 2);
    if (this.slow > 90 && this.renderer.getPixelRatio() > 0.7) {
      this.renderer.setPixelRatio(Math.max(0.7, this.renderer.getPixelRatio() * 0.75));
      this._resize(); this.slow = 0;
    }
  }

  draw(dt, now = performance.now()) {
    const { t, replay, camera } = this;
    for (const [id, m] of this.machines) {
      const pose = replay.pose(id, t, this.poses.get(id)), u = replay.units.get(id), shot = u.shots[lastAt(u.shots, t)];
      m.show(replay.drawn(this.view, id, t));
      if (m.shown) m.update(t, pose, replay.condition(id, t), shot ? t - shot.t : 99, this.effects.flight(id, t), !!replay.ducking(id, t), replay.use(id, t, this.use));
    }
    this.squadView.update(t, this.view, camera.distance);
    this.crews?.update(t, this.view, camera.distance);
    this.aircraft.update(t, this.view, this.poses);
    if (camera.follow && !this.isDrawn(camera.follow)) {       // out of sight: no following
      if (replay.planes.has(camera.follow)) { const { x, y } = camera.want, edge = this.store.arena.size; camera.go(clamp(x, 0, edge), clamp(y, 0, edge), 260); }
      camera.follow = null;
    }
    if (camera.follow && replay.squads.has(camera.follow)) { const p = replay.pose(camera.follow, t, this.poses.get(camera.follow)).pos; p[2] = this._floor(p[0], p[1]); }
    camera.update(dt, camera.follow ? this.poses.get(camera.follow).pos : null, replay.planes.has(camera.follow) ? 60 : 12);
    this.field.aim(camera.target, camera.distance);
    this.field.update(t, replay);
    this.works.update(t);
    if (this.fleet) this.fleet.update(t, camera.view);
    this.effects.update(t, camera.view, camera.distance);
    this._pointers();
    this.renderer.render(this.scene, camera.view);
    this.tags.update($('scene').clientWidth, $('scene').clientHeight, now);
  }

  /** Whether a unit is drawn in the last picture. */
  isDrawn(id) { const m = this.machines.get(id); return m ? m.shown : this.replay.planes.has(id) ? this.aircraft.shown(id) : this.crews?.has(id) ? this.crews.shown(id) : this.squadView.shown(id); }

  /** Put a squad's own place, the middle of its men, on what they stand on. */
  stand(id) { const { pos } = this.replay.pose(id, this.t, this.poses.get(id)); pos[2] = this._floor(pos[0], pos[1]); }

  /** What men stand on at a place: the ground, or the floor of the boat they are in. */
  _floor(x, y) { const deck = this.fleet ? this.fleet.deck(x, y, this.t) : null; return deck === null ? this.ground.height(x, y) : Array.isArray(deck) ? deck[0] : deck; }

  /** The ring round the selected machine or squad and the line to where its order sends it. */
  _pointers() {
    const { selected: id, ring, line } = this;
    ring.mesh.visible = !!id && this.isDrawn(id); line.mesh.visible = false;
    if (!ring.mesh.visible) return;
    const u = this.replay.who(id), wide = clamp(this.camera.distance * 0.004, 0.1, 3);
    let r;
    if (u.squad) {              // round the men, who are spread out
      const pose = this.replay.pose(id, this.t, this.poses.get(id)), men = this.replay.menAt(id, this.t, this.squadMen ||= {});
      pose.pos[2] = this._floor(pose.pos[0], pose.pos[1]);
      r = 3;
      for (let m = 0; m < men.n; m++) r = Math.max(r, Math.hypot(men.x[m] - pose.pos[0], men.y[m] - pose.pos[1]) + 2);
      r += wide;
    } else r = (u.plane ? u.spec.kind.span : u.spec.hull.length) * 0.5 + 1.3 + wide;
    const { pos } = this.poses.get(id);
    const over = (x, y) => [x, y, this.top.height(x, y) + 0.15];
    ring.lay((i) => { const a = i / 48 * Math.PI * 2; return over(pos[0] + r * Math.cos(a), pos[1] + r * Math.sin(a)); }, wide, true);
    const given = this.replay.order(id, this.t), order = given && given.order;
    if (!order || this.replay.condition(id, this.t).status !== 'fighting' || !this.replay.open(this.view, u.side, this.t)) return;
    const goal = this.replay.goal(this.view, order, this.t);
    if (!goal) return;
    const dx = goal[0] - pos[0], dy = goal[1] - pos[1], far = Math.hypot(dx, dy);
    if (far < r + 6) return;
    line.mesh.visible = true;
    line.mesh.material.color.set(order.action === 'attack' || order.action === 'strike' ? '#ff6b52' : this.accent);
    const from = r / far, to = 1 - (order.target ? 6 : 1) / far;
    line.lay((i) => { const k = from + (to - from) * i / 59; return over(pos[0] + dx * k, pos[1] + dy * k); }, wide * 0.6);
  }

  // ---- what stands around the field, ten times a second -----------------------------------------------------

  _writePaper() {
    const { t, replay, store } = this, round = replay.round(t), running = store.manifest.status === 'running';
    for (const side of this.sides) side.update(t, this.selected, this.view);
    this.unitPanel.update(t, !!this.selected && this.camera.follow === this.selected, this.view);
    if (document.activeElement !== $('slider') || this.playing) $('slider').value = String(t);
    const known = this.lines && this.lines.length;
    if (t > this.seen) this.seen = t;
    if (known === 1 && replay.over(this.seen)) this._strip();       // the end: the other side's strength is no secret any more
    this.strip.move(t, this.seen);
    ['a', 'b'].forEach((side, i) => {
      if (replay.open(this.view, side, t)) { const { count, cost } = replay.strength(side, t); this.score.side(i, String(cost), `points left, ${count} of ${this.sides[i].rows.size} units`, cost); }
      else { const n = this.sides[i].known || {}; this.score.side(i, '', `${n.seen || 0} in sight, ${n.wreck || 0} knocked out`, null); }
    });
    const total = running ? `${store.latest} so far` : `${replay.rounds.length}`, auto = $('speed').value === 'auto' && this.playing ? Math.round(this.rate) : 1;
    this.score.middle(clock(t), !round ? 'waiting for round 1' : auto > 1 ? `quiet, ${auto}x speed` : `round ${round.n} of ${total}`);
    $('b-play').classList.toggle('playing', this.playing);
    $('b-play').setAttribute('aria-label', this.playing ? 'Pause' : 'Play');
    this.feed.update(t, this.view);
    if ($('log').hidden) $('b-log').setAttribute('aria-pressed', 'false');
    const hill = replay.hillAt(t), over = replay.outcome && t >= replay.outcome.t - 0.05;
    const need = (store.parts.end && store.parts.end.hill_s) || HILL_S;
    $('hillbox').hidden = !hill.side || over || !$('intro').hidden;
    if (hill.side) {
      $('hillbox').style.setProperty('--nc', this.colors[hill.side]);
      $('hillbox').classList.toggle('stopped', !!hill.stopped);
      $('hillbox').lastElementChild.style.width = `${Math.min(100, hill.clock / need * 100).toFixed(1)}%`;
      put($('hillbox').firstElementChild, hill.stopped ? `${replay.shown(this.view, hill.stopped, t) ? hill.stopped : 'An unseen squad'} stops ${replay.sides[hill.side].name}’s hill clock at ${Math.floor(hill.clock)} of ${need} s`
        : `${replay.sides[hill.side].name} holds the hill, ${Math.floor(hill.clock)} of ${need} s`);
    }
    if (!over) this.read = false;
    $('outcome').hidden = !over || this.read;
    const wait = t >= replay.end - 0.01 && !over;
    $('waiting').hidden = !(wait && (running || !store.complete));
    put($('waiting'), store.complete ? 'Waiting for the next round' : 'Loading');
    this._chips();
  }

  _chips() {
    const status = String(this.store.manifest.status || 'unknown'), reason = this.store.manifest.abort_reason;
    if (status === this.chipKey) return;
    this.chipKey = status;
    clear($('chips')).append(...(status === 'finished' ? [] : [h('span', { class: `chip status-${status.replace(/[^a-z]/g, '')}` }, status === 'running' ? h('span', { class: 'live-dot' }) : null, status === 'running' ? 'Live' : status)]));
    if (status === 'aborted') showError(`This battle was aborted${reason ? ': ' + reason : '.'}`);
    else if ($('error').textContent.startsWith('This battle was aborted')) showError('');      // it was taken up again
  }
}

// ---------------------------------------------------------------------------------------

/**
 * One picture for the list of runs (../covers.js): one of the first machines to fire, as it fires or just after. Nothing of how it
 * ends. Which machine, from where and when goes by the name of the run, so that the list is not the same picture many times over.
 */
async function cover(battle) {
  const { store, replay, camera, renderer } = battle, shots = [], few = Math.min(4, replay.units.size), chance = [...store.runId].reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 7);
  const gather = (among) => { for (const e of replay.events) if (e.type === 'shot' && Array.isArray(e.vel) && among.has(e.unit) && shots.length < few && !shots.some((o) => o.unit === e.unit)) shots.push(e); };
  store.onRound = () => { gather(replay.units); if (shots.length >= few || (shots.length && replay.rounds.length >= 4)) throw new Error('enough'); };          // the rounds after that are not needed
  await store.loadRounds().catch((e) => { if (!shots.length) throw e; });
  if (!shots.length) gather(replay.squads);
  const views = [[0.75, 16, 0.15], [2.5, 19, 0.2], [-0.6, 24, 0.22], [-2.35, 17, 0.17], [1.5, 21, 0.12], [-1.4, 28, 0.26]], fixed = [...(store.arena.trees || []), ...(store.arena.houses || []).map((o) => [o.x, o.y])], after = [0.05, 0.6, 1.6][chance % 3];
  let best = null;
  for (let i = 0; i < Math.max(1, shots.length) * views.length && !(best && best.free); i++) {
    const shot = shots.length ? shots[(chance + i) % shots.length] : null, [turn, distance, pitch] = views[((chance >>> 3) + i) % views.length];
    const id = shot ? shot.unit : replay.units.keys().next().value, later = shot ? shot.t + after : 0, t = replay.condition(id, later).status === 'fighting' ? later : shot ? shot.t + 0.05 : 0, { pos: [x, y] } = replay.pose(id, t), yaw = (shot ? Math.atan2(shot.vel[1], shot.vel[0]) : 0) + turn;
    const others = [...replay.units.keys()].filter((k) => k !== id).map((k) => replay.pose(k, t).pos);
    const free = ![...fixed, ...others].some(([p, q]) => { const along = clamp((p - x) * Math.cos(yaw) + (q - y) * Math.sin(yaw), 0, distance + 4); return Math.hypot(p - x - along * Math.cos(yaw), q - y - along * Math.sin(yaw)) < 6; });
    if (free || !best) best = { free, t, x, y, distance, yaw, pitch };
  }
  battle.t = best.t;
  camera.go(best.x, best.y, best.distance); camera.wantYaw = best.yaw; camera.wantPitch = best.pitch; camera.settle();
  renderer.setPixelRatio(1); battle._resize();
  battle._sync(); battle.draw(0); battle.draw(0.016);
  const blob = await new Promise((done) => renderer.domElement.toBlob(done, 'image/jpeg', 0.84));
  window.parent.postMessage({ cover: store.runId, blob }, location.origin);
}

async function main() {
  const runId = params.get('run');
  if (!runId) { location.replace('../index.html?picker=1'); return; }
  const store = new BattleStore(runId);
  try {
    await store.load();
  } catch (e) {
    showError(`Could not open battle "${runId}": ${e.message}`);
    return;
  }
  const battle = new Battle(store);
  window.battle = battle;                // handy for poking at from the console
  // Mortar and machine gun teams are drawn by code of their own, which a battle without them does not load.
  if ([...store.replay.squads.values()].some((q) => q.weapon)) {
    try {
      battle.Crews3D = (await import('./crews.js')).Crews3D;
    } catch (e) {
      showError(`The mortar and machine gun teams cannot be drawn: ${e.message}`);
      console.error(e);
    }
  }
  try {
    document.body.classList.toggle('cover', params.get('cover') === '1');
    battle.start();
  } catch (e) {
    showError(`The 3D picture could not start: ${e.message}`);
    console.error(e);
    return;
  }
  if (params.get('cover') === '1') { battle.renderer.setAnimationLoop(null); await cover(battle).catch((e) => { window.parent.postMessage({ cover: runId, blob: null }, location.origin); console.warn(e); }); return; }
  if (params.has('speed') && [...$('speed').options].some((o) => o.value === params.get('speed'))) $('speed').value = params.get('speed');
  battle.wholeField(); battle.camera.settle();
  const live = store.running, wanted = params.has('t') ? Number(params.get('t')) || 0 : null, unit = params.get('unit');
  store.onRound = () => {                // once: go where the address says, or to the newest round of a live battle
    const { replay } = battle;
    if (battle.placed || (wanted !== null ? replay.end < wanted && !store.complete : live && !store.complete)) return;
    battle.placed = true;
    if (params.get('autoplay') === '1' || (live && wanted === null)) battle.playing = true;
    if (params.get('autoplay') !== '1' && wanted === null && !live && !unit) battle.intro();
    battle.seek(wanted ?? (live && replay.rounds.length ? replay.rounds[replay.rounds.length - 1].t : 0));
    if (unit && replay.who(unit)) { battle.visit(unit); battle.draw(0); battle.camera.settle(); }
  };
  const load = async () => {
    if (store.loading) return;           // the last call is still at it
    try { await store.loadRounds(); showLoadError(''); } catch (e) { showLoadError(e.message); }
  };
  let failures = 0;
  const showLoadError = (text) => {      // a file may be a moment late; only say so if it stays away
    failures = text ? failures + 1 : 0;
    if (failures === 3) showError(`A round could not be loaded (${text}). Still trying.`);
    else if (!failures && $('error').textContent.startsWith('A round could not')) showError('');
  };
  await load();
  const timer = setInterval(async () => {
    if (store.manifest.status === 'finished' && store.complete) { clearInterval(timer); return; }
    try { if (store.manifest.status !== 'finished') await store.refresh(); } catch (e) { return; /* try again next time */ }
    await load();
  }, POLL_MS);
}

main();
