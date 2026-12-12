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

Supply (phase 4 stage C, contracts 12.5), only when ``supply.uses_supply``
is true; with it off no supply code runs and every step is exactly as before:

- ``settings.supply`` without the economy raises ``ValueError``, and so does
  a state whose ``supply`` flag disagrees with ``uses_supply(settings)``.
- Cut-off regions are always recomputed from ``owners``; the stored
  ``state.cut_off`` is never read. At the start of the turn the engine takes
  the cut-off regions and ``out_of_supply_units`` of the input state (the
  combat set, fixed for the whole turn and passed to the movement phase).
- Step 1: a build or a construction in a region cut off at the start of the
  turn raises ``ValueError``, like the other orders validation never accepts
  (12.4 rejects both on the state the leaders saw, which is this one).
- After movement the cut-off regions of the new state (the end set; owners
  do not change after this) drive the rest of the turn: ``supply_cut`` /
  ``supply_restored`` per nation in sorted order (cut before restored); units
  out of supply after movement do not recover; then attrition, a step of its
  own right after recovery (whole tenths, ``attrition`` then that nation's
  ``unit_destroyed`` events with cause ``attrition``, nations sorted; a unit
  that fought this turn is not exempt). The ``attrition`` event's
  ``strength`` is what the units really lost, so a unit with less left than
  ``supply_attrition`` counts only what it had.
- Production: a build item whose city was captured is lost first, as
  always; one whose city is cut off waits without counting down and writes
  ``build_delayed`` (reason ``cut_off``) every turn, whatever its
  ``turns_left``. A construction in a cut-off region waits without counting
  down and writes nothing.
- Income leaves out the regions cut off after movement (points, factories,
  men, oil, steel); the ``income`` event keeps its fields.
- The new state's ``cut_off`` is ``cut_off_all`` of the final state, so a
  turn file's ``cut_off`` always matches its ``owners``. Attrition happens
  before the victory check, so a capital-capture outcome's ``strength``
  summary counts the loser after its attrition.

Tech (phase 5 stage A, contracts 13.6), only when ``tech.uses_tech`` is true;
with it off no tech code runs and every step is exactly as before. The
catalog is first passed through ``Catalog.for_settings``.

- ``settings.tech`` without the economy raises ``ValueError``, and so does a
  state whose nations' ``tech`` disagrees with ``uses_tech(settings)``.
- At the start of the turn the unit-id -> multiplier map is taken from the
  input state's levels and passed to the movement phase.
- Step 1: after a nation's ``order_set`` events, ``research`` (when not None)
  replaces its standing allocation (``research_set``); after its builds,
  recon and constructions each field in sorted order below its top level
  takes ``min(allocation, points left)`` into its progress (one ``research``
  event). A nation that missed its deadline has no orders but its standing
  allocation is still paid (decided: it is state, like a unit's standing
  order). A build whose unit type needs more tech than the nation has, an
  unknown or negative or top-level research entry, and research in a game
  without tech raise ``ValueError``.
- Income is boosted by ``production_pct`` of the input levels.
- The research step follows income: breakthroughs are drawn from
  ``rng_for(seed, turn + 1, "research")``, one draw per field whose progress
  reached its price at the input state's date, nations and fields sorted.

Aviation (phase 5 stage B, contracts 14.3), only with tech in play:

- Step 1: after a nation's recon, each accepted bombing mission pays
  ``bomb_cost`` and is flown at once, on the state as it stands. The first
  of factory, rail, fort in the region loses a level; with ``bomb_unit_damage``
  above 0 each unit of the region's owner there loses that much strength
  (tenths) and a unit at 0 is destroyed (``bombing`` event, then its
  ``unit_destroyed`` events). A mission validation would refuse raises
  ``ValueError``. There is no randomness.
- A nation processed later in step 1 may name a unit that an earlier
  nation's bombing destroyed this turn: validation accepted the order on the
  state the leaders saw, so the order is skipped, not an error.
- The ``recon`` event gains ``radius`` (the nation's ``tech.recon_radius``)
  only when the catalog has an ``aviation`` field, so a stage A run's events
  are unchanged.

Navy (the naval step, contracts 15.6), only when ``naval.uses_navy`` is true;
with it off no naval code runs and every step is exactly as before:

- ``settings.navy`` without the economy or supply raises ``ValueError``, and
  so does a state whose ``ships`` disagree with ``uses_navy(settings)``.
- Step 1: after a nation's ``order_set`` events come its fleet orders (one
  ``fleet_order_set`` per distinct order) and its landing units' orders, which
  become ``hold`` without an event. A fleet order for a transport that also
  carries passengers is recorded, but the landing decides where it goes.
- Orders were validated on the input state, and a bombing earlier in step 1
  can have destroyed a port since. So the engine judges the port of a ship
  build and the matching of landings (``naval.plan_landing``, which must give
  exactly the landings ordered) on the input state. The ship is then built
  all the same, and the landing is cancelled in the naval phase (``no_port``).
- A bomb hits the first of factory, rail, port, fort (``NAVAL_BOMB_TARGETS``).
- The naval phase (``engine/naval_phase.py``) runs between the rail moves and
  the movement phase.
- Supply is judged as before, on the input state for the start of the turn
  and on the state after movement for its end, now with ships, ports and
  control of the sea. Production can change those after the end set is taken
  (a new warship, a new port): that set still holds for the rest of the turn,
  while the new state's ``cut_off`` is, as always, worked out from the
  finished state. Such a change has its own ``supply_cut`` or
  ``supply_restored``, right after ``construction_done``.
- Ship recovery follows attrition; a ship in the production queue appears in
  the first of its region's zones.
- A recon target may be a sea zone (contracts 15.7). Its ``recon`` event has
  the zone's id as ``region`` and never a ``radius``: it shows that zone alone.

Naval stage B (contracts 16), navy in play only, every rule keyed off the
run's catalog so that a stage A catalog plays as before:

- A ship build of a type whose ``requires`` the nation lacks raises, as a unit
  build does (16.4).
- Ships move ``tech.ship_speed`` zones; a landing unit attacks at its nation's
  ``tech.landing_mult`` (``landing_factor``, passed only for nations whose
  factor is not the rule's) (16.7).
- Shore bombardment (16.6): after the naval phase, ``naval.bombard_ready``
  (ships whose type has ``bombard``, no enemy warship beside them, not among
  the ships in this turn's ``ship_retreat`` events) goes to the movement
  phase, which spends them battle by battle. Only when some ship type has
  ``bombard`` above 0.
- Port income (16.5): the sea control after the naval phase (the sea the
  supply after movement uses) is kept and judges blockade at income; each
  held region not cut off adds ``income * level`` of its buildings, except a
  blockaded region's coastal buildings, before the industry bonus. The
  ``income`` event gains ``ports`` and ``blockaded`` only when some building
  type has ``income`` above 0.

Command (phase 6 stage A, contracts 17.7), only when ``command.uses_command``
is true; with it off no command code runs and every step is exactly as before:

- A nation's ``generals`` must be set exactly when it has a staff
  (``ValueError`` otherwise), and ``general_orders`` must be None or empty
  with command off.
- At the start of the turn ``payable`` and ``upkeep`` are taken on the input
  state for each nation. A general in ``general_orders`` who is not payable,
  or an order of his for a unit that was not his in the input state, raises.
- Step 1 for a nation with a staff, before anything else of the nation:
  upkeep (``command_upkeep``, then ``general_unpaid`` per unpaid general with
  units, only for a nation that pays), then the generals' orders (their
  ``order_set`` events, with ``general``, then ``overruled``), then the
  leader's ``order_set`` as before, then the command items (after the unit
  orders, before the fleet orders). A leader that missed has no items and no
  unit orders, but its upkeep and its generals' orders still count.
- An appointment none of whose units is alive (bombed earlier in step 1) is
  not made; a later item of the same list that names that general by name is
  skipped. Any other item naming a general the nation does not have raises.
- Retirement follows the research step and comes before the victory check.

The standing adviser (phase 6 stage B, contracts 17.23):

- A nation without an adviser seat must have no adviser (``ValueError``).
- ``due`` (``command.upkeep``) holds the adviser's share; ``adviser_called``
  and ``adviser_upkeep`` are read on the input state too. Upkeep no longer
  returns early for a nation whose generals are free: the generals' half
  (``command_upkeep`` with their share, ``general_unpaid``) is written only
  when they pay, and the adviser's half (``adviser_upkeep`` or
  ``adviser_unpaid``) only when the nation had an adviser at the start of
  the turn, he pays and his rule is above 0.
- ``advise`` and ``dismiss_adviser`` items are applied among the other
  command items, in order (``adviser_appointed``, ``question_set``,
  ``adviser_dismissed``). An adviser is never retired. The paper never
  reaches the engine.

Collapse and structured peace (phase 7 stage A, contracts 18.5), each only
when its setting is on; with both off every step is exactly as before:

- ``settings.collapse`` and ``state.collapse``, and ``settings.peace`` and
  ``state.quiet_turns`` / ``state.peace_offers``, must agree (``ValueError``),
  and so must a ``peace`` order validation would refuse.
- Step 0: ``endings.agreement`` of the turn's validated ``peace`` values. An
  agreement ends the war at once: ``peace_agreed`` and ``game_over``, a state
  that differs from the input only in turn, date, status, outcome and
  ``peace_offers``. Otherwise ``peace_lapsed`` for each standing offer and
  ``peace_offered`` for each new one, and the turn runs as before.
- Step 6a: the collapse clocks and the quiet count; 6b the capitals; 6c a
  collapse (when 6b ended nothing); 6d the era end.

Leader-designed units (phase 7 stage B, contracts 19.5), only with designs in
play; with them off every step is exactly as before:

- ``settings.designs`` and each nation's ``designs`` must agree
  (``ValueError``). The catalog is merged with the input state's designs once
  (``designs.with_designs``): every later step reads a design's unit by its
  type there, retired designs included. No unit of a design made this turn
  exists before the next turn, so the input state's merge is enough.
- Step 1, per nation, after ``research_set`` and before the builds: the
  retirement (``design_retired``) and then the design (the fee paid,
  ``design_made``). A design or retirement validation would refuse raises,
  and so does a build of a retired design, of this turn's design or of
  another nation's.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from frontlines.command import (
    adviser_called,
    adviser_pays,
    adviser_upkeep,
    find_general,
    has_adviser_seat,
    has_staff,
    payable,
    pays_upkeep,
    units_of as general_units,
    upkeep,
    uses_command,
)
from frontlines.designs import (
    check as check_design,
    live as live_designs,
    next_design_id,
    uses_designs,
    with_designs,
)
from frontlines.engine.movement import run_movement_phase
from frontlines.engine.naval_phase import run_naval_phase
from frontlines.endings import (
    OUTCOME_TYPES,
    agreement,
    clocks_after,
    collapsed,
    new_offers,
    normalize_peace,
    regions_held,
)
from frontlines.model import (
    Adviser,
    TechState,
    BuildItem,
    Catalog,
    ConstructionItem,
    GameMap,
    GameState,
    General,
    Settings,
    UnitOrder,
    add_months,
    factory_production,
    region_manpower,
    general_sort_key,
    rng_for,
    ship_sort_key,
    unit_sort_key,
    uses_resources,
)
from frontlines.naval import (
    Landing,
    blockaded_ports,
    bombard_ready,
    has_bombardment,
    has_port,
    is_coastal,
    plan_landing,
    port_zones,
    sea_control,
    uses_navy,
)
from frontlines.supply import cut_off_all, out_of_supply_units, uses_supply

RAIL = "rail"   # the building kind rail moves use (contracts 10.2)
from frontlines.orders import CommandItem, GeneralOrders, ValidOrders, building_max_level
from frontlines.tech import (
    bomb_missions,
    bomb_unit_damage,
    grant_field,
    landing_mult,
    recon_radius,
    region_distance,
    next_price,
    pct,
    production_pct,
    requirement_unmet,
    ship_requirement_unmet,
    unit_bonus,
    uses_tech,
)


@dataclass
class TurnResult:
    state: GameState
    events: list[dict]


def resolve_turn(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings,
                 orders: dict[str, ValidOrders | None],
                 general_orders: dict[str, dict[str, GeneralOrders]] | None = None
                 ) -> TurnResult:
    """Play one turn. ``orders`` maps nation id to its validated orders, or to
    ``None`` (or nothing) for a nation that missed its deadline: its units
    carry on with their standing orders and it builds nothing.
    ``general_orders`` (command in play, 17.7) maps nation id to general id to
    his accepted orders; a general who is not in it gave none this turn."""
    if state.status != "running":
        raise ValueError(
            f"the game is {state.status} (turn {state.turn}); there is no turn to resolve")
    for nation_id in sorted(orders):
        if nation_id not in state.nations:
            raise ValueError(f"orders given for unknown nation '{nation_id}'")
    catalog = catalog.for_settings(settings)                  # contracts 13.2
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

    if settings.supply and not economy:
        raise ValueError("the settings have supply on without the economy")
    supply = uses_supply(settings)
    if settings.navy and not supply:
        raise ValueError("the settings have navy on without the economy and supply")
    if supply != state.supply:
        raise ValueError(
            f"the settings have supply {'on' if supply else 'off'} but the state "
            f"has it {'on' if state.supply else 'off'}")

    if settings.tech and not economy:
        raise ValueError("the settings have tech on without the economy")
    tech_on = uses_tech(settings)
    for nation in state.nations.values():
        if (nation.tech is not None) != tech_on or (nation.research is not None) != tech_on:
            raise ValueError(
                f"the settings have tech {'on' if tech_on else 'off'} but the state's "
                f"nations say otherwise")

    navy = uses_navy(settings)
    if navy != (state.ships is not None):
        raise ValueError(
            f"the settings have navy {'on' if navy else 'off'} but the state "
            f"has {'no ships' if state.ships is None else 'ships'}")

    command_on = uses_command(settings)
    for nation_id in sorted(state.nations):
        staff = has_staff(settings, nation_id)
        if staff != (state.nations[nation_id].generals is not None):
            raise ValueError(
                f"the settings give '{nation_id}' {'a' if staff else 'no'} staff but the "
                f"state says otherwise")
        if (state.nations[nation_id].adviser is not None
                and not has_adviser_seat(settings, nation_id)):
            raise ValueError(
                f"'{nation_id}' has an adviser but no adviser seat in the settings")
    if settings.collapse != (state.collapse is not None):
        raise ValueError(
            f"the settings have collapse {'on' if settings.collapse else 'off'} but the "
            f"state says otherwise")
    if settings.peace != (state.quiet_turns is not None) or (
            settings.peace != (state.peace_offers is not None)):
        raise ValueError(
            f"the settings have peace {'on' if settings.peace else 'off'} but the "
            f"state says otherwise")
    designs_on = uses_designs(settings)
    if settings.designs and not designs_on:
        raise ValueError("the settings have designs on without the economy and tech")
    for nation_id in sorted(state.nations):
        if (state.nations[nation_id].designs is not None) != designs_on:
            raise ValueError(
                f"the settings have designs {'on' if designs_on else 'off'} but the "
                f"state's nations say otherwise")
    plain = catalog
    catalog = with_designs(plain, state)       # stage B (19.3): lookups by type
    peace = _peace_values(state, catalog, settings, orders)
    general_orders = general_orders or {}
    if general_orders and not command_on:
        raise ValueError("general orders were given in a game without command")
    # Command (17.7 step 1): who is called and what upkeep is due, on the
    # input state, before anything is applied.
    called: dict[str, list[str]] = {}
    due: dict[str, int] = {}
    advised: dict[str, bool] = {}           # stage B (17.23): the adviser is called
    adviser_due: dict[str, int] = {}        # and his share of ``due``
    if command_on:
        for nation_id in sorted(state.nations):
            called[nation_id] = payable(state, catalog, settings, nation_id)
            due[nation_id] = upkeep(state, catalog, settings, nation_id)
            advised[nation_id] = adviser_called(state, catalog, settings, nation_id)
            adviser_due[nation_id] = adviser_upkeep(state, catalog, settings, nation_id)
    for nation_id in sorted(general_orders):
        if nation_id not in state.nations:
            raise ValueError(f"general orders given for unknown nation '{nation_id}'")
        for general_id in sorted(general_orders[nation_id], key=str):
            if general_id not in called.get(nation_id, []):
                raise ValueError(
                    f"orders given for general '{general_id}' of '{nation_id}', who is not "
                    f"called this turn")

    new = state.copy()
    events: list[dict] = []

    if settings.peace:                                                # step 0 (18.5)
        deal = agreement(state, peace)
        if deal is not None:
            return _agreed(state, settings, deal)
        for nation_id in sorted(state.peace_offers):
            events.append({"type": "peace_lapsed", "nation": nation_id,
                           "kind": state.peace_offers[nation_id]})
        new.peace_offers = new_offers(peace)
        for nation_id in sorted(new.peace_offers):
            events.append({"type": "peace_offered", "nation": nation_id,
                           "kind": new.peace_offers[nation_id]})

    # Tech (contracts 13.6 step 1): each unit's multiplier from its own
    # nation's levels in the input state, only for units that have one.
    tech_mult: dict[str, float] = {}
    if tech_on:
        for unit in state.units.values():
            bonus = unit_bonus(catalog, state.nations[unit.nation].tech, unit.type)
            if bonus != 1.0:
                tech_mult[unit.id] = bonus

    # Supply (contracts 12.5 step 1): judged on the input state, recomputed
    # from its owners (the stored cut_off is never read).
    start_cut: dict[str, set[str]] = {}
    combat_set: frozenset[str] = frozenset()
    if supply:
        start_cut = {nation_id: set(regions) for nation_id, regions
                     in cut_off_all(state, game_map, catalog).items()}
        combat_set = out_of_supply_units(state, game_map, catalog)

    command = None
    if command_on:
        command = {"called": called, "due": due, "orders": general_orders,
                   "turn": state.turn + 1, "advised": advised,
                   "adviser_due": adviser_due}
    landings = _apply_orders(new, game_map, catalog, settings, orders, events,  # step 1
                             resources, start_cut, tech_on, seen=state, command=command,
                             plain=plain)
    if economy:
        _rail_moves(new, game_map, catalog, events)                   # rail (10.6)
    rng = rng_for(settings.seed, state.turn + 1, "movement")
    extra = {"tech_mult": tech_mult} if tech_on else {}
    sea_fought: set[str] = set()
    if navy:                                                          # naval (15.6)
        naval_events, going, sea_fought = run_naval_phase(
            new, game_map, catalog, rng_for(settings.seed, state.turn + 1, "naval"),
            landings)
        events.extend(naval_events)
        extra["landings"] = going
        if tech_on:                                                   # stage B (16.7)
            rule = catalog.rule("landing_attack_mult")
            factors = {nation_id: landing_mult(catalog, state.nations[nation_id].tech)
                       for nation_id in sorted(state.nations)}
            factors = {nation_id: factor for nation_id, factor in factors.items()
                       if factor != rule}
            if factors:
                extra["landing_factor"] = factors
        if has_bombardment(catalog):                                  # stage B (16.6)
            retreated = {ship_id for event in naval_events
                         if event["type"] == "ship_retreat" for ship_id in event["ships"]}
            ready = bombard_ready(new, catalog, retreated)
            if ready:
                extra["bombarders"] = ready
    if supply:                                                        # step 2
        movement_events, fought = run_movement_phase(
            new, game_map, catalog, rng, out_of_supply=combat_set, **extra)
    else:
        movement_events, fought = run_movement_phase(
            new, game_map, catalog, rng, **extra)
    events.extend(movement_events)

    # Supply after movement (12.5 steps 4 to 8): owners do not change again
    # this turn, so this end set holds for recovery, attrition, production
    # and income alike.
    end_cut: dict[str, set[str]] = {}
    stranded: frozenset[str] = frozenset()
    # Blockade at income is judged on this sea, the one after the naval phase
    # (ships do not move in the movement phase), not on ships built later.
    sea_after = sea_control(new, catalog) if navy else None
    if supply:
        end_cut = {nation_id: set(regions) for nation_id, regions
                   in cut_off_all(new, game_map, catalog).items()}
        _supply_events(new, start_cut, end_cut, events)
        stranded = out_of_supply_units(new, game_map, catalog)

    if economy:                                                       # step 3
        _recover_with_men(new, catalog, fought, events, stranded)
    else:
        _recover(new, catalog, fought)
    if supply:
        _attrition(new, catalog, stranded, events)
    if navy:
        _recover_ships(new, game_map, catalog, sea_fought)
    _produce(new, game_map, catalog, events, end_cut)                 # step 4
    if economy:
        _advance_construction(new, events, end_cut)
    if navy:
        # A ship or port finished just now can open or close the sea (15.6).
        _supply_events(new, end_cut, {
            nation_id: set(regions) for nation_id, regions
            in cut_off_all(new, game_map, catalog).items()}, events)
    _collect_income(new, game_map, catalog, economy, resources, events,  # step 5
                    end_cut, tech_on, sea_after)
    new_turn = state.turn + 1
    if tech_on:                                                       # research
        _research_step(new, catalog, rng_for(settings.seed, new_turn, "research"),
                       state.date, events)
    if command_on:                                                    # retirement (17.7)
        _retire_generals(new, events)
    if settings.collapse:                                             # step 6a (18.5)
        clocks = clocks_after(new, game_map, catalog, state.collapse)
        for nation_id in sorted(clocks):
            if clocks[nation_id] > 0 or state.collapse[nation_id] > 0:
                events.append({"type": "collapse_clock", "nation": nation_id,
                               "regions": regions_held(new, nation_id),
                               "turns": clocks[nation_id]})
        new.collapse = clocks
    if settings.peace:
        captured = any(event["type"] == "capture" for event in events)
        new.quiet_turns = 0 if captured else state.quiet_turns + 1
    _check_victory(new, game_map, catalog, settings, new_turn, events)  # step 6
    new.turn = new_turn                                               # step 7
    new.date = add_months(state.date, settings.months_per_turn)
    if supply:
        new.cut_off = cut_off_all(new, game_map, catalog)
    if navy:
        new.sea_control = sea_control(new, catalog)
    return TurnResult(state=new, events=events)


# ---------------------------------------------------------------------------
# Step 1: apply orders
# ---------------------------------------------------------------------------

def _apply_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                  settings: Settings, orders: dict[str, ValidOrders | None],
                  events: list[dict], resources: bool = False,
                  start_cut: dict[str, set[str]] | None = None,
                  tech_on: bool = False,
                  seen: GameState | None = None,
                  command: dict | None = None,
                  plain: Catalog | None = None) -> dict[str, Landing]:
    """Step 1. ``seen`` is the input state, the one the leaders saw; with navy
    in play ports and landings are judged on it. ``command`` (command in
    play): ``{"called", "due", "orders", "turn", "advised", "adviser_due"}``.
    ``catalog`` is merged with ``seen``'s designs, ``plain`` (stage B) the
    un-merged one (``catalog`` when not given).
    Returns every nation's
    landings together, as ``run_naval_phase`` takes them."""
    seen = seen if seen is not None else state
    plain = plain if plain is not None else catalog
    landings: dict[str, Landing] = {}
    start_cut = start_cut or {}
    bombed_dead: set[str] = set()      # units a bombing destroyed earlier this step
    for nation_id in sorted(state.nations):
        valid = orders.get(nation_id)
        staffed = command is not None and has_staff(settings, nation_id)
        if staffed:
            # Command (17.7 step 1): upkeep, then the generals' orders.
            _pay_upkeep(state, seen, catalog, settings, nation_id,
                        command["called"][nation_id], command["due"][nation_id],
                        command["advised"][nation_id], command["adviser_due"][nation_id],
                        events)
            _apply_general_orders(state, seen, game_map, nation_id, valid,
                                  command["orders"].get(nation_id, {}), bombed_dead, events)
        elif valid is not None and valid.command:
            raise ValueError(f"'{nation_id}' gave command items but has no staff")
        if valid is None:
            if tech_on:
                # No orders, but the standing allocation is still paid.
                _spend_research(state, catalog, nation_id, events)
            continue
        cut = start_cut.get(nation_id, set())

        # Standing orders: one order_set per distinct order, units sorted by
        # id, events ordered by their first unit id.
        groups: dict[tuple[str, str | None], list[str]] = {}
        for unit_id in sorted(valid.unit_orders, key=unit_sort_key):
            order = valid.unit_orders[unit_id]
            unit = state.units.get(unit_id)
            if unit is None and unit_id in bombed_dead:
                continue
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

        # Command items (17.7 step 1.3), in the order given.
        if staffed:
            _apply_command(state, catalog, nation_id, valid.command, bombed_dead, events,
                           command["turn"], seat=has_adviser_seat(settings, nation_id))

        # Fleet orders and landings (naval step, contracts 15.6).
        _apply_fleet(state, game_map, nation_id, valid.fleet, events)
        _apply_landings(state, seen, game_map, catalog, nation_id, valid, bombed_dead)
        landings.update(valid.landings)

        # Research (contracts 13.6): a new allocation replaces the standing one.
        if valid.research is not None:
            if not tech_on:
                raise ValueError(f"'{nation_id}' gave research orders in a game without tech")
            allocation = _checked_allocation(state, catalog, nation_id, valid.research)
            state.nations[nation_id].research = allocation
            events.append({"type": "research_set", "nation": nation_id,
                           "research": dict(allocation)})

        # Stage B (19.5): retire, then design, before the builds.
        _apply_designs(state, seen, plain, settings, nation_id, valid, events)

        # Builds: paid in full now, one queue item and one event per unit.
        # With the economy on a unit also costs its men (contracts 10.6).
        nation = state.nations[nation_id]
        for unit_type, region_id in valid.builds:
            kind = catalog.buildable(unit_type)
            if kind is None:
                raise ValueError(f"build of unknown unit type '{unit_type}'")
            if unit_type not in plain.units and unit_type not in plain.ships:
                # A design (19.4): an own one, not retired (this turn included).
                own = nation.designs or {}
                if unit_type not in own:
                    raise ValueError(
                        f"'{nation_id}' ordered a {unit_type}, which is not one of its "
                        f"designs")
                if own[unit_type].retired is not None:
                    raise ValueError(
                        f"'{nation_id}' ordered a {unit_type}, which is retired")
            is_ship = unit_type in catalog.ships
            if is_ship and (seen.owners.get(region_id) != nation_id
                            or not has_port(seen, region_id)):
                raise ValueError(
                    f"'{nation_id}' ordered a {unit_type} in '{region_id}', where it "
                    f"has no port")
            if region_id in cut:
                raise ValueError(
                    f"'{nation_id}' ordered a {unit_type} in '{region_id}', which is cut "
                    f"off from its capital")
            unmet = (ship_requirement_unmet if is_ship else requirement_unmet)(
                catalog, nation.tech, unit_type)
            if unmet is not None:
                raise ValueError(
                    f"'{nation_id}' ordered a {unit_type}, which needs {unmet[0]} "
                    f"{unmet[1]}")
            cost = kind.cost
            if cost > nation.production_points:
                raise ValueError(
                    f"'{nation_id}' cannot pay {cost} for {unit_type}: "
                    f"it has {nation.production_points} production points")
            men = int(kind.manpower) if settings.economy else 0
            if settings.economy and men > (nation.manpower or 0):
                raise ValueError(
                    f"'{nation_id}' cannot pay {men} men for {unit_type}: "
                    f"it has {nation.manpower or 0}")
            oil, steel = _resource_costs(kind, nation, nation_id,
                                         unit_type, resources)
            nation.production_points -= cost
            state.build_queue.append(BuildItem(
                nation=nation_id, unit_type=unit_type, region=region_id,
                turns_left=kind.build_turns))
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
        _pay_recon(state, game_map, catalog, settings, nation_id, valid.recon, events,
                   tech_on)

        # Bombing (phase 5 stage B): flown after recon, before constructions.
        _pay_bombing(state, game_map, catalog, nation_id, valid.bomb, events,
                     tech_on, bombed_dead)

        # Constructions (phase 4): paid after recon, one event per item.
        _pay_constructions(state, catalog, settings, nation_id, valid.construct, events,
                           resources, cut, game_map)

        # Research is paid last, from what is left (contracts 13.6).
        if tech_on:
            _spend_research(state, catalog, nation_id, events)
    return landings


def _apply_designs(state: GameState, seen: GameState, catalog: Catalog,
                   settings: Settings, nation_id: str, valid: ValidOrders,
                   events: list[dict]) -> None:
    """Stage B (19.5): the retirement and then the design of one nation's
    orders, on ``state``; ``catalog`` is the un-merged one. Raises for
    anything validation refuses (19.4), judged as it judges: the design on
    ``seen``'s levels, names and stats, the live count after the retirement,
    the fee on the points left now (after the upkeep)."""
    retiring = valid.retire_design
    design = valid.design
    if retiring is None and design is None:
        return
    nation = state.nations[nation_id]
    if not uses_designs(settings) or nation.designs is None:
        raise ValueError(f"'{nation_id}' gave a design order in a game without designs")
    new_turn = seen.turn + 1
    if retiring is not None:
        if retiring not in nation.designs:
            raise ValueError(f"'{nation_id}' retired '{retiring}', which is not one of "
                             f"its designs")
        if nation.designs[retiring].retired is not None:
            raise ValueError(f"'{nation_id}' retired '{retiring}', which is already retired")
        nation.designs[retiring].retired = new_turn
        events.append({"type": "design_retired", "nation": nation_id, "design": retiring})
    if design is None:
        return
    raw = {"name": design.name, "base": design.base, "attack": design.attack,
           "defense": design.defense, "speed": design.speed,
           "max_strength": design.max_strength}
    try:
        checked = check_design(catalog, seen, nation_id, raw)
    except ValueError as exc:
        raise ValueError(f"'{nation_id}' gave a design validation refuses: {exc}") from None
    if checked != design:
        raise ValueError(f"'{nation_id}' gave the design {design!r}, which validation "
                         f"prices as {checked!r}")
    if len(live_designs(nation.designs)) >= int(catalog.rule("design_max_live")):
        raise ValueError(f"'{nation_id}' made a design with "
                         f"{len(live_designs(nation.designs))} in use, the most")
    fee = int(catalog.rule("design_cost"))
    if fee > nation.production_points:
        raise ValueError(f"'{nation_id}' cannot pay {fee} for a design: it has "
                         f"{nation.production_points} production points")
    nation.production_points -= fee
    key = next_design_id(nation_id, nation.designs)
    nation.designs[key] = copy.copy(design)
    events.append({"type": "design_made", "nation": nation_id, "design": key,
                   "name": design.name, "base": design.base, "attack": design.attack,
                   "defense": design.defense, "speed": design.speed,
                   "max_strength": design.max_strength, "cost": design.cost, "fee": fee})


def _pay_upkeep(state: GameState, seen: GameState, catalog: Catalog, settings: Settings,
                nation_id: str, called: list[str], due: int, advised: bool,
                adviser_due: int, events: list[dict]) -> None:
    """Upkeep (17.7 step 1.1, 17.23 step 2): ``due``, the whole staff's,
    comes off the points. For a nation whose generals pay: a
    ``command_upkeep`` event with their share when above 0, then one
    ``general_unpaid`` per general with units who is not called, in id order.
    Then, for a nation that had an adviser at the start of the turn, whose
    adviser pays and whose ``adviser_upkeep`` rule is above 0: an
    ``adviser_upkeep`` event when he is called, ``adviser_unpaid`` when not.
    The two halves are independent."""
    nation = state.nations[nation_id]
    if due > 0:
        if due > nation.production_points:
            raise ValueError(
                f"'{nation_id}' cannot pay {due} upkeep: it has "
                f"{nation.production_points} production points")
        nation.production_points -= due
    if pays_upkeep(settings, nation_id):
        generals_due = due - adviser_due
        if generals_due > 0:
            events.append({"type": "command_upkeep", "nation": nation_id,
                           "generals": list(called), "cost": generals_due})
        for general_id in sorted(seen.nations[nation_id].generals or {},
                                 key=general_sort_key):
            if general_id not in called and general_units(seen, nation_id, general_id):
                events.append({"type": "general_unpaid", "nation": nation_id,
                               "general": general_id})
    if (seen.nations[nation_id].adviser is not None and adviser_pays(settings, nation_id)
            and int(catalog.rule("adviser_upkeep")) > 0):
        if advised:
            events.append({"type": "adviser_upkeep", "nation": nation_id,
                           "cost": adviser_due})
        else:
            events.append({"type": "adviser_unpaid", "nation": nation_id})


def _apply_general_orders(state: GameState, seen: GameState, game_map: GameMap,
                          nation_id: str, valid: ValidOrders | None,
                          given: dict[str, GeneralOrders], bombed_dead: set[str],
                          events: list[dict]) -> None:
    """The generals' orders (17.7 step 1.2): each becomes the standing order
    of his unit, except where the leader's accepted orders also name the unit
    (``unit_orders`` or ``landings``): the leader's is applied there and the
    general is overruled. Writes each general's ``order_set`` events (with
    ``general``), then one ``overruled`` per general who was."""
    leader = set()
    if valid is not None:
        leader = set(valid.unit_orders) | set(valid.landings)
    set_events: list[dict] = []
    overruled_events: list[dict] = []
    for general_id in sorted(given, key=general_sort_key):
        orders = given[general_id]
        groups: dict[tuple[str, str | None], list[str]] = {}
        overruled: list[str] = []
        for unit_id in sorted(orders.unit_orders, key=unit_sort_key):
            order = orders.unit_orders[unit_id]
            was = seen.units.get(unit_id)
            if was is None or was.nation != nation_id or was.general != general_id:
                raise ValueError(
                    f"general '{general_id}' of '{nation_id}' ordered unit '{unit_id}', "
                    f"which was not his at the start of the turn")
            unit = state.units.get(unit_id)
            if unit is None:
                if unit_id in bombed_dead:
                    continue
                raise ValueError(f"unit '{unit_id}' is gone from the state")
            if order.type == "move":
                if not order.target or order.target not in game_map.regions:
                    raise ValueError(f"move order for '{unit_id}' has no target region")
                new_order = UnitOrder("move", order.target)
            elif order.type == "hold":
                new_order = UnitOrder("hold")
            else:
                raise ValueError(f"unknown order type {order.type!r} for '{unit_id}'")
            if unit_id in leader:
                overruled.append(unit_id)
                continue
            unit.order = new_order
            groups.setdefault((new_order.type, new_order.target), []).append(unit_id)
        for (order_type, target), unit_ids in sorted(
                groups.items(), key=lambda group: unit_sort_key(group[1][0])):
            set_events.append({
                "type": "order_set", "nation": nation_id, "units": unit_ids,
                "order": UnitOrder(order_type, target).to_dict(), "general": general_id,
            })
        if overruled:
            overruled_events.append({"type": "overruled", "nation": nation_id,
                                     "general": general_id, "units": overruled})
    events.extend(set_events)
    events.extend(overruled_events)


def _command_units(state: GameState, nation_id: str, unit_ids: list[str],
                   bombed_dead: set[str]) -> list[str]:
    """The units a command item names that are still alive, sorted by id. A
    unit an earlier bombing destroyed is skipped; any other that is not one
    of the nation's raises."""
    alive = []
    for unit_id in unit_ids:
        unit = state.units.get(unit_id)
        if unit is None and unit_id in bombed_dead:
            continue
        if unit is None or unit.nation != nation_id:
            raise ValueError(
                f"a command item of '{nation_id}' names unit '{unit_id}', which is not "
                f"one of its units in this state")
        if unit_id not in alive:
            alive.append(unit_id)
    return sorted(alive, key=unit_sort_key)


def _apply_command(state: GameState, catalog: Catalog, nation_id: str,
                   items: list[CommandItem], bombed_dead: set[str],
                   events: list[dict], turn: int, seat: bool = False) -> None:
    """The leader's command items (17.7 step 1.3), in the order given; with an
    adviser ``seat`` also ``advise`` and ``dismiss_adviser`` (17.23 step 3)."""
    nation = state.nations[nation_id]
    generals = nation.generals
    most = int(catalog.rule("command_max_generals"))
    unmade: set[str] = set()            # names of appointments that were not made
    for item in items:
        if item.action == "appoint":
            name = item.name
            if not isinstance(name, str) or not name:
                raise ValueError(f"an appointment of '{nation_id}' has no name")
            if find_general(generals, name) is not None:
                raise ValueError(f"'{nation_id}' already has a general named {name!r}")
            if len(generals) >= most:
                raise ValueError(
                    f"'{nation_id}' cannot appoint {name!r}: it has {len(generals)} "
                    f"generals and the limit is {most}")
            if not isinstance(item.directive, str) or not item.directive:
                raise ValueError(f"the appointment of {name!r} has no directive")
            alive = _command_units(state, nation_id, item.unit_ids, bombed_dead)
            if not alive:
                unmade.add(name.casefold())
                continue
            unmade.discard(name.casefold())
            general_id = f"g{state.next_general_seq}"
            state.next_general_seq += 1
            generals[general_id] = General(name=name, directive=item.directive,
                                           appointed_turn=turn, directive_turn=turn)
            for unit_id in alive:
                state.units[unit_id].general = general_id
            events.append({"type": "general_appointed", "nation": nation_id,
                           "general": general_id, "name": name, "units": alive,
                           "directive": item.directive})
        elif item.action in ("assign", "dismiss"):
            general_id = find_general(generals, item.name) if item.name else None
            if general_id is None:
                if isinstance(item.name, str) and item.name.strip().casefold() in unmade:
                    continue
                raise ValueError(f"'{nation_id}' has no general {item.name!r}")
            if item.action == "dismiss":
                had = [unit.id for unit in general_units(state, nation_id, general_id)]
                for unit_id in had:
                    state.units[unit_id].general = None
                general = generals.pop(general_id)
                events.append({"type": "general_dismissed", "nation": nation_id,
                               "general": general_id, "name": general.name, "units": had})
                continue
            alive = _command_units(state, nation_id, item.unit_ids, bombed_dead)
            changed = [unit_id for unit_id in alive
                       if state.units[unit_id].general != general_id]
            for unit_id in changed:
                state.units[unit_id].general = general_id
            if changed:
                events.append({"type": "general_assigned", "nation": nation_id,
                               "general": general_id, "units": changed})
            if item.directive is not None:
                if not isinstance(item.directive, str) or not item.directive:
                    raise ValueError(f"an empty directive for '{general_id}'")
                general = generals[general_id]
                if item.directive != general.directive:
                    general.directive = item.directive
                    general.directive_turn = turn
                    events.append({"type": "directive_set", "nation": nation_id,
                                   "general": general_id, "directive": item.directive})
        elif item.action == "release":
            alive = _command_units(state, nation_id, item.unit_ids, bombed_dead)
            changed = [unit_id for unit_id in alive
                       if state.units[unit_id].general is not None]
            for unit_id in changed:
                state.units[unit_id].general = None
            if changed:
                events.append({"type": "general_assigned", "nation": nation_id,
                               "general": None, "units": changed})
        elif item.action in ("advise", "dismiss_adviser"):
            if not seat:
                raise ValueError(
                    f"'{nation_id}' gave an {item.action} item but has no adviser seat")
            if item.action == "dismiss_adviser":
                if nation.adviser is None:
                    raise ValueError(f"'{nation_id}' has no adviser to dismiss")
                nation.adviser = None
                events.append({"type": "adviser_dismissed", "nation": nation_id})
            elif nation.adviser is None:
                if not isinstance(item.directive, str) or not item.directive:
                    raise ValueError(f"'{nation_id}' appoints an adviser with no question")
                nation.adviser = Adviser(question=item.directive, appointed_turn=turn,
                                         question_turn=turn)
                events.append({"type": "adviser_appointed", "nation": nation_id,
                               "question": item.directive})
            elif item.directive is not None:
                if not isinstance(item.directive, str) or not item.directive:
                    raise ValueError(f"an empty question for the adviser of '{nation_id}'")
                if item.directive != nation.adviser.question:
                    nation.adviser.question = item.directive
                    nation.adviser.question_turn = turn
                    events.append({"type": "question_set", "nation": nation_id,
                                   "question": item.directive})
        else:
            raise ValueError(f"unknown command action {item.action!r} for '{nation_id}'")


def _retire_generals(state: GameState, events: list[dict]) -> None:
    """Retirement (17.7 step 4): for each nation in sorted order, each general
    in id order who commands no unit is removed (``general_retired``)."""
    for nation_id in sorted(state.nations):
        generals = state.nations[nation_id].generals
        if not generals:
            continue
        commanding = {unit.general for unit in state.units.values()
                      if unit.nation == nation_id and unit.general is not None}
        for general_id in sorted(generals, key=general_sort_key):
            if general_id not in commanding:
                general = generals.pop(general_id)
                events.append({"type": "general_retired", "nation": nation_id,
                               "general": general_id, "name": general.name})


def _apply_fleet(state: GameState, game_map: GameMap, nation_id: str,
                 fleet: dict[str, UnitOrder], events: list[dict]) -> None:
    """A nation's new standing orders for its ships: one ``fleet_order_set``
    per distinct order, ships sorted by id, events by their first ship id."""
    if not fleet:
        return
    if state.ships is None:
        raise ValueError(f"'{nation_id}' gave fleet orders in a game without navy")
    groups: dict[tuple[str, str | None], list[str]] = {}
    for ship_id in sorted(fleet, key=ship_sort_key):
        order = fleet[ship_id]
        ship = state.ships.get(ship_id)
        if ship is None or ship.nation != nation_id:
            raise ValueError(
                f"orders for '{nation_id}' name ship '{ship_id}', "
                f"which is not one of its ships in this state")
        if order.type == "move":
            if order.target not in game_map.sea_zones:
                raise ValueError(
                    f"move order for '{ship_id}' to {order.target!r}, which is not a sea zone")
            ship.order = UnitOrder("move", order.target)
        elif order.type == "hold":
            ship.order = UnitOrder("hold")
        else:
            raise ValueError(f"unknown order type {order.type!r} for '{ship_id}'")
        groups.setdefault((ship.order.type, ship.order.target), []).append(ship_id)
    # Ships were taken in id order, so insertion order is first-ship order.
    for (order_type, target), ship_ids in groups.items():
        events.append({"type": "fleet_order_set", "nation": nation_id, "ships": ship_ids,
                       "order": UnitOrder(order_type, target).to_dict()})


def _apply_landings(state: GameState, seen: GameState, game_map: GameMap,
                    catalog: Catalog, nation_id: str, valid: ValidOrders,
                    bombed_dead: set[str]) -> None:
    """Check a nation's landings against ``plan_landing`` on the state its
    leader saw, and set the landing units to ``hold``."""
    if not valid.landings:
        return
    if state.ships is None:
        raise ValueError(f"'{nation_id}' ordered landings in a game without navy")
    planned, refused = plan_landing(
        seen, game_map, catalog, nation_id,
        {unit_id: landing[0] for unit_id, landing in valid.landings.items()})
    if refused:
        unit_id = min(refused, key=unit_sort_key)
        raise ValueError(f"'{nation_id}' cannot land '{unit_id}': {refused[unit_id]}")
    if planned != valid.landings:
        raise ValueError(
            f"the landings of '{nation_id}' are not the ones plan_landing gives")
    for unit_id in sorted(valid.landings, key=unit_sort_key):
        if unit_id in valid.unit_orders:
            raise ValueError(f"'{unit_id}' has both a landing and a standing order")
        unit = state.units.get(unit_id)
        if unit is None and unit_id in bombed_dead:
            continue                       # its ship still sails (contracts 15.6)
        unit.order = UnitOrder("hold")


def _checked_allocation(state: GameState, catalog: Catalog, nation_id: str,
                        research: dict[str, int]) -> dict[str, int]:
    """The allocation an order sets: only entries above 0, sorted. Anything
    validation would reject raises ValueError (a bug in the caller)."""
    tech = state.nations[nation_id].tech or {}
    allocation: dict[str, int] = {}
    for fid in sorted(research):
        points = research[fid]
        if fid not in catalog.tech:
            raise ValueError(f"'{nation_id}' ordered research in unknown field '{fid}'")
        if isinstance(points, bool) or not isinstance(points, int) or points < 0:
            raise ValueError(
                f"'{nation_id}' ordered {points!r} points of {fid} research")
        if points > 0 and tech.get(fid, TechState()).level >= len(catalog.tech[fid].levels):
            raise ValueError(f"'{nation_id}' ordered research in {fid}, which is finished")
        if points > 0:
            allocation[fid] = points
    return allocation


def _spend_research(state: GameState, catalog: Catalog, nation_id: str,
                    events: list[dict]) -> None:
    """The standing allocation, field by field in sorted order, each taking
    ``min(allocation, points left)`` into the field's progress. The research
    grant (contracts 13.12) then goes to one field, chosen on the progress
    before the spending. One ``research`` event when any field gained."""
    nation = state.nations[nation_id]
    grant = catalog.rule("research_grant")
    favoured = grant_field(catalog, nation.tech, nation.research) if grant else None
    spent: dict[str, int] = {}
    for fid in sorted(nation.research or {}):
        if fid not in catalog.tech:
            continue
        level = nation.tech.setdefault(fid, TechState())
        if level.level >= len(catalog.tech[fid].levels):
            continue
        take = min(nation.research[fid], max(0, nation.production_points))
        if take <= 0:
            continue
        nation.production_points -= take
        level.progress += take
        spent[fid] = take
    event = {"type": "research", "nation": nation_id, "spent": spent}
    if favoured is not None:
        nation.tech.setdefault(favoured, TechState()).progress += grant
        event["grant"] = {favoured: grant}
    if spent or favoured is not None:
        events.append(event)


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
               nation_id: str, targets: list[str], events: list[dict],
               tech_on: bool = False) -> None:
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
    radius = (recon_radius(catalog, nation.tech)
              if tech_on and "aviation" in catalog.tech else None)
    for region_id in targets:
        # With navy in play a mission may go to a sea zone, and shows it alone
        # (contracts 15.7): its event has no radius.
        zone = state.ships is not None and region_id in game_map.sea_zones
        if region_id not in game_map.regions and not zone:
            raise ValueError(f"recon of unknown region '{region_id}'")
        if cost > nation.production_points:
            raise ValueError(
                f"'{nation_id}' cannot pay {cost} for recon: "
                f"it has {nation.production_points} production points")
        nation.production_points -= cost
        event = {"type": "recon", "nation": nation_id, "region": region_id,
                 "cost": cost}
        if radius is not None and not zone:
            event["radius"] = radius
        events.append(event)


# Buildings a bomb can hit, in the order it takes them (contracts 14.3).
BOMB_TARGETS = ("factory", "rail", "fort")
NAVAL_BOMB_TARGETS = ("factory", "rail", "port", "fort")     # navy in play (15.6)


def _pay_bombing(state: GameState, game_map: GameMap, catalog: Catalog, nation_id: str,
                 targets: list[str], events: list[dict], tech_on: bool,
                 bombed_dead: set[str]) -> None:
    """Fly a nation's bombing missions in order (contracts 14.3). Each pays
    ``bomb_cost``, takes a level from the first of factory, rail, fort (with
    navy in play factory, rail, port, fort) in the region, and (with
    ``bomb_unit_damage`` above 0) strength from every unit of the region's
    owner there; a unit at 0 is destroyed."""
    if not targets:
        return
    if not tech_on:
        raise ValueError(f"'{nation_id}' ordered bombing in a game without tech")
    nation = state.nations[nation_id]
    limit = bomb_missions(catalog, nation.tech)
    if len(targets) > limit:
        raise ValueError(
            f"'{nation_id}' ordered {len(targets)} bombing missions; the limit is {limit}")
    cost = int(catalog.rule("bomb_cost"))
    reach = int(catalog.rule("bomb_range"))
    damage = max(0, round(bomb_unit_damage(catalog, nation.tech) * 10))   # tenths
    mine = {rid for rid, held in state.owners.items() if held == nation_id}
    flown: set[str] = set()
    for region_id in targets:
        if region_id not in game_map.regions:
            raise ValueError(f"bombing of unknown region '{region_id}'")
        owner = state.owners.get(region_id)
        if owner is None or owner == nation_id:
            raise ValueError(
                f"'{nation_id}' ordered bombing of '{region_id}', which is not an enemy region")
        distance = region_distance(game_map, mine, region_id)
        if distance is None or distance > reach:
            raise ValueError(
                f"'{nation_id}' ordered bombing of '{region_id}', which is out of range")
        if region_id in flown:
            raise ValueError(f"'{nation_id}' ordered bombing of '{region_id}' twice")
        flown.add(region_id)
        if cost > nation.production_points:
            raise ValueError(
                f"'{nation_id}' cannot pay {cost} for bombing: "
                f"it has {nation.production_points} production points")
        nation.production_points -= cost

        building, level = None, None
        here = state.buildings.get(region_id, {})
        for kind in BOMB_TARGETS if state.ships is None else NAVAL_BOMB_TARGETS:
            if here.get(kind, 0) > 0:
                building = kind
                level = here[kind] - 1
                if level > 0:
                    here[kind] = level
                else:
                    del here[kind]
                    if not here:
                        state.buildings.pop(region_id, None)
                break

        hit: list[str] = []
        lost = 0
        dead = []
        if damage > 0:
            for unit_id in sorted(state.units, key=unit_sort_key):
                unit = state.units[unit_id]
                if unit.region != region_id or unit.nation != owner or unit.strength <= 0:
                    continue
                have = round(unit.strength * 10)
                taken = min(damage, have)
                unit.strength = round((have - taken) / 10, 1)
                hit.append(unit_id)
                lost += taken
                if have - taken <= 0:
                    dead.append(unit)
        events.append({"type": "bombing", "nation": nation_id, "target": owner,
                       "region": region_id, "building": building, "level": level,
                       "units": hit, "strength": round(lost / 10, 1)})
        for unit in dead:
            events.append({"type": "unit_destroyed", "unit": unit.id,
                           "nation": unit.nation, "unit_type": unit.type,
                           "region": unit.region, "cause": "bombing"})
            del state.units[unit.id]
            bombed_dead.add(unit.id)


def _pay_constructions(state: GameState, catalog: Catalog, settings: Settings,
                       nation_id: str, items: list[tuple[str, str]],
                       events: list[dict], resources: bool = False,
                       cut: set[str] | None = None,
                       game_map: GameMap | None = None) -> None:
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
        if building.coastal and (game_map is None or not is_coastal(game_map, region_id)):
            raise ValueError(
                f"'{nation_id}' ordered a {kind} in '{region_id}', which is not on the coast")
        if cut and region_id in cut:
            raise ValueError(
                f"'{nation_id}' ordered a {kind} in '{region_id}', which is cut off "
                f"from its capital")
        if any(item.region == region_id for item in state.construction_queue):
            raise ValueError(f"'{region_id}' already has a construction in the queue")
        if state.buildings.get(region_id, {}).get(kind, 0) >= building_max_level(
                catalog, state.nations[nation_id], kind):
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
                      events: list[dict],
                      stranded: frozenset[str] = frozenset()) -> None:
    """Recovery with the economy on (contracts 10.6 step 5): each unit pays
    for the tenths it regains from its nation's pool, in unit-id order across
    all nations. Units in ``stranded`` (out of supply after movement,
    contracts 12.5 step 5) do not recover and pay nothing."""
    gain = catalog.rules["recovery_per_turn"]
    rate = int(catalog.rule("recovery_manpower_per_strength"))
    regained: dict[str, int] = {}      # nation -> tenths regained
    paid: dict[str, int] = {}          # nation -> men paid
    for unit_id in sorted(state.units, key=unit_sort_key):
        unit = state.units[unit_id]
        if (unit_id in fought or unit_id in stranded
                or state.owners.get(unit.region) != unit.nation):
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
# Supply (contracts 12.5 steps 4 and 6)
# ---------------------------------------------------------------------------

def _supply_events(state: GameState, start_cut: dict[str, set[str]],
                   end_cut: dict[str, set[str]], events: list[dict]) -> None:
    """Per nation in sorted order: ``supply_cut`` for the regions it owns
    that are cut off now and were not cut off (or not its own) at the start
    of the turn, then ``supply_restored`` for the regions it owns that were
    cut off at the start and are connected now. Each only when not empty."""
    for nation_id in sorted(state.nations):
        before = start_cut.get(nation_id, set())
        now = end_cut.get(nation_id, set())
        newly_cut = sorted(now - before)
        restored = sorted(region_id for region_id in before
                          if state.owners.get(region_id) == nation_id
                          and region_id not in now)
        if newly_cut:
            events.append({"type": "supply_cut", "nation": nation_id,
                           "regions": newly_cut})
        if restored:
            events.append({"type": "supply_restored", "nation": nation_id,
                           "regions": restored})


def _attrition(state: GameState, catalog: Catalog, stranded: frozenset[str],
               events: list[dict]) -> None:
    """Each unit out of supply after movement loses ``supply_attrition``
    strength, in tenths, in unit-id order; a unit at 0 is destroyed. Per
    nation in sorted order: one ``attrition`` event if any of its units lost
    strength, then a ``unit_destroyed`` (cause ``attrition``) per destroyed
    unit in unit-id order."""
    loss = max(0, round(catalog.rule("supply_attrition") * 10))
    if loss <= 0:
        return
    hit: dict[str, list[str]] = {}         # nation -> ids that lost strength
    lost: dict[str, int] = {}              # nation -> tenths lost
    dead: dict[str, list] = {}             # nation -> destroyed units
    for unit_id in sorted(stranded, key=unit_sort_key):
        unit = state.units.get(unit_id)
        if unit is None or unit.strength <= 0:
            continue
        have = round(unit.strength * 10)
        taken = min(loss, have)
        if taken <= 0:
            continue
        unit.strength = round((have - taken) / 10, 1)
        hit.setdefault(unit.nation, []).append(unit_id)
        lost[unit.nation] = lost.get(unit.nation, 0) + taken
        if have - taken <= 0:
            dead.setdefault(unit.nation, []).append(unit)
    for nation_id in sorted(hit):
        gone = dead.get(nation_id, [])
        events.append({"type": "attrition", "nation": nation_id,
                       "units": hit[nation_id],
                       "strength": round(lost[nation_id] / 10, 1),
                       "destroyed": [unit.id for unit in gone]})
        for unit in gone:
            events.append({"type": "unit_destroyed", "unit": unit.id,
                           "nation": unit.nation, "unit_type": unit.type,
                           "region": unit.region, "cause": "attrition"})
            del state.units[unit.id]


def _recover_ships(state: GameState, game_map: GameMap, catalog: Catalog,
                   fought: set[str]) -> None:
    """Right after attrition (contracts 15.6 step 5): each ship that was not
    in a sea battle and is in a zone beside one of its nation's ports, as they
    stand after movement, regains ``ship_recovery``, in tenths, up to its
    maximum. Free, and without an event."""
    gain = round(catalog.rule("ship_recovery") * 10)
    havens = {nation_id: port_zones(state, game_map, nation_id)
              for nation_id in sorted(state.nations)}
    for ship_id in sorted(state.ships, key=ship_sort_key):
        ship = state.ships[ship_id]
        if ship_id in fought or ship.zone not in havens.get(ship.nation, ()):
            continue
        most = round(catalog.ships[ship.type].max_strength * 10)
        have = round(ship.strength * 10)
        if have < most:
            ship.strength = round(min(most, have + gain) / 10, 1)


# ---------------------------------------------------------------------------
# Step 4: production
# ---------------------------------------------------------------------------

def _produce(state: GameState, game_map: GameMap, catalog: Catalog,
             events: list[dict], end_cut: dict[str, set[str]] | None = None) -> None:
    """Units, in queue order. With supply in play (``end_cut``, contracts
    12.5 step 7) an item whose city is cut off for its nation after movement
    does not count down and writes ``build_delayed`` with reason
    ``cut_off`` every turn it waits; one whose city was captured is lost
    first, as always. A finished ship (naval step) appears in the first of
    its region's zones, whatever is there; the port it was ordered at is not
    looked at again."""
    end_cut = end_cut or {}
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
        if item.region in end_cut.get(item.nation, ()):
            events.append({"type": "build_delayed", "nation": item.nation,
                           "unit_type": item.unit_type, "region": item.region,
                           "reason": "cut_off"})
            waiting.append(item)
            continue
        item.turns_left = max(0, item.turns_left - 1)
        if item.turns_left > 0:
            waiting.append(item)
            continue
        if item.unit_type in catalog.ships:
            ship = state.new_ship(item.nation, item.unit_type,
                                  game_map.zones_of(item.region)[0], catalog)
            events.append({"type": "ship_built", "nation": ship.nation, "ship": ship.id,
                           "ship_type": ship.type, "region": item.region,
                           "zone": ship.zone})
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


def _advance_construction(state: GameState, events: list[dict],
                          end_cut: dict[str, set[str]] | None = None) -> None:
    """The construction queue, after the units (contracts 10.6 step 6): each
    item counts down, items queued this turn included; at zero the region's
    level of that kind goes up by one and the item leaves the queue. With
    supply in play an item whose region is cut off after movement waits
    without counting down and writes nothing (contracts 12.5 step 7)."""
    end_cut = end_cut or {}
    waiting = []
    for item in state.construction_queue:
        if item.region in end_cut.get(item.nation, ()):
            waiting.append(item)
            continue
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
                    economy: bool, resources: bool, events: list[dict],
                    end_cut: dict[str, set[str]] | None = None,
                    tech_on: bool = False,
                    sea: dict[str, str] | None = None) -> None:
    """With supply in play (``end_cut``) regions cut off after movement pay
    nothing (contracts 12.5 step 8). With navy in play (``sea``, the control
    of the sea after the naval phase) buildings with ``income`` pay it per
    level, except a blockaded region's coastal buildings (contracts 16.5)."""
    end_cut = end_cut or {}
    paying = (economy and sea is not None and state.ships is not None
              and any(kind.income > 0 for kind in catalog.buildings.values()))
    blocked = blockaded_ports(state, game_map, catalog, sea) if paying else {}
    for nation_id in sorted(state.nations):
        cut = end_cut.get(nation_id, set())
        held = [region_id for region_id in sorted(state.owners)
                if state.owners[region_id] == nation_id and region_id in game_map.regions
                and region_id not in cut]
        amount = sum(game_map.regions[region_id].resources.get("production", 0)
                     for region_id in held)
        nation = state.nations[nation_id]
        event = {"type": "income", "nation": nation_id, "amount": amount}
        if economy:
            # Factories add points; every held region yields men (10.6 step 7).
            amount += sum(factory_production(catalog, state.buildings.get(region_id, {}))
                          for region_id in held)
            ports = 0
            if paying:
                # Port income (16.5), before the industry bonus.
                shut = set(blocked.get(nation_id, []))
                for region_id in held:
                    for kind, level in sorted(state.buildings.get(region_id, {}).items()):
                        building = catalog.buildings.get(kind)
                        if building is None or building.income <= 0:
                            continue
                        if building.coastal and region_id in shut:
                            continue
                        ports += building.income * level
                amount += ports
            men = sum(int(region_manpower(game_map, catalog, region_id))
                      for region_id in held)
            if tech_on:
                # The industry bonus, from the levels in the state resolved.
                amount = amount * production_pct(catalog, nation.tech) // 100
            event["amount"] = amount
            event["manpower"] = men
            if paying:
                event["ports"] = ports
                event["blockaded"] = list(blocked.get(nation_id, []))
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
# Research (contracts 13.6 step 5): after income, before victory
# ---------------------------------------------------------------------------

def _research_step(state: GameState, catalog: Catalog, rng, date: str,
                   events: list[dict]) -> None:
    """Breakthroughs. Prices are taken at ``date``, the input state's. A draw
    is made only for a field whose progress has reached its price, nations
    and fields in sorted order, so the stream is fixed. At most one level a
    field a turn; a field that tops out has its progress set to 0 and leaves
    the allocation."""
    chance = catalog.rule("tech_breakthrough_chance")
    certain = pct(catalog.rule("tech_certain_mult"))
    for nation_id in sorted(state.nations):
        nation = state.nations[nation_id]
        for fid in sorted(catalog.tech):
            level = nation.tech.setdefault(fid, TechState())
            price = next_price(catalog, fid, level.level, date)
            if price is None or level.progress < price:
                continue
            draw = rng.random()
            if not (draw < chance or level.progress * 100 >= price * certain):
                continue
            level.level += 1
            level.progress -= price
            events.append({"type": "tech_breakthrough", "nation": nation_id,
                           "field": fid, "level": level.level})
            if level.level >= len(catalog.tech[fid].levels):
                level.progress = 0
                if nation.research is not None:
                    nation.research.pop(fid, None)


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


def _peace_values(state: GameState, catalog: Catalog, settings: Settings,
                  orders: dict) -> dict[str, str | None]:
    """Each nation's ``peace`` order, checked as validation checks it (18.4):
    a value it would refuse raises ``ValueError``."""
    values: dict[str, str | None] = {}
    for nation_id in sorted(state.nations):
        valid = orders.get(nation_id)
        value = None if valid is None else valid.peace
        if value is not None:
            if not settings.peace:
                raise ValueError(
                    f"'{nation_id}' gave a peace order in a game without peace")
            try:
                normal = normalize_peace(value)
            except ValueError:
                normal = None
            if normal != value:
                raise ValueError(f"'{nation_id}' gave the peace order {value!r}")
            if value == "offer_peace":
                earliest = catalog.rule("peace_earliest_turn")
                if state.turn + 1 < earliest:
                    raise ValueError(
                        f"'{nation_id}' offered peace in turn {state.turn + 1}, "
                        f"before turn {earliest}")
            elif value == "accept" and not any(
                    other != nation_id for other in (state.peace_offers or {})):
                raise ValueError(f"'{nation_id}' accepted an offer nobody made")
        values[nation_id] = value
    return values


def _agreed(state: GameState, settings: Settings, deal) -> TurnResult:
    """Step 0's agreement (18.5): nothing happens but the end of the war."""
    new = state.copy()
    new.turn = state.turn + 1
    new.date = add_months(state.date, settings.months_per_turn)
    new.status = "finished"
    new.peace_offers = {}
    new.outcome = {
        "type": deal.kind,
        "winner": deal.winner,
        "by": deal.by,
        "turn": new.turn,
        "strength": strength_summary(new),
    }
    events = [{"type": "peace_agreed", "kind": deal.kind, "by": deal.by},
              {"type": "game_over", "outcome": copy.deepcopy(new.outcome)}]
    return TurnResult(state=new, events=events)


def _check_victory(state: GameState, game_map: GameMap, catalog: Catalog,
                   settings: Settings, new_turn: int, events: list[dict]) -> None:
    # A nation "holds the other's capital" when it owns that region.
    holders = [
        nation.id for nation in sorted(game_map.nations, key=lambda nation: nation.id)
        if state.owners.get(game_map.nation(game_map.enemy_of(nation.id)).capital) == nation.id
    ]
    by = None
    if len(holders) >= 2:
        outcome_type, winner = "mutual_capture", None
    elif len(holders) == 1:
        outcome_type, winner = "capital_capture", holders[0]
    elif settings.collapse and collapsed(state.collapse, catalog):
        down = collapsed(state.collapse, catalog)
        if len(down) >= 2:
            outcome_type, winner, by = "mutual_collapse", None, None
        else:
            outcome_type, by = "collapse", down[0]
            winner = game_map.enemy_of(by)
    elif new_turn >= settings.max_turns:
        outcome_type, winner = "era_end", None
    else:
        return
    state.outcome = {"type": outcome_type, "winner": winner}
    if outcome_type in OUTCOME_TYPES:
        state.outcome["by"] = by
    state.outcome["turn"] = new_turn
    state.outcome["strength"] = strength_summary(state)
    state.status = "finished"
    events.append({"type": "game_over", "outcome": copy.deepcopy(state.outcome)})
