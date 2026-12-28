# Battle mode contracts: mortar and machine gun teams

Section 17 of [battle-contracts.md](battle-contracts.md), in a file of its own. Purpose, stages and tests are in
[battle-teams-plan.md](battle-teams-plan.md). Written 2026-12-28, **before the code**: whoever builds it corrects this file in the same
commit where something turns out otherwise. Numbers here are first guesses; they live in `frontlines/data/battle.json`.

A **team** is a squad (section 12) of three men with one weapon that has to be put up before it fires. What is not said here is as for squads:
seeing, nerves, wounds, cover, field works, the hill, orders.

## 17.1 The four

| `weapon` | What | Cost | Its job |
|---|---|---|---|
| `mortar` | 60 mm mortar | 40 | keeps up with the squads, up in seconds; short reach, small bombs, nothing against a bunker |
| `heavy_mortar` | 81 mm mortar | 65 | the answer to trenches, bunkers and guns, from far behind; slow, helpless near by |
| `light_mg` | air-cooled machine gun | 35 | goes along with an attack; has to pause when hot |
| `heavy_mg` | water-cooled machine gun | 50 | holds a piece of ground and never has to stop; slow |

- **Switch**: `battle --teams`; `runner.create_battle(..., teams=False)`; `settings.teams` is `true` in `run.json` if on, else absent. Off, the four are
  taken out of the battle's catalog, so that no old battle, briefing or fixed battle changes. The plan says when it becomes the default.
- They are entries of `squads.weapons` with `name`, `cost`, `men` (`["GUN", "rifle", "rifle"]`, with GUN the key above) and `"crewed": GUN`. The rules of the weapon are
  `small_arms[GUN]`. An entry with `crewed` is a team; the code asks for that, never for the names.
- A design is `{"name": ..., "hull": "squad", "weapon": "heavy_mortar"}`. A team takes one of the eight places. It starts carried.
- `squads.fewest` does not hold for a team: it gives up when no man is up.

## 17.2 Moving and putting up

- The team moves as one: its leader walks as a squad's leader does, and the others have fixed places beside and behind him (`march`), or round the weapon
  (`posts`). `x` is ahead, `y` left, metres. The drawing has the same places and a test holds them equal within 0.3 m. Where a place is inside something solid the man stands as near as he can.
- `pace` is its share of a squad's speeds. A team never runs with `"runs": false`.
- `up_s` and `down_s` are the seconds to put up and to pack, with three men. With two it takes 1.5 times as long, with one 2.5 times; pinned, twice as long on top.
  Once begun a change is finished, unless the order changes. A weapon that is not all the way up does not fire, one that is not packed does not move.
- It puts up where it stops, if it may fire at all (`fire` is not `hold`) and has arrived, or if it is on an `attack` and has a target from there.
- The weapon points at `heading` and covers `arc` degrees to either side. For anything else the team shifts it, which takes `shift_s`, not pack and put up.
- **Losses.** The gunner's place is filled first, then the loader's, after `squads.team.takes_s`, with a `takes` event. Two men work at full pace, one takes `squads.team.alone`
  times as long for each round (mortars) or fires half the time (machine guns). A weapon with nobody left stays where it is; nobody else takes it up.
- A team that falls back packs first. One that is pinned stays with its weapon, lying.
- In a trench a machine gun may stand on the front step, and in a bunker at the slit, where it covers the slit's arc and no more. A mortar goes into a trench or behind sandbags, never into a bunker
  or a wood, nor within 3 m of a house: there it cannot fire.

## 17.3 Mortars (mortars.py)

`small_arms.mortar` and `small_arms.heavy_mortar`, first values:

| | `mortar` | `heavy_mortar` |
|---|---|---|
| `calibre`, `shell` (kg) | 60, 1.4 | 81, 3.4 |
| `velocity`, `elevation` | 62, [45, 80] | 85, [45, 80] |
| reach that follows, metres | about 135 to 390 | about 250 to 730 |
| `reload`, `carries` | 4 s, 30 | 6 s, 24 |
| `he` | pen 10, blast 4.5 | pen 22, blast 8 |
| `spread`: range, side | 0.03, 0.012 | 0.025, 0.01 |
| `up_s`, `down_s`, `pace`, `runs` | 6, 4, 0.9, true | 14, 9, 0.6, false |
| `arc`, `shift_s` | 8, 2 | 8, 4 |

- **The bomb is a `Shell`** in the physics of section 5, with `ammo` and `gun` the weapon's key, so `munition` finds its table. It always takes the high arc, flies
  9 to 17 seconds, passes over hills, houses, woods and sandbags, and strikes from above: whether it comes down in a trench (13.3) is worked out, not rolled. It bursts as HE does. On a bunker only what goes beyond
  `works.bunker.safe` counts, so the light one does nothing to it. On a machine the roof decides, by the rules there are.
- **It fires at what others see.** This is the one exception to "nobody shoots at what only others see" (12.4). A target is an enemy squad, team, fixed gun or open machine in `world.known` of its side that somebody of its
  side sees, or saw in the last `keep_s` (8) seconds. Closed machines only if the order names them, and only while they stand.
- **Finding the range.** The first bomb at a target errs by `first` (0.10) of the distance in range and `first_side` (0.04) to the side, one draw for the target, with half of
  that if the team sees it itself. Each bomb whose fall somebody of its side sees halves the error (`corrects`), once it has landed: those still in the air were laid before. If the target
  has moved more than 15 m, it begins anew with half of the first error. `spread` comes on top for each bomb and never shrinks.
- `call_s` (6) seconds pass between a target that only others see and the first bomb.
- **Choosing.** What the order names, else the best of: men in a trench or behind sandbags, guns, squads that are pinned or lie, all others. Whoever moves faster than 1 m/s is worth a quarter: the bomb comes too late.
  The old target counts one and a half times.
- **Own men.** No bomb goes at a point with men or open machines of its own side within `care` (1.5) times the reach of its splinters, now or where they are walking in the time of flight. The rest is bad luck, and hits as any shell does.
- **Too near** for its steepest shot it cannot fire. It then uses its two rifles, and, if its order lets it move, falls back.
- **Seen.** Firing counts `shows` (0.4) of what rifle fire does. A hill before it hides it altogether.

## 17.4 Machine guns (in smallarms.py)

`small_arms.light_mg` and `small_arms.heavy_mg`, first values; those of a squad's light machine gun and of a tank's beside them:

| | `mg` in a squad | `turret_mg` | `light_mg` | `heavy_mg` |
|---|---|---|---|---|
| `good`, `reach` | 200, 350 | 200, 400 | 250, 450 | 300, 550 |
| `weight` | 4 | 10 | 9 | 12 |
| `hot_s`, `cool_s` | - | - | 12, 8 | - |
| `up_s`, `down_s`, `pace`, `runs` | - | - | 5, 3, 0.85, true | 12, 8, 0.6, false |
| `arc`, `shift_s` | - | - | 20, 2 | 20, 4 |

- It fires in `volley` as the men of a squad do, once a second, as one gun of its `weight`, with what that already does to men, open crews and nerves. The two others fire their rifles only while the weapon is not up.
- **Heat.** After `hot_s` seconds of fire it is silent for `cool_s`; pauses in between cool it at the same rate. A weapon without `hot_s` does not get hot.
- **The beaten ground.** Men of other enemy squads within `beside` (6) metres of the line to its target, from 20 m before the target to 20 m behind it, get `share` (0.4) of its fright, and no harm.
- **Choosing** as a squad (12.5), but whoever is on his feet in the open comes first, and only what lies within `arc` unless there is nothing there.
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

## 17.6 Files

Only in battles with a team:

- `state.squads[...]` has `team`, for teams only (the key is absent for others, so old files stay as they are): `{"up": 0.0 to 1.0, "to": 0 | 1, "x", "y", "heading", "rounds", "hot"}`. `x`, `y`, `heading`: where
  the weapon stands and points.
- The frames of `men` have the three men as they have any. In a round's `men`, `teams` has for every team and frame `[up, heading, laid]`, with `laid` the way the weapon points, radians to the left of its heading, all
  rounded to 0.01. So a replay needs no rule of the game.
- **Events**: a bomb is `shot`, `impact` and `hit` as a rocket's (12.8), with `man` 1 and `flight`, the seconds until it lands if nothing is in the way. The machine guns' `burst` has `with` `"mg"`. New:
  `{"type": "team", "t", "unit", "state": "up" | "packed" | "hot" | "cool" | "abandoned", "pos"}`.
- `known[...]["weapon"]` is the key of the weapon, `men` how many are up.

## 17.7 Interfaces

```python
# crewed.py: what the four share
def is_team(world, squad) -> bool: ...
def think(world, rng) -> list[dict]: ...           # 10 times a second, right after foot.think: put up, pack, shift, change places
def ready(world, squad) -> bool: ...               # up, manned, not shifting
def frame(world, squad) -> list[float]: ...        # [up, heading, laid]

# mortars.py
def think(world, rng) -> list[dict]: ...           # after rockets.think: choose, lay, fire
def lay(world, gun: dict, start, to) -> tuple[float, float] | None: ...    # elevation and seconds of flight on the high arc, None if out of reach
```

Randomness: mortars draw from `battle:mortars`, machine guns from `battle:fire` like all small arms. Neither stream is made or drawn from without a team on the field.

## 17.8 The viewer

- A new module, `viewer/battle/crews.js`, puts a `Team3D` (`teams.js`) for every team into the battle; `Squads3D` leaves those men out. Pinned men lie; what `Team3D` does not have for that is added there.
- `up`, heading and lay come from `teams`, `since`, `until` and `rounds` from the events, the men from `men`. The same time always gives the same picture, also backwards.
- A bomb is drawn on its way: a small dark body with a thin trail, so that the eye can follow it over the hill. Flash and smoke at `at('muzzle')`. A burst as HE of that size.
- A team has a card as squads have, with `carried`, `putting up`, `ready`, `hot`, and the rounds a mortar has left. The camera (`director.js`) prefers a bomb's impact to its shot.
- `teams.js` loads in a battle only if there is a team in it.
