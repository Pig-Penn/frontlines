# Battle mode: drawing vehicles

How a vehicle is drawn, looked at and checked, for a session that has never done it. What each faction has, with sizes, guns and
the reasons for its looks, is in [battle-factions.md](battle-factions.md). Vehicles that are drawn but not in the game are in `SIZES` in
`viewer/battle/vehicles.js`; their bodies are functions in files of their own.

**Where the work goes.** The drawing session works with the owner directly and lands its own drawings ([coordinator.md](coordinator.md), "Landing a branch on `main`"):

1. `check.py` is clean and you have looked at every picture. Battle rules (`frontlines/`) are never changed for looks alone.
2. Send the owner the pictures and a few plain sentences: what is new, what is weak. A picture may be at most 8000 pixels on a side, or it does not reach their phone.

## 1. The two tools

```powershell
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop                    # nine views, 5 seconds
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop --close            # twelve close-ups, where faults show
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop --beside culverin  # in one row, from six sides
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop --beside culverin --view behind   # from one side only, larger: front, ahead, rear, behind, side, above
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop frigate --grass    # as in a battle, 60 m away
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop --before           # as last committed, over what it is now
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR sloop --at 1,0,1.5 --from 40,25 --from 180,30 --far 4   # one spot, twice
& $env:FRONTLINES_PY tools/battle/models/check.py sloop                           # sizes, touches, clear angles, triangles
& $env:FRONTLINES_PY tools/battle/models/check.py                                 # every vehicle, a minute
& $env:FRONTLINES_PY tools/battle/models/look.py OUT_DIR trench:line bunker --grass --men   # field works, planes and boats: section 8
& $env:FRONTLINES_PY tools/battle/showroom/serve.py OUT_DIR --headless --only faction2-tanks   # the showroom's sheets
```

A machine of the game, built from parts, is asked for as hull-turret-gun or hull-turret-gun-tracks: `look.py OUT_DIR light-small-37 scout_car-open-20-runflat`.
`check.py` does not know those; the tests of `test_battle_viewer.py` hold their hit marks and wrecks, and `showroom/serve.py --only wrecks` shows them lost.

`OUT_DIR` is any folder outside the repository. The tools draw the files of the checkout they stand in and leave nothing running. `look.py`
needs Chrome, Chromium or Edge, `check.py` needs Node. Look at every picture yourself: a finished run says nothing about the drawing.

## 2. From the owner's pictures to a model

The owner sends pictures for one vehicle or a group, as inspiration, never to be copied. No real vehicle, no real markings.

1. **Read the big shapes, not the details.** For each picture: the outline from the side, the outline from the front, where the mass sits, what stands out.
2. **Write a list of 5 to 8 features to take** before you draw, for your report, and beside it what will differ from the pictures and from its relatives. Example, the light tank: *closed sides
   inside the tracks; a round nose across between them; a driver's post; a wide round turret with one big hatch; the gun in an arched housing; holes for the mud; a silencer across the tail.*
3. **Turn it into numbers before drawing**: an entry in `SIZES`, measured against the nearest vehicles of both factions. The men set the heights: hips
   0.33 m and steering wheel 0.70 m above the floor, 1.7 m from floor to roof for a sitting man in a cap.
4. **Look for a sister.** If one has the parts, export them with a parameter instead of drawing them again. `check.py` then proves that she did not change.
5. **Draw it all once**, big to small: hull, house or turret, gun, running gear, then hatches and slots, then rivets, tools and exhaust.
6. **Judge the silhouette first**, in the side and front views, and change big shapes now. Then close-ups, then `check.py`. Two or three rounds are usual.
7. **Compare**: `--beside` its sister and its like in the other faction, for proportions and size. Judge a drawing close up. Whether two vehicles of one side look alike from far away does not matter, and is no reason to redraw (the owner, 2026-12-26); the two sides must still be easy to tell apart. `--grass` shows how it sits in a battle.
8. **Write down what is weak in it, and read section 3 again.** What stands on both lists is mended now, not reported.

**An open choice** is settled by the drawing session itself (the owner, 2026-12-25): draw trials side by side, pick the one you would recommend with this section's table in mind, and write down why. Trials side by side still show the owner the choice in the final report. Give the vehicle passing versions in `SIZES`
(`versions: ['a', 'b']`), read `m.version` in its body, and draw `KIND:a --beside KIND:b`. The look it has now stays the first version, so that nothing else changes. Trials may be committed on your branch
while the owner chooses; the losers, their rows in `accepted.json` and their names in `versions` go before the merge into `main`.

**An approved drawing** changes shape only when the owner asks. The first faction's tank destroyer (`destroyer.js`) and assault gun (`assault.js`) were redrawn and are done
(2026-12-24). Rules are being built on their sizes ([battle-spg-plan.md](battle-spg-plan.md)), so tell that session of any change to them. Both have hatches, lamps, guards, skirts, stowage and engine
covers as parts named as `wrecks.js` knows them (`lid`, `lamp`, `guard`, `skirt`, `stow`, `gear`, `cloth`). Only the gun moves; on the destroyer the saddle and the gunner turn with it.

## 3. The owner's taste

| What the owner said or chose | What follows |
|---|---|
| The truck's cab "looks very odd; like a boat or something". It had a round front, round windows and a riveted rim. | Trucks have flat noses, a split windscreen, ordinary windows, a grille and two lamps. |
| Not every vehicle of the second faction should have the two upright exhausts. | Only the heavy tank and the truck have them. A feature is no family mark until the owner says so. |
| "Is the light tank's turret too centered?" It was 10 cm ahead of the middle; of two trials the forward one won. | Turrets sit clearly off the middle. |
| "would u widen the tank", of the heavy tank beside the first faction's. Hull, tracks and turret grew wider, not longer. | A heavy vehicle must look heavy from the front too. |
| Three trials of the tankette: the ribbed nose with two cylinders across the tail won, a round engine lost. | One or two odd big shapes make a vehicle. Many small ones make noise. |
| Three tails for the assault gun: the plain upright block with two doors won over a wide chest across the tracks and over the medium tank's sloped deck with its pipe. | A sister may have a tail of her own; a plain, solid one will do. |
| Two trials each for the first faction's assault gun and tank destroyer: the owner left the choice to the drawing session, which took the upright block over a wedge, and the low arrowhead over a high hood. | Two sisters: one tall and square, one low and pointed. |
| "Nothing is *forcing* you to make vehicles that are related to each other." Borrowed parts and relatives are fine: "that can make sense in lots of cases" (2026-12-24). | Decide it for each vehicle. A family look is a choice with a reason, neither a duty nor forbidden. |
| "It is ok if your drawn vehicles resemble real existing vehicles", and "you can use whatever shapes you want" (2026-12-24). | A likeness is no fault and no reason to redraw. Still no copy of one real vehicle and no real markings. Round, cast and riveted shapes are open to the first faction too. |
| Two trials each of the first faction's two tankettes and its utility car, a low and pointed, b upright and square: b won all three times, once against the drawing session's advice. | When in doubt, upright, square and plain. |
| "I don't care if, from a distance, the medium tank looks slightly similar to the light tank" (2026-12-26). The light tank's turret, moved 75 cm forward for that, went back to 10 cm. | No check of how vehicles differ far away. Battle rules (`battle.json`, hit boxes, a turret's place) are never changed for looks alone. The two sides stay easy to tell apart. |
| Three wholly new shapes for the first faction's two trucks and prime mover (half a cab beside the engine; eight wheels and a crane; engine behind, crew face to face) lost to the old ones: "I liked the silhouettes of the 3 old ones" (2026-12-24). | Ask what they like in the present drawing before replacing it. "Redraw" may mean the same outline, better drawn: bigger tyres and road wheels, a broader nose, solid wings, no gaps under the bed. |

The light tank, scout car and armoured car of the game were left to the drawing session ("You decide what to do for those 3", 2026-12-24). They kept
their outlines and hit boxes: bolted plates, a full row of dished wheels, mudguards bent round the wheels, a broad nose with two hooded slits and a bumper as wide as the car.
They were drawn better again on 2026-12-25, still inside their hit boxes. The cars' mudguards became solid wings from the arches out to the nose and the tail, as the trucks'
wings are, so that from the front the cars are broad and from above no ground shows between nose and wings. The small turret, which all three carry, has a broad
round-fronted shield and a big cupola; the light tank has an engine deck of its own, two square hatches and one grille across, which tells it from the medium tank
and the armoured car from above. No trials were drawn: the wings follow what the owner chose for the trucks.
On 2026-12-26 the coordinator had the light tank's turret moved 75 cm forward so that it would not read as a smaller medium tank from far away, which changed battles; the owner had it undone the same day,
since looking alike at a distance does not matter to them (the table above). It stands 10 cm ahead of the middle again, as the game has it.
The medium and heavy tanks followed the same day ("Now do the medium and heavy tanks too if safe"), again with their outlines and hit boxes. The medium is bolted and runs on
four sprung pairs of wheels; the heavy is welded, with interlocked plates, a slit between two thick bars and a broad block round its gun. Their wheels are in `GEARS` (`tanks.js`);
`STYLES` stays as it is for the tank destroyer, the assault gun and others that borrow from it.

The infantry tank ("Build an infantry tank for this faction", 2026-12-24) was drawn without pictures or trials, on what is in the table: upright, square, heavy from the front, one odd big shape,
which is the slab along its sides, and one that tells its job, the deck with benches.

What has worked since, for the second faction:

- **Old**: rivets in rows, plates laid on plates, blunt casings, slots in blocks, one lamp, dished wheels, straps. **Too modern**: rounded roof edges, mirrors on stalks, a car's grille, lamps on the roof, big curved panes.
- Sisters differ in outline from the front as well as the side: a house against a drum, an open pen against a turret, a long barrel against a short one.
- A new vehicle is clean. Dirt and wear come from use, so none is drawn.

## 4. The code, and its traps

A body is `function name(m, kit, panes)`. x is forward, y left, z up, the ground at 0, all in metres. `culverin.js` is a good one to read: it borrows her hull from `sloop.js`.
Shared parts are in `shapes.js` (solids), `coachwork.js` (plates, pipes, cloth, seats, lamps), `riveted.js` (the second faction's) and `frigate.js` (arches, rails).


What they take. `p` is a point `[x, y, z]`, `out` the direction `[x, y, z]` a face looks in, `s` a side, 1 left or -1 right, `line` the paint of rivets, mostly `m._shade(1.3)`; the last values may be left out:

| Call | What it draws |
|---|---|
| `kit.box(long, wide, high, color, place)`, `kit.rod(r0, r1, long, color, place, sides)`, `kit.post(r0, r1, high, color, place, sides)` | A solid with its **middle** at `place`, which is an `at(...)` |
| `loft([ring, ring, ...])` | A closed solid through rings of points `p`, all with the same number; goes into `kit.add(solid, color)` |
| `prism([[x, z], ...], y0, y1)` | An outline seen from the right side (x to the right), anticlockwise and convex, made thick from y0 to y1; into `kit.add` |
| `along(x0, [[y, z], ...], x1, [[y, z], ...])` | A solid between two cross-sections, anticlockwise with y to the right; into `kit.add` |
| `slab(kit, [p, p, p, ...], thick, color, out)` | A flat plate between corners in turn, growing by `thick` along `out` |
| `laid(kit, [p, p, p, ...], thick, color, out, step, r)` | The same with a dark seam and rivets all round: the faction's plate |
| `rivets(kit, [p, p, ...], out, color, step, r)`, `rivet(kit, p, out, color, r)` | Rivets along a line, none on its last point; one rivet |
| `rivetRing(kit, x, y, z, r, count, color, from, to)` | Rivets round an upright drum, angles in radians, 0 ahead |
| `pipe(kit, [p, p, ...], r, color, sides)` | A round bar through points |
| `rail(kit, p, p, out, r)` | A handle or rung from one point to another; here `out` is how far it stands off, in metres: `[-0.05, 0, 0]` |
| `slit(kit, place, color, dark, wide)` | A block with a slot, facing along the x of `place` |
| `roundDoor(kit, p, s, r, color, dark)` | A round hatch in an upright side |

- **Paint** is `m._shade(k)`, a shade of the side's colour. Names such as `DARK`, `STEEL` and `RUST` are for what is not painted, never for armour.
- `rod(r0, r1)` lies along x, r0 **behind**; `post(r0, r1)` stands, r0 **below**. `loft` takes rings lowest first, anticlockwise from above; the wrong way round, faces vanish.
- `at(x, y, z, roll, pitch, turn)` places a solid, angles in radians: roll lifts its left side, pitch lowers its nose, turn goes to the left. They are done in the order turn, pitch, roll,
  about the vehicle's axes. To tilt a part that is already turned: `at(x, y, z, 0, 0, turn).multiply(at(0, 0, 0, 0, pitch))`.
- **Where things are**: the constants at the top of a body's file are its measurements, and a relative's are found there too. The medium tank's hull is
  `chassis` in `frigate.js`, with her rear deck, `tail`, unless it is given another `deck`; the light tank's sides and nose are `flank` and `fore` in `sloop.js`; the half-tracks' are in `halftrack.js`. If a function draws both what is shared and what is not, split it first and check that nothing changed.
- **Outlines come in two kinds**, `[x, z]` or `[y, z]` for solids and `[x, y]` for lines on a deck. A third number slips in without an error: straps once hung to the ground through the tracks.
- **Glass** goes into `panes`. `kit.cloth` marks cloth, `kit.handled` what hands and boots rub, `kit.part('aerial')` what bends.
- **What turns** goes into a `Kit` of its own, added with `m._mesh(kit, m.turret, TURRET)` or `m.gun`; its zero is the point it turns about.
- **Wheels of its own** come from `m.wheelShape`. Radius with lugs stays within `wheels.r`, or the vehicle sinks in. Steered wheels need room: the tub between them is narrow below.
- **A man too low behind a window** means a wrong floor in `seats`, not a wrong window.
- The **first version** is the default everywhere, also in the showroom.

A **new vehicle** is named in these places:

1. `SIZES` and `BODIES` in `viewer/battle/vehicles.js`, and its import there.
2. `tests/battle_vehicle_check.mjs`: `covered`, how high a head may be; `closed`, if its men stand in hatches of a hull that is not drawn inside.
3. `theirs` in `tests/test_battle_viewer.py`, if it has a file of its own: no battle may load it.
4. `LINES`, and `closer` if it is small or large, in `tools/battle/showroom/showroom.js`.
5. `tools/battle/models/accepted.json`, by `check.py KIND --record`, after you have looked at each touch.
6. The table in `battle-factions.md`, and a comment at the top of its file that says what it draws.

**The men** (`bodies.js`, joints in `squads.js`) are 1.70 m tall without a helmet: hips at 0.87 m, 0.49 m across the sleeves, a waist narrower than the chest, a hand of neck.
Every seat, floor and gun ring is fitted to a man with shorter legs, so those who sit or stand in a machine have legs 0.94 as long: `INSIDE` and `SHORT` in `crew.js`. A new pose for a man
in a machine goes into `INSIDE`; one on the ground does not. Faces have a shape (`HEAD`) and nothing drawn on it. Arms are round about shoulder and elbow, so that a sleeve stays one piece in any pose.
In a squad no two look alike: `looksOf` in `squads.js` gives each man, from his number and his squad's, his height, build, skin, open collar, rolled sleeves and whether he has a pack. Machines' crews
do not have this yet. How a man walks and runs is `stride` in `squads.js`: the foot that bears him is put on the ground and the leg worked out from it, so nothing slides at any speed; crews who flee use it too. A stride's length is `strideAt` in `replay.js`. After a change of the body, run `check.py` for all and look at `showroom/serve.py --only portraits`, `lineup`, `squad-` and `crew`.

**Teams**, `viewer/battle/teams.js` (`mortar`, `heavy_mortar`, `tripod_gun`, `heavy_tripod_gun`): three drawn men each, with a weapon they carry, set up and fire. The top of the file has what `update` takes: how far set up, the aim, the stride,
the seconds since the last and until the next round, the rounds fired (they move the belt), the state of each man and the ground; all from the arguments, so a replay may run backwards. `look.py --steps up`, `fire`, `march`, `lost` or `slope` shows the
steps, and `--at` takes `--up`, `--since`, `--until`, `--walk` and `--how`. `check.py` does not sweep them for touches: `tests/battle_vehicle_check.mjs` holds that nothing leaps while setting up, that hands are on what they hold and that the
gunner's boots stay clear of the tripod.

## 5. Reading the check

- **test**: `tests/battle_vehicle_check.mjs`. Sizes in `SIZES`, wheels on the ground, heads, floors under boots.
- **Size, men, guns, plates**: as drawn, in the form the table in `battle-factions.md` needs. "SIZES says otherwise" from 3 cm on: correct `SIZES`; `width` and `height` first.
- **Triangles**: aim for 25,000. Most have 13,000 to 33,000; the loaded troop carrier, with eleven men, has 41,000 and is the ceiling. A battle may show a dozen.
- **Touches**: an edge of one solid through a face of another, at rest, while steering and while the guns swing. New ones are told by the two functions that drew them, where, and in which pose.
  - *Harmless*: a man on his seat, boots a little in the floor, hands on a wheel, a mount's foot in its housing, a turret's ring in the deck. Accept with `--record`.
  - *A fault*: anything that moves and meets something outside it; a load through a wall; a head through a roof. Mend it.
  - *Loose*: a part that nothing holds within 1.5 cm. Those accepted are gaps nobody sees, or seats and dashboards hidden by the body. A new one is a fault.
  - It cannot see a solid wholly inside another, or a hole, nor two fixed parts of the body that run into each other, such as a pipe through a box. The close-ups show those.
  - A touch is known by the names of the functions that drew it. Split or rename one and old touches come back as new, also in its relatives: if place and size are the same, `--record` them.
- **Clear angles**: how far down the gun can point before its line meets its own vehicle, in each direction. Compare with `down` in `SIZES`: change the drawing, or tell the gap in your report.
- **Against HEAD**: the vehicles that are drawn differently from the last commit. Only those you meant may be there; otherwise a shared part changed a relative.

Before a commit: `check.py` for all, the tests with `-k battle`, and the whole suite once at the end. The same commit brings the vehicle's row and what is said of
it in `battle-factions.md` up to date, and section 7 below.

## 6. What to report

Commits; where the pictures are (nine views, close-ups, beside its relatives, on the grass); size and triangles; what was taken from the owner's pictures and
where you left them; what is weak in it. Say what is weak even if nobody would notice: the owner looks at proportions first and asks.

## 7. What is weak in the present models

- **Teams:** while setting up, a man and a piece can still brush through one another for a moment (the third man and the boxes and plate he sets down, the mortar gunner and the tube as it comes off his shoulder), and a hand can be up to 8 cm off the
  heavy tube then; nothing keeps the men out of each other as the weapon turns or when one takes another's place, and the fallen may lie across a box or each other. A piece a fallen man carried goes to its place by itself if the team sets up later.
- **Assault gun, 2nd faction:** its lamp cannot be seen from the left.
- **Tank destroyer, 2nd:** the rivets on its shield are faint.
- **Tank destroyer, 1st:** from the side there is a gap between the wedge round its gun and its front plate, which the gun needs to turn and rise.
- **Tankette, 1st, open:** its gun just clears the hood at its lowest, 8 degrees down.
- **Infantry tank, 1st:** its wheels are small and half hidden, so from the side it reads as one slab; the openings for the mud are shallow, as deep as the plate is thick.
- **Utility car, 1st, with the gun:** has no windscreen, so its face looks bare.
- **Scout car and armoured car, 1st:** the wings' outer faces are plain sheets; under them, from low down, one sees through below the car, as under any car.
- **Heavy truck, 2nd:** the raised shutters hide the crew from above; 31,000 to 32,000 triangles.
- **Truck, 2nd:** now looks the most modern of its faction.
- **Guns that cannot point as low as `SIZES` says:** second faction: light car 4 of 5 ahead,
  gun carrier 2 of 3 at 15 degrees left, light tank 5 of 8 straight behind; the heavy tank's small turret meets its own track side at 37 degrees right.
- **Parts that hang in the air by more than 4 cm**, hard to see: dashboards and steering columns of the second faction's light car, armoured car, truck and gun tractor.

## 8. Field works, planes and boats

Drawn for [battle-fields-plan.md](battle-fields-plan.md), section 5. Field works, planes and anti-aircraft guns are in the game, and boats too (`battle --field coast`). `look.py` takes them by the names in their lists;
`check.py` knows only `SIZES`, so `tests/battle_fields_check.mjs` holds their sizes, that they move as they should and come back to what they were.

**Field works**, `viewer/battle/fortifications.js`, listed in `WORKS`: `sandbag_wall`, `trench`, `bunker`, `barbed_wire`, `hedgehog`, `tooth`; in the showroom, `--only works`.
The top of the file has every option.

- Each is made with the ground, anything with `height(x, y)`, and lies on it. What is long runs along x with its front on +y; a bunker looks along +x.
- `show(...)` gives a work its state, from what it is told alone, so a replay may run backwards. A trench has no states.
- `spots` are the places men stand at: x, y, the ground under their boots, the way they face.
- **A trench is a real hole.** The land would cover it, so once the field is built, one line opens it:
  `field.land.geometry = openGround(field.land.geometry, works.flatMap((w) => w.mouths))`. Only the land drawn changes, not the heights the game reckons with.
- Shapes and paint are shared by all works: take a work's `root` out of the scene, but never dispose of its geometry or material.
- Weak: a wall has 15,000 triangles near by, a fifth of that from 45 m on;
  the barbed wire is thin at 60 m, as wire is.

**Planes**, `viewer/battle/planes.js`, listed in `PLANES`: `fighter`, `attack_plane` (with `bombs` or `rockets`), `scout_plane`, drawn again on 2026-12-27 with the same length, span and shape from above.
Fifteen more are drawn but not in the game: six of the first faction in `planes1.js`, nine of the second in `planes2.js` ([battle-factions.md](battle-factions.md)).
`hangar.js` lists all eighteen in `HANGAR`; tools and tests load it, a battle loads `planes.js` alone. In the showroom `--only planes` gives three sheets: `planes`, `planes-first`, `planes-second`.
`new Plane3D(kind, color, { id, version })`, then `update(pose, state)`; the top of the file has every value of both.

- Nose along +x, left wing +y, metres. The origin is on the body's middle line at the wing, not on the ground; `PLANES[kind].up` is its height when the plane stands
  (the fighter lies on its belly, since its wheels are always in).
- `prop` is the propeller's angle, `spin` above 0.5 shows it as a disc. `aileron` 1 rolls to the right, `elevator` 1 lifts the nose, `rudder` 1 turns the nose left.
  `ramp` 1 lets the ramp of the first faction's transport down to the ground; `ramp` in its entry in `PLANES1` is how many degrees that is.
- `stores` is how many bombs or rockets are left, or a list of yes and no; `storeMesh(kind)` is one of them falling.
  The second faction's transport carries its cask as a store: `stores: 0` is the plane without it, `storeMesh('cask')` the cask alone. Loads that only `planes2.js` has are in its `LOADS2`. `holes`, `tips`, `bent` and `burn` show damage.
- `at(name)` gives a named point in the world: `engine`, `tank left`, `tank right`, `tail`, `tip left`, `tip right`. Smoke and fire start there.
- In a battle `viewer/battle/aircraft.js` moves them after the files and adds each kind's own shadow, the falling bombs and what the pointer finds.
- `skin.js` holds what planes and boats share: a skin over rings, glass over a cockpit, holes, and surfaces on hinges.
- `planes.js` exports what planes share: `wings` (`round` for round tips, `ribs` under the cloth), `tail`, `body` (lines, openings, a pale `belly`, and bands that lie on its skin), `propeller`, `cowled`, `barrel`, `hang`.
  A new kind is an entry in `PLANES1` or `PLANES2`, a function that draws it in `BODIES1` or `BODIES2`, and nothing else; to bring one into the game, move both to `planes.js` and give it an entry in `battle.json`.
- Proportions, measured on all eighteen on 2026-12-27: a propeller clears the ground by 0.2 m or more when the plane stands level (tested) and its own plane by 0.15 m; the main wheels of a plane with a tail wheel stand 10 degrees
  or more ahead of a quarter of the wing's chord, seen from the wheel's foot, or it tips on its nose; tail plane 12 to 25 % of the wing, fin 7 to 20 %; a head has 0.1 m or more to the glass; no cockpit floor shows through the skin.
- Room for the crew, measured on 2026-12-28: a seated man is 0.70 m across the elbows and reaches 0.45 m ahead of his seat, so a cockpit is 0.8 m or more wide inside for one and 1.5 m for two, seats side by side
  are 0.76 m or more apart, and the instruments 0.48 m or more ahead of the seat. Elbows, hands, the gap between two pilots and boots inside the skin are tested. A pilot sees at least 3 degrees down over the nose
  (the light fighter and the fighter have the least), a door is 0.72 m or more wide, and a cabin where men stand 1.8 m high.
- `rear` and `rearUp` turn and raise all guns of a plane that look back, together; those in a bow stay as they are. The second faction's turrets are in `turrets2.js`: `lantern`, `dome`, `booth`, `ball`, `openTub`.
  A seat with `in: name` puts its man in the turret of that name, his place counted from its middle, and he turns with it; `above` draws only what of him is higher than that, since the floor of a turret hides the rest and a man has 2,200 triangles.
  In a `ball` he tips with the gun as well; the test wants 0.07 m or more from him to its glass.
  The test raises the guns of every turret with a name from -0.15 to 1.1 radians and lets no barrel through its walls, glass or roof, nor through the plane; an aerial counts too, so it starts behind the turret.
- `props` in an entry places several propellers, or none: `[]` is a glider. A kind without a list in `HITS` gets its holes spread over its wings and body by itself.
- Sides are told apart by colour, factions by shape: the first faction's wings are cut off square with a band before the tip, the second's are round with the whole tip in the side's colour.
- Weak: the strategic bomber has 29,900 triangles, just under what the tests allow, and the flying boat 26,600, both over the aim; an airship that has crashed keeps its shape, burnt;
  nobody sits in the airship's cabin; the holds of the two transports have no men or car in them; the torpedo has no track in the water.

**The anti-aircraft gun**, `viewer/battle/flak.js`, is in `SIZES` as `flak` and `flak_truck`, so `check.py` knows it. The turret pose turns the mount with its three men,
the gun pose raises the gun, `barrel.position.x` is its recoil. On the truck the cab is in the way below 5 degrees up, 25 degrees to each side of ahead.
In a battle `viewer/battle/skyguns.js` shows the two, with their losses and their fire; it has their sizes a second time, so that a battle need not load the whole list of `vehicles.js`,
and a test holds the two equal. What both use of the drawn vehicles (`Drawn3D`, wheels, crew) is in `viewer/battle/drawn.js`.
Weak: the truck has 34,000 triangles, over the aim of 25,000.

**Boats**, `viewer/battle/boats.js`, listed in `BOATS`: `armoured_gunboat` (`two turrets`, or `one turret` and the anti-aircraft gun), `torpedo_boat`, `landing_craft`;
in the showroom, `--only boats`; `look.py` puts them in a pond, or on dry land with `--still`. `new Boat3D(kind, color, { id, version, turrets })`, then `update(pose, state)`.

- Bow along +x, left +y, metres. The origin is amidships on the water line, so `pos` z is the level of the water and the keel is at `-draught`.
- The gunboat takes the game's own turrets and guns: `turrets: [{ turret, gun, armour }]` from a machine's spec. Without that it has the medium turret with the short 75 mm gun.
- `turrets` in the pose are `{ turn, rise, back }`, `turn` counted from the bow. `size.mounts[i]` has `x`, `z`, `face` (where it points at rest) and `arc` (how far it turns from there,
  either way): the rules need the same arcs, or a gun shoots through its own bridge.
- `list` leans to the right, `trim` dips the bow, `low` sinks it; `stores` is how many torpedoes are left (`torpedoMesh()` is one by itself), `ramp` 1 lowers the ramp, `wind` turns the flag.
- `at(name)`: `bow`, `stern`, `bridge`, `engine`, `magazine`, `exhaust left`, `exhaust right`, `screw left`, `screw right`, `store 1`, `muzzle 1` and so on.
- `hold` and `places` of the landing craft say what fits. The versions `squad` and `car` are for pictures: in a battle its passengers are drawn by themselves.
- In a battle `viewer/battle/fleet.js` shows them after the files, with their torpedoes, tracks, holes and end, and gives `water.js` what it needs of them. The gunboat's arcs in `battle.json` are the ones of `size.mounts`, and a test holds the two equal.
- Weak: a hull is shut, so no water is seen in it as it sinks; the men in the landing craft are gunners without weapons.

**The sea**, `viewer/battle/water.js`: `new Sea(scene, arena, ground)` where `arena.sea.level` says how high the water stands, then `sea.update(t, camera)` for every picture, after the boats.
The head of the module has every option. `look.py OUT_DIR armoured_gunboat torpedo_boat landing_craft:squad --coast` makes a coast out of a battlefield, puts boats on it and says what it costs;
in the showroom, `--only sea`.

- `sea.boats` and `sea.torpedoes` are lists of `{ at: (time) => [x, y, heading] or null, size, model, sunk }`: bow wave, wash, tracks and wrecks are worked out from where `at` says a boat was, so time can run back.
  `sea.splash({ t, pos, what, calibre })` is for whatever falls into the water.
- `sea.sway(boat, t)` rocks a boat and heels it in a turn; add it to the boat's own `list`, `trim` and height. `sea.sinking(boat, t)` takes it to the bed.
- `field.js` paints the beach if the arena has a sea: sand within some 35 m of the water and 1 to 2 m above it, wet at the edge. Without a sea the land is painted as before; a check compares it.
- The surface is see-through where it is shallow and is drawn before everything else that is; what is drawn on the ground under water (scars, ruts) would show on top of it, so leave those out there.
- Cost on a GTX 1070 at 1800 x 1000: 0.3 to 1.5 ms a picture, and 0.2 ms to work out seven boats.
- Weak: boats are not mirrored in the water, waves do not break on a hull, and wakes that cross are laid over each other.
