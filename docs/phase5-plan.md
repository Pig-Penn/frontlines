# Phase 5 plan: technology

Status: **approved** by the owner on 2026-12-05 ("Approved."): all ten
recommended defaults, no changes. Section 2 is section 13 of
`docs/contracts.md`, where it is pinned in full and holds where the two
differ; the rules are under "Phase 5 rules" in the design doc.

Phase 5 adds technology, as the design doc describes it under "Technology":
leaders fund fields such as armor, aviation or industry, field levels rise
slowly and with some uncertainty, they unlock new catalog entries, and the
era calendar sets the overall pace. The build order adds "a growing
catalog". Today the catalog is fixed: four unit types and three buildings,
all available from turn 1. Phase 4 also left loose ends that this phase can
pick up:

- Points pile up with nothing to buy: turtles keep 250 to 480 unspent, and
  the local model kept 361 in the phase 4 demo. Research gives them a use.
- Oil and steel do not bind. The end-of-phase decision said "resources
  should matter more once phase 5 gives them more to buy". The new units
  cost more of both.
- Bombing was left out of phase 4 because it needs aviation.

## 0. What was checked before writing this

- **Every place that reads `catalog.units`.** These are the static briefing
  (`briefing._static_dict` lists every unit type), build validation
  (`orders.py`), production (`resolve.py`), setup, fog (`fog.py`), combat,
  and the viewer's legend (`mapview.js` lists every type in the run's
  `catalog.json`). A new unit type added to `frontlines/data/catalog.json`
  would show up in every game at all of these places. That would lengthen
  every tech-off briefing, change the pinned-seed tests and break
  byte-identity with phase 4. So gating can't be a check sprinkled over
  those sites. I put it in one place: a tech-off game loads the catalog with
  every tech-gated entry and the `tech` section removed. That stripped
  catalog is also the one copied into the run. Every site then sees exactly
  today's catalog, and a tech-off run's `catalog.json` is byte-identical to
  phase 4's. Old runs have no `tech` section, so they read as tech off.
- **Settings grow the usual way.** `tech: bool = False` in `Settings`,
  written to the manifest only when true, on for new games from the command
  line, `--no-tech` to turn it off. This is the same pattern as `fog`,
  `memory`, `economy` and `supply`.
- **Research needs the economy.** It is paid in points, and the new entries
  cost men, oil and steel. Tech on with the economy off is refused, as
  supply is (contracts 12.1). That keeps the number of rule combinations
  down.
- **Randomness.** `rng_for(seed, turn, stream)` hashes the stream name, so a
  new stream (`"research"`) disturbs no existing draw. Today's streams are
  `"movement"` and the scripted leaders' `leader:*` streams.
- **The calendar.** `months_per_turn` is read in exactly two places: the date
  advance in `resolve.py` and the date shown in the briefing. So the turn
  length can be the pace dial for technology without touching anything
  else (choice 3).
- **A missed deadline keeps the previous unit orders only.** A missed turn
  carries no builds, constructions or recon. If research had to be
  re-ordered every turn, every missed turn and every forgetful turn would
  fund nothing. The local model ordered no construction at all in the phase
  4 demo, so it will likely forget research too. That points to standing
  allocations (choice 4).
- **A new order section touches four places:** the schema and validation in
  `orders.py`, the shape recovery in `leaders/tools.py`, the Ollama reply
  handling in `leaders/local.py`, and the scripted leaders. All four are in
  the parts below.
- **Token headroom is small.** The Ollama loop uses about 10,000 to 11,000
  estimated tokens of its 16,384 context, and phase 4 added exactly 600 more.
  A growing catalog grows `static_text()`, which must stay byte-identical on
  every turn. So the full tech table, with the gated unit types, goes in the
  static part once. Only current levels and progress go in the situation.
  I set a budget of **at most 400 more tokens** on a turn-1 briefing (30
  regions, fog and memory on, Ollama estimate, text only) for the whole
  phase, and I will measure it at each stage.

## 1. The choices that shape how it feels to watch

Each choice has my recommended default. "Approve" means all ten defaults.
The numbers are first guesses, to be tuned in the stage A playtests.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How the phase is built** | Two stages. **A:** research, the era calendar and the new ground and industry entries. **B:** aviation (better recon, then bombing buildings). Each stage is built, playtested with scripted games and committed before the next starts. You get a short report with numbers after A. The demo game and the go-ahead come at the end of B. | One stage with no aviation (choice 9's alternative). Bombing and the aviation field would wait for the naval step or later. |
| 2 | **Tech is a game setting** | On for new games, but only with the economy on. `--no-tech` gives exactly the phase 4 game. Old runs read as tech off. | Always on with the economy. Simpler, but the A/B playtests and the pinned-seed tests need a way to turn it off. |
| 3 | **Pace: the era calendar** | Every level has a **historical year**. Researching a level before its year costs more: +30% for each year early. Researching it after its year costs less: −10% for each year late, down to half price. The calendar is the date, so `months_per_turn` is the pace dial. At the default 1 month a turn, a 60-turn game (1918 to 1923) reaches level 1 in a field only with steady funding. That matches the design doc ("technology barely moves in a small run"). At 3 months a turn, the same 60 turns span 15 years and most fields reach level 2. **Testing and showing it:** the stage playtests run at 1 and at 3 months a turn. The demo is 15 turns from 1930 at 6 months a turn (to 1937), so the levels arrive while you watch. No documented decision changes. | A tech-only speed multiplier (`--tech-pace 3`), so tech moves fast in a game whose turns stay at one month. More flexible, but the dates on screen then no longer match the technology. |
| 4 | **How research is funded** | A **standing allocation**: points per turn for each field, kept until the leader changes it, including across missed turns. Example: `research: {"armor": 10, "industry": 5}` sets it, and `{}` clears it. Research is paid from what is left after the turn's builds, constructions and recon, in field order, as far as the points go. So it never blocks a build, and a forgetful leader keeps researching. | Research ordered fresh every turn, like builds. Its spending is then always an active choice. But a local model that forgets the order funds nothing, and a missed turn funds nothing. |
| 5 | **Uncertainty** | Each field gathers progress points. Once progress reaches the next level's cost (with the calendar's price at that moment), each turn has a 50% chance of the breakthrough, from the `"research"` stream. It is certain once progress reaches 1.5 times the cost. Progress beyond the cost carries over to the next level. So a level arrives 0 to a few turns after it is paid for, and neither side can time the other's. | Fixed costs and no chance. Perfectly predictable, and the design doc asks for "some uncertainty". |
| 6 | **Fields and what they give** | Five fields, levels 0 to 3, all as catalog data. **Infantry:** L1 motorized infantry, L2 machine-gun infantry, L3 mechanized infantry. **Armor:** L1 medium tank, L2 better armor, L3 heavy tank. **Artillery:** L1 heavy artillery, L2 anti-tank guns, L3 self-propelled guns. **Industry:** +10% production per level (rounded down), and factories go to level 3 at industry 2. **Aviation:** stage B (choice 9). A level that only "improves" (armor L2) gives +10% attack and defense to that field's units, new and old. Every other unlock is a new unit type. Old types stay buildable, so a poor side can keep buying cheap infantry. Phase 4's four units are level 0 and need nothing. Year by level: L1 1925, L2 1933, L3 1940. Cost: L1 300, L2 600, L3 1,000 points at the level's year. | Flat bonuses only (+10% a level to that field's units) with no new types. Cheaper in tokens and code, but the catalog does not grow, which is what the build order asks for. |
| 7 | **New units cost oil and steel** | The new types cost more of both, so resources finally bind. Some examples: medium tank 3 oil and 3 steel, heavy tank 4 and 5, motorized infantry 1 oil, heavy artillery 2 steel, self-propelled guns 2 and 3. Stockpiles become a playtest metric. Research itself costs only points. | Research also costs steel. That gives steel a second use, but it adds another way for a local model's order to be rejected. |
| 8 | **Under fog** | Enemy tech levels and progress are hidden. Seeing an enemy unit of a gated type tells the nation that the enemy has at least the level it needs, for example "Valmark: armor ≥ 1 (medium tank seen turn 12)". That is remembered for the rest of the game, because levels never go down. A breakthrough event is written to the turn file for the viewer, but is shown only to the nation that made it. | Tech levels public, like ownership. Simpler and cheaper in tokens, but an arms race nobody can see coming is more fun to watch. |
| 9 | **Aviation (stage B)** | No aircraft on the map. Aviation is a field whose levels improve missions. **L1:** recon radius +1. **L2:** a new `bomb` mission, flown like recon (one a turn, 15 points), at an enemy region no more than 3 steps from your own. It knocks one level off a building there: factory first, then rail, then fort. **L3:** two missions a turn, and a bombing also takes 1 strength from each unit in the region. This finally lets factories and rail be bombed, as the design doc's economy section says. Under fog, a bombed nation sees the bombing but not the bomber's level. | Aircraft as units that move, fight and can be shot down. Far richer, but it is a new layer of the engine about the size of the naval step. I would leave it for later. |
| 10 | **What leaders are told, and the viewer** | **Static part:** a TECH table with fields, levels, years, base costs and what each level gives, and the gated unit types with "needs armor 1". **Situation:** one TECH line, e.g. `Tech: armor 1 (140/600, +10), industry 0 (30/300, +5), infantry 0, artillery 0.` The enemy's known minimums go on the enemy line. **Viewer:** a tech panel per nation (levels, progress and allocation over time), breakthroughs in the event log, and a glyph for each new unit type. The legend lists only the types the run's catalog holds. | Situation only, with costs and unlocks listed only for the next level of each field. Smaller static text, but the TECH line grows, and leaders cannot plan beyond the next level. |

**The risk to watch.** Technology can snowball. The side that is ahead
earns more (industry), fights better and wins more, so it pulls further
ahead. That can end games sooner and make them one-sided. Supply and the
calendar's cheaper catch-up (−10% a year late) push the other way. After each
stage I play the 9 scripted strategy pairs on seeds 42 and 7, 60 turns, with
fog, memory, geography, economy and supply on, tech on against `--no-tech`,
at 1 and at 3 months a turn. I will compare results, the turn each game
ends, captures, levels reached, points unspent and oil and steel stockpiles.
If games turn sharply more one-sided, I report it with numbers before stage
B. I will not quietly tune it away.

**Cost.** None. No Claude game runs in this phase. Playtests use scripted
leaders and `qwen3.5:9b` through Ollama.

## 2. Stage A contracts: research, calendar and the new entries

Every new field is left out of files when tech is off, so tech-off runs stay
byte-identical to phase 4.

### 2.1 Settings and command line

- `Settings.tech: bool = False`, written to the manifest only when true.
  `from_dict` refuses tech on with the economy off.
- `run` turns tech on for new economy games. `--no-tech` turns it off, and
  `--no-economy` turns it off as well. `run` also gains
  `--start-date` and `--months-per-turn` (today only the settings have
  them), so the playtests and the demo can set the pace.

### 2.2 Catalog

A new optional section, `tech`. The levels are a list, index 0 being level
1:

```json
"tech": {
  "fields": {
    "armor": {"name": "Armor", "levels": [
      {"year": 1925, "cost": 300},
      {"year": 1933, "cost": 600, "unit_bonus": 0.1},
      {"year": 1940, "cost": 1000}]},
    "industry": {"name": "Industry", "levels": [
      {"year": 1925, "cost": 300, "production_bonus": 0.1},
      {"year": 1933, "cost": 600, "production_bonus": 0.1, "factory_max_level": 3},
      {"year": 1940, "cost": 1000, "production_bonus": 0.1}]}
  }
}
```

- The bonus keys are optional, and each level's bonuses add to the ones
  below it.
- Unit types gain an optional `requires: {"field": level}`. The default is
  `{}`, which means always available. Unit types also gain an optional
  `field`: the field whose `unit_bonus` they receive. The phase 4 units get
  a field too (infantry `infantry`, tank `armor`, artillery `artillery`,
  cavalry none), so armor L2 also helps old tanks.
- New tech rules (`TECH_RULE_DEFAULTS`, shown only with tech on):
  `tech_early_mult_per_year` 0.3, `tech_late_discount_per_year` 0.1,
  `tech_min_price_mult` 0.5, `tech_breakthrough_chance` 0.5,
  `tech_certain_mult` 1.5.
- **Gating, in one place:** `Catalog.for_settings(settings)` returns the
  catalog unchanged when tech is on. When tech is off, it returns a copy
  with every unit type that has a non-empty `requires` removed, and with
  `tech`, `requires`, `field` and the tech rules removed too. The runner
  uses it when it creates a run, and writes that copy as the run's
  `catalog.json`. Every other site reads the run's catalog, as today.

### 2.3 State

```python
@dataclass
class TechState:
    level: int = 0
    progress: int = 0                    # points gathered towards the next level

@dataclass
class NationState:
    ...                                  # existing fields unchanged
    tech: dict[str, TechState] | None = None        # None when tech is off
    research: dict[str, int] | None = None          # standing allocation, points a turn
```

In the turn file, `state.nations[x]` gains `tech` (`{field: {"level",
"progress"}}`, every field in sorted order) and `research` (`{field:
points}`, sorted, only fields above 0), both only with tech on.

**The price of a level:** with `y` = the current year minus the level's
year, `price = ceil(cost * m)`, where `m = 1 + early * (-y)` when `y < 0`
and `m = max(min_mult, 1 - late * y)` when `y ≥ 0`.

### 2.4 Orders

```json
"research": {"armor": 10, "industry": 5}
```

- The section is optional. When it is present, it replaces the standing
  allocation. `{}` clears it. Unknown fields, negative numbers, fields
  already at their top level, and non-integers are rejected one entry at a
  time. A total above the nation's points this turn is allowed, because
  research takes only what is left.
- Builds are rejected when the unit type's `requires` is not met. The
  reason names the field and level.
- The section exists in the schema only with tech on. Without tech it is
  rejected as a whole section with a reason, as `construct` is without the
  economy.
- A missed deadline keeps the standing allocation, because it is state and
  not an order.

### 2.5 Turn resolution

These are changes to section 5 of the contracts and to 10.6 and 12.5, and
they apply only with tech on.

1. **Apply orders.** A `research` section first replaces the allocation
   (`research_set` event). After constructions, each field in sorted order
   takes `min(allocation, points left)` from the pool into its `progress`
   (`research` event: `nation`, `spent` `{field: points}`).
2. **Combat.** In `_power`, each unit's term is also multiplied by
   `1 + unit_bonus` of its own nation's level in the unit type's field,
   before its supply factor. That is one optional argument through
   `run_movement_phase` and `resolve_battle` (`tech_mult: dict[str, float]`,
   unit id to multiplier, empty by default). An empty map leaves every
   number unchanged.
3. **Income.** Production, including factory production, is multiplied by
   `1 + production_bonus` and rounded down. Industry's `factory_max_level`
   raises the factory's maximum level for that nation's `construct` orders.
4. **Research (a new step, after income and before victory).** For each
   nation in sorted order, and each field in sorted order below its top
   level: compute the price of the next level at the date of the state
   being resolved. If `progress ≥ price`, draw one number from
   `rng_for(seed, turn, "research")`. The draws are taken in that fixed
   order, and only for fields that qualify. A breakthrough happens if the
   number is below `tech_breakthrough_chance`, or if
   `progress ≥ price * tech_certain_mult`. On a breakthrough the level goes
   up by 1, `progress` drops by `price`, and a `tech_breakthrough` event is
   written (`nation`, `field`, `level`). At most one level per field per
   turn. The new level counts from the next turn's orders.

New events, with tech on only: `research_set` (`nation`, `research`),
`research` (`nation`, `spent`), `tech_breakthrough` (`nation`, `field`,
`level`).

### 2.6 Fog

- A nation always knows its own levels, progress and allocation.
- Enemy levels are hidden. Each nation's beliefs gain `enemy_tech_min`
  (`{field: {"level", "seen_turn"}}`). When a unit of a type that `requires`
  a level is in sight, that field's known minimum rises to that level, and
  it is never forgotten.
- `research`, `research_set` and `tech_breakthrough` events are filtered to
  their own nation in the briefing's event list.

### 2.7 Briefing

- **Static** (tech on): the TECH table (fields, levels, years, base costs,
  what each gives), the price rule in one line, and each gated unit type's
  `needs`. A tech-off briefing is byte-identical to today's.
- **Situation:** the TECH line (level, progress towards the next level's
  current price, allocation), and the enemy's known minimums.
- **Orders format:** the `research` section, in one line.

### 2.8 Scripted leaders

They need allocations, or the playtests show nothing about technology. By
strategy: **balanced** puts a share of its income into industry, then armor.
**Aggressor** goes into armor and infantry and keeps buying units first.
**Turtle** sends its spare points (the 250 to 480 it hoards today) into
artillery and industry. They build the best unlocked type of each family
that their men, oil and steel allow. Everything they know comes from the
briefing.

## 3. Stage B in outline

Its contracts are written when it starts, from choice 9. It adds the
`aviation` field (recon radius at L1, `bomb` at L2, a second mission and unit
damage at L3), the `bomb` order section and its validation, `bombing` events
filtered under fog, bomb marks in the viewer, and scripted leaders that bomb
the enemy's factories and rail.

## 4. Parts

Built one after another, except where marked. Each part gets the files it
owns, the contracts above, and what done looks like. Model and effort come
from the table in `docs/coordinator.md`.

| Part | Owns | Model, effort |
|---|---|---|
| A1. Settings, catalog (`tech` section, new entries, `for_settings`), state, research and income steps, combat multiplier, build validation, runner and command line | `model.py`, `data/catalog.json`, `engine/resolve.py`, `engine/combat.py`, `engine/movement.py` (pass-through only), `orders.py`, `setup.py`, `runner.py`, `cli.py`, tests | sonnet, medium (tech fields) |
| A2. Briefing, orders format, the shape recovery for `research`, fog minimums | `briefing.py`, `fog.py`, `leaders/tools.py`, `leaders/local.py`, tests | opus, high (briefing and orders format; fog) |
| A3. Scripted leaders (in parallel with A4) | `leaders/scripted.py`, tests | sonnet, medium |
| A4. Viewer (in parallel with A3) | `viewer/` | sonnet, medium |
| A5. Fresh code review of stage A | read-only | opus, high |
| A6. Playtest analysis of stage A | scratch only | opus, high |
| B1 to B5 | the same split for aviation | as above |

Between parts, I read the diff, run the suite and play a real game end to
end before calling a part done. The contracts go into `docs/contracts.md`
before A1 starts.
