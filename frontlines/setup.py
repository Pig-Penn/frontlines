"""Building the state a game starts from (docs/contracts.md section 6.2)."""

from __future__ import annotations

from .command import has_staff
from .designs import uses_designs
from .model import (
    Catalog,
    GameMap,
    GameState,
    NationState,
    Settings,
    TechState,
    add_months,
    uses_resources,
)
from .naval import PORT, is_coastal, sea_control, uses_navy
from .supply import cut_off_all, uses_supply
from .tech import region_distance, uses_tech

# The default deployment: the capital garrison is all infantry, and the field
# force cycles through FIELD_MIX so both sides start with a few guns, horse
# and one tank. A type missing from the catalog falls back to infantry.
DEFAULT_UNIT_TYPE = "infantry"
FIELD_MIX = ("infantry", "infantry", "artillery", "infantry", "cavalry",
             "infantry", "tank")


def initial_state(game_map: GameMap, catalog: Catalog, settings: Settings) -> GameState:
    """The state at turn 0.

    Units come from the map's ``starting_units`` when it has that list (even
    an empty one). Otherwise each nation gets the same default force. Raises
    ValueError when the map, the catalog and the settings do not fit together.
    """
    catalog = catalog.for_settings(settings)       # contracts 13.2
    game_map.validate()
    if game_map.islands() and not uses_navy(settings):
        raise ValueError("this map has islands; it needs navy")
    add_months(settings.start_date, 0)   # raises on a malformed date
    for region_id in sorted(game_map.regions):
        terrain = game_map.regions[region_id].terrain
        if terrain not in catalog.terrain:
            raise ValueError(
                f"region '{region_id}' has terrain '{terrain}', "
                f"which is not in the catalog")

    nation_ids = sorted(nation.id for nation in game_map.nations)
    state = GameState(
        turn=0,
        date=settings.start_date,
        status="running",
        outcome=None,
        nations={
            nation_id: NationState(production_points=settings.starting_points)
            for nation_id in nation_ids
        },
        owners={
            region_id: game_map.regions[region_id].owner
            for region_id in sorted(game_map.regions)
        },
        units={},
        build_queue=[],
        next_unit_seq=1,
    )
    if settings.economy:
        # Phase 4 (contracts 10.4): men to spend, and nothing built yet.
        state.economy = True
        for nation in state.nations.values():
            nation.manpower = settings.starting_manpower
            nation.manpower_income = 0
        if uses_resources(game_map, settings):
            # Phase 4 stage B (contracts 11.3): oil and steel to spend.
            for nation in state.nations.values():
                nation.oil = settings.starting_oil
                nation.steel = settings.starting_steel
                nation.oil_income = 0
                nation.steel_income = 0

    if uses_tech(settings):
        # Phase 5 (contracts 13.4): level 0 in every field, nothing allocated.
        for nation in state.nations.values():
            nation.tech = {fid: TechState() for fid in sorted(catalog.tech)}
            nation.research = {}

    if settings.navy:
        # Naval step (contracts 15.3): a port and a small fleet each. Before
        # supply, which can run over the sea.
        _deploy_navy(state, game_map, catalog, settings)

    if uses_supply(settings):
        # Phase 4 stage C (contracts 12.3): every list empty on a generated map.
        state.supply = True
        state.cut_off = cut_off_all(state, game_map, catalog)

    if settings.command:
        # Phase 6 (contracts 17.2): an empty staff for each nation that has
        # one; every unit starts under its leader.
        known = {nation.id for nation in game_map.nations}
        for nation_id in settings.command_nations:
            if nation_id not in known:
                raise ValueError(
                    f"settings command_nations names '{nation_id}', which is not a "
                    f"nation on this map")
        for nation_id in sorted(state.nations):
            if has_staff(settings, nation_id):
                state.nations[nation_id].generals = {}

    if settings.collapse:
        # Phase 7 (contracts 18.2): every nation's collapse clock at 0.
        state.collapse = {nation_id: 0 for nation_id in nation_ids}
    if settings.peace:
        state.quiet_turns = 0
        state.peace_offers = {}
    if uses_designs(settings):
        # Phase 7 stage B (contracts 19.2): no design yet. The starting armies
        # below read the un-merged catalog: there is no design at turn 0.
        for nation_id in sorted(state.nations):
            state.nations[nation_id].designs = {}

    if game_map.starting_units is not None:
        _deploy_listed(state, game_map, catalog, settings)
    else:
        _deploy_default(state, game_map, catalog, settings)
    return state


def starting_port(game_map: GameMap, nation_id: str) -> str:
    """Where a nation's first port goes (contracts 15.3): its coastal city
    farthest, in region steps, from the nearest enemy region; ties go to a
    city that is not the capital, then to the first id. With no coastal city,
    the same among its coastal regions. ValueError without a coast."""
    coast = [region_id for region_id, region in game_map.regions.items()
             if region.owner == nation_id and is_coastal(game_map, region_id)
             and not game_map.is_island(region_id)]
    if not coast:
        raise ValueError(
            f"nation '{nation_id}' owns no region on the coast of a sea zone, so it "
            f"cannot have a port; this map cannot be played with navy")
    enemy = {region_id for region_id, region in game_map.regions.items()
             if region.owner != nation_id and not game_map.is_island(region_id)}
    capital = game_map.nation(nation_id).capital
    choices = [region_id for region_id in coast if game_map.regions[region_id].city] or coast
    return min(choices, key=lambda region_id: (
        -(region_distance(game_map, enemy, region_id) or 0),
        region_id == capital, region_id))


def _deploy_navy(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings) -> None:
    """Each nation's port and its ``starting`` ships of each type, types in id
    order, in the port's first zone that no enemy starting port touches, or its
    first when all are shared; nations in sorted order."""
    if not uses_navy(settings):
        raise ValueError("navy needs the economy and supply on")
    if not game_map.sea_zones:
        raise ValueError("this map has no sea zones, so it cannot be played with navy")
    if PORT not in catalog.buildings:
        raise ValueError(f"the catalog has no '{PORT}' building, which navy needs")
    state.ships = {}
    ports = {nation_id: starting_port(game_map, nation_id) for nation_id in sorted(state.nations)}
    for nation_id, port in ports.items():
        state.buildings[port] = {PORT: 1}
        shared = {zone for other, enemy_port in ports.items() if other != nation_id
                  for zone in game_map.zones_of(enemy_port)}
        zone = min(game_map.zones_of(port), key=lambda zone: (zone in shared, zone))
        for type_id in sorted(catalog.ships):
            for _ in range(catalog.ships[type_id].starting):
                state.new_ship(nation_id, type_id, zone, catalog)
    state.sea_control = sea_control(state, catalog)


def _deploy_listed(state: GameState, game_map: GameMap, catalog: Catalog,
                   settings: Settings) -> None:
    """Place the map's starting_units, in the order they are listed.
    ``GameMap.validate`` has already checked nations, regions and capacity."""
    counts: dict[str, int] = {}
    for index, entry in enumerate(game_map.starting_units):
        if entry["type"] not in catalog.units:
            raise ValueError(
                f"starting_units[{index}] has unit type '{entry['type']}', "
                f"which is not in the catalog")
        counts[entry["nation"]] = counts.get(entry["nation"], 0) + 1
    for nation_id in sorted(counts):
        if counts[nation_id] > settings.unit_cap:
            raise ValueError(
                f"starting_units gives '{nation_id}' {counts[nation_id]} units, "
                f"above the unit cap of {settings.unit_cap}")
    for entry in game_map.starting_units:
        state.new_unit(entry["nation"], entry["type"], entry["region"], catalog)


def default_force_size(game_map: GameMap, settings: Settings) -> int:
    """How many units each nation gets in the default deployment: 14 a side on
    a 30-region map, in proportion on other sizes, and never more than the
    unit cap or than either nation has room for (so both sides are equal)."""
    target = max(1, (len(game_map.regions) * 14 + 15) // 30)
    room = min(
        sum(region.capacity for rid, region in game_map.regions.items()
            if region.owner == nation.id and not game_map.is_island(rid))
        for nation in game_map.nations
    )
    return max(0, min(target, settings.unit_cap, room))


def default_placements(game_map: GameMap, nation_id: str, count: int) -> list[str]:
    """Where a nation's default force goes: one region id per unit, in
    placement order. A garrison goes in the capital (one unit per six, at
    least one). The rest are dealt one at a time along the regions that
    border the enemy, in region-id order, skipping full regions. Units that
    do not fit on the border go to the nation's other regions the same way."""
    owned = sorted(rid for rid, region in game_map.regions.items()
                   if region.owner == nation_id and not game_map.is_island(rid))
    free = {rid: game_map.regions[rid].capacity for rid in owned}
    capital = game_map.nation(nation_id).capital
    placements: list[str] = []

    garrison = min(count, max(1, count // 6), free[capital])
    for _ in range(garrison):
        free[capital] -= 1
        placements.append(capital)

    border = [
        rid for rid in owned
        if any(game_map.regions[neighbor].owner != nation_id
               for neighbor in game_map.regions[rid].neighbors)
    ]
    interior = [rid for rid in owned if rid not in border]
    for group in (border, interior):
        while len(placements) < count:
            with_room = [rid for rid in group if free[rid] > 0]
            if not with_room:
                break
            for rid in with_room:
                if len(placements) == count:
                    break
                free[rid] -= 1
                placements.append(rid)
    return placements


def _deploy_default(state: GameState, game_map: GameMap, catalog: Catalog,
                    settings: Settings) -> None:
    if DEFAULT_UNIT_TYPE not in catalog.units:
        raise ValueError(
            f"the default deployment needs unit type '{DEFAULT_UNIT_TYPE}', "
            f"which is not in the catalog; give the map a starting_units list")
    count = default_force_size(game_map, settings)
    for nation_id in sorted(nation.id for nation in game_map.nations):
        capital = game_map.nation(nation_id).capital
        field_index = 0
        for region_id in default_placements(game_map, nation_id, count):
            unit_type = DEFAULT_UNIT_TYPE
            if region_id != capital:
                unit_type = FIELD_MIX[field_index % len(FIELD_MIX)]
                field_index += 1
                if unit_type not in catalog.units:
                    unit_type = DEFAULT_UNIT_TYPE
            state.new_unit(nation_id, unit_type, region_id, catalog)
