// Side panels and text views: nation panels, event log, region dossier,
// outcome banner and the strength-over-time strip. Everything is built with
// DOM calls (never innerHTML) because names and commentary are model-written.

import { h, s, clear, int, num, money, dateLabel, titleCase, plural, safeColor, clamp } from './util.js';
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

export function renderNationPanel(host, ctx) {
  const { model, store, view, nid } = ctx;
  // lens: the nation whose belief view is on the map. Its opponent's hidden
  // totals are then shown as unknown or believed, never as the true values.
  const lens = ctx.lens && ctx.lens !== nid && view.beliefs && view.beliefs[ctx.lens] ? ctx.lens : null;
  const nation = model.nation(nid);
  const rec = (view.record.leaders || {})[nid] || null;
  const st = view.stats[nid] || {};
  const color = safeColor(nation.color);
  clear(host);
  host.style.setProperty('--nc', color);

  host.appendChild(h('header', { class: 'np-head' },
    h('span', { class: 'np-swatch' }),
    h('div', null,
      h('h2', null, nation.name),
      h('div', { class: 'np-leader' }, leaderLine(nation.leader, rec)))));

  // War diary
  const diary = h('div', { class: 'diary' },
    h('div', { class: 'diary-h' }, `War diary · ${dateLabel(view.date) || 'turn ' + view.n}`));
  const text = rec && typeof rec.commentary === 'string' ? rec.commentary.trim() : '';
  diary.appendChild(h('p', { class: 'diary-t' + (text ? '' : ' empty') }, text || (view.n === 0 ? 'The armies stand ready.' : 'No entry this turn.')));
  host.appendChild(diary);

  // Message sent to the other side this turn (fog games only)
  if (view.messages) {
    const m = typeof view.messages[nid] === 'string' ? view.messages[nid].trim() : '';
    const to = model.otherNation(nid);
    host.appendChild(h('div', { class: 'msgbox' + (m ? '' : ' none') },
      h('div', { class: 'diary-h' }, `Message${to ? ' to ' + model.nationName(to) : ''}`),
      h('p', { class: 'msg-t' }, m || 'No message this turn.')));
  }

  if (lens) {
    host.appendChild(h('div', { class: 'np-belief' },
      `Seen through ${model.nationName(lens)}'s eyes: hidden totals are not shown as fact.`));
  }

  if (rec && rec.missed_deadline) {
    host.appendChild(h('div', { class: 'missed' },
      h('strong', null, 'MISSED DEADLINE'),
      h('span', null, rec.miss_reason ? String(rec.miss_reason) : 'no reason given')));
  }

  const ownView = !(ctx.lens && ctx.lens !== nid);
  const showStaff = view.hasStaff && view.staff[nid] && ownView;
  const showAdv = view.hasAdvisers && view.advisers[nid] && ownView;
  if (showStaff) host.appendChild(staffPanel(model, view, nid, showAdv));
  else if (showAdv) host.appendChild(h('div', { class: 'staff' }, adviserBlock(model, view, nid)));

  renderDocuments(host, ctx, rec);

  const q = st.queue || [];
  const queueText = q.length
    ? `${q.length}: ` + q.map((b) => `${model.typeLabel(b.unit_type)} (${b.turns_left})`).join(', ')
    : 'none';
  let rows;
  if (lens) {
    const known = (view.beliefs[lens].enemy_units || []);
    const seenSum = known.reduce((t, u) => t + (Number(u.strength) || 0), 0);
    rows = [
      stat('Production points', 'unknown', 'unk'),
      stat('Income this turn', st.income === null || st.income === undefined ? '-' : '+' + int(st.income)),
      stat('Units alive', `${known.length} known`, 'unk'),
      stat('Total strength', `~${num(seenSum)} seen`, 'unk'),
      stat('Regions held', int(st.regions)),
      stat('Build queue', 'unknown', 'queue unk'),
    ];
    if (view.hasShips) rows.splice(3, 0, stat('Ships afloat', `${(view.beliefs[lens].enemy_ships || []).length} known`, 'unk'));
  } else {
    // Naval stage B: the income event says how much of the income came from ports and which ports were blockaded.
    const inc = ((view.record && view.record.events) || []).find((e) => e && e.type === 'income' && e.nation === nid) || {};
    const portNote = typeof inc.ports === 'number' ? ` (ports ${int(inc.ports)})` : '';
    const blk = Array.isArray(inc.blockaded) ? inc.blockaded : [...view.blockaded.keys()].filter((r) => view.owners[r] === nid);
    rows = [
      stat('Production points', st.pp === null || st.pp === undefined ? '-' : int(st.pp)),
      stat('Income this turn', st.income === null || st.income === undefined ? '-' : '+' + int(st.income) + portNote),
      stat('Units alive', int(st.units)),
      stat('Total strength', num(st.strength)),
      stat('Regions held', int(st.regions)),
      stat('Build queue', queueText, 'queue'),
    ];
    if (view.hasShips) rows.splice(3, 0, stat('Ships afloat', shipLine(model, view, nid)));
    if (blk.length) rows.splice(2, 0, stat('Blockaded ports', blk.map((r) => model.regionName(r)).join(', '), 'blk'));
  }
  host.appendChild(h('dl', { class: 'stats' }, rows));
  if (view.hasEconomy) host.appendChild(economyPanel(ctx, st, !!lens));
  if (view.hasTech) host.appendChild(techPanel(ctx, st, lens));
  if (ownView) { const dp = designsPanel(model, view, nid); if (dp) host.appendChild(dp); }

  // Tokens, cost, latency
  const u = (rec && rec.usage) || {};
  const total = store.runningCost(nid, view.n);
  const totalText = view.n >= store.latest && store.manifest.totals && store.manifest.totals.by_nation && store.manifest.totals.by_nation[nid]
    ? money(store.manifest.totals.by_nation[nid].cost_usd)
    : total === null ? 'loading...' : money(total);
  const deadline = store.manifest.settings && store.manifest.settings.deadline_s;
  const hasRec = !!rec;
  host.appendChild(h('div', { class: 'usage' },
    h('div', { class: 'usage-h' }, 'This turn'),
    h('dl', { class: 'stats small' },
      stat('Tokens in', hasRec ? int(u.input_tokens) : '-'),
      stat('Tokens out', hasRec ? int(u.output_tokens) : '-'),
      stat('Cache read', hasRec ? int(u.cache_read_input_tokens) : '-'),
      stat('Cache write', hasRec ? int(u.cache_creation_input_tokens) : '-'),
      stat('Cost', hasRec ? money(rec.cost_usd) : '-'),
      hasRec && Number(rec.late_cost_usd) > 0 ? stat('Late cost', `+${money(Number(rec.late_cost_usd))}`, 'late') : null,
      stat('Latency', hasRec && typeof rec.latency_s === 'number' ? `${num(rec.latency_s)} s${deadline ? ` of ${num(deadline, 0)}` : ''}` : '-'),
      stat('Game total', totalText)),
    hasRec && Number(rec.late_cost_usd) > 0
      ? h('div', { class: 'late-note' }, 'Late cost: an earlier call that finished after its deadline, charged to this turn.') : null,
    wholeGame(store, nid)));

  // Rejections
  const rej = (view.record.rejections || {})[nid] || [];
  if (rej.length) {
    host.appendChild(h('div', { class: 'rejections' },
      h('div', { class: 'usage-h' }, `Rejected orders (${rej.length})`),
      h('ul', null, rej.map((r) => h('li', null,
        h('span', { class: 'rej-order' }, describeOrder(model, r && r.order)),
        h('span', { class: 'rej-why' }, (r && r.reason) ? String(r.reason) : 'no reason given'))))));
  }
}

/** Phase 6: a nation's Staff panel. Every name, directive and report is model-written, so all of it goes in as text. */
function staffPanel(model, view, nid, withAdviser) {
  const list = view.staff[nid];
  const nation = model.nation(nid);
  const spec = nation.generalsSpec ? leaderLine(nation.generalsSpec, null).replace(' leader', '') : null;
  const box = h('div', { class: 'staff' },
    h('div', { class: 'diary-h' }, `Staff (${list.length})`),
    spec ? h('div', { class: 'staff-spec' }, `Generals: ${spec}`) : null);
  if (!list.length) box.appendChild(h('p', { class: 'staff-none' }, 'No generals. The leader commands every unit.'));
  for (const g of list) {
    const r = g.rec;
    const unpaid = !!r && r.missed_deadline && r.miss_reason === 'unpaid';
    const missed = !!r && r.missed_deadline && !unpaid;
    const report = r && typeof r.report === 'string' ? r.report.trim() : '';
    box.appendChild(h('div', { class: 'general' + (unpaid ? ' unpaid' : missed ? ' missed-g' : ''), style: { '--gc': generalColor(g.id, view) } },
      h('div', { class: 'g-head' },
        h('span', { class: 'g-ring' }),
        h('strong', null, g.name),
        h('span', { class: 'mono g-id' }, g.id),
        g.appointed !== undefined ? h('span', { class: 'g-since' }, `since turn ${g.appointed}`) : null),
      h('div', { class: 'g-units' }, `${plural(g.units, 'unit')}, strength ${num(g.strength)}${r && Array.isArray(r.units) && r.units.length ? ` (${r.units.join(', ')})` : ''}`),
      h('div', { class: 'g-dir' }, h('span', { class: 'g-k' }, 'Directive'),
        g.directive ? ` ${g.directive}` : ' none', g.directiveTurn !== undefined ? h('span', { class: 'g-since' }, ` (turn ${g.directiveTurn})`) : null),
      unpaid ? h('div', { class: 'g-flag' }, h('strong', null, 'UNPAID'), h('span', null, 'not called this turn')) : null,
      missed ? h('div', { class: 'g-flag' }, h('strong', null, 'MISSED'), h('span', null, r.miss_reason ? String(r.miss_reason) : 'no reason given')) : null,
      !unpaid && !missed && r ? h('div', { class: 'g-rep' + (report ? '' : ' empty') }, h('span', { class: 'g-k' }, 'Report'), report ? ` ${report}` : ' none') : null));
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
    h('div', { class: 'diary-h' }, 'Adviser'),
    spec ? h('div', { class: 'staff-spec' }, `Adviser: ${leaderLine(spec, r).replace(' leader', '')}`) : null);
  if (!a.has && !r) {
    box.appendChild(h('p', { class: 'staff-none' }, a.dismissedNow ? 'none (dismissed this turn)' : 'none'));
    return box;
  }
  if (!a.has) box.appendChild(h('div', { class: 'a-note' }, 'Dismissed this turn; he answered before he went.'));
  if (a.has) {
    box.appendChild(h('div', { class: 'a-q' }, h('span', { class: 'g-k' }, 'Question'), ` ${a.question || 'none'}`,
      a.questionTurn !== undefined ? h('span', { class: 'g-since' }, ` (turn ${a.questionTurn})`) : null,
      a.appointed !== undefined ? h('span', { class: 'g-since' }, `, since turn ${a.appointed}`) : null));
  }
  if (!r) {
    box.appendChild(h('div', { class: 'g-rep empty' }, a.appointedNow ? 'Appointed this turn; no paper yet.' : 'No paper this turn.'));
    return box;
  }
  const asked = typeof r.question === 'string' ? r.question : '';
  if (asked && (!a.has || asked !== a.question || (a.dismissedNow && a.appointedNow))) box.appendChild(h('div', { class: 'a-q' }, h('span', { class: 'g-k' }, 'Answered'), ` ${asked}`));
  if (unpaid) box.appendChild(h('div', { class: 'g-flag' }, h('strong', null, 'UNPAID'), h('span', null, 'not called this turn')));
  else if (missed) box.appendChild(h('div', { class: 'g-flag' }, h('strong', null, 'MISSED'), h('span', null, r.miss_reason ? String(r.miss_reason) : 'no reason given')));
  else {
    const paper = typeof r.paper === 'string' ? r.paper.trim() : '';
    box.appendChild(h('div', { class: 'g-rep a-paper' + (paper ? '' : ' empty') }, h('span', { class: 'g-k' }, 'Paper'), paper ? ` ${paper}` : ' none'));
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

function economyPanel(ctx, st, hidden) {
  const { model, store, view, nid } = ctx;
  const box = h('div', { class: 'economy' }, h('div', { class: 'usage-h' }, 'Economy'));
  if (hidden) {
    box.appendChild(h('div', { class: 'eco-unk' }, 'Men, points and works are not known from here.'));
    return box;
  }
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
  if (view.hasSupply) box.appendChild(h('div', { class: 'eco-cut' + (st.cutOff ? ' on' : '') }, `Cut off: ${plural(st.cutOff || 0, 'region')}`));
  const works = st.works || [];
  box.appendChild(h('div', { class: 'eco-q-h' }, `Construction${works.length ? ` (${works.length})` : ''}`));
  box.appendChild(works.length
    ? h('ul', { class: 'eco-q' }, works.map((w) => h('li', null,
      h('span', null, `${buildingText(model, w.building)} at ${model.regionName(w.region)}`),
      h('span', { class: 'eco-turns' }, `${w.turns_left} ${w.turns_left === 1 ? 'turn' : 'turns'}`))))
    : h('div', { class: 'eco-none' }, 'Nothing under construction.'));
  return box;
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
  return h('div', { class: 'designpanel' }, h('div', { class: 'usage-h' }, 'Designs'),
    h('ul', { class: 'design-list' }, ids.map((id) => {
      const d = ds[id] || {};
      const retired = d.retired !== null && d.retired !== undefined;
      return h('li', { class: retired ? 'retired' : '' },
        `${d.name ?? id} (${id}), on ${d.base}: attack ${d.attack}, defense ${d.defense}, speed ${d.speed}, max ${d.max_strength}, cost ${d.cost}${retired ? `, retired on turn ${d.retired}` : ''}`);
    })));
}

function techPanel(ctx, st, lens) {
  const { model, store, view, nid } = ctx;
  const box = h('div', { class: 'techpanel' }, h('div', { class: 'usage-h' }, 'Technology'));
  const fields = (model.catalog && model.catalog.tech && model.catalog.tech.fields) || {};
  const ids = Object.keys(fields).sort();
  if (lens) {
    // The enemy as the lens nation believes it: only minimums it has seen.
    const mins = (view.beliefs[lens] && view.beliefs[lens].enemy_tech_min) || {};
    box.appendChild(h('div', { class: 'eco-unk' }, 'Only what has been seen of their units shows. Progress and research are not known.'));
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
        h('span', { class: 'tech-lv' }, `level ${level}/${top}`),
        h('span', { class: 'tech-a' }, pts ? `+${int(pts)} a turn` : 'idle')),
      level >= top ? h('div', { class: 'tech-done' }, 'Complete')
        : h('div', { class: 'tech-p' }, bar, h('span', null, price ? `${int(progress)} / ${int(price)}` : `${int(progress)} points`)),
      reached.length ? h('div', { class: 'tech-h' }, reached.map((n, i) => `L${i + 1} turn ${n}`).join(' · ')) : null);
  })));
  const rs = box.appendChild(h('div', { class: 'eco-row' },
    h('div', { class: 'eco-t' }, h('span', { class: 'eco-l' }, 'Research'),
      h('span', { class: 'eco-v' }, int(Object.values(alloc).reduce((a, v) => a + (Number(v) || 0), 0))),
      h('span', { class: 'eco-i' }, 'points a turn')),
    sparkline(store, nid, view.n, 'rs', safeColor(model.nationColor(nid)))));
  return box;
}

function wholeGame(store, nid) {
  const t = store.manifest.totals && store.manifest.totals.by_nation && store.manifest.totals.by_nation[nid];
  if (!t || typeof t !== 'object') return null;
  return h('div', { class: 'whole' },
    h('div', { class: 'usage-h' }, 'Whole game so far'),
    h('dl', { class: 'stats small' },
      stat('Tokens in / out', `${int(t.input_tokens)} / ${int(t.output_tokens)}`),
      t.cache_read_input_tokens !== undefined || t.cache_creation_input_tokens !== undefined
        ? stat('Cache read / write', `${int(t.cache_read_input_tokens || 0)} / ${int(t.cache_creation_input_tokens || 0)}`) : null,
      stat('Cost', money(t.cost_usd))));
}

// ---- event log ----------------------------------------------------------------

const TAGS = {
  move: 'MOVE', retreat: 'RETREAT', blocked: 'BLOCKED', battle: 'BATTLE', destroyed: 'LOST', capture: 'TAKEN',
  order: 'ORDER', recon: 'RECON', message: 'MSG', build_started: 'BUILD', built: 'BUILT', construction_started: 'WORKS', construction_done: 'WORKS', construction_lost: 'LOST', rail_move: 'RAIL', recovery: 'RECOVER', build_delayed: 'DELAY', supply_cut: 'CUT OFF', supply_restored: 'REJOINED', attrition: 'ATTRITION', build_lost: 'LOST', income: 'INCOME', fleet_order_set: 'FLEET', ship_move: 'SAILED', sea_battle: 'SEA BATTLE', ship_sunk: 'SUNK', ship_retreat: 'RETREAT', landing: 'LANDING', landing_cancelled: 'CALLED OFF', ship_built: 'LAUNCHED', bombing: 'BOMBED', research_set: 'RESEARCH', research: 'RESEARCH', tech_breakthrough: 'BREAKTHROUGH', game_over: 'END',
  command_upkeep: 'UPKEEP', general_unpaid: 'UNPAID', overruled: 'OVERRULED', general_appointed: 'APPOINTED', general_assigned: 'ASSIGNED', directive_set: 'DIRECTIVE', general_dismissed: 'DISMISSED', general_retired: 'RETIRED',
  adviser_appointed: 'ADVISER', question_set: 'QUESTION', adviser_dismissed: 'DISMISSED', adviser_upkeep: 'UPKEEP', adviser_unpaid: 'UNPAID',
  peace_offered: 'OFFER', peace_lapsed: 'LAPSED', peace_agreed: 'AGREED', collapse_clock: 'COLLAPSE',
};

function unitLine(model, view, id) {
  const info = view.unitIndex.get(id);
  if (!info) return `${id}`;
  const before = info.start === null || info.start === undefined ? null : num(info.start);
  const after = info.alive ? num(info.end) : 'destroyed';
  const prefix = `${model.typeLabel(info.type) || 'unit'} ${id}`;
  if (before === null) return `${prefix}: ${after}`;
  return `${prefix}: ${before} → ${after}`;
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
    h('div', { class: 'bd-meta' }, `${where}. ${plural(ev.rounds ?? 0, 'round')}. Strength shown as start of turn → end of turn.`),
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
    return `${info.type || 'ship'} ${id}: ${before === null ? '' : before + ' → '}${after}`;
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
    h('div', { class: 'bd-meta' }, `Met in ${model.zoneName(ev.zone)}. ${plural(ev.rounds ?? 0, 'round')}. Strength shown as start of turn → end of turn.`),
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
    if (!showAll && it.cat !== 'fight' && it.cat !== 'comms' && it.cat !== 'tech' && it.cat !== 'command' && it.cat !== 'endings' && it.cat !== 'designs') continue;
    // Outside the truth view only the viewed nation's command events are shown.
    if (it.cat === 'command' && opts && opts.lens && it.ev && it.ev.nation !== opts.lens) continue;
    // A design's name and stats are the designer's; the other nation's view leaves them out, as its panel does.
    if (it.cat === 'designs' && opts && opts.lens && it.ev && it.ev.nation !== opts.lens) continue;
    if (it.kind === 'order' && it.ev && it.ev.general && opts && opts.lens && it.ev.nation !== opts.lens) continue;
    if (it.viaLanding) continue;   // said by the landing line
    let sentence = null;
    try { sentence = describe(model, view, it); } catch (e) { sentence = null; }
    if (!sentence) continue;
    if (it.cat !== lastCat) {
      host.appendChild(h('li', { class: 'ev-cat' }, CATEGORY_TITLES[it.cat] || it.cat));
      lastCat = it.cat;
    }
    const color = it.nation || (it.ev && (it.ev.nation || it.ev.attacker || it.ev.to_owner)) || null;
    const style = color ? { '--nc': safeColor(model.nationColor(color)) } : null;
    const tick = it.tick ?? (it.ev && it.ev.tick);
    const body = it.kind === 'message'
      ? h('span', { class: 'msg' }, h('strong', null, `${model.nationName(it.nation)}: `), it.text)
      : it.kind === 'battle'
      ? h('details', { class: 'ev-battle' }, h('summary', null, sentence), battleDetail(model, view, it.ev))
      : it.kind === 'sea_battle'
      ? h('details', { class: 'ev-battle' }, h('summary', null, sentence), seaBattleDetail(model, view, it.ev))
      : h('span', null, sentence);
    host.appendChild(h('li', { class: `ev ev-${it.kind}`, 'data-seq': it.seq, style },
      h('span', { class: 'tag' }, TAGS[it.kind] || it.kind.toUpperCase()),
      h('span', { class: 'tk' }, tick ? `t${tick}` : ''),
      h('div', { class: 'txt' }, body)));
    shown += 1;
  }
  if (!shown) {
    host.appendChild(h('li', { class: 'ev-empty' }, view.n === 0 ? 'Turn 0 is the starting position. Nothing has happened yet.' : 'No reportable events this turn.'));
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
    h('div', null, h('h3', null, z.name || zid), h('div', { class: 'dz-id' }, `${zid} · sea zone`)),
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
      h('div', { class: 'dz-id' }, `${rid}${cap ? ` · capital of ${model.nationName(cap)}` : r.city ? ' · city' : ''}${island ? ' · island' : ''}`)),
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

export function renderOutcome(host, model, outcome) {
  clear(host);
  host.hidden = !outcome;
  if (!outcome) return;
  const winner = outcome.winner;
  const draw = !winner;
  host.classList.toggle('draw', draw);
  host.style.setProperty('--nc', safeColor(winner ? model.nationColor(winner) : '#6b5a3e'));
  const byName = outcome.by ? model.nationName(outcome.by).toUpperCase() : '';
  const headline = outcome.type === 'collapse' ? `${byName} COLLAPSED`
    : outcome.type === 'surrender' ? `${byName} SURRENDERED`
    : outcome.type === 'peace' ? 'PEACE SIGNED'
    : outcome.type === 'mutual_collapse' ? 'DRAW — BOTH NATIONS COLLAPSED'
    : draw
      ? (outcome.type === 'mutual_capture' ? 'DRAW — BOTH CAPITALS FELL' : 'DRAW — THE ERA ENDS')
      : `${model.nationName(winner).toUpperCase()} VICTORIOUS`;
  host.appendChild(h('div', { class: 'ob-main' },
    h('div', { class: 'ob-stamp' }, headline),
    h('p', null, outcomeSentence(model, outcome)),
    draw ? h('p', { class: 'ob-note' }, 'Strength comparison at the end of the war:') : null));
  const strength = outcome.strength || {};
  const ids = model.nationIds.filter((n) => strength[n]);
  if (ids.length) {
    host.appendChild(h('table', { class: 'ob-table' },
      h('thead', null, h('tr', null, h('th', null, ''), h('th', null, 'Units'), h('th', null, 'Strength'), h('th', null, 'Regions'), h('th', null, 'Points'))),
      h('tbody', null, ids.map((id) => {
        const st = strength[id];
        return h('tr', { style: { '--nc': safeColor(model.nationColor(id)) } },
          h('th', null, h('span', { class: 'dot' }), model.nationName(id)),
          h('td', null, int(st.units)), h('td', null, num(st.total_strength)), h('td', null, int(st.regions)), h('td', null, int(st.production_points)));
      }))));
  }
}

// ---- strength strip -----------------------------------------------------------------

export function renderStrip(host, model, store, cur, metric, onSeek) {
  clear(host);
  const W = Math.max(280, host.clientWidth || 600), H = 92;
  const padL = 34, padR = 8, padT = 8, padB = 16;
  const last = Math.max(store.latest, 1);
  const val = (sm, nid) => {
    const n = sm.nations[nid];
    if (!n) return null;
    return metric === 'regions' ? n.regions : n.strength;
  };
  let max = 1;
  for (const sm of store.summaries.values()) for (const nid of model.nationIds) max = Math.max(max, val(sm, nid) || 0);
  max = metric === 'regions' ? Math.ceil(max) : Math.ceil(max / 10) * 10;
  const x = (n) => padL + ((W - padL - padR) * n) / last;
  const y = (v) => padT + (H - padT - padB) * (1 - v / max);

  const svg = s('svg', { class: 'strip-svg', width: W, height: H, viewBox: `0 0 ${W} ${H}` });
  for (const f of [0, 0.5, 1]) {
    svg.appendChild(s('line', { class: 'grid', x1: padL, x2: W - padR, y1: y(max * f), y2: y(max * f) }));
    svg.appendChild(s('text', { class: 'axis', x: padL - 4, y: y(max * f) + 3, 'text-anchor': 'end' }, String(Math.round(max * f))));
  }
  svg.appendChild(s('text', { class: 'axis', x: padL, y: H - 3 }, '0'));
  svg.appendChild(s('text', { class: 'axis', x: W - padR, y: H - 3, 'text-anchor': 'end' }, `turn ${last}`));
  for (const nid of model.nationIds) {
    let d = '', pen = false;
    for (let n = 0; n <= last; n++) {
      const sm = store.summaries.get(n);
      const v = sm ? val(sm, nid) : null;
      if (v === null || v === undefined) { pen = false; continue; }
      d += `${pen ? 'L' : 'M'}${x(n).toFixed(1)} ${y(v).toFixed(1)}`;
      pen = true;
    }
    if (d) svg.appendChild(s('path', { class: 'line', d, stroke: safeColor(model.nationColor(nid)) }));
  }
  svg.appendChild(s('line', { class: 'cursor', x1: x(cur), x2: x(cur), y1: padT, y2: H - padB }));
  const sm = store.summaries.get(cur);
  for (const nid of model.nationIds) {
    const v = sm ? val(sm, nid) : null;
    if (v !== null && v !== undefined) {
      svg.appendChild(s('circle', { class: 'dot', cx: x(cur), cy: y(v), r: 3.4, fill: safeColor(model.nationColor(nid)) }));
    }
  }
  const seek = (e) => {
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    onSeek(clamp(Math.round(((px - padL) / (W - padL - padR)) * last), 0, store.latest));
  };
  let down = false;
  svg.addEventListener('pointerdown', (e) => { down = true; svg.setPointerCapture(e.pointerId); seek(e); });
  svg.addEventListener('pointermove', (e) => { if (down) seek(e); });
  svg.addEventListener('pointerup', () => { down = false; });
  host.appendChild(svg);
}

export { countByType };
