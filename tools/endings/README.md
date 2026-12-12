# Endings playtest tooling (phase 7 stage A)

Scripts that measure how scripted games end, and how they end under collapse and structured peace
(contracts 18). They are for playtests run by hand; nothing in the game or the tests imports them
(the tests load them by path). Standard library only.

- `phase6_baseline.json` is fixed point 1 of contracts 18.12: the game as phase 6 left it, recorded
  before phase 7. Check it after every change (it must print `different: none`):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/phase6_baseline.json --no-collapse --no-peace
  ```

- `stagea_baseline.json` is fixed point 3: today's default game (collapse and peace on), recorded at
  the end of stage A for stage B to check against (not to be confused with
  `tools/command/stagea_baseline.json`, phase 6 stage A's game). Check it the same way, with no flag:

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/stagea_baseline.json
  ```

  `baseline.py` records when the file does not exist and compares when it does; to record it again,
  delete it, run the command once to write it and once more to see `different: none`.

- `traj.py SEEDS OUT.jsonl [--pkg=DIR] [--procs=K] [--turns=N] [--no-collapse] [--no-peace]` is the
  trajectory writer of the phase 7 plan (its section 0): the 9 ordered scripted pairs on each seed,
  the default game (command with scripted generals and free advisers), collapse and peace each on
  unless its flag is given, and one line a game holding each nation's regions, cut-off regions,
  cities, units, strength, points, income, manpower, ships, captures and more after every turn
  (clocks, offers and the quiet count when in play). `--pkg` imports the package from a frozen copy
  (a playtest scratch folder's `pkg/`); by default it is this checkout's. With
  `--no-collapse --no-peace` it gives the same rows and outcomes as the planning's lines
  (`plan.jsonl`, `wide.jsonl`).

- `ends.py` reads either a `traj.py` line or a line of `tools/command/play.py` (whose `end` key
  holds the regions each side held and the captures after every turn):
  - `ends.py show FILE... [--pairs]`: games by outcome type, decided, turns played, the median end
    of all games and of the decided ones, the first of each type; `--pairs` by strategy pair.
  - `ends.py project FILE [--no-collapse] [--no-peace] [--share=0.1] [--turns=3] [--earliest=10]
    [--against=FILE2] [--pairs]`: works out from each game's trajectory how it ends under 18.5's
    collapse and 18.10's scripted peace and surrender. An ending changes nothing before the turn it
    ends a game, so a phase 6 trajectory gives the outcome exactly. With `--against` it compares
    game by game with the games as played (type, winner, `by` and the last turn), lists every
    difference and exits 1 if there is one: fixed point 7, independent of the engine's code.
  - `ends.py cross BASE OTHER`: game by game, from each game's outcome type in BASE to its type in
    OTHER, with the mean turns saved (for example, which collapses became surrenders).
  - `ends.py linger FILE [--limit=3]`: how beaten sides linger and how lopsided the era-end draws
    are (the plan's section 0 findings).

## Reproducing stage A's playtest (A7)

From the project root, in a scratch folder (one wide arm takes about 5 minutes on 4 cores, so each
line stays under ten minutes):

```powershell
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\endings-a" --stage=e --only=plan_phase6,plan_collapse,plan_endings
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\endings-a" --stage=e --only=wide_phase6
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\endings-a" --stage=e --only=wide_collapse
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\endings-a" --stage=e --only=wide_endings
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\endings-a" --stage=e --report
cd "$env:TEMP\endings-a"
& $env:FRONTLINES_PY ends.py cross data/wide_collapse.jsonl data/wide_endings.jsonl
& $env:FRONTLINES_PY det.py command+collapse+peace 42,7 --resume=42:balanced:aggressor:9,42:turtle:turtle:10,42:aggressor:aggressor:9
```

The report holds fixed point 7 (the outcome table of each arm, and `ends.py project` of the
`phase6` games against `collapse` with `--no-peace` and against `endings`, which must print
`differ: 0`), fixed point 5 (rejected orders of leaders, generals and advisers, all 0 with both on),
and the leader's loop need in play (`tokens.py --games wide_*`: the nation-turns, those over 16,384,
the largest, the nation-turns with an ENDINGS block, its largest and the lapse lines: contracts
18.14's second table). The three resumes interrupt a game with a surrender offer standing and a
clock at 2, with a quiet count of 10 before two turtles' peace, and with a clock at 2 before a
collapse.
