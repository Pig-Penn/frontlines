# Battle mode contracts

The source of truth for battle mode: file formats, rules, and the pinned Python
interfaces. The design and the stages are in [battle-plan.md](battle-plan.md).
`docs/contracts.md` describes the war game, which this mode does not touch.
If code and this file disagree, one of them has a bug: fix it in the same
change. Tuning numbers live in `frontlines/data/battle.json`, not here. Infantry has a
file of its own, [battle-infantry-contracts.md](battle-infantry-contracts.md), which is section 12
of these rules; the sections here say "machine" and mean that.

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
  The turret turns about a vertical line at x = the hull's `turret_x` if it has one, else the
  turret's own `x` (`Spec.turret_at`); the viewer writes the hull's value into `spec.turret.x` on load.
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
- **Parts that belong together.** A hull may have a list `turrets`: it takes those and
  no others, and a turret on any hull's list goes only on hulls that list it, whatever
  its `ring`. A turret may have a list `guns`: of the guns its `max_calibre` allows it
  takes only those. Both are optional, and the rejection names what fits.
- **Guns without a turret.** A turret with `ring` 0 on a hull that moves is a *casemate*
  (`Spec.casemate`): walls built on the hull, with the gun in front, which turns only within the
  turret's `arc` to each side. It takes front, side and rear armour like a turret. There are two: the
  `tank_destroyer` hull with the `open_casemate`, which takes any gun up to 75 mm, and the
  `assault_gun` hull with the `closed_casemate`, which takes only the 105 mm short gun `105s`.
  Gunner, commander and loader stand in the casemate, the driver sits in the hull.
  Their boxes, gun and men lie where `SIZES` in `viewer/battle/vehicles.js` has them, and a test
  compares the two. As every gun, theirs is on the middle line of its box: the destroyer's is 0.09 m
  lower than drawn, the assault gun's 0.08 m higher and 0.16 m further left.
- A turret with `"mg": false` has no machine gun beside its gun (`Spec.mg`). Neither casemate
  has one, as they are drawn; a `mount` never has.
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
- Of the hull's `ammo` rounds the share `ammo_share.ap` is AP, or the gun's own `ap_share` if it has one,
  and the rest HE.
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
  and is fixed to the ground. A casemate's gun stays within its `arc` in the same way. Its
  box turns with the gun by those few degrees, as if it were a turret.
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
- **A casemate** is hit as a turret box, with two exceptions. It has no `ring`, so it cannot jam. And it
  is part of the hull, so it stays where it is when the ammunition explodes: `turret_off` stays
  false, and the event's `turret` is null.
- A machine part is `ok`, `damaged` or `out`; a crew member is `ok`, `hurt` or
  `lost`. A light hit moves one step down with the catalog's chance; a hard hit
  goes straight to the end with its chance, otherwise one step.

| Hit | Effect |
|---|---|
| engine | damaged: half power. out: none. Either may start a fire |
| fuel | may start a fire |
| ammo | may explode: everyone lost, the turret (but no casemate) thrown off, `destroyed`. Otherwise may burn |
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
  most 16 orders count (more in a larger battle, 16.2). An accepted order is `{"action", "fire", "speed"}` plus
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
HE cannot, HE for a `mount`, and with nothing to choose by what the machine carries more of (`Spec.usual`). It does not fire through a friend, or without a
line of fire. Reloading takes the gun's `reload` with a loader, twice that
without.

**A gun without a turret** is aimed by two men: the driver turns the hull until the gun can reach,
and the gunner does the rest.

- A target outside the `arc` counts as one the gun can reach if the driver can turn the hull to it:
  he is at the controls, the machine can move, and it stands, or attacks and so may stop.
  Otherwise only what lies within the arc does. A machine that can no longer move still fires there.
- A standing crew with a target (a machine, or men it can fire at) turns the hull once the gun would have to point
  further than `crew.arc_from` of its arc, until it is within `crew.arc_to` of it. Between the two the
  hull rests, because the gun settles only when it does.
- Turning shows a thin side to others, who then look more dangerous. So a crew holds on to a target it can hit:
  that counts `crew.arc_keep` times, where a tank's counts twice.
- With no target, or only men it cannot fire at, it turns its front to the danger as a tank does.
- The driver cannot aim while he drives: on a `move` the gun fires at what lies ahead.

## 8. Python interfaces

`frontlines/battle/model.py` holds the shared dataclasses, `maths.py` the
arithmetic. Both are part of this contract; read them first. The rest:

```python
# parts.py
def load_catalog(planes=False, sea=False, companies=1) -> dict: ...  # battle.json, checked, slopes in radians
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
def first_hit(world, start, end, ignore=(), solid=False, leaves=False) -> tuple | None: ...  # (t 0..1, "machine"|"house"|"work"|"ground"|"water", unit, box, face)
def boxes(world, machine, whole=True) -> list: ...  # (name, centre, axes, half sizes) of each box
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
def build_schema(catalog, arena, fitted=False, side=None) -> dict: ...       # and those of one battle, with its names
def orders_schema(units, targets, arena, fitted=False, fixed=None, light=None, soft=None, squads=None, planes=None, strikers=None) -> dict: ...

# route.py: the A* grid the drivers use (a cache in World.physics)

# sim.py
def new_world(catalog, arena, forces: dict[str, Force], seed: int) -> World: ...
def play_round(world, orders: dict[str, dict]) -> RoundResult: ...   # changes world
def view_of(world, side, last=None) -> View: ...    # what a commander may know; not its gunners' errors
def known_events(events, side, known, seen=None, sky=None) -> list[dict]: ...    # the events of a round this side may know of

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
    def skip(self, reason: str, build=False) -> None: ...  # not asked this time; sets log

# runner.py
def make_commanders(specs: dict[str, dict], deadline_s=None, field="land", companies=1) -> dict: ...
def run_battle(runs_root, run_id, seed, specs: dict[str, dict], on_round=None, rounds=None, round_s=None,
               deadline_s=None, max_cost_usd=None, works=True, planes=False, field="land", companies=1) -> dict: ...  # the manifest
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
- of planes what section 14.2 says; an enemy plane is known if it is in `sky`, `world.sky[side]` after the round.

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
| `explode` | `unit`, `pos`, `turret`: launch velocity of the turret, null if it is a casemate, which stays |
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
battle's id there. What the pages share is in `docs/contracts.md` 6.11. The page also reads `t` (seconds), `unit`, `speed` and
`autoplay=1` from its address. With `cover=1` it shows nothing but one picture, for the list of runs.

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
- **The two guns without a turret** (6.2) are drawn from their drawings, `destroyer.js`
  and `assault.js`, chosen by hull id (`casemates.js`). The walls stand still and only the
  gun turns by the engine's `turret` angle; on the tank destroyer its saddle and the
  gunner turn with it. The drawings differ a little from the engine's boxes: each says
  where a hit on a box lies on its plates, and the flash comes out of the drawn muzzle.
  Its gun's calibre and length are the design's; its plates and tracks are as drawn.
  The drivers, and in the assault gun the gunner, are not seen. The destroyer's loader
  takes a round from the rack and puts it in; the assault gun's goes down into his hatch.
- Guns and open turrets show their crew in poses that follow the seat, the shots
  and the crew's condition. They have the skeleton of the infantry's men
  (`squads.js`), with legs a little shorter for those in a machine (`crew.js`), and clothes of their own (`men.js`; a second faction's, not in the game, are in `men2.js`): overalls and a padded helmet
  in tanks and cars, helmets and shirtsleeves at field guns, with the commander
  dressed a little differently.
- **A lost machine shows what happened to it** (`wrecks.js`), as its state at the
  time shown says. One whose `status` is `destroyed`, or whose turret is off, has
  *blown up*: the ring open and black, plates torn. A casemate is never thrown off: the
  assault gun's roof splits into two halves that stand open and its side plates burst,
  the tank destroyer's walls turn outwards and one is torn off and lies flat beside it, and what is inside is black. One that is `abandoned` is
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
- **Vehicles and weapons that are not in the game.** `vehicles.js` draws a utility and a
  heavy truck, a prime mover, a utility car, two
  tankettes, an infantry tank and a light infantry gun; `towed.js` a field gun on the road; and `teams.js` a
  light mortar and a machine gun on a tripod with three men each, for the showroom only,
  as are the second faction's armoured car, `monitor`, light car, `skiff`, truck, `barge`, tankette, `cutter`, and heavy tank, `landship`, whose small turret moves by `turret2` and `gun2` of its pose:
  no battle loads them, and the parts catalog and the engine do not know them. `SIZES` in
  `vehicles.js` has their measurements, from which a catalog entry can be written. They have no wrecks and take no hit marks yet.
  It draws the light tank destroyer and the assault gun as well, which are in battles (above);
  a test holds the sizes `casemates.js` has against `SIZES`.
  `Team3D.update(pose, use, up, how)` shows one of the four teams (`mortar`, `heavy_mortar`, `tripod_gun`, `heavy_tripod_gun`) anywhere between carrying its weapon (`up` 0) and ready to fire (1); `how`, all optional, has `speed`, `gait`,
  `since`, `until`, `rounds`, `men` (up, hurt or down) and `ground`, as the head of `teams.js` says; `at('muzzle')` and `dispose()` are as of planes and boats. No time is given for the change, which would be a rule of the game.

- **The camera follows the action** until one takes it in hand, and again after `C`. `director.js` gives every event a worth and a place, prefers
  what has others near it, looks 5 seconds ahead, so that a shot is seen being fired, and holds a look for a moment after it. Through
  one side's eyes it knows only the events that side saw (9.3), and never goes to what is not drawn.
- **Speed "Auto"** plays at normal speed where at least about half as much goes on as is usual in that battle, else at double or four times the speed.
- **On the page**: the score with what is left of both sides and the clock of the hill, a panel for each side, names over the units, the newest news at the edge
  (at most five, the loss of a unit before small things), all news in a list (`L`), a card before the battle with both forces and one after it with
  the losses and the best units. `P` folds the panels, `?` opens the menu with the theme, the names over the units, the whole field and the keys.
- Panels, names and strip are brought up to date ten times a second, the field with every picture.

### 9.3 Fog, and what the commanders said

- The page can show the field as **both** sides together (the default), or as
  side `a` or `b` knows it. The address holds the choice as `view=a` or `view=b`.
- Through one side's eyes an enemy is, at any time shown:
  - `seen`, between a `spotted` of that side and the next `lost_sight`: drawn;
  - `lost`, after that: a marker at the `pos` of the `lost_sight`, with its age;
  - `unknown`, before the first `spotted`: not drawn, not listed as fighting or
    lost, only counted as not seen yet;
  - `wreck`: drawn, from the moment it was put out of the fight while `seen`,
    or else from the end of the first round whose `state.known` has it out. If a `lost_sight`
    follows, nobody on that side saw it out of the fight: it was never a wreck to them, but `seen` until then and `lost` after.
- The score then says of the enemy how many are in sight and out of the fight, the front at the top is grey, and the strip shows only one's own strength, until the battle is over
  at the time shown.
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

A battle with squads can also end as `stranded`: [12.7](battle-infantry-contracts.md).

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
  the last answer, what was wrong with it, each design's cost, and what is unspent, or, if a whole design was dropped, a force that would fit (11.3).
- **Orders rules:** the aim, the actions, what crews do by themselves, sight,
  how a battle ends, when scouting pays, how to come at an enemy's side, and the
  places.
- With no hull on wheels among the parts, neither text mentions cars. `scout` stays, as
  any machine may be given it.
- **Infantry** is on offer to a model as to any side, if the catalog has `squads`. The build rules then list every kind in
  `squads.weapons` with its price, its men and what its weapon does, all read from the catalog, so that a new kind needs no
  new text; an example force with squads; and how such forces did in test battles. The orders rules say how squads take the
  orders and what pays, as measured. The build text says how far forward squads may start and which places lie there. A catalog without
  `squads` gives the texts and schemas of commit `f575a51` word for word, but for what is said of guns without a turret; a test holds their fingerprint.
- **Squads in the orders text** have lines of their own: men left and wounded, shots left against machines, pinned or not, on
  the move or in place, the nearest known enemy and, for a squad that can only hurt men and gun crews, the nearest of those. Known enemy squads
  have their kind and how many men were last seen. A side with rockets left is told of each standing enemy tank or car how far it is from there to the nearest wood
  or house, or that there is none within 80 m. When a squad stops the hill's clock the text says so; when the enemy's
  clock runs, it names the own squad that is soonest on the hill, if it can be there in time. Below the squads two lines may stand: the fixed guns that are
  known, with the rifle squads that should attack one, and the squads that hold far (`IDLE_M`) from the hill and from every known enemy.
- **Guns without a turret:** the build rules say of each such hull how far its gun points and that it has no machine gun. They show one of each
  among the examples, the designs that were measured, and say how these did in test battles, the weak side too; without `squads` only what the assault gun did against forces with tanks, the one
  measurement without infantry, and nothing of a hull that is not among the parts. The orders text
  says it again below the machines, for each call stands alone, with what the orders do with such a gun (7.4), and names those that can no longer
  turn and, with infantry about, those that pass squads by because AP is in the gun and there is no machine gun. Only a side with such a vehicle still in the fight has that line; what any other side is told does not change by a word. The orders rules, the same for both sides, do not speak of it.
- **Field works** (section 13) are spoken of only on a battlefield that has any; without them every text and schema is as before, word for word.
  Both rules texts say in one section what trenches, bunkers and sandbags are for, what gets men out of them, what wire and obstacles do, and which shelters lie on the hill
  and which way they face; the orders rules also how a squad takes one up, and that bunkers and sandbags block sight too. The build text names the shelters in the side's own half and the gun pits in its zone.
  The orders text says of an own squad, and of an enemy squad (unless it runs while in sight) or a fixed gun where it was last seen, which work it is in. Below the squads it names up to `WORKS_MOST` shelters that are free
  as far as the side knows, those on the hill first, with the way to the squads near them (`WORKS_M`; to the hill `WORKS_HILL_M`), none that is further from the hill than the squad; free and of use by the
  engine's own rules for a squad that is sent there (13.5: `works.serves`, `held_by`), asked of what the side knows. A squad that is already on its way to one is not offered another: a line of its own says where it goes, how far it still is
  and that it needs no new order. Nor is a squad offered the one it was sent to and did not take up, and of two nearer to each other than `WORKS_APART_M` only one is named. The text says which are broken or cracked: what one of the side's units sees at that moment
  (`View.works`) and what the last round's events told. What was seen earlier and is out of sight again is not told. When a squad should stop the enemy's clock, it names a free shelter on the hill.
  Of `work` events it tells those of bunkers and sandbags, if one of the side's units did it or sees the part now; who did it only if it was its own.
- **Planes and anti-aircraft guns** (section 14) are spoken of only in a battle that has them; without them every text and schema is as before, word for word.
  The build rules have each kind of plane with its price and use, how planes come and go, the two guns with an example of each and what they are for, and what both were worth in test
  battles, and two example forces, one with a plane and one with such a gun. The build text says beside the budget that there can be planes and asks to think about an armed one or a gun, and to spend the rest as always: models passed over them otherwise, or saved on squads for a scout plane. The orders rules say in one section, the same for both sides, what `strike`, `patrol` and `hold` do with a plane, what planes attack, and how to use an anti-aircraft gun and meet one.
  The orders text of a side with planes lists those that may still do something (`briefing.flies_on`: a damaged one goes home for good): in the air and where, what they have left and how much longer they stay, or when they come in next, and their order; then those that are out;
  which enemies in sight they could strike and which are too close to an own unit for what its planes carry (`mercy`, and `CLOSE_M` more); with none in sight the last ones seen, for a plane looks for itself; and the anti-aircraft guns that it knows of. Of enemy planes any side is told what it has seen (`View.sky`): kind, where, in sight or since when not, and shot down; never load or damage.
  The news say what became of own planes and by whom, that an own unit hit an enemy plane, and name an enemy plane the side has seen as the one who fired.
- **Boats** (section 15) are spoken of as something to buy only where the catalog has some, that is on a coast; without them every text and schema is as before, word for word, and what is
  said of the land does not change with them. A model is offered what `parts.without_landings(catalog)` leaves: the armoured gunboat and the torpedo boat, no landing craft.
  The build rules have both with price, speed, plates and use, an example of a gunboat, two example forces with a boat, and what boats were worth in test battles, the share that was lost too: and that one called back fares no better (`docs/battle-fields-plan.md`, 12.2). The build text says beside the budget that there can be boats and asks to think about one,
  as with planes. The orders rules say in one section, the same for both sides, how boats take the orders of machines, what a gunboat and a torpedo boat are good for, and how to meet one.
  In the orders text boats are not among the machines but in a section of their own: guns, place, torpedoes left, harm (that of the second gun too), water in it as a share of what sinks it, open holes, aground, going home to pump, the nearest known enemy boat and the nearest other enemy; then
  the enemies near the shore (`SHORE_M`) and the enemy boats that it knows. An enemy boat is `under way` or `lying still`, and nothing is said of cover near it. The news tell of an own boat's torpedoes, and of one that struck, its own or an enemy's (`sim.OWN_SEA`). A boat that went home full of water is not said to have fallen back from fire, and a side with torpedoes left is named its place behind the islet (`water.lee`), and what each boat could do now that is not on `attack` (a torpedo boat: not on its way behind the islet) stands there as an order, for eight trial battles before the comparison had boats on `hold` in 18 rounds of 32. The place is given as a point, as "to" the islet means the same water, on its western side, for both sides.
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
  closed machine. Tanks and such squads may share an order at a soft target. The check lets such an order pass, since some turrets are open.
  Names of shelters are offered beside the places: in the `fitted` orders schema only to squads, in a form of their own (a tank has no business in a bunker; the check lets it pass), in the plain one to all;
  in the build schemas the side's own gun pits.
  Each kind of plane has a form of its own in both build schemas: `name`, `hull` and, where there is a choice, `stores`. In the `fitted` orders schema the planes that may still do something have forms of
  their own, `strike` (not for a scout), `patrol` and `hold`, without `face`, `fire` and `speed`, and are in no other; `strike` takes the names of shelters too. The plain one has the two actions for a side that brought planes.
  Boats have forms of their own in both build schemas: the gunboat `name`, `hull`, `turret`, `gun`, `aft`, its second gun, and `armour` with no plate over its `max_plate`, all of them required: the engine takes a gunboat with one gun, but none is worth its price and models brought it whenever they could; in the `fitted` one a form for each first turret, and `flak_mount` for `aft` only where there are planes; the torpedo boat
  `name` and `hull`. They take the orders of machines, so the orders schemas do not change.
  `claude` gets the plain ones without the length and number limits, which its API
  refuses. The checks of sections 3 and 7 apply to all.
- **Build:** at most three calls. It is asked again when machines had no usable
  design (a moved start place, a design listed twice or a last machine there was no
  money left for is not worth a call), when the reply
  was broken, or when more than `UNSPENT` of the budget is left and there is room
  for another machine. It is also asked again when a **whole design was dropped** because the list was too dear or too long (`force_cut`): a legal design of
  a machine, a fixed gun and a plane included, with none on the field, or squads asked for and not one of any kind there. A design of which some came is left alone, and so is
  a squad design that was dropped while other squads came, unless a machine's design was dropped too: then all that were dropped are named.
  It is then told what the list came to, which designs were dropped, and the dearest force that would fit, with no more of any design than it wanted and at least one
  of each. If that cannot be, one design is left out: never one that was dropped, and never the only one that is not a squad. If that does not fit either, no force is named. The try that puts the most cost on the field counts, the
  later one if equal; one that lost a whole design counts one point less than the cheapest force offered up to and with that try, if it does not cost less anyway, and 1 if none could be
  named. So a later try can win that costs somewhat less, even one that gave the dropped design up. With no try that can be used, the default force plays.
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

In [battle-infantry-contracts.md](battle-infantry-contracts.md), with its numbers 12.1 to 12.12.

## 13. Field works

Trenches, bunkers, sandbags, wire and tank obstacles: in [battle-works-contracts.md](battle-works-contracts.md).

## 14. Planes and anti-aircraft guns

Fighters, ground attack planes, scouts, and the guns against them: in [battle-air-contracts.md](battle-air-contracts.md).

## 15. A coast and boats

Water, wading, gunboats, torpedo boats and torpedoes: in [battle-sea-contracts.md](battle-sea-contracts.md).

## 16. Larger battles

Two to four companies a side, behind `--companies`: in [battle-large-contracts.md](battle-large-contracts.md).

## 17. Mortar and machine gun teams

Three men and a weapon that has to be put up, behind `--teams`: in [battle-teams-contracts.md](battle-teams-contracts.md).
