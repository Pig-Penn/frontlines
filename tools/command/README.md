# Command playtest tooling (phase 6)

Scripts that play many scripted games with and without generals and advisers and measure
them. They build on the naval tooling in `tools/naval/` (its metrics, tables
and arms) and add what command changes. Everything here is for playtests run
by hand; nothing is imported by the game or the tests.

- `naval_baseline.json` is the fixed point of contracts 17.13: the naval-step
  game, recorded at 6915321. With command on by default, check `--no-command`
  against it after every change, with phase 7's features off (`--no-collapse --no-peace
  --no-designs`, contracts 18.12, 19.12):

  ```powershell
  & $env:FRONTLINES_PY tools/naval/baseline.py . tools/command/naval_baseline_c20.json --no-command --no-collapse --no-peace --no-designs
  ```

  It must print `different: none`.

- `baseline.py ROOT OUT.json [FLAG ...]` is `tools/naval/baseline.py` keyed by seat (turn, nation,
  and the general's id, `adviser` for an adviser's briefing, or `""`): with generals on, the naval
  copy's (turn, nation) key lets a general's briefing and his leader's overwrite each other in
  whichever order their threads run. It drops `latency_s` from `record.leaders`, `record.generals`
  and `record.advisers`. `stagea_baseline.json` is the stage A game with command on, recorded at
  8cfcc36; stage B checks against it with advisers off (contracts 17.29, fixed point 2):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/command/stagea_baseline_c20.json --a-adviser none --b-adviser none --no-collapse --no-peace --no-designs
  ```

- The phase 6 fixed point, `tools/endings/phase6_baseline.json` (the game as phase 6 left it,
  recorded before phase 7), is checked the same way (it must print `different: none`):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/phase6_baseline_c20.json --no-collapse --no-peace --no-designs
  ```

- The phase 7 stage A fixed point, `tools/endings/stagea_baseline.json` (recorded by A7 with both
  endings on), is the game with designs off (contracts 19.12 point 1; it must print
  `different: none`):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/stagea_baseline_c20.json --no-designs
  ```

- The `*_c20.json` files (here, in `tools/endings/` and `tools/naval/`) are the fixed points recorded
  again on 2026-12-15 for the situation wording of contracts 20; the files without the suffix are the
  games as first recorded, and differ from today's in `briefings` alone. To accept a change of
  wording the same way: record a file with the old code (`ROOT` a `git archive` of it), compare the
  working tree with it under `FRONTLINES_BASELINE_IGNORE=briefings` (the `views` key still covers the
  static text and both dicts of every briefing), then record new files. Recorded once more on 2026-12-26, when a
  port's line began to say which coasts take fewer units (contracts 15.10, `room`): that is a key in the
  situation dict too, so `views` moved with `briefings`, in the navy games that show it; no game (`run`)
  changed.

- `batch.py SCRATCH [--stage=a|b|e|d] [--rev=REV] [--only=NAME,...] [--list] [--prepare] [--report]
  [--procs=K]`, run from the project root, copies these scripts and the naval ones it needs
  (`metrics.py`, `table.py` and `arms.py`, as `naval_metrics.py`, `naval_table.py` and `arms.py`) to
  `SCRATCH`, the package (the working tree's, or commit `REV`'s) to `SCRATCH/pkg`, plays every job
  and writes `SCRATCH/report.txt`. `--stage=b` (the default) is stage B's playtest: the arms
  `stagea` (`command+noadviser`, the stage A game, the control), `advisers` (`command`, free
  scripted advisers), `stagea_paid` (`paid+noadviser`) and `advisers_paid` (`paid`: generals and
  advisers pay), each as `plan_*` (seeds 42 and 7, with token measurements) and `wide_*` (seeds
  101-160 and 201-260, 1,080 games an arm). `--stage=a` is stage A's (`nocommand`, `command`,
  `paid`), its command arms played with advisers none. One wide arm takes about 4 to 5 minutes on
  4 cores, so to stay under ten minutes a call, play one wide job per call (`--only=wide_stagea`)
  and finish with `--report`, which only writes the report from what is in `SCRATCH/data` (it lists
  the package each job was played on, from `SCRATCH/stamps.txt`, and warns when they differ).
  `--stage=e` is phase 7 stage A's playtest (A7): `phase6` (`command`, both endings off), `collapse`
  (`command+collapse`) and `endings` (`command+collapse+peace`, today's default), every job with
  `--tokens`; its report adds `ends.py project` (copied from `tools/endings/`) of the `phase6` games
  against each other arm, game by game (contracts 18.12, fixed point 7). See `tools/endings/README.md`.
  `--stage=d` is phase 7 stage B's playtest (B6): `endings` (`command+collapse+peace`, stage A's
  default game, played with designs off, the control) and `designs` (`command+collapse+peace+designs`,
  today's default), every job with `--tokens`; its report adds the DES rows, the paired comparison
  and `ends.py cross` from the control's outcome types to the designs arm's.

- `play.py ARM SEEDS [--name=N] [--keep] [--noTT] [--procs=K] [--tokens]` plays the 9 ordered
  scripted pairs on each seed (60 turns, all rules on, 30 regions) and writes one line of
  measurements per game to `data/N.jsonl`. `ARM` is `nocommand` (`--no-command`), `command` (the
  default: scripted generals and an adviser on each side, free) or `paid` (`--command-cost all`:
  generals and advisers pay), optionally joined with `+` to `noadviser` (`--a-adviser none
  --b-adviser none`: `command+noadviser` and `paid+noadviser` are the stage A game),
  `collapse` and `peace` (phase 7's settings, contracts 18.1: without them the arm plays phase 6's
  game, as `--no-collapse --no-peace` does, so `command+collapse+peace` is stage A's default game and
  `command+collapse` is `--no-peace`'s), `designs` (phase 7 stage B, contracts 19.1: without it every
  arm plays with designs off, as `--no-designs` does, so earlier reproductions are unchanged and
  `command+collapse+peace+designs` is today's default game; with `notech` designs stay off), `rule.NAME=V` (a catalog rule), `const.NAME=V` (a constant
  of `leaders/scripted.py`), `nonavy`, or any part of the naval `arms.py`. `--tokens` records each seat's briefing size, keyed by seat
  (nation and general id, or `adviser`), with the leader's YOUR ADVISER section, the paper it
  read, and both texts again with the question and paper at their limits (`spy_tokens` lists the
  fields), since `tools/naval/baseline.py` keys by nation only; phase 7 adds each leader's ENDINGS
  block and the lapse lines it read (`common.endings_chars`, `common.lapse_lines`), and stage B each
  seat's design sections (`common.design_chars`). It changes no game.

- `metrics.py` gives the naval metrics plus a `cmd` key: generals appointed and retired, the turns
  each served, unpaid general-turns, upkeep as a share of income, general-turns under Attack and
  Hold, unit orders by generals and by leaders, battles with a general's unit, the share of units
  under generals, generals and fronts per nation-turn, and overruled events; and an `adv` key
  (stage B): advisers appointed, dismissed and questions changed, adviser-turns called and unpaid,
  the papers' lengths, adviser misses, rejections and upkeep; and an `end` key (phase 7 stage A):
  offers by kind and strategy, lapses, clocks, the quiet count, and the regions each side held and
  the captures after every turn (the trajectory `tools/endings/ends.py` projects); and a `des` key
  (phase 7 stage B): designs made and retired, land builds and those of designs, design units built,
  their share of land strength, their battles and losses, and for each design the turn it was made
  and the turn the enemy first saw a unit of it (its beliefs' `enemy_units`, not `enemy_designs`).
  The outcome's `by` and `by_strat` are the naval metrics'. Its docstring lists every field.

- `table.py NAME... [--full]` prints the arms side by side (the adviser rows start with `ADV`; the
  outcome row counts every type, phase 7's collapse, surrender, peace and mutual collapse among them,
  with the turns played; the `END` rows, for an arm with collapse or peace in play, give each type's
  first and median turn, the offers, lapses and clocks; the `DES` rows, for an arm with designs in
  play, the `des` key's); `--pairs` gives decided games and the
  outcome types by leader pair; `table.py BASE NAME... --paired` compares game by
  game: decided games (McNemar's z), then paired z values of the length, the captures and the turn
  of decision. `table.py BASE NAME... --same` lists the games whose measurements differ in anything
  but the adviser's own: free advisers against the stage A arm must print `differ: 0` (contracts
  17.29, fixed point 3).

- `det.py ARM SEEDS [--resume=SEED:A:B:K,...]` (phase 7: `+collapse`, `+peace` and `+designs` too;
  an arm without them resumes with `--no-collapse` / `--no-peace` / `--no-designs`, as play.py plays it) plays the 9 pairs twice in fresh processes under two
  `PYTHONHASHSEED` values and compares every turn file, and with `--resume` interrupts a game after
  turn K, resumes it in a fresh process and compares it with the game played straight through.
  `command` and `paid` seat advisers, as the command line does; `+noadviser` resumes through the
  command line with the two `none` flags.

- `tokens.py [SEEDS]` measures turn-1 briefings (a leader with and without command, a general's
  prompt, what an adviser seat adds to a leader, an adviser's static and prompt); `tokens.py --games
  NAME... [--base=BASE]` measures whole games played with `--tokens`: the leader's loop need as
  contracts 17.31 counts it (static, situation, tools, 64 for the template, the 1,024-token reply
  and 2,048 of headroom), its largest, the nation-turns past 16,384 and within 1,000 of it; with
  `--base`, what each seat-turn needs more than the same seat-turn of BASE; with collapse or peace in
  play (lines played since phase 7), the nation-turns with an ENDINGS block, its largest and the lapse
  lines (contracts 18.14's second table); with designs (lines played since stage B), the nation-turns
  with a design section, the largest, how many of those over 16,384 would be under without them, and
  the generals' DESIGNS sections; the YOUR ADVISER section,
  the papers, the need with question and paper at their limits; the adviser's prompt and the
  Ollama context its call would pick (8,192 / 16,384 / 32,768) with a 1,536-token reply and with
  the 4,000 cap; and the generals' prompts.

- `common.py` finds the `pkg/` copy, loads the naval modules from the scratch copy or `../naval`, and
  parses seed lists such as `42,7` or `101-160,201-260`.

To reproduce the stage B playtest (B8), from the project root (each line under ten minutes):

```powershell
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --only=plan_stagea,plan_advisers,plan_stagea_paid,plan_advisers_paid
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --only=wide_stagea
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --only=wide_advisers
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --only=wide_stagea_paid
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --only=wide_advisers_paid
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-b" --report
cd "$env:TEMP\command-b"
& $env:FRONTLINES_PY det.py command 42,7
& $env:FRONTLINES_PY det.py paid 42,7 --resume=42:aggressor:balanced:5,7:balanced:turtle:33
& $env:FRONTLINES_PY det.py command+noadviser 42,7
# the leader's need over the wide set (about 5 to 6 minutes each)
& $env:FRONTLINES_PY play.py command+noadviser 101-160,201-260 --name=tokw_stagea --tokens
& $env:FRONTLINES_PY play.py command 101-160,201-260 --name=tokw_advisers --tokens
& $env:FRONTLINES_PY tokens.py --games tokw_advisers --base=tokw_stagea
```

The `stagea` arms reproduce the stage A findings' "Command" and "Paid" columns exactly (323 and 345
of 1,080 wide-set games decided), which checks the tooling.

To reproduce the stage A playtest, from the project root:

```powershell
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\command-a" --stage=a
cd "$env:TEMP\command-a"
& $env:FRONTLINES_PY det.py command+noadviser 42,7
& $env:FRONTLINES_PY det.py paid+noadviser 42,7
& $env:FRONTLINES_PY det.py nocommand 42
```

The `nocommand` arm reproduces the naval stage B findings' "Stage B, all on" column exactly (335 of
1,080 wide-set games decided), which checks the tooling.
