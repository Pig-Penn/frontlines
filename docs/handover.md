# Handover to the next coordinator of battle mode

Written 2026-12-25 by the coordinator who ends here, at the owner's request. What is in the game, its numbers and its known flaws are in [status.md](status.md) and are not
repeated. This page says what is open, in which order to take it, what limits hold, and what running the side sessions taught. Once you have taken over, move what lasts into
[coordinator.md](coordinator.md) and delete this page.

Read in this order: [status.md](status.md), this page, [coordinator.md](coordinator.md), then the plan of the stage you start.

## What is in `main`

New since 2026-12-24, each a merge of its own (`git log --merges`), so that any one can be undone:

| What | How it is played | Details |
|---|---|---|
| Field works | on every new battlefield, unless `--no-works` | [battle-fields-plan.md](battle-fields-plan.md), section 6 |
| Planes and anti-aircraft guns | `--planes` | section 7 |
| Coast, gunboats, torpedo boats | `--field coast` | section 8 |
| Landing craft, `scripted:marine` | `--field coast` | section 9 |
| AI commanders know field works | always | section 10 |
| `ambusher`, `steady` and `raider` use field works on purpose | always | [battle-commanders-plan.md](battle-commanders-plan.md), section 8 |
| AI commanders can buy planes and anti-aircraft guns | `--planes` | [battle-fields-plan.md](battle-fields-plan.md), section 11 |
| AI commanders can buy gunboats and torpedo boats | `--field coast` | [battle-fields-plan.md](battle-fields-plan.md), section 12 |
| The light tank, scout car and armoured car redrawn, with their outlines | always | [battle-models.md](battle-models.md), sections 3 and 7 |

The use of field works on purpose and planes for AI commanders went in although each missed a condition of its own test; `status.md`, "Choices the coordinator made", says why.

## What is open, in the order I would take it

1. **Done 2026-12-26: the light tank, scout car and armoured car redrawn**, with their outlines. The light tank's turret was moved forward and put back the same day: the owner does not mind vehicles that look alike from far away, and battle rules are not changed for looks ([battle-models.md](battle-models.md), section 3).
2. **Done 2026-12-26: whether longer texts alone make AI commanders worse.** No harm to be seen, neither from the length nor from the advice on planes, 48 battles an arm against today's commanders; the harm of the first two tests did not come back
   ([battle-fields-plan.md](battle-fields-plan.md), section 11.3). Nothing was shortened. 24 battles an arm gave opposite answers for the same texts, so plan 48.
3. **Done 2026-12-26: boats for AI commanders**, gunboats and torpedo boats on `--field coast`. All four conditions held: no harm (+178 +- 195 points a battle, 48 battles an arm), no gain shown, 13 boats of 15 lost ([battle-fields-plan.md](battle-fields-plan.md), section 12.1).
   Then pulling boats back in time was tried, as the owner asked, and saves none of them; the second gun does help, and the form asks for it now (sections 12.2 to 12.4).
   Then landing craft for them were tried and are **not on `main`**: a landing wins 31 battles in 100 where squads on foot for the same points win 51, and told so, no model wanted one in 48 builds (sections 13.1 and 13.2). The code is on the branch `claude/landing-test`, behind `--landings`. Before another try the landing itself would have to be worth more.
   Planes become the default only once a gain is shown.
4. **Done 2026-12-26: the two faults in the viewer.** One side's view no longer shows a wreck that this side has not learned of: a `lost_sight` after a machine was put out means that nobody saw it go
   (5 battles of 56 had it). Shells were drawn right, within 3.4 m on the flight in question; the check worked with a formula too rough for a ricochet that flies for 6 s. It now flies them as the engine does, within 1.5 m instead of 25. No battle changed.
5. **Done 2026-12-26: how squads take up shelter**, and a review of the engine, the viewer and the war game. What squads, crews and boats did wrong is mended and in the commits; the fixed battles were recorded anew. Seen and left alone: `foot.apart` tries spots from the east on, for both sides, when a squad's goal is where it stands; a boat met by a torpedo from dead ahead runs along its course; `commanders._gun_spots` and `_ambushes` work out the same lines of sight every round, and `stalk._flood` is the next place to gain time for larger battles (six times the units cost about eight times the engine time).
6. **Scripted commanders**: `hunter` wins 44% since the review of 2026-12-26 and is no longer behind the others by more than the margin; nobody guards the beach against `marine`; nobody brings an assault gun or a scout plane.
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

The session that did the work lands it, unless its brief says the coordinator does ([coordinator.md](coordinator.md), "What saves time"). About ten minutes, less when the branch is current.

1. `git fetch`, then `& $env:FRONTLINES_PY tools/landing.py BRANCH`: conflicts, what is dirty in the main checkout (only `.claude/agents/` may be untracked), which checks the files call for, and whether the merge is the tree the branch was tested on.
2. Read the branch's results in its plan, then its diff.
3. `git merge --no-ff --no-commit BRANCH`. Conflicts were nearly always two additions at the same place: keep both.
4. Bring `status.md` and `CLAUDE.md` (commands, layout) up to date in the same merge.
5. The checks `landing.py` named, on the merge, unless it said the merge is the tree the branch was tested on and the branch's report shows them passing on that commit. For `fixed.py`, its report says what the changed battles hold; check that this is what the change was meant to touch.
6. What can be seen: play one battle and open it in the viewer yourself, or look at the pictures. Then commit, `git push origin main`, and see that GitHub's tests pass.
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

- **Sessions still there**: "AI commanders and guns without a turret" (idle; knows 2 and 3), "Scripted commanders with guns without a turret" (idle; knows 4 and 6),
  and "Redraw first faction light tank, scout car, armoured car" (idle, done; knows the drawing tools).
- **Archived, all their work in `main`**: Field works: rules; Drawings: field works, planes and boats; Tank destroyer and assault gun on screen; Battle mode: drawing vehicles (2); Guns without a turret: rules and numbers. Their branches and worktrees stay.
- **Runs, raw numbers, scripts and pictures** are outside the repository, in the notes the sessions shared, copied on 2026-12-27 to a folder that belongs to no chat:
  `C:\Users\pigpe\frontlines-notes\` (12.4 GB),
  with a folder for each. `works-commanders/README.md` and `spg-ai/HANDOVER-ai-commanders.md` are hand-over notes of their own, with scripts, seeds and traps. The folders: `works`, `works-commanders`, `planes`, `boats` (`watch` holds battles worth seeing), `fields-drawings`, `spg-ai` (AI commanders), `spg-commanders`, `casemates`, `viewer-mismatches`.
  The seven `play_*_all.sh` and `play_back_two.sh` scripts in `spg-ai/scripts` still name the old folder, under `side-session-notes`: change that path before running one.
