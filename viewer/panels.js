// Side panels and text views: nation panels, event log, region dossier,
// and how the war ended. Everything is built with
// DOM calls (never innerHTML) because names and commentary are model-written.

import { h, s, clear, int, num, money, titleCase, plural, safeColor } from './util.js';
import { renderDocuments } from './documents.js';
import { describe, orderText, outcomeSentence, CATEGORY_TITLES, countByType, countShips, buildingText, techFieldName, generalColor } from './model.js';

// ---- nation panels ----------------------------------------------------------

/** "on", "off" or a level for an ollama leader that sets one, else null. */
export function thinkSetting(leader) {
  if (!leader || typeof leader !== 'object' || !('think' in leader)) return null;
  if (leader.think === true) return 'on';
  if (leader.think === false) return 'off';
  return typeof leader.think === 'string' && leader.think ? leader.think : null;
}

function leaderLine(leader, rec) {
  const raw = (rec && rec.kind) || (leader && leader.kind) || 'unknown';
  const kind = typeof raw === 'string' ? raw : 'unknown';
  if (kind === 'scripted') {
    const strat = leader && leader.strategy;
    return `Scripted leader${strat ? ` (${strat})` : ''}`;
  }
  const m = (rec && rec.model) || (leader && leader.model);
  const model = typeof m === 'string' || typeof m === 'number' ? String(m) : '';
  if (kind === 'ollama') {
    const think = thinkSetting(leader);
    return `Local model${model ? ` (${model})` : ''}${think ? ` - thinking ${think}` : ''}`;
  }
  const effort = (leader && leader.effort) || (rec && rec.effort);
  return `${titleCase(kind)} leader${model ? ` - ${model}` : ''}${effort ? ` (effort: ${effort})` : ''}`;
}

function describeOrder(model, o) {
  if (!o || typeof o !== 'object') return String(o);
  if (Array.isArray(o.ship_ids) && (o.action === 'move' || o.action === 'hold')) {
    const ids = o.ship_ids.join(', ');
    return o.action === 'move' ? `Sail ${ids} to ${model.zoneName(o.target)}` : `Hold ${ids}`;
  }
  if (o.action === 'move' || o.action === 'hold' || o.action === 'land') {
    const ids = Array.isArray(o.unit_ids) ? o.unit_ids.join(', ') : '?';
    if (o.action === 'land') return `Land ${ids} at ${model.regionName(o.target)}`;
    return o.action === 'move' ? `Move ${ids} to ${model.regionName(o.target)}` : `Hold ${ids}`;
  }
  if (o.unit_type) return `Build ${o.count ?? 1} ${model.typeLabel(o.unit_type)} at ${model.regionName(o.region)}`;
  try { return JSON.stringify(o); } catch (e) { return '?'; }
}

function stat(label, value, cls) {
  return [h('dt', null, label), h('dd', { class: cls || null }, value)];
}

const TABS = { staff: 'Staff', economy: 'Economy', research: 'Research', papers: 'Papers', costs: 'Costs' };

/** What a nation panel can fold out under its figures in this run. Both panels show the same one. */
function tabsOf(view) {
  const designs = Object.values((view.state && view.state.nations) || {}).some((n) => n && n.designs && Object.keys(n.designs).length);
  return Object.keys(TABS).filter((k) => ({ staff: view.hasStaff || view.hasAdvisers, economy: true, research: view.hasTech || designs, papers: !!view.workspaces, costs: true })[k]);
}

/** What a leader wrote, with the names of regions in place of their ids: "r07" says nothing to a reader. */
export function named(model, text) {
  return String(text || '').replace(/\br\d{2,}\b/g, (id) => (model.region(id) && model.region(id).name) || id);
}

const figure = (label, value, unknown) => h('div', { class: unknown ? 'unk' : null }, h('dt', null, label), h('dd', null, value));

/** What a leader wrote, under what it is. */
function slip(cls, from, text, none) {
  return h('div', { class: `slip ${cls}${text ? '' : ' none'}` }, from ? h('div', { class: 'from' }, from) : null, h('p', null, text || none));
}

const refused = new Set();       // nations whose refused orders are folded out; survives turn changes

/** A heading that folds out what is under it. `note` says the gist while it is shut. */
function fold(title, note, open, onclick, body, attrs = {}) {
  return h('div', { class: `fold ${attrs.class || ''}` }, h('button', { type: 'button', 'data-tab': attrs.key, 'aria-expanded': String(!!open), onclick }, h('span', null, title), note && !open ? h('span', { class: 'note' }, note) : null), open ? h('div', { class: 'fold-body' }, body) : null);
}

/** `ctx`: {model, store, view, nid, lens, tab, onTab}. `lens` is the nation through whose eyes the map is seen, or null. */
export function renderNationPanel(host, ctx) {
  const { model, view, nid } = ctx;
  // Seen through the other nation's eyes, this one's hidden totals are unknown or believed, never the true values.
  const lens = ctx.lens && ctx.lens !== nid && view.beliefs && view.beliefs[ctx.lens] ? ctx.lens : null, own = !(ctx.lens && ctx.lens !== nid);
  const nation = model.nation(nid), rec = (view.record.leaders || {})[nid] || null, st = view.stats[nid] || {};
  const down = host.scrollTop, active = document.activeElement, focus = active && host.contains && host.contains(active) ? active.dataset.tab : null;
  clear(host);
  host.style.setProperty('--nc', safeColor(nation.color));
  host.setAttribute('aria-label', nation.name);
  host.appendChild(h('div', { class: 'np-by' }, leaderLine(nation.leader, rec)));

  if (rec && rec.missed_deadline) host.appendChild(h('p', { class: 'missed' }, h('b', null, 'Missed the deadline'), `: ${rec.miss_reason ? String(rec.miss_reason) : 'no reason given'}`));
  const text = rec && typeof rec.commentary === 'string' ? rec.commentary.trim() : '';
  host.appendChild(slip('diary', '', named(model, text), view.n === 0 ? 'The armies stand ready.' : 'Nothing in its war diary this turn.'));
  if (view.messages) {          // sent to the other side this turn (fog games only)
    const m = typeof view.messages[nid] === 'string' ? view.messages[nid].trim() : '', to = model.otherNation(nid);
    if (m) host.appendChild(slip('message', `Message${to ? ' to ' + model.nationName(to) : ''}`, named(model, m)));
  }

  const figures = h('dl', { class: 'figures' }), income = st.income === null || st.income === undefined ? '' : ` (+${int(st.income)})`;
  if (lens) {
    const known = view.beliefs[lens].enemy_units || [];
    figures.append(figure('Strength', `about ${num(known.reduce((t, u) => t + (Number(u.strength) || 0), 0), 0)}`, true), figure('Units', `${known.length} known`, true),
      figure('Regions', int(st.regions)), figure('Points', `?${income}`, true));
    if (view.hasShips) figures.append(figure('Ships', `${(view.beliefs[lens].enemy_ships || []).length} known`, true));
  } else {
    figures.append(figure('Strength', num(st.strength)), figure('Units', int(st.units)), figure('Regions', int(st.regions)),
      figure('Points', (st.pp === null || st.pp === undefined ? '-' : int(st.pp)) + income));
    if (view.hasShips) figures.append(figure('Ships', String(view.ships.filter((x) => x.nation === nid).length)));
  }
  host.appendChild(figures);
  if (lens) host.appendChild(h('p', { class: 'np-belief' }, `As far as ${model.nationName(lens)} knows.`));
  const clock = view.collapse && view.collapse[nid], offer = view.peaceOffers && view.peaceOffers[nid], turns = model.catalog && model.catalog.rules && model.catalog.rules.collapse_turns;
  if (clock > 0) host.appendChild(h('p', { class: 'np-flag bad' }, `Close to collapse: ${clock} of ${turns ?? '?'} turns`));
  if (offer === 'peace' || offer === 'surrender') host.appendChild(h('p', { class: 'np-flag' }, `Offers ${offer}`));

  const rej = (view.record.rejections || {})[nid] || [];
  if (rej.length) {
    host.appendChild(fold(`${plural(rej.length, 'order')} refused`, null, refused.has(nid), () => { if (!refused.delete(nid)) refused.add(nid); renderNationPanel(host, ctx); },
      h('ul', { class: 'rejections' }, rej.map((r) => h('li', null, h('span', { class: 'rej-order' }, describeOrder(model, r && r.order)), h('span', { class: 'rej-why' }, (r && r.reason) ? String(r.reason) : 'no reason given')))), { class: 'bad', key: 'refused' }));
  }

  const tabs = tabsOf(view), open = tabs.includes(ctx.tab) ? ctx.tab : null;
  const body = h('div', { class: 'tab-body' }), hidden = (what) => body.appendChild(h('p', { class: 'none' }, `${what} not known from here.`));
  if (open === 'staff') {
    const staff = view.hasStaff && view.staff[nid], adviser = view.hasAdvisers && view.advisers[nid];
    if (!own) hidden('Its staff is');
    else if (staff) body.appendChild(staffPanel(model, view, nid, !!adviser));
    else if (adviser) body.appendChild(adviserBlock(model, view, nid));
    else body.appendChild(h('p', { class: 'none' }, 'No generals and no adviser. The leader commands every unit.'));
  } else if (open === 'economy') economyPanel(body, ctx, st, !!lens);
  else if (open === 'research') {
    if (view.hasTech) body.appendChild(techPanel(ctx, st, lens));
    const designs = own && designsPanel(model, view, nid);
    if (designs) body.appendChild(designs);
  } else if (open === 'papers') {
    if (!own) hidden('Its papers are'); else renderDocuments(body, ctx, rec);
    if (!body.childNodes.length) body.appendChild(h('p', { class: 'none' }, 'This nation keeps no papers.'));
  } else if (open) body.appendChild(costsPanel(ctx, rec));
  const men = own && view.hasStaff && view.staff[nid], spent = rec && Number(rec.cost_usd), gist = { staff: men && men.length ? plural(men.length, 'general') : null, costs: spent > 0 ? money(spent) : null };
  host.append(...tabs.map((k) => fold(TABS[k], gist[k], k === open, () => ctx.onTab && ctx.onTab(k === open ? null : k), body, { key: k })));
  host.scrollTop = down;
  if (focus) { const b = host.querySelector(`[data-tab="${focus}"]`); if (b && b.focus) b.focus(); }
}

/** Tokens, cost and time: this turn's, and the whole war's. */
function costsPanel({ store, view, nid }, rec) {
  const u = (rec && rec.usage) || {}, total = store.runningCost(nid, view.n), late = !!rec && Number(rec.late_cost_usd) > 0;
  const totals = store.manifest.totals && store.manifest.totals.by_nation && store.manifest.totals.by_nation[nid], deadline = store.manifest.settings && store.manifest.settings.deadline_s;
  const has = (v) => (rec ? int(v) : '-');
  return h('div', { class: 'usage' }, h('h3', null, 'This turn'),
    h('dl', { class: 'stats' },
      stat('Tokens in', has(u.input_tokens)), stat('Tokens out', has(u.output_tokens)), stat('Read from cache', has(u.cache_read_input_tokens)), stat('Written to cache', has(u.cache_creation_input_tokens)),
      stat('Cost', rec ? money(rec.cost_usd) : '-'), late ? stat('Late cost', `+${money(Number(rec.late_cost_usd))}`, 'late') : null,
      stat('Time to answer', rec && typeof rec.latency_s === 'number' ? `${num(rec.latency_s)} s${deadline ? ` of ${num(deadline, 0)}` : ''}` : '-')),
    late ? h('p', { class: 'none' }, 'Late cost: an earlier call that finished after its deadline, charged to this turn.') : null,
    h('h3', null, 'The war so far'),
    h('dl', { class: 'stats' }, stat(`Cost up to turn ${view.n}`, total === null ? 'loading...' : money(total)),
      totals && typeof totals === 'object' ? [stat('Cost of all turns', money(totals.cost_usd)), stat('Tokens in / out', `${int(totals.input_tokens)} / ${int(totals.output_tokens)}`),
        totals.cache_read_input_tokens !== undefined || totals.cache_creation_input_tokens !== undefined ? stat('Cache read / written', `${int(totals.cache_read_input_tokens || 0)} / ${int(totals.cache_creation_input_tokens || 0)}`) : null] : null));
}

/** Phase 6: a nation's Staff panel. Every name, directive and report is model-written, so all of it goes in as text. */
function staffPanel(model, view, nid, withAdviser) {
  const list = view.staff[nid];
  const nation = model.nation(nid);
  const spec = nation.generalsSpec ? leaderLine(nation.generalsSpec, null) : null;
  const box = h('div', { class: 'staff' },
    h('h3', null, list.length === 1 ? '1 general' : `${list.length || 'No'} generals`, spec ? h('small', null, spec) : null));
  if (!list.length) box.appendChild(h('p', { class: 'none' }, 'The leader commands every unit.'));
  for (const g of list) {
    const r = g.rec;
    const unpaid = !!r && r.missed_deadline && r.miss_reason === 'unpaid';
    const missed = !!r && r.missed_deadline && !unpaid;
    const report = r && typeof r.report === 'string' ? r.report.trim() : '';
    box.appendChild(h('div', { class: 'general' + (unpaid ? ' unpaid' : missed ? ' missed-g' : ''), style: { '--gc': generalColor(g.id, view) } },
      h('div', { class: 'g-head' },
        h('span', { class: 'g-ring' }),
        h('strong', null, g.name),
        g.appointed !== undefined ? h('span', { class: 'g-since' }, `since turn ${g.appointed}`) : null),
      h('div', { class: 'g-units', title: r && Array.isArray(r.units) && r.units.length ? r.units.join(', ') : null }, `${plural(g.units, 'unit')}, strength ${num(g.strength)}`),
      h('div', { class: 'g-dir' }, h('span', { class: 'g-k' }, 'Told'),
        g.directive ? ` ${named(model, g.directive)}` : ' nothing', g.directiveTurn !== undefined ? h('span', { class: 'g-since' }, ` (turn ${g.directiveTurn})`) : null),
      unpaid ? h('div', { class: 'g-flag' }, h('b', null, 'Unpaid'), ', so not asked this turn') : null,
      missed ? h('div', { class: 'g-flag' }, h('b', null, 'No answer'), `: ${r.miss_reason ? String(r.miss_reason) : 'no reason given'}`) : null,
      !unpaid && !missed && r ? h('div', { class: 'g-rep' + (report ? '' : ' empty') }, h('span', { class: 'g-k' }, 'Reports'), report ? ` ${named(model, report)}` : ' nothing') : null));
  }
  if (withAdviser) box.appendChild(adviserBlock(model, view, nid));
  return box;
}

/** Stage B: a nation's adviser block, below its generals. Questions and papers are model-written: text only. */
function adviserBlock(model, view, nid) {
  const a = view.advisers[nid];
  const r = a.rec;
  const spec = model.nation(nid).adviserSpec;
  const unpaid = !!r && r.missed_deadline && r.miss_reason === 'unpaid';
  const missed = !!r && r.missed_deadline && !unpaid;
  const box = h('div', { class: 'adviser' + (unpaid ? ' unpaid' : missed ? ' missed-g' : '') },
    h('h3', null, 'Adviser', spec ? h('small', null, leaderLine(spec, r)) : null));
  if (!a.has && !r) {
    box.appendChild(h('p', { class: 'none' }, a.dismissedNow ? 'None: dismissed this turn.' : 'None.'));
    return box;
  }
  if (!a.has) box.appendChild(h('div', { class: 'a-note' }, 'Dismissed this turn, after answering.'));
  if (a.has) {
    box.appendChild(h('div', { class: 'a-q' }, h('span', { class: 'g-k' }, 'Question'), ` ${named(model, a.question) || 'none'}`,
      a.questionTurn !== undefined ? h('span', { class: 'g-since' }, ` (turn ${a.questionTurn})`) : null,
      a.appointed !== undefined ? h('span', { class: 'g-since' }, `, since turn ${a.appointed}`) : null));
  }
  if (!r) {
    box.appendChild(h('div', { class: 'g-rep empty' }, a.appointedNow ? 'Appointed this turn; no paper yet.' : 'No paper this turn.'));
    return box;
  }
  const asked = typeof r.question === 'string' ? r.question : '';
  if (asked && (!a.has || asked !== a.question || (a.dismissedNow && a.appointedNow))) box.appendChild(h('div', { class: 'a-q' }, h('span', { class: 'g-k' }, 'Answered'), ` ${asked}`));
  if (unpaid) box.appendChild(h('div', { class: 'g-flag' }, h('b', null, 'Unpaid'), ', so not asked this turn'));
  else if (missed) box.appendChild(h('div', { class: 'g-flag' }, h('b', null, 'No answer'), `: ${r.miss_reason ? String(r.miss_reason) : 'no reason given'}`));
  else {
    const paper = typeof r.paper === 'string' ? r.paper.trim() : '';
    box.appendChild(h('div', { class: 'g-rep a-paper' + (paper ? '' : ' empty') }, h('span', { class: 'g-k' }, 'Paper'), paper ? ` ${named(model, paper)}` : ' none'));
  }
  return box;
}

/** "5 (2 destroyer, 1 transport)" for a nation's ships in the true state. */
function shipLine(model, view, nid) {
  const mine = view.ships.filter((x) => x.nation === nid);
  if (!mine.length) return '0';
  return `${mine.length} (${countShips(mine).map((t) => `${t.count} ${model.unitName(t.type).toLowerCase()}`).join(', ')})`;
}

// ---- economy panel (phase 4; only when the turn file has the economy keys) -----

/** A small line chart of one number per turn, over the turns loaded so far. */
function sparkline(store, nid, cur, key, color) {
  const W = 150, H = 34, padX = 3, padY = 4;
  const last = Math.max(store.latest, 1);
  const pts = [];
  for (let n = 0; n <= last; n++) {
    const sm = store.summaries.get(n);
    const v = sm && sm.nations[nid] ? sm.nations[nid][key] : null;
    if (typeof v === 'number') pts.push([n, v]);
  }
  const svg = s('svg', { class: 'spark', width: W, height: H, viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
  if (!pts.length) return svg;
  const max = Math.max(1, ...pts.map((p) => p[1]));
  const x = (n) => padX + ((W - 2 * padX) * n) / last;
  const y = (v) => padY + (H - 2 * padY) * (1 - v / max);
  svg.appendChild(s('line', { class: 'grid', x1: padX, x2: W - padX, y1: H - padY, y2: H - padY }));
  svg.appendChild(s('path', { class: 'line', stroke: color, d: pts.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join('') }));
  const here = pts.find((p) => p[0] === cur);
  if (here) svg.appendChild(s('circle', { class: 'dot', cx: x(here[0]), cy: y(here[1]), r: 3, fill: color }));
  return svg;
}

/** What a nation has, earns and builds. In runs before the economy: the units on order. */
function economyPanel(box, ctx, st, hidden) {
  const { model, store, view, nid } = ctx;
  if (hidden) {
    box.appendChild(h('p', { class: 'none' }, 'Its men, points, works and orders for units are not known from here.'));
    return;
  }
  const queue = st.queue || [], orders = [h('h3', null, 'Units on order'), queue.length
    ? h('ul', { class: 'eco-q' }, queue.map((b) => h('li', null, h('span', null, titleCase(model.typeLabel(b.unit_type) || 'unit')), h('span', { class: 'eco-turns' }, plural(b.turns_left, 'turn')))))
    : h('p', { class: 'none' }, 'None.')];
  // Naval stage B: the income event says how much of the income came from ports and which ports were blockaded.
  const inc = ((view.record && view.record.events) || []).find((e) => e && e.type === 'income' && e.nation === nid) || {};
  const blocked = Array.isArray(inc.blockaded) ? inc.blockaded : [...view.blockaded.keys()].filter((r) => view.owners[r] === nid);
  const sea = [typeof inc.ports === 'number' ? stat('Income through ports', int(inc.ports)) : null, blocked.length ? stat('Blockaded ports', blocked.map((r) => model.regionName(r)).join(', '), 'late') : null,
    view.hasShips ? stat('Ships', shipLine(model, view, nid)) : null].filter(Boolean);
  if (!view.hasEconomy) { box.append(...orders); if (sea.length) box.appendChild(h('dl', { class: 'stats' }, sea)); return; }
  const color = safeColor(model.nationColor(nid));
  const signed = (v) => (v === null || v === undefined ? '-' : '+' + int(v));
  const line = (label, now, inc, key) => h('div', { class: 'eco-row' },
    h('div', { class: 'eco-t' }, h('span', { class: 'eco-l' }, label),
      h('span', { class: 'eco-v' }, now === null || now === undefined ? '-' : int(now)),
      h('span', { class: 'eco-i' }, `${signed(inc)} a turn`)),
    sparkline(store, nid, view.n, key, color));
  box.appendChild(line('Men', st.manpower, st.manpowerIncome, 'mp'));
  box.appendChild(line('Points', st.pp, st.income, 'pp'));
  if (st.oil !== null && st.oil !== undefined) box.appendChild(line('Oil', st.oil, st.oilIncome, 'oil'));
  if (st.steel !== null && st.steel !== undefined) box.appendChild(line('Steel', st.steel, st.steelIncome, 'steel'));
  if (sea.length) box.appendChild(h('dl', { class: 'stats' }, sea));
  if (view.hasSupply && st.cutOff) box.appendChild(h('p', { class: 'eco-cut' }, `${plural(st.cutOff, 'region')} cut off from the capital`));
  box.append(...orders);
  const works = st.works || [];
  box.appendChild(h('h3', null, 'Under construction'));
  box.appendChild(works.length
    ? h('ul', { class: 'eco-q' }, works.map((w) => h('li', null,
      h('span', null, `${buildingText(model, w.building)} at ${model.regionName(w.region)}`),
      h('span', { class: 'eco-turns' }, plural(w.turns_left, 'turn')))))
    : h('p', { class: 'none' }, 'Nothing.'));
}

// ---- tech panel (phase 5; only when the turn file has tech) ---------------------

/** Points to reach `level` (1-based) at `date`, exactly as contracts 13.3 (whole-number percent maths). */
function levelPrice(catalog, fieldId, level, date) {
  const f = catalog && catalog.tech && catalog.tech.fields && catalog.tech.fields[fieldId];
  const rec = f && Array.isArray(f.levels) ? f.levels[level - 1] : null;
  const rules = (catalog && catalog.rules) || {};
  const year = parseInt(String(date || '').slice(0, 4), 10);
  if (!rec || !Number.isFinite(year)) return null;
  // Contracts 13.2: the tech rules are optional; these are TECH_RULE_DEFAULTS.
  const defaults = { tech_early_mult_per_year: 0.3, tech_late_discount_per_year: 0.1, tech_min_price_mult: 0.5 };
  const pct = (k) => Math.round(Number(k in rules ? rules[k] : defaults[k]) * 100);
  const early = pct('tech_early_mult_per_year'), late = pct('tech_late_discount_per_year'), minMult = pct('tech_min_price_mult');
  if (![early, late, minMult].every(Number.isFinite)) return null;
  const y = year - Number(rec.year);
  const m = y < 0 ? 100 + early * -y : Math.max(minMult, 100 - late * y);
  return Math.floor((Number(rec.cost) * m + 99) / 100);
}

/** The turn each level of a field was first seen, from the summaries loaded so far. */
function reachedTurns(store, nid, field) {
  const out = [];
  for (let n = 0; n <= store.latest; n++) {
    const t = store.summaries.get(n) && store.summaries.get(n).nations[nid] && store.summaries.get(n).nations[nid].tech;
    if (!t) continue;
    const lv = Number(t[field]) || 0;
    while (out.length < lv) out.push(n);
  }
  return out;
}

/** Phase 7 stage B (contract 19.11): the nation's designs, retired ones too; null with no designs (or a run without them). */
function designsPanel(model, view, nid) {
  const n = view.state && view.state.nations && view.state.nations[nid];
  const ds = n && n.designs;
  if (!ds || typeof ds !== 'object' || Array.isArray(ds)) return null;
  const ids = Object.keys(ds).sort((a, b) => (parseInt(String(a).split('_d').pop(), 10) || 0) - (parseInt(String(b).split('_d').pop(), 10) || 0));
  if (!ids.length) return null;
  return h('div', { class: 'designpanel' }, h('h3', null, 'Own designs'),
    h('ul', { class: 'design-list' }, ids.map((id) => {
      const d = ds[id] || {};
      const retired = d.retired !== null && d.retired !== undefined;
      return h('li', { class: retired ? 'retired' : '' },
        `${d.name ?? id} (${id}), on ${d.base}: attack ${d.attack}, defense ${d.defense}, speed ${d.speed}, max ${d.max_strength}, cost ${d.cost}${retired ? `, retired on turn ${d.retired}` : ''}`);
    })));
}

function techPanel(ctx, st, lens) {
  const { model, store, view, nid } = ctx;
  const box = h('div', { class: 'techpanel' });
  const fields = (model.catalog && model.catalog.tech && model.catalog.tech.fields) || {};
  const ids = Object.keys(fields).sort();
  if (lens) {
    // The enemy as the lens nation believes it: only minimums it has seen.
    const mins = (view.beliefs[lens] && view.beliefs[lens].enemy_tech_min) || {};
    box.appendChild(h('p', { class: 'none' }, 'Only what their units showed is known, not their research.'));
    box.appendChild(h('ul', { class: 'tech-list' }, ids.map((f) => {
      const m = mins[f];
      const known = m && typeof m === 'object' && Number(m.level) > 0;
      return h('li', { class: 'tech-f' + (known ? '' : ' unk') },
        h('span', { class: 'tech-n' }, techFieldName(model, f)),
        h('span', { class: 'tech-lv' }, known ? `at least ${int(m.level)} (seen turn ${int(m.seen_turn)})` : 'nothing seen'));
    })));
    return box;
  }
  const tech = st.tech || {};
  const alloc = st.research || {};
  box.appendChild(h('ul', { class: 'tech-list' }, ids.map((f) => {
    const t = tech[f] || {};
    const level = Number(t.level) || 0;
    const progress = Number(t.progress) || 0;
    const top = (fields[f].levels || []).length;
    const price = level < top ? levelPrice(model.catalog, f, level + 1, view.date) : null;
    const pts = Number(alloc[f]) || 0;
    const reached = reachedTurns(store, nid, f);
    const bar = price
      ? h('div', { class: 'tech-bar', title: `${progress} of ${price} towards level ${level + 1}` },
        h('div', { class: 'tech-fill', style: { width: `${Math.min(100, Math.round((progress * 100) / price))}%` } }))
      : null;
    return h('li', { class: 'tech-f' },
      h('div', { class: 'tech-t' },
        h('span', { class: 'tech-n' }, techFieldName(model, f)),
        h('span', { class: 'tech-lv' }, `level ${level} of ${top}`),
        h('span', { class: 'tech-a' }, pts ? `+${int(pts)} a turn` : 'idle')),
      level >= top ? h('div', { class: 'tech-done' }, 'Complete')
        : h('div', { class: 'tech-p' }, bar, h('span', null, price ? `${int(progress)} / ${int(price)}` : `${int(progress)} points`)),
      reached.length ? h('div', { class: 'tech-h' }, `reached on turn ${reached.join(', ')}`) : null);
  })));
  const rs = box.appendChild(h('div', { class: 'eco-row' },
    h('div', { class: 'eco-t' }, h('span', { class: 'eco-l' }, 'Research'),
      h('span', { class: 'eco-v' }, int(Object.values(alloc).reduce((a, v) => a + (Number(v) || 0), 0))),
      h('span', { class: 'eco-i' }, 'points a turn')),
    sparkline(store, nid, view.n, 'rs', safeColor(model.nationColor(nid)))));
  return box;
}

// ---- event log ----------------------------------------------------------------

const TAGS = {
  move: 'Move', retreat: 'Retreat', blocked: 'Blocked', battle: 'Battle', destroyed: 'Lost', capture: 'Taken',
  order: 'Order', recon: 'Recon', message: 'Message', build_started: 'Build', built: 'Built', construction_started: 'Works', construction_done: 'Works', construction_lost: 'Lost', rail_move: 'Rail', recovery: 'Recover', build_delayed: 'Delay', supply_cut: 'Cut off', supply_restored: 'Rejoined', attrition: 'Attrition', build_lost: 'Lost', income: 'Income', fleet_order_set: 'Fleet', ship_move: 'Sailed', sea_battle: 'Sea battle', ship_sunk: 'Sunk', ship_retreat: 'Retreat', landing: 'Landing', landing_cancelled: 'Called off', ship_built: 'Launched', bombing: 'Bombed', research_set: 'Research', research: 'Research', tech_breakthrough: 'Breakthrough', game_over: 'End',
  command_upkeep: 'Upkeep', general_unpaid: 'Unpaid', overruled: 'Overruled', general_appointed: 'Appointed', general_assigned: 'Assigned', directive_set: 'Directive', general_dismissed: 'Dismissed', general_retired: 'Retired',
  adviser_appointed: 'Adviser', question_set: 'Question', adviser_dismissed: 'Dismissed', adviser_upkeep: 'Upkeep', adviser_unpaid: 'Unpaid',
  peace_offered: 'Offer', peace_lapsed: 'Lapsed', peace_agreed: 'Agreed', collapse_clock: 'Collapse',
};

function unitLine(model, view, id) {
  const info = view.unitIndex.get(id);
  if (!info) return `${id}`;
  const before = info.start === null || info.start === undefined ? null : num(info.start);
  const after = info.alive ? num(info.end) : 'destroyed';
  const prefix = `${model.typeLabel(info.type) || 'unit'} ${id}`;
  if (before === null) return `${prefix}: ${after}`;
  return `${prefix}: ${before} to ${after}`;
}

function battleDetail(model, view, ev) {
  const side = (nid, ids, role) => h('div', { class: 'bd-side', style: { '--nc': safeColor(model.nationColor(nid)) } },
    h('div', { class: 'bd-h' }, `${model.nationName(nid)} (${role})`),
    h('ul', null, (ids || []).map((id) => h('li', null, unitLine(model, view, id)))));
  const label = (id) => { const i = view.unitIndex.get(id); return i && i.type ? `${model.typeLabel(i.type)} ${id}` : id; };
  // Units the battle did not destroy but that were gone by the end of the turn: a beaten
  // defender with no way to retreat is destroyed after the battle (a separate unit_destroyed
  // event), and a unit can also fall in a later battle of the same turn.
  const fate = new Map();
  for (const it of view.items || []) {
    const e = it.ev;
    if (e && e.type === 'unit_destroyed' && e.unit) fate.set(e.unit, e);
  }
  const loss = (nid) => {
    const l = (ev.losses || {})[nid] || {};
    const d = (l.destroyed || []);
    const ids = nid === ev.attacker ? ev.attacker_units : nid === ev.defender ? ev.defender_units : [];
    const gone = (ids || []).filter((id) => !d.includes(id) && view.unitIndex.get(id) && !view.unitIndex.get(id).alive);
    const noRetreat = gone.filter((id) => { const f = fate.get(id); return f && f.cause === 'no_retreat' && f.region === ev.region; });
    const later = gone.filter((id) => !noRetreat.includes(id));
    return h('div', null,
      `${model.nationName(nid)}: ${num(l.strength_lost)} strength lost`,
      d.length ? `, destroyed ${d.map(label).join(', ')}` : (gone.length ? ', none destroyed in the battle' : ', no units destroyed'),
      noRetreat.length ? `; ${noRetreat.map(label).join(', ')} then destroyed with no way to retreat` : '',
      later.length ? `; ${later.map(label).join(', ')} lost later this turn` : '');
  };
  const origins = (ev.origins || []).map((r) => model.regionName(r));
  const where = ev.kind === 'clash' ? `Met on the border of ${origins.join(' and ') || model.regionName(ev.region)}` :
    `Attacked ${model.regionName(ev.region)}${origins.length ? ' from ' + origins.join(' and ') : ''}`;
  return h('div', { class: 'bd' },
    h('div', { class: 'bd-meta' }, `${where}. ${plural(ev.rounds ?? 0, 'round')}. Strength at the start and at the end of the turn.`),
    h('div', { class: 'bd-sides' }, side(ev.attacker, ev.attacker_units, 'attacker'), side(ev.defender, ev.defender_units, 'defender')),
    h('div', { class: 'bd-loss' }, loss(ev.attacker), loss(ev.defender)));
}

function seaBattleDetail(model, view, ev) {
  const ids = ev.ships && typeof ev.ships === 'object' ? ev.ships : {};
  const nids = Object.keys(ids).sort();
  const line = (id) => {
    const info = view.shipIndex && view.shipIndex.get(id);
    if (!info) return id;
    const before = info.start === null || info.start === undefined ? null : num(info.start);
    const after = info.alive ? num(info.end) : 'sunk';
    return `${info.type || 'ship'} ${id}: ${before === null ? '' : before + ' to '}${after}`;
  };
  const side = (nid) => h('div', { class: 'bd-side', style: { '--nc': safeColor(model.nationColor(nid)) } },
    h('div', { class: 'bd-h' }, model.nationName(nid)),
    h('ul', null, (ids[nid] || []).map((id) => h('li', null, line(id)))));
  const loss = (nid) => {
    const l = (ev.losses || {})[nid] || {};
    const d = l.destroyed || [];
    return h('div', null, `${model.nationName(nid)}: ${num(l.strength_lost)} strength lost`,
      d.length ? `, sunk ${d.join(', ')}` : ', no ships sunk');
  };
  return h('div', { class: 'bd' },
    h('div', { class: 'bd-meta' }, `Met in ${model.zoneName(ev.zone)}. ${plural(ev.rounds ?? 0, 'round')}. Strength at the start and at the end of the turn.`),
    h('div', { class: 'bd-sides' }, nids.map(side)),
    h('div', { class: 'bd-loss' }, nids.map(loss)));
}

/** Renders this turn's events. Returns nothing; rows carry data-seq for the reveal. */
export function renderEventLog(host, model, view, opts) {
  clear(host);
  const showAll = !!(opts && opts.showAll);
  let lastCat = null;
  let shown = 0;
  for (const it of view.items) {
    if (!showAll && (it.kind === 'move' || it.kind === 'blocked' || it.kind === 'ship_move')) continue;       // the map shows them
    if (!showAll && it.cat !== 'fight' && it.cat !== 'comms' && it.cat !== 'tech' && it.cat !== 'command' && it.cat !== 'endings' && it.cat !== 'designs') continue;
    // Outside the truth view only the viewed nation's command events are shown.
    if (it.cat === 'command' && opts && opts.lens && it.ev && it.ev.nation !== opts.lens) continue;
    // A design's name and stats are the designer's; the other nation's view leaves them out, as its panel does.
    if (it.cat === 'designs' && opts && opts.lens && it.ev && it.ev.nation !== opts.lens) continue;
    if (it.kind === 'order' && it.ev && it.ev.general && opts && opts.lens && it.ev.nation !== opts.lens) continue;
    if (it.viaLanding) continue;   // said by the landing line
    let sentence = null;
    try { sentence = named(model, describe(model, view, it)); } catch (e) { sentence = null; }
    if (!sentence) continue;
    if (it.cat !== lastCat) {
      host.appendChild(h('li', { class: 'ev-cat' }, CATEGORY_TITLES[it.cat] || it.cat));
      lastCat = it.cat;
    }
    const color = it.nation || (it.ev && (it.ev.nation || it.ev.attacker || it.ev.to_owner)) || null;
    const style = color ? { '--nc': safeColor(model.nationColor(color)) } : null;
    const body = it.kind === 'message'
      ? h('span', { class: 'msg' }, h('strong', null, `${model.nationName(it.nation)}: `), named(model, it.text))
      : it.kind === 'battle'
      ? h('details', { class: 'ev-battle' }, h('summary', null, sentence), battleDetail(model, view, it.ev))
      : it.kind === 'sea_battle'
      ? h('details', { class: 'ev-battle' }, h('summary', null, sentence), seaBattleDetail(model, view, it.ev))
      : h('span', null, sentence);
    host.appendChild(h('li', { class: `ev ev-${it.kind}`, 'data-seq': it.seq, style },
      h('span', { class: 'tag' }, TAGS[it.kind] || titleCase(String(it.kind).replace(/_/g, ' '))),
      h('div', { class: 'txt' }, body)));
    shown += 1;
  }
  if (!shown) {
    host.appendChild(h('li', { class: 'ev-empty' }, view.n === 0 ? 'Turn 0 is the starting position. Nothing has happened yet.' : showAll ? 'Nothing happened this turn.' : 'Nothing to report this turn.'));
  }
}

// ---- region dossier -------------------------------------------------------------

/** A sea zone: control, coast, neighbours and the fleets in it (only when the turn has ships). */
function renderZoneDossier(host, model, view, zid, pinned, onClose) {
  const z = model.zone(zid);
  const fog = view.fog || null;
  const seen = !fog || !fog.visibleZones || fog.visibleZones.has(zid);
  const ctrl = view.seaControl && view.seaControl[zid];
  host.hidden = false;
  host.style.setProperty('--nc', safeColor(ctrl ? model.nationColor(ctrl) : '#6a8c99'));
  host.classList.toggle('pinned', !!pinned);
  host.appendChild(h('div', { class: 'dz-head' },
    h('div', null, h('h3', null, z.name || zid), h('div', { class: 'dz-id' }, `${zid}, sea zone`)),
    pinned ? h('button', { class: 'x', title: 'Unpin', 'aria-label': 'Unpin', onclick: () => onClose && onClose() }, '×') : null));
  const ports = (z.coast || []).filter((rid) => view.buildings && view.buildings[rid] && Number(view.buildings[rid].port) > 0);
  host.appendChild(h('dl', { class: 'stats small' },
    stat('Control', !seen ? 'unseen' : ctrl ? model.nationName(ctrl) : 'none', seen ? null : 'unk'),
    fog ? stat('Visibility', seen ? 'in sight' : 'out of sight', seen ? null : 'unk') : null,
    stat('Coast', (z.coast || []).map((r) => model.regionName(r)).join(', ') || '-'),
    ports.length ? stat('Ports', ports.map((r) => `${model.regionName(r)}${view.owners[r] ? ` (${model.nationName(view.owners[r])})` : ''}`).join(', ')) : null,
    stat('Neighbours', (z.neighbors || []).map((n) => model.zoneName(n)).join(', ') || '-')));
  const ships = (view.shipsByZone && view.shipsByZone.get(zid)) || [];
  if (ships.length) {
    const rows = ships.map((x) => h('tr', null,
      h('td', { class: 'mono' }, x.id),
      h('td', null, `${model.nationName(x.nation).slice(0, 3)} ${model.typeLabel(x.type) || '?'}`),
      h('td', { class: 'num' }, `${num(x.strength)}/${model.maxStrength(x.type)}`),
      h('td', null, x.believed ? (x.stale ? `seen T${x.seen_turn}` : 'seen now') : (x.order && x.order.type === 'move' ? `sail to ${model.zoneName(x.order.target)}` : 'hold'))));
    host.appendChild(h('table', { class: 'dz-units' },
      h('thead', null, h('tr', null, h('th', null, 'id'), h('th', null, 'ship'), h('th', null, 'str'), h('th', null, 'order'))),
      h('tbody', null, rows)));
  } else {
    host.appendChild(h('div', { class: 'dz-none' }, seen ? 'No ships here.' : 'Nothing known here (out of sight).'));
  }
}

export function renderDossier(host, model, view, rid, pinned, onClose) {
  clear(host);
  if (rid && view.hasShips && model.zone(rid)) { renderZoneDossier(host, model, view, rid, pinned, onClose); return; }
  const r = rid && model.region(rid);
  host.hidden = !r;
  if (!r) return;
  const owner = view.owners[rid];
  const cap = model.isCapital(rid);
  const tdef = (model.catalog.terrain || {})[r.terrain] || {};
  const units = view.unitsByRegion.get(rid) || [];
  const fog = view.fog || null;
  const island = model.isIsland(rid);
  const blockader = view.blockaded && view.blockaded.get(rid);
  host.style.setProperty('--nc', safeColor(owner ? model.nationColor(owner) : '#888888'));
  host.classList.toggle('pinned', !!pinned);

  host.appendChild(h('div', { class: 'dz-head' },
    h('div', null,
      h('h3', null, r.name || rid),
      h('div', { class: 'dz-id' }, `${rid}${cap ? `, capital of ${model.nationName(cap)}` : r.city ? ', city' : ''}${island ? ', island' : ''}`)),
    pinned ? h('button', { class: 'x', title: 'Unpin', 'aria-label': 'Unpin', onclick: () => onClose && onClose() }, '×') : null));
  host.appendChild(h('dl', { class: 'stats small' },
    stat('Owner', owner ? model.nationName(owner) : 'none'),
    stat('Terrain', `${r.terrain || '?'}${tdef.defense_mult ? ` (defence x${tdef.defense_mult}${tdef.rough ? ', rough' : ''})` : ''}`),
    stat('Production', r.resources && r.resources.production !== undefined ? int(r.resources.production) : '-'),
    stat('Capacity', r.capacity !== undefined ? `${r.capacity} per nation` : '-'),
    fog ? stat('Visibility', fog.visible.has(rid) ? (fog.recon.has(rid) ? 'in sight, covered by recon' : 'in sight') : 'in the fog', fog.visible.has(rid) ? null : 'unk') : null,
    island
      ? stat('Island', `no land neighbours; sea zones ${model.zonesOf(rid).map((z) => model.zoneName(z)).join(', ')}`)
      : stat('Neighbours', (r.neighbors || []).map((n) => model.regionName(n)).join(', ') || '-'),
    blockader ? stat('Port', `blockaded by ${model.nationName(blockader)}`, 'blk') : null));
  if (units.length) {
    const named = units.some((u) => typeof u.general === 'string');
    const rows = units.map((u) => h('tr', null,
      h('td', { class: 'mono' }, u.id),
      h('td', null, (model.nationName(u.nation).slice(0, 3)) + ' ' + (model.typeLabel(u.type) || '?')),
      h('td', { class: 'num' }, `${num(u.strength)}/${model.maxStrength(u.type)}`),
      h('td', null, u.believed ? (u.stale ? `seen T${u.seen_turn}` : 'seen now') : orderText(model, u.order)),
      named ? h('td', { class: 'g-cell', style: typeof u.general === 'string' ? { '--gc': generalColor(u.general, view) } : null }, typeof u.general === 'string' ? (view.generalNames.get(u.general) || u.general) : '') : null));
    host.appendChild(h('table', { class: 'dz-units' },
      h('thead', null, h('tr', null, h('th', null, 'id'), h('th', null, 'unit'), h('th', null, 'str'), h('th', null, 'order'), named ? h('th', null, 'general') : null)),
      h('tbody', null, rows)));
  } else {
    host.appendChild(h('div', { class: 'dz-none' }, fog && !fog.visible.has(rid) ? 'Nothing known here (in the fog).' : 'No units here.'));
  }
}

// ---- outcome banner ---------------------------------------------------------------

/** The card about the end of the war, for the page to show or hide; `acts`: {close, again}. */
export function renderOutcome(host, model, outcome, { close = () => {}, again = () => {} } = {}) {
  clear(host);
  if (!outcome) return;
  const { winner, type } = outcome, by = outcome.by ? model.nationName(outcome.by) : '';
  if (winner) host.style.setProperty('--nc', safeColor(model.nationColor(winner)));
  const headline = type === 'collapse' ? `${by} collapses` : type === 'surrender' ? `${by} surrenders` : type === 'peace' ? 'Peace is signed'
    : winner ? `${model.nationName(winner)} wins` : 'A draw';
  const strength = outcome.strength || {}, ids = model.nationIds.filter((n) => strength[n]);
  const row = (label, key, say = int) => h('tr', null, h('th', null, label), ids.map((id) => h('td', null, say(strength[id][key]))));
  host.append(h('div', { class: `cd-head${winner ? '' : ' plain'}` }, h('h2', null, headline), h('p', null, outcomeSentence(model, outcome).replace(/^Game over on t/, 'T')),
    h('button', { type: 'button', class: 'x', title: 'Close', 'aria-label': 'Close', onclick: close }, '×')));
  if (ids.length) {
    host.appendChild(h('div', { class: 'cd-body' }, h('table', null, h('thead', null, h('tr', null, h('th', null, 'At the end'), ids.map((id) => h('th', { style: { '--nc': safeColor(model.nationColor(id)) } }, model.nationName(id))))),
      h('tbody', null, row('Strength', 'total_strength', num), row('Units', 'units'), row('Regions', 'regions'), row('Points', 'production_points')))));
  }
  host.appendChild(h('div', { class: 'acts' }, h('button', { type: 'button', class: 'btn main', onclick: again }, 'Watch it again'), h('a', { class: 'btn', href: '?picker=1' }, 'Another war')));
}

export { countByType };
