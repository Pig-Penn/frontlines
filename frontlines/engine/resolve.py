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

Economy (phase 4 stage A, contracts 10.6), only when ``settings.economy`` is
true; with it off every step is exactly as before:

- ``settings.economy`` and ``state.economy`` must agree (``ValueError``
  otherwise): this module reads the settings, the movement phase reads the
  state, and the state decides which keys a turn file has.
- Step 1: a build also pays its unit type's ``manpower`` in men
  (``build_started`` gains ``manpower``). After recon, each construction is
  paid and added to the end of ``construction_queue``
  (``construction_started``). A construction that does not fit the state
  (economy off, unknown kind, a region that is not the nation's or already
  has a construction, a kind at ``max_level``, too few points) raises
  ``ValueError``; validation never accepts one.
- Rail moves, a step of their own between step 1 and the movement phase,
  for every nation (also one that missed its deadline: its units keep their
  standing orders). Capacity is the units in the target at that moment, so a
  unit that leaves by rail frees its slot for the next one. Only units that
  really move count toward ``rail_moves_per_turn``. With no ``rail`` kind in
  the catalog there are no rail moves.
- Recovery pays men (tenths arithmetic of 10.6 step 5). Its ``recovery``
  events, one per nation that paid any men, in nation order, come right
  after the movement events and before the production events, since
  recovery is the step between the two. With
  ``recovery_manpower_per_strength`` 0 recovery is free and no nation pays,
  so there is no ``recovery`` event.
- Production: units as before, then the construction queue in queue order
  (``construction_done``).
- Income adds the region buildings' ``factory_production`` to the points and
  the regions' ``region_manpower`` to the men (``income`` gains
  ``manpower``).
- There is no unit cap anywhere in the engine (validation applies
  ``unit_cap`` with the economy off; the engine never checked it).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from frontlines.engine.movement import run_movement_phase
from frontlines.model import (
    BuildItem,
    Catalog,
    ConstructionItem,
    GameMap,
    GameState,
    Settings,
    UnitOrder,
    add_months,
    factory_production,
    region_manpower,
    rng_for,
    unit_sort_key,
    uses_resources,
)

RAIL = "rail"   # the building kind rail moves use (contracts 10.2)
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
    economy = settings.economy
    if economy != state.economy:
        raise ValueError(
            f"the settings have economy {'on' if economy else 'off'} but the state "
            f"has it {'on' if state.economy else 'off'}")

    resources = uses_resources(game_map, settings)
    stocked = [nation.oil is not None and nation.steel is not None
               for nation in state.nations.values()]
    if not all(flag == resources for flag in stocked):
        raise ValueError(
            f"the map and settings have oil and steel {'in' if resources else 'out of'} "
            f"play but the state's stockpiles say otherwise")

    new = state.copy()
    events: list[dict] = []

    _apply_orders(new, game_map, catalog, settings, orders, events,   # step 1
                  resources)
    if economy:
        _rail_moves(new, game_map, catalog, events)                   # rail (10.6)
    movement_events, fought = run_movement_phase(                     # step 2
        new, game_map, catalog, rng_for(settings.seed, state.turn + 1, "movement"))
    events.extend(movement_events)
    if economy:                                                       # step 3
        _recover_with_men(new, catalog, fought, events)
    else:
        _recover(new, catalog, fought)
    _produce(new, game_map, catalog, events)                          # step 4
    if economy:
        _advance_construction(new, events)
    _collect_income(new, game_map, catalog, economy, resources, events)  # step 5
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
                  events: list[dict], resources: bool = False) -> None:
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
        # With the economy on a unit also costs its men (contracts 10.6).
        nation = state.nations[nation_id]
        for unit_type, region_id in valid.builds:
            if unit_type not in catalog.units:
                raise ValueError(f"build of unknown unit type '{unit_type}'")
            cost = catalog.units[unit_type].cost
            if cost > nation.production_points:
                raise ValueError(
                    f"'{nation_id}' cannot pay {cost} for {unit_type}: "
                    f"it has {nation.production_points} production points")
            men = int(catalog.units[unit_type].manpower) if settings.economy else 0
            if settings.economy and men > (nation.manpower or 0):
                raise ValueError(
                    f"'{nation_id}' cannot pay {men} men for {unit_type}: "
                    f"it has {nation.manpower or 0}")
            oil, steel = _resource_costs(catalog.units[unit_type], nation, nation_id,
                                         unit_type, resources)
            nation.production_points -= cost
            state.build_queue.append(BuildItem(
                nation=nation_id, unit_type=unit_type, region=region_id,
                turns_left=catalog.units[unit_type].build_turns))
            event = {"type": "build_started", "nation": nation_id,
                     "unit_type": unit_type, "region": region_id, "cost": cost}
            if settings.economy:
                nation.manpower = (nation.manpower or 0) - men
                event["manpower"] = men
            if resources:
                nation.oil -= oil
                nation.steel -= steel
                event["oil"] = oil
                event["steel"] = steel
            events.append(event)

        # Recon (phase 2): paid after the builds, one event per mission.
        _pay_recon(state, game_map, catalog, settings, nation_id, valid.recon, events)

        # Constructions (phase 4): paid after recon, one event per item.
        _pay_constructions(state, catalog, settings, nation_id, valid.construct, events,
                           resources)


def _resource_costs(kind, nation, nation_id: str, what: str,
                    resources: bool) -> tuple[int, int]:
    """The oil and steel one build or construction costs (0, 0 when resources
    are not in play). Raises ValueError when the nation cannot pay, oil first."""
    if not resources:
        return 0, 0
    oil, steel = int(kind.oil), int(kind.steel)
    if oil > nation.oil:
        raise ValueError(
            f"'{nation_id}' cannot pay {oil} oil for {what}: it has {nation.oil}")
    if steel > nation.steel:
        raise ValueError(
            f"'{nation_id}' cannot pay {steel} steel for {what}: it has {nation.steel}")
    return oil, steel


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


def _pay_constructions(state: GameState, catalog: Catalog, settings: Settings,
                       nation_id: str, items: list[tuple[str, str]],
                       events: list[dict], resources: bool = False) -> None:
    if not items:
        return
    if not settings.economy:
        raise ValueError(f"'{nation_id}' ordered constructions in a game without the economy")
    nation = state.nations[nation_id]
    for kind, region_id in items:
        building = catalog.buildings.get(kind)
        if building is None:
            raise ValueError(f"construction of unknown building kind '{kind}'")
        if state.owners.get(region_id) != nation_id:
            raise ValueError(
                f"'{nation_id}' ordered a {kind} in '{region_id}', which it does not hold")
        if any(item.region == region_id for item in state.construction_queue):
            raise ValueError(f"'{region_id}' already has a construction in the queue")
        if state.buildings.get(region_id, {}).get(kind, 0) >= building.max_level:
            raise ValueError(f"the {kind} in '{region_id}' is already at its highest level")
        cost = building.cost
        if cost > nation.production_points:
            raise ValueError(
                f"'{nation_id}' cannot pay {cost} for a {kind}: "
                f"it has {nation.production_points} production points")
        oil, steel = _resource_costs(building, nation, nation_id, f"a {kind}", resources)
        nation.production_points -= cost
        state.construction_queue.append(ConstructionItem(
            nation=nation_id, building=kind, region=region_id,
            turns_left=building.build_turns))
        event = {"type": "construction_started", "nation": nation_id,
                 "building": kind, "region": region_id, "cost": cost}
        if resources:
            nation.oil -= oil
            nation.steel -= steel
            event["oil"] = oil
            event["steel"] = steel
        events.append(event)


# ---------------------------------------------------------------------------
# Rail moves (economy on, between step 1 and the movement phase)
# ---------------------------------------------------------------------------

def _has_rail(state: GameState, region_id: str) -> bool:
    return state.buildings.get(region_id, {}).get(RAIL, 0) > 0


def _rail_network(state: GameState, game_map: GameMap, nation_id: str,
                  start: str) -> set[str]:
    """The regions reachable from ``start`` in neighbour steps through regions
    ``nation_id`` owns that have rail (``start`` included). Rivers do not
    matter."""
    reached = {start}
    frontier = [start]
    while frontier:
        current = frontier.pop()
        for neighbor in sorted(game_map.regions[current].neighbors):
            if (neighbor not in reached and state.owners.get(neighbor) == nation_id
                    and _has_rail(state, neighbor)):
                reached.add(neighbor)
                frontier.append(neighbor)
    return reached


def _rail_moves(state: GameState, game_map: GameMap, catalog: Catalog,
                events: list[dict]) -> None:
    """Contracts 10.6 step 2. Units that move by rail go straight to their
    target and get a ``hold`` order, so the movement ticks leave them there."""
    if RAIL not in catalog.buildings:
        return
    limit = int(catalog.rule("rail_moves_per_turn"))
    for nation_id in sorted(state.nations):
        moved = 0
        groups: dict[tuple[str, str], list[str]] = {}
        networks: dict[str, set[str]] = {}
        for unit in state.units_of(nation_id):
            if moved >= limit:
                break
            if unit.order.type != "move":
                continue
            start, target = unit.region, unit.order.target
            if (target == start or target not in game_map.regions
                    or state.owners.get(start) != nation_id or not _has_rail(state, start)
                    or state.owners.get(target) != nation_id or not _has_rail(state, target)):
                continue
            if start not in networks:
                networks[start] = _rail_network(state, game_map, nation_id, start)
            if target not in networks[start]:
                continue
            present = sum(1 for other in state.units.values() if other.region == target)
            if present >= game_map.regions[target].capacity:
                continue            # keeps its order and moves in the ticks
            unit.region = target
            unit.order = UnitOrder("hold")
            moved += 1
            groups.setdefault((start, target), []).append(unit.id)
        # Units were taken in id order, so insertion order is first-unit order.
        for (start, target), unit_ids in groups.items():
            events.append({"type": "rail_move", "nation": nation_id, "units": unit_ids,
                           "from": start, "to": target})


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


def _recover_with_men(state: GameState, catalog: Catalog, fought: set[str],
                      events: list[dict]) -> None:
    """Recovery with the economy on (contracts 10.6 step 5): each unit pays
    for the tenths it regains from its nation's pool, in unit-id order across
    all nations."""
    gain = catalog.rules["recovery_per_turn"]
    rate = int(catalog.rule("recovery_manpower_per_strength"))
    regained: dict[str, int] = {}      # nation -> tenths regained
    paid: dict[str, int] = {}          # nation -> men paid
    for unit_id in sorted(state.units, key=unit_sort_key):
        unit = state.units[unit_id]
        if unit_id in fought or state.owners.get(unit.region) != unit.nation:
            continue
        most = catalog.units[unit.type].max_strength
        if unit.strength >= most:
            continue
        tenths = round(min(gain, most - unit.strength) * 10)
        if tenths <= 0:
            continue
        nation = state.nations[unit.nation]
        pool = nation.manpower or 0
        cost = (tenths * rate + 9) // 10
        if cost > pool:
            tenths = (pool * 10) // rate      # rate > 0 here: with 0 the cost is 0
            cost = (tenths * rate + 9) // 10
        if tenths <= 0:
            continue
        unit.strength = round((round(unit.strength * 10) + tenths) / 10, 1)
        nation.manpower = pool - cost
        regained[unit.nation] = regained.get(unit.nation, 0) + tenths
        paid[unit.nation] = paid.get(unit.nation, 0) + cost
    for nation_id in sorted(paid):
        if paid[nation_id] > 0:
            events.append({"type": "recovery", "nation": nation_id,
                           "strength": round(regained[nation_id] / 10, 1),
                           "manpower": paid[nation_id]})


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


def _advance_construction(state: GameState, events: list[dict]) -> None:
    """The construction queue, after the units (contracts 10.6 step 6): each
    item counts down, items queued this turn included; at zero the region's
    level of that kind goes up by one and the item leaves the queue."""
    waiting = []
    for item in state.construction_queue:
        item.turns_left = max(0, item.turns_left - 1)
        if item.turns_left > 0:
            waiting.append(item)
            continue
        levels = state.buildings.setdefault(item.region, {})
        levels[item.building] = levels.get(item.building, 0) + 1
        events.append({"type": "construction_done", "nation": item.nation,
                       "building": item.building, "region": item.region,
                       "level": levels[item.building]})
    state.construction_queue = waiting


# ---------------------------------------------------------------------------
# Step 5: income
# ---------------------------------------------------------------------------

def _collect_income(state: GameState, game_map: GameMap, catalog: Catalog,
                    economy: bool, resources: bool, events: list[dict]) -> None:
    for nation_id in sorted(state.nations):
        held = [region_id for region_id in sorted(state.owners)
                if state.owners[region_id] == nation_id and region_id in game_map.regions]
        amount = sum(game_map.regions[region_id].resources.get("production", 0)
                     for region_id in held)
        nation = state.nations[nation_id]
        event = {"type": "income", "nation": nation_id, "amount": amount}
        if economy:
            # Factories add points; every held region yields men (10.6 step 7).
            amount += sum(factory_production(catalog, state.buildings.get(region_id, {}))
                          for region_id in held)
            men = sum(int(region_manpower(game_map, catalog, region_id))
                      for region_id in held)
            event["amount"] = amount
            event["manpower"] = men
            nation.manpower = (nation.manpower or 0) + men
            nation.manpower_income = men
            if resources:
                oil = sum(game_map.regions[region_id].resources.get("oil", 0)
                          for region_id in held)
                steel = sum(game_map.regions[region_id].resources.get("steel", 0)
                            for region_id in held)
                event["oil"] = oil
                event["steel"] = steel
                nation.oil = (nation.oil or 0) + oil
                nation.steel = (nation.steel or 0) + steel
                nation.oil_income = oil
                nation.steel_income = steel
        nation.production_points += amount
        nation.income = amount
        events.append(event)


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
