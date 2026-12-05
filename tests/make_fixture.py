"""Write the sample run in tests/fixtures/sample_run/.

Run from the project root:

    python tests/make_fixture.py

The viewer is built against this run, so it is meant to be a faithful example
of every file format in docs/contracts.md section 3. There is no engine behind
it: the five turns below are a story told by hand. The battle results are
picked by hand too (roughly what section 5.2 would give), but everything else
is worked out from the story by the ``Story`` helper, which follows the
bookkeeping of section 5 (orders, movement, recovery, production, income,
victory, advance) and checks the rules it can as it goes. That keeps the
events and the states in step with each other.

The output is deterministic: running the script twice gives the same bytes.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontlines.model import (  # noqa: E402
    FORMAT_VERSION,
    RUN_FORMAT,
    BuildItem,
    Catalog,
    GameMap,
    GameState,
    NationDef,
    Region,
    Settings,
    UnitOrder,
    add_months,
    load_default_catalog,
    unit_sort_key,
)
from frontlines.setup import initial_state  # noqa: E402
from frontlines.storage import (  # noqa: E402
    CATALOG_NAME,
    MANIFEST_NAME,
    MAP_NAME,
    TURNS_DIR,
    RunDir,
)

RUN_ID = "sample_run"
FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"
CREATED = "2026-12-04T18:30:00Z"   # fixed, so the manifest is reproducible
CLAUDE_MODEL = "claude-haiku-5-5"

SETTINGS = Settings(seed=42)

LEADER_SPECS = {
    "ardenia": {"kind": "scripted", "strategy": "aggressor"},
    "valmark": {"kind": "claude", "model": CLAUDE_MODEL},
}


# ---------------------------------------------------------------------------
# The map: a 4 x 3 grid of four-sided regions with the corners nudged about.
#
#     r01 r02 | r03 r04        Ardenia holds the two western columns,
#     r05 r06 | r07 r08        Valmark the two eastern ones. Capitals are
#     r09 r10 | r11 r12        r05 (Halden) and r08 (Valgrad).
# ---------------------------------------------------------------------------

COLUMNS = 4
ROWS = 3

# Corner points, one row of the lattice per line (ROWS + 1 by COLUMNS + 1).
CORNERS = [
    [(0.0, 0.0), (240.0, 0.0), (520.0, 0.0), (760.0, 0.0), (1000.0, 0.0)],
    [(0.0, 225.0), (265.0, 250.0), (490.0, 215.0), (735.0, 245.0), (1000.0, 230.0)],
    [(0.0, 470.0), (235.0, 455.0), (515.0, 480.0), (770.0, 450.0), (1000.0, 475.0)],
    [(0.0, 700.0), (255.0, 700.0), (485.0, 700.0), (745.0, 700.0), (1000.0, 700.0)],
]

# name, terrain, production, capacity, owner, city: row by row.
REGION_ROWS = [
    ("Norhaven", "forest", 2, 3, "ardenia", False),
    ("Greywatch", "hills", 2, 3, "ardenia", False),
    ("Stonereach", "mountains", 1, 2, "valmark", False),
    ("Eastmere", "forest", 2, 3, "valmark", False),
    ("Halden", "urban", 6, 6, "ardenia", True),
    ("Midvale", "plains", 3, 4, "ardenia", False),
    ("Kessel", "hills", 3, 4, "valmark", False),
    ("Valgrad", "urban", 6, 6, "valmark", True),
    ("Southmoor", "plains", 2, 3, "ardenia", False),
    ("Brackford", "plains", 4, 4, "ardenia", True),
    ("Dunmere", "hills", 2, 4, "valmark", False),
    ("Tarn", "plains", 4, 2, "valmark", True),
]

STARTING_UNITS = [
    ("ardenia", "infantry", "r05"),    # u1
    ("ardenia", "artillery", "r05"),   # u2
    ("ardenia", "infantry", "r06"),    # u3
    ("ardenia", "infantry", "r06"),    # u4
    ("ardenia", "cavalry", "r10"),     # u5
    ("ardenia", "infantry", "r02"),    # u6
    ("ardenia", "infantry", "r10"),    # u7
    ("ardenia", "tank", "r05"),        # u8
    ("valmark", "infantry", "r08"),    # u9
    ("valmark", "artillery", "r08"),   # u10
    ("valmark", "infantry", "r07"),    # u11
    ("valmark", "infantry", "r07"),    # u12
    ("valmark", "cavalry", "r11"),     # u13
    ("valmark", "infantry", "r11"),    # u14
    ("valmark", "infantry", "r03"),    # u15
    ("valmark", "tank", "r12"),        # u16
]


def _region_id(row: int, column: int) -> str:
    return f"r{row * COLUMNS + column + 1:02d}"


def build_map() -> GameMap:
    regions: dict[str, Region] = {}
    for index, (name, terrain, production, capacity, owner, city) in enumerate(REGION_ROWS):
        row, column = divmod(index, COLUMNS)
        polygon = [
            CORNERS[row][column],
            CORNERS[row][column + 1],
            CORNERS[row + 1][column + 1],
            CORNERS[row + 1][column],
        ]
        center = (
            round(sum(x for x, _ in polygon) / 4, 1),
            round(sum(y for _, y in polygon) / 4, 1),
        )
        neighbors = sorted(
            _region_id(r, c)
            for r, c in ((row - 1, column), (row + 1, column),
                         (row, column - 1), (row, column + 1))
            if 0 <= r < ROWS and 0 <= c < COLUMNS
        )
        region_id = _region_id(row, column)
        regions[region_id] = Region(
            id=region_id, name=name, terrain=terrain, neighbors=neighbors,
            resources={"production": production}, capacity=capacity,
            owner=owner, city=city, center=center, polygon=polygon,
        )
    game_map = GameMap(
        name="Sample map",
        seed=None,
        width=1000,
        height=700,
        nations=[
            NationDef(id="ardenia", name="Ardenia", color="#b5483a", capital="r05"),
            NationDef(id="valmark", name="Valmark", color="#3a6ea5", capital="r08"),
        ],
        regions=regions,
        starting_units=[
            {"nation": nation, "type": unit_type, "region": region}
            for nation, unit_type, region in STARTING_UNITS
        ],
    )
    game_map.validate()
    return game_map


# ---------------------------------------------------------------------------
# The story helper
# ---------------------------------------------------------------------------

class Story:
    """Holds the state and collects one turn's events. Each method does one
    thing the engine would do, to the state and to the event list together."""

    def __init__(self, game_map: GameMap, catalog: Catalog, settings: Settings):
        self.map = game_map
        self.catalog = catalog
        self.settings = settings
        self.state: GameState = initial_state(game_map, catalog, settings)
        self.events: list[dict] = []
        self.fought: set[str] = set()
        self.steps: dict[str, int] = {}

    # -- small helpers ------------------------------------------------------

    def _emit(self, event_type: str, **fields) -> None:
        self.events.append({"type": event_type, **fields})

    def _unit(self, unit_id: str):
        return self.state.units[unit_id]

    def _room(self, region_id: str, nation_id: str) -> int:
        used = len(self.state.units_in(region_id, nation_id))
        return self.map.regions[region_id].capacity - used

    def _step(self, unit_id: str, to: str, tick: int) -> None:
        """Common checks for anything that moves a unit one region."""
        unit = self._unit(unit_id)
        assert to in self.map.regions[unit.region].neighbors, (unit_id, unit.region, to)
        speed = self.catalog.units[unit.type].speed
        self.steps[unit_id] = self.steps.get(unit_id, 0) + 1
        assert tick <= speed and self.steps[unit_id] <= speed, (unit_id, tick)

    def _arrive(self, unit_id: str, to: str) -> None:
        unit = self._unit(unit_id)
        unit.region = to
        if unit.order.type == "move" and unit.order.target == to:
            unit.order = UnitOrder("hold")

    # -- step 1: orders -----------------------------------------------------

    def accept(self, nation_id: str, raw: dict, drop_units=(), drop_builds=()) -> None:
        """Apply a leader's raw orders, except the unit ids in ``drop_units``
        and the builds (by position) in ``drop_builds``, which were rejected."""
        for item in raw["unit_orders"]:
            unit_ids = [uid for uid in item["unit_ids"] if uid not in drop_units]
            if not unit_ids:
                continue
            if item["action"] == "move":
                order = UnitOrder("move", item["target"])
                assert order.target in self.map.regions
            else:
                order = UnitOrder("hold")
            for unit_id in unit_ids:
                assert self._unit(unit_id).nation == nation_id, unit_id
                self._unit(unit_id).order = replace(order)
            self._emit("order_set", nation=nation_id, units=unit_ids,
                       order=order.to_dict())
        nation = self.state.nations[nation_id]
        for index, item in enumerate(raw["builds"]):
            if index in drop_builds:
                continue
            unit_type = self.catalog.units[item["unit_type"]]
            region = self.map.regions[item["region"]]
            assert region.city and self.state.owners[region.id] == nation_id, item
            for _ in range(item["count"]):
                assert nation.production_points >= unit_type.cost, item
                nation.production_points -= unit_type.cost
                self.state.build_queue.append(
                    BuildItem(nation_id, unit_type.id, region.id, unit_type.build_turns))
                self._emit("build_started", nation=nation_id, unit_type=unit_type.id,
                           region=region.id, cost=unit_type.cost)

    # -- step 2: movement and combat ---------------------------------------

    def move(self, unit_id: str, to: str, tick: int) -> None:
        """A unit enters a region its nation already owns."""
        unit = self._unit(unit_id)
        assert self.state.owners[to] == unit.nation, (unit_id, to)
        assert self._room(to, unit.nation) > 0, (unit_id, to)
        self._step(unit_id, to, tick)
        self._emit("move", unit=unit_id, nation=unit.nation,
                   **{"from": unit.region, "to": to}, tick=tick)
        self._arrive(unit_id, to)

    def blocked(self, unit_id: str, to: str, tick: int) -> None:
        """A unit cannot enter a region its nation owns: it is full."""
        unit = self._unit(unit_id)
        assert self.state.owners[to] == unit.nation, (unit_id, to)
        assert self._room(to, unit.nation) <= 0, (unit_id, to)
        assert to in self.map.regions[unit.region].neighbors
        self._emit("move_blocked", unit=unit_id, nation=unit.nation,
                   **{"from": unit.region, "to": to}, tick=tick, reason="capacity")

    def battle(self, *, tick: int, kind: str, region: str, attackers: list[str],
               defenders: list[str], origins: list[str], rounds: int, result: str,
               after: dict[str, float], winner: str | None = None) -> None:
        """One battle. ``after`` gives every unit's strength when it is over;
        0 means the unit was destroyed. Losses are worked out from that."""
        attacker = self._unit(attackers[0]).nation
        defender = self._unit(defenders[0]).nation
        assert attacker != defender
        assert set(after) == set(attackers) | set(defenders)
        assert 1 <= rounds <= self.catalog.rules["battle_rounds"]
        assert all(self._unit(uid).nation == attacker for uid in attackers)
        assert all(self._unit(uid).nation == defender for uid in defenders)
        assert attackers == sorted(attackers, key=unit_sort_key)
        assert defenders == sorted(defenders, key=unit_sort_key)
        if kind == "assault":
            assert result in ("attacker_won", "defender_held")
            assert winner is None
            assert origins == sorted({self._unit(uid).region for uid in attackers})
            assert all(region in self.map.regions[origin].neighbors for origin in origins)
            assert all(self._unit(uid).region == region for uid in defenders)
            assert self.state.owners[region] == defender
        else:
            assert kind == "clash"
            assert attacker < defender        # the nation whose id sorts first
            assert all(self._unit(uid).region != region for uid in attackers)
            assert all(self._unit(uid).region == region for uid in defenders)
            assert origins == sorted(
                {self._unit(uid).region for uid in attackers + defenders})

        losses = {
            attacker: {"strength_lost": 0.0, "destroyed": []},
            defender: {"strength_lost": 0.0, "destroyed": []},
        }
        destroyed = []
        for unit_id in sorted(after, key=unit_sort_key):
            unit = self._unit(unit_id)
            left = round(float(after[unit_id]), 1)
            assert 0 <= left <= unit.strength, (unit_id, unit.strength, left)
            side = losses[unit.nation]
            side["strength_lost"] = round(side["strength_lost"] + unit.strength - left, 1)
            unit.strength = left
            self.fought.add(unit_id)
            if left == 0:
                side["destroyed"].append(unit_id)
                destroyed.append(unit_id)

        event = {
            "tick": tick, "kind": kind, "region": region,
            "attacker": attacker, "defender": defender,
            "attacker_units": list(attackers), "defender_units": list(defenders),
            "origins": list(origins), "rounds": rounds, "result": result,
            "losses": losses,
        }
        if kind == "clash":
            event["winner"] = winner
        self._emit("battle", **event)
        for unit_id in destroyed:
            self._destroy(unit_id, "combat")

    def take(self, region: str, unit_ids: list[str], tick: int) -> None:
        """Attackers enter an enemy region and capture it."""
        nation = self._unit(unit_ids[0]).nation
        previous = self.state.owners[region]
        assert previous != nation
        assert len(unit_ids) <= self.map.regions[region].capacity
        for unit_id in unit_ids:
            unit = self._unit(unit_id)
            self._step(unit_id, region, tick)
            self._emit("move", unit=unit_id, nation=unit.nation,
                       **{"from": unit.region, "to": region}, tick=tick)
            self._arrive(unit_id, region)
        self._emit("capture", region=region, from_owner=previous, to_owner=nation,
                   tick=tick)
        self.state.owners[region] = nation

    def retreat(self, unit_id: str, to: str, tick: int) -> None:
        unit = self._unit(unit_id)
        assert to in self.map.regions[unit.region].neighbors, (unit_id, to)
        assert self.state.owners[to] == unit.nation, (unit_id, to)
        assert self._room(to, unit.nation) > 0, (unit_id, to)
        self._emit("retreat", unit=unit_id, nation=unit.nation,
                   **{"from": unit.region, "to": to}, tick=tick)
        unit.region = to
        unit.order = UnitOrder("hold")

    def no_retreat(self, unit_id: str) -> None:
        """A unit that has to retreat and has nowhere to go."""
        unit = self._unit(unit_id)
        for neighbor in self.map.regions[unit.region].neighbors:
            assert (self.state.owners[neighbor] != unit.nation
                    or self._room(neighbor, unit.nation) <= 0), (unit_id, neighbor)
        self._destroy(unit_id, "no_retreat")

    def _destroy(self, unit_id: str, cause: str) -> None:
        unit = self._unit(unit_id)
        self._emit("unit_destroyed", unit=unit_id, nation=unit.nation,
                   unit_type=unit.type, region=unit.region, cause=cause)
        del self.state.units[unit_id]

    # -- steps 3 to 7 ---------------------------------------------------------

    def end_turn(self) -> list[dict]:
        """Recovery, production, income, victory and advance. Returns the
        turn's events and gets ready for the next turn."""
        state = self.state
        nation_ids = sorted(state.nations)

        # 3. Recovery.
        gain = self.catalog.rules["recovery_per_turn"]
        for unit in state.units.values():
            if unit.id not in self.fought and state.owners[unit.region] == unit.nation:
                most = float(self.catalog.units[unit.type].max_strength)
                unit.strength = round(min(most, unit.strength + gain), 1)

        # 4. Production.
        waiting = []
        for item in state.build_queue:
            item.turns_left = max(0, item.turns_left - 1)
            if item.turns_left > 0:
                waiting.append(item)
            elif state.owners[item.region] != item.nation:
                self._emit("build_lost", nation=item.nation, unit_type=item.unit_type,
                           region=item.region)
            elif self._room(item.region, item.nation) <= 0:
                self._emit("build_delayed", nation=item.nation, unit_type=item.unit_type,
                           region=item.region, reason="capacity")
                waiting.append(item)
            else:
                unit = state.new_unit(item.nation, item.unit_type, item.region,
                                      self.catalog)
                self._emit("unit_built", unit=unit.id, nation=unit.nation,
                           unit_type=unit.type, region=unit.region)
        state.build_queue = waiting

        # 5. Income.
        for nation_id in nation_ids:
            amount = sum(
                self.map.regions[region_id].resources["production"]
                for region_id, owner in state.owners.items() if owner == nation_id
            )
            state.nations[nation_id].income = amount
            state.nations[nation_id].production_points += amount
            self._emit("income", nation=nation_id, amount=amount)

        # 6. Victory.
        new_turn = state.turn + 1
        holds_enemy_capital = {
            nation_id: state.owners[
                self.map.nation(self.map.enemy_of(nation_id)).capital] == nation_id
            for nation_id in nation_ids
        }
        outcome_type = winner = None
        if all(holds_enemy_capital.values()):
            outcome_type = "mutual_capture"
        elif any(holds_enemy_capital.values()):
            outcome_type = "capital_capture"
            winner = next(n for n in nation_ids if holds_enemy_capital[n])
        elif new_turn == self.settings.max_turns:
            outcome_type = "era_end"
        if outcome_type is not None:
            state.status = "finished"
            state.outcome = {
                "type": outcome_type,
                "winner": winner,
                "turn": new_turn,
                "strength": {
                    nation_id: {
                        "units": len(state.units_of(nation_id)),
                        "total_strength": round(
                            sum(unit.strength for unit in state.units_of(nation_id)), 1),
                        "regions": sum(
                            1 for owner in state.owners.values() if owner == nation_id),
                        "production_points": state.nations[nation_id].production_points,
                    }
                    for nation_id in nation_ids
                },
            }
            self._emit("game_over", outcome=state.to_dict()["outcome"])

        # 7. Advance.
        state.turn = new_turn
        state.date = add_months(state.date, self.settings.months_per_turn)

        self._check()
        events, self.events = self.events, []
        self.fought = set()
        self.steps = {}
        return events

    def _check(self) -> None:
        """What must be true of the state at the end of every turn."""
        state = self.state
        for unit in state.units.values():
            assert state.owners[unit.region] == unit.nation, unit
            most = self.catalog.units[unit.type].max_strength
            assert 0 < unit.strength <= most, unit
            assert unit.strength == round(unit.strength, 1), unit
            assert isinstance(unit.strength, float), unit
            assert unit_sort_key(unit.id) < state.next_unit_seq, unit
            if unit.order.type == "move":
                assert unit.order.target in self.map.regions, unit
                assert unit.order.target != unit.region, unit
        for region_id, region in self.map.regions.items():
            for nation_id in state.nations:
                assert len(state.units_in(region_id, nation_id)) <= region.capacity, region_id
        for nation_id in state.nations:
            queued = sum(1 for item in state.build_queue if item.nation == nation_id)
            assert len(state.units_of(nation_id)) + queued <= self.settings.unit_cap
            assert state.nations[nation_id].production_points >= 0
        for item in state.build_queue:
            assert state.owners[item.region] == item.nation, item


# ---------------------------------------------------------------------------
# Orders and leader records
# ---------------------------------------------------------------------------

def unit_order(unit_ids: list[str], action: str, target: str | None = None) -> dict:
    return {"unit_ids": unit_ids, "action": action, "target": target}


def build_order(unit_type: str, region: str, count: int = 1) -> dict:
    return {"unit_type": unit_type, "region": region, "count": count}


def scripted_leader(raw: dict) -> dict:
    return {
        "kind": "scripted", "model": None,
        "commentary": raw["commentary"],
        "missed_deadline": False, "miss_reason": None,
        "latency_s": 0.0,
        "usage": {"input_tokens": 0, "output_tokens": 0,
                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
        "cost_usd": 0.0,
    }


def claude_leader(raw: dict, *, latency_s: float, input_tokens: int,
                  output_tokens: int, cache_read: int, cache_creation: int,
                  cost_usd: float) -> dict:
    return {
        "kind": "claude", "model": CLAUDE_MODEL,
        "commentary": raw["commentary"],
        "missed_deadline": False, "miss_reason": None,
        "latency_s": latency_s,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens,
                  "cache_read_input_tokens": cache_read,
                  "cache_creation_input_tokens": cache_creation},
        "cost_usd": cost_usd,
    }


def record_parts(ardenia: dict, valmark: dict, valmark_rejections: list[dict],
                 valmark_leader: dict) -> dict:
    """The record of a turn, without its events."""
    return {
        "orders": {"ardenia": ardenia, "valmark": valmark},
        "rejections": {"ardenia": [], "valmark": valmark_rejections},
        "leaders": {"ardenia": scripted_leader(ardenia), "valmark": valmark_leader},
    }


# ---------------------------------------------------------------------------
# The five turns
# ---------------------------------------------------------------------------

def turn_1(s: Story) -> dict:
    """Ardenia attacks at once in the centre and the south. Both attacks
    fail, but its southern column wins a clash on the border first."""
    ardenia = {
        "unit_orders": [
            unit_order(["u3", "u4"], "move", "r07"),
            unit_order(["u5", "u7"], "move", "r11"),
            unit_order(["u8"], "move", "r06"),
        ],
        "builds": [build_order("infantry", "r05")],
        "commentary": "Advancing on Kessel and Dunmere.",
    }
    valmark = {
        "unit_orders": [unit_order(["u13", "u31"], "move", "r10")],
        "builds": [build_order("tank", "r08"), build_order("infantry", "r12", 2)],
        "commentary": "Holding the Kessel hills. The cavalry will probe Brackford "
                      "while two infantry muster at Tarn.",
    }
    rejections = [
        {"order": unit_order(["u31"], "move", "r10"), "reason": "unknown unit u31"},
        {"order": build_order("tank", "r08"),
         "reason": "not enough production points: a tank costs 30 and 20 are left"},
    ]
    s.accept("ardenia", ardenia)
    s.accept("valmark", valmark, drop_units={"u31"}, drop_builds={0})

    # Tick 1. Ardenia's southern column and Valmark's cavalry cross the same
    # border in opposite directions: a clash, which Ardenia wins.
    s.battle(tick=1, kind="clash", region="r11",
             attackers=["u5", "u7"], defenders=["u13"], origins=["r10", "r11"],
             rounds=2, result="attacker_won", winner="ardenia",
             after={"u5": 6.8, "u7": 8.8, "u13": 3.3})
    s.move("u8", "r06", 1)
    s.battle(tick=1, kind="assault", region="r07",
             attackers=["u3", "u4"], defenders=["u11", "u12"], origins=["r06"],
             rounds=3, result="defender_held",
             after={"u3": 3.4, "u4": 3.4, "u11": 7.6, "u12": 7.6})
    # The clash winners carry on into Dunmere and are thrown back.
    s.battle(tick=1, kind="assault", region="r11",
             attackers=["u5", "u7"], defenders=["u13", "u14"], origins=["r10"],
             rounds=4, result="defender_held",
             after={"u5": 2.0, "u7": 4.0, "u13": 0, "u14": 6.6})

    return record_parts(ardenia, valmark, rejections, claude_leader(
        valmark, latency_s=5.8, input_tokens=8840, output_tokens=512,
        cache_read=0, cache_creation=6200, cost_usd=0.0019))


def turn_2(s: Story) -> dict:
    """A quiet turn. Ardenia regroups; Valmark masses at Dunmere."""
    ardenia = {
        "unit_orders": [
            unit_order(["u3", "u4", "u7"], "hold"),
            unit_order(["u5"], "move", "r05"),
            unit_order(["u17"], "move", "r06"),
        ],
        "builds": [build_order("artillery", "r10")],
        "commentary": "Regrouping. The cavalry withdraws to Halden.",
    }
    valmark = {
        "unit_orders": [unit_order(["u16", "u18"], "move", "r11")],
        "builds": [build_order("cavalry", "r08")],
        "commentary": "Their southern thrust is spent. Moving the tank and fresh "
                      "infantry to Dunmere for a counterattack on Brackford.",
    }
    s.accept("ardenia", ardenia)
    s.accept("valmark", valmark)

    # Tick 1. The cavalry takes the last place in Midvale, so the new
    # infantry behind it is blocked.
    s.move("u5", "r06", 1)
    s.move("u16", "r11", 1)
    s.blocked("u17", "r06", 1)
    s.move("u18", "r11", 1)
    # Tick 2. Only the cavalry has movement left.
    s.move("u5", "r05", 2)

    return record_parts(ardenia, valmark, [], claude_leader(
        valmark, latency_s=4.9, input_tokens=2710, output_tokens=468,
        cache_read=6200, cache_creation=0, cost_usd=0.0009))


def turn_3(s: Story) -> dict:
    """Ardenia's second attack on Kessel fails. Valmark takes Brackford."""
    ardenia = {
        "unit_orders": [unit_order(["u3", "u4", "u8"], "move", "r07")],
        "builds": [build_order("tank", "r05")],
        "commentary": "Attacking Kessel again, with the tank.",
    }
    valmark = {
        "unit_orders": [
            unit_order(["u14", "u16", "u18"], "move", "r10"),
            unit_order(["u19"], "move", "r11"),
            unit_order(["u20"], "move", "r12"),
        ],
        "builds": [build_order("infantry", "r11"), build_order("artillery", "r08")],
        "commentary": "Striking Brackford with everything at Dunmere. Kessel has "
                      "to hold one more turn.",
    }
    rejections = [
        {"order": build_order("infantry", "r11"),
         "reason": "r11 is not a city owned by valmark"},
    ]
    s.accept("ardenia", ardenia)
    s.accept("valmark", valmark, drop_builds={0})

    # Tick 1. u17 still has its order from last turn and now gets in.
    s.move("u17", "r06", 1)
    s.move("u19", "r11", 1)
    s.move("u20", "r12", 1)
    s.battle(tick=1, kind="assault", region="r07",
             attackers=["u3", "u4", "u8"], defenders=["u11", "u12"], origins=["r06"],
             rounds=3, result="defender_held",
             after={"u3": 0.9, "u4": 0.9, "u8": 8.4, "u11": 5.0, "u12": 5.0})
    s.battle(tick=1, kind="assault", region="r10",
             attackers=["u14", "u16", "u18"], defenders=["u7"], origins=["r11"],
             rounds=1, result="attacker_won",
             after={"u14": 7.3, "u16": 11.7, "u18": 9.7, "u7": 0.4})
    s.take("r10", ["u14", "u16", "u18"], 1)
    # Midvale is full, so the beaten infantry falls back to Southmoor.
    s.retreat("u7", "r09", 1)

    return record_parts(ardenia, valmark, rejections, claude_leader(
        valmark, latency_s=6.4, input_tokens=2955, output_tokens=590,
        cache_read=6200, cache_creation=0, cost_usd=0.0011))


def turn_4(s: Story) -> dict:
    """Ardenia finally takes Kessel. Valmark takes Southmoor, next to Halden."""
    ardenia = {
        "unit_orders": [
            unit_order(["u8", "u17"], "move", "r08"),
            unit_order(["u3", "u4"], "hold"),
        ],
        "builds": [],
        "commentary": "Attacking Kessel with the tank and fresh infantry, then on "
                      "to Valgrad.",
    }
    valmark = {
        "unit_orders": [
            unit_order(["u14", "u16", "u18"], "move", "r09"),
            unit_order(["u19"], "move", "r10"),
            unit_order(["u20"], "move", "r11"),
        ],
        "builds": [build_order("infantry", "r12")],
        "commentary": "Brackford is ours. Pushing on to Southmoor to open the "
                      "road to Halden.",
    }
    s.accept("ardenia", ardenia)
    s.accept("valmark", valmark)

    s.move("u19", "r10", 1)
    s.move("u20", "r11", 1)
    s.battle(tick=1, kind="assault", region="r07",
             attackers=["u8", "u17"], defenders=["u11", "u12"], origins=["r06"],
             rounds=3, result="attacker_won",
             after={"u8": 5.6, "u17": 7.2, "u11": 1.8, "u12": 1.9})
    s.battle(tick=1, kind="assault", region="r09",
             attackers=["u14", "u16", "u18"], defenders=["u7"], origins=["r10"],
             rounds=1, result="attacker_won",
             after={"u14": 7.3, "u16": 11.7, "u18": 9.7, "u7": 0})
    s.take("r07", ["u8", "u17"], 1)
    s.take("r09", ["u14", "u16", "u18"], 1)
    s.retreat("u11", "r08", 1)
    s.retreat("u12", "r08", 1)

    return record_parts(ardenia, valmark, [], claude_leader(
        valmark, latency_s=5.2, input_tokens=3120, output_tokens=455,
        cache_read=6200, cache_creation=0, cost_usd=0.0010))


def turn_5(s: Story) -> dict:
    """Valmark takes Halden and wins. In the same tick it retakes Midvale and
    Kessel behind Ardenia's spearhead, which is destroyed with nowhere to go."""
    ardenia = {
        "unit_orders": [unit_order(["u17"], "hold")],
        "builds": [build_order("infantry", "r05")],
        "commentary": "The tank presses on to Valgrad.",
    }
    valmark = {
        "unit_orders": [
            unit_order(["u14", "u16", "u18"], "move", "r05"),
            unit_order(["u19"], "move", "r06"),
            unit_order(["u15", "u20"], "move", "r07"),
        ],
        "builds": [build_order("tank", "r08")],
        "commentary": "Halden is exposed. Assaulting it now, and closing the "
                      "pocket around their spearhead at Kessel.",
    }
    s.accept("ardenia", ardenia)
    s.accept("valmark", valmark)

    # Tick 1: four assaults, worked out from the same picture.
    s.battle(tick=1, kind="assault", region="r05",
             attackers=["u14", "u16", "u18"], defenders=["u1", "u2", "u5"],
             origins=["r09"], rounds=4, result="attacker_won",
             after={"u14": 3.4, "u16": 7.8, "u18": 5.7,
                    "u1": 6.2, "u2": 2.3, "u5": 1.2})
    s.battle(tick=1, kind="assault", region="r06",
             attackers=["u19"], defenders=["u3", "u4"], origins=["r10"],
             rounds=2, result="attacker_won",
             after={"u19": 8.9, "u3": 0.9, "u4": 0.9})
    # Kessel is attacked from two regions at once (the flank bonus). Its only
    # defender is u17: the tank is away attacking Valgrad.
    s.battle(tick=1, kind="assault", region="r07",
             attackers=["u15", "u20"], defenders=["u17"], origins=["r03", "r11"],
             rounds=2, result="attacker_won",
             after={"u15": 8.6, "u20": 6.6, "u17": 1.8})
    s.battle(tick=1, kind="assault", region="r08",
             attackers=["u8"], defenders=["u9", "u10", "u11", "u12", "u21"],
             origins=["r07"], rounds=1, result="defender_held",
             after={"u8": 0.9, "u9": 9.8, "u10": 5.8, "u11": 1.6, "u12": 1.7,
                    "u21": 5.9})
    s.take("r05", ["u14", "u16", "u18"], 1)
    s.take("r06", ["u19"], 1)
    s.take("r07", ["u15", "u20"], 1)
    # Retreats, in unit-id order. Halden's garrison reaches Norhaven and
    # Midvale's reaches Greywatch. The tank has to fall back to Kessel, which
    # has just been captured, and u17 was beaten there: neither has a
    # friendly region next to it any more.
    s.retreat("u1", "r01", 1)
    s.retreat("u2", "r01", 1)
    s.retreat("u3", "r02", 1)
    s.retreat("u4", "r02", 1)
    s.retreat("u5", "r01", 1)
    s.no_retreat("u8")
    s.no_retreat("u17")

    return record_parts(ardenia, valmark, [], claude_leader(
        valmark, latency_s=6.1, input_tokens=3240, output_tokens=531,
        cache_read=6200, cache_creation=0, cost_usd=0.0011))


TURNS = [turn_1, turn_2, turn_3, turn_4, turn_5]


# ---------------------------------------------------------------------------
# Writing the run
# ---------------------------------------------------------------------------

def make_manifest(game_map: GameMap, state: GameState, totals: dict) -> dict:
    return {
        "format": RUN_FORMAT,
        "version": FORMAT_VERSION,
        "run_id": RUN_ID,
        "created": CREATED,
        "settings": SETTINGS.to_dict(),
        "nations": [
            {"id": nation.id, "name": nation.name, "color": nation.color,
             "leader": dict(LEADER_SPECS[nation.id])}
            for nation in game_map.nations
        ],
        "status": state.status,
        "latest_turn": state.turn,
        "outcome": state.to_dict()["outcome"],
        "totals": {
            "cost_usd": round(sum(t["cost_usd"] for t in totals.values()), 6),
            "by_nation": {nation_id: dict(t) for nation_id, t in totals.items()},
        },
    }


def _clear(run_path: Path) -> None:
    """Remove a previous copy of the run's files, and nothing else."""
    for name in (MANIFEST_NAME, MAP_NAME, CATALOG_NAME):
        (run_path / name).unlink(missing_ok=True)
    turns = run_path / TURNS_DIR
    if turns.is_dir():
        for path in sorted(turns.glob("turn_*.json")):
            path.unlink()


def build(root: Path = FIXTURES_ROOT) -> Path:
    """Write the sample run under ``root`` and return its directory."""
    game_map = build_map()
    catalog = load_default_catalog().for_settings(SETTINGS)
    story = Story(game_map, catalog, SETTINGS)
    totals = {
        nation.id: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0}
        for nation in game_map.nations
    }

    _clear(Path(root) / RUN_ID)
    run_dir = RunDir.create(Path(root), RUN_ID, game_map, catalog,
                            make_manifest(game_map, story.state, totals))
    run_dir.write_turn(story.state, None)

    for play in TURNS:
        record = play(story)
        record["events"] = story.end_turn()
        for nation_id, leader in record["leaders"].items():
            total = totals[nation_id]
            total["cost_usd"] = round(total["cost_usd"] + leader["cost_usd"], 6)
            total["input_tokens"] += leader["usage"]["input_tokens"]
            total["output_tokens"] += leader["usage"]["output_tokens"]
        run_dir.write_turn(story.state, record)
        run_dir.write_manifest(make_manifest(game_map, story.state, totals))

    assert story.state.status == "finished"
    assert story.state.outcome["type"] == "capital_capture"
    assert story.state.outcome["winner"] == "valmark"
    return run_dir.path


def main() -> None:
    path = build()
    files = sorted(p for p in path.rglob("*.json"))
    print(f"wrote {len(files)} files to {path}")


if __name__ == "__main__":
    main()
