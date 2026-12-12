# Frontlines

[![tests](https://github.com/Pig-Penn/frontlines/actions/workflows/tests.yml/badge.svg)](https://github.com/Pig-Penn/frontlines/actions/workflows/tests.yml)

A turn-based war simulation where every strategic decision is made by an AI
leader running each nation. A deterministic engine resolves the turns, and a
browser viewer replays the war from the files the engine writes.

It is built one phase at a time. The current phase and what works today are
in the Status section of [Project Brainstormings.md](Project%20Brainstormings.md).

## Running it

Requires Python 3.11 or later. The engine uses only the standard library, so
a plain `python` can play scripted and local-model games. The tests need
`pytest`, and Claude leaders need the `anthropic` SDK:

```powershell
python -m pip install pytest anthropic
```

Run everything from the repository root. Play a game between two scripted
leaders (free, a few seconds):

```powershell
python -m frontlines run --seed 42 --a scripted:aggressor --b scripted:balanced --turns 15
```

Watch it, and any other run, at <http://127.0.0.1:8765>:

```powershell
python -m frontlines view
```

Run the tests:

```powershell
python -m pytest -q
```

## Who can lead a nation

| Leader | Spec | Cost |
|---|---|---|
| Scripted: `aggressor`, `balanced`, `turtle` | `scripted:balanced` | free |
| A local model through [Ollama](https://ollama.com) | `ollama:qwen3.5:9b`, or `ollama:gemma4:e4b@on` to turn thinking on | free |
| A Claude model | `claude:claude-haiku-5-5`, or `claude:claude-haiku-5-5@high` to set effort | billed per token; cap a run with `--max-cost` |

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

## Documents

| File | What it holds |
|---|---|
| [Project Brainstormings.md](Project%20Brainstormings.md) | The design: decisions, each phase's rules, findings from playtests, status and build order |
| [docs/contracts.md](docs/contracts.md) | File formats, the rules of turn resolution, and the Python interfaces |
| [docs/coordinator.md](docs/coordinator.md) | How the build is coordinated and delegated |
| [CLAUDE.md](CLAUDE.md) | Standing instructions for Claude sessions working in this repository |

## Layout

| Folder | What it holds |
|---|---|
| `frontlines/` | The engine, the leaders, the command line and the viewer's local server |
| `viewer/` | The browser viewer (plain JavaScript modules, no build step) |
| `tests/` | The test suite and a hand-written sample run |
| `docs/` | Contracts, coordination notes and phase plans |
| `runs/` | Games you have played, one folder each (not tracked by git) |
