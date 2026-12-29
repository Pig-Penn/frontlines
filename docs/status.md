# Where Frontlines stands

Last updated 2026-12-28. One page: a finished stage changes a few lines here, its details stay in its own plan. Choices made on the way: [decisions.md](decisions.md).

## Now

Being built: mortar and machine gun teams in battle mode, four weapons (the owner, 2026-12-28). Stages 1 and 2 are done, behind `--teams`, which is off: rules, engine, viewer, and scripted commanders who bring and lead them ([battle-teams-plan.md](battle-teams-plan.md), section 5). To watch: `battle --seed 80201 --a scripted:hunter --b scripted:combined --teams`. No branch waits to be merged. The war game is complete. Battle mode has all that was asked for up to 2026-12-24:

| In battle mode | How it is played | For AI commanders | Details |
|---|---|---|---|
| Tanks, cars, guns, squads | always | yes | [battle-plan.md](battle-plan.md), [cars](battle-cars-plan.md), [infantry](battle-infantry-plan.md), [infantry and AI](battle-infantry-ai-plan.md) |
| Tank destroyer, assault gun | always | yes | [battle-spg-plan.md](battle-spg-plan.md) |
| Field works | always, unless `--no-works` | yes | [battle-fields-plan.md](battle-fields-plan.md), sections 6 and 10 |
| Planes, anti-aircraft guns | `--planes` | yes | sections 7 and 11 there |
| Coast, gunboats, torpedo boats | `--field coast` | yes | sections 8, 12 and 15 there |
| Larger battles, 2 to 4 companies a side | `--companies N`, on land | yes, they order companies | [battle-large-plan.md](battle-large-plan.md) |
| Mortar and machine gun teams | `--teams`, off; `hunter`, `ambusher`, `steady` and `combined` bring some, nobody a heavy machine gun | no | [battle-teams-plan.md](battle-teams-plan.md) |
| Landing craft, `scripted:marine` | `--field coast` | no: tried and left out | sections 9 and 13 there; code on the branch `claude/landing-test` |

## Next, in this order

1. **Mortar and machine gun teams**: AI commanders (stage 3), which also settles whether `--teams` becomes the default; recommended for scripted ones.
2. **The other machines that are drawn but not in the game** (the table below). Nobody has asked for them yet.

## What works

| Part | State |
|---|---|
| **War game** | All seven phases, geography and the navy are built (2026-12-15). Scripted, local and Claude leaders. |
| **Start page** | The newest run over the whole width, a card with a real picture for each battle and the map for each war, filter, search, results that can be hidden. |
| **Themes** | Catppuccin; One Dark, Nord and Kanagawa in the menu behind the three dots. |
| **War viewer (2D)** | One window: map, dispatches, a panel for each nation, strength over time; truth against belief, documents, staff. |
| **Battle engine** | Tanks, guns without a turret, fixed guns and cars; field works, planes and anti-aircraft guns; gunboats, torpedo boats and landing craft; rifle, rocket and AT rifle squads (tests: rifles and AT rifles passed; rockets met one of two conditions, accepted by the owner). |
| **Scripted battle commanders** | Five, all with squads that have a measured job ([battle-commanders-plan.md](battle-commanders-plan.md)); by the sea a squad meets those who land. None brings an assault gun: three trials failed. A battle ends 90 s after the last machine that could drive is lost. |
| **Battle viewer (3D)** | Everything above, with the finished look of tanks, cars, field guns, crews, infantry and field works. The camera follows the action; score, strength over time, news, a card before and after the battle. |
| **Drawn, not in the game** | Two trucks, prime mover, utility car, two tankettes, an infantry tank, infantry gun, a dive bomber, a tank hunter, a torpedo floatplane, an assault glider, a transport plane and an observation airship; of a second faction, a heavy, a medium and a light tank, a tankette, a truck, a light car, an armoured car, three half-tracks, an assault gun, a tank destroyer, a heavy truck, nine planes, a flying boat among them, and infantry and crews in a dress of their own ([battle-factions.md](battle-factions.md)). |
| **AI battle commanders** | Local models and Claude build and order tanks, guns, cars and squads. Rifle squads go for guns, and squads use trenches and bunkers. |
| **Claude without an API key** | `claude-code:` plays on the owner's Claude plan, in wars (with `--no-memory`) and battles. |

## Known flaws

**Battle mode**

- With `--teams`: `raider`, who brings no team, wins 47% instead of 56% (-9 +- 7), as the others get better. The heavy machine gun has no use so far. Heavy mortars put out only a third to a half of their price in points. With planes or on a coast only `ambusher` brings teams.
- Of the scripted commanders `hunter` wins 44% against the other four, `ambusher` 47%, `combined` 52%, `raider` 53%, `steady` 54%, each +- 9 (2026-12-26, 300 battles).
- The anti-aircraft gun is strong: eight planes of ten that meet one are lost or go home for good. The bomber is worth a little more than its 150 points.
- Machines and squads in the open do not take cover from planes.
- The scout plane of `hunter` is worth its look more than its points, and is lost or sent home early by whoever has a fighter or an anti-aircraft gun.
- By the sea `combined` wins 65%, as on land, and `steady` 28% +- 13 with boats on both sides. `marine` is by far the weakest commander (16% +- 6): his men get ashore after about a minute, but only one squad in eleven reaches the hill. Battles of `marine` take about half as much engine time again for each minute as others by the sea. Planes seldom sink a boat, and torpedo boats seldom hit with their torpedoes.
- Boats are lost in seven to nine battles of ten: from the first shell that goes through to the engine being out it takes a second. A medium tank is lost in six of ten.
- A boat that is met by a torpedo from dead ahead or astern runs along its course and is hit. A torpedo boat whose engine is out does not fire.
- Rifles of `hunter` and `combined` still run at men in a trench or bunker.
- Destroyers of `ambusher` sometimes go back to the place they just left, and go forward like tanks when no tank is left that drives and shoots.
- 8.7% +- 3.2 of the battles between scripted commanders end by time (the aim is 5%); on the same battlefields it was 4.7% before squads kept to their trenches (2026-12-26).
- The squads of `steady` stop fewer machines than was asked for in one of two tests (0.38 a battle, the aim is 0.5).
- A squad caught in the open within 200 m of a turret machine gun is lost in about half a minute.
- Attacking a standing tank without cover near it costs far more rocket squads than tanks.
- Crews are still a little too timid towards rockets.
- In larger battles `ambusher` is the strongest commander, 69% against the others, most of all beside the hill ([battle-large-plan.md](battle-large-plan.md), section 6).
- AT rifles hold their fire at a tank's side from more than about 110 m, the price of breaking fewer tracks.
- Squads with rockets look only 25 m around for shelter when they fall back. The smallest models give squads on their way a new order nearly every round.
- Whether `--planes` costs the local models anything is known only to about 130 points a battle; two earlier tests, against the scripted commanders of then, showed harm.
- AI commanders nearly always plan "attack the hill" and seldom flank. Cars did not make them win more.
- Not shown to win AI commanders more battles, nor to harm them: field works, planes, boats, and the build that the game names when a force was too big. Local models seldom buy a gun without a turret.
- Infantry did not make AI commanders win more either: 27 against 37 of 96 without it. The loss is that of the smallest local model, which buys squads instead of tanks.
- Some weak bursts pass a fixed gun's shield. Mending it would change every old battle, so it was left.
- A medium tank between two weaker enemies can waver without firing, at some angles. Mending it would change old battles.

**Drawn men**

- Crews inside vehicles have shorter legs than infantry, 94% as long, because seats, floors and gun rings are fitted to the old body. The owner will mend this some day: `INSIDE` and `SHORT` in `viewer/battle/crew.js`, then every seat and floor that `tools/battle/models/check.py` names.
- Boots do not bend at the ankle, so a man's heel comes up a little early when he walks or runs (`stride` in `viewer/battle/squads.js`).
- A slung rocket launcher hangs a little off the back.
- Teams (`viewer/battle/teams.js`): two men who fall often lie on each other; if one falls while the weapon is set up, his piece goes to its place with nobody holding it; hands and loads brush through each other for a moment.
- The frame rate of a large battle has not been measured with the new men. Working out the poses of 44 takes about 0.5 ms a picture.

**Tests**

- `test_a_whole_game_of_ollama_leaders_and_generals` can fail by chance on a slow machine, as on GitHub on 2026-12-28 (`assert 2.0 < 2.0`): turn 3 has to begin within about 0.4 s. Run the job again; if it comes back, make the test less strict.

**Viewer**, for want of something in the run files

- A run has no title: the list makes one of its folder's name.
- A war's events do not say who saw them, so through one nation's eyes the dispatches still tell the true story, but for the other's generals and adviser.

**War game**

- Local models appoint no generals, design no units, and take a draw even when they are winning.
- A leader that does not clear a full city now saves its points instead of building.

## On hold

Until the owner says otherwise:

- **The second faction**: the owner works on it. The plan to make it playable is ready ([battle-factions-plan.md](battle-factions-plan.md)), what exists is in [battle-factions.md](battle-factions.md). No code yet.
- **The infantry tank** stays a drawing.
- **Claude in tests**: they play local models only.
- **3D view of the war map:** planned, on hold behind battle mode ([viewer3d-plan.md](viewer3d-plan.md)).
- **Claude through an API key:** never played, so its cost a turn, cache and strict schema are unchecked. It needs
  credentials and the owner's word to spend.
- **Larger batches of Claude commanders** on the owner's plan: ask first. No Opus for now.
