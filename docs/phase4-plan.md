# Phase 4 plan: economy

Status: **approved by the owner on 2026-12-05**, with every default except
choice 4: the unit cap goes when economy is on (see choice 4). **Done**
(2026-12-05): stages A, B and C are built; their contracts are sections 10,
11 and 12 of `docs/contracts.md`, which hold where they and this plan
differ, and the findings and end-of-phase decisions are in `docs/findings.md`.

Phase 4 adds the economy from the design doc ("Economy" under Design
Decisions): manpower, infrastructure, strategic resources and supply lines
with encirclement. Today a nation has one resource (production points) and a
flat cap of 40 units. Scripted games show what that leads to. One side fills
the cap by turn 10 to 20, and after that its income has nothing to buy. A
fully garrisoned capital also stalls a won war. Phase 4 gives points
something to buy (buildings), and makes men the scarce thing instead of the
cap. Cutting a front open becomes worth something, because it starves what
is behind it.

The build order already gives the order inside the phase: "manpower and
infrastructure first, then strategic resources, then supply lines and
encirclement". This plan settles the rules that shape the feel for all three
stages now. It pins exact contracts only for the first stage. The numbers
tuned in stage A will move the later stages, so I write each later stage's
contracts when it starts.

## 0. What was checked before writing this

- **Settings can grow again the way fog and memory did.** `Settings.fog` and
  `Settings.memory` default to false in the dataclass and in a manifest that
  lacks them, and `to_dict` writes them only when true. The command line
  turns them on for new games. An `economy` setting follows the same
  pattern, so every pinned-seed test and every old run keeps its meaning.
- **Region resources already take extra keys.** `Region.resources` accepts
  any name with a whole number of 0 or more, and requires only
  `production`. Only `production` is read today (`briefing.py` twice and
  `resolve.py` once). Adding `manpower`, `oil` and `steel` keys needs no
  format change, but the generator writing them would change today's
  `map.json` bytes. So the generator gets `economy: bool = False`, as
  geography got `geography: bool = False`, and draws them from its own seed
  string.
- **Rules leak into every briefing.** `_static_dict` copies all of
  `catalog.rules` into the static briefing. New economy rules in
  `catalog.json` would lengthen every game's briefing, economy or not. The
  fog rules already avoid this with a list (`FOG_RULES`) that is added only
  when fog is on. Economy rules need the same treatment, and so do the
  optional `manpower`, `oil` and `steel` fields on unit types.
- **Buildings belong in the dynamic briefing.** `static_text()` must be
  byte-identical on every turn, and buildings change. Deposits never change,
  so they can sit in the static map list.
- **Where the rules attach.** Combat power is one function
  (`combat._power`), where the river multiplier went. A fort multiplier and,
  later, an out-of-supply multiplier attach there in the same way, behind
  optional arguments to `resolve_battle`. Recovery (`resolve._recover`),
  production (`_produce`) and income (`_collect_income`) are each one small
  step outside the movement tick loop. The tick loop in `movement.py` is the
  most delicate code in the engine, and I keep phase 4 out of it (see
  choice 6).
- **New order kinds touch four places:** the schema and validation in
  `orders.py`, the `submit_orders` shape recovery in `leaders/tools.py` (it
  parses array sections sent as strings), the Ollama reply handling in
  `leaders/local.py`, and the scripted leaders. All four are in the parts
  below.
- **Scripted leaders buy only units.** `_builds` spends points on units until
  the cap or the cities are full. Unless they learn to spend on buildings
  and to respect manpower, the scripted playtests will show nothing about
  the economy. Their part is not optional.
- **The token budget is tight.** The Ollama loop already estimates 10,000 to
  11,000 tokens of its 16,384 context (phase 3 findings). The geography step
  added about 50. Phase 4 adds a resources line, building marks and a
  construction section. I set a budget of **at most 400 more tokens** on a
  turn-1 briefing on a 30-region map at the end of the phase, and I will
  measure it at each stage.

## 1. The choices that shape how it feels to watch

Each choice has my recommended default. "Approve" means all ten defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How the phase is built** | Three stages, each built, tested with scripted games and committed before the next starts. **A:** manpower and infrastructure. **B:** strategic resources. **C:** supply and encirclement. You get a short report with numbers after A and after B. The demo game and the go-ahead come at the end of C. | One checkpoint per stage, each with its own demo and go-ahead. Slower, but you see the numbers move before I build on them. |
| 2 | **Economy is a game setting** | On by default for new games. `--no-economy` gives exactly the phase 3 game (production points and the unit cap only). Old runs read as economy off. | Always on. Simpler, but the pinned-seed tests and the A/B playtests rely on being able to turn it off. |
| 3 | **What manpower is** | A pool of men per nation. It grows each turn by the `manpower` of the regions the nation holds: 1 for most regions, 2 for a city, 3 for a capital, so about 19 a turn on a 30-region map. A nation starts with 60. A new unit costs men as well as points (infantry 10, cavalry 8, artillery 6, tank 6). **Recovery costs men too:** each point of strength a unit regains costs 1 man. When the pool runs short, units recover in unit-id order until it is empty. The aim is that after about turn 10 men, not points, limit the army, and spare points go to buildings. | Recovery stays free and only new units cost men. Battles then cost nothing beyond the units destroyed, and the pool binds much later. |
| 4 | **What happens to the unit cap** | **Owner's decision: no cap when economy is on.** Manpower and city capacity are the only limits. `unit_cap` stays in `Settings` for economy-off games, where it still applies. I will report the largest army in each playtest, as the watch for runaway growth in long games. | (The recommended default was to keep the cap of 40 as a safety ceiling; not chosen.) |
| 5 | **Buildings** | Three kinds, built in your own regions with points, through a new `construct` order. **Factory:** 40 points over 4 turns, +2 production in that region, up to 2 levels. **Fort:** 20 points over 2 turns, multiplies the defender's power by 1.2 per level, up to 2 levels, on top of terrain. **Rail:** 10 points over 1 turn, one level. One construction per region at a time. A construction is lost if the region is captured first. **On capture:** forts are destroyed, a factory loses one level, and rail survives for the new owner. | Forts kept by the captor, which makes a captured line harder to retake. Factories untouched by capture. Bombing is not offered in either case: it needs aviation (phase 5). |
| 6 | **What rail does** | Strategic redeployment, outside the movement ticks. Before movement, a unit with a move order that stands in your own railed region, whose target is your own railed region joined to it by your own railed regions, goes there at once. It then holds and does nothing else that turn. Each nation may move at most 4 units by rail a turn, in unit-id order, and only into free room. Rail never carries a unit into an enemy region. You get reserves that jump across the country, and the tick loop is left alone. | Rail adds 1 to a unit's speed while it moves through railed regions you own. It feels more natural, but it changes the tick loop, the riskiest code in the engine. |
| 7 | **Strategic resources (stage B)** | Two resources, oil and steel. Each is found in about one region in six, balanced between the nations at the start, and some lie near the front. Each deposit adds 1 a turn to a stockpile. A tank costs 2 oil and 2 steel, artillery 1 steel, a factory level 2 steel. Without them those things cannot be built. This turns some regions into objectives worth taking. | Oil is also an upkeep cost: a tank burns 1 oil a turn, and a tank without oil cannot move. Sharper, but it adds a failure state that local models will often trip on. |
| 8 | **Supply and encirclement (stage C)** | A region is **in supply** when a chain of regions its owner holds joins it to the owner's capital. Rivers do not block supply, and ownership is public, so both sides can work it out. Units in a cut-off region have attack and defense multiplied by 0.7, regain no strength, and lose 1 strength a turn. They wither over about 8 turns, then are destroyed. A cut-off region gives no production and no manpower, and a cut-off city cannot build. Supply is judged at the start of the turn, from the state the leaders saw, and again after movement for recovery and attrition. | A cut-off city also supplies the units next to it, so a pocket with a city can hold out. More realistic, but pockets rarely fall, and pockets falling is the drama this stage is for. |
| 9 | **What leaders are told and can order** | One `ECONOMY` block: men, points and stockpiles with their income, and the costs of units and buildings. Each own region line gains its buildings (`fort 2`, `factory 1`, `rail`), and a `!` marks a cut-off region in stage C. Deposits sit in the static map list. A new orders section, `construct: [{"building": "fort", "region": "r07"}]`. Under fog, buildings in enemy regions are seen only when the region is in sight, and remembered like units. Enemy men and stockpiles are hidden, like enemy points are today. | All buildings public, like ownership. Simpler and cheaper in tokens, but it removes a reason to fly recon. |
| 10 | **The viewer** | A small mark per building on each region (fort, factory, rail). An economy panel per nation with men, points and stockpiles over time, and its constructions. Deposits drawn as icons. In stage C, cut-off regions are hatched and out-of-supply units dimmed. | Panel only, with no marks on the map. |

**The risk to watch.** Forts push towards draws, and the game already tends
to stall: two balanced scripted leaders draw at 60 turns, and a garrisoned
capital stalls a won war. Encirclement in stage C pushes the other way.
After each stage I play the 9 scripted strategy pairs on seeds 42 and 7, 60
turns, fog, memory and geography on, economy on against `--no-economy`. I
compare results, the turn each game ends and captures per game. If draws
rise sharply after stage A, I report it with numbers before starting B. I
will not quietly tune it away.

**Cost.** None. No Claude game runs in this phase. Playtests use scripted
leaders and `qwen3.5:9b` through Ollama.

## 2. Stage A contracts: manpower and infrastructure

These become section 10 of `docs/contracts.md` once approved, and the rules
go under "Phase 4 rules" in the design doc. Every new field is left out of
files when economy is off, so economy-off runs stay byte-identical to phase 3.

### 2.1 Settings, catalog and map

- `Settings.economy: bool = False`, written to the manifest only when true.
  `Settings.starting_manpower: int = 60`, written only when economy is on.
- Unit types gain an optional `manpower` (whole number, 0 or more). Missing
  means 0, and it is shown to leaders only with economy on. Catalog values:
  infantry 10, cavalry 8, artillery 6, tank 6.
- A new optional catalog section, `buildings`:

```json
"buildings": {
  "factory": {"name": "Factory", "cost": 40, "build_turns": 4, "max_level": 2,
              "production_per_level": 2, "on_capture": "lose_level"},
  "fort":    {"name": "Fort", "cost": 20, "build_turns": 2, "max_level": 2,
              "defense_mult_per_level": 1.2, "on_capture": "destroy"},
  "rail":    {"name": "Rail", "cost": 10, "build_turns": 1, "max_level": 1,
              "on_capture": "keep"}
}
```

  The fort multiplier compounds: level 2 gives 1.2 × 1.2 = 1.44.
- New economy rules (`ECONOMY_RULE_DEFAULTS`, read with `Catalog.rule`, shown
  in the briefing only with economy on): `recovery_manpower_per_strength` 1,
  `rail_moves_per_turn` 4, `manpower_default_capital` 3,
  `manpower_default_city` 2, `manpower_default` 1.
- A region's men come from `resources.manpower`. When the key is missing (a
  hand-written or older map), the three defaults above apply by capital,
  city or other. `generate_map(..., economy=True)` writes `manpower` into
  each region, from its own seed string (`"mapgen-eco:{seed}:{regions}"`).
  With `economy=False` the map is byte for byte as today.

### 2.2 State

```python
@dataclass
class NationState:
    production_points: int; income: int = 0
    manpower: int | None = None          # None when economy is off
    manpower_income: int | None = None

@dataclass
class ConstructionItem:
    nation: str; building: str; region: str; turns_left: int

@dataclass
class GameState:
    ...                                  # existing fields unchanged
    buildings: dict[str, dict[str, int]] = field(default_factory=dict)
        # region id -> {building kind: level}; only levels above 0
    construction_queue: list[ConstructionItem] = field(default_factory=list)
```

In the turn file: `state.nations[x]` gains `manpower` and `manpower_income`,
and `state` gains `buildings` and `construction_queue`, all only when
economy is on. A building belongs to the region, not to a nation: it serves
whoever holds the region.

### 2.3 Orders

```json
"construct": [{"building": "factory", "region": "r05"}]
```

Validation rejects an item when: the building kind is unknown; the region is
not the nation's; the region already has a construction under way, or is at
the building's `max_level`; the points left after this turn's builds are
too few. A build is also rejected when the men left are too few, checked in
order with the points, as points are today. With economy on, the unit cap
check on builds is not made. The `construct` section exists
in the schema only with economy on. Without economy it is rejected as a
whole section with a reason, as `recon` is without fog.

### 2.4 Turn resolution

Changes to section 5 of the contracts, economy on only:

1. **Apply orders.** Builds pay men as well as points. After recon, each
   construction is paid and queued (`construction_started` event: `nation`,
   `building`, `region`, `cost`).
2. **Rail moves (new, before the movement ticks).** For each nation in
   sorted order, its units in unit-id order: a unit qualifies if it has a
   move order, stands in a region its nation owns that has rail, and its
   target is a region its nation owns with rail, reachable through owned
   railed regions. It moves straight to the target if there is free room
   there, up to `rail_moves_per_turn` units for the nation. Its order
   becomes `hold`, and it is marked as stopped so the ticks skip it
   (`rail_move` event: `nation`, `units`, `from`, `to`). A unit that cannot
   fit stays and moves normally in the ticks.
3. **Movement and combat.** Unchanged, except that defender power is also
   multiplied by the fort multiplier of the region being assaulted. That is
   one optional argument to `resolve_battle` (`fort_mult: float = 1.0`),
   applied in `_power` after terrain. Clashes ignore forts.
4. **Capture effects.** Applied in the movement phase as each capture
   happens: a construction in the region is lost (`construction_lost`),
   then each building follows its `on_capture`. The `capture` event gains
   `buildings_lost` when anything was destroyed or lost a level.
5. **Recovery.** Each eligible unit, in unit-id order, regains strength as
   today, paying `recovery_manpower_per_strength` men per point (fractions
   rounded up to whole men). It regains only what the pool can pay for.
6. **Production.** Units as today. Then constructions count down. At zero
   the building's level in that region goes up by one
   (`construction_done`).
7. **Income.** Production now includes factory levels. Manpower income is
   the sum of the held regions' men. Both go into the `income` event, as
   `amount` and `manpower`.

### 2.5 Fog

Each nation's beliefs gain, per region in sight, the buildings seen there.
Those are remembered for `memory_turns`, like units. A nation always knows
its own buildings. Enemy `manpower` is hidden, as enemy points are.

### 2.6 Briefing

- Static (economy on): unit costs show men, a BUILDINGS table (cost, turns,
  effect, levels, what capture does), the rail rule in one line, and each
  region's `men` value in the map list.
- With economy on, the unit cap and its room are left out of the briefing
  (static settings and situation), since no cap applies.
- Situation: the `ECONOMY` line (`Points 34 (+37). Men 52 (+19).`), the
  construction queue, and buildings on each region line the nation can see.
- An economy-off briefing is byte-identical to today's.

### 2.7 Scripted leaders

They respect the men left when buying units, and with economy on they read
no unit cap room (there is none). They spend points that their
unit builds cannot use (no men, no room) on buildings, by strategy:
turtles build forts on the front and around the capital, balanced leaders
build factories inland and rail between the capital and the front, and
aggressors build little but rail. Rail moves are used to send reserves to a
threatened front region. Everything they know comes from the briefing.

## 3. Stage B and C, in outline

The contracts for these are written when each stage starts, from choices 7
and 8 above:

- **Stage B:** `oil` and `steel` in `Region.resources` (generator, under
  `economy=True`), stockpiles in `NationState`, optional `oil` and `steel`
  costs on unit types and buildings, deposit marks in the briefing and the
  viewer, and scripted leaders that try to hold deposits.
- **Stage C:** a pure function `supply.connected(state, game_map, nation_id)
  -> set[str]`, used by the engine, the briefing and, through the briefing's
  marks, the scripted leaders. An `out_of_supply` argument to
  `resolve_battle`. Attrition and the loss of income and builds in cut-off
  regions. Hatching in the viewer.

## 4. Parts, files and delegation (stage A)

Each part brings its own tests. Model and effort follow the table in
`docs/coordinator.md`. Anything that touches combat, movement, the briefing
or the orders format is opus/high, even inside a manpower part.

| # | Part | Owns these files | Model / effort (table row) | Runs |
|---|---|---|---|---|
| 1 | Contracts and rules written into the docs | `docs/contracts.md`, `Project Brainstormings.md` | me (coordinator) | first |
| 2 | Model: `Settings.economy`, unit `manpower`, the `buildings` catalog section, the economy rules, `NationState` and `GameState` fields, `ConstructionItem`, round-trips; the generator's `economy=True` | `model.py`, `data/catalog.json`, `mapgen.py`, their tests | **sonnet / medium** (manpower, infrastructure) | after 1 |
| 3 | Engine: men paid for builds and recovery, constructions, capture effects, the fort multiplier, the rail step, income | `engine/resolve.py`, `engine/combat.py`, `engine/movement.py` (capture hook only), their tests | **opus / high** (combat and movement rules) | after 2, alongside 4 to 6 |
| 4 | Orders and briefing: the `construct` section, men checks, the schema, `submit_orders` recovery, the economy briefing, fog beliefs for buildings, `--no-economy` | `orders.py`, `briefing.py`, `fog.py`, `leaders/tools.py`, `leaders/local.py`, `cli.py`, `runner.py`, their tests | **opus / high** (briefing and orders format) | after 2, alongside 3, 5, 6 |
| 5 | Scripted leaders: men, buildings, rail | `leaders/scripted.py`, `tests/test_scripted.py` | **opus / high** (they mirror the rules) | after 2, alongside 3, 4, 6 |
| 6 | Viewer: building marks, the economy panel | `viewer/*` | **sonnet / medium** (viewer) | after 2, alongside 3 to 5 |
| 7 | Code review of the stage's diff | read only | **opus / high** (code review, fresh subagent) | after 3 to 6 |
| 8 | Integration, playtests, the stage A report | docs, `runs/` | me | last |

Part 4 owns the briefing's static and situation dicts, and part 5 reads
them. The field names in section 2.6 are pinned here so both can build at
once. I commit after each part once I have read its diff, the full suite
passes, and a real game runs end to end.

## 5. Checks and the end-of-phase demo

- **Regression:** with economy off, every existing test passes unchanged,
  and phase 1 to 3 and geography runs replay byte-identical.
  `generate_map(..., economy=False)` matches today's maps for every seed.
- **Determinism:** an economy game resumed halfway matches one played
  straight through.
- **Rules:** hand-built maps test each case: a build refused for lack of
  men, partial recovery when the pool runs dry, a construction lost to a
  capture, each `on_capture` behaviour, a fort level 2 assault, a rail move
  blocked by capacity, the rail limit, and a rail target that is not
  reachable by rail.
- **Stalling and spending,** after each stage: the 9 scripted pairs on seeds
  42 and 7, 60 turns, economy on against off. I report results, the turn
  each game ends, captures per game, how often a nation reaches the unit
  cap (economy off) or the largest army (economy on), points left unspent,
and what was built.
- **Briefing size:** turn-1 token estimate with economy on against off, on
  the same map, at each stage. Budget: 600 tokens at the end of the phase
  (raised from 400 by the owner on 2026-12-05, after stage A used about 424).
- **Demo, after stage C:** a 15-turn `ollama:qwen3.5:9b` (thinking off)
  mirror game with fog, memory, geography and economy, shown in the viewer.
  I report what the leaders built, whether they used rail, whether any
  pocket formed and withered, rejected orders and time per turn. Then I say
  plainly what works and what does not, and wait for your go-ahead.

## 6. Out of scope

Bombing and air power (phase 5 brings aviation). Technology unlocks
(phase 5). Ports, supply by sea and blockade (the naval step). Collapse as a
way to lose, and structured peace (phase 7). Trade between nations. More
than two nations. Leader-designed buildings.
