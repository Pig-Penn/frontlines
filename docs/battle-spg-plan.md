# Battle mode: guns without a turret

A plan for the first faction's tank destroyer and assault gun, written 2026-12-23. The coordinator's pick while the owner works on the second faction.
**Nothing is built.** Both are finished drawings (`destroyer.js`, `assault.js`); what they are is in [battle-factions.md](battle-factions.md).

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
