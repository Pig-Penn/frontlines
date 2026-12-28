# Battle mode: infantry for the four older commanders

`hunter`, `ambusher`, `steady` and `raider` get squads of their own, so that `combined` no longer beats everybody. Decided by the owner on
2026-12-22 (section 13 of [battle-infantry-plan.md](battle-infantry-plan.md)); the process is the lighter one of [coordinator.md](coordinator.md).

## 1. The old forces

While this was tuned and tested the forces from before infantry were kept as an option (`ScriptedCommander(name, infantry=False)`, `arms.py --forces old`). After the test they were taken out,
in a commit of its own: commit `1284923` has both. Of the last test, 80 battles played again without them were the same in every number. `fixed.py` was recorded anew
([contracts 12.1](battle-infantry-contracts.md)). Where no squads are on offer the commanders bring their machines alone.

## 2. What each brings, and why

As of 2026-12-23. Since 2026-12-24 `ambusher` has two tank destroyers and a third rifle squad for its three guns (994 points), and its tanks and those of `hunter` (960) have thicker fronts: section 7.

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

`tools/battle/play.py --no-infantry` now plays against those machines alone, 764 to 871 of 1000 points: a weaker enemy than with infantry on offer.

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

### What the tuning showed (53001 to 53015, 120 battles a version)

"Put out" is points of enemy machines and squads for each point that the new vehicles, or what they replace, cost.

| Version | Won | Against today | Put out |
|---|---|---|---|
| `ambusher` today, three guns | 47% +- 9 | | 0.84 +- 0.14 |
| 1: two destroyers | 39% +- 9 | -8 +- 10 | 0.77 +- 0.15 |
| 2: and the rifles guard them | 40% +- 9 | -7 +- 9 | 0.81 +- 0.14 |
| 3: one gun, two destroyers, no rockets | 24% +- 8 | **-23 +- 12** | 0.68 +- 0.15 |
| 4: 2, and the tanks stay with the hill | 41% +- 9 | -6 +- 9 | 0.82 +- 0.14 |
| 5: 2, and they stay while they have a target | 40% +- 9 | -6 +- 10 | 0.89 +- 0.16 |
| 6: three destroyers, no rockets | 28% +- 8 | **-19 +- 11** | 0.74 +- 0.12 |
| 7: 4 and 5 | 40% +- 9 | -6 +- 10 | 0.89 +- 0.16 |
| **8: 7, with thicker fronts on the two tanks** | **64% +- 9** | **+18 +- 11** | 1.02 +- 0.17 |
| `hunter` today | 36% +- 9 | | 0.56 +- 0.07 |
| 1: an assault gun for one tank | 29% +- 8 | -8 +- 10 | **0.19 +- 0.08** |
| 2: and two rifle squads for the light tank | 36% +- 9 | 0 +- 11 | **0.17 +- 0.07** |
| 3: no assault gun, two rifle squads for the light tank | 49% +- 9 | +13 +- 13 | |
| **4: no assault gun, thicker fronts** | **52% +- 9** | **+16 +- 11** | |
| `combined` today | 73% +- 8 | | 0.70 +- 0.08 |
| 1: an assault gun for one tank | 48% +- 9 | **-26 +- 11** | **0.16 +- 0.08** |

- **No commander gets an assault gun.** It put out a quarter to a third of what the tanks beside it did, was lost in 8 battles of 10 and fired twice a battle. In a real force the enemy's tanks find it before it has done its job; the
  test in which it was good had an enemy without tanks. `combined` with one would win about half of its battles, which was the aim, but only because one of its three tanks is then nearly useless. That is not a reason to bring one.
- **The destroyers by themselves are level with the guns**, as in the trial. What makes `ambusher` win more is the armour of its two tanks: 17 mm of hull and 25 mm of turret in front, for 5 points each. With the three guns
  there were no points left for that. A rocket squad is worth more than a third destroyer or a gun beside two.
- **The rifles guard, the tanks fight.** That the tanks chased squads near the guns ended with the guns: they go for men within 220 m of a *fixed* gun, and there is none. They still go for men within 250 m of themselves when no
  machine is known, but no longer away from the hill while the enemy's clock runs. Neither changed how often it wins.
- All versions are in commit `3a35b9e`: `ScriptedCommander(name, tries)`.

### The review, before the final test

- **Fixed:** the rifles left a destroyer that could not drive or shoot alone, and with no tank left gave up those that still could; in rounds of 60 s one that fired early in the round did not move; a destroyer under any other commander got
  no orders; the set force of `play.py --casemates` had become 4 points dearer with `hunter`'s tank.
- **Left:** of 47 moves in 40 battles 9 went back to where the destroyer had just come from, and with orders every 5 s it sometimes moves twice for one shot. With no tank left that drives and shoots the destroyers go forward like
  tanks, thin as they are, also when a tank with a broken track still fights. With a clear shot at men, but at no machine, one still moves on.

### The final test (54001 to 54015, played once): passed

| Wins against all others, 120 battles each | Before | After | Battle by battle |
|---|---|---|---|
| `hunter` | 38% +- 9 | 38% +- 9 | 0 +- 11 |
| `ambusher` | 41% +- 9 | **61% +- 9** | **+20 +- 11** |
| `steady` | 55% +- 9 | 45% +- 9 | -10 +- 8 |
| `raider` | 48% +- 9 | 48% +- 9 | 0 +- 7 |
| `combined` | 69% +- 8 | **58% +- 9** | **-10 +- 8** |
| Ended by time | 3.3% +- 2.0 | 5.3% +- 2.5 | |
| Median battle | 232 s | 257 s | |

| | Before | After | Difference |
|---|---|---|---|
| Put out for a point: three guns, then two destroyers | 0.64 +- 0.12 | 1.09 +- 0.17 | +0.44 +- 0.19 |
| Of these lost a battle | 0.59 of 3 | 0.78 of 2 | |
| Put out for a point by the tanks of `ambusher` | 0.48 +- 0.09 | 0.66 +- 0.09 | +0.18 +- 0.12 |
| Put out for a point by the tanks of `hunter` | 0.56 +- 0.07 | 0.60 +- 0.08 | +0.04 +- 0.09 |

1. Neither changed commander wins less than before by more than the margin. 2. The destroyers put out more than the guns. 3. `combined` wins less, not more.

- **The best commander now wins 61% +- 9**, inside the aim of 65% that `combined` always missed. The worst is `hunter`.
- **`hunter` gained nothing in the end.** Against the three that did not change it wins 9 +- 11 points more, not settled, and against the stronger `ambusher` 25 less. The +16 +- 11 of the tuning was partly luck.
- **`steady` lost 10 points**, most of it to `hunter` (83 to 57%).
- **Battles are a little longer**, 257 s in the middle, above the 240 s of section 3, and slightly more end by time: 5.3% +- 2.5 against a limit of 5%, inside the margin. Not looked into.
- `ambusher` against `ambusher` is not in any table.

`fixed.py` was recorded anew: 52 of 108 battles changed. In 48 `ambusher` or `hunter` plays with its squads; in the other 4 `ambusher` leads a random force, and only a sentence of its plan differs. The other 56, without
these two, or where `hunter` leads a random force, are byte-identical.

For whoever goes on: AI commanders that play `ambusher` or `hunter` now meet other enemies, so earlier numbers against those two are not to be compared with new ones. The build text's sentence on the destroyers
("won 4 in 10 with either") is about the older force and still true of it.

## 8. Field works for the scripted commanders (2026-12-25)

Trenches, bunkers and sandbags lie on every new battlefield ([battle-works-contracts.md](battle-works-contracts.md)), and no commander knows of them: squads are in one by chance, in 7% of their rounds in the tests of field works and in 10.9% in the 300 battles of `old` below.

### Fixed before anything was measured

- **What changes:** only orders and starting places, no force. A commander knows where the works lie, as the map shows them, and who holds one from what its side has seen.
- **Arms:** `old` is all five as today, `new` all five changed, on the same battlefields with works, all 20 pairs of two different commanders. For tuning also one changed commander against the other four as today.
- **Seeds:** tuning on 56001 to 56015: 300 battles of `old`, and 120 for each changed commander. The final test on 57001 to 57015, once: 300 of `old` and 300 of `new`, 120 for each commander.
- **At most two rounds of tuning.**
- **It passes** if in the final test
  1. squads are in works in at least 15% of all their rounds, and what they do there is sensible to look at;
  2. no commander wins more than 65%, unless its margin reaches below that and `old` has it as high;
  3. none wins less than today by more than the margin of the difference, battle by battle;
  4. draws stay within 3 in 100, battles ended by time within 8 in 100, and the mean battle grows by no more than 30 s.
- Hoped for, not asked: more wins for `hunter` and `steady`.

| Round 1 | What its squads do with works |
|---|---|
| `hunter` | Beats the ground as before; once the tanks come, one squad holds a work of the hill. Whoever stops the enemy's clock does it from a work |
| `ambusher` | Starts squads by works near its destroyers where there are any (one in ten), or sends them there; a pit counts as a place for a destroyer |
| `steady` | AT rifles hold a work of the hill that looks at the enemy, instead of lying beside the hill |
| `raider` | Rockets also consider works by the hill when they choose their ambush; so do those of `ambusher`, `steady` and `combined` |
| `combined` | The same, and one squad with rifles holds a work once the hill is taken |
| All | Rifles leave men in a trench to the tanks and go round to the door of a bunker; tanks go for men in works up to 150 m from the hill |

### Round 1: each changed commander alone against the other four as today

120 battles each on 56001 to 56015. "Battle by battle" is the difference on the same battlefield, side and opponent.

| | Today | Changed | Battle by battle | Its squads in works |
|---|---|---|---|---|
| `hunter` | 45% | 45% | 0 ± 12 | 9 → 29% |
| `ambusher` | 51% | 59% | +8 ± 12 | 7 → 17% |
| `steady` | 42% | 53% | +11 ± 11 | 11 → 23% |
| `raider` | 52% | 55% | +2 ± 11 | 12 → 28% |
| `combined` | 59% | 73% | +14 ± 10 | 16 → 26% |

`combined` is too strong, and 12 of the 120 battles of `ambusher` ended by time.

| Round 2, the last | What changes |
|---|---|
| `hunter` | One squad goes into a work of the hill from the beginning, not only once the tanks come |
| `ambusher` | Guards who come out late, and know of nobody to go for, hold the hill from a work |
| `combined` | No squad stays on the hill once it is taken; one goes there only while the enemy's clock runs, as before |
| `steady`, `raider` | Nothing |

Played on the same seeds: 300 battles with all five changed, and `hunter` and `combined` alone, 120 each.

### Round 2, and the choice for the final test

| | Today | Alone against today's four | All five changed | Battle by battle, all five |
|---|---|---|---|---|
| `hunter` | 45% | 44% | 25% | -20 ± 12 |
| `ambusher` | 51% | (round 1: 59%) | 57% | +5 ± 12 |
| `steady` | 42% | (round 1: 53%) | 48% | +5 ± 12 |
| `raider` | 52% | (round 1: 55%) | 54% | +2 ± 13 |
| `combined` | 59% | 74% | 67% | +8 ± 11 |

With all five changed, squads were in works in 21.5% of their rounds (10.9% today), 14 of 300 battles ended by time (15), 2 were draws (3), and the mean battle took 264 s (278 s). But this version fails the rule: `hunter` falls by more than the margin, and `combined` wins more than 65%, which it does not today.

Both rounds of tuning are used, so nothing new was tried. What was left was to choose among orders already measured:

- **`hunter` keeps today's orders.** Against the changed commanders it wins about 38% with them and 25% with the new ones (30 battles for each opponent; `combined` as in round 2).
- **`combined` keeps today's orders.** It is the strongest already, and its own way puts it in works in 16% of its rounds.
- **`ambusher`, `steady` and `raider` keep the changes** of round 2.

This choice was made after looking at the tuning battles, and this mix was never played as a whole; the final test on fresh seeds judges it, by the rule above. What it gives up: rifles of `hunter` and `combined` still run at men in a trench or bunker, and `hunter` gets nothing that suits it.

### What the review found, mended before the final test

A review of the code found faults, not matters of tuning; no number was changed. In 60 battles on seeds 58001 to 58010:

- **Two squads were sent into one work** in 39 rounds, all of `steady`: rockets and AT rifles kept each other out. Now in none.
- **Squads were sent into works where the enemy was known to be**: rockets into trenches, and anybody behind sandbags. Now a squad only stays in one that it already holds.
- **A squad walked to and fro** between a work that it could not use and a place 100 m off. Now it stays where it is.
- **Guards were sent to a work by another gun**, up to 287 m away. Now only to one by the gun nearest to them.
- In rarer cases nobody looked for whoever stopped the clock, and men ran at the slit of a bunker when they had last seen its garrison more than 75 s ago.

Most of the new behaviour had no test. Now it has: each of 17 pieces, taken out alone, makes a test fail.

### The final test: it fails one of the four conditions

300 battles of `old` and 300 of `new` on 57001 to 57015, played once, after the faults above were mended.

| | Today | Changed | Battle by battle | Its squads in works |
|---|---|---|---|---|
| `hunter` (orders as today) | 33 ± 8% | 37 ± 9% | +4 ± 9 | 9 → 7% |
| `ambusher` | 51 ± 9% | 57 ± 9% | +6 ± 12 | 7 → 17% |
| `steady` | 50 ± 9% | 46 ± 9% | -5 ± 12 | 13 → 31% |
| `raider` | 49 ± 9% | 57 ± 9% | +8 ± 12 | 9 → 29% |
| `combined` (orders as today) | 66 ± 8% | 53 ± 9% | **-13 ± 9** | 19 → 14% |

1. **Passes:** squads are in works in 18.3% of their rounds (11.3% today; 15% asked). In the four battles traced or watched it was sensible: rockets hold the trench of the hill and stop tanks from there.
2. **Passes:** nobody wins more than 57%.
3. **Fails:** `combined` wins less than today by more than the margin. Its own orders are the same; `ambusher`, `raider` and `steady` do better against it.
4. **Passes:** 3 draws (7), 16 battles ended by time (16), mean 275 s (283 s).

The rule had no exception for a commander that is too strong today, so this stays a failure. One may still want the change: the five now lie between 37 and 57%, where they lay between 33 and 66%. It was not tuned further. The coordinator, to whom the owner has left such choices, merged it for that reason on 2026-12-25.

What was hoped for did not come. `hunter` stays the weakest and has nothing new, and the gain of `steady` in round 1 (+11 ± 11) did not show again. No single gain of the three is larger than its margin: works change what the battles look like, not clearly who wins.

## 9. The gaps: the beach, the scout plane, the assault gun (2026-12-28)

Nobody guards the beach against `marine`, nobody brings a scout plane, and nobody brings an assault gun.

### Fixed before anything was measured

- **Seeds:** tuning on 71001 to 71012, every version on the same ones, the changed commander against the other four from both sides: 96 battles a version, and `marine` against all five: 120. The final test on 73001 to 73015, once, with whatever is kept.
- **At most two rounds of tuning.** Everything with field works, as battles are played.
- **Known before:** in six landings looked at, the defenders saw the craft some 40 s before the men were ashore. That is too late to line the beach, but the men then walk 300 m to the hill.
- **`marine` is already the weakest** (16 ± 7%). So a guard is not there to make him lose more: it is kept if a landing becomes a fight, and he may lose at most 10 points by it.

| Version | What changes | Kept if |
|---|---|---|
| Beach 1 | On a coast, once a landing craft is seen, the nearest squad without rockets goes to meet it between the beach and the hill, and fights whoever comes ashore | fewer of the squads that landed still fight at the end, or reach the hill, by more than the margin; no guard wins less than today by more than the margin; `marine` loses no more than 10 points |
| Beach 2 | The same with the nearest tank, for as long as somebody can be aboard | the same |
| Scout 1 | With planes, `steady` leaves its AT rifles at home for a scout plane | it wins no less than today by more than the margin, and knows of more enemies 90 s into the battle, by more than the margin |
| Scout 2 | With planes, `hunter` leaves a rifle squad at home for one: its bomber strikes only at what somebody sees | the same |
| Scout 3 | As 1, but the rockets stay at home | the same |
| Assault gun | `steady`, who fights from behind a crest, brings one with a front of 120 mm for one of its two medium tanks, and a second rocket squad for its AT rifles, as a force has only four designs; it is the first to be sent at squads | it wins no less than today by more than the margin, and puts out as much for a point as the tank it replaces, less the margin. This is its third trial (section 7); if it fails, no scripted commander gets one, and the matter is closed |

If two versions of one kind pass, the one that wins more is kept. In the final test, all pairs of the five with planes, nobody may win more than 65%, unless the margin reaches below that.

### Round 1, the beach: a guard changes nothing, because a landing changes nothing

120 battles each on 71001 to 71012.

| | `marine` wins | Against today | Squads landed, of 240 | Of these alive at the end | Reached the hill |
|---|---|---|---|---|---|
| Today | 23 ± 8% | | 223 | 50% | 7% |
| Beach 1, a squad | 23 ± 8% | 0 ± 7 | 214 | 50% | 4% |
| Beach 2, a tank | 28 ± 8% | +5 ± 7 | 218 | 45% | 6% |

Nearly everybody gets ashore, after some two minutes, and then has 300 m to go; a hill held for 60 s ends the battle after about 200. So the gap is not that nobody guards the beach: the men who land come too late for anything.

Round 2, the last, written down before it was played: first `marine` lands sooner, on the same battlefields, without guards.

| Version | What changes |
|---|---|
| Marine 1 | The craft sail at once, not after 30 s and more behind the gunboat |
| Marine 2 | And they land level with the hill, not 140 m behind it: some 15 s less to sail |
| Marine 3 | And the tanks wait under cover for 90 s, as those of `hunter` do for their men |

The one that wins most is kept if more of its squads reach the hill than today, by more than the margin, and it wins no less than today by more than the margin. Beach 1 and 2 are then played against it, by the rule above.

### Round 2, the beach: the landing sooner, then the guards

| `marine` | Wins | Against today | Of its landed squads reached the hill |
|---|---|---|---|
| Today | 23 ± 8% | | 15 of 223 |
| Marine 1, at once | 26 ± 8% | +3 ± 9 | 26 of 239 |
| Marine 2, and level with the hill | 31 ± 8% | +8 ± 9 | 40 of 239 |
| **Marine 3, and the tanks wait** | **32 ± 8%** | +8 ± 10 | **46 of 238**, +0.26 ± 0.14 a battle |

| Against marine 3 | `marine` wins | Difference | Reached the hill | Difference a battle |
|---|---|---|---|---|
| **Beach 1, a squad** | 26 ± 8% | -5 ± 9 | 24 of 237 | -0.18 ± 0.12 |
| Beach 2, a tank | 27 ± 8% | -5 ± 10 | 25 of 239 | -0.18 ± 0.12 |

Marine 3 is kept, and Beach 1, by which the guards win a hair more; the tanks stay at the hill. No guard wins less than without; `steady` gains most, +27 ± 21. `raider` has only rockets and sends nobody.

### Round 1, the scout plane and the assault gun (96 battles each)

| Version | Wins | Against today | Enemies known after 90 s | Put out for a point |
|---|---|---|---|---|
| **Scout 1**, `steady` without AT rifles | 51 ± 10% | -8 ± 12 | **+1.6 ± 0.4**, on 4.4 | |
| Scout 2, `hunter` with one rifle squad less | 45 ± 10% | 0 ± 13 | +0.2 ± 0.1, on 6.0 | the bomber 0.75 ± 0.22, today 0.70 ± 0.24 |
| Scout 3, `steady` without rockets | 26 ± 9% | **-34 ± 12** | +1.6 ± 0.4 | |
| Assault gun, `steady` | 52 ± 10% | -5 ± 12 | -0.4 ± 0.2 | **0.23 ± 0.10**; the tank it replaces 0.42 ± 0.10 |

- **`steady` goes into the final test with the scout plane.** Scout 1 and 2 pass, and 1 wins more; it also is the one whose side learns something from it. That it wins no less than today is shown to 12 points only. `hunter` sees nearly as much without one, as its bomber looks about as well.
- **No assault gun, and the matter is closed.** It puts out about half of what the tank did and is lost in 78% of battles.

### The review, before the final test

A fresh reader played 630 battles: no crash and no refused order, but faults in when the guard goes. All of these were mended before the final test:

- The guard was sometimes the very squad that should have stopped the enemy's clock on the hill (17 of 82 battles where that could happen). Now that one stays.
- It was let go while men were ashore out of sight, and sent again: 48 of 320 battles. Now it stays until 150 s, and while men were seen there in the last 120 s.
- It waited some 105 m too far along the beach. Now it reckons with 13 s of sailing, not 25.
- The plan that `marine` told was that of `hunter`, bombers did not know where the guard was, and the contract was wrong in places.

Left: the scout plane is shot down or sent home for good within 90 s by whoever has a fighter or an anti-aircraft gun, in 72 of 72 battles.

### The final test (73001 to 73015, played once)

**The beach: passed.** 150 battles each.

| | `marine` wins | Landed squads that reached the hill |
|---|---|---|
| Today | 22 ± 7% | 32 of 295 |
| `marine` as in version 3, no guards | 26 ± 7% | 45 of 299 |
| **And the guards** | **16 ± 6%** | **26 of 299** |

- With guards against without, battle by battle: `marine` -10 ± 7 points, just at the limit; squads that reach the hill -0.13 ± 0.09 a battle; no guard wins less, `hunter` +38 ± 24.
- What version 3 gains by itself is not confirmed: +4 ± 9 points, +0.09 ± 0.12 squads on the hill. It stays, as it loses nothing and more of the men get to do something.
- `marine` stays by far the weakest commander, as before.

**The scout plane with `steady`: failed.** With planes, all pairs, 120 battles for each commander: `steady` falls from 62 to 48%, **-14 ± 11**. The -8 ± 12 of the tuning was real. It stays as it was, with its AT rifles.

Written down before it was played: Scout 2, `hunter` with one rifle squad less, passed the tuning as well. It gets a final test of its own, on 74001 to 74015, 120 battles before and after, by the same rule. If it fails, nobody brings a scout plane.

**The scout plane with `hunter`: passed.** 48 ± 9% with it, 50 ± 9% without, -3 ± 11; its side knows of +0.2 ± 0.1 more enemies after 90 s. `hunter` brings one with planes. It is there for the look of it more than for what it finds: a small gain in what is known, and none in battles won.
The five were not played against each other again with it.

Seeds 71001 to 71012, 73001 to 73015 and 74001 to 74015 are used up; the review played 72001 to 72040.
