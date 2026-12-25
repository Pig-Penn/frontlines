# Battle mode: infantry for the four older commanders

`hunter`, `ambusher`, `steady` and `raider` get squads of their own, so that `combined` no longer beats everybody. Decided by the owner on
2026-12-22 (section 13 of [battle-infantry-plan.md](battle-infantry-plan.md)); the process is the lighter one of [coordinator.md](coordinator.md).

## 1. The old forces

While this was tuned and tested the forces from before infantry were kept as an option (`ScriptedCommander(name, infantry=False)`, `arms.py --forces old`). After the test they were taken out,
in a commit of its own: commit `1284923` has both. Of the last test, 80 battles played again without them were the same in every number. `fixed.py` was recorded anew
([contracts 12.1](battle-infantry-contracts.md)). Where no squads are on offer the commanders bring their machines alone.

## 2. What each brings, and why

| Commander | Before | Now | What the squads are for |
|---|---|---|---|
| `hunter` | 3 Hunters, 2 Hounds (962) | 3 Hunters, 1 Hound, 2 rifle squads (954) | **Beaters.** They go through the places beside the hill where rockets would lie, while the tanks form up on its low side for 90 s. |
| `ambusher` | 4 guns, 2 Strikers (946) | 3 guns, 2 Strikers, 2 rifle squads, 1 rocket squad (999) | **Guards.** The rifles lie about the guns and go for the men who come for those. The rockets are one more ambush, beside the hill. |
| `steady` | Bulwark, 2 Troopers, Runner (995) | Bulwark, 2 Troopers, 1 AT rifle squad, 1 rocket squad (996) | **The shoulder of the hill.** Both squads begin on the low side, where cars and light tanks come round, and the rockets take the ambush nearest to them. The tanks stand behind the crest. |
| `raider` | 3 Hunters, Raider, 2 Scouts (997) | 3 Hunters, Raider, 2 rocket squads (981) | **The trap.** Rockets lie beside the hill, the car goes round, the tanks strike at what stands there. The squads see what the scout cars saw. |

Nobody has a tank less than before, but for `ambusher`'s fourth gun and light machines: the Hound, the Runner and the Scouts paid for the men.

## 3. The test, fixed before any tuning (2026-12-23)

- **Seeds:** tuning on 51001 to 51999. The test on 52001 to 52015, once: 300 battles, every pair of the five commanders from both sides, so 120 battles for each. The old forces are
  played on the same battlefields for the table "before". If a rule is changed after the test, the later one uses 52016 to 52030 and both are reported.
- **Pass:** all of
  1. the best commander wins at most 65% of its battles against all the others, a draw counting half;
  2. the worst wins at least 35%;
  3. at most 5% of the battles end by time;
  4. the median battle lasts 120 to 240 s;
  5. the squads of each of the four do their job, by the number in the table below.

  With 120 battles a rate is good to about 9 points, so these are plain numbers and not proofs.
- **The job of each, a battle** (`arms.py balance` counts them; "stopped" is a machine put out, or with a track, wheel, engine, ring or gun broken, by the
  squad itself):

| Commander | Number | At least |
|---|---|---|
| `hunter` | enemy squads beaten by its two rifle squads | 0.5 |
| `ambusher` | guns lost to enemy squads, against 0.93 of 4 lost to the squads of `combined` before; and enemy squads beaten by its two guards | at most 0.3; 0.5 |
| `steady` | machines stopped by its two squads | 0.5 |
| `raider` | machines stopped by its two rocket squads | 0.5 |

- **Does using them pay?** The arm `still` (`--still`): the same force, whose squads hold where they start, against the same enemies on the same battlefields, 120 battles for
  each. Reported; it decides nothing.
- **Tuning:** at most two rounds, on forces, places, times and orders of the four in `commanders.py`. `combined` is changed only if that is not enough
  after the first round. Rockets and rules stay as they are.
- **AT rifles:** `small_arms.at_rifle.tracks` may go down from 0.4, once. Then the small test of section 12 of the infantry plan is repeated on
  52041 to 52070 (120 battles an arm, `at_rifles` and `rifles` against the old `raider`), with its two conditions, and against the old `hunter` on
  52041 to 52055, where they should stop fewer than the 1.00 tanks a battle they stopped before.

## 4. Tuning (2026-12-23): two rounds, and round 1 kept

**Round 1 is what stayed,** by the owner's decision. Round 2 is commit `bf770fb`; the commit after it goes back. 300 battles for each column:

| Against all others | Old forces, 51001 to 51015 | First version, 51001 to 51015 | Round 1, 51016 to 51030 | Round 2, 51031 to 51045 |
|---|---|---|---|---|
| `hunter` | 38% | 36% | 40% | **66%** |
| `ambusher` | 47% | 44% | 43% | **26%** |
| `steady` | 37% | 48% | 53% | 49% |
| `raider` | 45% | 51% | 46% | 42% |
| `combined` | 83% | 71% | **67%** | **66%** |
| Ended by time (at most 5%) | 1.7% | 9.0% | **8.7%** | **8.0%** |
| Median battle (120 to 240 s) | 159 s | 224 s | 235 s | **244 s** |

Bold is outside the limits of section 3. The seeds differ and a rate is good to about 9 points, so changes of a few points mean nothing.

**A correction.** The first text of this section gave round 1 as 40, 42, 55, 45 and 67% with 7.3% ended by time. Those battles were played before `tracks` went down to 0.2, but were
committed together with it. The column above is the same seeds played again with the code and numbers as committed: the 180 battles without `steady`, the only one with AT rifles, are
the same, and 54 of the 120 with it differ.

**The jobs**, a battle, on the same battles:

| Commander | Number | Needed | Round 1 | Round 2 |
|---|---|---|---|---|
| `hunter` | squads beaten by its rifles | 0.5 | 0.91 | 0.82 |
| `ambusher` | guns lost to squads; squads beaten by its guards | at most 0.3; 0.5 | 0.15; **0.49** | 0.15; **0.47** |
| `steady` | machines stopped by its two squads | 0.5 | 0.66 | 0.55 |
| `raider` | machines stopped by its rocket squads | 0.5 | 0.54 | 0.57 |

- **Before the first version** a few small batches on 51101 to 51106 (80 to 120 battles) were used to find mistakes in the orders, above all battles that never ended. That was
  development and not counted as a round, but it did shape the forces.
- **Round 1:** tanks wait 90 s instead of 60 for the men; `steady`'s heavy tank has more armour in front and less at the sides; tanks on the hill stay behind its crest;
  `hunter` goes for one enemy at a time; men who can do nothing against tanks give up the hill only while that ends the battle.
- **Round 2:** thicker fronts for `hunter`'s tanks; `ambusher`'s tanks wait close behind the hill for 2 minutes; tanks leave squads off the hill alone while the enemy's clock runs; men alone
  close in on enemy men after 4.5 minutes. All four came at once, so what each did is not known apart. `hunter` went up by 26 points and `ambusher` down by 17, most of it
  against `hunter` (42 to 13%) and `steady` (40 to 23%).
- **Not mended:** the tanks of `ambusher` leave the hill to chase squads near the guns while the enemy's clock runs out. Round 2's cure was worse.

**Why battles run out of time**, the 26 of round 1: in 14 neither side has a machine that can still drive, and what is left are men and standing wrecks; in 10 somebody can drive, but
men who still fight lie on the hill and stop the clock; 2 are neither. `combined` is in 14 of the 26. Orders did not cure it in two rounds, so a rule does.

**The rule `stranded`** ([contracts 12.7](battle-infantry-contracts.md)): a battle with squads ends 90 s after the last machine that could drive is lost, decided as at the end of time. 90 s was
chosen from these 300 battles: 44 came into that state and none left it; of the 30 that men then still decided, all 8 wins on the hill came within 79 s, and 13 of 22 wins by destruction within 90 s. Played
again with the rule, 20 battles end by it, 15 of 300 by time (5.0% +- 2.5) instead of 26, five results differ (one of them turned round, three draws decided, one win made a draw), and the median is 232 s
instead of 235.

**AT rifles:** `tracks` lowered from 0.4 to 0.2. Section 3's test, on the old forces of `raider` and `hunter`:

| | Stopped a battle, `at_rifles` | `rifles` | Difference | Wins, difference |
|---|---|---|---|---|
| `raider`, 52041 to 52100, 120 battles an arm | 2.03 +- 0.20 | 0.07 | +1.97 +- 0.20 | +20.0 +- 12.4 points |
| `hunter`, 52041 to 52055, 30 battles an arm | 0.63 +- 0.26 | 0 | +0.63 +- 0.26 | +20.0 +- 19.7 points |

Both conditions hold, and 0.63 tanks a battle is fewer than the 1.00 before. Section 3 named seeds 52041 to 52070, which are only 60 battles an arm; the rest, 52071 to 52100, was
played after the first half had been seen.

**Known weak spot of the lower number:** much of the drop comes from holding fire. A squad sent at the side of a standing tank 160 m off fired in 12 of 12 tries with 0.4 and in none with 0.2; up to
110 m it fired in all. It may then lie before a tank without a shot.

**A cure for that, tried on a standing tank only** (12 tries each, not in `battle.json`): with `fair` 0.06 and `good` 0.15 instead of 0.12 and 0.3 the squad fires from 160 m in 12 of 12 and
breaks a track in 6 of 12, against 11 of 12 with the old `tracks` 0.4. Lowering `fair` alone to 0.09 or 0.07 is not enough (1 and 8 of 12 fire). In whole battles it is not measured, and it would need the
AT rifle test again.

## 5. The first test (2026-12-23): passed, with two results inside the margin only

300 battles on 52001 to 52015, played once, on commit `1284923`; the old forces on the same battlefields, with the rule `stranded` too. By the lighter process of
[coordinator.md](coordinator.md), changed while this was going on, a limit is missed only by more than the margin of error.

| Wins against all others | Old forces | Now | Limit |
|---|---|---|---|
| `hunter` | 36% | **33% +- 8** | at least 35%: missed by 2, inside the margin |
| `ambusher` | 40% | 44% +- 9 | |
| `steady` | 43% | 52% +- 9 | |
| `raider` | 38% | 50% +- 9 | |
| `combined` | 92% | **70% +- 8** | at most 65%: missed by 5, inside the margin |
| Ended by time | 1.7% | 2.7% +- 1.8 | at most 5%: met |
| Median battle | 164 s | 233 s | 120 to 240 s: met |

They end by destruction (147), on the hill (113), `stranded` (32) and by time (8). `combined` still beats each of the four, 63 to 77%; before it was 83 to 100%. It won 66 to 70% on three sets of
battlefields, so it is probably a little above 65% in truth.

| Commander | Its squads' job, a battle | Needed | Found | Wins with them, less wins with squads that stay where they start |
|---|---|---|---|---|
| `hunter` | squads beaten by its rifles | 0.5 | 0.84 | +13.3 +- 10.2 points |
| `ambusher` | guns lost to squads; squads beaten by its guards | at most 0.3; 0.5 | 0.10; 0.62 | +17.1 +- 11.7 |
| `steady` | machines stopped by its two squads | 0.5 | 0.62 | +10.0 +- 11.8 |
| `raider` | machines stopped by its rocket squads | 0.5 | 0.59 | +19.2 +- 11.0 |

## 6. After the review: one fault mended, and a second test

A fresh review found that the four took all their tanks for lost when all were sent at squads: the men then dropped their plan, in about 3 battles of 10. Round 2 had mended that, and going back to
round 1 brought it back. It was mended for the four (`combined` has the same fault in small and was left alone). `raider` also sent its car and a tank to one place; that is mended too.

- **On the battlefields of round 1,** each change by itself: the first changes 88 of 300 battles and 23 results, and no commander by more than the margin (`ambusher` -5.4 +- 6.1 points is the most); the
  second changes none of the 300.
- **The second test,** as section 3 has it for a change after the test: 300 battles on 52016 to 52030, once, commit `c9cc235`. The arms `still` were not played again.

| | First test, 52001 to 52015 | Second test, 52016 to 52030 | Limit |
|---|---|---|---|
| `hunter` | 33% +- 8 | 40% +- 9 | the worst at least 35% |
| `ambusher` | 44% +- 9 | 38% +- 9 | |
| `steady` | 52% +- 9 | 51% +- 9 | |
| `raider` | 50% +- 9 | 52% +- 9 | |
| `combined` | 70% +- 8 | 68% +- 8 | the best at most 65%: inside the margin both times |
| Ended by time | 2.7% +- 1.8 | 4.0% +- 2.2 | at most 5% |
| Median battle | 233 s | 239 s | 120 to 240 s |
| `hunter`: squads beaten | 0.84 | 0.81 +- 0.14 | 0.5 |
| `ambusher`: guns lost; squads beaten by guards | 0.10; 0.62 | 0.20; 0.55 +- 0.13 | 0.3; 0.5 |
| `steady`: machines stopped | 0.62 +- 0.16 | **0.38 +- 0.11** | 0.5: missed in the second, just beyond the margin |
| `raider`: machines stopped | 0.59 +- 0.14 | 0.44 +- 0.12 | 0.5: missed in the second, inside the margin |

They ended by destruction (145), on the hill (123), `stranded` (20) and by time (12). The mended fault is not why `steady`'s squads did less: on the same battlefields it changes their number by 0.00 +- 0.05. Over
the 600 battles of round 1's battlefields and the second test, all with the final version, `steady` has 0.51 +- 0.09 and `raider` 0.48 +- 0.08: about the number asked for, and no more.

**Known weak spots:** `hunter` loses above all to `steady` (17 and 13% won). The squads of `steady` stop only about one machine in two or three battles. The tanks of `ambusher` still leave the hill to chase squads.
AT rifles hold their fire at a tank's side from 160 m.

**For whoever goes on:** AI commanders that play these four now meet squads, so the numbers of stage 3 ([battle-infantry-ai-plan.md](battle-infantry-ai-plan.md)) are not to be compared with new ones.

`tools/battle/play.py --no-infantry` now plays against those machines alone, 824 to 871 of 1000 points: a weaker enemy than with infantry on offer.

## 7. Guns without a turret for the scripted commanders (2026-12-24)

### Fixed before anything was played

- **Seeds:** tuning on 53001 to 53015, every version on the same ones: the changed commander against the other four as they are today, both sides, 120 battles a version. The final test on 54001 to 54015, once:
  every pair of the five from both sides, 300 battles before and 300 after, so 120 for each commander.
- **At most two rounds of tuning**, one change at a time.
- **A changed commander passes** if all of this holds in the final test:
  1. it wins no less than today by more than the margin of the difference, battle by battle;
  2. its new vehicles put out at least as much for each point they cost as what they replace, less the margin: destroyers against the fixed guns, an assault gun against the tank whose place it takes;
  3. `combined` does not win more than today by more than the margin.
- Hoped for, not asked: more wins for `ambusher` or `hunter`, fewer for `combined`.
- **If a version of `hunter` with an assault gun fails 1 or 2 in tuning**, the gun is tried in `combined`, where the men already go for guns ahead of the tanks. If it fails there too, no commander gets one.

| Version | What changes |
|---|---|
| `ambusher` 1 | Two destroyers with a loader and a third rifle squad for the three guns, with the orders of the trial: lie in wait, move on after firing |
| `ambusher` 2 | And the rifles guard the destroyers' places, as they guarded the guns |
| `ambusher` 3 | One fixed gun and two destroyers, two rifle squads and no rockets (only 4 designs are allowed) |
| `ambusher` 4 | The best of these, and its tanks go only for squads on the hill, or near themselves while the enemy does not hold it: the men look after the guns |
| `hunter` 1 | An assault gun with a thick front for one of the three tanks; it goes behind the rifles for squads and guns |
| `hunter` 2 | The same, and two more rifle squads instead of the light tank |

Round 2, written down after round 1 was seen and before these were played, on the same battlefields:

| Version | What changes |
|---|---|
| `ambusher` 4 | As above, on top of version 2 |
| `ambusher` 5 | Version 2, and a destroyer stays while its gun is on an enemy that it can hit; it moves once that is over |
| `ambusher` 6 | Version 2 with three destroyers, two rifle squads and no rockets (1000 points) |
| `combined` 1 | An assault gun for one of the three tanks, behind the rifles |
| `hunter` 3 | No assault gun: three tanks as today, and two more rifle squads instead of the light tank |
| `hunter` 4 | No assault gun: as today, with a little more armour on the tanks' fronts (102 and 115 mm instead of 95 and 105) |

The last two of round 2, written down after the others were seen: `ambusher` 7 is versions 4 and 5 together (each alone changed nothing that can be measured), and `ambusher` 8 is that with the fronts of its two tanks as thick as those of `hunter` 4.
