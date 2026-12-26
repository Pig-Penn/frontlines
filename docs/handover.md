# Handover to the next coordinator of battle mode

Written 2026-12-25 by the coordinator who ends here, at the owner's request. What is in the game, its numbers and its known flaws are in [status.md](status.md) and are not
repeated. This page says what is open, in which order to take it, what limits hold, and what running the side sessions taught. Once you have taken over, move what lasts into
[coordinator.md](coordinator.md) and delete this page.

Read in this order: [status.md](status.md), this page, [coordinator.md](coordinator.md), then the plan of the stage you start.

## What is in `main`

Everything. No branch holds work that `main` lacks, and no session is working. New since 2026-12-24, each a merge of its own (`git log --merges`), so that any one can be undone:

| What | How it is played | Details |
|---|---|---|
| Field works | on every new battlefield, unless `--no-works` | [battle-fields-plan.md](battle-fields-plan.md), section 6 |
| Planes and anti-aircraft guns | `--planes` | section 7 |
| Coast, gunboats, torpedo boats | `--field coast` | section 8 |
| Landing craft, `scripted:marine` | `--field coast` | section 9 |
| AI commanders know field works | always | section 10 |
| `ambusher`, `steady` and `raider` use field works on purpose | always | [battle-commanders-plan.md](battle-commanders-plan.md), section 8 |
| AI commanders can buy planes and anti-aircraft guns | `--planes` | [battle-fields-plan.md](battle-fields-plan.md), section 11 |

The last two went in although each missed a condition of its own test; `status.md`, "Choices the coordinator made", says why.

## What is open, in the order I would take it

The first two touch different files and can run side by side, each in a session of its own.

1. **Redraw the first faction's light tank, scout car and armoured car** (asked for by the owner, still to do). They were drawn better on 2026-12-24 (`e001b45`), but with their old outlines and hit boxes; the owner still lists them.
   - Ask the owner first what they like in the present drawings and whether the outline may change. When the trucks were redrawn, the old silhouettes won over three new ones.
   - The rules, the owner's taste and the way into `main` are in [battle-models.md](battle-models.md). The light tank is in `viewer/battle/tanks.js`, the cars in `machines.js`. Pictures of all three:
     `look.py OUT_DIR light-small-37 scout_car-open-20-runflat armoured_car-small-37-tyres`.
   - These three are in the game. While hull and turret stay inside their hit boxes only the viewer changes. New sizes mean `frontlines/data/battle.json`, fixed battles recorded anew, and a look at the balance.
   - The session that drew vehicles is archived, so this needs a new one. The owner likes to judge trials drawn side by side.
2. **Find out whether longer texts alone make AI commanders worse.** With the texts on planes the local models won 7.5 battles of 48 instead of 17, and did worse even where they bought nothing new. Play one arm with the long texts and no new units
   ([battle-fields-plan.md](battle-fields-plan.md), section 11.1). If the length does the harm, shorten what they read before anything is added, and look at the texts on field works again too. If it does not, the advice on planes is at fault.
3. **Boats for AI commanders**, only after 2, and planes as the default only once models are not worse off with them.
4. **Two faults in the viewer**, small: one side's view can show a wreck that this side has not learned of yet, and in one battle with planes a shell flies elsewhere (`raider` against `hunter`, seed 3).
   How to see both is in `works-commanders/README.md` in the shared notes.
5. **How squads take up shelter** (engine; section 10, known flaws): the same order again does nothing, a squad steps out and in again, and squads with rockets look only 25 m around. AI commanders suffer most from it. Changes fixed battles.
6. **Scripted commanders**: `hunter` is still the weakest (37%) and needs something other than works; nobody guards the beach against `marine`; nobody brings an assault gun or a scout plane.
7. **Larger battles**, which the owner wants later. Nothing is planned yet; the plan comes first, and engine time is the first question.

On hold until the owner says otherwise: the second faction, the infantry tank in the game, the 3D view of the war map, and Claude through an API key.

## Limits that hold

The owner's own words decide; these are the ones in force on 2026-12-25.

- **The coordinator picks the next steps**, takes the option it would recommend, notes the choice in `status.md` and goes on without waiting for an answer (2026-12-24).
  Since 2026-12-25 this holds for every design and balance question, drawings included; ask only before deleting, spending money or lifting a hold
  ([coordinator.md](coordinator.md), "Fewer questions").
- **Changes to how battles play may go into `main`** once the whole suite and the fixed battles pass. If fixed battles change on purpose, `status.md` says why. Each merge stays separate.
- **Tests use free local models only**, and of these not `qwen3.8:27b` or `qwen4:35b-a3b`. No Claude commanders for tests, no Opus commanders at all.
- **The second faction is on hold**; the owner works on it. **The infantry tank stays a drawing.**
- **Sessions may be created and deleted; branches, worktrees and test runs are kept.**
- `.claude/agents/` is untracked on purpose: never commit it.
- The rest is in `CLAUDE.md`: stage by explicit path, `git push origin main` and nothing else, no secrets, no email address.

## How a branch gets into `main`

It worked the same way every time, and takes about ten minutes.

1. `git fetch`, `git status -sb`. Only `.claude/agents/` may be untracked.
2. Read the branch's results in its plan, then its diff. Try the merge without touching anything: `git merge-tree --write-tree --name-only main BRANCH`.
3. `git merge --no-ff --no-commit BRANCH`. Conflicts were nearly always two additions at the same place: keep both.
4. Bring `status.md` and `CLAUDE.md` (commands, layout) up to date in the same merge. Sessions report the lines; they do not edit these files.
5. The whole suite, then `tools/battle/fixed.py`. If `fixed.json` differs from the one in `main`, list which battles changed and check that each has a reason.
6. What can be seen: play one battle and open it in the viewer yourself, or look at the pictures. Then commit, push, and see that GitHub's tests pass.
7. Tell the owner in a few plain lines, with a picture or a battle to watch.

## What running the side sessions taught

- **One stage, one session, one worktree.** A session that already knows the subject does the next stage of it better than a new one: the field works session did planes, boats and landings after it.
- **Give out names in the brief**: the branch, the number of the section in the plan, the names of new test files. Two sessions took section 7, and two wrote `tests/test_battle_sea.py`.
- **Two sessions never own the same file.** Where a drawing and its rules meet, one draws a module with a fixed interface and the other calls it (`water.js` and `fleet.js`).
- **Let a branch take in `origin/main` before its last test**, or its numbers are not those of what gets merged.
- **Fix the comparison and its pass rule before the first battle.** It stopped both `combined` at 73% and the first wording for field works from going in as they were.
- **Ask for the report you need**: commit, numbers with margins, suite and fixed battles, what is weak, choices made, lines for `status.md` and `CLAUDE.md`, a battle worth watching.
- **"Finished a turn" does not mean done.** Sessions end their turn while battles play in the background and go on by themselves. Look at the branch and the data before you decide anything, and leave them alone meanwhile.
- **A report is a claim.** Read the diff and run the tests in `main` yourself.
- **A session that was blocked needs the owner's own yes, in its own chat.** A yes passed on by another session is rightly refused, and cost hours here. Tell the owner at once which session waits and what to answer.
  Do not run the blocked step yourself or have another session do it.
- **A new session can only be started in a turn that the owner began.** On other turns the app refuses; give the work to a session that exists (`SendMessage` with its `local_…` id).
- The machine is shared: battles of local models, the suite and `fixed.py` slow each other. 24 battles of local models take an hour or more; the suite takes 3 to 6 minutes. No answers were lost to it.
- **What single tests of commanders hide**: a commander changed alone looked good (`combined` +14 points, `steady` +11) and lost that once all five had changed. Test the whole set early, and compare battle by battle on the same seeds: seeds alone move a win rate by 10 points.
- **With local models 24 battles an arm show only large differences.** Try a wording on builds alone first (minutes instead of an hour), play from a frozen copy of the code, and expect models to copy the example forces nearly word for word.

## Where things lie

- **Sessions still there, finished and idle**: "AI commanders and guns without a turret" (knows points 2 and 3) and "Scripted commanders with guns without a turret" (knows points 4 and 6). Either can be asked to go on, or be archived.
- **Archived, all their work in `main`**: Field works: rules; Drawings: field works, planes and boats; Tank destroyer and assault gun on screen; Battle mode: drawing vehicles (2); Guns without a turret: rules and numbers. Their branches and worktrees stay.
- **Runs, raw numbers, scripts and pictures** are outside the repository, in the notes the sessions shared:
  `C:\Users\pigpe\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\side-session-notes\local_46ee8ef1-1dfa-46a4-bca8-346050363ab5\`,
  with a folder for each. `works-commanders/README.md` and `spg-ai/HANDOVER-ai-commanders.md` are hand-over notes of their own, with scripts, seeds and traps. The folders: `works`, `works-commanders`, `planes`, `boats` (`watch` holds battles worth seeing), `fields-drawings`, `spg-ai` (AI commanders), `spg-commanders`, `casemates`.
