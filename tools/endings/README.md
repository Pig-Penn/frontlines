# Endings and designs playtest tooling (phase 7)

Scripts that measure how scripted games end, and how they end under collapse and structured peace
(contracts 18), and the fuzzes of leader-designed units (contracts 19, stage B). They are for playtests run by hand; nothing in the game or the tests imports them
(the tests load them by path). Standard library only.

- `phase6_baseline.json` is fixed point 1 of contracts 18.12: the game as phase 6 left it, recorded
  before phase 7. Check it after every change (it must print `different: none`):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/phase6_baseline_c20.json --no-collapse --no-peace --no-designs
  ```

- `stagea_baseline.json` is fixed point 3: stage A's default game (collapse and peace on), recorded at
  the end of stage A for stage B to check against (not to be confused with
  `tools/command/stagea_baseline.json`, phase 6 stage A's game). Check it the same way, with designs
  off (contracts 19.12 point 1):

  ```powershell
  & $env:FRONTLINES_PY tools/command/baseline.py . tools/endings/stagea_baseline_c20.json --no-designs
  ```

  `baseline.py` records when the file does not exist and compares when it does; to record it again,
  delete it, run the command once to write it and once more to see `different: none`.

- `traj.py SEEDS OUT.jsonl [--pkg=DIR] [--procs=K] [--turns=N] [--no-collapse] [--no-peace] [--designs]` is the
  trajectory writer of the phase 7 plan (its section 0): the 9 ordered scripted pairs on each seed,
  the default game (command with scripted generals and free advisers), collapse and peace each on
  unless its flag is given, designs only with `--designs` (so a line is stage A's game unless asked),
  and one line a game holding each nation's regions, cut-off regions,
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

## The design fuzz and the fog fuzz (phase 7 stage B, B6)

- `fuzz_designs.py [--quick] [--pkg=DIR] [--procs=K] [--seeds=SEEDS] [--turns=N] [--no-games]` is
  contracts 19.12 point 8. Part 1 sends every legal design of every base at its field's levels 0 to
  3 (36,989 at the default catalog; `--quick` a sample of about 5,500) through `validate_orders` on a
  real map: each must be accepted and priced as `design_cost` says, the caps and prices worked out in
  the script from the catalog's numbers, not by `designs.py`. Part 2 steps one past each cap (each
  stat, the floor, speed 3 and 0, the points half a point and a point over, the fourth design, the fee
  one short) and checks 19.4's reason word for word, the case one step inside, and resolves a sample
  through the engine. Part 3 plays the default game (designs on) with the scripted planner patched to
  make up to three random legal designs, retire one on turn 20 and build them (1918 and 1936 starts):
  no engine error, no rejected order, every `design_made` priced right. About 6 seconds for parts 1
  and 2; part 3 plays 18 games a seed.
- `fuzz_fog.py [--quick] [--pkg=DIR] [--procs=K] [--seeds=SEEDS] [--turns=N] [--plant]` is contracts
  19.12 point 7: whole scripted games with fog on, each design's name made unique per nation; every
  seat's static and situation (texts and dicts) and every nation's `past_turn_text` are checked for an
  enemy design's name, stats line or entry before a unit of it is in the nation's `enemy_units` with
  `seen_turn` the turn (worked out from the turn files, not from `enemy_designs`, which is checked
  against it). `--plant` makes every design known the turn it is made and must fail: it shows the
  fuzz finds a leak.

`tests/test_designs_tools.py` runs both with `--quick` (in a process of their own: they patch the
scripted planner).

## Reproducing stage B's playtest (B6)

From the project root (one wide arm takes about 4 minutes on 4 cores):

```powershell
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\designs-b" --stage=d --only=plan_endings,plan_designs
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\designs-b" --stage=d --only=wide_endings
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\designs-b" --stage=d --only=wide_designs
& $env:FRONTLINES_PY tools/command/batch.py "$env:TEMP\designs-b" --stage=d --report
& $env:FRONTLINES_PY tools/endings/fuzz_designs.py
& $env:FRONTLINES_PY tools/endings/fuzz_fog.py
cd "$env:TEMP\designs-b"
& $env:FRONTLINES_PY det.py command+collapse+peace+designs 42,7 --resume=42:aggressor:turtle:1,7:balanced:balanced:1,42:turtle:aggressor:2
```

The `endings` arms reproduce stage A's rows (18.12 point 7: 375 / 194 / 123 / 248 / 140 and 30,281
turns on the wide set; 7 / 4 / 3 / 3 / 1 on the plan's set), which checks the tooling, and the plan's
`designs` arm gives B3's (19.15 B3.7). Every scripted leader makes its design on turn 1, so the resumes
after turn 1 start the turn after a design was made; the one after turn 2, the first turn its units
are bought.
