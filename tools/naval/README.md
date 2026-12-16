# Naval playtest tools

Development scripts, not part of the game. They use the scripted leaders only, so they cost nothing.

- `baseline.py ROOT OUT.json [extra run flags]` plays 72 scripted games through the command line and
  hashes the map, catalog, every turn file and every briefing, plus the order schemas. If `OUT.json`
  exists it compares against it and prints `different: none` when all match. `phase5_baseline.json`
  is phase 5's code, recorded on the owner's machine (Windows, Python 3.11). With navy on by default,
  check that `--no-navy` still gives phase 5 like this:

  ```powershell
  & $env:FRONTLINES_PY tools/naval/baseline.py . tools/naval/phase5_baseline_c20.json --no-navy --no-command --no-collapse --no-peace --no-designs
  ```

- `play.py ARM SEEDS [--name=N] [--keep]` plays the 9 ordered scripted pairs on each seed (60 turns,
  all rules on, 30 regions) in 10 processes, and writes one line of measurements per game to
  `data/N.jsonl` (`metrics.py`). `ARM` is `navy` or `nonavy`, optionally joined with `+` to patches
  (see `setup_arm` and `arms.py`: catalog values, leader styles, rule experiments). `SEEDS` is like
  `42,7` or `101-160,201-260`. `table.py` has `summary(load(N))`, the tables of the stage A report.

  It imports the package from `pkg/` beside it. Copy this folder to a scratch directory, put a copy of
  `frontlines/` in its `pkg/`, and run from there, so other sessions' edits cannot change a run in the
  middle:

  ```powershell
  & $env:FRONTLINES_PY play.py navy 42,7 --name=plan_navy
  & $env:FRONTLINES_PY play.py nonavy 42,7 --name=plan_nonavy
  ```

  1,080 games take about 3 minutes on the owner's machine. Some patches in `arms.py` were written
  for stage A's code and may need updating. A game that raises gives a line with its traceback
  (`error`) instead of measurements; `table.py` leaves those out and names them.

- **Stage B arms** (`arms.py`, contracts 16.9): `navy+noisl` (no islands: `mapgen.island_count` 0),
  `navy+noinc` (ports earn nothing), `navy+nobomb` (no ship bombards), `navy+nonaval` (no naval field
  and no cruiser), `navy+stagea` (all four: stage A's rules). Settings arms: `date=1935` (start date),
  `regions=34` (34 regions, so 30 on the mainland plus 4 islands), `nofog` (no fog or memory),
  `notech`. `navalfirst=3` puts `naval` first in the aggressor's and balanced's research plans, to see
  the naval field in play (with `date=1941`).
- **Stage B metrics** (`metrics.stage_b`, key `sb` of each line): islands taken by each strategy,
  held 3 turns later, own islands retaken, held by the enemy at the end; blockaded port-turns
  (judged on each end-of-turn state with `naval.blockaded_ports`, so also in `noinc` and `stagea`),
  their length, those still on at the end, the port income they denied (from the `income` events);
  port income; bombarded battles, ships on each side, how often the bombarding side won and, from
  `play.py`'s counterfactual (each bombarded assault fought again on copies of the units and the
  random stream, without its shells, before the real battle), how often the shells changed the
  result; ships built by type; naval levels and the turn each was first reached; assault landings
  made at naval level 3. `table.py N...` prints them under stage A's rows; `table.py N... --pairs`
  prints decided games, the median turn of decision and the games by outcome type by leader pair; `table.py BASE N... --paired`
  compares decided games game by game (McNemar's z).
- **Outcomes** (phase 7, contracts 18.5): each line keeps the outcome's `type`, `winner` and, for
  `collapse`, `mutual_collapse`, `peace` and `surrender`, `by` (with `by_strat`); `capital` (how the
  capital fell) is measured only for a `capital_capture`. `table.py`'s summary counts every type
  (`outcomes cap/coll/surr/peace/mcap/mcoll/era`, `TYPES`) with the turns played and the median end
  of all games; lines written before phase 7 read as before (no `by`).
- `batch.py SCRATCH [--rev=REV] [--only=NAME,...]` runs the whole stage B playtest in one command,
  from the project root: it copies these scripts to `SCRATCH`, the package (the working tree's, or
  commit `REV`'s) to `SCRATCH/pkg`, plays every job in its `JOBS` list and writes `SCRATCH/report.txt`.
  About 30 minutes on 12 cores:

  ```powershell
  & $env:FRONTLINES_PY tools/naval/batch.py "$env:TEMP\naval-b"
  ```

- `det.py ARM SEEDS` (in the scratch folder) plays the 9 pairs twice in fresh processes with
  different `PYTHONHASHSEED`, the second time without the bombardment counterfactual, and compares
  every kept file byte for byte.
- `tokens.py [SEEDS] [--dates=1918,1935,1941]` (in the scratch folder) measures the naval briefing
  budget (contracts 16.8) as `tests/test_naval_briefing.py` does, per start date, and what stage B
  adds alone.
