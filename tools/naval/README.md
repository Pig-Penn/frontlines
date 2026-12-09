# Naval playtest tools

Development scripts, not part of the game. They use the scripted leaders only, so they cost nothing.

- `baseline.py ROOT OUT.json [extra run flags]` plays 72 scripted games through the command line and
  hashes the map, catalog, every turn file and every briefing, plus the order schemas. If `OUT.json`
  exists it compares against it and prints `different: none` when all match. `phase5_baseline.json`
  is phase 5's code, recorded on the owner's machine (Windows, Python 3.11). With navy on by default,
  check that `--no-navy` still gives phase 5 like this:

  ```powershell
  & $env:FRONTLINES_PY tools/naval/baseline.py . tools/naval/phase5_baseline.json --no-navy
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
  for stage A's code and may need updating.
