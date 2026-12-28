// Frontlines viewer: run picker, timeline, playback and wiring between the
// data store, the map and the panels.

import { h, clear, sleep, clamp, dateLabel, num, plural, safeColor } from './util.js';
import { fetchRuns, RunStore } from './data.js';
import { RunList, isBattle, leaderText, runHref } from './runs.js';
import { RunModel, buildTurnView, beliefView } from './model.js';
import { buildGeometry } from './geometry.js';
import { MapView, buildLegend } from './mapview.js';
import { renderNationPanel, renderEventLog, renderDossier, renderOutcome } from './panels.js';
import { Score } from './score.js';
import { Timeline } from './timeline.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const POLL_MS = 2000;
const NARROW = '(max-width: 1180px)';      // as in viewer.css: one column beside the map, or under it, instead of two
const narrow = () => !!window.matchMedia && window.matchMedia(NARROW).matches;

function showError(msg) {
  const el = $('error');
  el.hidden = !msg;
  el.textContent = msg || '';
}

const str = (x) => (typeof x === 'string' || typeof x === 'number' ? String(x) : '');

async function showPicker() {
  $('picker').hidden = false;
  $('runtitle').textContent = 'Choose a battle or a war to watch';
  await new RunList($('picker')).start();
}

// ---------------------------------------------------------------------------
// Game
// ---------------------------------------------------------------------------

class Game {
  constructor(store) {
    this.store = store;
    this.model = new RunModel(store.manifest, store.map, store.catalog);
    this.geom = buildGeometry(store.map);
    this.cur = -1;
    this.view = null;
    this.token = 0;
    this.playing = false;
    this.selected = null;
    this.hover = null;
    this.metric = 'strength';
    this.seen = 0;               // the last turn one has watched: what comes after it stays a secret
    this.tab = null;             // what both nation panels show under their figures
    this.read = false;           // the card about the end has been closed
    this.showAll = false;
    this.pollTimer = null;
    this.following = false; // only the user's own navigation changes this
    this.loadFailed = false;
    // Which map view is open: 'truth' or a nation id; side = truth next to a nation's view.
    const wantView = params.get('view');
    this.viewMode = wantView && this.model.nationIds.includes(wantView) ? wantView : 'truth';
    this.side = params.get('side') === '1';
    this.sideNation = this.viewMode !== 'truth' ? this.viewMode : this.model.nationIds[0];
    this.mapB = null;
  }

  async start() {
    const { store, model } = this;
    document.title = `Frontlines - ${store.runId}`;
    document.body.classList.add('app');
    for (const id of ['game', 'controls', 'b-runs', 'b-help']) $(id).hidden = false;
    this.buildPage();

    this.mapView = new MapView($('mapframe'), model, this.geom, this.mapHandlers(() => this.mapView, () => this.mapB), { prefix: 't' });
    $('mapframe').prepend(this.mapView.svg);
    this.tagA = h('div', { class: 'maptag', hidden: true });
    $('mapframe').appendChild(this.tagA);
    buildLegend($('legend'), model, h);
    this.buildViewBar();

    this.bindControls();
    store.onSummary = () => this.scheduleStrip();
    this.updateChips();

    const latest = store.latest;
    const running = store.manifest.status === 'running';
    const wanted = params.has('turn') ? clamp(parseInt(params.get('turn'), 10) || 0, 0, latest) : null;
    const startTurn = wanted !== null ? wanted : running ? latest : 0;
    this.setSliderMax();
    this.following = running && startTurn >= latest;
    await this.showTurn(startTurn);
    store.prefetch();
    if (params.get('autoplay') === '1') this.play();
    this.startPolling();
  }

  // ---- the page round the map -------------------------------------------------
  buildPage() {
    const { model } = this, ids = model.nationIds.slice(0, 2), by = (id) => leaderText(model.nation(id).leader).replace(/^local model /, '');
    this.score = ids.length < 2 ? null : new Score($('score'), ids.map((id, i) => ({ name: model.nationName(id), by: by(id), color: safeColor(model.nationColor(id)), title: 'Show or hide its panel', onclick: () => this.togglePanel(i) })));
    this.strip = new Timeline($('track'), $('slider'), (x) => this.stripText(Math.round(x)));
    this.sideButtons = [['log', 'Dispatches'], ...ids.map((id, i) => [`np-${i}`, model.nationName(id)])].map(([key, label], i) => {
      const b = h('button', { type: 'button', style: i ? { '--nc': safeColor(model.nationColor(ids[i - 1])) } : null }, i ? h('span', { class: 'sw' }) : null, label);
      b.onclick = () => this.showSide(key);
      $('side-tabs').appendChild(b);
      return [key, b];
    });
    this.showSide('log');
  }

  /** In a narrow window: which of the three stands beside the map. */
  showSide(key) {
    $('game').dataset.show = key;
    for (const [k, b] of this.sideButtons) { b.classList.toggle('on', k === key); b.setAttribute('aria-pressed', String(k === key)); }
  }

  /** A nation's panel: folded away in a wide window, chosen in a narrow one. */
  togglePanel(i) {
    if (narrow()) { this.showSide($('game').dataset.show === `np-${i}` ? 'log' : `np-${i}`); return; }
    $('game').classList.toggle(`no-${i}`);
  }

  togglePanels() {
    if (narrow()) return;
    const cls = $('game').classList, shut = cls.contains('no-0') && cls.contains('no-1');
    for (const c of ['no-0', 'no-1']) cls.toggle(c, !shut);
  }

  toggleKey() { $('legend-box').hidden = !$('legend-box').hidden; $('b-key').setAttribute('aria-pressed', String(!$('legend-box').hidden)); }
  toggleHelp() { $('help').hidden = !$('help').hidden; }

  // ---- maps and views -------------------------------------------------------
  /** Handlers for one MapView; `mine` and `other` return the two instances. */
  mapHandlers(mine, other) {
    const both = () => [mine(), other()].filter(Boolean);
    return {
      onHover: (rid) => { this.hover = rid; for (const m of both()) m.setHover(rid); this.updateDossier(); },
      onSelect: (rid) => {
        this.selected = rid && rid !== this.selected ? rid : null;
        for (const m of both()) m.setSelected(this.selected);
        this.updateDossier();
      },
      onBattle: (seq) => this.focusLogRow(seq),
      // Linked zoom and pan. A map still being built (mine() not set yet) must not push its default view onto the other.
      onViewChange: (v) => { const o = other(); if (mine() && o && !o.svg.parentNode.hidden) o.setViewBox(v); },
    };
  }

  /** The second map (right-hand side of side by side), built on first use. */
  ensureMapB() {
    if (this.mapB) return;
    const frame = h('div', { class: 'mapframe', id: 'mapframe2', hidden: true });
    this.mapB = new MapView(frame, this.model, this.geom, this.mapHandlers(() => this.mapB, () => this.mapView), { prefix: 'u' });
    this.tagB = h('div', { class: 'maptag' });
    this.dossierB = h('aside', { class: 'dossier', hidden: true });
    frame.append(this.mapB.svg, this.tagB, this.dossierB);
    $('maps').appendChild(frame);
  }

  buildViewBar() {
    const seg = $('viewseg');
    this.viewButtons = new Map();
    const add = (key, label, nid) => {
      const b = h('button', { type: 'button', title: `${nid ? 'Only what this nation knew' : 'Everything that was there'} (V)` },
        nid ? h('span', { class: 'sw', style: { '--nc': safeColor(this.model.nationColor(nid)) } }) : null, label);
      b.onclick = () => { this.chooseView(key); b.blur(); };
      seg.appendChild(b);
      this.viewButtons.set(key, b);
    };
    add('truth', 'As it was');
    for (const nid of this.model.nationIds.slice(0, 2)) add(nid, `As ${this.model.nationName(nid)} knew it`, nid);
    $('v-side').onclick = (e) => { this.toggleSide(); e.currentTarget.blur(); };
  }

  chooseView(key) {
    if (key === 'truth') { this.viewMode = 'truth'; this.side = false; } else { this.viewMode = key; this.sideNation = key; }
    this.afterViewChange();
  }

  toggleSide() {
    this.side = !this.side;
    if (this.side && this.viewMode !== 'truth') this.sideNation = this.viewMode;
    this.afterViewChange();
  }

  cycleView() {
    const keys = ['truth', ...this.model.nationIds.slice(0, 2)];
    const cur = this.side ? this.sideNation : this.viewMode;
    this.side = false;
    this.chooseView(keys[(keys.indexOf(cur) + 1) % keys.length]);
  }

  afterViewChange() {
    this.syncUrl();
    if (this.view) { this.renderMaps(); this.renderPanels(); this.renderLog(); this.updateDossier(); this.updateHeader(); this.renderStrip(); }
  }

  syncUrl() {
    const q = new URLSearchParams(location.search);
    if (this.viewMode === 'truth') q.delete('view'); else q.set('view', this.viewMode);
    if (this.side) q.set('side', '1'); else q.delete('side');
    const qs = q.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
  }

  /** The nation whose belief view is the only map shown (panels follow it), or null. */
  get lens() { return this.view && this.view.hasBeliefs && !this.side && this.viewMode !== 'truth' ? this.viewMode : null; }

  /** Everything per-map for the turn now shown: [{ view, tag }] for the left and (side by side) right map. */
  plan() {
    const { model, view } = this;
    if (!view.hasBeliefs) return [{ view, tag: null }];
    const tagOf = (nid) => `As ${model.nationName(nid)} knew it`;
    const bv = (nid) => beliefView(model, view, nid) || view;
    if (this.side) return [{ view, tag: 'As it was' }, { view: bv(this.sideNation), tag: tagOf(this.sideNation) }];
    if (this.viewMode === 'truth') return [{ view, tag: 'As it was' }];
    return [{ view: bv(this.viewMode), tag: tagOf(this.viewMode) }];
  }

  renderMaps() {
    const view = this.view;
    const fog = view.hasBeliefs;
    $('viewseg').hidden = $('v-side').hidden = !fog;
    $('legend').querySelector('.lg-fog').hidden = !fog;
    $('legend').querySelector('.lg-eco').hidden = !view.hasEconomy;
    const sea = $('legend').querySelector('.lg-sea');
    if (sea) sea.hidden = !(view.hasShips && this.model.zones.size);
    const dep = $('legend').querySelector('.lg-dep');
    if (dep) dep.hidden = !view.hasEconomy;
    const plan = this.plan();
    const sideOn = plan.length > 1;
    if (sideOn) this.ensureMapB();
    if (this.mapB) this.mapB.svg.parentNode.hidden = !sideOn;
    $('maps').classList.toggle('side', sideOn);
    this.tagA.hidden = !sideOn;
    this.tagA.textContent = plan[0].tag || '';
    const effective = fog ? (this.side ? this.sideNation : this.viewMode) : 'truth';
    for (const [key, b] of this.viewButtons) {
      const on = key === 'truth' ? !this.side && effective === 'truth' : effective === key;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', String(on));
    }
    $('v-side').setAttribute('aria-pressed', String(sideOn));
    $('vb-note').textContent = fog && !sideOn && plan[0].tag !== 'As it was' ? 'The dispatches tell the true story, except the other side’s generals and adviser.' : '';
    this.mapView.render(plan[0].view);
    this.mapView.setSelected(this.selected);
    if (sideOn) {
      this.mapB.setViewBox(this.mapView.view);
      this.tagB.textContent = plan[1].tag;
      this.mapB.render(plan[1].view);
      this.mapB.setSelected(this.selected);
      this.mapB.setHover(this.hover);
    }
    this.truthMap = plan[0].tag === 'As it was' || !fog ? this.mapView : null;
  }

  // ---- controls -----------------------------------------------------------
  bindControls() {
    const blur = (fn) => (e) => { fn(e); if (e && e.currentTarget && e.currentTarget.blur) e.currentTarget.blur(); };
    $('b-first').onclick = blur(() => this.goto(0));
    $('b-prev').onclick = blur(() => this.step(-1));
    $('b-next').onclick = blur(() => this.step(1));
    $('b-last').onclick = blur(() => this.goto(this.store.latest));
    $('b-play').onclick = blur(() => this.togglePlay());
    $('slider').addEventListener('input', (e) => this.goto(parseInt(e.target.value, 10)));
    $('speed').addEventListener('change', (e) => e.target.blur());
    $('zin').onclick = () => this.mapView.zoomBy(0.75);
    $('zout').onclick = () => this.mapView.zoomBy(1 / 0.75);
    $('zreset').onclick = () => this.mapView.resetView();
    $('log-all').addEventListener('change', (e) => { this.showAll = e.target.checked; this.renderLog(); });
    $('m-strength').onclick = () => this.setMetric('strength');
    $('m-regions').onclick = () => this.setMetric('regions');
    $('b-key').onclick = blur(() => this.toggleKey()); $('b-key-x').onclick = () => this.toggleKey();
    $('b-help').onclick = blur(() => this.toggleHelp()); $('b-help-x').onclick = () => this.toggleHelp();
    window.addEventListener('resize', () => this.scheduleStrip());

    document.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.target && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.target.type !== 'range' && e.target.tagName !== 'SELECT') return;
      const act = { ArrowLeft: () => this.step(-1), ArrowRight: () => this.step(1), ' ': () => this.togglePlay(),
        Home: () => this.goto(0), End: () => this.goto(this.store.latest),
        v: () => this.view && this.view.hasBeliefs && this.cycleView(),
        s: () => this.view && this.view.hasBeliefs && this.toggleSide(),
        k: () => this.toggleKey(), p: () => this.togglePanels(), '?': () => this.toggleHelp(),
        Escape: () => this.escape() }[e.key.length === 1 ? e.key.toLowerCase() : e.key];
      if (!act) return;
      e.preventDefault();
      act();
    });
    document.addEventListener('keyup', (e) => { if (e.key === ' ') e.preventDefault(); });
  }

  /** Esc closes what is open, the topmost first. */
  escape() {
    if (!$('help').hidden) this.toggleHelp();
    else if (!$('outcome').hidden) this.closeOutcome();
    else if (!$('legend-box').hidden) this.toggleKey();
    else if (this.selected) { this.selected = null; for (const m of [this.mapView, this.mapB]) if (m) m.setSelected(null); this.updateDossier(); }
  }

  setMetric(m) {
    this.metric = m;
    $('m-strength').classList.toggle('on', m === 'strength');
    $('m-regions').classList.toggle('on', m === 'regions');
    this.renderStrip();
  }

  setSliderMax() {
    const sl = $('slider');
    sl.max = String(this.store.latest);
  }

  get speed() { return parseFloat($('speed').value) || 1; }

  // ---- navigation ---------------------------------------------------------
  async goto(n) {
    this.pause();
    n = clamp(n, 0, this.store.latest);
    this.following = n >= this.store.latest;
    await this.showTurn(n);
  }

  async step(d) {
    this.pause();
    const n = clamp(this.cur + d, 0, this.store.latest);
    this.following = n >= this.store.latest;
    await this.showTurn(n);
  }

  togglePlay() { this.playing ? this.pause() : this.play(); }

  async play() {
    if (this.playing) return;
    this.playing = true;
    const my = this.playback = (this.playback || 0) + 1, going = () => this.playing && my === this.playback;   // one that was paused ends, though play was pressed again since
    this.updatePlayButton();
    const store = this.store;
    if (this.cur >= store.latest && store.manifest.status !== 'running') await this.showTurn(0);
    let failures = 0;
    while (going()) {
      if (this.cur < store.latest) {
        const next = this.cur + 1;
        if (next + 1 <= store.latest) store.getTurn(next + 1).catch(() => {}); // warm the next one
        const ok = await this.showTurn(next, true);
        if (!going()) break;
        if (ok) {
          failures = 0;
          this.following = this.cur >= store.latest;
          await sleep(900 / this.speed);
        } else if (this.loadFailed) {
          failures += 1;
          if (failures >= 3) {
            showError(`Playback stopped: turn ${next} failed to load ${failures} times. Press play to try again.`);
            break;
          }
          await sleep(Math.min(8000, 700 * 2 ** failures)); // back off: 1.4 s, 2.8 s
        }
      } else if (store.manifest.status === 'running') {
        await sleep(400);
      } else {
        break;
      }
    }
    if (my !== this.playback) return;
    this.playing = false;
    this.updatePlayButton();
  }

  pause() {
    if (!this.playing && !this.revealing) return;
    this.playing = false;
    this.updatePlayButton();
    this.finishReveal();
  }

  updatePlayButton() {
    const b = $('b-play');
    b.classList.toggle('playing', this.playing);
    b.setAttribute('aria-label', this.playing ? 'Pause' : 'Play');
  }

  // ---- showing a turn -------------------------------------------------------
  /** Returns true if this call's turn is the one now displayed. */
  async showTurn(n, reveal = false) {
    const my = ++this.token;
    this.finishReveal();
    let turn, prev = null;
    this.loadFailed = false;
    try {
      [turn, prev] = await Promise.all([
        this.store.getTurn(n),
        n > 0 ? this.store.getTurn(n - 1).catch(() => null) : null,
      ]);
    } catch (e) {
      if (my === this.token) { this.loadFailed = true; showError(`Could not load turn ${n}: ${e.message}`); }
      return false;
    }
    if (my !== this.token) return false;
    showError('');
    if (n !== this.cur) this.read = false;
    this.cur = n;
    this.seen = Math.max(this.seen, n);
    this.view = buildTurnView(this.model, turn, prev);
    this.render();
    if (reveal) { $('outcome').hidden = true; await this.runReveal(my); }
    if (my === this.token) this.showOutcome();
    return my === this.token;
  }

  render() {
    const { model, view } = this;
    this.renderMaps();
    this.renderPanels();
    this.renderLog();
    this.updateDossier();
    this.updateHeader();
    this.renderStrip();
    renderOutcome($('outcome'), model, view.outcome, { close: () => this.closeOutcome(), again: () => { this.goto(0).then(() => this.play()); } });
    this.showOutcome();
  }

  showOutcome() { $('outcome').hidden = !this.view.outcome || this.read; this.updateChips(); }
  closeOutcome() { this.read = true; this.showOutcome(); }

  renderPanels() {
    const { model, store, view } = this;
    model.nationIds.slice(0, 2).forEach((nid, i) => {
      renderNationPanel($(`np-${i}`), { model, store, view, nid, lens: this.lens, tab: this.tab, onTab: (key) => { this.tab = key; this.renderPanels(); } });
    });
  }

  renderLog() {
    if (!this.view) return;
    $('log-title').textContent = this.view.n === 0 ? 'Dispatches before the war' : `Dispatches of turn ${this.view.n}`;
    renderEventLog($('log'), this.model, this.view, { showAll: this.showAll, lens: this.lens });
  }

  updateDossier() {
    const rid = this.hover || this.selected;
    const close = () => {
      this.selected = null; this.mapView.setSelected(null);
      if (this.mapB) this.mapB.setSelected(null);
      this.updateDossier();
    };
    const pairs = [[$('dossier'), this.mapView]];
    if (this.mapB && !this.mapB.svg.parentNode.hidden) pairs.push([this.dossierB, this.mapB]);
    for (const [el, map] of pairs) {
      renderDossier(el, this.model, map.lastView || this.view, rid, rid && rid === this.selected, close);
    }
  }

  /** How strong a nation is as far as the view goes: {strength, known}. `known` is false for an enemy only partly seen. */
  strengthOf(nid) {
    const { view, lens } = this;
    if (lens && lens !== nid) return { strength: (view.beliefs[lens].enemy_units || []).reduce((sum, u) => sum + (Number(u.strength) || 0), 0), known: false };
    return { strength: (view.stats[nid] || {}).strength || 0, known: true };
  }

  updateHeader() {
    const { store, view, model } = this, m = store.manifest, ids = model.nationIds.slice(0, 2);
    const most = m.status === 'running' && m.settings && m.settings.max_turns ? `up to ${m.settings.max_turns}` : store.latest;
    if (this.score) {
      const both = ids.map((id) => this.strengthOf(id)), sum = both[0].strength + both[1].strength;
      const wide = !narrow();
      ids.forEach((id, i) => this.score.side(i, `${both[i].known ? `${wide ? 'strength ' : ''}${num(both[i].strength, 0)}` : `about ${num(both[i].strength, 0)}`}${wide ? `, ${plural((view.stats[id] || {}).regions || 0, 'region')}` : ''}`, sum ? both[i].strength / sum : 0));
      this.score.middle(dateLabel(view.date) || `Turn ${view.n}`, `turn ${view.n} of ${most}`);
    }
    $('slider').value = String(view.n);
    $('runtitle').textContent = [store.map.name, store.runId].filter(Boolean).join(', ');
    this.updateChips();
  }

  updateChips() {
    const m = this.store.manifest, status = m.status || 'unknown', o = this.view && this.view.outcome;
    clear($('chips')).append(...(status === 'finished' ? [] : [h('span', { class: `chip status-${str(status).replace(/[^a-z]/g, '')}` }, status === 'running' ? h('span', { class: 'live-dot' }) : null, status === 'running' ? 'Live' : str(status))]),
      ...(o && this.read ? [h('button', { type: 'button', class: 'btn', title: 'How the war ended', onclick: () => { this.read = false; this.showOutcome(); } }, o.winner ? `${this.model.nationName(o.winner)} won` : 'A draw')] : []));
    const reason = status === 'aborted' ? str(m.abort_reason) : '';
    $('notice').hidden = status !== 'aborted';
    $('notice').textContent = status === 'aborted' ? `This run was aborted${reason ? ': ' + reason : '.'} It may be resumed; this page keeps checking for new turns.` : '';
  }

  // ---- the strip at the bottom -------------------------------------------------
  scheduleStrip() {
    if (this._stripQueued) return;
    this._stripQueued = true;
    requestAnimationFrame(() => { this._stripQueued = false; this.renderStrip(); if (this.view) { this.updateHeader(); this.renderPanels(); } });
  }

  /** Whose line may be drawn: regions are never hidden, an enemy's strength is, until the war is over and has been seen. */
  open(nid) { return this.metric === 'regions' || !this.lens || this.lens === nid || (this.seen >= this.store.latest && !!this.store.manifest.outcome); }

  renderStrip() {
    if (!this.view) return;
    const { model, store } = this, last = store.latest, turns = [...store.summaries.values()].sort((p, q) => p.turn - q.turn);
    const color = (nid) => safeColor(model.nationColor(nid)), ticks = [];
    for (const sm of turns) {
      const most = Object.entries(sm.taken).sort((p, q) => q[1] - p[1] || p[0].localeCompare(q[0]))[0];
      if (most) ticks.push({ t: sm.turn, color: color(most[0]) });
    }
    this.strip.draw({ end: Math.max(1, last), ticks, rules: last <= 80 ? Array.from({ length: Math.max(0, last - 1) }, (_, i) => i + 1) : [],
      lines: model.nationIds.slice(0, 2).filter((nid) => this.open(nid)).map((nid) => ({ color: color(nid), points: turns.filter((sm) => sm.nations[nid]).map((sm) => [sm.turn, sm.nations[nid][this.metric]]) })) });
    this.strip.move(this.cur, this.seen);
  }

  /** What to say about a turn of the strip: only its number, if one has not been there yet. */
  stripText(n) {
    const { model, store } = this, sm = store.summaries.get(n);
    if (!sm || n > this.seen) return [`Turn ${n}`];
    const count = (k) => (this.metric === 'regions' ? plural(k.regions, 'region') : num(k.strength, 0)), taken = Object.entries(sm.taken);
    return [`Turn ${n}${sm.date ? `, ${dateLabel(sm.date)}` : ''}`, model.nationIds.slice(0, 2).filter((nid) => sm.nations[nid] && this.open(nid)).map((nid) => `${model.nationName(nid)} ${count(sm.nations[nid])}`).join(', '),
      sm.fights ? plural(sm.fights, 'battle') : null, ...taken.map(([nid, k]) => `${model.nationName(nid)} took ${plural(k, 'region')}`)];
  }

  // ---- reveal animation -------------------------------------------------------
  /** Hide this turn's action, then show it event by event. */
  async runReveal(my) {
    const roots = [$('maps'), $('log')];
    const els = roots.flatMap((r) => [...r.querySelectorAll('[data-seq]')]);
    if (!els.length) return;
    const mapSeqs = new Set([...$('maps').querySelectorAll('[data-seq]')].map((e) => +e.dataset.seq));
    const seqs = [...new Set(els.map((e) => +e.dataset.seq))].sort((a, b) => a - b);
    for (const e of els) e.classList.add('pending');
    this.revealing = true;
    const visible = seqs.filter((q) => mapSeqs.has(q)).length || 1;
    const step = Math.min(420, 3200 / visible) / this.speed;
    for (const q of seqs) {
      if (my !== this.token || !this.revealing) return;
      for (const e of els) if (+e.dataset.seq === q) e.classList.remove('pending');
      const it = this.view.items[q];
      if (it && it.kind === 'move' && this.truthMap) this.truthMap.slideMove(it, this.view, Math.max(500, step * 2.2));
      const row = $('log').querySelector(`[data-seq="${q}"]`);
      if (row && row.scrollIntoView) row.scrollIntoView({ block: 'nearest' });
      if (mapSeqs.has(q)) await sleep(step);
    }
    this.finishReveal();
  }

  finishReveal() {
    this.revealing = false;
    for (const e of document.querySelectorAll('.pending')) e.classList.remove('pending');
  }

  focusLogRow(seq) {
    const li = $('log').querySelector(`[data-seq="${seq}"]`);
    if (!li) return;
    if (narrow()) this.showSide('log');
    const d = li.querySelector('details');
    if (d) d.open = true;
    li.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    li.classList.remove('flash'); void li.offsetWidth; li.classList.add('flash');
  }

  // ---- live polling ------------------------------------------------------------
  startPolling() {
    if (this.pollTimer) return;
    this.pollTimer = setInterval(() => this.poll(), POLL_MS);
  }

  async poll() {
    const store = this.store;
    if (this._polling) return;
    // Finished runs are done. Running and aborted ones keep being polled
    // (an aborted run can be resumed from another terminal).
    if (store.manifest.status === 'finished') {
      clearInterval(this.pollTimer); this.pollTimer = null;
      return;
    }
    this._polling = true;
    try {
      const changed = await store.refreshManifest();
      if (changed) {
        this.setSliderMax();
        store.prefetch();
        this.updateChips();
        if (this.view) { this.updateHeader(); this.renderStrip(); }
      }
      const st = store.manifest.status;
      if (st === 'running' && !this.following && this.view && this.cur >= store.latest) this.following = true;
      if (this.following && !this.playing && this.cur !== store.latest && !this.revealing) {
        await this.showTurn(store.latest, this.cur >= 0 && store.latest - this.cur <= 3); // a failed load is retried next tick
      }
    } catch (e) {
      // The manifest may be mid-write or the server briefly gone; try again next tick.
    } finally {
      this._polling = false;
    }
  }
}

// ---------------------------------------------------------------------------

async function main() {
  let runs = [];
  try {
    runs = await fetchRuns();
  } catch (e) {
    showError(`Could not reach the viewer server (${e.message}).`);
    return;
  }
  const wanted = params.get('run');
  let runId = wanted;
  if (!runId && runs.length === 1 && !params.has('picker')) runId = runs[0].run_id;
  if (!runId) { await showPicker(); return; }
  const chosen = runs.find((r) => r.run_id === runId);
  if (chosen && isBattle(chosen)) { location.replace(runHref(chosen)); return; }

  const store = new RunStore(runId);
  try {
    await store.load();
  } catch (e) {
    showError(`Could not open run "${runId}": ${e.message}`);
    await showPicker();
    return;
  }
  const game = new Game(store);
  window.frontlines = game; // handy for poking at from the console
  try {
    await game.start();
  } catch (e) {
    showError(`The viewer hit a problem: ${e.message}`);
    console.error(e);
  }
}

main();
