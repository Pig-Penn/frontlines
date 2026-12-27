// Frontlines viewer: run picker, timeline, playback and wiring between the
// data store, the map and the panels.

import { h, clear, sleep, clamp, dateLabel, money, safeColor } from './util.js';
import { fetchRuns, RunStore } from './data.js';
import { RunModel, buildTurnView, beliefView } from './model.js';
import { buildGeometry } from './geometry.js';
import { MapView, buildLegend } from './mapview.js';
import { renderNationPanel, renderEventLog, renderDossier, renderOutcome, renderStrip, thinkSetting } from './panels.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const POLL_MS = 2000;

function showError(msg) {
  const el = $('error');
  el.hidden = !msg;
  el.textContent = msg || '';
}

// ---------------------------------------------------------------------------
// Run picker
// ---------------------------------------------------------------------------

const str = (x, fallback = '') => (typeof x === 'string' || typeof x === 'number' ? String(x) : fallback);

function leaderText(l) {
  if (!l || typeof l !== 'object') return '';
  if (l.kind === 'scripted') return `scripted ${str(l.strategy)}`.trim();
  if (l.kind === 'ollama') {
    const think = thinkSetting(l);
    return `local model ${str(l.model)}${think ? ' (thinking ' + str(think) + ')' : ''}`.trim();
  }
  return `${str(l.kind)} ${str(l.model)}${l.effort ? ' (effort ' + str(l.effort) + ')' : ''}`.trim();
}

/** Battles (docs/battle-contracts.md) have a page of their own. */
const isBattle = (run) => run.mode === 'battle';
const battleHref = (id) => `battle/index.html?run=${encodeURIComponent(id)}`;

function outcomeText(run) {
  const o = run.outcome && typeof run.outcome === 'object' ? run.outcome : null;
  if (!o) return run.status === 'running' ? 'In progress' : run.status === 'aborted' ? 'Aborted' : 'No result';
  const names = new Map((Array.isArray(run.nations) ? run.nations : []).map((n) => [n && n.id, str(n && n.name) || str(n && n.id)]));
  const when = isBattle(run) ? `in round ${o.turn}` : `on turn ${o.turn}`;
  if (o.winner) return `${names.get(o.winner) || o.winner} won ${when}`;
  return `Draw ${when}`;
}

function renderPicker(runs) {
  const list = clear($('runlist'));
  if (!runs.length) {
    list.appendChild(h('p', { class: 'empty' }, 'No runs found. Start a game with the engine and it will appear here.'));
    return;
  }
  for (const run of runs) {
    const nations = (Array.isArray(run.nations) ? run.nations : []).filter((n) => n && typeof n === 'object');
    const card = h('a', { class: 'runcard', href: isBattle(run) ? battleHref(run.run_id) : `?run=${encodeURIComponent(run.run_id)}` },
      h('div', { class: 'rc-top' },
        h('span', { class: `status ${str(run.status).replace(/[^a-z]/g, '')}` }, str(run.status, '?').toUpperCase()),
        isBattle(run) ? h('span', { class: 'status' }, 'BATTLE') : null,
        h('span', { class: 'rc-id' }, str(run.run_id))),
      h('div', { class: 'rc-sides' }, nations.map((n, i) => [
        i ? h('span', { class: 'vs' }, 'versus') : null,
        h('span', { class: 'side', style: { '--nc': safeColor(n.color) } },
          h('span', { class: 'sw' }), str(n.name) || str(n.id),
          h('small', null, leaderText(n.leader))),
      ])),
      h('div', { class: 'rc-meta' },
        h('span', null, `${str(run.latest_turn, '?')}${run.max_turns ? ' / ' + str(run.max_turns) : ''} ${isBattle(run) ? 'rounds' : 'turns'}`),
        h('span', null, outcomeText(run)),
        h('span', null, typeof run.created === 'string' ? run.created.replace('T', ' ').replace('Z', ' UTC') : '')));
    list.appendChild(card);
  }
}

async function showPicker(runs) {
  $('picker').hidden = false;
  $('runtitle').textContent = 'Select a war or a battle';
  renderPicker(runs);
  setInterval(async () => {
    try { renderPicker(await fetchRuns()); } catch (e) { /* keep the old list */ }
  }, 5000);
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
    $('game').hidden = false;
    $('dateblock').hidden = false;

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
      const b = h('button', { type: 'button', title: nid ? `What ${label} knows (hidden enemy units and all)` : 'The true state of the war' },
        nid ? h('span', { class: 'sw', style: { '--nc': safeColor(this.model.nationColor(nid)) } }) : null, label);
      b.onclick = () => { this.chooseView(key); b.blur(); };
      seg.appendChild(b);
      this.viewButtons.set(key, b);
    };
    add('truth', 'Truth');
    for (const nid of this.model.nationIds.slice(0, 2)) add(nid, `${this.model.nationName(nid)}'s view`, nid);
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
    if (this.view) { this.renderMaps(); this.renderPanels(); this.renderLog(); this.updateDossier(); }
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
    const tagOf = (nid) => `${model.nationName(nid)}'s view`;
    const bv = (nid) => beliefView(model, view, nid) || view;
    if (this.side) return [{ view, tag: 'Truth' }, { view: bv(this.sideNation), tag: tagOf(this.sideNation) }];
    if (this.viewMode === 'truth') return [{ view, tag: 'Truth' }];
    return [{ view: bv(this.viewMode), tag: tagOf(this.viewMode) }];
  }

  renderMaps() {
    const view = this.view;
    const fog = view.hasBeliefs;
    $('viewbar').hidden = !fog;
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
    this.tagA.hidden = !plan[0].tag;
    this.tagA.textContent = plan[0].tag || '';
    const effective = fog ? (this.side ? this.sideNation : this.viewMode) : 'truth';
    for (const [key, b] of this.viewButtons) {
      const on = key === 'truth' ? !this.side && effective === 'truth' : effective === key;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', String(on));
    }
    $('v-side').setAttribute('aria-pressed', String(sideOn));
    $('vb-note').textContent = !fog ? '' : sideOn ? 'Left: what happened. Right: what that nation believes.'
      : plan[0].tag === 'Truth' ? '' : 'Showing only what this nation knows; the log below still tells the true story, except the other side’s generals and adviser.';
    this.mapView.render(plan[0].view);
    this.mapView.setSelected(this.selected);
    if (sideOn) {
      this.mapB.setViewBox(this.mapView.view);
      this.tagB.textContent = plan[1].tag;
      this.mapB.render(plan[1].view);
      this.mapB.setSelected(this.selected);
      this.mapB.setHover(this.hover);
    }
    this.truthMap = plan[0].tag === 'Truth' || !fog ? this.mapView : null;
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

    document.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.target && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.target.type !== 'range' && e.target.tagName !== 'SELECT') return;
      const act = { ArrowLeft: () => this.step(-1), ArrowRight: () => this.step(1), ' ': () => this.togglePlay(),
        Home: () => this.goto(0), End: () => this.goto(this.store.latest),
        v: () => this.view && this.view.hasBeliefs && this.cycleView(),
        s: () => this.view && this.view.hasBeliefs && this.toggleSide() }[e.key];
      if (!act) return;
      e.preventDefault();
      act();
    });
    document.addEventListener('keyup', (e) => { if (e.key === ' ') e.preventDefault(); });
    window.addEventListener('resize', () => this.scheduleStrip());
    if (window.ResizeObserver) new ResizeObserver(() => this.scheduleStrip()).observe($('strip'));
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
    this.cur = n;
    this.view = buildTurnView(this.model, turn, prev);
    this.render();
    if (reveal) await this.runReveal(my);
    return my === this.token;
  }

  render() {
    const { model, store, view } = this;
    this.renderMaps();
    this.renderPanels();
    this.renderLog();
    this.updateDossier();
    this.updateHeader();
    this.renderStrip();
    renderOutcome($('outcome'), model, view.outcome);
  }

  renderPanels() {
    const { model, store, view } = this;
    model.nationIds.slice(0, 2).forEach((nid, i) => {
      renderNationPanel($(`np-${i}`), { model, store, view, nid, lens: this.lens });
    });
  }

  renderLog() {
    if (!this.view) return;
    $('log-title').textContent = this.view.n === 0 ? 'Dispatches · starting position' : `Dispatches · turn ${this.view.n}`;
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

  updateHeader() {
    const { store, view } = this;
    const m = store.manifest;
    $('date').textContent = dateLabel(view.date);
    const of = m.status === 'running' && m.settings && m.settings.max_turns ? ` (of up to ${m.settings.max_turns})` : '';
    $('turnlabel').textContent = `Turn ${view.n} of ${store.latest}${of}`;
    $('tl-turn').textContent = `Turn ${view.n} · ${dateLabel(view.date)}`;
    $('slider').value = String(view.n);
    $('runtitle').textContent = `${store.runId}${store.map.name ? ' · ' + store.map.name : ''}`;
    let totalText;
    if (view.n >= store.latest && m.totals && typeof m.totals.cost_usd === 'number') totalText = money(m.totals.cost_usd);
    else {
      let sum = 0, ok = true;
      for (const nid of this.model.nationIds) { const c = store.runningCost(nid, view.n); if (c === null) ok = false; else sum += c; }
      totalText = ok ? money(sum) : '...';
    }
    $('tl-cost').textContent = `Cost of the war so far: ${totalText}`;
    this.updateChips();
  }

  updateChips() {
    const m = this.store.manifest;
    const chips = clear($('chips'));
    const status = m.status || 'unknown';
    chips.appendChild(h('span', { class: `chip status-${str(status).replace(/[^a-z]/g, '')}` },
      status === 'running' ? h('span', { class: 'live-dot' }) : null,
      status === 'running' ? 'LIVE' : str(status).toUpperCase()));
    const note = $('notice');
    const reason = status === 'aborted' ? str(m.abort_reason) : '';
    note.hidden = status !== 'aborted';
    note.textContent = status === 'aborted'
      ? `This run was aborted${reason ? ': ' + reason : '.'} It may be resumed; this page keeps checking for new turns.` : '';
    if (m.outcome) {
      const names = new Map(this.model.nationIds.map((id) => [id, this.model.nationName(id)]));
      chips.appendChild(h('span', { class: 'chip outcome-chip' },
        m.outcome.winner ? `${names.get(m.outcome.winner) || m.outcome.winner} won` : 'Draw'));
    }
    chips.appendChild(h('a', { class: 'chip link', href: '?picker=1' }, 'All runs'));
  }

  // ---- strip ---------------------------------------------------------------
  scheduleStrip() {
    if (this._stripQueued) return;
    this._stripQueued = true;
    requestAnimationFrame(() => { this._stripQueued = false; this.renderStrip(); if (this.view) { this.updateHeader(); this.renderPanels(); } });
  }

  renderStrip() {
    if (!this.view) return;
    const { model, store } = this;
    renderStrip($('strip'), model, store, this.cur, this.metric, (n) => this.goto(n));
    const sm = store.summaries.get(this.cur);
    const leg = clear($('strip-legend'));
    for (const nid of model.nationIds) {
      const v = sm && sm.nations[nid] ? (this.metric === 'regions' ? sm.nations[nid].regions : Math.round(sm.nations[nid].strength * 10) / 10) : '-';
      const clock = this.view.collapse && this.view.collapse[nid];
      const offer = this.view.peaceOffers && this.view.peaceOffers[nid];
      const turns = model.catalog && model.catalog.rules && model.catalog.rules.collapse_turns;
      leg.appendChild(h('span', { class: 'sl', style: { '--nc': safeColor(model.nationColor(nid)) } }, h('i'), `${model.nationName(nid)} ${v}`,
        clock > 0 ? h('b', { class: 'sl-badge sl-collapse' }, `collapse ${clock}/${turns ?? '?'}`) : null,
        offer === 'peace' || offer === 'surrender' ? h('b', { class: 'sl-badge sl-offer' }, `offers ${offer}`) : null));
    }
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
  if (!runId) { await showPicker(runs); return; }
  if (runs.some((r) => r.run_id === runId && isBattle(r))) { location.replace(battleHref(runId)); return; }

  const store = new RunStore(runId);
  try {
    await store.load();
  } catch (e) {
    showError(`Could not open run "${runId}": ${e.message}`);
    await showPicker(runs);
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
