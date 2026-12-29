# Battle mode contracts: infantry

Section 12 of [battle-contracts.md](battle-contracts.md), in a file of its own. The numbers go on
from there: a reference to 12.x is to this file, one to section 1 to 11 is to that one. The same
rules hold: if code and this file disagree, one of them has a bug, and tuning numbers live in
`frontlines/data/battle.json`.

## 12. Infantry

Stages 1 and 2 of [battle-infantry-plan.md](battle-infantry-plan.md): rifle squads, rocket
squads (12.11) and AT rifle squads (12.12). A **squad** is ordered like a machine; its men move one by one. Squads live
beside the machines, in `World.squads`, never among them.

### 12.1 Old battles, battles without squads, and the guard

`tools/battle/fixed.py` holds the fingerprints of 138 battles, every file but `parts.json`: 72 between the five
scripted commanders, with squads, 36 of random builds without, 24 with field works, planes or a coast, and 6 with mortar and machine gun teams. Five of them are in the test suite. They guard
against changes nobody meant. A change that is meant to alter battles records them anew in the same commit. (Until
2026-12-23 the point was commit `c3d6b57`, from before infantry; the old one is `fixed_c3d6b57.json` in commit `1284923`.)

What holds for the files:

1. `Machine`, `Shell`, `Spec`, and the catalog's hulls, engines, tracks, turrets and
   guns get no new field for infantry. Squads and turret machine
   guns have catalog tables of their own (`squads`, `small_arms`). What a crew has to
   remember about squads goes into `Machine.mind`, and only once there is something.
2. The state, the frames, the events and `forces.json` gain keys only when there is a squad.
3. Infantry draws from its own streams, `battle:foot` and `battle:fire`, and nothing
   about squads draws from the streams of the machines (`battle:crew`, `battle:damage`,
   `battle:burn`) unless a squad is there.
4. A catalog without `squads` means no infantry: old battles load and open in the viewer, and a design
   with `"hull": "squad"` is refused. The scripted commanders then bring their machines alone, 726 to 871 points.
5. An old battle taken up again is led by today's commanders under its own `parts.json`. It need not go on as it was begun.

Models are offered squads as any side is: section 11.

### 12.2 Building

```json
{"name": "Grenadiers", "hull": "squad", "weapon": "rifles"}
```

- `weapon` is a key of `squads.weapons`; whatever else is sent is ignored. The entry has
  `name`, `cost` and `men`, a list of what each man carries (`rifle`, `mg`, `rocket` or `at_rifle`). A weapon whose
  men carry `rocket` or `at_rifle` needs the table of that name in `small_arms`; a catalog without either is still good.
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
- **Turret machine guns.** With `small_arms` in the catalog every turret but the `shield` and those with `"mg": false` (the
  casemates) has one, free, with ammunition enough. It fires at squads within its `reach` with a free line, when the turret points there. A
  crew looks for a machine first; only without one worth a shell does it take a squad, with the
  machine gun or HE (`mind["men"]`; all these notes are explained at the top of `crew.py`). A tank keeps
  `small_arms.he.keep` of its HE for other targets. A fixed gun has only HE.
  So has a machine without a machine gun: it keeps only `small_arms.he.keep_fixed`, a crew that drives stops within `chase.stop` of a squad
  as for a machine gun, and it fires HE only when it has nearly stopped. On its way to a place it stops for a squad only with HE already in the gun; the pause
  is too short to load it, lay and fire. With a gun whose HE blast is under `small_arms.he.blast` (20 and 37 mm), or nearer than `he.nearest`, it can do nothing to men.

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
  tanks wait close behind the hill until the guns are busy or somebody is on it, or 90 s. What the squads of the other four are for is in
  [battle-commanders-plan.md](battle-commanders-plan.md). All four send tanks at squads on the hill or
  near fixed guns of theirs, at most half of them while they know of machines, and one to search when an unseen squad
  stops their clock. The tanks of `ambusher` go for no squad away from the hill while the enemy's clock runs. Its two tank
  destroyers hold where they see the hill and, once they have fired and have no enemy machine before the gun, move to another such place.

### 12.7 The hill, and the end

- A squad with its middle on the hill, not pinned, **stops** the enemy's clock: it stays where it is, and
  runs on when the squad is pinned, gone or beaten. (A machine on the hill sets it back to 0, as
  before.) A squad never runs its own side's clock.
- `strength` and `left` count squads that still fight at their full cost. A side with only squads left
  fights on.
- While a squad fights, the battle is no stand-off.
- **`stranded`:** in a battle with squads, beaten ones included, that ends when for `end.stranded_s` (90 s) no machine of
  either side has been able to drive. Decided as at the end of time, and checked right after it (section 10, 3). 90 s lets
  a full clock on the hill run out and leaves one more round of orders.
  - **Able to drive** is a machine that still fights, with engine and running gear that work (`damage.can_move`: both tracks,
    or enough wheels) and a man in the driver's seat. Stuck, or ordered to stand, it still counts. Fixed guns never do.
  - Nothing is repaired in a battle. But a man may change to an empty driver's seat: from then on the machine drives, and if
    all stand again the 90 s start anew.
  - A crew in a standing tank that still shoots does not hold the end off, nor do shots, men on the move or a clock that
    runs. Until then the battle goes on as ever and can end by `destroyed` or `hill`. What still fights counts at its full cost.
  - `state.stranded` is the time since when, there only while it lasts. No side is told, for none knows whether the enemy
    can drive. A battle whose `parts.json` has no `stranded_s` does not end this way.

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
def without_squads(catalog) -> dict: ...            # the same parts and no infantry (12.1)
def make_squad(catalog, design) -> tuple[SquadSpec | None, list[dict]]: ...

# foot.py: deciding and moving
def place(world, sid, side, key, x, y, heading) -> Squad: ...     # the men in two rows, standing free
def new_order(squad, order: dict, world=None) -> None: ...
def think(world, rng) -> list[dict]: ...            # 10 times a second, after crew.think
def shown(world, squad) -> float: ...               # from how many metres it is made out
def eye(world, squad) -> list: ...
def points(world, squad) -> list: ...               # what there is to see of it
def poses(world, squads=None) -> list[float]: ...   # one frame of men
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
lying when down. Each man's build, skin and dress come from his number and his squad's id, not from the run files, and never change. A `burst` is a few thin lines from `pos` to `to`. A one-sided view hides squads it does not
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
