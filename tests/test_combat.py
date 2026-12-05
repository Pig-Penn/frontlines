"""Tests for frontlines/engine/combat.py (docs/contracts.md section 5.2)."""

import random

import pytest

from frontlines.engine.combat import BattleResult, _apply_damage, resolve_battle
from frontlines.model import Catalog, Region, Unit, UnitOrder, load_default_catalog

A, B = "ardenia", "valmark"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


DEFAULT_CATALOG = load_default_catalog()


def unit(uid, nation, unit_type, strength=None, catalog=None):
    catalog = catalog or DEFAULT_CATALOG
    if strength is None:
        strength = float(catalog.units[unit_type].max_strength)
    return Unit(uid, nation, unit_type, "r01", float(strength), UnitOrder("hold"))


def region(terrain="plains"):
    return Region("r09", "Test", terrain, [], {"production": 1}, 6, B, False)


def one_decimal(value):
    return round(value, 1) == value


def hit(start, damage):
    """A lone unit's strength after taking ``damage`` (rounded, capped)."""
    return round(start - min(round(damage, 1), start), 1)


# ---------------------------------------------------------------------------
# Power formulas
# ---------------------------------------------------------------------------

def test_assault_first_round_uses_terrain_flank_and_defense_mult():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    tank = unit("u1", A, "tank")                       # attack 8, forest mult 0.7
    infantry = unit("u2", B, "infantry", 5.0)          # defense 5, frac 0.5
    result = resolve_battle([tank], [infantry], region("forest"), catalog,
                            random.Random(1), "assault", 2)
    scale = catalog.rules["damage_scale"]
    attacker_power = 8 * 1.0 * 0.7 * (1 + catalog.rules["flank_bonus"] * 1)
    defender_power = 5 * 0.5 * 1.25
    assert infantry.strength == hit(5.0, attacker_power * scale)
    assert tank.strength == hit(12.0, defender_power * scale)
    assert result.rounds == 1
    assert result.kind == "assault"


def test_assault_default_terrain_attack_is_one():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    infantry_a = unit("u1", A, "infantry")             # no terrain_attack entries
    infantry_b = unit("u2", B, "infantry")
    resolve_battle([infantry_a], [infantry_b], region("hills"), catalog,
                   random.Random(1), "assault", 1)
    scale = catalog.rules["damage_scale"]
    assert infantry_b.strength == hit(10.0, 3 * scale)
    assert infantry_a.strength == hit(10.0, 5 * 1.4 * scale)


def test_clash_uses_attack_on_both_sides_and_ignores_terrain():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    tank = unit("u1", A, "tank")
    infantry = unit("u2", B, "infantry", 5.0)
    result = resolve_battle([tank], [infantry], region("mountains"), catalog,
                            random.Random(1), "clash", 1)
    scale = catalog.rules["damage_scale"]
    assert infantry.strength == hit(5.0, 8 * scale)
    assert tank.strength == hit(12.0, 3 * 0.5 * scale)
    assert result.kind == "clash"


def test_random_factors_attacker_first_then_defender_each_round():
    catalog = catalog_with(battle_rounds=1, break_threshold=0.0)
    spread = catalog.rules["random_spread"]
    scale = catalog.rules["damage_scale"]
    a = unit("u1", A, "infantry")
    b = unit("u2", B, "infantry")
    resolve_battle([a], [b], region(), catalog, random.Random(77), "assault", 1)
    twin = random.Random(77)
    attacker_factor = twin.uniform(1 - spread, 1 + spread)
    defender_factor = twin.uniform(1 - spread, 1 + spread)
    assert b.strength == hit(10.0, 3 * scale * attacker_factor)
    assert a.strength == hit(10.0, 5 * scale * defender_factor)


def test_power_is_computed_from_strengths_at_round_start():
    # Two rounds; the second round's damage uses the strengths left after the
    # first, for both sides, with two fresh draws.
    catalog = catalog_with(battle_rounds=2, break_threshold=0.0)
    spread = catalog.rules["random_spread"]
    scale = catalog.rules["damage_scale"]
    a = unit("u1", A, "infantry")
    b = unit("u2", B, "infantry")
    resolve_battle([a], [b], region(), catalog, random.Random(5), "assault", 1)
    twin = random.Random(5)
    sa, sb = 10.0, 10.0
    for _ in range(2):
        fa = twin.uniform(1 - spread, 1 + spread)
        fd = twin.uniform(1 - spread, 1 + spread)
        hit_b = 3 * (sa / 10) * scale * fa
        hit_a = 5 * (sb / 10) * scale * fd
        sb = hit(sb, hit_b)
        sa = hit(sa, hit_a)
    assert (a.strength, b.strength) == (sa, sb)


# ---------------------------------------------------------------------------
# Damage split
# ---------------------------------------------------------------------------

def test_damage_split_evenly_with_spill_over_in_id_order():
    units = [unit("u1", B, "infantry", 10.0), unit("u2", B, "infantry", 1.0),
             unit("u3", B, "infantry", 10.0)]
    _apply_damage(units, 6.0)                     # 2 each; u2 spills 1 onto u3
    assert [u.strength for u in units] == [8.0, 0.0, 7.0]


def test_damage_left_after_last_unit_goes_round_to_survivors():
    units = [unit("u1", B, "infantry", 10.0), unit("u2", B, "infantry", 1.0)]
    _apply_damage(units, 4.0)                     # 2 each; u2 spills 1, back to u1
    assert [u.strength for u in units] == [7.0, 0.0]


def test_damage_beyond_total_strength_destroys_everyone():
    units = [unit("u1", B, "infantry", 1.0), unit("u2", B, "infantry", 2.5)]
    _apply_damage(units, 50.0)
    assert [u.strength for u in units] == [0.0, 0.0]


def test_damage_skips_dead_units_and_rounds():
    units = [unit("u1", B, "infantry", 0.0), unit("u2", B, "infantry", 5.0),
             unit("u3", B, "infantry", 5.0)]
    _apply_damage(units, 1.234)
    assert units[0].strength == 0.0
    assert [units[1].strength, units[2].strength] == [4.4, 4.4]   # 1.2 = 12 tenths
    assert all(one_decimal(u.strength) for u in units)


def test_small_damage_on_a_big_stack_is_not_lost_to_rounding():
    units = [unit(f"u{i}", B, "infantry") for i in range(1, 11)]
    _apply_damage(units, 0.45)                    # rounds to 0.5 = 5 tenths
    assert round(100.0 - sum(u.strength for u in units), 1) == 0.5
    # No whole share; the 5 leftover tenths go one each to u1..u5.
    assert [u.strength for u in units] == [9.9] * 5 + [10.0] * 5


def test_leftover_tenths_then_spill_over():
    units = [unit("u1", B, "infantry", 0.1), unit("u2", B, "infantry", 10.0),
             unit("u3", B, "infantry", 10.0)]
    _apply_damage(units, 1.0)    # 10 tenths: shares 4, 3, 3; u1 absorbs 1, spills 3
    assert [u.strength for u in units] == [0.0, 9.4, 9.7]


def test_damage_is_rounded_and_capped():
    units = [unit("u1", B, "infantry", 2.0)]
    _apply_damage(units, 0.04)                    # rounds to 0.0: nothing
    assert units[0].strength == 2.0
    _apply_damage(units, 0.96)                    # rounds to 1.0
    assert units[0].strength == 1.0
    _apply_damage(units, 99.0)                    # capped at the side's total
    assert units[0].strength == 0.0


def test_total_loss_equals_rounded_capped_damage():
    rng = random.Random(11)
    for _ in range(3000):
        units = [unit(f"u{i}", B, "infantry", round(rng.uniform(0.0, 10.0), 1))
                 for i in range(1, rng.randint(1, 12) + 1)]
        before_tenths = round(sum(u.strength for u in units) * 10)
        damage = rng.choice([rng.uniform(0, 3), rng.uniform(0, 30), rng.uniform(0, 0.2)])
        living_before = [u.strength > 0 for u in units]
        _apply_damage(units, damage)
        after_tenths = round(sum(u.strength for u in units) * 10)
        expected = min(round(round(damage, 1) * 10), before_tenths) if any(living_before) else 0
        assert before_tenths - after_tenths == expected
        for u, was_alive in zip(units, living_before):
            assert one_decimal(u.strength) and u.strength >= 0
            if not was_alive:
                assert u.strength == 0.0


def test_battle_sorts_units_numerically_before_splitting():
    # u9 sorts before u10. u9 has 0.5 left, so its spill-over lands on u10.
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0,
                           damage_scale=2 / 3)
    attacker = unit("u1", A, "infantry")           # power 3 -> damage 2.0
    u10 = unit("u10", B, "infantry", 10.0)
    u9 = unit("u9", B, "infantry", 0.5)
    result = resolve_battle([attacker], [u10, u9], region(), catalog,
                            random.Random(1), "assault", 1)
    assert u9.strength == 0.0
    assert u10.strength == 8.5
    assert result.destroyed[B] == ["u9"]


# ---------------------------------------------------------------------------
# Breaking and winning
# ---------------------------------------------------------------------------

def test_defender_breaks_attacker_wins_and_battle_stops():
    catalog = catalog_with(random_spread=0.0)
    tanks = [unit(f"u{i}", A, "tank") for i in (1, 2, 3)]
    infantry = unit("u9", B, "infantry")
    result = resolve_battle(tanks, [infantry], region(), catalog,
                            random.Random(1), "assault", 1)
    # 24 * 0.35 = 8.4 damage: 10 -> 1.6, at or below half. One round.
    assert result.rounds == 1
    assert result.attacker_won is True
    assert result.defender_won is False
    assert infantry.strength == 1.6
    assert result.destroyed == {A: [], B: []}


def test_attacker_breaks_defender_holds():
    catalog = catalog_with(random_spread=0.0)
    tank = unit("u1", A, "tank")
    defenders = [unit(f"u{i}", B, "infantry") for i in (5, 6, 7)]
    result = resolve_battle([tank], defenders, region("urban"), catalog,
                            random.Random(1), "assault", 1)
    # 3 * 5 * 1.5 * 0.35 = 7.875: 12 -> 4.1, at or below 6.
    assert result.rounds == 1
    assert result.attacker_won is False
    assert result.defender_won is False
    assert tank.strength == 4.1


def test_break_at_exactly_threshold():
    # 10 - 5.0 = 5.0 is exactly half: that counts as broken.
    catalog = catalog_with(random_spread=0.0, damage_scale=1.0)
    attacker = unit("u1", A, "infantry")
    defender = unit("u2", B, "infantry")           # defense 5 on plains -> 5.0 damage
    result = resolve_battle([attacker], [defender], region(), catalog,
                            random.Random(1), "assault", 1)
    assert attacker.strength == 5.0
    assert result.rounds == 1
    assert result.attacker_won is False


def test_both_break_in_same_round_nobody_wins():
    catalog = catalog_with(random_spread=0.0, break_threshold=0.99)
    a = unit("u1", A, "infantry")
    b = unit("u2", B, "infantry")
    result = resolve_battle([a], [b], region(), catalog, random.Random(1), "clash", 1)
    assert result.rounds == 1
    assert (result.attacker_won, result.defender_won) == (False, False)


def test_no_break_after_all_rounds_is_draw_or_hold():
    catalog = catalog_with(random_spread=0.0, break_threshold=0.0, battle_rounds=3)
    a, b = unit("u1", A, "infantry"), unit("u2", B, "infantry")
    clash = resolve_battle([a], [b], region(), catalog, random.Random(1), "clash", 1)
    assert clash.rounds == 3
    assert (clash.attacker_won, clash.defender_won) == (False, False)
    a, b = unit("u1", A, "infantry"), unit("u2", B, "infantry")
    assault = resolve_battle([a], [b], region(), catalog, random.Random(1), "assault", 1)
    assert assault.rounds == 3
    assert assault.attacker_won is False and assault.defender_won is False


def test_clash_defender_side_can_win():
    catalog = catalog_with(random_spread=0.0)
    weak = unit("u1", A, "infantry", 2.0)
    strong = unit("u2", B, "tank")
    result = resolve_battle([weak], [strong], region(), catalog,
                            random.Random(1), "clash", 1)
    assert result.defender_won is True
    assert result.attacker_won is False


def test_assault_never_reports_defender_won():
    catalog = catalog_with(random_spread=0.0)
    weak = unit("u1", A, "infantry", 2.0)
    strong = unit("u2", B, "tank")
    result = resolve_battle([weak], [strong], region(), catalog,
                            random.Random(1), "assault", 1)
    assert result.defender_won is False
    assert result.attacker_won is False


def test_side_with_no_units_breaks_at_once():
    catalog = catalog_with()
    a = unit("u1", A, "infantry")
    rng = random.Random(3)
    state_before = rng.getstate()
    result = resolve_battle([a], [], region(), catalog, rng, "assault", 1)
    assert result.rounds == 0
    assert result.attacker_won is True
    assert rng.getstate() == state_before
    assert a.strength == 10.0


def test_losses_and_destroyed_are_reported_per_nation():
    catalog = catalog_with(random_spread=0.0)
    tanks = [unit("u1", A, "tank"), unit("u2", A, "tank")]
    weak = [unit("u3", B, "infantry", 1.0), unit("u4", B, "infantry", 9.0)]
    result = resolve_battle(tanks, weak, region(), catalog, random.Random(1), "assault", 1)
    lost_b = round(10.0 - sum(u.strength for u in weak), 1)
    lost_a = round(24.0 - sum(u.strength for u in tanks), 1)
    assert result.strength_lost == {A: lost_a, B: lost_b}
    assert result.destroyed[A] == []
    assert result.destroyed[B] == [u.id for u in weak if u.strength == 0]
    assert "u3" in result.destroyed[B]


def test_random_battles_keep_one_decimal_and_consistent_results():
    catalog = load_default_catalog()
    threshold = catalog.rules["break_threshold"]
    for seed in range(300):
        rng = random.Random(seed)
        types = sorted(catalog.units)

        def side(nation, offset):
            group = [unit(f"u{offset + i}", nation, rng.choice(types), None, catalog)
                     for i in range(rng.randint(1, 4))]
            for u in group:
                u.strength = round(rng.uniform(0.1, catalog.units[u.type].max_strength), 1)
            return group

        attackers, defenders = side(A, 1), side(B, 20)
        start = {u.id: u.strength for u in attackers + defenders}
        kind = rng.choice(["assault", "clash"])
        origins = rng.randint(1, 3) if kind == "assault" else 1
        result = resolve_battle(attackers, defenders, region(rng.choice(sorted(catalog.terrain))),
                                catalog, random.Random(seed), kind, origins)
        assert isinstance(result, BattleResult)
        for u in attackers + defenders:
            assert one_decimal(u.strength)
            assert 0 <= u.strength <= start[u.id]
        assert 1 <= result.rounds <= catalog.rules["battle_rounds"]
        assert not (result.attacker_won and result.defender_won)
        if kind == "assault":
            assert result.defender_won is False

        def broken(group):
            total = sum(u.strength for u in group)
            return total <= threshold * sum(start[u.id] for u in group) + 1e-9

        assert result.attacker_won == (broken(defenders) and not broken(attackers))
        if kind == "clash":
            assert result.defender_won == (broken(attackers) and not broken(defenders))
        if result.rounds < catalog.rules["battle_rounds"]:
            assert broken(attackers) or broken(defenders)
        for nation, group in ((A, attackers), (B, defenders)):
            assert result.destroyed[nation] == [u.id for u in group if u.strength == 0]
            assert result.strength_lost[nation] == round(
                sum(start[u.id] - u.strength for u in group), 1)


def test_same_inputs_same_result():
    catalog = load_default_catalog()

    def fight():
        attackers = [unit("u1", A, "tank"), unit("u2", A, "infantry", 7.3)]
        defenders = [unit("u5", B, "infantry"), unit("u6", B, "artillery", 4.4)]
        result = resolve_battle(attackers, defenders, region("hills"), catalog,
                                random.Random(99), "assault", 2)
        return result, [u.strength for u in attackers + defenders]

    assert fight() == fight()


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        resolve_battle([unit("u1", A, "infantry")], [unit("u2", B, "infantry")],
                       region(), load_default_catalog(), random.Random(1), "skirmish", 1)


# ---------------------------------------------------------------------------
# Forts (contracts 10.6 step 3)
# ---------------------------------------------------------------------------

def test_fort_multiplies_assault_defence_after_terrain():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    scale = catalog.rules["damage_scale"]
    attacker = unit("u1", A, "infantry")
    defender = unit("u2", B, "infantry", 5.0)
    resolve_battle([attacker], [defender], region("forest"), catalog,
                   random.Random(1), "assault", 1, fort_mult=1.44)
    # Defence 5 at half strength, forest 1.25, then the level-2 fort.
    assert attacker.strength == hit(10.0, 5 * 0.5 * 1.25 * 1.44 * scale)
    assert defender.strength == hit(5.0, 3 * scale)          # attack is unchanged


def test_no_fort_gives_the_same_battle_as_before_forts():
    catalog = catalog_with(battle_rounds=4)
    plain = [unit("u1", A, "infantry"), unit("u2", B, "infantry")]
    forted = [unit("u1", A, "infantry"), unit("u2", B, "infantry")]
    first = resolve_battle([plain[0]], [plain[1]], region("hills"), catalog,
                           random.Random(5), "assault", 1)
    second = resolve_battle([forted[0]], [forted[1]], region("hills"), catalog,
                            random.Random(5), "assault", 1, fort_mult=1.0)
    assert first == second
    assert [u.strength for u in plain] == [u.strength for u in forted]


def test_fort_makes_the_defence_stronger():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    bare = unit("u1", A, "infantry")
    walled = unit("u1", A, "infantry")
    resolve_battle([bare], [unit("u2", B, "infantry")], region(), catalog,
                   random.Random(1), "assault", 1)
    resolve_battle([walled], [unit("u2", B, "infantry")], region(), catalog,
                   random.Random(1), "assault", 1, fort_mult=1.2 ** 2)
    scale = catalog.rules["damage_scale"]
    assert bare.strength == hit(10.0, 5 * scale)
    assert walled.strength == hit(10.0, 5 * 1.2 ** 2 * scale)
    assert walled.strength < bare.strength


def test_clash_ignores_forts():
    catalog = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)
    plain = [unit("u1", A, "tank"), unit("u2", B, "infantry", 5.0)]
    forted = [unit("u1", A, "tank"), unit("u2", B, "infantry", 5.0)]
    first = resolve_battle([plain[0]], [plain[1]], region(), catalog,
                           random.Random(1), "clash", 1)
    second = resolve_battle([forted[0]], [forted[1]], region(), catalog,
                            random.Random(1), "clash", 1, fort_mult=1.44)
    assert first == second
    assert [u.strength for u in plain] == [u.strength for u in forted]
