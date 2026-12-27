# Frontlines

A turn-based war simulation in which an AI leader runs each nation. A
deterministic Python engine resolves each turn and writes one state file per
turn; a browser viewer replays those files. It is a personal sandbox: a war
that runs and is fun to watch matters more than polish.

## Where things are decided

| Question | Source of truth |
|---|---|
| What works, what is in progress, what is next, known flaws | `docs/status.md` |
| Design intent, each phase's rules, build order | `Project Brainstormings.md` |
| What the war game's playtests showed, and the decisions on them | `docs/findings.md` |
| File formats, turn resolution, pinned Python interfaces | `docs/contracts.md` |
| How work is run: delegation, model and effort per kind of work, owner checkpoints, notes on this machine | `docs/coordinator.md`; for the next coordinator of battle mode, `docs/handover.md` |
| The war game's finished phases | `docs/phase<N>-plan.md`, `docs/geography-plan.md`, `docs/naval-plan.md` |
| Battle mode: formats, rules and interfaces | `docs/battle-contracts.md`; its section 12, infantry, is `docs/battle-infantry-contracts.md`; its section 13, field works, is `docs/battle-works-contracts.md`; its section 14, planes, is `docs/battle-air-contracts.md`; its section 15, coast and boats, is `docs/battle-sea-contracts.md` |
| Battle mode: what each faction has, and the second faction | `docs/battle-factions.md` |
| Battle mode: how vehicles are drawn, looked at and checked | `docs/battle-models.md` |
| Battle mode: plans and findings | `docs/battle-plan.md`, `docs/battle-cars-plan.md`, `docs/battle-infantry-plan.md`, `docs/battle-infantry-ai-plan.md`, `docs/battle-factions-plan.md`, `docs/battle-spg-plan.md`, `docs/battle-fields-plan.md` (field works, planes, boats) |

This file does not restate them. Start with `docs/status.md`. A finished stage
changes a few lines there and keeps its details in its own plan. When you delegate, take the model and
effort from the table in `docs/coordinator.md`.

Whoever integrates a change (the coordinator, or a session working alone)
keeps the Commands and Layout sections below current. A subagent does not edit
this file; it reports the new module or command instead.

## Commands

Run from the project root, in PowerShell. Plain `python` lacks pytest and the
`anthropic` SDK; always use the project's interpreter, which lives outside the
repository at `C:\Users\pigpe\.venvs\frontlines\Scripts\python.exe`.
`.claude/settings.json` puts that path in `FRONTLINES_PY`. If the variable is
empty (a session older than that file), write the path out instead.

```powershell
& $env:FRONTLINES_PY -m pytest -q -n 6                   # whole suite on six cores, about 4 minutes
& $env:FRONTLINES_PY -m pytest -q -n 6 -k battle         # battle mode only
& $env:FRONTLINES_PY -m pytest -q tests/test_combat.py   # one file

# A free, deterministic game between scripted leaders
# (fog of war, memory, the economy, supply lines, technology and the navy are on
# unless --no-fog / --no-memory / --no-economy / --no-supply / --no-tech /
# --no-navy; the navy needs the economy, supply and a coast; the map has
# coasts, rivers, peaks and lakes unless --flat; --start-date and
# --months-per-turn set the calendar, which paces technology; command (generals)
# is on unless --no-command, generals play on the leader's spec unless
# --a-generals / --b-generals SPEC or none, each side with generals has an
# adviser on the leader's spec unless --a-adviser / --b-adviser SPEC or none,
# and --command-cost claude|all|none says whose generals and advisers pay upkeep;
# collapse and peace offers are on unless --no-collapse / --no-peace; leaders may
# design their own units, with the economy and tech, unless --no-designs)
& $env:FRONTLINES_PY -m frontlines run --seed 42 --a scripted:aggressor --b scripted:balanced --turns 15

# A free game on local models (Ollama must be running)
& $env:FRONTLINES_PY -m frontlines run --seed 42 --a ollama:qwen3.5:9b --b ollama:qwen3.5:9b --turns 15

# A free battle between scripted commanders (hunter, ambusher, steady, raider, who
# also brings cars, and combined; all five bring squads; --round-seconds 5 to 60, default 30, is the time between orders; --rounds N ends it early;
# trenches, bunkers and other field works lie on the field unless --no-works; --planes allows planes and anti-aircraft guns, for AI commanders too;
# --field coast has the sea along one side, with gunboats and torpedo boats,
# which AI commanders can buy too, and there scripted:marine lands men from landing craft)
& $env:FRONTLINES_PY -m frontlines battle --seed 42 --a scripted:hunter --b scripted:ambusher

# A free battle between local models, a few minutes long (Ollama must be running;
# scripted commanders can play against models; --deadline SECONDS is the time for
# one answer, --max-cost USD stops asking Claude past that sum)
& $env:FRONTLINES_PY -m frontlines battle --seed 42 --a ollama:qwen3.5:9b --b ollama:qwen3.5:9b

# The same with Claude on the owner's Claude plan, no API key (the installed Claude Code
# answers; it counts against the plan's limits; `run` takes it with --no-memory)
& $env:FRONTLINES_PY -m frontlines battle --seed 42 --a claude-code:claude-haiku-5-5 --b scripted:raider

# The viewer, for wars and battles, at http://127.0.0.1:8765 (add --port N if
# another program has 8765: Windows lets both open it and gives no error)
& $env:FRONTLINES_PY -m frontlines view

# Pictures of a drawn vehicle, and a check of its size, touching parts and gun angles
# (also --close, --beside KIND, --grass, --before, and machines of the game as light-small-37; docs/battle-models.md, section 1)
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop
& $env:FRONTLINES_PY tools/battle/models/check.py sloop

& $env:FRONTLINES_PY -m frontlines --help                # run, resume, mapgen, view, battle

# Before merging a branch into main: conflicts, and which checks its files call for
& $env:FRONTLINES_PY tools/landing.py BRANCH
```

- In Git Bash the same commands start with `"$FRONTLINES_PY"`.
- `.claude/settings.json` pre-approves the test, `run`, `view` and `mapgen`
  commands when they are written in exactly this form, one command per call
  with no `cd` in front. A command naming a `claude:` leader is set to prompt
  the owner. That prompt is a backstop: the cost rule below applies whether
  or not it appears.
- `-n` comes from `pytest-xdist`. Leave it out for a single file. While working, run the
  tests of what you change; run the whole suite before a commit that touches code.
- The live Ollama test runs only when `FRONTLINES_OLLAMA_LIVE=1` is set.
- `.claude/launch.json` defines the viewer as the `viewer` preview server.
- Runs are written to `runs/`, which git ignores. For a throwaway run, pass
  `--runs-dir` pointing somewhere outside the project.

## Layout

```
frontlines/            Python package, run as `python -m frontlines`
  model.py             map, catalog, settings and game state dataclasses
  setup.py             the state a game starts from
  mapgen.py            seeded map generator (geography maps, or flat ones with --flat)
  orders.py            validation of a leader's orders, and the orders JSON schema
  fog.py               what each nation sees and remembers under fog of war (phase 2)
  workspace.py         a nation's documents: names, limits and edits (phase 3)
  supply.py            which regions are cut off from their capital (phase 4 stage C)
  tech.py              research prices, bonuses and unit requirements (phase 5)
  naval.py             ports, control of the sea, matching landings to transports (naval step)
  command.py           generals and the adviser: names, areas, who is paid and called (phase 6)
  endings.py           collapse and structured peace: limits, clocks, agreements (phase 7)
  designs.py           leader-designed units: points, caps, the merged catalog (phase 7)
  briefing.py          what a leader is told each turn
  engine/              turn resolution: resolve.py, naval_phase.py, movement.py, combat.py
  leaders/             base.py (interface), scripted.py, claude.py, claude_code.py (a Claude plan, no key), local.py (Ollama),
                       tools.py (the memory tools and ToolSession, phase 3)
  battle/              battle mode, a separate game (docs/battle-contracts.md): maths.py (exact arithmetic),
                       model.py, parts.py (designs), arena.py, works.py (what trenches, bunkers and the like do), digging.py (where they lie),
                       air.py (planes: hits, sight, coming and going), flight.py (how they fly), pilots.py (what pilots do), flak.py (anti-aircraft guns),
                       coast.py (a battlefield by the sea), water.py (where it is deep), sea.py (boats: floating, holes, torpedoes), helm.py (their crews),
                       admirals.py (scripted commanders by the sea), physics.py (tracks and wheels), damage.py, sight.py, route.py,
                       foot.py (squads: moving, cover, nerves), smallarms.py (rifles, machine guns, bursts on men),
                       rockets.py (rocket launchers, AT rifles and the two men at each), stalk.py (how such a squad goes for a tank),
                       crew.py (drivers and gunners), orders.py, sim.py (rounds, and what a side knows),
                       commanders.py (scripted), briefing.py (what a model is told), ai.py (asks it), runner.py
  runner.py            creates a run and plays it turn by turn
  storage.py           reads and writes the files of a run
  server.py            read-only local HTTP server for the viewer
  cli.py               the command line
  data/                catalog.json (units, terrain, tuning), prices.json (Claude prices),
                       battle.json (battle mode's parts and tuning)
viewer/                browser viewer: plain ES modules, no build step, no packages
  battle/              the 3D battle viewer (docs/battle-contracts.md, section 9): replay.js (what a battle
                       looks like at any moment; imports nothing), data.js (loads and polls the files),
                       shapes.js, machines.js (cars, and every machine as shown), casemates.js (the two guns
                       without a turret, drawn by destroyer.js and assault.js), coachwork.js (shared parts), tanks.js, guns.js (field guns), squads.js
                       (soldiers and their poses), bodies.js (bodies, faces, limbs and cloth of all men),
                       men.js (dress, kit and weapons of the first faction's men), crew.js,
                       weather.js (dirt, wear, soot and rust), wrecks.js (what a lost machine looks like), field.js,
                       fortifications.js (sandbags, trenches, bunkers, wire, tank obstacles), works.js (places them and shows what is left of them),
                       planes.js (the game's planes as drawn, and the parts all planes share), aircraft.js (planes in a battle), flak.js (the anti-aircraft gun, also on a truck), skyguns.js (the same in a battle), skin.js (what planes and boats share),
                       boats.js (boats as drawn), fleet.js (boats in a battle), water.js (the sea, wash and splashes),
                       drawn.js (what the drawn vehicles share), trucks.js (utility truck and car), effects.js, camera.js, panels.js, main.js;
                       drawn but not in the game yet: vehicles.js (the list, and their sizes in SIZES),
                       hauler.js (heavy truck), tractor.js (prime mover), tankettes.js, infantrytank.js, infantrygun.js, teams.js (mortar and machine gun teams), towed.js (a field gun on tow),
                       planes1.js (five more planes), hangar.js (the list of all planes, for tools and tests);
                       of the second faction: men2.js (its men, as men.js), riveted.js (its shared parts),
                       landship.js (its heavy tank), frigate.js (its medium tank), sloop.js (its light tank), cutter.js (its tankette),
                       barge.js (its truck), skiff.js (its light car, closed or with a machine gun), monitor.js (its armoured car),
                       halftrack.js (the chassis of its half-tracks), launch.js (troop carrier), gunboat.js (gun carrier), tug.js (gun tractor),
                       bombard.js (its assault gun), culverin.js (its tank destroyer), freighter.js (its heavy truck), planes2.js (its seven planes)
  vendor/              three.js 0.170.0, unmodified, with its licence
tests/                 pytest suite; fixtures/sample_run is written by make_fixture.py;
                       battle_*_check.mjs are run by test_battle_viewer.py, which skips them without Node (viewer_dom.mjs is a page made of plain objects for them)
tools/naval/           naval playtest tooling: arms, metrics, batch runs, baseline (see its README)
tools/command/         phase 6 playtest tooling (batch, play, metrics, table, det, tokens) and
                       naval_baseline_c20.json, the fixed point for --no-command
tools/endings/         phase 7 playtest tooling (traj, ends, fuzz_designs, fuzz_fog) and the fixed points
                       phase6_baseline_c20.json (--no-collapse --no-peace) and stagea_baseline_c20.json
                       (files without _c20 are the first recordings, with older briefing text)
tools/battle/          play.py OUT_DIR --models M,M --seeds N-M [--no-cars] [--no-infantry] [--casemates] [--planes] [--field coast]: many battles of local models against
                       scripted commanders; report.py RUN_DIR [--texts] | --table RUNS_DIR: what AI
                       commanders built, said and did, and the numbers over many battles;
                       arms.py play|balance|table OUT.jsonl: whether infantry does its job, scripted commanders only;
                       casemates.py play|attack|duel|table OUT.jsonl: whether the tank destroyer and the assault gun do their job;
                       works.py: whether field works do their job, scripted commanders only;
                       air.py bench|play|table: whether planes and anti-aircraft guns do theirs, scripted commanders only;
                       sea.py: what boats are worth on the coast, scripted commanders only;
                       fixed.py: 132 battles against fixed.json, byte for byte (about 3 minutes): 108 on open land, 72 of them with squads,
                       8 with field works, 8 with planes, 8 by the sea; says what the changed battles hold (hulls, guns, squads, planes,
                       leaders) against the unchanged; --record tools/battle/fixed.json compares and records in one run, after a change that is meant;
                       models/: look.py OUT_DIR KIND... (pictures of a vehicle), check.py [KIND...] (sizes, touching and loose parts, clear
                       angles, what differs from a commit; uses sweep.mjs), accepted.json (touches looked at and accepted);
                       browser.py: finds and runs a browser without a window, for look.py and serve.py;
                       showroom/serve.py OUT_DIR [--shoot | --headless] [--only NAME]: every machine, crew and soldier drawn by the
                       viewer's own modules, as PNG sheets in OUT_DIR, outside the repository
tools/models/          report.py RUN_DIR [--turns] [--texts]: a read-only digest of a model game
tools/landing.py       BRANCH: what landing a branch on main needs (conflicts, which checks, whether its tests hold); reads git only
docs/                  status, contracts, findings, coordination notes, phase plans
runs/                  game output, one directory per run (git-ignored)
```

## Rules that hold in every phase

- **Contracts before code.** Shared formats and interfaces are defined in
  `docs/contracts.md` first, and signatures pinned there are not renamed or
  dropped. If code and docs disagree, one of them has a bug: fix it in the
  same change. Record a small design decision in the design doc; bring the
  owner anything that changes a documented decision, adds real cost, or
  changes how the game feels to watch.
- **Standard library only.** The one exception in Python is
  `frontlines/leaders/claude.py`, which may import `anthropic`, and `make_leader`
  imports it lazily so other games never load it. The one library in the viewer
  is three.js in `viewer/vendor/`, for battles; nothing is loaded from the
  internet.
- **The engine is deterministic.** Randomness comes only from
  `model.rng_for(seed, turn, stream)`. No global `random` state, no wall-clock
  time, no unsorted dict or set iteration where it could change an outcome.
  The same state and orders must give byte-identical turn files.
- **All JSON goes through `storage.atomic_write_json`**, because the viewer
  reads a run while it is being played.
- **A leader sees the world only through its `Briefing`.** `build_briefing` is
  the only place a leader's view is filtered, and `static_text()` is
  byte-identical on every turn of a run so providers can cache it.
- **A leader never raises for a model-side problem.** It returns a missed
  deadline with a reason.
- **Units, terrain and tuning constants are data** in
  `frontlines/data/catalog.json`, not code.
- **Scripted leaders keep working**, so the engine can always be tested for
  free and deterministically.
- **The viewer depends only on the run files.** It never uses `innerHTML`,
  because names, commentary and messages are written by models, and it
  ignores event types it does not know.

## Cost and credentials

- Claude leaders cost the owner real money. Use the cheapest Claude model for
  development runs, and ask before any run on a stronger model or longer than
  a short test game. Scripted leaders and local models through Ollama are
  free; use them freely.
- `claude-code:` commanders cost no money but use up the owner's Claude plan, which
  their other work shares (allowed by the owner on 2026-12-22): Haiku or Sonnet, no
  Opus for now, a few short battles at a time, and ask before a large batch.
- A Claude model needs an entry in `frontlines/data/prices.json` before it can
  play. Check the current price page before adding one.
- Never ask the owner to paste an API key. Check for existing credentials
  first, and say so if there are none.
- Check current documentation before using a library, and use the
  `claude-api` skill for Claude API code.

## Working in this checkout

- More than one session may be working here at once, usually a phase
  coordinator and its subagents. Change only the files your task owns, stage
  files by explicit path (never `git add -A` or `git add .`), and leave
  uncommitted files outside your task alone.
- **A subagent that writes code gets its own copy** (`isolation: "worktree"` on the Agent
  tool), so tests never run on files somebody else is changing. How that works is in
  `docs/coordinator.md`.
- **Commit without asking.** The owner does not want any session to wait for
  permission to commit. When a piece of work is finished and the tests pass,
  commit it on `main` yourself; never end a turn by asking whether to commit.
  A subagent leaves the commit to the session that delegated to it, unless
  its brief says otherwise.
- The remote `origin` is the public repository
  `github.com/Pig-Penn/frontlines`. After each commit on `main`, the session
  that made it runs `git push origin main`, so CI tests it. That exact command
  is pre-approved; do not ask before running it. Subagents never push. Never
  force-push, and never push any other ref.
- CI (`.github/workflows/tests.yml`) runs the suite on Windows and Linux with
  Python 3.11 and 3.15. Check it with `gh run list --limit 3`. A red run is a
  failing test: report it and fix it. A push that changes only `.md` files starts no run.
- The repository is public. Never commit a secret, an API key or the owner's
  email address. Commits use the GitHub no-reply address in this repository's
  git config; do not change it.
- Several engine tests pin scripted outcomes for specific seeds. A change to
  the rules or the catalog will need new seeds there; that is expected, not a
  regression to work around.
- A failing test while another session is mid-change may not be yours. Check
  `git status` before you start fixing.
