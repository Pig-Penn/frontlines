"""Turn resolution (docs/contracts.md section 5, steps 1 to 7, 6.6 and 7.3).

``resolve_turn`` takes the state after N turns and each nation's validated
orders, and returns the state after N+1 turns with the ordered list of events
that produced it. The input state is never modified.

Choices made where section 5 is silent:

- ``order_set`` is emitted for every unit order a nation submitted and had
  accepted, including one that restates the order the unit already has.
- Orders are expected to come from ``orders.validate_orders`` run against this
  same state. Orders that do not fit it (an unknown unit, another nation's
  unit, a build the nation cannot pay for) raise ``ValueError``: that is a bug
  in the caller, never something a leader can cause.
- Production walks the queue in queue order. An item whose city is full waits;
  a later item for another city is still built.
- The era ends when the new turn number reaches ``max_turns`` (``>=``, so a
  run whose limit was lowered still ends).
- Recon (phase 2): each nation's accepted missions are paid at the end of its
  part of step 1, so a nation's events in step 1 run ``order_set``,
  ``build_started``, then one ``recon`` per mission in the order given, before
  the next nation's. The engine only takes the points and records the event;
  what a mission reveals is worked out by ``fog.update_beliefs`` from these
  events. Recon given in a game with fog off, beyond ``recon_per_turn``, to an
  unknown region or unpaid for raises ``ValueError`` (validation never
  accepts such orders).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from frontlines.engine.movement import run_movement_phase
from frontlines.model import (
    BuildItem,
    Catalog,
    GameMap,
    GameState,
    Settings,
    UnitOrder,
    add_months,
    rng_for,
    unit_sort_key,
)
from frontlines.orders import ValidOrders


@dataclass
class TurnResult:
    state: GameState
    events: list[dict]


def resolve_turn(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings,
                 orders: dict[str, ValidOrders | None]) -> TurnResult:
    """Play one turn. ``orders`` maps nation id to its validated orders, or to
    ``None`` (or nothing) for a nation that missed its deadline: its units
    carry on with their standing orders and it builds nothing."""
    if state.status != "running":
        raise ValueError(
            f"the game is {state.status} (turn {state.turn}); there is no turn to resolve")
    for nation_id in sorted(orders):
        if nation_id not in state.nations:
            raise ValueError(f"orders given for unknown nation '{nation_id}'")

    new = state.copy()
    events: list[dict] = []

    _apply_orders(new, game_map, catalog, settings, orders, events)   # step 1
    movement_events, fought = run_movement_phase(                     # step 2
        new, game_map, catalog, rng_for(settings.seed, state.turn + 1, "movement"))
    events.extend(movement_events)
    _recover(new, catalog, fought)                                    # step 3
    _produce(new, game_map, catalog, events)                          # step 4
    _collect_income(new, game_map, events)                            # step 5
    new_turn = state.turn + 1
    _check_victory(new, game_map, settings, new_turn, events)         # step 6
    new.turn = new_turn                                               # step 7
    new.date = add_months(state.date, settings.months_per_turn)
    return TurnResult(state=new, events=events)


# ---------------------------------------------------------------------------
# Step 1: apply orders
# ---------------------------------------------------------------------------

def _apply_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                  settings: Settings, orders: dict[str, ValidOrders | None],
                  events: list[dict]) -> None:
    for nation_id in sorted(state.nations):
        valid = orders.get(nation_id)
        if valid is None:
            continue

        # Standing orders: one order_set per distinct order, units sorted by
        # id, events ordered by their first unit id.
        groups: dict[tuple[str, str | None], list[str]] = {}
        for unit_id in sorted(valid.unit_orders, key=unit_sort_key):
            order = valid.unit_orders[unit_id]
            unit = state.units.get(unit_id)
            if unit is None or unit.nation != nation_id:
                raise ValueError(
                    f"orders for '{nation_id}' name unit '{unit_id}', "
                    f"which is not one of its units in this state")
            if order.type == "move":
                if not order.target:
                    raise ValueError(f"move order for '{unit_id}' has no target")
                new_order = UnitOrder("move", order.target)
            elif order.type == "hold":
                new_order = UnitOrder("hold")
            else:
                raise ValueError(f"unknown order type {order.type!r} for '{unit_id}'")
            unit.order = new_order
            groups.setdefault((new_order.type, new_order.target), []).append(unit_id)
        for (order_type, target), unit_ids in sorted(
                groups.items(), key=lambda group: unit_sort_key(group[1][0])):
            events.append({
                "type": "order_set", "nation": nation_id, "units": unit_ids,
                "order": UnitOrder(order_type, target).to_dict(),
            })

        # Builds: paid in full now, one queue item and one event per unit.
        nation = state.nations[nation_id]
        for unit_type, region_id in valid.builds:
            if unit_type not in catalog.units:
                raise ValueError(f"build of unknown unit type '{unit_type}'")
            cost = catalog.units[unit_type].cost
            if cost > nation.production_points:
                raise ValueError(
                    f"'{nation_id}' cannot pay {cost} for {unit_type}: "
                    f"it has {nation.production_points} production points")
            nation.production_points -= cost
            state.build_queue.append(BuildItem(
                nation=nation_id, unit_type=unit_type, region=region_id,
                turns_left=catalog.units[unit_type].build_turns))
            events.append({"type": "build_started", "nation": nation_id,
                           "unit_type": unit_type, "region": region_id, "cost": cost})

        # Recon (phase 2): paid after the builds, one event per mission.
        _pay_recon(state, game_map, catalog, settings, nation_id, valid.recon, events)


def _pay_recon(state: GameState, game_map: GameMap, catalog: Catalog, settings: Settings,
               nation_id: str, targets: list[str], events: list[dict]) -> None:
    if not targets:
        return
    if not settings.fog:
        raise ValueError(f"'{nation_id}' ordered recon in a game without fog of war")
    limit = int(catalog.rule("recon_per_turn"))
    if len(targets) > limit:
        raise ValueError(
            f"'{nation_id}' ordered {len(targets)} recon missions; the limit is {limit}")
    cost = int(catalog.rule("recon_cost"))
    nation = state.nations[nation_id]
    for region_id in targets:
        if region_id not in game_map.regions:
            raise ValueError(f"recon of unknown region '{region_id}'")
        if cost > nation.production_points:
            raise ValueError(
                f"'{nation_id}' cannot pay {cost} for recon: "
                f"it has {nation.production_points} production points")
        nation.production_points -= cost
        events.append({"type": "recon", "nation": nation_id, "region": region_id,
                       "cost": cost})


# ---------------------------------------------------------------------------
# Step 3: recovery
# ---------------------------------------------------------------------------

def _recover(state: GameState, catalog: Catalog, fought: set[str]) -> None:
    gain = catalog.rules["recovery_per_turn"]
    for unit_id in sorted(state.units, key=unit_sort_key):
        unit = state.units[unit_id]
        if unit_id in fought or state.owners.get(unit.region) != unit.nation:
            continue
        most = catalog.units[unit.type].max_strength
        if unit.strength < most:
            unit.strength = round(min(float(most), unit.strength + gain), 1)


# ---------------------------------------------------------------------------
# Step 4: production
# ---------------------------------------------------------------------------

def _produce(state: GameState, game_map: GameMap, catalog: Catalog,
             events: list[dict]) -> None:
    present: dict[tuple[str, str], int] = {}
    for unit in state.units.values():
        key = (unit.region, unit.nation)
        present[key] = present.get(key, 0) + 1

    waiting: list[BuildItem] = []
    for item in state.build_queue:
        if state.owners.get(item.region) != item.nation:
            events.append({"type": "build_lost", "nation": item.nation,
                           "unit_type": item.unit_type, "region": item.region})
            continue
        item.turns_left = max(0, item.turns_left - 1)
        if item.turns_left > 0:
            waiting.append(item)
            continue
        key = (item.region, item.nation)
        if present.get(key, 0) >= game_map.regions[item.region].capacity:
            events.append({"type": "build_delayed", "nation": item.nation,
                           "unit_type": item.unit_type, "region": item.region,
                           "reason": "capacity"})
            waiting.append(item)
            continue
        unit = state.new_unit(item.nation, item.unit_type, item.region, catalog)
        present[key] = present.get(key, 0) + 1
        events.append({"type": "unit_built", "unit": unit.id, "nation": unit.nation,
                       "unit_type": unit.type, "region": unit.region})
    state.build_queue = waiting


# ---------------------------------------------------------------------------
# Step 5: income
# ---------------------------------------------------------------------------

def _collect_income(state: GameState, game_map: GameMap, events: list[dict]) -> None:
    for nation_id in sorted(state.nations):
        amount = sum(
            game_map.regions[region_id].resources.get("production", 0)
            for region_id in sorted(state.owners)
            if state.owners[region_id] == nation_id and region_id in game_map.regions)
        nation = state.nations[nation_id]
        nation.production_points += amount
        nation.income = amount
        events.append({"type": "income", "nation": nation_id, "amount": amount})


# ---------------------------------------------------------------------------
# Step 6: victory
# ---------------------------------------------------------------------------

def strength_summary(state: GameState) -> dict:
    """The ``strength`` comparison stored in an outcome: per nation, its unit
    count, total strength, regions held and production points."""
    summary = {}
    for nation_id in sorted(state.nations):
        units = state.units_of(nation_id)
        summary[nation_id] = {
            "units": len(units),
            "total_strength": round(sum((unit.strength for unit in units), 0.0), 1),
            "regions": sum(1 for owner in state.owners.values() if owner == nation_id),
            "production_points": state.nations[nation_id].production_points,
        }
    return summary


def _check_victory(state: GameState, game_map: GameMap, settings: Settings,
                   new_turn: int, events: list[dict]) -> None:
    # A nation "holds the other's capital" when it owns that region.
    holders = [
        nation.id for nation in sorted(game_map.nations, key=lambda nation: nation.id)
        if state.owners.get(game_map.nation(game_map.enemy_of(nation.id)).capital) == nation.id
    ]
    if len(holders) >= 2:
        outcome_type, winner = "mutual_capture", None
    elif len(holders) == 1:
        outcome_type, winner = "capital_capture", holders[0]
    elif new_turn >= settings.max_turns:
        outcome_type, winner = "era_end", None
    else:
        return
    state.outcome = {
        "type": outcome_type,
        "winner": winner,
        "turn": new_turn,
        "strength": strength_summary(state),
    }
    state.status = "finished"
    events.append({"type": "game_over", "outcome": copy.deepcopy(state.outcome)})
