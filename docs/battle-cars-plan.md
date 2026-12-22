# Battle mode: cars and wheels

Status: **approved** by the owner on 2026-12-21, with all nine defaults. Stage 1
(the engine) is built, reviewed and measured (2026-12-22; section 6). Stage 2
(the look, and AI commanders) is built, reviewed and measured (2026-12-22; section 8),
and waits for the owner's word. Local models now buy cars and scout, but win no more
often for it.

The first addition after stages A to C ([battle-plan.md](battle-plan.md)). The
owner chose cars before planes, infantry and larger battles. Formats and rules
go into [battle-contracts.md](battle-contracts.md) before any code.

**What it is for.** In stage C nearly every AI plan was "attack the hill", and
models rarely flanked. Cars should make finding the enemy and going round it
worth doing. Whether models then do it is an open question that this step
measures; it is not a promise.

## 0. What the code says today

- **A light tank is already cheap and quick.** The cheapest with a 20 mm gun
  costs 76, and one with the 200 kW engine 84, with a top speed of 58 km/h. A car
  that is only "a bit faster" would have no place, so it needs clearly more
  speed, a smaller outline and a job of its own.
- **Tanks steer by driving their tracks at different speeds**, and turn on the
  spot. A car cannot. The driver code relies on turning on the spot in three
  places: standing with the front to the enemy, starting off in a new
  direction, and getting unstuck. This is the hardest part of the step.
- **Every machine rests on six sprung points**, three a side. Six wheels fit that
  as it is; four wheels need the number to follow from the hull.
- **Losing either track stops a tank.** Wheels need a rule of their own.
- **Each battle keeps its own copy of the parts** (`parts.json`), so old battles
  can go on playing in the viewer.

## 1. The choices that shape how it feels to watch

"Approve" means all nine defaults. The numbers are starting points for tuning.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **Which cars** | Two hulls: a **scout car** (4 wheels, about 5 t, 85 km/h) and an **armoured car** (6 wheels, about 10 t, 75 km/h, guns up to 50 mm). | Also half-tracks and trucks. They have nothing to carry until there is infantry. |
| 2 | **Steering** | Like a real car: the front wheels turn, it needs a circle of about 12 to 16 m, and it makes three-point turns. It slides in a fast bend and can roll over. | Let cars turn on the spot like tanks. Much less work, and it looks wrong. |
| 3 | **Reverse** | Fast, about 70% of forward speed, so a scout that meets a tank backs away. Real armoured cars often had a second driving position for this. | Slow, as for tanks (45%). |
| 4 | **Wheels and damage** | Each wheel is a part that can be shot off or burst by a near miss. With one gone the car limps and pulls to one side; with two gone on one side it is stuck. Two tyres to choose from: cheap and fast, or run-flat. | All wheels on a side count as one, like a track. |
| 5 | **Armour** | Thin: the hull can carry about 15 to 30 mm in front. A 20 mm gun is dangerous to a car, and any tank gun goes through. | Heavier cars, which would be light tanks on wheels. |
| 6 | **Open turret** | A new open-topped turret for cars and light tanks. The crew sees further, but a shell bursting beside it hurts them. | Closed turrets only. |
| 7 | **A new order, `scout`** | Go to a place, stop where it can see and is hard to see, report, do not pick a fight, and back out of sight when spotted. Any machine may be given it. | No new order: cars get the same five as tanks. |
| 8 | **Ground** | Wheels are fast on open ground, poor in woods and on steep slopes. No roads yet. | Roads across the map. Good to look at, but they change every map and the route finder. |
| 9 | **Size of a battle** | Unchanged: 1,000 points and at most 8 machines. | More machines when some are cars. That belongs to "larger battles". |

**Risks.**

1. Cars that get stuck or shuffle back and forth. The driver gets its own way to
   turn round, and hundreds of battles are checked for it.
2. Cars that are useless, or best at everything. The aim is that a mixed force
   does about as well as tanks alone, and that a force of only cars usually loses.
3. More to read for small models: two hulls, two tyres, a turret and an order.
   Stage 2 checks that local models still build legal forces.

**Cost.** None. Scripted commanders and local models are free. No Claude battle
is part of this step.

## 2. What changes

- **Building:** the hull says whether it runs on tracks or wheels. Tyres are
  chosen in the design's existing `tracks` field, so saved designs stay valid. A
  tank cannot take tyres, nor a car tracks; the rejection says what fits.
- **Driving:** a second way to turn the driver's wishes into forces, for wheels.
  The tank's stays as it is. `crew.py` learns to turn round without pivoting,
  and the route finder charges cars more for woods and slopes.
- **Damage:** parts `wheel_l1`, `wheel_l2`... beside `track_l` and `track_r`.
- **Orders:** `scout`.
- **Scripted commanders:** a fourth, `raider`, whose cars scout and go round
  while its tanks wait for what they find. The other three keep their forces.
- **AI commanders:** the parts list, the examples and the new order in the
  briefing, and only fitting parts in the reply's grammar, as now.
- **Viewer:** car bodies with sloped plates, wheels that turn, steer, bounce and
  come off, the open turret with its crew, and the wheels in the damage panel.

## 3. Stages

Each runs in its own session and ends with numbers, a battle to watch and the
owner's go-ahead.

**Stage 1: the engine.**

| # | Part | Model / effort |
|---|---|---|
| 1a | Contracts | coordinator |
| 1b | Hulls, tyres and turret in the catalog; checking designs | sonnet / medium |
| 1c | Physics of wheels | opus / high |
| 1d | Wheel damage (beside 1c, against the contract) | opus / high |
| 1e | Drivers, `scout` and `raider` | opus / high |
| 1f | A plain picture in the viewer, so the battles can be watched | sonnet / medium |
| 1g | Fresh review, battle batches, tuning | opus / high; coordinator |

**Stage 2: the look, and AI commanders.** The finished car models (sonnet /
medium), the briefing (opus / high), and local model battles with and without
cars on offer, to see whether models use them, scout and flank.

## 4. Checks

- **Tanks are untouched:** a battle without cars plays out exactly as before.
  Only its saved parts list differs. Old battles still open in the viewer.
- **Wheels that behave:** a parked car stays still, its turning circle is as
  designed, it never turns on the spot, it slides rather than grips past its
  limit, and a wheel shot off makes it pull to that side.
- **Few stuck:** in 500 battles with cars, no more stuck machines per battle than
  tanks alone have now (2 in 504).
- **Balance:** batches of cars, mixed and tanks alone, led by the same commander,
  as was done for heavy tanks.
- **Scouting pays:** measured as the same force with and without the `scout`
  order.
- **The usual:** byte-identical on Windows and Linux, and the war game's tests
  do not change.

## 5. Not in this step

Roads, trucks and half-tracks, machine guns, amphibious cars, towing guns,
crews changing machines, and changing wheels in battle.

## 6. Stage 1: findings (2026-12-22)

None of the nine choices had to change. Final prices and tuning are in
`battle.json`, the rules in [battle-contracts.md](battle-contracts.md).

**Tanks are untouched.** 108 battles without cars, a third of them with random
builds, are byte-identical to the code before this step.

**Wheels behave** (tested in `tests/test_battle_cars.py`): a parked car stands
still, never turns on the spot, slides when it bends too fast, pulls to the side of a
lost wheel, and loses more speed in a wood than a tank. The scout car's outer front
wheel draws a circle within 1 m of its 12 m, the armoured car's about 1.5 m wider
than its 14.5 m, because its six wheels scrub.

**Stuck machines.** No car in 504 battles with fixed forces, nor in 512 with random
builds (each of those was played twice, so 256 different ones). Four heavy tanks of random
designs, all with the 100 kW engine, got stuck in the second set. Before the fixes below it was three
armoured cars in 504. Cars change gear about 0.6 times a minute and spend
about a second in the minute turning in legs.

**Balance**, everything led by `steady`, 24 battles a pairing, wins against:

| Force | mediums | lights | heavies | all 72 |
|---|---|---|---|---|
| 8 armoured cars | 6 | 9 | 16 | 31 |
| 8 armoured cars, open turret | 3 | 12 | 11 | 26 |
| 8 scout cars, 37 mm | 2 | 12 | 7 | 21 |
| 3 mediums, 1 armoured car, 1 scout car | 9 | 21 | 12 | 42 |
| 3 mediums, 2 armoured cars | 9 | 22 | 13 | 44 |
| 2 mediums, 4 armoured cars | 9 | 21 | 18 | 48 |
| 1 heavy, 4 armoured cars | 5 | 10 | 11 | 26 |
| *4 mediums, for comparison* | - | 21 | 12 | - |

- Cars alone win 36%, and 15% against mediums, the best tanks. Eight
  armoured cars still beat two heavies, as eight light tanks do (17 of 24).
- Mediums with cars do as well as mediums against the other tanks (35, 33 and 39
  of 48 against 33) and somewhat worse head to head (27 of 72).
- The armoured car first cost 24 for its hull, and cars alone won half their
  battles. It now costs 34.

**Scouting pays, but not against everyone.** The `raider` force, 480 battles each
on seeds not used for tuning, with its `scout` orders kept or turned into another:

| | wins | v hunter | v ambusher | v steady | scouts lost (of 2) |
|---|---|---|---|---|---|
| `scout` | 45.0% | 93 | 57 | 66 | 1.15, at 111 s |
| `move` | 36.5% | 48 | 65 | 62 | 1.88, at 42 s |
| `attack` | 37.9% | 54 | 66 | 62 | 1.89, at 43 s |

The whole gain is against the hunter, who comes looking. Against the ambusher, who
sits still, scouting is a little worse, though that may be chance.

**What was wrong and is fixed:**

- A driver followed a long arc to a far point, left the straight line its route had been
  checked on, and drove into a house again and again. It now turns first, and
  turns in legs when a wall is in the way.
- The fresh review found six defects: a reversing car turned round in front of the
  enemy at 350 m; an open turret's wall stopped a burst only by luck of
  rounding; a car with a jammed turret drove up to enemies it could not
  shoot; a lost wheel still stopped shells; `scout` crashed a battle saved
  before cars; and the viewer failed on an impossible wheel event. It also named rules that no
  test held. The rules that shape play now have tests.

**Left as it is, for later:**

- The same rounding fault lets some weak bursts past the **shield of a fixed gun** (110
  of 200 in a test). Mending it changes battles without cars, so it was not done here.
- The replay test failed on one raider mirror battle (seed 61): a car that blew up just
  after it was lost from sight shows as a wreck the other side never saw. That code is older than
  this step.
- A scout car with both rear wheels gone may still drive, but does not get up a hill.
- A braked machine creeps on side slopes steeper than any the arenas have.

**The viewer already shows cars** properly: wheels that turn, steer and come off,
the open turret with its crew, and wheels in the damage panel.

## 7. Handoff to stage 2

- **Viewer:** what is left is finish, not function: sloped plates to look at up
  close, wheels that bounce on the ground, the hull shapes of the two cars.
- **Briefing:** `briefing.py` was only made true for cars (parts, what fits,
  `scout`, wheels, `backs_off`). It has no example of a car and gives no advice on using
  one. `EXAMPLES` and `orders_rules` are the places.
- **Schema:** `build_schema(fitted=True)` already offers only fitting tyres,
  turrets, guns and plates.
- **To measure with local models:** whether builds stay legal; how often cars are
  bought, `scout` is ordered and a flank is hit, with cars on offer and
  without. No model has yet played with cars.
- **Worth a look:** scouting against an enemy who waits, where it gains nothing yet.
- **To watch:** `runs/battle-cars-demo-1023` and `runs/battle-cars-demo-1026`
  (raider against hunter, on the owner's PC only).

## 8. Stage 2: findings (2026-12-22)

**Built.** The two car hulls have their finished shapes in the viewer, with tyres, spring
arms, and wheels that follow the ground and leave a bare arm when lost. Battles saved
before cars still open. The briefing has two example cars and short advice on
what cars and `scout` are for. Orders are now asked for in a form that fits each kind
([battle-contracts.md](battle-contracts.md), sections 8 and 11).

**Tanks are untouched.** No engine file changed, and 12 battles without cars are
byte-identical to the stage 1 code.

**How it was measured.** Local models against `hunter`, `ambusher` and `steady`, on
both sides, on the same seeds in three arms: the stage 1 briefing with cars (72 battles,
seeds 3001 to 3004), and the new briefing with cars and without (120 each,
seeds 3001 to 3008; `gemma4:12b` only the first four). The tools are
`tools/battle/play.py` and `report.py`. **The numbers are rough:** a win rate over 48
battles is good to about 14 points either way, over 24 to about 20. The ± below are
95% ranges of the difference between paired battles. Many things were compared, so one
difference just outside its range proves little.

The batch played the new briefing as it was before the review. That text said a mixed
force should have "1 or 2 cars" and is "a little worse" against mediums, where it now gives
the figures, and fixed guns could still be offered orders they cannot follow. The final
text was not measured.

| New briefing | wins, cars on offer | wins, no cars | difference |
|---|---|---|---|
| `gemma4:e4b` (48 each) | 19 (40%) | 25 (52%) | -13 ± 16 |
| `qwen3.5:9b` (48 each) | 18 (38%) | 7 (15%) | +23 ± 19 |
| `gemma4:12b` (24 each) | 10 (42%) | 14 (58%) | -17 ± 31 |
| all (120 each) | 47 (39%) | 46 (38%) | +1 ± 12 |

| All models | old briefing, cars (72) | new, cars (120) | new, no cars (120) |
|---|---|---|---|
| forces with a car | 22 (31%) | 74 (62%) | - |
| cars among machines | 33% | 48% | - |
| battles in which `scout` was ordered | 23 (32%) | 67 (56%) | 45 (38%) |
| `scout` among orders, by machine | 14% | 20% | 10% |
| battles with a hit on a tank's or car's side or rear | 37 (51%) | 70 (58%) | 60 (50%) |
| such hits among all hits on them | 31% | 35% | 29% |
| wins | 37 (51%) | 47 (39%) | 46 (38%) |
| orders turned down | 39 | 3 | 0 |

- **Builds stay legal.** Every force was legal in the end, 236 of 240 at the first
  answer. No answer was missed. The old briefing's 39 refused orders were nearly all a
  `move` or `scout` with no place to go; the form of the orders now prevents that.
- **Models do use cars and `scout` now.** On the same seeds the new briefing raised
  forces with cars by 25 ± 13 points and battles with a `scout` order by 22 ± 13. By
  model, forces with a car: `qwen3.5:9b` 38 of 48, `gemma4:e4b` 29 of 48, `gemma4:12b` 7 of 24.
- **It does not make them win more.** Cars on offer changed nothing overall. Only
  `qwen3.5:9b` did better with them, and that is mostly because it did very badly with tanks
  alone. Forces with a car won 23 of 74, those without 24 of 46; the models chose
  which to build, so this is a hint and not a test.
- **The new briefing may have cost wins:** 40% against 51% on the same 72 battles,
  a difference of -11 ± 16. That may be chance, but nothing shows it helped.
- **Flanking hardly moved.** Battles with a side or rear hit: 8 ± 11 points more with cars
  than without. The most common plan is still "attack the hill".
- **Time.** A battle lasts about 2.2 minutes of play, with or without cars. The
  model thinks for 30 s in all (`gemma4:e4b`), 74 s (`qwen3.5:9b`) or 88 s (`gemma4:12b`).
- **Claude, on the owner's plan** (3 battles each, far too few for a rate): Haiku bought
  cars and scouted in all three and won one; Sonnet bought four medium tanks each time,
  never scouted, and won one.

**Why scouting gains nothing against an enemy who waits.** Finding him is not what is
missing. `raider` told where every enemy stands won 40.8% against `ambusher` (557
battles), against 39.3% with `scout` (560): +1.7 ± 5.7. Its plan was the cause. Any enemy
known within 330 m of the hill set off "all on that one", and the tanks drove into the guns,
which made 62 to 65% of the tank kills; in 46% of those the gun had never been seen. A gun
that is silent in a wood shows only at 150 m, and only 8 to 9% of them are ever seen.

**The raider now waits longer to strike** (the owner's choice, 2026-12-22): it turns on
an enemy only within 150 m of the hill or past it (`close` in `_raider`,
`commanders.py`), not 330 m. On fresh seeds that won 52.8% instead of 43.9% (720 battles
each, +8.9 ± 4.7), and better against all three. It also looks different: fewer strikes (3.0
to 1.3 a battle against `ambusher`), more battles ended by holding the hill (30 to 49%),
36 s longer. It does not make scouting pay (`scout` against `move`, all enemies: +2.8 ±
4.8). For that the plan would have to use the guns it knows of, or send a scout to draw their
fire on purpose. Neither was tried. The raider's numbers in section 6 are from before this change.

**Not checked:** run-flat tyres by eye, and the viewer's frame rate beside a running
model (about 10 ms a frame was measured without one).

**To watch** (owner's PC only): `runs/battle-cars-qwen-3005` (`qwen3.5:9b`, two heavies
and three scout cars, destroys the hunter in 118 s) and `runs/battle-cars-gemma-3001`
(`gemma4:e4b`, three mediums and four scout cars, wins the hill in 159 s).
