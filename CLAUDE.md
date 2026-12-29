# Frontlines

Two turn-based games led by AI: a war between two nations, and battle mode, one
battlefield in 3D. A deterministic Python engine writes files, a browser viewer
replays them. It is a personal sandbox: something that runs and is fun to watch
matters more than polish.

## Where to look

Start with `docs/status.md`: what works, what is next, known flaws. Then only what the task needs:

| Question | File |
|---|---|
| How work is run: tests, landing a branch, side sessions, which model for what | `docs/coordinator.md` |
| Choices already made, and why | `docs/decisions.md` |
| Rules, file formats, interfaces of the war | `docs/contracts.md` |
| The same for battle mode | `docs/battle-contracts.md`; infantry, field works, planes, boats and larger battles in `docs/battle-{infantry,works,air,sea,large}-contracts.md` |
| Factions; how vehicles are drawn and checked | `docs/battle-factions.md`; `docs/battle-models.md` |
| Design of the war, and what its playtests showed | `Project Brainstormings.md`, `docs/findings.md` |
| How a finished stage was built and measured | its `docs/*-plan.md` |

**Do not read a contracts file whole** (`docs/contracts.md` alone is over 100,000 tokens). Every
source file says at its top what it is for and which section it follows: read that section.

## Commands

PowerShell, from the project root. Always use the project's interpreter, in `FRONTLINES_PY`; plain
`python` lacks pytest. If the variable is empty it is
`C:\Users\pigpe\.venvs\frontlines\Scripts\python.exe`. In Git Bash: `"$FRONTLINES_PY"`.

```powershell
& $env:FRONTLINES_PY -m pytest -q -n 12 --dist worksteal   # the whole suite, 3 to 4 minutes
& $env:FRONTLINES_PY -m pytest -q tests/test_combat.py     # one file, while working
& $env:FRONTLINES_PY tools/battle/fixed.py                 # 138 battles against their record, 2 minutes

& $env:FRONTLINES_PY -m frontlines run --seed 42 --a scripted:aggressor --b scripted:balanced --turns 15
& $env:FRONTLINES_PY -m frontlines battle --seed 42 --a scripted:hunter --b scripted:ambusher
& $env:FRONTLINES_PY -m frontlines view                    # http://127.0.0.1:8765; --port N if that is taken
& $env:FRONTLINES_PY -m frontlines battle --help           # every option; the same for run, resume, mapgen, view

& $env:FRONTLINES_PY tools/landing.py BRANCH               # before a merge: conflicts, and which checks it needs
```

- Leaders and commanders: `scripted:NAME`, `ollama:MODEL`, `claude-code:MODEL`, `claude:MODEL`.
- Pictures and checks of drawn vehicles, `tools/battle/models/look.py` and `check.py`: `docs/battle-models.md`, section 1.
- `.claude/settings.json` approves the test, `run`, `battle`, `view`, `mapgen`, `fixed.py` and `landing.py` commands
  only in exactly this form, one per call, with no `cd` in front.
- Runs go to `runs/`, which git ignores; for a throwaway run pass `--runs-dir` outside the project.

## Layout

| Folder | What it holds |
|---|---|
| `frontlines/` | the war: `engine/` resolves turns, `leaders/` decide, `briefing.py` is what they are told; `cli.py`, `server.py`, `storage.py` serve both games |
| `frontlines/battle/` | battle mode: `sim.py` plays it, `commanders.py` and `ai.py` lead, `briefing.py` is what a model is told |
| `frontlines/data/` | every number: `catalog.json` (war), `battle.json` (battle), `prices.json` (Claude) |
| `viewer/`, `viewer/battle/` | the 2D and 3D viewers: plain ES modules, no build step; `vehicles.js` lists what is only drawn |
| `tests/` | the pytest suite; `battle_*_check.mjs` run under Node, from pytest |
| `tools/` | playtest and measuring tools for each part; `battle/` and `models/` are the current ones |

## Rules of the code

- **Contracts and code agree.** A change to a format, rule or pinned interface changes its contract in the
  same commit. Signatures pinned there are not renamed or dropped.
- **Standard library only.** Exceptions: `anthropic`, in `frontlines/leaders/claude.py` alone and imported
  lazily, and three.js and the themes' fonts in `viewer/vendor/`. The viewer loads nothing from the internet.
- **Deterministic.** Randomness only from `model.rng_for(seed, turn, stream)`; no clock, no unsorted dict or set
  order that can change an outcome. The same state and orders give byte-identical files. Battle mode is
  stricter still (`docs/battle-contracts.md`, section 1).
- **JSON is written with `storage.atomic_write_json`**: the viewer reads runs while they are played.
- **A leader sees only its `Briefing`**, a commander only its `View`. `build_briefing` is the one place a leader's view
  is filtered, and `static_text()` stays byte-identical through a run so that providers can cache it.
- **A leader never raises for a model-side problem**; it returns a missed deadline with a reason.
- **Tuning numbers are data**, not code.
- **Scripted leaders and commanders keep working**, so that everything can be tested for free.
- **The viewer depends only on the run files**, ignores event types it does not know, and never uses
  `innerHTML`: names and messages are written by models.
- Some tests pin scripted outcomes for a seed. After a change of rules that is meant, give them new
  seeds or values.

## What needs the owner

**Decide design and balance questions yourself**: take the option you would recommend, note it in
`docs/decisions.md` if it is one the owner might want changed, and carry on. Ask only before:

- **deleting** branches, worktrees, test runs or anything git cannot bring back;
- **spending money**: any `claude:` leader costs real money. `claude-code:` uses up the owner's Claude plan, so
  tests play local models only; for a battle to watch, Haiku or Sonnet, a few short ones at a time, never Opus;
- **lifting a hold** (`docs/status.md`, "On hold").

Scripted leaders and local models are free, except `qwen3.8:27b` and `qwen4:35b-a3b`, which are not to be used. If a
safety check blocks a command, do not work around it: show the owner the exact line for `.claude/settings.json` and wait.
Never ask for an API key to be pasted.

## Git

- **Commit finished work on `main` without asking**, once the whole suite passes (docs alone need no tests), then
  `git push origin main`. Never force-push or push another ref.
- Other sessions may be working in this checkout: stage by explicit path, and leave files alone that are not yours. A
  failing test may be theirs; look at `git status` first.
- A subagent that writes code gets `isolation: "worktree"`, commits on its own branch and never pushes. The session that sent it
  reads the diff and lands it.
- GitHub runs the suite on Windows and Linux after a push that touches more than `.md` files (`gh run list --limit 3`). A red run gets fixed.
- The repository is public: no secrets, no API key, not the owner's email address. Leave the no-reply address in the git config.
