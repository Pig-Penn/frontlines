# Battle mode: making the second faction playable

A plan, written 2026-12-23. **On hold since 2026-12-23, while the owner works on the faction itself; no game code is written before they take it up again.** What is decided and what is drawn is in
[battle-factions.md](battle-factions.md); the process is the lighter one of [coordinator.md](coordinator.md).

**Out of date since the redraw of 2026-12-23 (8c4b36e), to be worked through when this is taken up again:** the medium tank now has two guns, a short 75 mm in the hull and a long 47 mm in the turret, and a crew of five.
The engine has no gun in a hull beside one in a turret; [guns without a turret](battle-spg-plan.md) may supply part of that. So it no longer fits stage 2 as written, and its job, its numbers and the trial below are those of the
earlier drawing. The light tank has kept its size, gun and crew nearly as tried. Its gun points 8 degrees down, 5 over the driver's post and 4 straight behind.

## 1. What the code can do today

Read in the code, then tried: a copy of `battle.json` outside the repository, with parts for the light tank, medium tank and armoured car added,
and no code changed. All 520 battles ran to their end without an error.

| Drawn | In today's engine |
|---|---|
| Light tank, armoured car | **Work.** Two-man turrets, a turret at the rear, four wheels and a machine gun beside the gun are all there already |
| Infantry in its own dress | **Works.** `Squads3D` already takes what each side wears; no battle tells it yet |
| Tankette | Nearly: the one-man turret exists. Its open cylinders behind would be new, and can be left out |
| Assault gun, tank destroyer | New rules: a gun with a small arc on a hull that drives |
| Medium tank, as redrawn | New rules: a gun in the hull beside the one in the turret, each with its own gunner and target |
| Heavy tank | New rules: a second turret with its own gunner and target |
| Trucks, troop carrier, gun tractor | New rules: carrying and towing |
| Gun carrier, light car with a gun | New rules: a half-track's running gear; a machine whose only weapon is a machine gun |

**Simplified on purpose:** a round turret is hit as a box, and the armoured car's gun fires from the middle, 20 cm from where it is drawn. Neither can be seen in play.

**What is missing:**

- *Engine:* the choice of a faction; parts that belong to one; turrets and guns that fit by name, since today a turret fits every hull with a big enough ring.
- *Viewer:* most of the work. The drawn vehicles can drive and aim, but take no hit marks, show no damage, and have no wrecks, smoke or crews that get out.

**What the trial showed about the suggested numbers** (the medium tank as first drawn, with one 75 mm gun; each row 30 or 40 battles against the five scripted commanders, no squads on the new side, so good to about 15 to 18 points):

| Force | Won | Its shots a battle |
|---|---|---|
| 4 of the first faction's medium tanks, for comparison | 42% | 5.4 |
| 8 light tanks as suggested (98 points each) | 42 to 50% | about 4 |
| 3 light, 2 medium, 1 car as suggested | 23% | 2 |
| 4 medium tanks as suggested (225 points each) | 7% | 1 |
| 4 medium tanks with a thicker front (90 and 100 mm) | 5% | 1.1 |
| the same, gun 8 degrees down instead of 5 | 8% | 4.2 |
| the same, and a gun that goes through 135 mm instead of 100 | 18% | 6.1 |

- **The light tank is good as it is:** cheap, so there are many.
- **The medium tank is not.** Battles are fought over the crest of a hill, and a gun that only points 5 degrees down can seldom fire there. Its upright front also counts for less than the first faction's slope,
  and its gun does not get through that slope. It needs another job than the first faction's medium tank, not just better numbers.

## 2. What each unit is for

A first proposal, taken from how each is drawn. It is tried in battles before anything is tuned, and changes if the battles say otherwise.

| Unit | Job | Strong | Weak | How we see that it does it |
|---|---|---|---|---|
| **Light tank** | Many at once, from several sides | Cheap, small, three men | Thin all round; slow to reload, as nobody only loads; its gun fails against fronts | Puts out 0.5 machines a battle, at least half of them through the side or rear |
| **Medium tank** | Stands in the open and cannot be flanked cheaply | Thick sides, covered wheels that seldom break, a tower to see from | Tall, upright front, poor behind a crest | At least half of the hits on its sides by guns up to 50 mm and AT rifles are stopped; puts out 0.5 machines a battle |
| **Armoured car** | Hunts men and gun crews, and finds the enemy | Shells that burst wide, a gun that points 10 degrees down, fast | Does nothing to a tank's front; every gun goes through it | Beats 0.5 squads or fixed guns a battle |
| **Infantry** | The same as the first faction's | - | - | The numbers it has already |

`arms.py` counts such things already for squads. The limits are fixed for good before the test in stage 4.

## 3. How it works

**Choosing.** `--a-faction second` and `--b-faction second`; left out, a side is the first faction. The files say `first` and `second` for good, whatever names the owner gives them later.
The viewer's list and side panels show the name.

**Parts.** `battle.json` keeps its tables as they are, for the first faction. A new table `factions.second` has the second's hulls, turrets and guns, the shared parts it may use (engines, tracks, tyres, infantry), and
its standard force. Each commander is given only its own side's parts, so the checks, the AI's forms and its briefing follow by themselves. The world of a battle holds both.

**Vehicles as drawn.** Each hull takes only the turret and gun it is drawn with. The commander chooses the plates, the engine and how many. The first faction goes on building freely from parts, which is a real difference between them.

**Drawing.** A hull of the second faction names its shape (`"shape": "sloop"`). The viewer takes the drawing from that, and what the men wear from the side's faction. A test checks that what is drawn lies inside the box that shells hit.
One new file, `viewer/battle/fielded.js`, gives a drawn vehicle what a battle asks of it.

**Wrecks and hit marks.** Hit marks sit on the drawn plates. A lost vehicle has the four looks of the others: left, knocked out, burnt out, blown up. For that its lids, lamps, guards and
engine covers must be named as parts in its drawing, which needs the handover in section 5. Until stage 3 a lost vehicle stops, burns, smokes, turns black and can lose its turret, but its hatches stay shut and it shows no marks.

**Battles that exist.** Files without a faction count as the first, and hulls without a `shape` are drawn as now. A saved battle from before this is kept as a test that must open.
`fixed.py` must stay at 108 of 108 without being recorded again, in every stage, and the AI's texts for the first faction stay the same word for word.

**Scripted commanders.** The way of leading stays, the force is new. Three to begin with: `hunter` with many light tanks, `raider` with cars and light tanks, `combined` with medium tanks and squads.
Their orders like to sit behind a crest, where the medium tank is poor, so `combined` needs another place for it. The other two say plainly that they have no force for this faction.

**AI commanders.** The build text lists the side's own parts. Examples and "in test battles..." lines are the first faction's, so the second gets none until there are measured ones. Both sides are told which faction the enemy is and what
vehicles it has, and enemy machines are named so that a model understands them ("light tank", not an id).

**The squad's leader.** Man 1 of every squad carries a plain rifle and belongs to no weapon team, in all three kinds, so he is the leader. He is recognizable by what he wears, near and at middle distance, in both factions. Looks only: he gives no
bonus, and when he falls nobody takes over. He is drawn in `men.js`, `men2.js` and `squads.js`, so the design session does it.

## 4. The stages

Each is a session of its own, ends with something to watch, and comes to the owner before it goes into `main`.

| Stage | What is built | What you watch |
|---|---|---|
| **1. The choice, the light tank and the infantry** | Factions in the catalog, files and command line; contracts first. The light tank in battle, simple when lost. The second faction's dress for squads and crews | Light tanks and squads of the second faction against `hunter`, and against each other |
| **2. The medium tank and the armoured car** | Both in battle, with the jobs of section 2; first numbers | The whole force in one battle, and a handful of battles led by local models |
| **3. Hits and wrecks** | Hit marks, damage and the four looks for all three, with a full review of the models | Pictures of each wreck, and a battle with losses |
| **4. Scripted commanders and balance** | The three forces and their orders; at most two rounds of tuning; the test of section 6 | The three commanders at their best, with a table of results |
| **5. AI commanders** | Their texts, with measured advice | A few battles with local models, Haiku and Sonnet |

The leader can be drawn at any time beside these; stage 1 is the best moment, since the squads are being looked at then.

**Later, each only when the owner picks it:** guns without a turret (assault gun, tank destroyer; it would help the first faction's drawings too), the heavy tank's second turret, carrying and towing. The tankette is cheap to add once stage 3 is done.

## 5. Sharing with the design session

- **A vehicle joins** when the owner has approved its drawing and handed it over. From then on its shape, size and gun position stay as they are, because the hit boxes and marks follow them, and the sessions of this plan may work in its file: name its parts, open its hatches.
  A later change of shape goes through the owner. Until then nobody here touches the file.
- **Needed:** `sloop.js` for stage 1; `frigate.js` and `monitor.js` for stage 2. `bombard.js` shares the medium tank's hull, so it is affected by changes there.
- **Taken to belong to this plan:** `main.js`, `replay.js`, `effects.js`, `panels.js` and the new `fielded.js`. `machines.js`, `wrecks.js` and the shared drawing files are changed only if the owner agrees each time.
- If a battle shows that a drawing does not work, such as the medium tank's gun that points down too little, the owner is told and decides.

## 6. Measuring, without endless testing

| Pairing | What is needed | Battles |
|---|---|---|
| First against first | Nothing: `fixed.py` proves that it has not changed | the usual 108 |
| Second against second | Balanced by nature. Only: do battles end properly? At most 10% by time | 30 |
| **First against second** | **The one rate that matters:** three commanders against five, both sides, five battlefields | **150** |

- **Pass:** the second faction wins 40 to 60% over all. With 150 battles that is good to about 8 points, and a limit is missed only by more than that. Each unit does its job as in section 2.
- One commander alone has 50 battles, good to about 14 points: that is reported and decides nothing.
- 150 battles take a few minutes on this machine, so what costs time is tuning. It stops after two rounds; then it ships with its flaws written down, or the owner is asked.
- **If it fails:** a faction that is too weak or too strong is changed in prices first, since those change nothing one sees. A unit that does not do its job gets another job, or the owner is asked.

## 7. Decisions needed from the owner

| | Question | Recommended |
|---|---|---|
| 1 | Begin with the light tank and the infantry, then the medium tank and the armoured car? | Yes |
| 2 | Second faction's vehicles as drawn, each with its own turret and gun; commanders choose plates, engine and number? | Yes |
| 3 | The jobs in section 2, above all the medium tank as the one that cannot be flanked cheaply? | Yes, as a first try |
| 4 | No field gun is drawn for the second faction. Leave it without one? | Yes; the tank destroyer can take that job later |
| 5 | Its infantry with the same kinds, rules and prices as the first's? | Yes, at first |
| 6 | Do both sides know which faction the enemy is? | Yes |
| 7 | Three scripted commanders instead of five? | Yes |
| 8 | Even enough at 40 to 60% of 150 battles? | Yes |
| 9 | The squad's leader by looks only, drawn by the design session? | Yes |
| 10 | The handover of section 5, beginning with the light tank as it is in `main` now? | Yes, once the owner is happy with the drawing |
| 11 | Names for the factions? | "First" and "second" until the owner has some |
