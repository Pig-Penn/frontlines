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
