# Battle mode: factions

What each faction has, in the game and as drawings, and what is decided about a second one. Begun 2026-12-23.
Formats and rules are in [battle-contracts.md](battle-contracts.md); numbers of what is in the game are in
`frontlines/data/battle.json`, sizes of what is only drawn in `SIZES` in `viewer/battle/vehicles.js`. If this page and those
differ, those are right. How vehicles are drawn, looked at and checked is in [battle-models.md](battle-models.md).

## 1. The first faction

Everything battle mode has today. It has no name yet, and the code knows no factions: both sides build from the same parts
and differ only in colour, red and blue.

### In the game

Commanders do not buy finished vehicles. They design them from parts, for 1,000 points a side, so these are families:

| Family | Parts | Role |
|---|---|---|
| Light tank | light hull, 4.6 m; small or open turret; up to 50 mm | cheap, quick, flanks |
| Medium tank | medium hull, 5.8 m; up to the medium turret; up to 75 mm long | the mainstay |
| Heavy tank | heavy hull, 7.0 m; up to the large turret; up to 88 mm | thick front, slow |
| Scout car, 4 wheels | small or open turret; plates up to 20 mm | sees for the others |
| Armoured car, 6 wheels | small or open turret, up to 50 mm; plates up to 30 mm | fast, goes round |
| Field gun | fixed mount with a shield, 20 to 88 mm | lies in wait; cannot move |
| Tank destroyer, 4.9 m | its own hull and open casemate, 4 men, no machine gun; up to 75 mm long, 12 degrees each way | a long gun for about half a tank's price; thin and open |
| Assault gun, 6.1 m | its own hull and closed casemate, 4 men, no machine gun; 105 mm short, 10 degrees each way | thick front, goes ahead against guns and squads; weak against tanks |

- **How the light three are drawn** (2026-12-25): the light tank with five big dished wheels, a silencer across its tail and an engine deck of two square hatches and one grille across;
  the scout and armoured cars with solid wings from the arches to the nose and the tail and a bumper as wide as the wings. The small turret has a broad round-fronted shield and a big cupola.
- **Turrets:** small (1 man), open (2 men), medium (3), large (3), gun shield (3); walls fixed on the hull, open or closed (3).
- **Guns:** 20 mm autocannon, 37 mm, 50 mm long, 75 mm short, 75 mm long, 88 mm, 105 mm short.
- **Engines:** 100, 200 and 500 kW petrol, 300 kW diesel. **Running gear:** narrow, standard and wide tracks; air-filled and run-flat tyres.
- **Infantry:** rifle squad (8 men, a light machine gun), rocket squad (6 men, two launchers), AT rifle squad (8 men, two AT rifles).

### Drawn, not in the game

Finished as models in both colours, with crews, moving parts, dirt and wear. No commander can buy them. They have no rules, wrecks or hit marks. Guns and
armour in `SIZES` are suggestions that nobody has balanced.

| Vehicle or weapon | Length | Men | Shown as | Gun suggested |
|---|---|---|---|---|
| Utility truck, 6 wheels | 6.5 m | 2 | covered, open | - |
| Heavy truck, 6 wheels, long hood | 8.9 m | 2 | empty, loaded | - |
| Prime mover, tracked | 5.8 m | 8 | alone, towing a field gun | - |
| Utility car, 4 seats: a flat face with the spare wheel on it, the men over the front wheels, the engine between them | 3.5 m | 4, or 3 with the gun | plain, with a machine gun on a post | machine gun |
| Tankette, open: engine in front under a long low hood, the men in a pen behind an upright shield | 3.1 m | 2 | - | machine gun in the front |
| Tankette, one-man turret: an upright box far forward, a square turret on the right, a low engine deck behind | 3.4 m | 2 | - | 20 mm |
| Infantry tank: thick on every side and slow. Plates hang the whole length of its sides, with openings for the mud; on them a box with an upright face and a square turret well forward; behind, a flat deck with benches and rails to ride on and a telephone at the tail | 6.6 m long, 3.45 m wide, 2.9 m high: longer and broader than the medium tank, shorter than the heavy | 5: driver, machine gunner; gunner, loader, commander | plain | 75 mm short, all round, 8 degrees down to 20 up, with a machine gun beside it and one in the hull; plates suggested at 100 mm in front and on the turret, 70 at the sides, 50 behind |
| Light infantry support gun | 2.2 m | 4 | firing, pushed by hand | 75 mm short |
| Light mortar | - | 3 | set up, changing, carried | 60 mm |
| Machine gun on a tripod | - | 3 | set up, changing, carried | machine gun |
| Light anti-aircraft gun on a turning mount, a shield in two halves | 3.8 m | 3 | set up | 37 mm automatic, all round, 5 degrees down to 85 up |
| Utility truck with that gun on a flat bed | 6.5 m | 4 | plain | the same; over the cab, 25 degrees to each side, no lower than 5 up |

**Planes** (2026-12-27), in `viewer/battle/planes1.js`. The three of the game were drawn again on the same day; length, span, shape from above and rules are as before.

| Plane | Length, span | Men | Shown with |
|---|---|---|---|
| Dive bomber: wings bent down and up again, legs in deep flat trousers, slats that hold it back in the dive | 9.9 m, 13.0 m | 2 | one heavy bomb on a crutch, a gun behind |
| Tank hunter: a narrow tub of bolted plates round one great gun, a small cockpit with flat panes over the breech, behind that an ordinary round tail; two engines | 11.1 m, 14.2 m | 1 | the gun, its barrel out past the propellers, fed from a drum across the body; two machine guns to aim it with |
| Torpedo floatplane: two wings one over the other with wires between, two floats | 10.4 m, 13.6 m | 2 | one torpedo, a gun behind |
| Assault glider: a box for a squad under a long wing, a flat nose with two lamps, square windows, a skid to land on, a wide door on each side | 11.8 m, 17.0 m | 2, and a squad | nothing |
| Transport: a van with wings, square and flat-faced; the wing on its roof, two fins held high, and between them a ramp that comes down | 14.7 m, 21.0 m | 2 | boxes tied down in front, room for a utility car or a squad behind |
| Observation airship: a bag of cloth over ribs, a cabin and two pushing engines under it | 26.2 m long, 10.4 m across its fins | none drawn | nothing |

### How it looks

So that additions fit, and a second faction can differ on purpose:

- The 1940s in feeling, of our own design: no copy of one real vehicle, no real markings.
- Flat welded plates with clear slopes at the front (35 to 45 degrees on tanks), angular turrets, a muzzle brake on the big guns.
- Planes with straight wings, tips and fins cut off square, open round engines. Flat plates only where they have a reason: armour round a man or a gun, a hold that has to be square. The factions differ in
  how things are built, not in everything (the owner, 2026-12-27: they need not be opposites, planes need not look like tanks, and plain is not always bad).
- Trucks and cars with a hood in front, an upright grille, separate fenders and canvas.
- Army paint with the side's colour in it, a white number, a thin aerial.
- Men in round, brimmed steel helmets and braces; tank crews in padded caps with goggles.
- Vehicles start clean. Dirt, wear, soot and rust come from use.

### What it would take to bring a drawing into the game

- **The open tankette** has its gun in the front: the rules for a gun with a small arc on a hull that drives exist since the tank destroyer and the assault gun ([battle-spg-plan.md](battle-spg-plan.md)).
- **Trucks, prime mover, utility car:** they carry or tow, and nothing in a battle can be carried, towed or supplied yet. Without that they have no job.
- **Mortar:** fire over hills at what others see. No weapon does that yet.
- **Tripod machine gun, infantry gun:** men who set up a weapon and pack it again; `Team3D` can show both.
- **Infantry tank:** no new rule: a tank with a hull and a turret of its own, slower than all others (a suggestion: 5 m/s, where the heavy tank has 10.5). Its job, to go ahead of squads and stand hits from any side, needs a
  commander who keeps it with them. Riding on the deck and the telephone are only drawn. Its side plates cover half the track, which the rules for hits on tracks do not know.
- Each needs a job in the fight and a number that shows it does it, wrecks and hit marks, and a full review of its model.

## 2. A second faction

### Decided by the owner (2026-12-23)

- There is to be a second faction, with vehicles of its own.
- It is optional: both sides of a battle can still be the same faction.
- It **fights differently**: hulls, turrets and guns of its own, with real strengths and weaknesses, not the first faction's numbers in another shape.
- Red and blue go on telling the **sides** apart, not the factions. Factions differ by shape and uniform.
- Its character is **not defined in advance**. It is to grow out of the vehicles the owner asks for; nobody writes a theme for it first.
- The owner chooses which vehicles are drawn, and when.

### Drawn, not in the game

| Vehicle | Size | Men | Guns suggested |
|---|---|---|---|
| Heavy tank, two turrets | 8.6 m long, 4.75 m wide, 3.1 m high to the cupola: bigger than the first faction's, which is 7.6 by 4.0 by 2.9 m as drawn | 5: driver, machine gunner, gunner, commander, loader | 105 mm, short, in the main turret, all round; a machine gun in a small turret on the right of the bow, 75 degrees each way |
| Tankette, ribbed nose, two cylinders across the tail (the owner's choice of three, 2026-12-23) | 3.95 m long with the bar in front, 2.2 m wide, 1.9 m high to the turret's roof: a little bigger than the first faction's with a turret, which is 3.4 by 1.9 by 2.1 m | 2: driver, and a commander who also loads and fires, alone in the turret | 20 mm autocannon, all round |
| Light tank, tracks round closed sides, round nose across between them, driver in a post, wide round turret well forward (drawn again after the owner's pictures) | 4.7 m long, 2.4 m wide, 1.95 m high to the turret's roof, 2.25 with the lid open: the first faction's is 4.6 m long | 3: driver; gunner, and a commander who also loads, in the turret | 37 mm, short, with a machine gun beside it, all round, 8 degrees down (5 over the driver's post, 4 straight behind) to 20 up; plates suggested at 28 mm in front and on the turret, 16 at the sides, 12 behind |
| Medium tank, two guns: a short thick one in a riveted box on the right of the nose, a long thin one in a low drum of a turret on an eight-sided platform; tracks round tall closed sides, driver in a post, exhaust lying round the engine deck (drawn again after the owner's pictures) | 6.6 m long, 3.25 m wide, 2.6 m high to the turret's roof, 2.8 with the lid open: the first faction's is 5.8 m long | 5: driver, hull gunner and hull loader; gunner, and a commander who also loads, in the turret | 75 mm, short, in the hull, 10 degrees each way, 8 down to 15 up; 47 mm, long, in the turret with a machine gun beside it, all round, 8 degrees down to 20 up (the drawing leaves room for 14 down over the box and the post, 12 straight behind); plates suggested at 50 mm in front and on the turret, 35 at the sides, 25 behind |
| Truck, four wheels, cab over the engine | 7.4 m long, 2.5 m wide with its mirrors, 3.0 m high with its canvas: between the first faction's two, which are 6.5 and 8.9 m and have six wheels and a hood | 2: driver and mate | none; covered, or open with a load |
| Light car, plated, closed or an open tub with a gun | 4.5 m long over the bar in front and the hook, 2.2 m wide over the mudguards, 2.1 m high to the roof; with the gun 1.95 to the rim and 2.2 to the gun: the first faction's utility car is 3.5 by 1.8 by 1.8 m | 4: driver and one beside him, two on a bench behind; with the gun 3, the third standing at it | none, or a machine gun on a post, all round, 5 degrees down to 35 up; plates suggested at 12 mm in front, 9 at the sides, 6 behind, canvas or nothing on top |
| Armoured car, four wheels, drum turret at the rear | 5.5 m long over the bar in front and the cylinder behind, 2.4 m wide over the mudguards, 1.9 m high to the cab, 2.75 to the turret's roof and 2.9 to the hatch: the first faction's has six wheels and is 5.4 by 1.95 m, with a turret of 1.4 m across; this one's is 1.85 | 3: driver in the cab; gunner, and a commander who also loads, in the turret | 47 mm, short, a little right of the middle, with a machine gun beside it, all round, 10 degrees down to 25 up; plates suggested at 18 mm in front and on the turret, 14 at the sides, 10 behind |
| Troop carrier, a half-track: a round-cornered casing over the engine, a roller in front for ditches, a closed cab with one slot, behind it an open bay with a bench along each side and a step to climb in by | 6.5 m long over the roller and the flaps behind, 2.3 m wide, 2.0 m high at the cab, 1.6 at the bay, 2.6 to the shields | 3, and a squad of 8 on the benches: driver and commander in the cab, machine gunner standing in its roof | machine gun between two halves of a round shield, 100 degrees each way, 5 down to 35 up; plates suggested at 12 mm in front, 9 at the sides, 8 behind, nothing over the bay |
| Gun carrier, the same nose and cab, a deck behind with low sides, their middle let down so that the crew can go round with the gun | as long, 2.45 m wide with the sides down, 2.6 m high to the shield | 4: driver and commander in the cab; gunner and loader on the deck, turning with the gun | 37 mm quick-firing with clips, behind a shield, all round, 3 degrees down to 70 up; plates as the troop carrier, 10 mm on the shield, the deck open above |
| Gun tractor, the same tracks without armour, a ribbed hood and a canvas roof | 6.3 m long, 2.25 m wide, 2.4 m high to the canvas | 5: driver, commander, three of the gun's men on a bench | none; carries twenty shells in racks and a small crane, and can tow a field gun |
| Assault gun, the medium tank's tracks, nose and driver's post: an eight-sided house in steps instead of the turret, the gun in a round-topped hood beside the driver; behind, the engine in a tall upright block with two strapped doors under a long slot, a fat silencer along its left edge (the owner's choice of three, 2026-12-24) | 6.6 m long, 3.3 m wide, 2.5 m high to the roof, 2.7 to the commander's tower, 16 cm lower than the medium tank: the first faction's is 6.1 by 3.7 by 2.1 m | 4: driver, gunner, loader, commander | 150 mm, very short, 8 degrees each way, 4 down to 18 up; plates suggested at 70 mm in front, 40 at the sides, 25 behind |
| Tank destroyer, the light tank's closed sides, nose and driver's post on a longer hull: engine behind the driver under a low deck, then a pen with a folded shield of thin plates, open above and behind | 5.6 m long and 2.4 m wide, with a gun that reaches 1.2 m further, 2.3 m high: the first faction's is 4.9 by 2.8 by 1.8 m | 4: driver in the hull; gunner, loader and commander in the pen | 75 mm, very long, 10 degrees each way, 6 down to 14 up, with a rest for it folded down on the deck; plates suggested at 28 mm in front, 14 at the sides, 10 behind |
| Heavy truck, six very big wheels with coarse lugs: an upright riveted cab over the engine, flat in front, a tall plain radiator, a small screen under raised shutters; a high steel body with arches cut for the wheels, the spare wheel in a round ribbed case on its tail | 9.2 m long, 2.8 m wide, 3.5 m high under canvas and 3.1 open, a bed of 5.8 by 2.6 m: the first faction's is 8.9 m, with a long hood and a bed of 4.1 m; the truck is 7.4 m long and 3.0 high | 2: driver and mate | none; covered, or open with a load |

`landship.js` draws the heavy tank, `cutter.js` the tankette, `sloop.js` the light tank, `frigate.js` the medium tank, `barge.js` the truck, `skiff.js` the light car, `monitor.js` the armoured car, `launch.js`, `gunboat.js` and `tug.js` the half-tracks on the chassis in `halftrack.js`, `bombard.js` the assault gun, `culverin.js` the tank destroyer, `freighter.js` the heavy truck, `SIZES` has their numbers under the same names, and the showroom's sheets are `faction2-*`. Their looks so
far, for whatever comes next: riveted plates laid over plates, tracks of deep links all round tall frames that reach ahead of a round bow with one lamp, a toothed wheel left open at
the rear, drum turrets, heavy collars round the guns, plain muzzles. These pieces are in `riveted.js` for other vehicles to use. The truck shares only
the rivets, the round locker doors and the heavy tank's pair of upright exhausts, which is not a mark of the faction: the owner does not want
it on every vehicle (2026-12-23). Its cab is flat-nosed with two lamps, because a round one with round windows looked like a boat to the owner.
The light car has the tankette's ribbed nose, single lamp and bar in front, and the truck's covered rear wheels; its exhaust is one low pipe.
The armoured car is the light car's big relative: the same hood, slot, doors, bar and mudguards, with the heavy tank's drum and collar, the tankette's cylinder across the tail, and one low pipe.

The half-tracks were drawn again after five pictures the owner gave (2026-12-23), as guidance for some of them and not to copy. All three have a long low track that hangs on one pin in the middle of a riveted beam,
which hides its small wheels, one lamp on the nose and one low exhaust. The two with armour have the casing, upright, blunt and without a grille, with a raised plate on it, the roller, a spare wheel at each flank and leaning sides;
the gun tractor keeps the light car's ribbed hood behind the truck's arched grille. The assault gun
has the medium tank's hull with a tail of its own, the tank destroyer the light tank's sides and nose, and both have the gun in a round-topped hood, as the tanks have. The heavy truck shares only rivets, round locker doors and laid plates with the others:
its body, wheels, spare wheel's case and towing triangle take the spirit of a big truck at the edge of one of the owner's pictures. These three were drawn again on 2026-12-23 without pictures of their own, so that they look as old as the tanks and half-tracks.

The two tanks between the tankette and the heavy one are brothers: closed sides inside tracks that run right round, a round nose across between them with one lamp, the driver in an upright post, the gun in an arched housing. All four tanks have closed sides.
The light tank was drawn again after three pictures the owner gave (2026-12-23), again as guidance and not to copy: it has the turret with curved sides and one big hatch, the gun in an arched housing with a block for the slot and the
machine gun beside it, the driver's post, an opening in each side where the mud falls out, and a silencer across the end of its deck under a mesh.
The medium tank followed the same day after six more pictures. Against the light tank it is longer and taller, with a second gun, a drum with upright sides instead of a bowl, and a platform under it. Against the heavy one it is a quarter shorter and a third narrower; its nose is a barrel lying
across and set back between the tracks, where the heavy one's is an upright round bow; its second gun is thick and sits in a square box, where the heavy one has a small domed turret; its pipe lies on the deck, and there is no beam and no upright exhaust.

**Its planes** (2026-12-27, asked for by the owner), in `viewer/battle/planes2.js`, are drawn only, like the rest of this faction. What marks them: round wing tips, tails and fins, the whole tip in the side's colour;
engines in riveted barrels with a radiator behind upright bars, wheels in casings, ribs along the body, turrets of five shapes. No copy of one real plane.

The owner on style (2026-12-27): the factions do not need to be opposites, though their styles would likely not be identical; planes do not need to look exactly like the tanks and cars;
generic is not always bad.

| Plane | Length, span | Men | Shown with |
|---|---|---|---|
| Dive bomber: wings bent down and up again, legs in deep flat trousers, slats that hold it back in the dive | 9.9 m, 13.0 m | 2 | one heavy bomb on a crutch, a gun behind |
| Tank hunter: a narrow tub of bolted plates round one great gun, a small cockpit with flat panes over the breech, behind that an ordinary round tail; two engines | 11.1 m, 14.2 m | 1 | the gun, its barrel out past the propellers, fed from a drum across the body; two machine guns to aim it with |
| Torpedo floatplane: two wings one over the other with wires between, two floats | 10.4 m, 13.6 m | 2 | one torpedo, a gun behind |
| Assault glider: a box for a squad under a long wing, a flat nose with two lamps, square windows, a skid to land on, a wide door on each side | 11.8 m, 17.0 m | 2, and a squad | nothing |
| Transport: a van with wings, square and flat-faced; the wing on its roof, two fins held high, and between them a ramp that comes down | 14.7 m, 21.0 m | 2 | boxes tied down in front, room for a utility car or a squad behind |
| Observation airship: a bag of cloth over ribs, a cabin and two pushing engines under it | 26.2 m long, 10.4 m across its fins | none drawn | nothing |

### How it looks

So that additions fit, and a second faction can differ on purpose:

- The 1940s in feeling, of our own design: no copy of one real vehicle, no real markings.
- Flat welded plates with clear slopes at the front (35 to 45 degrees on tanks), angular turrets, a muzzle brake on the big guns.
- Planes with straight wings, tips and fins cut off square, open round engines. Flat plates only where they have a reason: armour round a man or a gun, a hold that has to be square. The factions differ in
  how things are built, not in everything (the owner, 2026-12-27: they need not be opposites, planes need not look like tanks, and plain is not always bad).
- Trucks and cars with a hood in front, an upright grille, separate fenders and canvas.
- Army paint with the side's colour in it, a white number, a thin aerial.
- Men in round, brimmed steel helmets and braces; tank crews in padded caps with goggles.
- Vehicles start clean. Dirt, wear, soot and rust come from use.

### What it would take to bring a drawing into the game

- **The open tankette** has its gun in the front: the rules for a gun with a small arc on a hull that drives exist since the tank destroyer and the assault gun ([battle-spg-plan.md](battle-spg-plan.md)).
- **Trucks, prime mover, utility car:** they carry or tow, and nothing in a battle can be carried, towed or supplied yet. Without that they have no job.
- **Mortar:** fire over hills at what others see. No weapon does that yet.
- **Tripod machine gun, infantry gun:** men who set up a weapon and pack it again; `Team3D` can show both.
- **Infantry tank:** no new rule: a tank with a hull and a turret of its own, slower than all others (a suggestion: 5 m/s, where the heavy tank has 10.5). Its job, to go ahead of squads and stand hits from any side, needs a
  commander who keeps it with them. Riding on the deck and the telephone are only drawn. Its side plates cover half the track, which the rules for hits on tracks do not know.
- Each needs a job in the fight and a number that shows it does it, wrecks and hit marks, and a full review of its model.

## 2. A second faction

### Decided by the owner (2026-12-23)

- There is to be a second faction, with vehicles of its own.
- It is optional: both sides of a battle can still be the same faction.
- It **fights differently**: hulls, turrets and guns of its own, with real strengths and weaknesses, not the first faction's numbers in another shape.
- Red and blue go on telling the **sides** apart, not the factions. Factions differ by shape and uniform.
- Its character is **not defined in advance**. It is to grow out of the vehicles the owner asks for; nobody writes a theme for it first.
- The owner chooses which vehicles are drawn, and when.

### Drawn, not in the game

| Vehicle | Size | Men | Guns suggested |
|---|---|---|---|
| Heavy tank, two turrets | 8.6 m long, 4.75 m wide, 3.1 m high to the cupola: bigger than the first faction's, which is 7.6 by 4.0 by 2.9 m as drawn | 5: driver, machine gunner, gunner, commander, loader | 105 mm, short, in the main turret, all round; a machine gun in a small turret on the right of the bow, 75 degrees each way |
| Tankette, ribbed nose, two cylinders across the tail (the owner's choice of three, 2026-12-23) | 3.95 m long with the bar in front, 2.2 m wide, 1.9 m high to the turret's roof: a little bigger than the first faction's with a turret, which is 3.4 by 1.9 by 2.1 m | 2: driver, and a commander who also loads and fires, alone in the turret | 20 mm autocannon, all round |
| Light tank, tracks round closed sides, round nose across between them, driver in a post, wide round turret well forward (drawn again after the owner's pictures) | 4.7 m long, 2.4 m wide, 1.95 m high to the turret's roof, 2.25 with the lid open: the first faction's is 4.6 m long | 3: driver; gunner, and a commander who also loads, in the turret | 37 mm, short, with a machine gun beside it, all round, 8 degrees down (5 over the driver's post, 4 straight behind) to 20 up; plates suggested at 28 mm in front and on the turret, 16 at the sides, 12 behind |
| Medium tank, two guns: a short thick one in a riveted box on the right of the nose, a long thin one in a low drum of a turret on an eight-sided platform; tracks round tall closed sides, driver in a post, exhaust lying round the engine deck (drawn again after the owner's pictures) | 6.6 m long, 3.25 m wide, 2.6 m high to the turret's roof, 2.8 with the lid open: the first faction's is 5.8 m long | 5: driver, hull gunner and hull loader; gunner, and a commander who also loads, in the turret | 75 mm, short, in the hull, 10 degrees each way, 8 down to 15 up; 47 mm, long, in the turret with a machine gun beside it, all round, 8 degrees down to 20 up (the drawing leaves room for 14 down over the box and the post, 12 straight behind); plates suggested at 50 mm in front and on the turret, 35 at the sides, 25 behind |
| Truck, four wheels, cab over the engine | 7.4 m long, 2.5 m wide with its mirrors, 3.0 m high with its canvas: between the first faction's two, which are 6.5 and 8.9 m and have six wheels and a hood | 2: driver and mate | none; covered, or open with a load |
| Light car, plated, closed or an open tub with a gun | 4.5 m long over the bar in front and the hook, 2.2 m wide over the mudguards, 2.1 m high to the roof; with the gun 1.95 to the rim and 2.2 to the gun: the first faction's utility car is 3.5 by 1.8 by 1.8 m | 4: driver and one beside him, two on a bench behind; with the gun 3, the third standing at it | none, or a machine gun on a post, all round, 5 degrees down to 35 up; plates suggested at 12 mm in front, 9 at the sides, 6 behind, canvas or nothing on top |
| Armoured car, four wheels, drum turret at the rear | 5.5 m long over the bar in front and the cylinder behind, 2.4 m wide over the mudguards, 1.9 m high to the cab, 2.75 to the turret's roof and 2.9 to the hatch: the first faction's has six wheels and is 5.4 by 1.95 m, with a turret of 1.4 m across; this one's is 1.85 | 3: driver in the cab; gunner, and a commander who also loads, in the turret | 47 mm, short, a little right of the middle, with a machine gun beside it, all round, 10 degrees down to 25 up; plates suggested at 18 mm in front and on the turret, 14 at the sides, 10 behind |
| Troop carrier, a half-track: a round-cornered casing over the engine, a roller in front for ditches, a closed cab with one slot, behind it an open bay with a bench along each side and a step to climb in by | 6.5 m long over the roller and the flaps behind, 2.3 m wide, 2.0 m high at the cab, 1.6 at the bay, 2.6 to the shields | 3, and a squad of 8 on the benches: driver and commander in the cab, machine gunner standing in its roof | machine gun between two halves of a round shield, 100 degrees each way, 5 down to 35 up; plates suggested at 12 mm in front, 9 at the sides, 8 behind, nothing over the bay |
| Gun carrier, the same nose and cab, a deck behind with low sides, their middle let down so that the crew can go round with the gun | as long, 2.45 m wide with the sides down, 2.6 m high to the shield | 4: driver and commander in the cab; gunner and loader on the deck, turning with the gun | 37 mm quick-firing with clips, behind a shield, all round, 3 degrees down to 70 up; plates as the troop carrier, 10 mm on the shield, the deck open above |
| Gun tractor, the same tracks without armour, a ribbed hood and a canvas roof | 6.3 m long, 2.25 m wide, 2.4 m high to the canvas | 5: driver, commander, three of the gun's men on a bench | none; carries twenty shells in racks and a small crane, and can tow a field gun |
| Assault gun, the medium tank's tracks, nose and driver's post: an eight-sided house in steps instead of the turret, the gun in a round-topped hood beside the driver; behind, the engine in a tall upright block with two strapped doors under a long slot, a fat silencer along its left edge (the owner's choice of three, 2026-12-24) | 6.6 m long, 3.3 m wide, 2.5 m high to the roof, 2.7 to the commander's tower, 16 cm lower than the medium tank: the first faction's is 6.1 by 3.7 by 2.1 m | 4: driver, gunner, loader, commander | 150 mm, very short, 8 degrees each way, 4 down to 18 up; plates suggested at 70 mm in front, 40 at the sides, 25 behind |
| Tank destroyer, the light tank's closed sides, nose and driver's post on a longer hull: engine behind the driver under a low deck, then a pen with a folded shield of thin plates, open above and behind | 5.6 m long and 2.4 m wide, with a gun that reaches 1.2 m further, 2.3 m high: the first faction's is 4.9 by 2.8 by 1.8 m | 4: driver in the hull; gunner, loader and commander in the pen | 75 mm, very long, 10 degrees each way, 6 down to 14 up, with a rest for it folded down on the deck; plates suggested at 28 mm in front, 14 at the sides, 10 behind |
| Heavy truck, six very big wheels with coarse lugs: an upright riveted cab over the engine, flat in front, a tall plain radiator, a small screen under raised shutters; a high steel body with arches cut for the wheels, the spare wheel in a round ribbed case on its tail | 9.2 m long, 2.8 m wide, 3.5 m high under canvas and 3.1 open, a bed of 5.8 by 2.6 m: the first faction's is 8.9 m, with a long hood and a bed of 4.1 m; the truck is 7.4 m long and 3.0 high | 2: driver and mate | none; covered, or open with a load |

`landship.js` draws the heavy tank, `cutter.js` the tankette, `sloop.js` the light tank, `frigate.js` the medium tank, `barge.js` the truck, `skiff.js` the light car, `monitor.js` the armoured car, `launch.js`, `gunboat.js` and `tug.js` the half-tracks on the chassis in `halftrack.js`, `bombard.js` the assault gun, `culverin.js` the tank destroyer, `freighter.js` the heavy truck, `SIZES` has their numbers under the same names, and the showroom's sheets are `faction2-*`. Their looks so
far, for whatever comes next: riveted plates laid over plates, tracks of deep links all round tall frames that reach ahead of a round bow with one lamp, a toothed wheel left open at
the rear, drum turrets, heavy collars round the guns, plain muzzles. These pieces are in `riveted.js` for other vehicles to use. The truck shares only
the rivets, the round locker doors and the heavy tank's pair of upright exhausts, which is not a mark of the faction: the owner does not want
it on every vehicle (2026-12-23). Its cab is flat-nosed with two lamps, because a round one with round windows looked like a boat to the owner.
The light car has the tankette's ribbed nose, single lamp and bar in front, and the truck's covered rear wheels; its exhaust is one low pipe.
The armoured car is the light car's big relative: the same hood, slot, doors, bar and mudguards, with the heavy tank's drum and collar, the tankette's cylinder across the tail, and one low pipe.

The half-tracks were drawn again after five pictures the owner gave (2026-12-23), as guidance for some of them and not to copy. All three have a long low track that hangs on one pin in the middle of a riveted beam,
which hides its small wheels, one lamp on the nose and one low exhaust. The two with armour have the casing, upright, blunt and without a grille, with a raised plate on it, the roller, a spare wheel at each flank and leaning sides;
the gun tractor keeps the light car's ribbed hood behind the truck's arched grille. The assault gun
has the medium tank's hull with a tail of its own, the tank destroyer the light tank's sides and nose, and both have the gun in a round-topped hood, as the tanks have. The heavy truck shares only rivets, round locker doors and laid plates with the others:
its body, wheels, spare wheel's case and towing triangle take the spirit of a big truck at the edge of one of the owner's pictures. These three were drawn again on 2026-12-23 without pictures of their own, so that they look as old as the tanks and half-tracks.

The two tanks between the tankette and the heavy one are brothers: closed sides inside tracks that run right round, a round nose across between them with one lamp, the driver in an upright post, the gun in an arched housing. All four tanks have closed sides.
The light tank was drawn again after three pictures the owner gave (2026-12-23), again as guidance and not to copy: it has the turret with curved sides and one big hatch, the gun in an arched housing with a block for the slot and the
machine gun beside it, the driver's post, an opening in each side where the mud falls out, and a silencer across the end of its deck under a mesh.
The medium tank followed the same day after six more pictures. Against the light tank it is longer and taller, with a second gun, a drum with upright sides instead of a bowl, and a platform under it. Against the heavy one it is a quarter shorter and a third narrower; its nose is a barrel lying
across and set back between the tracks, where the heavy one's is an upright round bow; its second gun is thick and sits in a square box, where the heavy one has a small domed turret; its pipe lies on the deck, and there is no beam and no upright exhaust.

**Its planes** (2026-12-27, asked for by the owner), in `viewer/battle/planes2.js`, are drawn only, like the rest of this faction. What marks them: round wing tips, tails and fins, the whole tip in the side's colour;
engines in riveted barrels with a radiator behind upright bars, wheels in casings, ribs along the body, turrets of five shapes. No copy of one real plane.

The owner on style (2026-12-27): the factions need not be opposites, only visibly different, as real armies were; planes need not look like their side's tanks and cars;
and generic is not always bad: a plain shape that works beats a mark put on for show.

| Plane | Length, span | Men | Shown with |
|---|---|---|---|
| Light fighter: wings that rise from the shoulders like a gull's, the pilot in the open behind them | 7.9 m, 10.6 m | 1 | two guns on the hood |
| Fast fighter: a racer with guns, all engine in front and the pilot far back under a low hood that runs into the fin; the radiator in a barrel of its own under the belly | 9.6 m, 10.4 m | 1 | four guns in the wings and one through the propeller |
| Heavy fighter: two engines, each running back into a tail boom, a cabin between them | 10.9 m, 14.6 m | 2 | four guns in the nose, one in a ball of glass behind |
| Scout: a pulpit in front with nothing before it, the engine on top of the wing, pushing | 8.4 m, 13.4 m | 2 | nothing |
| Cargo glider: a fat body on four wheels whose nose opens | 15.0 m, 21.0 m | 2 | room for a car or a gun |
| Transport: a thin body on three long legs, with a riveted cask between them that it lands with, lets go of and leaves behind | 17.25 m, 24.0 m | 3 | the cask, 6.5 m long and 2.5 m across, with doors behind; a dome on the back |
| Flying boat: a hull with an anchor and portholes, a bridge with upright windows, the wing high on a post with a float near each end | 18.3 m, 26.0 m | 4 | four bombs under the wing, a tub in the bow, a lantern on the back |
| Tactical bomber: two engines, a nose of glass with a gun in it, a lantern on the back | 15.4 m, 19.0 m | 3 | four bombs under the body |
| Strategic bomber: four engines, three fins, a pair of wheels in each boot | 23.5 m, 32.0 m | 5 | six heavy bombs under the wings, a dome in the bow, a lantern on the back, a cabin at the tail |

**The turrets of its planes** (`turrets2.js`, 2026-12-27) took the place of one drum, the tanks', that sat on every plane alike and had nobody in it. The owner left their shape open:

- **Lantern:** a ring of upright panes under a round roof, its gunner in it, with a view all round. For a broad back.
- **Dome:** glass in a heavy frame on a low ring. For a narrow back or a bow.
- **Cabin:** upright, plates below, tall panes above, a flat lid. It is the end of the strategic bomber's body.
- **Ball:** the end of the heavy fighter's body, which stops in a round riveted rim. A ring round the ball turns on a pin above and one below, and in the ring's two bearings the whole ball tips with the gun and the gunner in it,
  so that he always looks along the gun and nothing moves past his legs; a box under the gun holds his boots. It stood on a shelf behind the body first; the owner found that weird, rightly (2026-12-27).
  It took the place of a cable reel on its side, which the owner found ridiculous (2026-12-27): it had spokes and a hub for show, and its closed cheeks left the gunner blind to both sides.
- **Tub:** open, with a padded edge, and in it a man who stands at a machine gun behind a bent shield. In the bow of the flying boat.

In lantern, dome and cabin the guns turn on a pivot inside, and rise in an open slot that runs from the sill up over the roof; a bent shield goes up and down in it with them.
The owner asked for that (2026-12-27): a turret has to be able to raise its guns, and the first lantern, with a closed front under a brim, could not. A diver's helmet with round windows
was also drawn first and redesigned at the owner's word. Measures (the owner asked, 2026-12-27): a turret on the body is 60 to 85 % as wide as the body under it (the open tub half), for a gunner 0.7 m across;
his head has 0.1 to 0.3 m to the roof, and he looks over the guns, not into them.

Not every turret has two guns (the owner, 2026-12-27). Of eight, two have: the tactical bomber's back, the only guns it has behind, and the strategic bomber's tail, where most attacks come from. The backs of the
strategic bomber and the flying boat have one autocannon, `heavy`, with the spring that takes its kick in sight: broad turrets on big planes. The heavy fighter, the cask transport and both bows have one machine gun,
since room or weight is short there. The slot is as wide as the guns need.

**Its men** (`men2.js`) have the first faction's skeleton, poses, kinds of squad and places for hands and muzzles, so they can stand in for them, and a dress of their own, a suggestion:

- **Infantry:** a long coat, split so that it goes with the legs; a round helmet without a rim and a cloth over the neck; high boots; a pale blanket roll across the body, with a hide pack and an upright spade, or a mess tin and a bag.
- **Assistants:** two tall round rocket cases, or one flat case of long rounds.
- **Weapons:** a rifle in wood to the muzzle, a machine gun with a thick jacket and a flat drum, a slim launcher with a square shield, an anti-tank rifle with a ribbed barrel. They are drawn differently, not made to do anything different.
- **Crews:** short jackets, breeches and no steel helmet: leather and a padded hood in tanks and armoured cars, shirt and folded cap in trucks and at guns, a beret for whoever commands. All vehicles above have them.

No battle chooses this dress yet: `Squads3D` takes what each side's infantry wears, and `SIZES` has `faction: 2` for vehicles.

What the engine lacks for the medium tank: a gun in the hull beside one in a turret, with its own gunner, loader, small arc and target, for which the driver turns the tank. `SIZES` tells it as the heavy tank's second turret, under `second`.

What the engine lacks for the heavy tank: a second turret, with its own gun, gunner, arc and target (the machine gun a tank has now sits in its main turret); a turret as a drum and
a hull that is not one box with sloped sides, for hits; and tall tracks that cover the sides, so that a hit there meets track and side plate, not hull. The drum, the hull and the tracks hold
for the tankette too, and besides: cylinders and pipes in the open behind, which any rifle can hit, and a crew of two, one of whom has three jobs.

### Taken as given, unless the owner says otherwise

- Each side's faction is chosen when a battle is set up. Without a choice both are the first faction, so battles go on as they are.
- Same budget and same limits for both.
- 1940s in feeling and of our own design, as the first.
- Drawings first, for the owner to look at, before any rule.

### Open

Which vehicles come after these, what they turn out to be good and bad at, and names for both factions.

### What it means for the code

- **Parts.** A faction is a list of parts it may build from, so the catalog must say who may use which. Shared parts are possible.
- **Looks.** The viewer picks a shape by the hull and turret a design has. New hulls and turrets with their own ids can bring their own shapes. Soldiers and shared
  parts have no such id, so for those the viewer needs to be told the faction.
- **Commanders.** The scripted ones have fixed designs, so each needs a force for the second faction, or commanders of its own. The AI commanders' briefing lists the parts on offer, so
  it follows the faction.
- **Balance.** Every pairing of factions has to be measured, and that is what costs time: two factions have three pairings where there was one.
- **Files.** A battle's files must say which faction each side has. Older battles have none and count as the first.
