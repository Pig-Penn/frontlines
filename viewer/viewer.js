// Frontlines viewer: run picker, timeline, playback and wiring between the
// data store, the map and the panels.

import { h, clear, sleep, clamp, dateLabel, money, safeColor } from './util.js';
import { fetchRuns, RunStore } from './data.js';
import { RunModel, buildTurnView } from './model.js';
import { buildGeometry } from './geometry.js';
import { MapView, buildLegend } from './mapview.js';
import { renderNationPanel, renderEventLog, renderDossier, renderOutcome, renderStrip } from './panels.js';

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

function outcomeText(run) {
  const o = run.outcome;
  if (!o) return run.status === 'running' ? 'In progress' : run.status === 'aborted' ? 'Aborted' : 'No result';
  const names = new Map((run.nations || []).map((n) => [n.id, n.name || n.id]));
  if (o.winner) return `${names.get(o.winner) || o.winner} won on turn ${o.turn}`;
  return `Draw on turn ${o.turn}`;
}

function renderPicker(runs) {
  const list = clear($('runlist'));
  if (!runs.length) {
    list.appendChild(h('p', { class: 'empty' }, 'No runs found. Start a game with the engine and it will appear here.'));
    return;
  }
  for (const run of runs) {
    const nations = run.nations || [];
    const card = h('a', { class: 'runcard', href: `?run=${encodeURIComponent(run.run_id)}` },
      h('div', { class: 'rc-top' },
        h('span', { class: `status ${run.status || ''}` }, (run.status || '?').toUpperCase()),
        h('span', { class: 'rc-id' }, run.run_id)),
      h('div', { class: 'rc-sides' }, nations.map((n, i) => [
        i ? h('span', { class: 'vs' }, 'versus') : null,
        h('span', { class: 'side', style: { '--nc': safeColor(n.color) } },
          h('span', { class: 'sw' }), n.name || n.id,
          h('small', null, n.leader ? (n.leader.kind === 'scripted' ? `scripted ${n.leader.strategy || ''}` : `${n.leader.kind || ''} ${n.leader.model || ''}`) : '')),
      ])),
      h('div', { class: 'rc-meta' },
        h('span', null, `${run.latest_turn ?? '?'}${run.max_turns ? ' / ' + run.max_turns : ''} turns`),
        h('span', null, outcomeText(run)),
        h('span', null, run.created ? run.created.replace('T', ' ').replace('Z', ' UTC') : '')));
    list.appendChild(card);
  }
}

async function showPicker(runs) {
  $('picker').hidden = false;
  $('runtitle').textContent = 'Select a war';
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
  }

  async start() {
    const { store, model } = this;
    document.title = `Frontlines - ${store.runId}`;
    $('game').hidden = false;
    $('dateblock').hidden = false;

    this.mapView = new MapView($('mapframe'), model, this.geom, {
      onHover: (rid) => { this.hover = rid; this.updateDossier(); },
      onSelect: (rid) => { this.selected = rid && rid !== this.selected ? rid : null; this.mapView.setSelected(this.selected); this.updateDossier(); },
      onBattle: (seq) => this.focusLogRow(seq),
    });
    $('mapframe').prepend(this.mapView.svg);
    buildLegend($('legend'), model, h);

    this.bindControls();
    store.onSummary = () => this.scheduleStrip();
    this.updateChips();

    const latest = store.latest;
    const running = store.manifest.status === 'running';
    const wanted = params.has('turn') ? clamp(parseInt(params.get('turn'), 10) || 0, 0, latest) : null;
    const startTurn = wanted !== null ? wanted : running ? latest : 0;
    this.setSliderMax();
    await this.showTurn(startTurn);
    store.prefetch();
    if (params.get('autoplay') === '1') this.play();
    this.startPolling();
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
        Home: () => this.goto(0), End: () => this.goto(this.store.latest) }[e.key];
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
    await this.showTurn(n);
  }

  async step(d) {
    this.pause();
    await this.showTurn(clamp(this.cur + d, 0, this.store.latest));
  }

  togglePlay() { this.playing ? this.pause() : this.play(); }

  async play() {
    if (this.playing) return;
    this.playing = true;
    this.updatePlayButton();
    const store = this.store;
    if (this.cur >= store.latest && store.manifest.status !== 'running') await this.showTurn(0);
    while (this.playing) {
      if (this.cur < store.latest) {
        const next = this.cur + 1;
        if (next + 1 <= store.latest) store.getTurn(next + 1).catch(() => {}); // warm the next one
        const ok = await this.showTurn(next, true);
        if (!this.playing) break;
        if (ok) await sleep(900 / this.speed);
      } else if (store.manifest.status === 'running') {
        await sleep(400);
      } else {
        break;
      }
    }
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
    try {
      [turn, prev] = await Promise.all([
        this.store.getTurn(n),
        n > 0 ? this.store.getTurn(n - 1).catch(() => null) : null,
      ]);
    } catch (e) {
      if (my === this.token) showError(`Could not load turn ${n}: ${e.message}`);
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
    this.mapView.render(view);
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
      renderNationPanel($(`np-${i}`), { model, store, view, nid });
    });
  }

  renderLog() {
    if (!this.view) return;
    $('log-title').textContent = this.view.n === 0 ? 'Dispatches · starting position' : `Dispatches · turn ${this.view.n}`;
    renderEventLog($('log'), this.model, this.view, { showAll: this.showAll });
  }

  updateDossier() {
    const rid = this.hover || this.selected;
    renderDossier($('dossier'), this.model, this.view, rid, rid && rid === this.selected, () => {
      this.selected = null; this.mapView.setSelected(null); this.updateDossier();
    });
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
    chips.appendChild(h('span', { class: `chip status-${status}` },
      status === 'running' ? h('span', { class: 'live-dot' }) : null,
      status === 'running' ? 'LIVE' : status.toUpperCase()));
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
      leg.appendChild(h('span', { class: 'sl', style: { '--nc': safeColor(model.nationColor(nid)) } }, h('i'), `${model.nationName(nid)} ${v}`));
    }
  }

  // ---- reveal animation -------------------------------------------------------
  /** Hide this turn's action, then show it event by event. */
  async runReveal(my) {
    const roots = [$('mapframe'), $('log')];
    const els = roots.flatMap((r) => [...r.querySelectorAll('[data-seq]')]);
    if (!els.length) return;
    const mapSeqs = new Set([...$('mapframe').querySelectorAll('[data-seq]')].map((e) => +e.dataset.seq));
    const seqs = [...new Set(els.map((e) => +e.dataset.seq))].sort((a, b) => a - b);
    for (const e of els) e.classList.add('pending');
    this.revealing = true;
    const visible = seqs.filter((q) => mapSeqs.has(q)).length || 1;
    const step = Math.min(420, 3200 / visible) / this.speed;
    for (const q of seqs) {
      if (my !== this.token || !this.revealing) return;
      for (const e of els) if (+e.dataset.seq === q) e.classList.remove('pending');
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
    if (store.manifest.status !== 'running') {
      clearInterval(this.pollTimer); this.pollTimer = null;
      return;
    }
    try {
      const wasLatest = store.latest;
      const follow = this.cur >= wasLatest;
      const changed = await store.refreshManifest();
      if (!changed) return;
      this.setSliderMax();
      store.prefetch();
      this.updateChips();
      if (store.latest > wasLatest && follow && !this.playing) await this.showTurn(store.latest, true);
      else if (this.view) { this.updateHeader(); this.renderStrip(); }
      showError('');
    } catch (e) {
      // The manifest may be mid-write or the server briefly gone; try again next tick.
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
