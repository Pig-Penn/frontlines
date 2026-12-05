# Geography step plan: coasts, rivers, impassable land

Status: **done.** Built on 2026-12-05, and given the owner's go-ahead the
same day. Approved by the owner on 2026-12-05, with all eight defaults.

**Changed since approval.** None of the eight defaults moved. These details
changed, and section 9 of `docs/contracts.md` has them:

1. A move to an adjacent region always goes straight there, across a river or
   not. Without it, the extra route cost made a detour tie with the crossing
   and win the tie-break, so a river assault could not be ordered at all.
   The briefing's river line says so. As a side effect a long route can avoid
   a river and still cross one on its last step; that is rare and accepted.
2. The generator grows the continent from one cell, splits the land between
   the two regions farthest apart (the west-east split left a nation in two
   pieces on most irregular coasts), lets a river end inland when it cannot
   reach the coast, and adds sites on very small maps.
3. Rivers are drawn wider than first built, with a pale casing, so they show
   on both nations' colours.

**Demo results.** `runs/geography-demo`: 15 turns, a draw, no missed turns,
about 95 seconds a turn, 11 rejected orders. Findings are in
`Project Brainstormings.md` under "Geography findings". The
step sits between phases 3 and 4 in the build order of
`Project Brainstormings.md` ("Geography step"). The contracts
in section 2 are copied into a new section 9 of `docs/contracts.md`, which becomes
the source of truth, and the rules go under "Geography rules" in the design
doc.

Until now every map has been a filled rectangle of land, split down the
middle. This step makes the map look and play like a place. Seas shape the
land into coasts, bays and peninsulas. Rivers run along region borders and
make attacks across them harder. High peaks and lakes block movement, leaving
narrow passages between them. The fog, the memory, the leaders and the turn
order stay the same. The engine gains one rule: the river. Sea, peaks and
lakes need no engine rule, because they are not regions, so nothing can
enter them.

## 0. What was checked before writing this

- **The generator can drop cells.** `mapgen.py` builds Voronoi cells over the
  whole rectangle and then assigns terrain. Choosing which cells are land
  before splitting the map between the nations is a change to one function
  (`_attempt`). The retry loop already re-seeds when a draw fails a check, so
  new checks (land connected, front wide enough) fit the existing pattern.
- **The viewer already finds shared borders.** `viewer/geometry.js`
  (`sharedSegments`) computes the edge two neighbouring polygons share, for
  the front line. A river therefore needs only a list of borders in the map
  file, not a drawn path. In the fallback layout for maps without polygons,
  a river border is the line between two region centres, drawn in river
  style.
- **No map version bump is needed.** `FORMAT_VERSION` is shared by every file
  kind. Phases 2 and 3 added optional fields with defaults instead of bumping
  it, and the new map fields follow that pattern. Every existing run and the
  test fixture load unchanged.
- **Today's maps stay available byte for byte.** About 30 calls to
  `generate_map(` across 8 test files pin outcomes for specific seeds.
  `generate_map` gains `geography: bool = False`. With the default, its
  output is today's map exactly, so those tests keep passing. The command
  line turns geography on for new games.
- **The engine's invariants hold.** `GameMap.validate()` requires every
  region to have an owner, and there is no neutral land. Retreats count
  distance across the whole region graph. Neither changes, because sea,
  peaks and lakes are drawings, not regions. Land must stay one connected
  graph, which the generator checks.
- **The starting force fits a narrower front.** `setup.default_placements`
  fills border regions up to capacity and puts the rest inland, so a shorter
  front just sends more of the 14 units inland.

## 1. The choices that shape how it feels to watch

Each choice has my recommended default. "Approve" means all eight defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **What sea, peaks and lakes are** | Shapes on the map, not regions. They have no owner, no id and no neighbours, so nothing can enter them and the engine needs no rule for them. The naval step later adds sea zones as a separate kind of space with their own ids. | Impassable regions with ids and no owner. Every part of the code that assumes each region has an owner (income, fog, the front line, the briefing) would need changing, for no difference in play. |
| 2 | **The shape of the land** | One continent with sea on every side, broken into bays and peninsulas. `--regions 30` still means 30 land regions, so games stay the same size. About one impassable feature (a peak range or a lake) per 10 land regions. | Land that reaches some edges of the map, or several islands. Islands wait for the naval step, because nothing can cross the sea before then. |
| 3 | **What a river does** | Attacking across a river multiplies a unit's attack power by 0.7. It applies to each attacking unit by the border that unit crosses, so in an attack from two regions where only one crosses a river, only those units are weakened. The flanking bonus is unchanged. Clashes are unaffected, because both sides would be crossing the same water. Sight and recon see across rivers. | A stronger penalty (0.5), or a river that makes the defender stronger instead. Both values are catalog data, so they can be tuned after playtests. |
| 4 | **Rivers and movement** | A river does not stop movement. Crossing one adds 1 to the cost of a route, so a unit's path prefers dry borders, but a leader who orders a crossing gets one. | Crossing a river ends the unit's movement for the turn, as rough terrain does. This slows tanks and cavalry and makes rivers stronger defensive lines. |
| 5 | **How many rivers** | Two or three rivers on a 30-region map, each 3 to 6 borders long, flowing from high ground to the coast. Some cross the front and some run behind it, so each side gets a line it can fall back to. | One long river along most of the front, as a fixed defensive line. That is dramatic, but it makes every map play alike. |
| 6 | **Keeping maps fair and open** | The generator rejects a map unless land is connected, the front has at least 3 passable borders (scaled up with map size), and the existing checks pass (capital depth, distance between capitals, production within 10%). Rivers on the front are not balanced between the sides, because a river on the front protects whichever side is defending. | Also require each nation to have the same number of river borders. Stricter, but it would reject many good maps. |
| 7 | **What leaders are told** | One rule line about rivers, and a `~` before every neighbour across a river in the MAP list (`borders r03 ~r07 r08`). Peaks and lakes need no mention: regions they separate are simply not neighbours. Coasts are not mentioned until the naval step gives them a use. This costs a few dozen tokens a turn, which matters because the Ollama loop already runs at 16,384 tokens. I will measure it. | Name every river and peak range in the briefing. It reads better but costs more tokens for no difference in play. |
| 8 | **The viewer** | Sea is drawn behind the land with a coastline. Peaks and lakes are drawn as their own shapes, and rivers as blue lines along the borders they follow, under the units and the front line. The legend gains river, peaks and lake. | Rivers only, with the sea left as plain background. |

One decision I made myself (tell me if you disagree): **geography is on for
every new game.** `run` and `mapgen` make geography maps unless given
`--flat`, which gives exactly today's maps. It is not a game setting like fog
or memory, because a map file already carries its geography: a hand-written
map can have rivers and peaks or not.

**The risk to watch.** Rivers and narrow passages favour the defender, and
the game already tends to stall: two balanced scripted leaders draw at 60
turns, and a garrisoned capital stalls a won war (phase 1 and 2 findings). The
checks in section 4 compare scripted games with geography on and off. If
draws rise or captures fall sharply, I will report it with numbers before the
demo, not tune it silently.

**Cost.** None. No Claude game runs in this step. Playtests use scripted
leaders and `qwen3.5:9b` through Ollama.

## 2. Contracts

### 2.1 Map file

Three optional fields, all with defaults that give today's map:

```json
{
  "sea": true,
  "rivers": [
    {"name": "Vessa", "borders": [["r03", "r07"], ["r07", "r11"], ["r11", "r12"]]}
  ],
  "features": [
    {"kind": "peaks", "name": "Grey Teeth", "polygon": [[410.0, 220.0], [450.0, 230.0], [440.0, 280.0]]},
    {"kind": "lake", "name": "Lake Orn", "polygon": [[600.0, 400.0], [640.0, 395.0], [630.0, 440.0]]}
  ]
}
```

- `sea` (default `false`): everything inside the map rectangle that is not a
  region or a feature is sea. With `false` the map is today's land
  rectangle.
- `rivers` (default `[]`): each river has a `name` and a list of `borders`.
  A border is a pair of region ids that are neighbours. The pair is written
  in id order, and no border belongs to more than one river. A river's
  borders need not be listed in order.
- `features` (default `[]`): shapes to draw. `kind` is `peaks` or `lake`.
  `polygon` is required, because a feature is only a drawing. The viewer
  ignores features when it uses the fallback layout. Unknown kinds are
  rejected by `validate()` so typos show up.
- `validate()` gains these checks: river borders are neighbour pairs, written
  in order, with no duplicates; feature kinds are known; feature polygons
  have at least 3 points. Every existing check is unchanged, including that
  the region graph is connected.
- `to_dict()` writes the three fields only when they differ from the
  default, so a flat map serialises byte for byte as today.

### 2.2 `model.py`

```python
@dataclass
class River:
    name: str
    borders: list[tuple[str, str]]     # each pair in id order

@dataclass
class Feature:
    kind: str                          # "peaks" | "lake"
    name: str
    polygon: list[tuple[float, float]]

@dataclass
class GameMap:
    ...                                # existing fields unchanged
    sea: bool = False
    rivers: list[River] = field(default_factory=list)
    features: list[Feature] = field(default_factory=list)
    def river_between(self, a: str, b: str) -> str | None: ...
        # The name of the river on the border a-b, or None. Order-free.
```

### 2.3 Catalog rules

Two new `rules`, with these defaults when a catalog lacks them (older runs):

| Rule | Default | Meaning |
|---|---|---|
| `river_attack_mult` | 0.7 | Multiplies the attack power of each unit that attacks across a river in an assault |
| `river_path_cost` | 1 | Added to the cost of entering a region across a river, in `find_path` |

### 2.4 Turn resolution

- **Pathing (contract 5.1):** the cost of entering a region is the existing
  own or enemy cost, plus `river_path_cost` when the border crossed is a
  river. Ties are broken as before. `find_path`'s signature is unchanged.
- **Assaults (contract 5.2):** attacker power is the sum over attackers of
  `attack * frac * terrain_attack * river`, where `river` is
  `river_attack_mult` if that unit's origin region and the target share a
  river border, otherwise 1.0. The flank bonus and the defender's power are
  unchanged.
- **Clashes:** unchanged. A clash on a river border has no river effect.
- **Retreats and fall-backs:** unchanged. A unit may retreat across a river.
- **`resolve_battle`** gains one optional parameter, keeping the pinned ones:

```python
def resolve_battle(attackers: list[Unit], defenders: list[Unit], region: Region,
                   catalog: Catalog, rng: random.Random, kind: str,
                   origin_count: int,
                   river_crossers: frozenset[str] = frozenset()) -> BattleResult: ...
    # river_crossers: ids of attacking units whose border into `region` is a river.
```

- The battle event (`battle`, contract 3.5) gains `"river": true` when any
  attacker crossed a river, so the viewer and the briefing can say so. The
  key is left out otherwise, so flat games write byte-identical events.

### 2.5 Fog

Unchanged. Sight and recon count steps through the region graph. Rivers do
not block them. Regions separated by peaks or a lake are not neighbours, so
neither sees the other unless they are joined some other way, which is the
existing rule.

### 2.6 Briefing

- In the MAP section, a neighbour across a river is written with a `~`
  before its id: `r07 Fenmark: forest, prod 2, cap 4; borders r03 ~r08 r11`.
- One line in the rules, present only when the map has rivers: "A `~` marks a
  border on a river. Units attacking across a river have their attack
  multiplied by 0.7. A route that crosses a river costs 1 more."
- A battle line in the turn's events notes "across the river" when the event
  has `river`.
- `static_text()` stays byte-identical across the turns of a run, because
  rivers do not change. A flat map's briefing is byte-identical to today's.

### 2.7 Generator

```python
def generate_map(seed: int, regions: int = 30, width: float = 1000.0,
                 height: float = 700.0, nations: list[dict] | None = None,
                 geography: bool = False) -> GameMap: ...
```

- `geography=False` returns exactly today's map for every seed.
- `geography=True`:
  1. Scatter more sites than `regions` (land, plus sea, plus features), build
     the Voronoi cells as today, and rank cells by a land score: a smooth
     noise field minus a falloff towards the map edges. The top cells are
     land, and the cells on the rectangle's border are always sea.
  2. Choose about `regions / 10` (at least 1) of the land cells as features:
     peaks on high ground, lakes on wet low ground. Never a capital, never a
     cell whose removal disconnects the land.
  3. Exactly `regions` land cells remain and become regions. Split them, place
     capitals, assign terrain, cities and production with the existing code.
  4. Rivers: start on high ground near peaks or a mountain region and follow
     region borders downhill on the elevation field to the coast. Keep only
     borders between two land regions. Two or three rivers on a 30-region
     map, scaled with size, each 3 to 6 borders long.
  5. Names for rivers and features come from the existing name generator,
     drawn from the same `rng`.
  6. Retry checks: land connected; each nation connected; the front has at
     least `max(3, regions // 10)` borders; the existing capital, distance
     and production checks pass.
- The generator's randomness stays inside its own seeded `random.Random`,
  with a separate seed string (`"mapgen-geo:{seed}:{regions}"`) so flat maps
  are untouched.
- The retry limit stays at 60 attempts. Over 200 seeds at 30 regions,
  geography maps must generate with no failure, and the attempt count is
  reported.

### 2.8 Command line

`run` and `mapgen` gain `--flat`. Without it they generate with
`geography=True`. `resume` reads the map from the run, as now. The run
manifest is unchanged: the map file in the run carries the geography.

### 2.9 Scripted leaders

Their attack odds (`_odds`) and route estimates (`_engine_route`) mirror the
engine. They gain the river multiplier for each attacker by its origin, and
the river path cost, so they do not misjudge a river crossing. The river
information comes from the `~` marks in the briefing's static data (a
`river_neighbors` list per region in `_static_dict`), not from the map, so a
leader still sees the world only through its briefing.

### 2.10 Viewer

- `sea: true`: the area outside the land is filled sea blue, and the land's
  outer edges are drawn as a coastline. Without it the viewer draws the map
  as today.
- `features`: peaks are drawn with a hatched rock fill, lakes in the sea
  colour with a shoreline, under the units.
- `rivers`: each river border is a blue line along the shared polygon edge
  (fallback layout: along the centre-to-centre link), drawn above the
  terrain and below the front line and units. A river's name is shown when
  the mouse is over it.
- A battle with `river` shows a small wave mark next to the battle burst.
- The legend gains river, peaks and lake, only when the map has them.

## 3. Parts, files and delegation

Each part brings its own tests. Model and effort follow the table in
`docs/coordinator.md`.

| # | Part | Owns these files | Model / effort (table row) | Runs |
|---|---|---|---|---|
| 1 | Contracts and rules written into the docs | `docs/contracts.md`, `Project Brainstormings.md` | me (coordinator) | first |
| 2 | Map model: `River`, `Feature`, the three map fields, `river_between`, validation, round-trip | `model.py`, `tests/test_model.py` | **sonnet / medium** (mechanical edits) | after 1 |
| 3 | River rules: catalog rules, `find_path` cost, the assault multiplier, the `river` event key, the briefing marks and rule line, `--flat` | `data/catalog.json`, `engine/movement.py`, `engine/combat.py`, `briefing.py`, `cli.py`, fixture catalog, their tests | **opus / high** (combat and movement rules; briefing) | after 2, alongside 4 to 6 |
| 4 | Generator: coasts, features, rivers, the new checks | `mapgen.py`, `tests/test_mapgen.py` | **sonnet / medium** (map generator) | after 2, alongside 3, 5, 6 |
| 5 | Viewer: sea, coastline, features, rivers, legend | `viewer/*` | **sonnet / medium** (viewer) | after 2, alongside 3, 4, 6 |
| 6 | Scripted leaders: river odds and route cost | `leaders/scripted.py`, `tests/test_scripted.py` | **opus / high** (they mirror the combat and movement rules) | after 2, alongside 3 to 5 |
| 7 | Code review of the whole step's diff | read only | **opus / high** (code review, fresh subagent) | after 3 to 6 |
| 8 | Integration, playtests, findings and the demo | docs, `runs/` | me | last |

Part 3 and part 6 both depend on the briefing's static data. Part 3 owns
`_static_dict`, and the `river_neighbors` field is pinned here so part 6 can
build against it at the same time. Part 4's tests use hand-built maps until
part 3 lands, then a real `geography=True` game. I commit after each part
once I have read its diff, the full suite passes, and a real game runs end to
end.

## 4. Checks and the end-of-phase demo

- **Regression:** every existing test passes unchanged, apart from the
  regenerated fixture catalog. Phase 1 to 3 runs, and flat maps from any
  seed, replay byte-identical.
- **Determinism:** a scripted game on a geography map, resumed halfway,
  matches one played straight through.
- **Generator:** 200 seeds at 30 regions and 50 seeds at 60 and at 100
  regions, all generated with no failure. I record attempts per map,
  impassable features, rivers, river borders on the front, and front width.
- **Rules:** a hand-built map tests each river case: a single crossing, a
  mixed two-origin assault, a clash on a river border, a route that goes
  round a river, and a retreat across one.
- **Defence against stalling:** the 9 scripted strategy pairs on seeds 42
  and 7, 60 turns, fog and memory on, geography on against `--flat`. I
  compare results, the turn each game ends, and captures per game. If draws
  rise sharply, I report it with numbers before the demo.
- **Briefing size:** the token estimate of a turn-1 briefing on a geography
  map against a flat one of the same size.
- **Demo:** a 15-turn `ollama:qwen3.5:9b` (thinking off) mirror game on a
  geography map with fog and memory, shown in the viewer. I report whether
  leaders used or avoided river crossings, how the front moved around the
  impassable features, rejected orders, and time per turn. Then I say plainly
  what works and what does not, and wait for your go-ahead.

## 5. Out of scope

Sea zones, ports, coastal regions with a game effect, islands and anything
that moves on water (the naval step). Bridges, fords and destroying them.
Rivers that cut through a region rather than along its border. Weather and
seasons. More than two nations. Changing the existing terrain types or their
numbers.
