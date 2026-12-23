# Battle mode contracts

The source of truth for battle mode: file formats, rules, and the pinned Python
interfaces. The design and the stages are in [battle-plan.md](battle-plan.md).
`docs/contracts.md` describes the war game, which this mode does not touch.
If code and this file disagree, one of them has a bug: fix it in the same
change. Tuning numbers live in `frontlines/data/battle.json`, not here. Infantry has a
section of its own, 12; the others say "machine" and mean that.

## 1. Ground rules

1. Standard library only. Every tuning number is data in `battle.json`.
2. **The same everywhere, to the last bit.** The same seed, builds and orders
   give byte-identical files on Windows and Linux, on Python 3.11 to 3.15.
   Inside `frontlines/battle/`, on floats:
   - no `math.sin`, `cos`, `tan`, `atan2`, `exp`, `log`, `pow`, `hypot`, `dist`
     or `fsum`: use `battle/maths.py`. `math.sqrt`, `floor` and `fabs` are exact
     and allowed;
   - no `**`: write `x * x`;
   - **no built-in `sum()`**: Python 3.12 changed how it rounds. Use a loop;
   - no iteration over a set, and dicts only in insertion or sorted order.
3. Randomness comes only from `model.rng_for(seed, round, stream)`, with a
   stream name starting `battle:`. Use only `random()`, `uniform()`,
   `randrange()` and `shuffle()`; never `gauss()` (it calls `log` and `cos`).
   A generator is made at the start of a round and never outlives it.
4. A commander sees the battle only through its `View` (section 8), and an AI
   commander only through the briefing made from it (section 11). It never
   raises for a model-side problem.
5. All JSON goes through `storage.atomic_write_json`.

## 2. Units and axes

Metres, seconds, kilograms, newtons, watts, radians. Armour and penetration
are in millimetres. Slopes, turret elevation and arc, ricochet angles and those of the `squads` table in
`battle.json` are in degrees and turned into radians once, on load.

- **World:** x east, y north, z up. The arena spans 0 to `size` on x and y.
- **Hull frame:** x forward, y left, z up. The origin is the centre of mass.
  The hull box's centre is `hull_up` metres above it.
- **Attitude** is a unit quaternion `[w, x, y, z]`, hull to world. Spin is in
  the hull frame. No Euler angles are stored.
- **Turret angle** is about hull z, 0 forward, positive to the left, within
  -pi to pi. **Gun elevation** is positive upward.
- A direction on the map ("heading") is the angle from east, positive towards
  north.

Time runs in ticks of 1/60 s. A round is `end.round_s` seconds, 30 unless the
battle is made with another length (`--round-seconds`, 5 to 60). A battle lasts
at most 8 minutes: 16 rounds of 30 s, or as many of another length as cover it.
The run's `settings.round_s` and `settings.max_turns` say which; no reader may
assume 30 or 16.

## 3. Building

### 3.1 What a commander sends

```json
{
  "designs": [
    {"name": "Hunter", "hull": "medium", "engine": "e300", "tracks": "standard",
     "turret": "medium", "gun": "75l",
     "armour": {"hull": {"front": 80, "side": 40, "rear": 30},
                "turret": {"front": 90, "side": 45, "rear": 40}}},
    {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l",
     "armour": {"turret": {"front": 15}}}
  ],
  "force": [
    {"design": "Hunter", "at": "start"},
    {"design": "Hunter", "at": [120, 400]},
    {"design": "Hedge gun", "count": 2, "at": "north wood"}
  ],
  "plan": "One or two sentences for the viewer."
}
```

- 1 to 4 designs; names are 1 to 24 characters and unique in the list,
  ignoring case. 1 to 8 machines whose costs together fit the budget.
- `count`, 1 if left out, stands for that many entries, 30 m apart from north to
  south about `at`.
- `at` is a place id or name, `[x, y]`, or `"start"` (the default). It must
  lie in the side's own zone (section 4). A machine sent outside it goes as near
  as the zone allows, and one sent nowhere that makes sense to the start line;
  either way a rejection says so and the machine is kept.
- A machine that would overlap another, a house, or ground steeper than a
  machine can stand on is moved to the nearest free spot. Machines ids are
  `a1`, `a2`... and `b1`, `b2`... in force order.

### 3.2 Rules of a design

- `mount` is the fixed gun: only the `shield` turret, and only the turret front
  takes armour. An engine, tracks or other plates sent with it are ignored,
  because small models often send them. The other hulls need an
  engine, tracks and a turret other than `shield`.
- **Tracks or wheels.** A hull with `axles` (how far each axle lies ahead of its
  middle, in metres) runs on wheels, one a side on every axle: a car. Any other
  hull runs on tracks. What it runs on is chosen in the field `tracks` for both:
  an entry of the catalog's `tracks` with `tyre: true` fits only cars, the rest
  only tanks. The rejection names what fits.
- No plate of a car, on hull or turret, may be thicker than its hull's `max_plate`.
- `shield` (`ring` 0) is only for the mount. The `open` turret has no roof: it
  fits any hull with a ring for it, and takes front, side and rear armour.
- The turret's `ring` must fit the hull's `max_ring`, the engine's `size` the
  hull's `max_engine`, and the gun's `calibre` the turret's `max_calibre`.
- Armour is a whole number of mm, from the catalog's `armour.min` to
  `armour.max`; a missing face gets `armour.min`. Floors and roofs are
  `armour.roof`, not chosen.
- The total mass may not pass the hull's `max_mass`.
- Every broken rule gives one rejection `{"path", "reason"}`; the reason says
  what would be allowed. A bad design rejects the machines that use it, not the
  rest of the force. Machines past the budget or the count are dropped from the
  end. If nothing valid is left, the side plays the catalog's
  `default_force`, with a rejection saying so.
- A commander's build and orders pass through `json_safe` before they are
  checked. At most 40 rejections are kept for a build or a round's orders, each
  reason at most 400 characters; the last is always kept.

### 3.3 Mass and cost

- Armour mass is area x thickness x 7,850 kg/m3 over the six faces of the
  hull box and the turret box. Sloped faces are longer: area / cos(slope).
- Mass = hull + engine + tracks + turret + gun + armour + ammunition (rounds x
  shell mass x 2).
- Cost = the parts' costs + armour tonnes x `armour.cost_per_tonne`, rounded
  up to a whole number.
- Inertia is that of a solid box of the hull's size with the total mass.

## 4. The arena

`size` is 1,024 m. `heights` is a grid of `n` x `n` points `cell` metres apart
(129 x 129, 8 m), row by row from south to north, each row west to east,
rounded to 0.01. Height between points is bilinear. Outside the arena the edge
height continues, and machines are kept in by a soft wall.

```json
{
  "format": "frontlines-battle-arena", "version": 1, "seed": 42, "name": "Orn Heath",
  "size": 1024.0, "cell": 8.0, "n": 129, "heights": [[0.0]],
  "woods": [{"id": "w1", "name": "North Wood", "x": 300.0, "y": 700.0, "r": 60.0}],
  "trees": [[301.5, 702.1, 7.5]],
  "houses": [{"id": "h1", "name": "Mill", "x": 500.0, "y": 420.0, "w": 12.0, "d": 9.0, "h": 7.0, "heading": 0.4}],
  "hill": {"id": "hill", "name": "Orn Hill", "x": 512.0, "y": 512.0, "r": 60.0},
  "zones": {"a": [0.0, 240.0], "b": [784.0, 1024.0]},
  "places": [{"id": "hill", "name": "Orn Hill", "x": 512.0, "y": 512.0, "kind": "hill"}]
}
```

- `woods` are circles. They hide and slow machines. `trees` (x, y, height) are
  for the viewer only. `houses` are solid boxes that block movement, sight and
  shells; `w` lies along `heading`.
- `zones`: a side may start with x in this range. Side a is west, b east.
- `places` names everything an order can use: the hill, each wood and house,
  and other useful spots (ridges, hollows), 8 to 14 in all, with ids and names
  unique ignoring case.
- The generator rejects a draw unless: no slope is steeper than 0.45, the
  hill is a real rise (6 m or more above the mean), each side has a driveable
  route to it, and the two routes' costs differ by at most 15%.

## 5. Moving (physics.py)

A machine is one rigid body with a gun and turret that only aim.

- **Contacts:** each track has three sprung contact points under the hull
  (front, middle, rear). Each pushes along the ground's normal with spring and
  damper, never pulls. The spring settles at `suspension.sag` of its travel
  under the machine's own weight; past full travel a stiffer stop takes over.
  The hull box's eight corners also collide, so a machine can roll over and
  come to rest on its side or roof.
- **Drive:** the controls are `drive` and `steer`, each -1 to 1, and `brake`,
  0 to 1. Each track's force is limited by engine power / speed, by the hull's
  `top_speed`, and by grip x load on its contacts. Tracks resist sliding
  sideways up to the same grip (one friction circle per contact). Rolling
  resistance is the catalog's, multiplied inside woods (in full from 2 m/s; turning on the spot is not held back).
- **Tracks.** `steer` is positive to the left. `drive` asks for a share of the top speed
  (`reverse` of it backwards) and `steer` for a share of `turn_rate`. Steering
  has first call on grip and power, and a fast turn is limited to what the grip
  allows. Rolling tracks give way sideways like a tyre (`side_slip`), so a
  machine drifts downhill on a side slope and the driver must correct.
- **Wheels.** A car has one contact under each wheel. `steer` is the front
  wheels' lock, positive to the left whichever way it drives: at 1 its outer
  front wheel draws a circle about the hull's `circle` metres across. Both front
  wheels point about the same centre, on the line through the middle of the other
  axles. `drive` asks for a share of `top_speed` (`wheels.reverse` of it
  backwards), and the engine drives every wheel that is left, by its load. With
  `drive` 0 it rolls. A tyre grips across its own direction like a track
  (`wheels.side_slip`), and all it does together stays within grip x load. So a
  car standing still cannot turn, whatever the steering does, and one that
  bends too fast slides. Nothing in the physics keeps it from that: the driver
  must. In a wood the rolling resistance is multiplied by `wheels.wood_drag`.
- With nobody at the controls the brake is at least `dead_brake`.
- A machine at rest is frozen until something moves it. `Machine.mind["still"]`
  is the physics' own note of that; the crew must leave it alone.
- A broken track gives no drive and drags. So does a wheel that is out
  (`broken_drag`), which also holds sideways only `wheels.rim` of the grip and
  does not steer: the car pulls to that side. Braked and parked machines hold on
  any slope their grip allows, without creeping.
- **Collisions** between machines use their oriented hull boxes, with an
  impulse by mass; machines and houses the same, the house immovable. The box
  includes the tracks and, on a `mount`, the shield; a mount never moves. A
  sloped plate gets under a steeper one (`wedge`), so a hard ram can turn a
  machine over. Turrets and barrels do not collide. Closing
  faster than `ram.speed` gives a `ram` event, and `damage.ram` decides harm.
- **Turret and gun** turn towards the wanted angles at the turret's rates
  (`traverse`, `elevate`), a third as fast
  with a damaged ring. A broken ring stops the turning but not the elevation,
  and nothing moves without a gunner (the commander, in a one-man turret). Elevation stays within the turret's limits. The
  `mount` turns the whole gun within its `arc` either side of straight ahead,
  and is fixed to the ground.
- **Recoil** pushes the hull back by the shell's momentum x 1.5, at the gun.
- **Shells** fly from the muzzle with the hull's velocity added, slowed by
  `drag` x speed squared and pulled by gravity. Each tick sweeps the segment
  flown against ground, houses, and every machine's boxes (hull, turret, both
  tracks or each wheel, gun barrel), and the first thing hit counts. A shell cannot hit its
  own machine for 0.1 s. It is gone after 6 s or off the arena.
- Wrecks stay as obstacles, block shells, and still obey physics.

## 6. Hits and damage (damage.py)

### 6.1 Armour

- The plate hit is the face of the box, with its normal tilted back by that
  face's slope. The angle is between the shell's path and the normal.
- Penetration of an AP shell is `pen` x r x sqrt(r), r = speed / muzzle speed,
  times a draw from 0.92 to 1.08.
- Effective thickness = thickness / (c x sqrt(sqrt(c))), c = cosine of the
  angle.
- **Ricochet:** none below 60 degrees, certain above 75, rising evenly
  between; never when the calibre is over three times the thickness. A
  ricocheting shell flies on along the reflected path with 40% of its speed.
- The barrel and tracks are hit outside the armour. Any AP or HE hit on a track
  breaks it with the catalog's chance. A shell that hits a track from the side
  goes on to the hull side behind it, with `track.absorb` mm lost.
- A wheel is hit like a track: AP or HE takes it off with the tyre's `break`
  chance, and a shell from the side goes on to the hull, if that is behind it,
  with `wheels.absorb` mm lost. The `hit` says `wheel`. A wheel that is out is gone:
  shells pass where it was.
- HE does not need to get through. It breaks tracks, wheels and barrels more often,
  gets through only armour thinner than `he.pen`, and hurts everyone within its
  `he.blast` radius who is not behind armour: the crew of a `mount` or of an
  open turret, whose walls stop what is weaker than they are.

### 6.2 Inside

- A shell that gets through goes on along its path inside the box, and throws
  `spall.count` fragments in a cone around it, more when it had penetration to
  spare and more from a bigger gun (in proportion to calibre /
  `spall.calibre`). Every part the shell or a fragment crosses is hit; the
  shell hits hard, a fragment lightly. Fire and explosion are drawn once per
  shell and part, not once per fragment. A turret crew's boxes reach down
  into the hull.
- Parts are the boxes in the catalog's `inside` lists, for the hull and the
  turret: `driver`, `commander`, `gunner`, `loader`, `engine`, `fuel`, `ammo`,
  `ring`, `breech`. The outside parts are `barrel` and `track_l` and `track_r`, or
  for a car `wheel_l1`, `wheel_r1`, `wheel_l2`..., numbered from the front.
- A car cannot move with its engine out, with two wheels out on one side, or with
  both front wheels out. With fewer out it limps: its driver keeps to
  `wheels.limp` of the top speed.
- A machine part is `ok`, `damaged` or `out`; a crew member is `ok`, `hurt` or
  `lost`. A light hit moves one step down with the catalog's chance; a hard hit
  goes straight to the end with its chance, otherwise one step.

| Hit | Effect |
|---|---|
| engine | damaged: half power. out: none. Either may start a fire |
| fuel | may start a fire |
| ammo | may explode: everyone lost, the turret thrown off, `destroyed`. Otherwise may burn |
| ring | damaged: a third of the speed. out: jammed |
| breech or barrel | damaged: twice the spread. out: the gun cannot fire |
| crew hurt | does its job half as fast |
| crew lost | another takes the seat after `crew.swap_s`, the driver's and gunner's first; until then he does neither job; a job nobody has is not done |

- **Fire** burns until the crew puts it out (a chance each second) or it
  reaches the ammunition; it hurts the crew.
- The crew **bails out** (`abandoned`) when the fire has burned `fire.bail_s`,
  when the machine can neither move nor shoot, when it lies past 70 degrees for
  10 s, or when one crew member is left of three or more. A machine lost to a
  fire is credited (`by`) to whoever hit it last.
- A machine is `fighting`, `abandoned` or `destroyed`. Only a fighting one
  acts, sees, holds the hill or counts as strength.

## 7. The crew (crew.py, sight.py)

### 7.1 Orders

```json
{
  "orders": [
    {"units": ["a1", "a2"], "action": "attack", "target": "b3", "fire": "free", "speed": "full"},
    {"units": ["a3"], "action": "move", "to": "north wood", "face": "hill"}
  ],
  "plan": "One or two sentences for the viewer."
}
```

| Action | Needs | What the crew does |
|---|---|---|
| `move` | `to` | drives there, firing on the way as the fire rule allows, then holds |
| `attack` | `target` or `to` | closes on the enemy until it has a shot likely to get through, stops to fire, keeps after it; with `to`, fights its way there |
| `hold` | | stays, turns its front and gun towards the threat |
| `cover` | `to` optional | goes to the nearest spot out of the known enemies' sight, or hull-down towards them, near `to` or itself |
| `retreat` | `to` optional | goes back to its own zone or `to`, front towards the enemy when near |
| `scout` | `to` | finds a spot near `to` that sees it and is hard to see, watches from there, and backs out of sight when it is noticed |

- `to` and `face` are a place id or name, or `[x, y]`. `target` is an enemy
  the side knows of. `fire` is `free` (default), `return` (only when shot at)
  or `hold`, which may also be written `never` (an AI commander is offered only
  that word: a model takes "fire: hold" for a steady aim). `speed` is `full` (default) or `careful` (half speed, steadier
  gun).
- Orders stay in force until replaced. A unit named twice follows the last.
  An invalid order is rejected with `{"path", "reason"}`, and the units in it
  keep their old order. A `mount` can only `hold` or `attack` a target.
  A new machine starts with `hold`. `units` may be one name or `"all"`; at
  most 16 orders count. An accepted order is `{"action", "fire", "speed"}` plus
  `to` and `face` as `[x, y]`, `place` (the name used) and `target`. A bad
  `face` is reported, but the order stands. `plan` is cut at 300 characters.
- **A scout** goes to the best spot within `scout.reach` metres of `to`: one that
  sees `to` and much of what lies around it, better in a wood, from further than
  it would be seen there, and not near a known enemy. `fire` is `return` for it unless the order says otherwise.
  - It halts on the way while an enemy it sees is nearly near enough to see it
    (`scout.margin` times the distance from which it would be seen standing).
  - It thinks itself noticed when it is fired at, or when an enemy it sees is
    within the distance from which it shows. Then, with a `backs_off` event (one
    for hops soon after each other), it goes
    out of sight of the enemies known, in reverse if they are ahead, waits
    there `scout.hide_s`, and looks for a spot again. It knows nothing of what the
    enemy really sees.
  - With no spot left that is far enough from the enemies it stays hidden and
    looks again every `scout.hide_s`.
- An attacker drives at `crew.attack_pace` of its top speed, ready to stop, and
  goes for the flank of an enemy whose front is too thick. When the enemy goes
  out of sight it drives on to where it was heading, then to the last place the
  enemy was seen.
- A crew that is standing (it holds, or has done what it was told) and is hit
  `crew.bear` times within `crew.bear_s` while its gunner has no target does not
  sit it out: with a `falls_back` event it goes to the nearest spot out of sight
  from where the last shell came, or straight away from there, and stands there.
  It stops as soon as its gunner has a target. It knows where the shell came
  from, not who fired it. The order itself does not change.

### 7.2 Driving

Routes come from A* over a 16 m grid, costing distance, slope, woods and
houses, with wrecks and steep ground avoided. The driver steers for a point
ahead on the route and slows for turns and rough ground. A machine that has
wanted to move for 4 s without doing so backs off and plans again; after three
tries it holds until it gets a new order, with a `stuck` event.

**A car** cannot turn on the spot, so its driver works differently:

- Standing, it stays as it is: it does not turn its front to the enemy, and with a
  jammed turret ring it cannot lay its gun by turning. It then counts as unable to shoot (`can_shoot`).
- It turns towards the point ahead within a few metres and then drives straight at
  it, as the route is made of straight lines, and turns the wheels
  from one lock to the other in `wheels.lock_s` seconds. It slows down for what its tyres
  can hold in the bend (`wheels.bend`).
- It brakes for a house that stands on its arc.
- A point behind it, within its turning circle, or behind such a house, it reaches by a turn in
  legs: forward on one lock, back on the other, each leg at most `wheels.leg`
  metres, until it faces the point. After `wheels.legs` legs that counts as a try of
  being stuck.
- It backs up at up to `wheels.reverse` of its top speed where a tank would reverse.
- While it reverses from an enemy it goes on doing so to 1.5 times `crew.near`, so
  that it does not turn round in front of it.
- Its routes are charged more for slopes and woods, and avoid ground a tank would
  take (`wheels.route`).

### 7.3 Seeing

Checked five times a second. A fighting machine sees an enemy when a line from
its commander's eye to the target's hull or turret clears the ground, houses and
other machines' wrecks, and the distance is under the target's visibility:
`sight.base` x size x (moving, just fired, in a wood, observer hurt or
buttoned) factors. A line through a wood is good for `sight.wood_depth` metres
of it. What one machine sees its side knows at once. An enemy not seen for 2 s
becomes a last-known place, with its time. That an enemy is a wreck is known
only once somebody sees it. The commander's eye is `eye` metres above the
turret's floor; from an open turret he sees further (no `sight.buttoned`). Without a commander, sight falls to `sight.no_commander`.

### 7.4 Shooting

The gunner picks the ordered target, else the most dangerous enemy it can see
and hurt. It estimates range with an error (`gunnery.range_error`), leads a
moving target, and solves for drop. Spread starts wide after moving or turning
and narrows to the gun's `spread` over the `aim_s` time. A gunner needs
`react_s` before the first shot at a target, and also errs in the lead
(`lead_error`) and in laying the gun (`lay_error`). Each miss it sees halves its
errors on that target. It loads AP for armour that AP can get through or
HE cannot, HE for a `mount`. It does not fire through a friend, or without a
line of fire. Reloading takes the gun's `reload` with a loader, twice that
without.

## 8. Python interfaces

`frontlines/battle/model.py` holds the shared dataclasses, `maths.py` the
arithmetic. Both are part of this contract; read them first. The rest:

```python
# parts.py
def load_catalog() -> dict: ...                     # battle.json, checked, slopes in radians
def make_spec(catalog, design: dict) -> tuple[Spec | None, list[dict]]: ...   # one design
def check_force(catalog, arena, side: str, raw: object) -> Force: ...  # never raises for bad input

# arena.py
def generate_arena(seed: int) -> Arena: ...
# Arena (model.py) gives height(x, y) and normal(x, y)

# physics.py
def rest_pose(world, spec, x, y, heading) -> tuple[list, list]: ...  # position and quaternion, settled
def step(world, dt) -> list[Impact | Bump]: ...     # one tick: bumps by machine id, then impacts by shell id; a shell that met something is gone
def muzzle(world, machine) -> tuple[list, list]: ... # world position and unit direction of the barrel
def fire(world, machine, ammo: str, direction: list) -> Shell: ...     # makes the shell, applies recoil; the crew counts rounds
def first_hit(world, start, end, ignore=()) -> tuple | None: ...  # (t 0..1, "machine"|"house"|"ground", unit, box, face)
def boxes(world, machine) -> list: ...              # (name, centre, axes, half sizes) of each box
# also ray_boxes, ray_houses(world, start, end), ray_ground(arena, start, end)

# damage.py
def hit(world, impact: Impact, rng) -> list[dict]: ...   # the events, state changed in place
def ram(world, bump: Bump, rng) -> list[dict]: ...
def burn(world, rng) -> list[dict]: ...             # once a second: fires, seat swaps, bailing out
def chance(world, shooter, target, ammo) -> float: ...  # rough odds of getting through, for the gunner

# sight.py
def update(world) -> list[dict]: ...                # 5 times a second; fills world.known
def clear_line(world, a: list, b: list, ignore: tuple = ()) -> bool: ...

# crew.py
def think(world, rng) -> list[dict]: ...            # 10 times a second; sets controls, fires

# orders.py
def check_orders(world, side: str, raw: object) -> tuple[dict, list[dict]]: ...  # unit id -> order, rejections
BUILD_SCHEMA: dict;  ORDERS_SCHEMA: dict            # the general ones
def build_schema(catalog, arena, fitted=False) -> dict: ...       # and those of one battle, with its names
def orders_schema(units, targets, arena, fitted=False, fixed=None, light=None, soft=None) -> dict: ...

# route.py: the A* grid the drivers use (a cache in World.physics)

# sim.py
def new_world(catalog, arena, forces: dict[str, Force], seed: int) -> World: ...
def play_round(world, orders: dict[str, dict]) -> RoundResult: ...   # changes world
def view_of(world, side, last=None) -> View: ...    # what a commander may know; not its gunners' errors
def known_events(events, side, known) -> list[dict]: ...    # the events of a round this side may know of

# commanders.py
class ScriptedCommander:                            # hunter, ambusher, steady, raider, combined
    def build(self, catalog, arena, side) -> dict: ...      # None from an AI commander: no usable answer
    def command(self, view: View) -> dict: ...

# briefing.py
def build_rules(catalog, arena) -> str: ...         # the same for both sides
def build_text(catalog, arena, side, tried=None, said="", missed=None) -> str: ...    # tried: the last attempt, a Force
def orders_rules(catalog, arena) -> str: ...        # the same for both sides, all battle
def orders_text(view: View) -> str: ...
class Prompt:                                       # what a war leader's take_turn is given: static_text(),
    ...                                             # situation_text(), static = {} and the reply's schema

# ai.py
class ModelCommander:                               # build and command as above
    def __init__(self, spec: dict, side: str, deadline_s: float): ...
    kind: str                                       # "claude" | "ollama"
    log: dict | None                                # what the last build or command took (11.4)
    def skip(self, reason: str) -> None: ...        # not asked this time; sets log

# runner.py
def make_commanders(specs: dict[str, dict], deadline_s=None) -> dict: ...
def run_battle(runs_root, run_id, seed, specs: dict[str, dict], on_round=None, rounds=None, round_s=None,
               deadline_s=None, max_cost_usd=None) -> dict: ...  # the manifest
def load_world(run_dir, round_number: int) -> World: ...    # as it stood after that round; 0 is the start
```

`World.unit(id)` and `unit_spec(id)` find a machine or a squad.

`World.to_dict()` holds everything needed to go on: a battle loaded from any
round's `state` and played on gives the same files as one played straight
through. The runner makes sure of it by taking the state back from JSON after
every round and emptying `World.physics` (`World.forget`), but for the route grids, which
follow from the arena and the catalog alone. `play_round` raises `world.round`,
gets only the round's accepted orders (`{"a": {unit: order}, "b": {...}}`; others
stand), and takes the round limit from the catalog's `end.rounds`.

`View.last` is None before the first orders, then what the side may know of the
round just played: `{"round", "orders" (accepted), "rejections", "plan",
"missed", "events"}`. It comes from the round's file, so a battle taken up again
gives the same view. `known_events` keeps:

- `spotted` and `lost_sight` of the side itself, and `hill` and `end`;
- `shot`, `part`, `fire`, `status`, `explode`, `stuck`, `arrived`,
  `falls_back` and `backs_off` of its own machines, and a `ram` one of them was in;
- a `hit` on its own machine, and one by its own machine on an enemy it knows of;
- the `status` of an enemy that is known to be out of the fight, without its reason.

Any `by`, and any other machine in a `ram`, that the side has never seen becomes
None. Shell ids and velocities are left out. `armour`, `effective` and `angle`
of a hit on an enemy are left out too: its thickness is the enemy's secret.

### 8.1 Order within a tick

1. Every 12 ticks: `sight.update`. 2. Every 6 ticks: `crew.think`.
3. `physics.step`. 4. `damage.hit` or `ram` for each result, in order.
5. Every 60 ticks: `damage.burn`, then the hill clock and the end check.
6. Every 6 ticks: a frame.

## 9. Files

`storage.atomic_write_json` gains `compact: bool = False` (no indent, no
spaces); rounds and arenas use it. Other callers write what they did before.

- `run.json`: `"format": "frontlines-battle-run"`, `"version": 1`,
  `"mode": "battle"`, `run_id`, `seed`, `status`, `created`, `latest_turn`
  (the last round), `settings` (`max_turns`, `round_s`, `budget`), `nations`
  (`id` "a" or "b", `name`, `color`, `leader`), `outcome`. These names let the
  war viewer's list show it. `status` is `running`, `finished` or `aborted`
  (with `abort_reason`). The war's `resume` refuses it with one line.
- `arena.json`; `parts.json`, the catalog used, in degrees like `battle.json`,
  with the battle's own round limit; `forces.json`, format
  "frontlines-battle-forces", with under `a` and `b`: `raw` build, `designs`,
  `specs` (as built, in radians), `machines`, `rejections`, `plan`.
- **With an AI commander** the manifest's `settings` also have `deadline_s` and
  `max_cost_usd` (or null), and the manifest `cost_usd`, the total so far. An AI
  side's entry in `forces.json` and in each round's `orders` has one more key,
  `model` (section 11.4). A scripted side's entries never do.
- `rounds/round_NNNN.json`, from 1: `format` "frontlines-battle-round",
  `version`, `round`, `orders` (per side `raw`, `accepted`, `rejections`, `plan`),
  `frames`, `events`, `state`.

**Frames:** `{"t0", "dt": 0.1, "ids": [...], "poses": [[...]]}`: per frame one
flat list, nine numbers a machine: x, y, z (0.01), quaternion (0.0001), turret
and gun (0.001). Round 1 begins with the frame at t = 0. The last round stops
when the battle ends, so it may have fewer frames.

**Events** all have `type`, `t` (seconds from the start of the battle, 0.001)
and a `pos` where there is one:

| Type | Keys |
|---|---|
| `shot` | `unit`, `shell`, `ammo`, `pos`, `vel` |
| `impact` | `shell`, `pos`, `what`: `ground`, `house` or `gone` |
| `hit` | `shell`, `unit`, `by`, `pos`, `box`, `face`, `angle` (degrees), `armour`, `effective`, `pen`, `result`: `through`, `stopped`, `ricochet`, `track`, `wheel`, `barrel`, `blast` |
|  | a `ricochet` also has `next`, the id of the shell that flies on, and its `vel` |
| `part` | `unit`, `part`, `state`, `by` |
| `fire` | `unit`, `state`: `started`, `out` |
| `explode` | `unit`, `pos`, `turret`: launch velocity of the turret |
| `status` | `unit`, `status`, `reason`, `by` |
| `ram` | `units`, `speed`, `pos` |
| `spotted`, `lost_sight` | `side`, `unit`, `pos` |
| `stuck`, `arrived`, `falls_back`, `backs_off` | `unit`, `pos` |
| `hill` | `side` or null, `clock`; only when the holder changes |
| `end` | `outcome` |

A shell that hits a track or a wheel from the side gives two `hit` events: that,
then the hull behind it. `explode` stands for everything inside; no `part`
events follow it. A viewer ignores types it does not know.

### 9.1 The server

`frontlines view` serves battles read-only beside wars (`docs/contracts.md`
6.10):

| Path | Serves |
|---|---|
| `/runs/<run_id>/run.json`, `arena.json`, `parts.json`, `forces.json`, `rounds/round_NNNN.json` | the battle's files |
| `/api/runs` | every run; `mode` is `"war"` for a manifest without one, otherwise the manifest's |
| `/battle/index.html?run=<run_id>` | the 3D viewer, a static page |

The list links a battle to that page, and the war viewer sends `?run=` with a
battle's id there. The page also reads `t` (seconds), `unit`, `speed` and
`autoplay=1` from its address.

### 9.2 The 3D viewer

`viewer/battle/`, plain ES modules, with three.js 0.170.0 in `viewer/vendor/`
(unchanged from the npm package, with its licence) as the only library.

- It depends only on the run files. Everything on screen is worked out from the
  time shown, so scrubbing back and forth always gives the same picture.
  `replay.js` holds that part without a page or a graphics card, and is tested
  with Node.
- Rounds are loaded in order, and `run.json` is read again every 2 seconds
  until its status is `finished`, so a battle can be watched while it is played.
- Between frames, positions follow a smooth curve and attitudes the shorter
  arc. A shell flies from its `shot` (or the `hit` it bounced off) to its
  `impact` or `hit`, slowed by the gun's `drag` and pulled by gravity.
- A machine's condition comes from the events, and is set right by each
  round's `state`.
- **Only for looks**, decided by the viewer and without effect on the battle:
  debris, smoke, dust, ruts, falling trees, where a thrown turret lands (it
  starts with the event's `turret` velocity, and is pushed clear of its own
  hull), and the crew that runs from an abandoned machine.
- Drawn plates lie inside the hit boxes of section 6, since a sloped plate is
  drawn sloped. Hit marks are moved on to the drawn plate. A hit on a field
  gun's turret box is shown on its shield.
- A turret that fires a machine gun has it drawn beside the main gun, and its
  tracers start at that muzzle, not at the event's `pos`, each from where the
  machine is when that shot is fired.
- Guns and open turrets show their crew in poses that follow the seat, the shots
  and the crew's condition. They have the skeleton of the infantry's men
  (`squads.js`) and clothes of their own (`men.js`): overalls and a padded helmet
  in tanks and cars, helmets and shirtsleeves at field guns, with the commander
  dressed a little differently.
- **A lost machine shows what happened to it** (`wrecks.js`), as its state at the
  time shown says. One whose `status` is `destroyed`, or whose turret is off, has
  *blown up*: the ring open and black, plates torn. One that is `abandoned` is
  *burnt out* once its fires have lasted about 30 seconds in all; else *knocked out*
  if a machine part is `out` or the whole crew is lost: dull paint, dark stains round
  the hatches, the gun down on the hull, heeled over about 3 degrees (looks only), flat tyres, a
  field gun with a bent shield and a wheel off; else only *left*: whole, with its
  hatches open. A burnt car comes down on to its rims (up to 0.3 m, looks only).
  A look moves, drops or adds parts of the same meshes. Marks and
  numbers go with the part they are on; only those over a thrown turret's ring go.
- **A new machine is clean, and use shows.** Every machine starts a battle with fresh
  paint. `Replay.use(id, t)` counts from the files, as numbers from 0 to 1, its `dirt`
  (the way driven, from the frames), its `wear` (hits, bullets fired at it, near blasts,
  and a little for its own shots) and the `powder` at its muzzle (its shots). A field gun
  never drives, so it gets no dirt. `Machine3D.update` draws the numbers it is given,
  however they were counted. The shader (`weather.js`) puts dirt on the running gear
  first, then low on the hull and at the tail; wear on edges and hatches; bare metal
  round the first eight marks. The `id` only says where dirt and chips sit. Soot starts at the engine, the hatches and the ring, spreads
  with the seconds it has burned, and stays when a fire is put out.

### 9.3 Fog, and what the commanders said

- The page can show the field as **both** sides together (the default), or as
  side `a` or `b` knows it. The address holds the choice as `view=a` or `view=b`.
- Through one side's eyes an enemy is, at any time shown:
  - `seen`, between a `spotted` of that side and the next `lost_sight`: drawn;
  - `lost`, after that: a marker at the `pos` of the `lost_sight`, with its age;
  - `unknown`, before the first `spotted`: not drawn, not listed as fighting or
    lost, only counted as not seen yet;
  - `wreck`: drawn, from the moment it was put out of the fight while `seen`,
    or else from the end of the first round whose `state.known` has it out.
- Shots, shells, hits, fire and dust of a machine that is not drawn are not
  drawn either. A shell from an unseen gun shows only where it strikes.
- Orders, plans, rejections and missed answers of the other side are hidden in a
  one-sided view until the battle is over at the time shown.
- Each side's panel shows its commander's plan for the round, the orders
  refused with their reasons, and a missed answer with its reason and that the
  old orders stand. At the build: the rejections, and how many corrections.
- **Cars.** The frames do not hold how the wheels are turned: the viewer works it
  out from how the car moves. A battle saved before there were cars has no
  hull with `axles`, and opens as it did.
- `falls_back` and `backs_off` are told in the story and in the machine's order line.

## 10. How a battle ends

Checked once a second, in this order:

1. No fighting machine is left on one side: the other wins (`destroyed`); on
   both: a draw.
2. One side alone has had a fighting machine, not a `mount`, on the hill for 60
   seconds without a break: it wins (`hill`). The clock resets when it leaves
   or an enemy comes on.
3. After the last round: the side whose fighting machines cost more wins (`time`);
   within 5% of the budget it is a draw.
4. Nothing on either side can drive any more and nobody has fired for
   `end.quiet_s`: decided the same way (`stalemate`).

`outcome` is `{"type", "winner", "turn", "t", "left": {"a": cost, "b": cost}}`.

## 11. AI commanders

### 11.1 Who can play

`--a` and `--b` take the war game's specs: `scripted:<style>`,
`ollama:<model>[@<think>]`, `claude:<model id>[@<effort>]`, or `claude-code:<model>[@<effort>]`
(a Claude plan, no API key: `docs/contracts.md` 6.9.3). An AI commander asks
its model through the war game's leaders (`leaders/base.make_leader`), one call
an answer, with a `Prompt` in place of the war briefing; a leader uses the
prompt's `schema` when it has one. `--deadline` is the time for one call (300 s
with a local model, else 120), and `--max-cost` the dollars after which Claude
is asked no more: its machines keep their last orders, and the battle goes on.
The limit is looked at before every call, so it can be passed by one call. The
run's directory is made before the first question, so nobody else can take its id.

### 11.2 The briefing

Two rules texts, one for the build and one for the orders. Each is the same for
both sides and byte-identical through a battle, so a server can reuse it. What
is particular to a side or a round is in the second text.

- **Build rules:** the aim, the parts with what fits each hull and turret *by
  name*, what armour costs, a few worked examples with their cost, weight and
  speed (from `make_spec`), what cars are worth beside tanks as measured in test
  battles, and the battlefield with its places.
- **Build text:** the side, its zone and the places in it; after a failed try
  the last answer, what was wrong with it, each design's cost, and what is unspent.
- **Orders rules:** the aim, the actions, what crews do by themselves, sight,
  how a battle ends, when scouting pays, how to come at an enemy's side, and the
  places.
- With no hull on wheels among the parts, neither text mentions cars. `scout` stays, as
  any machine may be given it.
- **Infantry** is on offer to a model as to any side, if the catalog has `squads`. The build rules then list every kind in
  `squads.weapons` with its price, its men and what its weapon does, all read from the catalog, so that a new kind needs no
  new text; an example force with squads; and how such forces did in test battles. The orders rules say how squads take the
  orders and what pays, as measured. The build text says how far forward squads may start and which places lie there. A catalog without
  `squads` gives the texts and schemas of commit `f575a51` word for word; a test holds their fingerprint.
- **Squads in the orders text** have lines of their own: men left and wounded, shots left against machines, pinned or not, on
  the move or in place, the nearest known enemy and, for a squad that can only hurt men and gun crews, the nearest of those. Known enemy squads
  have their kind and how many men were last seen. With own squads in the fight, a standing enemy machine is told with the way from
  it to the nearest wood or house if that is within 80 m, and that there is no cover if not. When a squad stops the hill's clock the text says so; when the enemy's
  clock runs, it names the own squad that is soonest on the hill.
- **Orders text**, from the `View` alone: time and rounds played and left; the
  hill; own machines with place, condition, ammunition, standing order and
  distance to the nearest enemy; known enemies, in sight or last seen; what
  happened last round (`falls_back` included), the most important first when
  there is too much; the last plan, and orders refused or an answer missed.

### 11.3 Answers

- The reply is held to `build_schema` or `orders_schema`. `plan` comes first in
  them, so that a model that does not think aloud still settles on one before it
  writes orders. A local model or `claude-code` gets the `fitted` build schema, with one form for
  each hull and turret that go together and only the engines and guns that fit, and
  the `fitted` orders schema, with one form for each kind of order: a `move` or `scout`
  must have a `to` and cannot have a `target`, and a fixed gun is only offered `hold` and
  `attack` with a target. A squad's design is a form of its own in both build schemas: `name`, `hull` and `weapon`, nothing else. Squads take every kind of
  order, but one that has only rifles left to fire (`light`) is only offered squads and fixed guns as targets (`soft`): it can do nothing to a
  closed machine. The check lets such an order pass, since some turrets are open.
  `claude` gets the plain ones without the length and number limits, which its API
  refuses. The checks of sections 3 and 7 apply to all.
- **Build:** at most three calls. It is asked again when machines had no usable
  design (a moved start place, a design listed twice or a last machine there was no
  money left for is not worth a call), when the reply
  was broken, or when more than `UNSPENT` of the budget is left and there is room
  for another machine. It is also asked again when squads it asked for were dropped because the list was too dear or too long; it is then told what
  the list came to and counts that would fit. The try that puts the most cost on the field counts, the
  later one if equal; one that lost squads so counts 300 points less. With none, the default force plays.
- **Orders:** one call a round. What was rejected is told in the next briefing, with the
  reason; a bad `face` does not cost the order. The same order again changes
  nothing (`crew.new_order`), so a machine that stopped short is told it needs another.
- No usable answer (`timeout`, `truncated`, `invalid_output`, `refusal`,
  `error: ...`, `cost limit reached`) is a missed answer: the standing orders go
  on. Nothing a model sends, and no error in asking it, stops a battle.

### 11.4 What is saved

`model` in `forces.json` and in a round's `orders`:

```json
{"missed": null, "calls": 2, "latency_s": 41.2, "cost_usd": 0.0,
 "usage": {"input_tokens": 5120, "output_tokens": 810, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
 "attempts": [{"raw": {}, "missed": null, "rejections": []}]}
```

`missed` is a reason, or null. `attempts` is in the build's only, one for each
call in order; `raw` beside `model` is the one that counted (null if none).

## 12. Infantry

Stages 1 and 2 of [battle-infantry-plan.md](battle-infantry-plan.md): rifle squads, rocket
squads (12.11) and AT rifle squads (12.12). A **squad** is ordered like a machine; its men move one by one. Squads live
beside the machines, in `World.squads`, never among them.

### 12.1 Battles without squads do not change

A battle without squads gives the same bytes as commit `c3d6b57` in every file but
`parts.json`. `tools/battle/fixed.py` holds the fingerprints of 108 such battles; four of
them are in the test suite. Five rules keep it so:

1. `Machine`, `Shell`, `Spec`, and the catalog's hulls, engines, tracks, turrets and
   guns get no new field, because they are written to the files. Squads and turret machine
   guns have catalog tables of their own (`squads`, `small_arms`). What a crew has to
   remember about squads goes into `Machine.mind`, and only once there is something.
2. The state, the frames, the events and `forces.json` gain keys only when there is a squad.
3. Infantry draws from its own streams, `battle:foot` and `battle:fire`, and nothing
   about squads draws from the streams of the machines (`battle:crew`, `battle:damage`,
   `battle:burn`) unless a squad is there.
4. The scripted `hunter`, `ambusher`, `steady` and `raider` keep their forces, and their
   orders against an enemy without squads.
5. A catalog without `squads` means no infantry: old battles load and go on, and a design
   with `"hull": "squad"` is refused.

Models are offered squads as any side is: section 11.

### 12.2 Building

```json
{"name": "Grenadiers", "hull": "squad", "weapon": "rifles"}
```

- `weapon` is a key of `squads.weapons`; whatever else is sent is ignored. The entry has
  `name`, `cost` and `men`, a list of what each man carries (`rifle`, `mg` or `rocket`). A weapon whose
  men carry `rocket` needs the table `small_arms.rocket`; a catalog without either is still good.
- In `force` a squad is an entry like any other, with `count` and `at`. It takes part in
  the budget, the 8 units, the 4 designs and the ids: ids follow the force's order, so `a1` may be a
  tank and `a2` a squad.
- It may start up to `squads.ahead` metres in front of its side's zone. `"start"` puts it in a
  line at the front of that. Beyond, it is moved as near as allowed, with a rejection.
  It needs `squads.room` metres clear around it; steep ground up to `squads.move.route.steep` will do.
- In `Force`: `squad_specs` and `squads` (`id`, `design`, `x`, `y`, `heading`). In
  `forces.json` a side has `squad_specs` (each `SquadSpec` as a table, its design included) only
  if it designed a squad and `squads` only if it brings one, both by the design's name as for machines; `designs`, `specs` and `machines` name machines only.

### 12.3 Men and moving (foot.py)

- Men decide and move ten times a second, in `foot.think`, after the machines' crews. They
  have no physics: a man has a place, a velocity and a pose, and stands on the ground.
- Poses: `stand`, `run`, `kneel`, `lie`, `down`. States: `ok`, `hurt` (slower, shoots half), `down`.
  The squad's leader is the first man who is not down.
- Speeds are in `squads.move`: a jog in cover, a run in the open, a crawl when pinned. Men
  keep `apart` metres from each other, go round houses and machines, and stay in the arena.
  They never hold a machine up: they get out of its way, and one who cannot and is driven over is hurt.
- The squad's route comes from `route.py` with a grid of its own (`grid of men`, the rule
  is `squads.move.route`): slopes cost little, open ground more than woods, and ground that known enemies
  look at more still.
- A squad that stops spreads over the best cover near by: in a wood, behind a house, a wreck or a
  crest, seen from the threat. In the open men lie down.
- **Nerves.** `Squad.stress` rises with fire that strikes at or beside it (12.5) and falls by
  itself. At `squads.nerves.pin` the squad is `pinned`: men lie, crawl to cover near by or stay, and
  shoot less. It is free again below `squads.nerves.free`. From full it takes 10 to 20 seconds once the fire
  stops. If it goes on for `squads.nerves.crawl_s`, men without good cover crawl off to where it does not reach,
  if there is such a place near. Fire that only passes over men who lie behind a crest hardly frightens them.
- With fewer than `squads.fewest` men up, or with half its men down while pinned, a squad
  gives up: status `abandoned`. It then does nothing, sees nothing and counts for nothing.

### 12.4 Seeing

- A squad sees as an open turret does, from the eyes of its leader, lower when he lies. To save time squads look, and
  are looked for, every third time (0.6 s), one after the other; between, who saw goes on seeing.
  Between two squads the watcher's turn decides.
- It shows from `sight.base` x `squads.sight.size` metres, with the factors for a wood and
  for having just fired that machines have, and `squads.sight.upright` for a squad that is on
  its feet or moves instead of `moving`. The line has to be clear to a man who is up.
- `world.known` holds enemy squads like machines: `pos` is the middle of the men, and `men`
  how many were up; `weapon` its kind. `by` may name machines and squads.
- `foot.sees(world, squad, uid)` and `crew`'s own `sees` go by `by`, so nobody shoots at what
  only others see.

### 12.5 Fire (smallarms.py)

`smallarms.volley` runs once a second, for squads and then for turret machine guns, each
in id order. Fire is dice, not bullets.

- **Who fires at whom.** A squad has one target at a time in `mind["aim"]`: what its order names, else what it can
  hurt most: crews of fixed guns and open turrets, and squads. A closed machine is never one. A turret machine
  gun fires at the squad its gunner has chosen (`mind["men"]`, below). All choose first, then all fire
  strikes, so neither side shoots first. `aim` is `{"at", "seen"}`: fire goes on for `small_arms.keep_s` at where a target went
  out of sight, if it is still about there. A squad on its way to a target opens at `small_arms.opens` metres at most,
  unless it has been fired at.
- A man fires when he has a free line, is not running, and his order's fire rule allows it. A pinned squad's
  fire is weaker. A light machine gun counts for several rifles.
- **Harm** follows from the range (`small_arms.*.good` and `reach`), the target's pose, its cover (trees, a house,
  a wreck or the ground in between) and its number. A man who is hit is `hurt` or `down`; one who is hurt goes down.
- **A gun's shield** stops everything that comes through its front face: from there the crew can only be made to
  duck. Round the side or from behind they are hit like men who kneel. The walls of an open turret
  protect all but the upper bodies.
- **Ducking.** A crew under small arms fire (`mind["duck"]`, the time until which it lasts) does its work at
  `small_arms.duck.pace` and sees at `small_arms.duck.sight`; the driver is not affected. A `duck` event tells when it begins and ends.
- **Bursts of shells** (`smallarms.blast`, called for every HE shell that bursts): a man within the
  burst's reach (`he.blast` x `small_arms.burst.reach`) is hit by chance, less with distance, less when he lies, and not behind a house, a
  wreck or a crest. Every shell that lands near stresses a squad. The men of the side that fired it are hit
  like others; crews do not fire HE where they know their own men to be near.
- **Turret machine guns.** With `small_arms` in the catalog every turret but the `shield` has one, free, with
  ammunition enough. It fires at squads within its `reach` with a free line, when the turret points there. A
  crew looks for a machine first; only without one worth a shell does it take a squad, with the
  machine gun or HE (`mind["men"]`; all these notes are explained at the top of `crew.py`). A tank keeps
  `small_arms.he.keep` of its HE for other targets. A fixed gun has only HE.

### 12.6 Orders

The six of section 7.1, for squads as follows. `speed: careful` is a walk.

| Order | What a squad does |
|---|---|
| `move`, `retreat` | goes there by the most covered way, then does as in `hold` |
| `attack` | goes through cover to where its rifles work: 60 to 150 m from the target, for a fixed gun outside its arc and past its shield; part of the men shoot while the rest run |
| `hold` | takes the best cover near by, shoots at what comes; `face` says where to look |
| `cover` | goes out of sight of the known enemies |
| `scout` | as a machine: watches from where it sees and is hard to see, does not shoot first, backs off when noticed |

- A squad that is hit, has nobody to shoot at and is not pinned falls back out of sight (`falls_back`), waits
  `squads.away.hide_s` and goes on with its order (a rocket squad that attacks, by another place); at most once every `squads.away.again_s`.
- Sent to a wood by name, it takes the edge that looks towards the threat.
- **Machines and squads.** A machine sent to `attack` a squad stops at machine gun range with a free line
  and does not drive into the wood. If it has stood and fired for `chase.tires_s`
  and they still lie there, a crest is in the way, or it does not see them where they were last known, it goes
  closer, at most three times and to no less than 25 m; only then does it go in among the trees. Scouts treat squads that notice them like other enemies.
- **Scripted commanders.** `combined` brings three tanks, two rifle squads and two rocket squads: the rifles go for the guns, the
  rockets lie in ambush on both sides of the hill and go only for machines that stand near by, and the
  tanks wait close behind the hill until the guns are busy or somebody is on it, or 90 s. The other four send tanks at squads on the hill or
  near their guns, at most half of them while they know of machines, and one to search when an unseen squad
  stops their clock.

### 12.7 The hill, and the end

- A squad with its middle on the hill, not pinned, **stops** the enemy's clock: it stays where it is, and
  runs on when the squad is pinned, gone or beaten. (A machine on the hill sets it back to 0, as
  before.) A squad never runs its own side's clock.
- `strength` and `left` count squads that still fight at their full cost. A side with only squads left
  fights on.
- While a squad fights, the battle is no stand-off.

### 12.8 Files

Only in battles with a squad:

- A round has `men` beside `frames`: `{"t0", "dt": 0.2, "ids": ["a5.1", ...], "poses": [[...]]}`, per frame three numbers a man:
  x, y (0.1 m) and the index of his pose in `POSES` (0 stand, 1 run, 2 kneel, 3 lie, 4 down). Round 1 begins with t = 0.
  One lying who moves crawls. A height is the ground's.
- `state.squads`: a list of every `Squad`, as its dataclass. In `state.known` an enemy squad has `men` and
  `weapon`, the key of its kind in `squads.weapons` (a battle saved in stage 1 has no `weapon`).
- **Events:**

| Type | Keys |
|---|---|
| `burst` | `unit` (who fires), `with`: `rifles` or `mg`, `at` (the unit fired at), `pos`, `to`: from a man who fires (the muzzle) to where it strikes, at most one a second for each unit |
| `man` | `unit`, `man` (1 is the first), `state`: `hurt` or `down`, `by`, `pos` |
| `pinned` | `unit`, `state`: `on` or `off`, `pos` |
| `takes` | `unit`, `man`, `from` (the man who had it, 1 is the first), `gun`, `pos`: an assistant takes over the weapon of his team (12.11) |
| `duck` | `unit` (a machine), `state`: `on` or `off`, `by` (null with `off`), `pos`; no `off` when the machine is out of the fight |

- A rocket is a shell: its `shot` has the squad's id as `unit`, the `man` who fired (1 is the first) and
  `ammo` `"rocket"`; `impact` and `hit` are as for other shells, with the squad in `by`. Whatever flies on after a
  `hit` on a track does so as in 9.
- `status`, `spotted`, `lost_sight`, `arrived`, `stuck`, `falls_back` and `backs_off` may name a squad in `unit`; `by` may
  name one anywhere. `spotted` has a key `squad` when only squads see the enemy: the first of them.
- `hill` has a key `stopped`, the id of a squad, when one stops the clock, and its `clock` is then what stands on
  it; `side` is still whose clock it is. When the clock runs on there is another `hill` event with that `clock` and no `stopped`.
- `known_events`: a side is told of the new events of its own units, `by` as for a hit.

### 12.9 Python interfaces

`SquadSpec`, `Man`, `Squad` and the new fields of `Force`, `World` and `View` are in `model.py`.

```python
# parts.py
def without_squads(catalog) -> dict: ...            # the catalog as a model is given it (12.1)
def make_squad(catalog, design) -> tuple[SquadSpec | None, list[dict]]: ...

# foot.py: deciding and moving
def place(world, sid, side, key, x, y, heading) -> Squad: ...     # the men in two rows, standing free
def new_order(squad, order: dict) -> None: ...
def think(world, rng) -> list[dict]: ...            # 10 times a second, after crew.think
def shown(world, squad) -> float: ...               # from how many metres it is made out
def eye(world, squad) -> list: ...
def points(world, squad) -> list: ...               # what there is to see of it
def poses(world) -> list[float]: ...                # one frame of men
def strain(world, squad, much: float, way, by) -> None: ...    # fire struck beside it: stress, hit_at, hit_from, hit_by
def settle(world, squad, by) -> list[dict]: ...     # whether it gives up, after losses

# smallarms.py: shooting
def volley(world, rng) -> list[dict]: ...           # once a second
def blast(world, impact, rng) -> list[dict]: ...    # an HE shell burst
def ducks(world, machine) -> bool: ...

# rockets.py
def think(world, rng) -> list[dict]: ...            # 10 times a second, after foot.think
def carries(world, squad) -> bool: ...              # whether it has a launcher in use and a rocket for it
def odds(world, at, target: Machine, kind="rocket") -> float: ...  # rough odds that a rocket from there that hits gets through
def spots(world, side) -> list[tuple]: ...          # (id, x, y) of the enemy rocket squads this side has to fear

# model.py
def munition(catalog, shell) -> dict: ...           # the gun's entry, or small_arms.rocket
```

**Order within a tick** (8.1): `foot.think` comes after `crew.think`. `smallarms.blast` comes after `damage.hit` of
the same shell. Every 60 ticks `smallarms.volley` comes before `damage.burn`. Every 12 ticks a frame of men.
`rockets.think` comes after `foot.think`, with the stream `battle:rockets`, and only when a squad's kind has a launcher.
`foot` and `smallarms` are called only while `world.squads` is not empty.

### 12.10 The viewer

Men are drawn from `men`, all of a side in one go: they stand, run, kneel, lie and crawl, and stay
lying when down. A `burst` is a few thin lines from `pos` to `to`. A one-sided view hides squads it does not
see, as machines (9.3), and bursts of units it does not see. A squad has a card in the
side's panel with its men up, pinned or not, and its order.

### 12.11 Rocket squads (rockets.py)

`{"name": "Tank hunters", "hull": "squad", "weapon": "rockets"}`: six men: two launcher teams of two, and two
riflemen. The squad has `small_arms.rocket.carries` rockets between them (`Squad.rockets`).

**The rocket** is a `Shell` with `ammo` `"rocket"` in the physics of section 5; its entry is `small_arms.rocket`, which has
what a gun's entry has (`calibre`, `shell`, `velocity`, `drag`, `pen`, `spread`, `aim_s`, `reload`, `length`, `he`), so that `guns` stays as it is.

- It is slow and drops much, so it is dangerous only near by; it does not kick, and starts from the launcher of a man who kneels.
- It gets through `pen` mm at any range, times the usual draw. Angles count as in 6.1, but it never ricochets: what does
  not get through is `stopped`. It breaks a track or a wheel with the chance of HE, and goes on behind it like AP.
  Inside, it does what an AP shell of its calibre does.
- It bursts where it strikes, with `he.blast` and `he.pen`, on men and on crews in the open. **Its own shield check:** the crew of a
  gun or of an open turret is safe from a burst that lies on the outer side of a plate which is thicker than what is left of
  `he.pen`, also when it burst right on that plate. (HE shells keep the old check, whose rounding lets some
  through; mending that would change old battles.) A rocket that goes *through* the shield hits like any shell.

**Teams.** A weapon in `squads.weapons` may have `teams`: pairs of places in `men` (from 0), the gunner first and then
his assistant, who carries a rifle. Each `Man` has `team`, 1, 2..., or 0 for none. It is the same for every heavy weapon of men (the
`rocket`, and any that come after it).

- The assistant stays beside his gunner, `squads.team.apart` metres off instead of `move.apart`: on the way, in the places the
  squad takes and when it is pinned.
- He loads. With him on his feet or lying within `squads.team.near` metres, and not pinned, a reload takes the weapon's `reload`; a man alone
  takes `squads.team.alone` times as long. While the weapon is being loaded he does not fire his rifle.
- When the gunner is down the assistant takes the weapon over, once he has been beside him for `squads.team.takes_s` seconds and is not
  pinned: the two exchange what is in `Man.gun`, a `takes` event tells it, and he works it alone. An assistant who is down is not replaced. With
  both down the weapon is lost.

**Who fires at what.** A launcher is for machines. A man with one fires when he is not pinned, stands still, has a free
line and sees the target himself with his squad (`by`), and it is within `reach`. The squad has one such target at a time,
`mind["tank"]`: what its order names, else the one a rocket is likeliest to stop; closed machines before guns. The riflemen go on
as in 12.5, but lie down while a gunner has a shot. `fire` rules count as for rifles.

- He aims `aim_s` seconds, then fires; `reload` seconds later he may fire again. A new man errs in range and lead
  (`range_error`, `lead_error`); a miss that the squad sees halves the errors of all its gunners on that target.
- No shot at what stands within the burst of own men, nor over own men who are on their feet.
- **They wait for a good shot.** From cover, unnoticed, they let a tank come to where the odds of hitting and getting through
  are at least `good`, and take a lesser shot (`fair`) only when it is driving away, has found them (they were hit lately, or it is so
  near that it must see them), or has been within reach for `wait_s` seconds.
- A launch is seen from far: for `flash_s` seconds the squad shows `flash` times as far as one that shoots rifles.
- With no rockets left, or no launcher up and none that an assistant can take over, it is a rifle squad with few men.

**Orders** as in 12.6, but `attack` goes for machines of every kind, to within `rocket` range of the side or rear (stalk.py; the numbers are
in `squads.stalk`):

- It takes the way on which known enemies would make out running men for the fewest metres: a metre in sight counts `watched` times, on
  other marches of a rocket squad `passing` times.
- If more than `sneak` metres of it are in sight, it stops in the last cover and runs when it can be across before the turret comes
  round. If it cannot see the tank it assumes that the turret is `guess` degrees off, at the earliest `blind_s` seconds after choosing the place.
- If even a turret turned fully away would not give it time, it takes the best cover towards the tank or the hill, or the last
  point out of sight.
- After `look_s` seconds without a shot it looks again. If the target is not where it was last seen, it searches `further`
  metres on along the way it went, up to `attack.tries` times.
- A squad that waits for a moment to cross grows bolder: once it has waited `look_s`, it accepts `bolder` metres more in sight for every further
  second, `stands` times as many if the target stands, up to `dares` metres more. This begins anew when it sets out for a place to fire from
  or has the target before it, and it outlasts a change of target, but not another kind of order. The same order again does not
  begin its hunt anew.
- Under fire it runs on if it is out of sight again within `through` metres; otherwise it falls back and then tries another place.
- No way of a rocket squad is a very long one round: at most `detour` times the straight distance plus `spare` metres. A place to fire or wait
  that can only be had by a longer way is not to be had, also if its way becomes that long later because somebody new looks at it:
  the squad then chooses again, and with no place left to fire from it waits in the best cover it can reach. On other marches it takes the
  plain way of rifle squads instead. A place within 25 m of where another squad is or is going costs `mates` metres more.
- `hold` and `move` to a wood, a house or the hill take the edge from which the ground where tanks drive is within range.

**What machines do about them** (crew.py, route.py). A squad's kind is known from the moment it is first seen (`known[...]["weapon"]`).

- **Gunners.** Rockets within `small_arms.chase.fear` metres that can be hit come before any machine while they are a threat: seen by the
  crew's side, or a rocket flew at the crew, in the last `small_arms.keep_s` seconds. After that a machine with a shot worth taking goes first; beyond
  `chase.fear`, the old order stands. A gunner who no longer sees a rocket squad goes on firing at where it was for `chase.search_s`, wherever
  it has gone, and takes that up again when there is no such machine. A crew does not know that a squad has given up until its side
  sees it: until then it may fire at the place, which does a beaten squad no harm.
- **Going after them.** A machine sent at a rocket squad stops at `chase.rockets` metres, more than a rocket reaches, never goes
  into the wood after them, and comes no closer when it does not see them: it fires into the place where they
  were, on its way as well, for `chase.search_s` from each stand, then tries up to `chase.sides` other sides of it that have a free line, and
  in the end holds there. At rifles it does as before, unless that would bring it within reach of rockets it knows of.
- **Driving by.** Routes of machines are charged `chase.dread` times over for ground within `chase.fear` metres of a known enemy rocket squad that
  still fights and was seen in the last `chase.forget_s` seconds; so they go round if there is a way that is not much longer.
  A route under way is planned again when such a squad becomes known near it. Without a way round they go through, and do not
  stop there for riflemen. Places that crews choose for themselves (cover, a watching place, a flank, shelter) avoid such ground if there is another.
- **Within their reach with nothing useful to do** (nothing to fire at), or struck or missed by a rocket whose squad it does not see, a
  crew that is not on its way somewhere holds the place under fire if it can and otherwise backs out of `chase.fear` metres (`falls_back`). An unknown
  shooter is taken to be half of `chase.fear` back along the rocket's path. Whoever is on the hill stays on it and shifts there.
  An attacker that falls back first gets out of reach of the rockets, whatever its target and whoever sees it; then it goes on, at rockets
  it was sent for from another side if it can do nothing from there, but not for any other enemy that nobody sees. If rockets become known at
  the spot it falls back to, it takes another. A scout leaves its post.
- The keys of `chase` that are about rockets are needed only in a catalog that has rockets.
- Without squads on the field none of this is looked at (12.1).

### 12.12 AT rifle squads

A third entry of `squads.weapons`, `at_rifles`: eight men, two AT rifles each with a team of two
(12.11), and four riflemen; no machine gun. A little dearer than a rifle squad. Everything of 12.11 about teams, gunners, lines and orders
holds, with the table `small_arms.at_rifle`, but for this:

- **The shot** is a `Shell` with `ammo` and `gun` `"at_rifle"`: fast and flat, solid, so it glances off and loses strength with distance like any
  AP round. About 30 mm at 100 m; useful to about 300 m. It has no burst.
- **Behind the plate it does little.** Its few fragments follow from its calibre; what the round itself meets is harmed `behind` times
  as often as by a gun's; its fragments harm as any. A tyre gives way to a bullet as to any shell; a track breaks only `tracks` times as often.
- **What he shoots at.** Only what he can hurt. The points of aim are the hull, the turret, and the nearest unbroken track or wheel, the last only
  while the machine can drive; each is a choice of its own, and if one is hidden the gunner looks at the next. The order: a target he was
  ordered to attack, cars, plates he gets through, guns, tracks of other tanks. Within a group the best odds decide; running gear counts half,
  the old target one and a half times. Where the odds of doing any harm are below `fair` he does not fire: never at a thick front. Nor
  when anything else, another enemy too, stands in the line to his point of aim. `Squad.mind["tank"]["part"]` is the box aimed at; only AT rifle
  squads have it.
- **No ambush at rocket range.** He opens fire from as far as the odds are `good`. The shot shows no more than rifle fire does (no `flash`).
- **`attack`** on a machine goes to where he has such a shot, `near` to `far` metres away, as `stalk` does for rockets.
- **Crews** do not fear it as they do rockets: `known[...]["weapon"]` is `"at_rifles"`, and they treat the squad as they treat rifles. A closed tank
  whose sides it can get through is not kept away by it, and a tank with a roof does not count its hits among those that make it fall back; cars and
  open machines do.
- **Random numbers:** the gunners draw from the rockets' stream, `battle:rockets`; `behind` draws from `battle:damage`, for weapons that have it only.
