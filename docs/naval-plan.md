# Naval step plan: sea zones, ports, fleets, landings and islands

Status: **approved** by the owner on 2026-12-08 ("Yes, do both"): all twelve
defaults, together with the research grant that choice 11 depends on. Section 2
is section 15 of `docs/contracts.md`, where it is pinned in full and holds where
the two differ. The rules are under "Naval rules" in the design doc.

The step sits between phases 5 and 6 ("Naval step" in the build order). Today
the sea is only a drawing: nothing moves on it and nothing crosses it. This
step makes it a place. Fleets fight for it, troops land from it, ports earn
from it, and islands become worth holding.

## 0. What was checked before writing this

- **Almost everything is coast.** On 30 generated 30-region maps (seeds 1 to
  30), 70 to 100% of regions touch the sea, 88% on average. On ten 60-region
  maps it is 70 to 93%, 82% on average. (Coastal means more than 15 map units
  of shore.) So a landing could strike nearly anywhere, and sight from the
  shore would show nearly the whole sea. Choices 6 and 9 follow from this.
- **Every capital is coastal:** 80 of 80 on those maps. Taking a capital wins
  the game, so a free landing rule would let one lucky fleet end a war in its
  first turns. Choice 6 rules that out.
- **Sea supply could undo encirclement.** In phase 4 a pocket withers because
  it has no land path home. With this much coast, "any coast is supplied"
  would save almost every pocket. Choice 7 asks for a port or a transport.
- **Ships do not fit in `state.units`.** Movement, fog, capacity, supply,
  setup and the briefing all look a unit's `region` up in `map.regions`. A
  ship in a sea zone would break each of them. Ships get their own collection,
  as the geography step expected of sea zones ("a separate kind of space with
  their own ids").
- **Islands break one map rule.** `GameMap.validate()` requires the land to be
  one connected graph. Retreats, the scripted leaders and the split between
  the nations rely on it. That is why islands are in stage B, after crossings
  work.
- **The generator already has the sea cells.** It drops the Voronoi cells that
  are not land. Grouping those cells gives the zones, and a separate random
  generator (as the oil and steel deposits have) leaves the land of every
  existing seed unchanged.
- **Tokens.** A turn-1 briefing is now about 6,300 tokens by the Ollama
  estimate. In the phase 5 demo a one-call turn read 7,500 to 8,200 real
  tokens, tools included, of a 16,384 context. The budget for this step is
  **at most 500 more tokens** on a turn-1 briefing, measured at each stage.
- **Technology barely arrives,** so a naval tech field would hardly be seen
  today. See "Depends on" below.

## 1. The choices that shape how it feels to watch

Each choice has a recommended default. "Approve" means all twelve. The numbers
are first guesses, to be tuned in the playtests.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How the step is built** | Two stages. **A:** sea zones, ports, fleets, sea battles, landings and supply by sea. **B:** islands, blockade, shore bombardment and the naval tech field. Each is built, reviewed and playtested before the next. You get a short report after A, and the demo and the go-ahead after B. | Stage A only, then on to phase 6. Quicker, but no islands. |
| 2 | **Navy is a game setting** | On for new games whose map has sea zones and that play with the economy and supply. `--no-navy` gives exactly the phase 5 game. Old runs read as navy off. | Always on with a sea. The A/B playtests and the pinned tests need the switch. |
| 3 | **The sea** | 6 to 8 large zones around a 30-region continent, each with a name, an id (`s01`), neighbouring zones and the regions on its shore. Zones have no owner. You **control** a zone when you have warships there and the enemy has none. | Many small zones. Finer manoeuvre, but more tokens, and fleets that never meet. |
| 4 | **Ports** | A new building: 30 points, 2 steel, 3 turns, one level, coastal regions only. Ships are built, and troops embark, only at your own port. Each nation starts with one, in a coastal city. A captured port is kept, and it can be bombed (after factory and rail, before fort). | Every coastal city is a port for free. Simpler, but there is nothing to capture, bomb or blockade. |
| 5 | **Ships** | Three types: **destroyer** (cheap), **battleship** (dear, slow to build, needs much steel) and **transport** (carries 2 units, cannot fight). A ship moves 2 zones a turn and recovers beside an own port. Each side starts with 2 destroyers and 1 transport, so the sea is alive from turn 1 even if a model builds no ships. Fleets that end in the same zone fight with the land battle's rounds and random spread. The loser falls back towards its nearest port. | No ships on the map, only a naval strength per zone. Cheaper, but there are no fleets to watch. |
| 6 | **Landings** | One order: `{"type": "land", "target": "r17"}` for a unit at an own port. The engine finds the transport. The crossing and the assault happen in one turn, after the sea battles, so troops never wait at sea. Losing the sea battle or the transport cancels the landing. Landing units attack at x0.5. **A capital cannot be landed on:** it must be taken by land, though a landing next door is fair game. | Capitals can be landed on at x0.5. More sudden endings, and every nation must garrison its capital all game. |
| 7 | **Supply by sea** | A cut-off group of regions is in supply when it touches a zone joined to one of your supplied ports through zones the enemy does not control, **and** it has a port of its own or one of your transports is in that zone. So a beachhead lives while its transport stays, and a pocket on the coast can be saved by a fleet but not by accident. | Only ports supply. Beachheads then wither from their first turn, and most landings fail. |
| 8 | **Why a navy pays (stage B)** | A port earns 3 points a turn. It is **blockaded** when the enemy controls every zone it touches: it then earns nothing and passes no supply. Battleships beside a coastal battle add their guns to their side, at most 2 ships a battle. | Blockade cuts supply only. Simpler, but a nation that never lands anything could ignore the sea. |
| 9 | **Fog at sea** | You see a zone where you have a ship or beside which you have a port, not every zone your coast touches. Enemy fleets you lose sight of are remembered like land units. Recon may target a zone. | Any own coast sees its zone. With 88% of regions coastal, that shows nearly the whole sea. |
| 10 | **Islands (stage B)** | 2 to 4 of the map's regions become islands, the same number on each side. `--regions 30` still means 30 regions. Islands lean towards oil and steel, so they are worth a landing. Capitals stay on the mainland. | Neutral islands to race for. Fun, but the engine has no unowned land, and adding it touches income, fog, supply and the viewer. |
| 11 | **Naval technology (stage B)** | A sixth field, `naval`, with the same years and costs. **L1** cruiser, **L2** ships move 3 zones, **L3** landings attack at x0.75. No submarines or carriers in this step. | No field. Ships stay as they are for the whole era. |
| 12 | **The viewer** | Zone borders drawn faintly in the water and tinted by whoever controls them, fleet markers with ship counts, port marks, an arrow for each landing, and sea battles in the event log. The belief view covers the sea too. | Fleets and ports only. |

### Depends on: how fast technology arrives

Choice 11 is only worth building if research produces levels. The free research
grant (contracts 13.12) was approved and built the same day, so it stays in
stage B.

### The risks to watch

- **Wars could end sooner or become one-sided,** because a landing opens a
  second front that the defender must garrison.
- **The fleet could drain the land war.** Points spent on ships are not spent
  on the front, and tech games already draw 14 times in 18.
- **Local models may ignore the sea,** as they ignored construction in the
  phase 4 and 5 demos. The starting fleet and the one-line landing order are
  meant to help.

After each stage I play the 9 scripted pairs on seeds 42 and 7, 60 turns, navy
on against `--no-navy`. I compare results, the turn each game ends, captures,
landings tried and held, ships built and sunk, pockets saved by sea, and points
spent on ships. Stage A is reported with numbers before stage B starts.

**Cost.** None. Playtests use scripted leaders and `qwen3.5:9b` through Ollama.

## 2. Stage A contracts in outline

Every new field is left out of files when navy is off, so navy-off runs stay
byte-identical to phase 5.

- **Settings:** `navy: bool = False`, written only when true. `from_dict`
  refuses it without the economy and supply. The runner refuses it on a map
  without zones. The command line gains `--no-navy`.
- **Map:** optional `sea_zones`: `[{"id": "s01", "name", "neighbors": ["s02"],
  "coast": ["r03", "r07"], "center", "polygons"}]`. `validate()` checks that
  ids are unique, neighbours are symmetric, coast regions exist and the zones
  are connected. Zones come from their own random generator, so a seed's land
  is unchanged.
- **Catalog:** a `ships` section (cost, men, oil, steel, build turns, attack,
  defense, strength, speed, `carries`), a `port` building with `coastal: true`,
  and the naval rules (`landing_attack_mult` 0.5 and so on).
  `Catalog.for_settings` strips all of it when navy is off, as it does for tech.
- **State:** `GameState.ships: dict[str, Ship] | None`, with
  `Ship(id, nation, type, zone, strength, order)` and ids `n1`, `n2`, ... so
  they never collide with unit ids. Ship builds use the existing queue.
- **Orders:** `fleet` (`[{"ships": [...], "target": "s03"}]`), the `land` unit
  order, and ship types in `builds` at a port. A bad entry is rejected on its
  own with a reason, as today. A missed deadline keeps fleet orders and drops
  landings.
- **Turn resolution:** after orders are applied and before land movement:
  (1) ships move; (2) sea battles, zones in id order, from a new stream
  `rng_for(seed, turn, "naval")`; (3) control is worked out; (4) landings are
  matched to transports in unit id order, then join the land phase's first tick
  as assaults. Supply (`supply.connected`) then takes the sea links into
  account.
- **Events:** `ship_move`, `sea_battle`, `ship_sunk`, `ship_built`, `landing`
  and `landing_cancelled` (with the reason).
- **Fog:** beliefs gain the visible zones and the remembered enemy ships, with
  the memory length used on land.
- **Briefing:** the static part gains the zones with their coasts, the ship
  types and the sea rules. The situation gains one SEA line per zone that holds
  something known.
- **Scripted leaders:** the aggressor lands behind the front when a weakly held
  coast is in reach. Balanced guards its port's zone and lands when ahead. The
  turtle keeps its fleet home. All play with 0 rejected orders.

## 3. Stage B in outline

Its contracts are written when it starts, from choices 8, 10 and 11: the
generator's islands and the relaxed connection rule (land and sea together are
connected), port income and blockade, shore bombardment, and the `naval` field.

## 4. Parts

Built one after another, except where marked. Model and effort follow the table
in `docs/coordinator.md`, by the nearest kind of work.

| Part | Owns | Model, effort |
|---|---|---|
| A1. Sea zones in the map format and the generator | `mapgen.py`, the map half of `model.py`, tests | sonnet, medium |
| A2. Settings, ships, ports, fleet movement, sea battles, landings, sea supply, order validation, command line | `model.py`, `data/catalog.json`, a new `engine/naval.py`, `engine/`, `supply.py`, `orders.py`, `setup.py`, `runner.py`, `cli.py`, tests | opus, high |
| A3. Fog at sea, briefing, orders format, tools | `fog.py`, `briefing.py`, `leaders/tools.py`, `leaders/local.py`, `leaders/claude.py`, tests | opus, high |
| A4. Scripted leaders (in parallel with A5) | `leaders/scripted.py`, tests | opus, high |
| A5. Viewer (in parallel with A4) | `viewer/` | sonnet, medium |
| A6. Fresh code review of stage A | read-only | opus, high |
| A7. Playtest analysis of stage A | scratch only | opus, high |
| B1 to B6 | the same split for stage B | as above |

Between parts I read the diff, run the suite and play a real game end to end
before calling a part done.

## 4. Handoff to stage B

Stage A is done (2026-12-08; findings and decisions in `Project Brainstormings.md`, formats in
contracts section 15). Navy is on by default; `--no-navy` gives exactly phase 5. Stage B is part of
the owner's approval of all twelve defaults, so it needs no new go-ahead to start. Its end does:
a demo game and the owner's go-ahead close the naval step.

**What to build** (choices 8, 10 and 11 above):

- **Islands:** 2 to 4 regions per map become islands, as many on each side, leaning towards oil and
  steel; capitals stay on the mainland; `--regions` still counts every region. The map's land need
  no longer be connected by itself: land and sea together must be. Check what this does to supply,
  fog, the scripted leaders' land paths and the viewer.
- **Port income and blockade:** a port earns 3 points a turn. It is blockaded when the enemy controls
  every zone it touches: then it earns nothing and passes no supply.
- **Shore bombardment:** battleships beside a coastal land battle add their guns to their side, at
  most 2 ships a battle. This is the battleship's reason to exist: in stage A nobody bought one.
- **Naval tech field** `naval`, same years and costs as the others: L1 cruiser, L2 ships move 3
  zones, L3 landings attack at x0.75. No submarines or carriers.

**How, as in stage A:** contracts first (new section 16, or 15.11 on), then the parts, delegating
with the model and effort table in `docs/coordinator.md`; review (opus, high, given the code, not
conclusions) and playtest analysis (opus, high) at the end. Then the demo game on `qwen3.5:9b`,
the end-of-step report and the owner's go-ahead.

**Fixed points:**

- `--no-navy` must stay byte-identical to phase 5: `tools/naval/baseline.py` (see its README) after
  every part. Navy games will change; that is expected.
- The naval briefing may add at most 700 tokens over `--no-navy` for A and B together (contracts
  15.8); stage A uses 421 to 496 (446 on seed 42).
- Scripted leaders must use every new rule with 0 rejected orders, and keep `SEA_GARRISON`.
- The playtest compares navy against `--no-navy` on the 9 pairs, seeds 42 and 7, plus a wide set
  (stage A used 101-160 and 201-260) with `tools/naval/play.py`. Stage A's navy numbers are the
  baseline for B: 298 of 1080 wide-set games decided, 43 ended by turn 10, 2 by turn 5,
  34.6 captures a game.

**Open items carried over:**

- `qwen3.5:9b` never landed or built a ship. Stage B adds reasons to use the sea; check the demo
  for it, and consider briefing wording if it still ignores the sea.
- The turtle never wins and loses more with navy (106 of 480 mixed games).
- Claude's strict schema with `research` is still unchecked: no Anthropic credentials here.
- Battleship balance: revisit once bombardment exists (a stronger battleship alone changed nothing).

## 5. Stage B status

Stage B is built, reviewed, playtested and approved (2026-12-09; formats in contracts section 16, decisions
made while building in 16.10, findings and the owner's open decisions in `Project
Brainstormings.md`). Commits 19d8c8c (contracts), f34539b (B1 map), f3820a5 (B2 engine), b1e8161
(B3 briefing), 9b5de72 (B5 viewer), 018e1e9 (B4 scripted leaders), 0c8db45 (B6 review fixes),
0af11d5 (B7 tooling). The demo game is `runs/naval-b-demo`; `runs/naval-b-scripted` shows every
stage B rule in the viewer.

**The naval step is done** (2026-12-09). The owner gave the go-ahead and kept the recommended
option in all four "Naval stage B decisions": bombardment stays at 6 a ship and at most 2 ships a
battle, islands keep the supply rule of contracts 16.2, the scripted leaders keep `naval` last in
their plans, and blockades by a lost fleet stay. If bombardment is ever retuned, rerun the
playtest with `tools/naval/batch.py` (see its README) and replace the stage B findings table.

**Fixed points still holding:** `--no-navy` is byte-identical to phase 5
(`tools/naval/baseline.py`, "different: none" at 0af11d5); navy adds at most 692 briefing tokens
over `--no-navy` on turn 1 (budget 700); 0 rejected orders by the scripted leaders.

**Open items carried over to phase 6:**

- `qwen3.5:9b` now lands (two landings in the demo) but builds no ships and leaves islands,
  blockade and bombardment alone. Research is paid in field order, so a model that spreads its
  points over every field never funds `naval`, the last one; worth a line in the briefing, or a
  different payment order, when model leaders get attention.
- The turtle never wins and loses more with navy (117 of 480 mixed games).
- Claude's strict schema with `research` is still unchecked: no Anthropic credentials here.
- Viewer nit, probably older than stage B: a battle's summary can say "no units destroyed" while
  its own lines show both defenders destroyed (`runs/naval-b-scripted`, turn 33, Osia). **Fixed
  2026-12-12:** the defenders were destroyed after the battle with no way to retreat; the loss line
  now names them, and units lost later in the same turn.
