// Run model (static facts about a run) and per-turn view model (everything a
// renderer needs for one turn, derived from the turn file and its predecessor).

import { plural, titleCase, num } from './util.js';

export const UNIT_ORDER = ['infantry', 'cavalry', 'artillery', 'tank'];

export class RunModel {
  constructor(manifest, map, catalog) {
    this.manifest = manifest;
    this.map = map;
    this.catalog = catalog || { units: {}, terrain: {}, rules: {} };
    this.regions = new Map((map.regions || []).map((r) => [r.id, r]));
    // Sea zones (naval step): drawn only for turns whose state has ships.
    this.zones = new Map((Array.isArray(map.sea_zones) ? map.sea_zones : []).filter((z) => z && typeof z.id === 'string').map((z) => [z.id, z]));
    const mapNations = new Map((map.nations || []).map((n) => [n.id, n]));
    // Prefer manifest order and leader info; fall back to the map's nations.
    const ids = (manifest.nations && manifest.nations.length ? manifest.nations : map.nations || []).map((n) => n.id);
    this.nationIds = ids;
    // Stage B: nations with an adviser seat (settings, else the manifest's adviser specs).
    const st = isObj(manifest.settings) ? manifest.settings : {};
    this.adviserNations = new Set(Array.isArray(st.adviser_nations) ? st.adviser_nations.filter((x) => typeof x === 'string') : []);
    for (const n of manifest.nations || []) if (n && isObj(n.adviser) && typeof n.id === 'string') this.adviserNations.add(n.id);
    this.designDefs = new Map();
    this.nations = new Map();
    for (const id of ids) {
      const m = mapNations.get(id) || {};
      const mf = (manifest.nations || []).find((n) => n.id === id) || {};
      this.nations.set(id, {
        id,
        name: m.name || mf.name || id,
        color: m.color || mf.color || '#777777',
        capital: m.capital || null,
        leader: mf.leader || null,
        // Phase 6: the spec that plays this nation's generals (absent without a staff).
        generalsSpec: isObj(mf.generals) ? mf.generals : null,
        // Stage B: the spec that plays this nation's adviser (absent without an adviser seat).
        adviserSpec: isObj(mf.adviser) ? mf.adviser : null,
      });
    }
  }

  nation(id) { return this.nations.get(id) || { id, name: String(id ?? '?'), color: '#777777', capital: null, leader: null }; }
  nationName(id) { return this.nation(id).name; }
  nationColor(id) { return this.nation(id).color; }
  region(id) { return this.regions.get(id) || null; }
  regionName(id) { const r = this.regions.get(id); return r && r.name ? r.name : String(id ?? '?'); }
  zone(id) { return this.zones.get(id) || null; }
  zoneName(id) { const z = this.zones.get(id); return z && z.name ? z.name : String(id ?? '?'); }
  /** Sea zones whose coast lists a region (the zones it touches). */
  zonesOf(rid) { return [...this.zones.values()].filter((z) => Array.isArray(z.coast) && z.coast.includes(rid)).map((z) => z.id).sort(); }
  /** A region with no land neighbours that touches the sea (the map's own rule for an island). */
  isIsland(rid) { const r = this.regions.get(rid); return !!r && !(r.neighbors || []).length && this.zonesOf(rid).length > 0; }
  shipDef(type) { return (this.catalog.ships && this.catalog.ships[type]) || null; }
  /** Naval stage B: some building earns income (a port), so a blockade means something (contract 16.5). */
  get portsEarn() { const b = this.catalog.buildings; return !!b && Object.values(b).some((d) => d && Number(d.income) > 0); }
  /** Naval stage B: some ship type bombards the shore (contract 16.6). */
  get shipsBombard() { const t = this.catalog.ships; return !!t && Object.values(t).some((d) => d && Number(d.bombard) > 0); }
  /** A type of unit or of ship: units are looked up first, then ships. */
  unitDef(type) {
    const u = this.catalog.units && this.catalog.units[type];
    if (u) return u;
    const dd = this.designDefs.get(type);
    if (dd) return dd;
    return this.shipDef(type);
  }
  /**
   * Phase 7 stage B (contract 19.11): remember the leader-designed unit types a turn's state holds. A design is never
   * in catalog.json; its id is never reused, so the definitions gathered from any turn serve every turn.
   * Each is its base's definition with the design's name, stats and cost and `design: true`.
   */
  noteDesigns(state) {
    const nations = state && isObj(state.nations) ? state.nations : null;
    if (!nations) return;
    for (const nid of Object.keys(nations)) {
      const ds = nations[nid] && nations[nid].designs;
      if (!isObj(ds)) continue;
      for (const id of Object.keys(ds)) {
        const d = ds[id];
        if (!isObj(d) || this.designDefs.has(id) || (this.catalog.units && this.catalog.units[id])) continue;
        const base = (this.catalog.units && this.catalog.units[d.base]) || {};
        this.designDefs.set(id, {
          ...base, name: typeof d.name === 'string' && d.name ? d.name : id,
          attack: d.attack, defense: d.defense, speed: d.speed, max_strength: d.max_strength, cost: d.cost,
          design: true, base: d.base, nation: nid,
        });
      }
    }
  }
  /** A unit type as a short label for lists of ids: a design's name, anything else as it is. */
  typeLabel(type) { const d = this.designDefs.get(type); return d ? d.name : type; }
  unitName(type) { const d = this.unitDef(type); return (d && d.name) || titleCase(type); }
  maxStrength(type) { const d = this.unitDef(type); return (d && Number(d.max_strength)) || 10; }
  otherNation(id) { return this.nationIds.find((n) => n !== id) || null; }
  isCapital(rid) { for (const n of this.nations.values()) if (n.capital === rid) return n.id; return null; }
}

export function orderText(model, order) {
  if (!order || order.type === 'hold') return 'hold';
  if (order.type === 'move') return `move to ${model.regionName(order.target)}`;
  return String(order.type || '?');
}

const CAT = {
  order_set: 'orders', build_started: 'orders',
  move: 'fight', move_blocked: 'fight', retreat: 'fight', battle: 'fight',
  unit_destroyed: 'fight', capture: 'fight', game_over: 'fight',
  unit_built: 'econ', build_delayed: 'econ', build_lost: 'econ', income: 'econ',
  recon: 'orders',
  // Economy events (phase 4); absent from runs without the economy.
  construction_started: 'econ', construction_lost: 'econ', construction_done: 'econ', recovery: 'econ',
  rail_move: 'fight',
  // Supply events (phase 4 stage C); absent from runs without supply.
  supply_cut: 'fight', supply_restored: 'fight', attrition: 'fight',
  // Research events (phase 5); absent from runs without tech.
  bombing: 'fight',
  research_set: 'orders', research: 'econ', tech_breakthrough: 'tech',
  // Naval events (naval step stage A); absent from runs without navy.
  fleet_order_set: 'orders', ship_move: 'fight', sea_battle: 'fight', ship_sunk: 'fight',
  // Command events (phase 6); absent from runs without generals.
  adviser_appointed: 'command', question_set: 'command', adviser_dismissed: 'command', adviser_upkeep: 'command', adviser_unpaid: 'command',
  command_upkeep: 'command', general_unpaid: 'command', overruled: 'command', general_appointed: 'command',
  general_assigned: 'command', directive_set: 'command', general_dismissed: 'command', general_retired: 'command',
  // Phase 7 stage A: peace and collapse; absent from runs without them.
  peace_offered: 'endings', peace_lapsed: 'endings', peace_agreed: 'endings', collapse_clock: 'endings',
  design_made: 'designs', design_retired: 'designs',
  ship_retreat: 'fight', landing: 'fight', landing_cancelled: 'fight', ship_built: 'econ',
};
/** A tech field's display name from the run's catalog, else its id. */
export function techFieldName(model, id) {
  const f = model.catalog && model.catalog.tech && model.catalog.tech.fields && model.catalog.tech.fields[id];
  return (f && typeof f.name === 'string' && f.name) || String(id);
}

export const CATEGORY_TITLES = { orders: 'Orders issued', fight: 'The fighting', econ: 'Production and income', tech: 'Breakthroughs', comms: 'Messages', command: 'Command', endings: 'Peace and collapse', designs: 'Designs' };

/**
 * Blockaded ports (contract 16.5): a region with a port whose every zone is held by a nation other than its owner.
 * Returns Map region -> the nation that holds its zones (the first zone's holder when several nations do).
 * Empty unless the run's ports earn income. `buildings` and `seaControl` are whatever the view knows, so a belief view passes its own filtered ones.
 */
export function blockadedPorts(model, buildings, seaControl, owners) {
  const out = new Map();
  // A stage A run (no port income) has no blockade, and looks as it did (contract 16.9).
  if (!model.portsEarn || !buildings || !seaControl || !model.zones.size) return out;
  for (const rid of Object.keys(buildings).sort()) {
    const b = buildings[rid];
    const owner = owners[rid];
    if (!owner || !b || typeof b !== 'object' || !(Number(b.port) > 0)) continue;
    const zs = model.zonesOf(rid);
    if (!zs.length) continue;
    if (zs.every((z) => seaControl[z] && seaControl[z] !== owner)) out.set(rid, seaControl[zs[0]]);
  }
  return out;
}

/** Phase 6: g2 before g10. */
function generalOrder(a, b) { return (parseInt(String(a).slice(1), 10) || 0) - (parseInt(String(b).slice(1), 10) || 0); }

const GENERAL_COLORS = ['#e0457b', '#1fa88a', '#e8a317', '#7a5cf0', '#3d9be9', '#d9622b'];
const preferredColor = (id) => {
  const n = (parseInt(String(id).slice(1), 10) || 1) - 1;
  return ((n % GENERAL_COLORS.length) + GENERAL_COLORS.length) % GENERAL_COLORS.length;
};
/** A general's ring colour. With a turn view, the colour chosen for him in it
 * (no two generals of one nation serving at once share one); otherwise the one
 * his id picks. */
export function generalColor(id, view) {
  const c = view && view.generalColors && view.generalColors.get(id);
  return c || GENERAL_COLORS[preferredColor(id)];
}

/** Ring colours for one turn: each nation's generals of the previous and this
 * turn, in id order, take the colour their id picks unless an earlier general of
 * the same nation has it, and then the first free one. Both nations draw ids from
 * one counter, so ids alone can clash (g3 and g9). A general keeps his colour
 * while he serves unless an earlier, clashing general of his leaves. */
function pickGeneralColors(model, states) {
  const out = new Map();
  for (const nid of model.nationIds) {
    const ids = new Set();
    for (const st of states) {
      const g = st && st.nations && st.nations[nid] && st.nations[nid].generals;
      if (isObj(g)) for (const gid of Object.keys(g)) ids.add(gid);
    }
    const taken = new Set();
    for (const gid of [...ids].sort(generalOrder)) {
      let c = preferredColor(gid);
      for (let i = 0; taken.has(c) && i < GENERAL_COLORS.length; i++) c = (c + 1) % GENERAL_COLORS.length;
      taken.add(c);
      out.set(gid, GENERAL_COLORS[c]);
    }
  }
  return out;
}

const isObj = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);

export function buildTurnView(model, turn, prev) {
  const state = turn.state || {};
  model.noteDesigns(prev && prev.state);
  model.noteDesigns(state);
  const record = turn.record || {};
  const owners = {};
  for (const r of model.map.regions || []) {
    const st = state.regions && state.regions[r.id];
    owners[r.id] = (st && st.owner) || r.owner || null;
  }

  const units = Array.isArray(state.units) ? state.units : [];
  const unitsByRegion = new Map();
  for (const u of units) {
    if (!unitsByRegion.has(u.region)) unitsByRegion.set(u.region, []);
    unitsByRegion.get(u.region).push(u);
  }

  // Unit lookup across the previous and current state (destroyed units are only in the former).
  const unitIndex = new Map();
  const prevUnits = prev && prev.state && Array.isArray(prev.state.units) ? prev.state.units : [];
  for (const u of prevUnits) unitIndex.set(u.id, { id: u.id, type: u.type, nation: u.nation, start: u.strength, end: null, alive: false });
  for (const u of units) {
    const e = unitIndex.get(u.id) || { id: u.id, type: u.type, nation: u.nation, start: null };
    e.end = u.strength; e.alive = true; e.type = u.type; e.nation = u.nation;
    unitIndex.set(u.id, e);
  }
  const events = Array.isArray(record.events) ? record.events : [];
  for (const ev of events) {
    if (ev && ev.type === 'unit_destroyed' && ev.unit && !unitIndex.has(ev.unit)) {
      unitIndex.set(ev.unit, { id: ev.unit, type: ev.unit_type, nation: ev.nation, start: null, end: null, alive: false });
    }
  }

  // Phase 6: each nation's staff, only for nations whose state has a `generals` key.
  const staff = {};
  const generalNames = new Map();   // general id -> name, from this turn, the one before and the events
  for (const src of [prev && prev.state, state]) {
    for (const nid of model.nationIds) {
      const g = src && src.nations && src.nations[nid] && src.nations[nid].generals;
      if (!isObj(g)) continue;
      for (const [gid, e] of Object.entries(g)) if (isObj(e) && typeof e.name === 'string') generalNames.set(gid, e.name);
    }
  }
  for (const ev of events) if (ev && typeof ev.general === 'string' && typeof ev.name === 'string') generalNames.set(ev.general, ev.name);
  const generalColors = pickGeneralColors(model, [prev && prev.state, state]);
  for (const nid of model.nationIds) {
    const g = state.nations && state.nations[nid] && state.nations[nid].generals;
    if (!isObj(g)) continue;
    const recs = isObj(record.generals) && isObj(record.generals[nid]) ? record.generals[nid] : {};
    staff[nid] = Object.keys(g).sort(generalOrder).map((gid) => {
      const e = isObj(g[gid]) ? g[gid] : {};
      const mine = units.filter((u) => u.nation === nid && u.general === gid);
      return { id: gid, name: typeof e.name === 'string' ? e.name : gid, directive: typeof e.directive === 'string' ? e.directive : '',
        appointed: e.appointed_turn, directiveTurn: e.directive_turn,
        units: mine.length, strength: mine.reduce((t, u) => t + (Number(u.strength) || 0), 0),
        rec: isObj(recs[gid]) ? recs[gid] : null };
    });
  }
  const hasStaff = Object.keys(staff).length > 0;
  // Stage B: each nation with an adviser seat. `has` is whether he serves at the end of the turn.
  const advisers = {};
  const advRecs = isObj(record.advisers) ? record.advisers : {};
  for (const nid of model.nationIds) {
    const a = state.nations && state.nations[nid] && state.nations[nid].adviser;
    const rec = isObj(advRecs[nid]) ? advRecs[nid] : null;
    if (!model.adviserNations.has(nid) && !isObj(a) && !rec) continue;
    const evs = events.filter((e) => e && e.nation === nid);
    advisers[nid] = {
      has: isObj(a), question: isObj(a) && typeof a.question === 'string' ? a.question : '',
      appointed: isObj(a) ? a.appointed_turn : undefined, questionTurn: isObj(a) ? a.question_turn : undefined,
      rec, appointedNow: evs.some((e) => e.type === 'adviser_appointed'), dismissedNow: evs.some((e) => e.type === 'adviser_dismissed'),
    };
  }
  const hasAdvisers = Object.keys(advisers).length > 0;

  // Naval step: ships and sea control, only when the turn file's state has `ships`.
  const hasShips = Array.isArray(state.ships);
  const ships = hasShips ? state.ships.filter((x) => x && typeof x === 'object' && x.zone) : [];
  const shipsByZone = new Map();
  for (const x of ships) {
    if (!shipsByZone.has(x.zone)) shipsByZone.set(x.zone, []);
    shipsByZone.get(x.zone).push(x);
  }
  const seaControl = hasShips && isObj(state.sea_control) ? state.sea_control : {};
  // Ship lookup across the previous and current state (sunk ships are only in the former).
  const shipIndex = new Map();
  if (hasShips) {
    const prevShips = prev && prev.state && Array.isArray(prev.state.ships) ? prev.state.ships : [];
    for (const x of prevShips) shipIndex.set(x.id, { id: x.id, type: x.type, nation: x.nation, start: x.strength, end: null, alive: false });
    for (const x of ships) {
      const e = shipIndex.get(x.id) || { id: x.id, type: x.type, nation: x.nation, start: null };
      e.end = x.strength; e.alive = true; e.type = x.type; e.nation = x.nation;
      shipIndex.set(x.id, e);
    }
    for (const ev of events) {
      if (ev && ev.type === 'ship_sunk' && ev.ship && !shipIndex.has(ev.ship)) {
        shipIndex.set(ev.ship, { id: ev.ship, type: ev.ship_type, nation: ev.nation, start: null, end: null, alive: false });
      }
    }
  }

  const stats = {};
  for (const id of model.nationIds) {
    const ns = (state.nations && state.nations[id]) || {};
    const mine = units.filter((u) => u.nation === id);
    stats[id] = {
      ships: ships.filter((x) => x.nation === id).length,
      units: mine.length,
      strength: mine.reduce((t, u) => t + (Number(u.strength) || 0), 0),
      regions: Object.values(owners).filter((o) => o === id).length,
      pp: ns.production_points ?? null,
      income: ns.income ?? null,
      queue: (Array.isArray(state.build_queue) ? state.build_queue : []).filter((b) => b.nation === id),
      manpower: ns.manpower ?? null,
      manpowerIncome: ns.manpower_income ?? null,
      oil: ns.oil ?? null,
      steel: ns.steel ?? null,
      oilIncome: ns.oil_income ?? null,
      steelIncome: ns.steel_income ?? null,
      tech: isObj(ns.tech) ? ns.tech : null,
      research: isObj(ns.research) ? ns.research : null,
      works: (Array.isArray(state.construction_queue) ? state.construction_queue : []).filter((b) => b && b.nation === id),
    };
  }

  // Phase 2: what each nation believes, and the messages sent. Both are absent
  // (or {}) in fog-off games and phase 1 runs.
  const beliefs = {};
  if (turn.beliefs && typeof turn.beliefs === 'object') {
    for (const id of model.nationIds) {
      const b = turn.beliefs[id];
      if (b && typeof b === 'object') {
        beliefs[id] = {
          visible: new Set(Array.isArray(b.visible) ? b.visible : []),
          recon: new Set(Array.isArray(b.recon) ? b.recon : []),
          enemy_units: Array.isArray(b.enemy_units) ? b.enemy_units.filter((u) => u && typeof u === 'object' && u.region) : [],
          enemy_tech_min: isObj(b.enemy_tech_min) ? b.enemy_tech_min : null,
          // Naval step: absent keys mean nothing is known of the sea.
          visible_zones: new Set(Array.isArray(b.visible_zones) ? b.visible_zones : []),
          enemy_ships: Array.isArray(b.enemy_ships) ? b.enemy_ships.filter((x) => x && typeof x === 'object' && x.zone) : [],
        };
      }
    }
  }
  // Phase 4: buildings and the construction queue, only when the turn file has them.
  const buildings = isObj(state.buildings) ? state.buildings : null;
  if (buildings) {
    // Enemy buildings under fog: what each nation last saw, keyed by region.
    for (const id of Object.keys(beliefs)) {
      const raw = turn.beliefs[id] && turn.beliefs[id].buildings;
      beliefs[id].buildings = new Map(Array.isArray(raw)
        ? raw.filter((e) => e && typeof e.region === 'string' && isObj(e.buildings)).map((e) => [e.region, { b: e.buildings, seen: e.seen_turn }])
        : []);
    }
  }
  // Phase 4 stage C: regions cut off from their capital, only when the turn file has the key.
  const hasSupply = isObj(state.cut_off);
  const cutOff = new Map();
  if (hasSupply) {
    for (const id of model.nationIds) {
      const l = state.cut_off[id];
      cutOff.set(id, new Set(Array.isArray(l) ? l : []));
      stats[id].cutOff = cutOff.get(id).size;
    }
  }
  const messages = record.messages && typeof record.messages === 'object' ? record.messages : null;

  const view = {
    n: turn.turn ?? state.turn ?? 0,
    date: turn.date || state.date || '',
    workspaces: isObj(turn.workspaces) ? turn.workspaces : null,
    prevWorkspaces: prev && isObj(prev.workspaces) ? prev.workspaces : null,
    beliefs, messages, hasBeliefs: Object.keys(beliefs).length > 0,
    hasEconomy: !!buildings, buildings,
    hasSupply, cutOff,
    hasStaff, staff, advisers, hasAdvisers, generalNames, generalColors,
    hasShips, ships, shipsByZone, seaControl, shipIndex,
    blockaded: hasShips ? blockadedPorts(model, buildings, seaControl, owners) : new Map(),
    hasTech: Object.values(stats).some((x) => x.tech),
    state, record, owners, units, unitsByRegion, unitIndex, stats,
    outcome: state.outcome || null,
    collapse: isObj(state.collapse) ? state.collapse : null,
    peaceOffers: isObj(state.peace_offers) ? state.peace_offers : null,
    items: [],
  };
  view.items = buildItems(model, view, events);
  return view;
}

function buildItems(model, view, events) {
  const items = [];
  const groups = new Map();
  const groupKinds = { move: 'move', retreat: 'retreat', move_blocked: 'blocked' };
  // A landing's units then "move" from their port to the target. The landing events (one per ship) already say so,
  // so those moves get their own group, which is not drawn or listed.
  const landed = new Set();
  for (const ev of events) {
    if (ev && ev.type === 'landing' && Array.isArray(ev.units)) for (const u of ev.units) landed.add(`${u}|${ev.from}|${ev.to}`);
  }
  for (const ev of events) {
    if (!ev || typeof ev.type !== 'string' || !CAT[ev.type]) continue; // unknown types are ignored
    const gk = groupKinds[ev.type];
    if (gk) {
      const viaLanding = gk === 'move' && landed.has(`${ev.unit}|${ev.from}|${ev.to}`);
      const key = `${gk}|${ev.nation}|${ev.from}|${ev.to}|${ev.tick}|${viaLanding}`;
      let it = groups.get(key);
      if (!it) {
        it = { seq: items.length, kind: gk, cat: 'fight', ev, evs: [], units: [], nation: ev.nation, from: ev.from, to: ev.to, tick: ev.tick, reason: ev.reason };
        if (viaLanding) it.viaLanding = true;
        groups.set(key, it);
        items.push(it);
      }
      it.evs.push(ev);
      if (ev.unit) it.units.push(ev.unit);
      continue;
    }
    const kind = { order_set: 'order', build_started: 'build_started', unit_destroyed: 'destroyed', unit_built: 'built' }[ev.type] || ev.type;
    items.push({ seq: items.length, kind, cat: CAT[ev.type], ev, evs: [ev] });
  }
  // Messages (fog games): one item per nation that sent one.
  const msgs = view.messages;
  if (msgs) {
    for (const nid of model.nationIds) {
      const text = typeof msgs[nid] === 'string' ? msgs[nid].trim() : '';
      if (text) items.push({ seq: items.length, kind: 'message', cat: 'comms', ev: { type: 'message', nation: nid, text }, evs: [], nation: nid, text });
    }
  }
  // Captures: how many units walked in?
  for (const it of items) {
    if (it.kind !== 'capture') continue;
    const ev = it.ev;
    it.movers = items
      .filter((m) => m.kind === 'move' && m.to === ev.region && m.nation === ev.to_owner && m.tick === ev.tick)
      .reduce((t, m) => t + m.units.length, 0);
  }
  return items;
}

/**
 * What one nation sees of the turn `view` (contract 7.10): a view-shaped object
 * a MapView can draw. Ownership is public, the nation's own units come from the
 * true state, enemy units only from its beliefs. No action overlay.
 */
export function beliefView(model, view, nid) {
  const b = view.beliefs && view.beliefs[nid];
  if (!b) return null;
  const foe = model.otherNation(nid);
  const enemy = b.enemy_units.map((e) => ({
    ...e, nation: e.nation || foe, believed: true, stale: Number(e.seen_turn) < view.n,
  }));
  const units = [...view.units.filter((u) => u.nation === nid), ...enemy];
  const unitsByRegion = new Map();
  for (const u of units) {
    if (!unitsByRegion.has(u.region)) unitsByRegion.set(u.region, []);
    unitsByRegion.get(u.region).push(u);
  }
  // The sea: the nation's own ships, enemy ships as remembered, and control only where it can see.
  let seaView = {};
  if (view.hasShips) {
    const enemyShips = b.enemy_ships.map((e) => ({ ...e, nation: e.nation || foe, believed: true, stale: Number(e.seen_turn) < view.n }));
    const ships = [...view.ships.filter((x) => x.nation === nid), ...enemyShips];
    const shipsByZone = new Map();
    for (const x of ships) {
      if (!shipsByZone.has(x.zone)) shipsByZone.set(x.zone, []);
      shipsByZone.get(x.zone).push(x);
    }
    const seaControl = {};
    for (const [z, n] of Object.entries(view.seaControl)) if (b.visible_zones.has(z)) seaControl[z] = n;
    seaView = { ships, shipsByZone, seaControl, believedEnemyShips: enemyShips };
    // Blockade as the nation can know it: buildings it knows of, and control only in zones it sees.
    if (view.hasEconomy) seaView.blockaded = blockadedPorts(model, beliefBuildings(view, b, nid), seaControl, view.owners);
    else seaView.blockaded = new Map();
  }
  return {
    ...view, units, unitsByRegion, items: [], ...seaView,
    ...(view.hasEconomy ? { buildings: beliefBuildings(view, b, nid) } : {}),
    fog: { nation: nid, visible: b.visible, recon: b.recon, visibleZones: b.visible_zones },
    believedEnemy: enemy,
  };
}

/** Buildings a nation can know of: its own regions' truth, the rest as last seen. */
function beliefBuildings(view, b, nid) {
  const out = {};
  for (const [rid, kinds] of Object.entries(view.buildings || {})) if (view.owners[rid] === nid) out[rid] = kinds;
  for (const [rid, e] of (b.buildings || new Map())) if (view.owners[rid] !== nid) out[rid] = e.b;
  return out;
}

/** ", 2 oil, 2 steel" for what an event paid (only amounts above 0). */
function paidText(ev) {
  return ['oil', 'steel'].filter((k) => Number(ev[k]) > 0).map((k) => `, ${ev[k]} ${k}`).join('');
}

/** " and 3 oil and 3 steel" for what an income event earned (including 0 when the key is present). */
function earnedText(ev) {
  return ['oil', 'steel'].filter((k) => typeof ev[k] === 'number').map((k) => ` and ${ev[k]} ${k}`).join('');
}

/** Short text for a building kind and level, e.g. "Fort 2". */
export function buildingText(model, kind, level) {
  const d = model.catalog.buildings && model.catalog.buildings[kind];
  const name = (d && d.name) || titleCase(kind);
  return level === undefined || level === null ? name : `${name} ${level}`;
}

/** Whether a unit is out of supply in this view: its region is cut off from its capital, or is not its nation's. */
export function isOutOfSupply(view, u) {
  if (!view || !view.hasSupply) return false;
  const cut = view.cutOff.get(u.nation);
  return (!!cut && cut.has(u.region)) || view.owners[u.region] !== u.nation;
}

/** The units a nation has in a region, grouped by type. `oos` counts those out of supply (when `view` has supply). */
export function countByType(units, view) {
  const out = new Map();
  for (const u of units) {
    const e = out.get(u.type) || { type: u.type, count: 0, strength: 0, oos: 0 };
    e.count += 1; e.strength += Number(u.strength) || 0;
    if (isOutOfSupply(view, u)) e.oos += 1;
    out.set(u.type, e);
  }
  const known = UNIT_ORDER.filter((t) => out.has(t)).map((t) => out.get(t));
  const extra = [...out.keys()].filter((t) => !UNIT_ORDER.includes(t)).sort().map((t) => out.get(t));
  return [...known, ...extra];
}

export const SHIP_ORDER = ['destroyer', 'cruiser', 'battleship', 'transport'];

/** The ships of one nation in one zone, grouped by type (known types first, then others by id). */
export function countShips(ships) {
  const out = new Map();
  for (const x of ships) {
    const e = out.get(x.type) || { type: x.type, count: 0, strength: 0 };
    e.count += 1; e.strength += Number(x.strength) || 0;
    out.set(x.type, e);
  }
  const known = SHIP_ORDER.filter((t) => out.has(t)).map((t) => out.get(t));
  const extra = [...out.keys()].filter((t) => !SHIP_ORDER.includes(t)).sort().map((t) => out.get(t));
  return [...known, ...extra];
}

/** "2 destroyers, 1 transport" for ship ids, from the ship lookup. */
function shipPhrase(model, view, ids) {
  const counts = new Map();
  for (const id of ids || []) {
    const info = view.shipIndex && view.shipIndex.get(id);
    const t = info ? info.type : null;
    counts.set(t, (counts.get(t) || 0) + 1);
  }
  const parts = [...counts.entries()].map(([t, c]) => (t ? plural(c, model.unitName(t).toLowerCase()) : plural(c, 'ship')));
  return parts.length ? parts.join(', ') : 'no ships';
}

const CANCEL_REASONS = {
  transport_sunk: 'the transport was sunk',
  driven_off: 'the transport was driven off',
  contested: 'enemy warships held the zone',
  no_port: 'the port was lost',
};

function unitPhrase(model, view, ids) {
  const counts = new Map();
  for (const id of ids || []) {
    const info = view.unitIndex.get(id);
    const t = info ? info.type : null;
    counts.set(t, (counts.get(t) || 0) + 1);
  }
  const parts = [...counts.entries()].map(([t, c]) => (t ? `${c} ${model.typeLabel(t)}` : `${c} unit${c === 1 ? '' : 's'}`));
  return parts.length ? parts.join(', ') : 'no units';
}

/** One readable sentence for an item. Returns null for items it cannot describe. */
export function describe(model, view, it) {
  const N = (id) => model.nationName(id);
  const R = (id) => model.regionName(id);
  const G = (id, name) => { const n = name || (view.generalNames && view.generalNames.get(id)); return n ? `${n} (${id})` : String(id ?? '?'); };
  const ev = it.ev;
  switch (it.kind) {
    case 'move': {
      const c = it.units.length;
      return `${N(it.nation)} moved ${plural(c, 'unit')} from ${R(it.from)} to ${R(it.to)}.`;
    }
    case 'retreat':
      return `${N(it.nation)} fell back ${plural(it.units.length, 'unit')} from ${R(it.from)} to ${R(it.to)}.`;
    case 'blocked':
      return `${N(it.nation)}'s ${plural(it.units.length, 'unit')} could not enter ${R(it.to)} from ${R(it.from)} (${it.reason || 'blocked'}).`;
    case 'battle': {
      const a = N(ev.attacker), d = N(ev.defender);
      const na = (ev.attacker_units || []).length, nd = (ev.defender_units || []).length;
      if (ev.kind === 'clash') {
        const [o1, o2] = ev.origins || [];
        const place = o1 && o2 ? `on the border between ${R(o1)} and ${R(o2)}` : `near ${R(ev.region)}`;
        const res = ev.winner ? `${N(ev.winner)} won the clash` : 'neither side gave way';
        return `Clash ${place}: ${a} (${plural(na, 'unit')}) against ${d} (${plural(nd, 'unit')}). ${res}.`;
      }
      const res = ev.result === 'attacker_won' ? `${a} won` : ev.result === 'defender_held' ? `${d} held` : String(ev.result || 'undecided');
      const lnd = Array.isArray(ev.landing_units) ? ev.landing_units.length : 0;
      const from = lnd ? `${plural(na, 'unit')} (${lnd} landed from the sea)` : plural(na, 'unit');
      return `${a}'s ${from} attacked ${d}'s ${plural(nd, 'unit')} at ${R(ev.region)}: ${res}.${bombardText(model, view, ev)}`;
    }
    case 'bombing': {
      const where = R(ev.region);
      const hits = [];
      if (ev.building) {
        const b = buildingText(model, ev.building).toLowerCase();
        hits.push(Number(ev.level) > 0 ? `${b} now level ${ev.level}` : `${b} destroyed`);
      }
      const u = Array.isArray(ev.units) ? ev.units.length : 0;
      if (u) hits.push(`${plural(u, 'unit')} hit for ${num(ev.strength)} strength`);
      const hit = hits.join('; ') || 'nothing to hit';
      return `${N(ev.nation)} bombed ${where}${ev.target ? ` (${N(ev.target)})` : ''}: ${hit}.`;
    }
    case 'research_set': {
      const r = isObj(ev.research) ? Object.entries(ev.research).filter(([, v]) => Number(v) > 0) : [];
      return r.length ? `${N(ev.nation)} set research: ${r.map(([f, v]) => `${techFieldName(model, f)} ${num(v, 0)}`).join(', ')} a turn.`
        : `${N(ev.nation)} set no research.`;
    }
    case 'research': {
      const r = isObj(ev.spent) ? Object.entries(ev.spent).filter(([, v]) => Number(v) > 0) : [];
      const on = (list) => list.map(([f, v]) => `${num(v, 0)} on ${techFieldName(model, f)}`).join(', ');
      const g = isObj(ev.grant) ? Object.entries(ev.grant).filter(([, v]) => Number(v) > 0) : [];
      if (!r.length) return g.length ? `${N(ev.nation)}'s free research: ${on(g)}.` : null;
      return `${N(ev.nation)} spent ${on(r)}${g.length ? `; free research: ${on(g)}` : ''}.`;
    }
    case 'tech_breakthrough':
      return `${N(ev.nation)} reached ${techFieldName(model, ev.field)} level ${ev.level}.`;
    case 'supply_cut':
      return `${N(ev.nation)}: ${regionList(model, ev.regions)} cut off from the capital.`;
    case 'supply_restored':
      return `${N(ev.nation)}: ${regionList(model, ev.regions)} rejoined the capital.`;
    case 'attrition': {
      const n = (ev.units || []).length, d = (ev.destroyed || []).length;
      return `${N(ev.nation)}'s ${plural(n, 'unit')} out of supply lost ${num(ev.strength)} strength${d ? `; ${d} withered away` : ''}.`;
    }
    case 'destroyed': {
      const info = view.unitIndex.get(ev.unit);
      const what = `${model.typeLabel(ev.unit_type || (info && info.type)) || 'unit'} ${ev.unit}`;
      if (ev.cause === 'bombing') return `${N(ev.nation)}'s ${what} was bombed out of existence at ${R(ev.region)}.`;
      if (ev.cause === 'attrition') return `${N(ev.nation)}'s ${what} withered out of supply at ${R(ev.region)}.`;
      const why = ev.cause === 'no_retreat' ? 'with no way to retreat' : 'in combat';
      return `${N(ev.nation)}'s ${what} was destroyed at ${R(ev.region)} ${why}.`;
    }
    case 'capture': {
      const who = N(ev.to_owner);
      const lead = it.movers ? `${who}'s ${plural(it.movers, 'unit')} took` : `${who} took`;
      const cap = model.isCapital(ev.region);
      const lost = ev.buildings_lost && typeof ev.buildings_lost === 'object'
        ? Object.entries(ev.buildings_lost).map(([k, n]) => `${buildingText(model, k).toLowerCase()} -${n}`).join(', ') : '';
      return `${lead} ${R(ev.region)} from ${N(ev.from_owner)}${cap ? ` (the capital of ${N(cap)})` : ''}.${lost ? ` Buildings lost: ${lost}.` : ''}`;
    }
    case 'command_upkeep': {
      const n = (ev.generals || []).length;
      return `${N(ev.nation)} paid ${ev.cost ?? '?'} points to keep ${plural(n, 'general')} in the field.`;
    }
    case 'adviser_upkeep':
      return `${N(ev.nation)} paid ${ev.cost ?? '?'} points to keep its adviser.`;
    case 'adviser_unpaid':
      return `${N(ev.nation)} could not pay its adviser; he was not called this turn.`;
    case 'adviser_appointed':
      return `${N(ev.nation)} appointed an adviser and asked: "${ev.question ?? ''}"`;
    case 'question_set':
      return `${N(ev.nation)} gave its adviser a new question: "${ev.question ?? ''}"`;
    case 'adviser_dismissed':
      return `${N(ev.nation)} dismissed its adviser.`;
    case 'general_unpaid':
      return `${N(ev.nation)} could not pay ${G(ev.general)}; he was not called this turn.`;
    case 'overruled':
      return `${N(ev.nation)}'s leader overruled ${G(ev.general)} for ${unitPhrase(model, view, ev.units)}.`;
    case 'general_appointed':
      return `${N(ev.nation)} appointed ${G(ev.general, ev.name)} over ${unitPhrase(model, view, ev.units)}${ev.directive ? `: "${ev.directive}"` : ''}.`;
    case 'general_assigned':
      return ev.general === null || ev.general === undefined
        ? `${N(ev.nation)} took ${unitPhrase(model, view, ev.units)} back under the leader.`
        : `${N(ev.nation)} put ${unitPhrase(model, view, ev.units)} under ${G(ev.general)}.`;
    case 'directive_set':
      return `${N(ev.nation)} gave ${G(ev.general)} a new directive: "${ev.directive ?? ''}".`;
    case 'general_dismissed':
      return `${N(ev.nation)} dismissed ${G(ev.general, ev.name)}${(ev.units || []).length ? `, releasing ${unitPhrase(model, view, ev.units)}` : ''}.`;
    case 'peace_offered':
      return ev.kind === 'surrender' ? `${N(ev.nation)} offered to surrender.` : `${N(ev.nation)} offered peace.`;
    case 'peace_lapsed':
      return `${N(ev.nation)}'s offer of ${ev.kind === 'surrender' ? 'surrender' : 'peace'} lapsed: it was not taken.`;
    case 'peace_agreed': {
      const k = ev.kind === 'surrender' ? 'surrender' : 'peace';
      return ev.by ? `${N(ev.by)}'s offer of ${k} was accepted.` : `Both nations agreed to peace.`;
    }
    case 'design_made': {
      if (typeof ev.design !== 'string') return null;
      return `${N(ev.nation)} designs ${ev.name ?? ev.design} (${ev.design}) on ${ev.base}: attack ${ev.attack}, defense ${ev.defense}, speed ${ev.speed}, max ${ev.max_strength}, cost ${ev.cost}.`;
    }
    case 'design_retired': {
      if (typeof ev.design !== 'string') return null;
      const d = model.designDefs.get(ev.design);
      return `${N(ev.nation)} retires ${d ? d.name : ev.design} (${ev.design}).`;
    }
    case 'collapse_clock': {
      const r = plural(ev.regions ?? 0, 'region');
      return ev.turns > 0
        ? `${N(ev.nation)} holds only ${r}: collapse clock at ${ev.turns}.`
        : `${N(ev.nation)} holds ${r}: its collapse clock stopped.`;
    }
    case 'general_retired':
      return `${G(ev.general, ev.name)} of ${N(ev.nation)} retired: he commands no units.`;
    case 'order': {
      const ids = ev.units || [];
      if (ev.general) {
        const o = ev.order || {};
        const what = o.type === 'move' ? `to advance on ${R(o.target)}` : 'to hold position';
        return `${N(ev.nation)}'s general ${G(ev.general)} ordered ${ids.length <= 3 ? unitPhrase(model, view, ids) : plural(ids.length, 'unit')} ${what}.`;
      }
      const o = ev.order || {};
      const what = o.type === 'move' ? `to advance on ${R(o.target)}` : 'to hold position';
      const who = ids.length <= 3 ? unitPhrase(model, view, ids) : plural(ids.length, 'unit');
      return `${N(ev.nation)} ordered ${who} ${what}.`;
    }
    case 'build_started':
      return `${N(ev.nation)} began building ${indef(model.typeLabel(ev.unit_type))} at ${R(ev.region)} (${ev.cost ?? '?'} points${ev.manpower ? `, ${ev.manpower} men` : ''}${paidText(ev)}).`;
    case 'built':
      return `${N(ev.nation)}'s new ${model.typeLabel(ev.unit_type) || 'unit'} ${ev.unit || ''} was completed at ${R(ev.region)}.`.replace('  ', ' ');
    case 'build_delayed':
      return `${N(ev.nation)}'s ${model.typeLabel(ev.unit_type) || 'unit'} at ${R(ev.region)} is held up (${ev.reason === 'cut_off' ? 'region cut off from the capital' : ev.reason || 'delayed'}).`;
    case 'build_lost':
      return `${N(ev.nation)}'s ${model.typeLabel(ev.unit_type) || 'unit'} under construction at ${R(ev.region)} was lost.`;
    case 'fleet_order_set': {
      const o = ev.order || {};
      const what = o.type === 'move' ? `to sail to ${model.zoneName(o.target)}` : 'to hold position';
      return `${N(ev.nation)} ordered ${shipPhrase(model, view, ev.ships)} ${what}.`;
    }
    case 'ship_move':
      return `${N(ev.nation)} sailed ${shipPhrase(model, view, ev.ships)} from ${model.zoneName(ev.from)} to ${model.zoneName(ev.to)}.`;
    case 'sea_battle': {
      const sides = Object.keys(isObj(ev.ships) ? ev.ships : {}).sort();
      const part = sides.map((nid) => `${N(nid)} (${shipPhrase(model, view, ev.ships[nid])})`).join(' against ');
      const res = ev.winner ? `${N(ev.winner)} won` : 'neither side gave way';
      return `Sea battle in ${model.zoneName(ev.zone)}: ${part || 'ships'}. ${res.charAt(0).toUpperCase()}${res.slice(1)}.`;
    }
    case 'ship_sunk': {
      const info = view.shipIndex && view.shipIndex.get(ev.ship);
      const what = `${model.unitName(ev.ship_type || (info && info.type) || 'ship').toLowerCase()} ${ev.ship}`;
      return `${N(ev.nation)}'s ${what} was sunk in ${model.zoneName(ev.zone)} ${ev.cause === 'no_retreat' ? 'with no zone to retreat to' : 'in combat'}.`;
    }
    case 'ship_retreat':
      return `${N(ev.nation)}'s ${shipPhrase(model, view, ev.ships)} fell back from ${model.zoneName(ev.from)} to ${model.zoneName(ev.to)}.`;
    case 'landing': {
      const info = view.shipIndex && view.shipIndex.get(ev.ship);
      const by = info && info.type ? `${model.unitName(info.type).toLowerCase()} ${ev.ship}` : `ship ${ev.ship}`;
      return `${N(ev.nation)} landed ${unitPhrase(model, view, ev.units)} from ${R(ev.from)} on ${R(ev.to)} by ${by}, through ${model.zoneName(ev.zone)}.`;
    }
    case 'landing_cancelled':
      return `${N(ev.nation)}'s landing of ${unitPhrase(model, view, ev.units)} from ${R(ev.from)} on ${R(ev.to)} was called off in ${model.zoneName(ev.zone)}: ${CANCEL_REASONS[ev.reason] || ev.reason || 'it could not go ahead'}.`;
    case 'ship_built': {
      const t = model.unitName(ev.ship_type || 'ship').toLowerCase();
      return `${N(ev.nation)}'s new ${t} ${ev.ship || ''} was launched at ${R(ev.region)}${ev.zone ? ` into ${model.zoneName(ev.zone)}` : ''}.`.replace('  ', ' ');
    }
    case 'recon':
      return `${N(ev.nation)} flew a recon mission over ${model.zones.has(ev.region) ? model.zoneName(ev.region) : R(ev.region)} (${ev.cost ?? '?'} points).`;
    case 'message':
      return `${N(it.nation)}: ${it.text}`;
    case 'income': {
      const bl = Array.isArray(ev.blockaded) && ev.blockaded.length ? ` Blockaded: ${regionList(model, ev.blockaded)}.` : '';
      const ports = typeof ev.ports === 'number' ? ` (${ev.ports} from ports)` : '';
      return `${N(ev.nation)} drew ${ev.amount ?? '?'} production points${ports}${ev.manpower !== undefined ? ` and ${ev.manpower} men` : ''}${earnedText(ev)}.${bl}`;
    }
    case 'construction_started':
      return `${N(ev.nation)} began a ${buildingText(model, ev.building).toLowerCase()} at ${R(ev.region)} (${ev.cost ?? '?'} points${paidText(ev)}).`;
    case 'construction_done':
      return `${N(ev.nation)} finished a ${buildingText(model, ev.building).toLowerCase()} at ${R(ev.region)} (level ${ev.level ?? '?'}).`;
    case 'construction_lost':
      return `${N(ev.nation)}'s ${buildingText(model, ev.building).toLowerCase()} under construction at ${R(ev.region)} was lost.`;
    case 'rail_move':
      return `${N(ev.nation)} sent ${plural((ev.units || []).length, 'unit')} by rail from ${R(ev.from)} to ${R(ev.to)}.`;
    case 'recovery':
      return `${N(ev.nation)}'s units regained ${num(ev.strength)} strength for ${ev.manpower ?? '?'} men.`;
    case 'game_over':
      return outcomeSentence(model, ev.outcome);
    default:
      return null;
  }
}

/** " Ardenia: 2 battleships bombarded." for a battle event with `bombard` (contract 16.6), else "". */
export function bombardText(model, view, ev) {
  if (!ev || !isObj(ev.bombard)) return '';
  const parts = Object.keys(ev.bombard).sort().filter((n) => Array.isArray(ev.bombard[n]) && ev.bombard[n].length)
    .map((n) => `${model.nationName(n)}: ${shipPhrase(model, view, ev.bombard[n])} bombarded.`);
  return parts.length ? ` ${parts.join(' ')}` : '';
}

function regionList(model, ids) {
  const l = (Array.isArray(ids) ? ids : []).map((r) => model.regionName(r));
  return l.length ? l.join(', ') : 'no regions';
}

function indef(type) {
  const t = String(type || 'unit');
  return `${/^[aeiou]/i.test(t) ? 'an' : 'a'} ${t}`;
}

export function outcomeSentence(model, o) {
  if (!o) return 'The game is over.';
  const N = (id) => model.nationName(id);
  if (o.type === 'capital_capture') {
    const loser = model.otherNation(o.winner);
    const cap = loser ? model.nation(loser).capital : null;
    return `Game over on turn ${o.turn}: ${N(o.winner)} captured ${cap ? model.regionName(cap) + ', ' : ''}the enemy capital.`;
  }
  if (o.type === 'mutual_capture') return `Game over on turn ${o.turn}: both capitals fell in the same turn. A draw.`;
  const By = o.by ? N(o.by) : null;
  if (o.type === 'collapse') return `Game over on turn ${o.turn}: ${By} collapsed. ${N(o.winner)} wins.`;
  if (o.type === 'mutual_collapse') return `Game over on turn ${o.turn}: both nations collapsed in the same turn. A draw.`;
  if (o.type === 'peace') {
    const other = o.by ? model.otherNation(o.by) : null;
    return o.by ? `Game over on turn ${o.turn}: ${other ? N(other) : 'The enemy'} accepted ${By}'s offer of peace. A draw.`
      : `Game over on turn ${o.turn}: both nations agreed to peace. A draw.`;
  }
  if (o.type === 'surrender') return `Game over on turn ${o.turn}: ${By} surrendered to ${N(o.winner)}.`;
  if (o.type === 'era_end') return `Game over on turn ${o.turn}: the era ended with no capital taken. A draw.`;
  return `Game over on turn ${o.turn ?? '?'}.`;
}

export function strengthLine(st) {
  if (!st) return '';
  return `${st.units ?? '?'} units, strength ${num(st.total_strength)}, ${st.regions ?? '?'} regions, ${st.production_points ?? '?'} points`;
}
