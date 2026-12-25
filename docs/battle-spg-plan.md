# Battle mode: guns without a turret

A plan for the first faction's tank destroyer and assault gun, written 2026-12-23. The coordinator's pick while the owner works on the second faction.
**Both are in the game since 2026-12-24: rules and parts fitted to the final drawings, and measured (section 6). The destroyer has a loader since the owner's decision of 2026-12-24. `ambusher` brings two destroyers (battle-commanders-plan.md, section 7); no scripted commander brings an assault gun. AI commanders are told how they aim (section 7) and shown one of each when they design (section 8), and told of a force that fits when theirs did not (section 9). Battles show them as drawn.** The drawings are `destroyer.js` and `assault.js`; what they are is in [battle-factions.md](battle-factions.md).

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
  together ([battle-contracts.md](battle-contracts.md) 3.2). The destroyer has four men: the driver in the hull, and gunner, commander and loader in the casemate. The drawings show no machine gun on either, so they have none and fight squads with HE alone.
- **Aiming** (7.4), and the two exceptions for a casemate that is hit (6.2).
- **Old battles:** all 108 of `fixed.py` are byte-identical, after the engine and again after the review's fixes.
- **`tools/battle/casemates.py`** plays the measurements below. The orders for destroyers live there, because `ambusher` stayed as it was then; since it brings destroyers itself, those arms are only in commit e699009.

### The tank destroyer: with a loader it does its job, without one it is level with the guns at best

`ambusher` against the other four, both sides, the same 30 battlefields (seeds 20001 to 20030): 240 battles each. A force may have only 4 designs and 8 units, so
destroyers and fixed guns cannot stand side by side without giving up a kind of squad. So two destroyers with the long 75 mm and a third rifle squad took the place of the three guns.

| Force | Won | Enemy points put out for each point spent on the guns or destroyers | Of these lost |
|---|---|---|---|
| Three fixed guns, as today | 43% +- 6 | 0.77 +- 0.10 | 0.65 of 3 |
| Two destroyers without a loader that move on after they have fired | 35% +- 6 | 0.64 +- 0.09 | 1.22 of 2 |
| Two without a loader that stay where they are | 40% +- 6 | 0.83 +- 0.10 | 1.11 of 2 |
| Two that move on, with a loader | 40% +- 6 | 0.87 +- 0.11 | 1.10 of 2 |

- **Moving on costs more than it gives.** Compared battle by battle, those that stay put out 0.19 +- 0.10 more. Loading takes 12 seconds without a loader, and the move takes shots away (4.4 a battle against 5.5).
- **Against today's guns** the moving ones without a loader were at the edge of the margin: 8 +- 8 points fewer battles won and 0.13 +- 0.13 less put out. On fresh battlefields (below) they were level.
- **A loader makes up for the move:** 0.23 +- 0.11 more than without one. On these battlefields that made them as good as the guns, and `ambusher` won no more than today (-3 +- 8).
- **8 degrees down instead of 6 changes nothing** (-0.02 +- 0.04; 120 battles).
- Also tried without a loader, and worse than today's guns: three destroyers with the 50 mm, for the same points as the guns. They won 15 +- 11 points less and put out about half as much. With these three, lying nearer to the hill, or
  staying behind when the last tank is lost, made no difference. (Those two were played before the review's fixes.) The tool no longer has the arms with the 50 mm, with 8 degrees, or without a loader and standing still.

The coordinator then played 15 fresh battlefields (seeds 20101 to 20115), 120 battles each, with the moving destroyers:

| Force | Won | Against today's guns | Put out for each point, against today's guns |
|---|---|---|---|
| Three fixed guns, as today | 32% +- 8 | | |
| Two destroyers without a loader | 35% +- 8 | +3 +- 10 | -0.05 +- 0.16 |
| Two destroyers with a loader | 42% +- 9 | +10 +- 11 | +0.23 +- 0.20 |

So with a loader they put out at least as much as the guns on both sets of battlefields, and more on the fresh ones. Whether `ambusher` also wins more is not settled: -3 +- 8 and +10 +- 11.
Two rounds of tuning were used, and `ambusher` stayed as it was for now. Later that day it got destroyers after all, with thicker tanks and better behaviour: battle-commanders-plan.md, section 7.

### The assault gun: with a thick front at least as good as a medium tank at its job

Three machines behind four rifle squads attack three fixed guns, four rifle squads and a rocket squad that stay where they are; 120 battles each (seeds 20001 to 20060).

| Three of | Points each | Won | Guns beaten | Squads beaten by the machines | Machines lost |
|---|---|---|---|---|---|
| Medium tank, long 75 mm | 242 | 74% +- 8 | 1.99 | 1.48 | 1.31 |
| Assault gun, 120 mm front | 235 | 80% +- 7 | 2.09 | 1.27 | 0.96 |
| Medium tank, short 75 mm | 213 | 67% +- 8 | 1.95 | 1.29 | 1.31 |
| Assault gun, 80 mm front | 211 | 61% +- 9 | 1.73 | 1.05 | 1.58 |

- With the thick front it equals the medium tank: the whole side beat 0.09 +- 0.15 more guns and 0.17 +- 0.34 fewer squads, and won 6 +- 9 points more often. It lost 0.35 +- 0.21 fewer machines.
- On 60 fresh battlefields (the coordinator, seeds 20101 to 20160) it was somewhat better than that: it won 81% +- 7 against the medium tank's 70% +- 8, which is 11 +- 9 points more. The whole side beat 0.22 +- 0.18 more
  guns and 0.10 +- 0.35 more squads, and 0.98 machines were lost against 1.30. So it is better against guns there, and no different against squads.
- With the 80 mm front it is weaker than a tank of the same price: 0.23 +- 0.19 fewer guns. On the fresh battlefields it won 60% +- 9.
- The 120 mm front is a commander's choice of plates, not a rule.
- Against squads the tank's machine gun does what the 105 mm does. Two light tanks from two sides usually beat a lone assault gun.

### With the sizes of the final drawings

Both were then redrawn, and hulls, casemates, men, ammunition and the 105 mm's length follow the new drawings; `test_battle_casemates.py` compares them with `SIZES`. All numbers above are from before that.

| | Before | Now |
|---|---|---|
| Destroyer's casemate, length x width x height; muzzle ahead of the hull's middle | 2.70 x 2.60 x 0.69 m; 4.20 m | 2.60 x 2.46 x 0.73 m; 4.10 m |
| Assault gun's, the same | 2.85 x 2.95 x 0.76 m; 3.58 m | 3.00 x 3.40 x 0.88 m; 3.52 m |
| Price: destroyer; assault gun with 120 mm and with 80 mm in front | 136; 235, 211 | 136; 245, 218 (more plate) |

The destroyer's rounds are now a narrow rack along the right wall, and its driver sits below the deck. The same battlefields as the coordinator's, 120 battles each:

| | Won before | Won now | Now, against what it would replace |
|---|---|---|---|
| Two destroyers that move, in `ambusher`'s force | 42% +- 9 | 42% +- 9 | +9 +- 11 against three fixed guns (32%); put out for a point +0.19 +- 0.19 |
| Three assault guns with 120 mm in front, attacking | 81% +- 7 | 80% +- 7 | +10 +- 8 against medium tanks (70%); +0.09 +- 0.17 guns, +0.04 +- 0.31 squads; 1.05 machines lost against 1.30 |

Neither moved by more than its margin. The assault gun still wins more often than the tank, but that it beats more guns no longer shows.

The one with thinner plates (80/30/20, 218 points) was played again on the same 60 battlefields, 120 battles: it won 67% +- 8, which is 3 +- 9 points less than the medium tank for 242 and 13 +- 8 less than the
one with 120 mm. The tank with the short gun, for about the same price, was not played again. The enemy in all these attacks is the smaller force (627 points against 874 to 955), has no tanks and stays where it is.

**Against tanks the assault gun is as weak as it should be.** With `hunter`'s orders, against the other four and with no squads on either side (`casemates.py duel`, seeds 20101 to 20115, 120 battles each), four medium tanks won 72% +- 8, two of them
with two assault guns (120 mm in front) 35% +- 9, which is 37 +- 11 points less. The assault guns put out 0.14 +- 0.05 for each point they cost, the tanks beside them 0.54 +- 0.09. The thick front does not make it too strong.

**What still differs from the drawings:**

- A gun is on the middle line of its casemate: the destroyer's 0.09 m lower than drawn, the assault gun's 0.08 m higher and 0.16 m further left.
- A casemate is one upright box. The destroyer's walls fall to 1.34 m at the tail and its cheeks sweep back; the box is 1.78 m high all along and its front stands at the gun's pivot, up to 0.3 m behind the foot of the plate.
- The assault gun's hull box is 1.2 m high from nose to tail. The nose is drawn 0.15 m lower and the engine deck 0.1 m higher.

### What a fresh review found

- **Fixed:** between two enemies the hull swung back and forth and the gun never fired; it turned its side to a known gun for men that it could not hit; a destroyer on its way took out its AP for men and drove on before the HE was in;
  the new catalog fields were not checked; the parts list claimed a machine gun for every tank; several tests would have passed with the rule broken. All numbers for these vehicles in the tables are from after these fixes.
- **Left, small:** within 25 m of men, or with a 20 or 37 mm gun, they can do nothing to them (now in the contract). Rocket squads that stalk one think that its gun comes round more slowly than it does (`stalk.py`, `longest`).
- **Mended in stage 3 (section 7):** while it gave orders an AI commander was not told that these guns only point ahead, and "move: drive there firing on the way" is not true of them.
- **An old flaw in tanks:** a medium tank between two weaker enemies can also waver without firing, at some angles. Curing it changes the fixed battles, so it is a task of its own.

### The viewer (built 2026-12-24)

Both are drawn in battles from their drawings, with crew, hit marks, damage and the four looks of a lost machine ([battle-contracts.md](battle-contracts.md) 9.2). The shapes are as drawn (`check.py` finds no vehicle drawn differently).

- `casemates.js` puts a drawing on a `Machine3D`, by hull id, and moves its men. `destroyerPlate` and `assaultPlate`, beside the drawings, put a hit on the engine's boxes on to the drawn plate.
- A blown-up one stays in one place: the assault gun's roof splits and stands open and its side plates burst; the destroyer's walls turn outwards and its right one lies flat beside it.
- `replay.js` and `effects.js` take a turret off only if the `explode` event's `turret` is not null.
- `tests/battle_casemate_check.mjs` looks at both, in a battle in which both kinds blow up.

**Still weak:** the selected-unit panel draws the casemate's hit box as it draws a turret, turning with the gun. Plate thickness and track width follow the drawing, not the design's. Burnt and knocked out differ by soot and paint only, as on other machines.

### What the owner decided (2026-12-24)

| Question | Decision |
|---|---|
| A loader, a fourth man, for the destroyer? | Yes, if it makes sense and does not break the balance. The fresh battlefields show that it does not, so it is in the parts, at the same price |
| A thick front for the assault gun? | It is drawn with one, if that does not break the balance. It does not. Commanders still choose the plates |
| A machine gun for the assault gun? | No |
| When do the parts go into `main`? | When both drawings are done, not before. Merged on 2026-12-24, with the owner's yes to how both look in battle |

8 degrees down for the destroyer's gun was not taken up: it changed nothing.

## 7. What AI commanders are told, and what they did with them (2026-12-24)

### The words

The build rules already said that such a gun points only a few degrees to each side. The orders are asked for in calls of their own, which knew nothing of it.
Now a line stands below the machines of a side that has one in the fight. For two destroyers (a3, a4) and an assault gun (a5), a4 with a broken track:

> No turret: a3, a4 (gun points at most 12 degrees to each side, no machine gun), a5 (gun points at most 10 degrees to each side, no machine gun). To aim further the
> whole machine has to stand and turn. It does that by itself where it holds, and on its way only with "attack"; on its way with any other order it fires only at what
> lies ahead. With no enemy in sight it faces where "face" says. On its way a3 or a4 hardly ever stops for a squad that is not its "target". Cannot turn any more: a4.

- Any other side is told word for word what it was told before: a test holds that, and 98 texts of four scripted battles were compared with the old code.
- The last sentence but one came from a fresh review: a destroyer sent to a place drives past infantry, because AP is in the gun. The review tried the other statements in small battles and found them true.
- `play.py --casemates` gives a model a set force: two medium tanks, two destroyers with the long 75 mm, an assault gun with 80 mm in front (974 points).

### Nobody buys them

None of the four local models brought one in 8 battles, nor in 40 builds asked for without a battle (10 each). `gemma4:e4b` drew up an assault gun in two of those, but none took the field.
The build text then showed neither among its examples and said nothing of how they did in test battles, as it does of tanks, cars and squads. Section 8 tries that.

### With a force that has them

16 battles, each model on both sides against `hunter` and `steady` on one battlefield (seed 5002). That is enough to see what they do, not how good they are.

| Model | Won | Destroyers lost | Time a destroyer was ahead of every tank |
|---|---|---|---|
| `qwen3.5:9b` | 3 of 4 | 5 of 8 | 53% |
| `gemma4:e4b` | 2 of 4 | 3 of 8 | 0% |
| `nemotron-3.5-bolt:e4b` | 2 of 4 | 3 of 8 | 13% |
| `gemma4:12b` | 0 of 4 | 7 of 8 | 63% |

- **No order was refused**, of 372, and no answer was missed.
- **Destroyers are led differently from tanks.** Of their orders 42% were "hold", mostly with "face", and 33% "attack"; of the tanks' 18% and 68%. Only 7% were "move". Two models keep them behind to cover
  the hill, as their plans say; the other two send them ahead, and lost 12 of 16 against 6 of 16.
- **They seldom stand turned the wrong way.** Of the time a destroyer that could still turn stood with an enemy machine in sight, the nearest one was more than 12 degrees off its nose for 19%, and more than 60 degrees off for 1% (assault gun: 20% and 4%).
  Of 86 orders to hold with a "face", 76 faced within 45 degrees of the nearest enemy machine.
- **Attacks by name** went mostly at squads: 23 of 31 for destroyers, 32 of 37 for the assault gun.
- **What they put out for each point they cost:** destroyers 1.01, the tanks beside them 0.38, the assault gun 0.26. It fired 29 shots in 16 battles.

### Still weak

- No model bought one of its own accord (but see section 8).
- Nobody played the same battles without the new line, so what they do well may not be due to it.
- Destroyers that could no longer drive were sent somewhere four times, though the text says twice that they cannot.
- One battlefield, two opponents, and a force without squads.

## 8. Examples of both in the build text (2026-12-24)

### The words

The build text shows one of each among its examples, with the plates that were measured (136 and 245 points), and says after the lines on cars and squads:

> In test battles 2 tank destroyers like the one above, beside 2 medium tanks and infantry, lay in wait and moved to another place after firing. They put out at least as much of the enemy
> for their points as 3 fixed guns in their place, and that side won 4 in 10 with either. They are thin and open: more than half of them were lost, against 1 in 5 of the guns.
>
> In test battles 3 assault guns like the one above with 4 rifle squads won 8 in 10 against a smaller force of fixed guns and squads that stayed where it was and had no tanks. 3 medium tanks in
> their place won 7 in 10, and assault guns with thinner plates (80/30/20) no more than those. Against forces with tanks even the thick ones are weak: without squads on either side, 2 of them and
> 2 medium tanks won 1 in 3; 4 medium tanks and no assault gun won 7 in 10.

A fresh review of a first version led to this one, before any answer with the new text was asked for. The first did not say that the enemy of the 8 in 10 was small, had no tanks and stood still, gave a
number for the thinner plates from before the final sizes, and left out what share of its battles the side with destroyers won.

### Perhaps designed more often, still seldom fielded

80 builds without a battle for each text: four local models, 10 battlefields (seeds 5101 to 5110), both sides.

| Builds, of 80 | Old text | New text | Difference, in points of a hundred |
|---|---|---|---|
| Designed either vehicle | 6 | 13 | +9 +- 10 |
| Fielded either | 3 | 6 | +4 +- 7 |
| Fielded a tank destroyer | 2 (3 vehicles) | 4 (7 vehicles) | |
| Fielded an assault gun | 1 (2 vehicles) | 3 (5 vehicles) | |
| Every design of the final answer legal | 80 | 79 | |
| Every machine and squad of the first answer had a legal design | 78 | 76 | |

- **Neither difference is settled**, and the old text was not at zero this time, as it was in the 40 builds of section 7. As some do buy them, the text was not reworded to sell them better.
- **By model**, builds that fielded one, old and new: `qwen3.5:9b` 2 and 4, `gemma4:e4b` 1 and 1, `gemma4:12b` 0 and 1, `nemotron-3.5-bolt:e4b` 0 and 0 (it designed an assault gun three times).
- **Of nine final answers with assault guns in the force, six had none on the field** (with the old text two of three). They stood last in the list, behind machines that already used up the 1000 points or
  the 8 places, and what is over is dropped from the end; one was too heavy as well. The text says so, and the models add up badly all the same.
- **Designs:** all five builds with a destroyer gave it the long 75 mm, against one of three before; too few to say more. Seven of ten assault guns had the example's plates, but so had two of three
  with the old text, which showed no example.
- **What they replace does not show clearly.** Tanks stayed the same (2.50 and 2.46 a force). There were fewer cars (1.33 and 0.96, -0.36 +- 0.42) and more rifle squads (1.13 and 1.43, +0.30 +- 0.38). Four forces had no tank,
  against two before; three of those four had these vehicles instead.

### 24 battles: no difference to be seen

12 with each text on the same battlefields, sides and opponents, chosen beforehand: each model against `hunter` (seed 5201), `ambusher` (5202) and `steady` (5203).

| | Old text | New text |
|---|---|---|
| Won | 2 of 12 | 2 of 12 |
| Points left, less the enemy's | -508 | -354 (+155 +- 418) |
| Forces with either vehicle | 0 | 1 |
| Orders refused; answers missed | 0 of 436; 0 | 0 of 528; 0 |

The difference in wins is 0 +- 27 points, so these battles rule out neither a gain nor a loss, and only one of them had such a vehicle in it (`nemotron-3.5-bolt:e4b` listed two assault guns in another and lost them to the budget). There `qwen3.5:9b` brought one destroyer, with the short 75 mm, kept it back for five rounds, and sent it
at the hill alone as the last of its five cars was lost. Two tanks put it out at 3:29. It never fired.

### Still weak

- Whether buying them helps or harms a model is not known: 6 builds and 1 battle say nothing about it.
- A model that planned with assault guns often fights without them, and its plan still speaks of them. It is asked again only if much of the budget is left, and that alone does not cure it:
  three of the six were asked again, and `nemotron-3.5-bolt:e4b` twice made the same mistake three times. Squads have a rule that names a force that would fit (`squads_cut`); these vehicles have none.
- The models do not follow the numbers closely: destroyers were bought beside scout cars alone, and assault guns beside rocket squads without rifles, which nobody measured.
- The new lines make the build text about 1200 characters longer, an eighth more than before.

## 9. A force that would fit, for vehicles too (2026-12-24)

### What was built

A side that asks for a vehicle and gets none of it, because its list is over 1000 points or 8 units, is now told as a side that lost its squads always was: what it asked for and what that adds up to,
which designs would not take the field, and the dearest force that would fit with at least one of each. It is asked again for that alone, within the same three calls. One function does it for vehicles
and squads (`force_cut` in `briefing.py`, before `squads_cut`); the rule is in [battle-contracts.md](battle-contracts.md), 11.3. What a side reads that lost only its squads is the same word for word.

### Fixed before anything was played

- **Arms:** 80 builds with the hint on seeds 5101 to 5110, both sides, four local models. Without it: the 80 builds with the new text of section 8. Every Python file of the game in that copy is the same as in `main` at `e699009`,
  so a model's first question is the same in both arms.
- **Main number:** of the builds whose first answer lost a whole design (the ones `force_cut` speaks of), how many have every design it lost on the field in the end. A design counts by its name, or by its kind if the first force had none of that kind.
- **It passes if** (1) at least half of them do, and the gain over the arm without the hint is larger than its margin; (2) over all 80 builds the points used are not lower by more than 50 a force; (3) forces without any tank, tank destroyer or assault gun
  are not more by over 4; (4) at least 76 final answers have only legal designs. Tanks, cars and squads a force, calls and seconds are reported.
- **24 battles** with the hint, to see that nothing is broken: 12 as in section 8 (seeds 5201 to 5203, `hunter`, `ambusher`, `steady`), beside the 12 of that section without it, and 12 on seeds 5204 (`raider`), 5205 (`combined`) and 5206 (`hunter`). They do not decide who wins more.
- At most two rounds of changes to the words.

### Builds: what was dropped comes back

| | Without the hint | With it |
|---|---|---|
| First answers that lost a whole design, of 80 | 27 | 26 |
| ... with all of it on the field in the end | **1 of 27** (4%) | **25 of 26** (96%); +92 +- 10 points of a hundred |
| ... counting only those that lost a vehicle | 1 of 27 | 20 of 21 |
| ... that lost a tank destroyer or an assault gun | 0 of 6 | 9 of 9 |
| Final forces that still lack a whole design, of 80 | 26 | 3 |
| Points used a force, all 80 | 882 | 926 (+44 +- 30) |
| Forces without tank, tank destroyer or assault gun | 1 | 3 (none of the three lost a design in its first answer) |
| Final answers with only legal designs | 79 | 78 |
| Calls a build | 1.41 | 1.64 (+0.23 +- 0.20) |
| Seconds a build | 24 | 29 (+5 +- 3) |

**All four conditions are met.** The words were not changed after the first try.

- **Five of the 26 had lost only squads**, which the old rule for squads covers too. The arm without the hint happened to have none of those, so the row for vehicles is the fair one.
- **23 of the 26 sent just the force that was named**, one of them with a design under another name. So what the hint names is what plays: the dearest force that fits, not one the model weighed. Replayed on the saved first answers of section 8, both texts, it speaks
  in 40 of 160 and could always name a force.
- **What had to go:** over all 80 forces nothing clearly: tanks 2.46 and 2.40, squads 2.73 and 2.70, cars 0.96 and 0.99 a force. Among the 26, 9 ended with fewer tanks than their first try put on the field and 9 with fewer squads; none lost all
  its tanks or all its squads. They used 959 points, their first tries 869. Five used 4 to 56 points less than their first try.
- **Tank destroyers and assault guns** stood in 14 of the 80 forces, against 6. The first answers asked for them more often by chance as well, but none that asked for one in the end was without; before that were 5.
- **Of the 3 final forces that still lack a design**, one is the 26th, below. In the other two (`gemma4:e4b`, 5106 a and 5110 b) a try with nothing dropped was there, but one that was cut put more points on the field and counted more.
- **The one that did not get everything back**, `gemma4:e4b`, sent wrong counts twice more with the right ones in front of it.

### 24 battles: nothing broken

No answer missed, no order refused of 790. Ten of the 24 first answers lost a whole design; nine got it back.

| The 12 battles of section 8 again | Without the hint | With it |
|---|---|---|
| Won | 2 of 12 | 3 of 12 (+8 +- 42 points of a hundred) |
| Points left, less the enemy's | -354 | -485 (-132 +- 560) |

Of the other 12 (`raider`, `combined`, `hunter`) two were won. That says nothing about who wins more often. The run stopped once, after 22 battles, because the Ollama server did not answer for some seconds; the last two were played after that.

Worth watching: `gemma4-e4b-cars-foot-ambusher-b-5202`, 0:30 to 1:40. The first answer listed three heavy tanks and lost both assault guns. The second brought both, with one heavy tank. They drove onto the hill together, the heavy tank and one assault gun
were lost there, and the other held it alone until the clock ran out.

### What a review changed, and what is left

- **Changed:** a side that took the named force can be asked a third time, if more than 150 points are left, and could then lose the design again and play that. A try that was cut now counts less than the cheapest force the side was offered so far, not only
  its own. This was changed after the 80 builds and before the battles; it picks the same try in every one of the 240 saved builds.
- **Left as it is:** a later try can win that gave the dropped design up and costs less, by up to 224 points in made-up lists, seldom over 100. It did not happen in the 80 builds.
- **Left as it is:** a cut try can win over a legal one with fewer points that was sent before any force was named, or over a named force that is cheaper than the one named first. The first happened in 2 of the 80 builds (above), the second in none.
- **Left as it is:** if a design was refused as well (3 of 96 tries), the sums in the hint leave it out and the hint does not say again to correct it; the reason stands above it. Changing it would have meant words that were not measured.
- Whether forces chosen this way win more is not known. A nearly full force (975 points) is also asked again when one scout car was dropped, and would give up a squad or a tank for it. That follows from the rule and was not measured by itself.
