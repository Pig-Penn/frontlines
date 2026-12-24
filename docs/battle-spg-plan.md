# Battle mode: guns without a turret

A plan for the first faction's tank destroyer and assault gun, written 2026-12-23. The coordinator's pick while the owner works on the second faction.
**The rules and parts of both are built, on a branch, and measured (section 6). No commander uses them:** as drawn, neither beats what it would replace. Both are finished drawings (`destroyer.js`, `assault.js`); what they are is in [battle-factions.md](battle-factions.md).

## 1. What a trial showed

Tried in a copy outside the repository, with suggested numbers: 720 quick battles, no errors.

**The rule is small.** The physics already keeps a gun within an arc, as on fixed guns, and a crew already aims with the hull when a turret is jammed. What was
missing took about 25 lines in `crew.py`: the driver turns the hull until the gun can reach, the gunner does the rest. With it seven destroyers fired 3.6 shots a battle, without it 2.8.

**The numbers are not good enough.** Both are weaker than the tanks and guns they replace, everywhere they were tried:

| With `hunter`'s orders, no squads (40 battles each, good to about 15 points) | Won |
|---|---|
| 4 medium tanks, for comparison | 55% |
| 7 tank destroyers (135 points each, a medium tank costs 242) | 22% |
| 2 medium tanks and 3 destroyers | 30% |
| 4 assault guns with the 105 mm (214 each) | 5% |
| 2 medium tanks and 2 assault guns | 20% |

| In `ambusher`'s force (80 battles each, good to about 11 points) | Won |
|---|---|
| As it is | 45% |
| Destroyers in place of the fixed guns, standing where those stand (one squad fewer, for the price) | 16% |
| Destroyers in place of its tanks | 23% |
| Assault guns in place of its tanks | 28% |

These forces had borrowed orders: no commander knows yet how to use such a vehicle. Not measured: what the assault gun does to squads and fixed guns, which is its job.

## 2. What each is for

| | Job | Weak | How we see that it does it |
|---|---|---|---|
| **Tank destroyer** | The long 75 mm gun for about half a tank's price. Lies in wait, fires, and moves to another place, which a fixed gun cannot | Thin and open: rifles, shells and any flank | Puts out at least as much for its points as the fixed gun it stands in for |
| **Assault gun** | Thick front and a big shell: goes ahead of the men against squads and fixed guns | Its gun fails against a tank's front; helpless from the side | With it, more squads and guns are beaten than with a medium tank for the same points |

If one cannot be made to do its job in two rounds of tuning, it stays out of the game and this page says why.

## 3. How it works

- **Parts:** two hulls, each with the one casemate it is drawn with, and a 105 mm short gun that only the assault gun takes. Commanders choose plates, engine and, on the destroyer, any gun up to 75 mm.
  Turrets and hulls that belong together need a way to say so in the catalog. The second faction needs the same one later.
- **Aiming:** as in the trial. It cannot fire to the side, and it gives up its thick front when it turns.
- **Hits:** the casemate is hit as a turret box. It must not fly off or jam as a turret does; both are small exceptions.
- **Old battles:** nothing changes for machines with a turret. `fixed.py` must stay at 108 of 108 without being recorded again. The AI's parts list grows, so its texts change, and the test that pins them is renewed on purpose.
- **Viewer:** the two drawings get hit marks, damage and wrecks. That needs their files, which belong to the design session, so the owner agrees the handover first.

## 4. Stages

Each is a session of its own on a branch, and comes to the owner before `main`.

| Stage | What is built | What you watch |
|---|---|---|
| **1. The tank destroyer** | Contract, parts, aiming; the drawing in battle, simple when lost; `ambusher` learns to use it | An ambush that moves on after it has fired |
| **2. The assault gun** | Its parts and the 105 mm; one scripted commander sends it ahead of the men | An attack on guns and squads |
| **3. Finish** | Hit marks and wrecks for both, with a full review of the models; what AI commanders are told | Pictures of the wrecks, and a few battles of local models |

**Measuring:** 100 to 150 battles an arm, the same battlefields before and after. `ambusher` wins 38% today and is one of the two weakest, so a destroyer that does its job should help it. It must not fall.

## 5. Needed from the owner

The handover of `destroyer.js` and `assault.js`: their shapes stay as they are from then on, and the sessions of this plan may name parts and add damage in those two files.

## 6. What was built and measured (2026-12-24)

### Built

- **Parts:** the hulls `tank_destroyer` and `assault_gun`, the turrets `open_casemate` and `closed_casemate`, and the gun `105s`. Lists in the catalog say what belongs
  together ([battle-contracts.md](battle-contracts.md) 3.2). The drawings show no machine gun on either, so they have none and fight squads with HE alone.
- **Aiming** (7.4), and the two exceptions for a casemate that is hit (6.2).
- **Old battles:** all 108 of `fixed.py` are byte-identical, after the engine and again after the review's fixes.
- **`tools/battle/casemates.py`** plays the measurements below. The orders for destroyers live there, because `ambusher` stays as it was.

### The tank destroyer: as drawn it does not do its job

`ambusher` against the other four, both sides, the same 30 battlefields (seeds 20001 to 20030): 240 battles each. A force may have only 4 designs and 8 units, so
destroyers and fixed guns cannot stand side by side without giving up a kind of squad. So two destroyers with the long 75 mm and a third rifle squad took the place of the three guns.

| Force | Won | Enemy points put out for each point spent on the guns or destroyers | Of these lost |
|---|---|---|---|
| Three fixed guns, as today | 43% +- 6 | 0.77 +- 0.10 | 0.65 of 3 |
| Two destroyers that move on after they have fired | 35% +- 6 | 0.64 +- 0.09 | 1.22 of 2 |
| Two destroyers that stay where they are | 40% +- 6 | 0.83 +- 0.10 | 1.11 of 2 |
| Two that move on, with a loader (not as drawn) | 40% +- 6 | 0.87 +- 0.11 | 1.10 of 2 |

- **Moving on costs more than it gives.** Compared battle by battle, those that stay put out 0.19 +- 0.10 more. Loading takes 12 seconds without a loader, and the move takes shots away (4.4 a battle against 5.5).
- **Against today's guns** the moving ones are at the edge of the margin: 8 +- 8 points fewer battles won and 0.13 +- 0.13 less put out. No force and no order that was tried made `ambusher` better than it is.
- **A loader makes up for the move:** 0.23 +- 0.11 more than without one. Then they are as good as the guns, not better, and `ambusher` still wins no more (-3 +- 8).
- **8 degrees down instead of 6 changes nothing** (-0.02 +- 0.04; 120 battles).
- Also tried, and worse than today's guns: three destroyers with the 50 mm, for the same points as the guns. They won 15 +- 11 points less and put out about half as much. With these three, lying nearer to the hill, or
  staying behind when the last tank is lost, made no difference. (Those two were played before the review's fixes, and are not in the tool.)

Two rounds of tuning were used. By the rule in section 2, `ambusher` was therefore not changed.

### The assault gun: as good as a medium tank at its job, not better

Three machines behind four rifle squads attack three fixed guns, four rifle squads and a rocket squad that stay where they are; 120 battles each (seeds 20001 to 20060).

| Three of | Points each | Won | Guns beaten | Squads beaten by the machines | Machines lost |
|---|---|---|---|---|---|
| Medium tank, long 75 mm | 242 | 74% +- 8 | 1.99 | 1.48 | 1.31 |
| Assault gun, 120 mm front | 235 | 80% +- 7 | 2.09 | 1.27 | 0.96 |
| Medium tank, short 75 mm | 213 | 67% +- 8 | 1.95 | 1.29 | 1.31 |
| Assault gun, 80 mm front | 211 | 61% +- 9 | 1.73 | 1.05 | 1.58 |

- With the thick front it equals the medium tank: the whole side beat 0.09 +- 0.15 more guns and 0.17 +- 0.34 fewer squads, and won 6 +- 9 points more often. It lost 0.35 +- 0.21 fewer machines. The goal, more than a medium tank, is not reached.
- With the 80 mm front it is weaker than a tank of the same price: 0.23 +- 0.19 fewer guns.
- Against squads the tank's machine gun does what the 105 mm does. Two light tanks from two sides usually beat a lone assault gun.

### What a fresh review found

- **Fixed:** between two enemies the hull swung back and forth and the gun never fired; it turned its side to a known gun for men that it could not hit; a destroyer on its way took out its AP for men and drove on before the HE was in;
  the new catalog fields were not checked; the parts list claimed a machine gun for every tank; several tests would have passed with the rule broken. All numbers for these vehicles in the tables are from after these fixes.
- **Left, small:** within 25 m of men, or with a 20 or 37 mm gun, they can do nothing to them (now in the contract). Rocket squads that stalk one think that its gun comes round more slowly than it does (`stalk.py`, `longest`).
- **Left for stage 3:** while it gives orders an AI commander is not told that these guns only point ahead, and "move: drive there firing on the way" is not true of them.
- **An old flaw in tanks:** a medium tank between two weaker enemies can also waver without firing, at some angles. Curing it changes the fixed battles, so it is a task of its own.

### What the viewer needs

A battle with both was watched in it. Nothing breaks, and both are drawn as tanks: the destroyer as a light one with an open turret, the assault gun as a medium one. Before they can be played:

- `machines.js` and `tanks.js` (`styleOf`): use the two drawings, by hull id. Their upper part turns a few degrees with the gun; in the drawings only the gun should.
- `replay.js`, where it handles `explode`: it always takes the turret off. It should do so only if the event's `turret` is not null. Until then a destroyed casemate lies beside the wreck and is back at the end of the round,
  and `tests/battle_replay_check.mjs` fails on such a battle.
- `effects.js`, two places: it throws a turret even if `turret` is null.
- `wrecks.js`: a blown-up wreck shows an open turret ring.
- The 105 mm's muzzle is about half a metre further forward in the engine than in the drawing; the gun's `length` can be set when the drawing is final.

### For the owner to decide

| Question | Advice |
|---|---|
| Give the destroyer a loader, a fourth man? | Yes, if it is to be in the game. It is the one change that helped, and the drawing needs one more man |
| Let the gun point 8 degrees down? | No need; it changed nothing |
| Bring the parts into `main` now? | Not yet. AI commanders would be offered two vehicles that are no better than what they have, and the viewer would draw them wrongly. Merge together with the two drawings |
| The assault gun | Keep it, with a thick front, as another way to do a medium tank's job. A machine gun on its roof is the first thing to try if it should be better against squads |
