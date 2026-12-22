# Battle mode: cars and wheels

Status: **approved** by the owner on 2026-12-21, with all nine defaults. Stage 1
(the engine) is next, in its own session.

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
