"""Collapse and structured peace, part A1: settings, catalog, state, the
endings rules, the ``peace`` key and turn resolution (docs/contracts.md 18.1
to 18.5)."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from frontlines import endings
from frontlines.endings import Agreement, agreement, clocks_after, collapse_limit
from frontlines.engine.resolve import resolve_turn
from frontlines.model import (
    COLLAPSE_RULE_DEFAULTS,
    PEACE_RULE_DEFAULTS,
    Catalog,
    GameState,
    Settings,
    load_default_catalog,
)
from frontlines.orders import (
    ORDERS_JSON_SCHEMA,
    ValidOrders,
    orders_schema,
    schema_for,
    validate_orders,
)
from frontlines.setup import initial_state

from command_world import A, B, CALM, FREE, MAP, OFF, PAID, U, calm_catalog, kinds, world

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PHASE6 = (FIXTURES / "catalog_phase6.json").read_bytes()
FULL = load_default_catalog()
COLLAPSE = replace(OFF, collapse=True)
PEACE = replace(OFF, peace=True)
BOTH = replace(OFF, collapse=True, peace=True)
EVERYTHING6 = Settings(seed=1, economy=True, supply=True, tech=True, navy=True,
                       command=True, command_nations=(A, B), adviser_nations=(A, B))


def written(catalog: Catalog) -> bytes:
    return (json.dumps(catalog.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# 18.1 settings and catalog
# ---------------------------------------------------------------------------

def test_the_settings_keys_are_written_only_when_on_and_come_last():
    assert "collapse" not in OFF.to_dict() and "peace" not in OFF.to_dict()
    assert list(BOTH.to_dict())[-2:] == ["collapse", "peace"]
    assert PEACE.to_dict()["peace"] is True and "collapse" not in PEACE.to_dict()
    data = replace(PAID, adviser_nations=(A,), collapse=True, peace=True).to_dict()
    assert list(data)[-3:] == ["adviser_nations", "collapse", "peace"]


@pytest.mark.parametrize("settings", [OFF, COLLAPSE, PEACE, BOTH, replace(PAID, peace=True)])
def test_settings_round_trip(settings):
    assert Settings.from_dict(json.loads(json.dumps(settings.to_dict()))) == settings


def test_an_old_manifest_reads_as_both_off():
    settings = Settings.from_dict(PAID.to_dict())
    assert settings.collapse is False and settings.peace is False
    assert Settings.from_dict({"seed": 1}).collapse is False


@pytest.mark.parametrize("key", ["collapse", "peace"])
def test_a_settings_flag_must_be_a_boolean(key):
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, key: 1})


def test_the_shipped_catalog_holds_the_new_rules_as_whole_numbers():
    rules = json.loads((Path(__file__).resolve().parent.parent / "frontlines" / "data"
                        / "catalog.json").read_text(encoding="utf-8"))["rules"]
    assert rules["collapse_region_share"] == 0.1 and rules["collapse_turns"] == 3
    assert rules["peace_earliest_turn"] == 10
    assert isinstance(rules["collapse_turns"], int)
    assert isinstance(rules["peace_earliest_turn"], int)


def test_for_settings_strips_each_group_alone():
    assert set(COLLAPSE_RULE_DEFAULTS) <= set(FULL.rules)
    only_peace = FULL.for_settings(replace(EVERYTHING6, peace=True))
    assert not set(COLLAPSE_RULE_DEFAULTS) & set(only_peace.rules)
    assert set(PEACE_RULE_DEFAULTS) <= set(only_peace.rules)
    only_collapse = FULL.for_settings(replace(EVERYTHING6, collapse=True))
    assert set(COLLAPSE_RULE_DEFAULTS) <= set(only_collapse.rules)
    assert not set(PEACE_RULE_DEFAULTS) & set(only_collapse.rules)
    assert FULL.for_settings(replace(EVERYTHING6, collapse=True, peace=True,
                                     designs=True)) is FULL


def test_both_off_is_the_phase_6_catalog_byte_for_byte():
    stripped = FULL.for_settings(EVERYTHING6)
    assert written(stripped) == PHASE6
    assert stripped.for_settings(EVERYTHING6) is stripped        # idempotent


def test_the_older_fixtures_still_match_with_both_off():
    naval = (FIXTURES / "catalog_naval.json").read_bytes()
    stage_a = (FIXTURES / "catalog_stagea.json").read_bytes()
    everything = Settings(seed=1, economy=True, supply=True, tech=True, navy=True)
    assert written(FULL.for_settings(everything)) == naval
    assert written(FULL.for_settings(replace(
        everything, command=True, command_nations=(A, B)))) == stage_a


def test_the_rules_fall_back_to_their_defaults():
    bare = Catalog.from_dict(json.loads(PHASE6))
    assert bare.rule("collapse_region_share") == 0.1
    assert bare.rule("collapse_turns") == 3
    assert bare.rule("peace_earliest_turn") == 10


@pytest.mark.parametrize("rule, value", [
    ("collapse_region_share", -0.1), ("collapse_region_share", 1.5),
    ("collapse_turns", 0), ("collapse_turns", 2.5),
    ("peace_earliest_turn", 0), ("peace_earliest_turn", 1.5),
])
def test_a_rule_outside_its_range_is_refused(rule, value):
    data = copy.deepcopy(FULL.to_dict())
    data["rules"][rule] = value
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_a_rule_at_the_edge_is_kept():
    data = copy.deepcopy(FULL.to_dict())
    data["rules"].update(collapse_region_share=1, collapse_turns=1, peace_earliest_turn=1)
    catalog = Catalog.from_dict(data)
    assert catalog.rule("collapse_turns") == 1


# ---------------------------------------------------------------------------
# 18.2 state
# ---------------------------------------------------------------------------

def started(settings):
    from frontlines.mapgen import generate_map
    game_map = generate_map(5)
    return game_map, initial_state(game_map, FULL, settings)


def test_initial_state_sets_what_is_on():
    _, both = started(BOTH)
    assert set(both.collapse) == set(both.nations) and set(both.collapse.values()) == {0}
    assert both.quiet_turns == 0 and both.peace_offers == {}
    _, off = started(OFF)
    assert off.collapse is None and off.quiet_turns is None and off.peace_offers is None
    _, collapse = started(COLLAPSE)
    assert collapse.collapse is not None and collapse.quiet_turns is None


def test_the_state_keys_come_last_and_sorted():
    state = world(settings=OFF)
    state.collapse = {B: 2, A: 0}
    state.quiet_turns = 12
    state.peace_offers = {B: "peace"}
    data = state.to_dict()
    assert list(data)[-3:] == ["collapse", "quiet_turns", "peace_offers"]
    assert list(data["collapse"]) == [A, B] and data["collapse"][B] == 2
    assert data["quiet_turns"] == 12 and data["peace_offers"] == {B: "peace"}
    again = GameState.from_dict(json.loads(json.dumps(data)))
    assert again.collapse == state.collapse and again.quiet_turns == 12
    assert again.peace_offers == {B: "peace"}
    assert again.to_dict() == data
    state.peace_offers = {}
    assert state.to_dict()["peace_offers"] == {}


def test_a_phase_6_turn_file_is_read_and_written_unchanged():
    data = world(settings=OFF).to_dict()
    assert not {"collapse", "quiet_turns", "peace_offers"} & set(data)
    state = GameState.from_dict(data)
    assert state.collapse is None and state.quiet_turns is None
    assert state.peace_offers is None
    assert state.to_dict() == data


def test_copy_does_not_share_the_dicts():
    state = world(settings=OFF)
    state.collapse = {A: 1, B: 0}
    state.peace_offers = {A: "peace"}
    other = state.copy()
    other.collapse[A] = 5
    other.peace_offers[B] = "surrender"
    assert state.collapse[A] == 1 and state.peace_offers == {A: "peace"}


@pytest.mark.parametrize("key, value", [
    ("collapse", {A: -1, B: 0}), ("collapse", {A: 1.5, B: 0}), ("collapse", {A: 1}),
    ("collapse", {A: 0, B: 0, "x": 0}), ("quiet_turns", -1), ("quiet_turns", 2.5),
    ("peace_offers", {"x": "peace"}), ("peace_offers", {A: "draw"}),
    ("peace_offers", {A: 1}),
])
def test_state_refusals(key, value):
    data = world(settings=OFF).to_dict()
    data[key] = value
    with pytest.raises(ValueError):
        GameState.from_dict(data)


# ---------------------------------------------------------------------------
# 18.3 endings
# ---------------------------------------------------------------------------

def regions(n):
    return SimpleNamespace(regions={f"r{i}": None for i in range(n)})


@pytest.mark.parametrize("n, share, limit", [
    (30, 0.1, 3), (10, 0.1, 1), (7, 0.1, 1), (1, 0.1, 1), (10, 0.3, 3), (30, 0.3, 9),
    (20, 0.15, 3),
])
def test_collapse_limit(n, share, limit):
    catalog = calm_catalog(collapse_region_share=share)
    assert collapse_limit(regions(n), catalog) == limit


def with_owners(a_regions):
    state = world(settings=OFF)
    ids = sorted(state.owners)
    state.owners = {rid: (A if i < a_regions else B) for i, rid in enumerate(ids)}
    return state


def test_clocks_rise_reset_and_stop_at_the_limit_exactly():
    catalog = calm_catalog(collapse_region_share=0.25)        # 8 regions: limit 2
    assert collapse_limit(MAP, catalog) == 2
    state = with_owners(2)
    assert clocks_after(state, MAP, catalog, {A: 1, B: 4}) == {A: 2, B: 0}
    state = with_owners(3)                                     # one over the limit
    assert clocks_after(state, MAP, catalog, {A: 2, B: 0}) == {A: 0, B: 0}
    state = with_owners(6)
    assert clocks_after(state, MAP, catalog, {B: 0, A: 0}) == {A: 0, B: 1}


def test_collapsed():
    catalog = calm_catalog(collapse_turns=3)
    assert endings.collapsed({A: 2, B: 0}, catalog) == ()
    assert endings.collapsed({A: 3, B: 1}, catalog) == (A,)
    assert endings.collapsed({B: 4, A: 3}, catalog) == (A, B)


@pytest.mark.parametrize("value, expected", [
    (None, None), ("", None), ("none", None), ("None", None), ("  NONE ", None),
    ("offer_peace", "offer_peace"), ("Offer peace", "offer_peace"),
    ("offer-peace", "offer_peace"), (" offer  -  surrender ", "offer_surrender"),
    ("ACCEPT", "accept"), ("accept", "accept"),
])
def test_normalize_peace(value, expected):
    assert endings.normalize_peace(value) == expected


@pytest.mark.parametrize("value", ["peace", "offer", "yes", 3, True, ["accept"], {}, 1.5])
def test_normalize_peace_refuses(value):
    with pytest.raises(ValueError):
        endings.normalize_peace(value)


def standing(**offers):
    state = world(settings=OFF)
    state.peace_offers = {A if k == "a" else B: v for k, v in offers.items()}
    return state


def test_agreement_cases():
    # nothing standing
    assert agreement(standing(), {A: "accept"}) is None
    assert agreement(standing(), {A: None, B: None}) is None
    # two offers of peace in one turn
    assert agreement(standing(), {A: "offer_peace", B: "offer_peace"}) == \
        Agreement("peace", None, None)
    # a peace and a surrender crossing: no agreement
    assert agreement(standing(), {A: "offer_peace", B: "offer_surrender"}) is None
    # a peace answered with peace, or accepted
    assert agreement(standing(b="peace"), {A: "offer_peace"}) == Agreement("peace", B, None)
    assert agreement(standing(a="peace"), {B: "accept"}) == Agreement("peace", A, None)
    assert agreement(standing(b="peace"), {A: "accept", B: None}) == \
        Agreement("peace", B, None)
    # a surrender answered with accept
    assert agreement(standing(b="surrender"), {A: "accept"}) == \
        Agreement("surrender", B, A)
    # a surrender answered with a surrender: two offers, no agreement
    assert agreement(standing(b="surrender"), {A: "offer_surrender"}) is None
    # a peace never takes a surrender
    assert agreement(standing(b="surrender"), {A: "offer_peace"}) is None
    # both surrenders accepted
    assert agreement(standing(a="surrender", b="surrender"),
                     {A: "accept", B: "accept"}) == Agreement("peace", None, None)
    # one of two surrenders accepted
    assert agreement(standing(a="surrender", b="surrender"), {A: "accept"}) == \
        Agreement("surrender", B, A)
    # a surrender and a peace standing, both accepted: the surrender is
    # judged first (18.3 rule 1), so the surrendering nation loses
    assert agreement(standing(a="peace", b="surrender"),
                     {A: "accept", B: "accept"}) == Agreement("surrender", B, A)
    assert agreement(standing(a="surrender", b="peace"),
                     {A: "accept", B: "accept"}) == Agreement("surrender", A, B)
    # a missed deadline with an offer standing
    assert agreement(standing(b="peace"), {A: None}) is None
    assert agreement(standing(b="peace"), {}) is None


def test_new_offers():
    assert endings.new_offers({B: "offer_surrender", A: "offer_peace"}) == \
        {A: "peace", B: "surrender"}
    assert list(endings.new_offers({B: "offer_peace", A: "offer_peace"})) == [A, B]
    assert endings.new_offers({A: "accept", B: None}) == {}


# ---------------------------------------------------------------------------
# 18.4 the peace key
# ---------------------------------------------------------------------------

def check(raw, settings=PEACE, turn=0, offers=None, nation=A, catalog=CALM):
    state = world(settings=settings, turn=turn)
    if settings.peace:
        state.quiet_turns = 0
        state.peace_offers = offers or {}
    return validate_orders(state, MAP, catalog, settings, nation, raw)


REJECT_OFF = "there is no peace in this game; the peace order was ignored"
REJECT_BAD = 'peace must be "none", "offer_peace", "offer_surrender" or "accept"; it was ignored'
REJECT_NO_OFFER = "there is no enemy offer to accept; the peace order was ignored"


@pytest.mark.parametrize("value", [None, "", "none", "None", " NONE "])
@pytest.mark.parametrize("settings", [OFF, PEACE])
def test_no_peace_is_never_rejected(value, settings):
    valid, rejected = check({"peace": value}, settings=settings)
    assert valid.peace is None and rejected == []
    valid, rejected = check({}, settings=settings)
    assert valid.peace is None and rejected == []


@pytest.mark.parametrize("value", ["offer_peace", "accept", "garbage", 5, ["x"]])
def test_peace_off_rejects_any_value(value):
    valid, rejected = check({"peace": value}, settings=OFF, turn=20)
    assert valid.peace is None
    assert rejected == [{"order": {"peace": value}, "reason": REJECT_OFF}]


@pytest.mark.parametrize("value", ["peace", "offer", 5, ["accept"], True, 1.5])
def test_peace_on_rejects_a_bad_value(value):
    valid, rejected = check({"peace": value}, turn=20)
    assert valid.peace is None
    assert rejected == [{"order": {"peace": value}, "reason": REJECT_BAD}]


def test_offer_peace_is_allowed_from_the_earliest_turn():
    valid, rejected = check({"peace": "offer_peace"}, turn=8)        # turn 9
    assert valid.peace is None
    assert rejected == [{"order": {"peace": "offer_peace"},
                         "reason": '"offer_peace" is allowed from turn 10; this is turn 9'}]
    valid, rejected = check({"peace": "offer_peace"}, turn=9)        # turn 10
    assert valid.peace == "offer_peace" and rejected == []
    valid, rejected = check({"peace": "Offer-Peace"}, turn=30)
    assert valid.peace == "offer_peace" and rejected == []


def test_the_earliest_turn_is_a_rule():
    valid, rejected = check({"peace": "offer_peace"}, turn=0,
                            catalog=calm_catalog(peace_earliest_turn=1))
    assert valid.peace == "offer_peace" and rejected == []


def test_offer_surrender_is_allowed_on_every_turn():
    valid, rejected = check({"peace": "offer_surrender"}, turn=0)
    assert valid.peace == "offer_surrender" and rejected == []


def test_accept_needs_an_enemy_offer():
    valid, rejected = check({"peace": "accept"})
    assert valid.peace is None
    assert rejected == [{"order": {"peace": "accept"}, "reason": REJECT_NO_OFFER}]
    # the nation's own standing offer is not one to accept
    valid, rejected = check({"peace": "accept"}, offers={A: "peace"})
    assert valid.peace is None and rejected[0]["reason"] == REJECT_NO_OFFER
    for kind in ("peace", "surrender"):
        valid, rejected = check({"peace": " Accept "}, offers={B: kind})
        assert valid.peace == "accept" and rejected == []


def test_a_rejected_peace_leaves_the_rest_of_the_orders_alone():
    state = world([U("u1", A, "r02")], settings=PEACE)
    state.quiet_turns, state.peace_offers = 0, {}
    raw = {"unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": "r03"}],
           "builds": [], "peace": "accept", "commentary": "hi"}
    valid, rejected = validate_orders(state, MAP, CALM, PEACE, A, raw)
    assert len(rejected) == 1 and list(valid.unit_orders) == ["u1"]
    assert valid.commentary == "hi"


def test_the_rejections_come_in_the_order_of_the_keys():
    state = world(settings=FREE)
    state.quiet_turns, state.peace_offers = 0, {}
    settings = replace(FREE, peace=True)
    raw = {"command": "nope", "peace": "accept", "message": 5}
    _, rejected = validate_orders(state, MAP, CALM, settings, A, raw)
    assert [list(r["order"])[0] for r in rejected] == ["command", "peace", "message"]


def test_a_generals_orders_still_reject_a_peace_key():
    from frontlines.orders import validate_general_orders
    from command_world import G
    state = world([U("u1", A, "r02", "g1")], generals={A: {"g1": G("Voss")}},
                  settings=FREE)
    _, rejected = validate_general_orders(
        state, MAP, CALM, FREE, A, "g1", {"unit_orders": [], "report": "", "peace": "accept"})
    assert rejected and "peace" in json.dumps(rejected)


def test_valid_orders_default():
    assert ValidOrders().peace is None


# ---------------------------------------------------------------------------
# 18.4 the schema
# ---------------------------------------------------------------------------

PEACE_PROPERTY = {"type": "string",
                  "enum": ["none", "offer_peace", "offer_surrender", "accept"],
                  "description": "See PEACE."}


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("command", [False, True])
@pytest.mark.parametrize("economy", [False, True])
def test_the_schema_with_and_without_peace(fog, command, economy):
    static = {"fog": fog, "economy": economy}
    if command:
        static["command"] = {}
    plain = schema_for(static)
    withpeace = schema_for({**static, "peace": {}})
    assert "peace" not in plain["properties"]
    keys = list(withpeace["properties"])
    assert withpeace["properties"]["peace"] == PEACE_PROPERTY
    anchor = "message" if fog else "commentary"
    assert keys.index("peace") + 1 == keys.index(anchor)
    assert list(withpeace["required"]) == keys
    without = {k: v for k, v in withpeace["properties"].items() if k != "peace"}
    assert without == plain["properties"] and list(without) == list(plain["properties"])
    assert [k for k in withpeace["required"] if k != "peace"] == list(plain["required"])
    assert json.dumps(plain) == json.dumps(schema_for(static))     # unchanged, not mutated


def test_the_schema_keeps_phase_6_when_peace_is_absent():
    assert schema_for({}) == orders_schema(False)
    assert schema_for({"command": {}, "adviser": {}})["properties"]["command"]
    assert schema_for({"role": "general"}) is not None
    assert "peace" not in schema_for({"role": "general", "peace": {}})["properties"]
    assert "peace" not in schema_for({"role": "adviser", "peace": {}})["properties"]
    assert "peace" not in ORDERS_JSON_SCHEMA["properties"]


def test_peace_comes_after_command_and_with_the_adviser_enum():
    schema = schema_for({"fog": True, "command": {}, "adviser": {}, "peace": {}})
    keys = list(schema["properties"])
    assert keys.index("command") + 1 == keys.index("peace") == keys.index("message") - 1
    assert "advise" in schema["properties"]["command"]["items"]["properties"]["action"]["enum"]


# ---------------------------------------------------------------------------
# 18.5 turn resolution
# ---------------------------------------------------------------------------

def play_state(settings, a_regions=None, turn=0, units=(), clocks=None, quiet=0,
               offers=None, catalog=CALM):
    state = world(units, settings=OFF, turn=turn)
    if a_regions is not None:
        ids = sorted(state.owners)
        state.owners = {rid: (A if rid in a_regions else B) for rid in ids}
    if settings.collapse:
        state.collapse = dict(clocks or {A: 0, B: 0})
    if settings.peace:
        state.quiet_turns = quiet
        state.peace_offers = dict(offers or {})
    return state


def run(state, settings, orders=None, catalog=CALM):
    valid = {nation: ValidOrders(peace=peace) for nation, peace in (orders or {}).items()}
    return resolve_turn(state, MAP, catalog, settings, valid)


def test_each_feature_off_gives_phase_6_turn_files():
    state = play_state(OFF)
    result = run(state, OFF)
    reference = resolve_turn(state, MAP, CALM, OFF, {})
    assert result.events == reference.events
    data = result.state.to_dict()
    assert not {"collapse", "quiet_turns", "peace_offers"} & set(data)
    assert result.state.outcome is None
    types = {event["type"] for event in result.events}
    assert not types & {"peace_offered", "peace_lapsed", "collapse_clock", "peace_agreed"}


def test_the_engine_checks_the_settings_against_the_state():
    with pytest.raises(ValueError):
        run(play_state(OFF), COLLAPSE)
    with pytest.raises(ValueError):
        run(play_state(COLLAPSE), OFF)
    with pytest.raises(ValueError):
        run(play_state(OFF), PEACE)
    with pytest.raises(ValueError):
        run(play_state(PEACE), OFF)
    state = play_state(PEACE)
    state.peace_offers = None
    with pytest.raises(ValueError):
        run(state, PEACE)
    state = play_state(PEACE)
    state.quiet_turns = None
    with pytest.raises(ValueError):
        run(state, PEACE)


@pytest.mark.parametrize("settings, turn, offers, value", [
    (OFF, 20, {}, "offer_peace"),                 # any value with peace off
    (PEACE, 20, {}, "accept"),                    # nothing to accept
    (PEACE, 20, {A: "peace"}, "accept"),          # only its own offer
    (PEACE, 5, {}, "offer_peace"),                # before the earliest turn
    (PEACE, 20, {}, "Offer Peace"),               # not normalized
    (PEACE, 20, {}, "nonsense"),
])
def test_the_engine_refuses_what_validation_would(settings, turn, offers, value):
    state = play_state(settings, turn=turn, offers=offers)
    with pytest.raises(ValueError):
        run(state, settings, {A: value})


def test_offers_are_recorded_and_lapse_in_step_0():
    state = play_state(PEACE, turn=11)
    first = run(state, PEACE, {A: "offer_peace", B: "offer_surrender"})
    assert first.state.peace_offers == {A: "peace", B: "surrender"}
    assert first.events[:2] == [
        {"type": "peace_offered", "nation": A, "kind": "peace"},
        {"type": "peace_offered", "nation": B, "kind": "surrender"}]
    assert list(first.events[0]) == ["type", "nation", "kind"]
    second = run(first.state, PEACE, {})
    assert second.state.peace_offers == {}
    assert second.events[:2] == [
        {"type": "peace_lapsed", "nation": A, "kind": "peace"},
        {"type": "peace_lapsed", "nation": B, "kind": "surrender"}]
    # lapses come before offers
    third = run(first.state, PEACE, {A: "offer_surrender"})
    kinds_in_order = [event["type"] for event in third.events[:3]]
    assert kinds_in_order == ["peace_lapsed", "peace_lapsed", "peace_offered"]
    assert third.state.peace_offers == {A: "surrender"}


def test_a_missed_deadline_with_an_offer_standing_lapses_it():
    state = play_state(PEACE, turn=11, offers={B: "peace"})
    result = resolve_turn(state, MAP, CALM, PEACE, {A: None})
    assert result.state.status == "running"
    assert kinds(result.events, "peace_lapsed") == [
        {"type": "peace_lapsed", "nation": B, "kind": "peace"}]


def test_peace_agreed_by_acceptance():
    state = play_state(PEACE, turn=11, offers={B: "peace"})
    result = run(state, PEACE, {A: "accept"})
    assert result.state.status == "finished"
    outcome = result.state.outcome
    assert list(outcome) == ["type", "winner", "by", "turn", "strength"]
    assert outcome["type"] == "peace" and outcome["winner"] is None
    assert outcome["by"] == B and outcome["turn"] == 12
    assert result.events == [{"type": "peace_agreed", "kind": "peace", "by": B},
                             {"type": "game_over", "outcome": outcome}]
    assert list(result.events[0]) == ["type", "kind", "by"]


def test_two_offers_of_peace_in_one_turn():
    result = run(play_state(PEACE, turn=11), PEACE, {A: "offer_peace", B: "offer_peace"})
    assert result.state.outcome["type"] == "peace"
    assert result.state.outcome["by"] is None
    assert result.events[0] == {"type": "peace_agreed", "kind": "peace", "by": None}


def test_a_peace_and_a_surrender_crossing_end_nothing():
    result = run(play_state(PEACE, turn=11), PEACE,
                 {A: "offer_peace", B: "offer_surrender"})
    assert result.state.status == "running"
    assert result.state.peace_offers == {A: "peace", B: "surrender"}


def test_a_surrender_accepted():
    state = play_state(PEACE, turn=3, offers={A: "surrender"})
    result = run(state, PEACE, {B: "accept"})
    outcome = result.state.outcome
    assert outcome["type"] == "surrender" and outcome["winner"] == B and outcome["by"] == A
    assert result.events[0] == {"type": "peace_agreed", "kind": "surrender", "by": A}


def test_a_surrender_answered_with_a_surrender_is_two_offers():
    state = play_state(PEACE, turn=3, offers={A: "surrender"})
    result = run(state, PEACE, {B: "offer_surrender"})
    assert result.state.status == "running"
    assert result.state.peace_offers == {B: "surrender"}
    assert [e["type"] for e in result.events[:2]] == ["peace_lapsed", "peace_offered"]


def test_both_surrenders_accepted_is_peace():
    state = play_state(PEACE, turn=3, offers={A: "surrender", B: "surrender"})
    result = run(state, PEACE, {A: "accept", B: "accept"})
    assert result.state.outcome["type"] == "peace"
    assert result.state.outcome["winner"] is None and result.state.outcome["by"] is None


def test_an_agreement_turn_changes_only_turn_date_status_outcome_and_offers():
    settings = replace(PAID, collapse=True, peace=True)
    units = [U("u1", A, "r03", move="r04"), U("u2", B, "r04"), U("u3", A, "r01")]
    state = world(units, points=(20, 13), settings=settings, turn=11)
    state.collapse = {A: 2, B: 1}
    state.quiet_turns = 9
    state.peace_offers = {B: "peace"}
    state.build_queue = []
    before = copy.deepcopy(state.to_dict())
    orders = {A: ValidOrders(peace="accept",
                             builds=[("infantry", "r01")], commentary="ignored"),
              B: ValidOrders()}
    result = resolve_turn(state, MAP, calm_catalog(), settings, orders)
    assert state.to_dict() == before                      # the input is untouched
    after = result.state.to_dict()
    assert after["turn"] == 12 and after["date"] == "1918-02"
    assert after["status"] == "finished" and after["outcome"]["type"] == "peace"
    assert after["peace_offers"] == {}
    for key in before:
        if key in ("turn", "date", "status", "outcome", "peace_offers"):
            continue
        assert after[key] == before[key], key
    assert after["collapse"] == {A: 2, B: 1} and after["quiet_turns"] == 9
    assert [e["type"] for e in result.events] == ["peace_agreed", "game_over"]


def test_an_offer_on_the_final_turn_is_recorded_and_kept():
    state = play_state(PEACE, turn=59)
    result = run(state, PEACE, {A: "offer_peace"}, catalog=CALM)
    assert result.state.outcome["type"] == "era_end"
    assert result.state.peace_offers == {A: "peace"}
    assert result.events[0]["type"] == "peace_offered"
    assert result.events[-1]["type"] == "game_over"


def test_quiet_turns_count_turns_without_a_capture():
    quiet = run(play_state(PEACE, quiet=4), PEACE)
    assert quiet.state.quiet_turns == 5
    units = [U("u1", A, "r03", move="r04")]
    state = play_state(PEACE, units=units, quiet=4)
    result = run(state, PEACE)
    assert kinds(result.events, "capture")
    assert result.state.quiet_turns == 0


COLLAPSE_CATALOG = calm_catalog(collapse_region_share=0.125, collapse_turns=3)   # limit 1


def a_holds_one():
    return {"r01"}


def test_a_clock_runs_resets_and_is_written_as_an_event():
    c = COLLAPSE_CATALOG
    state = play_state(COLLAPSE, a_regions=a_holds_one())
    result = run(state, COLLAPSE, catalog=c)
    assert result.state.collapse == {A: 1, B: 0}
    assert kinds(result.events, "collapse_clock") == [
        {"type": "collapse_clock", "nation": A, "regions": 1, "turns": 1}]
    assert list(kinds(result.events, "collapse_clock")[0]) == [
        "type", "nation", "regions", "turns"]
    # recovered: a reset writes turns 0 once, then nothing
    state = play_state(COLLAPSE, a_regions={"r01", "r02", "r03"}, clocks={A: 2, B: 0})
    result = run(state, COLLAPSE, catalog=c)
    assert result.state.collapse == {A: 0, B: 0}
    assert kinds(result.events, "collapse_clock") == [
        {"type": "collapse_clock", "nation": A, "regions": 3, "turns": 0}]
    again = run(result.state, COLLAPSE, catalog=c)
    assert kinds(again.events, "collapse_clock") == []


def test_a_collapse_ends_the_game():
    state = play_state(COLLAPSE, a_regions=a_holds_one(), clocks={A: 2, B: 0})
    result = run(state, COLLAPSE, catalog=COLLAPSE_CATALOG)
    outcome = result.state.outcome
    assert list(outcome) == ["type", "winner", "by", "turn", "strength"]
    assert (outcome["type"], outcome["winner"], outcome["by"], outcome["turn"]) == \
        ("collapse", B, A, 1)
    assert outcome["strength"][A]["regions"] == 1
    assert result.state.status == "finished"
    assert [e["type"] for e in result.events][-2:] == ["collapse_clock", "game_over"]
    assert result.events[-1]["outcome"] == outcome


def test_both_nations_collapsing_is_a_draw():
    catalog = calm_catalog(collapse_region_share=0.5, collapse_turns=1)      # limit 4
    state = play_state(COLLAPSE, a_regions={"r01", "r02", "r03", "r08"})
    result = run(state, COLLAPSE, catalog=catalog)
    outcome = result.state.outcome
    assert outcome["type"] == "mutual_collapse"
    assert outcome["winner"] is None and outcome["by"] is None


def test_collapse_wins_over_era_end_on_the_last_turn():
    state = play_state(COLLAPSE, a_regions=a_holds_one(), clocks={A: 2, B: 0}, turn=59)
    result = run(state, COLLAPSE, catalog=COLLAPSE_CATALOG)
    assert result.state.outcome["type"] == "collapse"


def test_a_capital_captured_on_the_turn_a_clock_reaches_three_is_a_capital_capture():
    state = play_state(COLLAPSE, a_regions={"r01"}, clocks={A: 2, B: 0},
                       units=[U("u1", B, "r02", move="r01"),
                              U("u2", B, "r02"), U("u3", B, "r02")])
    state.owners["r02"] = B
    catalog = calm_catalog(collapse_region_share=0.125, collapse_turns=3,
                           battle_rounds=4)
    result = run(state, COLLAPSE, catalog=catalog)
    assert kinds(result.events, "capture")
    assert result.state.outcome["type"] == "capital_capture"
    assert result.state.outcome["winner"] == B
    assert "by" not in result.state.outcome
    assert result.state.collapse[A] == 3                  # the clock still ran


def test_the_older_outcomes_are_unchanged():
    result = run(play_state(OFF, turn=59), OFF)
    assert list(result.state.outcome) == ["type", "winner", "turn", "strength"]


def test_the_event_order_with_both_on():
    state = play_state(BOTH, a_regions=a_holds_one(), clocks={A: 0, B: 0}, turn=11,
                       offers={B: "peace"})
    result = run(state, BOTH, {A: "offer_surrender"}, catalog=COLLAPSE_CATALOG)
    types = [event["type"] for event in result.events]
    assert types[0] == "peace_lapsed" and types[1] == "peace_offered"
    assert types[-1] == "collapse_clock"


def test_a_generated_map_keeps_the_clocks_and_counts_in_step():
    # A full scripted game through the runner is checked in the report; here
    # a started game plays turn by turn with the clocks and counts in step.
    from frontlines.mapgen import generate_map
    game_map = generate_map(3)
    state = initial_state(game_map, FULL, BOTH)
    for _ in range(3):
        result = resolve_turn(state, game_map, FULL, BOTH, {})
        state = result.state
        assert state.quiet_turns is not None and set(state.collapse) == set(state.nations)
        assert GameState.from_dict(json.loads(json.dumps(state.to_dict()))).to_dict() \
            == state.to_dict()
