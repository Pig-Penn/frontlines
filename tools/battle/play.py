"""Many battles of AI commanders against scripted ones, one after the other.

    python tools/battle/play.py OUT_DIR --models qwen3.5:9b,gemma4:e4b --foes hunter,ambusher,steady
        --seeds 2001-2004 [--no-cars] [--no-infantry]

Every model meets every scripted commander on every seed, once from each side.
``--no-cars`` takes the hulls on wheels and their tyres out of the parts on offer
(not the ``scout`` order), and ``--no-infantry`` takes the squads and their weapons
out, by giving the engine a shorter parts file: the battles' own ``parts.json`` then
says so too. ``raider`` is refused as a foe with ``--no-cars``, for it brings
what is not on offer, and ``combined`` with ``--no-infantry``, for three tanks are all it has without. With ``--no-infantry`` the scripted four bring their machines alone
(824 to 871 of 1000 points), a weaker enemy than with it. Local models only, so
nothing is spent.

A run's name is MODEL-KIND-FOE-SIDE-SEED, where KIND is ``cars`` or ``tanks`` without
infantry and ``cars-foot`` or ``tanks-foot`` with it, so one folder can hold both.

Battles that are there already are not played again, and one that was
interrupted is taken up, so a batch can be stopped and started. A battle in which
the model's server failed says nothing about the model: it is deleted and the batch
stops there. The numbers:
``python tools/battle/report.py --table OUT_DIR``.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import parts, runner  # noqa: E402
from frontlines.cli import parse_leader_spec  # noqa: E402
from frontlines.storage import atomic_write_json, read_json  # noqa: E402

SERVER = "http://127.0.0.1:11434"


def without_cars(raw: dict) -> dict:
    """A parts file with nothing on wheels in it."""
    return {**raw, "hulls": {k: v for k, v in raw["hulls"].items() if not v.get("axles")},
            "tracks": {k: v for k, v in raw["tracks"].items() if not v.get("tyre")}}


def without_infantry(raw: dict) -> dict:
    """A parts file with no squads in it: the catalog has both tables or neither."""
    return {k: v for k, v in raw.items() if k not in ("squads", "small_arms")}


def kind_of(no_cars: bool, no_infantry: bool) -> str:
    """The word in a run's name for what was on offer."""
    return ("tanks" if no_cars else "cars") + ("" if no_infantry else "-foot")


def seeds_of(text: str) -> list[int]:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def play(out: Path, run_id: str, seed: int, specs: dict) -> dict:
    run = out / run_id
    commanders = runner.make_commanders(specs)
    if not (run / "run.json").exists():
        if (run / "rounds").is_dir():               # killed while a model was building
            (run / "rounds").rmdir()
        runner.create_battle(out, run_id, seed, specs, commanders)
    return runner.play_battle(run, commanders)


def failure(run: Path, side: str) -> str | None:
    """The first answer that was missed through an error and not by the model's own doing."""
    entries = [read_json(run / "forces.json")[side]["model"]]
    entries += [{"missed": attempt["missed"]} for attempt in entries[0].get("attempts", [])]
    entries += [read_json(path)["orders"][side]["model"] for path in sorted((run / "rounds").glob("round_*.json"))]
    return next((e["missed"] for e in entries if str(e["missed"]).startswith("error")), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", required=True, help="Ollama models, with commas between; NAME@THINK as in the game")
    parser.add_argument("--foes", default="hunter,ambusher,steady", help="scripted commanders, with commas between")
    parser.add_argument("--seeds", required=True, help="one seed, or FIRST-LAST")
    parser.add_argument("--no-cars", action="store_true")
    parser.add_argument("--no-infantry", action="store_true")
    args = parser.parse_args()
    if args.no_cars and "raider" in args.foes.split(","):
        sys.exit("the raider brings cars, so it cannot play with --no-cars")
    if args.no_infantry and "combined" in args.foes.split(","):
        sys.exit("combined has only three tanks without infantry, so it does not play with --no-infantry")
    try:
        urllib.request.urlopen(f"{SERVER}/api/version", timeout=10).close()
    except OSError as exc:
        sys.exit(f"Ollama does not answer at {SERVER}: {exc}")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        cuts = [cut for wanted, cut in ((args.no_cars, without_cars), (args.no_infantry, without_infantry)) if wanted]
        if cuts:
            raw = read_json(parts.DATA)
            for cut in cuts:
                raw = cut(raw)
            short = Path(folder) / "battle.json"
            atomic_write_json(short, raw)
            parts.DATA = short
        kind = kind_of(args.no_cars, args.no_infantry)
        for model in args.models.split(","):        # one model at a time: they do not fit in memory together
            for seed in seeds_of(args.seeds):
                for foe in args.foes.split(","):
                    for side in ("a", "b"):
                        name = model.replace(":", "-").replace("@", "-").replace("/", "-")
                        run_id = f"{name}-{kind}-{foe}-{side}-{seed}"
                        specs = {side: parse_leader_spec(f"ollama:{model}"),
                                 "b" if side == "a" else "a": parse_leader_spec(f"scripted:{foe}")}
                        begun = time.monotonic()
                        manifest = play(args.out, run_id, seed, specs)
                        why = failure(args.out / run_id, side)
                        if why:
                            shutil.rmtree(args.out / run_id)
                            sys.exit(f"{run_id} is not kept: {why}. Start again to go on from here.")
                        won = (manifest["outcome"] or {}).get("winner")
                        print(f"{run_id}: {'won' if won == side else 'lost' if won else 'drawn'}, "
                              f"{manifest['latest_turn']} rounds, {time.monotonic() - begun:.0f} s", flush=True)


if __name__ == "__main__":
    main()
