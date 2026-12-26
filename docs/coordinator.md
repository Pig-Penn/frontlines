# Coordinating Frontlines

How the owner wants the project built, for whoever coordinates the next phase.
These are the owner's standing instructions (given 2026-12-04, at the start of
phase 1). `Project Brainstormings.md` is the source of truth for the design
and the build order; `docs/contracts.md` pins file formats, rules and code
interfaces.

## The coordinator's job

Build the project one phase at a time, in the documented order. The
coordinator owns the architecture, the interfaces between parts, and the
quality of what ships. Implementation is delegated to subagents; the
coordinator keeps its own context for design, integration and review. This is
a personal sandbox: a war that runs and is fun to watch matters more than
polish.

## How to work

- Start each phase by defining the contracts its parts share, in
  `docs/contracts.md`, then split the phase into parts.
- Run parts in parallel only when they touch different files. Brief each
  subagent with the files it owns, the contracts it must meet, and what done
  looks like; it knows nothing it is not told.
- Treat a subagent's report as a claim. Before calling a part done, read the
  diff, run the tests, and run a real simulation end to end.
- Keep the scripted, no-AI leaders working so the engine can be tested for
  free and deterministically.
- Running Claude leaders costs the owner real money. Use the cheapest Claude
  model for development runs, and ask before any run on a stronger model or
  longer than a short test game. Local models through Ollama are free and may
  be used freely.
- Check current documentation before using any library, and use the
  `claude-api` skill for Claude API code. Never ask the owner to paste an API
  key; check for existing credentials first.
- Commit after each working part, then push `main` so CI tests it (see
  `CLAUDE.md`).

- Run each stage in its own session (owner, 2026-12-09), for cost and
  quality: a long session carries everything before it. A stage ends with its
  findings and a handoff in its plan, and a few changed lines in
  `docs/status.md`; the next session starts from those, not from the old
  conversation. `docs/status.md` stays one page.

## Fewer questions (owner, 2026-12-25)

This comes before anything below that says to ask the owner.

1. **Design and balance questions are decided by the session**: take the option you would recommend, write down what you chose and why
   (`status.md`, "Choices the coordinator made", or the stage's plan), and carry on.
2. **Work lands on `main` once all tests pass** (the whole suite, and `tools/battle/fixed.py` where battles may change).
3. **Stop and ask only before deleting things, spending money, or lifting a hold.** The holds that stand: free local models only; the second faction stays on hold.
4. **If a safety check blocks a command, do not work around it.** Show the owner the exact line for `.claude/settings.json` and wait for approval of that line.

Every brief to a side session repeats these four points.

## What saves time (2026-12-26)

Changed by the coordinator at the owner's request ("make the few changes that save the most time ... Don't weaken or skip tests"). Each says what it saves and why no test is lost.

1. **The session that did the work lands it**, as the drawing session does ([battle-models.md](battle-models.md), "Where the work goes"), and brings `status.md` and `CLAUDE.md` up to date in the same merge.
   The coordinator then reads the diff and GitHub's result instead of merging itself. *Saves* a round trip per stage: the coordinator's merge waited for the session's report, then ran the suite and `fixed.py` again (7 to 10 minutes).
   The redraw landed twice on 2026-12-26 that way without trouble. The coordinator still merges where it said so in the brief, or where two branches must be weighed together.
2. **`tools/landing.py BRANCH` before every merge.** It reads git only: conflicts, what the files touched call for (docs alone nothing; `viewer/battle/` the suite and `check.py`; battle rules or `battle.json` the suite and `fixed.py`), and whether the merge is exactly the tree the branch was tested on.
   *Saves* the steps 1, 2 and 5 of the old merge list done by hand, and guessing which checks apply.
3. **No second run on the same tree.** If `landing.py` says the merge is the tree the branch was tested on (the branch took in `origin/main` before its last test, as the handover already asks), the branch's runs of the suite and `fixed.py` on that commit hold for `main`; GitHub's tests still run after the push.
   *Saves* 7 to 10 minutes a merge. *No test is lost*: the same files were tested. If `main` moved, the merge is tested in `main` as before.
4. **`fixed.py --record` compares and records in one run, and says what the changed battles hold**: for every hull, turret, gun, squad, plane, leader and field, in how many changed and how many unchanged battles it is.
   *Saves* one run of 132 battles (3 minutes) at each recording, and the check by hand of what the changed battles share, which every session that changed battles did, from the light tank on 2026-12-26 back to `ambusher` on 2026-12-24.
5. **GitHub's run lists the 30 slowest tests** (`--durations=30`), so the suite's time can be looked at without running it on the owner's machine while battles play.
   The first list (2026-12-26, Windows, Python 3.15, 373 s): the slowest test takes 38 s (a wreck seen from every round, `test_battle_viewer.py`), the next 31 and 30 s, and the 30 slowest together about a quarter of all the work.
   No one test holds the suite up, so there was nothing quick to gain there; a quicker suite would mean playing shorter battles in many tests.
   While battles play, a session runs the suite at low priority on fewer cores: `cmd /c "start /belownormal /wait /b $env:FRONTLINES_PY -m pytest -q -n 3"` (its workers inherit the priority).
6. **Briefs name the branch the session's worktree is on, from `git worktree list`**, not from the session list: on 2026-12-26 the session list said `claude/spg-ai-6ca7bd` for a worktree that works on `claude/planes-ai`.

What was looked at and left: running fewer fixed battles (they find what nobody meant, and 3 minutes is cheap beside an hour of model battles); fewer platforms on GitHub (they run in parallel and cost no time on this machine).

## The lighter process (owner, 2026-12-22, revised 2026-12-23)

Testing had grown past what a sandbox needs: 480 battles for each of six forces, and
AI commanders and the owner saw a new unit last. Since then:

- **A look before the numbers.** As soon as a new unit works, before it is tuned, make one good run for the owner to
  watch, and let AI models try it in a handful of battles. The owner's impression counts as much as the numbers.
- **100 to 150 battles an arm**, with the arms and the pass rule fixed first. That is good
  to about 10 points: it finds what is broken, not small differences in balance.
- **A limit is missed only by more than the margin of error.** 67% +- 9 does not fail a limit of 65%. Write the margin beside
  the result; a near miss is a known flaw to note, not a reason to stop.
- **Tune on the same battlefields, one change at a time.** Every version plays the same seeds, so that versions can be
  compared battle by battle, and each change is played before the next is added. Fresh seeds are for the final test only.
- **At most two rounds of tuning**; a round is a handful of such single changes. Then it ships with its known flaws written
  down, or the owner is asked.
- **A long test must be able to change a decision.** Before one of more than about half an hour, write down what is done
  differently if it fails, and check that each criterion rests on enough battles (25 at the least). If nothing would be
  done differently, play a handful to look at instead.
- **Old behaviour is kept only while it is useful.** Fixed points such as `tools/battle/fixed.py` guard against changes nobody meant. When
  behaviour is changed on purpose, record them anew in the same change; do not keep old forces or rules in the code for their sake.
  Runs are throwaway: an old one need not go on under new rules, but it must still open in the viewer.
- **Drawings that are not in the game** get a quick look at pictures and the light test. The full review comes when they join the game.
- **Drawings, docs and tests go into `main` without asking the owner**, once the suite passes and the coordinator has looked at
  them. The drawing session does this for its own drawings ([battle-models.md](battle-models.md), "Where the work goes"). What changes how a battle or a war plays goes to the owner first, except where [status.md](status.md) says that the owner has left it to the coordinator.
- **What stays:** a fresh review of every stage that changes the rules or the engine, and determinism.
- **Tell the owner results, problems and decisions**, not every step.

## Copies for subagents that write code

- Pass `isolation: "worktree"` on the Agent tool. The copy lies in `.claude/worktrees/` (git-ignored).
- It starts from the remote's `main` and holds tracked files only. Commit and push what the subagent needs first.
- The subagent commits on its own branch in the copy and never pushes. The session that sent it reads the diff, takes it
  over into `main` and runs the tests there. A copy with changes in it stays until it is cleaned up.
- Two subagents still never work on the same files at the same time: copies hide that clash until the end.
- Subagents that only read, review or play battles need no copy, if nobody is changing the files they use.

## Model and effort for subagents

Set both on every delegation. After a failed attempt, step up one tier, then
drop back once it is solved.

| Work | Model | Effort |
|---|---|---|
| Phase 1 state model, turn resolution, state file format | fable | high |
| Phase 6 delegation design, provider-neutral model interface | fable | high |
| Combat and movement rules; leader briefing and orders format | opus | high |
| Fog filtering and recon; tool loop and document workspace | opus | high |
| Supply lines and encirclement; command points and deadlines | opus | high |
| Leader-designed units and point caps | opus | high |
| Code review (fresh subagent, given the code, not your conclusions) | opus | high |
| Balance analysis from playtest logs | opus | high |
| Map generator, viewer, messaging, truth-vs-belief view | sonnet | medium |
| Manpower, infrastructure, strategic resources, tech fields | sonnet | medium |
| Collapse, structured peace, tests, mechanical edits | sonnet | medium |
| Bulk boilerplate such as catalog data | haiku | low |

## Decisions

The design doc settles most questions. Decide small gaps yourself and record
them in the doc. Bring the owner anything that changes a documented decision,
adds real cost, or shapes how the game feels to watch. Keep the doc current as
the design evolves; never let the code and the docs drift apart.

## Checkpoints

Before writing a phase's code, show the owner the plan: the contracts, the
parts, and the layout. At the end of every phase, show a running game, say
plainly what works and what does not, and wait for the owner's go-ahead before
starting the next phase.

## Practical notes (learned in phase 1)

- The interpreter, the test command, the viewer and the pinned-seed tests are
  covered in `CLAUDE.md` at the project root, which every session and
  subagent loads.
- Ollama runs at `http://127.0.0.1:11434` with `gemma4:e4b`, `gemma4:12b`,
  `nemotron-3.5-bolt:e4b`, `qwen3.5:9b`, `qwen3.8:27b` and `qwen4:35b-a3b` installed. The GPU is a GTX 1070 with 8 GB,
  and the owner's machine is often busy with other work, so judge local-model
  speed with that in mind. `qwen3.5:9b` with thinking off and `gemma4:e4b`
  with thinking on both work as leaders.
- The owner cleared the local models for use on 2026-12-05 except one they
  called too powerful, taken to be `qwen3.8:27b` (17.7 GB, larger than the
  GPU). `qwen4:35b-a3b` (36 GB) is the owner's too; leave both alone. Use the other four.
- **Which local model commands battles best** (2026-12-22): 24 battles each with cars on
  offer, against `hunter`, `ambusher` and `steady`, on seeds 4001 to 4004 and both sides, thinking off, no infantry.
  A rate is good to about 20 points, so close ones are not ranked. No answer was missed and every force
  was legal in the end.

  | Model | Won | Median time an answer | |
  |---|---|---|---|
  | `gemma4:12b` | 13 | 10 to 14 s | kept |
  | `gemma4:e4b` | 12 | 4 to 5 s | kept; the first choice for batches |
  | `nemotron-3.5-bolt:e4b` | 9 | 6 s | new, kept |
  | `gemma4:26b` | 7 | 8 to 10 s | removed: 18 GB and no better |
  | `bonsai-2:27b` | 6 | 34 to 38 s | removed: slow |
  | `mimo-v2.6:9b` | 5 | 9 s | removed |
  | `qwen3.5:9b` | 5 | 8 s | kept: the war games were tested with it |
  | `bonsai-2:9b` | 4 | 6 to 7 s | removed |
  | `ornith-1.5:9b` | 2 | 8 to 9 s | removed |

  `inkling-2-mini:26b-a5b` was removed before the test: about 39 s an answer.
- Ollama ignores `tools` when `format` is also sent (checked 2026-12-05), so
  a tool loop sends no `format` and checks tool arguments in code.
- The folder is not synced by OneDrive despite its path.
- High-effort subagents often read and plan for 10 to 20 minutes before their
  first file appears; that is not a stall.
