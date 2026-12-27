# Where Frontlines stands

Last updated 2026-12-26. Keep this to one page. A finished stage changes a few lines here;
its details stay in its own plan. Older history: [findings.md](findings.md).

## Now

- **Battle mode:** infantry is done, for scripted commanders and for AI commanders ([battle-infantry-ai-plan.md](battle-infantry-ai-plan.md)).
  A rule of at least two tanks before any squad was looked at and not built (section 8 there).
- **The second faction** is on hold while the owner works on it. The plan to make it playable is ready ([battle-factions-plan.md](battle-factions-plan.md)). No code yet.
- **Guns without a turret**, the first faction's tank destroyer and assault gun, are in the game, rules and looks ([battle-spg-plan.md](battle-spg-plan.md)). AI commanders are told how they aim and see an example of each when they build; the local models still seldom buy one (on the field in 6 of 80 builds, before the examples in 3; not a settled difference). When every vehicle or squad of a design is dropped over the points or the eight units, the game names a force that would fit: 25 of 26 such builds then had the whole force on the field, against 1 of 27 without it. Whether it makes them win more is not known. `ambusher` brings two tank destroyers that lie in wait, fire and move on ([battle-commanders-plan.md](battle-commanders-plan.md), section 7). No scripted commander brings an assault gun: tried with `hunter` and `combined`, it put out a third of what a tank does, or less.
  The assault gun is level with a medium tank or a little better against guns and squads, and weak against tanks.

- **Field works** are in the game, rules and looks: trenches, bunkers, sandbags, barbed wire and tank obstacles lie on every new battlefield unless `--no-works`, and squads and guns near them use them
  ([battle-fields-plan.md](battle-fields-plan.md), section 6). A squad in a trench or bunker holds out against rifles about ten times as long as in the open; high explosive gets it out in one to two minutes, and a bunker falls to men at its door.
  `ambusher`, `steady` and `raider` use them on purpose since 2026-12-25; `hunter` and `combined` do not ([battle-commanders-plan.md](battle-commanders-plan.md), section 8).
  AI commanders are told of them since 2026-12-25 (section 10 there). In 24 battles against scripted commanders the squads of local models spent 43% of their time in works, against 17% without the texts, and 45 of 81 squads sent to one got in. That it saves men or wins battles is not shown.

- **Planes and anti-aircraft guns** are in the game behind `battle --planes`, rules and looks ([battle-fields-plan.md](battle-fields-plan.md), section 7): a fighter, a ground attack plane with bombs or rockets, a scout, and a
  37 mm gun on the ground or on a truck. With the switch `hunter` brings a bomber, `raider` a fighter, `ambusher` and `combined` a gun. Against a force without a gun a plane wins its side 8 points more battles (+- 10), against one with a gun 7 fewer (+- 11).
  With the switch, AI commanders are offered planes and anti-aircraft guns too and use them without errors. Against today's scripted commanders the local models do no worse than when told nothing: 15.5 against 13 of 48 battles won, +88 +- 218 points a battle; the longer texts alone do no harm that can be seen either (section 11.3 there). Against the commanders before them they had won 7.5 against 17; why is not known.

- **A battlefield with a coast, gunboats and torpedo boats** are in the game behind `battle --field coast`, rules and looks ([battle-fields-plan.md](battle-fields-plan.md), section 8). A gunboat with two guns is worth about its points, and 7 in 10 are lost, mostly to tanks and other boats.
  Boats hold no hill, and a side with only boats left has lost. AI commanders can buy gunboats and torpedo boats there since 2026-12-26 and use them without errors: 17 against 14 of 48 battles won, +178 +- 195 points a battle, so no harm, and no gain shown (section 12.1 there). They lose three boats of four, and calling a boat back in time does not save it: tried in 6400 battles without a model (12.2). What helps is the second gun, which the form for a gunboat asks for since 2026-12-26 (12.4). With it a gunboat wins as many battles as a medium tank for the same points, and so does a torpedo boat; price and build stay as they are (section 15).
- **Landing craft** put a squad or a light car ashore on that battlefield (section 9 there). `scripted:marine`, only there, uses two: half of the craft put their men ashore, and `marine` wins 16% +- 7 (36% when it was built; why it fell is not known, but not through the review of 2026-12-26: the same battles gave 20% before it). Nobody guards the beach on purpose.

## Waiting on a branch, or being built

The coordinator decides design and balance questions itself and lands work on `main` once the whole suite and the fixed battles pass; it asks the owner only before deleting, spending money or lifting a hold ([coordinator.md](coordinator.md), "Fewer questions", 2026-12-25). Each change is a merge of its own, so that any one can be undone.

- Nothing at the moment.

What comes next, and what was learned on the way: [handover.md](handover.md).

## Next

1. **Field works, planes and boats** in battle mode, asked for by the owner on 2026-12-24, in that order: [battle-fields-plan.md](battle-fields-plan.md). Field works are in the game, for AI commanders too; planes, boats and landing craft work behind switches. AI commanders can buy planes and boats. Landing craft for them were tried and left out: they win fewer battles than squads on foot, and no model wanted one (sections 13.1 and 13.2).
2. **A second faction**, on hold, optional, with vehicles of its own (the owner, 2026-12-23). What exists and what is open: [battle-factions.md](battle-factions.md); the stages: [battle-factions-plan.md](battle-factions-plan.md).
3. Later: larger battles. Not planned yet.

The order of all that is open: [handover.md](handover.md).

## Choices the coordinator made

Any of them can be changed by the owner.

- **Field works belong to the map**; nobody buys them, and both sides may use them.
- **Planes are fixed types, like squads**, not built from parts, and take one of the eight places.
- **Water only on a battlefield that is asked for** (`--field coast`), with boats of up to about 25 m that carry the tank turrets we have. Big ships at sea stay in the war game, whose navy is finished.
- **The fixed battles were recorded anew on 2026-12-24** for the new force and behaviour of `ambusher` and the thicker tanks of `hunter`: 52 of the 108, each brought or led by one of these two. The other 56 are unchanged.
- **Three commanders use field works although their test missed one of its four conditions** (2026-12-25): `combined`, whose orders are the same, wins 13 +- 9 points less. It was the strongest at 66%; the five now lie between 37 and 57% instead of 33 and 66%, so it was merged. No commander gained more than its margin.
- **19 fixed battles were recorded anew on 2026-12-25** for it: seven with works, six with planes, five on the coast and one landing, each with one of these three. The other 113 are unchanged, among them all 108 without works.
- **The 108 fixed battles are played without the new things**; battles with them are added beside these, eight with field works, eight with planes and eight by the sea, two of them landings, so far.
- **Planes stay behind `--planes`**: AI commanders can buy them since 2026-12-25. The harm first seen did not come back on 2026-12-26, but the margin is wide and no gain is shown, so they are not the default.
- **The light tank, scout car and armoured car were redrawn with their outlines** (2026-12-25), as the owner chose old silhouettes over new ones for the trucks: solid wings on the cars, a broad shield and big cupola on the small turret, the light tank's own engine deck.
- **The light tank's turret stands 10 cm ahead of the middle again** (2026-12-26). It had been moved 75 cm forward that day so that the tank would not read as a smaller medium tank from far away; the owner does not mind that likeness, and battle rules are not changed for looks alone. The fixed battles are those from before the move again.
- **No text for AI commanders is shortened** (2026-12-26): an arm that read the texts on planes but could buy none did as well as one told nothing (-28 +- 211 points a battle, 48 battles).
- **117 of the 132 fixed battles were recorded anew on 2026-12-26**, after a review of the engine: squads take up and keep the trenches and bunkers they are sent to, crews of the western side no longer look for cover towards the enemy, landing craft do not ram each other, and splinters no longer pass through a bunker. The five commanders lie closer together since: 44 to 54%, on the same 300 battles 39 to 57% before.
- **How the work is run was made quicker on 2026-12-26** without dropping a test: [coordinator.md](coordinator.md), "What saves time".
- **`--planes` offers planes to AI commanders although that failed its test twice** (2026-12-25): who sets the switch wants to see planes, and without it nothing has changed.

## What works

| Part | State |
|---|---|
| **War game** | All seven phases, geography and the navy are built (2026-12-15). Scripted, local and Claude leaders. |
| **War viewer (2D)** | Map, truth against belief, documents, staff. |
| **Battle engine** | Tanks, guns without a turret, fixed guns and cars; field works, planes and anti-aircraft guns; gunboats, torpedo boats and landing craft; rifle, rocket and AT rifle squads (tests: rifles and AT rifles passed; rockets met one of two conditions, accepted by the owner). |
| **Scripted battle commanders** | Five, all with squads that have a measured job ([battle-commanders-plan.md](battle-commanders-plan.md)). A battle ends 90 s after the last machine that could drive is lost. |
| **Battle viewer (3D)** | Everything above, with the finished look of tanks, cars, field guns, crews, infantry and field works. |
| **Drawn, not in the game** | Two trucks, prime mover, utility car, two tankettes, an infantry tank, infantry gun, mortar and machine gun teams, a dive bomber, a tank hunter, a torpedo floatplane, an assault glider, a transport plane and an observation airship; of a second faction, a heavy, a medium and a light tank, a tankette, a truck, a light car, an armoured car, three half-tracks, an assault gun, a tank destroyer, a heavy truck, nine planes, a flying boat among them, and infantry and crews in a dress of their own ([battle-factions.md](battle-factions.md)). |
| **AI battle commanders** | Local models and Claude build and order tanks, guns, cars and squads. Rifle squads go for guns, and squads use trenches and bunkers. |
| **Claude without an API key** | `claude-code:` plays on the owner's Claude plan, in wars (with `--no-memory`) and battles. |

## Known flaws

**Battle mode**

- Of the scripted commanders `hunter` wins 44% against the other four, `ambusher` 47%, `combined` 52%, `raider` 53%, `steady` 54%, each +- 9 (2026-12-26, 300 battles).
- The anti-aircraft gun is strong: eight planes of ten that meet one are lost or go home for good. The bomber is worth a little more than its 150 points.
- Machines and squads in the open do not take cover from planes.
- By the sea `combined` wins 65%, as on land, and `steady` 28% +- 13 with boats on both sides. Battles of `marine` take about half as much engine time again for each minute as others by the sea. Planes seldom sink a boat, and torpedo boats seldom hit with their torpedoes.
- Boats are lost in seven to nine battles of ten: from the first shell that goes through to the engine being out it takes a second. A medium tank is lost in six of ten.
- A boat that is met by a torpedo from dead ahead or astern runs along its course and is hit. A torpedo boat whose engine is out does not fire.
- Rifles of `hunter` and `combined` still run at men in a trench or bunker.
- Destroyers of `ambusher` sometimes go back to the place they just left, and go forward like tanks when no tank is left that drives and shoots.
- 8.7% +- 3.2 of the battles between scripted commanders end by time (the aim is 5%); on the same battlefields it was 4.7% before squads kept to their trenches (2026-12-26).
- The squads of `steady` stop fewer machines than was asked for in one of two tests (0.38 a battle, the aim is 0.5).
- A squad caught in the open within 200 m of a turret machine gun is lost in about half a minute.
- Attacking a standing tank without cover near it costs far more rocket squads than tanks.
- Crews are still a little too timid towards rockets.
- AT rifles hold their fire at a tank's side from more than about 110 m, the price of breaking fewer tracks.
- Squads with rockets look only 25 m around for shelter when they fall back. The smallest models give squads on their way a new order nearly every round.
- Whether `--planes` costs the local models anything is known only to about 130 points a battle; two earlier tests, against the scripted commanders of then, showed harm.
- AI commanders nearly always plan "attack the hill" and seldom flank. Cars did not make them win more.
- Infantry did not make AI commanders win more either: 27 against 37 of 96 without it. The loss is that of the smallest local model, which buys squads instead of tanks.
- Some weak bursts pass a fixed gun's shield. Mending it would change every old battle, so it was left.
- A medium tank between two weaker enemies can waver without firing, at some angles. Mending it would change old battles.

**War game**

- Local models appoint no generals, design no units, and take a draw even when they are winning.
- A leader that does not clear a full city now saves its points instead of building.

## On hold, or waiting for the owner

- **3D view of the war map:** planned, on hold behind battle mode ([viewer3d-plan.md](viewer3d-plan.md)).
- **Claude through an API key:** never played, so its cost a turn, cache and strict schema are unchecked. It needs
  credentials and the owner's word to spend.
- **Larger batches of Claude commanders** on the owner's plan: ask first. No Opus for now.
