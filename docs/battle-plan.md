# Battle mode plan

Status: **approved** by the owner on 2026-12-21, with all ten defaults. Stages
A, B and C are built and reviewed. Cars and wheels (the owner's choice) are
built, reviewed and measured in both stages (2026-12-22): the engine, the finished look and
the AI commanders' part ([battle-cars-plan.md](battle-cars-plan.md), findings in sections 6
and 8). Infantry, also the owner's choice, is built in all three stages (2026-12-23): rifle,
rocket and AT rifle squads with their finished look
([battle-infantry-plan.md](battle-infantry-plan.md), sections 10, 13 and 14) and AI commanders
that use them ([battle-infantry-ai-plan.md](battle-infantry-ai-plan.md), findings in section 6). The
owner's wish: commanders build individual modelled
machines, order them around, and the machines fight and take realistic damage,
with good physics.

A second way to play, beside the war game: one battlefield, a few machines a
side, watched in 3D. A commander first builds its force from parts, then gives
orders at intervals. Between orders a deterministic physics engine drives, aims,
fires and breaks things. The war game does not change.

## 0. What was checked before writing this

- **Physics in plain Python is fast enough.** A throwaway probe on the owner's
  PC (2026-12-21) moved vehicles as rigid hulls on six sprung contact points
  over a height field, with track drive, sideways grip and hull collisions, and
  flew shells with gravity and drag against oriented hull boxes:

  | Vehicles | Steps a second | Time per simulated minute | Replay, 10 frames a second |
  |---|---|---|---|
  | 10 | 60 | 0.4 s | 0.22 MB a minute |
  | 24 | 60 | 1.0 s | 0.54 MB a minute |

  Playing it twice gave identical output. The probe had no aiming, sight
  checks or damage, so the real engine will be slower; the budget in section 4
  allows ten times this.
- **Identical on every machine needs care.** `sin`, `cos` and `atan2` come from
  the system's maths library and may differ in the last digit between Windows
  and Linux, which a physics simulation would magnify. The engine therefore
  uses its own versions, built from plain arithmetic and `sqrt`, which are
  exact by standard.
- **AI commanders cannot steer live.** In the last local games `qwen3.5:9b`
  took about two and a half minutes a turn. Orders come at intervals; the
  engine does the rest, and the battle is watched as a replay.
- **Models did not design units when it was optional:** none in 72 turns, even
  with an order ready to copy. Here building is a required step of its own.
  Whether a 9B model builds sensible machines is **not tested**, because
  Ollama was not running. It is the first check of stage A.
- **What carries over:** the leader connections (scripted, Ollama, Claude),
  run directories and `storage.atomic_write_json`, seeded randomness, the
  viewer's page, timeline and playback controls. New: the battlefield, the
  parts, the engine, the orders, the replay format and the 3D view.

## 1. The choices that shape how it feels to watch

"Approve" means all ten defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **Size** | About 1 km by 1 km, and a budget that buys 4 to 8 machines a side. Each one matters and can be followed. | 15 or more a side. The engine can take it, but one commander cannot direct that many well. |
| 2 | **First machines** | Tanks and anti-tank guns (a gun turret on a fixed mount). | Cars from the start. They come right after, as wheels instead of tracks. |
| 3 | **Building** | Choose a hull, engine, tracks, turret and gun from lists, then set armour thickness for front, sides and rear. Weight follows, and speed, climbing and cost follow from weight. | Free shapes made of blocks. Exciting, but much harder for a model to build and for the engine to judge. |
| 4 | **Physics that decides the fight** | Suspension, grip, slopes, momentum, ramming and overturning; shells with drop, drag and travel time; armour by thickness and angle, with ricochets; recoil. | Simple movement with dice for hits. |
| 5 | **Physics only for looks** | Flying turrets, debris, smoke, dust and falling trees, simulated in the viewer. They never affect the result. | Everything in the engine. Slower, larger replays, no better to watch. |
| 6 | **Damage** | No health bar. A shell that gets through travels on inside and hits what is there: driver, gunner, loader, commander, engine, fuel, ammunition, gun, turret ring. Tracks break from outside. A machine is out when its crew is lost or bails out, or it burns or explodes. | Health points for each part. Simpler, less believable. |
| 7 | **Orders** | Every 30 simulated seconds, to each machine or a group: move, attack, hold, take cover, retreat, with a target or place and a fire rule. Drivers and gunners carry on by themselves between orders. | Every 10 seconds. Closer control, three times the model calls. |
| 8 | **What a commander sees** | Fog of war: only what its machines can see past hills, woods and houses, and the last known place of what they saw. | Both see everything. |
| 9 | **How a battle ends** | One side has nothing left that can fight, or holds the hill in the middle for 60 seconds alone, or 8 minutes pass and the side with more value left wins. | Destruction only. Two careful commanders might never meet. |
| 10 | **The look** | Low-poly machines built from the chosen parts, so a thick front or a long gun is visible. Damage shows: holes, a thrown track, a jammed turret, fire. Free camera, and click a machine to follow it. | Detailed models. They would have to be made or bought, and could not match a custom build. |

**Realism.** The numbers aim to be believable for the 1940s, not exact for any
real vehicle, and are tuned so battles are good to watch.

**Risks to watch.**

1. A 9B model may build or command badly. Scripted commanders keep the mode
   worth watching whatever it does.
2. Physics can misbehave: machines stuck, shaking or thrown about. The checks
   in section 4 look for this in hundreds of battles.
3. Drivers finding their way round obstacles is the hardest single piece. The
   first map is open, with few obstacles.

**Cost.** None in stages A and B. In stage C a battle has at most 16 rounds of
orders; at the speed of the last local games that is up to about 75 minutes
for two local commanders, and probably less with shorter briefings. Claude
commanders need the owner's word first, as always.

## 2. Contracts

Written in full into a new `docs/battle-contracts.md` before any code, because
`docs/contracts.md` is long and describes the war game. The outline:

### 2.1 Files

```
frontlines/battle/
  parts.py        the catalog, building a machine, its weight, speed and cost
  arena.py        the battlefield: seeded height field, woods, houses, the hill
  maths.py        sin, cos and atan2 that are identical on every machine
  physics.py      hulls, suspension, drive, collisions, shells
  damage.py       armour, ricochets, what is hit inside, fire and explosion
  crew.py         driving to a place, spotting, aiming, reloading
  sim.py          one step, one round, and how a battle ends
  orders.py       checking builds and orders, and their JSON schemas
  briefing.py     what a commander is told, the only place its view is filtered
  commanders.py   scripted commanders
  runner.py       build, then rounds, then the result
frontlines/data/battle.json     parts, materials and tuning, as data
viewer/battle/                  the 3D battle page
viewer/vendor/                  three.js 0.170.0 (one file, 692 KB) and its licence
```

### 2.2 Files in a run

```
run.json                 the manifest, with "mode": "battle"
arena.json  parts.json   the battlefield and the catalog used
forces.json              what each side built
rounds/round_NNNN.json   the orders, 10 frames a second, the events, the state after
```

A frame holds each machine's position, heading, tilt and turret and gun
angles. Events carry the exact time and place: shots, hits with angle and
thickness, ricochets, what broke, kills. The viewer draws smoothly between
frames. A run without `mode` is a war, so every old run loads as before.

### 2.3 Commands

```powershell
& $env:FRONTLINES_PY -m frontlines battle --seed 42 --a scripted:hunter --b scripted:ambusher
```

`frontlines view` shows battles in the same list of runs.

### 2.4 Rules

The project's rules hold: standard library only, randomness only from the
seed, the same seed and orders give byte-identical files, and a commander sees
only its briefing. Physics runs at 60 fixed steps a second.

## 3. Stages, parts and delegation

Each stage runs in its own session and ends with something to look at and the
owner's go-ahead. Model and effort follow `docs/coordinator.md`; physics and
damage count as combat rules there.

**Stage A: the engine.**

| # | Part | Model / effort |
|---|---|---|
| A1 | Contracts; a quick test of whether `qwen3.5:9b` can build a machine from the parts list | coordinator |
| A2 | Parts and arena | sonnet / medium |
| A3 | Maths and physics | opus / high |
| A4 | Armour and damage (beside A3, against the contract) | opus / high |
| A5 | Crew, orders and scripted commanders | opus / high |
| A6 | Runner, files, command line | sonnet / medium |
| A7 | Fresh review, battle batches, tuning | opus / high; coordinator |

It ends with scripted battles, a text account of one, and the numbers of
section 4.

**Stage B: the 3D viewer.** Machines built from their parts, the battlefield,
smooth playback, shells, hits, smoke and debris, the camera, and a panel
showing the damage inside the selected machine. This is the first stage to
watch, so tuning by eye happens here. (sonnet / medium, then a review.)

**Stage C: AI commanders.** The briefing, building and orders for local models
and Claude, fog in the viewer, and a local model battle as the demo.
(opus / high for the briefing and orders.)

**Later, each with its own plan:** cars and wheels
([built](battle-cars-plan.md)); planes, which need a
flight model and anti-air guns; infantry's rockets and AI commanders who use it ([planned](battle-infantry-plan.md)); larger battles; and fighting the war
game's battles this way.

### 3.1 Findings so far

**Can `qwen3.5:9b` build? Yes, with help** (2026-12-21, thinking off, six
forces per wording, 20 to 45 seconds for most replies):

| Rules text | Legal at once | Legal after one correction |
|---|---|---|
| Sizes given as numbers ("ring up to 2") | 0 of 6 | 3 of 6 |
| Each hull lists the turrets and engines that fit it, each turret its guns | 3 of 6 | 5 of 6 |

The sixth reply ran past its 2,500-token limit in the plan text. For stage C:
list what fits by name, send the rejections back for up to two corrections, cap
the length of `plan` in the schema, and say how much budget is unspent (forces
cost 347 to 956 of 1,000). It also sends engines and side armour with a fixed
gun, which are now ignored, and lists one design several times.

**Balance and length of scripted battles** (2026-12-21, 504 battles, all nine
pairings of the three scripted commanders):

- Ends: destroyed 345, hill 122, stand-off 35, time 2. Sides 247 to 246, 11
  draws. Wins against the other two styles: ambusher 60%, steady 50%, hunter 40%.
- Half the battles are over by round 5. The fight itself is short with four or
  five tanks a side; softer damage hardly changed that (six settings tried).
  Starting further apart (zones 240 m deep, not 340) and seeing less far (500 m,
  not 750) moved the first shot from about 13 to 35 seconds and gives time to
  manoeuvre.
- A tank takes about two penetrating hits. About half of all hits go through.
- Fixed guns were too good at their first price (the ambusher won 79%), so they
  cost 45 more and are easier to see. Armour was nearly free, so it costs twice
  as much.
- A battle takes 3.8 seconds to simulate, 10 at most (eight at once).

**Round length is a setting** (owner, 2026-12-21): `--round-seconds`, 5 to 60,
30 by default. The 8 minutes stay, so shorter rounds mean more orders, and in
stage C more model calls.

**The review of stage A** (2026-12-21) found ten faults; its fixes are in the
numbers above. The main ones: the package did not load on Python 3.11, text or
numbers no file can hold in a model's build stopped the battle or cost the whole
force, and tanks could hardly turn round in a wood ("stuck" fell from 56 to 2 in
60 battles with random forces). Of 28 deliberate breakages of the engine the
tests now catch all but one, which was dead code and is gone. Left open:

- Now and then a route begins with a needless step to the side (10 of 980).
- Tanks that pass close by each other still twitch for a moment in 23 of 60
  scripted battles (38 before the fix).

**Stage B, the viewer** (2026-12-21). The run list opens battles as well as
wars. On the owner's PC (GTX 1070) a battle of 11 machines at 1600 by 900 played
from start to end at 57 frames a second, the slowest hundredth of frames taking
19 ms, with no console message. A battle can be watched while it is played. What
the eye and the recorded movement say, in seeds 15, 53, 63 and 86; nothing in
the engine was changed for it:

- **Twitching:** tanks passing within about 10 m sway a few degrees left and
  right for some seconds (seed 53, a3 at 2:00 to 2:10). It looks like careful
  driving more than a fault.
- **Holding under fire:** this does look odd. A gun or tank told to hold stands
  still while shells keep hitting it. (Tanks fixed after stage B, see below.)
- **A shelling that drags on:** in seed 15 a4 hits the gun b3 with 12
  high-explosive shells in 96 seconds before its crew is out, and nothing else
  happens in the last 50 seconds.
- **First steps to the side:** one in the four battles (seed 86, a5 at 0:30, 34
  degrees off). Not disturbing.
- **Pace:** the approach is calm (25 to 38 km/h), then the fight comes in bursts
  that are easy to miss at 1x from the whole-field view. Half speed, pausing and
  following one machine help.

**The review of stage B** (2026-12-21) ran the viewer's code on 40 battles and 528
designs: no crash, leak or security hole. Fixed: a tree fell late when several
rounds loaded at once, the crew of an exploded gun hung in the air, a draw was
explained with a winner's reason, a live battle's address froze at an old time,
the slider could stop following, and smaller ones. Left open then, in the
engine: when a turret is blown off and a second shell hits it in the same tick, no event
says where that shell ended, so the viewer would draw it flying on for up to 6
seconds (seen in none of the 40 battles).

**Two engine fixes before stage C** (owner, 2026-12-21). A standing crew that is
hit twice within 20 seconds and has nobody to shoot at now falls back out of
sight of where the shells came from. In 180 battles that happened 230 times, and
the machines that sat through four or more such hits fell from 31 to 12, nearly
all of them unable to drive. A second shell at a turret blown off in the same
tick now ends there (`impact`, `gone`). The balance hardly moved over 504
battles: destroyed 351, hill 125, stand-off 26, time 2; sides 243 to 252, 9
draws; ambusher 62%, steady 47%, hunter 40%; half are over in 2:17.

**Stage C, AI commanders** (2026-12-21). Local models play whole battles alone.
In 38 battles (46 forces) and a second set of 12 there was no missed answer and
no default force:

| Commander | Won against the scripted three | Build calls | Median time an answer | Orders refused |
|---|---|---|---|---|
| `gemma4:e4b` | 8 of 12 | 1.9 | 3 s | 0 of 164 |
| `gemma4:12b` | 4 of 6 | 3.0 | 9 s | 0 of 39 |
| `qwen3.5:9b` | 7 of 24 | 2.2 | 7 s | 6 of 434 |

These are few battles, so the win rates are rough. The orders count all
battles, also those between models. The two demos afterwards had more refusals:
in the second, `gemma4:e4b` wrote "move" with a target instead of a place six times.

- **Time:** `qwen3.5:9b` against itself took 1 to 1.5 minutes to build and about 15
  seconds a round for both sides together. A battle took 2 to 3 minutes both at 30
  and at 15 seconds a round (3 to 6 rounds, and 6 to 9). One that goes the full 8
  minutes would take about 5 minutes at 30 seconds and 9 at 15. Two different
  models take 24 seconds a round, because they push each other out of memory.
- **Builds:** giving the reply's grammar only parts that fit together ended the
  illegal designs. What is left are lists with a machine too many: 20 of 26 `qwen`
  builds had nothing refused at the first try, but 2 of 20 `gemma` builds. The
  extra machine is dropped. Forces cost 830 to 900 of 1,000 on average.
- **Wording that mattered:** `fire: hold` was taken for a steady aim, and those
  tanks never fired, so models are offered `never`. A `count` for each design
  replaced listing the same machine several times.
- **Two heavy tanks looked too strong, and are not:** all 17 forces of two machines
  were two heavies, and 12 of them won. The owner left the decision to the
  session, which played 960 battles (40 a pairing) with one scripted commander
  (steady) and different forces. The weights beat each other in a circle: two
  heavies with the 75l win 86% against four mediums, four mediums 92% against eight
  lights, eight lights 65% against the two heavies. Against the three scripted
  forces those heavies win 68%, with the 88 only 42%. So nothing was changed. A
  higher price would hardly matter either: two would still fit the budget.
- **Habits:** nearly every plan is "attack the hill". Models rarely flank or
  use cover, and hardly use houses or woods.

**The review of stage C** (2026-12-21) found eleven things; all are fixed but one.
The main ones: through one side's eyes the viewer drew the order line to where a
hidden enemy really was and named shooters that side had not seen; two battles
started with one id overwrote each other; the cost limit was not looked at within
a build; and commanders were told a few untrue things (no word of draws, orders
"refused" that stood). Nothing hidden was found in a briefing, and 40 battles with
junk answers all finished. Left as it is, because it is the engine's rule: a crew
that fell back ignores the same order sent again. Its commander is told so.

**What a Claude battle would cost** (an estimate from the local models' text
lengths and `prices.json`, with thinking assumed at about 1,500 tokens an answer; no
Claude model has played; the owner allowed a few battles with Haiku and Sonnet, not
Opus for now, and will set up the sign-in first): for both sides, a battle of 5 rounds, about $0.02 with
Haiku 5.5, $0.30 with Sonnet 5.5, $0.55 with Opus 5.5 and $1.10 with Fable 5.2.
A battle of all 16 rounds would be two to three times that. `--max-cost` limits it.

**Played since without a key:** three battles each of Haiku and Sonnet through `claude-code:` on the
owner's plan (2026-12-22; [battle-cars-plan.md](battle-cars-plan.md), section 8). What follows is about battles with
an API key, which nobody has played.

**Still to do: the first Claude battles** (allowed by the owner on 2026-12-21; they
wait until the owner has signed in and says so).

- **Sign-in, by the owner:** install Anthropic's `ant` tool
  (https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart) and run
  `ant auth login` in a terminal of their own. It needs a Claude Console account
  with credit, separate from claude.ai. Setting `ANTHROPIC_API_KEY` in the Windows
  user settings works too. No key or code goes into a chat. If Claude Code warns
  that its own `/login` is expiring or has ended, run `/login` first: otherwise it
  can switch to the new sign-in without asking, which sends the conversation to the
  Console organisation and bills it.
- **Battles:** four with Haiku 5.5 on one side and two with Sonnet 5.5, against
  scripted and local commanders. About $0.35 in all, at most about $1. No Opus for
  now; ask the owner before anything larger.
- **How:** check Sonnet's entry in `prices.json` against the price page (Haiku's was
  checked on 2026-12-21). Give every battle a `--max-cost`. Play one Haiku battle
  first and compare its cost with the estimate. Report the total spent and how the
  play compares with the local models.

## 4. Checks

- **The same everywhere:** one battle's files are byte-identical on Windows and
  Linux in CI, and under two `PYTHONHASHSEED` values.
- **Physics that behaves:** a parked machine stays still, one on a slope holds
  or slides as its grip says, nothing sinks through the ground or gains energy
  from nowhere, and a shell's flight matches a finer calculation.
- **Armour that makes sense:** more angle, thickness or range never makes a hit
  more likely to get through; side and rear shots matter.
- **Batches:** 500 scripted battles with no engine error, no machine off the
  map and few stuck. Reported: length, how battles end, what kills, and
  whether any one build always wins.
- **Speed:** a full 8-minute battle simulates in under 90 seconds.
- **The war game is untouched:** its tests and fixed points do not change.

## 5. Out of scope for the first version

The owner steering machines by hand, sound, weather and night, digging in,
craters that change the ground, repairs in battle, more than two sides, and
online play.
