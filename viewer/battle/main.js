// The battle page: one clock drives everything on it. Each picture is the field,
// the machines, the effects and the paper, all asked for the same moment.

import * as THREE from '../vendor/three.module.min.js';
import { h, s, clear, clamp, safeColor } from '../util.js';
import { BattleStore } from './data.js';
import { Ground, clock, lastAt } from './replay.js';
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
import { SidePanel, UnitPanel, hitWord, put, renderOutcome, squadKind, story, watchFrom } from './panels.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const POLL_MS = 2000, PAPER_MS = 100, HILL_S = 60, CLOSE = 26, CLOSE_PLANE = 48;
const MARK_FROM = 55, MARK_FULL = 110;      // metres from the camera: a squad's symbol fades in between them
const GLYPHS = {      // what is on a squad's symbol: rifles a cross, rockets a pointed shell, an anti-tank rifle a long bar with its bipod
  rifles: ['M2 2L22 14', 'M22 2L2 14'],
  rockets: ['M5 14L12 3L19 14', 'M12 3L12 14'],
  at_rifle: ['M3 8L21 8', 'M16 8L13 14', 'M16 8L19 14'],
};

/** The symbol of a squad, the same size on the screen however far off: its side's colour, its kind, and a bar of the men up. */
function squadMark(kind) {
  const bar = s('rect', { class: 'up', x: 1, y: 18, height: 3, width: 22 });
  const svg = s('svg', { class: 'mk', viewBox: '-1 -1 26 24', width: 26, height: 24 },
    s('rect', { class: 'flag', x: 0, y: 0, width: 24, height: 16 }), GLYPHS[kind].map((d) => s('path', { class: 'glyph', d })),
    s('rect', { class: 'of', x: 1, y: 18, height: 3, width: 22 }), bar, s('path', { class: 'struck', d: 'M-1 17L25 -1' }));
  return { svg, bar, key: '', fade: -1 };
}

/** Over a plane's name: one from above. */
function planeMark() { return s('svg', { class: 'mk pl', viewBox: '0 0 24 18', width: 22, height: 16 }, s('path', { d: 'M12 0L13.6 6L24 10V12L13.6 10.5L13 15L16 17V18H8V17L11 15L10.4 10.5L0 12V10L10.4 6Z' })); }

function showError(text) { $('error').hidden = !text; $('error').textContent = text || ''; }

class Battle {
  constructor(store) {
    this.store = store;
    this.replay = store.replay;
    this.replay.places = store.arena.places;
    this.replay.works = store.arena.works || [];
    this.t = 0; this.playing = false; this.selected = null; this.names = true;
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
    this.aircraft = new Aircraft(this.scene, this.replay, this.ground, this.colors);
    for (const id of [...this.replay.squads.keys(), ...this.replay.planes.keys()]) this.poses.set(id, { pos: [0, 0, 0], rot: [1, 0, 0, 0] });
    this.works = new Works3D(this.scene, this.replay, this.ground, this.store.arena, this.field.land);
    this.effects = new Effects(this.scene, this.replay, this.ground, this.machines);
    this.effects.view = this.field.view = this.view;
    if (this.store.arena.sea) { this.fleet = new Fleet(this.scene, this.replay, this.store.arena, this.ground, this.machines); this.fleet.view = this.view; this.squadView.deck = (x, y, t) => this.fleet.deck(x, y, t); this.effects.level = this.store.arena.sea.level; }
    this.ring = new Ribbon(49, '#e8c987', 0.95); this.line = new Ribbon(60, '#e8c987', 0.55);
    this.ring.mesh.visible = this.line.mesh.visible = false;
    this.scene.add(this.ring.mesh, this.line.mesh);
    this._paper(); this._controls();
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
    const { replay } = this, arena = this.store.arena;
    document.title = `${arena.name} - Frontlines battle`;
    $('runtitle').textContent = `${arena.name} · ${this.store.runId}`;
    this.sides = ['a', 'b'].map((side) => new SidePanel($(`side-${side}`), replay, side, this.colors[side], (id) => this.visit(id)));
    this.unitPanel = new UnitPanel($('unit'), replay, this.colors, {
      close: () => this.select(null), follow: () => this.toggleFollow(), jump: (t) => { this.seek(t); if (this.selected) this.visit(this.selected); } });
    const labels = clear($('labels'));
    this.tags = new Map();
    for (const u of [...replay.units.values(), ...replay.squads.values(), ...replay.planes.values()]) {
      const mark = u.squad ? squadMark(squadKind(u)) : null;
      const word = h('i'), tag = h('button', { type: 'button', class: 'tag', tabindex: '-1', style: { '--nc': this.colors[u.side] }, onclick: () => (u.squad || u.plane ? this.visit(u.id) : this.select(u.id)) }, word, mark && mark.svg, u.plane && planeMark(), h('b', null, u.id));
      labels.appendChild(tag); this.tags.set(u.id, { tag, word, mark });
    }
    this.places = arena.places.map((p) => {
      const el = h('span', { class: `place ${p.kind === 'hill' ? 'hill' : ''}` }, p.name);
      const up = p.kind === 'wood' ? 14 : p.kind === 'house' ? 11 : 5;
      labels.prepend(el);
      return { el, at: new THREE.Vector3(p.x, p.y, this.top.height(p.x, p.y) + up) };
    });
  }

  _controls() {
    const blur = (fn) => (e) => { fn(e); e.currentTarget.blur(); };
    $('b-play').onclick = blur(() => this.togglePlay());
    $('b-prev').onclick = blur(() => this.stepRound(-1));
    $('b-next').onclick = blur(() => this.stepRound(1));
    $('b-map').onclick = blur(() => this.wholeField());
    $('speed').onchange = (e) => e.target.blur();
    const names = { both: 'Both sides', a: this.replay.sides.a.name, b: this.replay.sides.b.name }, words = { both: 'Both sides together', a: `As ${names.a} knows it`, b: `As ${names.b} knows it` };
    this.radios = ['both', 'a', 'b'].map((v) => h('input', { type: 'radio', name: 'view', value: v, checked: v === this.view, onchange: (e) => { if (e.target.checked) this.setView(v); } }));
    clear($('views')).append('View (V) ', ...['both', 'a', 'b'].map((v, i) => h('label', { title: words[v], style: v === 'both' ? {} : { '--nc': this.colors[v] } }, this.radios[i], h('span', null, names[v]))));
    $('names').onchange = blur((e) => { this.names = e.target.checked; });
    $('slider').addEventListener('input', (e) => this.seek(Number(e.target.value)));
    this.camera.onLetGo = () => this.paperNow();
    this.camera.onClick = (e) => { const id = this._pick(e); if (id && !this.replay.units.has(id)) this.visit(id); else this.select(id); };       // a click on a man follows his squad
    window.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target && /^(SELECT|TEXTAREA)$/.test(e.target.tagName))) return;
      if (e.target && e.target.type === 'radio' && /^Arrow/.test(e.key)) return;          // the view's own keys
      const act = { ' ': () => this.togglePlay(), ArrowLeft: () => this.seek(this.t - 2), ArrowRight: () => this.seek(this.t + 2),
        PageUp: () => this.stepRound(-1), PageDown: () => this.stepRound(1), Home: () => this.seek(0), End: () => this.seek(this.replay.end),
        f: () => this.toggleFollow(), h: () => this.wholeField(), Escape: () => this.select(null),
        n: () => { this.names = !this.names; $('names').checked = this.names; },
        v: () => this.setView({ both: 'a', a: 'b', b: 'both' }[this.view]) }[e.key];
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
    if (man && (!hit || man.distance < hit.distance)) { const o = this.squadView.owner(man.object === this.squadView.sides.a.body ? 'a' : 'b', man.instanceId); if (o) return o.squad; }
    return hit ? hit.object.userData.unit : null;
  }

  get speed() { return Number($('speed').value) || 1; }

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
    for (const r of this.radios) r.checked = r.value === view;
    if (this.selected && !this.knows(this.selected)) this.select(null);
    this.newsKey = null; this._marks(); this.paperNow(); this._address();
  }

  select(id) {
    if (id && !this.knows(id)) id = null;
    if (!id && this.camera.follow) this.camera.follow = null;
    if (id && this.camera.follow && this.camera.follow !== id) this.camera.follow = id;
    this.selected = id;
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
    if (this.camera.follow === this.selected) this.camera.follow = null; else this.visit(this.selected);
    this.paperNow();
  }

  wholeField() {
    const size = this.store.arena.size;
    this.camera.follow = null;
    this.camera.go(size / 2, size * 0.47, 900); this.camera.wantPitch = 0.72; this.camera.wantYaw = -Math.PI / 2;
    this.paperNow();
  }

  // ---- the clock ----------------------------------------------------------------------

  seek(t) { this.t = clamp(t, 0, this.replay.end); $('slider').value = String(this.t); this.paperNow(); this._address(); }

  stepRound(d) {
    const { rounds } = this.replay;
    if (!rounds.length) return;
    const i = Math.max(0, rounds.findLastIndex((r) => r.t <= this.t + 0.01)), at = rounds[i];
    const into = (r) => (r.t ? r.t + 0.1 : 0);       // the exact moment still belongs to the round before
    if (d > 0) this.seek(i + 1 < rounds.length ? into(rounds[i + 1]) : this.replay.end);
    else this.seek(this.t > at.t + 1 || i === 0 ? into(at) : into(rounds[i - 1]));
  }

  togglePlay() {
    this.playing = !this.playing;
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
    renderOutcome($('outcome'), replay, this.colors);
    this._marks();
    $('slider').max = String(replay.end);
    this.paperNow();
  }

  _marks() {
    const { replay } = this, svg = clear($('marks')), end = replay.end || 1, x = (t) => (t / end * 1000).toFixed(1);
    const line = (t, y1, y2, cls, color) => svg.appendChild(s('line', { x1: x(t), x2: x(t), y1, y2, class: cls, stroke: color }));
    const { view } = this, one = view === 'a' || view === 'b';
    for (const r of replay.rounds) if (r.t > 0) line(r.t, 0, 20, 'rd');
    for (const e of replay.events) {
      if (e.type === 'shot' && replay.shown(view, e.unit, e.t)) line(e.t, 13, 20, 'sh');
      else if (e.type === 'sea' && e.what === 'torpedo' && replay.shown(view, e.unit, e.t)) line(e.t, 10, 20, 'sh');
      else if (e.type === 'status' && replay.who(e.unit) && (!one || replay.who(e.unit).side === view)) line(e.t, 2, 18, 'kl', this.colors[replay.who(e.unit).side]);
    }
    if (one) {       // an enemy is out when it is known to be, which may be after it was
      for (const u of [...replay.units.values(), ...replay.squads.values(), ...replay.planes.values()]) {
        const k = u.side === view ? null : replay.sight(view, u.id, Infinity);
        if (k && k.state === 'wreck') line(k.since, 2, 18, 'kl', this.colors[u.side]);
      }
    }
  }

  _tick(now) {
    const dt = Math.min(0.25, (now - (this.before ?? now)) / 1000);
    this.before = now;
    try {
      this._sync();
      if (this.playing) {
        this.t = Math.min(this.replay.end, this.t + dt * this.speed);
        if (this.t >= this.replay.end && !this.store.running && this.store.complete) { this.playing = false; this._address(); this.paperNow(); }
      }
      this.draw(dt);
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

  draw(dt) {
    const { t, replay, camera } = this;
    for (const [id, m] of this.machines) {
      const pose = replay.pose(id, t, this.poses.get(id)), u = replay.units.get(id), shot = u.shots[lastAt(u.shots, t)];
      m.show(replay.drawn(this.view, id, t));
      if (m.shown) m.update(t, pose, replay.condition(id, t), shot ? t - shot.t : 99, this.effects.flight(id, t), !!replay.ducking(id, t), replay.use(id, t, this.use));
    }
    this.squadView.update(t, this.view, camera.distance);
    this.aircraft.update(t, this.view, this.poses);
    if (camera.follow && !this._drawn(camera.follow)) {       // out of sight: no following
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
    this._tags();
  }

  /** Whether a machine or a squad is drawn in the last picture. */
  _drawn(id) { const m = this.machines.get(id); return m ? m.shown : this.replay.planes.has(id) ? this.aircraft.shown(id) : this.squadView.shown(id); }

  /** What men stand on at a place: the ground, or the floor of the boat they are in. */
  _floor(x, y) { const deck = this.fleet ? this.fleet.deck(x, y, this.t) : null; return deck === null ? this.ground.height(x, y) : Array.isArray(deck) ? deck[0] : deck; }

  /** The ring round the selected machine or squad and the line to where its order sends it. */
  _pointers() {
    const { selected: id, ring, line } = this;
    ring.mesh.visible = !!id && this._drawn(id); line.mesh.visible = false;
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
    line.mesh.material.color.set(order.action === 'attack' || order.action === 'strike' ? '#e0563f' : '#e8c987');
    const from = r / far, to = 1 - (order.target ? 6 : 1) / far;
    line.lay((i) => { const k = from + (to - from) * i / 59; return over(pos[0] + dx * k, pos[1] + dy * k); }, wide * 0.6);
  }

  _tags() {
    const view = this.camera.view, w = $('scene').clientWidth, hh = $('scene').clientHeight, p = new THREE.Vector3();
    const place = (el, v) => {
      p.copy(v).project(view);
      const seen = p.z < 1 && Math.abs(p.x) < 1.1 && Math.abs(p.y) < 1.1;
      el.hidden = !seen;
      if (seen) el.style.transform = `translate(${((p.x + 1) * w / 2).toFixed(1)}px, ${((1 - p.y) * hh / 2).toFixed(1)}px) translate(-50%, -100%)`;
    };
    const v = new THREE.Vector3();
    for (const [id, { tag, word, mark }] of this.tags) {
      if (!this._drawn(id)) {        // not in sight: a lost enemy is a marker where it was last seen, any other is nothing
        const k = this.replay.sight(this.view, id, this.t);
        if (k.state !== 'lost' || !k.pos) { tag.hidden = true; continue; }
        place(tag, v.set(k.pos[0], k.pos[1], k.pos[2] + 2.7));
        if (mark) this._mark(mark, id, view.position.distanceTo(v), false);
        const cls = `tag lost${id === this.selected ? ' on' : ''}`;
        if (tag.className !== cls) tag.className = cls;
        put(word, `${Math.round(this.t - k.since)} s ago`); word.className = '';
        continue;
      }
      const squad = this.replay.squads.has(id), c = this.replay.condition(id, this.t), hit = squad ? null : hitWord(this.replay.who(id), this.t);
      if (squad) { const p = this.replay.pose(id, this.t, this.poses.get(id)).pos; p[2] = this._floor(p[0], p[1]); }
      const { pos } = this.poses.get(id);
      v.set(pos[0], pos[1], pos[2] + (squad ? 3 : this.replay.planes.has(id) ? 3.6 : this.replay.units.get(id).boat ? 5.5 : 2.7));
      const symbol = squad ? this._mark(mark, id, view.position.distanceTo(v), c.pinned) : 0;      // with names off the symbols stay
      if (!this.names && !hit && !symbol) { tag.hidden = true; continue; }
      place(tag, v);
      const cls = `tag${c.status !== 'fighting' ? ' out' : ''}${c.fire !== null && c.status === 'fighting' ? ' fire' : ''}${id === this.selected ? ' on' : ''}${squad && !this.names ? ' bare' : ''}${symbol > 0.5 ? ' far' : ''}`;
      if (tag.className !== cls) tag.className = cls;
      put(word, hit ? hit.text : squad && c.pinned && c.status === 'fighting' ? 'pinned' : ''); word.className = hit ? hit.result : '';
    }
    const far = this.names && this.camera.distance > 150;
    for (const { el, at } of this.places) if (far) place(el, at); else el.hidden = true;
  }

  /** A squad's symbol at `distance` from the camera: how strongly it shows (0 near by), its bar and its state. */
  _mark(mark, id, distance, pinned) {
    const fade = Math.round(clamp((distance - MARK_FROM) / (MARK_FULL - MARK_FROM), 0, 1) * 20) / 20;
    if (fade !== mark.fade) { mark.fade = fade; mark.svg.style.opacity = String(fade); mark.svg.style.display = fade ? '' : 'none'; }
    if (!fade) return 0;
    const m = this.replay.muster(id, this.t), known = this._drawn(id), out = this.replay.condition(id, this.t).status !== 'fighting';
    const key = `${known ? m.up : ''}${pinned}${out && known}`;
    if (key !== mark.key) {
      mark.key = key;
      mark.bar.setAttribute('width', String(known && m.n ? 22 * m.up / m.n : 0));
      mark.svg.setAttribute('class', `mk${pinned && !out ? ' pinned' : ''}${out && known ? ' beaten' : ''}`);
    }
    return fade;
  }

  // ---- the paper, ten times a second -----------------------------------------------------

  _writePaper() {
    const { t, replay, store } = this, round = replay.round(t), running = store.manifest.status === 'running';
    for (const side of this.sides) side.update(t, this.selected, this.view);
    this.unitPanel.update(t, !!this.selected && this.camera.follow === this.selected, this.view);
    if (document.activeElement !== $('slider') || this.playing) $('slider').value = String(t);
    const total = running ? `${store.latest} so far` : `${replay.rounds.length}`;
    put($('time'), round ? `${clock(t)} / ${clock(replay.end)} · round ${round.n} of ${total}` : 'Waiting for the first round');
    $('b-play').classList.toggle('playing', this.playing);
    $('b-play').setAttribute('aria-label', this.playing ? 'Pause' : 'Play');
    const news = story(replay, t, 5, this.view).reverse(), key = news.map((n) => n.t + n.text).join('|');
    if (key !== this.newsKey) {
      this.newsKey = key;
      clear($('story')).append(...news.map((n) => h('li', null, h('button', { type: 'button', style: { '--nc': n.side ? this.colors[n.side] : '#8a7a5a' }, title: 'Watch this',
        onclick: () => { this.seek(watchFrom(replay, n, this.view)); if (n.unit) this.visit(n.unit); } }, h('time', null, clock(n.t)), n.text))));
    }
    const hill = replay.hillAt(t), over = replay.outcome && t >= replay.outcome.t - 0.05;
    const need = (store.parts.end && store.parts.end.hill_s) || HILL_S;
    $('hillbox').hidden = !hill.side || over;
    if (hill.side) {
      $('hillbox').style.setProperty('--nc', this.colors[hill.side]);
      $('hillbox').classList.toggle('stopped', !!hill.stopped);
      put($('hillbox'), hill.stopped ? `${replay.sides[hill.side].name}'s hill clock is stopped at ${Math.floor(hill.clock)} of ${need} s by ${replay.shown(this.view, hill.stopped, t) ? hill.stopped : 'an unseen squad'}`
        : `${replay.sides[hill.side].name} holds the hill ${Math.floor(hill.clock)} of ${need} s`);
    }
    $('outcome').hidden = !over;
    const wait = t >= replay.end - 0.01 && !over;
    $('waiting').hidden = !(wait && (running || !store.complete));
    put($('waiting'), store.complete ? 'Waiting for the next round' : 'Loading');
    this._chips();
  }

  _chips() {
    const status = String(this.store.manifest.status || 'unknown'), reason = this.store.manifest.abort_reason;
    if (status === this.chipKey) return;
    this.chipKey = status;
    clear($('chips')).append(h('span', { class: `chip status-${status.replace(/[^a-z]/g, '')}` }, status === 'running' ? h('span', { class: 'live-dot' }) : null, status === 'running' ? 'LIVE' : status.toUpperCase()),
      h('a', { class: 'chip link', href: '../index.html?picker=1' }, 'All runs'));
    if (status === 'aborted') showError(`This battle was aborted${reason ? ': ' + reason : '.'}`);
    else if ($('error').textContent.startsWith('This battle was aborted')) showError('');      // it was taken up again
  }
}

// ---------------------------------------------------------------------------------------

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
  try {
    battle.start();
  } catch (e) {
    showError(`The 3D picture could not start: ${e.message}`);
    console.error(e);
    return;
  }
  if (params.has('speed') && [...$('speed').options].some((o) => o.value === params.get('speed'))) $('speed').value = params.get('speed');
  battle.wholeField(); battle.camera.settle();
  const live = store.running, wanted = params.has('t') ? Number(params.get('t')) || 0 : null, unit = params.get('unit');
  store.onRound = () => {                // once: go where the address says, or to the newest round of a live battle
    const { replay } = battle;
    if (battle.placed || (wanted !== null ? replay.end < wanted && !store.complete : live && !store.complete)) return;
    battle.placed = true;
    if (params.get('autoplay') === '1' || (live && wanted === null)) battle.playing = true;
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
