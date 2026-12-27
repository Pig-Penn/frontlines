"""AI commanders (battle contracts section 11): what they are told, how they are
asked, and that nothing a model does stops a battle. No model is called."""

import copy
import dataclasses
import hashlib
import json
import re
import sys

import pytest

from battle_machines import Guns, Machines
from frontlines import cli
from frontlines.battle import ai, briefing, orders, runner, sight, sim, works
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import ScriptedCommander
from frontlines.battle.digging import dig
from frontlines.battle.model import FIGHTING, SIDES, Arena
from frontlines.battle.parts import DATA, check_force, load_catalog, without_squads
from frontlines.leaders.base import LeaderResult
from frontlines.storage import atomic_write_json, read_json

CATALOG = load_catalog()
ARENA = generate_arena(3)
TANK = {"name": "Tank", "hull": "medium", "engine": "e200", "tracks": "standard", "turret": "medium", "gun": "50",
        "armour": {"hull": {"front": 50, "side": 25, "rear": 15}, "turret": {"front": 50, "side": 25, "rear": 15}}}
SPEC = {"kind": "ollama", "model": "fake"}


def build_of(count, *designs, plan="Go."):
    designs = designs or (TANK,)
    return {"plan": plan, "designs": list(designs), "force": [{"design": designs[0]["name"], "count": count,
                                                               "at": "start"}]}


def cost_of(design):
    return briefing.spent(check_force(CATALOG, ARENA, "a", build_of(1, design)))


FULL = build_of(CATALOG["budget"] // cost_of(TANK))


class FakeLeader:
    """Gives the answers in turn, the last one for ever; an exception is raised."""
    kind, model = "ollama", "fake"

    def __init__(self, *answers, cost=0.0):
        self.answers, self.cost, self.asked, self.deadlines = list(answers), cost, [], []

    def take_turn(self, prompt, deadline_s):
        self.asked.append(prompt)
        self.deadlines.append(deadline_s)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        usage = {"input_tokens": 100, "output_tokens": 10}
        if isinstance(answer, str):
            return LeaderResult(None, True, answer, 1.5, usage, self.cost)
        return LeaderResult(copy.deepcopy(answer), latency_s=1.5, usage=usage, cost_usd=self.cost)


def commander(*answers, kind="ollama", side="a", cost=0.0):
    leader = FakeLeader(*answers, cost=cost)
    return ai.ModelCommander({"kind": kind, "model": "fake"}, side, 50, leader), leader


# -- what they are told -----------------------------------------------------------

@pytest.fixture(scope="module")
def battle():
    """A scripted battle, with the world and the file of each round as the runner
    has them: ``[(world, last), ...]``."""
    made = {"a": Guns(alone=True), "b": Machines("steady")}
    forces = {s: check_force(CATALOG, ARENA, s, made[s].build(CATALOG, ARENA, s)) for s in SIDES}
    world = sim.new_world(CATALOG, ARENA, forces, 4)           # many meet, and the hill decides it
    seen, last = [(copy.deepcopy(world), None)], None
    while world.outcome is None:
        given = {s: orders.check_orders(world, s, made[s].command(sim.view_of(world, s, last))) for s in SIDES}
        result = sim.play_round(world, {s: given[s][0] for s in SIDES})
        last = {"round": result.round, "events": result.events, "orders": {
            s: {"accepted": given[s][0], "rejections": given[s][1], "plan": f"secret of {s}"} for s in SIDES}}
        seen.append((copy.deepcopy(world), last))
    return seen


def test_the_rules_never_change_and_are_the_same_for_both(battle):
    texts = {briefing.orders_rules(v.catalog, v.arena) for world, last in battle
             for v in (sim.view_of(world, s, last) for s in SIDES)}
    assert len(texts) == 1


def test_the_rules_name_every_part_place_and_limit():
    text = briefing.build_rules(CATALOG, ARENA)
    for kind in ("hulls", "engines", "tracks", "turrets", "guns"):
        for pid, part in CATALOG[kind].items():
            assert re.search(rf"\b{pid} \(cost {part['cost']}", text), pid
    assert str(CATALOG["budget"]) in text
    for rules in (text, briefing.orders_rules(CATALOG, ARENA)):
        assert all(place["name"] in rules for place in ARENA.places)
        assert f"every {CATALOG['end']['round_s']} seconds" in rules.lower()


def test_the_rules_follow_the_length_of_a_round():
    catalog = copy.deepcopy(CATALOG)
    catalog["end"].update(round_s=15, rounds=32)
    assert "Every 15 seconds" in briefing.orders_rules(catalog, ARENA)
    assert "(8:00)" in briefing.orders_rules(catalog, ARENA)


def test_every_example_can_be_built():
    assert len(briefing._examples(load_catalog(planes=True))) == len(briefing.EXAMPLES) == len(briefing._examples(CATALOG)) + 2


def test_nothing_hidden_is_told(battle):
    """Neither the names of enemies not yet seen, nor what enemies are made of,
    ordered to do, have broken or who mans them."""
    met = 0
    for world, last in battle:
        for side in SIDES:
            view = sim.view_of(world, side, last)
            text = briefing.orders_text(view)
            other = "b" if side == "a" else "a"
            unseen = {u for u in world.machines if u.startswith(other)} - set(world.known[side])
            named = set(re.findall(rf"\b{other}\d+\b", text))
            assert named <= set(world.known[side]) and not named & unseen
            assert f"secret of {other}" not in text
            own = {spec.name for key, spec in world.specs.items() if key.startswith(side)}
            theirs = {spec.name for key, spec in world.specs.items() if key.startswith(other)}
            assert not any(f'"{name}"' in text for name in theirs - own)
            met += len(named)
            for event in (view.last or {"events": []})["events"]:
                about_enemy = str(event.get("unit", "")).startswith(other)
                assert not set(event) & {"shell", "vel", "next", "turret"}
                assert event["type"] not in ("impact", "explode") or not about_enemy
                if about_enemy:
                    assert event["type"] in ("hit", "status", "spotted", "lost_sight")
                    assert not set(event) & {"armour", "effective", "angle", "reason"}
    assert met > 5


def test_the_briefing_is_the_same_whatever_the_unseen_have_or_do(battle):
    """Changing all that a side cannot know changes not a letter."""
    changed = 0
    for world, last in battle:
        for side in SIDES:
            before = briefing.orders_text(sim.view_of(world, side, last))
            other, twin, after = "b" if side == "a" else "a", copy.deepcopy(world), copy.deepcopy(last)
            for m in twin.machines.values():
                if m.side != side:
                    m.crew = {seat: "lost" for seat in m.crew}
                    m.parts = {part: "out" for part in m.parts}
                    m.order, m.fire, m.ammo = {"action": "retreat", "fire": "hold", "speed": "full"}, 9.0, {}
                    m.pos, changed = [1.0, 2.0, 3.0], changed + 1
            twin.known[other] = {}
            if after is not None:
                after["orders"][other] = {"accepted": {}, "rejections": [{"path": "x", "reason": "leak"}],
                                          "plan": "leak"}
                after["events"] = [e for e in after["events"] if not (
                    str(e.get("unit", "")).startswith(other) and e["type"] in sim.OWN and e["type"] != "status")]
            assert briefing.orders_text(sim.view_of(twin, side, after)) == before
    assert changed


def test_known_events():
    known = {"b1": {"status": FIGHTING}}
    hit = {"type": "hit", "t": 1.0, "shell": 4, "unit": "a1", "by": "b2", "pos": [1, 2, 3], "box": "hull",
           "face": "front", "angle": 10, "armour": 50, "effective": 60, "pen": 80, "result": "stopped"}
    events = [
        hit, {**hit, "by": "b1"}, {**hit, "unit": "b1", "by": "a1"}, {**hit, "unit": "b2", "by": "a1"},
        {"type": "status", "t": 2.0, "unit": "b1", "status": "abandoned", "reason": "crew", "by": "a1"},
        {"type": "ram", "t": 3.0, "units": ["a1", "b2"], "speed": 3, "pos": [1, 2, 3]},
        {"type": "ram", "t": 3.0, "units": ["b1", "b2"], "speed": 3, "pos": [1, 2, 3]},
        {"type": "spotted", "t": 3.0, "side": "b", "unit": "a1", "pos": [1, 2, 3]},
        {"type": "shot", "t": 3.0, "unit": "b1", "shell": 5, "ammo": "ap", "pos": [1, 2, 3], "vel": [1, 2, 3]}]
    kept = copy.deepcopy(events)
    told = sim.known_events(events, "a", known)
    assert events == kept
    assert [(e["type"], e.get("unit"), e.get("by")) for e in told] == [
        ("hit", "a1", None), ("hit", "a1", "b1"), ("hit", "b1", "a1"), ("ram", None, None)]
    assert "armour" in told[0] and "armour" not in told[2] and told[3]["units"] == ["a1", None]
    known["b1"]["status"] = "abandoned"                 # now they know it is beaten
    assert any(e["type"] == "status" and "reason" not in e for e in sim.known_events(events, "a", known))


def test_what_a_commander_is_told_of_its_own(battle):
    world, last = copy.deepcopy(battle[1])
    mine = next(m for m in world.machines.values() if m.side == "a" and not world.spec(m).fixed)
    mine.parts["engine"], mine.crew["driver"], mine.fire = "out", "lost", 5.0
    mine.mind["away"] = True
    last["orders"]["a"]["rejections"] = [{"path": "orders[0].target", "reason": "nobody has seen it"}]
    last["events"] = [{"type": "falls_back", "t": 4.0, "unit": mine.id, "pos": [1, 2, 3]}]
    text = briefing.orders_text(sim.view_of(world, "a", last))
    line = next(line for line in text.splitlines() if line.startswith(f"- {mine.id} "))
    for words in ("ON FIRE", "CANNOT DRIVE", "engine broken", "driver lost", "fell back out of fire"):
        assert words in line
    assert f"{mine.id} was under fire it could not answer and fell back" in text
    assert "NOT DONE, orders[0].target: nobody has seen it" in text and "secret of a" in text
    last["orders"]["a"]["model"] = {"missed": "timeout"}
    assert "gave no usable answer (timeout)" in briefing.orders_text(sim.view_of(world, "a", last))


def test_the_news_of_a_round():
    def hit(by, unit):
        return {"type": "hit", "t": 2.0, "by": by, "unit": unit, "result": "stopped"}
    news = "\n".join(briefing._news([
        hit("a2", "a1"), {"type": "shot", "t": 2.0, "unit": "a2"}, {"type": "shot", "t": 3.0, "unit": "a3"},
        {"type": "status", "t": 4.0, "unit": "a4", "status": "destroyed", "reason": "ammunition exploded", "by": "b1"},
        {"type": "spotted", "t": 5.0, "side": "a", "unit": "b1"}, {"type": "lost_sight", "t": 6.0, "side": "a", "unit": "b1"},
        {"type": "spotted", "t": 7.0, "side": "a", "unit": "b1"}], "a"))
    assert "a1 was hit once by a2 (your own)" in news and "a2 fired" not in news
    assert "a3 fired 1 shot and hit nothing" in news and "your a4 was destroyed by b1: ammunition exploded" in news
    assert news.count("b1") == 2 and "in sight for some of the time: b1" in news


def test_a_machine_that_stopped_short_says_so(battle):
    world, _ = copy.deepcopy(battle[1])
    mine = next(m for m in world.machines.values() if m.side == "a" and not world.spec(m).fixed)
    mine.order = {"action": "attack", "fire": "free", "speed": "full", "to": [900.0, 900.0]}
    for done, told in ((True, True), (False, False)):
        mine.mind = {"nav": {"done": done}}
        assert ("needs a different order" in briefing.orders_text(sim.view_of(world, "a"))) == told
    mine.mind, mine.pos[:2] = {"nav": {"done": True}}, [880.0, 890.0]
    assert "needs a different order" not in briefing.orders_text(sim.view_of(world, "a"))


def test_how_a_battle_ends_is_told_in_full():
    text = " ".join(briefing._ends(CATALOG, ARENA))
    assert "50 points more" in text and "draw" in text and "60 seconds" in text
    assert "able to drive for 90 seconds" in text
    without = {key: value for key, value in CATALOG.items() if key != "squads"}
    assert "able to drive for" not in " ".join(briefing._ends(without, ARENA))


def test_the_news_is_kept_short(battle):
    world, last = copy.deepcopy(battle[1])
    last["events"] = [{"type": "falls_back", "t": 1.0, "unit": "a1", "pos": [1, 2, 3]}] * 9
    assert briefing._news(sim.view_of(world, "a", last).last["events"], "a") == [
        "- 0:01 a1 was under fire it could not answer and fell back by itself, 9 times in all"]
    last["events"] = [{"type": "fire", "t": 1.0, "unit": "a1", "state": "started"}] * 100
    news = briefing._news(sim.view_of(world, "a", last).last["events"], "a")
    assert len(news) == briefing.NEWS_MAX and news[-1] == f"- and {101 - briefing.NEWS_MAX} smaller things"


# -- the build ----------------------------------------------------------------------

def test_a_good_build_takes_one_call():
    who, leader = commander(FULL)
    assert who.build(CATALOG, ARENA, "a") == FULL
    assert who.log["calls"] == 1 and who.log["missed"] is None and leader.deadlines == [50]
    assert who.log["latency_s"] == 1.5 and who.log["usage"] == {"input_tokens": 100, "output_tokens": 10}
    assert who.log["attempts"] == [{"raw": FULL, "missed": None, "rejections": []}]


def test_a_bad_build_is_sent_back_with_the_reasons():
    bad = build_of(4, {**TANK, "turret": "large"})
    who, leader = commander(bad, FULL)
    assert who.build(CATALOG, ARENA, "a") == FULL and who.log["calls"] == 2
    first, second = (prompt.situation_text() for prompt in leader.asked)
    assert "too big for the medium hull" not in first and "too big for the medium hull" in second
    assert "Nothing of it could take the field" in second and json.dumps(bad) in second
    assert leader.asked[0].static_text() == leader.asked[1].static_text()


def test_unspent_points_are_pointed_out():
    who, leader = commander(build_of(1), FULL)
    who.build(CATALOG, ARENA, "a")
    text = leader.asked[1].situation_text()
    assert "It is legal." in text and f"design Tank is good: costs {cost_of(TANK)}" in text
    assert "They would still buy" in text


def test_at_most_two_corrections_and_the_best_attempt_plays():
    who, leader = commander(build_of(1), build_of(2), {"designs": [], "force": []})
    assert who.build(CATALOG, ARENA, "a") == build_of(2)
    assert len(leader.asked) == who.log["calls"] == len(who.log["attempts"]) == 3


@pytest.mark.parametrize("answer, reason", [("timeout", "timeout"), ("invalid_output", "invalid_output"),
                                            (RuntimeError("x"), "error: RuntimeError")])
def test_no_answer_at_all(answer, reason):
    who, _ = commander(answer)
    assert who.build(CATALOG, ARENA, "a") is None and who.log["missed"] == reason
    world = sim.new_world(CATALOG, ARENA, {s: check_force(CATALOG, ARENA, s, None) for s in SIDES}, 3)
    assert who.command(sim.view_of(world, "a")) is None and who.log["missed"] == reason


def test_an_error_uses_up_one_call_only():
    who, _ = commander(RuntimeError("x"), FULL)
    assert who.build(CATALOG, ARENA, "a") == FULL and who.log["calls"] == 2
    assert [a["missed"] for a in who.log["attempts"]] == ["error: RuntimeError", None]


def test_a_late_answer_then_a_good_one():
    who, leader = commander("timeout", FULL)
    assert who.build(CATALOG, ARENA, "a") == FULL and who.log["missed"] is None
    assert "could not be used (timeout)" in leader.asked[1].situation_text()


def test_the_default_force_is_recognised():
    """By words in a reason, which the viewer looks for too."""
    assert briefing.is_standard(check_force(CATALOG, ARENA, "a", None))
    assert not briefing.is_standard(check_force(CATALOG, ARENA, "a", FULL))
    names = [{**TANK, "name": "Standard Force"}, {**TANK, "name": "standard force"}]
    odd = check_force(CATALOG, ARENA, "a", build_of(5, *names))
    assert odd.rejections and not briefing.is_standard(odd)


# -- schemas ------------------------------------------------------------------------

def test_fitted_designs_have_only_parts_that_go_together():
    form = orders.build_schema(CATALOG, ARENA, fitted=True)["properties"]["designs"]["items"]["anyOf"]
    pairs = set()
    for one in form:
        props = one["properties"]
        if props["hull"]["enum"] == ["squad"]:
            assert list(props) == ["name", "hull", "weapon"] == one["required"]
            assert props["weapon"]["enum"] == list(CATALOG["squads"]["weapons"])
            continue
        (hull,), (turret,) = props["hull"]["enum"], props["turret"]["enum"]
        pairs.add((hull, turret))
        faces = {"front": 20, "side": 10, "rear": 10}
        for gun in props["gun"]["enum"]:
            design = {"name": "x", "hull": hull, "turret": turret, "gun": gun, "armour": {"turret": faces}}
            for engine in props["engine"]["enum"] if "engine" in props else [None]:
                if engine is not None:
                    design.update(engine=engine, tracks=props["tracks"]["enum"][0])
                    design["armour"] = {"turret": faces, "hull": faces}
                bad = check_force(CATALOG, ARENA, "a", build_of(1, design)).rejections
                assert not [r for r in bad if not re.search("too heavy|weigh|budget|standard force|dropped",
                                                            r["reason"])], (design, bad)
    for hid, hull in CATALOG["hulls"].items():
        for tid, turret in CATALOG["turrets"].items():
            good = tid == "shield" if hull["fixed"] else tid in hull["turrets"] if "turrets" in hull else \
                0 < turret["ring"] <= hull["max_ring"]
            assert ((hid, tid) in pairs) == good


def test_claude_gets_no_limits_and_one_schema_for_all_rounds(battle):
    who, leader = commander(FULL, kind="claude")
    who.build(CATALOG, ARENA, "a")
    for world, last in battle[:3]:
        who.command(sim.view_of(world, "a", last))
    texts = [json.dumps(prompt.schema) for prompt in leader.asked]
    assert not any(f'"{word}"' in text for text in texts for word in ai._LIMITS)
    assert len(set(texts[1:])) == 1


def test_a_local_model_may_only_name_what_it_has_and_knows(battle):
    world, last = battle[2]
    who, leader = commander({"plan": "x", "orders": []})
    who.command(sim.view_of(world, "a", last))
    text = json.dumps(leader.asked[0].schema)
    assert all(f'"{m.id}"' in text for m in world.fighting("a"))
    assert not any(f'"{u}"' in text for u in world.machines if u.startswith("b") and u not in world.known["a"])


def test_the_local_leader_sends_the_prompt_as_it_is(monkeypatch):
    from frontlines.leaders.local import OllamaLeader
    sent = []

    def http(self, method, path, body, *rest, **more):
        if method == "GET":
            return 200, json.dumps({"models": [{"name": "fake"}]}).encode()
        sent.append(json.loads(body))
        raise OSError("gone")

    monkeypatch.setattr(OllamaLeader, "_http", http)
    monkeypatch.setattr(OllamaLeader, "_check_server", lambda self: None)
    leader = ai.ModelCommander(SPEC, "a", 5).leader
    result = leader.take_turn(briefing.Prompt("RULES", "NOW", {"type": "object", "title": "mine"}), 5)
    assert result.orders is None and result.miss_reason
    assert sent[0]["format"] == {"type": "object", "title": "mine"} and "tools" not in sent[0]
    assert [m["content"] for m in sent[0]["messages"]] == ["RULES", "NOW"]
    assert sent[0]["options"]["num_predict"] == ai.LOCAL_TOKENS


# -- infantry ------------------------------------------------------------------------

BARE = without_squads(CATALOG)
RIFLES, ROCKETS = ({"name": name, "hull": "squad", "weapon": name.lower()} for name in ("Rifles", "Rockets"))


def played(catalog, a, b, rounds, seed=3):
    """Two scripted commanders, only ``combined`` with infantry; ``guns`` is ``ambusher`` with fixed guns: the world and the last round's file before every round."""
    arena, made = generate_arena(seed), {s: Guns(alone=True) if name == "guns" else (ScriptedCommander if name == "combined" else Machines)(name) for s, name in zip(SIDES, (a, b))}
    forces = {s: check_force(catalog, arena, s, made[s].build(catalog, arena, s)) for s in SIDES}
    world, last = sim.new_world(catalog, arena, forces, seed), None
    while world.outcome is None and world.round < rounds:
        yield world, last
        given = {s: orders.check_orders(world, s, made[s].command(sim.view_of(world, s, last))) for s in SIDES}
        result = sim.play_round(world, {s: given[s][0] for s in SIDES})
        last = {"round": result.round, "events": result.events, "orders": {
            s: {"accepted": given[s][0], "rejections": given[s][1], "plan": "Go on."} for s in SIDES}}


ARENA_3 = generate_arena(3)


def ask(view):
    """The schema a local model gets for its orders."""
    who, leader = commander({"plan": "x", "orders": []})
    who.command(view)
    return leader.asked[0].schema


def test_without_infantry_every_word_is_what_it_was():
    """The fingerprint of texts and forms as they were before models knew of squads (commit f575a51), but for
    the two forces in the battle, which are those of 2026-12-23, and what is said of guns without a turret. It
    changes with every change to the briefing or the parts: then put the new one here."""
    words = []
    for seed in (3, 11):
        arena = generate_arena(seed)
        words += [briefing.build_rules(BARE, arena), briefing.orders_rules(BARE, arena)]
        words += [json.dumps(orders.build_schema(BARE, arena, fitted)) for fitted in (False, True)]
        for side in SIDES:
            tried = check_force(BARE, arena, side, {**build_of(2), "force": [{"design": "Tank"}, {"design": "no"}]})
            words += [briefing.build_text(BARE, arena, side), briefing.build_text(BARE, arena, side, tried, "said")]
    for world, last in played(BARE, "guns", "raider", 4):
        for side in SIDES:
            view = sim.view_of(world, side, last)
            words += [briefing.orders_text(view), json.dumps(ask(view))]
    assert not any("squad" in text or "infantry" in text.lower() for text in words)
    assert hashlib.sha256("\0".join(words).encode()).hexdigest() == "2a3fff4c01dd273e173fddc8a48548d1d5b2f139be295ece70256997489bca08"


def test_the_rules_tell_of_every_kind_of_squad():
    catalog = copy.deepcopy(CATALOG)            # and of one that is new, with a weapon it has a table for
    catalog["squads"]["weapons"]["lances"] = {"name": "AT lance squad (2 men)", "cost": 41, "men": ["rocket", "rifle"]}
    text = briefing.build_rules(catalog, ARENA)
    for wid, kind in catalog["squads"]["weapons"].items():
        assert f"- {wid} (cost {kind['cost']}): {kind['name']}, against" in text
    assert briefing._squad_word(catalog, "lances") == "AT lance squad" and briefing._squad_word(catalog, "rifles") == "rifle squad"
    assert briefing._squad_word(catalog, "?") == "infantry squad"
    assert "INFANTRY SQUADS take the same orders" in briefing.orders_rules(catalog, ARENA)


def test_the_example_with_squads_costs_what_it_says():
    (line,) = briefing._with_squads(CATALOG)
    _, hull, engine, tracks, turret, gun, body, top = briefing.EXAMPLES[1]
    faces = ("front", "side", "rear")
    tank = {"name": "Tank", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": {"hull": dict(zip(faces, body)), "turret": dict(zip(faces, top))}}
    force = check_force(CATALOG, ARENA, "a", {"plan": "", "designs": [tank, RIFLES, ROCKETS], "force": [
        {"design": "Tank", "count": 3}, {"design": "Rifles", "count": 2}, {"design": "Rockets", "count": 2}]})
    assert not force.rejections and f": {briefing.spent(force)} points" in line


def test_the_forward_start_is_told_as_it_is_checked():
    for side in SIDES:
        text = briefing.build_text(CATALOG, ARENA, side)
        low, high = map(float, re.search(r"further forward, x from (\d+) to (\d+)", text).groups())
        for x in (low + 1, high - 1):
            force = check_force(CATALOG, ARENA, side, {"plan": "", "designs": [RIFLES], "force": [
                {"design": "Rifles", "at": [x, 500]}]})
            assert not [r for r in force.rejections if "outside your zone" in r["reason"]]


def test_squads_count_in_what_is_spent_and_left():
    mixed = {"plan": "", "designs": [TANK, RIFLES], "force": [{"design": "Tank"}, {"design": "Rifles", "count": 2}]}
    force = check_force(CATALOG, ARENA, "a", mixed)
    assert briefing.spent(force) == cost_of(TANK) + 2 * CATALOG["squads"]["weapons"]["rifles"]["cost"]
    text = briefing.build_text(CATALOG, ARENA, "a", force, "said")
    assert "3 units would take the field" in text and "design Rifles is good: costs 55" in text and "more Rifles" in text
    assert ai.again(CATALOG, force)
    full = check_force(CATALOG, ARENA, "a", {**mixed, "force": [{"design": "Rifles", "count": 8}]})
    assert len(full.squads) == 8 and not ai.again(CATALOG, full)            # no room for another, however much is left


def test_squads_that_did_not_fit_are_asked_about_again():
    """Small models write the tanks first, spend too much, and lose the squads at the end of the list."""
    count = CATALOG["budget"] // cost_of(TANK)
    catalog = {**CATALOG, "budget": count * cost_of(TANK) + 10}
    greedy = {"plan": "", "designs": [TANK, RIFLES], "force": [
        {"design": "Tank", "count": count, "at": "start"}, {"design": "Rifles", "count": 2, "at": "start"}]}
    good = {**greedy, "force": [greedy["force"][1], {"design": "Tank", "count": count - 1, "at": "start"}]}
    who, leader = commander(greedy, good)
    assert who.build(catalog, ARENA, "a") == good and who.log["calls"] == 2         # although it costs less
    told = leader.asked[1].situation_text()
    assert f"You asked for {count} x Tank, 2 x Rifles: {count * cost_of(TANK) + 110} points" in told
    assert f"This would fit, for {(count - 1) * cost_of(TANK) + 110} points: {count - 1} x Tank, 2 x Rifles." in told
    assert "raise the counts" not in told and "squads FIRST in the list" in leader.asked[0].static_text()


def cut(catalog, tried):
    return briefing.force_cut(catalog, check_force(catalog, ARENA, "a", tried))


def test_a_force_that_got_some_of_its_squads_is_left_alone():
    some = {"plan": "", "designs": [TANK, RIFLES], "force": [{"design": "Tank", "count": 2}, {"design": "Rifles", "count": 9}]}
    assert check_force(CATALOG, ARENA, "a", some).squads and cut(CATALOG, some) is None
    assert cut(CATALOG, FULL) is None
    for odd in ([{"design": "Rifles", "count": "x"}] * 9, ["Rifles"] * 9, [{"design": "Rifles", "count": 1e30}], [None, 3]):
        ai.again(CATALOG, check_force(CATALOG, ARENA, "a", {**some, "force": odd}))


def test_the_force_a_side_is_offered_instead_fits_and_is_the_dearest():
    heavy = {**TANK, "name": "Heavy", "hull": "heavy", "engine": "e500", "tracks": "wide"}
    big, small, squad = cost_of(heavy), cost_of(TANK), CATALOG["squads"]["weapons"]["rifles"]["cost"]
    raw = {"plan": "", "designs": [heavy, TANK, RIFLES], "force": [
        {"design": "Heavy", "count": 2}, {"design": "Tank", "count": 3}, {"design": "Rifles", "count": 4}]}
    catalog = {**CATALOG, "budget": 2 * big + 3 * small - 5}
    cost, lines = cut(catalog, raw)
    fits = [h * big + n * small + q * squad for h in (1, 2) for n in (1, 2, 3) for q in (1, 2, 3, 4)
            if h * big + n * small + q * squad <= catalog["budget"] and h + n + q <= catalog["max_machines"]]
    assert cost == max(fits) and f"This would fit, for {cost} points: " in lines[1]
    tight = {**CATALOG, "budget": big + small}              # one of each is already too dear: it does without one of the tanks
    ones = {**raw, "force": [{"design": name} for name in ("Heavy", "Tank", "Rifles")]}
    cost, lines = cut(tight, ones)
    assert cost == max(big, small) + squad and " x Rifles" in lines[1]
    assert cut({**CATALOG, "budget": small}, {**raw, "force": [{"design": "Tank"}, {"design": "Rifles"}]})[0] == 0
    who, _ = commander(ones, {**ones, "force": [{"design": "Rifles"}, {"design": "Heavy"}]})
    assert who.build(tight, ARENA, "a")["force"][0] == {"design": "Rifles"}


GUN = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75s", "armour": {
    "hull": {"front": 10, "side": 10, "rear": 10}, "turret": {"front": 10, "side": 10, "rear": 10}}}
HEAVY = {**TANK, "name": "Heavy", "hull": "heavy", "engine": "e500", "tracks": "wide"}


def listed(*force, designs=(TANK, HEAVY, GUN, RIFLES, ROCKETS)):
    """A build with every design and (design, count) for its list."""
    names = {name for name, _ in force}
    return {"plan": "", "designs": [d for d in designs if d["name"] in names],
            "force": [{"design": name, "count": count} for name, count in force]}


def test_a_vehicle_that_did_not_fit_is_asked_about_again():
    """As with squads: what is over the budget falls off the end, a fixed gun as well as a tank."""
    tank, gun = cost_of(TANK), cost_of(GUN)
    catalog = {**CATALOG, "budget": 3 * tank + 10}
    greedy, good = listed(("Tank", 3), ("Gun", 1)), listed(("Gun", 1), ("Tank", 2))
    assert gun < tank and not check_force(catalog, ARENA, "a", good).rejections
    who, leader = commander(greedy, good)
    assert who.build(catalog, ARENA, "a") == good and who.log["calls"] == 2         # although it costs less
    told = leader.asked[1].situation_text()
    assert (f"You asked for 3 x Tank, 1 x Gun: {3 * tank + gun} points and 4 machines, but you have {3 * tank + 10} points and may "
            f"bring 8. So none of these would take the field: Gun.\nThis would fit, for {2 * tank + gun} points: 2 x Tank, 1 x Gun.\n"
            "Send the whole build again with counts that fit, and Gun first in the list.") in told
    assert "raise the counts" not in told and "would still buy" not in told
    who, _ = commander(greedy, greedy, greedy)              # it learns nothing: three calls, and the force as it was
    assert who.build(catalog, ARENA, "a") == greedy and who.log["calls"] == ai.BUILD_CALLS
    long = listed(("Rifles", 8), ("Tank", 1))               # too long, not too dear
    cost, lines = cut(CATALOG, long)
    assert "may bring 8. So none of these would take the field: Tank." in lines[0] and "7 x Rifles, 1 x Tank." in lines[1]


def test_the_last_of_several_vehicles_is_not_asked_about():
    short = {**CATALOG, "budget": 2 * cost_of(TANK) + cost_of(GUN) + 10}
    for force in (listed(("Gun", 1), ("Tank", 3)), listed(("Tank", 1), ("Gun", 1), ("Tank", 2))):
        tried = check_force(short, ARENA, "a", force)
        assert tried.rejections and briefing.force_cut(short, tried) is None and not ai.again(short, tried)
    fits = check_force(CATALOG, ARENA, "a", listed(("Tank", 1), ("Gun", 1)))
    fits.machines.pop()                                     # as if there had been no ground for it: the list is not to blame
    assert briefing.force_cut(CATALOG, fits) is None
    assert briefing.force_cut(CATALOG, check_force(CATALOG, ARENA, "a", {**listed(("Tank", 1)), "designs": []})) is None


def test_what_a_side_is_told_when_only_its_squads_were_dropped_is_as_it_was():
    tank = cost_of(TANK)
    catalog = {**CATALOG, "budget": 3 * tank + 10}
    assert cut(catalog, listed(("Tank", 3), ("Rifles", 1), ("Rockets", 1)))[1] == [
        f"You asked for 3 x Tank, 1 x Rifles, 1 x Rockets: {3 * tank + 120} points and 5 units, but you have {3 * tank + 10} points "
        "and may bring 8. So the squads you asked for were dropped.",
        f"This would fit, for {2 * tank + 120} points: 2 x Tank, 1 x Rifles, 1 x Rockets.",
        "Send the whole build again with counts that fit, and the squads first in the list."]
    assert cut({**CATALOG, "budget": tank + 60}, listed(("Rifles", 1), ("Tank", 1), ("Rockets", 1))) is None       # it has infantry
    assert "take the field: Gun, Rifles." in cut(catalog, listed(("Tank", 3), ("Gun", 1), ("Rifles", 1)))[1][0]


def test_the_force_that_is_named_has_what_was_dropped():
    big, small, gun = cost_of(HEAVY), cost_of(TANK), cost_of(GUN)
    ones = listed(("Heavy", 1), ("Tank", 1), ("Gun", 1))
    tight = {**CATALOG, "budget": big + small}              # one of each is too dear: it does without one that came
    cost, lines = cut(tight, ones)
    assert cost == max(big, small) + gun and "1 x Gun" in lines[1]
    cost, lines = cut({**CATALOG, "budget": big + 5}, listed(("Heavy", 1), ("Gun", 1), ("Rifles", 1)))
    assert cost == gun + 55 and lines[1].endswith(": 1 x Gun, 1 x Rifles.")
    cost, lines = cut({**CATALOG, "budget": big - 5}, listed(("Tank", 1), ("Heavy", 1)))
    assert cost == 0 and len(lines) == 2                    # too dear by itself: no force can be named
    who, _ = commander(listed(("Heavy", 2), ("Tank", 1), ("Gun", 1)), listed(("Gun", 1), ("Heavy", 1)))
    assert who.build({**CATALOG, "budget": 2 * big + 5}, ARENA, "a")["force"][0]["design"] == "Heavy"      # much less than was named


def test_a_side_that_took_the_force_it_was_offered_does_not_lose_it_again():
    """The offer may leave enough to be asked once more; a third list that is too long again does not win over it."""
    big, small, gun = cost_of(HEAVY), cost_of(TANK), cost_of(GUN)
    catalog = {**CATALOG, "budget": 2 * big + gun - 5}
    greedy, taken = listed(("Heavy", 2), ("Gun", 1)), listed(("Heavy", 1), ("Gun", 1))
    again = listed(("Heavy", 2), ("Tank", 1), ("Gun", 2))
    assert ai.again(catalog, check_force(catalog, ARENA, "a", taken))
    assert cut(catalog, greedy)[0] == big + gun < cut(catalog, again)[0] - 1 and big + small + gun < catalog["budget"]
    who, _ = commander(greedy, taken, again)
    assert who.build(catalog, ARENA, "a") == taken and who.log["calls"] == 3


def test_a_force_that_was_cut_counts_no_more_than_it_fields():
    big, small, gun = cost_of(HEAVY), cost_of(TANK), cost_of(GUN)
    catalog = {**CATALOG, "budget": small + 2 * big - 5}
    first, more = listed(("Tank", 1), ("Heavy", 2), ("Gun", 1)), listed(("Tank", 1), ("Heavy", 1), ("Rifles", 1))
    assert cut(catalog, first)[0] == small + big + gun > small + big + 55 + 1
    who, _ = commander(first, more, more)                   # less than it was offered, and more than it had
    assert who.build(catalog, ARENA, "a") == more


def test_all_that_was_dropped_is_named_and_a_design_listed_twice_is_added_up():
    twice = {**listed(("Rifles", 2), ("Tank", 1), ("Heavy", 1), ("Gun", 1)), "force": [
        {"design": "Rifles", "count": 2}, "Tank", {"design": " rifles", "count": 5}, {"design": "Heavy"}, {"design": "GUN"}]}
    lines = cut(CATALOG, twice)[1]
    assert "You asked for 7 x Rifles, 1 x Tank, 1 x Heavy, 1 x Gun:" in lines[0] and "10 units" in lines[0]
    assert "take the field: Heavy, Gun." in lines[0] and "and Heavy and Gun first in the list" in lines[-1]


def test_a_squad_is_pointed_to_the_hill_when_the_enemy_holds_it():
    *_, (world, last) = played(CATALOG, "combined", "steady", 2)
    world.hill = {"side": "b", "clock": 0.0}
    squads = world.squads_of("a")
    for n, squad in enumerate(squads):                      # the last is the nearest, 50 m from the edge
        for man in squad.men:
            man.x, man.y = ARENA_3.hill["x"] - ARENA_3.hill["r"] - 50 * (len(squads) - n), ARENA_3.hill["y"]
    assert f"A squad on the hill STOPS that clock: {squads[-1].id} is nearest, 50 m from its edge" in \
        briefing.orders_text(sim.view_of(world, "a", last))
    assert "STOPS that clock" not in briefing.orders_text(sim.view_of(world, "b", last))
    world.hill = {"side": "b", "clock": CATALOG["end"]["hill_s"] - 5.0}
    assert "STOPS that clock" not in briefing.orders_text(sim.view_of(world, "a", last))        # none can be there in 5 s
    world.hill = {"side": "b", "clock": 0.0}
    for squad in world.squads.values():
        squad.pinned = True
    text = briefing.orders_text(sim.view_of(world, "a", last))
    assert "STOPS that clock" not in text and text.count("PINNED DOWN by fire") == len(squads)
    world.hill["stopped"] = squads[0].id
    assert f"Your squad {squads[0].id} on the hill stops that clock" in briefing.orders_text(sim.view_of(world, "a", last))
    world.hill = {"side": "a", "clock": 0.0, "stopped": None}
    assert "STANDS STILL: an enemy squad you have not seen" in briefing.orders_text(sim.view_of(world, "a", last))


def test_what_a_squad_can_still_do_is_told():
    *_, (world, last) = played(CATALOG, "combined", "hunter", 2)
    view = sim.view_of(world, "a", last)
    squad = next(s for s in world.squads_of("a") if view.squad_specs[s.spec[2:]].weapon == "rockets")
    spec = view.squad_specs[squad.spec[2:]]
    for man in squad.men:
        man.state = "ok" if man.gun == "rifle" else "down"
    assert briefing.bites(CATALOG, squad, spec)             # the assistants take the launchers over
    for man in squad.men:
        man.state = "down" if man.team else "hurt"
    assert not briefing.bites(CATALOG, squad, spec)
    foes = {"b1": {"hull": "medium", "pos": [*squad.at(), 0.0]}, "b2": {"hull": "mount", "pos": [0.0, 0.0, 0.0]}}
    line = briefing._own_squad(view, squad, foes)
    assert f"{len(squad.up())} of them wounded" in line and "nothing left against machines, only rifles" in line
    assert "nearest known enemy b1" in line and "nearest it can hurt b2" in line
    squad.mind["away"] = view.t
    for order, on in (({"action": "hold"}, False), ({"action": "move", "to": [500, 500]}, True)):
        squad.order = {**order, "fire": "free"}
        assert ("goes on by itself" in briefing._own_squad(view, squad, foes)) == on
        assert "fell back out of fire" in briefing._own_squad(view, squad, foes)


def test_squads_that_do_nothing_are_named_and_guns_are_pointed_to():
    *_, (world, last) = played(CATALOG, "combined", "guns", 5)
    view = sim.view_of(world, "a", last)
    squads, hill = [s for s in view.squads if s.status == FIGHTING], ARENA_3.hill
    rifles = [s for s in squads if view.squad_specs[s.spec[2:]].weapon == "rifles"]
    gun = {"b1": {"hull": "mount", "pos": [hill["x"], hill["y"], 0.0]}}
    for squad in squads:
        squad.order, squad.pinned = {"action": "hold", "fire": "free"}, False
        for man in squad.men:
            man.x, man.y = hill["x"] + hill["r"] + briefing.IDLE_M + 20, hill["y"]
    guns, idle = briefing._squads_to_move(view, squads, gun)
    assert rifles and guns.startswith(f"Fixed gun known: b1. Attack one by name with {', '.join(s.id for s in rifles)}")
    assert idle.startswith(f"Doing nothing: {', '.join(s.id for s in squads)}, on hold")
    squads[0].order["action"] = "move"
    for man in squads[1].men:
        man.x = hill["x"]
    left = [s.id for s in squads[2:]]
    lines = briefing._squads_to_move(view, squads, {})
    assert lines == ([f"Doing nothing: {', '.join(left)}, on hold far from the hill and from any enemy you know of. "
                      "Send them to a wood or house near the hill."] if left else [])
    close = {"b2": {"hull": "medium", "pos": [*squads[-1].at(), 0.0]}}
    assert briefing._squads_to_move(view, squads, close) == []


def test_the_cover_near_a_standing_tank_is_told_to_a_side_with_rockets():
    *_, (world, last) = played(CATALOG, "combined", "hunter", 5)
    view, house, wood = sim.view_of(world, "a", last), ARENA_3.houses[0], ARENA_3.woods[0]
    assert briefing._cover(ARENA_3, house["x"], house["y"]) == 0 == briefing._cover(ARENA_3, wood["x"], wood["y"])
    entry = {"hull": "medium", "pos": [500.0, 500.0, 0.0], "vel": [0.0, 0.0, 0.0], "seen": True, "by": [], "status": FIGHTING, "t": view.t}
    spots = [[x * 10.0, y * 10.0, 0.0] for x in range(100) for y in range(100)]
    near = next(p for p in spots if 5 < briefing._cover(ARENA_3, *p[:2]) < briefing.COVER_M)
    bare = next(p for p in spots if briefing._cover(ARENA_3, *p[:2]) > briefing.COVER_M)
    assert re.search(r"; a wood or house \d+ m from it", briefing._enemy(view, "b1", {**entry, "pos": near}))
    assert "; NO wood or house within 80 m of it" in briefing._enemy(view, "b1", {**entry, "pos": bare})
    assert "house" not in briefing._enemy(view, "b1", {**entry, "pos": bare, "hull": "mount"})
    for squad in view.squads:
        squad.rockets = 0
    assert "house" not in briefing._enemy(view, "b1", {**entry, "pos": bare})


def test_what_a_side_is_told_of_squads():
    seen = ""
    for world, last in played(CATALOG, "combined", "hunter", 5):
        for side in SIDES:
            view = sim.view_of(world, side, last)
            text = briefing.orders_text(view)
            for squad in world.squads.values():
                if squad.side != side:
                    assert f'"{squad.spec[2:]}"' not in text            # the enemy's name for it
                    assert (squad.id in text) <= (squad.id in world.known[side])
                elif squad.status == FIGHTING:
                    assert f"{len(squad.up())} of {len(squad.men)} men left" in text
            assert "YOUR SQUADS" in text if side == "a" else "YOUR SQUADS" not in text
            asked = text.rpartition("Give your orders for: ")[2]
            assert re.findall(r"[ab]\d+", asked) == [u.id for u in [*world.fighting(side), *world.squads_of(side)]]
            seen += text
    assert "shots left against machines" in seen and "rocket squad, 6 men when last seen" in seen
    assert "stops that clock" in seen and "STANDS STILL" in seen and "nearest it can hurt" not in seen


def test_the_news_of_squads():
    def event(kind, unit, **more):
        return {"type": kind, "t": 5.0, "unit": unit, **more}
    news = "\n".join(briefing._news([
        event("man", "a4", man=2, state="hurt", by="b1"), event("man", "a4", man=2, state="down", by="b1"),
        event("man", "a4", man=3, state="hurt", by=None), event("pinned", "a4", state="on"), event("pinned", "a4", state="off"),
        event("burst", "a4", at="b2", **{"with": "rifles"}), event("burst", "a4", at="b2", **{"with": "rifles"}),
        event("duck", "a1", state="on", by="b5"), event("shot", "a1"),
        {"type": "hill", "t": 6.0, "side": "a", "clock": 3.0, "stopped": None}], "a", True))
    assert "a4 lost 1 man and had 1 wounded by an unseen enemy, b1" in news and "a4 was pinned down by fire" in news
    assert "a4 fired at b2 with rifles for 2 s" in news and "a1 was under rifle fire from b5" in news
    assert "a1 fired 1 shot and hit no machine" in news and "you were alone on the hill, but an unseen squad there" in news


def test_squads_are_only_offered_targets_they_can_hurt():
    *_, (world, last) = played(CATALOG, "combined", "guns", 5)
    view = sim.view_of(world, "a", last)
    hulls = {uid: e["hull"] for uid, e in view.known.items() if e["status"] == FIGHTING}
    assert "mount" in hulls.values() and {"medium"} & set(hulls.values())

    def offered(schema):
        out = {}
        for form in schema["properties"]["orders"]["items"]["anyOf"]:
            if "target" in form["required"]:
                for uid in form["properties"]["units"]["items"]["enum"]:        # tanks and squads may share an order at a gun
                    out[uid] = out.get(uid, set()) | set(form["properties"]["target"]["enum"])
        return out
    given = offered(ask(view))
    assert set(given) == {u.id for u in [*world.fighting("a"), *world.squads_of("a")]}
    for squad in view.squads:
        rifles = view.squad_specs[squad.spec[2:]].weapon == "rifles"
        if squad.status == FIGHTING:
            assert given[squad.id] == ({u for u in hulls if hulls[u] == "mount"} if rifles or not squad.rockets else set(hulls))
        squad.rockets = 0                                   # and with nothing left to fire they are rifles too
    after = offered(ask(view))
    assert all(after[s.id] == {u for u in hulls if hulls[u] == "mount"} for s in view.squads if s.status == FIGHTING)
    for entry in view.known.values():
        entry["hull"] = "medium"
    assert not {s.id for s in view.squads} & set(offered(ask(view)))


def test_a_side_with_only_squads_left_can_still_be_ordered():
    *_, (world, last) = played(CATALOG, "combined", "steady", 2)
    for machine in world.fighting("a"):
        machine.status = "abandoned"
    view = sim.view_of(world, "a", last)
    text, form = briefing.orders_text(view), json.dumps(ask(view))
    assert "YOUR MACHINES\n- None left." in text and '"a1"' not in form and '"a4"' in form


def test_a_battle_between_models_with_squads(tmp_path, monkeypatch):
    mixed = {"plan": "Rifles first.", "designs": [TANK, RIFLES, ROCKETS], "force": [
        {"design": "Tank", "count": 4, "at": "start"}, {"design": "Rifles", "count": 2, "at": "start"},
        {"design": "Rockets", "count": 1, "at": "start"}]}
    attack = {"plan": "On.", "orders": [{"units": ["a5", "a6", "a7"], "action": "move", "to": ARENA.hill["name"]}]}
    asked = FakeLeader(mixed, attack)
    install(monkeypatch, a=asked, b=FakeLeader(FULL, advance("b")))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=2)
    saved = read_json(tmp_path / "x" / "forces.json")["a"]
    assert [s["id"] for s in saved["squads"]] == ["a5", "a6", "a7"] and saved["model"]["calls"] == 1
    orders_ = read_json(runner.round_path(tmp_path / "x", 1))["orders"]["a"]
    assert set(orders_["accepted"]) == {"a5", "a6", "a7"} and not orders_["rejections"]
    assert "on the move" in asked.asked[2].situation_text()


# -- whole battles --------------------------------------------------------------------

def install(monkeypatch, **leaders):
    """Commanders on fake leaders in place of the real ones."""
    left = dict(leaders)
    monkeypatch.setattr(ai, "make_leader", lambda spec, side, seed: left[side])


def advance(prompt_side):
    return {"plan": "Take the hill.", "orders": [{"units": [f"{prompt_side}1", f"{prompt_side}9"],
                                                 "action": "attack", "to": ARENA.hill["name"]}]}


def test_a_battle_between_models(tmp_path, monkeypatch):
    install(monkeypatch, a=FakeLeader(FULL, advance("a"), "timeout", advance("a")),
            b=FakeLeader("invalid_output", "invalid_output", RuntimeError("boom"), {"plan": 4, "orders": "?"}))
    manifest = runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=3)
    assert manifest["status"] == "finished" and manifest["cost_usd"] == 0.0
    assert manifest["settings"]["deadline_s"] == ai.LOCAL_DEADLINE_S
    forces = read_json(tmp_path / "x" / "forces.json")
    assert forces["a"]["model"]["missed"] is None and len(forces["a"]["machines"]) == FULL["force"][0]["count"]
    assert forces["b"]["model"]["missed"] == "error: RuntimeError" and forces["b"]["machines"]
    rounds = [read_json(runner.round_path(tmp_path / "x", n))["orders"] for n in (1, 2, 3)]
    assert rounds[0]["a"]["accepted"]["a1"]["action"] == "attack"
    assert [r["path"] for r in rounds[0]["a"]["rejections"]] and rounds[0]["a"]["plan"] == "Take the hill."
    missed = rounds[1]["a"]
    assert missed["model"]["missed"] == "timeout" and missed["accepted"] == {} and missed["rejections"] == []
    assert missed["raw"] is None and rounds[2]["b"]["plan"] == ""


def test_scripted_battles_say_nothing_of_models(tmp_path):
    specs = {s: {"kind": "scripted", "strategy": "steady"} for s in SIDES}
    manifest = runner.run_battle(tmp_path, "x", 3, specs, rounds=1)
    assert "cost_usd" not in manifest and not {"deadline_s", "max_cost_usd"} & set(manifest["settings"])
    assert "model" not in read_json(runner.round_path(tmp_path / "x", 1))["orders"]["a"]
    assert "model" not in read_json(tmp_path / "x" / "forces.json")["a"]


def test_a_model_that_cannot_play_is_refused_at_once(tmp_path, monkeypatch, capsys):
    def refuse(spec, side, seed):
        raise ValueError("Ollama is not running")
    monkeypatch.setattr(ai, "make_leader", refuse)
    assert cli.main(["battle", "--seed", "3", "--a", "ollama:fake", "--b", "scripted:steady",
                     "--runs-dir", str(tmp_path)]) == 1
    assert "cannot start the battle: Ollama is not running" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_the_cost_limit_silences_claude_only(tmp_path, monkeypatch):
    dear, free = FakeLeader(FULL, advance("a"), cost=0.4), FakeLeader(FULL, advance("b"))
    install(monkeypatch, a=dear, b=free)
    specs = {"a": {"kind": "claude", "model": "fake"}, "b": SPEC}
    manifest = runner.run_battle(tmp_path, "x", 3, specs, rounds=4, max_cost_usd=1.0)
    assert manifest["cost_usd"] == pytest.approx(1.2)       # the build and two rounds
    assert len(dear.asked) == 3 and len(free.asked) == 5
    last = read_json(runner.round_path(tmp_path / "x", 4))["orders"]
    assert last["a"]["model"]["missed"] == "cost limit reached" and last["b"]["model"]["missed"] is None


def test_the_cost_limit_holds_within_a_build(tmp_path, monkeypatch):
    dear = FakeLeader(build_of(1), cost=0.4)
    install(monkeypatch, a=dear, b=FakeLeader(FULL))
    specs = {"a": {"kind": "claude", "model": "fake"}, "b": SPEC}
    manifest = runner.run_battle(tmp_path, "x", 3, specs, rounds=1, max_cost_usd=0.5)
    assert len(dear.asked) == 2 and manifest["cost_usd"] == pytest.approx(0.8)
    install(monkeypatch, a=FakeLeader(FULL), b=FakeLeader(FULL))
    runner.run_battle(tmp_path, "y", 3, specs, rounds=1, max_cost_usd=0.0)
    built = read_json(tmp_path / "y" / "forces.json")["a"]["model"]
    assert built["missed"] == "cost limit reached" and built["attempts"] == [] and built["calls"] == 0


def test_an_id_is_taken_from_the_first_question_on(tmp_path, monkeypatch):
    specs = {"a": SPEC, "b": SPEC}

    class Nosy(FakeLeader):
        def take_turn(self, prompt, deadline_s):
            with pytest.raises(FileExistsError):
                runner.create_battle(tmp_path, "x", 3, specs, {})
            return super().take_turn(prompt, deadline_s)

    install(monkeypatch, a=Nosy(FULL), b=FakeLeader(FULL))
    runner.create_battle(tmp_path, "x", 3, specs, runner.make_commanders(specs))

    class Stopped(FakeLeader):
        def take_turn(self, prompt, deadline_s):
            raise KeyboardInterrupt

    install(monkeypatch, a=Stopped(FULL), b=FakeLeader(FULL))
    with pytest.raises(KeyboardInterrupt):
        runner.create_battle(tmp_path, "z", 3, specs, runner.make_commanders(specs))
    assert not (tmp_path / "z").exists()


def test_the_report_reads_any_battle(tmp_path, monkeypatch, capsys):
    from tools.battle import report
    install(monkeypatch, a=FakeLeader(FULL, advance("a")), b=FakeLeader("timeout"))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=2)
    runner.run_battle(tmp_path, "y", 3, {"a": {"kind": "claude", "model": "fake"}, "b": SPEC}, rounds=1,
                      max_cost_usd=0.0)
    report.table(tmp_path)
    report.show(tmp_path / "x", True)
    out = capsys.readouterr().out
    assert "against itself, cars and infantry on offer, 30 s: 2 forces" in out and "YOUR MACHINES" in out
    assert "MISSED timeout" in out and "forces with squads 0, without 2" in out


def test_the_report_reads_a_battle_from_before_infantry(tmp_path, monkeypatch, capsys):
    from frontlines.battle import parts
    from tools.battle import play, report
    atomic_write_json(tmp_path / "battle.json", play.without_infantry(read_json(DATA)))
    monkeypatch.setattr(parts, "DATA", tmp_path / "battle.json")
    install(monkeypatch, a=FakeLeader(FULL, advance("a")), b=FakeLeader(FULL, advance("b")))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=1)
    report.table(tmp_path)
    out = capsys.readouterr().out
    assert "against itself, cars on offer, 30 s: 2 forces" in out and "squads" not in out and "pairs" not in out


def test_an_interrupted_battle_goes_on_with_its_cost_and_news(tmp_path, monkeypatch):
    specs = {"a": {"kind": "claude", "model": "fake"}, "b": SPEC}
    install(monkeypatch, a=FakeLeader(FULL, advance("a"), cost=0.1), b=FakeLeader(FULL, advance("b")))

    def stop(data):
        if data["round"] == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        runner.run_battle(tmp_path, "x", 3, specs, stop, rounds=3)
    later = FakeLeader(advance("a"), cost=0.1)
    install(monkeypatch, a=later, b=FakeLeader(advance("b")))
    manifest = runner.play_battle(tmp_path / "x", runner.make_commanders(specs))
    assert manifest["status"] == "finished" and manifest["cost_usd"] == pytest.approx(0.4)
    assert "Your plan was: Take the hill." in later.asked[0].situation_text()


def test_the_command_line(tmp_path, monkeypatch, capsys):
    install(monkeypatch, a=FakeLeader(FULL, advance("a"), cost=0.0), b=FakeLeader("timeout"))
    args = ["battle", "--seed", "3", "--a", "ollama:fake", "--b", "ollama:fake", "--rounds", "2",
            "--runs-dir", str(tmp_path), "--run-id", "x"]
    assert cli.main([*args, "--deadline", "9", "--max-cost", "1"]) == 0
    out = capsys.readouterr().out
    assert "no usable answer: timeout" in out and "b gave no answer (timeout)" in out and "refused" in out
    settings = read_json(tmp_path / "x" / "run.json")["settings"]
    assert settings["deadline_s"] == 9 and settings["max_cost_usd"] == 1
    assert cli.main([*args[:-1], "y", "--deadline", "0"]) != 0


def test_without_cars_among_the_parts_none_is_mentioned():
    from frontlines.battle import parts
    from tools.battle.play import without_cars
    catalog = parts.ready(without_cars(read_json(parts.DATA)))
    texts = {}
    for name, cat in (("with", CATALOG), ("without", catalog)):
        world = sim.new_world(cat, ARENA, {s: check_force(cat, ARENA, s, FULL) for s in SIDES}, 3)
        world.hill = {**world.hill, "side": "a", "clock": 5.0}
        texts[name] = "\n".join([briefing.build_rules(cat, ARENA), briefing.orders_rules(cat, ARENA),
                                 *(briefing.orders_text(sim.view_of(world, side)) for side in SIDES)])
        assert "action" in texts[name] and "scout with" in texts[name]
    assert "scout_car + e200" in texts["with"] and "cars alone" in texts["with"].lower()
    assert "tanks or cars" in texts["with"]
    assert not re.search(r"\bcars?\b|_car\b|\btyres\b|runflat", texts["without"])


def test_a_batch_of_battles(tmp_path, monkeypatch, capsys):
    """Without cars or infantry on offer, played once each, and none kept in which the server failed."""
    from frontlines.battle import parts
    from tools.battle import play, report
    monkeypatch.setattr(parts, "DATA", parts.DATA)              # the tool changes it: put it back afterwards
    monkeypatch.setattr(play.urllib.request, "urlopen", lambda *a, **k: open(parts.DATA, "rb"))
    hunter = {"kind": "scripted", "strategy": "hunter"}
    real, asked = runner.make_commanders, []

    def commanders(specs, **more):
        side = "a" if specs["a"]["kind"] == "ollama" else "b"
        leader = asked.pop() if asked else FakeLeader(FULL, advance(side))
        return {**real({"a": hunter, "b": hunter}), side: ai.ModelCommander(SPEC, side, 9, leader)}
    monkeypatch.setattr(play.runner, "make_commanders", commanders)
    argv = ["play.py", str(tmp_path), "--models", "fake", "--foes", "hunter", "--seeds", "3", "--no-cars", "--no-infantry"]
    monkeypatch.setattr(sys, "argv", argv)
    asked.append(FakeLeader(FULL, RuntimeError("down")))
    with pytest.raises(SystemExit, match="not kept"):
        play.main()
    assert not list(tmp_path.glob("*/run.json"))
    (tmp_path / "fake-tanks-hunter-a-3" / "rounds").mkdir(parents=True)     # as a kill during a build leaves it
    monkeypatch.setattr(parts, "DATA", DATA)
    play.main()
    assert len(list(tmp_path.glob("*/run.json"))) == 2
    before = {p: p.read_bytes() for p in tmp_path.glob("*/run.json")}
    monkeypatch.setattr(parts, "DATA", DATA)
    play.main()
    assert before == {p: p.read_bytes() for p in tmp_path.glob("*/run.json")}
    report.table(tmp_path)
    assert "no cars on offer" in capsys.readouterr().out
    monkeypatch.setattr(parts, "DATA", DATA)
    monkeypatch.setattr(sys, "argv", [*argv[:-2], "--casemates"])           # a force it is given, and not asked for
    play.main()
    for side in SIDES:
        force = read_json(tmp_path / f"fake-cars-foot-set-hunter-{side}-3" / "forces.json")[side]
        assert [m["design"] for m in force["machines"]] == ["Tank", "Tank", "Destroyer", "Destroyer", "Assault"] and not force["rejections"]
    report.table(tmp_path)
    assert "on offer, a force it was given, 30 s: 2 forces" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", [*argv[:5], "hunter,raider", *argv[6:]])
    with pytest.raises(SystemExit, match="raider"):
        play.main()
    monkeypatch.setattr(sys, "argv", [*argv[:5], "hunter,combined", *argv[6:]])
    with pytest.raises(SystemExit, match="only three tanks"):
        play.main()


def test_the_report_tells_how_a_side_fought():
    from tools.battle import report
    car = {**TANK, "name": "Car", "hull": "armoured_car", "tracks": "tyres", "turret": "small", "gun": "50"}
    gun = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l"}
    forces = {"a": {"designs": {"Tank": TANK, "Car": car}, "machines": [{"id": "a1", "design": "Tank"}, {"id": "a2", "design": "Car"}]},
              "b": {"designs": {"Tank": TANK, "Gun": gun}, "machines": [{"id": "b1", "design": "Tank"}, {"id": "b2", "design": "Gun"}]}}

    def hit(by, unit, face, result="through"):
        return {"type": "hit", "by": by, "unit": unit, "face": face, "result": result}
    hill = [ARENA.hill["x"], ARENA.hill["y"]]
    rounds = [{"orders": {"a": {"accepted": {"a1": {"action": "attack", "to": hill}, "a2": {"action": "scout", "to": hill},
                                             "a3": {"action": "move", "to": hill}}}},
               "events": [hit("a1", "b1", "left"), hit("a1", "b1", "front"), hit("a2", "b1", "rear", "stopped"),
                          hit("a1", "b2", "left"), hit("a1", "a2", "rear"), hit("b1", "a1", "rear"),
                          hit("a1", "b1", "left", "track")]}]
    way = report.manner(CATALOG, ARENA, forces, rounds, "a")
    assert way == {"machines": 2, "cars": 1, "actions": {"attack": 1, "scout": 1}, "hill": 1, "hits": 3, "flank": 2,
                   "through": 1}
    lines = report.fought([{**way, "won": True, "t": 60.0}], [way])
    assert "with cars 1 (won 1), without 0" in lines[0] and "scout 1 (50%)" in lines[1] and "2 of 3 (67%)" in lines[2]


def test_a_batch_without_infantry_takes_it_off_the_parts():
    from frontlines.battle import parts
    from tools.battle import play
    raw = play.without_infantry(read_json(DATA))
    assert not {"squads", "small_arms"} & set(parts.ready(copy.deepcopy(raw)))
    both = parts.ready(play.without_cars(play.without_infantry(read_json(DATA))))
    assert "squads" not in both and not any(hull.get("axles") for hull in both["hulls"].values())
    names = [play.kind_of(cars, foot) for cars in (False, True) for foot in (True, False)]
    assert names == ["cars", "cars-foot", "tanks", "tanks-foot"]


RIFLES = {"name": "Rifles", "hull": "squad", "weapon": "rifles"}
MIXED = {"plan": "Go.", "designs": [TANK, RIFLES], "force": [{"design": "Tank", "count": 2, "at": "start"},
                                                             {"design": "Rifles", "count": 3, "at": "start"}]}


def test_the_report_counts_squads(tmp_path, monkeypatch, capsys):
    """Only one side buys squads, so the other row is of a side that only meets them."""
    from tools.battle import report
    orders = {"plan": "Go.", "orders": [{"units": "all", "action": "attack", "to": ARENA.hill["name"]}]}
    install(monkeypatch, a=FakeLeader(MIXED, orders), b=FakeLeader(FULL, advance("b")))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": {**SPEC, "model": "other"}}, rounds=1)
    report.table(tmp_path)
    report.show(tmp_path / "x", False)
    out = capsys.readouterr().out
    assert "3 x Rifles: rifles, cost " in out and "forces with squads 1" in out and "forces with squads 0, without 1" in out
    assert "squads among units 3 of 5 (60%); bought: rifles 3" in out
    assert "squads with rifles, orders: attack 3 (100%); attacks at a place 3" in out
    tank, squad = (report.read_json(tmp_path / "x" / "forces.json")["a"][key] for key in ("specs", "squad_specs"))
    assert f"spent {2 * tank['Tank']['cost'] + 3 * squad['Rifles']['cost']} |" in out


def test_the_report_tells_what_squads_did():
    from tools.battle import report
    gun = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l"}
    forces = {"a": {"machines": [], "squads": [{"id": "a1", "design": "R"}], "squad_specs": {"R": {"weapon": "rifles"}},
                    "designs": {}},
              "b": {"designs": {"Tank": TANK, "Gun": gun}, "squads": [{"id": "b3", "design": "R"}],
                    "machines": [{"id": "b1", "design": "Tank"}, {"id": "b2", "design": "Gun"}]}}

    def out(unit, by):
        return {"type": "status", "unit": unit, "status": "destroyed", "by": by}
    attacks = [{"action": "attack", "target": uid} for uid in ("b1", "b2", "b3")]
    rounds = [{"orders": {"a": {"accepted": {"a1": order}}}, "events": []} for order in attacks]
    rounds[0]["events"] = [out("b1", "a1"), out("b1", "a1"), out("b2", "a1"), out("b3", "a1")]
    actions, at = report.squad_orders(CATALOG, forces, rounds, "a")
    assert actions == {"rifles": {"attack": 3}}
    assert at == {"rifles": {"another machine": 1, "a fixed gun": 1, "a squad": 1}}
    assert report.machines_by_squads(CATALOG, forces, rounds, "a") == 1


def test_the_report_counts_a_silenced_gun_once():
    """Put out and ducking is one gun; ducking counts from 10 s in all, and only under squads."""
    from tools.battle import report
    gun = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l"}
    forces = {"a": {"designs": {"Tank": TANK}, "machines": [{"id": "a1", "design": "Tank"}], "squads": [{"id": "a2", "design": "R"}]},
              "b": {"designs": {"Gun": gun}, "machines": [{"id": f"b{n}", "design": "Gun"} for n in range(1, 6)]}}

    def duck(t, unit, state, by=None):
        return {"type": "duck", "t": t, "unit": unit, "state": state, "by": by}
    events = [duck(1, "b1", "on", "a2"), duck(1, "b2", "on", "a2"), duck(1, "b3", "on", "a1"), duck(4, "b2", "off"),
              {"type": "status", "t": 20, "unit": "b1", "status": "destroyed", "by": "a2"},
              {"type": "status", "t": 20, "unit": "b4", "status": "destroyed", "by": "a1"},
              duck(40, "b2", "on", "a2"), duck(52, "b5", "on", "a2")]
    manifest = {"outcome": {"t": 60.0}}
    assert report.silenced(CATALOG, manifest, forces, [{"events": events}], "a") == {"b1", "b2"}
    ways = [{"bought": {"rifles": 1}, "at": {"rifles": {"a fixed gun": 2}}, "silenced": 2, "won": True},
            {"bought": {"rifles": 1}, "at": {}, "silenced": 0, "won": False}, {"bought": {}, "at": {}, "silenced": 0, "won": True}]
    rest = {"squads": 1, "units": 2, "actions": {}, "squads_lost_to": {}, "others_by_squads": 0, "squads_lost": 0, "lost_tanks": 0,
            "lost_to_guns": 0, "foe_guns": 1, "guns_out": 0, "guns_by_squads": 0, "guns_ducked": 0}
    line = report.on_foot([{**rest, **way} for way in ways])[-1]
    assert "against guns 2 (won 1): sent one at a gun 1 (won 1)" in line and "each once, 1.00 a battle" in line


def test_the_report_calls_a_build_legal_that_is_only_too_dear():
    from tools.battle import report
    dear = {**MIXED, "force": [{"design": "Tank", "count": 9}, {"design": "Rifles", "count": 3}]}
    wrong = {**MIXED, "force": [{"design": "Tank", "count": 2}, {"design": "Nothing", "count": 1}]}
    assert [report.usable(check_force(CATALOG, ARENA, "a", raw)) for raw in (MIXED, dear, wrong, {})] == [True, True, False, False]


def test_the_report_pairs_battles_with_and_without_infantry():
    from tools.battle import report

    def key(seed, side, model="m"):
        return (seed, model, "hunter", side, True, 30)
    battles = {key(1, "a"): {True: 1.0, False: 0.0}, key(1, "b"): {True: 0.5, False: 0.5},
               key(2, "a"): {True: 1.0, False: 0.5}, key(2, "b"): {True: 0.0}}
    lines = report.paired(battles)
    assert len(lines) == 1 and lines[0].startswith("m: 3 pairs, wins with infantry on offer 2.5, without 1; +50.0 points")
    assert "by pair" in lines[0] and "+- 0.0 by seed" in lines[0]        # both seeds gained 50 on average
    more = report.paired({**battles, key(1, "a", "n"): {True: 0.0, False: 1.0}})
    assert [line.split(":")[0] for line in more] == ["m", "n", "all models"]
    assert "none from one by pair" in more[1] and report.paired({key(2, "b"): {True: 0.0}}) == []


# -- field works --------------------------------------------------------------------

def dug_arena():
    return dig(generate_arena(3), CATALOG)


def works_world(*own, foes=()):
    """Squads of side a at these places on a battlefield with works, a tank of each side far off."""
    from test_battle_foot import GUN, MEN, make_world
    from test_battle_foot import TANK as FAR
    world = make_world([(FAR, 60, 60, 0.0), *((MEN, x, y, 0.0) for x, y in own)],
                       [(FAR, 960, 960, 3.14), *(({"m": MEN, "g": GUN}[what], x, y, 3.14) for what, x, y in foes)], arena=dug_arena())
    for squad in world.squads.values():
        for man in squad.men:
            man.x, man.y = [(x, y) for x, y in (own if squad.side == "a" else [f[1:] for f in foes])][int(squad.id[1:]) - 2]
    return world


def shelter_of(arena, kind, hill=True):
    return next(w for w in works.shelters(arena) if w["kind"] == kind and briefing._on_hill(arena, w) == hill)


def test_works_are_told_only_where_there_are_any():
    """Without them both rules texts, the build text and the schemas say no word of them."""
    arena, bare = dug_arena(), generate_arena(3)
    for text in (briefing.build_rules, briefing.orders_rules):
        with_, without = text(CATALOG, arena), text(CATALOG, bare)
        assert "FIELD WORKS" in with_ and not re.search(r"(?i)field works|trench|bunker|sandbag", without)
        assert set(without.split("\n")) - set(with_.split("\n")) <= {
            line for line in without.split("\n") if "Hills, woods and houses block sight" in line}
        assert len(with_) - len(without) < 1700             # a model has little room
        assert all(w["name"] in with_ for w in works.shelters(arena) if briefing._on_hill(arena, w))
    assert "bunkers and sandbags block sight" in briefing.orders_rules(CATALOG, arena)
    for side in SIDES:
        text = briefing.build_text(CATALOG, arena, side)
        assert all(w["name"] in text for w in works.pits(arena, side))
        assert briefing.build_text(CATALOG, bare, side) == "\n".join(
            line for line in text.split("\n") if not line.startswith(("Field works in your half", "Sandbags for a fixed gun")))
        assert orders.build_schema(CATALOG, bare, True, side) == orders.build_schema(CATALOG, bare, True)
    assert orders.orders_schema(["a1", "a2"], [], bare, True, squads=["a2"]) == orders.orders_schema(["a1", "a2"], [], bare, True)


def test_a_catalog_without_infantry_is_told_of_no_trench():
    catalog = without_squads(CATALOG)
    text = briefing.orders_rules(catalog, dug_arena()) + briefing.build_text(catalog, dug_arena(), "a")
    assert "FIELD WORKS" in text and "squad" not in text[text.index("FIELD WORKS"):] and "trench:" not in text


def test_only_squads_are_offered_works_and_the_names_are_taken():
    arena = dug_arena()
    names = [w["name"] for w in works.shelters(arena)]
    schema = orders.orders_schema(["a1", "a2"], ["b1"], arena, True, squads=["a2"])
    forms = [f["properties"] for f in schema["properties"]["orders"]["items"]["anyOf"]]
    inside = [f for f in forms if f.get("to", {}).get("enum") == names]
    assert len(inside) == 1 and inside[0]["units"]["items"]["enum"] == ["a2"]
    assert not any(set(names) & set(f["to"]["anyOf"][0]["enum"]) for f in forms if "anyOf" in f.get("to", {}))
    world = works_world((300, 300))
    for name in names:
        given, refused = orders.check_orders(world, "a", {"orders": [{"units": ["a2"], "action": "move", "to": name}], "plan": ""})
        assert not refused and given["a2"]["place"] == name
    for side in SIDES:
        at = orders.build_schema(CATALOG, arena, True, side)["properties"]["force"]["items"]["properties"]["at"]["anyOf"][0]["enum"]
        assert [n for n in at if n.endswith("gun pit") or "gun pit " in n] == [w["name"] for w in works.pits(arena, side)] != []


def test_the_nearest_free_works_are_named_those_on_the_hill_first():
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    world = works_world((trench["x"] - 90, trench["y"]))
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert "Field works free, as far as you know" in text and "m from a2" in text
    rows = [line for line in text.split("\n") if line.startswith("- ") and ", faces " in line]
    assert 1 <= len(rows) <= briefing.WORKS_MOST and any(line.startswith(f"- {trench['name']} at") for line in rows)
    west = [w for w in arena.works if w["kind"] == "bunker" and briefing._on_hill(arena, w) and abs(w["heading"]) > 1.6]
    assert west and not any(line.startswith(f"- {west[0]['name']} at") for line in rows)     # its slit looks the wrong way
    world.squads["a2"].mind["post"] = {"work": trench["id"]}
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert f"is going into {trench['name']}" in text and "Field works free" not in text
    for man in world.squads["a2"].men:
        man.x, man.y = trench["x"], trench["y"]
    assert f"HAS TAKEN UP {trench['name']}" in briefing.orders_text(sim.view_of(world, "a"))


def test_a_shelter_is_free_for_rockets_though_another_squad_is_beside_it():
    """A squad goes into the work it is sent to whoever of its side is near (battle-works-contracts 13.5)."""
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    world = works_world((trench["x"] - 90, trench["y"]), (trench["x"] - 15, trench["y"] + 15))
    for key, spec in world.squad_specs.items():
        world.squad_specs[key] = dataclasses.replace(spec, weapon="rockets")
    view = sim.view_of(world, "a")
    ways = next(ways for _, _, work, ways in briefing._free_works(view, view.squads, {}) if work["id"] == trench["id"])
    assert {sid for _, sid in ways} == {"a2", "a3"}


def test_only_works_that_a_squad_would_take_up_are_called_free():
    """By the engine's own rules, asked of what the side knows: not one that gives no cover from there, nor one
    that another squad is on its way to, nor one that is broken."""
    from test_battle_foot import know
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    s, c = briefing.sin_cos(trench["heading"])

    def listed(world, last=None):
        return f"- {trench['name']} at" in briefing.orders_text(sim.view_of(world, "a", last))
    west = (trench["x"] - 60, trench["y"])
    assert listed(works_world(west))
    for far, side, there in ((150, 0, True), (0, 150, False)):              # ahead of it, and off its end
        world = works_world(west, foes=[("m", trench["x"] + far * c - side * s, trench["y"] + far * s + side * c)])
        know(world, "a", "b2")
        world.known["a"]["b2"].update(men=8, weapon="rifles", t=-100.0)
        assert listed(world) == there
    world = works_world(west, (trench["x"] - 70, trench["y"] + 40))
    world.squads["a3"].mind["go"] = {"goal": [trench["x"], trench["y"]], "why": "move"}
    assert not listed(world)
    wall, world = shelter_of(arena, "wall"), works_world(west)
    events = [{"type": "work", "t": 3.0, "work": wall["id"], "part": n, "state": "broken", "by": "a1", "how": "tracks", "pos": [0, 0, 0]}
              for n in range(3)]
    world.works[wall["id"]], given = [0.0] * 3, {"round": 1, "orders": {"a": {"accepted": {}, "rejections": [], "plan": ""}}}
    world.squads["a2"].mind["post"] = {"work": wall["id"]}
    text = briefing.orders_text(sim.view_of(world, "a", {**given, "events": events}))
    assert f"Broken: {wall['name']}" in text and f"- {wall['name']} at" not in text and "TAKEN UP" not in text


def test_a_squad_on_its_way_to_a_work_is_told_to_go_on_and_offered_no_other():
    """Local models gave such a squad a new order nearly every round, and it never got in."""
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    assert "order it once" in briefing.orders_rules(CATALOG, arena)
    world = works_world((trench["x"] - 90, trench["y"]))
    squad, seen = world.squads["a2"], lambda last=None: briefing.orders_text(sim.view_of(world, "a", last))
    assert "On the way to a field work" not in seen()
    squad.order = {"action": "move", "to": [trench["x"], trench["y"]], "fire": "free", "speed": "full"}
    assert "On the way to a field work: a2" in seen()                       # pinned down since it was told, or just told
    squad.mind["go"] = {"goal": [trench["x"], trench["y"]], "why": "move"}
    assert f"On the way to a field work: a2 to {trench['name']}, 90 m to go, about 36 s. They go on without a new order" in seen()
    assert "Field works free" not in seen()                                 # there is no other squad
    world.hill = {"side": "b", "clock": 5.0}
    assert "a2 is nearest" in seen() and f"It is on its way there, to {trench['name']}." in seen() and "Move it there" not in seen()
    squad.pinned = True
    assert "90 m to go, pinned down now." in seen()
    squad.pinned = False
    squad.order["speed"] = "careful"
    assert "90 m to go, about 60 s." in seen()
    for why in ("hunt", "away"):                                            # it does something else first
        squad.mind["go"]["why"] = why
        assert "On the way to a field work" not in seen()
    squad.mind["go"]["why"] = "move"
    squad.mind["stuck"] = True
    assert "On the way to a field work" not in seen()
    del squad.mind["stuck"]
    events = [{"type": "work", "t": 3.0, "work": trench["id"], "part": n, "state": "broken", "by": "a1", "how": "tracks", "pos": [0, 0, 0]}
              for n in range(len(trench["parts"]))]
    last = {"round": 1, "orders": {"a": {"accepted": {}, "rejections": [], "plan": ""}}, "events": events}
    assert "On the way to a field work" not in seen(last)
    del squad.mind["go"]
    squad.mind["post"] = {"work": trench["id"]}                             # the last metres: it has chosen its places
    row = next(line for line in seen().split("\n") if line.startswith('- a2 "'))
    assert f"is going into {trench['name']}; on the move" in row
    assert "It is on its way there" in seen() and "Move it there" not in seen()


def test_one_squad_is_on_its_way_to_each_work_and_none_to_one_the_enemy_has():
    from test_battle_foot import know
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    world = works_world((trench["x"] - 90, trench["y"]), (trench["x"] - 60, trench["y"]), foes=[("m", trench["x"], trench["y"])])
    for sid in ("a2", "a3"):
        world.squads[sid].mind["go"] = {"goal": [trench["x"], trench["y"]], "why": "move"}
        world.squads[sid].order = {"action": "move", "to": [trench["x"], trench["y"]], "fire": "free", "speed": "full"}

    def way():
        return next((line for line in briefing.orders_text(sim.view_of(world, "a")).split("\n") if line.startswith("On the way")), "")
    world.known["a"].pop("b2", None)
    assert "a3 to" in way() and "a2 to" not in way()
    know(world, "a", "b2")
    world.known["a"]["b2"].update(men=8, weapon="rifles")
    assert way() == ""


def test_without_squads_no_shelter_is_among_the_places_of_the_plain_form():
    arena = dug_arena()
    name = shelter_of(arena, "trench")["name"]
    assert name in json.dumps(orders.orders_schema(["a1"], ["b1"], arena))
    assert name not in json.dumps(orders.orders_schema(["a1"], ["b1"], arena, squads=[]))


def test_a_squad_is_not_offered_the_work_it_was_sent_to_and_did_not_take_up():
    """The same order again changes nothing (contracts 12.5)."""
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    world = works_world((trench["x"] - 10, trench["y"]))
    row = lambda: f"- {trench['name']} at" in briefing.orders_text(sim.view_of(world, "a"))
    assert row()
    world.squads["a2"].order = {"action": "move", "to": [trench["x"], trench["y"]], "fire": "free", "speed": "full"}
    world.squads["a2"].mind["done"] = True
    assert not row()


def test_of_two_works_close_together_one_is_named():
    """Squads keep apart, so of two squads sent to both, one would not get in."""
    arena = dig(generate_arena(5004), CATALOG)
    world = works_world((460, 505), (450, 540))
    world.arena = arena
    works.start(world)
    view = sim.view_of(world, "a")
    free = [work for _, _, work, _ in briefing._free_works(view, view.squads, {})]
    pair = [w for w in free if briefing._far([w["x"], w["y"]], [532, 504]) < 15]
    assert len(pair) == 2 and briefing._far(*([w["x"], w["y"]] for w in pair)) < 25
    told = "\n".join(briefing._works_now(view, view.squads, {}))
    assert sum(f"- {w['name']} at" in told for w in pair) == 1


def test_who_is_known_to_hold_a_work_is_told_and_nobody_else():
    from test_battle_foot import know
    arena = dug_arena()
    trench = shelter_of(arena, "trench")
    world = works_world((trench["x"] - 200, trench["y"]), foes=[("m", trench["x"], trench["y"])])
    before = briefing.orders_text(sim.view_of(world, "a"))
    assert f"- {trench['name']} at" in before and "b2" not in before         # it is held, but nobody has seen that
    know(world, "a", "b2")
    world.known["a"]["b2"].update(men=8, weapon="rifles")
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert f", in {trench['name']}" in text and f"- {trench['name']} at" not in text
    world.known["a"]["b2"]["seen"] = True
    assert f"IN {trench['name']}" in briefing.orders_text(sim.view_of(world, "a"))
    world.known["a"]["b2"].update(vel=[2.0, 0.0, 0.0], seen=True)            # only crossing it, and the others keep out
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert f"IN {trench['name']}" not in text and f"- {trench['name']} at" not in text


def test_damage_is_told_only_as_long_as_it_is_seen():
    arena = dug_arena()
    bunker = next(w for w in works.shelters(arena) if w["kind"] == "bunker" and not briefing._on_hill(arena, w))
    s, c = briefing.sin_cos(bunker["heading"])
    near = (bunker["x"] + 15 * c, bunker["y"] + 15 * s)
    for at, seen in ((near, True), ((60.0, 900.0), False)):
        world = works_world(at)
        whole = CATALOG["works"]["bunker"]["strength"]
        assert sight.works_seen(world, "a") == {}
        for left, word in ((whole * 0.3, "cracked"), (0.0, "broken")):
            world.works[bunker["id"]] = [left]
            view = sim.view_of(world, "a", {"round": 1, "orders": {"a": {"accepted": {}, "rejections": [], "plan": ""}}, "events": [
                {"type": "work", "t": 3.0, "work": bunker["id"], "part": 0, "state": word, "by": "b1", "how": "shell", "pos": [0, 0, 0]}]})
            assert view.works == ({bunker["id"]: [left]} if seen else {})
            text = briefing.orders_text(view)
            assert (f"{word.capitalize()}: {bunker['name']}." in text) == seen
            assert (f"{bunker['name']} was {word}\n" in text) == seen and " by b1" not in text


def test_what_a_side_did_to_a_work_it_is_told():
    arena = dug_arena()
    wall = shelter_of(arena, "wall")
    event = {"type": "work", "t": 3.0, "work": wall["id"], "part": 0, "state": "broken", "by": "a1", "how": "tracks", "pos": [0, 0, 0]}
    assert sim.known_events([event], "a", {}) and not sim.known_events([event], "b", {})
    assert not sim.known_events([{**event, "by": None}], "a", {})
    foe = [{**event, "by": "b1"}]                                           # it sees the wall fall, and knows b1, but not that b1 did it
    assert sim.known_events(foe, "a", {"b1": {}}, {wall["id"]: [0.0, None, None]})[0]["by"] is None
    assert not sim.known_events(foe, "a", {"b1": {}}, {wall["id"]: [None, 5.0, 5.0]})
    assert briefing._news([event], "a", False, {wall["id"]: wall["name"]}) == [f"- 0:03 {wall['name']} was flattened in part by a1"]
    assert briefing._news([event], "a") == []


def test_a_model_plays_a_battle_with_works(tmp_path, monkeypatch):
    """The names go through the whole of it, and the text is the same from the files."""
    trench = shelter_of(dug_arena(), "trench")["name"]
    squads = {"plan": "Dig in.", "designs": [TANK, {"name": "Rifles", "hull": "squad", "weapon": "rifles"}],
              "force": [{"design": "Tank", "count": 1, "at": "start"}, {"design": "Rifles", "count": 2, "at": "start"}]}
    leader = FakeLeader(squads, squads, squads, {"plan": "In.", "orders": [{"units": ["a2"], "action": "move", "to": trench}]})
    install(monkeypatch, a=leader, b=FakeLeader(FULL, advance("b")))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=3)
    data = read_json(runner.round_path(tmp_path / "x", 3))
    assert data["orders"]["a"]["rejections"] == [] and data["orders"]["a"]["accepted"]["a2"]["place"] == trench
    assert f"move to {trench}" in leader.asked[-1].situation_text()
    assert Arena.from_dict(read_json(tmp_path / "x" / "arena.json")).works
