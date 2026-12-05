"""Whole games, scripted against scripted, on generated maps.

Every turn of every game is checked against the invariants the engine
promises, and the same game played twice must write byte-identical files
(docs/contracts.md section 1). Kept small enough to run every time.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pytest

from frontlines.leaders.base import make_leader
from frontlines.mapgen import generate_map
from frontlines.model import GameState, Settings, add_months, load_default_catalog, unit_sort_key
from frontlines.runner import create_run, run_game
from frontlines.storage import RunDir, read_json

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"


@dataclass(frozen=True)
class Game:
    seed: int
    regions: int
    a: str
    b: str
    turns: int
    unit_cap: int = 40

    @property
    def name(self) -> str:
        return f"s{self.seed}-r{self.regions}-{self.a}-{self.b}-t{self.turns}-c{self.unit_cap}"


GAMES = [
    Game(3, 10, "balanced", "aggressor", 12),      # ends by capital capture
    Game(2, 12, "aggressor", "balanced", 12),      # fights all the way to the era's end
    Game(5, 16, "turtle", "aggressor", 20),
    Game(42, 30, "aggressor", "balanced", 60),     # the demo game
    Game(7, 30, "balanced", "turtle", 60),
    Game(9, 30, "aggressor", "aggressor", 40),     # over in a few turns
    Game(9, 30, "balanced", "balanced", 30, unit_cap=16),     # the unit cap bites
]


def play(root: Path, game: Game, on_turn=None, run_id: str = "game",
         fog: bool = False) -> tuple[RunDir, dict]:
    game_map = generate_map(game.seed, game.regions)
    settings = Settings(seed=game.seed, max_turns=game.turns, unit_cap=game.unit_cap, fog=fog)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": game.a},
             second: {"kind": "scripted", "strategy": game.b}}
    run_dir = create_run(root, run_id, game_map, load_default_catalog(), settings, specs)
    leaders = {nation_id: make_leader(spec, nation_id, game.seed)
               for nation_id, spec in specs.items()}
    return run_dir, run_game(run_dir, leaders, on_turn=on_turn)


class Watcher:
    """Checks every turn file as it is written."""

    def __init__(self, run_dir: RunDir):
        self.map = run_dir.load_map()
        self.catalog = run_dir.load_catalog()
        self.settings = Settings.from_dict(run_dir.read_manifest()["settings"])
        self.previous = GameState.from_dict(run_dir.read_turn(0)["state"])
        self.identity = {uid: (u.nation, u.type) for uid, u in self.previous.units.items()}
        self.dead: set[str] = set()
        self.turns = 0
        self.counts: Counter = Counter()
        self.check_state(self.previous)

    def check_state(self, state: GameState) -> None:
        regions = self.map.regions
        where = f"turn {state.turn}"
        assert set(state.owners) == set(regions), where
        assert set(state.nations) == {nation.id for nation in self.map.nations}, where

        held: dict[str, Counter] = {}
        for uid, unit in state.units.items():
            assert uid == unit.id
            assert state.owners[unit.region] == unit.nation, (
                f"{where}: {uid} of {unit.nation} stands in {unit.region}, "
                f"owned by {state.owners[unit.region]}")
            most = self.catalog.units[unit.type].max_strength
            assert 0 < unit.strength <= most, f"{where}: {uid} has strength {unit.strength}"
            assert round(unit.strength, 1) == unit.strength, f"{where}: {uid} {unit.strength}"
            if unit.order.type == "move":
                assert unit.order.target in regions, f"{where}: {uid} heads for nowhere"
            else:
                assert unit.order.type == "hold"
            held.setdefault(unit.region, Counter())[unit.nation] += 1
        for region_id, by_nation in held.items():
            assert len(by_nation) == 1, f"{where}: {region_id} holds both armies: {by_nation}"
            for nation_id, count in by_nation.items():
                assert count <= regions[region_id].capacity, (
                    f"{where}: {nation_id} has {count} units in {region_id}, "
                    f"capacity {regions[region_id].capacity}")

        for nation_id, nation in state.nations.items():
            alive = len(state.units_of(nation_id))
            queued = sum(1 for item in state.build_queue if item.nation == nation_id)
            assert alive + queued <= self.settings.unit_cap, (
                f"{where}: {nation_id} has {alive} units and {queued} queued, "
                f"cap {self.settings.unit_cap}")
            assert nation.production_points >= 0, f"{where}: {nation_id} is in debt"
            assert nation.income >= 0
        for item in state.build_queue:
            assert item.turns_left >= 0
            assert item.unit_type in self.catalog.units
            assert regions[item.region].city
            assert state.owners[item.region] == item.nation, (
                f"{where}: a build waits in {item.region}, which {item.nation} lost")
        assert (state.status == "finished") == (state.outcome is not None)

    def __call__(self, turn_file: dict) -> None:
        state = GameState.from_dict(turn_file["state"])
        previous = self.previous
        where = f"turn {state.turn}"
        assert state.to_dict() == turn_file["state"], where
        assert turn_file["turn"] == state.turn == previous.turn + 1
        assert turn_file["date"] == state.date == add_months(
            previous.date, self.settings.months_per_turn)
        assert previous.status == "running"
        self.check_state(state)

        # Unit ids are never reused and never change hands.
        assert state.next_unit_seq >= previous.next_unit_seq
        for uid, unit in state.units.items():
            assert uid not in self.dead, f"{where}: {uid} came back from the dead"
            number = unit_sort_key(uid)
            assert number < state.next_unit_seq
            if uid in previous.units:
                assert self.identity[uid] == (unit.nation, unit.type)
            else:
                assert number >= previous.next_unit_seq, f"{where}: {uid} reuses an old id"
                assert uid not in self.identity
                self.identity[uid] = (unit.nation, unit.type)
        self.dead |= set(previous.units) - set(state.units)

        record = turn_file["record"]
        assert set(record) == {"events", "orders", "rejections", "leaders"}
        assert set(record["leaders"]) == set(state.nations)
        events = record["events"]
        for event in events:
            assert isinstance(event["type"], str)
            self.counts[event["type"]] += 1
        built = [e["unit"] for e in events if e["type"] == "unit_built"]
        destroyed = [e["unit"] for e in events if e["type"] == "unit_destroyed"]
        assert set(built) == set(state.units) - set(previous.units) | (set(built) & set(destroyed))
        assert set(destroyed) == (set(previous.units) | set(built)) - set(state.units)
        for event in events:
            if event["type"] == "income":
                assert state.nations[event["nation"]].income == event["amount"]
        if state.status == "finished":
            assert events[-1] == {"type": "game_over", "outcome": turn_file["state"]["outcome"]}
        else:
            assert all(event["type"] != "game_over" for event in events)
        # Scripted leaders never have an order refused: they read the same state.
        assert record["rejections"] == {nation_id: [] for nation_id in state.nations}

        self.previous = state
        self.turns += 1


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """Each game played once, watched, and kept for the tests below."""
    cache: dict[Game, tuple[RunDir, dict, Watcher]] = {}

    def get(game: Game):
        if game not in cache:
            root = tmp_path_factory.mktemp(game.name)
            watchers: list[Watcher] = []

            def on_turn(turn_file: dict) -> None:
                if not watchers:
                    watchers.append(Watcher(RunDir(root / "game")))
                watchers[0](turn_file)

            run_dir, manifest = play(root, game, on_turn)
            cache[game] = (run_dir, manifest, watchers[0])
        return cache[game]

    return get


@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_a_scripted_game_keeps_every_invariant_to_the_end(played, game):
    run_dir, manifest, watcher = played(game)

    assert manifest["status"] == "finished"
    latest = manifest["latest_turn"]
    assert 1 <= latest <= game.turns
    assert watcher.turns == latest
    files = sorted(run_dir.turns_path.glob("turn_*.json"))
    assert [path.name for path in files] == [f"turn_{n:04d}.json" for n in range(latest + 1)]

    final = GameState.from_dict(run_dir.read_turn(latest)["state"])
    outcome = manifest["outcome"]
    assert outcome == final.outcome and outcome["turn"] == latest
    capitals = {nation.id: nation.capital for nation in watcher.map.nations}
    first, second = sorted(capitals)
    takers = [nation_id for nation_id, other in ((first, second), (second, first))
              if final.owners[capitals[other]] == nation_id]
    if outcome["type"] == "era_end":
        assert latest == game.turns and outcome["winner"] is None and takers == []
    elif outcome["type"] == "capital_capture":
        assert takers == [outcome["winner"]]
    else:
        assert outcome["type"] == "mutual_capture" and outcome["winner"] is None
        assert len(takers) == 2
    for nation_id, summary in outcome["strength"].items():
        units = final.units_of(nation_id)
        assert summary == {
            "units": len(units),
            "total_strength": round(sum(unit.strength for unit in units), 1),
            "regions": sum(1 for owner in final.owners.values() if owner == nation_id),
            "production_points": final.nations[nation_id].production_points,
        }

    # Every file is strict JSON a browser can parse.
    def refuse(name):
        raise AssertionError(f"{name} in a run file")
    for path in files + [run_dir.manifest_path]:
        json.loads(path.read_bytes().decode("utf-8"), parse_constant=refuse)

    # The war was a war: production was spent and regions changed hands.
    assert watcher.counts["build_started"] > 0 and watcher.counts["unit_built"] > 0
    assert watcher.counts["income"] == 2 * latest
    assert watcher.counts["capture"] > 0 or game.a == game.b == "turtle"


def test_the_unit_cap_is_reached_but_never_passed(played):
    game = next(game for game in GAMES if game.unit_cap < 40)
    run_dir, manifest, _ = played(game)
    most = 0
    for turn in range(manifest["latest_turn"] + 1):
        state = GameState.from_dict(run_dir.read_turn(turn)["state"])
        for nation_id in state.nations:
            queued = sum(1 for item in state.build_queue if item.nation == nation_id)
            most = max(most, len(state.units_of(nation_id)) + queued)
    assert most == game.unit_cap


@pytest.mark.parametrize("game", [GAMES[0], GAMES[3], GAMES[4]], ids=lambda game: game.name)
def test_the_same_game_twice_is_byte_identical(played, game, tmp_path):
    first_dir, first_manifest, _ = played(game)
    second_dir, second_manifest = play(tmp_path, game)

    names = sorted(path.name for path in first_dir.turns_path.iterdir())
    assert names == sorted(path.name for path in second_dir.turns_path.iterdir())
    assert len(names) == first_manifest["latest_turn"] + 1
    for name in names:
        assert (first_dir.turns_path / name).read_bytes() == \
            (second_dir.turns_path / name).read_bytes(), name
    assert first_dir.map_path.read_bytes() == second_dir.map_path.read_bytes()
    assert first_dir.catalog_path.read_bytes() == second_dir.catalog_path.read_bytes()

    # Only "created" may differ between the manifests.
    one, two = dict(first_manifest), dict(second_manifest)
    one.pop("created"), two.pop("created")
    assert one == two
    # LF line ends, one trailing newline, whatever the platform.
    sample = (first_dir.turns_path / names[-1]).read_bytes()
    assert b"\r" not in sample and sample.endswith(b"}\n")


def test_another_seed_gives_another_game(played, tmp_path):
    game = GAMES[0]
    first_dir, _, _ = played(game)
    other_dir, _ = play(tmp_path, Game(game.seed + 1, game.regions, game.a, game.b, game.turns))
    assert first_dir.read_turn(1) != other_dir.read_turn(1)


def test_events_of_a_real_game_have_the_fixtures_fields(played):
    """The viewer was built on the hand-made fixture; a real game must write
    events with the same fields."""
    def signature(event: dict) -> tuple:
        return (event["type"], event.get("kind"))

    wanted: dict[tuple, set[str]] = {}
    for path in sorted((FIXTURE / "turns").glob("turn_*.json")):
        for event in read_json(path)["record"]["events"]:
            wanted.setdefault(signature(event), set(event))

    seen: dict[tuple, set[str]] = {}
    for game in GAMES:
        run_dir, manifest, _ = played(game)
        for turn in range(1, manifest["latest_turn"] + 1):
            for event in run_dir.read_turn(turn)["record"]["events"]:
                seen.setdefault(signature(event), set()).update(event)
    assert {("battle", "assault"), ("move", None), ("capture", None), ("unit_built", None),
            ("order_set", None), ("build_started", None), ("income", None),
            ("game_over", None)} <= set(seen)
    for key, fields in seen.items():
        if key in wanted:
            assert fields == wanted[key], key



# ---------------------------------------------------------------------------
# Phase 2: whole games with fog of war on
# ---------------------------------------------------------------------------

# (game, the turn after which it is interrupted): both stops come after the
# first remembered enemy unit, so the resumed run must carry memory over.
FOG_GAMES = [(GAMES[0], 5), (GAMES[2], 7)]


def check_beliefs(run_dir: RunDir, turn_file: dict) -> int:
    """Check one fogged turn file's beliefs against its state. Returns how
    many remembered (not seen now) enemy units it holds."""
    game_map = run_dir.load_map()
    state = GameState.from_dict(turn_file["state"])
    beliefs = turn_file["beliefs"]
    assert sorted(beliefs) == sorted(state.nations)
    remembered = 0
    for nation_id, view in beliefs.items():
        visible = set(view["visible"])
        assert view["visible"] == sorted(visible) and view["recon"] == sorted(view["recon"])
        assert set(view["recon"]) <= visible <= set(game_map.regions)
        assert {r for r, owner in state.owners.items() if owner == nation_id} <= visible
        for unit in state.units_of(nation_id):
            assert unit.region in visible
        ids = [entry["id"] for entry in view["enemy_units"]]
        assert ids == sorted(ids, key=unit_sort_key) and len(set(ids)) == len(ids)
        seen_now = {entry["id"] for entry in view["enemy_units"]
                    if entry["seen_turn"] == state.turn}
        actual = {unit.id for unit in state.units.values()
                  if unit.nation != nation_id and unit.region in visible}
        assert seen_now == actual
        for entry in view["enemy_units"]:
            assert state.turn - entry["seen_turn"] <= 6
            if entry["seen_turn"] == state.turn:
                unit = state.units[entry["id"]]
                assert (entry["type"], entry["region"], entry["strength"]) ==                     (unit.type, unit.region, unit.strength)
            else:
                remembered += 1
                assert entry["region"] not in visible
    return remembered


@pytest.mark.parametrize("game, stop", FOG_GAMES, ids=[game.name for game, _ in FOG_GAMES])
def test_a_fogged_game_is_byte_identical_twice_and_after_a_resume(game, stop, tmp_path):
    first_dir, first_manifest = play(tmp_path / "one", game, fog=True)
    second_dir, _ = play(tmp_path / "two", game, fog=True)
    assert first_manifest["settings"]["fog"] is True
    names = [path.name for path in sorted(first_dir.turns_path.iterdir())]
    assert len(names) > stop + 1
    assert [path.name for path in sorted(second_dir.turns_path.iterdir())] == names
    for name in names:
        assert (first_dir.turns_path / name).read_bytes() ==             (second_dir.turns_path / name).read_bytes(), name

    def interrupt(turn_file):
        if turn_file["turn"] == stop:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        play(tmp_path / "three", game, on_turn=interrupt, fog=True)
    broken = RunDir(tmp_path / "three" / "game")
    assert broken.read_manifest()["latest_turn"] == stop
    run_game(broken, {n["id"]: make_leader(n["leader"], n["id"], game.seed)
                      for n in broken.read_manifest()["nations"]})
    assert [path.name for path in sorted(broken.turns_path.iterdir())] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() ==             (first_dir.turns_path / name).read_bytes(), name

    # The beliefs are right in every file, and memory was really used before
    # the stop point, so the resume had something to carry.
    remembered = [check_beliefs(first_dir, read_json(first_dir.turns_path / name))
                  for name in names]
    assert sum(remembered[:stop + 1]) > 0
    for name in names[1:]:
        assert set(read_json(first_dir.turns_path / name)["record"]["messages"]) ==             set(first_dir.load_map().nations[i].id for i in (0, 1))
