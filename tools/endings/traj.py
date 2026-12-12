"""traj.py SEEDS OUT.jsonl [--pkg=DIR] [--procs=K] [--turns=N] [--no-collapse] [--no-peace] [--designs]

The trajectory writer of phase 7's planning (docs/phase7-plan.md, section 0): the 9 ordered scripted
pairs (aggressor, balanced, turtle) on each seed, the default game (30 regions, every rule on,
command with scripted generals and free scripted advisers on each side, 1918, a month a turn, N
turns, 60 by default), collapse and peace each on unless its flag is given, as the command line
plays them; designs (phase 7 stage B) only with --designs, so a line is stage A's game as before
(the command line's --no-designs) unless it is asked for. One line a game in OUT.jsonl:

  seed, a, b          the seed and the strategies of side A (the map's first nation) and side B
  n                   the two nation ids, side A first
  outcome, status     the manifest's (the outcome carries ``by`` for phase 7's types)
  total_regions       the map's regions (the collapse limit's base)
  rows                after every played turn (turn 1 first), per nation id:
                        reg, cut, city    regions held, of them cut off, of them cities
                        u, s              land units and their total strength
                        pts, inc, men     production points, income and manpower
                        ships             ships
                        capn, capg        enemy regions next to the capital, own units in it
                        capcut            whether the capital is cut off
                        took              capture events with the nation as the new owner
                        queue             units in its build queue
                        clock             its collapse clock (only with collapse in play)
                        offer             the offer it made that turn, if any (only with peace in play)
                      and, with peace in play, "quiet": the quiet count after the turn
  secs                the seconds the game took

SEEDS is like 42,7 or 101-160,201-260. The package is imported from DIR (default: the project this
file is in); give a frozen copy (e.g. a playtest scratch folder's pkg/) so other sessions' edits
cannot change a run in the middle. Turn files are not kept. tools/endings/ends.py reads the lines.
Standard library only; nothing in the game imports this file.
"""
import json
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

STRATS = ("aggressor", "balanced", "turtle")
PROJECT = Path(__file__).resolve().parents[2]


def seeds_of(s):
    out = []
    for p in s.split(","):
        x, _, y = p.partition("-")
        out += range(int(x), int(y or x) + 1)
    return out


def snap_row(state, record, game_map, nations):
    """The row of one played turn (see the module docstring)."""
    events = (record or {}).get("events", [])
    cities = {r for r, reg in game_map.regions.items() if reg.city}
    row = {}
    for n in nations:
        enemy = game_map.enemy_of(n)
        units = state.units_of(n)
        regs = [r for r, o in state.owners.items() if o == n]
        cut = set((state.cut_off or {}).get(n, [])) if state.cut_off else set()
        cap = game_map.nation(n).capital
        row[n] = {
            "reg": len(regs), "cut": len(cut), "city": sum(1 for r in regs if r in cities),
            "u": len(units), "s": round(sum(u.strength for u in units), 1),
            "pts": state.nations[n].production_points, "inc": state.nations[n].income,
            "men": state.nations[n].manpower, "ships": len(state.ships_of(n)),
            "capn": sum(1 for nb in game_map.regions[cap].neighbors if state.owners.get(nb) == enemy),
            "capg": len(state.units_in(cap, n)), "capcut": cap in cut,
            "took": sum(1 for e in events if e.get("type") == "capture" and e.get("to_owner") == n),
            "queue": sum(1 for q in state.build_queue if q.nation == n),
        }
        if state.collapse is not None:
            row[n]["clock"] = state.collapse.get(n, 0)
        if state.peace_offers is not None:
            offer = next((e["kind"] for e in events if e.get("type") == "peace_offered" and e.get("nation") == n), None)
            if offer:
                row[n]["offer"] = offer
    if state.quiet_turns is not None:
        row["quiet"] = state.quiet_turns
    return row


def play(job):
    seed, a, b, turns, collapse, peace, pkg, *more = job
    designs = bool(more and more[0])
    if pkg not in sys.path:
        sys.path.insert(0, pkg)
    from frontlines.model import load_default_catalog, Settings
    from frontlines.mapgen import generate_map
    from frontlines.runner import create_run, run_game
    from frontlines.leaders.base import make_leader
    from frontlines.cli import parse_leader_spec
    import frontlines.storage as storage
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    cat = load_default_catalog()
    n1, n2 = gm.nations[0].id, gm.nations[1].id
    specs = {n1: parse_leader_spec("scripted:" + a), n2: parse_leader_spec("scripted:" + b)}
    staff = tuple(sorted(specs))
    st = Settings(seed=seed, max_turns=turns, unit_cap=40, deadline_s=120.0, fog=True, memory=True,
                  economy=True, supply=True, tech=True, navy=True, start_date="1918-01",
                  months_per_turn=1, command=True, command_nations=staff, adviser_nations=staff,
                  collapse=collapse, peace=peace, **({"designs": True} if designs else {}))
    rows = []
    with tempfile.TemporaryDirectory() as root:
        gspecs = {n: dict(specs[n]) for n in staff}
        rd = create_run(Path(root), f"s{seed}-{a}-{b}", gm, cat, st, specs, gspecs,
                        adviser_specs={n: dict(specs[n]) for n in staff})
        leaders = {n: make_leader(specs[n], n, seed) for n in sorted(specs)}
        k = max(1, int(cat.for_settings(st).rule("command_max_generals")))
        extra = {"generals": {n: [make_leader(specs[n], n, seed) for _ in range(k)] for n in staff},
                 "advisers": {n: make_leader(specs[n], n, seed) for n in staff}}
        old_write = storage.RunDir.write_turn

        def write(self, state, record, beliefs=None, workspaces=None):
            rows.append(snap_row(state, record, gm, (n1, n2)))
        storage.RunDir.write_turn = write          # the scripted leaders read no past turn file
        t0 = time.perf_counter()
        try:
            mf = run_game(rd, leaders, on_turn=lambda t: None, **extra)
        finally:
            storage.RunDir.write_turn = old_write
    return {"seed": seed, "a": a, "b": b, "n": [n1, n2], "outcome": mf.get("outcome"),
            "status": mf.get("status"), "total_regions": len(gm.regions), "rows": rows,
            "secs": round(time.perf_counter() - t0, 1)}


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        print(__doc__); return 2
    opt = lambda k, d: next((a.split("=", 1)[1] for a in argv if a.startswith(f"--{k}=")), d)
    pkg = str(Path(opt("pkg", str(PROJECT))).resolve())
    if not (Path(pkg) / "frontlines").is_dir():
        raise SystemExit(f"no frontlines package in {pkg}")
    turns, procs = int(opt("turns", 60)), int(opt("procs", 4))
    collapse, peace = "--no-collapse" not in argv, "--no-peace" not in argv
    designs = "--designs" in argv
    jobs = [(s, a, b, turns, collapse, peace, pkg, designs)
            for s in seeds_of(args[0]) for a in STRATS for b in STRATS]
    t0 = time.time()
    with ProcessPoolExecutor(procs) as ex, open(args[1], "w", encoding="utf-8") as out:
        for line in ex.map(play, jobs, chunksize=3):
            out.write(json.dumps(line) + "\n")
    print(len(jobs), "games", round(time.time() - t0, 1), "s ->", args[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
