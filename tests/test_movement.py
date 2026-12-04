"""Tests for frontlines/engine/movement.py (docs/contracts.md section 5 step 2,
5.1, 3.5).

Every phase run in this file goes through ``run_checked``, which replays the
events tick by tick against the state before the phase and asserts the
invariants at the end of every tick, then checks that the replay lands on the
real final state (so the events are complete).
"""

from __future__ import annotations

import itertools
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from frontlines.engine.movement import find_path, run_movement_phase
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Unit,
    UnitOrder,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)

A, B = "ardenia", "valmark"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


# Focused tests use no randomness in battles, so outcomes can be worked out.
CALM = catalog_with(random_spread=0.0)


# ---------------------------------------------------------------------------
# Building maps and states by hand
# ---------------------------------------------------------------------------

def make_map(regions: dict, edges, capitals=("r01", None), validate=True) -> GameMap:
    """``regions`` maps id -> (owner, terrain, capacity). ``capitals`` gives
    (ardenia capital, valmark capital); a missing valmark capital defaults to
    the highest region id."""
    neighbors = {rid: [] for rid in regions}
    for x, y in edges:
        neighbors[x].append(y)
        neighbors[y].append(x)
    cap_a = capitals[0]
    cap_b = capitals[1] or max(regions)
    built = {
        rid: Region(id=rid, name=rid.upper(), terrain=terrain,
                    neighbors=sorted(neighbors[rid]), resources={"production": 1},
                    capacity=capacity, owner=owner, city=rid in (cap_a, cap_b))
        for rid, (owner, terrain, capacity) in regions.items()
    }
    game_map = GameMap(name="test", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", cap_a),
                                NationDef(B, "Valmark", "#3a6ea5", cap_b)],
                       regions=built)
    if validate:
        game_map.validate()
    return game_map


def U(uid, nation, unit_type, region, move=None, strength=None, catalog=CALM):
    if strength is None:
        strength = float(catalog.units[unit_type].max_strength)
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


def make_state(game_map: GameMap, units, owners=None) -> GameState:
    units = {u.id: u for u in units}
    seq = max((unit_sort_key(uid) for uid in units), default=0) + 1
    return GameState(
        turn=0, date="1918-01", status="running", outcome=None,
        nations={A: NationState(0), B: NationState(0)},
        owners=dict(owners) if owners else {rid: r.owner for rid, r in game_map.regions.items()},
        units=units, build_queue=[], next_unit_seq=seq,
    )


# ---------------------------------------------------------------------------
# The replay checker
# ---------------------------------------------------------------------------

GROUP_CLASH, GROUP_FRIENDLY, GROUP_ASSAULT, GROUP_CAPTURE, GROUP_RETREAT = range(5)


def check_tick_end(game_map, pos, nation_of, owners, tick):
    per_region: dict[str, Counter] = {}
    for uid, region_id in pos.items():
        per_region.setdefault(region_id, Counter())[nation_of[uid]] += 1
        assert owners[region_id] == nation_of[uid], (
            f"tick {tick}: {uid} of {nation_of[uid]} is in {region_id}, owned by {owners[region_id]}")
    for region_id, counts in per_region.items():
        assert len(counts) <= 1, f"tick {tick}: {region_id} holds both nations: {dict(counts)}"
        for nation, count in counts.items():
            assert count <= game_map.regions[region_id].capacity, (
                f"tick {tick}: {nation} has {count} units in {region_id}, "
                f"capacity {game_map.regions[region_id].capacity}")


def check_phase(before: GameState, after: GameState, events, fought, game_map, catalog,
                stats: Counter | None = None):
    """Replay ``events`` over ``before`` and assert every invariant."""
    stats = stats if stats is not None else Counter()
    regions = game_map.regions
    pos = {uid: u.region for uid, u in before.units.items()}
    nation_of = {uid: u.nation for uid, u in before.units.items()}
    type_of = {uid: u.type for uid, u in before.units.items()}
    owners = dict(before.owners)
    check_tick_end(game_map, pos, nation_of, owners, 0)

    speed = {uid: catalog.units[t].speed for uid, t in type_of.items()}
    moves = Counter()
    stop_tick: dict[str, int] = {}          # unit -> tick it stopped
    gone: set[str] = set()
    participants: set[str] = set()
    retreated: set[str] = set()
    pending_destroyed: list[str] = []       # combat deaths the last battle announced
    tick = 0
    group = -1
    last_key = None                          # ordering key within the current group
    attackers_this_tick: set[str] = set()
    captures_this_tick: set[str] = set()

    def stop(uid, t):
        stop_tick.setdefault(uid, t)

    def enter_group(new_group, key):
        nonlocal group, last_key
        assert new_group >= group, f"event group {new_group} after group {group} in tick {tick}"
        if new_group != group:
            group, last_key = new_group, None
        if key is not None:
            if last_key is not None:
                assert key >= last_key, f"group {group} out of order: {key} after {last_key}"
            last_key = key

    for event in events:
        kind = event["type"]
        if "tick" in event and event["tick"] != tick:
            assert event["tick"] > tick, "ticks go backwards"
            assert not pending_destroyed, f"missing unit_destroyed for {pending_destroyed}"
            if tick:
                check_tick_end(game_map, pos, nation_of, owners, tick)
                if len(captures_this_tick) == 2:
                    stats["both_nations_capture_in_one_tick"] += 1
            tick, group, last_key = event["tick"], -1, None
            attackers_this_tick, captures_this_tick = set(), set()
            start_counts = Counter((pos[u], nation_of[u]) for u in pos)
        if kind != "unit_destroyed":
            assert not pending_destroyed, f"missing unit_destroyed for {pending_destroyed}"
        uid = event.get("unit")
        if uid is not None:
            assert uid not in gone, f"event for destroyed unit {uid}: {event}"
            assert event["nation"] == nation_of[uid]

        if kind == "move":
            src, dst = event["from"], event["to"]
            assert pos[uid] == src, event
            assert dst in regions[src].neighbors, event
            assert stop_tick.get(uid, tick) >= tick, f"{uid} moved after stopping: {event}"
            if owners[dst] == nation_of[uid]:
                enter_group(GROUP_FRIENDLY, unit_sort_key(uid))
                assert uid not in stop_tick, f"{uid} friendly-moved after stopping"
                stats["friendly_move"] += 1
                if start_counts[(dst, nation_of[uid])] >= regions[dst].capacity:
                    stats["freed_slot_used"] += 1
            else:
                enter_group(GROUP_CAPTURE, (dst, 0, unit_sort_key(uid)))
                stats["winner_move"] += 1
            moves[uid] += 1
            assert moves[uid] <= speed[uid], f"{uid} moved more than its speed"
            if tick == 2:
                stats["second_tick_move"] += 1
            if catalog.terrain[regions[dst].terrain].rough:
                stop(uid, tick)
                if speed[uid] > 1 and tick == 1:
                    stats["fast_unit_rough_stop"] += 1
            pos[uid] = dst
        elif kind == "move_blocked":
            assert event["reason"] == "capacity"
            src, dst = event["from"], event["to"]
            assert pos[uid] == src and dst in regions[src].neighbors, event
            # A clash winner can still be cut from its assault by capacity in
            # the same tick; nothing stopped in an earlier tick may try again.
            assert stop_tick.get(uid, tick) >= tick, f"{uid} tried to move after stopping"
            if uid in stop_tick:
                assert uid in participants
                stats["clash_winner_blocked"] += 1
            enter_group(GROUP_FRIENDLY, unit_sort_key(uid))
            stats["blocked_assault" if owners[dst] != nation_of[uid] else "blocked_friendly"] += 1
            stop(uid, tick)
        elif kind == "battle":
            att_ids, def_ids = event["attacker_units"], event["defender_units"]
            assert att_ids == sorted(att_ids, key=unit_sort_key)
            assert def_ids == sorted(def_ids, key=unit_sort_key)
            assert att_ids and def_ids
            for u in att_ids:
                assert nation_of[u] == event["attacker"] and u not in gone
            for u in def_ids:
                assert nation_of[u] == event["defender"] and u not in gone
            assert event["attacker"] != event["defender"]
            region_id = event["region"]
            if event["kind"] == "clash":
                enter_group(GROUP_CLASH, (region_id, event["origins"]))
                assert event["attacker"] < event["defender"]
                assert event["result"] in ("attacker_won", "defender_won", "draw")
                expected_winner = {"attacker_won": event["attacker"],
                                   "defender_won": event["defender"], "draw": None}
                assert event["winner"] == expected_winner[event["result"]]
                assert event["origins"] == sorted(event["origins"])
                att_src = {pos[u] for u in att_ids}
                def_src = {pos[u] for u in def_ids}
                assert len(att_src) == 1 and len(def_src) == 1
                (att_src,), (def_src,) = att_src, def_src
                assert region_id == def_src
                assert sorted([att_src, def_src]) == event["origins"]
                assert def_src in regions[att_src].neighbors
                stats["clash_" + event["result"]] += 1
            else:
                enter_group(GROUP_ASSAULT, region_id)
                assert "winner" not in event
                assert event["result"] in ("attacker_won", "defender_held")
                assert owners[region_id] == event["defender"]
                assert all(pos[u] == region_id for u in def_ids)
                assert event["origins"] == sorted({pos[u] for u in att_ids})
                assert all(region_id in regions[o].neighbors for o in event["origins"])
                assert len(att_ids) <= regions[region_id].capacity
                attackers_this_tick.update(att_ids)
                stats["assault_" + event["result"]] += 1
                if len(event["origins"]) > 1:
                    stats["flank"] += 1
            assert set(event["losses"]) == {event["attacker"], event["defender"]}
            for nation, ids in ((event["attacker"], att_ids), (event["defender"], def_ids)):
                dead = event["losses"][nation]["destroyed"]
                assert dead == sorted(dead, key=unit_sort_key) and set(dead) <= set(ids)
                assert event["losses"][nation]["strength_lost"] >= 0
            pending_destroyed = sorted(event["losses"][event["attacker"]]["destroyed"]
                                       + event["losses"][event["defender"]]["destroyed"],
                                       key=unit_sort_key)
            participants.update(att_ids + def_ids)
            for u in att_ids + def_ids:
                stop(u, tick)
        elif kind == "unit_destroyed":
            assert pos[uid] == event["region"], event
            assert event["unit_type"] == type_of[uid]
            if event["cause"] == "combat":
                assert pending_destroyed and pending_destroyed[0] == uid, (
                    f"unexpected combat death {uid}, expected {pending_destroyed}")
                pending_destroyed.pop(0)
                stats["destroyed_combat"] += 1
            else:
                assert event["cause"] == "no_retreat"
                enter_group(GROUP_RETREAT, unit_sort_key(uid))
                assert owners[pos[uid]] != nation_of[uid]
                stats["no_retreat"] += 1
            gone.add(uid)
            del pos[uid]
        elif kind == "capture":
            region_id = event["region"]
            enter_group(GROUP_CAPTURE, (region_id, 1, 0))
            assert event["from_owner"] == owners[region_id]
            assert event["to_owner"] != event["from_owner"]
            assert any(pos[u] == region_id and nation_of[u] == event["to_owner"] for u in pos)
            owners[region_id] = event["to_owner"]
            captures_this_tick.add(event["to_owner"])
            stats["capture"] += 1
        elif kind == "retreat":
            src, dst = event["from"], event["to"]
            enter_group(GROUP_RETREAT, unit_sort_key(uid))
            assert pos[uid] == src and dst in regions[src].neighbors, event
            assert owners[src] != nation_of[uid], "retreat from a region still owned"
            assert owners[dst] == nation_of[uid], "retreat into a region not owned"
            if uid in attackers_this_tick:
                stats["retreat_from_captured_origin"] += 1
            pos[uid] = dst
            retreated.add(uid)
            stop(uid, tick)
            stats["retreat"] += 1
        else:
            pytest.fail(f"unexpected event type {kind}")

    assert not pending_destroyed, f"missing unit_destroyed for {pending_destroyed}"
    if tick:
        check_tick_end(game_map, pos, nation_of, owners, tick)
        if len(captures_this_tick) == 2:
            stats["both_nations_capture_in_one_tick"] += 1

    # The replay must land exactly on the real state.
    assert pos == {uid: u.region for uid, u in after.units.items()}
    assert owners == after.owners
    assert set(before.units) - set(after.units) == gone
    assert set(after.units) <= set(before.units)
    assert fought == participants
    for uid, unit in after.units.items():
        max_strength = catalog.units[unit.type].max_strength
        assert round(unit.strength, 1) == unit.strength
        assert 0 < unit.strength <= before.units[uid].strength <= max_strength
        if unit.order.type == "move":
            assert unit.order.target != unit.region, f"{uid} sits on its target with a move order"
            assert uid not in retreated
        if uid in retreated:
            assert unit.order.type == "hold"
        if before.units[uid].order.type == "hold":
            assert unit.order.type == "hold"
    return stats


def run_checked(state, game_map, catalog=CALM, seed=1, turn=1, stats=None):
    before = state.copy()
    events, fought = run_movement_phase(state, game_map, catalog, rng_for(seed, turn, "movement"))
    check_phase(before, state, events, fought, game_map, catalog, stats)
    return events, fought


def of_type(events, kind):
    return [e for e in events if e["type"] == kind]


def short(events):
    """A compact view of events for exact-order assertions."""
    out = []
    for e in events:
        kind = e["type"]
        if kind in ("move", "retreat", "move_blocked"):
            out.append((kind, e["unit"], e["from"], e["to"], e["tick"]))
        elif kind == "battle":
            out.append((kind, e["kind"], e["region"], e["result"], e["tick"]))
        elif kind == "capture":
            out.append((kind, e["region"], e["to_owner"], e["tick"]))
        elif kind == "unit_destroyed":
            out.append((kind, e["unit"], e["region"], e["cause"]))
    return out


# ---------------------------------------------------------------------------
# find_path
# ---------------------------------------------------------------------------

def test_path_prefers_cheaper_route_through_own_land():
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (B, "plains", 4), "r03": (A, "plains", 4),
         "r04": (A, "plains", 4), "r05": (A, "plains", 4), "r06": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r04"), ("r01", "r03"), ("r03", "r05"), ("r05", "r04"),
         ("r02", "r06")])
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    # Through r02 (enemy): 3 + 1 = 4. Through r03, r05: 1 + 1 + 1 = 3.
    assert find_path(game_map, owners, CALM, A, "r01", "r04") == ["r03", "r05", "r04"]
    cheap_enemy = catalog_with(enemy_region_path_cost=1)
    assert find_path(game_map, owners, cheap_enemy, A, "r01", "r04") == ["r02", "r04"]
    # Ownership is read from the owners passed in, not the map.
    owners["r02"] = A
    assert find_path(game_map, owners, CALM, A, "r01", "r04") == ["r02", "r04"]


def test_path_tie_break_is_lexicographic():
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (A, "plains", 4),
         "r07": (A, "plains", 4), "r08": (A, "plains", 4), "r09": (B, "plains", 4)},
        [("r01", "r03"), ("r01", "r02"), ("r03", "r07"), ("r02", "r08"), ("r02", "r07"),
         ("r08", "r09"), ("r07", "r09")])
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    # Equal cost: [r02, r07, r09], [r02, r08, r09], [r03, r07, r09].
    assert find_path(game_map, owners, CALM, A, "r01", "r09") == ["r02", "r07", "r09"]
    # Ids compare as strings: "r100" < "r99".
    game_map = make_map(
        {"r01": (A, "plains", 4), "r99": (A, "plains", 4), "r100": (A, "plains", 4),
         "r50": (B, "plains", 4)},
        [("r01", "r99"), ("r01", "r100"), ("r99", "r50"), ("r100", "r50")],
        capitals=("r01", "r50"))
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    assert find_path(game_map, owners, CALM, A, "r01", "r50") == ["r100", "r50"]


def test_path_edge_cases():
    game_map = make_map({"r01": (A, "plains", 4), "r02": (B, "plains", 4),
                         "r03": (B, "plains", 4)},
                        [("r01", "r02")], validate=False)
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    assert find_path(game_map, owners, CALM, A, "r01", "r01") == []
    assert find_path(game_map, owners, CALM, A, "r01", "r02") == ["r02"]
    assert find_path(game_map, owners, CALM, A, "r01", "r03") is None
    assert find_path(game_map, owners, CALM, A, "r01", "r77") is None
    assert find_path(game_map, owners, CALM, A, "r77", "r01") is None


def test_path_matches_brute_force_on_random_graphs():
    rng = random.Random(2024)
    for trial in range(150):
        size = rng.randint(2, 7)
        ids = [f"r{i:02d}" for i in range(1, size + 1)]
        edges = {tuple(sorted(pair)) for pair in itertools.combinations(ids, 2)
                 if rng.random() < 0.45}
        owners = {rid: rng.choice([A, B]) for rid in ids}
        game_map = make_map({rid: (owners[rid], "plains", 2) for rid in ids}, sorted(edges),
                            validate=False)
        catalog = catalog_with(own_region_path_cost=rng.randint(1, 3),
                               enemy_region_path_cost=rng.randint(1, 4))
        nation = rng.choice([A, B])
        start, goal = rng.choice(ids), rng.choice(ids)

        best = None

        def walk(node, path, cost, seen):
            nonlocal best
            if node == goal:
                if best is None or (cost, path) < best:
                    best = (cost, list(path))
                return
            for nb in game_map.regions[node].neighbors:
                if nb not in seen:
                    step = (catalog.rules["own_region_path_cost"] if owners[nb] == nation
                            else catalog.rules["enemy_region_path_cost"])
                    walk(nb, path + [nb], cost + step, seen | {nb})

        walk(start, [], 0, {start})
        expected = best[1] if best else None
        assert find_path(game_map, owners, catalog, nation, start, goal) == expected, trial


# ---------------------------------------------------------------------------
# Focused rule tests
# ---------------------------------------------------------------------------

def line_map(owners="AABB", terrain=None, capacity=4):
    """r01 - r02 - r03 - ... with owners given as a string of A/B letters."""
    ids = [f"r{i:02d}" for i in range(1, len(owners) + 1)]
    terrain = terrain or ["plains"] * len(ids)
    capacity = capacity if isinstance(capacity, list) else [capacity] * len(ids)
    return make_map({rid: ({"A": A, "B": B}[o], t, c)
                     for rid, o, t, c in zip(ids, owners, terrain, capacity)},
                    list(zip(ids, ids[1:])), capitals=(ids[0], ids[-1]))


def test_empty_state_has_no_events():
    game_map = line_map()
    state = make_state(game_map, [])
    assert run_movement_phase(state, game_map, CALM, rng_for(1, 1, "movement")) == ([], set())


def test_unopposed_capture():
    game_map = line_map("AABBB")
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03")])
    events, fought = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r02", "r03", 1), ("capture", "r03", A, 1)]
    assert events[1] == {"type": "capture", "region": "r03", "from_owner": B,
                         "to_owner": A, "tick": 1}
    assert state.owners["r03"] == A
    assert state.units["u1"].region == "r03"
    assert state.units["u1"].order == UnitOrder("hold")
    assert fought == set()


def test_unopposed_capture_does_not_stop_a_fast_unit():
    game_map = line_map("AABBB")
    state = make_state(game_map, [U("u1", A, "tank", "r02", move="r04")])
    events, fought = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r02", "r03", 1), ("capture", "r03", A, 1),
                             ("move", "u1", "r03", "r04", 2), ("capture", "r04", A, 2)]
    assert state.units["u1"].order == UnitOrder("hold")


def test_attacker_wins_defender_retreats():
    game_map = line_map("AABBB")
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r05"), U("u2", A, "tank", "r02", move="r05"),
        U("u3", A, "tank", "r02", move="r05"), U("u9", B, "infantry", "r03"),
    ])
    events, fought = run_checked(state, game_map)
    assert short(events) == [
        ("battle", "assault", "r03", "attacker_won", 1),
        ("move", "u1", "r02", "r03", 1), ("move", "u2", "r02", "r03", 1),
        ("move", "u3", "r02", "r03", 1), ("capture", "r03", A, 1),
        ("retreat", "u9", "r03", "r04", 1),
    ]
    battle = events[0]
    assert battle["attacker"] == A and battle["defender"] == B
    assert battle["attacker_units"] == ["u1", "u2", "u3"]
    assert battle["defender_units"] == ["u9"]
    assert battle["origins"] == ["r02"]
    assert state.units["u9"].region == "r04" and state.units["u9"].order == UnitOrder("hold")
    assert state.units["u9"].strength == 1.6
    assert fought == {"u1", "u2", "u3", "u9"}
    # They fought, so the tanks (speed 2) do not go on in tick 2 and keep their order.
    assert all(state.units[u].order == UnitOrder("move", "r05") for u in ("u1", "u2", "u3"))
    assert all(e.get("tick") == 1 for e in events)


def test_defender_holds_attackers_fall_back_and_stop():
    game_map = line_map("AABB", terrain=["plains", "plains", "urban", "plains"])
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r04"),
        U("u5", B, "infantry", "r03"), U("u6", B, "infantry", "r03"),
        U("u7", B, "infantry", "r03"),
    ])
    events, fought = run_checked(state, game_map)
    assert short(events) == [("battle", "assault", "r03", "defender_held", 1)]
    tank = state.units["u1"]
    assert tank.region == "r02"
    assert tank.order == UnitOrder("move", "r04")     # keeps its order
    assert tank.strength == 4.1
    assert state.owners["r03"] == B
    assert fought == {"u1", "u5", "u6", "u7"}


def test_attacker_destroyed_gets_unit_destroyed_at_its_origin():
    game_map = line_map("AABB", terrain=["plains", "plains", "urban", "plains"])
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03", strength=0.5),
        U("u5", B, "infantry", "r03"), U("u6", B, "infantry", "r03"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("battle", "assault", "r03", "defender_held", 1),
                             ("unit_destroyed", "u1", "r02", "combat")]
    assert events[0]["losses"][A] == {"strength_lost": 0.5, "destroyed": ["u1"]}
    assert "u1" not in state.units


def test_flanking_from_two_origins():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r05": (A, "plains", 4),
         "r03": (B, "plains", 4), "r04": (B, "plains", 4)},
        [("r01", "r02"), ("r01", "r05"), ("r02", "r03"), ("r05", "r03"), ("r03", "r04")],
        capitals=("r01", "r04"))
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"), U("u2", A, "infantry", "r05", move="r03"),
        U("u9", B, "infantry", "r03"),
    ])
    events, _ = run_checked(state, game_map, catalog)
    battle = of_type(events, "battle")[0]
    assert battle["origins"] == ["r02", "r05"]
    assert battle["attacker_units"] == ["u1", "u2"]
    power = (3 + 3) * (1 + catalog.rules["flank_bonus"])
    assert state.units["u9"].strength == round(10.0 - power * catalog.rules["damage_scale"], 1)


def test_capacity_limits_attackers_and_the_rest_are_blocked():
    game_map = line_map("AABBB", capacity=[4, 4, 2, 4, 4])
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r04"), U("u2", A, "tank", "r02", move="r04"),
        U("u3", A, "tank", "r02", move="r04"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [
        ("move_blocked", "u3", "r02", "r03", 1),
        ("move", "u1", "r02", "r03", 1), ("move", "u2", "r02", "r03", 1),
        ("capture", "r03", A, 1),
        ("move", "u1", "r03", "r04", 2), ("move", "u2", "r03", "r04", 2),
        ("capture", "r04", A, 2),
    ]
    assert events[0]["reason"] == "capacity"
    blocked = state.units["u3"]
    assert blocked.region == "r02" and blocked.order == UnitOrder("move", "r04")


def test_overflow_attackers_stay_home_and_defend():
    # u3 is cut from the assault on r03 by capacity, so it is not in an
    # attacking force: when valmark attacks r02 the same tick, u3 defends it.
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (B, "plains", 2),
         "r04": (B, "plains", 4), "r05": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r02", "r05")],
        capitals=("r01", "r04"))
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"), U("u2", A, "infantry", "r02", move="r03"),
        U("u3", A, "infantry", "r02", move="r03"),
        U("u9", B, "infantry", "r05", move="r02", strength=1.0),
    ])
    events, _ = run_checked(state, game_map)
    battles = of_type(events, "battle")
    assert len(battles) == 1 and battles[0]["region"] == "r02"
    assert battles[0]["defender_units"] == ["u3"]


def test_friendly_move_frees_its_slot_for_the_unit_behind():
    game_map = line_map("AAAB", capacity=[4, 1, 4, 4])
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"),     # leaves r02
        U("u2", A, "infantry", "r01", move="r02"),     # takes u1's slot
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r02", "r03", 1),
                             ("move", "u2", "r01", "r02", 1)]


def test_column_advances_through_full_regions_over_several_passes():
    # Every region holds one unit at capacity 1; only the head (highest id)
    # has free space ahead, so it takes three passes to move the column.
    game_map = line_map("AAAAB", capacity=[1, 1, 1, 1, 4])
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01", move="r02"),
        U("u2", A, "infantry", "r02", move="r03"),
        U("u3", A, "infantry", "r03", move="r04"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r01", "r02", 1),
                             ("move", "u2", "r02", "r03", 1),
                             ("move", "u3", "r03", "r04", 1)]
    assert [state.units[u].region for u in ("u1", "u2", "u3")] == ["r02", "r03", "r04"]


def test_column_stalls_when_its_head_is_blocked():
    game_map = line_map("AAAAB", capacity=[1, 1, 1, 1, 4])
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01", move="r02"),
        U("u2", A, "infantry", "r02", move="r03"),
        U("u3", A, "infantry", "r03", move="r04"),
        U("u4", A, "infantry", "r04"),                 # holds the only free slot
    ])
    events, _ = run_checked(state, game_map)
    assert [e["type"] for e in events] == ["move_blocked"] * 3


def test_two_full_regions_cannot_swap_units():
    game_map = line_map("AAB", capacity=[1, 1, 4])
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r02"),
                                  U("u2", A, "infantry", "r02", move="r01")])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move_blocked", "u1", "r01", "r02", 1),
                             ("move_blocked", "u2", "r02", "r01", 1)]
    assert state.units["u1"].region == "r01" and state.units["u2"].region == "r02"
    assert state.units["u1"].order == UnitOrder("move", "r02")


def test_units_leaving_to_attack_do_not_free_their_slot():
    game_map = line_map("AABB", capacity=[4, 1, 4, 4])
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"),     # attacks (and captures) r03
        U("u2", A, "infantry", "r01", move="r02"),     # cannot use u1's slot
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move_blocked", "u2", "r01", "r02", 1),
                             ("move", "u1", "r02", "r03", 1), ("capture", "r03", A, 1)]
    assert state.units["u2"].region == "r01"
    assert state.units["u2"].order == UnitOrder("move", "r02")


def test_clash_leavers_do_not_free_their_slot():
    game_map = line_map("AABB", capacity=[4, 1, 4, 4])
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r03"),
        U("u2", A, "infantry", "r01", move="r02"),
        U("u9", B, "infantry", "r03", move="r02", strength=1.0),
    ])
    events, _ = run_checked(state, game_map)
    assert events[0]["kind"] == "clash"
    assert ("move_blocked", "u2", "r01", "r02", 1) in short(events)


def test_friendly_moves_fill_free_slots_in_unit_id_order():
    game_map = line_map("AAAB", capacity=[4, 4, 2, 4])
    state = make_state(game_map, [
        U("u4", A, "infantry", "r03"),
        U("u12", A, "infantry", "r02", move="r03"),
        U("u9", A, "infantry", "r02", move="r03"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u9", "r02", "r03", 1),
                             ("move_blocked", "u12", "r02", "r03", 1)]


def test_clash_winner_continues_into_assault_with_clash_loser_defending():
    game_map = line_map("AABB")
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r03"),
        U("u2", B, "infantry", "r03", move="r02", strength=3.0),
        U("u3", B, "infantry", "r03"),
    ])
    events, fought = run_checked(state, game_map)
    battles = of_type(events, "battle")
    clash, assault = battles
    assert clash["kind"] == "clash" and clash["result"] == "attacker_won"
    assert clash["winner"] == A and clash["region"] == "r03"
    assert clash["origins"] == ["r02", "r03"]
    assert clash["attacker_units"] == ["u1"] and clash["defender_units"] == ["u2"]
    assert assault["kind"] == "assault" and assault["region"] == "r03"
    assert assault["attacker_units"] == ["u1"]
    assert assault["defender_units"] == ["u2", "u3"]
    assert events[0] is clash
    assert not any(e["type"] == "move" and e["unit"] == "u2" for e in events)
    assert fought == {"u1", "u2", "u3"}


def test_clash_draw_both_stay_and_stop():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.1)
    game_map = line_map("AABB")
    state = make_state(game_map, [
        U("u1", A, "cavalry", "r02", move="r04"), U("u2", B, "cavalry", "r03", move="r01"),
    ])
    events, fought = run_checked(state, game_map, catalog)
    assert short(events) == [("battle", "clash", "r03", "draw", 1)]
    assert events[0]["winner"] is None
    assert state.units["u1"].region == "r02" and state.units["u2"].region == "r03"
    assert state.units["u1"].order == UnitOrder("move", "r04")
    assert state.units["u2"].order == UnitOrder("move", "r01")
    assert fought == {"u1", "u2"}


def test_clash_attacker_is_nation_sorting_first():
    game_map = line_map("AABB")
    state = make_state(game_map, [
        U("u9", A, "infantry", "r02", move="r03", strength=1.0),
        U("u1", B, "tank", "r03", move="r02"),
    ])
    events, _ = run_checked(state, game_map)
    clash = events[0]
    assert clash["attacker"] == A and clash["region"] == "r03"
    assert clash["result"] == "defender_won" and clash["winner"] == B
    # The valmark tank won the clash and goes on to assault r02 (now empty).
    assert state.owners["r02"] == B
    assert state.units["u1"].region == "r02"


def retreat_map(r04_capacity=4):
    #  r01(A cap) - r02(A) - r05(B) ; r05 - r04(B) - r03(B cap) ; r05 - r06 - r07 - r03
    return make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (B, "plains", 4),
         "r04": (B, "plains", r04_capacity), "r05": (B, "plains", 4),
         "r06": (B, "plains", 4), "r07": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r05"), ("r05", "r04"), ("r04", "r03"), ("r05", "r06"),
         ("r06", "r07"), ("r07", "r03")],
        capitals=("r01", "r03"))


def strong_assault_on_r05():
    return [U("u1", A, "tank", "r02", move="r05"), U("u2", A, "tank", "r02", move="r05"),
            U("u3", A, "tank", "r02", move="r05")]


def test_retreat_chooses_region_nearest_capital():
    game_map = retreat_map()
    state = make_state(game_map, strong_assault_on_r05() + [U("u9", B, "infantry", "r05")])
    events, _ = run_checked(state, game_map)
    assert of_type(events, "retreat")[0]["to"] == "r04"


def test_retreats_take_slots_one_at_a_time():
    game_map = retreat_map(r04_capacity=1)
    state = make_state(game_map, strong_assault_on_r05() + [
        U("u8", B, "infantry", "r05", strength=6.0), U("u9", B, "infantry", "r05", strength=6.0),
    ])
    events, _ = run_checked(state, game_map)
    retreats = of_type(events, "retreat")
    assert [(e["unit"], e["to"]) for e in retreats] == [("u8", "r04"), ("u9", "r06")]


def test_retreat_with_nowhere_to_go_destroys_the_unit():
    game_map = line_map("AAB", capacity=[4, 4, 4])
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r03"), U("u2", A, "tank", "r02", move="r03"),
        U("u3", A, "tank", "r02", move="r03"), U("u9", B, "infantry", "r03"),
    ])
    # r03 is valmark's only region: once it falls there is nowhere to retreat.
    events, _ = run_checked(state, game_map)
    assert short(events)[-1] == ("unit_destroyed", "u9", "r03", "no_retreat")
    assert "u9" not in state.units


def test_retreat_blocked_by_full_neighbors_destroys_the_unit():
    game_map = retreat_map(r04_capacity=1)
    game_map.regions["r06"].capacity = 1
    state = make_state(game_map, strong_assault_on_r05() + [
        U("u4", B, "infantry", "r04"), U("u6", B, "infantry", "r06"),
        U("u9", B, "infantry", "r05"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events)[-1] == ("unit_destroyed", "u9", "r05", "no_retreat")


def test_speed_two_unit_stops_in_rough_terrain():
    game_map = line_map("AAAB", terrain=["plains", "forest", "plains", "plains"])
    state = make_state(game_map, [U("u1", A, "cavalry", "r01", move="r03")])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r01", "r02", 1)]
    assert state.units["u1"].order == UnitOrder("move", "r03")
    # Through plains it gets there in two ticks.
    game_map = line_map("AAAB")
    state = make_state(game_map, [U("u1", A, "cavalry", "r01", move="r03")])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r01", "r02", 1), ("move", "u1", "r02", "r03", 2)]
    assert state.units["u1"].order == UnitOrder("hold")


def test_speed_one_unit_moves_once_per_turn():
    game_map = line_map("AAAB")
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r03"),
                                  U("u2", A, "tank", "r02")])   # makes the phase 2 ticks
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r01", "r02", 1)]


def test_two_nations_capture_each_others_regions_in_one_tick():
    #  r01(A cap) - r02(A) - r03(B) - r04(B) - r01 ... a ring, plus capitals elsewhere
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (B, "plains", 4),
         "r04": (B, "plains", 4), "r05": (A, "plains", 4), "r06": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r01"),
         ("r05", "r02"), ("r06", "r04")],
        capitals=("r05", "r06"))
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                  U("u2", B, "infantry", "r04", move="r01")])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u2", "r04", "r01", 1), ("capture", "r01", B, 1),
                             ("move", "u1", "r02", "r03", 1), ("capture", "r03", A, 1)]
    assert state.owners["r01"] == B and state.owners["r03"] == A


def test_both_sides_win_assaults_and_swap_through_empty_origins():
    # A attacks r03 from r02 while B attacks r02 from r04: no clash (different
    # borders), both win, and the attackers' emptied origins change hands.
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (B, "plains", 4),
         "r04": (B, "plains", 4), "r05": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r03"), ("r02", "r04"), ("r03", "r05"), ("r04", "r05")],
        capitals=("r01", "r05"))
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                  U("u2", B, "infantry", "r04", move="r02")])
    run_checked(state, game_map)
    assert state.owners["r02"] == B and state.owners["r03"] == A


def origin_captured_map():
    #  r01(A cap) - r02(A) - r03(B, urban) ; r02 - r04(B) ; r03 - r05(B cap) - r04
    return make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (B, "urban", 4),
         "r04": (B, "plains", 4), "r05": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r03"), ("r02", "r04"), ("r03", "r05"), ("r04", "r05")],
        capitals=("r01", "r05"))


def test_attacker_whose_origin_is_captured_retreats_instead_of_falling_back():
    game_map = origin_captured_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"),
        U("u5", B, "infantry", "r03"), U("u6", B, "infantry", "r03"),
        U("u7", B, "infantry", "r04", move="r02"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events) == [
        ("battle", "assault", "r03", "defender_held", 1),
        ("move", "u7", "r04", "r02", 1), ("capture", "r02", B, 1),
        ("retreat", "u1", "r02", "r01", 1),
    ]
    assert state.units["u1"].order == UnitOrder("hold")


def test_attacker_whose_origin_is_captured_with_no_way_out_is_destroyed():
    game_map = origin_captured_map()
    game_map.regions["r01"].capacity = 1
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"), U("u2", A, "infantry", "r01"),
        U("u5", B, "infantry", "r03"), U("u6", B, "infantry", "r03"),
        U("u7", B, "infantry", "r04", move="r02"),
    ])
    events, _ = run_checked(state, game_map)
    assert short(events)[-1] == ("unit_destroyed", "u1", "r02", "no_retreat")


def test_reaching_target_switches_to_hold():
    game_map = line_map("AAAB")
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r02"),
                                  U("u2", A, "infantry", "r03", move="r03")])
    events, _ = run_checked(state, game_map)
    assert state.units["u1"].order == UnitOrder("hold")
    # A move order to where the unit already is becomes hold with no event.
    assert state.units["u2"].order == UnitOrder("hold")
    assert not any(e.get("unit") == "u2" for e in events)


def test_route_is_recomputed_each_tick_from_current_owners():
    # u1 (cavalry) heads for r06. At the start the cheapest route from r02 is
    # r03, r05, r06 (1 + 1 + 3) rather than r04, r06 (3 + 3). u2 captures the
    # empty r04 in tick 1, so in tick 2 u1 goes r02 -> r04 (1 + 3).
    game_map = make_map(
        {"r01": (A, "plains", 4), "r02": (A, "plains", 4), "r03": (A, "plains", 4),
         "r04": (B, "plains", 4), "r05": (A, "plains", 4), "r06": (B, "plains", 4)},
        [("r01", "r02"), ("r02", "r03"), ("r03", "r05"), ("r05", "r06"), ("r02", "r04"),
         ("r04", "r06")],
        capitals=("r01", "r06"))
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    assert find_path(game_map, owners, CALM, A, "r02", "r06") == ["r03", "r05", "r06"]
    state = make_state(game_map, [U("u1", A, "cavalry", "r01", move="r06"),
                                  U("u2", A, "infantry", "r02", move="r04")])
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r01", "r02", 1),
                             ("move", "u2", "r02", "r04", 1), ("capture", "r04", A, 1),
                             ("move", "u1", "r02", "r04", 2)]


def test_state_owners_win_over_map_owner():
    game_map = line_map("AABB")
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    owners["r03"] = A
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03")], owners)
    events, _ = run_checked(state, game_map)
    assert short(events) == [("move", "u1", "r02", "r03", 1)]   # friendly, no capture


def test_friendly_moves_interleave_nations_by_unit_id():
    game_map = line_map("AAABBB")
    state = make_state(game_map, [U("u3", A, "infantry", "r01", move="r02"),
                                  U("u2", B, "infantry", "r06", move="r05"),
                                  U("u5", B, "infantry", "r05", move="r04")])
    events, _ = run_checked(state, game_map)
    assert [e["unit"] for e in of_type(events, "move")] == ["u2", "u3", "u5"]


def test_arrivals_in_step_three_defend():
    game_map = line_map("AAAB")
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"),
        U("u9", B, "infantry", "r04", move="r03", strength=2.0),
    ])
    events, _ = run_checked(state, game_map)
    battle = of_type(events, "battle")[0]
    assert battle["region"] == "r03" and battle["defender_units"] == ["u1"]
    assert battle["origins"] == ["r04"]


def test_event_shapes_match_the_fixture():
    fixture_keys: dict[str, set] = {}
    for path in sorted((FIXTURE / "turns").glob("turn_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))["record"]
        for event in record["events"]:
            key = event["type"] + (":" + event["kind"] if event["type"] == "battle" else "")
            fixture_keys.setdefault(key, set(event))
    produced: dict[str, set] = {}
    game_map = GameMap.from_dict(json.loads((FIXTURE / "map.json").read_text(encoding="utf-8")))
    catalog = load_default_catalog()
    for seed in range(60):
        state, _ = random_setup(game_map, catalog, random.Random(seed))
        for turn in range(1, 6):
            random_orders(state, game_map, random.Random(seed * 100 + turn))
            events, _ = run_movement_phase(state, game_map, catalog,
                                           rng_for(seed, turn, "movement"))
            for event in events:
                key = event["type"] + (":" + event["kind"] if event["type"] == "battle" else "")
                produced.setdefault(key, set(event))
                assert set(event) == produced[key]
    for key, keys in produced.items():
        assert key in fixture_keys, key
        assert keys == fixture_keys[key], key
    assert {"move", "capture", "battle:assault", "battle:clash", "retreat",
            "unit_destroyed", "move_blocked"} <= set(produced)


def test_same_inputs_give_identical_results():
    game_map = GameMap.from_dict(json.loads((FIXTURE / "map.json").read_text(encoding="utf-8")))
    catalog = load_default_catalog()
    for seed in range(20):
        state, _ = random_setup(game_map, catalog, random.Random(seed))
        random_orders(state, game_map, random.Random(seed))
        first, second = state.copy(), state.copy()
        out1 = run_movement_phase(first, game_map, catalog, rng_for(seed, 1, "movement"))
        out2 = run_movement_phase(second, game_map, catalog, rng_for(seed, 1, "movement"))
        assert out1 == out2
        assert json.dumps(first.to_dict(), sort_keys=True) == json.dumps(second.to_dict(),
                                                                         sort_keys=True)


def test_input_dict_order_does_not_matter():
    game_map = GameMap.from_dict(json.loads((FIXTURE / "map.json").read_text(encoding="utf-8")))
    catalog = load_default_catalog()
    for seed in range(20):
        state, _ = random_setup(game_map, catalog, random.Random(seed))
        random_orders(state, game_map, random.Random(seed))
        shuffled = state.copy()
        items = list(shuffled.units.items())
        random.Random(seed).shuffle(items)
        shuffled.units = dict(items)
        owner_items = list(shuffled.owners.items())
        random.Random(seed + 1).shuffle(owner_items)
        shuffled.owners = dict(owner_items)
        out1 = run_movement_phase(state, game_map, catalog, rng_for(seed, 1, "movement"))
        out2 = run_movement_phase(shuffled, game_map, catalog, rng_for(seed, 1, "movement"))
        assert out1 == out2
        assert state.to_dict()["units"] == shuffled.to_dict()["units"]
        assert dict(sorted(state.owners.items())) == dict(sorted(shuffled.owners.items()))


# ---------------------------------------------------------------------------
# Randomized stress test
# ---------------------------------------------------------------------------

def ring(n):
    return [(f"r{i:02d}", f"r{i % n + 1:02d}") for i in range(1, n + 1)]


def grid(cols, rows):
    def rid(r, c):
        return f"r{r * cols + c + 1:02d}"
    edges = []
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols:
                edges.append((rid(r, c), rid(r, c + 1)))
            if r + 1 < rows:
                edges.append((rid(r, c), rid(r + 1, c)))
    return edges


SHAPES = {
    "line": (5, [(f"r{i:02d}", f"r{i + 1:02d}") for i in range(1, 5)]),
    "ring": (6, ring(6)),
    "grid": (9, grid(3, 3)),
    "dense": (5, [("r01", "r02"), ("r01", "r03"), ("r02", "r03"), ("r02", "r04"),
                  ("r03", "r04"), ("r01", "r04"), ("r04", "r05")]),
    "ladder": (8, grid(2, 4)),
}


def random_map(rng: random.Random, catalog: Catalog) -> GameMap:
    shape = rng.choice(sorted(SHAPES) + ["fixture"])
    if shape == "fixture":
        game_map = GameMap.from_dict(json.loads((FIXTURE / "map.json").read_text(encoding="utf-8")))
        for region in game_map.regions.values():
            region.capacity = rng.randint(1, 3)
        return game_map
    size, edges = SHAPES[shape]
    ids = [f"r{i:02d}" for i in range(1, size + 1)]
    cap_a, cap_b = ids[0], ids[-1]
    terrains = sorted(catalog.terrain)
    regions = {}
    for rid in ids:
        if rid == cap_a:
            owner = A
        elif rid == cap_b:
            owner = B
        else:
            owner = rng.choice([A, B])
        regions[rid] = (owner, rng.choice(terrains), rng.randint(1, 3))
    return make_map(regions, edges, capitals=(cap_a, cap_b))


def random_setup(game_map: GameMap, catalog: Catalog, rng: random.Random):
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    types = sorted(catalog.units)
    units = []
    seq = 1
    for rid in sorted(game_map.regions):
        for _ in range(rng.randint(0, game_map.regions[rid].capacity)):
            unit_type = rng.choice(types)
            max_strength = catalog.units[unit_type].max_strength
            strength = max_strength if rng.random() < 0.5 else round(
                rng.uniform(0.3, max_strength), 1)
            units.append(Unit(f"u{seq}", owners[rid], unit_type, rid, float(strength),
                              UnitOrder("hold")))
            seq += 1
    return make_state(game_map, units, owners), seq


def random_orders(state: GameState, game_map: GameMap, rng: random.Random):
    ids = sorted(game_map.regions)
    for uid in sorted(state.units, key=unit_sort_key):
        unit = state.units[uid]
        roll = rng.random()
        if roll < 0.55:
            if rng.random() < 0.5:
                target = rng.choice(game_map.regions[unit.region].neighbors)
            else:
                target = rng.choice(ids)
            unit.order = UnitOrder("move", target)
        elif roll < 0.65:
            unit.order = UnitOrder("hold")


def reinforce(state: GameState, game_map: GameMap, catalog: Catalog, rng: random.Random):
    """Add a couple of units where there is room, and let unhurt units
    recover, so the war keeps going for many turns."""
    for unit in state.units.values():
        max_strength = catalog.units[unit.type].max_strength
        unit.strength = min(float(max_strength), round(unit.strength + 1.0, 1))
    types = sorted(catalog.units)
    for nation in (A, B):
        for _ in range(2):
            rid = rng.choice(sorted(game_map.regions))
            if state.owners[rid] != nation:
                continue
            if len(state.units_in(rid, nation)) < game_map.regions[rid].capacity:
                state.new_unit(nation, rng.choice(types), rid, catalog)


def test_randomized_stress_keeps_every_invariant():
    catalog = load_default_catalog()
    stats = Counter()
    for seed in range(300):
        rng = random.Random(seed)
        game_map = random_map(rng, catalog)
        state, _ = random_setup(game_map, catalog, rng)
        for turn in range(1, 13):
            random_orders(state, game_map, rng)
            before = state.copy()
            events, fought = run_movement_phase(state, game_map, catalog,
                                                rng_for(seed, turn, "movement"))
            check_phase(before, state, events, fought, game_map, catalog, stats)
            if turn % 4 == 0:
                again = before.copy()
                assert run_movement_phase(again, game_map, catalog,
                                          rng_for(seed, turn, "movement")) == (events, fought)
                assert again.to_dict() == state.to_dict()
            reinforce(state, game_map, catalog, rng)
    for branch in ("friendly_move", "winner_move", "capture", "blocked_friendly",
                   "blocked_assault", "clash_attacker_won", "clash_defender_won", "clash_draw",
                   "assault_attacker_won", "assault_defender_held", "flank", "retreat",
                   "no_retreat", "retreat_from_captured_origin", "destroyed_combat",
                   "second_tick_move", "fast_unit_rough_stop", "clash_winner_blocked",
                   "freed_slot_used",
                   "both_nations_capture_in_one_tick"):
        assert stats[branch] > 0, f"stress test never reached {branch}: {dict(stats)}"
