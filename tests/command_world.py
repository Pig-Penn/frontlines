"""A small hand-built world shared by the command tests (contracts 17).

Land, west to east::

    r08 - r01* - r02 - r03 | r04 - r05 - r06*      * capital
     A     A      A     A     B     B     B
                                  |
                                 r07 (B)

r01 and r06 are urban cities, r02 a plains city; the rest are plains.
Capacities are 4. Each region has a name of its own (r07 is "Dunia").
"""

from __future__ import annotations

from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    General,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    general_sort_key,
    load_default_catalog,
    unit_sort_key,
)

A, B = "ardenia", "valmark"

ROWS = {
    # id: (owner, terrain, production, city, name)
    "r01": (A, "urban", 6, True, "Aldmark"),
    "r02": (A, "plains", 3, True, "Brenn"),
    "r03": (A, "plains", 1, False, "Corvel"),
    "r04": (B, "plains", 1, False, "Dask"),
    "r05": (B, "plains", 3, False, "Ebon"),
    "r06": (B, "urban", 6, True, "Fenmoor"),
    "r07": (B, "plains", 1, False, "Dunia"),
    "r08": (A, "plains", 1, False, "Hollow"),
}
EDGES = [("r08", "r01"), ("r01", "r02"), ("r02", "r03"), ("r03", "r04"),
         ("r04", "r05"), ("r05", "r06"), ("r05", "r07")]


def make_map() -> GameMap:
    neighbors = {rid: [] for rid in ROWS}
    for x, y in EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=name, terrain=terrain, neighbors=sorted(neighbors[rid]),
                    resources={"production": production}, capacity=4, owner=owner,
                    city=city)
        for rid, (owner, terrain, production, city, name) in ROWS.items()
    }
    game_map = GameMap(name="command", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r06")],
                       regions=regions)
    game_map.validate()
    return game_map


MAP = make_map()


def calm_catalog(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules["random_spread"] = 0.0
    catalog.rules.update(rules)
    return catalog


CALM = calm_catalog()

# Both nations have a staff; both pay (PAID) or neither does (FREE).
PAID = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B))
FREE = Settings(seed=7, command=True, command_nations=(A, B))
ONLY_A = Settings(seed=7, command=True, command_nations=(A,), command_paid=(A,))
OFF = Settings(seed=7)


def U(uid: str, nation: str, region: str, general: str | None = None,
      unit_type: str = "infantry", move: str | None = None,
      strength: float | None = None) -> Unit:
    if strength is None:
        strength = CALM.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order, general)


def G(name: str, directive: str = "Hold.", appointed: int = 1,
      directive_turn: int | None = None) -> General:
    return General(name=name, directive=directive, appointed_turn=appointed,
                   directive_turn=appointed if directive_turn is None else directive_turn)


def world(units=(), points=(20, 20), generals=None, settings: Settings = PAID,
          next_general_seq: int | None = None, turn: int = 0) -> GameState:
    """A running state at ``turn``. ``generals`` maps nation id to
    ``{id: General}``; a nation with a staff in ``settings`` and no entry has
    ``{}``, one without a staff has None."""
    generals = generals or {}
    units = {unit.id: unit for unit in sorted(units, key=lambda u: unit_sort_key(u.id))}
    nations = {}
    for nation_id, pts in zip((A, B), points):
        staff = settings.command and nation_id in settings.command_nations
        nations[nation_id] = NationState(
            production_points=pts,
            generals=dict(generals.get(nation_id, {})) if staff else None)
    if next_general_seq is None:
        ids = [general_sort_key(gid) for staff in generals.values() for gid in staff]
        next_general_seq = max(ids, default=0) + 1
    return GameState(
        turn=turn, date="1918-01", status="running", outcome=None, nations=nations,
        owners={rid: ROWS[rid][0] for rid in sorted(ROWS)}, units=units,
        build_queue=[],
        next_unit_seq=max((unit_sort_key(uid) for uid in units), default=0) + 1,
        next_general_seq=next_general_seq)


def kinds(events: list[dict], *types: str) -> list[dict]:
    return [event for event in events if event["type"] in types]
