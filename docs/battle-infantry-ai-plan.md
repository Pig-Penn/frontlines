# Battle mode: infantry for AI commanders

Stage 3 of [battle-infantry-plan.md](battle-infantry-plan.md): models build and order squads. The rules are in
[battle-contracts.md](battle-contracts.md), section 11. The process is the lighter one of [coordinator.md](coordinator.md).

## 1. What was built

- **The briefing** lists the kinds of squad from the catalog, with prices, one example force, where they may start, and advice made of
  measured numbers. In the orders text each squad has its men, its shots, whether it is pinned and what is near; standing enemies are told with the
  cover near them, because an attack on a standing tank without cover within 80 m wastes a rocket squad.
- **The reply form:** a squad is a name and a weapon. A squad with only rifles left is offered only squads and fixed guns as targets.
- **The tools:** `play.py --no-infantry`; squads in `report.py`, a row over all opponents, and pairs with and without infantry.
- **A third kind of squad** shows up by itself once it is in `squads.weapons`. Only the lines of advice name `rockets`.
- Without squads in the catalog every text and form is what it was (a fingerprint in `tests/test_battle_ai.py`), and `fixed.py` stays at 108 of 108.

## 2. The measurement, fixed before it is played (2026-12-23)

The questions: do models use squads sensibly, do the squads do something, and does it cost or win battles?

- **Arms,** on the same battlefields: `foot`, squads on offer, and `none`, the same without (`--no-infantry`). Cars are on offer in both.
- **Enemies:** `hunter`, `ambusher` and `steady`, from both sides.
- **Models and seeds:** `gemma4:e4b` on 5001 to 5008 (48 battles an arm), `gemma4:12b` and `nemotron-3.5-bolt:e4b` on 5001 to 5004 (24 each): 96 an
  arm, 192 in all. Played from a clone at one commit. Seeds from 5901 on are for looking and for changes to the text; nothing is read
  from 5001 to 5008 before the text is committed.
- **What counts as success:**
  1. *Handled:* at least 95% of the forces with infantry on offer are legal in the end, and at most 3% of the orders are refused.
  2. *Used:* squads are in at least a third of the forces, and against `ambusher` at least half of the forces with rifle squads send one at a gun.
  3. *Useful:* against `ambusher`, forces with rifle squads silence at least 0.5 guns a battle with them (put out, or kept ducking for 10 s or more).
  4. *No harm:* wins with infantry on offer are at most 10 points below those without, by the plain difference.
- **An advantage in wins** is claimed only if the 95% range of the paired difference lies above 0. With 96 pairs it is about 12 points wide on
  either side, so only a large one would show.
- **Reported, deciding nothing:** each model and enemy by itself, what rocket squads put out, what squads are lost to, how they are ordered.
- **Corrected while it was being played, before any of its builds, orders or guns were read** (only win or loss lines had been seen; a fresh review
  found it): `report.py` called a build illegal when squads were over the budget. It now does what its note always said: legal is a build in which every
  unit had a usable design. It also prints criteria 2 and 3 as they are written: forces, not orders, and each silenced gun once.
- If one of the four fails, the text may be changed, at most twice, and is then measured again on new seeds (5101 on). Then it ships with its flaws
  written down.

## 3. The early look, and the first change to the text (2026-12-23)

36 battles on seeds 5901 to 5903, `gemma4:e4b` 18, `gemma4:12b` 12, `nemotron-3.5-bolt:e4b` 6. **Only 4 of the 36 forces had squads, but 24 of the 36 first
answers asked for them.** Models write the tanks first, spend too much, and what is at the end of the list is dropped. `gemma4:12b`
asked for rocket squads 12 times out of 12 and got them twice. Told only that something was over the budget, `gemma4:e4b` often sent the same list again
with more of the cheap units. And squads lay idle in a wood while the enemy's clock on the hill ran out.

A measurement of that text would have measured nothing, so the first of the two allowed changes was made **before** it was played:

- the build rules say to write the squads first in the list;
- when squads were asked for and dropped, the model is asked again, and told what its list came to and counts that would fit. Such a try counts 300 points
  less than it costs, so a corrected one wins;
- when the enemy's clock runs, the orders text names the squad that is soonest on the hill, and how long it takes.

**What this does to the comparison:** the help with adding up is given only when squads were dropped, so the arm `none` has today's text and no such help. Points
spent are reported for both arms.

## 4. The measurement (2026-12-23): three of four criteria met

192 battles on commit `19c3d06`, as fixed in section 2. **Criterion 3 failed, and infantry on offer did not win more battles; if anything it won fewer.**

| Criterion | Needed | Found | |
|---|---|---|---|
| 1. Forces legal in the end; orders refused | 95%; at most 3% | 96 of 96; 0 of 2136 | met |
| 2. Forces with squads; forces with rifle squads that sent one at a gun, against `ambusher` | a third; half | 55 of 96; 6 of 9 | met |
| 3. Guns silenced a battle by those 9 forces | 0.5 | 0.33 (3 guns in 9 battles) | **failed** |
| 4. Wins with infantry on offer, against without | at most 10 points fewer | 31 against 38 of 96: 7.3 points fewer | met |

The paired difference is -7.3 points, 95% range +-11.3 by pair. Taken by seed it is -6.3 +-4.8, which lies below 0, but there are only 8 seeds, and 4 of them have only one model.

| Model | Wins with / without | Forces with squads (won) | Bought | Points spent with / without |
|---|---|---|---|---|
| `gemma4:e4b`, 48 an arm | 13 / 19 | 20 (6) | 40 rifles, 19 rockets | 865 / 885 |
| `gemma4:12b`, 24 an arm | 11 / 9 | 24 (11) | 9 rifles, 69 rockets | 933 / 899 |
| `nemotron-3.5-bolt:e4b`, 24 an arm | 7 / 10 | 11 (3) | 13 rifles, 20 rockets | 890 / 864 |

- By enemy, with against without, of 32: `hunter` 9 and 14, `ambusher` 14 and 16, `steady` 8 and 8.
- Forces that bought squads won 20 of 55, those that were offered them and bought none 11 of 41. The models chose, so this proves nothing about squads.
- **Rocket squads mostly wait and seldom meet a tank.** About half of their orders are `hold`. Squads put out 0.02 to 0.12 machines a battle. Squads are lost nearly only to machine guns.
- Rifle squads are sent at a place more often than at a gun.
- **Cars go with losing, in both arms:** forces with cars won 21 of 103, forces without 48 of 89. This is not about infantry and the models chose here too, but it is the largest difference in
  the whole measurement.

## 5. The second and last change to the text, and its measurement, fixed before it is played (2026-12-23)

AT rifle squads joined the catalog between the two measurements (commit `bd6acbc`), so models are offered three kinds now.

**What changed in the text,** from section 4, from a fresh review, and from two looks on old seeds (5901 to 5903, 48 battles, deciding nothing):

- Squads on hold more than 150 m from the hill's edge and from every known enemy are named, and sent to the hill. More than half of all holding squads in the measurement did that.
- Known fixed guns are named, with the rifle squads that should attack one of them together. The rules say to send rifles forward from the first round.
- Over the budget with no squad left: the dearest force that fits is told, and following that advice always counts for more than the first try. It is no longer asked
  when some of the squads got through; the old advice could cost a tank for one squad.
- Lines for AT rifles, and that rifles and rockets come first. In the first look the small models bought AT rifles nearly every time and hardly any rifles or rockets, although the
  tests show that rockets win more (80% against 52% and 58%, section 14 of the infantry plan).
- Corrected to what the engine does: no squad is sent to a hill it cannot reach in time; cover near a tank is told to a side with rockets only; when a battle ends as a stalemate.
- A tank and a rifle squad may share an order at a gun.

**The measurement:** as in section 2, with the same four criteria and numbers, both arms on this commit, played from a clone, on **seeds 5101 to 5108** for `gemma4:e4b` and 5101 to 5104 for the
other two: 96 battles an arm. Infantry on offer now means all three kinds.

- **More battles for criterion 3,** which rested on 9 forces: afterwards `gemma4:e4b` and `nemotron-3.5-bolt:e4b` play `ambusher` with infantry on offer, from both sides, on seeds 5109, 5110 and so on, a whole
  seed at a time, until at least 25 forces with rifle squads have met `ambusher` in all, or seed 5120 is played. Only the number of such forces decides when to stop, never what they
  did. These battles count for the second half of criterion 2 and for criterion 3, and for nothing else.
  **Dropped on 2026-12-23,** at the coordinator's request and with the owner's agreement, while the 192 battles were still being played and before any extra battle was played or any
  criterion had been worked out: the text ships whatever comes out, so they could not change a decision. Criterion 3 is reported with the number of forces it rests on and its margin,
  and as "not decided" if those are too few. For the other criteria a limit is missed only by more than the margin of error (`docs/coordinator.md`, "The lighter process").
- **This is the last round.** Whatever it shows, the text ships, with its flaws written down.

## 6. The last measurement (2026-12-23): models use infantry, and it did not help them win

192 battles on commit `577ba2d`, as fixed in section 5, against `hunter`, `ambusher` and `steady` as they were then, without squads of their own.

| Criterion | Needed | Found | |
|---|---|---|---|
| 1. Forces legal in the end; orders refused | 95%; at most 3% | 95 of 96; 0 of 2132 | met |
| 2. Forces with squads; forces with rifle squads that sent one at a gun, against `ambusher` | a third; half | 82 of 96; 18 of 20 | met |
| 3. Guns silenced a battle by those 20 forces | 0.5 | 1.0 +-0.6 (20 guns in 20 battles) | **not decided** |
| 4. Wins with infantry on offer, against without | at most 10 points fewer | 27 against 37 of 96: 10.4 +-13.5 points fewer | **at the limit** |

- **Criterion 3** rests on 20 forces, fewer than the 25 the process asks for, and its margin reaches just below 0.5. 18 of the 20 guns were silenced by `gemma4:e4b`; the other two models silenced 2 in 10 battles.
- **Criterion 4 is over its limit by 0.4 points.** Section 2 fixed "by the plain difference", and read that way it failed. Under the rule that came in while these battles ran, that a limit is missed only by more than the
  margin, it did not. Neither reading shows that infantry does no harm.
- **Both measurements together say it costs these models some wins:** 58 against 75 of 192, -8.9 +-8.8 points by pair (-8.0 +-8.5 by seed). The text differed a little between the two, and putting them together was decided
  afterwards.

| Model | Wins with / without | Difference, both measurements | Forces with squads (won) | Bought: rifles, rockets, AT rifles | Points spent with / without |
|---|---|---|---|---|---|
| `gemma4:e4b`, 48 an arm | 10 / 20 | -16.7 +-11.5 | 34 (7) | 48, 26, 39 | 818 / 872 |
| `gemma4:12b`, 24 an arm | 8 / 9 | +2.1 +-19.8 | 24 (8) | 17, 59, 0 | 911 / 909 |
| `nemotron-3.5-bolt:e4b`, 24 an arm | 9 / 8 | -4.2 +-17.5 | 24 (9) | 29, 44, 1 | 876 / 888 |

- **The loss is `gemma4:e4b`'s.** For the other two nothing can be told apart from chance. `gemma4:e4b` buys squads instead of tanks: 19 of its 48 forces had one tank or none (3 won), against 0 of 48 without
  infantry on offer, although the text asks for at least two. Its forces with both cars and squads won 1 of 21, and 1 of 12 in the first measurement. It also leaves 180 points unspent.
- By enemy, with against without, of 32: `hunter` 11 and 12, `ambusher` 12 and 13, `steady` 4 and 12.
- **The second text did what it was for:** squads in 82 forces instead of 55, rifle squads sent at a gun by 18 of 20 forces instead of 6 of 9, and 1.0 guns silenced instead of 0.33. That did not turn into wins.
- Squads put out 0.15 to 0.17 machines a battle and are lost nearly only to machine guns. `nemotron-3.5-bolt:e4b` still holds with 59% of its orders to rocket squads.
- The one illegal build ordered `AT rifle squad` without designing it, three times, although each refusal listed the designs there were.
- **Cars go with losing, in both arms and both measurements:** forces with cars won 40 of 185, forces without 93 of 199. The models chose, so this does not prove that cars lose battles.

**Haiku and Sonnet** played three battles each on the owner's plan (`hunter` 5904, `ambusher` 5905, `steady` 5906, side a, the same commit). Haiku won 2, Sonnet 3. Every build was legal at once, no order was refused and no
answer missed; the median answer took 5.6 and 4.0 seconds. Both always bought the force of the example, 3 medium tanks, 2 rifle and 2 rocket squads. That is too few battles for more than "it works".

**Battles to watch** (in `runs/`, not in git):

- **`battle-ai-five-rifle-squads`**, the best one (`gemma4:e4b` against `ambusher`, seed 5105): two heavy tanks and five rifle squads. One tank is lost at 0:50, the other puts out both enemy tanks, and from 3:58 to 5:48
  two rifle squads take the crews of all four guns, the last one ending the battle.
- `battle-ai-rifles-take-the-guns` (Haiku against `ambusher`): from 4:39 to 4:52 one rifle squad takes the crews of three guns. Haiku wins on points.
- `battle-ai-rockets-stop-the-clock` (Haiku against `hunter`): its tanks are gone, and from 4:20 a rocket squad on the hill keeps stopping the enemy's clock. It loses on points.

**Known flaws, shipped with the text:** infantry on offer costs the smallest model wins; it buys too few tanks; rocket squads wait more than they hunt; models copy the example force.

## 7. Handoff

- Stage 3 is done and there is no further round. Rules and interfaces: [battle-contracts.md](battle-contracts.md), section 11, and [battle-infantry-contracts.md](battle-infantry-contracts.md).
- **These numbers are for commit `577ba2d`.** Branch `claude/infantry-commanders-e46b48` gives the other scripted commanders squads, ends a battle sooner when nobody can drive, and changes two lines of the text. Battles
  played after it is merged cannot be compared with these.
- To play such a comparison again: `tools/battle/play.py`, with and without `--no-infantry`, on the same seeds, then `report.py --table`. Seeds used so far: 3001 to 3008, 3999, 4001 to 4004, 5001 to 5008, 5101 to 5108, 5901 to 5906, 5911.
- If the text is ever taken up again, begin with the build: at least two tanks before any squad, held to by the check of a build and not only asked for. The orders are the smaller problem.

## 8. A rule of two tanks before any squad: looked at, not built (2026-12-23)

18 battles on commit `1232264`, where the scripted enemies have squads too: `gemma4:e4b` on seeds 6001 and 6002, `gemma4:12b` on 6001, against `hunter`, `ambusher` and `steady`, both sides.
Fixed beforehand: the rule is worth building if a quarter or more of `gemma4:e4b`'s forces have fewer than two tanks.

- **It was 2 of 12, so there is no rule.** One of the two won. In section 6 it was 19 of 48, so this may partly be chance; but there, too, two tanks helped little: 3 of 19 won with fewer, 7 of 29 with two or more.
- `gemma4:e4b` won 2 of 12 and `gemma4:12b` 1 of 6. Too few battles to say how much harder the new enemies are.
- **Cars go with losing here as well:** `gemma4:e4b` won 0 of 7 with cars and 2 of 5 without. Still no proof that cars are the cause.
- Squads put out 2 machines and silenced no gun in the 18 battles.
