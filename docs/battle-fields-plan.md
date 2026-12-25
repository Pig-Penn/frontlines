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
