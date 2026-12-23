# Battle mode: infantry

Status: **approved** (owner, 2026-12-22), with all ten defaults of section 1; the owner left
the details to the coordinator. **Stage 1 (rifle squads in the engine) is built and passed its test**
(2026-12-22; findings and the handoff to stage 2 in section 10). **Stage 2 (rockets, AT rifles, the finished look) is built** (2026-12-23): the rocket test met one
of its two conditions and the owner accepted that (section 13); the AT rifles passed theirs (section 14, with the handoff).

The next addition after cars ([battle-cars-plan.md](battle-cars-plan.md)), chosen by the
owner. Formats and rules go into [battle-contracts.md](battle-contracts.md) before any
code. The numbers for soldiers below are starting points for tuning.

**What it is for.** Each kind of force should have something it fears:

- fixed guns stop tanks (today they do, and nothing answers them);
- **infantry stops fixed guns**: it is hard to see, gets close, and shoots at a crew that
  has only a shield in front;
- tanks stop infantry in the open, with machine guns and high explosive;
- infantry with rockets stops a tank that comes too close to a wood.

**What it looks like.** Small groups of men running from wood to wood ahead of the tanks,
lying down when bullets strike round them, a gun crew ducking behind its shield while the
tanks move, and a rocket from the edge of a wood into the side of a tank that came
alone.

## 0. What was measured first (2026-12-22)

Throwaway scripts on the owner's PC, with the code of commit `c3d6b57`.

**Silencing guns is a job worth having.** `hunter`, `steady` and `raider` against
`ambusher`, 100 battles each, on the same seeds. In each arm some of the four guns were
simply put out at a set time, the ones nearest to the hill first. ± is the 95% range of
the difference between paired battles.

| | attackers win | difference |
|---|---|---|
| as it is | 45.0% | - |
| one gun out at 90 s | 51.7% | +6.7 ± 5.7 |
| two guns out at 90 s | 64.7% | +19.7 ± 5.7 |
| one gun out at 150 s | 51.0% | +6.0 ± 3.4 |
| two guns out at 150 s | 54.3% | +9.3 ± 3.8 |
| all four out from the start | 94.7% | +49.7 ± 6.2 |

- Guns made 62% of the attackers' losses. For comparison, telling the `raider` where every
  enemy stands gained +1.7 ± 5.7: **knowing is worth little, silencing is worth much.**
- This is a ceiling, not a forecast: nobody paid for the help, and it always worked.
- Early help counts most. The `raider`, who waits, still gains +18 from two guns at 150 s; the
  others attack before that.

**Men on foot are slow for these battles.** The median battle lasts 150 s, over all pairings
of the four scripted commanders.

| Start | to the hill's edge | to 100 m from the nearest gun |
|---|---|---|
| the usual start line | 114 s at a jog (2.5 m/s) | 221 s |
| the front edge of the zone | 89 s | 198 s |
| 140 m ahead of the zone | 33 s | 146 s |

From today's start zone infantry would arrive when half the battles are over. So it
must start further forward, or ride (choice 3).

**The land.** Over 200 battlefields there are 5.5 woods and 4.6 houses on average, 1.4 woods and 0.8 houses
within 200 m of the hill. Only 1.3 of the ambusher's 4 guns stand in a wood.

**What it costs to run.** 48 battles, 10.5 machines each:

| | today | with infantry |
|---|---|---|
| engine time for a minute of battle | 1.2 s (most 1.9) | 64 moving men add about 0.5 s, 128 about 1.1 s. Shooting and deciding are not in that; about twice as much is expected |
| files for a minute of battle | 422 kB, of it 379 kB frames | about 35 kB for a squad of 8 at 5 frames a second, as much as one machine at 10 |
| drawing one picture (GTX 1070, 1600 x 773) | 4.7 ms whole field, 3.5 ms close | 128 more men: +0.2 ms. A picture has 16.7 ms |

- **A quarter to a third of the engine's time is waste:** the drivers' route grid is worked
  out again every round (about 0.13 s each for tracks and for wheels), though it depends only on the
  battlefield and the catalog. Keeping it between rounds changes no result and should pay
  for most of the infantry.
- **The shield fault does not matter today.** With it mended the attackers won 41.4%
  instead of 43.1% (360 battles each, -1.7 ± 2.0), and the guns lost were the same (659 and
  661).

## 1. The choices that shape how it feels to watch

All ten defaults were chosen (2026-12-22).

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **Squads or single men** | You order a **squad**; the engine moves each man by himself. Each has his place, his cover and his wounds, but the squad decides and shoots as one. | The squad as one block with a strength number. Cheaper, and dull to look at. Orders to single men: far too many for a commander. |
| 2 | **Which squads** | Two. **Rifle squad:** 8 men, one with a light machine gun; against gun crews and other infantry. **Rocket squad:** 6 men, two with rocket launchers that go through about 110 mm within 100 m; against tanks. | Also a mortar team, which shells what others see. Powerful against guns and good to watch, but it needs shells that fly over hills. Better later. **Added by the owner (2026-12-22):** an AT rifle squad as a third choice, 8 men, two of them with AT rifles; "obviously not every squad should get them". And every rocket launcher and AT rifle is worked by a team of two, a gunner and an assistant who loads and takes over. |
| 3 | **Where they start** | Up to **140 m ahead** of the side's zone, as if they had walked there before dawn. They are then in the fight from the first minute. | Riding on tanks and jumping off. Lovely to watch and a good later step, but it needs new orders and much more code. Or both sides start as today, and infantry mostly comes too late. |
| 4 | **The hill** | A squad on the hill **stops the enemy's clock**, unless it is pinned down. Only tanks and cars can run your own clock. | Squads count like tanks. Then the cheapest way to win is to send men to lie on the hill. |
| 5 | **Tanks against men** | Every tank and car turret has a **machine gun, at no cost**, which it uses only on men. Fixed guns have none; that is their weakness. | A machine gun as a part to buy. One more choice for small models, and those who forget it are helpless. |
| 6 | **Under fire** | Men who are shot at **lie down and are pinned**: they stop, crawl or shoot less, and recover in some 10 to 20 seconds. Gun crews and crews in open turrets under rifle fire work at half speed. | Only losses count. Simpler, but squads would walk on through machine-gun fire. |
| 7 | **Houses** | Men use them as walls to hide behind, and do not go in. | Men can occupy a house and shoot from it. Good to watch, but houses near the hill are rare (0.8 a battlefield) and it needs rules of its own. Later. |
| 8 | **Size and price** | A squad counts as one of the 8 units and costs about 55 (rifles) or 65 (rockets) of the 1,000 points. Commanders often leave 100 to 170 points unspent, which now buys something. | Squads on top of the 8 machines. That belongs to "larger battles". |
| 9 | **How casualties look** | Men fall and lie still. No blood. | Men who are hit simply disappear. |
| 10 | **The shield fault** | Leave it for shells from tanks and guns, so old battles stay the same; the new weapons get it right from the start. | Mend it for all. It changes battles without infantry, and the measurement above shows no gain. |

**Risks.**

1. **Infantry may be decoration**, as scouting was against an enemy who waits. So the
   first stage ends with a test of its job (section 6) and a stop if it fails.
2. **Or be too good:** squads in every wood that nobody can dig out, and battles that drag on.
   The checks look at the length and at battles that end by the clock.
3. **Men who look silly:** running in place, bunching up, standing in the open under fire. The
   checks count some of this; the rest needs the eye.
4. **More to read for small models:** two squads and a rule about where they start. No new
   order is added.

**Cost.** None for scripted and local battles. A few short battles with Haiku or Sonnet on
the owner's plan at the end of stage 3.

## 2. The rules, in outline

### 2.1 Building

A design with `"hull": "squad"` and a `weapon`, `rifles` or `rockets`, and nothing else:
`{"name": "Grenadiers", "hull": "squad", "weapon": "rifles"}`. Parts sent with it are
ignored, as they are for a fixed gun. In `force` a squad is like any other entry, with `count` and `at`.
Its id is the next one (`a5`), its place may be up to `squads.ahead` metres in front of the
zone, and it takes part in the budget, the 8 units and "what is left at the end".

### 2.2 Moving and cover

- Men decide and move ten times a second: a jog in cover, a run in the open, a crawl when
  pinned. They keep 3 to 5 m apart, go round houses and out of the way of vehicles, and
  never hold a vehicle up. A vehicle that drives over a man who cannot get away hurts him.
- The squad follows a route of its own kind: men take slopes and woods easily and prefer
  woods to open ground.
- A squad that stops spreads out over the best cover within about 25 m: in a wood, behind a
  house or a wreck, behind a crest. In the open they lie down.
- What protects a man: lying down, trees, and anything solid between him and the shot.

### 2.3 Seeing

- A squad looks with open eyes, like an open turret, from its leader's place.
- It shows from much less far than a machine: about 125 m when it lies in the open, 50 m in a
  wood; more when it moves or shoots, as for machines. A gun hidden in a wood shows at 150 m,
  so a squad in a wood can watch it without being seen.
- What a squad sees its side knows at once, and the other way round, as now.

### 2.4 Fighting

- **Rifles and machine guns** are worked out by dice once a second, not bullet by
  bullet: the range, whether the target lies down, its cover, whether the shooters are
  pinned, and a free line between them. They reach about 300 m and are good within 150 m.
  They hurt men, gun crews and the crews of open turrets, **not through a shield or a wall**: from
  the front a gun crew can only be made to duck, from the side or behind it is hit. They do nothing to
  a closed tank.
- **Rockets** are real shells in the existing physics: slow, with much drop, so only
  dangerous within about 100 m. They go through the same thickness at any range, about
  110 mm: any side or rear, and light tanks from the front, but no good sloped front. Eight a squad.
- **High explosive** from tanks and guns hurts men within its burst, less when they lie
  down.
- **Tank machine guns** fire at men within about 400 m when the gunner has no tank or gun
  worth a shell. The turret points one way: it is the machine gun or the gun, not both.
- A man is `ok`, `hurt` (slower, shoots less) or `down`. A squad with fewer than 3 men
  left, or that loses half its men while pinned, gives up the fight: `abandoned`, like a crew that
  bails out.

### 2.5 Orders

The same six, and no new one:

| Order | What a squad does |
|---|---|
| `move`, `retreat` | goes there by the most covered way |
| `attack` | goes through cover to where its weapon works: rifles to the side of a gun, rockets to the side of a tank; part of the squad shoots while the rest runs |
| `hold` | takes the best cover near by and shoots at what comes; `face` says where to look |
| `cover` | goes out of sight |
| `scout` | as now, and squads are the best at it |

A squad that is hit and has nobody to shoot at falls back, as a tank does.

### 2.6 What tanks, cars and guns do about infantry

- Gunners know squads as targets: machine gun, or high explosive when it is worth a
  shell. A tank or a gun within range comes first, but not before rockets within 120 m.
- A tank sent after a squad stops at machine-gun range instead of driving into the wood.
  Tanks do not drive close past a wood in which they know of rockets, if there is a way round.
- Cars that scout also back off from squads that notice them.

## 3. How it is built

- **Squads live beside the machines, not among them:** `World.squads`, a new module
  `foot.py` (deciding, moving, shooting) and a `Squad` with its men. The code for machines
  meets them at a few places: sight, the choice of a target, bursts, the hill, the end of the battle,
  orders and the view.
- **Battles without squads stay byte-identical.** This follows from five rules, to be
  pinned in the contracts:
  1. no new field in `Machine`, `Shell`, `Spec` or in the catalog's existing parts, because all of
     those are written to the files. Turret machine guns and squads get tables of their own;
  2. the state, the frames and the events gain keys only when there is a squad;
  3. infantry draws from its own random streams (`battle:foot`, `battle:fire`);
  4. the scripted `hunter`, `ambusher`, `steady` and `raider` keep their forces and orders (**changed by the owner on
     2026-12-22:** after stage 2 they get squads of their own, as a step by itself; see "For the step after stage 2" in section 13);
  5. an old catalog without the new tables means no infantry, so old battles load and go on.

  As with cars, only the saved parts list (`parts.json`) of a new battle differs.
- **Deterministic everywhere:** only `battle/maths.py`, no `sum`, `**` or sets, and men in a
  fixed order. Tuning and prices are in `battle.json`.
- **Files:** a round gets `men`: `{"t0", "dt": 0.2, "ids", "poses"}`, for each man x, y (0.1 m) and
  what he is doing (standing, running, kneeling, lying, down). The height comes from the ground.
  Shooting is one `burst` event a second for each squad or machine gun that shoots, not one
  a bullet.
- **Viewer:** all men of a side are drawn in one go. The figure exists already (the crews
  that run from a wreck); it gets poses, tracers and a panel that shows the squad man by man.
  One-sided views hide squads the side does not see.

## 4. Commanders

- **A fifth scripted commander, `combined`:** three medium tanks, two rifle squads and two
  rocket squads (about 970 points). The rifles go through the woods for known or likely guns
  while the tanks wait; the tanks come when the guns are busy or out, or after a set time;
  the rockets go to the woods beside the hill. This is the plan the `raider` lacked.
- **AI commanders' briefing:** the two squads in the parts list with their price, one example force
  with squads, where they may start, and short advice made of measured numbers: what they are
  good against and what kills them. Squads in the orders text have their men left, whether they are pinned,
  and what is near. As with cars, a catalog without squads gives today's text
  word for word.
- **Reply form:** a squad's design has only its name and its weapon, so a small model
  cannot fill in a wrong part.

## 5. Stages

Each runs in its own session, starts from this file and the contracts, and ends with its
findings and a handoff here, and a battle to watch. The next stage starts when the stage has
passed its checks and the coordinator has gone over it; a failed test, or anything that would
change a choice in section 1, goes to the owner first.

**Stage 1: rifle squads in the engine.** The question: do they silence guns, and does it win
battles?

| # | Part | Model / effort |
|---|---|---|
| 1a | Contracts; record the fixed point (hashes of 108 battles) before any change; keep the route grids between rounds | coordinator |
| 1b | Building: the catalog tables, designs, the forward start, orders and the general schemas | sonnet / medium |
| 1c | `foot.py`: moving, cover, pinning; seeing and being seen | opus / high |
| 1d | Rifle and machine-gun fire, bursts on men, ducking crews, turret machine guns, how the machines' crews treat squads | opus / high |
| 1e | `combined`, with rifle squads only at first | opus / high |
| 1f | A plain picture: men that move, lie and fall, and lines for bursts | sonnet / medium |
| 1g | Fresh review, batches, tuning | opus / high; coordinator |

1c comes before 1d; 1b and 1f can run beside them. **If rifle squads do not pass the
test in section 6 after tuning, the stage ends with a report to the owner and stage 2
does not start.**

**Stage 2: rockets, and the look.** Rocket squads and how tanks deal with them (opus / high),
`combined` complete, the finished figures, tracers and squad panel (sonnet / medium), a
fresh review, balance over all five commanders, and the frame rate measured in a real battle.
**Last, after the rockets have had their test: the AT rifle squad** (the owner's decision, 2026-12-22), with a small test of
its own against cars. Failing that one does not fail the stage.

**Stage 3: AI commanders.** The briefing (opus / high), the fitted form, `--no-infantry` in
`tools/battle/play.py`, infantry in `report.py` (sonnet / medium), local models with and
without squads on offer, and then a few short battles with Haiku and Sonnet on the owner's plan.

## 6. Checks

**The same as before.** 108 battles without squads, a third of them with random builds, give
the same bytes as commit `c3d6b57` in every file but `parts.json`. A few of them go into the test suite.
Battles with squads are byte-identical in CI on Windows and Linux with Python 3.11 and 3.15,
and when taken up from any round.

**Does it do its job?** Decided before tuning, and measured on seeds not used for tuning, at
least 480 paired battles an arm (good to about 5 or 6 points):

| Arm | What it tells |
|---|---|
| `combined` | - |
| the same tanks, with the squads' points spent on machines | whether infantry is worth its price |
| `combined`, with the squads told to sit still | whether *using* them matters, not just owning them |

- **Pass for stage 1:** against `ambusher`, rifle squads win clearly more often than both other
  arms (the 95% range of the difference lies above 0), and fewer tanks are lost to fixed guns.
- **Counted in every battle:** guns put out or kept ducking for 10 s or more by squads,
  hidden enemies first seen by a squad, tanks lost to rockets, seconds the enemy's clock was
  stopped, and what each squad died of.

**Not too good, not too dull.**

- No commander wins more than 60 to 65% over all others, and a force of squads alone usually
  loses.
- The median battle stays under 3 minutes, and no more than 5 battles in 100 end by the time limit
  (2 of 504 did before).
- Men: nobody inside a house or off the field, no squad stuck, nobody standing upright under
  fire for more than a few seconds.

**Speed.** With four squads on the field at most 2 s of engine time a minute of battle, a battle's files
under twice today's size, and 60 pictures a second on the owner's PC.

**AI commanders** (stage 3), in the same arms as for cars: whether builds stay legal, how
often squads are bought and sent after guns, guns silenced, and wins. With cars the models
bought and scouted more but won no more often, so **buying squads is not success**; silencing guns
and winning is.

## 7. Not in this step

Mortars, riding on tanks, trucks and half-tracks, going into houses, digging in, mines,
smoke, hand-to-hand fighting, crews of wrecks who fight on, medics, squads that man an
abandoned gun, and more than 8 units a side.

## 8. Handoff

To stage 1: read this file, the contracts (sections 1, 3, 6 to 9) and the code
of `sight.py`, `crew.py` (`choose`, `look`, `pace`), `damage.py` (`_blast`) and `sim.py`.
Things found while planning:

- `crew.py` and `sim.py` look up everything in `World.known`, and `Shell.by`, in
  `World.machines`: `splash`, `look`, `close_in`, `view_of`. Those are the places where a
  squad's id would crash.
- `make_spec`'s result is written to `forces.json` with whole catalog entries (hence rule 1 of
  section 3).
- `sim._stand_off` ends a battle when no machine can drive; squads that can walk count as
  able to move there. A side that has only squads left still fights on.
- `World.physics` is emptied after every round, which is why the grids are rebuilt. They may be
  kept, but nothing that depends on the state may.

## 9. The test of stage 1, fixed before any tuning (2026-12-22)

Written before the infantry code. Section 6 says what has to be shown; this says exactly how.

- **Enemy:** `ambusher`, unchanged. **The attacker**, `combined`, in stage 1: three `Hunter` tanks
  (242 points each) and four rifle squads, two of them in the place the rocket squads will take.
- **Arms**, each the same commander on the same battlefields:

| Arm | Force | Orders |
|---|---|---|
| `combined` | 3 tanks, 4 rifle squads (946 points at 55 a squad) | as written |
| `machines` | 3 tanks, and a fourth in place of the squads (968) | the same plan for the tanks, waiting time included |
| `machines_now` | the same four tanks | the tanks do not wait for anybody |
| `still` | as `combined` | the squads hold where they start; the tanks as in `combined` |

  `machines_now` is stricter than section 6: tanks that wait for squads they do not have
  would be a poor comparison.
- **Added before the test was run** (it decides nothing): a fifth arm, `machines_late`, four tanks that
  wait 3.5 minutes at most instead of 1.5. Part 1e found that they do best so, and that infantry's
  lead over them in wins is smaller then.
- **Seeds:** tuning on 20001 to 20999. The test on 30001 to 30240, each from both sides: 480
  battles an arm. Nothing of the test's seeds is looked at before the tuning is finished.
- **Pass:** `combined` wins more often than each of the other three arms, with the 95% range of the paired
  difference above 0 (a draw counts as half a win for both), and loses fewer tanks to fixed guns a battle
  than each of them, again with the range below 0.
- If the test is run again after a further change, the later one uses new seeds (31001 to 31240) and both are
  reported.

## 10. Stage 1: findings and handoff to stage 2 (2026-12-22)

### The test: passed

Section 9's test, played once, on the frozen rules of commit `2ae4008`: 480 battles an arm against `ambusher`.

| Arm | Wins | Tanks lost to guns, a battle | Guns put out | Median length |
|---|---|---|---|---|
| `combined` | 94.2% | 0.27 | 1.31 (1.04 by squads) | 198 s |
| `machines` | 83.0% | 0.89 | 0.41 | 236 s |
| `machines_now` | 88.9% | 0.91 | 0.57 | 172 s |
| `still` | 74.1% | 0.71 | 0.33 | 243 s |
| `machines_late` (decides nothing) | 89.2% | 0.61 | 0.45 | 289 s |

| `combined` minus | Wins, points (95% range) | Tanks lost to guns |
|---|---|---|
| `machines` | +11.1 ± 3.8 | -0.63 ± 0.08 |
| `machines_now` | +5.3 ± 3.6 | -0.65 ± 0.09 |
| `still` | +20.1 ± 4.3 | -0.44 ± 0.08 |
| `machines_late` | +5.0 ± 3.3 | -0.35 ± 0.07 |

Taking both battles on a seed as one observation gives the same ranges to within 0.3 points.

**How to read it.** That squads save tanks from guns, and that using them beats owning them, is clear in
every comparison made. The lead in wins is smaller, and depends on how the tanks are led:
against tanks that wait as long as suits them it is about 5 points, and the longest wait of `combined` (90 s) was
picked on tuning seeds because it did best there. `ambusher` was already losing to good tank play (four
tanks win 83 to 89%), so there was little left to win.

In a battle the four squads also made 2.1 guns duck for 10 s or more and were the ones to spot an enemy 9.9 times.
1.3 of them were lost: 71% to turret machine guns, 26% to fixed guns' shells, 3% to tanks' shells.

**Repeated by the coordinator** on seeds 32001 to 32080 (160 battles an arm, the same code): `combined` won 96.9%, `machines`
88.4% and `machines_now` 87.8%. The leads are +8.4 ± 5.5 and +9.1 ± 5.6 points, with 0.71 ± 0.15 and 0.66 ± 0.16 fewer tanks
lost to guns a battle. These seeds are used up too.

### The other checks of section 6 (tuning seeds)

| Check | Limit | Measured |
|---|---|---|
| Best commander against all others (600 battles) | 60 to 65% | `combined` 58 ± 6; raider 54, steady 54, hunter 45, ambusher 40 |
| Squads alone | usually lose | 0 of 160 won |
| Median battle; ended by time | 180 s; 5% | 169 s; 1.3% |
| Engine time a minute of battle, four squads | 2 s | 1.0 to 1.2 s (0.8 to 1.1 without) |
| Files a minute of battle | twice as much | 1.3 times |
| Men in houses, off the field, jumping | none | none in 49 battles with random orders |
| Upright in poor cover under fire | a few seconds | 1% of the time under fire |
| Without squads the same as `c3d6b57` | 108 of 108 | 108 of 108 |
| Drawing a picture, `runs/battle-rifles-against-guns`, 1600 x 773 (measured afterwards by the coordinator) | 16.7 ms (60 a second) | whole field 4.1 ms, close to a squad 2.2 ms; the slowest hundredth 8.5 and 2.9 |

### What was built differently from the plan

- Fire is a file of its own, `smallarms.py`; `foot.py` has moving, cover and nerves.
- A squad on the hill **stops** the enemy's clock and does not set it back; pinned, it does not even do that.
- `combined` has four rifle squads until the rocket squads take two of the places.
- The test got stricter: `machines_now`, tanks that wait for nobody, had to be beaten too.
- Tanks sent at a squad they do not see go and look for it, as near as 25 m and into the wood. Without rockets that
  costs them nothing. **With rockets it is the thing to change first.**

### What the review changed

A fresh reviewer found no crash and nothing that depends on chance or on where a battle is taken up. Fixed: tanks
that stood for minutes before a wood with an unseen squad in it (26 of 60 such squads were beaten, now 58);
squads held down by fire that passed over them; HE beside the own men; the first squad's head start; the name of an
unseen squad in the viewer. Seven of its deliberate faults had passed the tests: six are caught now, one
(a route's stuck timer after a pin) is not.

### Known weak spots

- **`ambusher` wins 5% against `combined`.** Rockets will not help it; squads of its own to guard the guns would.
- **A squad caught in the open by a turret machine gun within 200 m is lost** (every time in 150 tries on flat ground, in about half a minute). Half
  of all pins end so. Tuning was not needed for the limits, so this was left; if it looks bad in play,
  `small_arms.turret_mg.weight` is the number.
- A pin lasts 23 s at the median and up to 70 s, longer than the 10 to 20 s planned, because the fire goes on.
- A squad shooting at a gun does not fall back from a tank that shoots at it, and a scouting squad that is hit may stay.
- Machine guns do more against men in cover than planned: a quarter to a fifth of the harm in the open, not a sixth to a tenth.
- Side a won 96% and side b 92% of the test's battles as `combined`: at the edge of chance, worth a look in a larger batch.
- From far off men are specks, and only their labels tell where they are.
- One of CI's four jobs takes up to 10 of its 15 minutes: do not add many more whole battles to the suite.

### For stage 2

1. Start from section 5 (stage 2) and contracts section 12. `fixed.py` must stay at 108 of 108.
2. The rocket squad is a second entry in `squads.weapons` of `battle.json`; `combined` then has two of each. Write its
   rules into the contracts first, and fix its test before tuning, as in section 9. Seeds 30001 to 30240 are used up.
3. Look again at `chase` in `crew.py` (`stand_off`, `quarry`), and at the `hunter`, `steady` and `raider` pairs, where
   rifles do nothing to closed tanks today.
4. The frame rate is measured (table above). Measure it again with the finished figures, with nothing else on the GPU.
5. The fingerprint of a battle with squads in `test_battle_runner.py` changes with every rule: put the new one there.

**To watch:** `runs/battle-rifles-against-guns` (seed 20246, `combined` against `ambusher`, 4:03; runs are not in
git, so `python -m frontlines battle --seed 20246 --a scripted:combined --b scripted:ambusher` plays it again).
The squads open fire at 2:01; all four guns fall by 3:42, three of them to rifles.

## 11. The test of stage 2, fixed before any tuning (2026-12-22)

Written before the rocket code. The questions: do rocket squads stop tanks, are they worth their price against a tank
and against rifle squads, and does *using* them win battles.

- **Enemies:** `hunter`, `steady` and `raider`, unchanged but for what 12.11 of the contracts gives every crew. They count together, a third
  each. **The attacker**, `combined`: three `Hunter` tanks, two rifle squads and two rocket squads.
- **Arms**, each on the same battlefields:

| Arm | Force | Orders |
|---|---|---|
| `combined` | 3 tanks, 2 rifle squads, 2 rocket squads | as written |
| `rifles` | 3 tanks, 4 rifle squads | the same, the rifles in the rocket squads' places and with their orders |
| `rifles_only` | the same | the plan of stage 1, which was made for four rifle squads |
| `machines` | 3 tanks, and a fourth in place of the squads | the same plan for the tanks, waiting time included |
| `machines_now` | the same four tanks | the tanks wait for nobody |
| `still` | as `combined` | the rocket squads hold where they start; tanks and rifles as in `combined` |

- **Seeds:** tuning on 20001 to 20999. The test on 33001 to 33080, each from both sides against each of the three: 480 battles an arm.
  Nothing of them is looked at before the tuning is finished and the rules are frozen and committed.
- **Pass:** all of
  1. `combined` wins more often than each of the other five arms, with the 95% range of the paired difference above 0 (a draw is half
     a win), all three enemies taken together;
  2. rockets put out at least 0.5 enemy machines a battle, the lower end of the 95% range counting. The two squads
     cost 130 points, about half a `Hunter`.
- **Reported, deciding nothing:** each enemy by itself; the same arms against `ambusher` on the same seeds, where two rifle squads fewer go for
  the guns; own tanks lost; rockets fired, hits and what they did; what rocket squads were lost to; and the ranges with all battles on
  one seed taken as one observation.
- **What may be tuned:** the numbers of `squads.weapons.rockets`, `small_arms.rocket` and `small_arms.chase`, how crews treat
  rockets, and the orders of `combined`. Not the enemies' plans, nor this test. A rocket squad costs 65 points or more.
- **Added the same day, before anything was tuned or played:** the owner's teams of two at each launcher. The test did not change.
- If the test is run again after a further change, the later one uses seeds 34001 to 34080 and both are reported.
- **Changed before it was played (2026-12-22), as part of a lighter process the owner agreed to:** seeds 33001 to 33025, each from both sides
  against each of the three: 150 battles an arm instead of 480. Arms and pass rule are the same. Ranges will be ten points wide or more.
  Seeds 33026 to 33080 stay unused. If it fails, that is reported, without another round of tuning.
- **Corrected before it was played:** the tanks of `machines` and `machines_now` follow the plan that `combined` has now (they wait 90 m behind the hill, not
  150 as in stage 1), as the table above says they should. That makes the test harder.

### Are crews too timid towards rockets? Measured before the freeze

Tuning seeds 20701 to 20754, both sides, the three enemies: 324 battles an arm, the same battlefields. "Blind" crews take no notice of rockets.

| | Crews as first built | Blind crews | Difference |
|---|---|---|---|
| Tank side wins | 19% | 23% | -3.5 +- 6.2 points |
| `hunter` wins | 19% | 29% | -9.7 +- 10.2 points |
| Ended by time | 6.8% | 1.5% | +5.2 +- 3.1 points |

**Corrected:** this table first (commit `fc26254`) had a row "put out by rockets", 0.53 against 1.35 a battle. Both were too high: the script behind it counted a tank
twice when its crew left it and it burnt out later. The row is gone. `arms.py`, which plays the tests, counts a tank once; so do all other figures here.

An earlier run of 40 battles had `hunter` at 16% against 40%; most of that was chance. The battles that end by time are real, and over the limit of 5%.

**What was changed, in two rounds of tuning:** (1) rocket squads that wait for a moment to cross accept more risk after a while; crews keep 85 m
from rockets they know of (120 before), and forget them after 60 s (120 before). (2) A rocket is reloaded in 8 s (10 before) and has a
charge of 88 mm (75 before), which makes more splinters behind the plate; what it gets through stays 110 mm.

| Fresh tuning seeds, 150 battles each | Ended by time | Put out by rockets, a battle | `combined` wins |
|---|---|---|---|
| After round 1, seeds 20801 to 20825 | 1.3% | 0.51 +- 0.11 | 81% |
| After round 1, seeds 20826 to 20850 | 6.0% | | 79% |
| After round 2, seeds 20826 to 20850 | 4.0% | 0.74 +- 0.12 | 78% |

**Known flaw:** crews are probably still somewhat too timid. On seeds 20826 to 20850, after round 1, blind crews won 11.3 +- 8.9 points more often than
the crews as built. That was not tuned any further.

### Found and mended before the test: `attack` on a standing tank

Rocket squads sent at a standing tank almost never fired. The ground was not the reason (a covered way to a firing place existed in 119 of
120 tries): squads thought they were seen from much too far off and stayed put, and watched the empty place when the tank had moved
away. Rockets and what tanks see were not changed. 72 tries of 210 s a row, tuning seeds:

| Standing tank | Got a shot off, before | After | Tank out, after | Squad gone, after |
|---|---|---|---|---|
| Cover within 80 m of it, watches their way | 8% | 36% | 7 | 10 |
| Cover within 80 m of it, looks elsewhere | 19% | 53% | 15 | 9 |
| No cover within 120 m, watches their way | 0% | 8% | 1 | 7 |
| No cover within 120 m, looks elsewhere | 0% | 4% | 0 | 7 |
| Busy with another tank, watches their way | 38% | 78% | 41 | 5 |
| Busy with another tank, looks elsewhere | 32% | 86% | 44 | 6 |

**Known limit, for stage 3's briefing:** an attack on a standing tank without cover near it costs far more squads than tanks (14 against
1 in 144 tries). A commander should order it only where there is cover within about 80 m of the tank, best while another machine keeps
the tank busy. Attacks on moving tanks were not measured.

## 12. The small test of the AT rifle squad, fixed before any code (2026-12-22)

It decides whether the squad stays in the catalog, not whether stage 2 has passed. The question: does it do something to cars that rifles do not?

- **Enemy:** `raider`, who brings cars. **Arms**, on the same battlefields: `combined` as it is after the rocket test; `at_rifles`, the same with
  AT rifle squads in the rocket squads' places and with their orders; `rifles`, the same with rifle squads there.
- **Seeds:** tuning on 20001 to 20999, at most two rounds; the test on 35001 to 35060, both sides, 120 battles an arm. (Was 35001 to 35120;
  changed before any code, with the lighter process of 2026-12-22.)
- **It stays** if (1) the men of those two squads put out or stop more enemy machines a battle in `at_rifles` than in `rifles`, with the 95%
  range of the paired difference above 0, and (2) `at_rifles` does not win less often than `rifles` by the plain difference.
- **Reported:** wins against `combined`; cars and tanks put out, by whom; shots, hits, what was hit; the same arms against `hunter`, where
  it should do little.
- **May be tuned:** its price (57 to 65 points), `small_arms.at_rifle`, how its gunners choose. Not the plans of the commanders.

## 13. Stage 2: the result of the test (2026-12-22)

### The test: failed on one of its two conditions

Section 11's test, played once, on the frozen rules of commit `9b9eb83`: 150 battles an arm, seeds 33001 to 33025, `hunter`, `steady` and `raider`
together.

1. **`combined` wins more often than each other arm: met.** Each range lies above 0.
2. **Rockets put out at least 0.5 machines a battle, the lower end of the range counting: not met.** 0.54 ± 0.12, so the lower end is 0.42.

| Arm | Wins | `combined` minus this arm (95% range) | Own tanks lost | Median | Ended by time |
|---|---|---|---|---|---|
| `combined` | 82.7% | - | 1.13 | 164 s | 6.0% |
| `machines_now` | 70.7% | +12.0 ± 9.8 | 2.00 | 120 s | 0% |
| `machines` | 64.3% | +18.3 ± 9.7 | 2.23 | 146 s | 0.7% |
| `rifles_only` | 54.7% | +28.0 ± 10.5 | 1.79 | 181 s | 4.7% |
| `rifles` | 53.3% | +29.3 ± 9.6 | 1.77 | 172 s | 1.3% |
| `still` | 51.3% | +31.3 ± 9.5 | 1.85 | 180 s | 6.0% |

With all battles on one seed taken as one observation the ranges are 7.6 to 10.6 points, and ± 0.15 for the rockets; no result changes.

**How to read it.** Using rocket squads wins battles: with rifles in the same hands and the same orders `combined` wins 29 points less, and with the rocket squads told
to sit still 31 less. How many tanks they put out themselves is about what was asked for, but not shown to be: tuning seeds gave
0.74 ± 0.12 for the same rules, the test 0.54 ± 0.12. The best of several settings picked on one set of seeds looks better there than it is.
Both conditions were planned for 480 battles an arm. With 150, a true value of about 0.62 is needed to have an even chance on the second.

| Enemy (50 battles) | `combined` wins | Minus `machines_now` | Put out by rockets |
|---|---|---|---|
| `hunter` | 86% | +32 ± 17 | 0.66 ± 0.21 |
| `steady` | 84% | +12 ± 16 | 0.52 ± 0.22 |
| `raider` | 78% | -8 ± 17 | 0.44 ± 0.18 |
| `ambusher` (decides nothing) | 96% | -2 ± 7 | 0.26 ± 0.12 |

In a battle the two squads fired 4.9 rockets, 2.6 hit and 1.45 got through. 0.55 rocket squads were lost, 96% of them to turret machine guns. In 88 of 150
battles rockets put out nothing, in 46 one machine, in 16 two or three.

### The other checks of section 6

| Check | Limit | Measured |
|---|---|---|
| Best commander against all others (300 battles, seeds 20851 to 20865) | 60 to 65% | **`combined` 91 ± 5: far over.** raider 47, ambusher 44, steady 37, hunter 32 |
| Squads alone (80 battles) | usually lose | won 9%: 20% against `steady`, 10% `ambusher`, 5% `hunter`, 0% `raider` |
| Median battle | 180 s | 164 s |
| Ended by time | 5% | 6.0% in the test, 1.3% to 6.0% on tuning seeds, 1.3% over all pairs of commanders |
| Engine time a minute of battle, four squads | 2 s | 1.33 s |
| Drawing a picture, `runs/battle-rockets-against-tanks`, 1500 x 850 | 16.7 ms | whole field 3.9 ms, close to a squad 2.9 ms; the slowest hundredth 4.6 and 3.9 |
| Files a minute of battle | twice as much | 1.2 times those of `machines` |
| Without squads the same as `c3d6b57` | 108 of 108 | 108 of 108 |

**`combined` is too good.** It beats every other commander at least four times in five. It is the only one with infantry, and its tanks are the ones that
won 71% without it.

### What was decided on it

The owner decided on 2026-12-22: the rockets stay as they are in `9b9eb83`, with the missed condition accepted; and against the lead of `combined`
the other four scripted commanders get infantry too, in a step of its own.

### For the step after stage 2: squads for the other four commanders

- **`fixed.py` plays exactly those four** (and random builds) without squads against files of `c3d6b57`. Their present forces and orders have to be kept for it, for
  example as an option of `ScriptedCommander` that `fixed.py` sets, before anything else is changed. The same holds for the first fingerprint
  in `tests/test_battle_runner.py` (`hunter` against `steady`), and for old runs: a run's manifest names only the strategy.
- **The tests of stages 1 and 2 were played against those forces.** `arms.py` needs the old ones as opponents to repeat them.
- **Points:** a squad costs 55 to 65 of 1,000, and a force has at most 8 units. Look first at what each leaves unspent; a tank less for squads is
  a new commander.
- **Where each would gain most:** `ambusher` lost all 30 of its battles against `combined`: rifle squads near its guns, to stop those who come for them.
  `steady` and `hunter` bunch up on the hill, where rockets from its sides reach them: a rifle squad ahead finds rocket squads first. `raider` is the
  closest already (20%).
- **What helps the squads of `combined`:** starting 130 m ahead, lying in ambush on both sides of the hill, going only for tanks that stand; see `_rockets` and `_ambushes` in
  `commanders.py`. Its tanks matter as much: the same tanks without any squads win 71%.
- **Measure** with `arms.py balance`: 300 battles gave +-5 to 9 points. The limit is 60 to 65% for the best.

## 14. The AT rifle squad, and the end of stage 2 (2026-12-23)

### Its small test: passed

Section 12's test, played once, on frozen rules (the commit "the AT rifle squad, frozen for its small test"), after two rounds of tuning: 120 battles an arm against `raider`, seeds 35001
to 35060. "Stopped" counts a machine that the two squads put out, or whose track, wheel, engine, ring or gun they broke.

1. **The two squads stop more machines than rifles would: met.** +2.05 ± 0.19 a battle; put out for good +1.22 ± 0.18.
2. **`at_rifles` does not win less often than `rifles`: met.** +6.7 ± 12.9 points: not worse is shown, better is not.

| Against `raider` | Wins | Stopped a battle | Cars / tanks | Put out | Squads lost, of the two |
|---|---|---|---|---|---|
| `at_rifles` | 58.3% | 2.15 ± 0.18 | 1.53 / 0.62 | 1.32 | 0.80 |
| `combined` (rockets) | 80.0% | 0.94 ± 0.18 | 0.32 / 0.62 | 0.57 | 0.64 |
| `rifles` | 51.7% | 0.10 ± 0.05 | 0.10 / 0 | 0.10 | 1.07 |

| Against `hunter` (decides nothing) | Wins | Stopped a battle | Put out |
|---|---|---|---|
| `at_rifles` | 52.5% | 1.00 ± 0.15 | 0.43 |
| `combined` (rockets) | 80.0% | 0.90 ± 0.15 | 0.46 |
| `rifles` | 45.0% | 0 | 0 |

So the squad stays, at 60 points. It is the best there is against cars, but rockets win more battles in the same places, by 21.7 ± 11.6 points against `raider` too:
`combined` keeps two rifle and two rocket squads. Tuning seeds had promised 73% wins; as with the rockets, the test gave less.

**More than was meant:** against `hunter`, where it should do little, it still stops one tank a battle, nearly always by a broken track. `small_arms.at_rifle.tracks` is the number to lower.

### What differs from the plan

- The rocket test was played with 150 battles an arm, not 480, and the AT rifles' with 120, not 240 (the owner's lighter process).
- Rocket squads wait in ambush and go only for tanks that stand; the plan had them go to the woods beside the hill.
- A squad has teams of two at each heavy weapon, and a third kind of squad exists (the owner's wishes).
- Crews keep 85 m from known rockets, less than a rocket reaches (110 m): crews that kept 120 m let the time run out.
- The tanks of `combined` wait 90 m behind the hill, not 150.

### Known weak spots

- **`combined` wins 91% against the other four** (section 13). They get squads in a step of their own.
- Crews are probably still a little too timid towards rockets, and 6% of the rocket test's battles ended by time (1.3% over all pairs of commanders).
- An attack of rockets on a standing tank without cover near it costs far more squads than tanks. Attacks on driving tanks were not measured.
- A rocket squad may stay pinned for minutes under occasional fire.
- A gunner with an AT rifle looks at cars first, even far ones, and may let a better shot at a near tank wait for up to 4 s.
- A crew firing at a place where a beaten squad lies goes quiet in the viewer: such fire makes no `burst` event.
- In the viewer, the symbols of squads that stand together overlap, and woods hide men at middle distance. The loader's pose while a rocket is loaded was not looked at.
- The AT rifle code was read by the coordinator of the stage, but had no fresh reviewer as the rockets had.

### Handoff

- **Stage 3** (AI commanders) has begun; its plan is a file of its own. What its briefing can use: rockets are good from 55 to 90 m at a side, reach 110 m and
  stop at thick fronts; waiting beside the way to the hill works, chasing does not; `attack` only on a tank with cover near it, best while another machine
  keeps it busy; AT rifles are for cars, from up to 300 m; turret machine guns are what kills squads (95% and more).
- **Squads for the other four commanders:** see the end of section 13.
- To repeat a test: `arms.py play OUT.jsonl --seeds 33001-33025` for the rockets, and `--seeds 35001-35060 --foe raider --arms combined,at_rifles,rifles`.
  All these seeds are used up. 34001 to 34080 are free.

**To watch** (runs are not in git): `runs/battle-rockets-against-tanks` (seed 20806, `combined` against `steady`, played on commit `ddd6e5d`; later rules play it differently): from 3:28 to the end at 4:21 one rocket squad
puts out the last two tanks. `runs/battle-at-rifles-against-cars` (seed 20062, arm `at_rifles` against `raider`, 3:12): from 0:22 to 0:35 squad a6 blows up one car and empties another.
