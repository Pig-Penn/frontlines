"""Playing a battle and saving it (battle contracts sections 8, 9 and 10).

``run_battle`` is the whole of it: build the commanders, ``create_battle``
(the battlefield, both forces and the files that never change), then
``play_battle`` (rounds until the battle ends, a file each).

- **Played from its files.** Every round starts from what a reader of the files
  would get: ``play_battle`` begins with ``load_world``, and after each round the
  world takes its state back from JSON. So a battle taken up again from any
  round goes on exactly as one played straight through, dict order included
  (the files have sorted keys).
- ``run.json`` is written last when a battle is created and after each round's
  file, so a viewer that follows it never looks for a file that is not there.
- ``created`` in ``run.json`` is the only value that comes from a clock.
- A battle stopped by Ctrl+C or an error gets ``status`` ``aborted`` and an
  ``abort_reason``, and the exception goes on up. ``play_battle`` on such a run
  goes on from its last round.
- An AI commander's answers are saved as they came, with what they took
  (``model``, contracts section 11.4). No answer at all leaves the standing
  orders, or the default force at the build. Once a battle has cost
  ``max_cost_usd``, Claude is asked no more.
- Both commanders see the same moment: neither's orders are applied before the
  other has been asked.
"""

from __future__ import annotations

import copy
import json
from dataclasses import asdict, fields
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from typing import Callable

from ..runner import json_safe
from ..storage import MANIFEST_NAME, atomic_write_json, read_json
from . import parts
from .arena import generate_arena
from .coast import generate_coast
from .digging import dig
from .model import SIDES, Arena, Force, PlaneSpec, Spec, SquadSpec, World

RUN_FORMAT = "frontlines-battle-run"
ARENA_FORMAT = "frontlines-battle-arena"
PARTS_FORMAT = "frontlines-battle-parts"
FORCES_FORMAT = "frontlines-battle-forces"
ROUND_FORMAT = "frontlines-battle-round"
ROUND_S = (5, 60)            # the shortest and longest round that can be asked for
VERSION = 1
FIELDS = ("land", "coast")

STRATEGIES = ("hunter", "ambusher", "steady", "raider", "combined")
COASTAL = ("marine",)       # and of a battle on a coast
NATIONS = {"a": ("Red", "#b5483a"), "b": ("Blue", "#3a6ea5")}


def round_path(run_dir: Path, number: int) -> Path:
    return Path(run_dir) / "rounds" / f"round_{number:04d}.json"


def _read(path: Path, expected: str) -> dict:
    data = read_json(path)
    if not isinstance(data, dict) or data.get("format") != expected or data.get("version") != VERSION:
        raise ValueError(f"{path} is not a {expected} file of version {VERSION}")
    return data


def _as_read(data: object) -> object:
    """What a reader of the file gets: sorted keys, and no NaN or infinity."""
    return json.loads(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False))


# -- the forces, to and from their file ----------------------------------------

def _force_out(force: Force) -> dict:
    """A side's entry in ``forces.json``. ``designs`` and ``specs`` have the same
    names; a spec leaves out its design, which stands beside it. Infantry has keys
    of its own, only when there is some: ``squad_specs`` (whole, design too) and
    ``squads``."""
    specs = {}
    for name, spec in force.specs.items():
        specs[name] = asdict(spec)
        del specs[name]["design"]
        if spec.aft is None:                    # only a boat has one
            del specs[name]["aft"]
    out = {"raw": json_safe(force.raw), "designs": {n: s.design for n, s in force.specs.items()},
           "specs": specs, "machines": force.machines, "rejections": force.rejections,
           "plan": force.plan}
    if force.squad_specs:
        out["squad_specs"] = {name: asdict(spec) for name, spec in force.squad_specs.items()}
    if force.squads:
        out["squads"] = force.squads
    if force.plane_specs:
        out["plane_specs"] = {name: asdict(spec) for name, spec in force.plane_specs.items()}
    if force.planes:
        out["planes"] = force.planes
    if force.tasks:
        out["tasks"] = force.tasks
    return out


def _force_in(side: str, data: dict) -> Force:
    specs = {}
    for name, saved in data["specs"].items():
        values = {"aft": None, **saved, "design": data["designs"][name], "inertia": tuple(saved["inertia"])}
        specs[name] = Spec(**{f.name: values[f.name] for f in fields(Spec)})
    squad_specs = {name: SquadSpec(**{f.name: saved[f.name] for f in fields(SquadSpec) if f.name in saved})
                   for name, saved in data.get("squad_specs", {}).items()}
    plane_specs = {name: PlaneSpec(**{f.name: saved[f.name] for f in fields(PlaneSpec) if f.name in saved})
                   for name, saved in data.get("plane_specs", {}).items()}
    return Force(side=side, specs=specs, machines=data["machines"], rejections=data["rejections"],
                 plan=data["plan"], raw=data["raw"], squad_specs=squad_specs, squads=data.get("squads", []),
                 plane_specs=plane_specs, planes=data.get("planes", []), tasks=data.get("tasks", []))


def load_world(run_dir: Path, round_number: int) -> World:
    """The world of a saved battle as it stood after ``round_number`` rounds; 0
    is the start. Built from the run's own files alone, the catalog included."""
    from .sim import new_world
    run_dir = Path(run_dir)
    seed = _read(run_dir / MANIFEST_NAME, RUN_FORMAT)["seed"]
    catalog = parts.ready(_read(run_dir / "parts.json", PARTS_FORMAT))
    arena = Arena.from_dict(_read(run_dir / "arena.json", ARENA_FORMAT))
    saved = _read(run_dir / "forces.json", FORCES_FORMAT)
    world = new_world(catalog, arena, {side: _force_in(side, saved[side]) for side in SIDES}, seed)
    if round_number:
        world.load_state(_read(round_path(run_dir, round_number), ROUND_FORMAT)["state"])
        world.physics = {}
    return world


# -- creating a battle --------------------------------------------------------

def _by_model(kind: object) -> bool:
    return kind in ("claude", "claude-code", "ollama")


def make_commanders(specs: dict[str, dict], deadline_s: float | None = None, field: str = "land",
                    companies: int = 1) -> dict:
    """A commander for each side from specs as ``cli.parse_leader_spec`` makes
    them; on a coast the scripted ones know about boats, and in a larger battle (section 16) one leads each of the
    ``companies``, or a model gives all of its side their tasks (16.5). Raises ValueError for one that cannot play."""
    made = {}
    if companies != 1:
        _check_large(field)
    for side in SIDES:
        spec = specs.get(side)
        kind = spec.get("kind") if isinstance(spec, dict) else None
        if _by_model(kind):
            from .ai import ModelBattalion, ModelCommander, default_deadline
            made[side] = (ModelCommander if companies == 1 else ModelBattalion)(spec, side, default_deadline(specs) if deadline_s is None else deadline_s)
            continue
        if kind != "scripted":
            raise ValueError(f"no usable commander given for side {side}")
        names = STRATEGIES + COASTAL if field == "coast" else STRATEGIES
        if companies != 1:
            from .companies import Battalion
            made[side] = Battalion(spec.get("strategy"), companies)
            continue
        if spec.get("strategy") not in names:
            raise ValueError(f"unknown scripted commander {spec.get('strategy')!r}; choose one of "
                             f"{', '.join(names)}" + (" (marine only with --field coast)" if spec.get("strategy") in COASTAL else ""))
        if field == "coast":
            from .admirals import commander as ScriptedCommander
        else:
            from .commanders import ScriptedCommander
        made[side] = ScriptedCommander(spec["strategy"])
    return made


def _check_large(field: str) -> None:
    if field != "land":
        raise ValueError("a battle on a coast has one company a side")


def create_battle(runs_root: Path, run_id: str, seed: int, specs: dict[str, dict],
                  commanders: dict, rounds: int | None = None,
                  round_s: int | None = None, deadline_s: float | None = None,
                  max_cost_usd: float | None = None, works: bool = True, planes: bool = False,
                  field: str = "land", companies: int = 1, teams: bool = False) -> Path:
    """Draw the battlefield, let both commanders build, and write everything but
    the rounds. Returns the run's directory. ``round_s`` sets how many
    seconds pass between orders (the catalog's ``end.round_s`` if None); the
    battle's longest time stays the same, so the most rounds change with it.
    ``rounds`` makes the battle shorter than that. ``works`` puts field works on the battlefield,
    ``planes`` offers planes and the guns against them. ``field`` "coast" is a battlefield by
    the sea, with boats on offer, though not to models (section 15). More than one of the
    ``companies`` makes a larger battle, on land (section 16). ``teams`` offers mortar and machine gun teams (section 17). Raises ValueError for an
    unusable run id, round length or number of rounds and FileExistsError if the run exists, before writing anything."""
    if (not isinstance(run_id, str) or not run_id or run_id in (".", "..")
            or any(char in run_id for char in '/\\:')):
        raise ValueError(f"not a usable run id: {run_id!r}")
    from .companies import staffed
    run_dir = Path(runs_root) / run_id
    if (run_dir / MANIFEST_NAME).exists():
        raise FileExistsError(f"a run already exists at {run_dir}")

    # parts.json is the raw battle.json, with its angles in degrees as people wrote
    # them, not the loaded catalog, whose angles are in radians.
    if field not in FIELDS:
        raise ValueError(f"no battlefield {field!r}; choose one of {', '.join(FIELDS)}")
    if companies != 1:
        _check_large(field)
    raw_catalog = parts.battle_json(planes, field == "coast", companies, teams)
    end = raw_catalog["end"]
    if round_s is not None:
        low, high = ROUND_S
        if isinstance(round_s, bool) or not isinstance(round_s, int) or not low <= round_s <= high:
            raise ValueError(f"a round lasts {low} to {high} whole seconds, not {round_s}")
        whole = end["rounds"] * end["round_s"]
        end["round_s"], end["rounds"] = round_s, -(-whole // round_s)
    if rounds is not None:
        if isinstance(rounds, bool) or not isinstance(rounds, int) or not 1 <= rounds <= end["rounds"]:
            raise ValueError(f"a battle has 1 to {end['rounds']} rounds, not {rounds}")
        end["rounds"] = rounds      # the simulation ends the battle by this number
    catalog = parts.ready(copy.deepcopy(raw_catalog))
    arena = generate_coast(seed) if field == "coast" else generate_arena(seed)
    if works:
        dig(arena, catalog)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "rounds").mkdir()        # the id is taken from here on: models build for minutes
    forces, logs, cost = {}, {}, 0.0
    try:
        for side in SIDES:
            model = _by_model(getattr(commanders[side], "kind", None))
            offered = parts.without_landings(catalog) if model else catalog
            raw, logs[side] = _ask(commanders[side], "build", cost, max_cost_usd, offered, arena, side)
            forces[side] = (staffed if model and companies != 1 else parts.check_force)(offered, arena, side, raw)
            cost += _cost(logs[side])
    except BaseException:
        (run_dir / "rounds").rmdir()
        try:
            run_dir.rmdir()
        except OSError:                 # something else was in it
            pass
        raise

    manifest = {
        "format": RUN_FORMAT, "version": VERSION, "mode": "battle", "run_id": run_id, "seed": seed,
        "status": "running", "abort_reason": None,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "latest_turn": 0,
        "settings": {"max_turns": end["rounds"], "round_s": end["round_s"],
                     "budget": raw_catalog["budget"]},
        "nations": [{"id": side, "name": NATIONS[side][0], "color": NATIONS[side][1],
                     "leader": json_safe(specs[side])} for side in SIDES],
        "outcome": None,
    }
    if works:
        manifest["settings"]["works"] = True
    if planes:
        manifest["settings"]["planes"] = True
    if teams:
        manifest["settings"]["teams"] = True
    if field != "land":
        manifest["settings"]["field"] = field
    if companies != 1:
        manifest["settings"]["companies"] = companies
    if any(_by_model(specs[side].get("kind")) for side in SIDES):
        from .ai import default_deadline
        manifest["settings"].update(deadline_s=default_deadline(specs) if deadline_s is None else deadline_s,
                                    max_cost_usd=max_cost_usd)
        manifest["cost_usd"] = round(cost, 8)
    saved = _as_read({"format": FORCES_FORMAT, "version": VERSION,
                      **{side: {**_force_out(forces[side]), **logs[side]} for side in SIDES}})
    atomic_write_json(run_dir / "arena.json", arena.to_dict(), compact=True)
    atomic_write_json(run_dir / "parts.json", raw_catalog)
    atomic_write_json(run_dir / "forces.json", saved)
    atomic_write_json(run_dir / MANIFEST_NAME, manifest)
    return run_dir


# -- playing it ---------------------------------------------------------------

def _ask(commander, what: str, cost: float, limit: float | None, *given) -> tuple[object, dict]:
    """A commander's answer to ``what`` (build or command), safe to save, and its
    ``model`` entry: ``{}`` for a scripted one."""
    kind = getattr(commander, "kind", None)
    if kind == "claude" and limit is not None and cost >= limit:
        commander.skip("cost limit reached", what == "build")
        raw = None
    else:
        if kind == "claude" and limit is not None:
            commander.allowance = limit - cost
        raw = json_safe(getattr(commander, what)(*given))
    return raw, {"model": json_safe(commander.log)} if _by_model(kind) else {}


def _cost(entry: dict) -> float:
    return entry["model"]["cost_usd"] if "model" in entry else 0.0


def _play_round(world: World, commanders: dict, last: dict | None, cost: float,
                limit: float | None) -> dict:
    """Ask both commanders, play one round, and return the round's file. ``last``
    is the file of the round before."""
    from .companies import carried_out, told
    from .orders import check_orders
    from .sim import play_round, view_of
    number = world.round + 1
    raw, logs, views = {}, {}, {}
    for side in SIDES:
        views[side] = view_of(world, side, last)
        raw[side], logs[side] = _ask(commanders[side], "command", cost, limit, views[side])
        cost += _cost(logs[side])
    orders, accepted = {}, {}
    for side in SIDES:
        said, refused = raw[side], []
        if side in world.tasks:                     # the answer has tasks for companies, and their commanders make the orders
            world.tasks[side], refused = told(views[side], said)
            said = carried_out(views[side], world.tasks[side])
        accepted[side], rejections = ({}, []) if said is None else check_orders(world, side, said)
        plan = raw[side].get("plan") if isinstance(raw[side], dict) else None
        orders[side] = {"raw": raw[side], "accepted": copy.deepcopy(accepted[side]),
                        "rejections": refused + rejections,
                        "plan": plan.strip()[:parts.PLAN_MAX] if isinstance(plan, str) else "",
                        **logs[side]}
    result = play_round(world, accepted)
    if result.round != number or world.round != number:
        raise RuntimeError(f"round {number} was played as round {result.round}, "
                           f"and the world stands at {world.round}")
    data = _as_read({"format": ROUND_FORMAT, "version": VERSION, "round": number, "orders": orders,
                     "events": result.events, "state": world.to_dict()})
    data["frames"] = result.frames              # most of the file, and nobody plays on from them
    if result.men is not None:
        data["men"] = result.men
    if result.planes is not None:
        data["planes"] = result.planes
    if result.boats is not None:
        data["boats"] = result.boats
    for key in ("frames", "men", "planes", "boats"):
        if key in data and not all(all(map(isfinite, pose)) for pose in data[key]["poses"] + data[key].get("teams", {}).get("poses", [])):
            raise ValueError(f"the {key} of round {number} hold a number that is not finite")
    return data


def play_battle(run_dir: Path, commanders: dict,
                on_round: Callable[[dict], None] | None = None) -> dict:
    """Play a created battle from its last saved round to the end and return the
    manifest. ``on_round`` is called with each round file's contents once the
    manifest names it."""
    run_dir = Path(run_dir)
    manifest = _read(run_dir / MANIFEST_NAME, RUN_FORMAT)
    if manifest["status"] == "finished":
        return manifest
    try:
        world = load_world(run_dir, manifest["latest_turn"])
        last = _read(round_path(run_dir, manifest["latest_turn"]), ROUND_FORMAT) if manifest["latest_turn"] else None
        limit = manifest["settings"].get("max_cost_usd")
        if manifest["status"] != "running":
            manifest.update(status="running", abort_reason=None)
            atomic_write_json(run_dir / MANIFEST_NAME, manifest)
        while manifest["status"] == "running":
            data = last = _play_round(world, commanders, last, manifest.get("cost_usd", 0.0), limit)
            atomic_write_json(round_path(run_dir, data["round"]), data, compact=True)
            manifest["latest_turn"] = data["round"]
            manifest["outcome"] = data["state"]["outcome"]
            if "cost_usd" in manifest:
                manifest["cost_usd"] = round(manifest["cost_usd"] + _cost(data["orders"]["a"])
                                             + _cost(data["orders"]["b"]), 8)
            if manifest["outcome"] is not None or data["round"] >= manifest["settings"]["max_turns"]:
                manifest["status"] = "finished"
            atomic_write_json(run_dir / MANIFEST_NAME, manifest)
            world.load_state(copy.deepcopy(data["state"]))
            world.forget()
            if on_round is not None:
                on_round(data)
    except BaseException as exc:
        if manifest["status"] == "running":
            after = f"after round {manifest['latest_turn']}"
            manifest["status"] = "aborted"
            manifest["abort_reason"] = f"interrupted {after}" if isinstance(exc, KeyboardInterrupt) \
                else " ".join(f"stopped by an error {after}: {type(exc).__name__}: {exc}".split())[:300]
            try:
                atomic_write_json(run_dir / MANIFEST_NAME, manifest)
            except Exception:
                pass            # the first error is the one to report
        raise
    return manifest


def run_battle(runs_root: Path, run_id: str, seed: int, specs: dict[str, dict],
               on_round: Callable[[dict], None] | None = None, rounds: int | None = None,
               round_s: int | None = None, deadline_s: float | None = None,
               max_cost_usd: float | None = None, works: bool = True, planes: bool = False,
               field: str = "land", companies: int = 1, teams: bool = False) -> dict:
    """Play a whole battle and return its manifest."""
    commanders = make_commanders(specs, deadline_s, field, companies)
    run_dir = create_battle(runs_root, run_id, seed, specs, commanders, rounds, round_s, deadline_s,
                            max_cost_usd, works, planes, field, companies, teams)
    return play_battle(run_dir, commanders, on_round)
