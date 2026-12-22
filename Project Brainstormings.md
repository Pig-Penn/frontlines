# Frontlines Project Brainstorming

## Overview

Frontlines is a turn-based war simulation where every strategic decision is made by an AI leader controlling each nation. This simulation includes two nations (for now) on a large map, a complex points-based economy for unit production, and a slow, complex technology progression system.

AI leader's are bounded by the limits set by the simulation (economy, technology, turn, etc.), but, they are allowed a high degree of freedom. They are allowed to create their own doctrines, complex plans, and documents; create their own buildings, units, and defenses; delegate, control, and use other AI models to create their own "generals", "assistants", "planners", etc. to assist them. AI leader's are overall allowed to do pretty much whatever they want.

## Era

While Frontlines takes place in a fictional alternate universe, **technologically speaking**, Frontlines begins somewhere around the 1910s or 1920s (this can vary per simulation, and should be decided during simulation start) and end around the 1950s or 1960s (this can vary per simulation, and should be decided during simulation start).

## Design Decisions

Decided during the planning session on 2026-12-04. Anything marked "later" is intended but not part of the first builds.

### Purpose

Frontlines is a personal sandbox. A war that is fun to watch matters more than strict fairness or statistical rigor.

### Simulation settings

These are chosen when a simulation starts, alongside the era:

- **Scale:** turn count, map size and unit caps. Build and test at small scale.
- **Game time per turn:** one month by default. A small run covers about five years (60 turns). A full era is roughly 500 to 600 turns.
- **Models per side:** set per side, defaulting to the same model for both, so outcomes come from decisions and not model strength.
- **Map:** generated from a seed, or loaded from a hand-authored file.

Technology barely moves in a small run. Seeing real tech change means running a longer simulation.

### Map

- The map is a network of regions. Each region has terrain, an owner, resources and a unit capacity.
- A front line is every border between regions with different owners.
- Generated and hand-authored maps share one file format. The seeded generator is built first; hand-authored maps are files in the same format.

### Turns

- Turns are simultaneous. Both leaders receive a briefing, think in parallel and submit orders without seeing the other's.
- The engine then resolves movement, combat, production and research in one pass and writes the new state to a file.
- Each nation has a real-time deadline per turn. If it misses the deadline, its units carry on with their previous orders.

### Information and messaging

- The engine holds the true state. Each leader sees only what its units and recon reveal.
- Leaders can send each other free-text messages, delivered at the start of the next turn. Nothing enforces a promise, so deception is possible.
- Messages are talk only. Anything the engine must act on (such as peace) is a structured order.

### Units, buildings and defenses

- For now there is a fixed catalog. The engine defines every unit, building and defense, and leaders choose what to build.
- Every catalog entry is stored as data (a stats record), not code.
- Later: leaders design their own entries by spending points on stats within caps set by their tech level. Because entries are already data, this needs no engine rewrite.
- Doctrines, plans, documents and command structure are freeform from the start.

### Economy

A basic production-points income, plus four pressures:

- **Manpower:** a population pool that limits how many units can exist and is slow to replace.
- **Supply lines:** units need a connected route home to fight at full strength. Cutting it encircles them.
- **Strategic resources:** oil, steel and similar, found in specific regions.
- **Infrastructure:** factories, rail and fortifications that are built over time and can be bombed or captured.

### Technology

- Leaders fund fields such as armor, aviation or industry.
- Field levels rise slowly, with some uncertainty, and unlock new catalog entries.
- The era calendar sets the overall pace.

### How a war ends

- **Capital capture:** taking the enemy capital (or a set of key regions) wins outright.
- **Collapse:** a nation loses when its economy or army can no longer function.
- **Negotiated peace:** one leader submits a formal peace or surrender proposal, and it takes effect when the other accepts it as an order.
- **Era end:** reaching the era's final turn with no winner is a draw. The viewer shows a strength comparison but declares no winner.

### AI leaders

- Claude models come first. Other providers and local models plug in through one provider-neutral interface: briefing in, orders out.
- The engine hosts each leader's loop, using the Claude API with tools such as "read my documents", "write a document", "query a region", "brief a general" and "submit orders".
- Each nation has a persistent document workspace. These documents are the leader's memory across turns, and the engine state is the single source of truth it re-reads each turn.

### Delegation

- Leaders can create generals, planners and other subordinates.
- Subordinates running on Claude cost in-game command points, drawn from the economy. Staff size is a strategic choice.
- Subordinates running on local models cost no command points. They are limited by the per-turn deadline instead.
- The design does not depend on any particular local model or hardware.

### Stack

- Python for the engine and AI orchestration.
- A browser viewer for the map and replays. It reads the per-turn state files, so the two halves stay independent and replays come for free.
- The viewer can show the true map beside what each side believes.

### Phase 1 rules

Decided on 2026-12-04 when planning phase 1. The exact file formats, resolution steps and code interfaces are in [docs/contracts.md](docs/contracts.md).

- **Front from turn 1:** the map is fully split between the two nations, with capitals on opposite sides and no neutral land.
- **Polygon map:** the generator produces irregular regions (about 30 for a small game) drawn as a real map. Hand-written maps may omit the shapes.
- **Units:** four types (infantry, cavalry, artillery, tank). Each unit has its own id and strength. A region holds at most its capacity of one nation's units.
- **Standing orders:** a unit keeps its order (move to a region, or hold) across turns until it is replaced or completed. This is what "carry on with previous orders" means on a missed deadline. Builds are one-shot and are skipped on a missed deadline.
- **Battles resolve within the turn:** if the attacker fails to break the defender it falls back and tries again next turn. A beaten defender retreats to an adjacent friendly region, and is destroyed if there is none. A region never ends a turn holding both armies.
- **Flanking:** attacking one region from several regions at once gives a bonus.
- **Recovery:** a unit that did not fight and sits in friendly territory regains some strength each turn.
- **One resource:** production points, earned from owned regions and spent on units, which are built in cities.
- **Unit cap:** a per-nation cap from the simulation settings stands in for manpower until phase 4.
- **War diary:** each leader returns a short commentary line per turn, shown in the viewer.
- **Rejected orders:** an invalid order is dropped with a reason, the rest are kept, and the leader is told the reasons in its next briefing.
- **Draws:** reaching the last turn, or both capitals falling in the same turn, is a draw.
- **Starting force:** each side begins with the same mixed force (14 units on a 30-region map): infantry garrisoning the capital, and infantry, artillery, cavalry and one tank along the border.
- **What a leader sees:** in phase 1 a leader sees every enemy unit and its strength, but not the enemy's standing orders.
- **Missed turns:** a model refusal, a cut-off or unreadable reply, a timeout or an API error all count as a missed deadline. There is no automatic fallback to another model, because each side's model is a game setting.
- **Run safety:** a run can carry a cost cap and stops when it is passed. A run stops if one leader fails three turns in a row with an API error. A Claude model with no entry in the price table cannot be used. A call that finishes after its deadline is still counted in the cost.

- **Local models, early:** a simple local-model leader was pulled forward from phase 6 on 2026-12-04, so games can be played before Claude credentials are set up. It talks to Ollama, makes one call per turn like the Claude leader, and costs nothing. Subordinates on local models and command points remain phase 6 work.

### Phase 2 rules

Decided with the owner on 2026-12-04. The exact formats are in section 7 of [docs/contracts.md](docs/contracts.md); the plan is [docs/phase2-plan.md](docs/phase2-plan.md).

- **Fog is a game setting,** on by default for new games (`--no-fog` turns it off). With fog off a game is the phase 1 game.
- **Sight:** each unit sees its own region and the regions next to it; cavalry sees two regions out. A region with none of your units sees nothing beyond itself, so a gap in a line is a blind spot.
- **Ownership is never hidden:** with two nations and no neutral land, both always know who holds every region, so the front line and each side's income are public.
- **Hidden:** enemy units out of sight, and the enemy's production points, unit count and total strength. Units in sight are seen exactly.
- **Recon:** one mission per turn for 8 production points, revealing the target region and every region next to it, accurately, in the next briefing. The enemy is not told.
- **Memory:** the engine remembers where enemy units were last seen, for up to 6 turns, until leaders get their own memory in phase 3.
- **Messages:** one free-text message per turn, up to 1,000 characters, delivered at the start of the next turn. A briefing shows the message received and the one sent last turn. Scripted leaders send short canned messages.
- **Viewer:** opens on the true map, with a switch to each side's view and a side-by-side mode.

### Phase 3 rules

Decided with the owner on 2026-12-05 (all eight defaults of [docs/phase3-plan.md](docs/phase3-plan.md)). The exact formats are in section 8 of [docs/contracts.md](docs/contracts.md).

- **Memory is a game setting,** on by default for new games (`--no-memory` turns it off). With memory off a game is the phase 2 game.
- **Documents:** each nation keeps up to 8 documents of up to 2,000 characters, stored in every turn file. They are its only memory from one turn to the next; the enemy never sees them.
- **Tool loop:** every AI leader, Claude or local, plays a turn in up to 6 model calls (5 on Ollama), using tools to read, write, append and delete documents and to look back at its own view of an earlier turn. The turn ends when it calls `submit_orders`. There is no `query_region`: the briefing already shows everything the nation can see.
- **Briefing:** lists the nation's documents (name, size, turn last written, first line). Full text comes through `read_document`.
- **Missed turns:** document changes count if the leader returned before the deadline, even without orders. A leader cut off at the deadline keeps nothing from that turn.
- **Engine memory stays:** the 6-turn "last seen" memory of enemy units from phase 2 is kept; documents come on top of it.
- **Scripted leaders** under fog keep a "recon log" document and skip a recon target found empty in the last 4 turns.
- **Viewer:** a Documents panel per nation shows what changed each turn and the turn's tool calls.

### Geography rules

Decided with the owner on 2026-12-05 (all eight defaults of [docs/geography-plan.md](docs/geography-plan.md)). The exact formats are in section 9 of [docs/contracts.md](docs/contracts.md).

- **Geography is on for new maps.** `run` and `mapgen` make geography maps unless given `--flat`, which gives exactly the old maps. It is not a game setting: a map file carries its own geography.
- **Sea, peaks and lakes are shapes, not regions.** They have no owner and no neighbours, so nothing enters them. Sea zones come in the naval step.
- **Land:** one continent with sea on every side; `--regions 30` still means 30 land regions, with about one peak range or lake per 10 of them.
- **Rivers** run along region borders, two or three on a 30-region map. A unit attacking across a river has its attack multiplied by 0.7, judged per unit by the border it crosses; clashes, sight, recon and retreats ignore rivers. A route across a river costs 1 more, and crossing does not stop movement.
- **Fair and open maps:** land connected, each nation connected, a front of at least `max(3, regions // 10)` borders, plus the existing capital and production checks.
- **Briefing:** a `~` before each neighbour across a river and one rule line; nothing about coasts until the naval step.
- **Viewer:** sea and coastline, peaks and lakes, rivers along borders, legend entries.

### Phase 4 rules

Decided with the owner on 2026-12-05 (every default of [docs/phase4-plan.md](docs/phase4-plan.md) except that the unit cap goes when economy is on). Stage A's exact formats are in section 10 of [docs/contracts.md](docs/contracts.md).

- **Economy is a game setting,** on for new games; `--no-economy` gives exactly the phase 3 game. Old runs read as economy off.
- **Manpower:** each nation has a pool of men, starting at 60 and growing by its regions' men each turn (1 a region, 2 a city, 3 a capital). A unit costs men as well as points (infantry 10, cavalry 8, artillery 6, tank 6), and recovery costs 1 man per point of strength regained. When the pool runs dry, units recover in unit-id order until it is empty.
- **No unit cap with economy on.** Men, points and city capacity are the only limits. Economy-off games keep the cap of 40.
- **Buildings,** one construction per region at a time, built with points through a `construct` order: factory (40 points, 4 turns, +2 production a level, 2 levels), fort (20 points, 2 turns, defender power x1.2 a level, compounding, 2 levels), rail (10 points, 1 turn). On capture a construction is lost, forts are destroyed, a factory loses a level, rail is kept. Men and points are never refunded.
- **Rail** moves up to 4 units a turn between a nation's own railed regions, joined by its own railed regions, before the movement ticks; a unit moved by rail then holds.
- **Under fog,** enemy buildings are seen only in sight and remembered like units; enemy men are hidden.
- Stage B (oil and steel) follows the plan's choice 7; its formats are section 11 of the contracts.
- **Supply (stage C, contracts section 12):** a region is cut off when no chain of its owner's regions joins it to the owner's capital (rivers do not block; ownership is public, so both sides know). Units out of supply fight at x0.7 (judged at the start of the turn, from what the leaders saw), do not recover and lose 1 strength a turn after movement, and are destroyed at 0. A cut-off region gives no points, men, oil or steel, and nothing can be built or constructed there; queued units and constructions there pause until it is joined again (a decision beyond plan choice 8, so a pocket gets no reinforcements or forts). A `!` marks cut-off regions in the briefing. Supply is a setting on for new economy games (`--no-supply` turns it off); economy games begun before stage C keep the stage A or B rules.

### Phase 5 rules

Decided with the owner on 2026-12-05 (all ten defaults of [docs/phase5-plan.md](docs/phase5-plan.md)). Stage A's exact formats are in section 13 of [docs/contracts.md](docs/contracts.md).

- **Two stages.** Stage A: research, the era calendar and the new ground and industry entries. Stage B: aviation (recon, then bombing buildings). After stage A the owner gets a short report with numbers; the demo game and the go-ahead come at the end of stage B.
- **Tech is a game setting,** on for new games but only with the economy on; `--no-tech` (or `--no-economy`) gives exactly the phase 4 game. Old runs read as tech off. A tech-off game sees the catalog with every tech-gated entry removed, so its files and briefings are byte-identical to phase 4's.
- **The era calendar sets the pace.** Each level has a historical year. Researching it early costs 30% more for each year early; late costs 10% less for each year late, down to half price. The turn length (`--months-per-turn`) is the pace dial: at 1 month a turn a 60-turn game reaches level 1 only with steady funding, at 3 months most fields reach level 2.
- **Funding is a standing allocation** of points a turn per field, kept until changed and across missed turns, paid from what is left after builds, constructions and recon, so it never blocks a build. Since 2026-12-08 each nation also gets 20 free research points a turn, all to the field it funds most.
- **Uncertainty:** once a field's progress reaches the next level's price, each turn has a 50% chance of the breakthrough, certain at 1.5 times the price; extra progress carries over.
- **Fields,** levels 0 to 3, years 1925, 1933 and 1940, base costs 300, 600 and 1,000: infantry (motorized, machine-gun, mechanized infantry), armor (medium tank, +10% to armor units, heavy tank), artillery (heavy artillery, anti-tank gun, self-propelled gun), industry (+10% production a level, factories to level 3 at industry 2). Aviation is stage B. Old types stay buildable.
- **The new units cost more oil and steel,** so resources bind; research costs only points.
- **Under fog** enemy levels are hidden. Seeing an enemy unit of a gated type tells you the enemy has at least that level, remembered for the game. Breakthroughs are shown only to the nation that made them.
- **Aviation (stage B)** has no aircraft on the map: L1 recon radius +1, L2 a `bomb` mission that knocks a level off a building, L3 two missions and unit damage.
- **Leaders are told** the whole tech table once in the static part, and one TECH line in the situation; the viewer gets a tech panel, breakthroughs in the event log and a glyph per new unit type.

### Naval rules

Decided with the owner on 2026-12-08 (all twelve defaults of [docs/naval-plan.md](docs/naval-plan.md)). Stage A's exact formats are in section 15 of [docs/contracts.md](docs/contracts.md).

- **Two stages.** A: sea zones, ports, fleets, sea battles, landings and supply by sea. B: islands, blockade, shore bombardment and the naval tech field. A report with numbers after A; the demo and the go-ahead after B.
- **Navy is a game setting,** on for new games with the economy and supply on a map with sea zones; `--no-navy` gives exactly the phase 5 game.
- **The sea is a few large zones** with no owner. A nation controls a zone when it has warships there and the enemy has none.
- **Ports are buildings** on the coast. Ships are built and troops embark only there. Each nation starts with one port, 2 destroyers and 1 transport.
- **Landings are one order.** The engine finds the transport, and the crossing and the assault happen in one turn. Landing units attack at x0.5. A capital cannot be landed on, because every generated capital is on the coast.
- **Supply by sea** needs a route the enemy does not control and either a port or a transport at the far end, so the sea does not save every pocket.
- **Fog at sea:** a nation sees the zones where it has ships and those beside its ports, and for that turn a zone where it fought.

### Phase 6 rules

Settled on 2026-12-12 with every recommended default of [docs/phase6-plan.md](docs/phase6-plan.md), by the coordinator on the owner's instruction to settle questions itself. Stage A's exact formats are in section 17 of [docs/contracts.md](docs/contracts.md).

- **Two stages.** A: generals, command points, scripted generals, briefings, runner and viewer. B: staff officers who advise. A report with numbers after A; the demo and the go-ahead after B.
- **Command is a game setting,** on for new games; `--no-command` gives exactly the naval-step game. Old runs read as off.
- **A general** is a named commander of a list of units with a directive of up to 300 characters, created, changed and dismissed through a `command` section of the leader's orders. Units stay his wherever they go; a general with no units left is retired. At most 3 a nation.
- **Generals act at the same time as the leader,** on the directive they held when the turn began; a change reaches them next turn. Nobody waits for anybody.
- **When both order a unit, the leader wins** for that turn and an `overruled` event says so. The leader's unit list shows only the units it commands directly.
- **A general's turn** is one model call with no tools or documents. It returns move and hold orders for its own units and a report of up to 300 characters, which the leader reads next turn.
- **A general sees less than its nation,** never more: its units, the regions within 2 steps of them and those its directive names.
- **Generals' models are a game setting per side** (`--a-generals`, default the leader's spec, or `none`). A leader never picks a model, and an unpriced Claude model stops the game before turn 1.
- **Command points** are upkeep in production points: 4 a turn for each general that pays, taken before builds; a general the points cannot cover is not called. By default Claude generals pay and local and scripted ones are free (`--command-cost claude`); `all` and `none` are the other settings.
- **Missed turns:** a general that misses leaves its units on standing orders; a leader that misses loses its `command` changes, and its generals' orders still count. A game with Ollama generals defaults to 420 seconds a turn.
- **Scripted leaders** hand each separate front to a scripted general, so the whole path runs free and deterministic.
- **Staff officers (stage B):** one standing adviser a nation, with no name, appointed with a question of up to 160 characters through a `command` item (`advise`; `dismiss` with no general's name ends him). Each turn, beside the leader and on the question he held when the turn began, he reads the leader's own briefing (without the memory and orders-format parts) in one model call with no tools and writes a paper of up to 800 characters. The paper is kept in the turn's record, never in the state, and is printed in the leader's next situation (at most 300 tokens); it cannot change an outcome. He gives no orders and costs 4 points a turn when he pays, after the generals; unpaid, he is not asked. `--a-adviser` and `--b-adviser` choose who plays him (default the leader's spec; `none` on both sides is exactly the stage A game). Scripted leaders appoint one and never read the paper; a scripted adviser writes a fixed strength count. Exact formats: sections 17.16 to 17.31 of the contracts.
- **Viewer:** a Staff panel per nation, a ring on each general's units, and command events in the log.

### Phase 1 findings from scripted games

Scripted leaders (aggressor, balanced, turtle) are test tools, so these are observations to check against AI games before changing any rule.

- An aggressor against a thin defence breaks through and reaches the capital in under ten turns; a quarter to two thirds of captures in those games are walk-ins to empty regions.
- Two balanced leaders fight for all 60 turns without a result.
- One side usually reaches the 40-unit cap by turn 10 to 20, after which income has nothing to buy.
- A fully garrisoned capital is very hard to take in one battle, which can stall the end of a won war.

### Phase 1 findings from local-model games

- A 15-turn game with `qwen3.5:9b` (thinking off) leading both nations ran with no missed deadlines in 30 calls and 5 rejected orders, at about 46 seconds a turn for the pair on a GTX 1070. The front moved both ways and the game ended in a draw.
- Its play was legal and active but naive: both sides repeatedly announced an immediate capital capture, and fighting died down near the end.
- Thinking depends on the model: `gemma4:e4b` with thinking on gave valid orders in one call (about 2,000 tokens, under 90 seconds), while `qwen3.5:9b` with thinking on used all 8,192 reply tokens without answering.
- The briefing measured about 3,900 tokens on turn 1 and 4,700 by turn 15 on a 30-region map.

### Phase 2 findings

From scripted games (6 matchups, 4 seeds each, 60 turns, fog on against fog off):

- Fog barely changes scripted play (spot-checked by the coordinator on three of the pairs): every game ended with the same result on the same turn. Scripted leaders only attack regions next to their own units, and those are always in sight.
- Recon is flown mostly by turtles and losing sides whose cities are full. Spending every spare point on recon starved the turtle's builds, so scripted leaders now fly it only with points their builds cannot use.
- Scripted leaders re-fly the same recon target every other turn, because an empty finding is not remembered.
- The phase 1 capital stall is unchanged: a fully garrisoned capital still stalls a won war.

From local-model games (`qwen3.5:9b`, thinking off, mirror, 15 turns, fog on):

- Three games ran with no missed turns, at 30 to 45 seconds a turn for the pair. Two were 15-turn draws. The third (`runs/phase2-demo`, on the final code) ended on turn 4: Ardenia saw two Valmark units next to its capital and still moved all but one defender out, and the capital fell. The model samples at temperature 0.7, so the same seed gives a different war each time.
- Prompts were 4,200 to 6,000 tokens, at 2.8 to 3.0 characters per token. The local leader's estimate and reply allowance were retuned so a fogged briefing stays in an 8,192-token context, fully on the 8 GB GPU, at least through the 15-turn games played; a 16,384 context spilled part of the model to the CPU. A 60-turn game with full armies may still step up to 16,384 late on (slower, not broken).
- The model flies recon almost every turn, usually over the enemy capital. It rarely sends messages (7 in the demo game), and they are boasts about an imminent capital assault rather than deception.
- It often gives orders to enemy unit ids it sees in the briefing: 21 to 40 rejected orders a game, against 5 in the phase 1 game.

Known gap: unit ids come from one counter shared by both nations, so gaps between a nation's own new unit ids hint at enemy builds. Left open.

### Phase 3 findings

From scripted games (all 9 strategy pairs on seeds 42 and 7, 40 turns, fog on, memory on against off):

- Memory changes no scripted outcome: all 18 games ended with the same result on the same turn either way. Recon logs stay small (under 800 characters of the 2,000 allowed), and aggressors keep none because they fly no recon.
- The recon log stops re-flights of a target found empty (24 to 0 in turtle against turtle on seed 42), but most re-flying is over targets that did hold enemies, so the phase 2 finding is only partly fixed.

From local-model games (`qwen3.5:9b`, thinking off, mirror, fog and memory on):

- The demo (`runs/phase3-demo`, 15 turns) was a draw with no missed turns in 30 nation-turns. A turn took about 90 seconds for the pair (24 to 170 seconds per nation), against 30 to 45 in phase 2, at 1.5 model calls a turn on average.
- Documents were used unevenly. Both nations wrote a `war_plan` early. Ardenia rewrote its plan six times as short "TURN n PLAN" notes, kept the same target (the enemy capital) throughout, and its commentary followed the plan; it read the plan once. Valmark wrote one 1,952-character plan on turn 2, ending mid-sentence, and never touched it again. No nation used `append_document`, `delete_document` or `past_turn`.
- Rejected orders fell to 15 in the game (21 to 40 in phase 2 games). Only 3 were orders to enemy units, phase 2's main cause; 8 were recon missions beyond one a turn. This is one game, so it may be noise.
- The loop runs in a 16,384-token context on every turn, not 8,192: the fogged briefing, the tool definitions and the loop's headroom come to 10,000 to 11,000 estimated tokens. Part of the model then runs on the CPU, which is slower but works. Measured prompts averaged 6,000 to 7,300 tokens a step, so the estimate is cautious.
- Before two fixes, 3 of 12 nation-turns in a 6-turn game missed because the model wrote a long analysis as reply text, cut off at 1,536 tokens after about 150 seconds. A cut-off reply now gets a note and another step, and a step's reply allowance is 1,024 tokens. The prompt also says reply text is not read and plans belong in documents.
- The model sometimes sends `unit_orders` as a string, once with the rest of the orders swallowed into it. `submit_orders` now recovers both shapes and logs any string it cannot.

### Geography findings

From the generator: every map generated over 200 seeds at 8 to 12 and 30 regions and 30 to 50 seeds at 50 to 120 regions, in 1.2 to 4 attempts on average (at most 20). A 30-region map averages 3 peak ranges or lakes, 2 to 3 rivers (10 river borders), a front about 5 borders wide, and about 1.4 river borders on the front.

From scripted games (all 9 strategy pairs on seeds 42 and 7, 60 turns, fog and memory on, geography against `--flat`):

- Geography does not make wars stall more: 7 of 18 games were decided either way. It changes which ones: on seed 42 two balanced leaders now finish on turn 18 instead of drawing, while aggressor against balanced or turtle now draws. About one assault in five crosses a river.
- A briefing on a 30-region geography map is about 50 tokens longer (the rule line and the `~` marks).

From the local-model demo (`runs/geography-demo`, `qwen3.5:9b`, thinking off, mirror, 15 turns, fog and memory on):

- A draw with no missed turns in 30 nation-turns, about 95 seconds a turn for the pair (as in phase 3), 1.9 model calls a turn, and 11 rejected orders, none caused by geography (mostly a second recon mission in one turn).
- The front became ragged rather than a line: Valmark took Ardenia's west coast while Ardenia pushed into the south and east.
- Ardenia made 9 of its 16 assaults across rivers, so the model did not avoid them. Valmark's commentary twice spoke of "pushing across the river", which shows it read the marks, but its attacks never crossed one. No document mentioned a river or a peak.

Known caveat: a unit sent to a distant region can follow a route that avoids a river and still cross one on its last step (contracts 9.4). It is rare and left as it is.

### Phase 4 stage A findings

The 9 scripted pairs on seeds 42 and 7, 60 turns, fog, memory and geography on, economy on against `--no-economy` (2026-12-05):

| | Economy off | Economy on |
|---|---|---|
| Draws | 11 of 18 | 11 of 18 |
| Average turn the game ended | 43.1 | 41.6 |
| Captures per game | 51.0 | 43.8 |
| Largest army | 40 (the cap) | 106 |
| Points left unspent, average over turns | 333 | 126 |
| Rejected orders | 0 | 0 |

- **Forts did not push towards draws.** The draw count is unchanged. Three results changed: seed 42 balanced-vs-aggressor went from a balanced win on turn 60 to an aggressor win on turn 29; seed 42 balanced mirror from a win on turn 18 to a draw; seed 7 balanced-vs-turtle from a draw to a balanced win on turn 16.
- **Points now get spent:** unspent points fell by more than half. Balanced leaders built 9 to 53 factories a game and laid rail; in the seed 42 balanced mirror 148 units moved by rail.
- **Armies grow past the old cap.** 12 of 18 economy games had a side above 40 units, up to 106 (turtle against balanced, seed 42). This is the growth the owner was told to expect without a cap.
- **Men bind for balanced leaders but not for turtles.** Balanced leaders kept about 35 men on average. Turtles piled up 170 to 460 men and up to 450 points with nothing left to buy: cities full, forts at level 2. The turtle mirrors are still 0-capture draws, now with 30 to 34 forts.
- **The aggressor builds nothing.** Its tank- and artillery-heavy mix runs out of points before men, so it never has points spare for buildings. Every seed 7 aggressor game ends on turns 5 to 7 exactly as without the economy.
- **Briefing size is over budget.** Economy adds 1,165 characters to a turn-1 briefing on a 30-region map with fog and memory: about 290 tokens by chars/4, 424 by the Ollama leader's estimate, against a budget of 400 for the whole phase. Most of it is the BUILDINGS table, the rail, recovery and fort rule lines, and the orders format. The owner raised the phase budget to 600 tokens (2026-12-05) rather than cut that content.
- **Review:** a fresh review found no bugs. Economy-off runs and briefings were checked byte-identical to the code before stage A, a 7,550-order fuzz found no order that validation accepts and the engine refuses, and fogged briefings leak no enemy buildings or men. Four text problems it found were fixed: fogged enemy income not counting unseen factories now says so, the recovery cost says it rounds up per unit, forts get a combat line, and rail events name regions.

### Phase 4 stage B findings

The same 9 scripted pairs on seeds 42 and 7, 60 turns, fog, memory and geography on, now with oil and steel (2026-12-05), against stage A and economy off:

| | Economy off | Stage A | Stage B |
|---|---|---|---|
| Draws | 11 of 18 | 11 of 18 | 11 of 18 |
| Average turn the game ended | 43.1 | 41.6 | 43.5 |
| Captures per game | 51.0 | 43.8 | 48.4 |
| Largest army | 40 (the cap) | 106 | 114 |
| Points left unspent, average | 333 | 126 | 117 |
| Rejected orders | 0 | 0 | 0 |

- **Oil and steel rarely bind.** A nation starts with 4 of each and earns about 3 of each a turn from 3 deposits, while a tank costs 2 and 2. Stockpiles averaged 60 to 90 in the long games; only the short aggressor games (ending by turn 15) kept them low (8 to 25). 339 tanks were built across the 18 games.
- **Deposits change hands about as often as any region.** Deposit regions are 12 of 30 and saw about 40% of captures. The scripted leaders' preference for them does not show in the numbers.
- **Results barely moved.** Two of 18 results changed against stage A: seed 42 turtle-vs-balanced went from a draw to a balanced win on turn 43, and seed 7 balanced-vs-turtle from a balanced win on turn 16 to a draw.
- **Briefing:** stage B adds about 131 tokens (Ollama estimate) to a turn-1 briefing with fog and memory; the phase now adds about 555 of its 600.
- **Review:** no bugs. Stage A and economy-off games were checked byte-identical to the code before stage B (turn files, briefings, scripted orders), resumes match, and a fuzz of 40 seeds found no accepted order the engine refuses. Fixed: the viewer drew deposits in economy-off games played on a map with deposits. Known and left: a run begun before stage B on a hand-written economy map that already had `oil` or `steel` keys cannot be resumed (the engine refuses the state); no such run exists.

### Phase 4 stage C findings

The same 9 scripted pairs on seeds 42 and 7, 60 turns, fog, memory and geography on, now with supply lines (2026-12-05), against stage B (`--no-supply` plays exactly stage B), stage A and economy off:

| | Economy off | Stage A | Stage B | Stage C |
|---|---|---|---|---|
| Draws | 11 of 18 | 11 of 18 | 11 of 18 | 11 of 18 |
| Average turn the game ended | 43.1 | 41.6 | 43.5 | 46.8 |
| Captures per game | 51.0 | 43.8 | 48.4 | 31.4 |
| Largest army | 40 (the cap) | 106 | 114 | 104 |
| Points left unspent, average | 333 | 126 | 117 | 155 |
| Rejected orders | 0 | 0 | 0 | 0 |

- **Pockets form in most games.** 15 of 18 games had at least one; only the turtle mirrors and seed 7 turtle-vs-balanced had none. Across the 18 games there were 87 `supply_cut` events covering 188 regions. The largest pocket held 13 regions, and 55 regions were rejoined.
- **Pockets fall.** 127 regions were captured while cut off. 40 units withered to nothing, and attrition took 624 strength in all. 72 queued builds waited in cut-off cities.
- **Fewer captures, from the rules; longer aggressor games, from the leaders.** Captures per game fell by a third. To tell the rules from the leaders' new behaviour, the 18 games were played again on stage C's engine with the scripted leaders from before stage C. Those leaders know nothing of supply, so they had 67 orders rejected. They captured just as little (30.7 a game) and had 106 `supply_cut` events, so the drop in captures comes from the rules. But their games ended sooner (turn 39.0 on average, 9 draws), and the seed 7 aggressor-as-Ardenia games still ended on turns 6 and 7. With the new leaders those games last until turns 25 and 41. So the stretching comes from the new scripted behaviour (breakouts and pocket targets taking units off the drive at the capital), not from the rules. In both, the aggressor's turn-1 rush often leaves a spearhead cut off when the enemy retakes the region behind it, and the seed 7 aggressor mirror (a capital win on turn 5 in stage B) becomes a draw at 60. Against stage B, two results changed, one each way: the seed 42 balanced mirror went from a draw to a win on turn 20 (14 units withered in pockets), and the seed 7 aggressor mirror from a win to a draw. Three wins came later (seed 42 aggressor mirror on turn 27 instead of 15; seed 7 aggressor-vs-balanced on 41 instead of 8; aggressor-vs-turtle on 25 instead of 5), and three came sooner (seed 42: balanced-vs-aggressor on 20 instead of 29, turtle-vs-aggressor on 14 instead of 18, turtle-vs-balanced on 35 instead of 43).
- **Oil and steel still do not bind** (stockpiles averaged 60 oil and 49 steel), and turtles still hoard points (250 to 480 unspent on average in their games).
- **Briefing:** stage C adds 57 tokens (Ollama estimate, texts only) to a turn-1 briefing with fog and memory, all from its one rule line. The phase now adds 611 against the 600 budget, 11 over. Nothing was cut; the owner decides.
- **Review:** a fresh review found no bugs. With supply off (economy off, `--no-supply`, or a manifest from before stage C) 90 game pairs and every briefing text and dict were byte-identical to the code before stage C. Resumes match, turn files are the same under different hash seeds, a fuzz of about 8,800 turns found no accepted order the engine refuses, and fogged briefings show attrition only to its own side. Its notes on wording are recorded in contracts 12.10.

- **End-of-phase demo** (`runs/phase4-demo`, 2026-12-05): a 15-turn `qwen3.5:9b` mirror game, thinking off, with fog, memory, geography, economy and supply, seed 42. It was a draw at turn 15: Ardenia held 20 regions and Valmark 10. A Valmark advance left a 6-region pocket on turn 3. Ardenia took it one region at a time over turns 4 to 11, and 4 units withered in it. Valmark's leader chose to "hold forces to defend cut-off positions" rather than break out. A 2-region Ardenian pocket on turn 9 lost one region and rejoined the other on turn 13. The leaders built only units (32 infantry, 3 cavalry), ordered no construction and moved nothing by rail. Ardenia ended with 361 unspent points. There were 14 rejected orders, half of them a second recon mission in one turn, and no missed deadlines. Each leader took 25 to 190 seconds a turn; the game took 25 minutes.

### Phase 4 end-of-phase decisions

The owner left these to the coordinator (2026-12-05):

- **Briefing budget:** the supply rule line was shortened to "Cut off (!): no own path to its capital. Units there fight x0.7, lose 1 strength a turn, never recover; no income or building." It costs 46 tokens instead of 57, so the phase adds exactly 600 tokens to a turn-1 briefing with fog and memory (Ollama estimate, texts only), on budget.
- **Supply (stage C):** kept at x0.7 and 1 strength a turn. Pockets form in most games and fall, and draws did not rise.
- **Oil and steel (stage B):** a tank at 3 oil and 3 steel and artillery at 2 steel were tried over the same 18 games. Stockpiles barely moved (oil 60 to 58, steel 49 to 37 on average), tanks built fell only from 368 to 340, and draws rose from 11 to 12. Stockpiles follow how few tanks the scripted leaders want, not the price, so the stage B costs stay. Resources should matter more once phase 5 gives them more to buy.
- **Manpower and buildings (stage A):** no rule change. The hoarding is the scripted turtle running out of things to buy, not a rule fault. Armies of up to about 104 units are the growth the owner accepted when the unit cap went.
- **Open for later:** the local model ignores the economy in the demo (no constructions, no rail, 361 points unspent). The viewer's hatching and dimming had not been seen in a browser when the phase closed. The browser pane needs approval in the desktop app, and the owner was working remotely; the event log and data were checked under Node.

### Phase 5 stage A findings

The 9 scripted pairs on seeds 42 and 7, 60 turns from 1918-01, fog, memory, geography, economy and supply on, tech on against `--no-tech`, at 1 and at 3 months a turn (2026-12-05). `--no-tech` plays exactly phase 4 stage C, and its games are the same at both turn lengths (only the dates differ), so it is one column. "First leaders" is the scripted research behaviour as first built; "final" is after the review (contracts 13.11).

| | No tech | Tech, first leaders, 1 month | Tech, final, 1 month | Tech, final, 3 months |
|---|---|---|---|---|
| Draws | 11 of 18 | 12 of 18 | 14 of 18 | 14 of 18 |
| Average turn the game ended | 46.8 | 44.4 | 51.3 | 51.3 |
| Captures per game | 31.4 | 25.9 | 24.6 | 24.7 |
| Largest army | 104 | 115 | 112 | 112 |
| Units built per game | 96.6 | 75.4 | 93.9 | 94.2 |
| Construction points per game | 553 | 69 | 468 | 515 |
| Research, share of income | 0 | 53% | 33% | 33% |
| Points left unspent, average | 155 | 36 | 48 | 47 |
| Oil / steel stockpile, average | 60 / 49 | 65 / 59 | 72 / 62 | 72 / 62 |
| Breakthroughs (games with one) | - | 22 (12) | 19 (13) | 43 (15) |
| New-type units built (18 games) | - | 10 medium tanks | 0 | 1 medium tank |
| Rejected orders | 0 | 0 | 0 | 0 |

- **Snowballing is untested: technology barely arrives.** The playtest could not show a snowball, because almost nothing new reached the field. No breakthrough came before turn 26. At 1 month a turn the 19 breakthroughs came on turns 37 to 58, all level 1; at 3 months the 43 came on turns 26 to 59, with a single level 2 (turtle artillery, turn 59). Only one decisive game in all 36 tech games had any level when it ended. Levels follow the region lead rather than create it: the side that holds more land earns more and so researches more. Industry works as specified (income +10%, rounded down).
- **The results that changed come from the leaders' spending, not from levels.** With the final leaders three wins became draws and none went the other way (seed 42 balanced mirror; seed 7 aggressor against balanced and against turtle), and four wins came at another turn. Every changed game diverges on turn 1 (one on turn 2), when the tech leaders' spending starts to differ. The first leaders held 20 to 35% of income back from builds for research: builds fell by a fifth, buildings by seven-eighths, turtles collapsed early and 5 of 18 results flipped. The review also found that they saved up for the best unlocked type and never got there, because research drained the leftovers (no howitzer was built after 69 artillery breakthroughs). Both were fixed: research now takes only what builds, recon and constructions leave, as plan choice 4 intends, and a leader takes the best unlocked type it can pay for instead of saving up.
- **The calendar paces as intended at 1 month and too slowly at 3 months.** At 1 month a funded main field reached level 1 in most 60-turn games (aggressor armor 7 of 8, balanced industry 7 of 10, turtle artillery 5 of 10), and no level 2. At 3 months, level 1 came in nearly every funded main field, but the game ends in 1933-01, so level 2 (year 1933) is priced early on every turn (1,140 points in 1930, still 780 at the end) and was reached once, not "in most fields".
- **The new catalog is hardly seen in scripted games.** One medium tank was built in the 18 final games at 3 months and none at 1 month. Levels come late, and by then the cities are full: in the nation-turns after an unlock (final leaders, both turn lengths), the leader built nothing in 197 of 220 aggressor turns and 325 of 327 turtle turns, although it could afford the new type in 174 and 244 of them; its cities had free room in only 58 and 6. When there was room, aggressors mostly drew other families. So oil and steel still do not bind; stockpiles rose. Points no longer pile up: research takes what was hoarded (unspent points 155 → 48).
- **Short games research almost nothing.** In 15-turn games from 1930 at 6 months a turn (the plan's demo calendar), the scripted leaders paid 5 to 9% of their income into research, because a growing army spends nearly everything early, and no game reached a level, though level 1 costs 150 points then. Over 60 turns research takes 33%.
- **Briefing:** tech adds 342 tokens (Ollama estimate, texts only) to a turn-1 briefing with fog and memory: static 302, situation 39. The budget is 400; about 58 are left for stage B. UNIT TYPES is written one type per line in tech games, because the padded table alone would cost about 307 tokens.
- **Tech off is phase 4.** 24 tech-off games of 60 turns (four fog and economy combinations), with every turn file, `catalog.json`, briefing text and dict and the orders schemas, and pre-phase-5 runs resumed with the new code, were byte-identical to the code before phase 5, checked after every part. The review added 43 more games and 978 entry-point comparisons.
- **Review:** a fresh review played 144 tech games with 0 rejected orders and `static_text()` unchanged on every turn, fuzzed about 27,000 turns with no accepted order the engine refused, made 5,076 fog perturbations with no leak, and found turn files identical under three hash seeds. Besides the scripted bug above, it found that a `research` object of only misspelt fields cleared the allocation (now it is kept) and that a single `{field, points}` object was not recovered (now it is).
- **Local model:** `qwen3.5:9b` sent valid `research` objects in both the tool loop and the constrained format, with no rejections, but put 10 points on every field, probably copying the example's 10.
- **Open:** whether Claude's strict schema accepts `research` as `["object", "null"]` needs one paid call (contracts 13.11 gives the fallback).

### Phase 5 stage B findings

Stage B adds aviation (contracts section 14). The same playtest as stage A (2026-12-05): 9 scripted pairs, seeds 42 and 7, 60 turns from 1918-01, all rules on, tech against `--no-tech`, at 1 and 3 months a turn. Added to that, a late-start set: the 18 games of 40 turns from 1934-01 at 6 months a turn.

- **The 72 games play as in stage A.** Draws 11 → 14 of 18 with tech, captures 31.4 → 24.6, units built 96.6 → 93.9 a game, research 33% of income, 0 rejected orders. No winner changed against stage A's final leaders.
- **Aviation rarely arrives, and no scripted game bombed.** At 1 month a turn no nation reached aviation 1. At 3 months 14 of 36 nations reached it, on turns 49 to 59, and none reached level 2. In the late-start set (prices already at or near their lowest), research took 24% of income, aviation 1 came once, and nothing was bombed. Draws there went from 12 to 15 of 18 with tech. The scripted leaders fund research only from what their builds leave, about 5 to 8 points a turn early on. Bombing worked in games given cheap aviation levels: in the review's 15 such games about 360 missions hit factories 26 times, rail 48 times and forts 18 times, and destroyed 46 units, with 0 rejected orders.
- **Briefing:** tech with aviation adds 398 tokens to a turn-1 briefing with fog and memory (static 358, situation 39), within the 400 budget. To fit, a briefing with aviation words stage A's research lines more tightly; a stage A run's briefing is unchanged.
- **Unchanged paths:** tech-off games are still byte-identical to the code before phase 5 (the 24-game check, after every part). Stage A runs (tech on, no aviation in their catalog) are byte-identical to the code before stage B in the review's 5 stage A game pairs (and 3 tech-off pairs), schemas included.
- **Review:** no bugs. It fuzzed 4,000 bombing cases built from real states (817 missions accepted, 369 units killed by bombing) with no accepted order the engine refused and every contract invariant held. It checked the fog on every turn of 6 runs, and found turn files identical under other hash seeds. Its one wording fix (the bombing rule said "after recon" in games without fog) is in. It also noted that a bomber learns the ids of the units it hit, even out of sight. That was kept as a damage report (contracts 14.8).
- **Viewer with real bombings:** the demo has none, so a scripted game with aviation made cheap (every level 40 points; seed 7, balanced mirror, 1934-01, 6 months a turn, 40 turns) was kept as `runs/phase5-cheap-aviation`. It is not a game at default prices. From turn 30 Ardenia bombs rail and Valmark units each turn; the viewer shows the bomb marks on the map and lines such as "Ardenia bombed Eldowick (Valmark): rail destroyed; 5 units hit for 5.0 strength." with no console errors. One wording nit: a mission with no building reads "nothing to hit; 3 units hit".
- **End-of-phase demo** (`runs/phase5-demo`, 2026-12-05): a 15-turn `qwen3.5:9b` mirror game, thinking off, with fog, memory, geography, economy, supply and tech, seed 42, from 1930-01 at 6 months a turn (to 1937-07). It was a draw at turn 15: Ardenia held 12 regions and Valmark 18. Both leaders funded all five fields evenly from turn 1 (Ardenia 10 points a field, Valmark 15). Most points went on builds first, so research got what was left: Ardenia paid 108 points in all and cleared its allocation on turn 11, then ended with 134 unspent; Valmark paid 295 and reached armor 1 on turn 14. Nobody bombed. They built only infantry (34) and no buildings. 29 orders were rejected, mostly a second recon mission or a recon they could not pay for, and 1 deadline was missed. The game took 30 minutes.

### Phase 5 end-of-phase decisions

Settled by the coordinator on 2026-12-08, except the first, which changed an approved rule and was the owner's choice.

- **How fast technology arrives: a free research grant** (owner's choice, 2026-12-08; contracts 13.12). Four ways to speed research up were played against today's rules on the 9 scripted pairs, seeds 42 and 7 (360 games, rules patched in memory, nothing in the code changed). "Grant" is free research points a turn for each nation, on top of what it pays, shared out by its allocation. Each cell is: levels reached in 18 games / median turn of a game's first level (games that had one) / new-type units built in 18 games.

| | 60 turns, 1918, 1 month | 60 turns, 1918, 3 months | 15 turns, 1930, 6 months | 40 turns, 1934, 6 months |
|---|---|---|---|---|
| Today | 19 / 48 / 0 | 48 / 37 / 1 | 2 / 15 / 0 | 33 / 26 / 1 |
| Half price | 27 / 40 / 1 | 80 / 29 / 5 | 11 / 12 / 0 | 74 / 16 / 32 |
| Grant 10 | 28 / 38 / 1 | 70 / 26 / 18 | 34 / 12 / 6 | 77 / 12 / 58 |
| Grant 20 | 30 / 30 / 5 | 96 / 21 / 35 | 36 / 7 / 22 | 118 / 7 / 75 |
| Grant 10, half price | 49 / 25 / 21 | 102 / 19 / 40 | 40 / 6 / 27 | 143 / 6 / 97 |

  - **Chosen: a grant of 20 points a turn, all to the field with the largest allocation** (ties to the field with the most progress, then by id). It does not grow with land, so it does not favour the side that is ahead. It did not disturb the war: at most 1 of 18 results changed on any calendar, and units built stayed within 4% of today's. A default 1918 game at 1 month a turn stays slow, as the design doc intends.
  - **As built,** the same 72 scripted games gave 30 / 30 / 5, 88 / 21 / 34, 37 / 7 / 22 and 106 / 7 / 70: the experiment's grant of 20, with more level 2s (84 against 61), because the points stay in one field.
  - **Local model** (`runs/grant-demo`, 2026-12-08: `qwen3.5:9b` mirror, 15 turns from 1930-01 at 6 months a turn, seed 42, a draw): both sides reached a level, against one level in the phase 5 demo on the same settings. Valmark paid for artillery and got it on turn 7. Ardenia cleared its allocation and still got infantry 1 on turn 12, almost all from the grant. Neither built a new unit type: all 23 units built were infantry, and Ardenia ended with 349 points unspent. This time neither leader spread its points over every field, so whether the grant helps that habit is still untested.
  - **What it does not fix:** no scripted game bombed under any option, and new types stay a small share of what is built (at most 5% on any calendar at grant 20), partly because cities are full when a level arrives.
- **`qwen3.5:9b` spreads its research over every field:** no prompt change now. The grant rule above should handle it better than more text (not yet seen in a game).
- **Claude's strict schema and `research`:** still unchecked. This machine has no Anthropic credentials (checked 2026-12-08). It is checked in the first approved live Haiku run.
- **A bomber learns the ids of the units it hit:** kept, as a damage report.
- **Briefing budget:** stays at 400 tokens for the phase (398 used), so there is no longer research example. The grant's one sentence later took it to 415.
- **Bombing wording:** fixed in the briefing and the viewer. "Nothing to hit" is said only when neither a building nor a unit was hit.

### Naval stage A findings

Playtest of 2026-12-08 on the final code: the 9 scripted pairs, 60 turns, all rules on, navy against `--no-navy`. The plan's set is seeds 42 and 7; the wide set is seeds 101 to 160 and 201 to 260.

| | Plan: no navy | Plan: navy | Wide: no navy | Wide: navy |
|---|---|---|---|---|
| Games | 18 | 18 | 1080 | 1080 |
| Decided | 3 | 8 | 141 | 298 |
| Wins, aggressor / balanced / turtle | 3 / 0 / 0 | 7 / 1 / 0 | 116 / 25 / 0 | 249 / 49 / 0 |
| Earliest / median end of decided games | 11 / 12 | 10 / 36 | 6 / 21 | 5 / 22 |
| Ended by turn 10 | 0 | 1 | 22 | 43 |
| Captures a game | 26.2 | 38.7 | 27.6 | 34.6 |
| Units built a game | 96.8 | 102.0 | 103.6 | 102.7 |
| Longest stretch without a capture, turns | 30.4 | 19.5 | 31.9 | 25.6 |
| Landings on enemy land: tried / went ahead / won | - | 37 / 37 / 36 | - | 2157 / 2035 / 1945 |
| Beach still held 3 turns later | - | 22 of 35 | - | 1074 of 1842 |
| Sea battles / ships built / ships sunk | - | 15 / 45 / 4 | - | 1585 / 3025 / 210 |
| Income spent on ships and ports | - | 1.4% | - | 1.4% |

0 rejected orders and 0 missed turns. The experiments below were played on the code before its last three changes (garrison, fog after a sea battle, starting zones), mostly on seeds 101 to 160 (540 games).

- **Landings cause the change.** With navy on but leaders that never land, 69 of 540 games were decided, as without navy (72), against 151 with landings.
- **The beach is easy, holding it is not.** About three landings in four meet nobody, and about four beaches in ten are lost within 3 turns. `landing_attack_mult` hardly matters: 0.25, 0.5 and 1.0 gave 147, 151 and 159 decided games.
- **Raids on a capital held by one unit** ended 6 of 1080 wars by turn 5 and 67 by turn 10. With navy the aggressor and balanced now keep 2 units there: 2 and 43 on the final code. Considered and not added: landed units hold for a turn (2 and 43 without the garrison change; the two were not tried together).
- **Pockets fed by sea** rejoined the main land in 46% of cases, against 27% of those never fed. Part of that is selection: fed pockets are larger and on the coast.
- **The turtle loses more** (106 of 480 games against other strategies, 42 without navy) and still never wins. The side a nation starts on does not matter.
- **No battleship was ever bought.** It costs as much as three destroyers and loses to them in 96% of simulated battles. To look at again in stage B with shore bombardment.
- **Review:** no bugs in the engine, orders, supply, fog or resume. In the viewer, a landing on several transports was also drawn as a march; fixed, with two wording fixes. Four engine tests were made stronger.
- **Both fleets started in the same zone** on 13 of 200 maps. They now start apart where a port has a zone of its own, which leaves 1.
- **Local model:** `qwen3.5:9b` sails its fleet but never landed or built a ship in any sample, so these numbers say little about model games.
- **Briefing:** navy adds 421 to 496 tokens, against a limit of 500.
- **Games to watch** (played before the last three changes): `runs/s122-balanced-aggressor` and `runs/s7-aggressor-balanced`.

### Naval stage A decisions

Left to the coordinator by the owner on 2026-12-09.

- **No rule that landed units wait a turn.** With the capital garrison of 2, only 2 of 1080 wars end by turn 5, and the rule would add a rule for every leader to learn.
- **The naval briefing budget is 700 tokens for stages A and B together** (contracts 15.8), instead of 500. It costs nothing with local models and a little per turn with Claude; cutting stage A's text further would leave models less able to use the sea.

### Naval stage B findings

Playtest of 2026-12-09 on the final code (018e1e9, rechecked on 0c8db45): the 9 scripted pairs, 60 turns, wide set (seeds 101 to 160 and 201 to 260, 1,080 games an arm). Each column switches rules off by data in `tools/naval/arms.py`; `stagea` is all four stage B rules off, and it reproduces stage A's navy numbers exactly, as `nonavy` reproduces phase 5.

| | No navy | Stage A rules | Stage B, all on | No islands | No port income | No bombard | No naval field |
|---|---|---|---|---|---|---|---|
| Decided | 141 | 298 | 335 | 377 | 260 | 236 | 330 |
| Wins, aggressor / balanced (turtle 0) | 116 / 25 | 249 / 49 | 265 / 70 | 299 / 78 | 216 / 44 | 202 / 34 | 264 / 66 |
| Median end of decided games | 21 | 22 | 26 | 22 | 26 | 26 | 26 |
| Ended by turn 5 / 10 / 20 | 0 / 22 / 68 | 2 / 43 / 139 | 3 / 29 / 120 | 1 / 30 / 176 | 3 / 28 / 104 | 3 / 29 / 92 | 3 / 29 / 120 |
| Captures a game | 27.6 | 34.6 | 32.6 | 32.9 | 33.6 | 32.7 | 32.6 |
| Longest stretch without a capture, turns | 31.9 | 25.6 | 22.9 | 24.0 | 23.8 | 25.5 | 23.0 |
| Landings: tried / won | - | 2157 / 1945 | 3244 / 3041 | 2026 / 1873 | 3319 / 3097 | 3275 / 3061 | 3242 / 3039 |
| Islands taken / held 3 turns later | - | - | 1150 / 1078 | - | 1203 / 1143 | 1207 / 1140 | 1150 / 1079 |
| Blockaded port-turns | - | 1887 | 15126 | 15514 | 2429 | 15399 | 15173 |
| Bombarded battles / results the shells changed | - | - | 3691 / 1541 | 3596 / 1480 | 2386 / 1008 | 0 | 3678 / 1528 |
| Battleships built / sunk | - | 0 / 0 | 1535 / 2 | 1480 / 0 | 1437 / 0 | 5 / 0 | 1536 / 2 |
| Income spent on ships and ports | - | 1.4% | 3.9% | 4.0% | 3.5% | 1.6% | 3.9% |

0 rejected orders, 0 missed turns and no crashes in about 11,400 games. On the plan's set (seeds 42 and 7) 7 of 18 navy games were decided (stage A 8). 1,737 turn files replayed byte-identical under two `PYTHONHASHSEED` values.

- **Wars are decided about as often as in stage A, slightly more (335 against 298, paired z 2.0), and later:** median end 26 against 22, and 29 ended by turn 10 against 43. The turtle loses 117 mixed games (stage A 106) and still never wins.
- **Each rule pulls a different way.** The arms do not add up: each also removes what the leaders do because of it. Islands slow the war (377 decided without them) and so do the blockade wars port income brings (only 260 decided without it, because blockades are why fleets fight: 7,351 sea battles against 1,998). Bombardment and the battleships bought for it offset both: without it only 236 are decided, below stage A.
- **Bombardment is strong.** About 8% of land battles are bombarded, and the shells changed the result of 42% of those, 846 times for the attacker and 695 for the defender (an exact recount of each battle without its shells). At sea a battleship is nearly unsinkable: 2 of 1,535 were sunk, and a fleet with battleships against one without won 691 of 725 sea battles.
- **Islands are nearly free to take and follow the war rather than decide it.** At least one changes hands in 743 of 1,080 games, first at a median of turn 21; 1,210 of 1,212 island landings won, and owners took back 60. Winners end holding 259 enemy islands, losers 3. Landed units capture 0.95 further regions a landing, against 1.8 in stage A. Carving the islands from the region count matters little: on the same mainland, adding islands costs about 30 to 45 decided games, while a 26- or 30-region mainland changes 3 to 14.
- **Ports and blockades:** ports give 6.5% of income, and blockades deny about 42 points a game (1% of income). 406 games end with a port blockaded; in a 20-seed sample 97% of long blockades shut in a side that has lost its fleet. A case to watch: seed 106, turtle against balanced, where the turtle's idle fleet blockades its lost port from turn 10 to 60 and the balanced's 5 ships never contest the zone.
- **The naval field is out of play for the scripted leaders**, who keep it last in their plans: no level from the default 1918 start, and from 1941 level 1 in 71 of 540 nation-games at a median of turn 57. Put first (1941 start), they reach level 3 in 75 nation-games and build 25 cruisers, with no change in decided games (83 against 84).
- **Briefing:** navy adds 394 to 692 tokens over `--no-navy` on turn 1 (seeds 1 to 60, median 571), the same at 1918, 1935 and 1941 starts; stage B's share is 32 to 42. Later turns at late dates are not measured.
- **Review** (fresh, given the code): two defects, both fixed. The viewer marked blockaded ports in stage A runs, and the briefing offered a transport build order while one was being built. Section 16 and the code agree; no fog leaks; `--no-navy` and `--flat` match the pre-B code byte for byte; stage A runs resumed on the new code finish as on the old.
- **Demo game** (`runs/naval-b-demo`, 2026-12-09: `qwen3.5:9b` mirror, thinking off, 15 turns from 1930-01 at 6 months a turn, seed 42): a draw at 15 regions each, no missed deadlines, 30 minutes. **The local model landed for the first time:** on turn 1 Valmark put single units ashore on two empty regions beside Ardenia's capital, held them all game, and the landings cut Ardenia's port and both its islands off from its capital, so the port earned nothing that turn. The fleets fought 4 indecisive destroyer battles. Nobody built a ship, took an island, blockaded or bombarded. Both put 10 points on every field, `naval` included, but research is paid in field order and `naval` comes last, so it never received a point. 22 orders were rejected, mostly a second recon mission.
- **Game to watch:** `runs/naval-b-scripted` (seed 106, aggressor against balanced, a 60-turn draw) shows all of stage B: islands taken on turns 34 and 38, bombardment on turns 33 and 35, and a port blockaded from turn 37 to the end. Checked in the browser at 1600 by 1000: islands, bombard arcs and log lines, the blockade ring, and the panels' port income and blockaded ports read correctly; a stage A run shows none of them.

### Naval stage B decisions

Settled by the owner on 2026-12-09 ("yes" to closing the naval step with the coordinator's recommendation on each): the first option of each item below stands, and the alternatives were not taken.

1. **Bombardment strength:** keep `bombard` 6 and at most 2 ships, which is what brings the decided share back above stage A. The alternatives are softer shells (4), or one ship a battle; or battleships that can be sunk (today 2 of 1,535 are).
2. **Island supply:** islands join supply when they touch a zone open to the nation, with no port or transport needed (contracts 16.2). This changes choice 7 for islands only: under the plain rule a port-less island is cut off from turn 1, earns nothing and can never finish a port.
3. **The naval field in scripted plans:** keep it last; put first, it changed nothing measurable. The alternative is to put it earlier so games show cruisers.
4. **Blockades by a lost fleet:** leave them. They are the fair cost of losing a port with the fleet still afloat. The alternative is to make the balanced and aggressor contest a blockaded zone they hold the port of.

### Phase 6 stage A findings

Playtest of 2026-12-12 on the final code (01b3219): the 9 scripted pairs, 60 turns, all rules on. The wide set is seeds 101 to 160 and 201 to 260, 1,080 games an arm. `command` is the default, scripted generals who cost nothing. `paid` is `--command-cost all`, every general paying 4 points a turn. `nocommand` is `--no-command`, the naval-step game. "Before A9" is the first build of the scripted staff (tooling in `tools/command/`, contracts 17.15).

| | No command | Command | Paid | Command before A9 | Paid before A9 |
|---|---|---|---|---|---|
| Decided | 335 | 323 | 345 | 198 | 209 |
| Wins, aggressor / balanced (turtle 0) | 265 / 70 | 273 / 50 | 275 / 70 | 179 / 19 | 195 / 14 |
| Median end of decided games | 26 | 26 | 24 | 25 | 21 |
| Ended by turn 10 / 20 | 29 / 120 | 37 / 119 | 51 / 148 | 27 / 79 | 36 / 100 |
| Captures a game | 32.6 | 31.6 | 29.6 | 26.9 | 24.8 |
| Longest stretch without a capture, turns | 22.9 | 24.1 | 23.6 | 26.9 | 26.7 |
| Landings: tried / won | 3244 / 3041 | 3118 / 2938 | 2908 / 2714 | 3217 / 3024 | 2943 / 2791 |
| Generals appointed a game | - | 5.98 | 5.45 | 9.07 | 8.58 |
| Turns a general served, median / mean | - | 5 / 10.0 | 5 / 10.5 | 3 / 6.4 | 3 / 6.6 |
| Directives that say Attack | - | 100% | 100% | 30.5% | 28.3% |
| Share of units under generals | - | 38.1% | 38.2% | 38.5% | 38.6% |
| Unpaid general-turns | - | 0 | 133 (60 games) | 0 | 340 (131 games) |

Rejected orders, missed turns, overruled events and crashes: 0 in every arm, leaders and generals alike. On the plan's set (seeds 42 and 7): command 11 of 18 decided, paid 10, no command 7 (paired z +1.6). Turn files replay byte-identical under two `PYTHONHASHSEED` values, and games resumed after turns 20 and 33 match the ones played straight through. `--no-command` is byte-identical to the naval-step game (fixed point 1).

- **The first scripted staff lost the war's initiative.** It decided 198 games against 335 (paired z -8.9), and balanced won 19 instead of 70. A general's directive copied one turn's attacks, which he read a turn later, so 70% of called general-turns were Hold, and a Hold general never attacks. His plan also did not match his leader's: he skipped the strategy's border holding and reserves, he could not join an attack with the leader's units or another general's, and he knew nothing of the fleet's bombardment. Step A9 (contracts 17.15) made the directive follow the leader's standing stance. It also had the leader and its generals plan with each other's units while each orders only its own. Command now decides 323 (z -0.9 against no command, within noise) and paid 345 (z +0.7). Any change to these rules moves about 90 games each way on the wide set.
- **Balanced leaders still win less with a free staff** (50 against 70), though the paid arm gets 70. **The turtle loses more:** on the plan's set it goes 0-5-3 in mixed games against 0-1-7 without command, because its generals push to retake what it lost. Both are within what the wide set can tell apart only roughly. Neither is a defect.
- **Generals churn less but still turn over.** 6 appointments a game with a median of 5 turns' service. Most retirements are generals losing every unit in battle (41 of 51 in an 18-game sample), not reshuffles. `STAFF_MIN_UNITS` went from 2 to 4 at no cost in decided games.
- **Upkeep matters little to scripted leaders:** 12% of income on the plan's set, and the paid arm ends games sooner, not later. 60 of 1,080 paid games have a turn where a general went unpaid.
- **Tokens:** command adds 510 to 584 tokens to a leader's turn-1 briefing (budget 600). A general's prompt on turn 1 is 3,618 to 3,982 (budget 4,000), with a static part of 3,216 to 3,265 (3,500). In play, 42% of general-turns pass 4,000 (largest 4,895, a general holding 22 units): the turn-1 budget does not bound later turns. The largest leader loop need in play is 15,909, with 60 nation-turns within 1,000 of 16,384. Past that size the Ollama leader takes the next context size (32,768), which is slower.
- **Review** (fresh, given the code): no defect in the engine, validation, runner or fog. Three viewer and briefing defects were fixed: the sea-zone dossier crashed in every naval run, two generals of one nation could share a ring colour, and the command rules told a nation without a staff that its enemy had one. A coordinator slip that stopped the whole viewer page led to a test that every viewer module parses.
- **Game to watch:** seed 7, aggressor (Ardenia) against balanced (Valmark), 60 turns asked, which Ardenia wins on turn 41. Each side keeps one general on its main front (Voss and Kern), with directives such as "Attack r25. Front: r22, r23." and reports of what his units did. Checked in the browser at 1600 by 1000: Staff panels, rings and command log lines read correctly, with no console errors. Reproduce with `run --seed 7 --a scripted:aggressor --b scripted:balanced --turns 60`.
- **Not run:** any model general. There was no Ollama server and no Anthropic credentials in this session, so the `qwen3.5:9b` demo and the Claude schema check wait for the owner's PC (phase 6 plan, section 7).

### Phase 6 stage A decisions

Settled by the coordinator on the owner's instruction of 2026-12-12 ("Work autonomously without stopping or asking me to make determinations"):

1. **Keep the A9 scripted staff** and its rules (contracts 17.11). The alternative, giving each general the leader's whole plan, scored no better on the 540-game set (166 of 181 decided against 168).
2. **Keep the upkeep at 4 points a turn** and the default `--command-cost claude`. Paid scripted staffs win as often as free ones, so the cost does not tilt the scripted game, and it bites a Claude leader only.
3. **The general's 4,000-token prompt budget stays a turn-1 budget.** A general with many units goes past it in play. His need with the 4,000-token reply cap (about 8,900 at most) is far inside a 16,384 context. Stage B must not lengthen a general's prompt.
4. **Stage B's paper must fit the leader's loop need:** the leader is within 500 tokens of 16,384 at most in play. Its 300-token budget for the paper in the leader's situation is a hard limit, and stage B measures the loop need again.
5. **Stage B comes next**, built in the same way (phase 6 plan, section 3).

### Phase 6 stage B findings

Playtest of 2026-12-12 on the final code (3cf6490): the 9 scripted pairs, 60 turns, all rules on, the wide set (seeds 101 to 160 and 201 to 260, 1,080 games an arm). Scripted leaders appoint their adviser on turn 1 and keep him; their orders never read his paper, a fixed-form strength count. "Paid" is `--command-cost all`: generals and advisers each cost 4 points a turn.

| | Stage A game (advisers none) | Free advisers (default) | Paid, advisers none | Paid with advisers |
|---|---|---|---|---|
| Decided | 323 | 323 | 345 | 396 |
| Wins, aggressor / balanced (turtle 0) | 273 / 50 | 273 / 50 | 275 / 70 | 289 / 107 |
| Median end of decided games | 26 | 26 | 24 | 20 |
| Ended by turn 10 / 20 | 37 / 119 | 37 / 119 | 51 / 148 | 82 / 201 |
| Captures a game | 31.6 | 31.6 | 29.6 | 28.7 |
| Units built a game | 98.2 | 98.2 | 90.7 | 83.5 |
| Unpaid general-turns (games) | 0 | 0 | 133 (60) | 105 (54) |
| Unpaid adviser-turns (games) | - | 0 | - | 6,141 (420) |
| Upkeep, % of income: generals / adviser | 0 | 0 / 0 | 11.2% / - | 11.3% / 9.3% |
| Paper length, median / longest (characters) | - | 185 / 543 | - | 187 / 567 |

0 rejected orders, 0 misses (other than unpaid turns), 0 overrules and no crashes, from every leader, general and adviser. Turn files replay byte-identical under two `PYTHONHASHSEED` values with advisers seated, free and paid, and resumed games match straight play. Both fixed points hold: `--no-command` is the naval-step game, and `--a-adviser none --b-adviser none` is the stage A game.

- **A free adviser changes nothing in a scripted game:** all 1,080 wide-set games are identical to the stage A game, measurement for measurement (fixed point 3), since a scripted leader's orders never read the paper.
- **A paying adviser changes the scripted war more than paying generals did.** His 4 points a turn are 9.3% of income, and a scripted leader never dismisses him: fewer units, shorter wars and more decided games (396 against 345, paired z +3.1). Balanced wins 107 instead of 70, and games against the turtle are decided far more often (aggressor-turtle 43 to 60, balanced-turtle 11 to 23); the turtle has half the unpaid adviser-turns. Under the default `--command-cost claude` only Claude advisers pay.
- **Tokens:** an adviser seat adds 146 to 173 tokens to a leader's turn-1 briefing (budgets 160 and 185); YOUR ADVISER is 103 tokens in play (median), 403 at its limits (410). The adviser's static is 5,363 to 5,510; his prompt in play is 7,235 median, 10,706 largest, and with a 4,000-token reply it always fits a 16,384 Ollama context and never needs more than the leader beside him. A general's prompt is unchanged.
- **The leader's need passes 16,384 late in the largest wars**, more often than the pinning sample showed. Over the whole wide set the stage A game already passes it on 230 nation-turns (24 games, largest 16,726); with free scripted advisers 994 of 109,526 (0.9%, 82 games, largest 16,968), and with every question and paper at full length 3,036 (2.8%, largest 17,252). Every crossing is at turn 32 or later with 79 units or more. On seeds 42 and 7 none passes it.
- **Review** (fresh, given the code): no high- or medium-severity defect. Two small ones were fixed: a stray reply key with line breaks could forge lines in the seat's own next prompt (generals since stage A, and advisers), and the viewer did not mark a dismissed adviser's paper after a same-question re-appointment. The reviewer resumed games at hard points, fuzzed 20,000 papers, crafted a hostile adviser, and checked fog, upkeep, every command-line refusal and every turn of the viewer.
- **Not run:** any model adviser. Whether a small model writes a useful paper, whether a leader reads one, the call's time, and whether a Claude adviser at high effort hits the 4,000-token cap all wait for the owner's PC.

### Phase 6 decisions

Settled by the coordinator on the owner's instruction of 2026-12-12 ("Work autonomously without stopping or asking me to make determinations"):

1. **Keep advisers on by default** and the 800-character paper. The 16,384 crossings belong to late, large wars (stage A crosses too) and land on scripted seats, which ignore context size; an Ollama game is short and its armies small. If a model game ever crosses, the first lever is `paper_max_chars`. Recorded in contracts 17.31 with the wide-set numbers.
2. **Keep the adviser's upkeep at 4 points a turn.** A Claude adviser is a real model call, and the design doc makes Claude subordinates cost command points. A model leader can dismiss one it does not use; the scripted leader's always-on adviser is the worst case, and it shows the cost is real.
3. **Scripted leaders keep never reading the paper,** so scripted games stay comparable with stage A and the free arm is a fixed point.
4. **Phase 6 is built.** Its demo and the model checks of section 7 of the plan wait for the owner's PC; they are listed under Status.

### Phase 7 stage A findings

Playtest of 2026-12-12 on the final code (479d6f0): the 9 scripted pairs, 60 turns, the default game (command with scripted generals and free advisers), the wide set (seeds 101 to 160 and 201 to 260, 1,080 games an arm). Scripted leaders accept any surrender, accept or offer peace after ten turns without a capture while both hold ten regions (the aggressor never offers), and the balanced leader offers surrender once its collapse clock runs.

| | Phase 6 game (`--no-collapse --no-peace`) | Collapse alone (`--no-peace`) | Both on (default) |
|---|---|---|---|
| Ended other than at the era's end | 323 | 699 | 940 |
| Capital capture / collapse / surrender / peace / era end | 323 / 0 / 0 / 0 / 757 | 136 / 563 / 0 / 0 / 381 | 123 / 375 / 194 / 248 / 140 |
| Wins, aggressor / balanced (turtle 0) | 273 / 50 | 480 / 219 | 477 / 215 |
| Median end: decided games / all games | 26 / 60 | 21 / 34 | 21 / 23 |
| Turns played | 54,763 | 40,199 | 30,281 |
| Longest stretch without a capture (mean) | 24.1 | 14.4 | 6.9 |
| Leader nation-turns over 16,384 tokens | 994 | 35 | 63 |

The built engine reproduces the numbers measured after the fact while planning in every game of the three arms, and an independent re-implementation of the rules (`tools/endings/ends.py`) agrees with play game by game. 0 rejected orders and 0 misses from every leader, general and adviser; turn files replay byte-identical under two `PYTHONHASHSEED` values, and games resumed at an offer standing, a clock at 2 or a quiet count of 10 match straight play. `--no-collapse --no-peace` is the phase 6 game byte for byte, and phase 6 runs resume unchanged.

- **The war no longer lingers.** In the phase 6 game 58% of games had a side down to three regions or fewer, and it then played a median 27 more turns to an era-end draw. Collapse ends them: decided games go from 323 to 699, and turns played fall by 45%. The quiet stretch at a game's end, the dullest part to watch, shrinks from 24 turns to 7.
- **Peace ends the stalemates.** All 120 turtle mirrors make peace on turn 11 (they used to sit 60 turns at 15 regions each); balanced against turtle makes 75 peaces, balanced mirrors 23. 218 of the 248 peaces are offered by both sides in the same turn; 30 are accepted by an aggressor (17) or a balanced side (13). Five peace offers lapsed, all against an aggressor.
- **Scripted surrender mostly relabels collapse.** All 194 surrenders are the balanced leader's: 182 replace a collapse, 171 on the very turn the clock would have ended the game, 11 come a turn before a capital fell, and 1 replaces an era end. Seven surrender offers ended nothing: three made on turn 60, four on the turn the capital fell.
- **The turtle never wins** in any arm (0 of 1,080 games); collapse turns its 366 non-mirror draws into 150 draws and 330 losses. This is the scripted turtle's play, not a rule: it holds a line and never attacks. Model leaders are the test of whether a weak defender can now use peace.
- **Early endings:** 68 games end by turn 10 (36 capital captures, 29 collapses, 3 surrenders); the earliest collapse and surrender are on turn 7.
- **Tokens:** a leader's prompt grows by 225 or 226 tokens on turn 1 (budget 250), and ENDINGS adds at most 52 in play (budget 100). Shorter wars more than pay for it: nation-turns whose loop need passes Ollama's 16,384 fall from 994 to 63, the largest prompt from 16,968 to 17,105 (one late, large war). A general's prompt is unchanged; the adviser's grows by the GOAL sentence and PEACE, within 5,700 and 7,300.
- **Review** (fresh, given the code): no high- or medium-severity defect. Fixed: the wording of a peace agreed with no single offerer ("agreed by both"), which also covers both surrenders accepted; four module docstrings; a misnamed test; the surrender-against-peace crossing is now tested. The reviewer resumed a phase 6 run made on the old code with the new code, probed every agreement and validation case, and checked fog and every briefing text over whole games.
- **Not run:** any model leader. Whether a model offers peace sensibly, surrenders too soon, or accepts an offer it should refuse, and whether Claude's strict schema takes the `peace` enum, wait for the owner's PC.

### Phase 7 stage A decisions

Settled by the coordinator on the owner's instruction of 2026-12-12:

1. **Keep collapse and peace on by default,** with the pinned rules (a tenth of the regions for three turns; peace from turn 10). They end games that had stopped being worth watching and cut the nation-turns that pass a 16,384-token context from 994 to 63.
2. **Keep the scripted balanced leader's surrender.** It changes the label far more than the result, but it exercises the surrender path in every free game, which keeps it tested end to end.
3. **No term or truce yet.** Peace ends the game as a draw; stage B (designs) does not depend on it.
4. **Stage A is built;** stage B (leader-designed units) comes next, from the fixed point `tools/endings/stagea_baseline.json`.

### Phase 7 stage B findings

Playtest of 2026-12-12 on the final code (73b6f9d): the 9 scripted pairs, 60 turns, the default game with both endings on, the wide set (1,080 games an arm). Each scripted strategy makes one design on turn 1, at its base's points so at its base's price, and builds it wherever it bought the base: the aggressor a 12/1 tank (`Assault tank`), the turtle a 1/7 infantry (`Fortress infantry`), balanced a 4/4 infantry.

| | Designs off (= stage A) | Designs on (default) |
|---|---|---|
| Capital capture / collapse / surrender / peace / era end | 123 / 375 / 194 / 248 / 140 | 96 / 395 / 197 / 234 / 158 |
| Decided | 692 | 688 |
| Wins, aggressor / balanced (turtle 0) | 477 / 215 | 461 / 227 |
| Median end of decided games | 21 | 21 |
| Turns played | 30,281 | 30,677 |
| Captures a game | 29.9 | 28.0 |
| Land builds that are designs | 0 | 39.2% (aggressor 14.5%, balanced 46.2%, turtle 78.8%) |
| Leader nation-turns over 16,384 tokens | 63 | 832 |

0 rejected orders and 0 misses from every seat; turn files replay byte-identical under two `PYTHONHASHSEED` values, and games resumed the turn after a design was made match straight play. `--no-designs` is the stage A game byte for byte.

- **Designs help the defender.** Captures fall by 1.9 a game (paired z −3.6) and capital captures by 22%; the turtle loses 15 fewer of its non-mirror games (0-308-172 against 0-323-157) and balanced wins 12 more, the aggressor 16 fewer. Games are no longer and no more decided. The turtle's 1/7 infantry, which it builds almost always, holds lines; the aggressor's 12/1 tank is a smaller share of what it builds (14.5% of its land builds): tanks are one type in its mix of tanks, artillery, cavalry and infantry.
- **The enemy learns a design by meeting it:** 1,970 of 2,160 designs are seen, at a median turn 4, three turns after they were made (the turtle's within a turn, the aggressor's after seven). The fog fuzz found no briefing that showed a design before that, over 192,436 briefings.
- **Every legal design works:** the fuzz made all 36,989 legal designs on 32 bases and levels, refused each step past a cap with the pinned reason, and played 180 games with 1,032 designs on 8 bases, 190 of them retired, with no engine error.
- **Tokens:** the DESIGNS part and the two order keys add 397 tokens to every leader prompt (budget 400). In play the design sections are at most 87 tokens. Nation-turns past Ollama's 16,384 rise from 63 to 832 (1.4%), 645 of them on the fixed text alone: still fewer than the phase 6 game's 994, all in late, large wars, and Ollama then takes 32,768.
- **Review** (fresh, given the code): no high-severity defect. Fixed: two whole-game tests that never counted the leaders' rejections (the same slip as a stage A test, also fixed), the viewer's log showing the other nation's design lines in a nation's own view, and an empty `retire_design` list now read as none. The reviewer grepped every unit-type lookup for the merged catalog, probed every validation row and ran its own fog fuzz.
- **Not run:** any model leader. Whether a model designs well, reads the point rules, or names its designs sensibly waits for the owner's PC.

### Phase 7 decisions

Settled by the coordinator on the owner's instruction of 2026-12-12:

1. **Keep designs on by default** with the pinned rules. They change the war modestly and in the defender's favour, and they give a model leader a real choice of doctrine to make and to be watched making.
2. **Keep the DESIGNS text as pinned.** The context crossings it adds stay below phase 6's, land on scripted seats in the longest wars, and the lever, a shorter DESIGNS part, is there if a model game ever needs it.
3. **Scripted designers stay simple:** one design at the base's points, never retired. They test the path end to end without pretending to be clever.
4. **Phase 7 is built.** The build order is complete. The model checks of the plan's section 7 (peace, surrender and designs from `qwen3.5:9b` and Claude, Claude's strict schema with `peace`, `design` and `retire_design`) wait for the owner's PC.

### First model games on every rule

Games of 2026-12-15 on the owner's PC, all `qwen3.5:9b` on seed 42: the checks phases 6 and 7 left open (section 7 of both plans). One game of each kind, so they show what a model does, not how often.

| Run | Who plays | Result |
|---|---|---|
| `phase7-demo` | model mirror with its own generals and adviser, 15 turns | era end, 10 regions to 20 |
| `model-generals` | scripted aggressor with model generals against scripted balanced | Ardenia collapses, turn 13 |
| `model-leader-scripted-staff` | model leader with a scripted staff against the scripted turtle | peace, turn 12 |
| `phase7-demo-2` | the first mirror again, on the text of e7eb876: contracts 20 with the examples and the peace reminder since taken out (20.3) | era end, 13 regions to 17 |

- **The load fits.** No leader missed a deadline in 72 model turns, no general in 11 calls; one adviser paper of 22 was cut off at its token cap. A mirror leader takes about 2 and a half minutes a turn (median 131 and 146 seconds by game), at most 292 seconds; an adviser about 30, at most 120; a general 15. The default for local generals and a local adviser, 480 seconds, is right for this. No game had model generals on top of model leaders, because no model appointed one, so the full load is still untested.
- **Model generals work.** They followed their directives, wrote usable reports and had 1 order rejected in 11 calls. Their habit is to send everyone into a region that is full.
- **Models do not delegate or invent.** No model leader appointed a general or made a design in 72 turns, even when the turn's text held a legal order ready to copy (27 and 21 of 30 briefings of `phase7-demo-2`). Four of the five model leaders asked an adviser something, two of them with the briefing's own example question. The papers are relevant and partly acted on, and sometimes wrong: one told its leader three turns running that the enemy capital was cut off, which a capital cannot be.
- **Models end wars when it is put to them.** The model accepted a standing scripted peace offer the turn it saw it. A losing mirror leader never offered one and claimed to be a step from victory; with a line saying it was behind and could offer peace, the same briefings (turns 12 to 15, asked twice each) brought an offer in 7 of 8 replies. The winning side, with 19 to 21 of 30 regions and that offer before it, took the draw in 7 of 8 replies as well: a model does not ask whether it is winning. No model surrendered, by mistake or otherwise.
- **Builds pile up in full cities.** 150 waits in the first mirror and 199 in the second, although the second's text said the city was full and what to do: leaders wrote that they would clear the city and then moved too few units. The grouped line keeps the text short; it does not cure the habit.
- **Fixed on the way:** a list the model left open is closed instead of lost (contracts 8.5), and a message of "None." is no message (20.2).
- **Not tested:** Claude, for want of credentials.

### Decisions from the model games

Settled by the coordinator under the owner's instruction of 2026-12-15 to finish the roadmap without stopping; each can be reversed.

1. **Keep the grouped build lines; drop the ready-made examples** for generals and designs, which cost up to 170 tokens a turn and changed nothing (contracts 20.3).
2. **Drop the peace reminder too, until the owner chooses.** It would turn most lopsided model wars into draws soon after turn 10. That changes how the game feels to watch, so it is the owner's call. (The owner chose on 2026-12-21 to leave it out.)
3. **Leave generals and designs to the models that want them.** They work, scripted leaders use them, and a stronger model may too. Forcing them on a 9B model is not worth prompt room it needs.
4. **Do not change the build rule here.** Refusing a build in a city whose queue is already blocked would end the pile-up, but it changes the rules, so it is the owner's choice. (Chosen the same day; next section.)

### The blocked-build rule

The owner approved it on 2026-12-15 (contracts section 21): a land unit cannot be ordered in a city that the units staying there and the finished ones already waiting fill. It costs nothing to be refused, and the reason says what to do.

- **Scripted games do not change:** all 1,080 of the wide set are the same, game for game. The first version also refused a leader who clears a city and buys for the room left over in the same orders; it changed 640 games, so units ordered out no longer count.
- **The model's pile-ups end.** The same 15-turn `qwen3.5:9b` mirror (`blocked-builds-demo`, seed 42) against the two before it:

| | `phase7-demo` | `phase7-demo-2` | with the rule |
|---|---|---|---|
| Units ordered / appeared | 39 / 18 | 55 / 26 | 30 / 28 |
| Turns units spent waiting | 150 | 199 | 40 |
| Most waiting at once, one side | 16 | 18 | 3 |
| Builds refused by the rule | - | - | 6 |

- **What it does not cure:** a leader that will not clear its city now keeps its points instead. Valmark ordered 8 units, wrote that it was waiting for room, and ended with 286 points unspent and 10 regions. One game each, so the direction is clear and the sizes are not.

## Status

- **Phase 1 is done** (2026-12-04), with one item open: the measured cost per turn on Claude. The Claude leader is built and tested against a fake server, but no live call has run because the machine has no Anthropic credentials. When they exist, the first live run is a 2 to 3 turn Haiku game against a scripted leader under a small cost cap, then the approved runs: up to three 15-turn games and one 60-turn game on Haiku 5.5.
- **Phase 2 (hidden information) is done** (2026-12-05, owner's go-ahead the same day): fog of war, recon, messages, beliefs in each turn file, a fogged briefing, scripted leaders under fog, and the viewer's truth vs belief view. The demo games are `runs/phase2-qwen-fog` (15 turns) and `runs/phase2-demo` (final code, ended on turn 4).
- **Phase 3 (memory) is done** (2026-12-05, owner's go-ahead the same day; plan [docs/phase3-plan.md](docs/phase3-plan.md)): a document workspace per nation, a tool loop for Claude and Ollama leaders, a recon log for scripted leaders, and the viewer's Documents panel. The demo game is `runs/phase3-demo`.
- **The geography step is done** (2026-12-05, owner's go-ahead the same day; plan [docs/geography-plan.md](docs/geography-plan.md)): seas and coasts, rivers along region borders, impassable peaks and lakes, river rules in the engine and the briefing, and the viewer drawing it all. New games use geography maps unless given `--flat`. The demo game is `runs/geography-demo`.
- **Phase 4 (economy) is approved** (2026-12-05, every default except that the unit cap is dropped when economy is on; [docs/phase4-plan.md](docs/phase4-plan.md)): manpower and infrastructure, then strategic resources, then supply lines and encirclement, built in three stages. Stage A (manpower and infrastructure) is built and playtested (contracts section 10, findings above). Stage B (oil and steel) is built and playtested (contracts section 11, findings above). Stage C (supply lines and encirclement) is built and playtested (contracts section 12, findings above). **Phase 4 is done** (2026-12-05): the owner left the go-ahead and the end-of-phase decisions to the coordinator (below the stage C findings). The demo game is `runs/phase4-demo`.
- **Phase 5 (technology) is approved** (2026-12-05, all ten defaults of [docs/phase5-plan.md](docs/phase5-plan.md), no changes): research, the era calendar and the new ground and industry entries in stage A, then aviation in stage B. Stage A is built and playtested (contracts section 13, findings above). The owner gave the go-ahead for stage B (aviation) on 2026-12-05, leaving the stage A decisions as they were. Stage B is built, reviewed and playtested (contracts section 14, findings above). The demo game is `runs/phase5-demo`. **Phase 5 is done** (2026-12-08).
  Closed on the owner's "Continue" of 2026-12-08, read as the go-ahead. The small decisions are under "Phase 5 end-of-phase decisions". The owner chose the free research grant the same day, and it is built.
- **The naval step is approved** (2026-12-08, all twelve defaults of [docs/naval-plan.md](docs/naval-plan.md)). Stage A (sea zones, ports, fleets, landings, supply by sea) is built, reviewed and playtested (contracts section 15, findings above). Stage B (islands, port income and blockade, shore bombardment, naval technology) is built, reviewed and playtested (contracts section 16, findings above), with the demo game `runs/naval-b-demo`. **The naval step is done** (2026-12-09): the owner gave the go-ahead and settled the four stage B decisions with the recommended options (above). Phase 6 (command) comes next.
- **Phase 6 (command) is approved** (2026-12-12, all thirteen defaults of [docs/phase6-plan.md](docs/phase6-plan.md), settled by the coordinator on the owner's instruction). Stage A (generals and command points) and stage B (staff officers: one adviser a nation who writes a paper the leader reads next turn) are built, reviewed and playtested (contracts section 17, findings above). **Phase 6 is built** (2026-12-12), with one item open: no model general or adviser has played, because this session had no Ollama server and no Anthropic credentials. On the owner's PC the first runs are a 15-turn `qwen3.5:9b` mirror with command on, then a scripted leader with `qwen3.5:9b` generals and the reverse ([docs/phase6-plan.md](docs/phase6-plan.md), section 7).

- **Phase 7 (endings and invention) is approved** (2026-12-12, all fifteen defaults of [docs/phase7-plan.md](docs/phase7-plan.md), settled by the coordinator on the owner's instruction): collapse and structured peace in stage A, leader-designed units in stage B. Stage A (collapse and structured peace) and stage B (leader-designed units) are built, reviewed and playtested (contracts sections 18 and 19, findings above). **Phase 7 is built** (2026-12-12), and with it the build order. Open: no model leader has played the endings or designs, for want of an Ollama server and Anthropic credentials in this session; on the owner's PC the first runs are those of [docs/phase7-plan.md](docs/phase7-plan.md), section 7.

- **The build order is complete** (2026-12-15). The local-model checks of phases 6 and 7 were played that day (findings and decisions above, contracts section 20). The owner asked for the rest of the roadmap without checkpoints, so none was held. Open, each waiting for the owner: the live Claude checks (the strict schema with `command`, `research`, `peace`, `design` and `retire_design`, the cost per turn, the cache), which need credentials and the word to spend.
- **Battle mode is approved, and its stages A (the engine), B (the 3D viewer) and C (AI commanders, 2026-12-21) are built and reviewed; so are cars and wheels, their engine, look and use by AI commanders (2026-12-22; [docs/battle-cars-plan.md](docs/battle-cars-plan.md)), and rifle squads in the engine (stage 1 of infantry, 2026-12-22; [docs/battle-infantry-plan.md](docs/battle-infantry-plan.md))**. Local models now buy cars and scout, but win no more often for it (owner's idea, 2026-12-21): a separate mode beside the war game, in which commanders build individual machines from parts and fight one battlefield with real physics and part-by-part damage, watched in 3D. The plan is [docs/battle-plan.md](docs/battle-plan.md), the formats and rules [docs/battle-contracts.md](docs/battle-contracts.md).
- **The 3D viewer of the war map is on hold** behind it (2026-12-21; plan in [docs/viewer3d-plan.md](docs/viewer3d-plan.md)).

How the project is coordinated is in [docs/coordinator.md](docs/coordinator.md).

## Build Order

Each phase adds one layer to a game that already runs.

1. **Core war:** region map, three or four unit types, one resource, simultaneous orders, capital capture, one model call per leader per turn, and a basic viewer. This also measures real cost per turn.
2. **Hidden information:** fog of war, recon, messaging, and the "truth vs belief" view.
3. **Memory:** a document workspace per nation and the tool loop, so leaders keep doctrines and plans across turns.
4. **Economy:** manpower and infrastructure first, then strategic resources, then supply lines and encirclement.
5. **Technology:** field investment, the era calendar and a growing catalog.
6. **Command:** generals and planners, command points, and local models behind the provider-neutral interface.
7. **Endings and invention:** collapse, structured peace, and later leader-designed units.

Two steps were added on 2026-12-04. The phase numbers above stay as they are.

**Geography step, between phases 3 and 4:** coastlines, rivers, impassable terrain and chokepoints.

- The map stops being a filled rectangle. The generator and the map file format gain seas that shape the land into coasts, bays and peninsulas. In this step the sea is impassable water: nothing moves on it.
- They also gain rivers along region borders and impassable land such as high mountains or lakes, so maps have natural defensive lines and narrow passages.
- Movement and combat gain rules for them: attacking across a river is harder, and impassable areas cannot be entered.
- The viewer draws all of it.
- Still out of scope: more than two nations.

**Naval step, between phases 5 and 6:** navies, islands and landings. It comes after the economy and technology because ports, supply by sea and naval technology build on them.

- Sea zones become a second kind of space, with their own adjacency and control.
- New catalog entries: warships and transports, built in ports.
- Naval combat, shore bombardment, and amphibious landings on a coast.
- Islands become reachable, so maps can include them.
- Blockade and supply by sea tie into the supply lines from phase 4.

## Backlog

Approved ideas that are deliberately not in the build order. Nothing here is scheduled; an item moves into the build order only when the owner says so.

**3D viewer** (owner's choice, 2026-12-05): a 3D view of the war, added to the viewer as a 2D/3D switch, not a replacement.

- three.js, vendored as a single ES module file under `viewer/vendor/`, with still no build step. This is the one allowed exception to the viewer's no-packages rule, and it applies only once the item is taken up.
- Viewer only: it reads the same turn files, and the engine, leaders and file formats do not change.
- Regions are extruded from their polygons into a low-poly board. Peaks become cones, lakes and sea flat water, rivers strips along borders. Units are simple tokens that glide along their moves between turns, with a flash where combat happens.
- The truth vs belief view carries over: unseen regions are greyed or hazed.
- The panels, event log and documents stay as they are.

## Cost Notes

- Real cost is turns × agents × tokens. Delegation multiplies it.
- Rough floor for a 50-turn game with one model call per leader turn (assuming about 20K tokens read and 3K written per call): about $14 on Claude Opus 5.5 and about $0.35 on Claude Haiku 5.5, using prices listed as of 2026-11-03.
- A tool loop makes several calls per turn and thinking is billed as output, so real costs will be higher. Phase 1 will give measured numbers.
- Measured numbers are pending: as of 2026-12-04 the Claude leader is built and tested against a fake server, but no live game has run because the machine has no API credentials yet. The phase 1 briefing is about 3,500 tokens per call on a 30-region map (estimated from its length), well under the 20K assumed above.
- Develop on a cheap model and run showcase games on a stronger one.

## Lessons From Similar Projects

- **Structured interfaces work.** LLMs play long strategy games best when they query game state through tools instead of receiving all of it ([CivBench for Civ V](https://arxiv.org/html/2604.07733v1), [CivBench for Civ VI](https://arxiv.org/pdf/2609.02459), [CivRealm](https://arxiv.org/pdf/2401.10568)).
- **Long runs fail on coherence.** Agents misread their own state and spiral, so the engine must stay the source of truth ([Vending-Bench](https://arxiv.org/abs/2502.15840)).
- **LLM leaders tend to escalate,** and results depend heavily on the model and the framing ([Rivera et al.](https://arxiv.org/pdf/2401.03408), [King's College study](https://www.kcl.ac.uk/news/artificial-intelligence-under-nuclear-pressure-first-large-scale-kings-study-reveals-how-ai-models-reason-and-escalate-under-crisis)).
- **LLM umpires need constraints,** which is why combat is resolved by a deterministic engine ([Snow Globe](https://arxiv.org/html/2404.11446v1), [Army War College](https://warroom.armywarcollege.edu/articles/back-to-the-basics/)).
