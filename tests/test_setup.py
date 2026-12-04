import pytest

from frontlines.model import (
    GameMap,
    NationDef,
    Region,
    Settings,
    UnitOrder,
    load_default_catalog,
)
from frontlines.setup import default_force_size, initial_state

CATALOG = load_default_catalog()


def grid_map(columns: int, rows: int, capacity: int = 4, starting_units=None,
             west_columns: int | None = None) -> GameMap:
    """A grid of plains. 'west' owns the left columns (half of them unless
    ``west_columns`` says otherwise), 'east' the rest. Capitals are in the
    middle row at each end."""
    if west_columns is None:
        west_columns = columns // 2

    def rid(row, column):
        return f"r{row * columns + column + 1:02d}"

    middle = rows // 2
    regions = {}
    for row in range(rows):
        for column in range(columns):
            neighbors = sorted(
                rid(r, c)
                for r, c in ((row - 1, column), (row + 1, column),
                             (row, column - 1), (row, column + 1))
                if 0 <= r < rows and 0 <= c < columns
            )
            capital = row == middle and column in (0, columns - 1)
            regions[rid(row, column)] = Region(
                id=rid(row, column), name=rid(row, column).upper(),
                terrain="urban" if capital else "plains", neighbors=neighbors,
                resources={"production": 6 if capital else 2}, capacity=capacity,
                owner="west" if column < west_columns else "east", city=capital,
            )
    return GameMap(
        name=f"Grid {columns}x{rows}", seed=None, width=1000, height=700,
        nations=[
            NationDef("west", "West", "#b5483a", rid(middle, 0)),
            NationDef("east", "East", "#3a6ea5", rid(middle, columns - 1)),
        ],
        regions=regions,
        starting_units=starting_units,
    )


def by_region(state, nation_id):
    counts = {}
    for unit in state.units_of(nation_id):
        counts[unit.region] = counts.get(unit.region, 0) + 1
    return counts


def test_initial_state_basics():
    game_map = grid_map(6, 5)
    settings = Settings(seed=1, start_date="1925-06", starting_points=35)
    state = initial_state(game_map, CATALOG, settings)
    assert state.turn == 0
    assert state.date == "1925-06"
    assert state.status == "running"
    assert state.outcome is None
    assert state.build_queue == []
    assert set(state.nations) == {"west", "east"}
    for nation in state.nations.values():
        assert nation.production_points == 35
        assert nation.income == 0
    assert state.owners == {rid: region.owner for rid, region in game_map.regions.items()}
    assert state.next_unit_seq == len(state.units) + 1
    assert sorted(state.units, key=lambda uid: int(uid[1:])) == [
        f"u{n}" for n in range(1, len(state.units) + 1)]


def test_default_deployment_on_a_30_region_map():
    game_map = grid_map(6, 5)
    assert len(game_map.regions) == 30
    state = initial_state(game_map, CATALOG, Settings(seed=1))
    west, east = state.units_of("west"), state.units_of("east")
    assert len(west) == len(east)
    assert 12 <= len(west) <= 16
    for side in (west, east):
        types = sorted(unit.type for unit in side)
        assert types.count("infantry") > len(types) // 2
        assert {"artillery", "cavalry", "tank"} <= set(types)
    assert sorted(u.type for u in west) == sorted(u.type for u in east)
    for unit in state.units.values():
        assert unit.strength == CATALOG.units[unit.type].max_strength
        assert isinstance(unit.strength, float)
        assert unit.order == UnitOrder("hold")
        assert game_map.regions[unit.region].owner == unit.nation
    for nation in game_map.nations:
        counts = by_region(state, nation.id)
        assert counts.get(nation.capital, 0) >= 1                  # a garrison
        for region_id, count in counts.items():
            assert count <= game_map.regions[region_id].capacity
        border = {
            rid for rid, region in game_map.regions.items()
            if region.owner == nation.id
            and any(game_map.regions[n].owner != nation.id for n in region.neighbors)
        }
        assert border <= set(counts)                               # every border region held
        assert set(counts) <= border | {nation.capital}            # and nothing in the rear


def test_default_deployment_is_deterministic():
    first = initial_state(grid_map(6, 5), CATALOG, Settings(seed=1))
    second = initial_state(grid_map(6, 5), CATALOG, Settings(seed=1))
    assert first == second
    assert first.to_dict() == second.to_dict()
    # The seed plays no part: the deployment depends on the map alone.
    assert initial_state(grid_map(6, 5), CATALOG, Settings(seed=99)).units == first.units


@pytest.mark.parametrize("columns, rows", [(2, 1), (4, 3), (6, 2), (6, 5), (10, 6)])
def test_default_deployment_scales_and_stays_symmetric(columns, rows):
    game_map = grid_map(columns, rows)
    state = initial_state(game_map, CATALOG, Settings(seed=1))
    west, east = len(state.units_of("west")), len(state.units_of("east"))
    assert west == east == default_force_size(game_map, Settings(seed=1))
    assert west >= 1
    assert abs(west - len(game_map.regions) * 14 / 30) <= 1


def test_default_deployment_respects_the_unit_cap():
    state = initial_state(grid_map(6, 5), CATALOG, Settings(seed=1, unit_cap=5))
    assert len(state.units_of("west")) == len(state.units_of("east")) == 5
    assert initial_state(grid_map(6, 5), CATALOG, Settings(seed=1, unit_cap=0)).units == {}


def test_default_deployment_respects_capacity():
    # One unit per region for West; East has far more room and must still
    # get no more units than West.
    game_map = grid_map(6, 5, capacity=1)
    for region in game_map.regions.values():
        if region.owner == "east":
            region.capacity = 9
    state = initial_state(game_map, CATALOG, Settings(seed=1))
    assert len(state.units_of("west")) == len(state.units_of("east")) == 14
    assert max(by_region(state, "west").values()) == 1
    for unit in state.units.values():
        assert game_map.regions[unit.region].owner == unit.nation


def test_default_deployment_is_limited_by_the_side_with_less_room():
    # West owns one column of five regions holding one unit each: room for 5.
    game_map = grid_map(6, 5, capacity=1, west_columns=1)
    for region in game_map.regions.values():
        if region.owner == "east":
            region.capacity = 9
    settings = Settings(seed=1)
    assert default_force_size(game_map, settings) == 5
    state = initial_state(game_map, CATALOG, settings)
    assert len(state.units_of("west")) == len(state.units_of("east")) == 5
    assert by_region(state, "west") == {rid: 1 for rid in ("r01", "r07", "r13", "r19", "r25")}


def test_starting_units_are_used_in_order():
    listed = [
        {"nation": "east", "type": "tank", "region": "r04"},
        {"nation": "west", "type": "infantry", "region": "r01"},
        {"nation": "west", "type": "artillery", "region": "r02"},
    ]
    state = initial_state(grid_map(4, 1, starting_units=listed), CATALOG, Settings(seed=1))
    assert [(u.id, u.nation, u.type, u.region, u.strength)
            for u in state.units.values()] == [
        ("u1", "east", "tank", "r04", 12.0),
        ("u2", "west", "infantry", "r01", 10.0),
        ("u3", "west", "artillery", "r02", 6.0),
    ]
    assert all(unit.order == UnitOrder("hold") for unit in state.units.values())
    assert state.next_unit_seq == 4


def test_an_empty_starting_units_list_means_no_units():
    state = initial_state(grid_map(4, 1, starting_units=[]), CATALOG, Settings(seed=1))
    assert state.units == {}
    assert state.next_unit_seq == 1


def test_initial_state_does_not_change_the_map():
    game_map = grid_map(6, 5)
    before = game_map.to_dict()
    initial_state(game_map, CATALOG, Settings(seed=1))
    assert game_map.to_dict() == before


@pytest.mark.parametrize("listed, settings, message", [
    ([{"nation": "west", "type": "zeppelin", "region": "r01"}], Settings(seed=1),
     "unit type 'zeppelin'"),
    ([{"nation": "west", "type": "infantry", "region": "r04"}], Settings(seed=1), "owns"),
    ([{"nation": "west", "type": "infantry", "region": "r01"}] * 5, Settings(seed=1),
     "capacity"),
    ([{"nation": "west", "type": "infantry", "region": "r01"},
      {"nation": "west", "type": "infantry", "region": "r02"}], Settings(seed=1, unit_cap=1),
     "unit cap"),
])
def test_initial_state_rejects_bad_starting_units(listed, settings, message):
    with pytest.raises(ValueError, match=message):
        initial_state(grid_map(4, 1, starting_units=listed), CATALOG, settings)


def test_initial_state_validates_the_map_and_terrain():
    broken = grid_map(4, 1)
    broken.regions["r02"].neighbors = ["r03"]
    with pytest.raises(ValueError, match="not symmetric"):
        initial_state(broken, CATALOG, Settings(seed=1))
    swamp = grid_map(4, 1)
    swamp.regions["r02"].terrain = "swamp"
    with pytest.raises(ValueError, match="terrain 'swamp'"):
        initial_state(swamp, CATALOG, Settings(seed=1))
    with pytest.raises(ValueError, match="date"):
        initial_state(grid_map(4, 1), CATALOG, Settings(seed=1, start_date="soon"))
