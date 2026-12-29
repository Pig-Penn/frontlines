# Mortar and machine gun teams

Asked for by the owner on 2026-12-28: "start on the mortar and machine gun teams", and all four weapons rather than one of each kind. Rules and formats:
[battle-teams-contracts.md](battle-teams-contracts.md). How the teams look: `viewer/battle/teams.js`, finished on 2026-12-28; pictures in
`C:\Users\pigpe\frontlines-notes\team-drawings\round-2\`.

## 1. What for

Squads sit in trenches and bunkers, and rifles still run straight at them. Nothing in the game shoots over a hill. And open ground is dangerous only
where a tank looks at it. A mortar answers the first two, a machine gun team the third, for a small part of a tank's price.

**The danger** is four new names that nobody has a reason to buy. The one at risk is the air-cooled gun: a rifle squad (55 points, eight men) already has a light machine gun. If section 3 shows
that a weapon has no job, change its numbers once; if that does not help, tell the owner and leave it a drawing.

## 2. Stages

1. **Rules, engine, viewer**, behind `--teams`, which is off. Ends with a battle the owner can watch, before any tuning.
2. **Scripted commanders.** Who brings what is tried, not decided here. To begin with: `steady` a `heavy_mg` on the shoulder of the hill, `ambusher` a `heavy_mortar`
   behind its guns, `combined` a `mortar`, `raider` or `hunter` a `light_mg`. Test all five together early.
3. **AI commanders.** What the briefing says of the four, and whether a longer list makes small models buy worse. If it does, they may be offered fewer. Then `--teams` becomes the default, or not.

Each stage is one session.

## 3. Checks of stage 1, fixed before the first battle

Small set scenes, no commanders, 40 seeds each, on ground as the generator makes it, orders given once. They ask whether each weapon does its job, and the numbers may be changed twice.
With 40 seeds a share is good to about 15 points.

| Scene | Expected |
|---|---|
| `heavy_mortar`, 400 m from a rifle squad in a trench that a friend sees | the squad is beaten or has left the trench within 120 s in at least half |
| the same against a rifle squad in a bunker | the bunker is cracked or broken within the bombs it carries in at least half |
| `mortar` against a squad behind a crest, 250 m, seen by a friend | the squad is pinned within 60 s in at least two thirds |
| either mortar at a squad that walks past | fewer than one man in eight lost: it is no weapon against movement |
| `heavy_mg` against a rifle squad that crosses 200 m of open ground towards it | the squad is pinned or beaten before it has crossed in at least three quarters |
| `light_mg` in the place of `heavy_mg` | clearly less than the heavy one while hot, clearly more than one rifle squad in its place |
| each of the four against a tank that finds it | the tank wins |
| each of the four, points lost by the enemy for points spent, in 40 battles beside `combined`'s force against `steady`'s | between half and twice that of a rifle squad |

`tools/battle/fixed.py` stays unchanged throughout: all of this is behind the switch.

## 4. What was measured

Stage 1, 2026-12-28, with `tools/battle/teams.py bench` (seeds 26001 to 26040; 40 scenes each, so a share is good to about 15 points, 6 of 40). Two rounds of changed numbers, as allowed, and then
mended code: the last column is the code and the numbers as they are now.

| Scene | Expected | First numbers | Round 1 | Now | |
|---|---|---|---|---|---|
| `heavy_mortar`, squad in a trench, beaten or out in 120 s | 20 of 40 | 6 | 14 | 23 | passed, within the margin |
| `heavy_mortar`, bunker cracked or broken | 20 of 40 | 0 | 15 | 31 | passed |
| `mortar`, squad behind a crest pinned in 60 s | 27 of 40 | 40 | | 40, after 34 s | passed |
| a squad that walks past, men lost of eight | under 1 | 1.85 and 1.73 | 0.00 | 0.00 | passed because they no longer fire at it, see below |
| `heavy_mg`, squad that crosses 200 m pinned or beaten | 30 of 40 | 40 | | 40; beaten 39 | passed |
| `light_mg` in its place | clearly less than the heavy one, more than rifles | | | 40; beaten 36, rifles 32 | **not shown** |
| each against a tank | the tank wins | 39 to 40 of 40 | | 39 to 40 of 40 | passed |
| points put out for a point spent, beside `combined` | 0.33 to 1.32, half to twice the rifle squad | | | below | **`heavy_mortar` failed, `heavy_mg` just** |

| One unit more beside `combined`, 40 battles | Points put out for a point spent | Against the rifle squad | Lost in |
|---|---|---|---|
| rifle squad | 0.66 +- 0.22 | | 7 |
| `mortar` | 0.81 +- 0.21 | 1.2 | 0 |
| `light_mg` | 0.79 +- 0.32 | 1.2 | 6 |
| `heavy_mg` | 0.30 +- 0.14 | 0.45 | 3 |
| `heavy_mortar` | 0.22 +- 0.09 | 0.3 | 0 |

All five were led by the same rule of thumb, with the same follow-up orders, and started at the infantry's line. Fear is not counted: who is pinned costs the enemy no points here.

**Changed numbers.** Round 1: `heavy_mortar` reload 6 to 5 s, `pen` 22 to 30, less spread; `light_mg` weight 9 to 12, `heavy_mg` 12 to 17; `late` 0.25 to 0. Round 2: spread of `heavy_mortar` once more, to 0.01 and 0.006.

**What it says of each weapon.**

- `mortar` has a job: it pins whoever is behind a crest and pays as well as anything.
- `heavy_mortar` does its job on trenches and bunkers, the first only just. In an open battle it returns a third of a rifle squad's points. Stage 2 should bring it only against an enemy who sits in works, or not at all.
- `heavy_mg` holds ground, from 350 m too (39 of 40 beaten there, `light_mg` 16, rifles 32). In a moving battle it comes late and returns less than half of what rifles
  do, a little below the band; 40 battles cannot tell that from half.
- `light_mg` is **the doubtful one**, as feared. It returns about what a rifle squad does for each point and costs 35 instead of 55. But the scene that was to show it better than rifles does not: all three stop the squad there. What is its own is reach: from
  350 m it pins after 11 s, rifles after 53. That scene was added afterwards and is no pass.
- The walk-past scene cannot fail any more, now that mortars leave alone who moves. Before, the bombs pinned the walkers, who were then hit lying down.

**Seen on the way**: a bomb fell through a bunker's roof (`works.ray`, mended); no machine gun fired at anything beyond 125 to 175 m until it could use what others see; a review by a fresh agent found ten faults, among them men who left a firing mortar behind.
All are mended and have tests. Left: a team ordered at men deep in a bunker to whom nobody has a line stays up near by and waits.

## 5. Stage 2: the scripted commanders (2026-12-28)

### Fixed before the first battle

A commander has 1000 points, eight units and four designs, so each brings one kind of team at most. Teams are led by orders of their own (`_teams` in `commanders.py`); the orders of everybody else stay as they are, but for not
going into a work that a team has.

| Version | Brings | Paid with | What for |
|---|---|---|---|
| `hunter` 1 | `light_mg` | 40 points that were left over | goes with the beaters: up beside the hill where the enemy's squads cross, then after them |
| `hunter` 2 | `mortar` | the same | bombs on whoever the beaters find lying in ambush |
| `hunter` 3 | `light_mg` | a rifle squad | as 1; tells what the gun is worth **against a rifle squad** |
| `ambusher` 1 | `heavy_mortar` | the rocket squad, 65 points as well | stands behind the destroyers, bombs works, guns and squads that lie about the hill |
| `steady` 1 | `heavy_mg` | the AT rifles | holds a work of the hill, or its shoulder on the low side |
| `raider` 1 | `light_mg` | one of two rocket squads | covers the ground on which the enemy's men come for the other |
| `combined` 1 | `mortar` | thinner fronts of its three tanks, 95 to 88 and 105 to 95 mm | behind the hill, for squads behind the crest and in trenches |
| `combined` 2 | `mortar` | a rifle squad | tells what the mortar is worth against a rifle squad |

- **With planes** a commander who would need a fifth design leaves the team at home (`hunter`, `ambusher`, `combined`).
- **Seeds**: tuning on 81001 to 81020, all with field works. Each version alone against the other four without teams, from both sides, 160 battles; and all five versions 1 together against all five as today, all pairs, 400 battles in each arm. The final test on 83001 to
  83040, once: 800 battles without teams and 800 with whatever is kept, 320 for each commander, good to about 6 points. 80001 to 80020 are for finding mistakes.
- **At most two rounds of tuning.** The numbers of the weapons may change once, for a reason seen in these battles.
- **It passes** if in the final test
  1. no commander wins less with teams than without by more than the margin of the difference, battle by battle;
  2. the best of the five wins at most 65%, missed only by more than the margin;
  3. each team brought does something one can see, counted a battle: at least 0.5 times an enemy squad is pinned or beaten mostly by it (at least half of the fright of the 6 s before is its own), or driven out of a work within 30 s of that;
  4. battles ended by time stay within 8 in 100, and the mean battle grows by no more than 30 s.
- **A weapon has a use** if some commander does no worse with it than with what it replaces, by more than the margin, and condition 3 holds for it. If not, nobody brings it, and it stays in the game. For `light_mg` that is asked of `hunter` 3 and `raider` 1, where
  it takes the place of a squad: points that were left over prove nothing.

### Round 1 (81001 to 81020)

160 battles for each version alone, 400 with nobody's teams and 400 with all five versions 1. "Did something" is how often a battle an enemy squad was pinned or beaten mostly by it.

| Version | Won | Against today, battle by battle | Points put out for a point | Did something | The same of what it replaces |
|---|---|---|---|---|---|
| `hunter` 1, `light_mg` for nothing | 37% | +3 ± 9 | 0.71 | 0.94 | |
| `hunter` 2, `mortar` for nothing | 38% | +5 ± 9 | 0.68 | 1.14 | |
| `hunter` 3, `light_mg` for a rifle squad | 27% | -7 ± 9 | 0.71 | 1.02 | rifles 0.52; 1.15 |
| **`ambusher` 1, `heavy_mortar` for the rockets** | 37% | **-16 ± 10** | 0.31 | 0.79 | rockets 1.08; 0.81 |
| `steady` 1, `heavy_mg` for the AT rifles | 53% | +4 ± 9 | 0.35 | 0.72 | AT rifles 0.53; 0.69 |
| `raider` 1, `light_mg` for a rocket squad | 50% | -4 ± 10 | 0.92 | 1.54 | rockets 0.84; 0.70 |
| `combined` 1, `mortar` for armour | 53% | -7 ± 9 | 0.74 | 1.47 | |
| `combined` 2, `mortar` for a rifle squad | 55% | -5 ± 10 | 0.71 | 1.46 | rifles 0.34; 0.78 |

All five together, against nobody with teams: `hunter` 48% (+14 ± 11), `ambusher` 41% (**-12 ± 10**), `steady` 56% (+7 ± 11), `raider` 48% (-6 ± 10), `combined` 56% (-4 ± 11); 5.5% ended by time (4.2%), 10 ± 11 s longer.

- The rockets of `ambusher` are worth more than any mortar in their place.
- The heavy mortar stands ready for 230 s a battle and fires 12 bombs in that time, the light one 20: hardly anybody stays long enough in one place for it, and with 5 s between bombs it has thrown only a few by then.
- The heavy machine gun is up for 60 to 70 s of 265. It is still on its way to the crest when the others fight there.

**The one change of numbers**, for the second of these reasons: `heavy_mortar` reload 5 to 3.5 s, and 30 bombs instead of 24.

Round 2, the last, written down before it was played, on the same battlefields:

| Version | What changes |
|---|---|
| `ambusher` 2 | Two `heavy_mortar` for the three rifle squads; the rockets stay |
| `combined` 3 | `heavy_mortar` for a rifle squad |
| `steady` 2 | `heavy_mortar` for the AT rifles, 5 mm less on the hulls and turrets of the medium tanks, as it costs a point too many |
| `steady` 3 | As 1, but the gun does not climb the hill: it goes up beside it on the low side, a little behind, where cars and squads come round |

Kept is what passes; where two versions of a commander pass, the one whose team does more. If the heavy mortar fails with all three, nobody brings it. Then all five once more together, with what is kept. The others stay as in round 1.

### Round 2, and what is kept

| Version, 160 battles | Won | Against today | Points put out for a point | Did something |
|---|---|---|---|---|
| **`ambusher` 2, two `heavy_mortar` for three rifle squads** | 57% | +4 ± 10 | 0.43 each | 1.08 each; its rifles did 0.56 each |
| `combined` 3, `heavy_mortar` for a rifle squad | 53% | -7 ± 9 | 0.52 | 1.38 |
| `steady` 2, `heavy_mortar` for the AT rifles | 54% | +4 ± 11 | 0.49 | 1.21 |
| `steady` 3, `heavy_mg` beside the hill | 46% | -4 ± 9 | 0.34 | 0.77 |

The quicker heavy mortar fires 18 to 22 bombs where it fired 12, and does as much as the light one.

First kept: `hunter` 1, `ambusher` 2, `steady` 1, `raider` 1, `combined` 1. For `steady` that was against the rule above, as his heavy mortar did more; he had the gun so that it would have a place.

All five together with these, 400 battles, seeds 81001 to 81020:

| Commander | Won today | With teams | Difference | Its team: points put out for a point, did something |
|---|---|---|---|---|
| `hunter` | 34% | 45% | +11 ± 10 | `light_mg` 0.51, 1.01 (its rifles 0.42, 1.06) |
| `ambusher` | 53% | 58% | +5 ± 9 | `heavy_mortar` 0.36, 1.22 each |
| `steady` | 49% | 46% | -3 ± 11 | `heavy_mg` 0.16, 0.36 |
| `raider` | 54% | 47% | -7 ± 10 | `light_mg` 0.68, 1.54 (its rockets 0.75, 0.49) |
| `combined` | 60% | 54% | -6 ± 10 | `mortar` 0.63, 1.66 |

Ended by time: 5.0% against 4.2%. Length: +11 ± 11 s.

**So `steady` brings the heavy mortar after all** (`steady` 2). Between the others with their teams his gun did something 0.36 times a battle, where 0.5 is asked: to keep it would be to force it in.

### Fixed before the final test

- Arms: `none`; `all`, with `hunter` 1, `ambusher` 2, `steady` 2, `raider` 1, `combined` 1; and `all+steady:1`, `steady` with the heavy machine gun among the others as in `all`, only his 320 battles, for the verdict on the gun.
- If the gun passes the four conditions in its arm, `steady` gets it back, so that all four weapons are used. If not, nobody brings it.
- `all` has not been played with `steady` 2 before: only alone, against four without teams.

### Mended after a review, before the final test

A fresh reader of the code found, by tracing battles:

- **Teams told to stay packed up instead**, often walked off and put up again: 46 of 62 light machine guns, 19 of 29 mortars, 9 of 62 heavy mortars did so at least once. Now no mortar does, and about one light machine gun in five puts up twice within 10 m, because it fell back or had met somebody on its way.
- **A machine gun that had stopped for enemies packed at each new round** if its order was the same as before.
- **The heavy machine gun was sent from one work to the next** on its way, and one of 32 never put up for that.
- A mortar that had been sent home did not come back; a `combined` beside the hill asked for a place just outside the start zone.
- **`crews.py` counted one deed up to three times**: pinned, driven out, beaten; and "beaten" went to who fired last, not to who did at least half. Now both are asked for half of the fright, and what happens to a squad within 30 s of the last deed is the same one. **The columns "did something" of rounds 1 and 2 above are therefore too high**, by about a tenth for the mortars of
  `ambusher` and up to twice for the light machine gun of `raider`. Which version was kept does not hang on it.

So the final test plays better led teams than the rounds before it did.

### The final test (83001 to 83040, 1920 battles, played once)

| Commander | Won today | With teams | Difference | Its team: points put out for a point, deeds a battle | What it replaced, in today's battles |
|---|---|---|---|---|---|
| `hunter` | 35% | 44% | +9 ± 7 | `light_mg` 0.67, 0.74 ± 0.09 | nothing; one of its rifle squads 0.52, 0.90 |
| `ambusher` | 52% | 58% | +6 ± 7 | `heavy_mortar` 0.32, 0.80 ± 0.07 each | rifles 0.19, 0.36 each, three of them |
| `steady` | 52% | 51% | 0 ± 7 | `heavy_mortar` 0.55, 1.18 ± 0.11 | AT rifles 0.59, 0.51 |
| **`raider`** | 56% | 44% | **-12 ± 7** | `light_mg` 0.65, 0.76 ± 0.12 | rockets 1.04, 0.61 |
| `combined` | 55% | 53% | -1 ± 7 | `mortar` 0.59, 1.14 ± 0.09 | thinner tanks |
| `steady` with the gun instead | 52% | 48% | -4 ± 7 | `heavy_mg` 0.27, **0.44 ± 0.08** | AT rifles 0.59, 0.51 |

Won: ± 5. Battles ended by time: 5.0 ± 1.5% against 4.9 ± 1.5%; length -2 ± 8 s. Won on the hill instead of by destroying the enemy: 559 of 800 against 304.

- **`raider` failed condition 1** and brings no team. What he gave up, a rocket squad, puts out more than its own price; the machine gun did as many deeds, against men.
- **`hunter`, `ambusher`, `steady` and `combined` passed** all four.
- **The heavy machine gun failed condition 3**, 0.44 where 0.5 was asked. That is less than the margin, and read as kindly as condition 2 it would have passed; but condition 3 was written without that, it put out half of what the AT rifles did for its price, and the heavy mortar in the same place did nearly three times as much. So nobody brings it.

### What is kept, against today

`raider` without a team had not met the others with theirs. So his 320 battles were played again that way, on the same seeds: a look at the result of a choice, not a new test.

| Commander | Won today | With what is kept | Difference |
|---|---|---|---|
| `hunter` | 35% | 43% | +8 ± 7 |
| `ambusher` | 52% | 58% | +5 ± 7 |
| `steady` | 52% | 48% | -3 ± 7 |
| `raider` | 56% | 47% | **-9 ± 7** |
| `combined` | 55% | 54% | -1 ± 7 |

Ended by time: 6.0 ± 1.6%. Length: +4 ± 8 s.

**So most of what `raider` loses is not his machine gun's fault: the others got better, `hunter` above all.** With the gun he won 3 ± 7 points less than without. He stays without one, as the rule says, and is weaker than today either way; but he was the strongest, and the five now lie between 43 and 58% where it was 35 to 56%.

### Verdict on each weapon

- **`mortar`: has a use.** With `combined` it does something in three battles of four, for 7 to 10 mm of armour that he does not miss.
- **`heavy_mortar`: has a use**, since its one change of numbers. It costs `ambusher` and `steady` no battles that can be measured, does two to three times as much as the squads whose place it takes, and is hardly ever lost. In points it is still poor, a third to a half of its price.
- **`light_mg`: has a use, a small one.** `hunter` does better with one for the 40 points he had left over, and it is worth its price at least as much as his rifles. In the place of a squad it is no gain and no loss that can be measured: -3 ± 7 for a rocket squad of `raider`, -7 ± 9 for a rifle squad of `hunter` (round 1).
- **`heavy_mg`: no use found.** It costs `steady` nothing that can be measured, and does little. It is slow to get to the hill and is up for 67 of 256 seconds. To see one anyway: `TEAMS["steady"]` in `commanders.py`, with what `steady:1` has in `tools/battle/crews.py`.

### Recommendation: whether `--teams` becomes the default

**Yes for scripted commanders, once stage 3 has shown that AI commanders are not harmed.** The five lie closer together, battles are no longer and end by time hardly more often, more are decided on the hill, and three of the four weapons do something one can see. Strictly the set misses condition 1, for `raider`; that is a shift among
the five and not a fault, and he can be mended by himself. The switch stays off until then, as every old battle and every measurement of AI commanders was made without teams.
