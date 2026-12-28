# Battle mode: planes and anti-aircraft guns

Section 14 of `docs/battle-contracts.md`. The purpose is in `docs/battle-fields-plan.md`, section 3; every number is in the table `air` of
`frontlines/data/battle.json`. The rules are in `frontlines/battle/flight.py` (how a plane flies), `pilots.py` (what its pilot does), `air.py`
(state, sight, damage, small arms) and `flak.py` (anti-aircraft guns). A battle without planes, or a catalog without the table, plays as before there were any.

## 14.1 The switch, and buying

- `battle --planes`; `runner.create_battle(..., planes=False)`. Off by default. `parts.battle_json(planes)` is the raw catalog of a battle: without planes it has no
  table `air`; with them the `hulls`, `turrets`, `guns` and `sizes` of that table are put among the others. This is what `parts.json` holds, so a battle knows by itself.
- **Planes** are bought like squads: a design `{"name", "hull": "fighter" | "attack_plane" | "scout_plane", "stores": "bombs" | "rockets"}`. `stores` only for the attack
  plane (bombs if left out). Fixed price. Each takes one of the eight places. `at` in the force says how far north it comes in (its `y`); `"start"` is level with the hill.
- **Anti-aircraft guns** are machines of parts: the hulls `flak_gun` (fixed) and `flak_truck` (drives, on tyres) take only the turret `flak_mount`, and that only the gun `37aa`,
  which goes nowhere else (`"in"` of a gun: the turrets that take it). A turret with `"shield": true` has a plate in front and none at its sides and back, on any hull.
  `blind` of a hull: below this many degrees up, so far to each side of straight ahead, the gun cannot fire (the truck's cab).
- Scripted commanders (`commanders.AIR`): `hunter` brings an attack plane with bombs and a scout plane, `raider` a fighter, `ambusher` and `combined` an anti-aircraft gun, each for something that stays at home; `steady` brings none.
- AI commanders are offered all of it, in the same battles (sections 11.2 and 11.3).

## 14.2 Files

- **`forces.json`**: `plane_specs` (`{name, design, kind_id, kind, stores, cost}`) and `planes` (`{"id", "design", "x", "y", "heading"}`), only if there are any. The ids are of the
  one series of a side: machines, squads and planes.
- **State**: `state.planes`, only if there are any, a list of `Plane`: `id, side, spec, pos, vel, bank` (radians, right wing down is positive), `status` (`fighting`, `destroyed`),
  `on` (whether it is over the field), `back` (when it comes in next, null if it does not), `parts` (`engine`, `tank`, `pilot`, `wing_l`, `wing_r`, `control`, `gunner`: ok, damaged, out),
  `stores`, `rounds`, `fire`, `order`, `mind`, `hit_by`, `fired_at`. And `state.sky`, by side, what it knows of the enemy's planes: as `known`, with `kind`.
  Enemy planes are never in `known`.
- **Frames**: `planes` in a round's file, only if there are any: `{"t0", "dt", "ids", "poses"}` as `frames`, 8 numbers a plane: `x, y, z, qw, qx, qy, qz, on`.
  `on` is 0 while it is away. A wreck stays where it fell, with `on` 1 if that is on the field.
- **Events**: all of planes themselves are `{"type": "air", "t", "unit", "what", ...}`, which older viewers leave out. A side is told of its own planes' `goes`, `part`, `fire` and `drop`, and of a `hit` by one of its units on a plane it knows. `what`:
  `comes`, `goes` (with `why`: `empty`, `time`, `damaged`, `order`), `part` (`part`, `state`, `by`), `fire` (`state`: started, out), `hit` (`by`, `shell`, `pos`, `box`),
  `drop` (a bomb or rocket: `shell`, `arm`, `pos`, `vel`, `left`), `down` (it falls: `by`), `crash` (`pos`),
  `tracer` (small arms at a plane, or a rear gunner: `at`, `pos`, `to`; `unit` fires).
  An anti-aircraft shell that bursts by itself is an `impact` with `what` `gone`, as any shell that ends in the air or beyond the field.
  Cannon of planes make `shot` events as guns do, with `"arm"`. What a plane does to others makes the events there are, `by` its id. A lost plane has a `status` event, when it is doomed.

## 14.3 Flight

A plane is a point that flies where its nose points: position, velocity, bank. Every tick: lift across the way it flies, up to `g` times gravity and never more than
`(speed / stall)²`; engine and drag along it (`push`, balanced by drag at `top`; drag grows with lift); gravity. The pilot gives a direction to fly in. The plane rolls, at most `roll` a second, until its lift points
there, and pulls. So it banks into turns, loses height in steep ones, sinks when it is too slow, and needs room to pull out. It never flies upside down.

**Pulling out**: ten times a second the pilot reckons the height that levelling out takes now, over the highest ground, wood or house of the next seconds; as soon as that is all he has left he pulls
up, whatever he is doing. A plane that meets the ground, a house or the trees crashes.

## 14.4 Visits

A plane comes in from beyond its own edge, `first_s` after the start, and leaves the same way when its bombs or rockets and rounds are gone, after `stays_s`, when it is damaged, or on the order `hold`. Beyond
`gone` metres off the field it is away, and returns `turns_s` later with everything, unless it was damaged: then it stays at home for good, alive.

## 14.5 Orders

`strike` (`target`, a known enemy, or `to`), `patrol` (`to`), `hold` (stay away, or go home). Only planes take `strike` and `patrol`, and planes take nothing else; `fire` and `speed` are ignored. A new plane patrols the hill.
A side with no planes is not offered the two orders, and refusals do not name them; only the rules text of AI commanders, the same for both sides, explains them.

- **strike a target**: passes at it until it is out of the fight, or was not seen for `lost_s`; then as at a place, where it was last.
- **strike a place**: whatever enemy he sees within `about` of it, the most rewarding first; with nobody there, a field work at that very place; else he looks on.
- **patrol**: circles. A fighter goes for enemy planes the side sees within `guard` of the place, then as the attack plane for enemies on the ground within `about`. A scout only circles, wide.
- A pilot attacks only what somebody of his side sees at that moment, and drops nothing closer than `mercy` metres to his own side. A scout has nothing to attack with, and `strike` is refused for it.

## 14.6 A pass

He flies at the target at his `height`; when it lies `dive` degrees below him he dives at it. He fires cannon and rockets between `opens` and `closes` metres, and drops a bomb when it would fall on the target.
He is wrong each time by a random distance (`miss` metres, of each weapon), and does not know how the target will turn. Then he pulls out, flies on until he is `out` metres away, and turns back.

Bombs, rockets and cannon shells are shells like any other (`arms` in the table, looked up by `munition`): they fly, strike plates, burst among men and on field works by the rules there are.

## 14.7 Sight

- **From above**: a plane sees what is on the ground by the rules of section 7.3, with `keen` of its kind and its pilot's eyes. A wood hides only along the part of the line that is lower than its trees. Works hide as they do from the ground.
- **Planes are seen** from `seen` metres by whoever has a clear line, on the ground or in the air, and are known to the whole side for as long, and `forget_s` longer. What a fighter chases and
  nobody sees, he follows to where it should be, and does not fire. Who hit a plane is told its commander only if his side knows that enemy.
- The viewer is simpler: planes over the field are shown in every view, as one hears them come. In the enemy's view it tells neither their load nor their damage, nor why one was lost.

## 14.8 Fire at planes

- **Anti-aircraft guns** take a plane that they see within `reach` before anything on the ground. They lead it, wrong by a new random share every `afresh_s`, and fire high explosive that bursts on
  touch, or by itself after `fuse_s`. With no plane about they fight like other guns.
- **Small arms**: once a second every squad that is not pinned, and every open turret with a machine gun, may fire at a plane within `reach` metres that it sees, if it has nothing else to shoot at. It seldom hits.
- **Planes** hit each other with cannon; the attack plane's gunner fires back at who is behind it.

## 14.9 Damage

A shell that meets the body, a wing or the tail harms a part there: worse the bigger it is (`hits`). Armour underneath (`armour`, mm) keeps bullets from engine, pilot and tank.

| Part | Damaged | Out |
|---|---|---|
| `engine` | half its push, smoke | no push: it glides down |
| `tank` | leaks; may catch fire | burns |
| `pilot` | aims worse | it falls |
| `wing_l`, `wing_r` | bears less | it falls, spinning |
| `control` | rolls slowly | it falls |
| `gunner` | | nobody fires back |

Any damage sends it home. A fire goes out by chance or burns through in `burns_s`. Where a plane crashes it bursts like a shell (`arms.crash`): on whatever machine is below, among men, on works. The wreck burns, is in nobody's way and hides nobody.

## 14.10 The end of a battle

Planes hold no hill, stop no clock and do not keep a battle going. A side whose machines and squads are all out has lost, whatever flies. Otherwise planes count with their price when a battle is decided by strength,
as long as they may still do something: over the field or on their way back to it, and not on `hold`. Shots at planes do not count as fighting for the clock of a stalemate.
