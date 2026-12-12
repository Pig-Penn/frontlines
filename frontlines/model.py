"""Shared data model: the map, the catalog, the settings and the game state.

Everything here follows docs/contracts.md section 6.1, and the JSON shapes in
sections 3.1 (map), 3.2 (catalog), 3.3 (settings) and 3.4 (state).

Number policy: a unit's ``strength`` is always a float (``10.0``). Every other
number is kept exactly as it was read, so a file written from a loaded object
has the same numbers as the file it came from.

Phase 2 (contracts section 7) adds three things here, each read so that phase
1 files load and write back unchanged:

- ``UnitType.sight`` (default 1 when a catalog record has none). It is always
  written, so a phase 1 catalog gains it on its next write; the shipped
  catalog has it.
- The recon and memory rules (``PHASE2_RULE_DEFAULTS``). They are optional:
  ``Catalog.rule(key)`` falls back to the default when a catalog lacks one,
  and the default is never put into ``Catalog.rules``, so a phase 1 catalog
  round-trips unchanged. When present they must be whole numbers, 0 or more
  (production points are whole numbers, so a recon cost must be too).
- ``Settings.fog`` (default False). ``Settings.to_dict`` writes it only when
  it is true, so a fog-off manifest is byte-identical to phase 1's.

Phase 3 (contracts section 8) adds, in the same way:

- The document limits ``doc_max_count`` and ``doc_max_chars``
  (``PHASE3_RULE_DEFAULTS``, from ``workspace.py``): optional, read with
  ``Catalog.rule``, whole numbers of 1 or more when present.
- ``Settings.memory`` (default False), written only when true, so a manifest
  without it reads as memory off and a memory-off manifest is phase 2's.

Geography (contracts section 9) adds three optional map fields: ``sea``,
``rivers`` and ``features``. ``GameMap.to_dict`` writes each only when it
differs from its default, so a flat map is written byte for byte as before.
It also adds two river rules (``GEOGRAPHY_RULE_DEFAULTS``, contracts 9.3):
optional, read with ``Catalog.rule``, numbers of 0 or more when present.

Phase 4 stage C (contracts 12.1, 12.3) adds ``Settings.supply`` (written only
when on; refused without the economy), its two rules
(``SUPPLY_RULE_DEFAULTS``: optional, numbers of 0 or more) and
``GameState.supply`` / ``GameState.cut_off`` (the ``cut_off`` key is written
only when supply is on). The graph code is in ``supply.py``.

The naval step (contracts 15.2, 15.3) adds ``Settings.navy`` (written only
when on; refused without the economy and supply), ``ShipType`` and
``Catalog.ships``, ``BuildingType.coastal``, two rules
(``NAVAL_RULE_DEFAULTS``) and ``Ship`` with ``GameState.ships``,
``next_ship_seq`` and ``sea_control`` (all three written only when ``ships``
is not None). ``sea_control`` is stored the way ``cut_off`` is: the setup and
the engine fill it in for the turn file, and no rule ever reads it.
``Catalog.buildable`` looks up what a queue item's ``unit_type`` names, a unit
type or a ship type.

Phase 6 stage A (contracts 17.1, 17.2) adds, in the same way:

- ``Settings.command``, ``command_nations`` and ``command_paid`` (written only
  when command is on, ``command_paid`` only when it is also not empty).
- Five rules (``COMMAND_RULE_DEFAULTS``): optional, whole numbers, removed by
  ``Catalog.for_settings`` with command off.
- ``General``, ``Unit.general``, ``NationState.generals`` and
  ``GameState.next_general_seq``: each written only when set (``generals``
  only for a nation with a staff, ``next_general_seq`` only when some nation
  has one), so a command-off turn file is the naval step's, byte for byte.

Phase 6 stage B (contracts 17.17, 17.18) adds the standing adviser, in the
same way:

- ``Settings.adviser_nations`` and ``adviser_paid`` (each written only when
  not empty; ``adviser_nations`` a subset of ``command_nations``,
  ``adviser_paid`` of ``adviser_nations``).
- Three rules (``ADVISER_RULE_DEFAULTS``): optional, whole numbers, removed by
  ``Catalog.for_settings`` when no nation has an adviser seat, independently
  of the command rules.
- ``Adviser`` and ``NationState.adviser``: written only while the nation has
  an adviser, so a game without one has stage A's turn files, byte for byte.

Phase 7 stage A (contracts 18.1, 18.2) adds collapse and structured peace:

- ``Settings.collapse`` and ``Settings.peace``, and their rules
  (``COLLAPSE_RULE_DEFAULTS``: ``collapse_region_share``, ``collapse_turns``;
  ``PEACE_RULE_DEFAULTS``: ``peace_earliest_turn``), each group removed by
  ``Catalog.for_settings`` with its feature.
- ``GameState.collapse`` (each nation's clock), ``quiet_turns`` (turns with
  no capture, held only with peace in play) and ``peace_offers`` (the offers
  standing), each written only with its feature, so a game with both off has
  phase 6's turn files, byte for byte.
- Four outcome types (``collapse``, ``mutual_collapse``, ``peace``,
  ``surrender``), the only ones that carry ``by``.

Phase 7 stage B (contracts 19.1, 19.2) adds leader-designed units:

- ``Settings.designs`` (written only when on; refused without the economy
  and tech) and its six rules (``DESIGN_RULE_DEFAULTS``: whole numbers but
  ``design_stat_mult``, each in its range), removed by ``Catalog.for_settings``
  when designs are not in play, independently of every other group.
- A unit or ship type id of the design form (``DESIGN_ID``, the pattern
  ``designs.DESIGN_ID`` names) is refused in a catalog: those ids are a
  nation's designs.
- ``Design`` and ``NationState.designs`` (written as the nation's last key,
  only when not None). A design's base is checked against a catalog only
  where one is at hand (``designs.with_designs``): the state alone cannot.
"""

from __future__ import annotations

import copy as _copy
import json
import math
import random
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from .workspace import DEFAULT_DOC_MAX_CHARS, DEFAULT_DOC_MAX_COUNT

MAP_FORMAT = "frontlines.map"
CATALOG_FORMAT = "frontlines.catalog"
RUN_FORMAT = "frontlines.run"
TURN_FORMAT = "frontlines.turn"
FORMAT_VERSION = 1

ORDER_TYPES = ("hold", "move")
FEATURE_KINDS = ("peaks", "lake")

# Every rule the engine reads. A catalog must define all of them.
RULE_KEYS = (
    "battle_rounds",
    "break_threshold",
    "damage_scale",
    "random_spread",
    "flank_bonus",
    "recovery_per_turn",
    "own_region_path_cost",
    "enemy_region_path_cost",
)

# Phase 2's rules (contracts 3.2, 7.3, 7.5): optional, with these defaults.
PHASE2_RULE_DEFAULTS = {
    "recon_cost": 8,
    "recon_per_turn": 1,
    "recon_radius": 1,
    "memory_turns": 6,
}

# Phase 3's rules (contracts 8.1, 8.3): optional, with these defaults.
PHASE3_RULE_DEFAULTS = {
    "doc_max_count": DEFAULT_DOC_MAX_COUNT,
    "doc_max_chars": DEFAULT_DOC_MAX_CHARS,
}

# The geography step's river rules (contracts 9.3): optional, with these defaults.
GEOGRAPHY_RULE_DEFAULTS = {
    "river_attack_mult": 0.7,
    "river_path_cost": 1,
}

# Phase 4 stage A's rules (contracts 10.2): optional, with these defaults.
ECONOMY_RULE_DEFAULTS = {
    "recovery_manpower_per_strength": 1,
    "rail_moves_per_turn": 4,
    "manpower_default_capital": 3,
    "manpower_default_city": 2,
    "manpower_default": 1,
}

# Phase 4 stage C's rules (contracts 12.1): optional, with these defaults.
SUPPLY_RULE_DEFAULTS = {
    "supply_combat_mult": 0.7,
    "supply_attrition": 1.0,
}

# Phase 5 stage A's rules (contracts 13.2): optional, with these defaults.
TECH_RULE_DEFAULTS = {
    "tech_early_mult_per_year": 0.3,
    "tech_late_discount_per_year": 0.1,
    "tech_min_price_mult": 0.5,
    "tech_breakthrough_chance": 0.5,
    "tech_certain_mult": 1.5,
    # Stage B (contracts 14.1): bombing
    "bomb_cost": 15,
    "bomb_range": 3,
    # The research grant (contracts 13.12): 0 in runs begun before it existed
    "research_grant": 0,
}

# The naval step's rules (contracts 15.2): optional, with these defaults.
NAVAL_RULE_DEFAULTS = {
    "landing_attack_mult": 0.5,
    "ship_recovery": 2.0,
    # Stage B (contracts 16.3): a whole number of 0 or more
    "bombard_max_ships": 2,
}

# Phase 6 stage A's rules (contracts 17.1): optional, whole numbers, with
# these defaults and these minimums.
COMMAND_RULE_DEFAULTS = {
    "command_max_generals": 3,
    "general_upkeep": 4,
    "directive_max_chars": 300,
    "report_max_chars": 300,
    "general_view_steps": 2,
}
_COMMAND_RULE_MINIMUMS = {
    "command_max_generals": 0,
    "general_upkeep": 0,
    "directive_max_chars": 1,
    "report_max_chars": 1,
    "general_view_steps": 0,
}

# Phase 6 stage B's rules (contracts 17.17): optional, whole numbers, with
# these defaults and these minimums.
ADVISER_RULE_DEFAULTS = {
    "adviser_upkeep": 4,
    "paper_max_chars": 800,
    "question_max_chars": 160,
}
_ADVISER_RULE_MINIMUMS = {
    "adviser_upkeep": 0,
    "paper_max_chars": 1,
    "question_max_chars": 1,
}

# Phase 7 stage A's rules (contracts 18.1): collapse and peace, each group
# removed by ``Catalog.for_settings`` when its setting is off.
COLLAPSE_RULE_DEFAULTS = {
    "collapse_region_share": 0.1,
    "collapse_turns": 3,
}
PEACE_RULE_DEFAULTS = {
    "peace_earliest_turn": 10,
}

# Phase 7 stage B's rules (contracts 19.1): leader-designed units, removed by
# ``Catalog.for_settings`` when designs are not in play.
DESIGN_RULE_DEFAULTS = {
    "design_cost": 20,
    "design_max_live": 3,
    "design_name_max_chars": 24,
    "design_points_per_level": 1,
    "design_speed_points": 4,
    "design_stat_mult": 1.5,
}
# (minimum, maximum or None) of each; all whole numbers but design_stat_mult.
_DESIGN_RULE_RANGES = {
    "design_cost": (0, None),
    "design_max_live": (1, None),
    "design_name_max_chars": (1, 40),
    "design_points_per_level": (0, None),
    "design_speed_points": (0, None),
    "design_stat_mult": (1, 3),
}

# The tech field the naval step's stage B adds (contracts 16.3). It goes with
# the ships when navy is not in play.
NAVAL_FIELD = "naval"

BUILDING_CAPTURE_MODES = ("destroy", "lose_level", "keep")
_BUILDING_KEYS = frozenset((
    "name", "cost", "build_turns", "max_level", "on_capture",
    "production_per_level", "defense_mult_per_level", "oil", "steel",
    "coastal", "income",
))

_UNIT_ID = re.compile(r"u([0-9]+)")
_SHIP_ID = re.compile(r"n([0-9]+)")
_GENERAL_ID = re.compile(r"g([0-9]+)")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})")
_ZONE_ID = re.compile(r"s[0-9]+")
_HEX_COLOR = re.compile(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})")
# A design's id (contracts 19.3): ``<nation>_d<n>``, n from 1, fullmatch.
# ``designs.DESIGN_ID`` is this pattern.
DESIGN_ID = re.compile(r"(.+)_d([1-9][0-9]*)")


# ---------------------------------------------------------------------------
# Checks used by the from_dict functions. They all raise ValueError, with a
# message a person editing a file by hand can act on.
# ---------------------------------------------------------------------------

def _kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__


def _obj(value: object, what: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{what} must be an object, got {_kind(value)}")
    return value


def _get(data: dict, key: str, what: str) -> object:
    if key not in data:
        raise ValueError(f"{what} is missing required field '{key}'")
    return data[key]


def _str(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} must be a string, got {_kind(value)}")
    if not value:
        raise ValueError(f"{what} must not be empty")
    return value


def _int(value: object, what: str, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} must be a whole number, got {_kind(value)}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{what} must be at least {minimum}, got {value}")
    return value


def _num(value: object, what: str, minimum: float | None = None) -> float:
    """A finite number. Returned as it came (an int stays an int)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} must be a number, got {_kind(value)}")
    if not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number, got {value}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{what} must be at least {minimum}, got {value}")
    return value


def _bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be true or false, got {_kind(value)}")
    return value


def _list(value: object, what: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{what} must be a list, got {_kind(value)}")
    return value


def _point(value: object, what: str) -> tuple[float, float]:
    pair = _list(value, what)
    if len(pair) != 2:
        raise ValueError(f"{what} must be [x, y], got {len(pair)} values")
    return (_num(pair[0], f"{what} x"), _num(pair[1], f"{what} y"))


def check_format(data: object, expected: str, what: str = "file") -> None:
    """Raise ValueError unless ``data`` is an object with the expected
    ``format`` and a ``version`` this code reads."""
    data = _obj(data, what)
    found = data.get("format")
    if found != expected:
        raise ValueError(
            f"{what}: expected \"format\": \"{expected}\", found {found!r}")
    version = data.get("version")
    if isinstance(version, bool) or version != FORMAT_VERSION:
        raise ValueError(
            f"{what}: unsupported \"version\" {version!r} "
            f"(this code reads version {FORMAT_VERSION})")


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------

@dataclass
class Region:
    id: str
    name: str
    terrain: str
    neighbors: list[str]
    resources: dict[str, int]
    capacity: int
    owner: str
    city: bool
    center: tuple[float, float] | None = None
    polygon: list[tuple[float, float]] | None = None

    def to_dict(self) -> dict:
        data = {
            "id": self.id,
            "name": self.name,
            "terrain": self.terrain,
            "neighbors": list(self.neighbors),
            "resources": dict(self.resources),
            "capacity": self.capacity,
            "owner": self.owner,
            "city": self.city,
        }
        # center and polygon are optional in the file: left out when unknown.
        if self.center is not None:
            data["center"] = list(self.center)
        if self.polygon is not None:
            data["polygon"] = [list(point) for point in self.polygon]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Region":
        data = _obj(data, "region")
        region_id = _str(_get(data, "id", "region"), "region id")
        what = f"region '{region_id}'"
        neighbors = [
            _str(item, f"{what} neighbor")
            for item in _list(_get(data, "neighbors", what), f"{what} neighbors")
        ]
        raw_resources = _obj(_get(data, "resources", what), f"{what} resources")
        resources = {
            _str(key, f"{what} resource name"): _int(value, f"{what} resources.{key}", 0)
            for key, value in raw_resources.items()
        }
        if "production" not in resources:
            raise ValueError(f"{what} resources is missing required field 'production'")
        center = data.get("center")
        if center is not None:
            center = _point(center, f"{what} center")
        polygon = data.get("polygon")
        if polygon is not None:
            points = _list(polygon, f"{what} polygon")
            if len(points) < 3:
                raise ValueError(f"{what} polygon needs at least 3 points, got {len(points)}")
            polygon = [_point(point, f"{what} polygon point") for point in points]
        return cls(
            id=region_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            terrain=_str(_get(data, "terrain", what), f"{what} terrain"),
            neighbors=neighbors,
            resources=resources,
            capacity=_int(_get(data, "capacity", what), f"{what} capacity"),
            owner=_str(_get(data, "owner", what), f"{what} owner"),
            city=_bool(_get(data, "city", what), f"{what} city"),
            center=center,
            polygon=polygon,
        )


@dataclass
class NationDef:
    id: str
    name: str
    color: str
    capital: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "color": self.color,
                "capital": self.capital}

    @classmethod
    def from_dict(cls, data: dict) -> "NationDef":
        data = _obj(data, "nation")
        nation_id = _str(_get(data, "id", "nation"), "nation id")
        what = f"nation '{nation_id}'"
        return cls(
            id=nation_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            color=_str(_get(data, "color", what), f"{what} color"),
            capital=_str(_get(data, "capital", what), f"{what} capital"),
        )


@dataclass
class River:
    name: str
    borders: list[tuple[str, str]]    # each pair of neighbours, written in id order

    def to_dict(self) -> dict:
        return {"name": self.name, "borders": [list(pair) for pair in self.borders]}

    @classmethod
    def from_dict(cls, data: dict) -> "River":
        data = _obj(data, "river")
        name = _str(_get(data, "name", "river"), "river name")
        what = f"river '{name}'"
        borders = []
        for item in _list(_get(data, "borders", what), f"{what} borders"):
            pair = _list(item, f"{what} border")
            if len(pair) != 2:
                raise ValueError(
                    f"{what} border must be two region ids, got {len(pair)} values")
            borders.append((_str(pair[0], f"{what} border region"),
                            _str(pair[1], f"{what} border region")))
        return cls(name=name, borders=borders)


@dataclass
class Feature:
    kind: str                         # "peaks" | "lake"
    name: str
    polygon: list[tuple[float, float]]

    def to_dict(self) -> dict:
        return {"kind": self.kind, "name": self.name,
                "polygon": [list(point) for point in self.polygon]}

    @classmethod
    def from_dict(cls, data: dict) -> "Feature":
        data = _obj(data, "feature")
        name = _str(_get(data, "name", "feature"), "feature name")
        what = f"feature '{name}'"
        points = _list(_get(data, "polygon", what), f"{what} polygon")
        return cls(
            kind=_str(_get(data, "kind", what), f"{what} kind"),
            name=name,
            polygon=[_point(point, f"{what} polygon point") for point in points],
        )


@dataclass
class SeaZone:
    """A sea zone (contracts 15.1): never a region, drawn from its cells."""
    id: str
    name: str
    neighbors: list[str]               # zone ids, sorted
    coast: list[str]                   # region ids on its shore, sorted
    center: tuple[float, float] | None = None
    polygons: list[list[tuple[float, float]]] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = {"id": self.id, "name": self.name,
                "neighbors": list(self.neighbors), "coast": list(self.coast)}
        if self.center is not None:
            data["center"] = list(self.center)
        if self.polygons:
            data["polygons"] = [[list(p) for p in poly] for poly in self.polygons]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "SeaZone":
        data = _obj(data, "sea zone")
        zone_id = _str(_get(data, "id", "sea zone"), "sea zone id")
        what = f"sea zone '{zone_id}'"
        center = data.get("center")
        if center is not None:
            center = _point(center, f"{what} center")
        polygons = []
        for poly in _list(data.get("polygons", []), f"{what} polygons"):
            polygons.append([_point(point, f"{what} polygon point")
                             for point in _list(poly, f"{what} polygon")])
        return cls(
            id=zone_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            neighbors=[_str(n, f"{what} neighbor")
                       for n in _list(_get(data, "neighbors", what), f"{what} neighbors")],
            coast=[_str(c, f"{what} coast region")
                   for c in _list(_get(data, "coast", what), f"{what} coast")],
            center=center,
            polygons=polygons,
        )


@dataclass
class GameMap:
    name: str
    seed: int | None
    width: float
    height: float
    nations: list[NationDef]          # exactly two
    regions: dict[str, Region]        # keyed by id
    starting_units: list[dict] | None = None
    # Geography (contracts 9.1): everything inside the rectangle that is not a
    # region or a feature is sea when ``sea`` is true; rivers run along region
    # borders; features are drawings only.
    sea: bool = False
    rivers: list[River] = field(default_factory=list)
    features: list[Feature] = field(default_factory=list)
    # Naval step (contracts 15.1): sea zones, keyed by id; empty on older maps.
    sea_zones: dict[str, SeaZone] = field(default_factory=dict)
    # Lazily built lookup for river_between. The map is static once loaded.
    _river_index: dict | None = field(
        default=None, init=False, repr=False, compare=False)

    def river_between(self, a: str, b: str) -> str | None:
        """The name of the river on the border a-b (either order), or None."""
        index = self._river_index
        if index is None:
            index = {}
            for river in self.rivers:
                for x, y in river.borders:
                    index[(x, y) if x < y else (y, x)] = river.name
            self._river_index = index
        return index.get((a, b) if a < b else (b, a))

    def zones_of(self, region_id: str) -> list[str]:
        """The sea zones whose coast has the region, sorted; [] inland."""
        return sorted(zid for zid, zone in self.sea_zones.items()
                      if region_id in zone.coast)

    def zone_path(self, start: str, goal: str) -> list[str] | None:
        """Fewest zone steps from start to goal, excluding start; ties go to
        the smallest list of ids. [] when equal, None when a zone is unknown
        or the goal cannot be reached."""
        zones = self.sea_zones
        if start not in zones or goal not in zones:
            return None
        if start == goal:
            return []
        dist = {goal: 0}
        queue = [goal]
        for current in queue:
            for nxt in sorted(zones[current].neighbors):
                if nxt in zones and nxt not in dist:
                    dist[nxt] = dist[current] + 1
                    queue.append(nxt)
        if start not in dist:
            return None
        path = []
        current = start
        while current != goal:
            current = min(n for n in zones[current].neighbors
                          if dist.get(n, -1) == dist[current] - 1)
            path.append(current)
        return path

    def _validate_sea_zones(self) -> None:
        zones = self.sea_zones
        for key in sorted(zones):
            zone = zones[key]
            what = f"sea zone '{key}'"
            if zone.id != key:
                raise ValueError(f"{what} is stored with the id '{zone.id}'")
            if not _ZONE_ID.fullmatch(key):
                raise ValueError(
                    f"{what} has a bad id; it must be 's' and digits, such as 's01'")
            if not isinstance(zone.name, str) or not zone.name:
                raise ValueError(f"{what} needs a non-empty name")
            if len(set(zone.neighbors)) != len(zone.neighbors):
                raise ValueError(f"{what} lists a neighbor twice")
            for neighbor in zone.neighbors:
                if neighbor == key:
                    raise ValueError(f"{what} lists itself as a neighbor")
                if neighbor not in zones:
                    raise ValueError(f"{what} lists unknown neighbor '{neighbor}'")
                if key not in zones[neighbor].neighbors:
                    raise ValueError(
                        f"sea zone neighbor lists are not symmetric: '{key}' lists "
                        f"'{neighbor}' but '{neighbor}' does not list '{key}'")
            if not zone.coast:
                raise ValueError(f"{what} has no coast; it needs at least one region")
            if len(set(zone.coast)) != len(zone.coast):
                raise ValueError(f"{what} lists a coast region twice")
            for region_id in zone.coast:
                if region_id not in self.regions:
                    raise ValueError(f"{what} has unknown coast region '{region_id}'")
            for polygon in zone.polygons:
                if len(polygon) < 3:
                    raise ValueError(
                        f"{what} polygon needs at least 3 points, got {len(polygon)}")
        start = min(zones)
        reached = {start}
        frontier = [start]
        while frontier:
            for neighbor in zones[frontier.pop()].neighbors:
                if neighbor not in reached:
                    reached.add(neighbor)
                    frontier.append(neighbor)
        if len(reached) != len(zones):
            lost = sorted(set(zones) - reached)
            raise ValueError(
                f"the sea zones are not connected: {len(lost)} zone(s) cannot be "
                f"reached from '{start}' (for example '{lost[0]}')")

    def is_island(self, region_id: str) -> bool:
        """Whether the region has no land neighbour (contracts 16.1). Only a
        map with sea zones may have one."""
        region = self.regions.get(region_id)
        return region is not None and not region.neighbors

    def islands(self) -> list[str]:
        """The island regions, sorted."""
        return sorted(rid for rid, region in self.regions.items()
                      if not region.neighbors)

    def _validate_joined(self) -> None:
        """With zones the land may be in pieces, but regions, zones and the
        links between a zone and its coast must be one connected graph."""
        start = ("r", min(self.regions))
        reached = {start}
        frontier = [start]
        while frontier:
            kind, current = frontier.pop()
            if kind == "r":
                around = [("r", n) for n in self.regions[current].neighbors]
                around += [("z", zid) for zid, zone in self.sea_zones.items()
                           if current in zone.coast]
            else:
                zone = self.sea_zones[current]
                around = [("z", n) for n in zone.neighbors]
                around += [("r", r) for r in zone.coast]
            for other in around:
                if other not in reached:
                    reached.add(other)
                    frontier.append(other)
        everything = ({("r", r) for r in self.regions}
                      | {("z", z) for z in self.sea_zones})
        if reached != everything:
            lost = sorted(everything - reached)
            raise ValueError(
                f"the map is not connected: {len(lost)} region(s) or zone(s) cannot "
                f"be reached from '{start[1]}' (for example '{lost[0][1]}')")

    def validate(self) -> None:
        """Raise ValueError unless this is a playable map (contracts 3.1)."""
        if len(self.nations) != 2:
            raise ValueError(
                f"a map needs exactly two nations, this one has {len(self.nations)}")
        nation_ids = [nation.id for nation in self.nations]
        if nation_ids[0] == nation_ids[1]:
            raise ValueError(f"both nations have the id '{nation_ids[0]}'")
        for nation in self.nations:
            if not isinstance(nation.color, str) or not _HEX_COLOR.fullmatch(nation.color):
                raise ValueError(
                    f"nation '{nation.id}' has the color {nation.color!r}; it must be a "
                    f"hex color written #rgb or #rrggbb, such as '#b5483a'")
        if not self.regions:
            raise ValueError("a map needs at least one region")

        for region_id, region in self.regions.items():
            if region.id != region_id:
                raise ValueError(
                    f"region stored under '{region_id}' has the id '{region.id}'")
            if region.owner not in nation_ids:
                raise ValueError(
                    f"region '{region_id}' is owned by '{region.owner}', "
                    f"which is not one of the map's nations")
            if region.capacity < 1:
                raise ValueError(
                    f"region '{region_id}' has capacity {region.capacity}; "
                    f"it must be at least 1")
            seen: set[str] = set()
            for neighbor in region.neighbors:
                if neighbor == region_id:
                    raise ValueError(f"region '{region_id}' lists itself as a neighbor")
                if neighbor not in self.regions:
                    raise ValueError(
                        f"region '{region_id}' lists unknown neighbor '{neighbor}'")
                if neighbor in seen:
                    raise ValueError(
                        f"region '{region_id}' lists neighbor '{neighbor}' twice")
                seen.add(neighbor)

        for region_id in sorted(self.regions):
            for neighbor in self.regions[region_id].neighbors:
                if region_id not in self.regions[neighbor].neighbors:
                    raise ValueError(
                        f"neighbor lists are not symmetric: '{region_id}' lists "
                        f"'{neighbor}' but '{neighbor}' does not list '{region_id}'")

        if not self.sea_zones:
            start = min(self.regions)
            reached = {start}
            frontier = [start]
            while frontier:
                current = frontier.pop()
                for neighbor in self.regions[current].neighbors:
                    if neighbor not in reached:
                        reached.add(neighbor)
                        frontier.append(neighbor)
            if len(reached) != len(self.regions):
                cut_off = sorted(set(self.regions) - reached)
                raise ValueError(
                    f"the map is not connected: {len(cut_off)} region(s) cannot be "
                    f"reached from '{start}' (for example '{cut_off[0]}')")

        for nation in self.nations:
            capital = self.regions.get(nation.capital)
            if capital is None:
                raise ValueError(
                    f"capital '{nation.capital}' of nation '{nation.id}' "
                    f"is not a region on the map")
            if capital.owner != nation.id:
                raise ValueError(
                    f"capital '{nation.capital}' of nation '{nation.id}' "
                    f"is owned by '{capital.owner}'")
            if not capital.city:
                raise ValueError(
                    f"capital '{nation.capital}' of nation '{nation.id}' "
                    f"must be a city")
            if self.sea_zones and not capital.neighbors:
                raise ValueError(
                    f"capital '{nation.capital}' of nation '{nation.id}' "
                    f"is an island, which a capital may not be")

        seen_borders: set[tuple[str, str]] = set()
        for river in self.rivers:
            if not isinstance(river.name, str) or not river.name:
                raise ValueError("a river needs a non-empty name")
            for border in river.borders:
                what = f"river '{river.name}' border {list(border)}"
                if len(border) != 2:
                    raise ValueError(f"{what} must be a pair of region ids")
                x, y = border
                for rid in (x, y):
                    if rid not in self.regions:
                        raise ValueError(f"{what} names unknown region '{rid}'")
                if x == y:
                    raise ValueError(f"{what} names the same region twice")
                if y not in self.regions[x].neighbors:
                    raise ValueError(
                        f"{what} is not a border: '{x}' and '{y}' are not neighbours")
                if not x < y:
                    raise ValueError(
                        f"{what} must be written in id order, as "
                        f"['{y}', '{x}']")
                if border in seen_borders:
                    raise ValueError(f"{what} appears more than once")
                seen_borders.add(border)
        for feature in self.features:
            if feature.kind not in FEATURE_KINDS:
                raise ValueError(
                    f"feature '{feature.name}' has the unknown kind {feature.kind!r}; "
                    f"it must be one of {', '.join(FEATURE_KINDS)}")
            if len(feature.polygon) < 3:
                raise ValueError(
                    f"feature '{feature.name}' polygon needs at least 3 points, "
                    f"got {len(feature.polygon)}")

        if self.sea_zones:
            self._validate_sea_zones()
            self._validate_joined()

        if self.starting_units is not None:
            placed: dict[str, int] = {}
            for index, entry in enumerate(self.starting_units):
                what = f"starting_units[{index}]"
                for key in ("nation", "type", "region"):
                    if not isinstance(entry, dict) or not isinstance(entry.get(key), str):
                        raise ValueError(f"{what} needs a string '{key}'")
                if entry["nation"] not in nation_ids:
                    raise ValueError(f"{what} names unknown nation '{entry['nation']}'")
                region = self.regions.get(entry["region"])
                if region is None:
                    raise ValueError(f"{what} names unknown region '{entry['region']}'")
                if region.owner != entry["nation"]:
                    raise ValueError(
                        f"{what} puts a unit of '{entry['nation']}' in region "
                        f"'{region.id}', which '{region.owner}' owns")
                placed[region.id] = placed.get(region.id, 0) + 1
                if placed[region.id] > region.capacity:
                    raise ValueError(
                        f"starting_units puts more than {region.capacity} units "
                        f"in region '{region.id}' (its capacity)")

    def nation(self, nation_id: str) -> NationDef:
        for nation in self.nations:
            if nation.id == nation_id:
                return nation
        raise KeyError(f"unknown nation '{nation_id}'")

    def enemy_of(self, nation_id: str) -> str:
        self.nation(nation_id)
        for nation in self.nations:
            if nation.id != nation_id:
                return nation.id
        raise KeyError(f"nation '{nation_id}' has no enemy on this map")

    def to_dict(self) -> dict:
        data = {
            "format": MAP_FORMAT,
            "version": FORMAT_VERSION,
            "name": self.name,
            "seed": self.seed,
            "width": self.width,
            "height": self.height,
            "nations": [nation.to_dict() for nation in self.nations],
            "regions": [region.to_dict() for region in self.regions.values()],
        }
        # starting_units is optional in the file: left out when there is none.
        if self.starting_units is not None:
            data["starting_units"] = [dict(entry) for entry in self.starting_units]
        # Geography fields are written only when they differ from the default.
        if self.sea:
            data["sea"] = True
        if self.rivers:
            data["rivers"] = [river.to_dict() for river in self.rivers]
        if self.features:
            data["features"] = [feature.to_dict() for feature in self.features]
        if self.sea_zones:
            data["sea_zones"] = [self.sea_zones[zid].to_dict()
                                 for zid in sorted(self.sea_zones)]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "GameMap":
        check_format(data, MAP_FORMAT, "map")
        seed = data.get("seed")
        if seed is not None:
            seed = _int(seed, "map seed")
        nations = [
            NationDef.from_dict(item)
            for item in _list(_get(data, "nations", "map"), "map nations")
        ]
        regions: dict[str, Region] = {}
        for item in _list(_get(data, "regions", "map"), "map regions"):
            region = Region.from_dict(item)
            if region.id in regions:
                raise ValueError(f"the map has two regions with the id '{region.id}'")
            regions[region.id] = region
        starting_units = data.get("starting_units")
        if starting_units is not None:
            entries = []
            for index, item in enumerate(_list(starting_units, "map starting_units")):
                what = f"starting_units[{index}]"
                item = _obj(item, what)
                entries.append({
                    key: _str(_get(item, key, what), f"{what} {key}")
                    for key in ("nation", "type", "region")
                })
            starting_units = entries
        sea = _bool(data["sea"], "map sea") if "sea" in data else False
        rivers = [River.from_dict(item)
                  for item in _list(data.get("rivers", []), "map rivers")]
        features = [Feature.from_dict(item)
                    for item in _list(data.get("features", []), "map features")]
        sea_zones: dict[str, SeaZone] = {}
        for item in _list(data.get("sea_zones", []), "map sea_zones"):
            zone = SeaZone.from_dict(item)
            if zone.id in sea_zones:
                raise ValueError(f"the map has two sea zones with the id '{zone.id}'")
            sea_zones[zone.id] = zone
        return cls(
            name=_str(_get(data, "name", "map"), "map name"),
            seed=seed,
            width=_num(_get(data, "width", "map"), "map width"),
            height=_num(_get(data, "height", "map"), "map height"),
            nations=nations,
            regions=regions,
            starting_units=starting_units,
            sea=sea,
            rivers=rivers,
            features=features,
            sea_zones=sea_zones,
        )


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

@dataclass
class UnitType:
    id: str
    name: str
    cost: int
    build_turns: int
    attack: float
    defense: float
    speed: int
    max_strength: float
    terrain_attack: dict[str, float]
    sight: int = 1            # phase 2: regions seen, in steps from the unit's own
    manpower: int = 0         # phase 4: men a build costs (0 = free)
    oil: int = 0              # phase 4 stage B: oil a build costs
    steel: int = 0            # phase 4 stage B: steel a build costs
    requires: dict[str, int] = field(default_factory=dict)
        # phase 5: {tech field: level} a nation needs to build it; {} = always
    tech_field: str | None = None
        # phase 5: the tech field whose unit_bonus it receives ("field" in JSON)

    def to_dict(self) -> dict:
        """The catalog record. The id is the key it is stored under."""
        data = {
            "name": self.name,
            "cost": self.cost,
            "build_turns": self.build_turns,
            "attack": self.attack,
            "defense": self.defense,
            "speed": self.speed,
            "max_strength": self.max_strength,
            "sight": self.sight,
            "terrain_attack": dict(self.terrain_attack),
        }
        if self.manpower > 0:
            data["manpower"] = self.manpower
        if self.oil > 0:
            data["oil"] = self.oil
        if self.steel > 0:
            data["steel"] = self.steel
        if self.requires:
            data["requires"] = dict(self.requires)
        if self.tech_field is not None:
            data["field"] = self.tech_field
        return data

    @classmethod
    def from_dict(cls, unit_id: str, data: dict) -> "UnitType":
        what = f"unit type '{unit_id}'"
        data = _obj(data, what)
        raw = _obj(_get(data, "terrain_attack", what), f"{what} terrain_attack")
        terrain_attack = {
            _str(key, f"{what} terrain_attack key"):
                _num(value, f"{what} terrain_attack.{key}", 0)
            for key, value in raw.items()
        }
        max_strength = _num(_get(data, "max_strength", what), f"{what} max_strength")
        if max_strength <= 0:
            raise ValueError(f"{what} max_strength must be above 0, got {max_strength}")
        return cls(
            id=unit_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            cost=_int(_get(data, "cost", what), f"{what} cost", 0),
            build_turns=_int(_get(data, "build_turns", what), f"{what} build_turns", 1),
            attack=_num(_get(data, "attack", what), f"{what} attack", 0),
            defense=_num(_get(data, "defense", what), f"{what} defense", 0),
            speed=_int(_get(data, "speed", what), f"{what} speed", 1),
            max_strength=max_strength,
            terrain_attack=terrain_attack,
            sight=_int(data.get("sight", 1), f"{what} sight", 0),
            manpower=_int(data.get("manpower", 0), f"{what} manpower", 0),
            oil=_int(data.get("oil", 0), f"{what} oil", 0),
            steel=_int(data.get("steel", 0), f"{what} steel", 0),
            requires={
                _str(key, f"{what} requires key"):
                    _int(value, f"{what} requires.{key}", 1)
                for key, value in _obj(data.get("requires", {}),
                                       f"{what} requires").items()
            },
            tech_field=(None if data.get("field") is None
                        else _str(data["field"], f"{what} field")),
        )


@dataclass
class TerrainType:
    id: str
    defense_mult: float
    rough: bool

    def to_dict(self) -> dict:
        """The catalog record. The id is the key it is stored under."""
        return {"defense_mult": self.defense_mult, "rough": self.rough}

    @classmethod
    def from_dict(cls, terrain_id: str, data: dict) -> "TerrainType":
        what = f"terrain '{terrain_id}'"
        data = _obj(data, what)
        return cls(
            id=terrain_id,
            defense_mult=_num(_get(data, "defense_mult", what), f"{what} defense_mult", 0),
            rough=_bool(_get(data, "rough", what), f"{what} rough"),
        )


@dataclass
class BuildingType:
    id: str
    name: str
    cost: int
    build_turns: int
    max_level: int
    on_capture: str                       # "destroy" | "lose_level" | "keep"
    production_per_level: int = 0
    defense_mult_per_level: float = 1.0
    oil: int = 0                          # phase 4 stage B: oil one construction costs
    steel: int = 0
    coastal: bool = False                 # naval step: only in a region on a zone's coast
    income: int = 0                       # naval stage B: points a turn per level, navy in play

    def to_dict(self) -> dict:
        """The catalog record. The id is the key it is stored under."""
        data = {
            "name": self.name,
            "cost": self.cost,
            "build_turns": self.build_turns,
            "max_level": self.max_level,
            "on_capture": self.on_capture,
        }
        if self.production_per_level:
            data["production_per_level"] = self.production_per_level
        if self.defense_mult_per_level != 1.0:
            data["defense_mult_per_level"] = self.defense_mult_per_level
        if self.oil > 0:
            data["oil"] = self.oil
        if self.steel > 0:
            data["steel"] = self.steel
        if self.coastal:
            data["coastal"] = True
        if self.income:
            data["income"] = self.income
        return data

    @classmethod
    def from_dict(cls, building_id: str, data: dict) -> "BuildingType":
        what = f"building '{building_id}'"
        data = _obj(data, what)
        for key in sorted(data):
            if key not in _BUILDING_KEYS:
                raise ValueError(f"{what} has unknown field '{key}'")
        on_capture = _str(_get(data, "on_capture", what), f"{what} on_capture")
        if on_capture not in BUILDING_CAPTURE_MODES:
            raise ValueError(
                f"{what} on_capture must be one of "
                f"{', '.join(BUILDING_CAPTURE_MODES)}, got {on_capture!r}")
        defense = _num(data.get("defense_mult_per_level", 1.0),
                       f"{what} defense_mult_per_level")
        if defense <= 0:
            raise ValueError(
                f"{what} defense_mult_per_level must be above 0, got {defense}")
        return cls(
            id=building_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            cost=_int(_get(data, "cost", what), f"{what} cost", 0),
            build_turns=_int(_get(data, "build_turns", what), f"{what} build_turns", 1),
            max_level=_int(_get(data, "max_level", what), f"{what} max_level", 1),
            on_capture=on_capture,
            production_per_level=_int(
                data.get("production_per_level", 0), f"{what} production_per_level", 0),
            defense_mult_per_level=defense,
            oil=_int(data.get("oil", 0), f"{what} oil", 0),
            steel=_int(data.get("steel", 0), f"{what} steel", 0),
            coastal=_bool(data.get("coastal", False), f"{what} coastal"),
            income=_int(data.get("income", 0), f"{what} income", 0),
        )


_SHIP_KEYS = frozenset((
    "name", "cost", "manpower", "oil", "steel", "build_turns", "attack",
    "max_strength", "speed", "carries", "starting", "bombard", "requires"))


@dataclass
class ShipType:
    """A kind of ship (contracts 15.2). One with ``attack`` above 0 is a
    warship; one with ``carries`` above 0 is a transport."""
    id: str
    name: str
    cost: int
    manpower: int
    oil: int
    steel: int
    build_turns: int
    attack: float                      # 0 = not a warship
    max_strength: float
    speed: int                         # zones a turn
    carries: int = 0                   # units it can land
    starting: int = 0                  # how many each nation starts with
    bombard: float = 0.0               # stage B: power added to a coastal land battle
    requires: dict[str, int] | None = None   # stage B: tech levels needed to build it

    def to_dict(self) -> dict:
        """The catalog record. The id is the key it is stored under."""
        data = {
            "name": self.name,
            "cost": self.cost,
            "manpower": self.manpower,
            "oil": self.oil,
            "steel": self.steel,
            "build_turns": self.build_turns,
            "attack": self.attack,
            "max_strength": self.max_strength,
            "speed": self.speed,
        }
        if self.carries:
            data["carries"] = self.carries
        if self.starting:
            data["starting"] = self.starting
        if self.bombard != 0.0:
            data["bombard"] = self.bombard
        if self.requires:
            data["requires"] = dict(self.requires)
        return data

    @classmethod
    def from_dict(cls, ship_id: str, data: dict) -> "ShipType":
        what = f"ship type '{ship_id}'"
        data = _obj(data, what)
        for key in sorted(data):
            if key not in _SHIP_KEYS:
                raise ValueError(f"{what} has unknown field '{key}'")
        max_strength = _num(_get(data, "max_strength", what), f"{what} max_strength")
        if max_strength <= 0:
            raise ValueError(f"{what} max_strength must be above 0, got {max_strength}")
        requires = {
            _str(key, f"{what} requires key"): _int(value, f"{what} requires.{key}", 1)
            for key, value in _obj({} if data.get("requires") is None else data["requires"],
                                   f"{what} requires").items()
        }
        return cls(
            id=ship_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            cost=_int(_get(data, "cost", what), f"{what} cost", 0),
            manpower=_int(_get(data, "manpower", what), f"{what} manpower", 0),
            oil=_int(_get(data, "oil", what), f"{what} oil", 0),
            steel=_int(_get(data, "steel", what), f"{what} steel", 0),
            build_turns=_int(_get(data, "build_turns", what), f"{what} build_turns", 1),
            attack=_num(_get(data, "attack", what), f"{what} attack", 0),
            max_strength=max_strength,
            speed=_int(_get(data, "speed", what), f"{what} speed", 1),
            carries=_int(data.get("carries", 0), f"{what} carries", 0),
            starting=_int(data.get("starting", 0), f"{what} starting", 0),
            bombard=_num(data.get("bombard", 0.0), f"{what} bombard", 0),
            requires=requires or None,         # an empty object is the same as none
        )


_TECH_LEVEL_KEYS = frozenset((
    "year", "cost", "unit_bonus", "production_bonus", "factory_max_level",
    "recon_radius_bonus", "bomb_missions", "bomb_unit_damage",
    "ship_speed_bonus", "landing_attack_bonus"))


@dataclass
class TechLevel:
    year: int                     # the level's historical year
    cost: int                     # points, at the level's year
    unit_bonus: float = 0.0       # added to the field's units' combat terms
    production_bonus: float = 0.0 # added to the nation's point income
    factory_max_level: int = 0    # 0 = no change; else the factory's max level
    recon_radius_bonus: int = 0   # stage B: added to the recon radius
    bomb_missions: int = 0        # stage B: bombing missions a turn this level adds
    bomb_unit_damage: float = 0.0 # stage B: strength a bomb takes from each unit
    ship_speed_bonus: int = 0     # naval stage B: added to every ship's speed
    landing_attack_bonus: float = 0.0  # naval stage B: added to landing_attack_mult

    def to_dict(self) -> dict:
        data: dict = {"year": self.year, "cost": self.cost}
        if self.unit_bonus != 0.0:
            data["unit_bonus"] = self.unit_bonus
        if self.production_bonus != 0.0:
            data["production_bonus"] = self.production_bonus
        if self.factory_max_level != 0:
            data["factory_max_level"] = self.factory_max_level
        if self.recon_radius_bonus != 0:
            data["recon_radius_bonus"] = self.recon_radius_bonus
        if self.bomb_missions != 0:
            data["bomb_missions"] = self.bomb_missions
        if self.bomb_unit_damage != 0.0:
            data["bomb_unit_damage"] = self.bomb_unit_damage
        if self.ship_speed_bonus != 0:
            data["ship_speed_bonus"] = self.ship_speed_bonus
        if self.landing_attack_bonus != 0.0:
            data["landing_attack_bonus"] = self.landing_attack_bonus
        return data

    @classmethod
    def from_dict(cls, data: dict, what: str) -> "TechLevel":
        data = _obj(data, what)
        for key in sorted(data):
            if key not in _TECH_LEVEL_KEYS:
                raise ValueError(f"{what} has unknown field '{key}'")
        return cls(
            year=_int(_get(data, "year", what), f"{what} year"),
            cost=_int(_get(data, "cost", what), f"{what} cost", 1),
            unit_bonus=_num(data.get("unit_bonus", 0.0), f"{what} unit_bonus", 0),
            production_bonus=_num(
                data.get("production_bonus", 0.0), f"{what} production_bonus", 0),
            factory_max_level=_int(
                data.get("factory_max_level", 0), f"{what} factory_max_level", 0),
            recon_radius_bonus=_int(
                data.get("recon_radius_bonus", 0), f"{what} recon_radius_bonus", 0),
            bomb_missions=_int(
                data.get("bomb_missions", 0), f"{what} bomb_missions", 0),
            bomb_unit_damage=_num(
                data.get("bomb_unit_damage", 0.0), f"{what} bomb_unit_damage", 0),
            ship_speed_bonus=_int(
                data.get("ship_speed_bonus", 0), f"{what} ship_speed_bonus", 0),
            landing_attack_bonus=_num(
                data.get("landing_attack_bonus", 0.0), f"{what} landing_attack_bonus", 0),
        )


@dataclass
class TechField:
    id: str
    name: str
    levels: list[TechLevel]       # index 0 is level 1

    def to_dict(self) -> dict:
        return {"name": self.name,
                "levels": [level.to_dict() for level in self.levels]}

    @classmethod
    def from_dict(cls, field_id: str, data: dict) -> "TechField":
        what = f"tech field '{field_id}'"
        data = _obj(data, what)
        raw_levels = _list(_get(data, "levels", what), f"{what} levels")
        if not raw_levels:
            raise ValueError(f"{what} must have at least one level")
        return cls(
            id=field_id,
            name=_str(_get(data, "name", what), f"{what} name"),
            levels=[TechLevel.from_dict(level, f"{what} level {index}")
                    for index, level in enumerate(raw_levels, start=1)],
        )


@dataclass
class Catalog:
    units: dict[str, UnitType]
    terrain: dict[str, TerrainType]
    rules: dict[str, float]
    buildings: dict[str, BuildingType] = field(default_factory=dict)
    tech: dict[str, TechField] = field(default_factory=dict)   # phase 5
    ships: dict[str, ShipType] = field(default_factory=dict)   # naval step

    def to_dict(self) -> dict:
        data = {
            "format": CATALOG_FORMAT,
            "version": FORMAT_VERSION,
            "units": {unit_id: unit.to_dict() for unit_id, unit in self.units.items()},
            "terrain": {tid: terrain.to_dict() for tid, terrain in self.terrain.items()},
            "rules": dict(self.rules),
        }
        # Written only when there are buildings (phase 4).
        if self.buildings:
            data["buildings"] = {
                bid: building.to_dict() for bid, building in self.buildings.items()}
        # Written only when there are tech fields (phase 5).
        if self.tech:
            data["tech"] = {"fields": {
                fid: tech_field.to_dict() for fid, tech_field in self.tech.items()}}
        # Written only when there are ship types (naval step).
        if self.ships:
            data["ships"] = {sid: ship.to_dict() for sid, ship in self.ships.items()}
        return data

    def buildable(self, type_id: str) -> "UnitType | ShipType | None":
        """What a build order's or a queue item's ``unit_type`` names: a unit
        type, else a ship type (contracts 15.6), else None."""
        return self.units.get(type_id) or self.ships.get(type_id)

    def has_tech_content(self) -> bool:
        """Whether this catalog holds anything phase 5 added (contracts 13.2)."""
        return bool(
            self.tech
            or any(unit.requires or unit.tech_field is not None
                   for unit in self.units.values())
            or any(ship.requires for ship in self.ships.values())
            or any(key in self.rules for key in TECH_RULE_DEFAULTS))

    def has_navy_content(self) -> bool:
        """Whether this catalog holds anything the naval step added (15.2)."""
        return bool(
            self.ships
            or any(building.coastal or building.income
                   for building in self.buildings.values())
            or any(key in self.rules for key in NAVAL_RULE_DEFAULTS)
            or NAVAL_FIELD in self.tech
            or any(level.ship_speed_bonus or level.landing_attack_bonus
                   for tech_field in self.tech.values() for level in tech_field.levels))

    def has_command_content(self) -> bool:
        """Whether this catalog holds anything phase 6 stage A added (17.1)."""
        return any(key in self.rules for key in COMMAND_RULE_DEFAULTS)

    def has_adviser_content(self) -> bool:
        """Whether this catalog holds anything phase 6 stage B added (17.17)."""
        return any(key in self.rules for key in ADVISER_RULE_DEFAULTS)

    def has_collapse_content(self) -> bool:
        """Whether this catalog holds the collapse rules (18.1)."""
        return any(key in self.rules for key in COLLAPSE_RULE_DEFAULTS)

    def has_peace_content(self) -> bool:
        """Whether this catalog holds the peace rule (18.1)."""
        return any(key in self.rules for key in PEACE_RULE_DEFAULTS)

    def has_designs_content(self) -> bool:
        """Whether this catalog holds the design rules (19.1)."""
        return any(key in self.rules for key in DESIGN_RULE_DEFAULTS)

    def for_settings(self, settings: "Settings") -> "Catalog":
        """The catalog a game with these settings plays by (contracts 13.2,
        15.2, 17.1, 17.17). Without tech in play the phase 5 content is
        removed, without navy in play the naval step's, with command off the
        command rules, and with no adviser seat the adviser rules, each
        independently of the others (18.1: and with collapse off the collapse
        rules, with peace off the peace rule). Returns ``self``
        when there is nothing to strip, otherwise a copy, whose ``to_dict`` is
        the earlier phase's catalog. Idempotent."""
        no_tech = (not (settings.economy and settings.tech)
                   and self.has_tech_content())
        # naval.uses_navy, written out because naval.py imports this module.
        no_navy = (not (settings.economy and settings.supply and settings.navy)
                   and self.has_navy_content())
        no_command = not settings.command and self.has_command_content()
        no_adviser = not settings.adviser_nations and self.has_adviser_content()
        no_collapse = not settings.collapse and self.has_collapse_content()
        no_peace = not settings.peace and self.has_peace_content()
        # designs.uses_designs, written out because designs.py imports this module.
        no_designs = (not (settings.designs and settings.economy and settings.tech)
                      and self.has_designs_content())
        if not (no_tech or no_navy or no_command or no_adviser
                or no_collapse or no_peace or no_designs):
            return self
        units = {uid: replace(unit, requires=dict(unit.requires),
                              terrain_attack=dict(unit.terrain_attack))
                 for uid, unit in self.units.items()}
        rules = dict(self.rules)
        buildings = {bid: replace(building) for bid, building in self.buildings.items()}
        tech = {fid: replace(tech_field, levels=[replace(level) for level in tech_field.levels])
                for fid, tech_field in self.tech.items()}
        ships = {sid: replace(ship, requires=None if ship.requires is None
                              else dict(ship.requires))
                 for sid, ship in self.ships.items()}
        if no_tech:
            units = {uid: replace(unit, tech_field=None)
                     for uid, unit in units.items() if not unit.requires}
            rules = {key: value for key, value in rules.items()
                     if key not in TECH_RULE_DEFAULTS}
            tech = {}
            # Stage B (16.3): a ship that needs tech goes, as such a unit does.
            ships = {sid: ship for sid, ship in ships.items() if not ship.requires}
        if no_navy:
            # The naval field and every naval bonus go with the ships (16.3).
            buildings = {bid: replace(building, income=0)
                         for bid, building in buildings.items() if not building.coastal}
            rules = {key: value for key, value in rules.items()
                     if key not in NAVAL_RULE_DEFAULTS}
            ships = {}
            tech = {fid: replace(tech_field, levels=[
                        replace(level, ship_speed_bonus=0, landing_attack_bonus=0.0)
                        for level in tech_field.levels])
                    for fid, tech_field in tech.items() if fid != NAVAL_FIELD}
        if no_command:
            rules = {key: value for key, value in rules.items()
                     if key not in COMMAND_RULE_DEFAULTS}
        if no_adviser:
            rules = {key: value for key, value in rules.items()
                     if key not in ADVISER_RULE_DEFAULTS}
        if no_collapse:
            rules = {key: value for key, value in rules.items()
                     if key not in COLLAPSE_RULE_DEFAULTS}
        if no_peace:
            rules = {key: value for key, value in rules.items()
                     if key not in PEACE_RULE_DEFAULTS}
        if no_designs:
            rules = {key: value for key, value in rules.items()
                     if key not in DESIGN_RULE_DEFAULTS}
        return Catalog(
            units=units,
            terrain={tid: replace(terrain) for tid, terrain in self.terrain.items()},
            rules=rules, buildings=buildings, tech=tech, ships=ships)

    def rule(self, key: str):
        """A rule's value. Phase 2's, phase 3's, the river, economy,
        supply, tech, naval, command and adviser rules fall back to their
        defaults (``PHASE2_RULE_DEFAULTS``, ``PHASE3_RULE_DEFAULTS``,
        ``GEOGRAPHY_RULE_DEFAULTS``, ``ECONOMY_RULE_DEFAULTS``,
        ``SUPPLY_RULE_DEFAULTS``, ``TECH_RULE_DEFAULTS``,
        ``NAVAL_RULE_DEFAULTS``, ``COMMAND_RULE_DEFAULTS``,
        ``ADVISER_RULE_DEFAULTS``) when this catalog does not define them."""
        if key in self.rules:
            return self.rules[key]
        if key in PHASE2_RULE_DEFAULTS:
            return PHASE2_RULE_DEFAULTS[key]
        if key in PHASE3_RULE_DEFAULTS:
            return PHASE3_RULE_DEFAULTS[key]
        if key in GEOGRAPHY_RULE_DEFAULTS:
            return GEOGRAPHY_RULE_DEFAULTS[key]
        if key in ECONOMY_RULE_DEFAULTS:
            return ECONOMY_RULE_DEFAULTS[key]
        if key in SUPPLY_RULE_DEFAULTS:
            return SUPPLY_RULE_DEFAULTS[key]
        if key in TECH_RULE_DEFAULTS:
            return TECH_RULE_DEFAULTS[key]
        if key in NAVAL_RULE_DEFAULTS:
            return NAVAL_RULE_DEFAULTS[key]
        if key in COMMAND_RULE_DEFAULTS:
            return COMMAND_RULE_DEFAULTS[key]
        if key in ADVISER_RULE_DEFAULTS:
            return ADVISER_RULE_DEFAULTS[key]
        if key in COLLAPSE_RULE_DEFAULTS:
            return COLLAPSE_RULE_DEFAULTS[key]
        if key in PEACE_RULE_DEFAULTS:
            return PEACE_RULE_DEFAULTS[key]
        if key in DESIGN_RULE_DEFAULTS:
            return DESIGN_RULE_DEFAULTS[key]
        raise KeyError(f"the catalog has no rule '{key}'")

    @classmethod
    def from_dict(cls, data: dict) -> "Catalog":
        check_format(data, CATALOG_FORMAT, "catalog")
        raw_units = _obj(_get(data, "units", "catalog"), "catalog units")
        raw_terrain = _obj(_get(data, "terrain", "catalog"), "catalog terrain")
        raw_rules = _obj(_get(data, "rules", "catalog"), "catalog rules")
        if not raw_units:
            raise ValueError("catalog units must define at least one unit type")
        if not raw_terrain:
            raise ValueError("catalog terrain must define at least one terrain")
        units = {
            _str(unit_id, "unit type id"): UnitType.from_dict(unit_id, record)
            for unit_id, record in raw_units.items()
        }
        terrain = {
            _str(tid, "terrain id"): TerrainType.from_dict(tid, record)
            for tid, record in raw_terrain.items()
        }
        for unit in units.values():
            for tid in unit.terrain_attack:
                if tid not in terrain:
                    raise ValueError(
                        f"unit type '{unit.id}' terrain_attack names unknown "
                        f"terrain '{tid}'")
        rules = {
            _str(key, "rule name"): _num(value, f"rule '{key}'")
            for key, value in raw_rules.items()
        }
        for key in RULE_KEYS:
            if key not in rules:
                raise ValueError(f"catalog rules is missing required field '{key}'")
        for key in PHASE2_RULE_DEFAULTS:
            if key in rules:
                _int(rules[key], f"rule '{key}'", 0)
        for key in PHASE3_RULE_DEFAULTS:
            if key in rules:
                _int(rules[key], f"rule '{key}'", 1)
        for key in GEOGRAPHY_RULE_DEFAULTS:
            if key in rules:
                _num(rules[key], f"rule '{key}'", 0)
        for key in ECONOMY_RULE_DEFAULTS:
            if key in rules:
                _int(rules[key], f"rule '{key}'", 0)
        for key in SUPPLY_RULE_DEFAULTS:
            if key in rules:
                _num(rules[key], f"rule '{key}'", 0)
        for key in TECH_RULE_DEFAULTS:
            if key in rules:
                _num(rules[key], f"rule '{key}'", 0)
        for key in NAVAL_RULE_DEFAULTS:
            if key in rules:
                _num(rules[key], f"rule '{key}'", 0)
        if "bombard_max_ships" in rules:
            _int(rules["bombard_max_ships"], "rule 'bombard_max_ships'", 0)
        if "research_grant" in rules:
            _int(rules["research_grant"], "rule 'research_grant'", 0)
        for key in COMMAND_RULE_DEFAULTS:
            if key in rules:
                _int(rules[key], f"rule '{key}'", _COMMAND_RULE_MINIMUMS[key])
        for key in ADVISER_RULE_DEFAULTS:
            if key in rules:
                _int(rules[key], f"rule '{key}'", _ADVISER_RULE_MINIMUMS[key])
        if "collapse_region_share" in rules:
            _num(rules["collapse_region_share"], "rule 'collapse_region_share'", 0)
            if rules["collapse_region_share"] > 1:
                raise ValueError("rule 'collapse_region_share' must be at most 1")
        if "collapse_turns" in rules:
            _int(rules["collapse_turns"], "rule 'collapse_turns'", 1)
        if "peace_earliest_turn" in rules:
            _int(rules["peace_earliest_turn"], "rule 'peace_earliest_turn'", 1)
        for key, (low, high) in _DESIGN_RULE_RANGES.items():
            if key not in rules:
                continue
            if key == "design_stat_mult":
                _num(rules[key], f"rule '{key}'", low)
            else:
                _int(rules[key], f"rule '{key}'", low)
            if high is not None and rules[key] > high:
                raise ValueError(f"rule '{key}' must be at most {high}, got {rules[key]}")
        for type_id in list(units) + list(_obj(data.get("ships", {}), "catalog ships")):
            if isinstance(type_id, str) and DESIGN_ID.fullmatch(type_id):
                raise ValueError(f"unit type id {type_id} is reserved for designs")
        raw_buildings = _obj(data.get("buildings", {}), "catalog buildings")
        buildings = {
            _str(bid, "building id"): BuildingType.from_dict(bid, record)
            for bid, record in raw_buildings.items()
        }
        raw_tech = _obj(data.get("tech", {}), "catalog tech")
        raw_fields = _obj(raw_tech.get("fields", {}), "catalog tech fields")
        tech = {
            _str(fid, "tech field id"): TechField.from_dict(fid, record)
            for fid, record in raw_fields.items()
        }
        for unit in units.values():
            what = f"unit type '{unit.id}'"
            if unit.tech_field is not None and unit.tech_field not in tech:
                raise ValueError(
                    f"{what} field names unknown tech field '{unit.tech_field}'")
            for fid in sorted(unit.requires):
                if fid not in tech:
                    raise ValueError(
                        f"{what} requires unknown tech field '{fid}'")
                if unit.requires[fid] > len(tech[fid].levels):
                    raise ValueError(
                        f"{what} requires {fid} level {unit.requires[fid]}, but "
                        f"the field has {len(tech[fid].levels)} levels")
        ships = {
            _str(sid, "ship type id"): ShipType.from_dict(sid, record)
            for sid, record in _obj(data.get("ships", {}), "catalog ships").items()
        }
        for sid in sorted(ships):
            if sid in units:
                raise ValueError(
                    f"ship type '{sid}' has the id of a unit type; one id cannot "
                    f"name both")
            what = f"ship type '{sid}'"
            for fid in sorted(ships[sid].requires or {}):
                if fid not in tech:
                    raise ValueError(f"{what} requires unknown tech field '{fid}'")
                if ships[sid].requires[fid] > len(tech[fid].levels):
                    raise ValueError(
                        f"{what} requires {fid} level {ships[sid].requires[fid]}, but "
                        f"the field has {len(tech[fid].levels)} levels")
        return cls(units=units, terrain=terrain, rules=rules, buildings=buildings,
                   tech=tech, ships=ships)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@dataclass
class Settings:
    seed: int
    max_turns: int = 60
    start_date: str = "1918-01"
    months_per_turn: int = 1
    unit_cap: int = 40
    starting_points: int = 20
    deadline_s: float = 120.0
    fog: bool = False         # phase 2: fog of war, recon and messages
    memory: bool = False      # phase 3: documents kept across turns, the tool loop
    economy: bool = False     # phase 4: manpower, buildings, rail
    starting_manpower: int = 60
    starting_oil: int = 4         # phase 4 stage B: written with the economy
    starting_steel: int = 4
    supply: bool = False          # phase 4 stage C: supply lines; needs economy
    tech: bool = False            # phase 5: research; needs economy
    navy: bool = False            # naval step: ships, ports; needs economy and supply
    command: bool = False                     # phase 6: generals
    command_nations: tuple[str, ...] = ()     # nation ids that have a staff, sorted
    command_paid: tuple[str, ...] = ()        # those whose generals pay upkeep, sorted
    adviser_nations: tuple[str, ...] = ()     # stage B: nation ids with an adviser seat, sorted
    adviser_paid: tuple[str, ...] = ()        # those whose adviser pays upkeep, sorted
    collapse: bool = False     # phase 7: a nation held to few regions loses
    peace: bool = False        # phase 7: offers of peace and surrender
    designs: bool = False      # phase 7 stage B: leader-designed units

    def to_dict(self) -> dict:
        data = {
            "seed": self.seed,
            "max_turns": self.max_turns,
            "start_date": self.start_date,
            "months_per_turn": self.months_per_turn,
            "unit_cap": self.unit_cap,
            "starting_points": self.starting_points,
            "deadline_s": self.deadline_s,
        }
        # Written only when on, so a fog-off manifest is phase 1's, byte for byte.
        if self.fog:
            data["fog"] = True
        # The same for memory: a memory-off manifest is phase 2's.
        if self.memory:
            data["memory"] = True
        # And for the economy (phase 4): off is phase 3's manifest.
        if self.economy:
            data["economy"] = True
            data["starting_manpower"] = self.starting_manpower
            data["starting_oil"] = self.starting_oil
            data["starting_steel"] = self.starting_steel
        # Supply (phase 4 stage C) likewise: off is stage B's manifest.
        if self.supply:
            data["supply"] = True
        # And tech (phase 5): off is phase 4's manifest.
        if self.tech:
            data["tech"] = True
        # And navy (naval step): off is phase 5's manifest.
        if self.navy:
            data["navy"] = True
        # And command (phase 6): off is the naval step's manifest.
        if self.command:
            data["command"] = True
            data["command_nations"] = list(self.command_nations)
            if self.command_paid:
                data["command_paid"] = list(self.command_paid)
        # And the adviser (stage B): none is stage A's manifest.
        if self.adviser_nations:
            data["adviser_nations"] = list(self.adviser_nations)
        if self.adviser_paid:
            data["adviser_paid"] = list(self.adviser_paid)
        # Phase 7 (18.1): each written only when on.
        if self.collapse:
            data["collapse"] = True
        if self.peace:
            data["peace"] = True
        if self.designs:                    # stage B (19.1)
            data["designs"] = True
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        """Read the manifest's ``settings`` object. Only ``seed`` is required;
        the rest fall back to the defaults. Unknown keys are ignored. Supply
        on with the economy off is refused (contracts 12.1), and so is navy
        without the economy or without supply (15.2). Command (17.1): the two
        lists are sorted and de-duplicated; command on with no
        ``command_nations``, a ``command_paid`` id that is not in
        ``command_nations`` and either list not empty with command off are
        refused. The adviser (17.17): both lists sorted and de-duplicated; an
        ``adviser_nations`` id not in ``command_nations`` and an
        ``adviser_paid`` id not in ``adviser_nations`` are refused."""
        data = _obj(data, "settings")
        settings = cls(seed=_int(_get(data, "seed", "settings"), "settings seed"))
        if "max_turns" in data:
            settings.max_turns = _int(data["max_turns"], "settings max_turns", 1)
        if "start_date" in data:
            settings.start_date = _str(data["start_date"], "settings start_date")
            _split_date(settings.start_date)
        if "months_per_turn" in data:
            settings.months_per_turn = _int(
                data["months_per_turn"], "settings months_per_turn", 1)
        if "unit_cap" in data:
            settings.unit_cap = _int(data["unit_cap"], "settings unit_cap", 0)
        if "starting_points" in data:
            settings.starting_points = _int(
                data["starting_points"], "settings starting_points", 0)
        if "deadline_s" in data:
            settings.deadline_s = _num(data["deadline_s"], "settings deadline_s", 0)
        if "fog" in data:
            settings.fog = _bool(data["fog"], "settings fog")
        if "memory" in data:
            settings.memory = _bool(data["memory"], "settings memory")
        if "economy" in data:
            settings.economy = _bool(data["economy"], "settings economy")
        if "starting_manpower" in data:
            settings.starting_manpower = _int(
                data["starting_manpower"], "settings starting_manpower", 0)
        if "starting_oil" in data:
            settings.starting_oil = _int(
                data["starting_oil"], "settings starting_oil", 0)
        if "starting_steel" in data:
            settings.starting_steel = _int(
                data["starting_steel"], "settings starting_steel", 0)
        if "supply" in data:
            settings.supply = _bool(data["supply"], "settings supply")
        if settings.supply and not settings.economy:
            raise ValueError("settings supply needs the economy on")
        if "tech" in data:
            settings.tech = _bool(data["tech"], "settings tech")
        if settings.tech and not settings.economy:
            raise ValueError("settings tech needs the economy on")
        if "navy" in data:
            settings.navy = _bool(data["navy"], "settings navy")
        if settings.navy and not (settings.economy and settings.supply):
            raise ValueError("settings navy needs the economy and supply on")
        if "command" in data:
            settings.command = _bool(data["command"], "settings command")
        for key in ("command_nations", "command_paid"):
            if key in data:
                setattr(settings, key, tuple(sorted({
                    _str(item, f"settings {key} entry")
                    for item in _list(data[key], f"settings {key}")})))
        if settings.command and not settings.command_nations:
            raise ValueError("settings command needs at least one nation in command_nations")
        if not settings.command and (settings.command_nations or settings.command_paid):
            raise ValueError(
                "settings command_nations and command_paid must be empty with command off")
        for nation_id in settings.command_paid:
            if nation_id not in settings.command_nations:
                raise ValueError(
                    f"settings command_paid names '{nation_id}', which is not in "
                    f"command_nations")
        for key in ("adviser_nations", "adviser_paid"):
            if key in data:
                setattr(settings, key, tuple(sorted({
                    _str(item, f"settings {key} entry")
                    for item in _list(data[key], f"settings {key}")})))
        for nation_id in settings.adviser_nations:
            if nation_id not in settings.command_nations:
                raise ValueError(
                    f"settings adviser_nations names '{nation_id}', which is not in "
                    f"command_nations")
        for nation_id in settings.adviser_paid:
            if nation_id not in settings.adviser_nations:
                raise ValueError(
                    f"settings adviser_paid names '{nation_id}', which is not in "
                    f"adviser_nations")
        if "collapse" in data:
            settings.collapse = _bool(data["collapse"], "settings collapse")
        if "peace" in data:
            settings.peace = _bool(data["peace"], "settings peace")
        if "designs" in data:
            settings.designs = _bool(data["designs"], "settings designs")
        if settings.designs and not (settings.economy and settings.tech):
            raise ValueError("designs needs the economy and tech")
        return settings


# ---------------------------------------------------------------------------
# Game state
# ---------------------------------------------------------------------------

@dataclass
class UnitOrder:
    type: str                 # "hold" | "move"
    target: str | None = None

    def to_dict(self) -> dict:
        if self.type == "move":
            return {"type": "move", "target": self.target}
        return {"type": self.type}

    @classmethod
    def from_dict(cls, data: dict) -> "UnitOrder":
        data = _obj(data, "unit order")
        order_type = _get(data, "type", "unit order")
        if order_type not in ORDER_TYPES:
            raise ValueError(
                f"unit order type must be 'hold' or 'move', got {order_type!r}")
        if order_type == "move":
            return cls("move", _str(_get(data, "target", "move order"), "move order target"))
        return cls("hold", None)


@dataclass
class General:
    """A named commander of some of a nation's units (contracts 17.2)."""
    name: str
    directive: str
    appointed_turn: int                # the turn in which he was appointed
    directive_turn: int                # the turn in which his directive was last set

    def to_dict(self) -> dict:
        return {"name": self.name, "directive": self.directive,
                "appointed_turn": self.appointed_turn,
                "directive_turn": self.directive_turn}

    @classmethod
    def from_dict(cls, data: dict, what: str = "general") -> "General":
        data = _obj(data, what)
        directive = _get(data, "directive", what)
        if not isinstance(directive, str):
            raise ValueError(f"{what} directive must be a string, got {_kind(directive)}")
        return cls(
            name=_str(_get(data, "name", what), f"{what} name"),
            directive=directive,
            appointed_turn=_int(_get(data, "appointed_turn", what),
                                f"{what} appointed_turn", 0),
            directive_turn=_int(_get(data, "directive_turn", what),
                                f"{what} directive_turn", 0),
        )


@dataclass
class Adviser:
    """A nation's standing adviser (contracts 17.18): no name, no id, no units."""
    question: str
    appointed_turn: int                # the turn in which he was appointed
    question_turn: int                 # the turn in which his question was last set

    def to_dict(self) -> dict:
        return {"question": self.question, "appointed_turn": self.appointed_turn,
                "question_turn": self.question_turn}

    @classmethod
    def from_dict(cls, data: dict, what: str = "adviser") -> "Adviser":
        data = _obj(data, what)
        question = _get(data, "question", what)
        if not isinstance(question, str):
            raise ValueError(f"{what} question must be a string, got {_kind(question)}")
        return cls(
            question=question,
            appointed_turn=_int(_get(data, "appointed_turn", what),
                                f"{what} appointed_turn", 0),
            question_turn=_int(_get(data, "question_turn", what),
                               f"{what} question_turn", 0),
        )


@dataclass
class Unit:
    id: str
    nation: str
    type: str
    region: str
    strength: float
    order: UnitOrder
    general: str | None = None         # the id of the general who commands it (17.2)

    def to_dict(self) -> dict:
        data = {
            "id": self.id,
            "nation": self.nation,
            "type": self.type,
            "region": self.region,
            "strength": float(self.strength),
            "order": self.order.to_dict(),
        }
        # Written only when set, so a command-off turn file keeps its bytes.
        if self.general is not None:
            data["general"] = self.general
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Unit":
        data = _obj(data, "unit")
        unit_id = _str(_get(data, "id", "unit"), "unit id")
        unit_sort_key(unit_id)
        what = f"unit '{unit_id}'"
        general = data.get("general")
        if general is not None:
            general_sort_key(general)
        return cls(
            id=unit_id,
            nation=_str(_get(data, "nation", what), f"{what} nation"),
            type=_str(_get(data, "type", what), f"{what} type"),
            region=_str(_get(data, "region", what), f"{what} region"),
            strength=float(_num(_get(data, "strength", what), f"{what} strength", 0)),
            order=UnitOrder.from_dict(_get(data, "order", what)),
            general=general,
        )


@dataclass
class Ship:
    """A ship at sea (contracts 15.3). Never in ``GameState.units``; its
    ``order`` is ``hold`` or ``move`` with a zone as target."""
    id: str                            # "n1", "n2", ...
    nation: str
    type: str
    zone: str
    strength: float
    order: UnitOrder

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "nation": self.nation,
            "type": self.type,
            "zone": self.zone,
            "strength": float(self.strength),
            "order": self.order.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Ship":
        data = _obj(data, "ship")
        ship_id = _str(_get(data, "id", "ship"), "ship id")
        ship_sort_key(ship_id)
        what = f"ship '{ship_id}'"
        return cls(
            id=ship_id,
            nation=_str(_get(data, "nation", what), f"{what} nation"),
            type=_str(_get(data, "type", what), f"{what} type"),
            zone=_str(_get(data, "zone", what), f"{what} zone"),
            strength=float(_num(_get(data, "strength", what), f"{what} strength", 0)),
            order=UnitOrder.from_dict(_get(data, "order", what)),
        )


@dataclass
class BuildItem:
    nation: str
    unit_type: str            # a unit type's id, or a ship type's (Catalog.buildable)
    region: str
    turns_left: int

    def to_dict(self) -> dict:
        return {"nation": self.nation, "unit_type": self.unit_type,
                "region": self.region, "turns_left": self.turns_left}

    @classmethod
    def from_dict(cls, data: dict) -> "BuildItem":
        what = "build queue item"
        data = _obj(data, what)
        return cls(
            nation=_str(_get(data, "nation", what), f"{what} nation"),
            unit_type=_str(_get(data, "unit_type", what), f"{what} unit_type"),
            region=_str(_get(data, "region", what), f"{what} region"),
            turns_left=_int(_get(data, "turns_left", what), f"{what} turns_left", 0),
        )


@dataclass
class ConstructionItem:
    nation: str
    building: str
    region: str
    turns_left: int

    def to_dict(self) -> dict:
        return {"nation": self.nation, "building": self.building,
                "region": self.region, "turns_left": self.turns_left}

    @classmethod
    def from_dict(cls, data: dict) -> "ConstructionItem":
        what = "construction queue item"
        data = _obj(data, what)
        return cls(
            nation=_str(_get(data, "nation", what), f"{what} nation"),
            building=_str(_get(data, "building", what), f"{what} building"),
            region=_str(_get(data, "region", what), f"{what} region"),
            turns_left=_int(_get(data, "turns_left", what), f"{what} turns_left", 0),
        )


def _opt_int(data: dict, key: str, what: str, minimum: int | None = None) -> int | None:
    """An optional whole number: ``None`` when the key is absent or null."""
    if data.get(key) is None:
        return None
    return _int(data[key], f"{what} {key}", minimum)


@dataclass
class TechState:
    level: int = 0
    progress: int = 0             # points gathered towards the next level

    def to_dict(self) -> dict:
        return {"level": self.level, "progress": self.progress}

    @classmethod
    def from_dict(cls, data: dict, what: str) -> "TechState":
        data = _obj(data, what)
        return cls(level=_int(_get(data, "level", what), f"{what} level", 0),
                   progress=_int(_get(data, "progress", what), f"{what} progress", 0))


@dataclass
class Design:
    """A unit type a nation made (contracts 19.2): a variant of ``base``, a
    unit type of the catalog, with these stats; everything else is the
    base's (``designs.unit_type``)."""
    name: str
    base: str                       # a unit type id of the catalog (never a ship, never a design)
    attack: int
    defense: int
    speed: int                      # 1 or 2
    max_strength: int
    cost: int                       # production points per unit built
    turn: int                       # the turn in which it was made
    retired: int | None = None      # the turn in which it was retired

    def to_dict(self) -> dict:
        """Fields sorted, as the turn file writes them; ``retired`` always."""
        return {"attack": self.attack, "base": self.base, "cost": self.cost,
                "defense": self.defense, "max_strength": self.max_strength,
                "name": self.name, "retired": self.retired, "speed": self.speed,
                "turn": self.turn}

    @classmethod
    def from_dict(cls, data: dict, what: str = "design") -> "Design":
        """Read one design. The caps are not re-checked (a catalog edit must
        not make an old run unreadable); nor is the base against a catalog,
        which the state does not hold: ``designs.with_designs`` refuses a base
        its catalog lacks."""
        data = _obj(data, what)
        for key in ("attack", "base", "cost", "defense", "max_strength", "name",
                    "retired", "speed", "turn"):
            _get(data, key, what)
        base = _str(data["base"], f"{what} base")
        if DESIGN_ID.fullmatch(base):
            raise ValueError(f"{what} base must be a unit type of the catalog, not a "
                             f"design, got {base!r}")
        speed = _int(data["speed"], f"{what} speed", 1)
        if speed not in (1, 2):
            raise ValueError(f"{what} speed must be 1 or 2, got {speed}")
        turn = _int(data["turn"], f"{what} turn", 0)
        retired = None if data["retired"] is None else _int(
            data["retired"], f"{what} retired", 0)
        if retired is not None and retired < turn:
            raise ValueError(f"{what} was retired in turn {retired}, before it was made "
                             f"in turn {turn}")
        return cls(
            name=_str(data["name"], f"{what} name"),
            base=base,
            attack=_int(data["attack"], f"{what} attack", 1),
            defense=_int(data["defense"], f"{what} defense", 1),
            speed=speed,
            max_strength=_int(data["max_strength"], f"{what} max_strength", 1),
            cost=_int(data["cost"], f"{what} cost", 0),
            turn=turn,
            retired=retired,
        )


def design_sort_key(design_id: str) -> tuple[str, int]:
    """A design id's nation and number: "ardenia_d12" -> ("ardenia", 12)
    (``designs.by_number``)."""
    match = DESIGN_ID.fullmatch(design_id) if isinstance(design_id, str) else None
    if match is None:
        raise ValueError(f"not a design id: {design_id!r} (expected '<nation>_d' and a number)")
    return match.group(1), int(match.group(2))


def _designs_from(raw: object, what: str, nation_id: str | None) -> dict[str, Design] | None:
    """A nation state's ``designs``: None when absent or null, otherwise the
    designs by number. Each id is ``<nation_id>_d<n>`` (any nation when
    ``nation_id`` is None)."""
    if raw is None:
        return None
    raw = _obj(raw, f"{what} designs")
    for design_id in raw:
        owner, _ = design_sort_key(design_id)
        if nation_id is not None and owner != nation_id:
            raise ValueError(
                f"{what} has the design id {design_id!r}, which is not {nation_id}_d<n>")
    return {design_id: Design.from_dict(raw[design_id], f"{what} design '{design_id}'")
            for design_id in sorted(raw, key=design_sort_key)}


@dataclass
class NationState:
    production_points: int
    income: int = 0
    manpower: int | None = None           # phase 4: None when economy is off
    manpower_income: int | None = None
    oil: int | None = None                # phase 4 stage B: None unless resources are in play
    steel: int | None = None
    oil_income: int | None = None
    steel_income: int | None = None
    tech: dict[str, TechState] | None = None    # phase 5: None when tech is not in play
    research: dict[str, int] | None = None      # standing allocation; None when not in play
    generals: dict[str, General] | None = None   # phase 6: None when the nation has no staff
    adviser: Adviser | None = None     # stage B: None when the nation has no adviser now
    designs: dict[str, Design] | None = None    # designs on: id -> design, retired ones kept

    def copy(self) -> "NationState":
        return replace(
            self,
            tech=(None if self.tech is None
                  else {fid: replace(level) for fid, level in self.tech.items()}),
            research=None if self.research is None else dict(self.research),
            generals=(None if self.generals is None
                      else {gid: replace(general) for gid, general in self.generals.items()}),
            adviser=None if self.adviser is None else replace(self.adviser),
            designs=(None if self.designs is None
                     else {did: replace(design) for did, design in self.designs.items()}))

    def to_dict(self) -> dict:
        data = {"production_points": self.production_points, "income": self.income}
        if self.manpower is not None:
            data["manpower"] = self.manpower
        if self.manpower_income is not None:
            data["manpower_income"] = self.manpower_income
        for key in ("oil", "steel", "oil_income", "steel_income"):
            if getattr(self, key) is not None:
                data[key] = getattr(self, key)
        if self.tech is not None:
            data["tech"] = {fid: self.tech[fid].to_dict() for fid in sorted(self.tech)}
        if self.research is not None:
            data["research"] = {
                fid: self.research[fid] for fid in sorted(self.research)
                if self.research[fid] > 0}
        if self.generals is not None:
            data["generals"] = {
                gid: self.generals[gid].to_dict()
                for gid in sorted(self.generals, key=general_sort_key)}
        # Written only while the nation has an adviser (17.18).
        if self.adviser is not None:
            data["adviser"] = self.adviser.to_dict()
        # Phase 7 stage B (19.2): the last key, only with designs in play.
        if self.designs is not None:
            data["designs"] = {
                did: self.designs[did].to_dict()
                for did in sorted(self.designs, key=design_sort_key)}
        return data

    @classmethod
    def from_dict(cls, data: dict, nation_id: str | None = None) -> "NationState":
        """``nation_id`` (the key the state holds it under) checks the ids
        of its designs; without it any nation's design id is read."""
        what = "nation state"
        data = _obj(data, what)
        return cls(
            production_points=_int(
                _get(data, "production_points", what), f"{what} production_points"),
            income=_int(data.get("income", 0), f"{what} income"),
            manpower=(None if data.get("manpower") is None
                      else _int(data["manpower"], f"{what} manpower", 0)),
            manpower_income=(None if data.get("manpower_income") is None
                             else _int(data["manpower_income"],
                                       f"{what} manpower_income")),
            oil=_opt_int(data, "oil", what, 0),
            steel=_opt_int(data, "steel", what, 0),
            oil_income=_opt_int(data, "oil_income", what),
            steel_income=_opt_int(data, "steel_income", what),
            tech=(None if data.get("tech") is None else {
                _str(fid, f"{what} tech field"):
                    TechState.from_dict(record, f"{what} tech '{fid}'")
                for fid, record in sorted(_obj(data["tech"], f"{what} tech").items())}),
            research=(None if data.get("research") is None else {
                _str(fid, f"{what} research field"):
                    _int(points, f"{what} research.{fid}", 0)
                for fid, points in sorted(
                    _obj(data["research"], f"{what} research").items())}),
            generals=_generals_from(data.get("generals"), what),
            adviser=(None if data.get("adviser") is None
                     else Adviser.from_dict(data["adviser"], f"{what} adviser")),
            designs=_designs_from(data.get("designs"), what, nation_id),
        )


def _generals_from(raw: object, what: str) -> dict[str, General] | None:
    """A nation state's ``generals``: None when absent or null, otherwise the
    generals in id order. Two names that are equal ignoring case are refused."""
    if raw is None:
        return None
    raw = _obj(raw, f"{what} generals")
    generals: dict[str, General] = {}
    names: set[str] = set()
    for general_id in sorted(raw, key=lambda key: general_sort_key(key)):
        general = General.from_dict(raw[general_id], f"{what} general '{general_id}'")
        if general.name.casefold() in names:
            raise ValueError(
                f"{what} has two generals named {general.name!r} (ignoring case)")
        names.add(general.name.casefold())
        generals[general_id] = general
    return generals


@dataclass
class GameState:
    turn: int
    date: str
    status: str
    outcome: dict | None
    nations: dict[str, NationState]
    owners: dict[str, str]            # region id -> nation id ("regions" in JSON)
    units: dict[str, Unit]            # keyed by id (a sorted list in JSON)
    build_queue: list[BuildItem]
    next_unit_seq: int
    economy: bool = False             # phase 4: whether the economy keys are written
    buildings: dict[str, dict[str, int]] = field(default_factory=dict)
    construction_queue: list[ConstructionItem] = field(default_factory=list)
    supply: bool = False              # phase 4 stage C: whether cut_off is written
    cut_off: dict[str, list[str]] = field(default_factory=dict)
        # nation id -> its owned regions not linked to its capital (supply.py)
    ships: dict[str, Ship] | None = None       # naval step: None when navy is not in play
    next_ship_seq: int = 1
    sea_control: dict[str, str] = field(default_factory=dict)
        # zone id -> the nation controlling it (naval.sea_control), for the
        # turn file only: recomputed by whoever needs it, never read
    next_general_seq: int = 1         # phase 6: the number of the next general's id
    collapse: dict[str, int] | None = None      # collapse on: each nation's clock
    quiet_turns: int | None = None              # peace on: the quiet count
    peace_offers: dict[str, str] | None = None  # peace on: offers made last turn,
                                                # nation id -> "peace" | "surrender"

    def copy(self) -> "GameState":
        """A deep copy: nothing in the result is shared with this state."""
        return GameState(
            turn=self.turn,
            date=self.date,
            status=self.status,
            outcome=_copy.deepcopy(self.outcome),
            nations={nid: nation.copy() for nid, nation in self.nations.items()},
            owners=dict(self.owners),
            units={
                uid: replace(unit, order=replace(unit.order))
                for uid, unit in self.units.items()
            },
            build_queue=[replace(item) for item in self.build_queue],
            next_unit_seq=self.next_unit_seq,
            economy=self.economy,
            buildings={rid: dict(kinds) for rid, kinds in self.buildings.items()},
            construction_queue=[replace(item) for item in self.construction_queue],
            supply=self.supply,
            cut_off={nid: list(regions) for nid, regions in self.cut_off.items()},
            ships=(None if self.ships is None else {
                sid: replace(ship, order=replace(ship.order))
                for sid, ship in self.ships.items()}),
            next_ship_seq=self.next_ship_seq,
            sea_control=dict(self.sea_control),
            next_general_seq=self.next_general_seq,
            collapse=None if self.collapse is None else dict(self.collapse),
            quiet_turns=self.quiet_turns,
            peace_offers=(None if self.peace_offers is None
                          else dict(self.peace_offers)),
        )

    def units_in(self, region_id: str, nation_id: str | None = None) -> list[Unit]:
        """Units in a region, optionally one nation's only, sorted by id."""
        found = [
            unit for unit in self.units.values()
            if unit.region == region_id
            and (nation_id is None or unit.nation == nation_id)
        ]
        found.sort(key=lambda unit: unit_sort_key(unit.id))
        return found

    def units_of(self, nation_id: str) -> list[Unit]:
        """All of a nation's units, sorted by id."""
        found = [unit for unit in self.units.values() if unit.nation == nation_id]
        found.sort(key=lambda unit: unit_sort_key(unit.id))
        return found

    def new_unit(self, nation_id: str, unit_type: str, region_id: str,
                 catalog: Catalog) -> Unit:
        """Create a unit at full strength with a hold order, give it the next
        unit id and add it to ``units``. Capacity and ownership are the
        caller's business."""
        if unit_type not in catalog.units:
            raise ValueError(f"unknown unit type '{unit_type}'")
        unit = Unit(
            id=f"u{self.next_unit_seq}",
            nation=nation_id,
            type=unit_type,
            region=region_id,
            strength=round(float(catalog.units[unit_type].max_strength), 1),
            order=UnitOrder("hold"),
        )
        self.next_unit_seq += 1
        self.units[unit.id] = unit
        return unit

    def ships_in(self, zone_id: str, nation_id: str | None = None) -> list[Ship]:
        """Ships in a sea zone, optionally one nation's only, sorted by id.
        Empty when navy is not in play."""
        found = [ship for ship in (self.ships or {}).values()
                 if ship.zone == zone_id
                 and (nation_id is None or ship.nation == nation_id)]
        found.sort(key=lambda ship: ship_sort_key(ship.id))
        return found

    def ships_of(self, nation_id: str) -> list[Ship]:
        """All of a nation's ships, sorted by id. Empty without navy."""
        found = [ship for ship in (self.ships or {}).values() if ship.nation == nation_id]
        found.sort(key=lambda ship: ship_sort_key(ship.id))
        return found

    def new_ship(self, nation_id: str, ship_type: str, zone_id: str,
                 catalog: Catalog) -> Ship:
        """Create a ship at full strength with a hold order, give it the next
        ship id and add it to ``ships``."""
        if self.ships is None:
            raise ValueError("there are no ships in a game without navy")
        if ship_type not in catalog.ships:
            raise ValueError(f"unknown ship type '{ship_type}'")
        ship = Ship(
            id=f"n{self.next_ship_seq}",
            nation=nation_id,
            type=ship_type,
            zone=zone_id,
            strength=round(float(catalog.ships[ship_type].max_strength), 1),
            order=UnitOrder("hold"),
        )
        self.next_ship_seq += 1
        self.ships[ship.id] = ship
        return ship

    def to_dict(self) -> dict:
        ordered = sorted(self.units.values(), key=lambda unit: unit_sort_key(unit.id))
        data = {
            "turn": self.turn,
            "date": self.date,
            "status": self.status,
            "outcome": _copy.deepcopy(self.outcome),
            "nations": {nid: nation.to_dict() for nid, nation in self.nations.items()},
            "regions": {rid: {"owner": owner} for rid, owner in self.owners.items()},
            "units": [unit.to_dict() for unit in ordered],
            "build_queue": [item.to_dict() for item in self.build_queue],
            "next_unit_seq": self.next_unit_seq,
        }
        # Written only with the economy on, so an economy-off turn file is
        # phase 3's, byte for byte.
        if self.economy:
            data["buildings"] = {
                rid: {kind: self.buildings[rid][kind] for kind in sorted(self.buildings[rid])}
                for rid in sorted(self.buildings)
            }
            data["construction_queue"] = [
                item.to_dict() for item in self.construction_queue]
        # Written only with supply on (stage C), so other turn files keep
        # stage B's bytes.
        if self.supply:
            data["cut_off"] = {
                nid: sorted(self.cut_off[nid]) for nid in sorted(self.cut_off)}
        # Written only with navy in play, so other turn files keep phase 5's bytes.
        if self.ships is not None:
            data["ships"] = [
                ship.to_dict() for ship in sorted(
                    self.ships.values(), key=lambda ship: ship_sort_key(ship.id))]
            data["next_ship_seq"] = self.next_ship_seq
            data["sea_control"] = {
                zid: self.sea_control[zid] for zid in sorted(self.sea_control)}
        # Written only when some nation has a staff (17.2).
        if any(nation.generals is not None for nation in self.nations.values()):
            data["next_general_seq"] = self.next_general_seq
        # Phase 7 (18.2): each only when not None, nations sorted.
        if self.collapse is not None:
            data["collapse"] = {nid: self.collapse[nid] for nid in sorted(self.collapse)}
        if self.quiet_turns is not None:
            data["quiet_turns"] = self.quiet_turns
        if self.peace_offers is not None:
            data["peace_offers"] = {
                nid: self.peace_offers[nid] for nid in sorted(self.peace_offers)}
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        """Read the ``state`` object of a turn file (not the whole file)."""
        what = "state"
        data = _obj(data, what)
        date = _str(_get(data, "date", what), "state date")
        _split_date(date)
        outcome = _get(data, "outcome", what)
        if outcome is not None:
            outcome = _copy.deepcopy(_obj(outcome, "state outcome"))
        raw_nations = _obj(_get(data, "nations", what), "state nations")
        raw_regions = _obj(_get(data, "regions", what), "state regions")
        owners = {}
        for region_id, record in raw_regions.items():
            record = _obj(record, f"state region '{region_id}'")
            owners[region_id] = _str(
                _get(record, "owner", f"state region '{region_id}'"),
                f"state region '{region_id}' owner")
        units: dict[str, Unit] = {}
        loaded = [Unit.from_dict(item)
                  for item in _list(_get(data, "units", what), "state units")]
        for unit in sorted(loaded, key=lambda unit: unit_sort_key(unit.id)):
            if unit.id in units:
                raise ValueError(f"the state has two units with the id '{unit.id}'")
            units[unit.id] = unit
        economy = "buildings" in data
        buildings: dict[str, dict[str, int]] = {}
        construction_queue: list[ConstructionItem] = []
        if economy:
            raw_buildings = _obj(data["buildings"], "state buildings")
            for region_id in sorted(raw_buildings):
                kinds = _obj(raw_buildings[region_id],
                             f"state buildings '{region_id}'")
                buildings[region_id] = {
                    _str(kind, f"state buildings '{region_id}' kind"):
                        _int(kinds[kind], f"state buildings '{region_id}'.{kind}", 1)
                    for kind in sorted(kinds)
                }
            construction_queue = [
                ConstructionItem.from_dict(item)
                for item in _list(data.get("construction_queue", []),
                                  "state construction_queue")
            ]
        supply = "cut_off" in data
        cut_off: dict[str, list[str]] = {}
        if supply:
            raw_cut_off = _obj(data["cut_off"], "state cut_off")
            for nation_id in sorted(raw_cut_off):
                cut_off[_str(nation_id, "state cut_off nation")] = sorted(
                    _str(region_id, f"state cut_off '{nation_id}' region")
                    for region_id in _list(raw_cut_off[nation_id],
                                           f"state cut_off '{nation_id}'"))
        ships: dict[str, Ship] | None = None
        next_ship_seq = 1
        sea_control: dict[str, str] = {}
        if "ships" in data:
            ships = {}
            for ship in sorted((Ship.from_dict(item)
                                for item in _list(data["ships"], "state ships")),
                               key=lambda ship: ship_sort_key(ship.id)):
                if ship.id in ships:
                    raise ValueError(f"the state has two ships with the id '{ship.id}'")
                ships[ship.id] = ship
            next_ship_seq = _int(_get(data, "next_ship_seq", what), "state next_ship_seq", 1)
            raw_control = _obj(data.get("sea_control", {}), "state sea_control")
            sea_control = {
                _str(zone_id, "state sea_control zone"):
                    _str(raw_control[zone_id], f"state sea_control '{zone_id}'")
                for zone_id in sorted(raw_control)}
        nations = {nid: NationState.from_dict(record, nid)
                   for nid, record in raw_nations.items()}
        for unit in units.values():
            if unit.general is None:
                continue
            staff = nations[unit.nation].generals if unit.nation in nations else None
            if not staff or unit.general not in staff:
                raise ValueError(
                    f"unit '{unit.id}' is under general '{unit.general}', who is not a "
                    f"general of its nation '{unit.nation}'")
        next_general_seq = 1
        if "next_general_seq" in data:
            next_general_seq = _int(data["next_general_seq"], "state next_general_seq", 1)
        collapse = None
        if "collapse" in data:
            raw_clocks = _obj(data["collapse"], "state collapse")
            if set(raw_clocks) != set(nations):
                raise ValueError(
                    "state collapse must name exactly the state's nations")
            collapse = {nid: _int(raw_clocks[nid], f"state collapse '{nid}'", 0)
                        for nid in sorted(raw_clocks)}
        quiet_turns = None
        if "quiet_turns" in data:
            quiet_turns = _int(data["quiet_turns"], "state quiet_turns", 0)
        peace_offers = None
        if "peace_offers" in data:
            raw_offers = _obj(data["peace_offers"], "state peace_offers")
            peace_offers = {}
            for nid in sorted(raw_offers):
                if nid not in nations:
                    raise ValueError(
                        f"state peace_offers names '{nid}', which is not a nation of the state")
                kind = _str(raw_offers[nid], f"state peace_offers '{nid}'")
                if kind not in ("peace", "surrender"):
                    raise ValueError(
                        f"state peace_offers '{nid}' must be \"peace\" or \"surrender\", "
                        f"got {kind!r}")
                peace_offers[nid] = kind
        return cls(
            turn=_int(_get(data, "turn", what), "state turn", 0),
            date=date,
            status=_str(_get(data, "status", what), "state status"),
            outcome=outcome,
            nations=nations,
            owners=owners,
            units=units,
            build_queue=[
                BuildItem.from_dict(item)
                for item in _list(_get(data, "build_queue", what), "state build_queue")
            ],
            next_unit_seq=_int(_get(data, "next_unit_seq", what), "state next_unit_seq", 1),
            economy=economy,
            buildings=buildings,
            construction_queue=construction_queue,
            supply=supply,
            cut_off=cut_off,
            ships=ships,
            next_ship_seq=next_ship_seq,
            sea_control=sea_control,
            next_general_seq=next_general_seq,
            collapse=collapse,
            quiet_turns=quiet_turns,
            peace_offers=peace_offers,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def unit_sort_key(unit_id: str) -> int:
    """The number in a unit id: "u43" -> 43. Sorting by this puts u9 before u10."""
    match = _UNIT_ID.fullmatch(unit_id) if isinstance(unit_id, str) else None
    if match is None:
        raise ValueError(f"not a unit id: {unit_id!r} (expected 'u' and a number)")
    return int(match.group(1))


def general_sort_key(general_id: str) -> int:
    """The number in a general's id: "g12" -> 12. Sorting by this puts g9
    before g10 (contracts 17.2)."""
    match = _GENERAL_ID.fullmatch(general_id) if isinstance(general_id, str) else None
    if match is None:
        raise ValueError(f"not a general's id: {general_id!r} (expected 'g' and a number)")
    return int(match.group(1))


def ship_sort_key(ship_id: str) -> int:
    """The number in a ship id: "n12" -> 12. Sorting by this puts n9 before n10."""
    match = _SHIP_ID.fullmatch(ship_id) if isinstance(ship_id, str) else None
    if match is None:
        raise ValueError(f"not a ship id: {ship_id!r} (expected 'n' and a number)")
    return int(match.group(1))


def region_manpower(game_map: GameMap, catalog: Catalog, region_id: str) -> int:
    """Men a region yields each turn: its ``resources["manpower"]`` when it
    has the key, otherwise the default rule for a capital, a city or any
    other region (contracts 10.2)."""
    region = game_map.regions[region_id]
    if "manpower" in region.resources:
        return region.resources["manpower"]
    if any(nation.capital == region_id for nation in game_map.nations):
        return catalog.rule("manpower_default_capital")
    if region.city:
        return catalog.rule("manpower_default_city")
    return catalog.rule("manpower_default")


def uses_resources(game_map: GameMap, settings: Settings) -> bool:
    """Whether oil and steel are in play (contracts 11): the economy is on
    and some region has an ``oil`` or ``steel`` deposit."""
    if not settings.economy:
        return False
    return any("oil" in region.resources or "steel" in region.resources
               for region in game_map.regions.values())


def fort_multiplier(catalog: Catalog, buildings: dict[str, int]) -> float:
    """The defence multiplier one region's buildings give: the product of
    ``defense_mult_per_level ** level`` over its kinds (1.0 for none)."""
    result = 1.0
    for kind in sorted(buildings):
        building = catalog.buildings.get(kind)
        if building is not None:
            result *= building.defense_mult_per_level ** buildings[kind]
    return result


def factory_production(catalog: Catalog, buildings: dict[str, int]) -> int:
    """Production points one region's buildings add: the sum of
    ``production_per_level * level`` over its kinds."""
    total = 0
    for kind in sorted(buildings):
        building = catalog.buildings.get(kind)
        if building is not None:
            total += building.production_per_level * buildings[kind]
    return total


def rng_for(seed: int, turn: int, stream: str) -> random.Random:
    """The only source of randomness in the engine: one generator per
    (seed, turn, stream), seeded from the string "seed:turn:stream"."""
    return random.Random(f"{seed}:{turn}:{stream}")


def _split_date(date: str) -> tuple[int, int]:
    match = _DATE.fullmatch(date) if isinstance(date, str) else None
    if match is None or not 1 <= int(match.group(2)) <= 12:
        raise ValueError(f"not a date: {date!r} (expected YYYY-MM)")
    return int(match.group(1)), int(match.group(2))


def add_months(date: str, months: int) -> str:
    """Move a YYYY-MM date on by a number of months."""
    year, month = _split_date(date)
    total = year * 12 + (month - 1) + months
    if not 0 <= total < 10000 * 12:
        raise ValueError(f"{date} plus {months} months is outside years 0000 to 9999")
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def load_default_catalog() -> Catalog:
    """The catalog that ships with the game (frontlines/data/catalog.json)."""
    path = Path(__file__).resolve().parent / "data" / "catalog.json"
    with open(path, encoding="utf-8") as handle:
        return Catalog.from_dict(json.load(handle))
