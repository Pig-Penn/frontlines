# Command playtest tooling (phase 6)

Scripts that play many scripted games with and without generals and measure
them. They build on the naval tooling in `tools/naval/` (its metrics, tables
and arms) and add what command changes. Everything here is for playtests run
by hand; nothing is imported by the game or the tests.

- `naval_baseline.json` is the fixed point of contracts 17.13: the naval-step
  game, recorded at 6915321. With command on by default, check `--no-command`
  against it after every change:

  ```powershell
  & $env:FRONTLINES_PY tools/naval/baseline.py . tools/command/naval_baseline.json --no-command
  ```

  It must print `different: none`.

- `baseline.py ROOT OUT.json [FLAG ...]` is `tools/naval/baseline.py` keyed by seat (turn, nation,
  and the general's id, `adviser` for an adviser's briefing, or `""`): with generals on, the naval
  copy's (turn, nation) key lets a general's briefing and his leader's overwrite each other in
  whichever order their threads run. It drops `latency_s` from `record.leaders`, `record.generals`
  and `record.advisers`. `stagea_baseline.json` is the stage A game with command on, recorded at
  8cfcc36; stage B checks against it with advisers off (contracts 17.29, fixed point 2):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/command/stagea_baseline.json --a-adviser none --b-adviser none
  ```

- `batch.py SCRATCH [--rev=REV] [--only=NAME,...] [--list] [--prepare] [--procs=K]`, run from the
  project root, copies these scripts and the naval ones it needs (`metrics.py`, `table.py` and
  `arms.py`, as `naval_metrics.py`, `naval_table.py` and `arms.py`) to `SCRATCH`, the package (the
  working tree's, or commit `REV`'s) to `SCRATCH/pkg`, plays every job and writes
  `SCRATCH/report.txt`. The jobs are `plan_{nocommand,command,paid}` (seeds 42 and 7, with token
  measurements) and `wide_{nocommand,command,paid}` (seeds 101-160 and 201-260, 1,080 games an arm).
  About 12 minutes on 4 cores.

- `play.py ARM SEEDS [--name=N] [--keep] [--noTT] [--procs=K] [--tokens]` plays the 9 ordered
  scripted pairs on each seed (60 turns, all rules on, 30 regions) and writes one line of
  measurements per game to `data/N.jsonl`. `ARM` is `nocommand` (`--no-command`), `command` (the
  default: scripted generals, free) or `paid` (`--command-cost all`), optionally joined with `+` to
  `rule.NAME=V` (a catalog rule), `const.NAME=V` (a constant of `leaders/scripted.py`), `nonavy`, or
  any part of the naval `arms.py`. `--tokens` records each seat's briefing size, keyed by seat
  (nation and general id), since `tools/naval/baseline.py` keys by nation only.

- `metrics.py` gives the naval metrics plus a `cmd` key: generals appointed and retired, the turns
  each served, unpaid general-turns, upkeep as a share of income, general-turns under Attack and
  Hold, unit orders by generals and by leaders, battles with a general's unit, the share of units
  under generals, generals and fronts per nation-turn, and overruled events. Its docstring lists
  every field.

- `table.py NAME... [--full]` prints the arms side by side; `--pairs` gives decided games by leader
  pair; `table.py BASE NAME... --paired` compares decided games game by game (McNemar's z).

- `det.py ARM SEEDS [--resume=SEED:A:B:K,...]` plays the 9 pairs twice in fresh processes under two
  `PYTHONHASHSEED` values and compares every turn file, and with `--resume` interrupts a game after
  turn K, resumes it in a fresh process and compares it with the game played straight through.

- `tokens.py [SEEDS]` measures turn-1 briefings (a leader with and without command, a general's
  prompt); `tokens.py --games NAME...` measures whole games played with `--tokens`: the largest
  leader loop need (static, situation, tools, the 1,024-token reply and 2,048 of headroom) and the
  nation-turns past 16,384.

- `common.py` finds the `pkg/` copy, loads the naval modules from the scratch copy or `../naval`, and
  parses seed lists such as `42,7` or `101-160,201-260`.

To reproduce the stage A playtest, from the project root:

```powershell
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-a"
cd "$env:TEMP\command-a"
& $env:FRONTLINES_PY det.py command 42,7
& $env:FRONTLINES_PY det.py paid 42,7
& $env:FRONTLINES_PY det.py nocommand 42
```

The `nocommand` arm reproduces the naval stage B findings' "Stage B, all on" column exactly (335 of
1,080 wide-set games decided), which checks the tooling.
