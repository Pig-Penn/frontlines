"""A small hand-built coast shared by the naval tests (contracts 15).

Land, west to east; every region but r09 is on the coast::

    r09 (A, inland)
     |  \\
    r01* - r02 - r03 | r04 - r05 - r06*      * capital
     A      A     A    B     B     B
                             |     |
                            r07 - r08 (B)

Sea, a chain of zones::

    s01        s02        s03    s04        s05
    r01 r02    r02 r03    r04    r05 r07    r06 r08

r01, r02, r05 and r06 are cities. Terrain is plains, except the urban
capitals. Capacities are 3 (capitals 4).
"""

from __future__ import annotations

from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    SeaZone,
    Settings,
    Ship,
    TechState,
    Unit,
    UnitOrder,
    load_default_catalog,
    ship_sort_key,
    unit_sort_key,
)

A, B = "ardenia", "valmark"

FULL = load_default_catalog()
NAVY = Settings(seed=7, economy=True, supply=True, navy=True)
NAVYTECH = Settings(seed=7, economy=True, supply=True, navy=True, tech=True)
FOGNAVY = Settings(seed=7, economy=True, supply=True, navy=True, fog=True)
SUPPLY = Settings(seed=7, economy=True, supply=True)

ROWS = {
    # id: (owner, terrain, capacity, production, city)
    "r01": (A, "urban", 4, 6, True),
    "r02": (A, "plains", 3, 3, True),
    "r03": (A, "plains", 3, 1, False),
    "r04": (B, "plains", 3, 1, False),
    "r05": (B, "plains", 3, 3, True),
    "r06": (B, "urban", 4, 6, True),
    "r07": (B, "plains", 3, 1, False),
    "r08": (B, "plains", 3, 1, False),
    "r09": (A, "plains", 3, 1, False),
}
EDGES = [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r05"), ("r05", "r06"),
         ("r05", "r07"), ("r06", "r08"), ("r07", "r08"), ("r01", "r09"), ("r02", "r09")]
COASTS = {"s01": ["r01", "r02"], "s02": ["r02", "r03"], "s03": ["r04"],
          "s04": ["r05", "r07"], "s05": ["r06", "r08"]}


def calm_catalog(**rules) -> Catalog:
    """The default catalog without luck in battle and without the grant."""
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(random_spread=0.0, research_grant=0)
    catalog.rules.update(rules)
    return catalog


CALM = calm_catalog()


def coast_map(rows=None, edges=None, coasts=None, rivers=()) -> GameMap:
    rows = rows or ROWS
    neighbors = {rid: [] for rid in rows}
    for x, y in edges or EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    coasts = coasts or COASTS
    ids = sorted(coasts)
    game_map = GameMap(
        name="coast", seed=None, width=100, height=100,
        nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                 NationDef(B, "Valmark", "#3a6ea5", "r06")],
        regions={
            rid: Region(id=rid, name=rid.upper(), terrain=terrain,
                        neighbors=sorted(neighbors[rid]),
                        resources={"production": production, "manpower": 1},
                        capacity=capacity, owner=owner, city=city)
            for rid, (owner, terrain, capacity, production, city) in rows.items()},
        sea=True, rivers=list(rivers),
        sea_zones={
            zid: SeaZone(zid, zid.upper(),
                         [ids[j] for j in (i - 1, i + 1) if 0 <= j < len(ids)],
                         sorted(coasts[zid]))
            for i, zid in enumerate(ids)})
    game_map.validate()
    return game_map


MAP = coast_map()


def U(uid, nation, unit_type, region, move=None, strength=None) -> Unit:
    if strength is None:
        strength = FULL.units[unit_type].max_strength
    return Unit(uid, nation, unit_type, region, float(strength),
                UnitOrder("move", move) if move else UnitOrder("hold"))


def S(sid, nation, ship_type, zone, move=None, strength=None) -> Ship:
    if strength is None:
        strength = FULL.ships[ship_type].max_strength
    return Ship(sid, nation, ship_type, zone, float(strength),
                UnitOrder("move", move) if move else UnitOrder("hold"))


GUARDS = (("u1", A, "r01"), ("u2", B, "r06"))


def world(units=(), ships=(), ports=("r02", "r05"), owners=None, buildings=None,
          points=(200, 200), men=(200, 200), levels=None, turn=0, game_map=MAP,
          guards=True) -> GameState:
    """A state with navy in play: one infantry in each capital (``guards``,
    u1 and u2), the given units, ships and ports, and no oil or steel."""
    units = list(units) + ([U(uid, n, "infantry", r) for uid, n, r in GUARDS] if guards else [])
    units.sort(key=lambda unit: unit_sort_key(unit.id))
    ships = sorted(ships, key=lambda ship: ship_sort_key(ship.id))
    built = {rid: {"port": 1} for rid in ports}
    for rid, kinds in (buildings or {}).items():
        built.setdefault(rid, {}).update(kinds)
    nations = {}
    for index, nation_id in enumerate((A, B)):
        nations[nation_id] = NationState(points[index], manpower=men[index], manpower_income=0)
        if levels is not None:
            nations[nation_id].tech = {
                fid: TechState(level=levels.get(nation_id, {}).get(fid, 0)) for fid in FULL.tech}
            nations[nation_id].research = {}
    return GameState(
        turn=turn, date="1918-01", status="running", outcome=None, nations=nations,
        owners={rid: game_map.regions[rid].owner for rid in sorted(game_map.regions)}
        | (owners or {}),
        units={unit.id: unit for unit in units}, build_queue=[],
        next_unit_seq=max((unit_sort_key(u.id) for u in units), default=0) + 1,
        economy=True, buildings=built, supply=True,
        ships={ship.id: ship for ship in ships},
        next_ship_seq=max((ship_sort_key(s.id) for s in ships), default=0) + 1)


def kinds(events, *types) -> list[dict]:
    return [event for event in events if event["type"] in types]
