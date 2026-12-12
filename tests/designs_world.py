"""A small world for the designs tests (contracts 19): ``command_world``'s
map with the economy, tech and designs on, played from turn 1."""

from __future__ import annotations

from dataclasses import replace

from frontlines.model import Design, GameState, Settings, TechState, Unit, UnitOrder
from frontlines.setup import initial_state

from command_world import A, B, CALM, MAP

DESIGNS = Settings(seed=7, economy=True, tech=True, designs=True)
NO_DESIGNS = replace(DESIGNS, designs=False)

# The scripted leaders' designs at the default catalog (19.10).
TANK12 = {"name": "Assault tank", "base": "tank", "attack": 12, "defense": 1,
          "speed": 2, "max_strength": 12}
FORTRESS = {"name": "Fortress infantry", "base": "infantry", "attack": 1, "defense": 7,
            "speed": 1, "max_strength": 10}


def design(name="Assault tank", base="tank", attack=12, defense=1, speed=2,
           max_strength=12, cost=30, turn=1, retired=None) -> Design:
    return Design(name=name, base=base, attack=attack, defense=defense, speed=speed,
                  max_strength=max_strength, cost=cost, turn=turn, retired=retired)


def dstate(settings: Settings = DESIGNS, points=(100, 100), turn: int = 0,
           levels: dict | None = None, designs: dict | None = None,
           units=None, manpower: int = 60) -> GameState:
    """The world at ``turn`` with these points, tech ``levels``
    (``{nation: {field: level}}``), ``designs`` (``{nation: {id: Design}}``)
    and, when given, these units in place of the starting armies."""
    state = initial_state(MAP, CALM, settings)
    state.turn = turn
    for nation_id, pts in zip((A, B), points):
        nation = state.nations[nation_id]
        nation.production_points = pts
        nation.manpower = manpower
        for field_id, level in ((levels or {}).get(nation_id) or {}).items():
            nation.tech[field_id] = TechState(level=level)
        if nation_id in (designs or {}):
            nation.designs = dict(designs[nation_id])
    if units is not None:
        state.units = {unit.id: unit for unit in units}
        state.next_unit_seq = max([int(unit.id[1:]) for unit in units], default=0) + 1
    return state


def U(uid: str, nation: str, region: str, unit_type: str = "infantry",
      strength: float = 10.0, move: str | None = None) -> Unit:
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)
