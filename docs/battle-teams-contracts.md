# Battle mode contracts: mortar and machine gun teams

Section 17 of [battle-contracts.md](battle-contracts.md), in a file of its own. Purpose, stages and tests are in
[battle-teams-plan.md](battle-teams-plan.md). Written 2026-12-28 before the code and corrected with it (stage 1). The numbers live in
`frontlines/data/battle.json`, all of them in its section `teams`: `weapons`, `small_arms`, and `crewed`, what the four share.

A **team** is a squad (section 12) of three men with one weapon that has to be put up before it fires. What is not said here is as for squads:
seeing, nerves, wounds, cover, field works, the hill, orders.

## 17.1 The four

| `weapon` | What | Cost | Its job |
|---|---|---|---|
| `mortar` | 60 mm mortar | 40 | keeps up with the squads, up in seconds; short reach, small bombs, nothing against a bunker |
| `heavy_mortar` | 81 mm mortar | 65 | the answer to trenches, bunkers and guns, from far behind; slow, helpless near by |
| `light_mg` | air-cooled machine gun | 35 | goes along with an attack; has to pause when hot |
| `heavy_mg` | water-cooled machine gun | 50 | holds a piece of ground and never has to stop; slow |

- **Switch**: `battle --teams`; `runner.create_battle(..., teams=False)`; `settings.teams` is `true` in `run.json` if on, else absent. On, `parts.battle_json`
  puts `teams.weapons` into `squads.weapons`, `teams.small_arms` into `small_arms` and `teams.crewed` into `squads.crewed`; off, it drops the section, so that no old battle, briefing or fixed battle
  changes. The plan says when it becomes the default.
- They are entries of `squads.weapons` with `name`, `cost`, `men` (`["GUN", "rifle", "rifle"]`, with GUN the key above) and `"crewed": GUN`. The rules of the weapon are
  `small_arms[GUN]`. An entry with `crewed` is a team; the code asks for that, never for the names.
- A design is `{"name": ..., "hull": "squad", "weapon": "heavy_mortar"}`. A team takes one of the eight places. It starts carried. It does not go in a landing craft.
- `squads.fewest` does not hold for a team: it gives up when no man is up.

## 17.2 Moving and putting up

- The team moves as one body, `team.x`, `y` and `heading`, and that is also where the weapon stands. Each man has a fixed place about it: on the march his own (`march`), at the weapon the next free one
  (`posts`: gunner, loader, third). `x` is ahead, `y` left, metres. The drawing has the same places and a test holds them equal within 0.3 m. Where a place is inside something solid the man stands as near as he can.
- `pace` is its share of a squad's speeds. A team never runs with `"runs": false`.
- `up_s` and `down_s` are the seconds to put up and to pack, with three men. With two it takes 1.5 times as long, with one 2.5 times; pinned, twice as long on top.
  Once begun a change is finished, unless the order changes. A weapon that is not all the way up does not fire, one that is not packed does not move.
- It puts up where it stops, if it may fire at all (`fire` is not `hold`): where its order sent it, or on an `attack` where it reaches the target. Two teams of a side keep `apart` (12) metres.
  One that is up and is sent, or told to hold, within 10 m of where it stands does not pack for that, nor for a better place near by; if its new place is further off or in a work, it packs, moves and puts up again.
- A machine gun on its way (`move` or `attack`) that itself sees infantry or guns within `meets` (100) metres, and could hit them from there, puts up and goes on when there have been none for `line_s` (12)
  seconds; for as long again it does not stop anew. The same order once more leaves it at that. Others fight on their feet; it could not.
- The weapon points at `heading` and covers `arc` degrees to either side. For anything else the team shifts it, which takes `shift_s`, not pack and put up.
- **Losses.** The gunner's place is filled first, then the loader's, after `squads.team.takes_s`, with a `takes` event. Two men work at full pace, one takes `squads.team.alone`
  times as long for each round (mortars) or fires half the time (machine guns). A weapon with nobody left stays where it is; nobody else takes it up.
- A team that falls back packs first. One that is pinned stays with its weapon, lying.
- In a trench a machine gun stands on the edge, its men on the step, and it can be brought round to 60 degrees either way besides its `arc`; in a bunker it stands at the slit and covers the slit's arc and no more. It does not
  go behind sandbags, nor within `clear` (5) metres of them: it does not see over them. A mortar goes into a trench or behind sandbags, never into a bunker or a wood, nor within `house` (3) metres of a house: there it cannot
  fire. A team sent to a work that is no use to it puts up near by, and a mortar
  sent into a wood, however large, beside it.

## 17.3 Mortars (mortars.py)

`small_arms.mortar` and `small_arms.heavy_mortar`, after the two rounds of the plan's section 4 and the one change of its section 5 (the heavy one's `reload` and `carries`):

| | `mortar` | `heavy_mortar` |
|---|---|---|
| `calibre`, `shell` (kg) | 60, 1.4 | 81, 3.4 |
| `velocity`, `elevation` | 62, [45, 80] | 85, [45, 80] |
| reach that follows, metres | about 135 to 390 | about 250 to 730 |
| `reload`, `carries` | 4 s, 30 | 3.5 s, 30 |
| `he` | pen 10, blast 4.5 | pen 30, blast 8 |
| `spread`, `side`: of the distance | 0.03, 0.012 | 0.01, 0.006 |
| `drag`, `fuse_s` | 0, 30 | 0, 30 |
| `up_s`, `down_s`, `pace`, `runs` | 6, 4, 0.9, true | 14, 9, 0.6, false |
| `arc`, `shift_s` | 8, 2 | 8, 4 |

- **The bomb is a `Shell`** in the physics of section 5, with `ammo` `"he"` and `gun` the weapon's key: `munition` looks in `small_arms` for a gun that is not in `guns`. So it is HE to every rule there is. (With `ammo` the
  weapon's key, `charged` would take it for a rocket.) The tables have no `pen` of their own, by which a rocket launcher is known. `fuse_s` takes the place of the 6 seconds other shells live, and without
  `drag` the high arc has an exact solution, `lay`. It flies 9 to 17 seconds, passes over hills, houses, woods and sandbags, and strikes from above: whether it comes down in a trench (13.3) is worked out, not rolled. On a
  bunker's roof only what goes beyond `works.bunker.safe` counts, so the light one does nothing to it, and does not fire at men in one: ordered to, it takes others. (For this `works.ray` leaves a bunker out only for
  a shell that starts below its roof, from its slit; before, steep ones fell through.) On a machine the roof decides, by the rules there are. It is not fired if a house stands in its way up.
- **It fires at what others see.** This is the one exception to "nobody shoots at what only others see" (12.4). A target is an enemy squad, team, fixed gun or open machine in `world.known` of its side that somebody of its
  side sees, or saw in the last `keep_s` (8) seconds. Closed machines only if the order names them, and only while they stand.
- **Finding the range.** The first bomb at a target errs by `first` (0.10) of the distance in range and `first_side` (0.04) to the side, one draw for the target, with half of
  that if the team sees it itself. Each bomb whose fall somebody of its side sees halves the error (`corrects`), once it has landed: those still in the air were laid before. A target that walks is not fired at, but the range found
  is kept for `keep_s` in case he stops. If he has moved more than 15 m (`moved`), it begins anew with half of the first error. `spread` comes on top for each bomb and never shrinks.
- `call_s` (6) seconds pass between a target that only others see and the first bomb.
- **Choosing.** What the order names, else the best of: men in a trench or behind sandbags, guns, squads that are pinned or lie, all others (`worth`). Whoever moves faster than `slow` (1) m/s is worth `late` (0) of that, so nobody fires at him unless ordered to: the bomb comes too late, and one that falls near
  pins walkers down, who are then hit. The old target counts one and a half times (`old`). At a trench they aim at the parts that are held, in turn.
- **Own men.** No bomb goes at a point with men or open machines of its own side within `care` (1.5) times the reach of its splinters, now or where they are walking in the time of flight. The rest is bad luck, and hits as any shell does.
- **Too near** for its steepest shot it cannot fire. The men then use their rifles, and, unless the order is `hold`, fall back.
- **Seen.** Firing counts `shows` (0.4) of what rifle fire does. A hill before it hides it altogether.

## 17.4 Machine guns (in smallarms.py)

`small_arms.light_mg` and `small_arms.heavy_mg`, after the two rounds of the plan's section 4; those of a squad's light machine gun and of a tank's beside them:

| | `mg` in a squad | `turret_mg` | `light_mg` | `heavy_mg` |
|---|---|---|---|---|
| `good`, `reach` | 200, 350 | 200, 400 | 250, 450 | 300, 550 |
| `weight` | 4 | 10 | 12 | 17 |
| `hot_s`, `cool_s` | - | - | 12, 8 | - |
| `up_s`, `down_s`, `pace`, `runs` | - | - | 5, 3, 0.85, true | 12, 8, 0.6, false |
| `arc`, `shift_s` | - | - | 20, 2 | 20, 4 |

- It fires in `volley` as the men of a squad do, once a second, as one gun of its `weight`, with what that already does to men, open crews and nerves. The two others fire their rifles only while the weapon is not up.
- **Heat.** After `hot_s` seconds of fire it is silent for `cool_s`; pauses in between cool it at the same rate, also while it is carried. A weapon without `hot_s` does not get hot.
- **The beaten ground.** Men of other enemy squads within `beside` (6) metres of the line to its target, from 20 m before the target to 20 m behind it, get `share` (0.4) of its fright, and no harm.
- **It fires at what its side sees now**, if it has a clear line itself. A squad is only made out from 125 to 175 metres (12.4), so without this its reach would be a number on paper.
- **Choosing**: what the order names, then what lies within `arc`, then men on their feet in the open, then as a squad (12.5). For a target outside its arc it is brought round first.
- Its rounds do nothing to closed machines. Against open ones and gun crews it is like other small arms.

## 17.5 Orders

The six, as for squads (12.6), and:

| Order | A mortar | A machine gun |
|---|---|---|
| `attack` | goes to where the target is within its reach, out of the enemy's sight if there is such a place, puts up and fires until it is beaten or gone | goes to where it sees the target from `good` metres or nearer, with cover, puts up and fires |
| `hold`, and after `move` | puts up out of sight near by, `face` gives the heading; fires at what its side sees | puts up where it sees most of the ground towards `face`, or the hill if none is given |
| `cover`, `retreat` | as a squad, packed | as a squad, packed |
| `scout` | is refused, as an order it cannot carry out | is refused |

A team on the hill stops the clock as a squad does, only if its weapon is up.

### The scripted commanders

`commanders.TEAMS` says whom each brings and who stays at home for it, `crews.py` in `tools/battle/` measures it. Only one kind of team each, as a force has four designs. Where that would be a design too many, or where planes or boats are on
offer and it is not paid for by a squad alone (`hunter`, `steady`, `combined`), a commander comes without. `raider` brings none, and nobody brings a `heavy_mg`: both were worse than what they replaced; the orders for a heavy machine gun, on the hill and staying there, are in the code for whoever tries again.

| Commander | Brings | Instead of | Orders (`_teams`) |
|---|---|---|---|
| `hunter` | a `light_mg` | nothing, 40 points were left over | on the hill, in a trench or bunker of it if it knows of works; after 90 s it goes after men within 260 m of the hill whom it does not reach |
| `ambusher` | two `heavy_mortar` | its three rifle squads | stand 330 m behind the hill, and move only when, after 90 s, everybody they know of is too far or too near for them; after a `retreat` they come back |
| `steady` | a `heavy_mortar` | its AT rifles, and 5 mm on the fronts of its Troopers | the same |
| `combined` | a `mortar` | armour on its tanks' fronts, 7 mm on the hull and 10 on the turret | the same, 200 m behind the hill |

To let a team stay, its last `move` is given once more, unchanged: a new one could make it pack. A machine gun on its way to the hill is not sent elsewhere on it, unless an enemy is within 40 m of that place. One that is up stays while it has fired in the last 30 s or knows of men within `good` metres. Teams are not among the squads that the other orders are for: they do not stop the clock on purpose, guard a beach or go for guns. No squad is sent into a work that a team has, nor the
other way. When nobody is left who could stop a tank, and tanks are known, they retreat. Under a task from an AI commander (16.5) a team is not called to the ground of its company, and holds where it would have been sent home.

## 17.6 Files

Only in battles with a team:

- `state.squads[...]` has `team`, for teams only (the key is absent for others, so old files stay as they are): `{"up": 0.0 to 1.0, "to": 0 | 1, "x", "y", "heading", "rounds", "hot"}`. `x`, `y`, `heading`: where
  the weapon stands and points.
- The frames of `men` have the three men as they have any. A round's `men` has `teams`: `{"ids": [...], "poses": [...]}`, for every frame of `men.poses` one flat list with `x, y, up, heading, laid` of each team, with `laid` the
  way the weapon points, radians to the left of its heading; places rounded to 0.01, the others to 0.001. So a replay needs no rule of the game.
- **Events**: a bomb is `shot`, `impact` and `hit` as a rocket's (12.8), with `man` who holds the weapon, `ammo` the weapon's key and `flight`, the seconds until it lands if nothing is in the way. The machine guns' `burst` has `with` `"mg"`. New:
  `{"type": "team", "t", "unit", "state": "up" | "packed" | "hot" | "cool" | "abandoned", "pos"}`.
- `known[...]["weapon"]` is the key of the weapon, `men` how many are up.

## 17.7 Interfaces

```python
# crewed.py: what the four share
class TeamLeader(foot._Leader): ...                # leads a team in foot.think, where others have a _Leader
def is_team(world, squad) -> bool: ...
def is_mortar(world, squad) -> bool: ...
def think(world) -> list[dict]: ...                # 10 times a second, right after foot.think: put up, pack, shift, change places
def ready(world, squad) -> bool: ...               # up, manned, not shifting
def turn_to(world, squad, bearing) -> None: ...    # have it brought round
def throws(catalog, gun) -> tuple[float, float]: ...       # a mortar's nearest and furthest, on the flat
def poses(teams) -> list[float]: ...               # one frame of men.teams

# mortars.py
def think(world, rng) -> list[dict]: ...           # after rockets.think: choose, lay, fire
def safe(world, gun, uid, entry) -> bool: ...      # whether its bombs can do nothing to him where he is
def lay(world, gun: dict, start, to) -> tuple[float, float] | None: ...    # elevation and seconds of flight on the high arc, None if out of reach
def corrects(world, impact) -> None: ...           # called by crew.splash for every bomb that ends
```

Randomness: mortars draw from `battle:mortars`, machine guns from `battle:fire` like all small arms. Neither stream is made or drawn from without a team on the field.

## 17.8 The viewer

- A new module, `viewer/battle/crews.js`, puts a `Team3D` (`teams.js`) for every team into the battle; `Squads3D` leaves those men out. Pinned men lie; what `Team3D` does not have for that is added there.
- `up`, heading and lay come from `teams`, `since`, `until` and `rounds` from the events, the men from `men`. The same time always gives the same picture, also backwards.
- The three men of a mortar in a trench stand between its walls (`within`), as near to their places as there is room.
- A bomb is drawn on its way: a small dark body with a thin trail, so that the eye can follow it over the hill. Flash and smoke at `at('muzzle')`. A burst as HE of that size.
- A team has a card as squads have, with `carried`, `putting up`, `ready`, `hot`, and the rounds a mortar has left. The camera (`director.js`) prefers a bomb's impact to its shot.
- `crews.js` and `teams.js` load in a battle only if there is a team in it.
- Machine gun teams have a sign of their own (`mg_team` in `viewer/signs.js`); mortars have that of artillery. The card of a mortar counts its bombs, and bursts only if its men fired their rifles.
- To watch: `battle --teams` with scripted commanders. `tools/battle/teams.py show` plays one with all four, led by a rule of thumb of its own.
