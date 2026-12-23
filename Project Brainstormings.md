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

## Status

Where the project stands, what comes next and the known flaws: [docs/status.md](docs/status.md).
What playtests showed and what was decided on them, phase by phase: [docs/findings.md](docs/findings.md).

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
