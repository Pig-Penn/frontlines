"""Fog of war: what each nation sees and remembers (docs/contracts.md section 7).

``fog.py`` decides what each nation sees and remembers; ``briefing.py`` is
still the one place where a leader's view is filtered, using what this module
computes. Standard library only. Every function is deterministic and leaves
its inputs alone: it reads ``state``, ``game_map``, ``catalog`` and ``prev``
and builds new lists and dicts.

- ``visible_regions``: every region a nation owns, every region within the
  ``sight`` of one of its units (steps across the map's neighbor graph,
  ignoring ownership; a unit's own region is 0 steps), and every region
  within ``recon_radius`` steps of a recon target it paid for.
- ``recon_coverage``: the regions within ``recon_radius`` steps of the
  targets.
- ``update_beliefs``: the ``beliefs`` dict of a turn file (contracts 7.5),
  computed from the previous turn file's beliefs, the new state and the
  events of the turn that produced it.

Choices made where section 7 is silent:

- Region ids in ``visible`` and ``recon`` are sorted as plain strings, as the
  engine sorts them everywhere else (``r100`` sorts before ``r11``; the maps
  in use number regions with two digits up to 99, where the two orders
  agree).
- A unit type missing from the catalog (never the case in a valid game) has
  sight 1. A recon target that is not a region on the map covers nothing.
- An entry carried over from the previous beliefs is copied as it was, with
  no field changed. An entry that cannot be read (not an object, no valid
  unit id, no region string, no whole-number ``seen_turn``) is dropped rather than raising: it
  can only come from a hand-edited file, and losing a memory is harmless.
- "Enemy" is every nation other than the one whose beliefs these are.

Phase 4 stage A (contracts 10.7): with ``settings.economy`` on, each nation's
beliefs gain ``buildings``, ``[{"region", "buildings": {kind: level},
"seen_turn"}]`` sorted by region id, for enemy regions only: the current
buildings of each one in view that has any, and earlier entries for regions
out of view, kept unchanged until the region becomes the nation's or the
sighting is more than ``memory_turns`` old. A region in view with nothing in
it has no entry (and so drops an earlier one). Unreadable earlier entries are
dropped, as for units. With the economy off the key is absent.

Phase 5 stage A (contracts 13.7): with tech in play (``tech.uses_tech``),
each nation's beliefs gain ``enemy_tech_min``, ``{field: {"level",
"seen_turn"}}`` sorted by field, ``{}`` until something is seen. Every enemy
unit seen in the new state raises each field its type ``requires`` to that
level when higher, with ``seen_turn`` the state's turn. Earlier entries carry
over forever (``memory_turns`` does not apply) and never fall; an unreadable
one, or one for a field the catalog does not have, is dropped. Without tech
in play the key is absent.

Phase 5 stage B (contracts 14.3.2, 14.4), with tech in play:

- A ``recon`` event with a ``radius`` (a whole number, 0 or more) covers that
  many steps; one without it (every event of a stage A or tech-off run)
  covers the catalog's ``recon_radius``, so nothing changes there.
- A ``bombing`` event raises the bombed nation's (the event's ``target``)
  ``enemy_tech_min`` to the first level that gives a bombing mission
  (aviation 2), or, when the event names units that lost strength, to the
  first level that gives ``bomb_unit_damage`` (aviation 3); ``seen_turn`` is
  the state's turn, and an equal level keeps its first sighting. The levels
  come from the catalog (``bombing_gates``), not from the bomber.
- The bomber's ``buildings`` beliefs treat each region it bombed as in view
  for buildings only (never for units or ``visible``): the entry becomes the
  region's buildings in the new state, or is dropped when nothing is left
  there or the region is no longer the enemy's.

The naval step (contracts 15.7), with navy in play (``naval.uses_navy``); the
two keys are absent otherwise:

- ``visible_zones`` (sorted) is every sea zone the nation sees: where it has a
  ship, beside its ports, where it flew recon this turn and where it fought a
  sea battle this turn, also when it was beaten and fell back. An own coast
  without a port sees no zone, and a zone never shows its neighbours.
- ``enemy_ships``, ``[{"id", "type", "zone", "strength", "seen_turn"}]`` by
  ship id, is kept and dropped by the rules of ``enemy_units``, with
  ``ship_sunk`` in place of ``unit_destroyed``.
- A recon event that names a zone covers that zone and no region.

The naval step's stage B (contracts 16.8) needs no code here. An island is a
region with no neighbours, so land steps never reach it: it sees only itself,
no unit's sight or recon radius covers it from elsewhere, and a recon aimed at
it shows it alone. A ``battle`` event's ``bombard`` is never read here, so the
shells reveal nothing of the ships' zone; the briefing shows it with the
battle. The ``income`` event is not read either.

Phase 7 stage B (contracts 19.6): ``update_beliefs`` reads the catalog merged
with the new state's designs (``designs.with_designs``), so a design unit's
sight and its base's ``requires`` (for ``enemy_tech_min``) are read as for any
type. With fog on and designs in play each nation's beliefs gain
``enemy_designs``, after the other keys: ``[{"id", "name", "base", "attack",
"defense", "speed", "max_strength", "seen_turn"}]`` by number, an enemy design
added the first time a unit of its type is in ``enemy_units`` with
``seen_turn`` the state's turn, its stats the design's, and kept for the rest
of the game with its first ``seen_turn`` (memory or not; whether the enemy
retired it is not known). An earlier entry that cannot be read (not an object,
no design id, no whole-number ``seen_turn``) is dropped.
"""

from __future__ import annotations

import copy

from .designs import by_number, is_design_id, uses_designs, with_designs
from .model import Catalog, GameMap, GameState, Settings, ship_sort_key, unit_sort_key
from .naval import port_zones, uses_navy
from .tech import uses_tech


def _within(game_map: GameMap, start: str, steps: int) -> set[str]:
    """Every region at most ``steps`` steps from ``start`` (``start`` included)."""
    if start not in game_map.regions or steps < 0:
        return set()
    reached = {start}
    frontier = [start]
    for _ in range(steps):
        following = []
        for region_id in frontier:
            for neighbor in sorted(game_map.regions[region_id].neighbors):
                if neighbor not in reached and neighbor in game_map.regions:
                    reached.add(neighbor)
                    following.append(neighbor)
        if not following:
            break
        frontier = following
    return reached


def recon_coverage(game_map: GameMap, catalog: Catalog,
                   recon_targets: list[str], radius: int | None = None) -> set[str]:
    """Every region within ``radius`` steps of one of the targets; None (the
    default) means the catalog's ``recon_radius`` (stage B, contracts 14.3.2)."""
    if radius is None:
        radius = int(catalog.rule("recon_radius"))
    covered: set[str] = set()
    for target in recon_targets:
        if isinstance(target, str):
            covered |= _within(game_map, target, radius)
    return covered


def visible_regions(state: GameState, game_map: GameMap, catalog: Catalog,
                    nation_id: str, recon_targets: list[str]) -> set[str]:
    """The regions ``nation_id`` sees in ``state`` (contracts 7.1)."""
    visible = {region_id for region_id, owner in state.owners.items()
               if owner == nation_id and region_id in game_map.regions}
    looked: set[tuple[str, int]] = set()
    for unit in state.units_of(nation_id):
        unit_type = catalog.units.get(unit.type)
        sight = unit_type.sight if unit_type is not None else 1
        if (unit.region, sight) in looked:
            continue
        looked.add((unit.region, sight))
        visible |= _within(game_map, unit.region, sight)
    visible |= recon_coverage(game_map, catalog, recon_targets)
    return visible


def visible_zones(state: GameState, game_map: GameMap, nation_id: str,
                  recon_targets: list[str]) -> set[str]:
    """The sea zones ``nation_id`` sees in ``state`` (contracts 15.7): those
    with a ship of its own, those beside its ports and the ``recon_targets``
    that are zones (``update_beliefs`` adds those of its sea battles). Empty without navy in play."""
    if state.ships is None:
        return set()
    visible = {ship.zone for ship in state.ships_of(nation_id)}
    visible |= port_zones(state, game_map, nation_id)
    visible |= {target for target in recon_targets if isinstance(target, str)}
    return visible & set(game_map.sea_zones)


def _recon_targets(events: list[dict], nation_id: str) -> list[str]:
    """The regions this nation flew recon over, in event order."""
    return [event.get("region") for event in events
            if isinstance(event, dict) and event.get("type") == "recon"
            and event.get("nation") == nation_id and isinstance(event.get("region"), str)]


def _battle_zones(events: list[dict], nation_id: str) -> list[str]:
    """The zones of the sea battles this nation fought, in event order."""
    return [event.get("zone") for event in events
            if isinstance(event, dict) and event.get("type") == "sea_battle"
            and isinstance(event.get("ships"), dict) and nation_id in event["ships"]
            and isinstance(event.get("zone"), str)]


def event_radius(event: dict) -> int | None:
    """A recon event's ``radius`` (stage B) when it is a whole number of 0 or
    more, else None (the catalog's ``recon_radius``)."""
    radius = event.get("radius")
    if isinstance(radius, int) and not isinstance(radius, bool) and radius >= 0:
        return radius
    return None


def _recon_covered(game_map: GameMap, catalog: Catalog, events: list[dict],
                   nation_id: str) -> set[str]:
    """Every region this nation's recon events covered, each with its own
    ``radius`` when it has one."""
    covered: set[str] = set()
    for event in events:
        if (isinstance(event, dict) and event.get("type") == "recon"
                and event.get("nation") == nation_id and isinstance(event.get("region"), str)):
            covered |= recon_coverage(game_map, catalog, [event["region"]],
                                      event_radius(event))
    return covered


def bombing_gates(catalog: Catalog) -> tuple[tuple[str, int] | None, tuple[str, int] | None]:
    """The first ``(field, level)`` that gives a bombing mission and the first
    that gives ``bomb_unit_damage``, fields in sorted order; None for one the
    catalog does not have. The default catalog: aviation 2 and aviation 3."""
    missions = damage = None
    for field_id in sorted(catalog.tech):
        for index, level in enumerate(catalog.tech[field_id].levels, start=1):
            if missions is None and level.bomb_missions > 0:
                missions = (field_id, index)
            if damage is None and level.bomb_unit_damage > 0:
                damage = (field_id, index)
    return missions, damage


def _bombings(events: list[dict]) -> list[dict]:
    """The readable ``bombing`` events (stage B), in order."""
    return [event for event in events
            if isinstance(event, dict) and event.get("type") == "bombing"
            and isinstance(event.get("nation"), str) and isinstance(event.get("region"), str)]


def _readable_entry(entry: object, place: str = "region", sort_key=unit_sort_key) -> bool:
    """Whether an earlier ``enemy_units`` entry can be read; with ``place``
    "zone" and ``ship_sort_key``, an ``enemy_ships`` entry."""
    if not isinstance(entry, dict):
        return False
    unit_id = entry.get("id")
    seen_turn = entry.get("seen_turn")
    if not isinstance(unit_id, str) or not isinstance(entry.get(place), str) \
            or isinstance(seen_turn, bool) or not isinstance(seen_turn, int):
        return False
    try:
        sort_key(unit_id)
    except ValueError:
        return False
    return True


def update_beliefs(prev: dict | None, state: GameState, game_map: GameMap,
                   catalog: Catalog, settings: Settings,
                   events: list[dict]) -> dict:
    """The beliefs dict (contracts 7.5) for ``state``.

    ``prev`` is the previous turn file's ``beliefs`` (None or ``{}`` for no
    memory); ``events`` are the events of the turn that produced ``state``
    (``[]`` for turn 0). Returns ``{}`` when ``settings.fog`` is false."""
    if not settings.fog:
        return {}
    catalog = with_designs(catalog.for_settings(settings), state)   # 13.2, 19.3
    prev = prev if isinstance(prev, dict) else {}
    events = events if isinstance(events, list) else []
    memory = int(catalog.rule("memory_turns"))
    destroyed = {event.get("unit") for event in events
                 if isinstance(event, dict) and event.get("type") == "unit_destroyed"
                 and isinstance(event.get("unit"), str)}

    beliefs: dict[str, dict] = {}
    for nation_id in sorted(state.nations):
        recon = _recon_covered(game_map, catalog, events, nation_id)
        visible = visible_regions(state, game_map, catalog, nation_id, []) | recon

        known: dict[str, dict] = {}
        for unit_id in sorted(state.units, key=unit_sort_key):
            unit = state.units[unit_id]
            if unit.nation != nation_id and unit.region in visible:
                known[unit_id] = {
                    "id": unit.id, "type": unit.type, "region": unit.region,
                    "strength": float(unit.strength), "seen_turn": state.turn,
                }

        earlier = prev.get(nation_id)
        earlier = earlier.get("enemy_units") if isinstance(earlier, dict) else None
        for entry in earlier if isinstance(earlier, list) else []:
            if not _readable_entry(entry):
                continue
            unit_id = entry["id"]
            if (unit_id in known                         # seen now: the fresh entry wins
                    or unit_id in destroyed               # its destruction was seen
                    or entry.get("region") in visible     # its region is in view without it
                    or state.turn - entry["seen_turn"] > memory):   # too old
                continue
            known[unit_id] = copy.deepcopy(entry)

        beliefs[nation_id] = {
            "visible": sorted(visible),
            "recon": sorted(recon),
            "enemy_units": [known[unit_id] for unit_id in sorted(known, key=unit_sort_key)],
        }
        if settings.economy:
            previous = prev.get(nation_id)
            previous = previous.get("buildings") if isinstance(previous, dict) else None
            # Stage B (contracts 14.4): the bomber sees its targets' buildings.
            bombed = {event["region"] for event in _bombings(events)
                      if event["nation"] == nation_id} if uses_tech(settings) else set()
            beliefs[nation_id]["buildings"] = _building_beliefs(
                previous, state, game_map, nation_id, visible | bombed, memory)
        if uses_tech(settings):
            previous = prev.get(nation_id)
            previous = previous.get("enemy_tech_min") if isinstance(previous, dict) else None
            seen_now = [entry.get("type") for entry in beliefs[nation_id]["enemy_units"]
                        if entry["seen_turn"] == state.turn
                        and isinstance(entry.get("type"), str)]
            beliefs[nation_id]["enemy_tech_min"] = _tech_minimums(
                previous, catalog, seen_now, state.turn,
                _bombing_levels(catalog, events, nation_id))
        if uses_navy(settings):
            previous = prev.get(nation_id)
            previous = previous.get("enemy_ships") if isinstance(previous, dict) else None
            zones = visible_zones(state, game_map, nation_id,
                                  _recon_targets(events, nation_id)
                                  + _battle_zones(events, nation_id))
            beliefs[nation_id]["visible_zones"] = sorted(zones)
            beliefs[nation_id]["enemy_ships"] = _ship_beliefs(
                previous, state, nation_id, zones, events, memory)
        if uses_designs(settings):
            previous = prev.get(nation_id)
            previous = previous.get("enemy_designs") if isinstance(previous, dict) else None
            beliefs[nation_id]["enemy_designs"] = _design_beliefs(
                previous, state, nation_id, beliefs[nation_id]["enemy_units"])
    return beliefs


def _design_beliefs(previous: object, state: GameState, nation_id: str,
                    enemy_units: list[dict]) -> list[dict]:
    """``beliefs[nation]["enemy_designs"]`` (contracts 19.6): the earlier
    entries as they were, plus each enemy design a unit of which is seen now
    for the first time."""
    known: dict[str, dict] = {}
    for entry in previous if isinstance(previous, list) else []:
        if not isinstance(entry, dict):
            continue
        seen_turn = entry.get("seen_turn")
        if (not is_design_id(entry.get("id")) or isinstance(seen_turn, bool)
                or not isinstance(seen_turn, int) or entry["id"] in known):
            continue
        known[entry["id"]] = copy.deepcopy(entry)
    for unit in enemy_units:
        type_id = unit.get("type")
        if unit.get("seen_turn") != state.turn or type_id in known:
            continue
        for other in sorted(state.nations):
            designs = state.nations[other].designs
            if other == nation_id or not designs or type_id not in designs:
                continue
            design = designs[type_id]
            known[type_id] = {
                "id": type_id, "name": design.name, "base": design.base,
                "attack": design.attack, "defense": design.defense,
                "speed": design.speed, "max_strength": design.max_strength,
                "seen_turn": state.turn,
            }
            break
    return [known[key] for key in sorted(known, key=by_number)]


def _ship_beliefs(previous: object, state: GameState, nation_id: str, zones: set[str],
                  events: list[dict], memory: int) -> list[dict]:
    """``beliefs[nation]["enemy_ships"]`` (contracts 15.7): the enemy ships in
    the ``zones`` in view, and the earlier sightings that still stand."""
    known: dict[str, dict] = {}
    for ship in (state.ships or {}).values():
        if ship.nation != nation_id and ship.zone in zones:
            known[ship.id] = {"id": ship.id, "type": ship.type, "zone": ship.zone,
                              "strength": float(ship.strength), "seen_turn": state.turn}
    sunk = {event.get("ship") for event in events
            if isinstance(event, dict) and event.get("type") == "ship_sunk"
            and isinstance(event.get("ship"), str)}
    for entry in previous if isinstance(previous, list) else []:
        if not _readable_entry(entry, "zone", ship_sort_key):
            continue
        if (entry["id"] in known or entry["id"] in sunk or entry["zone"] in zones
                or state.turn - entry["seen_turn"] > memory):
            continue
        known[entry["id"]] = copy.deepcopy(entry)
    return [known[ship_id] for ship_id in sorted(known, key=ship_sort_key)]


def _bombing_levels(catalog: Catalog, events: list[dict],
                    nation_id: str) -> list[tuple[str, int]]:
    """The ``(field, level)`` minimums that bombings of ``nation_id`` show
    (contracts 14.4): the bombing level for each, the unit-damage level for
    one that names units."""
    missions, damage = bombing_gates(catalog)
    levels = []
    for event in _bombings(events):
        if event.get("target") != nation_id:
            continue
        units = event.get("units")
        gate = damage if isinstance(units, list) and units and damage else missions
        if gate is not None:
            levels.append(gate)
    return levels


def _tech_minimums(previous: object, catalog: Catalog, seen_types: list[str],
                   turn: int, shown: list[tuple[str, int]] = ()) -> dict:
    """``beliefs[nation]["enemy_tech_min"]`` (contracts 13.7): the earlier
    minimums, raised by what the enemy unit types seen now require and by
    the ``(field, level)`` pairs bombings showed (stage B)."""
    known: dict[str, dict] = {}
    if isinstance(previous, dict):
        for field_id in sorted(f for f in previous if isinstance(f, str)):
            entry = previous[field_id]
            if field_id not in catalog.tech or not isinstance(entry, dict):
                continue
            level, seen_turn = entry.get("level"), entry.get("seen_turn")
            if (isinstance(level, int) and not isinstance(level, bool) and level > 0
                    and isinstance(seen_turn, int) and not isinstance(seen_turn, bool)):
                known[field_id] = {"level": level, "seen_turn": seen_turn}
    for unit_type in seen_types:
        record = catalog.units.get(unit_type)
        for field_id, level in sorted((record.requires if record is not None else {}).items()):
            if field_id in catalog.tech and level > known.get(field_id, {}).get("level", 0):
                known[field_id] = {"level": level, "seen_turn": turn}
    for field_id, level in shown:
        if field_id in catalog.tech and level > known.get(field_id, {}).get("level", 0):
            known[field_id] = {"level": level, "seen_turn": turn}
    return {field_id: known[field_id] for field_id in sorted(known)}


def _building_beliefs(previous: object, state: GameState, game_map: GameMap,
                      nation_id: str, visible: set[str], memory: int) -> list[dict]:
    """``beliefs[nation]["buildings"]`` (contracts 10.7): what is in each
    enemy region in view now, plus earlier sightings of regions out of view
    that are neither the nation's now nor older than ``memory`` turns."""
    def enemy(region_id: str) -> bool:
        owner = state.owners.get(region_id)
        return owner is not None and owner != nation_id and region_id in game_map.regions

    known: dict[str, dict] = {}
    for region_id in sorted(state.owners):
        if enemy(region_id) and region_id in visible:
            kinds = state.buildings.get(region_id) or {}
            if kinds:
                known[region_id] = {
                    "region": region_id,
                    "buildings": {kind: kinds[kind] for kind in sorted(kinds)},
                    "seen_turn": state.turn,
                }
    for entry in previous if isinstance(previous, list) else []:
        if not _readable_building_entry(entry):
            continue
        region_id = entry["region"]
        if (region_id in known or region_id in visible or not enemy(region_id)
                or state.turn - entry["seen_turn"] > memory):
            continue
        known[region_id] = copy.deepcopy(entry)
    return [known[region_id] for region_id in sorted(known)]


def _readable_building_entry(entry: object) -> bool:
    if not isinstance(entry, dict):
        return False
    seen_turn = entry.get("seen_turn")
    return (isinstance(entry.get("region"), str) and isinstance(entry.get("buildings"), dict)
            and isinstance(seen_turn, int) and not isinstance(seen_turn, bool))
