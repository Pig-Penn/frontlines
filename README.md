# Frontlines

[![tests](https://github.com/Pig-Penn/frontlines/actions/workflows/tests.yml/badge.svg)](https://github.com/Pig-Penn/frontlines/actions/workflows/tests.yml)

A turn-based war simulation where every strategic decision is made by an AI
leader running each nation. A deterministic engine resolves the turns, and a
browser viewer replays the war from the files the engine writes.

There are two games in it:

- **The war:** two nations on a map of regions, led turn by turn through an
  economy, research, supply, generals and peace offers.
- **Battle mode:** one battlefield in 3D. Two commanders build tanks, guns,
  cars and squads of infantry from parts, then give orders while physics decides
  what moves, hits and breaks. See [Battle mode](#battle-mode).

What works today, what is being built and the known flaws are in
[docs/status.md](docs/status.md).

## Running it

Requires Python 3.11 or later. The engine uses only the standard library, so
a plain `python` can play scripted and local-model games. The tests need
`pytest` and `pytest-xdist`, and Claude leaders with an API key need the
`anthropic` SDK:

```powershell
python -m pip install pytest pytest-xdist anthropic
```

Run everything from the repository root. Play a war between two scripted
leaders (free, a few seconds):

```powershell
python -m frontlines run --seed 42 --a scripted:aggressor --b scripted:balanced --turns 15
```

Watch it, and any other run, at <http://127.0.0.1:8765>:

```powershell
python -m frontlines view
```

Run the tests, on every core:

```powershell
python -m pytest -q -n auto --dist worksteal
```

## Who can lead a nation

| Leader | Spec | Cost |
|---|---|---|
| Scripted: `aggressor`, `balanced`, `turtle` | `scripted:balanced` | free |
| A local model through [Ollama](https://ollama.com) | `ollama:qwen3.5:9b`, or `ollama:gemma4:e4b@on` to turn thinking on | free |
| A Claude model | `claude:claude-haiku-5-5`, or `claude:claude-haiku-5-5@high` to set effort | billed per token; cap a run with `--max-cost` |
| Claude through an installed Claude Code | `claude-code:claude-haiku-5-5` (wars need `--no-memory`) | counts against your Claude plan |

`--a` leads the map's first nation and `--b` the second.
`python -m frontlines run --help` lists every option.

### Generals

A leader can hand groups of its units to up to three named generals, each
with a short written directive. Generals play on the leader's own spec unless
`--a-generals` / `--b-generals` names another (or `none`), so a Claude leader
can have local-model generals. Each general is one extra model call a turn.
Claude generals cost the nation 4 production points a turn in upkeep
(`--command-cost all` makes every general pay, `none` makes them all free).
`--no-command` plays without generals. The viewer shows each nation's staff,
directives and reports, and rings each general's units on the map.

Each side with generals also has a standing adviser, on the leader's spec
unless `--a-adviser` / `--b-adviser` names another (or `none`): the leader
sets him a question, and reads his short answer the next turn in its briefing
and in the viewer's Staff panel. He gives no orders and is one more model call
a turn; a Claude adviser pays upkeep (4 points) as a Claude general does.

### How a war ends

A war ends when a capital falls, when the calendar runs out (a draw), or,
unless switched off, when a nation collapses or the leaders make peace. A
nation **collapses** and loses when it has held a tenth of the map's regions
or fewer for three turns in a row (`--no-collapse` switches this off). A
leader may also make an offer in its orders: `offer_peace` (a draw if the
enemy takes it) or `offer_surrender` (the offering nation loses if the enemy
takes it). An offer stands for one turn; the enemy accepts it with `accept`,
or lets it lapse. An offer of peace cannot be made before turn 10 (`--no-peace` switches
offers off). The end-of-game summary and the viewer say which way the war
ended.

## Battle mode

Play a battle between two scripted commanders (free, a few seconds), then open
it in the same viewer:

```powershell
python -m frontlines battle --seed 42 --a scripted:hunter --b scripted:ambusher
```

A side wins by destroying the other or by holding the hill in the middle. A
battle lasts at most 8 minutes, with new orders every 30 seconds
(`--round-seconds`).

In the viewer, drag to turn, right-drag to move and use the wheel to zoom. Click a
machine or a squad to look closer. Space plays and pauses, F follows, V switches between what each
side sees, and H shows the whole field.

| Commander | How it fights |
|---|---|
| `scripted:hunter` | Riflemen beat the ground, then its tanks go round the hill together and hunt |
| `scripted:ambusher` | Lies in wait with tank destroyers that move on after firing, guarded by riflemen |
| `scripted:steady` | Takes the hill and holds it, with anti-tank squads beside it |
| `scripted:raider` | Rocket squads lie in wait, a car goes round, and tanks strike what they find |
| `scripted:combined` | Tanks and squads of infantry together |

Local models and Claude can command too, with the specs in the table above.
They build and order infantry too.

Trenches, bunkers, sandbags, wire and tank obstacles lie on the field unless `--no-works` is given. `--planes` adds planes
and anti-aircraft guns. `--field coast` puts the sea along one side, with gunboats and torpedo boats, and there
`scripted:marine` lands men from landing craft. `python -m frontlines battle --help` lists every option.

`--companies 2`, `3` or `4` makes a larger battle: each side has that many companies, each as strong as a whole side otherwise and led by
a scripted commander of its own, as in `--companies 3 --a scripted:hunter+steady+raider --b scripted:combined`.
An AI commander, as in `--companies 3 --a ollama:gemma4:e4b --b scripted:combined+steady+raider`, leads its whole side: it picks who commands each company
and tells the companies what to attack, hold or wait for.

## Documents

| File | What it holds |
|---|---|
| [docs/status.md](docs/status.md) | What works, what is being built, what is next, known flaws |
| [Project Brainstormings.md](Project%20Brainstormings.md) | The design: decisions, each phase's rules and the build order |
| [docs/findings.md](docs/findings.md) | What the war game's playtests showed, and what was decided on them |
| [docs/contracts.md](docs/contracts.md) | The war: file formats, the rules of turn resolution, and the Python interfaces |
| [docs/battle-plan.md](docs/battle-plan.md) and the other `docs/battle-*-plan.md` | Battle mode: plans and findings |
| [docs/battle-contracts.md](docs/battle-contracts.md) | Battle mode: file formats, rules and interfaces |
| [infantry](docs/battle-infantry-contracts.md), [field works](docs/battle-works-contracts.md), [planes](docs/battle-air-contracts.md), [coast and boats](docs/battle-sea-contracts.md) | The rules of each, continuing those of battle mode |
| [docs/battle-factions.md](docs/battle-factions.md) | Battle mode: what each faction has |
| [docs/decisions.md](docs/decisions.md) | Battle mode: choices made on the way, and why |
| [docs/coordinator.md](docs/coordinator.md) | How the work is tested, landed and delegated |
| [CLAUDE.md](CLAUDE.md) | Standing instructions for Claude sessions working in this repository |

## Layout

| Folder | What it holds |
|---|---|
| `frontlines/` | The engines of both games, the leaders and commanders, the command line and the viewer's local server |
| `viewer/` | The browser viewer (plain JavaScript modules, no build step; battles use a bundled three.js) |
| `tests/` | The test suite and a hand-written sample run |
| `docs/` | Contracts, coordination notes and phase plans |
| `runs/` | Games you have played, one folder each (not tracked by git) |
