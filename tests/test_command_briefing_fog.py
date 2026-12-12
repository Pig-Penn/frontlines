"""A general never sees more than his nation (docs/contracts.md 17.8, 17.9).

Scripted games with command on, whose staffs are made by hand: each turn the
test adds ``command`` items of its own to the scripted leaders' orders
(appointing, assigning, changing directives, releasing and dismissing), and
gives each general who is called simple orders of his own. On every turn it
checks that every region, unit and enemy fact in each general's briefing
dicts is also in his nation's briefing, that the enemy learns nothing of a
staff, and that the static texts do not change (17.9, budget 4)."""

from __future__ import annotations

import json
import random
import re
from dataclasses import replace

import pytest

from frontlines.briefing import COMMAND_EVENTS, build_briefing, build_general_briefing
from frontlines.command import payable
from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs
from frontlines.leaders.base import make_leader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.orders import validate_general_orders, validate_orders
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
NAMES = ("Voss", "Kern", "Ost", "Lund", "Brandt", "Hale", "Ivo", "Marek", "Sorel", "Tamm")
UNIT_ID = re.compile(r"\bu\d+\b")
TURNS = 14


def games():
    every = Settings(seed=42, fog=True, economy=True, supply=True, tech=True, navy=True)
    return [
        ("every rule, both paid", every, True, ("both", "both")),
        ("fog only, free", Settings(seed=7, fog=True), False, ("both", "none")),
        ("fog off, one staff", Settings(seed=3, economy=True), False, ("first", "first")),
    ]


def command_settings(base: Settings, nation_ids, staff: str, paid: str) -> Settings:
    pick = {"both": tuple(nation_ids), "first": tuple(nation_ids[:1]), "none": ()}
    return replace(base, command=True, command_nations=pick[staff], command_paid=pick[paid])


def command_items(state, game_map, nation_id: str, rng: random.Random) -> list[dict]:
    """A few command items, made up for the test: some are refused by
    validation, which is fine."""
    nation = state.nations[nation_id]
    if nation.generals is None:
        return []
    generals = sorted(nation.generals.values(), key=lambda g: g.name)
    own = [u.id for u in state.units_of(nation_id)]
    free = [u.id for u in state.units_of(nation_id) if u.general is None]
    regions = sorted(game_map.regions)
    items = []
    roll = rng.random()
    if len(generals) < 3 and free and roll < 0.45:
        taken = {g.name for g in generals}
        name = next(n for n in NAMES if n not in taken)
        target = rng.choice(regions)
        words = rng.choice([f"Take {target}, then hold it.",
                            f"Hold near {game_map.regions[target].name}.", "Attack."])
        items.append({"general": name, "action": "assign",
                      "unit_ids": rng.sample(free, min(len(free), rng.randint(1, 4))),
                      "directive": words})
    elif generals and roll < 0.7:
        who = rng.choice(generals).name
        items.append({"general": who, "action": "assign",
                      "unit_ids": rng.sample(own, min(len(own), rng.randint(0, 3))),
                      "directive": rng.choice([None, f"Hold {rng.choice(regions)}."])})
    elif generals and roll < 0.85:
        items.append({"general": None, "action": "assign",
                      "unit_ids": rng.sample(own, min(len(own), 2)), "directive": None})
    elif generals:
        items.append({"general": rng.choice(generals).name, "action": "dismiss",
                      "unit_ids": [], "directive": None})
    return items


def general_orders(briefing, rng: random.Random) -> dict:
    """Moves to a region of his area, holds, and a short report."""
    sit = briefing.situation
    orders = []
    for unit in sit["my_units"]:
        if rng.random() < 0.5:
            orders.append({"unit_ids": [unit["id"]], "action": "move",
                           "target": rng.choice(sit["area"])})
        else:
            orders.append({"unit_ids": [unit["id"]], "action": "hold", "target": None})
    return {"unit_orders": orders,
            "report": f"Turn {sit['turn']}: {len(sit['enemy_units'])} enemy units near me."}


def ids_in(value) -> set[str]:
    return set(UNIT_ID.findall(json.dumps(value)))


def check_general(general, lead, nation_id: str, own_command: list[dict], entry: dict | None):
    """Every region, unit and enemy fact of the general's dicts is in his
    nation's briefing (or in its own command events and his own record
    entry, which are the nation's own)."""
    g, l = general.situation, lead.situation
    for key, value in general.static.items():
        if key not in ("role", "memory"):
            assert lead.static[key] == value, key
    assert set(g["area"]) >= set(g["named"])
    assert set(g["visible"]) <= set(l["visible"]) & set(g["area"])
    assert g["owners"] == l["owners"]
    assert g.get("cut_off") == l.get("cut_off")
    assert {k: g[k] for k in ("turn", "date", "status", "outcome", "fog")} == {
        k: l[k] for k in ("turn", "date", "status", "outcome", "fog")}
    mine = {u["id"]: u for u in l["my_units"]}
    for unit in g["my_units"]:
        assert mine[unit["id"]] == unit and unit["general"] == general.general_id
    for unit in g["other_units"]:
        known = mine[unit["id"]]
        assert unit == {k: known.get(k) for k in unit} and unit["region"] in g["area"]
    for key in ("enemy_units", "last_seen", "front"):
        for item in g[key]:
            assert item in l[key], key
    for rid, kinds in (g.get("buildings") or {}).items():
        assert l["buildings"][rid] == kinds
    last = g["last_turn"]
    if last is not None:
        for event in last["events"]:
            assert event in l["last_turn"]["events"] or event in own_command, event
        assert last["rejections"] == ((entry or {}).get("rejections") or [])
    own_ids = ids_in(own_command) | ids_in((entry or {}).get("units") or [])
    assert ids_in(g) <= ids_in(l) | own_ids
    assert set(UNIT_ID.findall(general.situation_text())) <= (
        set(UNIT_ID.findall(lead.situation_text())) | ids_in(l) | own_ids)
    general.static_text()


def check_enemy(lead, enemy_id: str, events: list[dict], state):
    """The other nation learns nothing of this nation's staff."""
    sit = lead.situation
    assert not any("general" in u for u in sit["enemy_units"])
    assert not any(e.get("type") in COMMAND_EVENTS and e.get("nation") == enemy_id
                   for e in (sit["last_turn"] or {}).get("events") or [])
    own = {g.name for g in (state.nations[lead.nation_id].generals or {}).values()} | {
        e.get("name") for e in events if e.get("nation") == lead.nation_id}
    names = [g.name for g in (state.nations[enemy_id].generals or {}).values()
             if g.name not in own]
    text = lead.situation_text() + json.dumps(sit)
    assert not any(re.search(rf"\b{name}\b", text) for name in names), names


@pytest.mark.parametrize("label, base, navy, staff", games(), ids=lambda v: str(v)[:20])
def test_a_general_never_sees_more_than_his_nation(label, base, navy, staff):
    game_map = generate_map(base.seed, 30, geography=True, economy=base.economy, navy=navy)
    nation_ids = sorted(n.id for n in game_map.nations)
    settings = command_settings(base, nation_ids, *staff)
    catalog = CATALOG
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    leaders = {nid: make_leader({"kind": "scripted", "strategy": "balanced"}, nid, base.seed)
               for nid in nation_ids}
    last = None
    statics: dict[tuple, set[str]] = {}
    seen_generals = 0
    for _ in range(TURNS):
        if state.status != "running":
            break
        rng = random.Random(f"{label}:{state.turn}")
        events = (last or {}).get("events") or []
        orders, rejections, briefings = {}, {}, {}
        for nid in nation_ids:
            briefings[nid] = build_briefing(state, game_map, catalog, settings, nid, last,
                                            beliefs=beliefs)
            statics.setdefault(("leader", nid), set()).add(briefings[nid].static_text())
            raw = dict(leaders[nid].take_turn(briefings[nid], 10.0).orders or {})
            raw["command"] = command_items(state, game_map, nid, rng)
            orders[nid], rejections[nid] = validate_orders(state, game_map, catalog, settings,
                                                           nid, raw)
        for nid in nation_ids:
            check_enemy(briefings[nid], game_map.enemy_of(nid), events, state)
        accepted, entries = {}, {}
        for nid in nation_ids:
            staff_now = state.nations[nid].generals or {}
            called = payable(state, catalog, settings, nid)
            entries[nid] = {}
            own_command = [e for e in events if e.get("nation") == nid
                           and e.get("type") in COMMAND_EVENTS]
            for gid in sorted(staff_now):
                units = sorted(u.id for u in state.units_of(nid) if u.general == gid)
                if gid not in called:
                    entries[nid][gid] = {"name": staff_now[gid].name, "units": units,
                                         "report": "", "rejections": [],
                                         "missed_deadline": True, "miss_reason": "unpaid"}
                    continue
                general = build_general_briefing(state, game_map, catalog, settings, nid, gid,
                                                 last, beliefs=beliefs)
                assert (general.role, general.general_id) == ("general", gid)
                statics.setdefault(("general", nid), set()).add(general.static_text())
                prior = ((last or {}).get("generals") or {}).get(nid, {}).get(gid)
                check_general(general, briefings[nid], nid, own_command, prior)
                seen_generals += 1
                valid, rejected = validate_general_orders(
                    state, game_map, catalog, settings, nid, gid, general_orders(general, rng))
                assert rejected == []
                accepted.setdefault(nid, {})[gid] = valid
                entries[nid][gid] = {"name": staff_now[gid].name, "units": units,
                                     "report": valid.report, "rejections": rejected,
                                     "missed_deadline": False, "miss_reason": None}
        result = resolve_turn(state, game_map, catalog, settings, orders, accepted)
        last = {"events": result.events, "rejections": rejections,
                "leaders": {nid: {"commentary": None, "missed_deadline": False,
                                  "miss_reason": None} for nid in nation_ids},
                "generals": entries}
        beliefs = update_beliefs(beliefs, result.state, game_map, catalog, settings,
                                 result.events)
        state = result.state
    assert seen_generals >= 10
    # 17.9 budget 4: one static text per leader and one per nation's generals.
    assert all(len(texts) == 1 for texts in statics.values()), statics.keys()
