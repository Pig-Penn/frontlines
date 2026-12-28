# Battle mode: a coast and boats

Section 15 of `docs/battle-contracts.md`. The purpose is in `docs/battle-fields-plan.md`, section 4; every number is in the table `sea` of
`frontlines/data/battle.json`. The rules are in `frontlines/battle/coast.py` (the battlefield), `water.py` (depth, wading, splashes), `sea.py` (how boats
float, fill and sink, torpedoes), `helm.py` (what their crews do) and `admirals.py` (scripted commanders on a coast).
A battle on land, or a catalog without the table, plays as before there was any of it.

## 15.1 The switch

`battle --field coast`; `runner.create_battle(..., field="land")`. `land` is the default. `run.json` has `settings.field: "coast"` only on a coast.
`parts.battle_json(planes, sea)` is the raw catalog: without the sea it has no table `sea`; with it that table's `hulls` and `sizes` are put among the others,
a side may have `max_designs` designs (5), and the anti-aircraft mount and its gun (`air.turrets`, `air.guns`) are there even without planes, for boats.
AI commanders are offered gunboats and torpedo boats, but no landing craft: `parts.without_landings(catalog)` is what they build from (11.2). `parts.without_sea(catalog)` is the same with no boat at all: the parts for the land.

## 15.2 The battlefield

`coast.generate_coast(seed)` draws from its own stream, `battle:coast`. `Arena.sea` is `{"level": z, "side": "south" | "north"}`; `arena.json` has it only on a coast.
**There is water wherever the ground lies below `level`**, and nowhere else is any said: depth is `level - height(x, y)`. The level never moves.

- The sea lies along the whole of one long side, low y (`south`) or high y (`north`), by the seed; about 200 m of it, five metres deep. The water's edge winds a little.
- A beach of about 30 m rises from it; behind that the ground is as on land: the same swells, hill, ridges, woods, houses, names and checks. No wood or house stands within 1 m of the water's level.
- An islet about 5 m high lies off the middle of the field. It hides the boats of one side from the other's until one comes round it, by the channel between it and the beach.
- Places gain two of the kind `beach`, one in each half, one of the kind `sea` (in that channel) and one of the kind `islet`.
- Both start zones reach the water. Field works lie as on land, never in water, and each half may have sandbags with wire before them on its beach.

## 15.3 Water and those on land

- **Wading.** Machines go into at most `wade` metres of water, men into `men_wade`. The route finder has no way through deeper water, and pays `wet` times as much for shallow water. Driving is held back like in
  a wood, the more the deeper (`drag`), men slow down to `men_pace`. What is pushed or slides into deeper water is pushed back towards the land. An order to a place in the water leads to the nearest ground one can stand on.
- **Shells and bombs** end where they meet the water: an `impact` with `what: "water"`. They do no harm but to a boat nearby (15.6).
- Planes keep their height over the water, and one that comes down there is lost there.
- Water hides nobody and stops no view.

## 15.4 Boats, and buying them

A boat is a machine: it stands in `machines`, has an id of the one series, a spec with hull, turret, gun, armour and crew, is known, seen, shot at, hit and lost by the rules there are.
The five designs of a coast, one more than on land, leave room for a boat. What a boat has besides is its hull's table `boat` and its entry in `state.boats`. A boat takes one of the eight places.

| Design | |
|---|---|
| `{"name", "hull": "armoured_gunboat", "turret", "gun", "aft": {"turret", "gun"}, "armour": {"hull", "turret"}}` | `turret` is any turret with a ring but the anti-aircraft mount, `aft` a second one or the anti-aircraft mount, or left out; both take the same turret armour. The plates of its hull are at most `max_plate` thick |
| `{"name", "hull": "torpedo_boat"}` | nothing to choose: two torpedoes and the anti-aircraft gun |
| `{"name", "hull": "landing_craft"}` | nothing to choose: no gun, and room for one squad or one light car (15.11) |

The engine belongs to the hull. `Spec.aft` is `{"turret", "gun", "armour", "ammo"}` or null, and is in `forces.json` only for boats that have one. `turret.arc` and `turret_x` are those of
the place where a turret stands, so that no gun shoots through its own bridge; the second one's angles count from its own rest, which is astern.
In the force `at` is taken to the nearest water of its own zone that is deep enough.

## 15.5 Floating

A boat lies on the level, `draught` deep; there are no waves. Each tick, along its length: thrust up to `accel`, drag that balances it at `top`; across it a strong drag. The rudder turns it the more the faster it
goes (`circle` metres across at full rudder); its two screws turn it slowly where it lies (`twist`). A boat with little water under it runs aground: the bottom brakes it and pushes it back to deeper water, `aground` once.
Boats meet each other, wrecks and machines by the rules of section 5; a ram opens a hole.

## 15.6 Holes, pumps and sinking

- **Boxes**: `hull`, `bridge` (with the helmsman, and the armour of the hull's sides), `turret`, `barrel`, and `aft`, `aft_barrel` of the second gun. Parts: `engine`, `rudder`, `pump`, `fuel`, `ammo` and those of the turrets; the second one's
  parts and crew are called `aft_ring`, `aft_gunner` and so on in events.
- A shell through the hull leaves a **hole**, the bigger the wider the shell; high explosive tears a bigger one. A bomb or shell that bursts in the water beside a boat (`near` times its blast) may spring a small leak.
- Each second a hole lets in water by its size and how deep it lies; those above the water take in a little. The **pump** throws out so much a second (half when damaged), and the crew closes one hole after another, in `plug_s` seconds each.
- Water makes it lie deeper, slower, and lean to the side and end where it came in. With `floods` tonnes in it **sinks**: `status` `destroyed`, reason `sunk`. It goes down to the bottom within some seconds and stays there.
- Fire, magazine and crew are as in section 6. Abandoned boats drift, nobody pumps, and one that has burned for `burns_s` seconds takes in water (`burnt` tonnes a second), so it soon sinks.
- The crew gives a boat up when nobody is left, or neither the engine nor any gun works, or the fire is not out after `fire.bail_s`.

## 15.7 Torpedoes

They run straight at `speed` through water at least `depth` deep, for `range` metres, a danger to every boat but the one that fired, for the first 10 m to nobody. They pass machines and men. One that meets a boat tears a hole of `hole` and harms what is beside it;
one that meets the shallows or has run out is gone. A torpedo is seen: skippers turn away from one that comes at them. Through one side's eyes the viewer draws its own, and those of boats it saw fire.

`state.torpedoes`: `[{"id", "by", "pos", "way", "run"}]`, only if there are any.

## 15.8 Orders and crews

Boats take the orders of machines. They go only where there is water; a place on land means the nearest water to it, and the islet that on the side the boat comes from.
Where one of its side already lies or will be first, a boat stops beside it; landing craft sent to one beach land side by side. On its last stretch to the beach a craft goes on if the new order is for less than 40 m to the side.

- **move**: there, by the shortest deep way, and stay. **retreat**: to the water of their own zone. **cover**: as `move`, or `retreat` without `to`. **scout**: as `move`, and fire back only. **hold**: stay.
- **attack a target**: a boat with guns goes to the nearest water with a free line to it at `near` to `far` metres and lies so that both turrets bear; it steams up and down there while it is fired at. **Attack a place**: the same for that place.
- **Crews on land** think a boat `ashore` (0.3) times as worth shooting at as a machine that is as dangerous and as easy to hit: they fire at one when nothing near them matters more.
- **Torpedo boats** go for the boat they are sent at, or for any known when they attack a place, or that is within `hopes` metres when they attack something else, and only if they may fire: at full speed to within `fires` metres of where it will be, one torpedo, and away; then again with the other. Without torpedoes or boats to fire at they do what gunboats do.
- Each turret has its own gunner. The first follows the order's target if it can, the second whatever it can reach. The anti-aircraft gun takes planes first.
- Gunners do not wait for the boat to lie still, as long as it goes slower than `steady` metres a second.

## 15.9 The end of a battle

Boats hold no hill and stop no clock. A side whose machines on land and squads are all out has lost, whatever floats. Otherwise boats count with their price. Only what can drive on land keeps a battle from being called off as stranded.

**Scripted commanders** (`admirals.CoastCommander`): each of the five leaves one machine at home for a boat; the table `BOATS` says which. `ambusher`, `steady` and `combined` bring a gunboat (that of `combined` has the anti-aircraft gun astern, unless planes
are allowed and that gun is ashore), `hunter` and `raider` a torpedo boat, or where planes are allowed a plane and no boat. Planes go for an enemy boat in sight before anything on land.

## 15.10 Files

- **State**, only if there are boats: `state.boats`, a list of `Boat`: `id`, `yaw`, `water` (tonnes), `side`, `trim` (where it lies, tonnes times metres; left and ahead are positive), `holes` `[[x, y, z, size], ...]` in the boat's frame, `closing` (seconds of work on the first hole),
  only of a boat with a hold `cargo` (who is aboard, whole: a `Squad` or a `Machine`; or null), `ramp` (0 shut to 1 down) and `out` (metres they have gone), `torpedoes`, `aft` (the second gun, a `Machine` of which only what a turret needs has a meaning), `sunk` (seconds since it went under, or null), `aground`.
- **Frames**: a boat has its 9 numbers in `frames` like every machine: `z` is where its water line is (so it sinks as `z` falls), its attitude has list and trim. `boats` in a round's file, only if there are any:
  `{"t0", "dt", "ids", "poses"}`, 5 numbers each: the second turret's angle and its gun's (of a landing craft its ramp, and 0), rudder (-1 to 1, left positive), screws (-1 to 1), water in it as a share of `floods`.
- **Events**: `shot` and `hit` as always; a shot of the second gun has `"aft": true`. New: `{"type": "sea", "t", "unit", "what", ...}`, which older viewers and briefings leave out. `what`: `hole` (`pos`, `at` in the boat's frame, `size`, `by`), `closed` (`at`),
  `aground`, `torpedo` (`shell`, `pos`, `vel`, `left`), `sinks` (`pos`), `struck` (a torpedo's end on a boat: `shell`, `by`, `pos`), `spent` (its end elsewhere: `shell`, `pos`), `ashore` (`cargo`: whom the boat has put ashore, or who has swum from it; `pos`).
- **`forces.json`**: a unit that starts aboard has `aboard`, the id of its boat. It has its places in the frames of machines or men all the time.

## 15.11 Landing craft and landings

A **landing craft** carries one squad, or one car with wheels of at most `carries` kg that fits its hold (8 by 2.7 m). In the force, a unit with `"at": "aboard"` starts in the first landing craft that still has room; if there is none,
or it does not fit, it starts on land and that is said. The numbers are in the table `sea.landing`.

- **Aboard**, a unit is in `Boat.cargo` and in neither `World.machines` nor `World.squads`: nobody sees it, shoots at it or counts it on the hill, and it does nothing. Its side knows it, may give it orders (it follows them once ashore), and it counts
  for its side's strength. As long as a boat that can go has somebody aboard, a battle is not stranded.
- **`land`** is an order for a boat with somebody aboard, with `to`, a place or a point: it goes to `off` metres off the beach before that place, never the islet's, straight on until its bow is on the ground, lets the ramp down in `ramp_s` seconds, those aboard walk
  `ashore` metres straight on at `walks` m/s, and from then on are units like all others (`ashore`). Then it shuts the ramp, backs off and goes home. If it is not on the beach after `again_s` seconds it backs off and tries once more. While the ramp is down nothing else is done, whatever the order or the water in the boat; an order that comes then holds afterwards. An `attack` or `move` lands nobody.
- **Fire**: it has only thin plates. A shell through its hull, from the hold forward, wounds each man aboard with the odds `ap` or `he`, or stops the engine of a car with the odds `car`. Crews on land do not think less of it than of a machine, as they do of other boats (15.8). While those aboard walk down the ramp only
  hits on the boat harm them; that is a simplification, of a few seconds.
- **Lost with men aboard**: each swims to where he can stand; the odds that he drowns are the distance over `swims` metres. A car goes down with it, unless the bow is on the beach: then it gets out there. Men on the islet stay there: nobody walks through the sea.
- **`marine`** is a scripted commander of a coast alone (`--a scripted:marine`): two medium tanks that wait under cover for 90 s, unless an enemy machine is near or the enemy holds the hill, a gunboat, and two landing craft that sail at once and bring rifles and rockets ashore level with the hill, or a little before it if an enemy is known there. A craft that has an enemy boat within 300 m lands at once, where it is.
- **The other five meet a landing** (`admirals._meets`): once their side has seen a landing craft, the nearest squad without rockets waits under cover 90 m from the water, where a craft is heading if that is near the hill, and goes for the enemy squads that come ashore around it.
  It is back with the others after 150 s, when nobody was seen there for 120 s. A squad that is needed to stop the enemy's clock on the hill does not go. `raider`, who has only rockets, sends nobody.
