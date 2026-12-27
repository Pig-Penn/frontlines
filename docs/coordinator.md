# How work is run

For whoever plans, delegates or lands work. What needs the owner, and the rules of git, are in [CLAUDE.md](../CLAUDE.md), which every session and
subagent loads: a brief need not repeat them. Rewritten 2026-12-27 from three layers of rules that contradicted each other; the old text is in git.

## A stage

1. **One stage, one session** (the owner, 2026-12-09): a long session carries everything before it. It starts from [status.md](status.md) and the stage's plan, not from an old conversation.
2. **Contracts first**: write the formats and interfaces its parts share, then split it. A small change needs no plan.
3. **Build it, and look at it early.** As soon as something new works, before it is tuned, make one run worth watching and let local models try it in a handful of battles. The owner's impression counts as much as numbers.
4. **A fresh review** of every stage that changes rules or the engine: a new subagent, given the code and not your conclusions.
5. **Land it** (below), write what was measured into the stage's plan, and change a few lines in `status.md`.
6. **Tell the owner** results, problems and what was decided, in a few plain lines, with a picture or a battle to watch. No report of every step.

## Tests, no more than a sandbox needs

- **While working**, the tests of what you change. **Before a commit that touches code**, the whole suite once. Docs alone need none.
- **`tools/battle/fixed.py`** when battles may change: it finds changes nobody meant. If the change is meant, `--record tools/battle/fixed.json` compares and records in one run and says what the
  changed battles hold; say in the commit why they changed. Old behaviour is not kept in the code for its sake. Old runs need not go on under new rules, but must open in the viewer.
- **A measured comparison** has its arms and its pass rule fixed before the first battle, and plays the same seeds in every arm: seeds alone move a win rate by 10 points.
  - 100 to 150 battles an arm between scripted commanders are good to about 10 points. With local models plan 48: twice 24 gave opposite answers. Try a wording on builds alone first; that takes minutes.
  - Change one thing at a time; at most two rounds of tuning. Then it ships with its flaws written down. Fresh seeds are for the final test only.
  - A limit is missed only by more than the margin of error. Write the margin beside the result.
  - Test all commanders together early: one changed alone looked good (+14 points) and lost that once all five had changed.
- **A test of more than half an hour must be able to change a decision.** Write down what is done differently if it fails. If nothing is, play a handful to look at.
- **Drawings that are not in the game** get a look at the pictures and `check.py`; the full review comes when they join it.

The suite was timed on 2026-12-27 on this machine (6 cores, 12 threads): back to back, 304 s with `-n 6` and 254 s with
`-n 12 --dist worksteal`; other work on the machine moves either by a minute. Splitting it into war and battle was looked at and left: the battle half alone takes 218 of 250 s. While battles play, run it at low priority on fewer cores:

```powershell
cmd /c "start /belownormal /wait /b $env:FRONTLINES_PY -m pytest -q -n 3"
```

## Landing a branch on `main`

The session that did the work lands it, unless its brief says otherwise. One merge for one change, so that each can be undone.

1. Take `origin/main` into the branch before its last test run.
2. In the main checkout: `git fetch`, then `& $env:FRONTLINES_PY tools/landing.py BRANCH`. It names conflicts and the checks its files need. If it says that the merge is the tree the branch was tested on, those results hold and nothing is run again.
3. `git merge --no-ff --no-commit BRANCH`; bring `status.md` up to date in the same merge; run the checks it named; look at what can be seen; commit and push.
4. See that GitHub's run is green.

Whoever delegated the work reads the diff: a report is a claim.

## Delegating

- Do a handful of tool calls yourself. Delegate what is large, independent, or needs fresh eyes.
- A subagent knows only its brief: the goal, the files it owns, the section of the contract, what done looks like, and what to report (commit, numbers with margins, what is weak).
- **Two writers never own the same file**, not even in separate copies. Give out names in the brief: the branch (from `git worktree list`, the session list can be wrong), the section of the plan, new test files.
- `isolation: "worktree"` gives a copy in `.claude/worktrees/`. It starts from the remote's `main` with tracked files only, so push first what it needs.
- A side session that ended its turn may still have battles playing. Look at its branch before deciding that it is done.
- A session blocked by a permission needs the owner's yes in its own chat. Say at once which one waits, and for what.

Set model and effort on each delegation. After a failed attempt go up one tier, then back.

| Work | Model | Effort |
|---|---|---|
| Architecture, shared formats, a new kind of interface | fable | high |
| Rules and engine, what leaders are told, code review, analysis of playtests | opus | high |
| Viewer, drawings, tools, tests, docs, mechanical edits | sonnet | medium |
| Bulk data | haiku | low |

## This machine

- Ollama at `http://127.0.0.1:11434`, on a GTX 1070 with 8 GB. Battles of local models, the suite and `fixed.py` slow each other; 24 model battles take an hour or more.
- Local models to use: `gemma4:e4b` (4 to 5 s an answer; the first choice for batches), `gemma4:12b` (10 to 14 s), `nemotron-3.5-bolt:e4b` (6 s), `qwen3.5:9b` (8 s; the war games were tested with it).
  In 24 battles each on 2026-12-22 they won 12, 13, 9 and 5, good to about 20 points. Not to be used: `qwen3.8:27b` and `qwen4:35b-a3b`, which are the owner's.
  Tried and removed as slow or no better: `gemma4:26b`, `bonsai-2:27b`, `bonsai-2:9b`, `mimo-v2.6:9b`, `ornith-1.5:9b`, `inkling-2-mini:26b-a5b`.
- Ollama ignores `tools` when `format` is sent too, so a tool loop sends no `format` and checks arguments in code.
- OneDrive does not sync this folder, despite its path.
- Runs, raw numbers, scripts and pictures of past stages are in `C:\Users\pigpe\frontlines-notes\`, a folder for each. `works-commanders/README.md` and `spg-ai/HANDOVER-ai-commanders.md` there explain
  their scripts, seeds and traps. The seven `play_*.sh` in `spg-ai/scripts` still name an old folder, `side-session-notes`: change that path before running one.
