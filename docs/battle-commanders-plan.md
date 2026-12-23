# Battle mode: infantry for the four older commanders

`hunter`, `ambusher`, `steady` and `raider` get squads of their own, so that `combined` no longer beats everybody. Decided by the owner on
2026-12-22 (section 13 of [battle-infantry-plan.md](battle-infantry-plan.md)); the process is the lighter one of [coordinator.md](coordinator.md).

## 1. The old forces stay

- `ScriptedCommander(name, infantry=False)` builds what the four had before. So does a parts file without squads.
- **How a battle is led follows from what is on the field:** a commander who brought squads leads it the new way, one who did not leads it exactly as
  before. So old runs go on as they were begun, though a manifest names only the strategy, and `fixed.py` stays at 108 of 108.
- `arms.py play`, the tests of stages 1 and 2, meets the old forces unless told `--forces new`; `arms.py balance` meets the new ones unless told
  `--forces old`.

## 2. What each brings, and why

| Commander | Before | Now | What the squads are for |
|---|---|---|---|
| `hunter` | 3 Hunters, 2 Hounds (962) | 3 Hunters, 1 Hound, 2 rifle squads (954) | **Beaters.** They go through the places beside the hill where rockets would lie, while the tanks form up on its low side for 60 s. |
| `ambusher` | 4 guns, 2 Strikers (946) | 3 guns, 2 Strikers, 2 rifle squads, 1 rocket squad (999) | **Guards.** The rifles lie about the guns and go for the men who come for those. The rockets are one more ambush, beside the hill. |
| `steady` | Bulwark, 2 Troopers, Runner (995) | Bulwark, 2 Troopers, 1 AT rifle squad, 1 rocket squad (997) | **Shoulders of the hill.** AT rifles on the low side, where cars and light tanks come round; rockets on the other. The tanks stand behind the crest. |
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

## 4. So far (2026-12-23): one round of tuning, the test not played

**The first version and round 1**, 300 battles each. The seeds differ, so changes of a few points mean nothing.

| Against all others | Old forces, 51001 to 51015 | First version, 51001 to 51015 | After round 1, 51016 to 51030 |
|---|---|---|---|
| `hunter` | 38% | 36% | 40% |
| `ambusher` | 47% | 44% | 42% |
| `steady` | 37% | 48% | 55% |
| `raider` | 45% | 51% | 45% |
| `combined` | 83% | 71% | **67%**, the limit is 65% |
| Ended by time (at most 5%) | 1.7% | 9.0% | **7.3%** |
| Median battle | 159 s | 224 s | 235 s |

- **Before the first version** a few small batches on 51101 to 51106 (80 to 120 battles) were used to find mistakes in the orders, above all battles that never ended. That was
  development and not counted as a round, but it did shape the forces.
- **Round 1:** tanks wait 90 s instead of 60 for the men; `steady`'s heavy tank has more armour in front and less at the sides; tanks on the hill stay behind its crest;
  `hunter` goes for one enemy at a time; men who can do nothing against tanks give up the hill only while that ends the battle.
- **Found after round 1, not mended yet:** (1) the tanks of `ambusher` leave the hill to chase squads near the guns while the enemy's clock runs out: it lost 22 of 30 battles against
  `combined` that way. (2) When all tanks are sent at squads, a commander believes it has none left and its rockets leave their ambush.

**AT rifles:** `tracks` lowered from 0.4 to 0.2. Section 3's test, on the old forces of `raider` and `hunter`:

| | Stopped a battle, `at_rifles` | `rifles` | Difference | Wins, difference |
|---|---|---|---|---|
| `raider`, 52041 to 52100, 120 battles an arm | 2.03 +- 0.20 | 0.07 | +1.97 +- 0.20 | +20.0 +- 12.4 points |
| `hunter`, 52041 to 52055, 30 battles an arm | 0.63 +- 0.26 | 0 | +0.63 +- 0.26 | +20.0 +- 19.7 points |

Both conditions hold, and 0.63 tanks a battle is fewer than the 1.00 before. Section 3 named seeds 52041 to 52070, which are only 60 battles an arm; the rest, 52071 to 52100, was
played after the first half had been seen.

**Known weak spot of the lower number:** much of the drop comes from holding fire. A squad sent at the side of a standing tank 160 m off fired in 12 of 12 tries with 0.4 and in none with 0.2; up to
110 m it fired in all. It may then lie before a tank without a shot.
