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
- AI commanders were told nothing of works when this was measured; since then they are: section 10.
  Names of works are understood in orders. No crash in the texts of 195 rounds for both sides.
- `play.py`, `arms.py` and `casemates.py` in `tools/battle/` now play with works, as all new battles do; numbers from before are without.

## 7. Planes and anti-aircraft guns: what was built and measured

Built 2026-12-25, off by default: `battle --planes`. Formats and rules: `docs/battle-air-contracts.md`. Measured with `tools/battle/air.py`, scripted commanders only.

**The bench.** One plane against one target in the open for two minutes, 20 times: target out / plane lost / plane sent home damaged.

| | tank | rifles | field gun | anti-aircraft gun | the same on a truck | tank with the gun beside it | with the truck |
|---|---|---|---|---|---|---|---|
| bombs (150 points) | 15 / 0 / 0 | 4 / 0 / 0 | 18 / 0 / 0 | 1 / 9 / 7 | 0 / 11 / 7 | 3 / 6 / 11 | 4 / 4 / 15 |
| rockets (150) | 15 / 0 / 0 | 0 / 0 / 1 | 18 / 0 / 0 | 1 / 9 / 7 | 0 / 11 / 7 | 4 / 10 / 9 | 2 / 8 / 10 |
| fighter (110) | 10 / 0 / 0 | 0 / 1 / 0 | 17 / 0 / 0 | 0 / 3 / 11 | 0 / 5 / 14 | 4 / 3 / 15 | 5 / 6 / 13 |

**Battles.** `hunter` (a plane with bombs for its light tank) and `raider` (a fighter for its car) against `ambusher` (gun) and `combined` (truck), each for one squad with rockets, and against `steady`, who has
nothing against planes. Both sides of the field, seeds 25001 to 25018: 216 battles an arm, 144 with the gun. "Wins" is the change for the side with the plane, on the same seeds.

| | wins | length |
|---|---|---|
| a plane, no gun there | +8% ± 10 (bombs +19 ± 14, fighter -2 ± 13) | -3 ± 16 s |
| the same, only against those who could have a gun | +7% ± 12 | +7 ± 20 s |
| a plane, a gun there | -7% ± 11 | +8 ± 15 s |
| a gun, and no plane comes | +7% ± 11 (so the gun costs its owner about 7) | -15 ± 18 s |

- Without a gun a plane puts out 0.75 ± 0.10 units worth 167 ± 24 points; with one 0.07 ± 0.05, and it is lost in 28% and sent home for good in 55% of the battles. The gun puts out 0.24 units on the ground when no plane comes.
- Draws: 2 of 216 without planes, 6 with, 3 of 144 with planes and guns. In 1 of 360 battles all that was put out was the plane's work. No plane hit its own side.
- Engine time, the same 8 battles one after the other: 1.44 s for a minute of battle without, 1.64 with a plane (+13%), 1.36 with both. Without planes it takes no longer than before the change.

**Against the pass rule.** A plane is worth about its points against a force without guns: yes for the fighter, the bomber is a good buy rather than a fair one. Clearly less with a gun: yes in what it does (0.07 units for 0.75);
in wins the difference is 14 points, about as large as its margin. The gun is no wasted purchase: it costs a little when no plane comes, within the margin. Wins by planes alone: one.
Length and engine time: met. Draws: 4 more in 216.

**Two rounds of tuning.** The first measurement had a fault: squads' rockets were the planes' weak ones as soon as planes were allowed. A review found it; only the arm without planes was kept. In the same step the gun was made cheaper
(93 to 68 points, the truck 111 to 91) and less certain (its aim about half as good, a hit harms a part in 45% instead of 70%), because no plane ever got through to a target. Then planes took 80 s instead of 55 to come back,
and the fighter got 90 rounds instead of 140 that go through 27 mm instead of 34: it had put out as much as the bomber, once five units in one battle. What is measured above is from after both.

**Choices**

- One switch, off. `commanders.AIR` says who brings what; `steady` stays without either, as the one to compare with.
- Planes are three fixed types, anti-aircraft guns are parts (two hulls, a mount, a gun), so they drive, are crewed, hit and drawn like other machines.
- A plane is a point that flies where its nose points, and never on its back. That is enough for banking, climbing, stalling and pulling out, and cheap.
- Bombs, rockets, cannon shells and the crash itself are shells like all others, so they hurt men, plates and field works by the rules there are.
- One weapon and half the load in one pass. A damaged plane goes home for good, alive, and counts nothing at the end; nor does one kept on `hold`.
- Fire from planes does not make crews turn their front to it. Pilots attack only what somebody of their side sees at that moment.
- The viewer shows planes over the field in every view, as one hears them; their load, damage and end are told only to their own side.
- Commanders do not dodge planes. They react by their guns, by squads and open turrets firing at low planes, and fighters that go for enemy planes first.
- AI commanders were offered none of it when this was measured; since then they are: section 11. `is_soft` in `briefing.py` now counts that gun as something rifles can hurt.

**Known flaws**

- The gun is still strong: eight planes of ten that meet one are lost or go home for good.
- The bomber is worth more than 150 points. 165 to 175 would be fairer, but `hunter` could then not pay for it.
- The scout plane works and is tested, but no commander buys it, so its worth is not measured. Nor are rockets in whole battles.
- Machines and squads in the open do not take cover from planes.
- Bombs that fall near a tank break only its tracks and hurt men outside.
- The truck cannot fire straight ahead below 5 degrees, where its cab is.
- Wrecks of planes are in nobody's way. A plane shot down beyond the edge crashes out of sight, and the camera stops following one that has left the field.

## 8. The coast, gunboats and torpedo boats: what was built and measured

Built 2026-12-25, off by default: `battle --field coast`. Formats and rules: `docs/battle-sea-contracts.md`. Measured with `tools/battle/sea.py`, scripted commanders only.

**Battles.** Each of the five commanders against each other, from both sides of the field, seeds 28001 to 28006: 120 battles an arm. The rules are those of the commit; no seed was used for tuning.

| | west wins | draws | length | hill / destroyed / stranded / time | seconds of engine a minute |
|---|---|---|---|---|---|
| ordinary field | 51% ± 9 | 1 | 280 ± 17 s | 54 / 56 / 3 / 7 | 1.66 |
| coast, no boats | 60% ± 9 | 1 | 256 ± 15 s | 55 / 54 / 8 / 3 | 1.85 |
| a boat for one side | 52% ± 9 | 4 | 260 ± 15 s | 58 / 52 / 7 / 3 | 1.94 |
| a boat for both | 54% ± 9 | 2 | 264 ± 16 s | 52 / 51 / 12 / 5 | 2.02 |
| the same, with planes | 52% ± 9 | 1 | 257 ± 15 s | 70 / 37 / 10 / 3 | 2.03 |

| | lost | to tanks, boats, others | puts out, worth of its points |
|---|---|---|---|
| gunboat (243 points), no enemy boat | 62% | 45, 0, 0 | 0.53 units, 101 ± 44 |
| gunboat, boats on both sides | 70% | 58, 43, 0 | 0.81 units, 156 ± 30 |
| gunboat, planes too | 59% | 66, 18, 1 plane | 0.43 units, 96 ± 27 |
| torpedo boat (141), no enemy boat | 65% | 31, 0, 0 | 0.40 units, 83 ± 40 |
| torpedo boat, boats on both sides | 93% | 23, 61, 5 squads | 0.34 units, 71 ± 23 |

- **What a boat is worth**, in place of the machine that stays at home, on the same seeds: +1% ± 13 wins. The same again with stage 2 (seeds 33001 to 33006) gave +24% ± 11; both together +13% ± 9: a gunboat +6% ± 11, a torpedo boat +22% ± 13. The seeds of the second measurement, with the torpedo boat still at 111 points, gave +19 ± 11.
  `ambusher` is the only one who does no better with one (-14 ± 20 over both).
- 27 torpedoes were fired in 120 battles with boats on both sides, and 6 struck.
- All 124 fixed battles without a coast are byte for byte what they were. Six by the sea were added.

**Against the pass rule.** A gunboat is worth about its points: yes; the torpedo boat is a good buy rather than a fair one. Sunk in a fair share of battles: yes by tanks and boats; by planes only once in 85 lost gunboats, and three times in the measurement before.
The hill decides 43 to 48% of battles, as on land (45%), and is still the most frequent end. Neither side wins more than 60%: met. Draws and length: met. Engine time: 9% more than the same coast without boats, 22% more than the ordinary field.

**Two rounds of tuning.** First, boats drew the fire of everything on land and were lost in nearly every battle: crews on land now think a boat 0.3 times as worth shooting at as a machine. Second, the torpedo boat's hull went from 60 to 90 points,
as it was the better buy of the two; planes were sent at boats; and `combined` got a boat it can pay for when it also has a gun against planes. A review by a fresh reader came after that. It found that a boat sent to the islet ran onto it, that the second gun
did not return fire, that torpedo boats attacked when told to hold, that one with a jammed turret lay still and silent, and a sentence that told models they must sink boats to win. All are mended, with tests, and the numbers above are from after it.

**Choices**

- The sea lies along the south or north side, so both sides are equally far from it. Water is wherever the ground is below one level; nothing else marks it.
- A boat is a machine that floats: crew, parts, plates, guns and shells are the ones there are. New are only water in the hull, list and trim, the second gun, torpedoes and the skipper.
- The water is flat and has no waves or current in the rules. Holes are points through which water comes by their depth, the crew closes them one after the other.
- Torpedoes run straight, in deep water, at boats alone.
- Boats hold no hill, and a side with only boats left has lost.
- AI commanders are offered no boats. On a coast they are told where the sea is, that nothing of theirs crosses it, and that boats hold no hill and need not be beaten.
- Through one side's eyes the viewer shows its own torpedoes and those of boats it saw fire.

**Known flaws**

- Planes seldom sink a boat: a gunboat takes several hits, and anti-aircraft guns are on many of them.
- The torpedo boat rarely gets to fire its torpedoes, and seldom hits. It lives about a minute against a gunboat. Firing from 300 m instead of 190 was tried: 59 torpedoes and 6 hits in 200 battles, for 47 and 10 before. It went back to 190.
- `combined` won 77% ± 12 of the battles with boats on both sides; over four sets of seeds it is 65%, and 65% on the ordinary field over two. It is strong on land, and boats are not the cause. `steady` won 28% ± 13, and 44% on the ordinary field.
- Boats touch the ground about once in three battles of a boat; nearly always they come off by themselves.

## 9. Landing craft and landings: what was built and measured

Built 2026-12-25, part of `battle --field coast`. Rules: `docs/battle-sea-contracts.md`, 15.11. The commander who lands is `scripted:marine`. Measured with `tools/battle/sea.py`, scripted commanders only.

**The bench** (`sea.py land`, seeds 101 to 130, rifles and rockets, 60 landings each): one craft goes for the beach beside the hill.

| on the beach | boat lost first | ashore and still fighting half a minute later |
|---|---|---|
| nobody | 0 | 60 of 60 |
| a rifle squad | 0 | 1 of 60 |
| a rifle squad and a tank | 57 of 60 | 0 of 60 |

**Battles**: `marine` (two medium tanks, a gunboat, two craft with rockets and rifles) against each of the five, who bring their boats, from both sides, seeds 34001 to 34012: 120 battles.

- Of 240 craft 121 put their men ashore, 95 were lost with men aboard, 24 were still at sea at the end. The men land about two minutes into the battle.
- `marine` won 36% ± 9 (on the code of 2026-12-27 it wins 16% ± 7, section 13.1). The hill decided 78 battles, 36 ended with a side destroyed, 5 stranded, 1 by time; no draw; 219 ± 15 s. West won 48% ± 9.
- Engine time, the same eight battles one after the other: 1.14 s for a minute on the ordinary field, 1.20 on the coast, 1.25 with boats on both sides, 1.78 with `marine`.

**Against the pass rule.** Landings get ashore more often than not when nobody guards the beach, and fail when somebody does: yes. The hill decides most battles, neither side wins more than 60%, draws and length: met.
Engine time by the minute is 48% more than on a coast without boats, over the quarter that was allowed. The landing itself takes under a hundredth of it: these battles are shorter and have more going on at once, squads with rockets looking for tanks above all.
By the battle the difference is small: some 7 s each, as with boats on both sides.

**Tuning.** None of the rules needed any. Eight other forces and plans of `marine` were tried on 40 to 60 battles each, among them tanks that wait for the men, a third tank for the gunboat, four craft, and three craft with a torpedo boat.
They won 8 to 23% where the first won 8% of 40. The first won 26% and 36% in the two measurements of 120, and a larger share of its craft got ashore than in any other, so it stayed.

**A review** by a fresh reader, with 204 random battles, found no crash and no difference after a resume, but ten faults, all mended, with tests for those in the rules. The main ones: men stayed aboard a boat that filled while the ramp was down; one pushed aside at the islet
landed across the channel, 140 m away, or walked over the sea bed; a car stayed in the wreck for good; an order given while the ramp was down was lost; models were told nobody can cross the sea; the viewer named enemies a side had not seen. Another 174 random battles found nothing more.

**Choices**

- Those aboard are in no list of the field until they are ashore, so nobody sees them, aims at them or counts them on the hill, and no other rule had to learn of them.
- One squad or one light car to a boat. No loading in battle: who starts aboard gets off once.
- The way down the ramp takes some seconds, in which only hits on the boat harm them.
- Men of a lost boat swim, by a single draw each; a car goes down unless the bow is on the beach.
- Crews on land shoot at landing craft like at a machine, not less, as at other boats.

**Known flaws**

- `marine` is the weakest commander: two craft and a gunboat cost 355 of its 1000 points, and its two tanks meet three until the men are ashore.
- Two craft of five are lost with men aboard, most to boats. Nobody guards the beach on purpose: the other five do not know of landings.
- Men who are saved on the islet stay there until the end.
- Landing cars works and is tested, but no commander brings one.

## 10. Field works: what AI commanders are told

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

## 11. Planes and anti-aircraft guns: what AI commanders are told

Begun 2026-12-25. What they are told: `docs/battle-contracts.md` 11.2 and 11.3.

**The comparison, fixed before any battle of it was played.** Three arms of 24 battles, the same in each: `gemma4:e4b`, `nemotron-3.5-bolt:e4b`, `qwen3.5:9b` and `gemma4:12b` against the five scripted
commanders and `hunter` once more, seeds 5401 to 5406, half of them on either side, with field works. A model builds its own force. `hunter` brings a bomber (two battles of six), `raider` a fighter, `ambusher` and
`combined` an anti-aircraft gun, `steady` neither.

- *old*: with `--planes`, and the code of commit `2c01586`: the enemy may bring them, the model is offered none and told nothing.
- *new*: with `--planes`, and the code of this section.
- *without*: no `--planes`, and the code of commit `2c01586`; that of this section says the same then, word for word. Only for the question whether planes should become the default.

Before it, three battles (seeds 5491, 5492) and builds alone were tried on other seeds. With the parts and prices only nobody wanted a plane or a gun (3 battles), with two example forces one of 16 builds had one, and with a line
beside the budget and the measured worth told more plainly 7 of 16, all of which reached the field. That is the first wording.
The fresh review came before the first battle of the arm *new*, and what it found is mended in that wording: which weapon a plane uses on what, how near to own units it strikes,
that it looks for itself, that `hold` keeps it at home, rifle squads against an anti-aircraft truck, and the reason told for a build of planes alone.

Counted from the files, for the model's side:

| Counted | How |
|---|---|
| wanted, and fielded | battles in which any of its builds lists a plane or an anti-aircraft gun of a legal design, and those of them in which at least one is in the force that plays |
| orders to planes | entries that name a plane of its own, and those refused; for each plane that may still do something at the start of a round, whether its standing order after the answer is `strike`, `patrol` or `hold` |
| orders refused, answers missed | of all orders and rounds |
| battles won | a draw is half a win |
| points | what is left of its own force less what is left of the enemy's at the end, in points, planes left out, battle by battle against the old arm |
| told beside | planes lost and sent home, what planes and guns put out, how long a battle takes, length of the texts |

**It passes if** (1) of the battles in which a plane or a gun is wanted, at least eight in ten field one; (2) at most one in twenty of the orders to planes is refused, and planes that could fly are on `hold` in at most one round in ten; (3) refused orders and missed answers
are each at most two in a hundred more than in the old arm; (4) no more than four battles fewer are won than in the old arm, and points are not lower beyond the 95% margin. With fewer than six battles that want one, or fewer than 20 orders to planes, (1) or (2) is not decided.
At most two rounds of wording; a second one is played on seeds 5411 to 5416, in the arms *old* and *new*.
For the default: planes should stay off if with them (*new*) the models win five or more battles fewer than *without*, or their points are lower beyond the margin.

### 11.1 Results: both rounds failed

Played 2026-12-25 with commits `2c01586` (*old*, *without*), `81b6c46` (*new*, first round) and `e756294` (*new*, second round), 24 battles an arm. The enemy was the scripted commanders as they were **before** three of them learned to use field works
(`docs/battle-commanders-plan.md`); against those of today the numbers are not known.

| | old, 5401 | new, 5401 | without, 5401 | old, 5411 | new, 5411 |
|---|---|---|---|---|---|
| battles that want a plane or gun, and field one | – | 13, 13 | – | – | 12, 12 |
| planes: attack plane, scout; anti-aircraft guns | – | 4, 8; 2 | – | – | 9, 0; 4 |
| orders to planes, refused | – | 85, 0 | – | – | 53, 0 |
| rounds of planes that could fly, on `hold` | – | 87, 0 | – | – | 53, 0 |
| orders refused, answers missed | 0, 0 | 0, 0 | 0, 0 | 0, 0 | 0, 0 |
| **battles won** | 7.5 | **2.5** | 6.5 | 9.5 | **5** |
| **points against old, a battle** | | **−244 ± 202** | −108 ± 311 | | **−359 ± 271** |
| own planes lost, sent home for good | – | 2, 4 | – | – | 3, 3 |
| put out by own planes, their worth | – | 3, 694 | – | – | 4, 1125 |
| seconds a battle | 249 | 244 | 268 | 253 | 285 |

- **Points 1 to 3 of the rule hold in both rounds, point 4 in neither.** Whoever wants a plane or a gun gets it, and gives it orders that are accepted; but the models fight worse than when they are told nothing.
- The first round lost five battles more than *old*. Eight of its twelve planes were scouts, bought in the place of the squads with rockets, in forces that spent 106 points less than those of *old*. The second wording says that a scout is no substitute and
  names only planes with weapons beside the budget. After it nobody bought a scout, and the points were spent, but the result was no better.
- **Why is not settled.** Both rounds together, split afterwards and so only a hint: 25 battles with a plane or gun −370 ± 236 points and 6 battles fewer won; 23 battles in which none was bought −227 ± 243 and 3.5 fewer. `gemma4:12b` never bought one and
  did worse too (−298 ± 382). So it may be the longer texts as well as the planes: the build rules grow by about 3000 characters and those for orders by about 1300. An arm that is offered planes in the build but reads short rules when it has none would tell the two apart.
- An attack plane takes the place of a tank (150 of 1000 points) and put out about 140 points of enemies on average, less than its cost. The points leave planes out, which costs a side with an attack plane up to 150 points in this count; the battles won do not have that flaw.
- `gemma4:12b` bought neither in 12 battles, `nemotron-3.5-bolt:e4b` one in every battle.

**The default.** By the rule fixed above planes need not stay off (*new* won 4 battles fewer than *without*, the limit is 5; points −136 ± 324). But that is one battle from the limit, the wording that rule was meant for failed, and there is no arm *without* on the seeds of the second round.
Recommended: **planes stay off by default.** Nothing speaks against them between scripted commanders. That only the enemy may bring them did the models no harm that can be seen (*old* against *without*: one battle more won, points +108 ± 311).

Open, and for whoever goes on: whether `--planes` should offer them to models at all as it does now, or only on request; the arm named above; and the commanders of today as the enemy.

### 11.2 Is it the length of the texts, or the advice on planes?

Written 2026-12-25, **before any battle of it was played**. Section 11.1 left open why models that are told of planes fight worse, also where they buy none.

**Arms**, all with `--planes`, field works, and the scripted commanders of today (`4b7248f`, who use field works), each played from a frozen copy:

| Arm | What the model reads | What it can buy | Code |
|---|---|---|---|
| *old* | nothing on planes: build rules of 12034 characters, order rules of 8029 | no planes, no anti-aircraft guns | `2c01586` with the `commanders.py` of today |
| *long* | everything on planes: 15066 and 9361 | the same as *old*, by the same forms | `03dd85c`, patched outside the repository (`scripts/make_long.py` in the notes) |
| *new* | everything on planes: 15011 and 9361 | planes and anti-aircraft guns | `03dd85c` |

*long* is *new* word for word but for five places, which would be false or would send the model after what its forms refuse: planes and anti-aircraft guns are "for the enemy only", the two example forces with them are "an enemy force", and beside the budget
stands that only the enemy can buy them in the place of "Think about a plane". So *long* against *old* is the price of reading 4400 characters more that are of little use to the reader, and *new* against *long* the price of the advice and of what is bought on it.
It does not tell length from subject: another 4400 characters might do more harm or less.

**Battles.** Models, enemies, sides and seeds as in 11: 24 an arm on seeds 5401 to 5406. If the first look does not decide, all three arms play the 24 on seeds 5411 to 5416 too, and all 48 count. There is no third look.

**Counted** battle by battle against another arm on the same seed: *points*, what is left of its own force less what is left of the enemy's, **planes of both sides now counted** (11.1 left them out, to the harm of a side with a plane); and battles won, a draw as half. The verdict goes by points;
battles won are told beside it. The margin is that of 95% at 48 battles, and of 99% at the first look, because there are two.

| Verdict | When | What is done differently |
|---|---|---|
| **The length does the harm** | *long* is lower than *old* by more than the margin | the texts on planes are shortened to what is needed to buy and lead one, and played as a second round (*short*, planes on offer); the texts on field works are to be shortened too, before boats are offered |
| **The advice does** | *new* is lower than *long* by more than the margin, and *long* is not lower than *old* by more than it | the texts keep their length; the advice to buy and the example forces with planes go, and planes are offered only as parts with prices. Boats can be offered the same way |
| **Both do** | both of these | both |
| **The harm is gone** | *new* is not lower than *old* by even 100 points on average, and neither verdict above holds | nothing is shortened; planes stay behind `--planes`, and boats may come next |
| **Not decided** | anything else after 48 battles | the averages are told as a hint and no more. Planes stay behind `--planes`, no text on field works is touched, and boats wait for a cheaper way to measure |

The first look ends the test only on one of the first three verdicts. With 24 battles the margin was 200 to 310 points, so only harm about as large as that of 11.1 can be seen; that is why there is a second look.
**The second round** (only if length does harm): *short* on the seeds *old* played, with the same counting. It passes if it is not lower than *old* by more than the 95% margin **and** by less than 100 points on average, and if of the battles that want a plane or gun eight in ten field one.

Checked before the first battle: the three copies fight the same scripted battles, byte for byte; asked through the runner, *old* is told of no plane and *long* is offered none; and in 16 builds alone (seeds 5485 to 5488) *long* brought no plane, no gun and nothing odd.

### 11.3 Results: no harm to be seen, neither from the length nor from the advice

Played 2026-12-25 and 26, 48 battles an arm. The first look (seeds 5401 to 5406) decided nothing, so the second was played too and all count.

| | old | long | new |
|---|---|---|---|
| **battles won** of 48 | 13 | 16 | 15.5 |
| own points left less the enemy's, a battle | −316 | −345 | −228 |
| **points against old, a battle** | | **−28 ± 211** | **+88 ± 218** |
| the same, first look (99%), second look (95%) | | −322 ± 443, +265 ± 235 | −13 ± 465, +189 ± 292 |
| `gemma4:e4b`, `nemotron-3.5-bolt:e4b`, `qwen3.5:9b`, `gemma4:12b` | | −30, −77, −209, +203 | −55, +338, +6, +64 |
| battles that want a plane or gun, and field one | – | – | 14, 13 |
| attack planes, scouts; anti-aircraft guns | – | – | 9, 0; 8 |
| orders to planes, refused; rounds of planes that could fly, on `hold` | – | – | 66, 0; 66, 0 |
| orders refused, answers missed | 0, 0 | 0, 0 | 0, 0 |
| own planes lost, sent home for good | – | – | 1, 2 |
| put out by own planes, their worth | – | – | 7, 1203 |
| points spent on the force, a battle | 905 | 939 | 925 |
| seconds a battle | 229 | 254 | 281 |

*New* against *long*: +116 ± 217 points, half a battle fewer won.

**Verdict by the rule of 11.2: the harm is gone.** *Long* is not lower than *old* by more than the margin, *new* not lower than *long*, and *new* is on average above *old*. So no text is shortened, neither on planes nor on field works; planes stay behind `--planes`; and boats may come next.

- **What this does not show.** The margins are wide: *new* may still cost up to 130 points a battle, and *long* up to 240. What can be said is that harm as large as that of 11.1 (−244 and −359) is not there against the commanders of today.
- **Why 11.1 came out otherwise is not known.** Looked at afterwards, so only a hint: the counting is not the reason, because with planes counted 11.1 still gives −264 ± 163. The texts of *new* are those of its second round, to the letter. On the same seeds (5411 to 5416) that
  wording gave −321 ± 260 against the commanders of then and +189 ± 285 against those of today. Either the new enemy, who digs in, is easier for models that are told of planes, or one of the two results is chance. Both taken together are 72 battles of the same wording, −48 points on average.
- **The two looks disagree** (*long* −322, then +265, with the same texts and enemies). 24 battles an arm are too few for a verdict on a wording; that holds for each round of section 11 by itself too.
- In the 35 battles in which *new* bought neither plane nor gun it is level with *old* (+4 ± 224). In the 13 with one it is +314 ± 537.
- Against `combined` *new* won none of 8 battles, *old* 2 and *long* 4; against `steady` 4, 0 and 3. With 8 battles each that is no finding.

**One break in the play.** Ollama left one check at the start of a battle unanswered, and the script went on to the next arm. The last three battles of *long* (`gemma4:12b`, seeds 5414 to 5416) were played about half an hour later, after the last arm, from the same frozen copy. The count without them had been seen by then (*long* −96 ± 213); the verdict was the same.

The frozen copies, all 144 battles, the counts and the list battle by battle are in the notes folder of these sessions, outside the repository (`spg-ai/length`).

## 12. Boats: what AI commanders are told

Begun 2026-12-26; the owner: "Yes, start on boats". What they are told: `docs/battle-contracts.md` 11.2 and 11.3.

**Choices**

- **Gunboats and torpedo boats, no landing craft yet.** `marine`, who lands men, is the weakest scripted commander (36%), and a landing asks for orders and starting places that nothing else has. It would blur the comparison. It is the next step if this one passes.
- **On `--field coast`, without a switch of its own**, as planes are with `--planes`: who asks for the coast wants to see boats.
- **What is said of the land stays word for word the same**, so that the comparison is about boats and the texts on them alone.

**The comparison, fixed before any battle of it was played.** Two arms of 48 battles on the coast, without planes, with field works: `gemma4:e4b`, `nemotron-3.5-bolt:e4b`, `qwen3.5:9b` and `gemma4:12b` against `hunter`, `ambusher`, `steady`, `raider`, `combined` and `marine`,
who all bring boats, seeds 5601 to 5606 and 5611 to 5616, half of the battles on either side. All 48 count, and nothing is judged before all are played.

- *old*: the code of `b999498`. The model is told where the sea is and is offered no boat.
- *new*: the code of this section.

Counted as in 11.2, battle by battle on the same seed. Points are what is left of its own force less what is left of the enemy's, boats of both sides included. Margins are those of 95%.

**It passes if**

1. of the battles in which a boat is wanted, at least eight in ten field one;
2. at most one in twenty of the orders to boats is refused, and a boat that can still go and fire is on `hold` in at most one round in ten;
3. refused orders and missed answers are each at most two in a hundred more than in *old*;
4. points are not lower than in *old* by more than the margin, nor by 100 or more on average.

With fewer than twelve battles that want a boat, or fewer than 40 orders to boats, (1) or (2) is not decided.

**Before it**, on other seeds, and in no count: 16 builds alone (5685 to 5688), of which 6 brought a boat; 3 battles (5691 and 5692) that were worth nothing, for the play script sent out the commanders of the land, without boats; 8 battles
(5671 to 5674), in which boats lay on `hold` in 18 of the 32 rounds in which they could still do something, mostly where they had started; and, after the text named what each boat could do, 10 battles (5661 to 5665) with 2 of 12. A review by a fresh reader came
before the 8: it found, among other things, that side b's torpedo boat was told to hide on the enemy's side of the islet. After these battles one more sentence was added (leave a gunboat on `attack` when it is there), and nothing after that.

| Outcome | What is done differently |
|---|---|
| all four hold | boats are offered on the coast, and landing craft come next |
| (1), (2) or (3) fails | the forms or the words on orders are mended, and 24 battles show whether that helped |
| (4) fails | one new wording with less advice to buy, on seeds 5621 to 5626 and 5631 to 5636 in both arms. If that fails too, models are offered no boats, as before |

Told beside: battles won, what boats put out and by whom they were lost, torpedoes fired and struck, how long a battle takes, length of the texts.

### 12.1 Results: all four conditions hold, a gain is not shown

Played 2026-12-26, all 96 battles from the frozen code of `abbb398` and `b999498`.

| | old | new |
|---|---|---|
| **battles won** of 48 | 14 | 17 |
| own points left less the enemy's, a battle | −286 | −108 |
| **points against old, a battle** | | **+178 ± 195** |
| `gemma4:e4b`, `nemotron-3.5-bolt:e4b`, `qwen3.5:9b`, `gemma4:12b` | | +134, +297, +109, +171 |
| **(1)** battles that want a boat, and field one | – | 15, 15 |
| gunboats, torpedo boats | – | 14, 1 |
| **(2)** orders to boats, refused | – | 62, 0 |
| rounds of boats that could still go and fire, on `hold` | – | 33, 3 (9.1%) |
| **(3)** orders refused, answers missed | 0 of 2066, 0 of 467 | 0 of 2106, 0 of 465 |
| own boats lost | – | 13 of 15 |
| put out by own boats, their worth | – | 8, 934 points |
| enemy boats put out, of 64 | 22 | 40 |
| orders to the land to go for a boat | 31 | 56 |
| own machines and squads lost to boats | 25 | 15 |
| points spent on the force; seconds, a battle | 933; 280 | 939; 277 |

**Verdict by the rule: passed.** Boats are offered to AI commanders on `--field coast`, and landing craft come next.

- **(4) says "no harm", not "a gain".** The margin reaches from −17 to +373 points a battle.
- **(2) passed narrowly**: a fourth round on `hold` would have made it 12%. The 29 rounds left out were looked at one by one: in each the engine was out, so the boat lay where it was hit. Only one torpedo boat was bought, and nobody fired a torpedo in any of the 96 battles, scripted torpedo boats included, so orders for them are hardly tried.
- **The boats themselves do not earn their price.** The 13 that were lost had cost 2505 points and all 15 put out 934 points' worth. Half were lost within 75 s, 5 to medium tanks, 2 to tank destroyers, 6 to other boats. Scripted commanders lose 6 to 7 in 10.
  A model sends its gunboat at the hill and then at the enemy's boat, and there it stays until its engine is hit.
- **Looked at afterwards, so only a hint:** what changed most is how the land deals with boats. Told what a boat is and what stops it, models went for the enemy's boats nearly twice as often and put out 40 instead of 22, only 3 of them with boats of their own. In the 33 battles without a boat of its
  own *new* is +165 ± 225 against *old*, in the 15 with one +206 ± 450.
- `nemotron-3.5-bolt:e4b` bought a boat in 10 of 12 battles, `gemma4:e4b` in 3, `qwen3.5:9b` in 2 and `gemma4:12b` in none.
- **Length of the texts** on seed 5601, in characters: rules for building 12540 → 14299, the field 766 → 981, rules for orders 8536 → 10057, the form for building 19773 → 27647. On land nothing changed, to the letter.
- **A flaw of the engine found on the way:** the islet, named as a place to go to, always meant its western side, whichever side asked. The texts give each side a point of its own instead. Mended the same day: a boat lies on the side it comes from.
- **Why nobody fired a torpedo:** torpedo boats fire within 190 m, and in these 96 battles only one ever came so near to an enemy boat; four more had one within 240 to 360 m. In a bench of 48 scripted ones 11 fired, 13 torpedoes with 4 hits; the others had lost their helmsman or engine by then.

The frozen copies, all 96 battles, the count and the scripts are in the notes folder of these sessions, outside the repository (`spg-ai/boats-ai`). Worth watching: `new2/gemma4-e4b-marine-b-5616`, where a model's gunboat sinks the one that covers a landing.

### 12.2 Pulling boats back in time does not save them; which boat is bought matters

The owner, 2026-12-26: first teach AI commanders to pull their boats back in time, before landing craft, for 13 of 15 boats were lost and boats should be worth buying.

**Pulling back was tried first without a model**: some 6400 battles on the coast in which the scripted `ambusher`, `steady` and `combined` get one boat with one way of using it, against all six. *Net* is what the boat put out less its price if it was lost.
The last two rounds had 150 and 180 battles for each way, on seeds that chose nothing (6301 to 6310, 6401 to 6412). Margins are those of 95%.

| one-gun gunboat (186 points), the one that models buy | net | lost |
|---|---|---|
| fights on | −88 ± 27 | 80% |
| goes home when a shell has gone through | −106 (−18 ± 20 against fighting on) | 81% |
| crew makes off by itself when hit | −91 | 67% |

- **No way of pulling back is worth more than fighting on**: neither when seen, when hit, when holed or when something is out, nor behind the islet, every other round, late, or bow on with thicker plates. Boats that never went out were lost in 64 to 75% of the battles too: the enemy's boats and tanks come for them.
- **Why:** from the first shell that goes through to the engine being out it takes 1 second (the middle one of 24 lost boats of models). An order comes every 30 seconds. With two engines, an experiment that is not in the game, pulling back was worth no more either.
- Two hints that looked good in 60 battles (bow on with 40 mm plates; home when hit) were gone in 150 on fresh seeds.

So no text teaches it. **What does matter is which boat it is:**

| fights on; 330 battles each | price | net of 150 and of 180 battles | lost | points against the same force without a boat (180) |
|---|---|---|---|---|
| gunboat with one gun | 186 | −88, −102 | 80%, 82% | −113 ± 109 |
| gunboat with two guns | 243 | −58, −66 | 70%, 69% | +14 ± 113 |
| torpedo boat | 141 | −39, −35 | 92%, 93% | −78 ± 103 |

Against the one-gun gunboat, on the fresh seeds alone, the torpedo boat is worth +67 ± 29 more and the one with two guns +36 ± 41. **No boat earns its price for these commanders; the two others come nearer.** Of the 26 boats that models brought (tries included) 17 were gunboats with one gun.

**Choices**

- **The texts for building say so**: give a gunboat its second gun, what each boat was worth, and that calling one back does not save it. In the form `aft` stands right after the first gun, where it is thought of, and may still be left out.
- **No word on orders changes, and no rule of the game.** Whether boats should cost less or stand more is a question for after this comparison.

**The comparison, fixed before any battle of it was played.** As in the round above: two arms of 48 battles on the coast, the same four models against the same six scripted commanders, half of them on either side, on seeds 5621 to 5626 and 5631 to 5636 that nothing was tried on.
Battles of the two arms are played in turns, so that a busy machine slows both. All 96 count, and nothing is judged before all are played.

- *old*: the code of `ca11db1`, which is on `main`.
- *new*: the same code with the texts and the form of this section, nothing else.

**It passes if**

1. of the gunboats fielded, at least three in four have two guns;
2. of the battles in which a boat is wanted, at least eight in ten field one (the boat is dearer, and what is over the budget is dropped);
3. refused orders and missed answers are each at most two in a hundred more than in *old*;
4. points are not lower than in *old* by more than the margin, nor by 100 or more on average.

With fewer than eight gunboats in *new*, (1) is not decided, and with fewer than eight battles that want a boat (2) is not.

**What it cannot show:** whether a boat of a model earns its price. Net varies from boat to boat by 150 to 240 points (standard deviation), so 15 boats leave a margin of about 100. For that the 330 battles for each boat above stand. Net and the share lost are told beside, with their margins, and decide nothing.

| Outcome | What is done |
|---|---|
| all four hold | the texts go into `main` |
| (1) or (2) fails | the form asks for the second gun, or the texts say what to leave out for it, and 24 battles show whether that helped |
| (4) fails | the texts stay as they are on `main` |

**Before it**, on seeds 5701 to 5708 and in no count: builds alone with the new texts, 7 of `gemma4:e4b` and 4 of `nemotron-3.5-bolt:e4b`. They fielded 4 gunboats, 3 of them with two guns; one more with two guns was over the budget and dropped. Nothing was changed after them.

### 12.3 Results: too few second guns, so the form asks for them

Played 2026-12-26, all 96 battles from the frozen code of `ca11db1` and `0c9fcc3`.

| | old | new |
|---|---|---|
| **battles won** of 48 | 16 | 15½ |
| **points against old, a battle** | | **+3 ± 199** |
| `nemotron-3.5-bolt:e4b`, `gemma4:e4b`, `qwen3.5:9b`, `gemma4:12b` | | +60, +54, +289, −391 |
| **(1)** gunboats, of them with two guns | 13, 4 | 16, **9 (56%)** |
| **(2)** battles that want a boat, and field one | 14, 14 | 16, 16 |
| **(3)** orders refused, answers missed | 0 of 2127, 0 of 470 | 0 of 2250, 0 of 495 |
| boats, lost | 14, 13 | 16, 11 |
| put out by boats for their price, points | 880 for 2787 | 1067 for 3490 |
| net of a boat | −119 ± 79 | −83 ± 100 |
| the same, one gun; two guns | −159; −58 | −133; −43 |
| rounds of boats that could still go and fire, on `hold` | 3 of 41 | 7 of 50 |

**Verdict by the rule: not passed.** (2), (3) and (4) hold; (1) asked for three in four. The 7 gunboats with one gun put out nothing at all, those with two about half their price.
`gemma4:12b` and `qwen3.5:9b` bought no boat in either arm, so their differences are chance: they show how far 12 battles can stray.

**What is done, as the table above says:** the form asks for the second gun. The engine still takes a gunboat with one, but no model can write it. What the texts said of one gun is gone again.

**The second round, fixed before any battle of it was played.** `nemotron-3.5-bolt:e4b` and `gemma4:e4b`, the two that buy boats, 24 battles an arm on seeds 5641 to 5646 and 5651 to 5656, else as before; *old* is `ca11db1`, *new* the code of this section. **It passes if**

1. every gunboat fielded has two guns, and of the battles in which a boat is wanted at least eight in ten field one;
2. refused orders and missed answers are each at most two in a hundred more than in *old*;
3. points are not lower than in *old* by more than the margin. With 24 pairs that is about 350 points, so this finds only great harm; the 48 pairs above say more.

If it passes, form and texts go into `main`. If (1) fails for want of money, the example gunboat is made cheaper; if (2) or (3) fails, `main` stays as it is.

### 12.4 Results of the second round: passed

Played 2026-12-26, all 48 battles from the frozen code of `ca11db1` and `47525e2`.

| | old | new |
|---|---|---|
| **battles won** of 24 | 8 | 9 |
| **points against old, a battle** | | **+38 ± 334** |
| `nemotron-3.5-bolt:e4b`, `gemma4:e4b` | | +212, −137 |
| **(1)** gunboats, of them with two guns | 10, 2 | 14, **14** |
| **(1)** battles that want a boat, and field one | 10, 10 | 14, 14 |
| **(2)** orders refused, answers missed | 0 of 1053, 0 of 239 | 0 of 1100, 0 of 253 |
| boats lost | 7 of 10 | 11 of 14 |
| put out by boats for their price, points | 889 for 1974 | 3089 for 3402 |
| net of a boat | −53 ± 121 | +30 ± 243 |

**Verdict by the rule: passed.** Form and texts go into `main`.

- **Boats are still lost as often as before**, and nothing AI commanders can be told changes that. What changed is what they do before it: over both rounds and both arms, 29 gunboats with two guns put out 68% of their price, 24 with one gun 22%.
  This was looked at afterwards and the boats differ in more than their guns, but the battles without a model say the same, over 690 for each boat: 43% and 31%, and 75% for the torpedo boat.
- **A wrong number, put right on 2026-12-27:** the texts of both rounds told models that a gunboat with two guns puts out three quarters of its price. It is a little over two fifths; I had added its price to the net as if every boat were lost. The texts say so now, and what a medium tank does beside it. No comparison was played for this one sentence.
- Three of the 14 put out 664 to 875 points each, eight nothing at all. A gunboat is a gamble, not a sure buy.
- Whether a gunboat is as good as a tank for the same points: section 15. By battles won it is.

## 13. Landing craft: what AI commanders are told

Begun 2026-12-26, on the branch `claude/landing-ai`; **not on `main`**, for it did not pass (section 13.2). The code is on the branch `claude/landing-test`, with today's `main` merged in. What they are told and may answer: `docs/battle-contracts.md` 11.2 and 11.3; the switch: `docs/battle-sea-contracts.md` 15.1.

**Off by default**: `battle --field coast --landings`, `create_battle(..., landings=True)`, `tools/battle/play.py --landings`. Without it every text and form for models is what it was at `ca11db1`, to the letter. Shown once with 1326 texts, forms and states of 16 battles, on land and coast, with planes and without,
`marine` among the commanders, and kept by a fingerprint in `tests/test_battle_landing_ai.py`. The switch is a mark in the catalog (`sea.landing.offered`), so it goes into the run's `parts.json` and a battle that is taken up again still knows it.

**What a landing asks of a model, and what is done about each**

| It must | So |
|---|---|
| buy a craft | a line beside the budget, and an example force that names it first |
| put a squad aboard | `"at": "aboard"` in the form, in the example and in the line beside the budget; a craft with nobody aboard is sent back, and its price does not count for that try. A squad too many starts on land, which is only said: another call would cost more than it is worth |
| say where to land | up to three places are worked out from the arena and what the side knows, as points on the beach, with the way on foot and the nearest enemy; places that are guarded are named as such |
| order it in time | "Orders to give now" has `land` with its point, ready to be copied, until it is given; then nothing, unless an enemy stands where the craft is going or an enemy boat is near it |
| lead the squad | the same line has an order for those aboard, which they follow once ashore: a squad without one stays on the beach. Afterwards it is among the squads like any other, and one that stands on the beach without an order is named again |

**Choices**

- **The engine is not touched**, and scripted commanders play the same with the switch and without.
- **One landing, by a squad with rifles, in the place of a squad on foot.** See the trials below: with rockets aboard, as the first draft had it, the tanks missed them.
- **Behind the hill first**, then beside it, then on the own side, as `admirals._landing` does. Beside it first was tried too and did no better: 22 of 40 craft were lost instead of 15.
- **Points and not names**: the engine takes only the x of a place, so the name of a wood says less than the point on the beach straight out from it. Names are still allowed.
- **Those aboard get no `hold`, `cover` or `retreat`**: each would leave them on the beach. Craft that are empty, or have the ramp down, are not asked for orders at all, for nothing they are told would do any good.
- **Honest numbers**: the build rules give the landings of section 9 that failed as well, and the trials below.
- **Men on the islet** can only hold or shoot from there; the forms allow no more and the text says so.
- **A car aboard works and is offered**, but is not advised: nobody has measured what one does.

**Trials without a model.** A stand-in builds one force and does exactly what the lines "Orders to give now" say; everybody else is sent to the hill in every round. 40 battles for each force, seeds 5703 to 5722 on both sides, against the six scripted commanders. Points as in section 12, against the first force on the same seed.

| three medium tanks and | cost | won | points against the first |
|---|---|---|---|
| 2 rifles, 2 rockets, all on foot | 975 | 21 | |
| 2 rifles, 1 rockets, on foot | 910 | 16 | −197 ± 199 |
| 2 rifles on foot, rockets landed behind the hill, sent to a wood near it (the first draft) | 966 | 10 | −375 ± 235 |
| 1 rifles, 1 rockets on foot, rifles landed behind the hill, sent to attack it | 966 | 21 | −153 ± 195 |
| the same, landed beside the hill | 966 | 15 | −204 ± 248 |

- Of the 80 craft sent behind the hill 45 put their squad ashore, 32 were lost with it aboard and 3 were still at sea at the end. They land some 57 s into the battle.
- No order was refused, no answer missed, and every answer kept to its form, in the 120 battles with a craft, in 6 between two such stand-ins (12 of 12 craft ashore) and in 6 with planes.
- **No force with a landing did better than the one without.** Rifles that land do about what they do on foot (−153 against −197 without the craft and one squad less); what a landing costs is the squad that its craft takes the place of. The margins are wide, and only the first draft is worse for certain.
  The stand-in sends everybody straight at the hill, and a model may do better or worse than that. The build rules say as much.
- The forces were looked at one after the other on the same seeds, so the better of them may owe something to luck.

### 13.1 Measured again on today's code, and the comparison fixed

2026-12-27, on `main` of `63d6a77` with this branch: the numbers above are of `ca11db1` and before, and squads, crews and boats have been mended since. The rule for it was written down first: the numbers in the texts become those measured here, and if a landing by rifles is worse than four squads on foot by more than the margin, the texts offer a landing and do not advise it.

| three medium tanks and | cost | won of 168 | points against the first |
|---|---|---|---|
| 2 rifles, 2 rockets, all on foot | 975 | **51%** | |
| 2 rifles, 1 rockets, on foot | 910 | 34% | −252 ± 100 |
| 1 rifles, 1 rockets on foot, rifles landed | 966 | **31%** | **−291 ± 104** |
| 2 rifles on foot, rockets landed | 966 | 25% | −359 ± 102 |

- Seeds 5901 to 5914, all six commanders, both sides. Against the force that is one squad short, a landing by rifles is worth −39 ± 104: **the squad that comes by sea adds nothing to be seen**, and its craft costs a squad.
- Of 336 craft 206 put their squad ashore, 130 were lost with it aboard. A first count said that all had landed: the event `ashore` is told of men who swim from a lost craft too. Whoever counts landings must leave out craft that were lost before.
- **The bench** (seeds 131 to 160): ashore and fighting half a minute later 60 of 60 on an empty beach, 1 of 60 with a rifle squad there, 0 of 60 with a tank too, where 59 of 60 craft are lost first.
- **`marine`** wins 16% ± 7 of 120 (seeds 34101 to 34112), and won 20% of the same battles on `ca11db1`; its craft land in 119 cases of 240, then 108. So the review took nothing from it; the 36% of section 9 are older.

So the line beside the budget no longer asks to think about a landing; it says that one can be brought and that it won fewer battles than squads that walk. The rules for building give the numbers above. The rest is as before.

**The comparison, fixed on 2026-12-27 before any battle of it was played.** As in section 12: two arms of 48 battles on the coast, without planes, with field works, the same four models against the same six commanders, seeds 5801 to 5806 and 5811 to 5816, half of the battles on either side, both arms from one frozen copy. All 48 count, and nothing is judged before all are played.

- *old*: that copy without `--landings`, with whatever texts on boats are in force by then.
- *new*: the same with `--landings`.

**It passes if**

1. of the battles in which a craft is wanted, at least eight in ten field one with somebody aboard;
2. of those craft, at least eight in ten are ordered to `land` by the end of the second round, unless they were lost before; and at least four in ten put somebody ashore (scripted ones 5 in 10);
3. at most one in twenty of the orders to craft and to those aboard is refused, and at most one in ten of the squads that got ashore still stands there on `hold` two rounds later;
4. refused orders and missed answers are each at most two in a hundred more than in *old*;
5. points are not lower than in *old* by more than the margin, nor by 100 or more on average.

With fewer than twelve battles that want a craft, (1) to (3) are not decided, and it is not passed: what hardly anybody buys is not worth 3000 characters of text. The switch then stays off, and nothing more is played.

A craft counts as having put somebody ashore only if it was not lost before. In (3) those count who are alive two rounds later.

| Outcome | What is done differently |
|---|---|
| all five hold | landing craft are offered on the coast without a switch |
| (1), (2), (3) or (4) fails | the forms or the words on orders are mended, and 24 battles show whether that helped |
| (5) fails | the switch stays off: a landing is already offered and not advised |

Before it, 8 builds alone and 4 battles on seeds 5851 to 5854, in no count, to see that the forms are understood. None of these 12 forces had a craft. So, fixed before any battle of the comparison, **the 48 builds of *new* are asked for alone first**: if fewer than twelve want a craft, it cannot pass, and its 96 battles are not played. Told beside: battles won, craft lost and by whom, what those who landed put out, how long a battle takes, length of the texts.

### 13.2 Result: nobody wants one, so it is not passed

2026-12-27, from the frozen code of `01c56a3`. With landing craft on offer, **none of the 48 builds of *new* wanted one**, in any of their tries, from none of the four models; nor did the 12 forces before. Twelve were needed. The 96 battles were not played, **the switch stays off, and the code stays on the branch `claude/landing-test`**, not on `main`.

- This shows that models told what a landing is worth leave it alone, which is the right choice by 13.1. It does not show how they would lead one.
- Advising a landing all the same would have them bring what wins 31 battles in 100 where squads on foot win 51.
- What would have to change first is the landing itself, a question of rules or prices: the men who come by sea do about what a squad on foot does, 4 craft in 10 are lost with them aboard, and the craft costs a squad. Nobody guards the beach, so it cannot get much easier than now.

**Length of the texts** on seed 5601, in characters, without and with the switch: rules for building 13417 → 15101, the field 561 → 833, rules for orders 8527 → 10069, the form for building 27600 → 27823.

**Known flaws**

- The news of a round do not say that a squad got ashore, for `sim.OWN_SEA` passes on torpedoes only; the section on landing craft and the list of squads show it.
- A place is called free when no enemy is *known* near it. In the first round none is known anywhere, so "behind the hill" is always named first then.

## 15. Boats: price and build

The owner, 2026-12-26: boats should be worth buying. Measured with scripted commanders alone, on `--field coast`. *Net* is the worth of what a unit put out, less its price if it was lost;
*per 100* is that for every 100 points of its price. Margins are those of 95%; every rule below was written down before the battles it judges, but the third of the changes to the build
was put in the place of two that joined it to others, when half of the battles with the first two had shown nothing.

**The yardstick: a tank in the same battles.** `ambusher`, `steady` and `combined`, with a boat in the place of a medium tank or with the tank, against all six, who bring their own boats. Seeds 6501 to 6512 and, on the code after the reviews (`9c5986e`),
6701 to 6712: 360 battles a way. The two halves agree.

| | price | lost | net | net per 100 | per 100, less the medium tanks | battles won, less with the tank | points, less with the tank |
|---|---|---|---|---|---|---|---|
| medium tank | 243 | 59% | −13 | −5 ± 2 | | | |
| light tank (`hunter`, 60 battles) | 118 | 90% | −65 | −55 ± 25 | | | |
| **torpedo boat** | 141 | 88% | −8 | −6 ± 14 | −1 ± 14 | +3 ± 7 | −24 ± 77 |
| **gunboat, two guns** | 243 | 71% | −69 | −29 ± 9 | −23 ± 10 | −4 ± 7 | −53 ± 78 |
| **gunboat, one gun** | 186 | 83% | −96 | −52 ± 9 | −46 ± 10 | −7 ± 6 | −138 ± 73 |

- **A tank does not "earn its price" either**: three in five are lost, and net is a little below zero. That is what a boat has to be measured by.
- **The torpedo boat is as good as a tank** for the same points, and far better than a light tank, in whose place it comes. Nothing is changed about it.
- **The gunboat with two guns is somewhat worse than a tank**, by net; in battles won the difference is within the margin. **The one with one gun is far worse**, by all three.
- **With AI commanders it is the same**: in the 144 battles of sections 12.1 and 12.3 in which models could buy boats, their medium tanks made −33 ± 12 per 100, their 15 gunboats with two guns −12 ± 49, and their 28 with one gun −76 ± 17.
- Why one gun is worse than half of two: it fires 8 shots before it is lost, for 17, and is as big a target. It is hit 17 times.

**Building it stronger does not help.** Three changes, 150 battles a way on seeds 6601 to 6610, on the code of `001b17c`, as the first half of the yardstick. Wanted was a net per 100, for both gunboats together, at most 5 under that of the medium tanks.

| | why it would make sense | one gun, less the medium tanks | two guns | both |
|---|---|---|---|---|
| magazine under the water line | every warship has it there; half of the lost gunboats blow up | −41 ± 14 | −3 ± 18 | −20 ± 14 |
| magazine and engine | the engine is out within seconds of the first shell through | −55 ± 14 | −31 ± 16 | −42 ± 13 |
| 40 tonnes of water to sink it, not 26 | such a hull has buoyancy to spare | −50 ± 14 | −5 ± 19 | −25 ± 14 |

None passes, and the figures for two guns differ by no more than chance does: the second change holds the first and came out worse. Magazines blow up as often as before, for fire and splinters reach them all the same. A gunboat takes 14 to 17 hits from guns its plates do not stop;
spared one end it meets another. Not tried: thicker plates (40 mm did nothing in section 12.2, and a tank's 75 mm gun goes through 135), other ranges, and fewer hits on boats, which would be a new rule.

**Cheaper boats would be too good.** A price does not change how a battle goes, so it can be worked out: net per 100 of the two-gun boat would be a tank's at about 160 points, of the one-gun boat at about 80. Tried was a hull at 40 points for 60 and ship's plate at 1 point
a tonne for 2, which makes them 183 and 129: the boat and one more squad then cost what a medium tank does. `hunter`, `raider`, `steady` and `combined` (`ambusher` has no place left for a squad), 180 battles a way, on seeds that nothing was tried on.
Wanted were no more than 5 battles in 100 won more or less than with the tank.

| in the place of a medium tank | points | seeds | battles won, less with the tank |
|---|---|---|---|
| gunboat with two guns at 183, and a squad | 238 to 248 | 6801 to 6809 | **+16 ± 9** (61 of 100 for 45): a boat would be a must |
| the same boat alone | 183 | the same | +1 ± 10 |
| **as the game is**: gunboat with one gun at 186, and a squad | 241 to 251 | 6811 to 6819 | +2 ± 10 |
| **as the game is**: gunboat with two guns at 243, alone | 243 | the same | −1 ± 10 |

- **One more squad alone is worth 15 ± 8 battles in 100**, more than what a boat does or fails to do. Any price that leaves room for a squad beside boat and tank makes the boat a must; one that does not changes hardly anything. 193 points were therefore not tried.
- **All 720 pairs together** (all rounds, prices do not matter here): a gunboat with two guns in the place of a medium tank wins **1.7 ± 4.8 battles in 100 fewer**. Net blames it for being lost; what it draws upon itself in the meantime does not count there.
- Even the one with one gun is no bad buy for who spends what it saves. Models seldom do: that is why theirs is the worst buy they make.

**Choices**

- **No price, plate or rule is changed.** By battles won, the torpedo boat and the gunboat with two guns are worth what a tank for the same points is, the torpedo boat by net as well. Building the gunboat stronger did not help, and making it cheaper helps too much.
- **AI commanders get gunboats with two guns only**, by the form of section 12.3: this is where the points were lost, and it costs the game nothing. A person or a script may still build one with one gun.
- The scripts, the rules as they were written down, and the results of all battles are in the notes folder of these sessions, outside the repository (`spg-ai/boats-worth`).
