# Battle mode: field works, planes and boats

The owner asked for three things on 2026-12-24: fortifications on the map (sandbags, trenches, bunkers "etc."),
an air component and a naval component, "with total freedom" over order, design and how the work is split. This is the
coordinator's plan. Exact formats and rules go into the battle contracts when a stage is built; where
the two differ, the contracts hold. The choices here are the coordinator's, not the owner's; any of them can be changed.

## 1. What holds for all three

- **Order: field works, planes, boats.** Works need the least new physics and give the infantry and the guns something to
  fight for. Planes need a flight model and anti-aircraft guns. Boats need water, and gain from both of the others.
- **Rules are built one after the other,** because all three touch the same modules. Drawings go ahead beside them: they are new
  modules of their own and are shown in the showroom until the rules arrive.
- **Each is a part of a battle that can be switched off,** and is written in the battle's files. A battle without it plays exactly
  as before, so the 108 battles of `tools/battle/fixed.py` are kept as they are, and a few battles with it are added beside them.
  Old recordings open as before.
- **On by default once it is worth watching:** works and planes in new battles, water only on a battlefield that is asked for (section 4).
- **Something to watch before the numbers.** Each stage gives a battle to look at before it is tuned. 100 to 150 battles
  an arm, two rounds of tuning at the most.
- **The first faction's look and names for everything.** The second faction is on hold.
- **Each stage is one merge into `main`** that can be undone by itself, after a fresh review, the whole suite and the fixed battles.

## 2. Field works

They belong to the map: nobody buys them, both sides may use them, and they lie there when the battle begins.
A battlefield gets a few groups at places worth holding: always the hill, and some ridges, houses and wood edges. The generator draws them from a
random stream of its own, so the ground, woods and houses of every seed stay as they are, and both sides get about the same.

| Work | What it is for | How it goes to pieces |
|---|---|---|
| **Sandbag wall** (chest high, straight or curved) | Cover for a squad or a field gun from bullets and splinters; hides the lower part of a machine. An armour-piercing shell goes through. | Tracks and high explosive flatten it. |
| **Trench** | The best cover for men: hit only by what lands in it or fires along it, or by a tank that stands over it. Men move along it out of sight. Tracks cross it slowly; wheels must go round. | Lasts. |
| **Bunker** (concrete, a firing slit) | Room for one squad, safe from bullets and small shells; sees and fires only through its slit and is entered from behind. Stops vehicles and shells like a house. | A big high-explosive shell or enough armour-piercing ones; men at its back door are its weak side. |
| **Barbed wire** | Slows men down and keeps them under fire. | Tracks flatten it, and leave a gap. |
| **Tank obstacles** (steel hedgehogs, concrete teeth) | Stop vehicles; men pass and get a little cover. They steer an attack and never close every way to the hill. | Hedgehogs can be blown aside by big shells; teeth last. |

Stages:

1. **Rules**, with plain shapes in the viewer and orders that work with them (a squad told to go to a work occupies it), scripted commanders' squads and guns
   making use of works near where they already mean to be.
2. **Looks**: all five as finished models, whole and broken, men standing in the trench and at the wall.
3. **AI commanders** are told what works there are and what they are for, and local models play a few battles with them.

It does its job if a rifle squad in a trench or bunker lasts clearly longer than one in the open or in a wood, a tank with high explosive or a
flanking squad can still drive it out, the attacker still wins often enough (no side wins more than 60% by where it starts), and battles do not freeze into draws.

Left for later: commanders buying works for their own zone, mines, and engineers who build or clear.

## 3. Planes

- **A plane is a unit of the force**, bought with points and one of the eight. It comes in from its own edge, makes its passes, flies off, and
  returns after a time to fetch bombs and ammunition, for as long as it lives.
- **A few fixed types, not built from parts**, as squads are: a **fighter** (guns; hunts planes, can strafe men and thin machines),
  a **ground attack plane** (bombs or rockets and cannon, armoured underneath) and a **scout** (slow, unarmed, sees far). To be tested: whether the scout earns its place.
- **A flight model simple enough to be exact**: speed, bank, climb and stall limits, no lift tables. Pilots fly by themselves, as crews drive by themselves.
- **Orders**: `strike` a known enemy or a place, `patrol` a place (fighters attack planes there, scouts look), `hold` (stay away). Fog holds: a plane sees from above, but woods and works hide.
- **Against planes**: an anti-aircraft gun on a mount (a light automatic gun that also fires at ground targets) and one on a car or truck; machine guns of
  squads and turrets fire at low planes and hit little. Planes never hold the hill, and a side with only planes left has lost.
- **Balance**: a plane is worth its points against a force without anti-aircraft guns, and not against one with them.

Stages: rules and plain shapes; looks (planes, guns, bombs, smoke, crashes); commanders, scripted and AI. The war game's aviation technology stays as it is.

## 4. Boats

What exists: the war game's navy (sea zones, ports, destroyers, battleships, transports, landings) is finished and stays as it is. It has no battles
one can watch. Battle mode has no water at all.

- **A battlefield with water**, `--field coast`: the same kind of ground, with the sea along one long side, a beach and shallows, and both sides' boats on it.
  Ordinary battlefields stay dry. A sea battle of big ships at many kilometres would be another game, and is not planned here.
- **Boats the size of the field**: an **armoured gunboat**, whose hull takes the tank turrets and guns that are already in the game, as real river gunboats did;
  a fast **torpedo boat**; a **landing craft** that puts squads or a light vehicle on the beach.
- **Floating is simple and exact**: a level that does not move, drag, turning by rudder, a draught that keeps boats out of the shallows. Holes let water in, pumps fight it, and
  a boat lists, burns and sinks.
- **What it is for**: boats fight for the water, shell the shore from the side, and land men behind the enemy. The hill still decides the battle, so boats alone cannot win it.
  Land guns and tanks can sink them. Planes attack them.

Stages: water, gunboats and torpedo boats; landing craft and landings; looks; commanders. Whether battles in the war game's sea zones should one day be played out like this is for the owner.

## 5. Sizes for the drawings

Metres, length x width x height. The rules use the same numbers.

| Thing | Size |
|---|---|
| Sandbag wall | 6 x 0.9 x 1.1 a piece, set in rows and curves |
| Trench | 1.4 wide, 1.5 deep, pieces 8 long with a bend between, earth thrown up 0.35 |
| Bunker | 6.0 x 5.0, 2.2 above the ground, walls 0.8 thick, slit 2.4 x 0.35 at 1.3 above the ground, door at the back |
| Barbed wire | 8 x 1.6 x 0.9 a piece |
| Hedgehog; concrete tooth | 1.5 x 1.5 x 1.3; 1.2 x 1.2 x 1.0 |
| Fighter | 9.0 long, 10.5 span |
| Ground attack plane | 11.5 long, 14.0 span |
| Scout plane | 8.5 long, 13.0 span |
| Light anti-aircraft gun on its mount; the same on a truck | about 3.8 x 1.8 x 1.7; the utility truck's size |
| Armoured gunboat | 23 x 4.2, 1.0 above the water at the side, draught 0.8, one or two tank turrets |
| Torpedo boat | 20 x 5.0, draught 1.2 |
| Landing craft | 13 x 3.6, draught 0.7, ramp at the bow |

## 6. Field works: stage 1, what was built and measured

Built 2026-12-24. Formats and rules: `docs/battle-works-contracts.md`. Measured with `tools/battle/works.py`, scripted commanders only.

**The bench.** A rifle squad that does not shoot back, seen wherever it is, four minutes under the same fire, 24 battles a cell: men left of 8, and how long it held out.
Rifles in front are three squads at 100 m, rifles behind two at 75 m, the tank has a short 75 mm gun and starts at 250 m.

| | open | wood | sandbags | trench | bunker |
|---|---|---|---|---|---|
| rifles in front | 4.0, 11 s | 4.0, 29 s | 4.8, 154 s | 7.0, 240 s | 6.8, 240 s |
| rifles behind | 4.0, 14 s | behind the wood: no line | 5.4, 210 s (it changes sides) | 7.0, 240 s | 4.0, 23 s |
| tank with high explosive | 4.0, 45 s | 3.9, 68 s | 4.2, 146 s | 3.8, 111 s | 3.6, 68 s |

So a trench and a bunker hold against rifles, a bunker falls to men at its door, and a tank gets a squad out of either in one to two minutes. Rifles alone do not get anybody out of a trench,
from the front or from behind: that takes high explosive, a tank over it or fire along it (the last two not measured).

**Battles.** All 25 pairs of commanders on seeds 24001 to 24005, 125 an arm, the same seeds with and without works.

| | without | with |
|---|---|---|
| won by the western side | 52% ± 9 | 48% ± 9 |
| draws | 3 | 5 |
| length | 267 s | 264 s (difference -3 ± 20) |
| men down | 11.5 ± 0.8 | 12.1 ± 0.8 |
| units stuck | 1 | 0 |
| engine time for a minute of battle | 1.19 s | 1.45 s (+22%; +15% and +17% in the two runs before) |

In 91 of 125 battles a squad was in a work at the end of some round; 7% of all squads at any such time. Of 150 field guns 20 started in a gun pit. Tracks broke 88 stretches of wire and 88 of
sandbags; shells broke 6 walls, cracked 4 bunkers and broke 1. No commander is favoured beyond the margin (± 15).

**Two rounds of tuning.** First the bunker: 60 to 120 strength, half to 15% of the shells at its slit get in, and their splinters hurt less (1.2 to 0.7). Then squads looked for works
70 m around instead of 45, and guns for pits likewise, and routes of tracked machines avoid sandbags: squad rounds in works rose from 5% to 10%, tracks broke 87 walls instead of 124. A review then corrected
faults in the rules (men left outside the door, splinters through concrete, a garrison that walked out before the enemy); the numbers above are from after it, and 7% is what is left with squads
on `hold` staying nearer.

**Choices**

- The hill has two bunkers, one looking west and one east, besides the trench and the sandbags. With works only in the halves, squads seldom came by one.
- One squad to a work, and no moving about in it: simpler than sharing by length.
- A trench is not in the ground's heights: tracks feel it as drag and a slower pace, not as a jolt.
- Ruins of a bunker are nobody's cover, and gaps in wire and walls are not used by the route finder: the grid is made once, which keeps it fast.
- Guns may start in a pit; they do not move to one.
- Squads fall back from a work only when it does not protect them from that fire.

**The looks** came in at once: the finished models of `fortifications.js` are what a battle shows, so stage 2 is done as well. For them men stand on the step at the front of a trench, 0.42 m from its middle.
The bench was measured again with that (the only change: a tank gets a squad out of a trench in 98 s instead of 111 s); the 125 battles were not. A picture of the hill took 7.5 ms with works and 4.0 without.

**Known flaws**

- Scripted commanders do not know of works. Squads find them only near where they are sent, bunkers in the halves are hardly used.
- A squad that hunts somebody from inside a bunker and is struck walks out to its door and in again (steady against raider, seed 24002, 5:08).
- Few guns get a pit, because commanders put them in woods or behind them.
- AI commanders were told nothing of works when this was measured; since then they are: section 7.
  Names of works are understood in orders. No crash in the texts of 195 rounds for both sides.
- `play.py`, `arms.py` and `casemates.py` in `tools/battle/` now play with works, as all new battles do; numbers from before are without.

## 7. Field works: what AI commanders are told

Begun 2026-12-24. What they are told: `docs/battle-contracts.md` 11.2 and 11.3.

**The comparison, fixed before any battle of it was played.** 24 battles an arm, the same in both: each of `gemma4:e4b`, `nemotron-3.5-bolt:e4b`, `qwen3.5:9b` and `gemma4:12b` against
the five scripted commanders and `hunter` once more, seeds 5301 to 5306, half of them on either side. Works lie on the field in both arms; the old arm has the texts of commit `70021b5`, the new one those of this
section. A model builds its own force. Everything is counted from the round files, for the model's side. A squad is *in* a work when it has taken it up (`mind.post.work`) and its middle is within 4 m of a part that still stands.

| Counted | How |
|---|---|
| orders to works | orders of squads that name a work or a point in one, a repeated order once, and how many of these squads were in it at the end of that round or of a later one, as long as no other order than `hold` came; squads lost before are left out and told beside it, those sent elsewhere before they were there count as not in |
| time in works | squads in a work at the ends of rounds, of all that still fight then |
| orders refused, answers missed | of all orders and rounds |
| men lost | of the men brought |
| squads brought | told beside, as the build text differs too; a pair in which either side of it had no squads is left out of the two comparisons by battle |
| battles won | only as a check |

**It passes if** (1) the share of time in works is at least twice that of the old arm, and the difference, battle by battle, is beyond its 95% margin; (2) at least half of the squads sent to a work get in;
(3) refused orders and missed answers are each at most two in a hundred more than in the old arm; (4) the share of men lost is not higher beyond the margin, and no more than four battles fewer are won. With fewer than 20 orders to works in the new arm (2) is not decided.
At most two rounds of wording; a second one is played on seeds 5311 to 5316, in both arms.

**It passed, in the second round of wording.** The first round did not: too few of the squads sent to a work got in.

| Model's side, all 24 battles | Round 1, old | Round 1, new | Round 2, old | Round 2, new |
|---|---|---|---|---|
| Squads sent to a work (battles) | 0 | 122 (21) | 0 | 95 (22) |
| of these in it, lost ones left out | – | 35 of 108, 32% | – | 45 of 81, 56% |
| lost on the way | – | 14 | – | 14 |
| Time of squads in works | 12.7% | 39.3% | 17.3% | 42.9% |
| the same for the scripted enemy | 12.2% | 14.5% | 12.7% | 6.9% |
| Orders refused | 2 of 513 | 0 of 868 | 0 of 689 | 0 of 846 |
| Answers missed | 0 of 149 | 0 of 205 | 0 of 205 | 0 of 197 |
| Men lost | 22.9% | 27.0% | 32.0% | 30.9% |
| Squads brought | 57 | 60 | 54 | 56 |
| Battles won | 5 | 10 | 8 | 9 |

New less old, battle by battle (19 pairs in each round, 95% margins): time in works +26.5 ± 13.8 points, then +21.3 ± 12.4; men lost +10.0 ± 15.1, then +3.6 ± 13.4. So works are used,
and it is not shown that this saves men or wins battles. The margin on (2) is thin: 45 of 81, where 41 were needed. By model in round 2: `gemma4:12b` 19 of 27, `gemma4:e4b` 8 of 13, `nemotron` 12 of 25, `qwen3.5:9b` 6 of 16.

**What was wrong in round 1.** Models gave squads on their way a new order nearly every round: 60 of 122 were sent on before they got in, about half of them to another work, for the text offered them the others each round.
Others arrived and stood beside the work, because the nearest enemy was off its end or behind it, or somebody else had it: the engine keeps a squad out of those. The second wording offers no work to a squad that is on its way to one, says how far it still is and that it goes on by itself,
says that one order is enough and that a second squad stays outside, and points to the works called free that round. In round 2 still 30 of 95 were sent on.

**What it costs in length**, characters, mean of the 24 battles of round 2: orders rules 1530, build rules 880, build text 370, orders text 170 a round (at most 480) of about 1780 without it. A battlefield without works has every text and schema as before, checked over whole battles.

**Two reviews** by a fresh pair of eyes, one of each wording, and all findings were mended before the battles of round 2. Those that mattered: works were called free that the engine would not let a squad take; it was told who damaged a work out of sight; squads that hunt or fall back were said to be on their
way to a work; of two works close together both were offered, though squads keep apart. A squad sent to a work that is called free now gets in in 139 of 146 tries (scripted battles; lost squads and battles that ended left out).

**Chosen here:** works are named up to four at a time, those on the hill first; what a side saw of damage is told while it sees it and in the round after an event, not remembered longer; wire and obstacles are explained, not listed.

**Known flaws, not mended:**

- A named work is not always taken: `foot.apart` sends a squad 27 m aside if another of its side stands within 25 m, and squads with rockets look no further than 25 m for shelter. The text leaves such works out. (Engine.)
- The same order again does nothing for a squad that stands beside a work it did not take up, even when the enemy has moved and it would now have cover there. (Engine.)
- A squad put on `hold` in a trench was seen to step out of it and back a round or two later. (Engine.)
- `qwen3.5:9b` still orders its squads anew nearly every round, and hardly gets into works.

Runs, scripts and the frozen code of each arm are kept outside the repository, in the notes of the session (`spg-ai/works-ai`: `old1`, `new1`, `old2`, `new2`).
