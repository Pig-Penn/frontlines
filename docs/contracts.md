# Frontlines contracts (phases 1 to 6, the geography step, the naval step and phase 7)

This file defines the file formats, the rules of turn resolution, and the Python
interfaces that the parts of the project share. Code is built against this file.
If code and this file disagree, that is a bug in one of them: fix it and keep
them in step. The design intent lives in `Project Brainstormings.md`.

Phase 2 (hidden information) is section 7. It extends the formats and
interfaces of sections 3 to 6, where those sections point to it. **With the
`fog` setting off, everything behaves exactly as in phase 1**: the same turn
files byte for byte, the same briefing texts and the same orders schema.

Phase 3 (memory) is section 8: a document workspace per nation and the tool
loop. **With the `memory` setting off, everything behaves exactly as in
phase 2.**

The geography step is section 9: seas, rivers, peaks and lakes. It is not a
game setting; a map file carries its own geography. **A map without the
section 9 fields (every flat map, and every map from before the step) plays
exactly as before**: the same turn files byte for byte and the same briefing
texts.

Phase 4 (economy) stage A is section 10: manpower, buildings and rail. **With
the `economy` setting off, everything behaves exactly as before.** Stage B
(oil and steel) is section 11; a map without deposits plays stage A's rules.
Stage C (supply lines) is section 12.

Phase 5 (technology) stage A is section 13: research, the era calendar and
the new unit types. **With the `tech` setting off, everything behaves exactly
as in phase 4.** Stage B (aviation: recon range and bombing) is
section 14.

The naval step's stage A is section 15: sea zones, ports, fleets, landings and
supply by sea. **With the `navy` setting off, everything behaves exactly as in
phase 5.** Stage B (islands, port income, blockade, bombardment and naval
technology) is section 16.

Phase 6 (command) stage A is section 17: generals and command points. **With
the `command` setting off, everything behaves exactly as in the naval step.**

Phase 7 (endings) stage A is section 18: collapse and structured peace. **With
the `collapse` and `peace` settings off, everything behaves exactly as in
phase 6.**

Phase 7 stage B is section 19: leader-designed units. **With the `designs`
setting off, everything behaves exactly as in phase 7 stage A.**

## 1. Ground rules

- Python 3.11+ syntax. The engine, storage, map generator, fog, briefing and
  scripted leaders use **only the standard library**. Only `frontlines/leaders/claude.py`
  may import `anthropic`.
- The engine holds the true state and is deterministic. Randomness comes only
  from `model.rng_for(seed, turn, stream)`. Never use the global `random`
  module state, wall-clock time, dict/set iteration over unsorted ids, or hash
  ordering where it can change an outcome. Iterate ids in sorted order.
- All JSON is written with `storage.atomic_write_json`: the text is
  `json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"`,
  written with `encoding="utf-8"` and `newline="\n"` (LF on every platform).
  The viewer reads these files while a
  game is running, so writes go to a temp file in the same directory and are
  renamed into place.
- The same state plus the same orders must produce byte-identical turn files.
- Strength values are floats rounded to 1 decimal place after every change.

## 2. Identifiers

| Thing | Form | Example |
|---|---|---|
| Nation id | lowercase word, defined by the map | `ardenia` |
| Region id | `r` + two or more digits | `r07` |
| Unit id | `u` + integer, never reused within a run | `u43` |
| Unit type | key in the catalog | `infantry` |
| Terrain | key in the catalog | `plains`, `forest`, `hills`, `mountains`, `urban` |
| Date | `YYYY-MM` | `1918-03` |

## 3. Files in a run

```
runs/<run_id>/
  run.json              manifest, rewritten after every turn
  map.json              the map used (copied in)
  catalog.json          the catalog used (copied in)
  turns/turn_0000.json  initial state
  turns/turn_0001.json  state after turn 1, plus the record of turn 1
  ...
```

Turn file N holds the state **after** N resolved turns. Its `record` describes
the resolution that produced it (orders written while looking at state N-1).
Turn 0 has an empty record.

### 3.1 Map file

Static. Generated maps and hand-written maps use the same format. `center` and
`polygon` are optional so a person can write a map by hand; the viewer falls
back to a computed layout when they are missing.

```json
{
  "format": "frontlines.map",
  "version": 1,
  "name": "Seed 42",
  "seed": 42,
  "width": 1000,
  "height": 700,
  "nations": [
    {"id": "ardenia", "name": "Ardenia", "color": "#b5483a", "capital": "r01"},
    {"id": "valmark", "name": "Valmark", "color": "#3a6ea5", "capital": "r30"}
  ],
  "regions": [
    {
      "id": "r01",
      "name": "Halden",
      "terrain": "urban",
      "neighbors": ["r02", "r03"],
      "resources": {"production": 6},
      "capacity": 10,
      "owner": "ardenia",
      "city": true,
      "center": [112.0, 340.5],
      "polygon": [[60.0, 300.0], [150.0, 290.0], [170.0, 380.0], [70.0, 400.0]]
    }
  ],
  "starting_units": [
    {"nation": "ardenia", "type": "infantry", "region": "r01"}
  ]
}
```

- `seed` is `null` for hand-written maps. `starting_units` is optional; when
  absent, `setup.initial_state` deploys a default force.
- `owner` is the starting owner. Phase 1 maps have no unowned regions.
- `capacity` is the most units **one nation** may have in the region.
- A capital is always a city. Units can be built only in owned cities.
- A valid map has symmetric neighbor lists, is connected, has exactly two
  nations, and each capital is owned by its nation. A nation's `color` is
  `#rgb` or `#rrggbb` hex. `GameMap.validate()` raises `ValueError` with a
  clear message otherwise.
- Section 9.1 adds the optional `sea`, `rivers` and `features` fields.

### 3.2 Catalog file

Every unit is a data record. Combat tuning constants live here too, under
`rules`, so balance changes are data edits.

```json
{
  "format": "frontlines.catalog",
  "version": 1,
  "units": {
    "infantry": {
      "name": "Infantry", "cost": 10, "build_turns": 1,
      "attack": 3, "defense": 5, "speed": 1, "max_strength": 10,
      "sight": 1, "terrain_attack": {}
    }
  },
  "terrain": {
    "plains": {"defense_mult": 1.0, "rough": false}
  },
  "rules": {
    "battle_rounds": 4,
    "break_threshold": 0.5,
    "damage_scale": 0.35,
    "random_spread": 0.15,
    "flank_bonus": 0.15,
    "recovery_per_turn": 1.0,
    "own_region_path_cost": 1,
    "enemy_region_path_cost": 3,
    "recon_cost": 8,
    "recon_per_turn": 1,
    "recon_radius": 1,
    "memory_turns": 6
  }
}
```

Starting values for the four phase 1 units (tune from playtests, not by guess):

| Type | Cost | Build turns | Attack | Defense | Speed | Max strength | Attack multiplier by terrain |
|---|---|---|---|---|---|---|---|
| infantry | 10 | 1 | 3 | 5 | 1 | 10 | none |
| cavalry | 12 | 1 | 4 | 2 | 2 | 8 | forest 0.8, urban 0.7, mountains 0.6 |
| artillery | 18 | 2 | 7 | 1 | 1 | 6 | none |
| tank | 30 | 3 | 8 | 5 | 2 | 12 | forest 0.7, hills 0.7, urban 0.6, mountains 0.4 |

`sight` (phase 2, section 7.1) is 1 for every type except cavalry, which has
2. The last four `rules` are phase 2's recon and memory rules (section 7.3,
7.5). Phase 3 adds `doc_max_count` (8) and `doc_max_chars` (2000), the
document limits of section 8.1. The geography step adds `river_attack_mult`
(0.7) and `river_path_cost` (1), section 9.3. A catalog without `sight` or
those rules (phase 1 runs) reads with these values as defaults.

Terrain: plains 1.0, forest 1.25 (rough), hills 1.4 (rough), urban 1.5,
mountains 1.75 (rough). `defense_mult` multiplies the defender's power.
`rough` terrain ends a unit's movement for the turn when it enters.

### 3.3 Run manifest

```json
{
  "format": "frontlines.run",
  "version": 1,
  "run_id": "seed42-aggressor-vs-balanced",
  "created": "2026-12-04T18:30:00Z",
  "settings": {
    "seed": 42,
    "max_turns": 60,
    "start_date": "1918-01",
    "months_per_turn": 1,
    "unit_cap": 40,
    "starting_points": 20,
    "deadline_s": 120.0,
    "fog": true
  },
  "nations": [
    {"id": "ardenia", "name": "Ardenia", "color": "#b5483a",
     "leader": {"kind": "scripted", "strategy": "aggressor"}},
    {"id": "valmark", "name": "Valmark", "color": "#3a6ea5",
     "leader": {"kind": "claude", "model": "claude-haiku-5-5"}}
  ],
  "status": "running",
  "latest_turn": 7,
  "outcome": null,
  "abort_reason": null,
  "max_cost_usd": null,
  "totals": {
    "cost_usd": 0.0421,
    "by_nation": {
      "ardenia": {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0,
                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
      "valmark": {"cost_usd": 0.0421, "input_tokens": 21400, "output_tokens": 9800,
                  "cache_read_input_tokens": 17100, "cache_creation_input_tokens": 2850}
    }
  }
}
```

`status` is `running`, `finished` or `aborted`. `abort_reason` is a sentence
when the run was stopped early and `null` otherwise. `max_cost_usd` is the
cost cap in force, or `null`. In the totals, `input_tokens` is uncached input
only; the two cache counts are separate. A `claude` leader object may also
carry `effort` and `max_tokens`. The manifest is the only file that may differ
between two identical runs (`created`).

### 3.4 Turn file

```json
{
  "format": "frontlines.turn",
  "version": 1,
  "turn": 7,
  "date": "1918-08",
  "state": {
    "turn": 7,
    "date": "1918-08",
    "status": "running",
    "outcome": null,
    "nations": {
      "ardenia": {"production_points": 23, "income": 31}
    },
    "regions": {
      "r01": {"owner": "ardenia"}
    },
    "units": [
      {"id": "u1", "nation": "ardenia", "type": "infantry", "region": "r05",
       "strength": 8.0, "order": {"type": "move", "target": "r09"}}
    ],
    "build_queue": [
      {"nation": "ardenia", "unit_type": "tank", "region": "r01", "turns_left": 2}
    ],
    "next_unit_seq": 44
  },
  "record": {
    "events": [],
    "orders": {"ardenia": null, "valmark": null},
    "rejections": {"ardenia": [], "valmark": []},
    "leaders": {
      "ardenia": {
        "kind": "claude", "model": "claude-haiku-5-5",
        "commentary": "Massing armor at Halden for a push north.",
        "missed_deadline": false, "miss_reason": null,
        "latency_s": 6.4,
        "usage": {"input_tokens": 9120, "output_tokens": 640,
                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
        "cost_usd": 0.0012
      }
    }
  },
  "beliefs": {}
}
```

- `state.units` is sorted by numeric unit id. A unit's `order` is
  `{"type": "hold"}` or `{"type": "move", "target": "<region id>"}`.
- `state.nations[x].income` is what the nation earned in this turn's income
  step.
- `state.outcome`, when set:
  `{"type": "capital_capture" | "mutual_capture" | "era_end", "winner": "<nation id>" | null, "turn": 7, "strength": {"ardenia": {"units": 12, "total_strength": 96.5, "regions": 17, "production_points": 40}, ...}}`.
  `era_end` and `mutual_capture` are draws: `winner` is `null`.
- `record.orders[x]` is the raw orders object the leader submitted, or `null`
  if it submitted none.
- `record.rejections[x]` is a list of `{"order": {...}, "reason": "text"}`.
- A leader record may carry `late_cost_usd`: the cost of an earlier call that
  finished after its deadline, already added into this record's `usage` and
  `cost_usd`. The field is absent otherwise.
- `beliefs` is what each nation sees and remembers in this state (section
  7.5). It is `{}` when fog is off.
- With fog on, `record` also has `messages` (section 7.4). With fog off the
  key is absent.
- With memory on (phase 3), the turn file also has `workspaces` (section
  8.2), and each leader record has `steps` and `tool_calls` (section 8.7).
  With memory off those keys are absent.
- Scripted leaders report `latency_s: 0.0`, zero usage and zero cost, so that
  scripted games are byte-identical across runs.

### 3.5 Events

`record.events` is an ordered list. Every event has a `type`. The viewer must
ignore event types it does not know.

| Type | Fields |
|---|---|
| `order_set` | `nation`, `units` (ids), `order` |
| `build_started` | `nation`, `unit_type`, `region`, `cost` |
| `move` | `unit`, `nation`, `from`, `to`, `tick` |
| `move_blocked` | `unit`, `nation`, `from`, `to`, `tick`, `reason` (`capacity`) |
| `battle` | see below |
| `retreat` | `unit`, `nation`, `from`, `to`, `tick` |
| `unit_destroyed` | `unit`, `nation`, `unit_type`, `region`, `cause` (`combat`, `no_retreat`) |
| `capture` | `region`, `from_owner`, `to_owner`, `tick` |
| `unit_built` | `unit`, `nation`, `unit_type`, `region` |
| `build_delayed` | `nation`, `unit_type`, `region`, `reason` (`capacity`) |
| `build_lost` | `nation`, `unit_type`, `region` |
| `income` | `nation`, `amount` |
| `game_over` | `outcome` |
| `recon` | `nation`, `region`, `cost` (phase 2, section 7.3) |

A `battle` event:

```json
{
  "type": "battle", "tick": 1, "kind": "assault",
  "region": "r09",
  "attacker": "ardenia", "defender": "valmark",
  "attacker_units": ["u1", "u4"], "defender_units": ["u31"],
  "origins": ["r05", "r06"],
  "rounds": 3,
  "result": "attacker_won",
  "losses": {
    "ardenia": {"strength_lost": 4.5, "destroyed": []},
    "valmark": {"strength_lost": 7.0, "destroyed": ["u31"]}
  }
}
```

`kind` is `assault` or `clash`. For an assault, `result` is `attacker_won` or
`defender_held`. For a clash, `result` is `attacker_won`, `defender_won` or
`draw`. For a clash, `attacker` is the nation whose id sorts first, `region` is the
region that nation was heading for, `origins` is the two regions on either
side of the border, and an extra field `winner` holds the winning nation id
or `null`.
An assault in which at least one attacker crossed a river also has
`"river": true` (section 9.4); the key is absent otherwise.

Event conventions (the fixture in `tests/fixtures/sample_run/` shows each):

- `order_set`: one event per nation per distinct new order, with `units`
  sorted by id and `order` in the standing-order shape (`{"type": "hold"}` or
  `{"type": "move", "target": "r09"}`). Events are ordered by nation, then by
  their first unit id.
- `build_started`: one event per unit, so a build with `count` 2 gives two.
- `recon` (phase 2): one event per mission, in the order given. Step 1 runs
  nation by nation, so a nation's `recon` events come right after its own
  `build_started` events and before the next nation's `order_set` events.
- Within a tick the order is: clash battles; friendly `move` and
  `move_blocked`; assault battles in region-id order, each followed by its
  `unit_destroyed` events; the winners' `move` events, each region's followed
  by its `capture`; then `retreat` and `no_retreat` destructions by unit id.
- `unit_destroyed.region` is where the unit physically was, not the region it
  was attacking.
- A scripted leader's record has `model: null`. Turn 0 has `leaders: {}`.
- A rejection's `order` holds the rejected item narrowed to what was wrong:
  for a bad unit id, the order with `unit_ids` cut down to that one id.

## 4. Orders

What a leader submits each turn:

```json
{
  "unit_orders": [
    {"unit_ids": ["u1", "u4"], "action": "move", "target": "r09"},
    {"unit_ids": ["u7"], "action": "hold", "target": null}
  ],
  "builds": [
    {"unit_type": "infantry", "region": "r01", "count": 2}
  ],
  "commentary": "One or two sentences for the viewer's war diary."
}
```

- **Unit orders are standing.** They are stored on the unit and stay until
  replaced or completed. A unit that reaches its target switches to `hold`.
  A unit not mentioned keeps its current order.
- **Builds are one-shot.** Cost is paid in full when the order is accepted.
  The unit appears in that city `build_turns` turns later.
- **Missed deadline:** the nation's orders are `None`. Units carry on with
  their standing orders and nothing new is built.
- `commentary` is free text, cut to 500 characters.
- With fog on, the orders object also has `recon` and `message` (sections
  7.3 and 7.4).

Validation (`orders.validate_orders`) checks each item on its own and never
raises on bad leader input. A bad item is dropped with a reason; the rest are
kept. Reasons are fed back to the leader in its next briefing.

| Item | Rejected when |
|---|---|
| unit order | unit id unknown or not this nation's; action not `move`/`hold`; `move` with a missing or unknown target |
| build | unknown unit type; region not an owned city; `count` < 1; not enough production points (builds are checked in order, each one reducing the points left); alive units + queued builds would exceed `unit_cap` |
| recon item | see section 7.3 |
| message | see section 7.4 |
| whole object | not a JSON object, or a section has the wrong type (that section is dropped) |

A `unit_ids` list with some bad ids yields one rejection per bad id and keeps
the good ones. A build with `count` 3 that can afford only 2 accepts 2 and
rejects 1.

## 5. Turn resolution

`engine.resolve.resolve_turn` runs these steps in order. It does not modify its
input state; it returns a new one.

1. **Apply orders.** For each nation in sorted order: set standing orders
   (`order_set` events), pay for builds and add them to the queue
   (`build_started`), then pay for recon missions (`recon` events, section
   7.3).
2. **Movement and combat** (`engine.movement.run_movement_phase`), in ticks.
   The number of ticks is the highest `speed` among living units. In each tick:
   1. *Intents.* Every unit with a `move` order, movement left this turn, and
      not stopped, picks its next region from `find_path`. Movement left starts
      at the unit's `speed`.
   2. *Clashes.* If units of both nations cross the same border in opposite
      directions, they fight a clash: both sides use `attack` and terrain has
      no effect on either side. The loser's units stay where they are
      and stop for the turn. The winner's units continue into step 4 as
      attackers. If neither side breaks, both stay and stop.
   3. *Friendly moves.* Units entering a region their nation owns move in up
      to capacity. A slot is free if it was free at the start of the tick, or
      if the unit that held it has already been accepted into a friendly move
      this tick. Units leaving to attack (assault or clash) never free their
      slot within the tick, so a unit that fails an attack always has its
      place. Friendly moves are resolved in passes: each pass takes the
      still-waiting movers in unit-id order and accepts those with a free
      slot, and passes repeat until one accepts nothing. So a column can move
      up through full regions when its head moves into free space, but two
      full regions cannot swap units in one tick. Units still waiting are
      blocked: they emit `move_blocked`, keep their order and stop for the
      turn.
   4. *Assaults.* For each enemy-owned region entered this tick, all units
      entering it (from any number of origin regions) form one attacking
      force, limited to the region's capacity in unit-id order (the rest are
      blocked). Defenders are all of the owner's units in the region after
      steps 2 and 3 that are not themselves in an attacking force this tick.
      That includes units that arrived in step 3 and units that lost or drew
      a clash. All assaults in a tick are computed from that same picture,
      then applied together:
      - No defenders: the attackers move in and capture the region.
      - Attacker wins: surviving defenders retreat; attackers move in and
        capture.
      - Defender holds: attackers fall back to their origin regions and stop
        for the turn, keeping their order. If an origin was captured in the
        same tick, those units retreat instead.
   5. *Retreats.* A retreating unit moves to the adjacent region its nation
      owns (after this tick's captures) with free capacity, choosing the one
      nearest its own capital by path length, ties by region id. Retreating
      units are placed one at a time in unit-id order, each taking a slot, so
      later units may have to choose another region. With nowhere to go a
      unit is destroyed (`no_retreat`). A unit that retreats has its order
      set to `hold` and stops for the turn.
   6. *After moving.* A unit that enters `rough` terrain, fights, or is
      blocked stops for the turn. A unit that reaches its target switches to
      `hold`.
   At the end of every tick, no region holds units of both nations, and a
   region's owner is the nation whose units last captured it.

   Details:
   - A retreat or a fall-back does not count against a unit's `speed`.
   - Every unit crossing a border in a clash fights it. The capacity limit on
     the follow-on assault is applied afterwards, so a clash winner can still
     be blocked from the assault.
   - Units cut from an assault by capacity emit `move_blocked` alongside the
     friendly moves of that tick, merged by unit id.
   - "Free capacity" for a retreat counts the units actually in the region
     at that moment. "Nearest its own capital" is the fewest region steps
     across the whole map, ignoring ownership.
   - A move order whose target is the unit's own region becomes `hold` with
     no event. A move order with no route leaves the unit in place.
   - Clashes are resolved in order of the event's `region`, then `origins`
     (sorted). A unit destroyed in a battle still counts as having fought.
3. **Recovery.** Each unit that did not fight this turn and is in a region its
   nation owns regains `recovery_per_turn` strength, up to its maximum.
4. **Production.** Each queue item counts down, including items queued in
   step 1 of this same turn. At zero the unit appears in its city with full
   strength and a `hold` order (`unit_built`). If the city is at capacity the
   item waits at `turns_left` 0 (`build_delayed`) and is tried again each
   turn. Any item whose city is no longer owned by its nation is lost at this
   step, whatever its countdown (`build_lost`, no refund). Example: infantry (`build_turns` 1)
   ordered for turn 3 is on the map in state 3 and can be given orders for
   turn 4. A tank (`build_turns` 3) ordered for turn 3 is on the map in
   state 5.
5. **Income.** Each nation gains the sum of `resources.production` of the
   regions it owns (`income`).
6. **Victory.** If one nation holds the other's capital, it wins
   (`capital_capture`). If each holds the other's, `mutual_capture`. Otherwise
   if the new turn number equals `max_turns`, `era_end`. On any of these,
   `status` becomes `finished` and a `game_over` event is added.
7. **Advance.** `turn` goes up by one and `date` moves on by
   `months_per_turn`. This happens on the final turn too: the turn that ends
   the game still runs every step, and `outcome.turn` is the new turn number.

### 5.1 Pathing

`find_path` returns the cheapest route from a unit's region to its target, as
a list of region ids excluding the start. Entering a region the unit's nation
owns costs `own_region_path_cost`; entering an enemy region costs
`enemy_region_path_cost`. Ties are broken by the lexicographically smallest
list of region ids. Ownership is read at the moment of the call, so a route
can change between ticks. Any enemy region on the route is attacked. A leader
that wants exact control orders one adjacent region at a time: a goal next to
the start is always reached in one step, whatever the costs. Without rivers,
and with path costs above 0, that step is always the cheapest route anyway. Crossing a river adds
`river_path_cost` (section 9.4).

### 5.2 Battle math

For one battle, with `frac(u) = u.strength / max_strength`:

- Assault, attacker power: sum over attackers of
  `attack * frac * terrain_attack(region terrain, default 1.0)`, then times
  `1 + flank_bonus * (number of origin regions - 1)`.
- A unit attacking across a river has its attack also multiplied by
  `river_attack_mult` (section 9.4).
- Assault, defender power: sum over defenders of `defense * frac`, then times
  the region's `defense_mult`.
- Clash: each side's power is the sum over its units of `attack * frac`, with
  no terrain multiplier and no flank bonus.
- Each round, each side deals `power * damage_scale * rng.uniform(1 - random_spread, 1 + random_spread)`
  damage, computed for both sides from strengths at the start of the round.
  The attacker's random factor is drawn first.
- Damage is applied in whole tenths so none is lost to rounding. The damage
  to a side is rounded to 1 decimal and capped at the side's total strength,
  then counted as a number of tenths. Each living unit takes an equal whole
  share of tenths; the tenths left over go one each to the units in unit-id
  order. Damage beyond a unit's strength spills over to the following living
  units in unit-id order, wrapping round, until it is used up. A unit at 0
  strength is destroyed.
- A side with no living units breaks before round 1 and no random numbers
  are drawn.
- A side breaks when its total strength is at or below `break_threshold`
  times its total at the start of the battle, or when it has no units left.
- The battle ends when a side breaks or after `battle_rounds` rounds. The
  attacker wins only if the defender breaks and the attacker does not. In a
  clash, a side wins only if the other breaks and it does not.

## 6. Python interfaces

Paths are relative to `frontlines/`. Signatures here are pinned: parts built in
parallel call each other through them. Dataclasses may gain helper methods but
not lose or rename these fields.

### 6.1 `model.py`

```python
@dataclass
class Region:
    id: str; name: str; terrain: str; neighbors: list[str]
    resources: dict[str, int]; capacity: int; owner: str; city: bool
    center: tuple[float, float] | None; polygon: list[tuple[float, float]] | None

@dataclass
class NationDef:
    id: str; name: str; color: str; capital: str

@dataclass
class GameMap:
    name: str; seed: int | None; width: float; height: float
    nations: list[NationDef]          # exactly two
    regions: dict[str, Region]        # keyed by id
    starting_units: list[dict] | None
    def validate(self) -> None: ...
    def nation(self, nation_id: str) -> NationDef: ...
    def enemy_of(self, nation_id: str) -> str: ...
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "GameMap": ...

@dataclass
class UnitType:
    id: str; name: str; cost: int; build_turns: int; attack: float
    defense: float; speed: int; max_strength: float
    terrain_attack: dict[str, float]
    sight: int = 1            # phase 2

@dataclass
class TerrainType:
    id: str; defense_mult: float; rough: bool

@dataclass
class Catalog:
    units: dict[str, UnitType]; terrain: dict[str, TerrainType]
    rules: dict[str, float]
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "Catalog": ...

@dataclass
class Settings:
    seed: int; max_turns: int = 60; start_date: str = "1918-01"
    months_per_turn: int = 1; unit_cap: int = 40
    starting_points: int = 20; deadline_s: float = 120.0
    fog: bool = False         # phase 2; a dict without the key reads as False
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "Settings": ...

@dataclass
class UnitOrder:
    type: str                 # "hold" | "move"
    target: str | None = None

@dataclass
class Unit:
    id: str; nation: str; type: str; region: str; strength: float
    order: UnitOrder

@dataclass
class BuildItem:
    nation: str; unit_type: str; region: str; turns_left: int

@dataclass
class NationState:
    production_points: int; income: int = 0

@dataclass
class GameState:
    turn: int; date: str; status: str; outcome: dict | None
    nations: dict[str, NationState]
    owners: dict[str, str]            # region id -> nation id ("regions" in JSON)
    units: dict[str, Unit]            # keyed by id (a sorted list in JSON)
    build_queue: list[BuildItem]
    next_unit_seq: int
    def copy(self) -> "GameState": ...            # deep copy
    def units_in(self, region_id: str, nation_id: str | None = None) -> list[Unit]: ...  # sorted by id
    def units_of(self, nation_id: str) -> list[Unit]: ...                                 # sorted by id
    def new_unit(self, nation_id: str, unit_type: str, region_id: str, catalog: Catalog) -> Unit: ...
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "GameState": ...

def unit_sort_key(unit_id: str) -> int: ...       # "u43" -> 43
def rng_for(seed: int, turn: int, stream: str) -> random.Random: ...
def add_months(date: str, months: int) -> str: ...
def load_default_catalog() -> Catalog: ...        # reads frontlines/data/catalog.json
```

`rng_for` seeds `random.Random` with the string `f"{seed}:{turn}:{stream}"`.
"Sorted by id" for units always means numeric order (`u9` before `u10`).

### 6.2 `setup.py`

```python
def initial_state(game_map: GameMap, catalog: Catalog, settings: Settings) -> GameState: ...
```

Uses `game_map.starting_units` if present (an empty list means no units).
Otherwise deploys the same default force for each nation, deterministically:
14 units a side on a 30-region map, in proportion on other sizes, never above
region capacity or `unit_cap`. One unit in six is infantry garrisoning the
capital. The rest are dealt along the border regions in region-id order and
cycle through infantry, infantry, artillery, infantry, cavalry, infantry,
tank.

Behaviour other code relies on: `unit_sort_key` raises `ValueError` on a
malformed id (so `validate_orders` must check ids before sorting them);
`GameMap.nation` and `enemy_of` raise `KeyError` on an unknown nation;
`GameState.new_unit` checks neither capacity nor ownership; `RunDir.create`
raises `FileExistsError` if the run exists.

### 6.3 `storage.py`

```python
def atomic_write_json(path: Path, data: dict, compact: bool = False) -> None: ...
    # compact: no indent and no spaces, for battle files (docs/battle-contracts.md 9)
def read_json(path: Path) -> dict: ...
def turn_file_name(turn: int) -> str: ...          # "turn_0007.json"
def make_turn_file(state: GameState, record: dict | None,
                   beliefs: dict | None = None,
                   workspaces: dict | None = None) -> dict: ...
    # beliefs None writes {}; workspaces None writes no key (section 8.2)
def empty_record(nation_ids: list[str]) -> dict: ...

class RunDir:
    def __init__(self, path: Path): ...
    @classmethod
    def create(cls, root: Path, run_id: str, game_map: GameMap,
               catalog: Catalog, manifest: dict) -> "RunDir": ...
    def write_manifest(self, manifest: dict) -> None: ...
    def read_manifest(self) -> dict: ...
    def write_turn(self, state: GameState, record: dict | None,
                   beliefs: dict | None = None,
                   workspaces: dict | None = None) -> None: ...
    def read_turn(self, turn: int) -> dict: ...
    def load_map(self) -> GameMap: ...
    def load_catalog(self) -> Catalog: ...
```

### 6.4 `orders.py`

```python
@dataclass
class ValidOrders:
    unit_orders: dict[str, UnitOrder]     # unit id -> new standing order
    builds: list[tuple[str, str]]         # (unit_type, region), one per unit, in order
    commentary: str
    recon: list[str]                      # phase 2: recon target region ids, in order
    message: str | None                   # phase 2: text for the enemy leader, or None

def validate_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                    settings: Settings, nation_id: str,
                    raw: object) -> tuple[ValidOrders, list[dict]]: ...

ORDERS_JSON_SCHEMA: dict      # JSON Schema for the orders object in section 4
ORDERS_JSON_SCHEMA_FOG: dict  # the same plus "recon" and "message" (section 7.6)
def orders_schema(fog: bool) -> dict: ...   # one of the two
```

`raw` of `None` returns empty `ValidOrders` and no rejections. The runner
turns a missed deadline into `None` before the engine sees it.

`ORDERS_JSON_SCHEMA` is kept plain so model providers' structured-output
modes accept it: every property required, `additionalProperties: false` on
every object, nullable fields as `["string", "null"]`, and no length, count
or range keywords. Limits are enforced by `validate_orders`, not the schema.

### 6.5 `engine/movement.py` and `engine/combat.py`

```python
# movement.py
def find_path(game_map: GameMap, owners: dict[str, str], catalog: Catalog,
              nation_id: str, start: str, goal: str) -> list[str] | None: ...

def run_movement_phase(state: GameState, game_map: GameMap, catalog: Catalog,
                       rng: random.Random, *,
                       out_of_supply: frozenset[str] = frozenset()
                       ) -> tuple[list[dict], set[str]]: ...
    # Mutates state. Returns (events, ids of units that fought this turn).
    # out_of_supply: section 12.5.

# combat.py
@dataclass
class BattleResult:
    kind: str                       # "assault" | "clash"
    rounds: int
    attacker_won: bool
    defender_won: bool              # clash only; always False for an assault
    strength_lost: dict[str, float]  # nation id -> strength lost
    destroyed: dict[str, list[str]]  # nation id -> destroyed unit ids

def resolve_battle(attackers: list[Unit], defenders: list[Unit], region: Region,
                   catalog: Catalog, rng: random.Random, kind: str,
                   origin_count: int,
                   river_crossers: frozenset[str] = frozenset(),
                   fort_mult: float = 1.0,
                   out_of_supply: frozenset[str] = frozenset()) -> BattleResult: ...
    # Mutates unit strengths. Does not move units or remove them from state.
    # river_crossers: section 9.4; fort_mult: 10.6; out_of_supply: 12.5.
```

For a clash, `attackers` is the side whose nation id sorts first, `region` is
the region that side is heading into (used only for the event), and
`origin_count` is 1.

### 6.6 `engine/resolve.py`

```python
@dataclass
class TurnResult:
    state: GameState
    events: list[dict]

def resolve_turn(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings,
                 orders: dict[str, ValidOrders | None]) -> TurnResult: ...
```

The movement phase uses `rng_for(settings.seed, state.turn + 1, "movement")`.

### 6.7 `briefing.py`

```python
@dataclass
class Briefing:
    nation_id: str
    turn: int                 # the turn about to be played (state.turn + 1)
    static: dict              # map, catalog, rules: the same every turn
    situation: dict           # this turn's view of the world
    def static_text(self) -> str: ...      # rules + map + catalog, stable across turns
    def situation_text(self) -> str: ...   # this turn's situation

def build_briefing(state: GameState, game_map: GameMap, catalog: Catalog,
                   settings: Settings, nation_id: str,
                   last_record: dict | None,
                   beliefs: dict | None = None) -> Briefing: ...
```

Phase 2: `beliefs` is the whole `beliefs` dict of the same turn file as
`state` (section 7.5). Phase 3 adds `workspaces` and `history` and the
`Briefing` fields `documents` and `history` (section 8.4). How the briefing changes under fog is section 7.7.

Every leader, scripted or AI, sees the world **only** through its `Briefing`.
This function is the one place where a leader's view is filtered;
`fog.py` decides what each nation sees and remembers (section 7). In phase 1 the view shows every unit of both nations, but not the
enemy's standing orders (`briefing.SHOW_ENEMY_ORDERS` is `False`). `last_record` is the previous turn
file's `record`; the briefing includes that nation's rejections and last
turn's events. `static_text()` must be byte-identical every turn of a run so
it can be cached by the model provider.

### 6.8 `leaders/base.py`

```python
@dataclass
class LeaderResult:
    orders: dict | None            # raw orders object (section 4), or None
    missed_deadline: bool = False
    miss_reason: str | None = None  # "timeout" | "refusal" | "truncated" | "invalid_output" | "no_orders" | "error: ..."
    latency_s: float = 0.0
    usage: dict = field(default_factory=lambda: {
        "input_tokens": 0, "output_tokens": 0,
        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})
    cost_usd: float = 0.0
    documents: dict | None = None      # phase 3: new name -> text, or None (section 8.7)
    tool_log: list[dict] | None = None # phase 3: the turn's tool calls
    steps: int = 0                     # phase 3: model calls made this turn

class Leader(Protocol):
    kind: str                      # "scripted" | "claude" | ...
    model: str | None
    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult: ...

def make_leader(spec: dict, nation_id: str, seed: int) -> Leader: ...
    # spec is the manifest's "leader" object, e.g.
    # {"kind": "scripted", "strategy": "aggressor"} or
    # {"kind": "claude", "model": "claude-haiku-5-5"}
```

`make_leader` builds `leaders.scripted.ScriptedLeader(strategy, nation_id, seed)`,
`leaders.claude.ClaudeLeader(model, nation_id)` or
`leaders.local.OllamaLeader(model, nation_id)` (§6.9.2). It imports
`leaders.claude` only inside the `claude` branch, so scripted games never
import `anthropic`. Scripted strategies in phase 1: `aggressor`, `balanced`,
`turtle`.

A leader never raises for model-side problems; it returns
`missed_deadline=True` with a reason. The runner also enforces the deadline
from outside: a leader that has not returned by `deadline_s` is treated as
missed with reason `timeout`, and whatever it returns later is discarded.

### 6.9 `runner.py` and `cli.py`

```python
def create_run(runs_root: Path, run_id: str, game_map: GameMap, catalog: Catalog,
               settings: Settings, leader_specs: dict[str, dict]) -> RunDir: ...
    # Writes the manifest, the map, the catalog and turn 0.

def run_game(run_dir: RunDir, leaders: dict[str, Leader],
             on_turn: Callable[[dict], None] | None = None,
             max_cost_usd: float | None = None) -> dict: ...
    # Plays from the latest turn in run_dir to the end. Returns the final manifest.
```

Runner behaviour:

- Both leaders are asked at the same time, each in its own thread. A leader
  that has not returned by `deadline_s` is a miss with reason `timeout`
  (latency recorded as `deadline_s`); a leader that raises is a miss with
  reason `error: <type>: <message>`. A late result never becomes orders, but
  what it cost is counted: its usage and cost are added to that nation's
  record in the next turn file, which also gets a `late_cost_usd` field with
  the amount carried in. If no further turn is written, late spend goes into
  the manifest totals only.
- Calls to one leader never overlap: if its previous call is still running,
  the next turn waits for it inside its own deadline.
- `record.orders[x]` is the raw object the leader sent, made JSON-safe
  (non-finite numbers become the strings `"nan"`, `"inf"`, `"-inf"`; keys
  become strings). It is `null` for any miss.
- `commentary` in `record.leaders[x]` comes from the validated orders.
- The turn file is written before the manifest.
- A run stops early, with manifest `status` `aborted` and an `abort_reason`,
  when: the total cost so far (late spend included) exceeds `max_cost_usd`,
  checked between turns; one leader misses three turns in a row with a reason
  starting `error:`; or anything raises, Ctrl+C included. The cap is stored
  in the manifest, and the command line's `resume` keeps it unless
  `--max-cost` is given.
- Calling `run_game` on a part-played or aborted run resumes it.
- The era ends when the new turn number is at or past `max_turns`.

Command line (`python -m frontlines ...`):

- `run --seed 42 --a scripted:aggressor --b scripted:balanced [--turns 60] [--regions 30] [--map file] [--run-id name] [--runs-dir runs] [--deadline 120] [--unit-cap 40] [--max-cost 1.00] [--no-fog] [--quiet]`
  plays with fog of war unless `--no-fog` is given.
- `resume RUN_ID [--runs-dir runs] [--max-cost 1.00] [--quiet]`
- `mapgen --seed 42 --regions 30 --out map.json`
- `view [--port 8765] [--runs-dir runs]` serves the viewer and the runs on `127.0.0.1`

Leader specs: `scripted:<strategy>`, `claude:<model id>` or
`claude:<model id>@<effort>` (`low` to `max`, default `medium`), and
`ollama:<model>` or `ollama:<model>@<think>` (`off`, `on`, `low`, `medium`,
`high`, `max`; default `off`). The kind is split off at the first colon,
because Ollama model names contain colons (`ollama:qwen3.5:9b`). `--a` is the
first nation in the map, `--b` the second. When `--deadline` is not given and
a leader is `ollama`, the deadline defaults to 300 seconds.

### 6.9.1 Claude leader

`leaders.claude.ClaudeLeader(model, nation_id, *, effort="medium", max_tokens=16000, max_steps=6, client=None)`
makes one non-streaming `messages.create` call per turn: the system prompt is
`briefing.static_text()` marked for prompt caching, the user message is
`briefing.situation_text()`, and the reply is constrained to
`orders_schema(briefing.static["fog"])` with structured outputs. Effort is always sent. SDK
retries are off and the HTTP timeout fits inside the deadline. Server-side
model fallbacks are not used: a refusal is a missed turn. Cost is computed
from `frontlines/data/prices.json`. Building a leader for a model with no
entry in that file raises `ValueError`, so a game can never run unpriced.
With no credentials on the machine, building the leader raises
`MissingCredentialsError` (a `ValueError`) with a one-line message. A call
that times out inside the SDK reports no usage, so its cost cannot be counted.

### 6.9.2 Ollama leader (local models)

`leaders.local.OllamaLeader(model, nation_id, *, host="http://127.0.0.1:11434", think=False, num_ctx=None, temperature=0.7, max_output_tokens=None, keep_alive="10m", max_steps=5)`
has `kind` `"ollama"`. A manifest leader object
`{"kind": "ollama", "model": "qwen3.5:9b"}` may also carry `think`,
`num_ctx`, `temperature`, `host` and `max_output_tokens`. Standard library
only.

- **Request:** one non-streaming `POST /api/chat` per turn: a `system`
  message holding `briefing.static_text()`, a `user` message holding
  `briefing.situation_text()`, `format` set to
  `orders_schema(briefing.static["fog"])`, `think`,
  `keep_alive`, and `options` with `num_ctx`, `num_predict`
  (`max_output_tokens`) and `temperature`.
- **Reply allowance:** `max_output_tokens` defaults to 1536 with thinking off
  and 4096 with it on (1536 since phase 2, so a fogged briefing fits 8192).
  In the memory tool loop (section 8.9) the reply allowance of a step
  (`num_predict`, and the allowance in the once-per-turn context estimate)
  is `max_output_tokens` when given; otherwise 1024
  (`DEFAULT_LOOP_OUTPUT_TOKENS`) with thinking off and 4096 with it on. The
  single call (memory off) keeps 1536 (4096 with thinking on).
- **Context size:** when `num_ctx` is not given, the leader takes the smallest
  of 8192, 16384 and 32768 that holds an estimate of the prompt (characters
  / 2.75, plus 64) plus the reply allowance. The size only grows during a
  game and is shared by leaders using the same model and server, so the
  model is not reloaded between nations. A prompt that did not fit gives the
  miss `error: prompt did not fit the model's context` and moves later calls
  to the next size.
- **Misses:** `done_reason` `length` is `truncated`; content that is not a
  JSON object is `invalid_output`; an unreachable server, an HTTP error or a
  missing model is `error: ...`. The connection is closed at the deadline,
  which stops Ollama generating.
- **Usage:** `input_tokens` is `prompt_eval_count`, `output_tokens` is
  `eval_count`, cache counts are 0 and cost is 0.0.
- **Building the leader** makes one `GET /api/tags` and raises `ValueError`
  if Ollama is not running or the model is not installed.

### 6.9.3 Claude without an API key (`claude-code`)

`leaders.claude_code.ClaudeCodeLeader(model, nation_id, *, effort="medium", program=None, run=run_program)`
has `kind` `"claude-code"`; its spec is `claude-code:<model>[@<effort>]`. It asks Claude
through the installed Claude Code program, unmodified and signed in by its own user
with a Claude plan. The game never reads, stores or passes on the sign-in.

- **Request:** one `claude -p` run per answer, in an empty temporary folder: the
  rules as a system prompt file, the situation on standard input, the schema with
  `--json-schema` (or at the end of the rules when it is over 20,000 characters or
  the program is a `.cmd`), and no tools, settings, MCP servers, skills or saved session.
- **No bill:** variables starting with `ANTHROPIC_` or `CLAUDE_CODE_USE_` are taken out
  of its environment. Building the leader raises `ValueError` unless
  `claude auth status` reports a claude.ai sign-in. Once an answer reports an API key
  or paid extra usage, nothing more is asked. Cost is 0.0; tokens are
  reported, and count against the plan's limits.
- **Misses:** as for the other leaders, and `error: Claude plan limit reached`. The
  program and what it started are stopped at the deadline.
- **War game:** one answer a turn and no tool loop, so `run` refuses it as a
  leader without `--no-memory`. `--command-cost claude` does not count it.
- **Battles:** it gets the build and orders schemas a local model gets, and
  `--max-cost` does not apply to it.

### 6.10 Viewer server (`server.py`)

Standard-library HTTP server bound to `127.0.0.1`.

| Path | Serves |
|---|---|
| `/` and static paths | files from `viewer/` |
| `/api/runs` | JSON list of `{run_id, mode, status, latest_turn, max_turns, created, settings, nations, outcome, place}`, newest first; `place` is the name of a battle's ground (`name` in its `arena.json`), else `null`; `mode` is `"war"` unless the manifest says otherwise; `settings` is the manifest's, `{}` without one |
| `/runs/<run_id>/run.json`, `map.json`, `catalog.json`, `turns/turn_NNNN.json` | the run's files |
| a battle's files, `/battle/index.html` | see `docs/battle-contracts.md` 9.1 |

Paths are resolved and checked to stay inside `viewer/` and `runs/`. JSON
responses send `Cache-Control: no-store` so a live game is always fresh.

### 6.11 The pages (2026-12-27)

What the pages of wars and of battles share. The sections called "Viewer" further down say what each
phase added; where one of them names a place on the page or a wording that differs, this section holds.

- **One look, four themes**: `viewer/look.css` for both, `viewer.css` and `battle/battle.css` for what only one has. A theme (`themes.css`) is a list of
  values and nothing else: colours, fonts, the size and width of headings, corners, gaps, and which of the two sets of unit signs shows
  (`signs.js`: shapes, or the signs of staff maps). Catppuccin is what one gets; One Dark, Nord and Kanagawa are chosen in the menu. The fonts lie in `viewer/vendor/fonts/`, each with its licence. `data-theme` on
  `<html>` says which; the browser keeps it as `frontlines.theme`, and every page puts it on in its head. Whoever paints with a theme's colours himself
  listens for `themechange` on the window. No style names a colour of its own, but for what is drawn on a side's colour. A side is drawn in its own colour, and named in a lighter one of the same hue.
- **The menu** (`menu.js`) behind the three dots at the top right: the theme, what else a page puts there, its keys, and the place and run it shows.
- **The start** (`runs.js`): the newest run, or the one being played, over the whole width, without how it ended. Under it a card for each run with a picture, who led, what kind of game it was
  (from `settings`), and who won; the line under the picture has the colour of the winner, or both. A battle is called by its `place`, a war by the run's own name; the search finds both.
  A war's picture is its map before the first turn. A battle's is one of the first machines to fire: `battle/index.html?cover=1` draws it in a frame out of sight and
  sends it with `postMessage`, one battle at a time, when its card comes near, and the browser keeps it (`covers.js`); until then, or without one, the ground seen from above
  stands there. Games being played come first. Filter, search, and "Hide who won", which the browser remembers. The list is asked for every 5 seconds; a card is made anew only if its run changed.
- **The front** (`score.js`) lies over the whole top of a page: one side's colour from the left, the other's from the right, and where they meet is
  each side's share of the strength (in a battle: of the points left). Under it both sides with their figure, and the time between. Through one side's eyes the
  front is grey, since it would tell; an enemy nation's figure is then what that nation knows of, with "about" before it.
- **The strip** (`timeline.js`) at the bottom: the same front laid out over time, the first side below and the second above (in a war of strength or of regions). What has not
  been watched yet is told without saying whom it befell: grey ticks and nothing else. Through one side's eyes only its own strength is drawn
  until the end was seen.
- **A war's page** fills the window: map in the middle, dispatches under it, a nation on either side with its diary, message, figures, the marks of 18.11 (close to collapse, offers peace) and, folded in, Staff, Economy, Research,
  Papers and Costs (each only if the run has it; one at a time, the same for both nations).
  Units stand on the map as one marker for each nation and general: at most three signs, the strongest kinds first, and the sum of their strength; a pointer on the region lists them all. Up to 1180 px wide there is one column beside the map, up to 760 px under it.
- **Dispatches** leave out moves, orders and production unless one asks for them: the map shows the moves. The id of a region
  in a text a leader wrote is shown as the region's name (`named` in `panels.js`); the file keeps the id.
- **The end** is a card with the figures of both sides, shown when one gets there and not before. The banners of 18.11 are its heading, in sentence case.
- Keys: Space, arrows, Home, End, V (whose eyes), S (side by side), K (map key), P (panels), ? (menu), Esc.

## 7. Phase 2: hidden information

Decided with the owner on 2026-12-04 (the plan and its six choices are in
`docs/phase2-plan.md`). Everything in this section applies only when
`settings.fog` is true. With fog off a game is the phase 1 game: no
visibility filter, no recon, no messages, `beliefs` is `{}`, `record` has no
`messages` key, and the briefing texts and orders schema are phase 1's.

### 7.1 What a nation sees

- Visibility is computed from the **end-of-turn state**: the state a turn
  file holds and the next briefing describes.
- A nation sees: every region it owns; every region within `sight` steps of
  one of its units (steps across the map's neighbor graph, ignoring
  ownership; a unit's own region is 0 steps); and every region within
  `recon_radius` steps of a recon target it paid for this turn (7.3).
- **Ownership is never hidden.** With two nations and no neutral land, a
  region changes hands only by a capture, which both nations always see. The
  whole ownership map, the front line and each nation's income stay known to
  both.
- Hidden from a nation: enemy units in regions it does not see; the enemy's
  production points, unit count and total strength; the enemy's build queue
  and standing orders (hidden in phase 1 already).
- An enemy unit in a visible region is seen exactly: id, type, region,
  strength. Under fog, an order naming an enemy unit is rejected with the
  same reason as an unknown id ("uN is not one of your units"), so rejections
  never reveal whether a hidden unit exists. The game-end `outcome` shown in a
  fogged briefing leaves out its `strength` comparison.
- Known gap: unit ids come from one counter shared by both nations, so gaps
  between a nation's own new unit ids hint at how many units the enemy built.
  Left open in phase 2 (fixing it means per-nation id sequences). Things that happened during the turn reach a nation only through
  the events it is shown (7.7).

### 7.2 `fog.py`

```python
def visible_regions(state: GameState, game_map: GameMap, catalog: Catalog,
                    nation_id: str, recon_targets: list[str]) -> set[str]: ...

def recon_coverage(game_map: GameMap, catalog: Catalog,
                   recon_targets: list[str]) -> set[str]: ...
    # every region within recon_radius steps of a target

def update_beliefs(prev: dict | None, state: GameState, game_map: GameMap,
                   catalog: Catalog, settings: Settings,
                   events: list[dict]) -> dict: ...
    # The beliefs dict (7.5) for `state`, given the previous turn file's
    # beliefs (None or {} for none) and the events of the turn that produced
    # `state` ([] for turn 0). Returns {} when settings.fog is false.
```

Standard library only, deterministic, never modifies its inputs. A nation's
recon targets for `update_beliefs` are the `region` of each `recon` event of
that nation in `events`.

### 7.3 Recon

- Orders gain `"recon": [{"region": "r17"}, ...]`.
- Validation (each item on its own, in order). A `recon` section that is not
  a list is dropped whole ("recon must be a list"), fog or not.
  - rejected when fog is off ("there is no fog of war in this game");
  - not an object with a `region` string, or an unknown region;
  - more than `recon_per_turn` accepted missions (later ones are rejected);
  - fewer production points left than `recon_cost`. Builds are checked
    first, then recon, each spending from the points left.
- Step 1 of resolution pays `recon_cost` per accepted mission, after the
  nation's builds, and emits `{"type": "recon", "nation", "region", "cost"}`
  per mission.
- A mission ordered on turn T reveals the regions within `recon_radius` steps
  of its target, as of the **end of turn T**. They are part of `visible` in
  turn file T's beliefs, and the briefing for turn T+1 shows them as a recon
  report. The enemy is not told about the mission.
- Rules (catalog `rules`, defaults when absent): `recon_cost` 8,
  `recon_per_turn` 1, `recon_radius` 1.

### 7.4 Messages

- Orders gain `"message": "text" | null`, for the enemy leader.
- Validation: a string or `null`. Anything else is rejected ("message must be
  a string or null") and no message is sent. Text is stripped. Blank text
  becomes `null`, and so does the word itself (20.2). Text longer than 1,000 characters is cut to 1,000. With fog
  off, a non-null message is rejected ("there are no messages in this game").
- With fog on, the turn record has `"messages": {"ardenia": "text" | null,
  "valmark": "text" | null}`, every nation present: the message each nation
  sent this turn. A nation that missed its deadline sent `null`. Turn 0's
  record is the empty one and has no `messages`.
- Delivery is through the record: the recipient's next briefing shows it, and
  so does the sender's ("your message last turn"). The engine never reads
  messages. A message sent on the final turn is recorded and never delivered.

### 7.5 `beliefs` in the turn file

```json
"beliefs": {
  "ardenia": {
    "visible": ["r03", "r04", "r09"],
    "recon": ["r17", "r18", "r21"],
    "enemy_units": [
      {"id": "u31", "type": "infantry", "region": "r09", "strength": 7.0, "seen_turn": 7},
      {"id": "u35", "type": "tank", "region": "r21", "strength": 12.0, "seen_turn": 5}
    ]
  },
  "valmark": {"visible": ["r20"], "recon": [], "enemy_units": []}
}
```

- One entry per nation, fog on. `visible`: every region the nation sees in
  this state (7.1), recon included. `recon`: the regions covered by the recon
  missions of the turn that produced this state (`recon_coverage`). Both are
  sorted by region id.
- `enemy_units`, sorted by numeric unit id:
  - every enemy unit in a visible region, with `seen_turn` set to this state's
    turn;
  - and every entry of the previous beliefs that was not seen now, unchanged
    (same region, strength and `seen_turn`), unless one of these drops it:
    the unit appears in a `unit_destroyed` event of this turn; its region is
    visible now (so it is known not to be there); or
    `state.turn - seen_turn > memory_turns`.
- Turn 0 holds what each nation sees of the starting deployment, with no
  memory. A run resumed from a turn file reads its `beliefs`, so a resumed run
  writes the same bytes as one played straight through. A previous turn file
  with `beliefs` `{}` (fog switched on later, or a phase 1 run) means no
  memory.
- A nation's own units are not listed. It always knows them exactly, from
  `state`.
- Rule (catalog `rules`, default when absent): `memory_turns` 6.

### 7.6 Orders schema

`ORDERS_JSON_SCHEMA` stays exactly phase 1's. `ORDERS_JSON_SCHEMA_FOG` adds two
required properties: `recon`, an array of objects `{"region": string}`
(`additionalProperties: false`, `region` required), and `message`,
`["string", "null"]`. It has no length, count or range keywords, like the
phase 1 schema. `orders_schema(fog)` returns one or the other. The Claude and
Ollama leaders use `orders_schema(briefing.static["fog"])`. A missing or
`null` `recon` or `message` in a raw reply means none, as for other sections.

### 7.7 The briefing under fog

`Briefing.static` gains `fog` (bool) and, when it is true, the rules section
of the static text gains a part named FOG OF WAR, RECON AND MESSAGES. It
covers: what you see (7.1, with the sight of each unit type in the unit
table); that ownership is always known; recon (cost, limit, radius, timing,
the enemy is not told); memory; and messages (one per turn, up to 1,000
characters, delivered next turn, never enforced). The orders format shows the
five keys. The static text stays byte-identical on every turn of a run. With
fog on, `static["rules"]` always holds the four phase 2 rules (read with
`catalog.rule`, so defaults fill in for an older catalog) and each
`static["unit_types"]` entry gains `sight`. With fog off, `static` gains only
`"fog": false` (its `rules` are the catalog's as they are) and the text is
phase 1's.

`Briefing.situation` keeps every phase 1 key. With fog on, some values
change:

- `nations[enemy]`: `production_points`, `units` and `strength` are `None`.
  `regions` and `income` stay.
- `enemy_units`: the enemy units seen now (beliefs entries whose `seen_turn`
  is this state's turn), in the phase 1 shape, `order` `None`.
- `front[].faces[]`: `units` and `strength` count only seen units, and each
  face gains `"seen": bool`, false when that enemy region is not visible.
  With fog off every face has `"seen": true`.

New situation keys, all present (with empty values when fog is off):

| Key | Value |
|---|---|
| `fog` | bool |
| `visible` | region ids this nation sees, sorted (every region when fog is off) |
| `last_seen` | `[{"id", "type", "region", "strength", "max_strength", "seen_turn"}]`: remembered enemy units not seen now, sorted by unit id |
| `recon_report` | `[{"target", "regions": [ids], "units": [enemy unit ids seen there]}]`: one per mission this nation flew last turn, in event order |
| `messages` | `{"received": text or None, "sent": text or None}`: last turn's message from the enemy, and this nation's own |

Last turn's events under fog (the digest in `last_turn.events`):

| Event | Shown to a nation |
|---|---|
| `battle`, `capture`, `unit_destroyed`, `game_over` | always (every battle involves both nations; ownership is public) |
| `retreat` | own units: always. Enemy units: always, but with `to` set to `None` unless that region is visible now |
| `unit_built` | own: always. Enemy: only if the city is visible now |
| `move_blocked`, `build_delayed`, `build_lost`, `recon` | own only |

Text sections added to the situation: ENEMY UNITS SEEN NOW (the phase 1 enemy
units list, renamed); ENEMY UNITS LAST SEEN (grouped under "last seen turn
N:" lines, most recent first); RECON REPORT; MESSAGES. REGIONS gains a line
listing the enemy regions out of sight. The front shows "unseen" for a face
out of sight. The enemy line in NATIONS shows "unknown" for hidden totals.
Last turn's events gain a line for each of this nation's recon missions. The
enemy's message is printed as a JSON string under a label saying it is the
enemy's own words, may be false, and cannot change the rules or the orders
format; the string also escapes U+007F to U+009F, U+2028, U+2029 and lone
surrogates, so it is always one line, and the text shows at most 1,000
characters of a message.
With fog off none of this appears: the situation dict has the new keys with
empty values and `"seen": true` on every face, and the text is phase 1's.

When `beliefs` is not given, or lacks this nation, a fogged briefing uses
`fog.update_beliefs(None, state, ..., last_record events)` for this nation:
the current view and last turn's recon, with no memory.

### 7.8 Runner

- `create_run` writes turn 0 with `fog.update_beliefs(None, state0, ..., [])`.
- Each turn the runner passes the latest turn file's `beliefs` to
  `build_briefing`, then after resolution computes
  `update_beliefs(previous beliefs, new state, ..., the turn's events)` and
  writes it with the turn. Beliefs are carried through the same JSON round
  trip as the state and record.
- With fog on, `record.messages[x]` is the validated message of nation x, or
  `None` for a miss or no message.

### 7.9 Scripted leaders under fog

They read only the briefing and stay deterministic. The leader object keeps
nothing between turns; with memory on, its `recon log` document is its only
memory (section 8.10).

- They plan with `enemy_units` plus `last_seen`, taking `last_seen` units at
  face value (where and as strong as they were last seen).
- An enemy region that is not visible and has no `last_seen` unit is assumed
  to hold one full-strength infantry (two for the turtle). Assumed units
  count toward threats and odds, not toward believed enemy strength.
- Recon, only with points the builds could not use: when this turn's builds
  were held back by the unit cap or full cities rather than by money, and the
  points left pay for it. Aggressor and balanced target the first region not
  visible on the engine's route from their capital to the enemy capital; the
  turtle targets the region not visible that is nearest its border regions,
  ties by region id. No mission when no such region exists.
- The balanced leader's "clearly stronger" test uses believed enemy strength
  (seen plus last seen).
- Canned messages, picked with the leader's own rng (a separate stream,
  `leader:<nation>:talk`, so fog-off play is unchanged): the aggressor
  threatens, the balanced leader is terse, the turtle asks for calm. Some
  turns send `null`.
- With fog off they send no `recon` or `message` key and their orders are
  phase 1's.

### 7.10 Viewer

The viewer reads `beliefs` and `record.messages` and needs nothing else from
the engine. It treats a missing or empty `beliefs` (fog off, phase 1 runs) as
"no belief views": the switch is hidden and the viewer looks as in phase 1. A
nation's view draws: ownership from `state` (always known); that nation's own
units from `state`; enemy units from its `beliefs.enemy_units` (seen now drawn
normally, last seen drawn faded with "T<seen_turn>"); regions outside
`visible` shaded; regions in `recon` marked.

## 8. Phase 3: memory

Approved by the owner on 2026-12-05 with all eight defaults of
`docs/phase3-plan.md`. **With the `memory` setting off, everything behaves
exactly as in phase 2**: the same turn files byte for byte, the same briefing
texts, and one model call per AI leader per turn.

### 8.1 Documents and `workspace.py`

- A nation's workspace maps document names to
  `{"text": str, "written_turn": int}`. `written_turn` is the turn (the one
  being played) on which the text last changed.
- **Names:** after trimming surrounding whitespace, 1 to 40 characters from
  ASCII letters and digits, space and `-_.'()`. Nothing else. Names are
  compared exactly (case matters). A name is never used as a file path:
  documents live only inside turn files.
- **Text:** a string of at most `doc_max_chars` characters. Control
  characters other than newline and tab, and lone surrogates (which a UTF-8
  turn file cannot hold), are removed. Empty text is allowed.
- **Limits** are catalog rules: `doc_max_count` (8) and `doc_max_chars`
  (2000). A catalog without them (older runs) reads with these values.
- New module `frontlines/workspace.py`, standard library only:

```python
DEFAULT_DOC_MAX_COUNT = 8
DEFAULT_DOC_MAX_CHARS = 2000

def doc_limits(catalog_rules: dict) -> tuple[int, int]: ...   # (max_count, max_chars)
def check_name(name: object) -> str: ...        # the trimmed name; ValueError with a reason
def clean_text(text: object) -> str: ...        # control characters removed; ValueError if not a string
def apply_write(docs: dict[str, str], name, text, limits) -> dict[str, str]: ...
def apply_append(docs: dict[str, str], name, text, limits) -> dict[str, str]: ...
def apply_delete(docs: dict[str, str], name) -> dict[str, str]: ...
def check_documents(docs: object, limits) -> dict[str, str]: ...   # a whole name -> text dict
def stamp(previous: dict, docs: dict[str, str], turn: int) -> dict: ...
```

  The `apply_*` functions work on plain `{name: text}` dicts and return a new
  dict; they raise `ValueError` with a sentence a model can act on (bad name,
  text too long, too many documents, no such document). `apply_append` creates
  the document if it is missing and otherwise adds the text on a new line
  (no newline is added to an empty document or one already ending in one).
  `check_documents` validates a whole dict and returns it with names trimmed,
  texts cleaned and names sorted; it raises `ValueError` on the first
  problem, including two names that trim to the same name. `stamp(previous, docs, turn)` builds the stored workspace:
  a document whose text is unchanged from `previous` keeps its
  `written_turn`; a new or changed one gets `turn`. The result is sorted by
  name.

### 8.2 `workspaces` in the turn file

```json
"workspaces": {
  "ardenia": {
    "enemy notes": {"text": "T9: Valmark threatened our capital.", "written_turn": 9},
    "war plan": {"text": "Take r29 from the north-west...", "written_turn": 11}
  },
  "valmark": {}
}
```

- Turn file N holds each nation's workspace after turn N: exactly what its
  briefing for turn N+1 shows. Turn 0 holds an empty workspace per nation.
- **With memory on** the key is present in every turn file, with every
  nation. **With memory off** the key is absent, so turn files are phase 2's.
  Readers treat a missing key as `{}` for every nation.
- `storage.make_turn_file(state, record, beliefs=None, workspaces=None)` and
  `RunDir.write_turn(state, record, beliefs=None, workspaces=None)`: `None`
  writes no `workspaces` key (beliefs keep their phase 2 rule: `None` writes
  `{}`).
- Workspaces go through the same JSON round trip as the state, so a resumed
  run is byte-identical to one played straight through.

### 8.3 Settings, catalog and command line

- `Settings` gains `memory: bool = False`, stored in the manifest; a manifest
  without the key reads as memory off. The dataclass default stays off so the
  pinned seeds and existing tests do not move.
- Catalog `rules` gain `doc_max_count` 8 and `doc_max_chars` 2000 (the test
  fixture's catalog copy is regenerated once).
- `run` plays with memory unless `--no-memory` is given. `resume` keeps the
  run's setting.
- Manifest leader objects for `claude` and `ollama` may carry `max_steps`
  (an integer from 1 to 20).

### 8.4 The briefing with memory

```python
@dataclass
class Briefing:
    ...                                   # phase 1 and 2 fields unchanged
    documents: dict = field(default_factory=dict)   # own workspace, name -> {"text", "written_turn"}
    history: Callable[[int], str | None] | None = None

def build_briefing(state, game_map, catalog, settings, nation_id, last_record,
                   beliefs=None, workspaces=None, history=None) -> Briefing: ...

def past_turn_text(state, game_map, catalog, settings, nation_id,
                   record, beliefs=None) -> str: ...
```

- `workspaces` is the turn file's whole `workspaces` dict; the briefing keeps
  only the nation's own entry as `Briefing.documents`. `history` is passed
  through untouched (see below).
- `static` gains `memory` (bool) and, with memory on, `doc_max_count` and
  `doc_max_chars` (the two rules are also in `static["rules"]` whenever the
  catalog has them). With memory on the static text gains a MEMORY section
  after the fog section: the nation keeps up to N documents of up to M
  characters, they are its only memory from one turn to the next, the tools
  it has (read, write, append, delete, `past_turn`, `submit_orders`), that
  reply text is not read and a long reply is cut off (so plans go in
  documents and actions in tool calls), that a nation with no documents yet
  should start a short war plan and update it, and that its turn ends when it
  calls `submit_orders`, which takes the orders
  object described under ORDERS FORMAT. The static text stays byte-identical
  every turn.
- `situation` gains `documents`: a list of
  `{"name", "chars", "written_turn", "first_line"}` sorted by name, where
  `first_line` is the first non-blank line (split on `
` only) cut to 80
  characters. It is `[]` with memory off. With memory on the text gains a YOUR
  DOCUMENTS section right after the turn header, listing them (names and
  first lines quoted as JSON strings), or "(none yet)". The document text
  itself is never in the briefing.
- With memory on, the first line of ORDERS FORMAT says the object is passed to
  `submit_orders` instead of "Reply with one JSON object", so models call the
  tool rather than answering in text.
- With memory off the static and situation **texts** are exactly phase 2's;
  the dicts gain `memory: false` and `documents: []`.
- `past_turn_text(...)` is the nation's own view of the turn that produced
  `state`: given turn file k's `state`, `record` and `beliefs`, it renders
  the same "last turn" sections (events, rejections, messages, and under fog
  the recon report) that the briefing for turn k+1 showed that nation, under
  the heading `RECORD OF TURN k (date), as your briefing for turn k+1 showed
  it`. It filters exactly as `build_briefing` does, so it can never
  show more than the nation saw then.
- The runner builds `history` per nation: `history(k)` reads turn file k and
  returns `past_turn_text` for it, or `None` when k is not a played turn
  (k < 1 or k past the latest turn file). It only reads files that are
  complete, so it is safe to call from a leader's thread.

### 8.5 Tools (`frontlines/leaders/tools.py`)

Provider-neutral and standard library only. The Claude and Ollama leaders
translate it to their wire formats and run the loop; this module defines and
executes the tools.

```python
TOOL_NAMES = ("read_document", "write_document", "append_document",
              "delete_document", "past_turn", "submit_orders")

def tool_specs(fog: bool, economy: bool = False) -> list[dict]: ...
    # economy (phase 4, section 10.5): submit_orders takes construct
    # [{"name", "description", "input_schema"}] in TOOL_NAMES order, the same
    # every call. submit_orders' input_schema is orders_schema(fog). Every
    # object schema has additionalProperties false and all properties required.

@dataclass
class ToolOutcome:
    text: str                 # what goes back to the model
    is_error: bool = False
    orders: dict | None = None   # set only by a successful submit_orders

class ToolSession:
    def __init__(self, briefing: Briefing): ...
    def call(self, name: str, args: object) -> ToolOutcome: ...
    def documents(self) -> dict[str, str] | None: ...   # working copy, or None if unchanged
    def log(self) -> list[dict]: ...
```

- Inputs: `read_document {name}`, `write_document {name, text}`,
  `append_document {name, text}`, `delete_document {name}`,
  `past_turn {turn}` (an integer), `submit_orders` (the orders object).
- The session works on a copy of `briefing.documents` (texts only), so a
  write reads back changed within the turn. Limits come from
  `briefing.static`.
- Every argument is checked in code: a missing, extra or wrongly typed
  argument, a bad name, an unknown tool or an over-long text gives
  `ToolOutcome(text="Error: <reason>", is_error=True)` and changes nothing.
  It never raises.
- `submit_orders` checks its arguments are an object and passes them on raw
  as `orders`, with one leniency for string values of the array or object
  keys of the orders schema (`unit_orders`, `builds`, `recon`), because
  Ollama models sometimes send a section as a JSON string:
  - A string holding JSON for a list or an object is replaced by the parsed
    value.
  - A string that does not parse cleanly is recovered in this order. (a) If
    the arguments object has exactly one key, parse `{"<key>": <value>`,
    adding `}` when the value does not end with one; an object result
    replaces the arguments (the model swallowed the whole orders object into
    that string), and the per-key leniency then runs once more without this
    step. (b) Otherwise the leading JSON value of the string, taken with
    `raw_decode`, replaces it when it is a list or an object; what follows is
    ignored. (c) Otherwise a list whose last closing brackets are missing is
    read with them added, when that gives a non-empty list; a text cut off
    inside a string is not, nor an object, because a partial `research` would
    replace the allocation (added 2026-12-15). (d) A value still a string is
    left as it came, and one warning is logged with the key and its first 200
    characters.
  - `commentary`, `message` and unknown keys are never touched, and recovery
    never raises. The runner validates the orders with `validate_orders`, as
    with a phase 2 reply.
- `past_turn` calls `briefing.history`; an unplayed or out-of-range turn is
  an error naming the turns that can be asked for.
- Results that quote a document say it is the nation's own note and when it
  was last written. A past turn's text is labelled as the record of turn k;
  an enemy message inside it keeps the phase 2 quoting and warning.
- `log()` lists every call in order as
  `{"tool": name}` plus `"name"` (document tools, when the name argument was
  a string; cut to 40 characters) or `"turn"` (`past_turn`, when an integer),
  plus `"error": true` for a failed call. An unknown tool name is logged cut
  to 40 characters.

### 8.6 The loop (Claude and Ollama leaders, memory on)

- A leader plays the loop when `briefing.static["memory"]` is true, and
  makes phase 2's single call otherwise.
- **Steps:** at most `max_steps` model calls per turn (default 6 for Claude,
  5 for Ollama). Each call gets the time left before the leader's deadline.
  Usage and cost are summed over every call made, including a failed one;
  `latency_s` is the whole loop.
- Each turn's conversation starts fresh: system prompt (the static text),
  then one user message (the situation text). Documents are the only memory
  between turns.
- The tools of a reply run in order through one `ToolSession`. Calls after a
  successful `submit_orders` are ignored and the turn ends without another
  model call. If a failed `submit_orders` is followed by more steps, the
  model sees the error and may try again.
- Every reply with no tool call (empty, prose, or orders written as plain
  JSON text) is answered with a reminder as the next user message: "Call
  submit_orders to end your turn; orders written as text are not read." The
  loop goes on while steps remain. (On 2026-12-05 `gemma4:e4b` sent an empty
  reply, then orders as text, and called `submit_orders` on its third step.)
- When only one step is left, the tool results carry a closing note: "This
  is your last step: call submit_orders now."
- **Outcome:** a successful `submit_orders` gives
  `LeaderResult(orders=...)`. Otherwise the turn is a miss with reason
  `no_orders` (the steps ran out without a successful `submit_orders`),
  `refusal`, `truncated`, `timeout` or `error: ...`, as for the single call.
  Either way the result carries `documents=session.documents()` and
  `tool_log=session.log()`.

### 8.7 What a leader returns, and what the runner keeps

- `LeaderResult` gains `documents: dict[str, str] | None = None` (the
  nation's whole new set of documents as name -> text, or `None` for
  unchanged), `tool_log: list[dict] | None = None` and `steps: int = 0` (model
  calls made). The defaults keep
  every existing leader working.
- With memory on, the runner applies `documents` from any answer that came
  back before the deadline as a `LeaderResult`, whether it missed or not,
  except a miss with reason `timeout` (the leader's own request timeout,
  which ends just before the deadline): a leader cut off by time keeps
  nothing from that turn, as the plan's decision 5 says. Its `steps` and
  `tool_calls` are still recorded. The runner
  checks the documents with `workspace.check_documents` and stores
  `workspace.stamp(previous, docs, turn)`. If the check fails, the workspace
  is left unchanged and the nation gets a rejection
  `{"order": {"documents": "..."}, "reason": <the check's sentence>}`. A
  timeout, an exception or a late result leaves the workspace unchanged. With
  memory off `documents` is ignored.
- With memory on, every `record.leaders[x]` gains `steps` (`LeaderResult.steps`;
  0 for scripted leaders and for a timeout, an exception or a bad value) and `tool_calls` (the leader's `tool_log`, made
  JSON-safe; `[]` when it returned none). With memory off neither key exists.
- `create_run` writes turn 0 with an empty workspace per nation when memory
  is on. `run_game` reads the latest turn file's `workspaces` when resuming.

### 8.8 Claude leader with memory

- `tools`: `tool_specs(fog, economy)` in order, each with `"strict": true`.
  `tool_choice` `{"type": "auto"}`, never forced (forced choice is a 400 on
  several current models). No `output_config.format` in the loop; effort and
  adaptive thinking as in the single call.
- System prompt: the static text, marked for caching, as now. Top-level
  `cache_control: {"type": "ephemeral"}` caches the growing conversation
  within the turn.
- Every reply's `content` goes back into the conversation unchanged
  (thinking blocks included). All tool results of a reply go back in one user
  message, each with `is_error` when it failed; the last-step note is a text
  block after them.
- Stop reasons: `refusal` and `max_tokens` (or
  `model_context_window_exceeded`) end the loop as misses, checked before any
  tool of that reply runs.
- Cost is priced call by call and summed (a long-context rate depends on one
  call's prompt). A reply with empty `content` is not sent back; the reminder
  follows instead. With `max_steps` 1 the last-step note is a second text
  block of the first user message. Tools in the final step's reply still run
  (their document changes count) but get no result, since no call follows. An
  unexpected exception inside the loop is a miss `error: <type>` that keeps the
  documents. Prices, credential
  checks, retries off and the timeout fitted to the time left are as in
  section 6.9.1.

### 8.9 Ollama leader with memory

- `/api/chat` with `tools` (`{"type": "function", "function": {"name",
  "description", "parameters"}}`), **no `format`** (Ollama ignores the tools
  when both are sent; checked on 2026-12-05), `think` as configured, and
  `options` as now. Each reply's message goes back unchanged, except that in
  the echoed copy string `arguments` are replaced by the parsed object (or
  `{}`), because Ollama answers a string with HTTP 400; malformed tool-call
  entries are dropped from the copy. `ToolSession` still gets the original
  arguments. Each tool result goes back as
  `{"role": "tool", "tool_name": ..., "content": ...}`; the last-step note is
  appended to the last tool result's content (or to the reminder or the
  cut-off note). With `max_steps` 1 it is appended to the situation, after a
  blank line.
- The loop is wrapped like the Claude loop: an unexpected exception ends the
  turn as `error: <ExceptionType>` and still returns the documents and tool
  log. A reply or tool-call arguments too deeply nested to parse count as
  unreadable, not as an exception.
- The context size is chosen once per turn, before the first step: the
  estimate of the system prompt, the situation and the tool definitions, plus
  the reply allowance, plus 2,048 tokens of headroom for the loop. It does
  not change mid-turn, so the model is not reloaded. A step whose prompt did
  not fit ends the loop with `error: prompt did not fit the model's context`
  and moves later turns to the next size, as in section 6.9.2.
- `num_predict` is the reply allowance for each step: `max_output_tokens`
  if the caller gave one, else 1024 with thinking off and 4096 with thinking
  on; the context estimate adds this same allowance. (Tool-calling replies
  run 100 to 450 tokens, and a step cut off while writing prose at 1536
  tokens took about 150 s of a 300 s deadline.) A reply cut off by
  `num_predict` (`done_reason` `length`, the context not full) with no tool
  call is not echoed: an assistant message `(reply cut off)` and the user
  message "Your reply was cut off because it was too long. Do not write your
  reasoning as text: call the tools. Call submit_orders to end your turn."
  follow (with the last-step note when one step is left), and the loop goes
  on. On the last step it is `truncated`. A cut reply with tool calls runs
  them as usual. A reply cut off because prompt and reply filled the context
  is `truncated` at once and grows the context for later turns.

### 8.10 Scripted leaders with memory

They read only the briefing and stay deterministic. With memory and fog
both on, each keeps one document named `recon log`:

- One line per recon mission, `T<turn> <region>: <n> enemy units`, where
  `<turn>` is the turn the mission was flown and `<n>` the enemy units the
  recon report showed in the target region and its neighbours. The line for
  a mission is written on the next turn, when its report arrives. The oldest
  lines are dropped to stay within `doc_max_chars`.
- When choosing a target, a region whose most recent line within the last 4
  turns (mission turn from turn - 4 to turn - 1) shows 0 enemy units is
  skipped, and the next candidate is used; with none left, no mission is
  flown. Only the named target is skipped, not the regions around it that the
  same mission saw. Lines the leader cannot parse are kept and ignored.
- The leader returns its whole set of documents (8.7) only when the log
  changed, and returns `None` if adding the log would go over
  `doc_max_count`.
- With memory off, or fog off, they return no documents and play exactly as
  in phase 2.

### 8.11 Viewer

- The viewer reads `workspaces` and `record.leaders[x].tool_calls` and needs
  nothing else from the engine. A missing `workspaces` key (memory off, older
  runs) hides the Documents panel, and the viewer looks as in phase 2.
- A Documents panel per nation shows that nation's documents at the
  current turn, marking each as new, changed or deleted against the previous
  turn file, with its `written_turn`. Opening a document shows its full text,
  and for a changed one the previous text beside it. Under the list, the
  turn's tool calls in order, in plain words. In the truth view both nations'
  panels are shown; in a nation's view only its own.
- Document text is written by models: it is shown with `textContent`, never
  `innerHTML`, like commentary and messages.

## 9. Geography step: coasts, rivers, impassable land

The plan is `docs/geography-plan.md`; where it and this section differ, this
section holds.

### 9.1 Map file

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

### 9.2 `model.py`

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

### 9.3 Catalog rules

Two new `rules`, with these defaults when a catalog lacks them (older runs):

| Rule | Default | Meaning |
|---|---|---|
| `river_attack_mult` | 0.7 | Multiplies the attack power of each unit that attacks across a river in an assault |
| `river_path_cost` | 1 | Added to the cost of entering a region across a river, in `find_path` |

### 9.4 Turn resolution

- **Pathing (section 5.1):** the cost of entering a region is the existing
  own or enemy cost, plus `river_path_cost` when the border crossed is a
  river. Ties are broken as before. `find_path`'s signature is unchanged.
- **Adjacent goals:** a move whose target is next to the unit's region goes
  straight there in one step, across a river or not. Without this rule a
  route round a river could cost the same as the crossing and win the
  tie-break, so a leader could not order a river assault at all. On a map
  without rivers (and path costs above 0) it never changes a route.
- Because the route is recomputed every tick, a unit moving to a distant
  goal can follow a route that avoids a river and still cross one on its
  last step, when the goal becomes adjacent. This is accepted: it is rare
  (about 1 pair of regions in 100 on 30-region maps) and every alternative
  tie-break changes routes on maps without rivers.
- **Assaults (section 5.2):** attacker power is the sum over attackers of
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

### 9.5 Fog

Unchanged. Sight and recon count steps through the region graph. Rivers do
not block them. Regions separated by peaks or a lake are not neighbours, so
neither sees the other unless they are joined some other way, which is the
existing rule.

### 9.6 Briefing

- In the MAP section, a neighbour across a river is written with a `~`
  before its id: `r07 Fenmark: forest, prod 2, cap 4; borders r03 ~r08 r11`.
- One line in the MOVEMENT rules, after the pathing line and before the
  capacity line, present only when the map has rivers, with the numbers taken from the catalog: "A ~ marks a border on a
  river. Units attacking across a river have their attack multiplied by 0.7.
  A route that crosses a river costs 1 more. A unit ordered to an adjacent
  region always goes straight there, across a river or not."
- A battle line in the turn's events reads "assaulted across the river"
  when the event has `river`.
- The briefing's static data (`Briefing.static`), only when the map has
  rivers: each region gains `river_neighbors` (its neighbours across a river,
  sorted like `neighbors`, possibly empty), and `rules` always holds
  `river_attack_mult` and `river_path_cost`. Scripted leaders read rivers
  from here.
- `static_text()` stays byte-identical across the turns of a run, because
  rivers do not change. A flat map's briefing is byte-identical to today's.

### 9.7 Generator

```python
def generate_map(seed: int, regions: int = 30, width: float = 1000.0,
                 height: float = 700.0, nations: list[dict] | None = None,
                 geography: bool = False) -> GameMap: ...
```

- `geography=False` returns exactly today's map for every seed.
- `geography=True`:
  1. Scatter `ceil((regions + features) / 0.40)` sites, build the Voronoi
     cells as today, and grow one continent from the best interior cell,
     always adding the best-scoring neighbouring cell. The land score is a
     smooth noise field minus a falloff towards the map edges. Cells on the
     rectangle's border are always sea.
  2. Choose about `regions / 10` (at least 1) of the land cells as features:
     peaks on high ground, lakes on wet low ground. Never a capital, never a
     cell whose removal disconnects the land.
  3. Exactly `regions` land cells remain and become regions. The split
     between the nations anchors them on the two land regions farthest apart
     and gives each region to the nearer one, with some noise; the flat
     map's west-east split left a nation in two pieces on most irregular
     coasts. Capitals, terrain, cities and production use the existing code.
  4. Rivers: start on high ground near peaks or a mountain region and follow
     region borders downhill on the elevation field to the coast. Keep only
     borders between two land regions. Two or three rivers on a 30-region
     map, scaled with size, each up to 6 borders long. A river that cannot
     reach the coast in 3 to 6 borders may end inland.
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

### 9.8 Command line

`run` and `mapgen` gain `--flat`. Without it they generate with
`geography=True`. `resume` reads the map from the run, as now. The run
manifest is unchanged: the map file in the run carries the geography.

### 9.9 Scripted leaders

Their attack odds (`_odds`) and route estimates (`_engine_route`) mirror the
engine. They gain the river multiplier for each attacker by its origin, and
the river path cost, so they do not misjudge a river crossing. The river
information comes from the `~` marks in the briefing's static data (a
`river_neighbors` list per region in `_static_dict`), not from the map, so a
leader still sees the world only through its briefing.

### 9.10 Viewer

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

## 10. Phase 4 stage A: manpower and infrastructure

The plan is `docs/phase4-plan.md`; where it and this section differ, this
section holds. Stages B (strategic resources) and C (supply) get their own
sections when they start.

**With the `economy` setting off, everything behaves exactly as before
stage A**: the same turn files byte for byte, the same briefing texts and the
same orders schema. Every key this section adds to a file is written only
when economy is on. A run's copy of the catalog does change (it gains the
`buildings` section, the unit `manpower` values and the economy rules), but
nothing reads them with economy off.

### 10.1 Settings

```python
@dataclass
class Settings:
    ...                           # existing fields unchanged
    economy: bool = False         # phase 4: manpower, buildings, rail
    starting_manpower: int = 60
```

`to_dict` writes `"economy": true` and `starting_manpower` only when economy
is on. `from_dict` reads both when present (economy defaults to false, so
every older manifest reads as economy off).

With economy on, **no unit cap applies**: builds are limited by points, men
and city capacity only. `unit_cap` stays in `Settings` and still applies in
economy-off games. `setup.py` keeps using `unit_cap` to size and check the
starting force in both modes, so an economy game starts with the same army as
an economy-off game.

### 10.2 Catalog

- Unit types gain an optional `manpower` (whole number, 0 or more, default
  0). `UnitType.to_dict` writes it only when above 0. Values: infantry 10,
  cavalry 8, artillery 6, tank 6.
- A new optional top-level section, `buildings` (default `{}`):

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

  `name`, `cost` (0 or more), `build_turns` (1 or more), `max_level`
  (1 or more) and `on_capture` (`destroy`, `lose_level` or `keep`) are
  required. `production_per_level` (whole number, default 0) and
  `defense_mult_per_level` (number above 0, default 1.0) are optional.
  Unknown keys are rejected so typos show up. `Catalog.to_dict` writes the
  section only when it is not empty. The engine knows the three kinds by
  their effect fields, not by name, except rail: the kind with the id `rail`
  is the one rail moves use.
- New rules, optional in a catalog, read with `Catalog.rule`
  (`ECONOMY_RULE_DEFAULTS` in `model.py`), all whole numbers 0 or more:

| Rule | Default | Meaning |
|---|---|---|
| `recovery_manpower_per_strength` | 1 | Men paid per point of strength regained in recovery |
| `rail_moves_per_turn` | 4 | Units a nation may move by rail in one turn |
| `manpower_default_capital` | 3 | A capital's men per turn when its map record has no `manpower` |
| `manpower_default_city` | 2 | The same for a city that is not a capital |
| `manpower_default` | 1 | The same for any other region |

  `data/catalog.json` gains these rules, the `buildings` section and the
  unit `manpower` values.

```python
@dataclass
class BuildingType:
    id: str; name: str; cost: int; build_turns: int; max_level: int
    on_capture: str                       # "destroy" | "lose_level" | "keep"
    production_per_level: int = 0
    defense_mult_per_level: float = 1.0

@dataclass
class Catalog:
    ...                                   # existing fields unchanged
    buildings: dict[str, BuildingType] = field(default_factory=dict)

def region_manpower(game_map: GameMap, catalog: Catalog, region_id: str) -> int: ...
    # resources["manpower"] when the region has the key, otherwise the
    # default rule for a capital, a city or any other region.
def fort_multiplier(catalog: Catalog, buildings: dict[str, int]) -> float: ...
    # The product over the region's building kinds of
    # defense_mult_per_level ** level (1.0 for none). `buildings` is one
    # region's {kind: level}.
def factory_production(catalog: Catalog, buildings: dict[str, int]) -> int: ...
    # The sum over the region's kinds of production_per_level * level.
```

### 10.3 Map

A region's men come from `resources.manpower` (the field already accepts any
key with a whole number 0 or more). `generate_map` gains
`economy: bool = False`. With `economy=False` the map is byte for byte as
before. With `economy=True` every region gets `resources.manpower`: 3 for a
capital, 2 for another city, 1 otherwise. Stage A draws nothing random; the
seed string `"mapgen-eco:{seed}:{regions}"` is reserved for stage B's
deposits, so stage A maps keep their bytes when stage B lands.

### 10.4 State

```python
@dataclass
class NationState:
    production_points: int
    income: int = 0
    manpower: int | None = None           # None when economy is off
    manpower_income: int | None = None

@dataclass
class ConstructionItem:
    nation: str; building: str; region: str; turns_left: int

@dataclass
class GameState:
    ...                                   # existing fields unchanged
    economy: bool = False                 # whether the economy keys are written
    buildings: dict[str, dict[str, int]] = field(default_factory=dict)
        # region id -> {building kind: level}; only levels above 0, and only
        # regions with a building
    construction_queue: list[ConstructionItem] = field(default_factory=list)
```

- `NationState.to_dict` writes `manpower` and `manpower_income` only when
  they are not `None`.
- `GameState.to_dict` writes `buildings` (regions in id order, kinds in id
  order) and `construction_queue` (queue order) only when `economy` is true.
  `from_dict` sets `economy` true when the `buildings` key is present.
  `copy()` copies all three.
- `setup.initial_state` with economy on: each nation starts with
  `manpower = settings.starting_manpower` and `manpower_income = 0` (as
  `income` is 0 on turn 0), `economy = True`, no buildings and an empty
  construction queue.
- A building belongs to the region, not to a nation: it serves whoever holds
  the region.

In the turn file, economy on:

```json
"nations": {"ardenia": {"production_points": 23, "income": 31,
                        "manpower": 52, "manpower_income": 19}},
"buildings": {"r05": {"factory": 1, "rail": 1}, "r09": {"fort": 2}},
"construction_queue": [
  {"nation": "ardenia", "building": "factory", "region": "r05", "turns_left": 3}
]
```

### 10.5 Orders

```json
"construct": [{"building": "factory", "region": "r05"}]
```

- `ValidOrders` gains `construct: list[tuple[str, str]]` (building kind,
  region), in the order given, default empty.
- `orders_schema(fog: bool, economy: bool = False)`. With economy on the
  schema gains a required `construct` property: an array of objects
  `{"building": string, "region": string}` (`additionalProperties: false`,
  both required), with no length, count or range keywords. With economy off
  the schema is exactly as before. The Claude and Ollama leaders and
  `leaders/tools.py` pass `static.get("economy", False)`. A missing or `null`
  `construct` in a raw reply means none, and `submit_orders` shape recovery
  parses it when sent as a string, like the other array sections.
- **Spending order.** The engine pays builds, then recon, then
  constructions, and validation checks points in that same order: each
  accepted item lowers what is left for the next.
- **Builds, economy on:** a unit costs its `manpower` in men as well as its
  points, checked in order with the points (a build with `count` 3 that can
  pay for 2 accepts 2 and rejects 1, whichever runs short). The unit cap
  check is not made.
- **A construct item is rejected when:** it is not an object with string
  `building` and `region`; the building kind is unknown; the region is not
  the nation's; the region already has a construction in the queue, or an
  earlier item of this same orders object for the region (one construction
  per region at a time, of any kind); the region's level of that kind is at
  `max_level`; the points left are too few. The rejection's `order` is the
  item.
- **Economy off:** a `construct` section that is present and not empty is
  rejected as a whole, with a reason, as `recon` is without fog.
- Men and points are never refunded: not for `build_lost`, not for
  `construction_lost`.

### 10.6 Turn resolution, economy on

Changes to section 5. With economy off none of these happen.

1. **Apply orders.** `build_started` gains `manpower` (men paid, per unit),
   and the men are taken with the points. After recon, each construction is
   paid and added to the end of `construction_queue` with `turns_left` =
   `build_turns` (`construction_started`).
2. **Rail moves (new step, after step 1 and before movement).** For each
   nation in sorted order, its units in unit-id order: a unit qualifies when
   its order is `move`, it stands in a region its nation owns that has rail,
   and its target is a different region its nation owns that has rail and is
   reachable from the unit's region through regions its nation owns that
   have rail (neighbour steps; rivers do not matter). It moves straight to
   the target if the target holds fewer units than its capacity at that
   moment, until the nation has moved `rail_moves_per_turn` units. Its order
   becomes `hold`, so the movement ticks leave it in place; it can still
   defend. A qualifying unit that does not fit, or comes after the limit,
   keeps its order and moves normally in the ticks. Events: one `rail_move`
   per nation per distinct (from, to), `units` sorted by id, ordered by
   their first unit id. `run_movement_phase`'s signature is unchanged.
3. **Movement and combat.** Unchanged, except: in an assault, the defender's
   power is also multiplied by `fort_multiplier` of the assaulted region's
   buildings at the start of the tick, after the terrain `defense_mult`.
   `resolve_battle` gains one optional parameter, `fort_mult: float = 1.0`,
   after `river_crossers`. Clashes ignore forts.
4. **Capture effects** happen in the movement phase as each capture is
   applied: a construction in the queue for that region is removed
   (`construction_lost`, right after the `capture` event), then each
   building follows its `on_capture`: `destroy` removes it, `lose_level`
   lowers it by one (removed at 0), `keep` leaves it. The `capture` event
   gains `buildings_lost`, `{kind: levels lost}` sorted by kind, only when
   something was destroyed or lowered. A capture with no buildings or only
   kept ones has no `buildings_lost` key.
5. **Recovery.** As today, each eligible unit in unit-id order regains
   `g = min(recovery_per_turn, max_strength - strength)`, but it pays for it
   from its nation's pool. In tenths of strength: `t = round(g * 10)`, and
   regaining `t` tenths costs `ceil(t * r / 10)` men, where
   `r = recovery_manpower_per_strength`, computed in whole numbers as
   `(t * r + 9) // 10`. If the pool can pay that, the unit regains `t`
   tenths. If not, it regains the largest `t' < t` whose cost the pool can
   pay (`t' = (pool * 10) // r`, which is 0 for an empty pool), and pays
   that cost. With `r` 0 recovery is free. Example with `r` 1 and a
   recovery of 1.0: a unit at 6.5 of 10 regains 1.0 for 1 man; a unit at
   9.5 regains 0.5 for 1 man; with the pool at 0 neither regains anything.
   One `recovery` event per nation that paid any men: `nation`, `strength`
   (total regained, 1 decimal) and `manpower` (men paid).
6. **Production.** Units as today. Then the construction queue, in queue
   order: each item counts down by one (items queued this turn included).
   At zero the region's level of that kind goes up by one
   (`construction_done`, with the new `level`) and the item leaves the
   queue. A construction whose region its nation no longer owns cannot be
   in the queue here, because capture removed it.
7. **Income.** Points: the sum over held regions of `resources.production`
   plus `factory_production` of the region's buildings. Men: the sum over
   held regions of `region_manpower`. Both are added to the pools and stored
   in `income` and `manpower_income`. The `income` event gains `manpower`.

New events (section 3.5), economy on only:

| Type | Fields |
|---|---|
| `construction_started` | `nation`, `building`, `region`, `cost` |
| `rail_move` | `nation`, `units` (ids), `from`, `to` |
| `construction_lost` | `nation`, `building`, `region` |
| `recovery` | `nation`, `strength`, `manpower` |
| `construction_done` | `nation`, `building`, `region`, `level` |

Changed events: `build_started` gains `manpower`; `capture` gains
`buildings_lost` (as above); `income` gains `manpower`. In step 1 a nation's
events run `order_set`, `build_started`, `recon`, then
`construction_started`, before the next nation's.

### 10.7 Fog

With fog and economy on, each nation's beliefs gain `buildings`:

```json
"buildings": [
  {"region": "r21", "buildings": {"fort": 2}, "seen_turn": 7}
]
```

- Sorted by region id, for regions the nation does not own. For a region
  visible now: an entry with what is there now and `seen_turn` = this
  state's turn, or no entry when there is nothing. For a region not visible
  now: the previous entry, unchanged, unless the region is now the nation's
  or `state.turn - seen_turn > memory_turns`.
- The key is absent with economy off, so economy-off beliefs keep their
  bytes. A nation always knows its own regions' buildings, from `state`.
- Enemy `manpower` is hidden, as enemy points are.
  `update_beliefs` takes the economy flag from its `settings` argument; its
  signature is unchanged.

### 10.8 Briefing

`Briefing.static`, keys added or changed (every new key below is present
only with economy on, except `economy` itself):

- `economy`: bool, always present, after `memory`.
- `settings.unit_cap`: `None` with economy on.
- `rules`: with economy on, the five economy rules, defaults filled in;
  with economy off they are left out even if the catalog has them.
- `unit_types[x].manpower`: men per unit.
- `buildings`: `{kind: {"name", "cost", "build_turns", "max_level",
  "on_capture", "production_per_level", "defense_mult_per_level"}}`, ordered
  by cost then id.
- `regions[x].manpower`: the region's men per turn (`region_manpower`).

`Briefing.situation`:

- `economy`: bool, always present.
- `unit_cap`: `None` with economy on.
- `nations[x]` gains `manpower` (`None` for the enemy with fog on) and
  `manpower_income` (public, computed from the regions held, like
  `income`). `income` adds `factory_production` of the buildings the nation
  knows of in those regions.
- `buildings`: `{region id: {kind: level}}`, regions in id order, for every
  region whose buildings the nation knows: all of its own; every enemy
  region with fog off; with fog on, the enemy regions in its beliefs.
- `buildings_seen`: `{region id: seen_turn}` for the enemy entries taken
  from beliefs (fog on); `{}` otherwise.
- `construction_queue`: `[{"building", "region", "turns_left", "ready_turn",
  "level"}]`, this nation's queue in order; `ready_turn` as for
  `build_queue`, `level` the level it will reach.

Text, economy on:

- Static: unit costs show men; a BUILDINGS table (cost, turns, effect,
  levels, what capture does); one rail rule line; one recovery line saying
  what men it costs; one line giving the default men a turn (capital,
  other city, other region), and `men N` on a MAP line only where a
  region's men differ from that default; the unit cap is not mentioned.
  (Writing every region's men cost about 50 tokens more for no new
  information on a generated map.)
- Situation: an `ECONOMY` line (`Points 34 (+37). Men 52 (+19).`), the
  construction queue, buildings on each region line the nation knows
  (`fort 2`, `factory 1`, `rail`, with `seen turn N` for an old sighting),
  no unit cap line. Own `construction_done`, `construction_lost`,
  `rail_move` and `recovery` events appear in last turn's events, and a
  capture's `buildings_lost` is named.
- The orders section shows the `construct` format.
- An economy-off briefing is byte-identical to before.

### 10.9 Command line and runner

`run` and `mapgen` gain `--no-economy`. Without it a new game has economy on
and its map is generated with `economy=True`. With it the game and the map
are exactly as before stage A. `resume` reads the settings from the
manifest.

### 10.10 Scripted leaders

They read only the briefing. With economy on they read `unit_cap` as
`None` (no cap), respect the men left when buying units, and spend points
their unit builds cannot use (no men, no room) on buildings by strategy:
turtles build forts on the front and around the capital, balanced leaders
build factories inland and rail between the capital and the front,
aggressors build little but rail. They send reserves to a threatened front
region by rail. Their attack odds include the fort multiplier of a region
whose buildings they know.

### 10.11 Choices made while building stage A

- `resolve_turn` raises `ValueError` when `settings.economy` and
  `state.economy` disagree: resolve reads the setting, movement and
  `to_dict` read the state.
- Event order, economy on: every nation's step-1 events, then all
  `rail_move` events (nations in sorted order), then the movement events,
  then the `recovery` events (one per nation that paid men, sorted), then
  unit production, then `construction_done`, then `income`.
- With `recovery_manpower_per_strength` 0 no `recovery` event is written.
- A nation that missed its deadline still rails on its standing orders.
  Only units that actually move count against `rail_moves_per_turn`. A
  unit leaving a region by rail frees its slot for a later rail move. With
  no `rail` kind in the catalog there is no rail step.
- A factory finished this turn counts in this turn's income (production
  comes before income).
- A building kind the catalog does not know is kept on capture and
  ignored by `fort_multiplier` and `factory_production`.
- Validation: a `construct` section that is not a list is dropped with a
  reason in either mode; an unknown region has its own reason; queue,
  level and points are checked only after ownership, so no reason reveals
  an enemy region's buildings; a build short of both men and points names
  points.
- `orders.py` names the schemas `ORDERS_JSON_SCHEMA_ECONOMY` and
  `ORDERS_JSON_SCHEMA_FOG_ECONOMY`; `construct` sits after `builds` and
  `recon`. `tool_specs` and `ollama_tools` gain `economy: bool = False`.
- The briefing situation always has `economy`, `buildings`,
  `buildings_seen` and `construction_queue` (empty with economy off), and
  every `nations[x]` has `manpower` and `manpower_income` (`None` with
  economy off). Buildings the nation knows are listed in one "Buildings
  you know of" part of the REGIONS section.
- Only a nation's own `construction_done`, `construction_lost`,
  `rail_move` and `recovery` events appear in its last-turn events, fog on
  or off.
- In the viewer, a non-owned region's buildings come from that nation's
  beliefs in a belief view, faded when not in sight now.

### 10.12 Viewer

A small mark per building on each region (fort, factory, rail, with the
level). An economy panel per nation: men, points, their income over time,
and the construction queue. Rail moves are drawn as a line from origin to
target. The viewer works unchanged on runs without the economy keys.

## 11. Phase 4 stage B: strategic resources

Oil and steel (plan choice 7, the default). Where `docs/phase4-plan.md` and
this section differ, this section holds.

**Resources are in play** when economy is on and the map has an `oil` or
`steel` key in any region's `resources`:

```python
def uses_resources(game_map: GameMap, settings: Settings) -> bool: ...
    # model.py. settings.economy and some region has "oil" or "steel".
```

Everything below happens only when `uses_resources` is true. A stage A
economy run (its map has no deposits) keeps playing stage A's rules and
writing stage A's bytes, and economy-off games are unchanged. New economy
maps do gain deposits, so `generate_map(..., economy=True)` maps change
bytes in this stage; the stage A promise in 10.3 is only that `manpower`
values stay as they were.

### 11.1 Map and generator

- A deposit is `resources.oil` or `resources.steel` with a value of 1 or
  more (the amount it yields a turn). The keys are optional, as `manpower`
  is.
- `generate_map(..., economy=True)` places deposits with its own
  `random.Random(f"mapgen-eco:{seed}:{regions}")`, after the map is
  otherwise final, so nothing else on the map changes:
  - Per nation and per resource, `max(1, (regions + 6) // 12)` deposits of
    1 (3 per nation per resource on a 30-region map), chosen among that
    nation's starting regions.
  - Never a capital, and a region holds at most one deposit kind.
  - For each nation and resource, at least one deposit is on a region that
    borders the enemy, when the nation has a border region still free; the
    rest are drawn from its other free regions.
  - Choices go oil before steel, nations in id order, candidates sorted by
    region id before each draw.
  - Every region with a deposit has the key; regions without one have no
    `oil` or `steel` key.

### 11.2 Settings and catalog

- `Settings.starting_oil: int = 4`, `Settings.starting_steel: int = 4`,
  written to the manifest only with economy on (next to
  `starting_manpower`), read when present.
- Unit types gain optional `oil` and `steel` (whole numbers, default 0,
  written only when above 0). Values: tank 2 oil and 2 steel, artillery 1
  steel, the others none.
- Building types gain optional `oil` and `steel`: the cost of one
  construction (one level). Value: factory 2 steel, the others none.
- No new rules.

### 11.3 State

```python
@dataclass
class NationState:
    ...                                   # existing fields unchanged
    oil: int | None = None                # None unless resources are in play
    steel: int | None = None
    oil_income: int | None = None
    steel_income: int | None = None
```

Written only when not `None`. `initial_state` with resources in play: each
nation starts with `starting_oil` and `starting_steel`, incomes 0.

### 11.4 Orders

- A build costs its unit type's `oil` and `steel` per unit, and a
  construction its building's, checked in order with points and men (a
  build with `count` 3 that can pay for 2 accepts 2). The spending order is
  unchanged: builds, recon, constructions.
- A rejection for a resource names it: "not enough oil (needs 2, has 1)".
  When several things are short, the first of points, men, oil, steel is
  named.
- The orders schema is unchanged.

### 11.5 Turn resolution

- **Step 1:** builds and constructions take oil and steel with their
  points. `build_started` and `construction_started` gain `oil` and
  `steel` (amounts paid, possibly 0) when resources are in play.
- **Income:** each nation gains the sum of `resources.oil` and
  `resources.steel` over the regions it holds, stored as `oil_income` and
  `steel_income`. The `income` event gains `oil` and `steel`.
- Nothing is refunded, and nothing is spent each turn: stockpiles only
  grow by income and shrink by builds and constructions.

### 11.6 Fog

Deposits are on the map and public. Enemy stockpiles are hidden, like enemy
points and men. Enemy oil and steel income are public, since they follow
from ownership and the map.

### 11.7 Briefing

`Briefing.static`, only when resources are in play (else the keys are
absent):

- `resources`: `true` (absent otherwise).
- `unit_types[x]` gain `oil` and `steel`; `buildings[x]` gain `oil` and
  `steel`.
- `regions[x]` gain `oil` and `steel` (0 where there is no deposit).

`Briefing.situation`, only when resources are in play: `nations[x]` gain
`oil`, `steel` (`None` for the enemy with fog on), `oil_income` and
`steel_income`. With economy on and no resources these four are `None`.

Text, only when resources are in play:

- The unit and building tables gain one column, `oil/steel` (`2/2`, `-`
  for none).
- A MAP line with a deposit ends with `oil` or `steel` (with the amount if
  above 1), and one rule line says what deposits do.
- The ECONOMY line gains `Oil 4 (+3). Steel 4 (+3).`, and the enemy's
  income in oil and steel.
- Budget: stage B may add at most about 120 tokens (Ollama estimate) to a
  turn-1 briefing on a 30-region map with fog and memory, so the phase
  stays near its 600.

### 11.8 Scripted leaders

They build only what their oil and steel pay for (the build mix redraws
among the types they can pay for, as with men), pay steel for factories,
and value deposits: an enemy region with a deposit scores higher as an
attack target, an own border region with a deposit counts as more
threatened when they place defenders, and turtles fort their deposit
regions on the border first.

### 11.9 Viewer

Deposit icons (oil, steel) on regions, from the map; the economy panel
shows oil and steel with their income over time. Runs without deposits look
as before.

## 12. Phase 4 stage C: supply lines and encirclement

Plan choice 8, the default. Where `docs/phase4-plan.md` and this section
differ, this section holds.

**Supply is in play** when the economy and the new `supply` setting are both
on (`uses_supply`, below). Everything in this section happens only then. A
game with supply off, economy off, or begun before stage C (its manifest has
no `supply` key) plays exactly as before stage C: the same turn files byte
for byte, the same briefing texts and the same orders and validation. New
economy games have supply on unless given `--no-supply`.

### 12.1 Settings, catalog and command line

```python
@dataclass
class Settings:
    ...                           # existing fields unchanged
    supply: bool = False          # phase 4 stage C; needs economy
```

- `to_dict` writes `"supply": true` only when on (after the economy keys);
  `from_dict` reads it when present. A manifest with `supply` true and
  economy off is refused (`ValueError`), and so is such a `Settings` given to
  `resolve_turn`.
- Two new rules, optional in a catalog, read with `Catalog.rule`
  (`SUPPLY_RULE_DEFAULTS` in `model.py`, its own dict, not part of
  `ECONOMY_RULE_DEFAULTS`); both are numbers 0 or more, validated with
  `_num`:

| Rule | Default | Meaning |
|---|---|---|
| `supply_combat_mult` | 0.7 | Multiplies the attack or defense term of each out-of-supply unit in a battle |
| `supply_attrition` | 1.0 | Strength an out-of-supply unit loses at the end of each turn |

  `data/catalog.json` gains both. They appear in the briefing's `rules`
  only when supply is in play, and are removed from it otherwise, even when
  the catalog has them.
- `run` gains `--no-supply`. Without it (and without `--no-economy`) a new
  game has supply on. `--no-economy` turns supply off too. `resume` reads
  the setting from the manifest. The first printed line names "no supply"
  only for an economy game with supply off. `mapgen` is unchanged: supply
  needs nothing on the map.

### 12.2 `frontlines/supply.py` (new)

Pure functions of a state and a map; no randomness, no catalog.

```python
def uses_supply(settings: Settings) -> bool: ...
    # settings.economy and settings.supply.
def connected(state: GameState, game_map: GameMap, nation_id: str) -> set[str]: ...
    # The regions nation_id owns that are joined to its capital by a chain
    # of neighbouring regions it owns (state.owners, map neighbours; rivers
    # do not matter; peaks and lakes are not regions, so they never join
    # anything). The capital itself is included. Empty when the nation does
    # not own its capital.
def cut_off(state: GameState, game_map: GameMap, nation_id: str) -> list[str]: ...
    # The regions nation_id owns that are not in connected(), sorted (plain
    # string order, as the turn file sorts region ids).
def cut_off_all(state: GameState, game_map: GameMap) -> dict[str, list[str]]: ...
    # {nation id: cut_off(...)} for every nation in state.nations, in sorted
    # nation order; a nation with nothing cut off has [].
def out_of_supply_units(state: GameState, game_map: GameMap) -> frozenset[str]: ...
    # Ids of the units whose region is not in connected() of their own
    # nation. This also covers a unit standing in a region its nation does
    # not own.
```

The one definition used everywhere: **a region is cut off** for its owner
when it is in `cut_off`; **a unit is out of supply** when its region is not
in `connected` of its nation. No generated map starts with a cut-off region
(checked over 800 maps, geography on and off, before stage C was built).

### 12.3 State and turn file

```python
@dataclass
class GameState:
    ...                           # existing fields unchanged
    supply: bool = False          # whether the cut_off key is written
    cut_off: dict[str, list[str]] = field(default_factory=dict)
```

- `to_dict` writes `"cut_off"` (nations in sorted order, each a sorted
  list, `[]` when none) only when `supply` is true, after
  `construction_queue`. `from_dict` sets `supply` true when the key is
  present and reads it. `copy()` copies both.
- `setup.initial_state` with supply in play: `supply = True` and `cut_off`
  from `cut_off_all` (every list empty on a generated map).
- The engine **recomputes** cut-off regions from `owners` whenever it needs
  them and never reads the stored value; `resolve_turn` stores
  `cut_off_all` of the final state, so a turn file's `cut_off` always
  matches its `owners`. It is written so the viewer needs no graph code.
- `resolve_turn` raises `ValueError` when `uses_supply(settings)` and
  `state.supply` disagree, as it does for the economy.

```json
"cut_off": {"ardenia": [], "valmark": ["r17", "r21"]}
```

### 12.4 Orders

Validation judges supply on the state it is given (the state the leaders
saw), economy and supply on:

- A build in a city that is cut off is rejected: "r17 is cut off from your
  capital; nothing can be built there". Checked after ownership and before
  points, men, oil and steel, so the item spends nothing.
- A construct item in a cut-off region is rejected with the same reason
  (checked after ownership, before queue, level and points).
- The orders schema is unchanged.

### 12.5 Turn resolution

Changes to section 5 and to 10.6, supply in play only:

1. **Start of the turn.** Before step 1, the engine takes
   `out_of_supply_units` of the input state: the **combat set**. It is
   fixed for the whole turn (units keep their status as they move; units
   built this turn are not in it).
2. **Step 1 and rail moves:** unchanged. (A pocket cannot rail out and
   nothing can rail in: a rail chain is owned regions, so it never leaves
   the connected set or a pocket.)
3. **Movement and combat:** `run_movement_phase` gains one optional
   keyword argument, `out_of_supply: frozenset[str] = frozenset()`, passed
   on to every battle. `resolve_battle` gains one optional parameter after
   `fort_mult`: `out_of_supply: frozenset[str] = frozenset()`. In `_power`,
   the term of each living unit whose id is in it, attack or defense, in an
   assault or a clash, is multiplied by `supply_combat_mult`, last among
   that unit's own factors (after the river factor for an attacker) and
   before the side's flank, terrain and fort multipliers. A unit not in the
   set has exactly the term it had before stage C, and with an empty set
   every number is unchanged.
4. **After movement:** the engine computes `cut_off_all` of the state after
   movement (the **end set**; owners do not change after this, so it is
   also what the turn file stores). For each nation in sorted order:
   `supply_cut` with the regions it owns that are cut off now and were not
   cut off (or not its own) at the start of the turn, then
   `supply_restored` with the regions it owns that were cut off at the
   start and are connected now. Each event is written only when its list
   is not empty.
5. **Recovery:** a unit out of supply after movement does not recover (and
   pays no men). Everything else as in 10.6 step 5.
6. **Attrition (new step, right after recovery).** Each unit out of supply
   after movement, in unit-id order, loses `supply_attrition` strength
   (computed in tenths, like damage: `round(supply_attrition * 10)` tenths,
   no lower than 0). Fighting this turn does not exempt it. A unit at 0 is
   destroyed. Events: per nation in sorted order, one `attrition` event if
   any of its units lost strength, then one `unit_destroyed` with `cause`
   `"attrition"` per destroyed unit in unit-id order (with `region` and
   `unit_type`, no `tick`). With `supply_attrition` 0 there is no event.
7. **Production:** a build queue item whose city is cut off after movement
   does not count down and is not built; it writes `build_delayed` with
   `reason` `"cut_off"` every turn it waits. A construction queue item
   whose region is cut off after movement does not count down and writes
   nothing. Both resume when the region is joined again. Items captured
   away are lost as before.
8. **Income:** regions cut off after movement give nothing: no
   `production`, no factory production, no men, no oil, no steel. The
   `income` event's fields are unchanged; only the sums are smaller.
9. **Victory:** unchanged.

Event order with supply in play: every nation's step-1 events, `rail_move`
events, movement events, then `supply_cut` / `supply_restored` (nations
sorted, cut before restored), `recovery`, `attrition` with its
`unit_destroyed` events (nations sorted), unit production (including
`build_delayed` with reason `cut_off`), `construction_done`, `income`,
`game_over`.

New events (section 3.5), supply in play only:

| Type | Fields |
|---|---|
| `supply_cut` | `nation`, `regions` (ids, sorted) |
| `supply_restored` | `nation`, `regions` (ids, sorted) |
| `attrition` | `nation`, `units` (ids that lost strength, sorted by id), `strength` (total lost, 1 decimal), `destroyed` (ids, sorted, possibly empty) |

Changed: `unit_destroyed` may have `cause` `"attrition"` (no `tick`);
`build_delayed` may have `reason` `"cut_off"`.

### 12.6 Fog

Unchanged rules. Ownership is public (7.1), so both nations can work out
both nations' cut-off regions, and the briefing shows them. `supply_cut` and
`supply_restored` are public events. `attrition` is shown only to its own
nation. A `unit_destroyed` with cause `attrition` is shown to its own
nation, and to the enemy only when the region is visible to the enemy in the
new state. `fog.update_beliefs` already drops a destroyed unit whatever the
cause.

### 12.7 Briefing

`Briefing.static`, only when supply is in play (keys absent otherwise):

- `supply`: `true`.
- `rules` gains `supply_combat_mult` and `supply_attrition` (defaults filled
  in); with supply not in play both are removed, even if the catalog has
  them.

`Briefing.situation`, only when supply is in play (absent otherwise):

- `cut_off`: `{nation id: [region ids]}` for both nations, from
  `cut_off_all` of the state the briefing describes.
- `nations[x]` `income`, `manpower_income`, `oil_income` and
  `steel_income` leave out that nation's cut-off regions, so they say what
  the engine will pay if nothing changes.
- `my_units[x]` and `enemy_units[x]` gain `out_of_supply: true` for a unit
  out of supply (key absent otherwise).

Text, only when supply is in play:

- Static: one rule line, with the numbers from the catalog, in the rules
  part near the economy lines: `Cut off (!): no own path to its capital.
  Units there fight x0.7, lose 1 strength a turn, never recover; no income
  or building.` It costs about 47 tokens (Ollama estimate) on a turn-1
  briefing; the first wording (58 tokens) put the phase 11 over its 600,
  and the owner left the choice to the coordinator, who took this one
  (2026-12-05).
- Situation: in REGIONS, a `!` right after each cut-off id in the "Yours"
  and "Enemy" lists (`r17!`); a unit line whose unit is out of supply has
  `!` right after its region id. Own `attrition` events and the public
  `supply_cut` / `supply_restored` events appear in last turn's events
  ("r17, r21 cut off from your capital", "Valmark's r09 cut off",
  "r17 rejoined"), and a `unit_destroyed` with cause `attrition` reads
  "withered out of supply".
- Nothing else changes; a briefing with supply not in play is
  byte-identical to before stage C.

### 12.8 Scripted leaders

They read only the briefing, and only when `static` has `supply`:

- They never order a build or a construction in a region of theirs listed
  in `situation["cut_off"]` (so scripted games stay at 0 rejected orders).
- Their units out of supply try to break out: each moves toward the nearest
  own region that is not cut off, or attacks the adjacent enemy region on
  that path when the odds allow; with no way out they hold.
- Aggressors and balanced leaders score an enemy region in
  `situation["cut_off"]` higher as an attack target (its defenders fight at
  x0.7 and wither), and score an attack that would cut enemy regions off
  higher when they can tell cheaply (an enemy region whose loss leaves
  other enemy regions without a path to the enemy capital).
- Without `supply` in `static` they behave exactly as before stage C.

### 12.9 Viewer

From the turn file's `cut_off` (truth view) or the same key in a belief
view (ownership is public, so it is the same): cut-off regions are hatched
in their owner's colour, and out-of-supply units (a unit whose region is in
its nation's list, or not owned by its nation) are drawn dimmed. The event
log shows `supply_cut`, `supply_restored` and `attrition`, and
`unit_destroyed` with cause `attrition` as "withered". Runs without the
`cut_off` key look exactly as before.

### 12.10 Decisions made for stage C

- **Older economy runs keep stage A or B rules.** Their manifests have no
  `supply` key, so supply is off when they resume; their turn files, as
  before, have no `cut_off`.
- **Pockets pause their queues.** Plan choice 8 says a cut-off city cannot
  build. Stage C also refuses new constructions in a cut-off region and
  pauses queued units and constructions there until it is joined again, so
  a pocket gets no reinforcements or forts. Nothing queued is lost by being
  cut off.
- **Income is judged after movement,** with recovery and attrition, so a
  region cut off this turn pays nothing this turn. Orders are judged on the
  state the leaders saw.
- **Out of supply in battle uses the start-of-turn status,** the same for
  attack and defense, in assaults and clashes.
- **Found while building stage C:**
  - The engine raises `ValueError` for a build or construction in a region
    cut off at the start of the turn (validation never accepts one), also
    when the region is rejoined during the turn.
  - Attrition never takes more than a unit has: `attrition.strength` is the
    actual loss (units at 1.0 and 0.5 lose 1.5 in all).
  - `build_delayed` with reason `cut_off` is written every turn the item
    waits, whatever its `turns_left`; the `capacity` delay still fires only
    at 0.
  - A region captured by an out-of-supply unit is cut off for its captor at
    once, so it is in the captor's `supply_cut`.
  - Attrition runs before the victory check, so a capital-capture outcome's
    `strength` counts the loser after attrition.
  - The briefing's queue lines still give a ready turn for an item paused in
    a pocket; the `!` mark and the `build_delayed` line say it waits.
  - Under fog, an enemy unit that withers out of sight drops out of the
    enemy's beliefs (as any destroyed unit does), so a careful reader can
    infer it died.
  - Scripted leaders: out-of-supply units in a region break out together,
    walking through own regions toward the nearest supplied one, or
    attacking the adjacent enemy region nearer supply when the odds reach
    0.8 (`BREAKOUT_RATIO`, all strategies), else they hold. Enemy units seen
    or remembered in a cut-off region count as out of supply in their odds.
    A leader heading for the enemy capital (aggressors always, balanced
    leaders when they have the advantage) keeps it first among targets, then
    enemy pockets, then regions whose loss cuts enemy regions off. A turn
    with a breakout counts as a turn with an attack, so the occasional probe
    attack on a stuck front does not follow it. A breakout and
    an attack from supplied land on one region are a single attack, up to
    its capacity.
  - The supply rules appear in the briefing's `rules` as whole numbers when
    they are whole (`supply_attrition` 1), like the economy rules.
  - `Settings.to_dict` writes `supply` whenever it is set; a `Settings` with
    supply and no economy is refused by `from_dict` and `resolve_turn`, and
    the command line never makes one.

## 13. Phase 5 stage A: research, the era calendar and the new entries

Plan choices 1 to 8 and 10 of `docs/phase5-plan.md`, all defaults, approved
2026-12-05. Where the plan and this section differ, this section holds.

**Tech is in play** when the economy and the new `tech` setting are both on
(`uses_tech`, below). Everything in this section happens only then. A game
with tech off, economy off, or begun before phase 5 (its manifest has no
`tech` key) plays exactly as before phase 5: the same `catalog.json`, the
same turn files byte for byte, the same briefing texts and dicts, the same
orders schema and validation. New economy games have tech on unless given
`--no-tech`.

### 13.1 Settings and command line

```python
@dataclass
class Settings:
    ...                           # existing fields unchanged
    tech: bool = False            # phase 5; needs economy
```

- `to_dict` writes `"tech": true` only when on; `from_dict` reads it when
  present. `tech` on with economy off is refused (`ValueError`) by
  `from_dict` and by `resolve_turn`, as supply is (12.1).
- `run` gains `--no-tech`. Without it (and without `--no-economy`) a new game
  has tech on; `--no-economy` turns tech off too. `run` also gains
  `--start-date YYYY-MM` (default `1918-01`) and `--months-per-turn N`
  (default 1, at least 1), which set the existing settings. `resume` reads
  everything from the manifest. The first printed line names "no tech" only
  for an economy game with tech off, as it does for supply.

### 13.2 Catalog

**New dataclasses** in `model.py`:

```python
@dataclass
class TechLevel:
    year: int                     # the level's historical year
    cost: int                     # points, at the level's year
    unit_bonus: float = 0.0       # added to the field's units' combat terms
    production_bonus: float = 0.0 # added to the nation's point income
    factory_max_level: int = 0    # 0 = no change; else the factory's max level

@dataclass
class TechField:
    id: str
    name: str
    levels: list[TechLevel]       # index 0 is level 1

@dataclass
class UnitType:
    ...                           # existing fields unchanged
    requires: dict[str, int] = field(default_factory=dict)  # {field: level}; {} = always
    tech_field: str | None = None # the tech field whose unit_bonus it receives;
                                  # "field" in JSON (a dataclass attribute named
                                  # field would shadow dataclasses.field)

@dataclass
class Catalog:
    ...                           # existing fields unchanged
    tech: dict[str, TechField] = field(default_factory=dict)

    def for_settings(self, settings: Settings) -> "Catalog": ...
```

- `UnitType.to_dict` writes `requires` only when not empty and `field` (from
  `tech_field`) only when set. `Catalog.to_dict` writes `tech` only when not empty, as
  `{"fields": {id: {"name", "levels": [{"year", "cost", and each bonus key
  only when not its default}]}}}`.
- `from_dict` checks: every `requires` key and every `field` names a tech
  field; a required level is from 1 to that field's number of levels; years
  and costs are whole numbers (cost at least 1); bonuses are numbers of 0 or
  more; `factory_max_level` a whole number of 0 or more.
- **Tech rules** (`TECH_RULE_DEFAULTS`, its own dict, read with
  `Catalog.rule`; numbers of 0 or more, validated with `_num`):

| Rule | Default | Meaning |
|---|---|---|
| `tech_early_mult_per_year` | 0.3 | Price rise for each year a level is researched before its year |
| `tech_late_discount_per_year` | 0.1 | Price fall for each year after it |
| `tech_min_price_mult` | 0.5 | The lowest the price can fall to |
| `tech_breakthrough_chance` | 0.5 | Chance a turn of a breakthrough once progress reaches the price |
| `tech_certain_mult` | 1.5 | Progress at this multiple of the price makes it certain |

- **Gating, in one place.** `for_settings(settings)` returns `self` when
  `uses_tech(settings)`, and also when the catalog has no tech content (no
  `tech`, no unit with `requires` or `field`, no tech rule). Otherwise it
  returns a new catalog with every unit type that has a non-empty `requires`
  removed, `requires` and `field` cleared on the rest, `tech` emptied and
  the tech rules removed from `rules`. It is idempotent. The other units,
  terrain, buildings and rules keep their order, so the stripped copy's
  `to_dict` is byte-identical to the phase 4 catalog's.
- **Where it runs.** `runner.create_run` writes `catalog.for_settings(settings)`
  as the run's `catalog.json`. In addition, these entry points apply it to
  the catalog they are given, first thing: `setup.initial_state`,
  `resolve_turn`, `validate_orders`, `build_briefing`, `past_turn_text` and
  `fog.update_beliefs`. So a caller that passes the full default catalog
  with tech off (most tests, `make_fixture.py`) gets exactly phase 4's
  results. (Decided while pinning this section: the alternative, raising on
  a mismatch, would have meant editing most of the existing tests.)

**The data** in `data/catalog.json`. Fields, each with three levels; the
years are 1925, 1933 and 1940 and the costs 300, 600 and 1,000 for every
field:

| Field | Name | Level 1 | Level 2 | Level 3 |
|---|---|---|---|---|
| `armor` | Armor | unlocks `medium_tank` | `unit_bonus` 0.1 | unlocks `heavy_tank` |
| `artillery` | Artillery | unlocks `howitzer` | unlocks `antitank` | unlocks `sp_gun` |
| `industry` | Industry | `production_bonus` 0.1 | `production_bonus` 0.1, `factory_max_level` 3 | `production_bonus` 0.1 |
| `infantry` | Infantry | unlocks `motorized` | unlocks `machinegun` | unlocks `mechanized` |

Unlocks are not stored on the field: a unit type's `requires` says what it
needs. The phase 4 units gain a `field`: `infantry` → `infantry`, `tank` →
`armor`, `artillery` → `artillery`; `cavalry` has none. The new unit types
(`sight` 1 for all; `field` is the field they require):

| id | name | cost | build turns | attack | defense | speed | max | men | oil | steel | terrain_attack | requires |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `motorized` | Motorized infantry | 14 | 1 | 3 | 5 | 2 | 10 | 10 | 1 | 0 | none | infantry 1 |
| `machinegun` | Machine-gun infantry | 16 | 1 | 4 | 7 | 1 | 10 | 10 | 0 | 1 | none | infantry 2 |
| `mechanized` | Mechanized infantry | 24 | 2 | 5 | 8 | 2 | 12 | 10 | 2 | 2 | mountains 0.6 | infantry 3 |
| `medium_tank` | Medium tank | 38 | 3 | 10 | 6 | 2 | 14 | 6 | 3 | 3 | as `tank` | armor 1 |
| `heavy_tank` | Heavy tank | 55 | 4 | 14 | 9 | 2 | 18 | 6 | 4 | 5 | as `tank` | armor 3 |
| `howitzer` | Heavy artillery | 26 | 2 | 10 | 1 | 1 | 6 | 6 | 0 | 2 | none | artillery 1 |
| `antitank` | Anti-tank gun | 20 | 2 | 4 | 9 | 1 | 6 | 6 | 0 | 2 | none | artillery 2 |
| `sp_gun` | Self-propelled gun | 40 | 3 | 12 | 3 | 2 | 8 | 6 | 2 | 3 | forest 0.8, mountains 0.6 | artillery 3 |

"As `tank`" means the same `terrain_attack` record (forest 0.7, hills 0.7,
mountains 0.4, urban 0.6). The anti-tank gun is a stat line only, a cheap
strong defender: combat has no unit-against-unit modifiers, and stage A adds
none.

### 13.3 `frontlines/tech.py` (new)

Pure functions; no randomness. All money is whole numbers: a fraction `x`
from the catalog is used as the percentage `pct(x) = round(x * 100)`.

```python
def uses_tech(settings: Settings) -> bool: ...
    # settings.economy and settings.tech.
def year_of(date: str) -> int: ...
    # The year of a "YYYY-MM" date.
def level_price(catalog: Catalog, field_id: str, level: int, date: str) -> int: ...
    # Points to reach `level` (1-based) at `date`. With y = year_of(date) -
    # the level's year: m = 100 + pct(early) * (-y) when y < 0, else
    # m = max(pct(min_mult), 100 - pct(late) * y); price = ceil(cost * m / 100),
    # computed as (cost * m + 99) // 100.
def next_price(catalog: Catalog, field_id: str, level: int, date: str) -> int | None: ...
    # level_price of level + 1, or None when `level` is the top level.
def unit_bonus(catalog: Catalog, tech: dict[str, TechState] | None, unit_type: str) -> float: ...
    # 1 + the sum of unit_bonus over the levels reached in the unit type's
    # field (1.0 with no field, no tech or level 0).
def production_pct(catalog: Catalog, tech: dict[str, TechState] | None) -> int: ...
    # 100 + the sum over every field of pct(production_bonus) of each level reached.
def factory_max_level(catalog: Catalog, tech: dict[str, TechState] | None) -> int: ...
    # The factory's catalog max_level, raised to the largest
    # factory_max_level among the levels reached.
def requirement_unmet(catalog: Catalog, tech: dict[str, TechState] | None,
                      unit_type: str) -> tuple[str, int] | None: ...
    # The first (field, level), in sorted field order, that the nation lacks
    # for this unit type, or None. No tech counts as level 0 everywhere.
```

Worked prices, cost 300 and year 1925: 1918 → m 310, 930; 1923 → m 160,
480; 1925 → 300; 1928 → m 70, 210; 1935 and later → m 50, 150. Cost 1,000
and year 1940 in 1933: m 310, 3,100. Income: 37 points at industry 1 is
`37 * 110 // 100` = 40. Certain: progress 450 against price 300 is certain
(`450 * 100 >= 300 * 150`), 449 is not.

### 13.4 State and turn file

```python
@dataclass
class TechState:
    level: int = 0
    progress: int = 0             # points gathered towards the next level

@dataclass
class NationState:
    ...                           # existing fields unchanged
    tech: dict[str, TechState] | None = None    # None when tech is not in play
    research: dict[str, int] | None = None      # standing allocation; None when not in play
```

- In the turn file `state.nations[x]` gains `tech` (`{field: {"level",
  "progress"}}`, every catalog field) and `research` (`{field: points}`, only
  fields above 0, `{}` when none), both written only when not None.
  `from_dict` reads them when present; `copy()` copies them.
- `setup.initial_state` with tech in play: every nation gets `tech` with a
  `TechState()` for every catalog field and `research` `{}`.
- `resolve_turn` raises `ValueError` when `uses_tech(settings)` and whether
  the state's nations have `tech` disagree.

### 13.5 Orders

```json
"research": {"armor": 10, "artillery": 0, "industry": 5, "infantry": 0}
```

- The section is optional, and `null` means the same as leaving it out:
  **keep** the standing allocation. When it is an object, it **replaces**
  the allocation: a field it leaves out counts as 0, so `{}` clears it.
  Points are a whole number a turn per field.
- Entries are checked one at a time, in sorted key order; a bad entry is
  rejected with a reason and the rest still form the new allocation.
  Rejected: an unknown field, a value that is not a whole number (`10.0`
  counts as 10, as counts do elsewhere), a negative value, and a value above
  0 for a field already at its top level. A section that is not an object
  or null is rejected whole, and the allocation is kept. So is an object
  whose entries are all rejected (a misspelt field does not stop all
  research); `{}` has no entries, so it still clears. A total above the
  nation's points is allowed: research takes only what is left.
- `ValidOrders` gains `research: dict[str, int] | None = None`: None keeps
  the allocation; a dict is the new allocation, only entries above 0, in
  sorted order.
- A build is rejected when its unit type's `requires` is not met, checked
  right after the unit type is known: "medium_tank needs armor 1 (you have
  armor 0)". The engine raises `ValueError` for such a build (validation
  never accepts one).
- `construct` of a factory may go up to `tech.factory_max_level` of the
  nation, judged on the state the leaders saw.
- **Schema.** `orders_schema(fog, economy=False, tech_fields=())` and
  `tools.tool_specs(fog, economy, tech_fields=())`: with `tech_fields`
  empty, exactly today's schemas. With the catalog's field ids (sorted)
  they add, after `construct`, a required `research` of type
  `["object", "null"]`, whose `properties` are every field as `{"type":
  "integer"}`, all required, `additionalProperties: false`. A strict
  schema cannot hold free keys, and the null lets a constrained reply keep
  the allocation. The leaders get the field ids from `Briefing.static["tech"]`.
  Validation also accepts an object with only some fields (missing count
  as 0).
- Without tech in play, a `research` key is rejected as a whole section
  with a reason, as `construct` is without the economy.
- A missed deadline keeps the allocation: it is state, not an order.

### 13.6 Turn resolution

Changes to section 5, 10.6 and 12.5, tech in play only:

1. **Start of the turn.** The engine computes the **tech multipliers**:
   `{unit id: tech.unit_bonus(...)}` for every unit whose multiplier is not
   1.0, from its own nation's levels in the input state.
2. **Step 1.** For each nation in sorted order: its `order_set` events;
   then, when `research` is not None, the allocation is replaced and a
   `research_set` event written (also when it is unchanged); then builds,
   recon and constructions as before; then **research spending**: each field
   in sorted order with an allocation above 0 and below its top level takes
   `min(allocation, points left)` from `production_points` into its
   `progress`. One `research` event (`nation`, `spent` `{field: points}`,
   only fields that took more than 0) when anything was spent.
3. **Movement and combat.** `run_movement_phase` gains the keyword argument
   `tech_mult: dict[str, float] | None = None`, passed to every battle;
   `resolve_battle` gains the same optional parameter after `out_of_supply`.
   In `_power`, the term of a living unit whose id is in it, attack or
   defense, assault or clash, is multiplied by its value after the river
   factor and before the supply factor. A unit not in it has exactly its
   old term, and with an empty or None map every number is unchanged.
4. **Income.** The nation's point income (regions and factories, after the
   supply rule) becomes `amount * production_pct // 100`, from the levels in
   the state being resolved (a level won this turn counts from next turn).
   The `income` event's `amount` and `nation.income` are that boosted
   number; men, oil and steel are unchanged. The briefing's income forecast
   uses the same rule.
5. **Research (a new step, after income and before victory).**
   `rng = rng_for(seed, <the turn number the movement stream uses>,
   "research")`, made once. For each nation in sorted order, each field in
   sorted order below its top level: `price = next_price(...)` at the
   **input state's date** (the date the leaders saw, which is also the one
   the briefing prices at). When `progress >= price`, draw
   `rng.random()` (only then, so the draws follow that fixed order). A
   breakthrough happens when the draw is below `tech_breakthrough_chance`
   or `progress * 100 >= price * pct(tech_certain_mult)`. On a
   breakthrough: level + 1, progress − price, event `tech_breakthrough`
   (`nation`, `field`, `level`). At most one level per field per turn. A
   field that reaches its top level has its progress set to 0 and its entry
   removed from `research`.
6. **Victory:** unchanged.

Event order with tech in play: step 1 as above per nation, then rail moves,
movement, supply, recovery, attrition, production, construction, `income`,
`tech_breakthrough` events (nations sorted, fields sorted), `game_over`.

New events (section 3.5), tech in play only:

| Type | Fields |
|---|---|
| `research_set` | `nation`, `research` (the new allocation, as in the turn file) |
| `research` | `nation`, `spent` (`{field: points}`, sorted) |
| `tech_breakthrough` | `nation`, `field`, `level` |

### 13.7 Fog

- A nation always knows its own levels, progress and allocation.
- With fog on, each nation's beliefs gain `enemy_tech_min`: `{field:
  {"level", "seen_turn"}}`, sorted, `{}` until something is seen. For every
  enemy unit seen in the new state (`seen_turn` equal to the state's turn),
  each `(field, level)` of its type's `requires` raises that field's entry
  to `level` when higher, with `seen_turn` the state's turn. Entries carry
  over from the previous beliefs forever (levels never fall; `memory_turns`
  does not apply). The key is written only with tech in play.
- `research_set`, `research` and `tech_breakthrough` are shown only to their
  own nation in the briefing's events, fog on or off.

### 13.8 Briefing

`Briefing.static`, only with tech in play (absent otherwise; a briefing with
tech not in play is byte-identical to before phase 5, texts and dicts):

- `tech`: `{"fields": {id: {"name", "levels": [{"year", "cost", bonus keys
  when set}]}}}`, as in the catalog.
- `unit_types[x]` gains `requires` (when not empty) and `field` (when set).
- `rules` gains the five tech rules (defaults filled in); removed otherwise.

`Briefing.situation`, only with tech in play:

- `tech`: `{field: {"level", "progress", "price"}}` for the own nation,
  `price` from `next_price` at the state's date (None at the top level).
- `research`: the own standing allocation (`{}` when none).
- `enemy_tech_min`: with fog on, the own beliefs' `enemy_tech_min`; with fog
  off, the enemy's actual levels as `{field: {"level", "seen_turn"}}` for
  every field above 0, `seen_turn` the state's turn.
- `nations[x]` `income` includes the industry bonus of that nation, as far
  as the briefing may know it (the enemy's at its known minimum industry
  level under fog).

Text, only with tech in play. The budget for the whole phase is **at most
400 more tokens** on a turn-1 briefing (30 regions, geography, fog, memory,
economy and supply on, `local.estimate_prompt_tokens` of the static and
situation texts) than the same briefing with `--no-tech`. Stage A should
leave room for stage B's aviation lines (about 60). The format is the
briefing part's to choose within that, keeping these contents:

- Static: the tech table (field, each level's year, base cost and what it
  gives, unlocks named by unit id); the price and breakthrough rule in one
  line with the numbers from the catalog; that research is a standing
  allocation paid after builds, constructions and recon; the gated unit
  types in UNIT TYPES (a long shared terrain list may be written "as tank").
- Situation: one TECH line with each field's level, progress against its
  current price and allocation (fields with neither may show the level
  alone), and the enemy's known minimums.
- ORDERS FORMAT: the `research` section in one line (null keeps, an object
  replaces, missing fields are 0).
- Last turn's own `tech_breakthrough` and `research_set` events.

If the budget cannot be met with these contents, the briefing part reports
the smallest it reached and what it would cut; the coordinator brings that
to the owner rather than cutting contents.

### 13.9 Scripted leaders

They read only the briefing, and change behaviour only when `static` has
`tech`:

- They set an allocation once, on their first turn, and change it only when
  a field reaches its top level or their plan changes: **balanced** a share
  of its income into industry, then armor; **aggressor** armor and
  infantry, after buying units; **turtle** its spare points into artillery
  and industry.
- They build the best unlocked type of each family (a unit type's `field` in
  `static["unit_types"]`,
  and cavalry on its own) that their points, men, oil and steel allow, and
  never order a build whose `requires` is unmet (scripted games stay at 0
  rejected orders).
- Without `tech` in `static` they behave exactly as before phase 5.

### 13.10 Viewer

From the turn files only: a tech panel per nation (levels, progress and
allocation over the turns, from `state.nations[x].tech` and `research`);
`research_set`, `research` and `tech_breakthrough` in the event log; a glyph
for each new unit type; the legend lists only the types in the run's
`catalog.json`. Under the belief view, the enemy's levels are the belief's
`enemy_tech_min`. Runs without `tech` look exactly as before.

### 13.11 Decisions made while building stage A

- **A missed deadline still pays research.** A nation with no orders this
  turn has its standing allocation paid in step 1, from its points, with no
  `research_set` event (each nation pays from its own pool, so only the
  event order differs).
- **`research` without tech** is rejected whole for any value other than
  null (also `{}`); null is the same as leaving it out. `orders_schema`
  adds `research` only when the economy is on as well as `tech_fields`.
- **Engine checks.** `resolve_turn` raises `ValueError` for research in a
  game without tech, an unknown, negative or non-integer research entry,
  points above 0 for a finished field, a build whose requirement is unmet,
  and a factory above the nation's maximum level.
- **New helpers:** `Catalog.has_tech_content()`, `tech.pct`,
  `orders.building_max_level(catalog, nation, building_id)` (validation and
  the engine share it for the factory limit; `tech.factory_max_level` is 0
  when the catalog has no factory) and `orders.NO_TECH_REASON`. A tech level
  with an unknown key is refused, as buildings are, and a field needs at
  least one level.
- **`resume` prints no "no tech"**, so the first line of an old run is
  unchanged; only `run` names it.
- **Existing tests that read the default catalog directly** (the catalog
  values, the fixture builder, the economy model tests, a fuzz test drawing
  unit kinds) use `load_default_catalog().for_settings(Settings(...))`, and
  `tests/fixtures/catalog_phase4.json` freezes the phase 4 catalog that a
  tech-off run must write.
- **Checked when stage A1 landed:** 24 tech-off scripted games of 60 turns
  (fog and economy in four combinations, seeds 42 and 7), with every turn
  file, `catalog.json`, briefing text and dict and the four orders schemas,
  were byte-identical to the code before phase 5, and so were pre-phase-5
  runs resumed with the new code.
- **Each new unit type's `field` is the field it requires** (the A1 catalog
  had left it out, so armor 2 missed medium and heavy tanks; fixed when A2
  landed).
- **Briefing (A2).** In tech games UNIT TYPES is written one type per line
  with single spaces (the padded table alone would cost about 307 tokens);
  a terrain list equal to an earlier type's is written `as <type>`. The
  RESEARCH table states years and costs once when every field shares them;
  a unit-bonus cell names the units whose `field` matches. The TECH line
  shows a field with no progress and no allocation as its level alone, the
  next price once after the list ("each" when shared), and `top` at the top
  level. The `research` spending event stays in the dict for its own nation
  with no text line. The enemy's income under fog uses its known minimum
  levels. An equal `enemy_tech_min` level keeps its first `seen_turn`.
  Shape recovery for `research` (only with tech fields in the static)
  accepts a list of `{field, points}` or one-key objects, whole-number
  strings and other letter case; an empty list, a field named twice and
  booleans pass through for validation to reject. New helpers:
  `tools.tech_fields_of(static)`, `briefing.TECH_RULES`,
  `local.ollama_tools(fog, economy=False, tech_fields=())`.
- **Measured:** a turn-1 briefing with tech costs 342 more tokens than with
  `--no-tech` (static 302, situation 39), so about 58 are left for stage B.
- **Open: Claude's strict schema.** The structured-outputs docs show type
  arrays such as `["string", "null"]` but do not say whether
  `["object", "null"]` with `properties` is accepted. If a live call refuses
  it, the fallback is `{"anyOf": [<the object>, {"type": "null"}],
  "description": ...}`. Checking needs one paid call, which waits for the
  owner.
- **Scripted leaders (A3).** Each strategy has a plan (`TECH_PLANS`:
  balanced industry 4 / armor 1, aggressor armor 3 / infantry 1, turtle
  artillery 3 / industry 1). The allocation is `TECH_SHARE` (balanced 0.9,
  aggressor 0.7, turtle 0.9) times income, all of it on the first plan
  field until that reaches level 1, then split by weight over the
  unfinished planned fields. Research gets only what builds, recon and
  constructions leave (`TECH_HOLD` is 0: a first version held 20 to 35% of
  income back from builds, took 53% of income into research, cut builds by
  a fifth and constructions by seven-eighths and made turtles collapse
  early; the review and the playtest caught it). In tech games a leader
  never saves up for a type it cannot afford this turn: it takes the best
  unlocked type of the family it can pay for (saving up never completed,
  since research drains the leftovers). The leaders keep no state: they re-send `research` only when
  the standing allocation funds a field the plan does not (or misses one),
  or its total drifts more than 1.6 times from the plan. A family's best
  type is the unlocked one with the highest required level, then the
  dearest; a turtle that knows enemy armor 1 or more puts `antitank` first.
- **Fixed after the review (A5).** An object whose entries are all
  rejected keeps the allocation (it had cleared it). Shape recovery also
  takes a single `{"field", "points"}` object. The viewer's price falls back
  to `TECH_RULE_DEFAULTS` when the catalog leaves a tech rule out. Not
  changed: the viewer rounds a rule's percentage half up where Python rounds
  half to even, which differs only for rules such as 0.125 (none in the
  catalog); `"research": "null"` as a string is rejected whole (the
  allocation is kept anyway).

### 13.12 The research grant (2026-12-08)

Approved by the owner after phase 5, because research paid only from leftover
points hardly produced a level.

- **Rule `research_grant`:** a whole number of 0 or more, 20 in
  `data/catalog.json`. It is in `TECH_RULE_DEFAULTS` with default **0**, so a
  run begun before it existed plays and briefs exactly as it did, and a
  tech-off catalog drops it.
- **Each turn,** in research spending (13.6 step 2, missed turns included),
  every nation gains that many points of progress for nothing, all in one
  field: `tech.grant_field(catalog, tech, research)`. Among the fields below
  their top level it is the one with the largest standing allocation, then
  the most progress (before this turn's spending), then the first id. So a
  nation with no allocation still gets it. With every field finished there is
  no grant.
- **Event:** `research` gains `grant` (`{field: points}`) when there was one.
  It is then written even when `spent` is `{}`.
- **Briefing:** the research rule line gains "Plus 20 free a turn to the field
  you fund most.", only when the rule is above 0 (the key is also left out of
  `static["rules"]` at 0). The phase's token budget goes from 400 to 415, all
  of it used.

## 14. Phase 5 stage B: aviation

Plan choice 9, the default; the owner gave the go-ahead for stage B on
2026-12-05, leaving the stage A decisions as they were. Where
`docs/phase5-plan.md` and this section differ, this section holds.
Everything here happens only with tech in play (13). A tech-off game is
unchanged, and so is a tech game begun in stage A: its `catalog.json` has no
`aviation` field, and every rule below keys off that field being in the
run's catalog.

There are no aircraft on the map. Aviation is a fifth tech field whose
levels improve missions.

### 14.1 Catalog

- A new field `aviation` ("Aviation"), years 1925, 1933 and 1940, costs
  300, 600 and 1,000, like the others. New optional `TechLevel` keys (each
  level's value adds to those below it, like the other bonuses; default 0):
  - `recon_radius_bonus` (int): level 1 has 1.
  - `bomb_missions` (int): level 2 has 1, level 3 has 1 more (2 in all).
  - `bomb_unit_damage` (number): level 3 has 1.0.
- New tech rules in `TECH_RULE_DEFAULTS` (numbers, validated as the others):
  `bomb_cost` 15 and `bomb_range` 3.
- `for_settings` with tech off removes them like every tech rule.
- `tech.py` gains:

```python
def recon_radius(catalog: Catalog, tech: dict[str, TechState] | None) -> int: ...
    # int(rule recon_radius) + the sum of recon_radius_bonus over every field's levels reached.
def bomb_missions(catalog: Catalog, tech: dict[str, TechState] | None) -> int: ...
    # The sum of bomb_missions over the levels reached (0 without aviation).
def bomb_unit_damage(catalog: Catalog, tech: dict[str, TechState] | None) -> float: ...
    # The sum of bomb_unit_damage over the levels reached.
def region_distance(game_map: GameMap, sources: set[str], target: str) -> int | None: ...
    # Fewest neighbour steps from any region in sources to target, over map
    # regions (any owner; peaks and lakes are not regions); 0 when target is
    # in sources; None when unreachable.
```

### 14.2 Orders

```json
"bomb": [{"region": "r17"}]
```

- The section is a list, like `recon`. It exists in the schema only with
  tech in play: `orders_schema` and `tool_specs` add, with `tech_fields`, a
  required `bomb` array of `{"region": string}` objects (all required,
  `additionalProperties: false`) right after `recon` when fog is on, after
  `builds` when fog is off; `[]` means none. It is added only when the
  field ids include `aviation`, so a stage A run keeps its schema; a nation
  without aviation 2 is told so by validation.
- Without tech in play a `bomb` key is rejected as a whole section, as
  `research` is.
- Each item is checked in order: it must be an object with a region id
  string on the map; the nation must have at least one bomb mission
  (`bomb_missions` of its levels, else "bombing needs aviation 2 (you have
  aviation N)"); at most `bomb_missions` items are accepted a turn; the
  region must be owned by the enemy in the state the leader saw; it must be
  at most `bomb_range` steps (`region_distance`) from a region the nation
  owns; a region already accepted this turn is rejected; and `bomb_cost`
  points must be left after builds and recon. Rejected items cost nothing.
  The target need not have a building (under fog the leader may not know):
  the mission is flown and hits nothing.
- `ValidOrders` gains `bomb: list[str]` (region ids, in order, default
  empty). A missed deadline flies nothing.
- Points are spent in step 1 in the order builds, recon, bombing,
  constructions, research; validation checks constructions against the
  points left after bombing too.

### 14.3 Turn resolution

1. **Step 1.** After the nation's recon and before its constructions, each
   accepted mission pays `bomb_cost` and is flown at once, on the state as it
   stands (before movement):
   - **Buildings:** the first building present in the order factory, rail,
     fort loses one level (a level that reaches 0 removes the key; an empty
     region dict is removed from `state.buildings`). A construction under
     way there is not touched.
   - **Units (aviation 3):** each unit in the region owned by the region's
     owner loses `bomb_unit_damage` strength (tenths, as attrition: no more
     than it has). A unit at 0 is destroyed (`unit_destroyed`, `cause`
     `"bombing"`, `region`, `unit_type`, no `tick`), right after the
     `bombing` event.
   - Event `bombing`: `nation` (the bomber), `target` (the region's owner),
     `region`, `building` (kind hit or null), `level` (its new level, 0 when
     removed, or null), `units` (ids that lost strength, sorted, `[]`),
     `strength` (total lost, 1 decimal).
   - The engine raises `ValueError` for a mission validation would refuse.
2. **Recon radius.** A recon mission covers `tech.recon_radius` of the
   nation's levels in the input state. With tech in play the `recon` event
   gains `radius`. `fog.recon_coverage` gains an optional `radius: int |
   None = None` (None: the catalog rule), and `update_beliefs` uses each
   recon event's `radius` when present, so a radius changes nothing in games
   without it.
3. Nothing else changes. Event order in step 1 per nation: `order_set`,
   `research_set`, builds, recon, `bombing` events (each with its
   `unit_destroyed`), constructions, `research`.

### 14.4 Fog

- A `bombing` event is shown to both nations (the bomber and the bombed side
  both know where it fell and what it hit). A `unit_destroyed` with cause
  `bombing` is shown to both as well.
- The bombed nation's `enemy_tech_min` learns from it: aviation at least 2
  for a bombing, at least 3 for a bombing that damaged units (`seen_turn`
  the turn of the state). Recon gives nothing away.
- The bomber's beliefs about the region's buildings update as if the region
  were in sight for buildings only (it sees the result of its own bombing).
  A building belief entry for that region becomes the true buildings there.

### 14.5 Briefing

The budget is the phase's: at most 400 tokens more than `--no-tech` on the
turn-1 briefing of 13.8 (stage A used 342). Contents, tech in play and the
catalog having `aviation`:

- Static: aviation in the RESEARCH table (`recon radius +1 | bombing (1 a
  turn) | 2 a turn, units -1`); one rule for bombing (cost, range, what it
  hits and the order factory, rail, fort); `bomb` in ORDERS FORMAT (one
  line, and the key count).
- `static["rules"]` gains `bomb_cost` and `bomb_range`.
- Situation: nothing new except that the TECH line includes aviation, and
  last turn's events show `bombing` ("Valmark bombed your r07: factory now
  1"; "You bombed r17: rail destroyed"; "...: nothing to hit") and
  `unit_destroyed` with cause `bombing`.

### 14.6 Scripted leaders

- `TECH_PLANS` gain aviation where it fits the strategy (the coordinator
  leaves the exact weights to the part, recorded in 14.8): balanced and
  aggressor fund it after their first field; turtle does not.
- With bomb missions available and points left after builds, they bomb the
  enemy region in range with the best target they know of: a factory first,
  then rail, then a region holding enemy units (aviation 3), never a region
  they believe has nothing; at most one mission a turn unless aviation 3.
- 0 rejected orders, and no change without tech in play.

### 14.7 Viewer

`bombing` in the event log, a bomb mark on the region in the turn it fell
(truth view, and in a nation's belief view when that nation sees the event),
`unit_destroyed` with cause `bombing` as "bombed", and aviation in the tech
panel like any field.

### 14.8 Decisions made while building stage B

- **`radius` on recon events** is written only when the run's catalog has
  the `aviation` field, so stage A runs and tech-off runs are unchanged. It
  comes from the nation's levels in the input state.
- **`bomb` without tech** is rejected whole for any non-null value, also
  `[]` ("there is no bombing in this game; the whole bomb section was
  ignored"); a non-list section is rejected whole. With tech in play but no
  level in the catalog that gives missions, each item gets "there is no
  bombing in this game"; with aviation present, a nation below level 2 gets
  "bombing needs aviation 2 (you have aviation N)", the level read from the
  catalog. Other reasons: "at most N bombing mission(s) a turn; this one was
  not flown", "rN is not an enemy region", "rN is out of range: bombers
  reach N region(s) from your territory", "rN is already being bombed in
  these orders", "not enough production points: a bombing mission costs 15,
  you have N left after builds and recon". The construct points reason is
  unchanged.
- **A unit destroyed by an earlier nation's bombing in step 1** (nations go
  in sorted order) may be named in a later nation's unit orders, which were
  valid on the state its leader saw. The engine skips such an order and
  writes no `order_set` for it; any other unknown unit still raises.
- **The `bombing` event** always has `units` (`[]` below aviation 3) and
  `strength` (0.0 when nothing was damaged). The engine raises for bombing
  without tech, too many missions, a region not the enemy's, out of range, a
  repeat, and an unpaid mission.
- **A stage A run keeps its schema:** `bomb` is added only when the field
  ids include `aviation` (B1 first added it with any tech fields; B2's
  comparison with the stage A code caught it).
- **Briefing (B2).** Everything new keys off the field id `aviation` in the
  catalog, so a stage A run's briefing is unchanged word for word. To fit
  the budget, a briefing with aviation also tightens stage A's wording: the
  research rule ("Research: points a turn per field, kept until replaced,
  paid last. Price: ..."), the RESEARCH heading, the `research` line in
  ORDERS FORMAT ("null keeps your allocation, an object replaces it
  (missing fields 0)"), the UNIT TYPES header ("attack by terrain"), and the
  TECH line's "Enemy at least:" (bombings show levels too). New lines: the
  RESEARCH row `aviation: recon radius +1 | bombing (1 a turn) | 2 a turn,
  units -1`; the rule `Bombing: 15 points a mission, after recon, on an
  enemy region within 3 steps of yours: the first of its factory, rail, fort
  loses a level; its units as RESEARCH says.`; `bomb` in ORDERS FORMAT
  (shared with recon's line under fog). Event lines name regions by id and
  name ("You bombed r17 Oraport: rail destroyed.", "Valmark bombed your r07
  Draawyn: factory now 1.", "...: nothing to hit.").
- **Fog (B2).** The 14.4 levels are read from the catalog
  (`fog.bombing_gates`: the first level with `bomb_missions`, the first with
  `bomb_unit_damage`). "Damaged units" means a non-empty `units`. Two
  bombings in a turn leave the minimum at 2. Only the event's `target`
  learns a minimum. The bomber's corrected building belief is the region's
  buildings at the end of the turn, dropped if nothing is left or the region
  is no longer the enemy's; its `visible` and enemy units are untouched. A
  recon event's `radius` is used for both `recon` and `visible` when it is a
  whole number of 0 or more. New names: `fog.event_radius`,
  `fog.bombing_gates`, `briefing.AVIATION_RULES`, `briefing.AVIATION`,
  `briefing.TECH_PUBLIC_EVENTS`.
- **Measured:** the turn-1 briefing with tech now costs 398 tokens more than
  `--no-tech` (static 358, situation 39), within the 400 budget with 2 to
  spare; a stage A catalog still costs 342.
- **Bombing lines (2026-12-08).** "nothing to hit" is written only when
  neither a building nor a unit was hit; a mission that hit only units reads
  "You bombed r15 Norromark: u20 u21 lost 1.5 strength." The viewer does the
  same.
- **Scripted leaders (B3).** `TECH_PLANS` are balanced industry 4, aviation
  2, armor 1 and aggressor armor 3, aviation 2, infantry 1 (aviation only
  when the catalog has it; turtle none). With aviation in the catalog the
  orders always carry `bomb` (`[]` below aviation 2). Targets: enemy regions
  within `bomb_range` of an own region, a known factory first, then rail,
  then (aviation 3) a region with enemy units seen or remembered; ties go to
  the nearest, then by id; forts and regions believed empty are never
  bombed. Missions are paid from what builds and recon leave, and
  construction budgeting counts them.
- **After the review (B5).** No bugs were found. The bombing rule says
  "after builds" in games without fog (it said "after recon"). Kept as they
  are: the recon rule states the base radius while the RESEARCH row gives
  "+1" (the static text cannot change with levels); bomb rejections echo
  `{"region": ...}` like recon's, though the bombing reasons themselves are
  distinct; scripted leaders skip bombing when short of money, which at
  default prices only happens with less than `bomb_cost` left. **A bomber
  learns which units it hit**: its `bombing` event, shown whole (14.4),
  lists the ids and strength lost even out of sight, and a `unit_destroyed`
  with cause bombing gives the type. Its beliefs (`enemy_units`, `visible`)
  are untouched. It is kept as a damage report.

## 15. Naval step stage A: sea zones, ports, fleets and landings

Plan choices 1 to 7, 9 and 12 of `docs/naval-plan.md`, all defaults, approved
2026-12-08. Where the plan and this section differ, this section holds.

**Navy is in play** when the economy, supply and the new `navy` setting are all
on (`uses_navy`, below). Everything in this section happens only then. A game
with navy off, or begun before this step (its manifest has no `navy` key), plays
exactly as before: the same `map.json` and `catalog.json`, the same turn files
byte for byte, the same briefing texts and dicts, the same orders schema and
validation.

A **ship** is never in `state.units` and a **sea zone** is never in
`map.regions`. A **warship** is a ship whose type has `attack` above 0.

### 15.1 Map

```json
"sea_zones": [
  {"id": "s01", "name": "Gulf of Orn", "neighbors": ["s02", "s07"],
   "coast": ["r03", "r07"], "center": [120.0, 80.0],
   "polygons": [[[0.0, 0.0], [90.0, 0.0], [80.0, 70.0]]]}
]
```

```python
@dataclass
class SeaZone:
    id: str
    name: str
    neighbors: list[str]               # zone ids, sorted
    coast: list[str]                   # region ids on its shore, sorted
    center: tuple[float, float] | None = None
    polygons: list[list[tuple[float, float]]] = field(default_factory=list)

@dataclass
class GameMap:
    ...                                # existing fields unchanged
    sea_zones: dict[str, SeaZone] = field(default_factory=dict)
    def zones_of(self, region_id: str) -> list[str]: ...
        # The zones whose coast has the region, sorted; [] inland.
    def zone_path(self, start: str, goal: str) -> list[str] | None: ...
        # Fewest zone steps, excluding start, ties to the smallest list of ids.
        # [] when equal, None when unknown or unreachable.
```

- `sea_zones` is optional and written only when not empty, as a list sorted by
  id. `center` and `polygons` are optional, for hand-written maps.
  The viewer draws nothing at sea for a zone without `polygons`, ships included.
- `validate()` with zones: ids are `s` and digits and unique, neighbours exist
  and are symmetric with no zone its own neighbour, every `coast` region exists
  and the list is not empty, polygons have at least 3 points, and the zones are
  one connected graph.
- **Generator.** `generate_map(..., navy: bool = False)`. With `navy` and
  `geography` the map gains zones (and, since stage B, islands: 16.1): every random
  draw for zones comes from its own `random.Random(f"mapgen-sea:{seed}:{regions}")`,
  as the deposits do. `navy` without `geography` gives no zones.
  - The zones partition the sea cells joined to the map's edge. A patch of sea
    closed in by land belongs to no zone.
  - Their number is `max(3, min(12, round(regions * 7 / 30)))`, or as many as
    the coast allows. Each zone is contiguous, has a coast, and the zones are
    of comparable size and shore length.
  - Two cells are adjacent by the generator's existing shared-edge threshold,
    for land against sea too. `polygons` are the zone's cells. `center` is
    inside one of them, near the zone's middle.
- **Command line.** `mapgen` writes zones for geography maps.

### 15.2 Settings, catalog and command line

- `Settings.navy: bool = False`, written only when true. `from_dict` and
  `resolve_turn` refuse it without the economy or without supply.
  `frontlines/naval.py` has `uses_navy(settings)`.
- `setup.initial_state` raises `ValueError` for navy on a map without zones, or
  where a nation owns no coastal region.
- A map file may hold zones in a game without navy (`--map` with `--no-navy`):
  everything then ignores them. Code asks `uses_navy` or whether `state.ships`
  is None, never whether the map has zones, and the viewer asks whether the
  turn file's state has `ships`.
- `run` turns navy on when the economy and supply are on and the map has zones.
  `--no-navy` turns it off, and the generated map then has no zones, so the run
  is phase 5's. The first printed line names "no navy" only when the flag was
  given and navy could have been in play. `resume` reads the manifest.

```python
@dataclass
class ShipType:
    id: str
    name: str
    cost: int
    manpower: int
    oil: int
    steel: int
    build_turns: int
    attack: float                      # 0 = not a warship
    max_strength: float
    speed: int                         # zones a turn
    carries: int = 0                   # units it can land
    starting: int = 0                  # how many each nation starts with

@dataclass
class Catalog:
    ...
    ships: dict[str, ShipType] = field(default_factory=dict)

@dataclass
class BuildingType:
    ...
    coastal: bool = False              # only in a region on a zone's coast
```

| id | name | cost | men | oil | steel | build turns | attack | max strength | speed | carries | starting |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `destroyer` | Destroyer | 20 | 4 | 1 | 2 | 2 | 5 | 10 | 2 | 0 | 2 |
| `battleship` | Battleship | 60 | 8 | 3 | 6 | 5 | 14 | 25 | 2 | 0 | 0 |
| `transport` | Transport | 15 | 2 | 1 | 1 | 2 | 0 | 6 | 2 | 2 | 1 |

- New building `port`: cost 30, steel 2, build turns 3, max level 1,
  `on_capture` `keep`, `coastal` true. Oil and steel costs apply only when
  resources are in play, as for units.
- New rules, `NAVAL_RULE_DEFAULTS`, numbers of 0 or more: `landing_attack_mult`
  0.5 and `ship_recovery` 2.0.
- A ship type's id may not be a unit type's id. `to_dict` writes `ships`,
  `coastal`, `carries` and `starting` only when they are not the default.
- `Catalog.for_settings` removes `ships`, every `coastal` building and the naval
  rules when navy is not in play, independently of what it does for tech. So it
  returns `self` only when nothing is to be stripped: a tech game without navy
  now gets a stripped copy of the default catalog, equal to phase 5's
  (`tests/fixtures/catalog_phase5.json`).

### 15.3 State and turn file

```python
@dataclass
class Ship:
    id: str                            # "n1", "n2", ...
    nation: str
    type: str
    zone: str
    strength: float
    order: UnitOrder                   # hold, or move with a zone as target

@dataclass
class GameState:
    ...
    ships: dict[str, Ship] | None = None       # None when navy is not in play
    next_ship_seq: int = 1
```

- The turn file's state gains `ships` (a list by numeric id), `next_ship_seq`
  and `sea_control` (`{zone: nation}`, controlled zones only, sorted), written
  only when `ships` is not None. `sea_control` is always recomputed, never read.
- A queued ship is a `BuildItem` with the ship type's id as `unit_type`.
- `resolve_turn` raises when `uses_navy(settings)` and `ships` disagree.
- **Start.** Each nation gets one `port`, at its coastal city farthest (region
  steps) from the nearest enemy region, ties to a city that is not the capital,
  then the first id; with no coastal city, the same among its coastal regions.
  Its `starting` ships, types in id order, appear in the port's first zone
  that the enemy's starting port does not touch, or its first when it has none.
  Nations in sorted order.

### 15.4 `frontlines/naval.py` (new)

Pure functions, no randomness.

```python
def uses_navy(settings: Settings) -> bool: ...
def is_warship(catalog: Catalog, ship_type: str) -> bool: ...
def has_port(state: GameState, region_id: str) -> bool: ...
def sea_control(state: GameState, catalog: Catalog) -> dict[str, str]: ...
    # zone -> the nation with a warship there while the enemy has none.
def port_zones(state: GameState, game_map: GameMap, nation_id: str) -> set[str]: ...
    # Zones touching a region the nation owns that has a port.
def plan_landing(...) -> ...: ...
    # The one matching of a landing unit to a transport (15.5), shared by
    # validation and the engine. Its signature is the engine part's to choose,
    # and is recorded in 15.10.
```

`supply.connected`, `cut_off`, `cut_off_all` and `out_of_supply_units` gain an
optional `catalog: Catalog | None = None` at the end. With `state.ships` None
they are unchanged. With ships they need the catalog (`ValueError` without it).

### 15.5 Orders

```json
"fleet": [{"ship_ids": ["n1", "n2"], "action": "move", "target": "s03"}],
"unit_orders": [{"unit_ids": ["u4", "u9"], "action": "land", "target": "r17"}],
"builds": [{"unit_type": "destroyer", "region": "r05", "count": 1}]
```

- **`fleet`** has the shape and the checks of `unit_orders`, with ships and
  zones; its actions are `move` and `hold`. Orders are standing, also across a
  missed turn. `ValidOrders` gains `fleet: dict[str, UnitOrder]`.
- **Builds.** A ship type is built in a region the nation owns that has a port
  (it need not be a city) and is not cut off. Points, men, oil and steel are
  checked in order with the units. The unit cap never counts ships.
- **`construct`** of a `coastal` building inland is rejected: "r05 is not on
  the coast".
- **`land`** is one-shot: it is never a standing order, and the unit's standing
  order becomes `hold`. `ValidOrders` gains
  `landings: dict[str, tuple[str, str, str]]`: unit id → (target region, ship
  id, zone). A unit with a landing has no entry in `unit_orders`, and a later
  order for the same unit replaces an earlier one, as today. After all unit
  orders are read, landings are matched in unit id order, on the state the
  leader saw. A landing is rejected, with a reason naming what is missing, when:
  - the target is unknown, is the unit's own region, or has no coast on a zone;
  - the target is a capital the nation does not own ("a capital cannot be
    landed on; take it by land");
  - the unit is not in a region its nation owns that has a port;
  - no transport fits. A transport fits when it is in a zone touching the unit's
    port, has a free place (`carries`), and can reach a zone on the target's
    coast within its `speed`. That zone is the one fewest steps away, then the
    first id. A transport that already has passengers keeps its zone, so it fits
    only targets on that zone's coast. Transports with passengers are tried
    first, then the rest, each in ship id order.
- The target may be the nation's own region: the transport then ferries the unit.
- A transport with passengers sails to its landing zone whatever `fleet` says,
  and then holds there. Escorts are the leader's to send.
- **Schema.** `orders_schema` and `tool_specs` gain `navy: bool = False`. With
  it, `action` also allows `land`, and a required `fleet` follows `unit_orders`.
  Without navy a `fleet` section is rejected whole, as `research` is without
  tech, and a `land` order is rejected item by item.
- A missed deadline lands nothing.

### 15.6 Turn resolution

Changes to section 5, 10.6, 12.5, 13.6 and 14.3, navy in play only.

1. **Step 1.** After a nation's `order_set` events: its fleet orders, one
   `fleet_order_set` per distinct order, then its landing units' orders become
   `hold` (no event). Bombing hits the first of factory, rail, **port**, fort.
2. **Naval phase (new, after rail moves and before movement),**
   `engine/naval_phase.py`, randomness only from
   `rng_for(seed, <the turn number the movement stream uses>, "naval")`:
   1. **Ships move.** Each ship with a `move` order goes up to `speed` zones
      along `zone_path`. Every ship moves at once and nothing stops one on the
      way. A ship that reaches its target holds.
   2. **Battles,** zones in id order, wherever both nations have ships and at
      least one has a warship there. A side's **line** is its warships, or its
      transports when it has no warship. Each round, as on land
      (`battle_rounds`, `random_spread`, `damage_scale`, `break_threshold`,
      tenths of strength): a side's power is the sum over its line of
      `attack * strength / max_strength`, and the damage falls on the other
      line as `combat._apply_damage` spreads it. The nation whose id sorts
      first draws first. Transports behind warships are not hit. A side whose
      line broke while the other's did not has lost. Both or neither broken is
      a draw, and both stay.
   3. **Retreat.** All surviving ships of the loser, transports included, go to
      one neighbouring zone with no enemy ship, the one fewest steps from a zone
      of `port_zones`, then the first id, and hold. With no such zone they are
      sunk (`no_retreat`).
   4. **Landings.** A landing goes ahead when its ship is alive, stands in its
      landing zone without having retreated this turn, no enemy warship is in
      that zone, and the unit's region is still the nation's and still has a
      port. Otherwise it is cancelled and the unit holds where it is. A unit
      that a bombing killed in step 1 is dropped from its landing without an
      error (as 14.8 does for orders); a landing left with no unit writes no
      event, but its ship still sails.
3. **Movement and combat.** `run_movement_phase` gains the keyword
   `landings: dict[str, str] | None = None` (unit id → target). In tick 1 such a
   unit's intent is its target, whatever the map's neighbours say. It takes no
   part in clashes, is never a river crosser, and moves no further this turn. On
   an own region it is a friendly move, with the usual capacity. Otherwise it is
   part of the assault on that region with any units attacking by land: its port
   counts as one origin for the flank bonus, and its own term is multiplied by
   `landing_attack_mult` (a new optional parameter of `resolve_battle`,
   `landing: frozenset[str] = frozenset()`, applied where the river factor is).
   A landing that is beaten off leaves its units in their port region.
4. **Supply.** `connected` starts from the capital's land group as before, then
   repeats until nothing is added: the **open sea** is every zone the enemy does
   not control that is reached, through such zones, from a zone touching a port
   in a region already connected. An own region not yet connected joins, with
   its whole land group, when it touches an open zone and either has a port or
   the nation has a transport in that zone. A nation without its capital has
   nothing connected, as before.
5. **Ship recovery,** right after attrition: a ship that did not fight and is in
   one of its nation's `port_zones` regains `ship_recovery`, up to its maximum.
   It costs nothing and has no event.
6. **Production.** A finished ship appears in the first of its region's zones
   (`ship_built`), with no capacity limit. A captured or cut-off region loses or
   delays it like a unit. Losing the port alone does not stop a ship already
   paid for. `build_started`, `build_delayed` and `build_lost` are written for
   ships too, with the ship type's id as `unit_type`, so every reader of queue
   items and of those events looks a type up in `units`, then in `ships`.
7. **Supply again.** A ship or port finished in step 6 can open or close the
   sea. The rest of this turn (income included) keeps the supply found after
   movement, but any change is reported now, by a second set of `supply_cut` and
   `supply_restored` events after `construction_done` and before `income`.

| Event | Fields |
|---|---|
| `fleet_order_set` | `nation`, `ships`, `order` |
| `ship_move` | `nation`, `ships`, `from`, `to` (one per nation and distinct from and to, by first ship id) |
| `sea_battle` | `zone`, `ships` (`{nation: ids}`), `rounds`, `winner` (nation or null), `losses` (as in `battle`) |
| `ship_sunk` | `ship`, `nation`, `ship_type`, `zone`, `cause` (`combat`, `no_retreat`) |
| `ship_retreat` | `nation`, `ships`, `from`, `to` |
| `landing` | `nation`, `units`, `from`, `to`, `zone`, `ship` |
| `landing_cancelled` | `nation`, `units`, `from`, `to`, `zone`, `ship`, `reason` (`transport_sunk`, `driven_off`, `contested`, `no_port`) |
| `ship_built` | `nation`, `ship`, `ship_type`, `region`, `zone` |

Order: `ship_move` (nations sorted); each battle followed by its `ship_sunk`
and `ship_retreat`; `landing` and `landing_cancelled` by nation, then first unit
id; then the movement events. A `battle` with landing units gains
`landing_units` (ids). Their `move` events are ordinary ones, from the port to
the target.

### 15.7 Fog

- A nation sees a zone where it has a ship, and the zones of `port_zones`, and a
  zone it sent recon to, and for that turn a zone where it fought a sea battle,
  even if it fell back or was sunk. (It does not see where a beaten enemy went.) `recon` items may name a zone (`{"region": "s03"}`),
  at the same cost and within the same limit. It shows that zone alone.
- Beliefs gain `visible_zones` (sorted) and `enemy_ships`
  (`{"id", "type", "zone", "strength", "seen_turn"}`), kept and dropped by the
  rules of 7.5, with `ship_sunk` in place of `unit_destroyed`. Written only with
  navy in play.
- Events for a nation: its own always; `sea_battle`, with its `ship_sunk` and
  `ship_retreat`, to both sides; an enemy `landing` when it was an assault on
  the nation's region (with fog on, a ferry between the enemy's own regions
  stays hidden); an enemy `ship_move` or
  `ship_built` only when the zone it ended in is visible in the new state. The
  enemy's `fleet_order_set` and `landing_cancelled` are never shown.
- Supply status stays public (12.6), though it can hint at a hidden fleet.
- An enemy port is a building, known as 10.7 says.

### 15.8 Briefing

Budget: at most **700 more tokens** than `--no-navy` on the turn-1 briefing of
13.8, for stages A and B together (raised from 500 on 2026-12-09, when stage A
used 421 to 496). The format is
the briefing part's to choose, with these contents, only with navy in play:

- `static`: `sea_zones` (id, name, neighbours, coast), `ship_types`, the naval
  rules, `navy: true`, and `port` with its `coastal` flag.
- `situation`: `my_ships`, `enemy_ships` (under fog from the beliefs, with
  `seen_turn`), `sea_control` as far as the nation can see, `visible_zones`
  under fog, and its ports.
- Text: the zones with their coasts; the ship types; the rules of movement,
  battle, control, landing and sea supply in a few lines; one line per zone
  that holds something known; the `fleet` section and the `land` action in
  ORDERS FORMAT; last turn's events.
- The bombing rule line names the port only with navy in play.
- `submit_orders` shape recovery handles `fleet` as it does `unit_orders`.

If the contents cannot fit, the part reports the smallest it reached and what it
would cut.

### 15.9 Scripted leaders and viewer

- **Scripted leaders** read only the briefing and change only when `static` has
  `navy`. The aggressor lands behind the front when a weakly held coast is in
  reach and keeps the transport there while the beachhead needs it. Balanced
  guards its port's zones and lands when it has the advantage. The turtle keeps
  its fleet at home. All replace lost transports and destroyers when they can
  afford to without starving the front, and send escorts with a landing. 0
  rejected orders.
- **Viewer,** from the run files only: zone borders in the water, tinted by
  `sea_control`; a fleet marker per nation and zone with its ship counts; port
  marks; an arrow from port to target for each landing; the new events in the
  log; ships and zones in the details panel and the legend; and the belief view
  of the sea. Runs without zones look exactly as before.

### 15.10 Decisions made while building stage A

- **Sea zones (A1).** Zones grow from seeds spaced around the coast, the
  lightest zone next, by weight: its share of the sea's area plus its share of
  the shore. Then up to 6 relaxation rounds. Ids are numbered by angle round the
  land. Were the sea at the map's edge ever split, only its largest piece would
  be zoned (never seen). A bad set of zones raises instead of retrying, because
  a retry would change the land. `validate()` also refuses a neighbour or a
  coast region listed twice and an empty name.
- **Measured (A1),** seeds 1 to 40 at 30 regions: always 7 zones; a zone has 1
  to 14 coast regions (median 4); the largest zone is 1.5 to 3.6 times the
  smallest. With the other sizes tried (8, 12, 20, 60 and 120 regions), every
  nation had a coastal city. The sea is mostly one cell deep, so zones read as
  stretches of coast. An inland sea closed in by land has no zone, and a region
  that touches only that one counts as inland.
- **Signatures (A2).** `naval.plan_landing(state, game_map, catalog, nation_id,
  wanted: dict[unit, target])` returns `({unit: (target, ship, zone)}, {unit:
  reason})`. Planning the accepted units alone gives the same plan, which the
  engine relies on. Also `naval.landing_target_problem`, `is_transport`
  (`carries` above 0), `is_coastal`, `PORT`, `Landing`;
  `engine.naval_phase.run_naval_phase(state, game_map, catalog, rng, landings)
  -> (events, {unit: target} going ahead, ids of ships that fought)`;
  `setup.starting_port`; `Catalog.buildable(id)` (units, then ships);
  `GameState.ships_in`, `ships_of`, `new_ship`; `model.ship_sort_key`.
- **State and setup (A2).** `sea_control` is stored on the state as `cut_off`
  is, and no rule reads it. Setup also refuses a catalog without `port`.
- **Sea battles (A2).** A side without warships fights with all its ships.
  `sea_battle.ships` lists every ship in the zone, and all of them count as
  having fought. `losses` leaves out `no_retreat` sinkings. Each zone's retreat
  is made before the next zone fights. A nation without a port retreats to the
  first free neighbouring zone. Ship recovery uses the ports as they stand
  after movement and does not ask for supply.
- **Landings (A2).** Cancel reasons are tested in the order `transport_sunk`,
  `driven_off`, `contested`, `no_port`. One event per port, target and ship.
  Landers and land attackers from the same region are one origin. A fleet order
  for a transport with passengers is accepted and has its event, but the
  landing decides where it goes.
- **Orders (A2).** The port of a ship build and the landing plan are judged on
  the input state: if a bombing destroys the port in step 1, the ship is still
  built and the landing is cancelled (`no_port`). A bad target rejects the item
  once; a failed match is rejected per unit and leaves an earlier order for that
  unit in the same orders in force. A ship build checks ownership before the
  port, so an enemy port is not given away. Without navy, `land` gets the old
  "action must be..." reason.
- **Fog (A3).** A place out of sight in an enemy event is null:
  `ship_retreat.to`, `ship_move.from`, `ship_built.region`. The `recon` event of
  a zone never has `radius`. `enemy_ships` is one list for seen and remembered
  ships, told apart by `seen_turn`. `visible_zones` is every zone with fog off.
  Ship ids come from one counter for both nations, as unit ids do, so a gap
  hints at an enemy build. New: `fog.visible_zones(state, game_map, nation_id,
  recon_targets)`.
- **Briefing (A3).** `static` gains `navy`, `ship_types`, `sea_zones` (`{id:
  {name, neighbors, coast}}`), `buildings["port"]["coastal"]` and the two rules.
  `situation` gains `my_ships`, `enemy_ships`, `sea_control` (zones in view),
  `visible_zones` and `ports`: for each own port `region`, `zones`, `units` (own
  units there), `places` (free places on transports beside it), `reach` (zones
  they can reach this turn) and `targets` (`{enemy coast region: the zone the
  transport will sail to}`, so the zone to escort to). When not every one of
  those transports can reach every target, `room` (`{target: places}`, only
  then) holds the places of those that can, for the targets it is fewer for,
  and the port's line says `(at most 2, escort s04)` there (2026-12-26; before,
  the line offered all `places` on every coast). A zone in `recon_report`
  is `{"target", "regions": [], "units": [], "ships": [ids]}`. Own
  `fleet_order_set` events have no text line. New: `tool_specs(..., navy=False)`,
  `ollama_tools(..., navy=False)`, `tools.navy_of(static)`.
- **Measured (A3):** navy adds 446 tokens to the turn-1 briefing on seed 42, and
  421 to 496 over seeds 1 to 60. That is inside the 500 and misses the aim of
  400, so stage B needs cuts (zone names are about 40 tokens) or a bigger
  budget. In navy games BUILDINGS, TERRAIN and MAP are written more tightly.
- **Local model (A3):** `qwen3.5:9b` moves its fleet with valid orders but gave
  no `land` order and built no ship in any sample, also after two rewordings.
- **Scripted leaders (A4).** `SEA_STYLES` in `leaders/scripted.py` has each
  strategy's numbers and the module docstring the plan. They draw nothing at
  random for the sea and remember nothing between turns. An assault takes at
  least 2 units, escorts and a beach in sight, so under fog they fly recon over
  it the turn before. The turtle never lands. They never land on the capital's
  region (no one can) but guard against a landing beside their own. Ships are
  bought from what the units leave; only a leader that lands, with 12 units and
  no weaker army, may buy one missing ship first, for at most half its points.
  With navy, the aggressor and balanced keep at least 2 units in the capital
  (A7: raids on a garrison of one ended wars in their first turns).
- **Viewer (A5).** Everything naval is drawn only when the turn's state has
  `ships`. The `move` events of units that land are not drawn or listed, since the
  `landing` events (one per ship) already say it. In a belief view the event log
  still tells the true story, as on land.

## 16. Naval step stage B: islands, port income, blockade, bombardment, naval technology

Plan choices 8, 10 and 11 of `docs/naval-plan.md`, all defaults, approved
2026-12-08; the handoff is section 4 of that plan. Where the plan and this
section differ, this section holds. Everything here happens only with navy in
play (15), and every rule keys off data in the run's own `map.json` and
`catalog.json`, with neutral defaults in code. So a game with navy off is
phase 5's byte for byte (`tools/naval/baseline.py`), and a game begun in stage
A (no islands on its map, no `income` on its port, no `bombard` on its ships,
no `naval` field) resumes, briefs and views exactly as before.

An **island** is a region with no neighbours (`Region.neighbors` empty). Only a
map with sea zones may have one.

### 16.1 Map and generator

- **`validate()`.** Without zones, unchanged: the land must be one connected
  graph and no region may lack neighbours. With zones, the land need not be
  connected: the graph of regions (by `neighbors`), zones (by `neighbors`) and
  the links between a zone and each region of its `coast` must be one connected
  graph. `validate()` refuses a capital that is an island; the generator also
  never makes an island a city.
- `GameMap.is_island(region_id) -> bool` and `GameMap.islands() -> list[str]`
  (sorted).
- **Generator.** With `navy` and `geography`, `generate_map(seed, n, ...)` makes
  `k = island_count(n)` islands, `k/2` for each nation:
  `island_count(n)` is 0 for n below 12, 2 for 12 to 23 and 4 from 24 on. It
  is a module function so a playtest arm can replace it. Then:
  1. The **mainland** is exactly the map `generate_map(seed, n - k,
     geography=True, economy=economy)` gives (land, ids, names, terrain,
     rivers, features, cities, capitals, the split, resources, deposits), drawn
     with the same random strings. With `k` 0 the map is stage A's.
  2. The **islands** are drawn from their own
     `random.Random(f"mapgen-isle:{seed}:{n}")`, on cells of the sea joined to
     the map's edge. An island's polygon is its cell scaled by 0.6 about the
     cell's centroid (so it touches neither the land nor the frame), its
     `center` that centroid. No two island cells are neighbours. A nation's
     islands are nearer (centre to nearest region centre) to its own regions
     than to the enemy's. The rest of the choice (deep water first, spacing)
     is the part's, recorded in 16.10.
  3. Island regions get the next ids after the mainland's (same format), names
     unused anywhere on the map, terrain from the generator's elevation and
     moisture fields at the centre as for any region (never mountains), no
     city, the capacity and `production` of an ordinary non-city region, and
     with economy `manpower` 1 and **one deposit**: a nation's first island
     (by id) 1 oil, its second 1 steel. With `k` 4 on 30 regions each nation
     then has as many deposits as on the 30-region map without navy.
  4. The **zones** are made as in 15.1 from `mapgen-sea`, with island cells
     still counted as sea cells of their zone. An island is on the coast of
     its cell's zone and of the zone of every sea cell next to its cell.
  5. If islands cannot be placed, the attempt fails and the next attempt
     string is used (as for any failed attempt).
- `mapgen` on the command line writes islands whenever it writes zones.
- **Setup.** `setup.initial_state` raises `ValueError` ("this map has islands;
  it needs navy") for a map with islands when navy is not in play. No starting
  unit goes on an island (`default_placements` skips islands; a map's own
  `starting_units` may still place one). `starting_port` never picks an island.

### 16.2 Islands in the rules

- **Supply** (15.6 step 4, amended for islands only): an own island that is not
  yet connected joins when it touches an open zone; it needs no port and no
  transport. Everything else in 15.6 step 4 is unchanged. So an island is in
  supply unless the enemy controls every zone that joins it to a supplied port.
  (Without this, a port-less island would be cut off from turn 1, earn nothing
  and never finish a port, since a cut-off region's construction waits: 12.5.)
- **Movement.** Nothing reaches an island or leaves it by land. A unit reaches
  one only by `land` (15.5), and leaves only by `land` from a port built on it.
  A beaten defender on an island has nowhere to go and is destroyed
  (`no_retreat`), as anywhere without a retreat.
- **Region steps.** `tech.region_distance`, recon coverage, sight by
  neighbours and the scripted leaders' land paths count only land steps: an
  island is out of bombing range of every other region and of no region's
  recon radius, and sees only itself. A recon mission aimed at an island shows
  that island. Nothing that measures land steps may raise for an island: it
  gets None or "unreachable".
- The turn-0 state is computed as for any region: an island beside an enemy
  fleet may start cut off.

### 16.3 Catalog

```python
@dataclass
class BuildingType:
    ...
    income: int = 0                    # points a turn per level, navy in play

@dataclass
class ShipType:
    ...
    bombard: float = 0.0               # power added to a coastal land battle
    requires: dict[str, int] | None = None   # tech levels needed to build it

@dataclass
class TechLevel:
    ...
    ship_speed_bonus: int = 0          # added to every ship's speed
    landing_attack_bonus: float = 0.0  # added to landing_attack_mult
```

- `port` gains `income` 3. `battleship` gains `bombard` 6.0.
- New ship type `cruiser` (Cruiser): cost 35, men 6, oil 2, steel 4, build
  turns 3, attack 9, max strength 16, speed 2, carries 0, starting 0,
  `requires` `{"naval": 1}`, bombard 0.
- New rule in `NAVAL_RULE_DEFAULTS`: `bombard_max_ships` 2 (a whole number of 0
  or more). It matters only where some ship has `bombard` above 0.
- New tech field `naval` ("Naval"), years 1925, 1933 and 1940, costs 300, 600
  and 1,000: level 1 nothing but the cruiser (unlocked by its `requires`),
  level 2 `ship_speed_bonus` 1, level 3 `landing_attack_bonus` 0.25 (landings
  attack at x0.75).
- `to_dict` writes each new key only when it is not its default. `from_dict`
  validates them as their neighbours are validated (a ship's `requires` as a
  unit's: known field, level in range).
- `Catalog.for_settings`: with navy not in play the `naval` field goes with the
  ships, and `bombard_max_ships` with the naval rules; with tech not in play
  every ship with `requires` goes, the `naval` field goes with the others, and
  `requires` is cleared on the rest, as for units. A tech game without navy is
  still `tests/fixtures/catalog_phase5.json`; a navy game without tech has no
  cruiser.
- `tech.py` gains:

```python
def ship_speed(catalog: Catalog, tech: dict[str, TechState] | None, ship_type: str) -> int: ...
    # catalog.ships[ship_type].speed + the sum of ship_speed_bonus over the levels reached.
def landing_mult(catalog: Catalog, tech: dict[str, TechState] | None) -> float: ...
    # rule landing_attack_mult + the sum of landing_attack_bonus over the levels reached.
def ship_requirement_unmet(catalog: Catalog, tech: dict[str, TechState] | None,
                           ship_type: str) -> tuple[str, int] | None: ...
    # As requirement_unmet, for a ship type.
```

  Every reader of a ship's speed uses `ship_speed` with its nation's levels in
  the state the reader works on: the naval phase's moves, `plan_landing`
  (validation and engine alike), the briefing's `reach` and `targets`, and the
  scripted leaders. With no tech it is the catalog speed.

### 16.4 Orders

- A ship build of a type with `requires` the nation lacks is rejected as a unit
  build is: "cruiser needs naval 1 (you have naval 0)".
- The `naval` field joins `research` like any field (the schema lists the
  catalog's field ids).
- Nothing else changes: there is no bombardment or blockade order. Bombardment
  comes from where battleships stand; blockade from where warships stand.

### 16.5 Port income and blockade

- `naval.blockaded(state, game_map, catalog, region_id) -> bool`: the region
  has a port, and every zone it touches is controlled by a nation other than
  the region's owner. `naval.blockaded_ports(state, game_map, catalog) ->
  dict[str, list[str]]`: each nation's blockaded port regions, sorted, every
  nation in `state.nations` present (sorted).
- **Supply.** A blockaded port passes no supply. This already follows from
  15.6 step 4 (its zones are all closed to its owner), so it is a test, not a
  second rule.
- **Income** (12.5 step 8): each held region not cut off after movement adds
  the sum over its buildings of `income * level`, except a blockaded port,
  which adds nothing. Blockade is judged on sea control after the naval phase,
  the same sea the supply after movement uses (a ship built in production
  does not change this turn's income). The points join the factories' before
  the industry bonus. The `income` event gains `ports` (the points they added,
  before the bonus) and `blockaded` (the nation's blockaded port regions,
  sorted, `[]` when none), both only when some building type in the catalog has
  `income` above 0.
- The turn file's state gains nothing: the briefing and the viewer work
  blockade out from `sea_control`, buildings and the map, with the same rule.

### 16.6 Shore bombardment

- A ship **can bombard** a battle when its type has `bombard` above 0, its
  nation is a side of the battle, its zone (after the naval phase) has the
  battle's region on its coast, no enemy warship is in that zone, and it did
  not retreat or bombard earlier this turn.
- Only **assaults** are bombarded (a battle for a region), never clashes. For
  each side, the ships that can bombard, strongest first (strength), then by
  ship id, up to `bombard_max_ships`, each add `bombard * strength /
  max_strength` to the side's power in every round of that battle, after the
  flank, terrain and fort multipliers and before the random factor. Supply,
  tech and landings do not touch it. Bombarding ships take no damage and are
  not "having fought" for ship recovery.
- A ship bombards at most once a turn: in the first battle, in the order the
  movement phase resolves them, that it can bombard.
- `resolve_battle` gains the optional keyword `bombard: dict[str, float] | None
  = None` (nation id → power added to that side each round). With it None or
  empty every float is what it was.
- The `battle` event gains `bombard` (`{nation: [ship ids]}`, nations with
  ships only), written only when some ship bombarded.

### 16.7 Naval technology in the engine

- **L2 speed:** ships move `ship_speed` zones (15.6 step 2.1), from the
  nation's levels in the input state.
- **L3 landings:** a landing unit's term is multiplied by its nation's
  `landing_mult` instead of the bare rule. `resolve_battle` gains the optional
  keyword `landing_factor: dict[str, float] | None = None` (nation id → factor
  for that nation's units in `landing`; a nation not in it uses the rule), so
  the pinned `landing` parameter keeps its meaning.
- Research, prices, the grant and breakthroughs treat `naval` as any field.

### 16.8 Fog and briefing

- **Fog.** An island is a region like any other for sight, memory and recon
  (with 16.2's land-step counting). A `battle` event's `bombard` is shown with
  the battle; seeing it does not reveal the ships' zone. The `income` event
  stays the nation's own. Blockade of the enemy's ports is known only as far
  as the nation sees the sea.
- **Briefing,** navy in play, contents (the format is the part's):
  - Static: islands marked in the map text (an island has no land
    neighbours, and its zones); the island rules in a line (supply by open
    sea, reached and left only by sea, a port is the way off); the cruiser and
    `bombard` in the ship types; port income and blockade in a line;
    bombardment in a line; the `naval` row in RESEARCH ("cruiser | ships +1
    zone | landings x0.75"); `static["rules"]` gains `bombard_max_ships`;
    `static["buildings"]["port"]` gains `income`; `static["ship_types"]` gain
    `bombard` and `requires`; `static["islands"]` (sorted ids).
  - Situation: each own port says when it is blockaded; enemy ports seen
    blockaded by the nation's own fleet are named; `my_ships` and the
    briefing's `reach` and `targets` use `ship_speed`; last turn's events
    show a battle's bombardment ("2 battleships bombarded") and the income
    line's port points and blockaded ports.
  - Each piece appears only when its data is in the catalog or map (an island,
    a port with income, a ship with bombard, the `naval` field), so a stage A
    run's briefing is unchanged word for word.
- **Budget.** At most 700 more tokens than `--no-navy` on the turn-1 briefing,
  for stages A and B together (15.8). The two arms no longer share land (the
  navy map has `k` islands and `n - k` mainland regions), so it is measured
  with the same seed and the same `--regions`, which gives the same number of
  regions, over seeds 1 to 60; the part also reports what stage B alone adds
  (the same map with a stage A catalog and without islands, i.e. `k` 0).

### 16.9 Scripted leaders, viewer and playtest

- **Scripted leaders** (only when the briefing has the data): the aggressor
  and balanced land on weakly held enemy islands as on any coast, and take
  back their own; nobody leaves units idle in expectation of a land path to an
  island. A leader whose warships outnumber the enemy's in sight moves them to
  blockade an enemy port when the land war can spare them (balanced and
  aggressor). Battleships are bought by the leaders that land, once they can
  afford one without starving the front, and are sent to a zone beside the
  coming landing or the coastal battle that matters most. `TECH_PLANS` gain
  `naval` where it fits (part's choice, recorded); the turtle keeps its fleet
  home. They keep `SEA_GARRISON`. 0 rejected orders.
- **Viewer:** islands drawn as land (they are regions with polygons); a
  blockaded port marked; a battle's bombardment in the log and as a mark from
  the zone to the region; cruisers in fleet markers and the details panel;
  `naval` in the tech panel like any field; the income line's port points.
  Stage A runs look exactly as before.
- **Playtest** (`tools/naval`): the 9 pairs, seeds 42 and 7, and the wide set
  (101-160, 201-260), 60 turns, navy against `--no-navy`, compared with stage
  A's navy numbers (298 of 1080 decided, 43 ended by turn 10, 2 by turn 5,
  34.6 captures). Each new rule can be switched off by data in `arms.py` for
  attribution: island count 0 (`island_count`), port `income` 0, `bombard` 0,
  no `naval` field. With all four off a navy game is stage A's. New metrics:
  islands taken (and held 3 turns later), port-turns blockaded, bombardments
  (battles and ship-shots), battleships and cruisers built, naval levels
  reached and the turn each was first reached.

### 16.10 Decisions made while building stage B

(Filled in by the parts.)

**B1, islands (map and generator).** The mainland of a navy map with islands is
drawn under the attempt strings of the `n - k` map (`mapgen-geo:{seed}:{n-k}`,
deposits `mapgen-eco:{seed}:{n-k}`), so it is that map exactly; the zones use
`mapgen-sea:{seed}:{n}` and the zone count of `n`, the islands `mapgen-isle:{seed}:{n}`.
If islands fail on an attempt (or the joined map does not validate) the next
mainland attempt string is used, so that map's mainland is then a later attempt
of the `n - k` map. Cells: the sea joined to the edge, each given a tier: 0 a
cell not touching land, not on the map's edge and within two cells of land
(`ISLAND_NEAR_RING`); 1 any other cell not touching land; 2 a cell touching
land. Nations take turns (first nation in the map's list first), each taking its
next island from its lowest non-empty tier among the cells nearer its own
regions than the enemy's and not next to a chosen cell; the very first island is
a random cell of its tier, every later one the cell farthest from all chosen
islands (ties to the lower cell index). Terrain: an island is hills when the
elevation at its centre reaches the mainland's hills cut (the elevation of the
mainland region ranked `round(0.08 m) + round(0.22 m)` by elevation, `m` the
mainland's size), otherwise forest when the moisture reaches that of the
mainland region ranked `round(0.28 m)` by moisture, otherwise plains. Its
production is a draw in the terrain's range from the island generator (so the
two nations' island production is not equalised). Ids use the mainland's digit
width; with `n` from 100 to 103 an island is `r100` after `r97`, which sorts
before it as text. `default_force_size` ignores the capacity of islands, so
both nations still start with equal forces.

**B2, catalog.** `ShipType.requires` is None by default; an empty object reads
as None, and `to_dict` writes it only when it names a field. `income` and
`ship_speed_bonus` are whole numbers of 0 or more, `bombard` and
`landing_attack_bonus` numbers of 0 or more, `bombard_max_ships` a whole
number (all `ValueError` otherwise). The naval field is the one with id
`naval` (`model.NAVAL_FIELD`). With navy not in play `for_settings` also
sets `income` to 0 on the buildings it keeps and `ship_speed_bonus` and
`landing_attack_bonus` to 0 on the levels of other fields, and
`has_navy_content` counts all of these, so a catalog holding any one of them
alone is stripped to its earlier phase. `has_tech_content` counts a ship's
`requires`. With tech off the ships with `requires` go; the others have none
to clear.

**B2, islands.** Only supply changed: in `supply._join_by_sea` an island
joins on an open zone as a region with a port does. Nothing else needed code:
a retreat from an island finds no neighbour (`no_retreat`), `find_path` and
`tech.region_distance` give None, a unit ordered across the water stays put,
and the movement phase's distance to the capital falls back to the map's size.
Measured over seeds 1 to 100 at 30 regions, two maps start with an island cut
off, both allowed by 16.2: seed 8 (Valmark's port's only zone leads on only
through a zone Ardenia's starting fleet holds) and seed 23 (the island's only
zone is the one Ardenia's fleet starts in).

**B2, income and blockade.** `naval.blockaded` and `naval.blockaded_ports`
take an optional keyword `control: dict[str, str] | None = None` (the sea to
judge by; None is the state's own `sea_control`). A port on no zone is never
blockaded. `resolve_turn` keeps `sea_control` of the state right after the
movement phase (ships do not move in it, so it is the sea after the naval
phase) and judges blockade at income with it, while the buildings are those
at income: a port finished this turn already pays, judged by that sea. In a
blockaded region only `coastal` buildings lose their income (no other kind
has any). `ports` is the sum of all building income. Income needs the economy,
ships in the state and some building type with `income` above 0.

**B2, bombardment.** `run_naval_phase` is unchanged: `resolve_turn` takes the
ships that fell back from its `ship_retreat` events and gives
`naval.bombard_ready(state, catalog, retreated=frozenset()) -> list[Ship]`
(type with `bombard` above 0, no enemy warship in the zone, not retreated, in
ship id order) to `run_movement_phase` as the new keyword `bombarders:
list[Ship] | None = None`, only when `naval.has_bombardment(catalog)` and the
list is not empty. The movement phase picks per side (nations sorted) the
ships beside the region not yet used, by strength after the naval phase,
then id. The event's `bombard` lists each side's ids in ship id order,
nations sorted. An assault on an empty region is no battle and uses no ship.
`resolve_battle`'s new `landing_factor` and `bombard` are keyword-only; a
side's shells are added after `_power` (so after flank, terrain and fort) and
only when that side has an entry.

**B2, naval technology.** `run_movement_phase` also gains the keyword
`landing_factor: dict[str, float] | None = None`, passed to every battle.
`resolve_turn` builds it from the input state's levels, only with tech in
play and only for nations whose `tech.landing_mult` is not the rule, and
`landing_mult` returns the rule's own float when no level adds to it, so no
other float changes. The naval phase reads `ship_speed` from the levels of
the state it plays on, which are the input state's (research comes later in
the turn); `plan_landing` reads them from the state it is given, the one the
leader saw, in validation and in the engine. Still on the catalog speed,
outside this part's files: `briefing.py` (`ports` `reach` and `targets`, and
the reach in the text) and `leaders/scripted.py` (zone reach of its ships,
from `static["ship_types"]`).

**B2, compatibility.** `tests/test_naval_stage_b.py` plays two 25-turn
scripted navy games on a stage A catalog (the shipped one with every stage B
key removed) and an island-free map, and compares every turn file with
hashes recorded by the stage A code (commit f34539b).

**B5, viewer.** Blockade is worked out in the viewer from the turn state with the 16.5 rule (a port is a region whose `buildings` has `port` above 0; blockaded when every zone whose `coast` lists it is in `sea_control` under another nation than the owner). The true view uses the true state. A belief view uses the same rule on what that nation knows: its own buildings and the enemy buildings it last saw, and `sea_control` only in its `visible_zones`; so an enemy port under blockade shows as blockaded only while all its zones are in sight. A blockaded port's plate is ringed in the blockader's colour and struck through; the nation panel and the region details name it, and the income line shows `ports` and `blockaded` from the `income` event. A `battle` event's `bombard` gives a log sentence and, in the true view, a dotted line with a burst from each bombarding ship's zone (found in the turn's `ships`) to the region; a ship not in the state is skipped. An island is a region with no neighbours on the coast of a zone: its details say "island" and list the zones. Cruisers and `naval` needed no change (types and tech fields are read from the catalog).

**B3, fog.** No code: an island has no neighbours, so `_within` gives it alone
(it sees only itself, no sight or recon radius reaches it, a recon aimed at it
shows it); a `battle` event is copied whole, `bombard` included, to both sides,
fog on or off, and `update_beliefs` never reads it. The `income` event is
shown only as below.

**B3, briefing dicts.** `static["islands"]` comes last and only on a map with
islands; `buildings[kind]["income"]`, `ship_types[t]["bombard"]` (the
catalog's float) and `["requires"]` (with tech) only when set;
`rules["bombard_max_ships"]` only when `naval.has_bombardment` (f3820a5 gave
it to every navy run). Each `nations` entry's `income` adds `income * level`
of the buildings the nation knows of in its paying regions, before the
industry bonus, except a coastal building in a port it sees blockaded (every
zone beside it in view and held by the other side): the engine's figure for
its own side (checked over a 20-turn game), and the enemy's as far as known.
The fog rule line then says enemy income counts only the "buildings" (not
"factories") you know of. When some tech level has `ship_speed_bonus`,
`my_ships` entries gain `speed` (`tech.ship_speed` with the own levels), and
`reach` and `targets` use that speed always. On a map with islands, `ports`
entries gain `islands` (`{enemy island among targets: places on the transports
beside the port that reach it}`, which sizes the printed order). When some
building earns income, `ports` entries gain `blockaded` (bool) and the situation gains
`blockading` (enemy ports it sees blockaded, last). The nation's own `income`
event is in `last_turn.events` when it has `ports`; its line ("Your ports
earned 3 points; blockaded: r01.") only when `ports` or `blockaded` is not
empty. New helpers: `_naval_stage_b(static)`, `_port_income`,
`_island_zones`, `_seen_control` (the old `sea_control` computation),
`_known_blockades`, `_building_income`, `_port_income_event`, `_island_lines`,
`_bombard_text`, `_sea_rule_lines_b`; `_in_reach` takes the speed;
`_level_effect`, `_research_table_lines`, `_event_line` and `_battle_line`
gain optional `ships`, `rules` and `landing` arguments.

**B3, briefing texts.** With anything of stage B in the run
(`_naval_stage_b`), stage A's wording is shorter to pay for the new lines: the
zones lose their names in SEA ZONES, the three sea rules, the fog line on the
sea and ORDERS FORMAT's unit-orders line are said more tightly. A MAP line of
an island ends `; island s03 s04` in place of borders. The island rule is
split over three lines: `(islands too)` in the `land` rule, "to an island" in
supply, and "An island has no land borders: leave it only by "land" from a
port on it." Port income is the BUILDINGS row's `+3 points a turn`; blockade
ends the supply line; bombardment is its own line. A battle's line ends
"Bombarded by your battleship n1; enemy battleships n7 n9." (the type named
when only one type bombards, else "ship"). In SEA: `; BLOCKADED: no income,
no supply` in a port's brackets; "You blockade enemy port r05: it earns and
passes nothing."; "Your ships move 1 zone a turn more than the table says."
when the own speed beats the table's (the static table keeps the catalog
speed, being the same every turn); for each port with enemy islands among
its `targets`, "Enemy island r30 steel (unseen) in reach of port r01:" then
the exact `land` order for the first island with no enemy seen there, with
the port's units up to the places that reach it (or "; bring units there to land"), the
status being `enemy <ids>`, `empty` (in view) or `unseen`. From a port in the
nation's own capital no ready order is printed (copying it could empty the
capital): the line ends "; units there can land (keep your capital held)", or
"; bring units there to land" when none are there. And, only when the
nation has no transport at all (afloat or in its build queue: added after the
B6 review), the port line's "none can land until..."
gains `(build one: {"unit_type": "transport", "region": "r02", "count": 1})`.

**B3, measured.** Turn-1 briefing, navy against `--no-navy`, same seed and 30
regions, both nations, seeds 1 to 60 (the method of 15.10 and
`test_navy_adds_few_tokens_to_a_turn_one_briefing`): 394 to 692 tokens,
median 570 (seed 42: 515 and 515); the most are seeds 53 (692) and 26 (689),
so the 700 is met with little room, mostly because the two arms' land
differs. Stage B's catalog alone, on the same island-free map against a stage
A catalog, adds 32 to 42 (net of the shorter wording). A stage A run is
briefed exactly as before: `tests/test_naval_briefing_stage_b.py` hashes both
nations' dicts, texts and `past_turn_text` on every turn of two 25-turn games
against values recorded with f3820a5 (equal to f34539b's) less its
`bombard_max_ships`. Still on the catalog speed, outside B3's files: the
scripted leaders' zone reach. The scripted leaders read their own `income`,
which now counts ports, so their navy games may play differently.

**B4, scripted leaders.** The design is the "stage B" part of the module
docstring of `leaders/scripted.py`. Every piece keys off its data in the
briefing, so a stage A run plays as before (checked on 234 stage A catalog
games of 60 turns against the committed leaders, and pinned for two in
`tests/test_scripted_naval_stage_b.py`) and `--no-navy` is phase 5's. New
constants: `ISLAND_UNITS` 2, `ISLAND_BASE` 0.5, `ISLAND_RETAKE` 1.5,
`BATTLESHIP_ARMY` 12, `BREAK_RATIO` 1.2; the battleships kept are
`bombard_max_ships`, since a third never fires. An island landing takes 1 unit
where nobody is believed (stage A's 2-unit minimum stays on the mainland);
taking back an own island is exempt from `ISLAND_UNITS` and from the
advantage a new coast needs. A battleship is bought only with its full price
in one turn's points, before the units: research takes what the builds leave,
so a leader that remembers nothing cannot save up. Blockade safety counts only
enemy warships seen or remembered, not stage A's assumed home fleet, which
blocked most blockades; under fog with no enemy port known, the enemy's first
port is guessed by 15.3's rule. `TECH_PLANS` end with `("naval", 1)` for the
aggressor and balanced: from the default 1918 start naval 1 costs about 900
points and only unlocks the cruiser (no better per point than destroyers by
the leaders' fleet measure), so no 60-turn game reaches it; it matters only
with a later `--start-date`. Measured with `tools/naval/play.py` (60 turns, all
rules on), the wide set (101-160, 201-260) goes from 225 to 335 of 1080 games
decided (stage A: 298), with 0 rejected orders. What islands still cost is
mostly the smaller mainland they take their regions from: on seeds 101-130
these leaders decide 31% of games on the same 26-region mainland without
islands, 29% with them, and 40% on a 30-region map without islands.
`tools/naval/metrics.py`: two crash fixes (`dcap` None for an island target; a
`bombing` event has no `cost`).

**B6, review.** A fresh review of the stage B diff found two defects, both
fixed. The viewer marked ports blockaded (map, details, nation panel) in stage
A runs, which have no port income: `blockadedPorts` now returns nothing unless
some building in the run's catalog has `income` (`RunModel.portsEarn`), and
the legend shows "Port blockaded" only then and "Shore bombardment" only when
some ship type has `bombard` (`RunModel.shipsBombard`). The briefing's "build
one" transport order is also left out while a transport is in the build
queue. Nothing else was found: section 16 and the code agree; 16 games gave
byte-identical turn files under two `PYTHONHASHSEED` values; there were no fog
leaks; `--no-navy` and `--flat` match the pre-B code byte for byte; and stage
A runs resumed on the new code finish as on the old code.

**B7, playtest.** The findings are in `docs/findings.md` ("Naval
stage B findings"). `tools/naval` gained an arm that switches off each rule
(`noisl`, `noinc`, `nobomb`, `nonaval`, and `stagea` for all four, which
reproduces stage A's navy numbers exactly), the stage B metrics, an exact
bombardment counterfactual, and `batch.py`, which reruns the whole playtest in
one command. This corrects B4's attribution of the islands' cost: on the full
wide set, adding islands to the same mainland costs about 30 to 45 decided
games of 1,080 (363 to 335 at 26 regions, 377 to 332 at 30), while the
mainland's size changes only 3 to 14. The islands themselves slow the war, and
the smaller mainland they are carved from adds little.

## 17. Phase 6 stage A: generals and command points

Plan choices 1 to 11 and 13 of `docs/phase6-plan.md`, all defaults, approved
2026-12-12. Where the plan and this section differ, this section holds; 17.14
lists the differences and what was decided while pinning. Stage B (plan choice
12, the standing adviser) is 17.16 to 17.31.

**Command is in play** when the new `command` setting is on. A nation **has a
staff** when command is in play and its id is in `command_nations` (17.1).
Everything in this section happens only then. A game with command off, or begun
before this phase (its manifest has no `command` key), plays exactly as before:
the same `map.json` and `catalog.json`, the same turn files byte for byte, the
same briefing texts and dicts, the same orders schema, tool definitions and
validation.

A **general** is a named commander of a list of the nation's units, with a
**directive** (free text from the leader). Each turn he is asked for orders at
the same time as the leader, sees only a part of what his nation sees, and
answers with standing orders for his own units and a **report**. A **seat** is
anyone asked for orders in a turn: each nation's leader, and each general who
is called.

"The turn" below means the turn being resolved, number `state.turn + 1` of the
input state.

### 17.1 Settings, manifest, catalog and command line

```python
@dataclass
class Settings:
    ...
    command: bool = False                     # phase 6: generals
    command_nations: tuple[str, ...] = ()     # nation ids that have a staff, sorted
    command_paid: tuple[str, ...] = ()        # those whose generals pay upkeep, sorted
```

- `to_dict` writes `"command": true` and `"command_nations": [...]` only when
  `command` is on, and `"command_paid": [...]` only when it is also not empty.
  `from_dict` sorts and de-duplicates the two lists and refuses: a list that
  is not a list of strings; `command` on with no `command_nations`;
  `command_paid` with an id that is not in `command_nations`; either list not
  empty with `command` off.
- Command needs no other setting. It works with fog, memory, the economy,
  supply, tech and navy each on or off.
- `setup.initial_state` raises `ValueError` when `command_nations` names a
  nation that is not on the map.
- **Manifest.** The nation object of a nation with a staff gains
  `"generals": <leader spec>`, in exactly the shape of its `leader` object
  (3.3). Every general of that nation is played by that spec. The key is
  absent for a nation without a staff.
- **Catalog.** Five new rules, `COMMAND_RULE_DEFAULTS` in `model.py`, whole
  numbers, written at the end of `rules` in `frontlines/data/catalog.json`:

  | Rule | Default | Meaning |
  |---|---|---|
  | `command_max_generals` | 3 | most generals a nation has at one time (0 or more) |
  | `general_upkeep` | 4 | production points a paying general costs each turn (0 or more) |
  | `directive_max_chars` | 300 | longest directive kept (1 or more) |
  | `report_max_chars` | 300 | longest report kept (1 or more) |
  | `general_view_steps` | 2 | how far from his units a general sees (0 or more) |

  `Catalog.rule` falls back to the defaults, as for the earlier phases.
  `Catalog.for_settings` removes the five when `settings.command` is off
  (`has_command_content`), independently of what it does for tech and navy.
  So the `catalog.json` of a default game with `--no-command` is the naval
  step's file byte for byte (new fixture `tests/fixtures/catalog_naval.json`,
  written from the catalog as it was before this stage).
- **Command line, `run`:**
  - `--no-command` turns command off. Without it command is on.
  - `--a-generals SPEC` and `--b-generals SPEC`: a leader spec as `--a` takes
    (6.9), or `none`. The default is that side's own leader spec, so
    `--a scripted:balanced` gets `scripted:balanced` generals and
    `--a ollama:qwen3.5:9b@low` gets generals on the same model and think
    setting. `none` gives that nation no staff.
  - `command_nations` is the sides whose generals are not `none`. When both
    are `none` the game is played with command off, exactly as `--no-command`.
  - Giving `--a-generals` or `--b-generals` together with `--no-command` is an
    error.
  - `--command-cost claude|all|none` (default `claude`) sets `command_paid`:
    `claude`: the nations with a staff whose generals' spec has kind `claude`;
    `all`: every nation with a staff; `none`: nobody. It is ignored with
    command off.
  - When `--deadline` is not given the default is 420 seconds when command is
    on and some side's generals are `ollama` (`COMMAND_LOCAL_DEADLINE_S`);
    otherwise as before (300 with an `ollama` leader, else 120).
  - The first printed line names "no command" when `--no-command` was given,
    and otherwise each side's generals after its leader, in the form the
    leader spec is printed in (`none` for a side without).
  - Every general's leader object is built before turn 1 (17.10), so a Claude
    model with no price, missing credentials or an Ollama server that is not
    running stops the game before it starts, with the message a leader gets.
- `resume` reads `command`, `command_nations`, `command_paid` and each
  nation's `generals` spec from the manifest and builds the same objects. It
  takes no new flag. A manifest whose settings name a staff for a nation that
  has no `generals` spec cannot be resumed (`CliError`).

### 17.2 State and turn file

```python
@dataclass
class General:
    name: str
    directive: str
    appointed_turn: int                # the turn in which he was appointed
    directive_turn: int                # the turn in which his directive was last set

@dataclass
class Unit:
    ...
    general: str | None = None         # the id of the general who commands it

@dataclass
class NationState:
    ...
    generals: dict[str, General] | None = None   # None: the nation has no staff

@dataclass
class GameState:
    ...
    next_general_seq: int = 1

def general_sort_key(general_id: str) -> int: ...   # model.py, as unit_sort_key
```

- A general's id is `g1`, `g2`, ... from the one counter `next_general_seq`,
  shared by both nations as unit ids are, and never used again.
- In the turn file a unit has `"general": "g2"` only when it is set. A nation
  with a staff has `"generals": {"g1": {"name", "directive",
  "appointed_turn", "directive_turn"}}` in id order (`{}` when it has none);
  a nation without a staff has no such key. The state has `next_general_seq`
  only when some nation has a `generals` key.
- `GameState.from_dict` refuses a unit whose `general` is not a general of its
  own nation. `copy()` copies the generals.
- At the start every nation with a staff has `generals` `{}` and every unit
  has no general. A unit that is built has no general.
- `resolve_turn` raises `ValueError` when the settings and the state disagree
  about which nations have a staff.
- The turn file's `beliefs` do not change in any way. An enemy unit's belief
  entry never has `general` (17.8).
- `record` gains `generals` (17.10).

### 17.3 `frontlines/command.py` (new)

Pure functions: no randomness, no files. It imports `model` only.

```python
NAME_MAX_CHARS = 24

def uses_command(settings: Settings) -> bool: ...
def has_staff(settings: Settings, nation_id: str) -> bool: ...
def pays_upkeep(settings: Settings, nation_id: str) -> bool: ...

def check_general_name(name: object) -> str: ...
    # The trimmed name, or ValueError saying what is wrong with it.
def clean_line(text: object, limit: int) -> str: ...
    # A directive or a report as it is kept. ValueError if not a string.
def find_general(generals: dict[str, General] | None, ref: str) -> str | None: ...
    # The id of the general that ref means, or None.

def units_of(state: GameState, nation_id: str, general_id: str) -> list[Unit]: ...
    # His units, by id.
def payable(state: GameState, catalog: Catalog, settings: Settings,
            nation_id: str) -> list[str]: ...
    # The generals who are called and charged this turn, by id.
def upkeep(state: GameState, catalog: Catalog, settings: Settings,
           nation_id: str) -> int: ...
    # The points payable() will cost the nation this turn.

def named_regions(game_map: GameMap, text: str) -> list[str]: ...
    # The regions a directive names, in region id order.
def area(state: GameState, game_map: GameMap, catalog: Catalog,
         nation_id: str, general_id: str) -> list[str]: ...
    # The regions the general sees (17.9), in region id order.
```

- **`check_general_name`:** the name with spaces trimmed from both ends. It
  must be 1 to `NAME_MAX_CHARS` characters; each a letter (`str.isalpha`), a
  digit, a space or one of `- ' .`; the first a letter; and it must not read
  as a general's id (`g` and digits only, in any case).
- **`clean_line`:** control characters and lone surrogates are removed (as
  `workspace.clean_text` does), every run of whitespace, newlines and tabs
  included, becomes one space, the ends are trimmed, and the text is cut to
  `limit` characters and trimmed again. The result may be empty.
- **`find_general`:** `ref` trimmed. If it is the id of one of `generals`,
  that id. Otherwise the general whose name equals it ignoring case
  (`str.casefold`). Otherwise None. Two generals of one nation never have the
  same name ignoring case; generals of different nations may.
- **`payable`:** `[]` for a nation without a staff. Otherwise the candidates
  are its generals who command at least one unit in `state`, in id order.
  When the nation does not pay upkeep, or `general_upkeep` is 0, all of them.
  When it pays: the first `k` of them, where `k` is the nation's
  `production_points` in `state` (not below 0) divided by `general_upkeep`,
  rounded down, and no more than there are candidates. So the oldest generals
  are paid first, and the points read are the ones the nation holds at the
  start of the turn, before anything of the turn is applied.
- **`upkeep`:** `len(payable(...)) * general_upkeep` for a nation that pays, 0
  otherwise.
- The runner, the engine, validation and the briefing all call `payable` and
  `upkeep` on the state the turn starts from, so they agree on who is called,
  who is charged and what is left to spend.
- **`named_regions`:** a region is named when its id stands in the text as a
  whole word, in any case (`r13` in "Take R13, then hold."; not in "r130" or
  "for13"), or when its name does, in any case, with no letter directly
  before or after it ("Dunia" in "hold dunia!"). Nothing else names a region.
- **`area`:** every region within `general_view_steps` steps of a region one
  of his units stands in (a step goes to a neighbouring region, whoever owns
  it; 0 steps is the region itself), plus every region his directive names
  and each neighbour of such a region.

### 17.4 The leader's `command` section

```json
"command": [
  {"general": "Voss", "action": "assign", "unit_ids": ["u3", "u7"],
   "directive": "Take r13, then hold it."},
  {"general": "Voss", "action": "assign", "unit_ids": ["u11"], "directive": null},
  {"general": null, "action": "assign", "unit_ids": ["u7"], "directive": null},
  {"general": "Kern", "action": "dismiss", "unit_ids": [], "directive": null}
]
```

The schema property, for a nation with a staff only. Every key is required and
no other is allowed, as strict schemas need; a value that does not apply is
`null` or `[]`.

```json
"command": {
  "type": "array",
  "description": "Changes to your generals, applied in order after this turn's unit orders.",
  "items": {
    "type": "object",
    "properties": {
      "general": {"type": ["string", "null"]},
      "action": {"type": "string", "enum": ["assign", "dismiss"]},
      "unit_ids": {"type": "array", "items": {"type": "string"}},
      "directive": {"type": ["string", "null"]}
    },
    "required": ["general", "action", "unit_ids", "directive"],
    "additionalProperties": false
  }
}
```

The part may add a short `description` to `general` and `directive` if the
budget of 17.9 allows; nothing else in the property changes.

What an item means:

- **`assign` with a name no general of the nation has** appoints a new
  general with that name, those units and that directive.
- **`assign` with the name or the id of a general the nation has** puts the
  units under him, taking each from whoever had it, and, when `directive` is
  not null, replaces his directive. `unit_ids` may be `[]` (a new directive
  only). Units he already has and a directive equal to his standing one
  change nothing and are not an error, so a leader may repeat the item every
  turn.
- **`assign` with `"general": null`** takes the units back under the leader.
  A unit that has no general is left as it is. `directive` is not read.
- **`dismiss`** ends the general's command: his units go back to the leader
  and he is gone. `unit_ids` and `directive` are not read.
- There is no renaming. The same name, ignoring case, is always the same
  general; a new name is always a new general. To rename, dismiss and appoint.
- Items are checked and applied in the order given, each on what the earlier
  ones left. So a unit named in two items ends with the last one, a general
  appointed by one item can be given more units by a later one (by name; he
  has no id yet), and a slot freed by a `dismiss` can be filled by a later
  `assign`.
- The section is one-shot, like builds. A leader that misses its deadline
  appoints, moves and dismisses nobody; the generals and directives it has
  stand.
- Units that are still in the build queue have no id and cannot be named. A
  unit built this turn appears without a general.

`validate_orders` keeps its signature. `ValidOrders` gains
`command: list[CommandItem]`, the accepted items in order:

```python
@dataclass
class CommandItem:
    action: str                    # "appoint" | "assign" | "release" | "dismiss"
    name: str | None = None        # appoint: the new name, checked; assign and
                                   # dismiss: the general's name as stored, or
                                   # as appointed earlier in this list; release: None
    unit_ids: list[str] = field(default_factory=list)   # by id; [] for dismiss
    directive: str | None = None   # appoint: the directive, cleaned; assign:
                                   # the new one, cleaned, or None to keep; else None
```

`release` is `assign` with `"general": null`. An item that changes nothing
(every unit is already his, the directive is his standing one) is still
accepted and passed on; the engine writes no event for a part that changes
nothing.

Rejections, each `{"order": {"command": [<the item, narrowed>]}, "reason"}`
in the order found. A rejected item changes nothing unless the table says
otherwise.

| Case | Reason |
|---|---|
| `command` is not a list | `command must be a list, got <kind>; the whole section was ignored` (the `order` is `{"command": <echo>}`) |
| not empty, and command is off or the nation has no staff | `you have no generals in this game; the whole command section was ignored` (`NO_COMMAND_REASON` is the first half) |
| an item is not an object | `each command item must be an object with general, action, unit_ids and directive, got <kind>` |
| `action` is not `assign` or `dismiss` (case and outer spaces ignored) | `action must be "assign" or "dismiss", got <shown>` |
| `general` is neither a string nor null, or is an empty string | `general must be a general's name or null, got <shown>` |
| `dismiss` with `"general": null` | `dismiss needs a general's name` |
| `dismiss` of a name or id the nation does not have | `you have no general <shown>` |
| `assign`: `unit_ids` is not a list | `unit_ids must be a list of unit ids such as ["u12"], got <kind>` |
| `assign`: `directive` is neither a string nor null | `directive must be a string or null, got <kind>` |
| `assign`: a unit id is not a string, or is not one of the nation's units | the reason `unit_orders` gives for it (section 4; under fog, the fog wording), with `unit_ids` narrowed to that id. Only that id is dropped; the rest of the item goes on |
| a new name that `check_general_name` refuses | its message |
| a new name when the nation already has `command_max_generals` generals, counting the earlier items | `you already have <n> generals; dismiss one before you appoint another` |
| a new name with no unit left after the bad ids were dropped | `a new general needs at least one of your units` |
| a new name with a null directive, or one that is empty once cleaned | `a new general needs a directive` |

- A duplicate unit id inside one item is read once. `[]` and null for the
  whole section change nothing and are not rejected, with or without a staff.
- A directive longer than `directive_max_chars` is cut, not rejected
  (`clean_line`).
- **What the nation can afford.** With command in play every check of what
  the nation can pay (builds, recon, bombing, constructions) starts from its
  production points less `command.upkeep(state, catalog, settings,
  nation_id)`, because upkeep is taken first (17.7). Nothing else in the
  validation of the other sections changes.
- A leader may still give `unit_orders` (and, with navy, `land`) to a unit of
  a general. That is not rejected; it overrules him for the turn (17.7).

### 17.5 A general's orders

```json
{"unit_orders": [{"unit_ids": ["u3", "u11"], "action": "move", "target": "r13"},
                 {"unit_ids": ["u7"], "action": "hold", "target": null}],
 "report": "Attacking r13 from r10 with two divisions. I need artillery."}
```

`orders.GENERAL_ORDERS_JSON_SCHEMA` is an object with exactly the two required
keys and `additionalProperties` false: `unit_orders`, whose items are those of
the base schema of section 4 (`unit_ids`, `action` with the enum `["move",
"hold"]`, `target` string or null), and `report`, a string.

```python
@dataclass
class GeneralOrders:
    unit_orders: dict[str, UnitOrder] = field(default_factory=dict)   # by unit id
    report: str = ""

def validate_general_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                            settings: Settings, nation_id: str, general_id: str,
                            raw: object) -> tuple[GeneralOrders, list[dict]]: ...
```

It never raises for anything in `raw`. It raises `ValueError` when the nation
has no general `general_id` in `state` (a bug in the caller). `raw` None gives
empty orders and no rejections.

| Case | Reason |
|---|---|
| `raw` is not an object | `orders must be a JSON object with unit_orders and report, got <kind>; nothing was applied` |
| `unit_orders` is not a list | `unit_orders must be a list, got <kind>; the whole section was ignored` |
| an item is not an object; `unit_ids` is not a list; a move without a target; a target that is not a region; a unit id that is not a string | the reasons of section 4 |
| `action` is anything but `move` or `hold`, `land` included | `action must be "move" or "hold", got <shown>` |
| a unit id that is not a unit of the nation | `<id> is not one of your units` (the same words with fog on or off) |
| a unit of the nation that is not under this general in `state` | `<id> is not under your command` |
| `report` is not a string | `report must be a string, got <kind>; it was ignored` |
| any other key whose value is not null, `""`, `[]` or `{}` | `a general gives only unit_orders and a report; "<key>" was ignored` (the `order` is `{"<key>": <echo>}`) |

- The rules of `unit_orders` are the leader's: the last order for a unit
  counts, a move to the unit's own region is a hold, `action` is read
  ignoring case, and `unit_orders` in the result is in unit id order.
- `report` is `clean_line(report, report_max_chars)`.
- A rejection's `order` is narrowed as a leader's is.

### 17.6 Schemas, tools and providers

```python
# orders.py
def schema_for(static: object) -> dict: ...
# leaders/tools.py
def specs_for(static: object) -> list[dict]: ...
```

- **`schema_for`** is the one place that turns a briefing's `static` dict into
  the JSON schema of what its reader must send. It reads only these:
  `static.get("role")`, `static.get("fog")`, `static.get("economy", False)`,
  the field ids of `static["tech"]["fields"]` (sorted; none when absent),
  `static.get("navy", False)` and whether `static` has the key `command`.
  - `role` is `"general"`: `GENERAL_ORDERS_JSON_SCHEMA`, whatever else is in
    `static`.
  - Otherwise `orders_schema(fog, economy, tech_fields, navy)` and, when
    `static` has `command`, a copy of it with the `command` property of 17.4
    inserted directly before `message` (before `commentary` when the schema
    has no `message`) and added to `required` in that place.
  - Anything that is not a dict is read as a leader's static with every flag
    off. The result is the same object or an equal one on every call for an
    equal `static`; callers do not change it.
- **`specs_for`** is `tool_specs(...)` for the same flags, with
  `schema_for(static)` as the input schema of `submit_orders`. For a general's
  static it returns `[]`: a general has no tools.
- `orders_schema`, `tool_specs` and `local.ollama_tools` keep their signatures
  and their results. `claude.py`, `local.py` and `tools.py` stop building
  schemas from separate flags: every schema and tool list they use comes from
  these two functions (`ToolSession` takes its structured keys from
  `schema_for(static)`, so `command` sent as a JSON string is recovered as
  `unit_orders` is).
- **A general's call.** When `static.get("role") == "general"` a provider
  makes one model call, constrained to `schema_for(static)`, also in a game
  with memory: no tools, no documents, no loop. `max_steps` is not read.
  `LeaderResult.orders` is the object the model sent; `documents` and
  `tool_log` are None.
  - **Claude:** the request of the single-call path (6.9.1): `static_text()`
    as the cached system block, `situation_text()` as the user message,
    `output_config.format` with the schema, the leader's `effort`, and
    `max_tokens` `min(self.max_tokens, GENERAL_MAX_TOKENS)`.
  - **Ollama:** the request of the single-call path (6.9.2): `/api/chat` with
    `format` set to the schema, `num_predict`
    `min(self.output_allowance(), GENERAL_MAX_TOKENS)`, and the context size
    chosen as for any single call. Context sizes stay shared per host and
    model and only grow, so a general on the leader's model runs at the
    leader's size.
  - `GENERAL_MAX_TOKENS = 4000`, a constant in each of the two modules.
  - Miss reasons are the single call's: `timeout`, `refusal`, `truncated`,
    `invalid_output`, `error: ...`.
- **Scripted:** `ScriptedLeader.take_turn` returns a general's orders when
  `briefing.role == "general"` (17.11).
- `LeaderResult`, `Leader.take_turn` and `make_leader` do not change. A
  general's leader object is built by `make_leader(spec, nation_id, seed)`
  from the nation's `generals` spec, and takes everything about the general it
  plays from the briefing it is given, so one object can play any general of
  its nation.

### 17.7 Turn resolution

```python
def resolve_turn(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings, orders: dict[str, ValidOrders | None],
                 general_orders: dict[str, dict[str, GeneralOrders]] | None = None
                 ) -> TurnResult: ...
```

`general_orders` is `{nation id: {general id: his accepted orders}}`. A
general who is not in it gave no orders this turn (he missed, or was not
called). With command off it must be None or empty.

Changes to section 5 and its later versions (10.6, 12.5, 13.6, 14.3, 15.6),
command in play only:

1. **Start of the turn.** For each nation, `called = payable(state, ...)`
   and `due = upkeep(state, ...)` on the input state, before anything is
   applied. The supply and tech sets of 12.5 and 13.6 are taken as before.
2. **Step 1,** for each nation in sorted order, in this order:
   1. **Upkeep.** `production_points -= due`, with a `command_upkeep` event
      when `due` is above 0. Then one `general_unpaid` event for each general
      who has units and is not in `called`, in id order. A nation that does
      not pay upkeep writes neither. This happens whether or not its leader
      sent orders.
   2. **Unit orders.** For each general in `general_orders`, in id order, his
      orders become the standing orders of his units, except for each unit
      the leader's accepted orders also name this turn (in `unit_orders` or
      `landings`): there the leader's order is the one applied. Events:
      first, per general in id order, his `order_set` events for the orders
      that were applied (grouped and ordered as 3.5 says, each with
      `"general": <id>`); then, per general in id order, one `overruled`
      event when the leader replaced any of his orders, naming those units;
      then the leader's `order_set` events, exactly as before and without a
      `general` key. A unit is overruled whenever both ordered it this turn,
      also when the two orders are the same. A leader's order for a unit
      whose general gave it no order this turn is an ordinary order.
   3. **Command items,** the leader's, in the order given (none when the
      leader missed):
      - `appoint`: the general gets the id `g<next_general_seq>` and the
        counter goes up; `appointed_turn` and `directive_turn` are the turn;
        each unit's `general` becomes his id. Event `general_appointed`.
      - `assign`: each unit whose general is not already him gets him; one
        `general_assigned` event naming those units when there is any. Then,
        when `directive` is not None and differs from his standing one, it
        replaces it, `directive_turn` becomes the turn, and a `directive_set`
        event is written.
      - `release`: each unit that has a general loses him; one
        `general_assigned` event with `"general": null` naming those units
        when there is any.
      - `dismiss`: his units lose their general and he is removed. Event
        `general_dismissed`.
   4. Fleet orders, landings, the research allocation, builds, recon,
      bombing, constructions and research spending, as before. They spend
      from the points upkeep left.
3. A unit that an earlier nation's bombing destroyed in this step is skipped
   in every list above, as it is for `order_set` today. An appointment none
   of whose units is alive by then is not made.
4. **Retirement,** a new step after research (13.6 step 5) and before the
   victory check: for each nation in sorted order, each general in id order
   who commands no unit is removed. Event `general_retired`. This is how a
   general whose last unit died, or whose units were all taken from him,
   ends.
5. Nothing else changes. Changes of this turn reach the general next turn:
   his briefing for the turn was built before they were applied, and his
   orders of this turn are for the units he had when it began. On the turn a
   general is appointed his units take the orders the leader gives them.
6. The engine raises `ValueError` for anything validation would refuse: a
   general in `general_orders` who is not in `called`; an order of his for a
   unit that is not his in the input state; a command item naming a general
   the nation does not have at that point, a new one beyond
   `command_max_generals`, or a unit of another nation; `general_orders` or
   command items with command off.

Event order with command in play: step 1 per nation as above (`command_upkeep`,
`general_unpaid`, generals' `order_set`, `overruled`, the leader's `order_set`,
the command events in item order, then `fleet_order_set`, `research_set`,
builds, recon, `bombing`, constructions, `research`), then everything as
before through `tech_breakthrough`, then `general_retired` events, then
`game_over`.

New events (section 3.5), command in play only:

| Type | Fields |
|---|---|
| `command_upkeep` | `nation`, `generals` (the ids paid for, in id order), `cost` (points, all of them together) |
| `general_unpaid` | `nation`, `general` |
| `overruled` | `nation`, `general`, `units` (ids, sorted) |
| `general_appointed` | `nation`, `general`, `name`, `units` (sorted), `directive` |
| `general_assigned` | `nation`, `general` (his id, or null for back to the leader), `units` (those that changed hands, sorted) |
| `directive_set` | `nation`, `general`, `directive` |
| `general_dismissed` | `nation`, `general`, `name`, `units` (those he had, sorted) |
| `general_retired` | `nation`, `general`, `name` |

`order_set` gains `general` (the id) when a general set the order; the key is
absent on a leader's.

### 17.8 Fog

- The enemy learns nothing of a staff, with fog on or off: not that a nation
  has generals, not which unit is under whom, no directive, no report, and
  none of the events of 17.7. `order_set` was never shown to the enemy and
  still is not.
- `fog.py` does not change. A belief entry of an enemy unit has the keys it
  has today.
- `record.generals` and the `command` section of `record.orders` are a
  nation's own, like its orders.
- A general never sees more than his nation does: his briefing is cut from
  the nation's own view (17.9).

### 17.9 Briefing

```python
@dataclass
class Briefing:
    ...                                # the fields of 6.7 and 8.4, unchanged
    role: str = "leader"               # "leader" | "general"
    general_id: str | None = None

def build_general_briefing(state: GameState, game_map: GameMap, catalog: Catalog,
                           settings: Settings, nation_id: str, general_id: str,
                           last_record: dict | None,
                           beliefs: dict | None = None) -> Briefing: ...
```

`build_briefing` keeps its signature and builds the leader's briefing.
`build_general_briefing` raises `ValueError` when the nation has no such
general in `state`. Both go through `_nation_view`, which stays the only code
that reads the state (it may call `command.py`). `static_text()` and
`situation_text()` render by `static.get("role")`.

**The leader's briefing, a nation with a staff.** A nation without a staff has
none of this: its texts are those of a game with command off, and its dicts
differ only in `static["rules"]`.

- `static["rules"]` holds the five rules of 17.1 for a nation with a staff only (changed after the stage A review, 17.15: a nation without one must not learn from its rules that the enemy has generals).
- `static["command"]`: `{"upkeep": <general_upkeep, or 0 when this nation's
  generals are free>}`. Its presence is what `schema_for` and scripted
  leaders read.
- Static text: a **COMMAND** part after BAD ORDERS, saying in a few lines:
  how many generals the nation may have; what a general does (orders his own
  units each turn at the same time as the leader, follows the directive,
  sends a report); what he sees and cannot do (17.5, the area of 17.3: tell
  the leader to name regions by id or name); how to appoint, add units, change
  a directive, take units back and dismiss; that changes count from next turn
  and that an order of the leader's for a general's unit overrules him for
  that turn; that a general with no units left is retired; and, when the
  nation pays, the upkeep, that it is taken before builds, and what happens
  to a general who cannot be paid. **ORDERS FORMAT** gains the `command` key
  in its example, in the place `schema_for` puts it, and one line on it.
- `situation["my_units"]`: an entry of a unit under a general gains
  `"general": <id>`. The list still holds every unit of the nation.
- `situation["command"]`: `{"max": <command_max_generals>, "upkeep": <as in
  static>, "due": <upkeep(...) this turn>}`.
- `situation["generals"]`, in id order, one entry per general:

  ```json
  {"id": "g1", "name": "Voss", "appointed_turn": 3,
   "directive": "Take r13, then hold it.", "directive_turn": 5,
   "units": ["u3", "u7", "u11"], "strength": 28.0, "regions": ["r10"],
   "called": true,
   "last": {"report": "Holding r10.", "missed_deadline": false,
            "miss_reason": null, "rejections": []}}
  ```

  `called` is whether he is in `payable(...)` this turn. `last` is from his
  entry in the last record's `generals` (17.10), or null when he has none
  (appointed last turn, or turn 1).
- Situation text: **YOUR GENERALS**, after FRONT and before YOUR UNITS:

  ```
  YOUR GENERALS (2 of 3; 4 points each a turn, 8 taken this turn before your builds)
  g1 Voss (since turn 3): 6 units [52.0] r10: u3 u7 u11; r11: u12 u15 u20
    directive (turn 5): "Take r13, then hold it."
    report: "Holding r10; r13 has four divisions. I need artillery."
  g2 Kern (since turn 6): 3 units [28.0] r17: u6 u10 u14
    directive (turn 6): "Hold r17."
    report: none (appointed last turn)
  ```

  The header is `YOUR GENERALS (<n> of <max>)` when the nation's generals are
  free, and the section's body is `none` when it has no general. The first
  line of a general ends with `; NOT PAID this turn, his units keep their
  orders` when `called` is false. Directive and report are written as JSON
  strings. The report line is `report: none (<why>)` when there is none:
  `appointed last turn`, `not paid last turn`, or `missed last turn:
  <miss_reason>`; and it is followed by `  <k> of his orders were rejected`
  when `last.rejections` is not empty.
- **YOUR UNITS** lists only the units with no general, under the heading
  `YOUR UNITS under your own command (id type region strength/max order)`,
  with `none` when there is none. FRONT still names every unit of the nation
  in each front region.
- LAST TURN: the leader's own `command_upkeep`, `general_unpaid`,
  `general_appointed`, `general_dismissed` and `general_retired` events are
  in `last_turn.events` and each gives one line (`COMMAND_OWN_EVENTS`). The
  other events of 17.7 are not shown to the leader; what they did is in YOUR
  GENERALS. Rejections of `command` items appear with the other rejections.
  `past_turn_text` follows the same rule.

**A general's briefing.** `role` is `"general"`, `general_id` his id,
`documents` `{}`, `history` None.

- `static`: the leader's static dict of the same nation, with `"role":
  "general"` added, `memory` false, and without `doc_max_count`,
  `doc_max_chars`, `command`, `tech`, `navy`, `ship_types`, `sea_zones` and
  `islands`. It takes no state and no general: `static_text()` is the same
  bytes for every general of a nation on every turn of a run.
- Static text, in this order, each part with the leader's wording unless
  said: the title line `FRONTLINES: STANDING BRIEFING FOR A GENERAL OF <NATION
  NAME>` and two or three sentences on who he is; GOAL; HOW A TURN IS
  RESOLVED; ORDERS ARE STANDING; MOVEMENT, with the leader's rail line when
  the economy is on; COMBAT; RECOVERY, with the leader's cut-off line when
  supply is in play; BAD ORDERS, in a general's terms; **YOUR COMMAND** (he
  orders only the units listed under YOUR UNITS; he cannot build, fly recon,
  bomb, land units, order ships or send messages; he follows the directive,
  which stands until the leader changes it; the leader may overrule an order
  of his for a turn and may add or take units; what he sees; that his report,
  of up to `report_max_chars` characters, goes to the leader next turn and
  comes back to him, and is all he will remember; that a turn he is not paid
  for he is not asked); FOG OF WAR, fog on only, with the lines on sight and
  on units last seen and nothing on recon or messages; UNIT TYPES without the
  cost, men, oil and steel, build turns and requirement columns and without
  ships; TERRAIN; MAP, the whole map as the leader has it; ORDERS FORMAT, a
  general's (the two keys, an example, the rules of `unit_orders`).
  BUILDING AND INCOME, MEMORY, BUILDINGS, RESEARCH and SEA ZONES are left out.
- `situation`, every key:
  - `turn`, `date`, `max_turns`, `turns_left`, `status`, `outcome`, `fog`: as
    the leader's.
  - `general`: `{"id", "name", "appointed_turn", "directive",
    "directive_turn"}`.
  - `area`: `command.area(...)`. `named`: `named_regions` of his directive.
  - `owners`: every region, as the leader's (ownership is public). `cut_off`:
    as the leader's, when supply is in play.
  - `visible`: the regions of the area the nation sees now (all of the area
    with fog off).
  - `my_units`: his units, entries as the leader's.
  - `other_units`: the nation's other units standing in the area, by id:
    `{"id", "type", "region", "strength", "max_strength", "general"}`
    (`general` null for the leader's own).
  - `enemy_units`: the leader's entries whose region is in the area.
    `last_seen`: likewise, fog on; `[]` with fog off.
  - `front`: the leader's entries whose own region is in the area, unchanged.
  - `buildings`: what the nation knows of buildings in regions of the area,
    as the leader's `buildings`, economy on only.
  - `last_turn`: null on turn 1, otherwise `{"turn", "called", "report",
    "missed_deadline", "miss_reason", "rejections", "overruled", "events"}`.
    `called` is whether he was asked last turn: false when he has no entry
    in the last record's `generals` (he was appointed during that turn) or
    his entry's `miss_reason` is `unpaid`. `report`, `missed_deadline`,
    `miss_reason` and `rejections` are his entry's (`report` null when it is
    empty; null, false, null and `[]` without an entry).
    `overruled` is the units of last turn's `overruled` event for him, `[]`
    without one. `events` are the events of the nation's own `last_turn`
    that touch him, plus last turn's `general_appointed`, `general_assigned`,
    `directive_set` and `general_unpaid` events that name him. An event
    touches him when it names one of his units (the ones in his record entry
    last turn, or his now) in `unit`, `units`, `attacker_units`,
    `defender_units` or a battle's `destroyed`, or when its `region`, `from`
    or `to`, or one of its `origins`, is in his area.
  - Nothing else: no nations' totals, queues, documents, recon report,
    messages, research or sea.
- Situation text, in this order: the `TURN n OF m` line; **YOUR COMMAND**
  (`General <name> (<id>) of <nation name>, appointed turn <n>, <k> units.`,
  then `Directive from your leader (turn <n>): <JSON string>`, then `Your
  report last turn: <JSON string>` or `none`); REGIONS NEAR YOU (the area's
  regions as the leader's two REGIONS lines give them, `!` marks included,
  and the buildings known there); FRONT (the leader's lines for the area);
  YOUR UNITS (`id type region strength/max order`, as the leader's); one
  line `Other units of your nation here, not yours to order:` with ids
  grouped by region, left out when there is none; ENEMY UNITS SEEN NOW (ENEMY
  UNITS with fog off); ENEMY UNITS LAST SEEN, fog on; LAST TURN (that he was
  not asked or missed and why; `Overruled by your leader: <ids>`; his
  rejected orders; the events, in the leader's line forms, plus a line each
  for the command events that name him).

**Budgets,** tested as the naval budget is (the Ollama estimate, characters
divided by 2.75), on the default 30-region game with every rule on, seeds 1
to 30, both nations:

1. A leader with a staff and no general, turn 1: its static text, situation
   text and tool definitions together are at most **600 tokens** more than
   with `--no-command`.
2. In the leader's situation text, the lines of one general with 6 units
   whose directive and report are both 300 characters are at most **280
   tokens**. With a directive and a report of 100 characters each, the
   situation text of a leader whose one general has 6 units is at most **80
   tokens** longer than with the same units under the leader and no general
   (each unit's YOUR UNITS line, about 11 tokens, goes; its id on the
   general's line costs about 2).
3. A general's static text is at most **3,500 tokens**; his static and
   situation texts together are at most **4,000** on turn 1 with 6 units in
   two front regions. With a reply of up to 4,000 tokens that call fits the
   smallest context size (8,192).
4. `static_text()` of a general is byte-identical for every general of a
   nation on every turn, and the leader's is byte-identical on every turn, as
   before.

If the contents cannot fit, the part reports the smallest it reached and what
it would cut.

### 17.10 Runner

```python
def create_run(runs_root: Path, run_id: str, game_map: GameMap, catalog: Catalog,
               settings: Settings, leader_specs: dict[str, dict],
               general_specs: dict[str, dict] | None = None) -> RunDir: ...

def run_game(run_dir: RunDir, leaders: dict[str, Leader],
             on_turn: Callable[[dict], None] | None = None,
             max_cost_usd: float | None = None,
             generals: dict[str, list[Leader]] | None = None) -> dict: ...
```

- `create_run`: `general_specs` maps each nation with a staff to its manifest
  `generals` object. Its keys must be exactly `settings.command_nations`
  (None and `{}` are the same); otherwise `ValueError` before anything is
  written.
- `run_game`: with command on, `generals` must hold, for every nation with a
  staff, a list of at least `command_max_generals` leader objects built from
  that nation's `generals` spec (`ValueError` otherwise). The objects of one
  nation are interchangeable. With command off the argument is not read.
- **Slots.** A general plays on one object of his nation's list for as long
  as he exists: a new general takes the lowest index that no general of the
  nation holds. On `resume` the generals in the state take the indexes in id
  order. Which object plays a general never changes an outcome.
- **A turn,** command on:
  1. The leaders' briefings as before. For each nation with a staff, a
     general's briefing (`build_general_briefing`, with the same
     `last_record` and `beliefs`) for each general in `payable(state, ...)`.
     A general who is not payable is not briefed and not called.
  2. Every seat is asked at once: one daemon thread per seat, one mailbox
     and one deadline (`settings.deadline_s`) for all of them. Calls to one
     leader object never overlap, as before. A seat that has not answered at
     the deadline has missed with `timeout`; a late answer never becomes
     orders and is only looked at for what it cost.
  3. Each leader's answer is handled as before. Each general's answer goes
     through the same reading of a `LeaderResult` (a raise is `error: ...`,
     a wrong type likewise) and then
     `validate_general_orders(state, game_map, catalog, settings, nation_id,
     general_id, raw)`; if that raises, his orders are empty and he gets the
     one rejection a leader gets in that case. His `documents`, `tool_log`
     and `steps` are not read.
  4. `resolve_turn(..., general_orders=...)` gets the accepted orders of every
     general who answered in time. A leader's miss does not stop its
     generals' orders from counting, and a general's miss leaves his units
     their standing orders.
- **`record.generals`,** command on, a key for every nation (`{}` for one
  with no staff or no general), generals in id order, one entry for each
  general the nation had at the start of the turn:

  ```json
  {"name": "Voss", "kind": "ollama", "model": "qwen3.5:9b",
   "units": ["u3", "u7", "u11"],
   "orders": {"unit_orders": [], "report": "Holding r10."},
   "report": "Holding r10.",
   "rejections": [],
   "missed_deadline": false, "miss_reason": null,
   "latency_s": 21.4,
   "usage": {"input_tokens": 0, "output_tokens": 0,
             "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
   "cost_usd": 0.0}
  ```

  `units` are the ones he commanded at the start of the turn. `orders` is the
  raw object made JSON-safe, null for any miss. `report` is the accepted
  report, `""` when there is none. `kind` and `model` are read from his
  leader object as a leader's are. A general who was not called has
  `missed_deadline` true, `miss_reason` `"unpaid"`, `orders` null, `report`
  `""`, `latency_s` 0.0 and zero usage and cost.
- `record.orders`, `record.rejections` and `record.leaders` are the leaders'
  as before; `record.orders[x]` now holds the `command` section the leader
  sent.
- **Money.** A general's `usage` and `cost_usd` are added to his nation's row
  of the manifest totals with the leader's, so the cost limit counts them.
  What a seat's timed-out call turns out to cost is kept per nation: a
  general's late spend is added to his nation's leader record of the next
  turn written and to its `late_cost_usd`, as the leader's own is, or to the
  totals alone when no further turn is written.
- **Three errors.** The run stops when one seat misses `ERROR_STREAK_LIMIT`
  turns in a row with a reason starting `error:`. A general's streak is kept
  by his id; a turn he is not called neither adds to it nor clears it. The
  `abort_reason` names the nation and the general.
- `resume` continues a run with command on like any other: the state holds
  the generals, the last record their reports.
- With command off `build_briefing`, `resolve_turn`, `make_turn_file` and
  `RunDir.write_turn` are called exactly as before and the record has no
  `generals` key.

### 17.11 Scripted leaders and generals

Scripted seats read only their briefing, use no clock, and give 0 rejected
orders, leader and generals alike. A scripted leader changes only when its
`static` has `command`.

**A scripted leader with a staff:**

- A **front region** is one of its regions with an enemy-owned neighbour (the
  planner's border). A **front** is a set of front regions joined by being
  neighbours of each other, or by both being next to one enemy region; two
  front regions joined neither way, directly or through other front regions,
  are on different fronts.
- Each turn it goes through its fronts, the one with the most regions first,
  ties to the one holding the lowest region id. A front's units are all the
  nation's units standing in its regions and the leader's own units its plan
  brings there this turn (one move by their own path within their speed, or
  by rail), except the ones the planner keeps as its capital garrison and
  the units of an attack on a region its fleet shells this turn, or standing
  next to one: a general knows nothing of the fleet, so the leader keeps
  those. A front's general is the general who commands the most of those
  units (ties to the lowest id) and has not been taken by an earlier front;
  a front with none takes a general left with no front (the lowest id
  first) before any new one is appointed.
  - A front with a general: one `assign` item gives him the front's units he
    does not have, with the new directive when the canned text differs from
    his standing one, else null. No item when nothing would change.
  - A front without one, when the nation has fewer than
    `command_max_generals` generals (counting this turn's items) and the
    front has at least `STAFF_MIN_UNITS` (4) units: one `assign` item with a
    new name appoints one.
  - A unit of a general that is not one of his front's units (it stands
    elsewhere, or the planner wants it in the capital garrison) goes back to
    the leader (`"general": null`), which uses it as a reserve again. A
    general left with no front loses all his units this way and is retired
    by the engine; the leader never needs `dismiss`.
- **Names** come from the fixed list `GENERAL_NAMES` in `scripted.py`: the
  nation whose id sorts before its enemy's uses the entries at even indexes,
  the other the odd ones, and a new general gets the first of them that no
  general of the nation has now. No random draw.
- **Directive,** the leader's standing stance on that front, region ids in
  id order: `Attack <target id>. Front: <front region ids>.`, the target
  being the first enemy region its own plan attacks out of the front this
  turn, else the first of its attack targets next to the front; `Hold.
  Front: <front region ids>.` when it has none there (in play, aggressor and
  balanced leaders almost always write Attack). A turtle names every region
  it would retake next to the front (`Attack <ids>. Front: ...`), or writes
  `Attack to retake. Front: ...` when there is none. Cut to
  `directive_max_chars`.
- It plans its breakouts and attacks with every unit, its generals' too, so
  a front fights as one, but gives no `unit_orders` to a unit that was under
  a general at the start of the turn, so it never overrules. It plans its
  builds, recon, bombing, constructions, research, fleet, landings and
  reserves as before, with the units that have no general, and spends from
  its points less `situation["command"]["due"]`.
- The leader's random streams (`leader:<nation>`, `leader:<nation>:talk`) are
  the ones it has.

**A scripted general** (`briefing.role == "general"`) is the same planner,
with the strategy of its own spec, run on the general's briefing: his units,
his area, the enemy as that briefing shows it.

- It reads the first word of the directive, ignoring case and punctuation.
  `Hold`: it starts no attack, and a pocket walks out but never fights out.
  `Attack`: it plans attacks as its strategy does, from the border of his
  area, on its own best target. Any other first word: as `Attack`. A turtle
  general retakes only the enemy regions the directive names (his briefing
  has no `lost`).
- Under either word it holds the border as its strategy does (before
  attacks, or after them for the turtle), sends its other units to the
  strategy's reserves within his area, and any left over to the nearest
  front region of his area with room.
- It plans with his units and the leader's own units in his area
  (`other_units` with no general), as the leader plans with every unit, but
  orders only units listed in `my_units`, with `move` and `hold`; other
  generals' units count only for room.
- Its report is a canned sentence of what his own units do, within the
  limit.
- Its random stream is the leader's, `rng_for(seed, briefing.turn,
  "leader:<nation>")`, so a probe he makes is the one his leader would make
  (amended in step A9; it was `leader:<nation>:<general id>`).

The numbers and lists named here are constants in `scripted.py`; the part
may tune them and records the values in 17.15.

### 17.12 Viewer

From the run files only, and only when the keys are there; a run without
them looks exactly as before. Names, directives and reports are written by
models, so every one goes in as text, never as HTML.

It reads: `settings.command` and each nation's `generals` spec in the
manifest; `state.nations[x].generals`; each unit's `general`;
`record.generals`; the events of 17.7.

It shows:

- A **Staff panel** per nation: each general's name and id, the turn he was
  appointed, his units (count and total strength), his directive and its
  turn, his last report, and a mark for a turn he missed (with the reason)
  or was not paid; and the spec that plays the nation's generals.
- A **ring** on the units of each general, one colour per general of a
  nation, steady for as long as he serves; a unit's details name its
  general.
- **Log lines** for `command_upkeep`, `general_unpaid`, `general_appointed`,
  `general_assigned`, `directive_set`, `general_dismissed`, `general_retired`
  and `overruled`. Where the log shows orders, an `order_set` with `general`
  names him.
- All of it in the truth view and in the nation's own view. In the enemy's
  view none of it is shown.

### 17.13 Fixed points

1. **Command off is the naval-step game.** `tools/naval/baseline.py .
   tools/command/naval_baseline.json --no-command` prints "different: none"
   (maps, catalogs, turn files, every briefing text and dict, every schema
   and tool definition), and so does `tools/naval/baseline.py .
   tools/naval/phase5_baseline.json --no-navy --no-command`. A run begun
   before this phase resumes and finishes as on the old code.
2. **Signatures.** Nothing pinned in sections 3 to 16 is renamed or dropped.
   `resolve_turn`, `create_run` and `run_game` gain one optional argument at
   the end; `Briefing`, `Unit`, `NationState`, `GameState`, `Settings` and
   `ValidOrders` gain fields with defaults at the end; `validate_orders`,
   `build_briefing`, `orders_schema`, `tool_specs`, `ollama_tools`,
   `LeaderResult`, `Leader.take_turn` and `make_leader` are unchanged.
3. **Determinism.** With scripted seats the same seed and settings give
   byte-identical turn files, under any `PYTHONHASHSEED`, whichever leader
   object plays a general and however the seats' threads are scheduled. The
   engine reads no clock and iterates generals by id.
4. **Free and clean.** Scripted games with command on, all nine pairs, give 0
   rejected orders from leaders and generals, with `--command-cost all` and
   with the default.
5. **Budgets:** the four of 17.9.
6. **The rules that hold in every phase:** standard library only; all JSON
   through `storage.atomic_write_json`; a seat sees the world only through
   its `Briefing`; a leader object never raises for a model-side problem; the
   viewer never uses `innerHTML` and ignores events it does not know.
7. Engine tests that pin scripted outcomes of the default game for a seed
   will need new seeds, as after every rule change; a test that passes
   `--no-command` must not.

### 17.14 Decisions made while pinning

Where the plan left a detail open, or its outline (plan section 2) said
otherwise:

1. **`command_nations` is a third setting.** The plan had `command` and
   `command_paid` only, but the state, the briefing and validation need to
   know which nation has a staff without the manifest. A side with
   `--a-generals none` is left out of it; with both sides `none` the game is
   played with command off; an explicit generals spec with `--no-command` is
   an error.
2. **Names.** A general is named by name or by id. The same name, ignoring
   case, is the same general, so there is no renaming; a name is 1 to 24
   characters and may not look like an id. Names are unique within a nation
   only.
3. **Repeating is harmless.** An `assign` that changes nothing is accepted
   and writes no event; a directive that is too long is cut, not rejected;
   its whitespace is folded to single spaces so it prints on one line.
4. **A unit named twice** ends with the last item. Items are applied in
   order on what the earlier ones left. Units in the build queue cannot be
   named, and new units belong to the leader.
5. **Order in step 1:** upkeep first, then unit orders (generals', then the
   leader's on top), then the command items, then everything else. So a
   unit follows, this turn, whoever held it when the turn began.
6. **`overruled`** is written whenever leader and general both ordered a
   unit, also when the orders are equal: one rule, no comparison.
7. **Who goes unpaid:** the newest generals. The points counted are those at
   the start of the turn, and validation takes the upkeep off before it
   checks builds, so a leader cannot spend the upkeep.
8. **Retirement** is the last step before the victory check, and is also how
   a general ends whose units were all taken away.
9. **A region is named** by its id or its name, as a whole word in any case.
   A general's area is the regions within 2 steps of his units plus each
   named region and its neighbours, not 2 steps around those.
10. **A general's static dict has `memory` false,** and providers make the
    single call for `role` `general` whatever it says. The reply cap is a
    constant of each provider; Ollama uses its own allowance when that is
    lower.
11. **`command` in the schema** stands directly before `message`
    (`commentary` without fog).
12. **A general's late spend** goes to his nation's leader record and
    `late_cost_usd`, not to a field of his own: one place per nation, and
    the general may be gone by then.
13. **A general who is not called** has a record entry with `miss_reason`
    `unpaid`, so the viewer and the next briefings need no extra key.
14. **Slots** are sticky, and leader objects of one nation must be
    interchangeable, so the mapping can never change an outcome.
15. **What the leader sees of a general's rejections** is their number; the
    general sees them in full.
16. **Generals and the sea:** a general sees no sea and cannot land. A
    landing the leader orders for one of his units overrules him like any
    order.
17. **The enemy's generals are hidden with fog off too,** as enemy orders
    are.
18. **Scripted staff:** one general per front, a front being front regions
    that touch; no splitting of a long front; names from a fixed list
    without a random draw; `Attack` or `Hold` from the leader's own
    stance on that front (step A9: its standing stance, not one turn's
    attacks; see 17.15).
19. **Budgets.** The plan's 450 tokens for a leader with no general became
    600: a draft with everything the leader must be told came to 675 (COMMAND
    part 352, ORDERS FORMAT 76, schema with descriptions 227, situation 19)
    and to about 580 with the schema's descriptions left out. Its 250 for
    one general became 280 (his lines at both text limits with 6 units are
    258), and its "8 off per unit" became the 80-token test, because a short
    unit line saves less than 8. The general's own 3,500 and 4,000 stand,
    measured at 3,339 and 3,829 on a prototype without the rail, cut-off and
    other-units lines.
20. **The 420-second default** applies only when some side's generals are
    `ollama`, not whenever a leader is.

### 17.15 Decisions made while building stage A

**A1 (model, catalog, `command.py`, orders, engine, setup):**

1. The five rules sit in alphabetical order in `catalog.json` (the file is key-sorted, so place cannot matter).
2. `check_general_name` trims all whitespace, like `find_general`; a name reads as an id when it is `g` or `G` followed by one or more ASCII digits, so a bare `G` is a valid name.
3. An `assign` to an existing general whose directive is empty once cleaned keeps his standing one (`CommandItem.directive` None); a new general's empty directive is rejected.
4. `CommandItem.unit_ids` are sorted by id, duplicates dropped.
5. Command-item rejections come after the unit orders and landings and before the fleet, builds and the rest; a whole-section `command` rejection sits with the other whole-section checks, after `fleet`.
6. The "no generals" rejection's `order` is `{"command": <echo>}`, like "not a list"; "not a list" applies with command off too, as for other sections. A narrowed item echoes the action lower-cased and trimmed.
7. For `"general": null` the directive is not type-checked, since it is not read.
8. An item may name an existing general by id or name, or one appointed earlier in the same list by name only. After a `dismiss` neither his name nor his id finds him; a later new item with his id as its name is refused as id-like.
9. An appointment not made because all its units were bombed earlier in step 1 does not count towards the limit, and later items of the same list naming him are skipped silently. It is the only case where validation and the engine can disagree.
10. `general_unpaid` lists generals with units in the input state (the candidates of `payable`). A unit bombed dead earlier in step 1 is skipped everywhere: no general's order, no overrule, no command change.
11. The engine raises if upkeep due is above the points; it cannot happen, since points are read before the turn and only bombing touches a nation before its own step 1.
12. Unknown keys in a general's orders are reported in the order they appear, after `unit_orders` and `report`, cut to 40 characters. "Empty" means null, `""`, `[]` or `{}`.
13. `GENERAL_ORDERS_JSON_SCHEMA`'s `report` has the description "Your report to your leader, read next turn."; `unit_orders` copies the base property. The `command` property carries no descriptions on `general` or `directive` (left to the briefing part's budget).
14. `schema_for` caches the schema per flag set; anything that is not a dict gives `orders_schema(False)`.
15. With `command_max_generals` 0 the message still reads "you already have 0 generals; ...", as pinned.
16. `tests/fixtures/catalog_naval.json` holds the catalog as it was before this stage; four identity tests in `test_naval_model.py` and `test_naval_stage_b.py` now pass settings with command on, because the default catalog holds the command rules and command off strips them.

**A2 (briefings):**

1. The leader's static has no `role` key; only a general's has `"role": "general"`.
2. In the leader's `generals[].last`, `rejections` holds the full list; the text shows only the count.
3. An empty report reads "report: none". A general who was not asked last turn shows why: appointed last turn, not paid, or missed with its reason.
4. A general's events are the digest events touching his units or his area, plus his nation's command events that name him or touch his units, in record order; his units being given to another general are shown.
5. **Two trims to a general's static text, for budget 3** (settled by the coordinator; this overrides "the leader's wording" and "the whole map as the leader has it" in 17.9): his MAP leaves out production, the "Men a turn" line, men and deposits, keeping terrain, capacity, city and capital marks, `~` river crossings, neighbours and "island"; its heading reads "id name: terrain, capacity, city or capital; borders (neighboring regions)". His HOW A TURN IS RESOLVED is one line: "All orders are sent at the same time; the enemy's are not seen. Then units move and fight, then recover; the victory check comes last." His static dict still holds every region's production, men and deposits; only the text leaves them out. Measured on seeds 1 to 30, both nations: static 3,219 to 3,265 tokens, static plus situation 3,700 to 3,881 with a short directive and 3,801 to 3,982 with a 300-character one.
6. His REGIONS NEAR YOU has only Yours and Enemy lines; ENEMY UNITS LAST SEEN collapses to one line when empty; the buildings line is left out when empty, and he gets `buildings` only, not `buildings_seen`. His unpaid-upkeep sentence is always present, since the static text cannot depend on whether the nation pays.
7. `last_turn` is non-null whenever `state.turn > 0`, as for the leader.
8. Budget 1 measures the tool as the `ollama_tools` form of `schema_for` (no descriptions): 510 to 584 of 600. Budget 2: YOUR GENERALS 257 to 259 of 280, measured with upkeep paid; the whole situation grows by 46 to 47 of 80.

**A3 (providers):**

1. A general is recognised only by `static.get("role") == "general"`.
2. Ollama's context estimate and its growth check for a general use the capped allowance (`single_output_tokens`), not the leader's full one.
3. A general's truncated reply is a miss at once (the single call's rule; no "ask again").
4. `tech_fields_of` and `navy_of` stay in `tools.py` (tests import them; `ToolSession` uses `tech_fields_of` for `research` recovery).
5. A `ToolSession` on a static without `command` does not decode a `command` string; `validate_orders` rejects it like any other bad section.
6. No server-side `fallbacks` on the Claude call, as before. Open risk: thinking counts against `max_tokens` on a non-streaming call, so a Claude general at the 4,000 cap may come back `truncated` at high effort; to check once credentials exist.

**A4 (runner and command line):**

1. A seat is `(nation, "")` for a leader and `(nation, general id)` for a general, each on its own thread (`frontlines-leader-<n>`, `frontlines-general-<n>-<g>`), sharing one mailbox and deadline. Busy locks are per leader object, by identity.
2. `record.generals` is written for played turns only; turn 0's record has no such key.
3. When `validate_general_orders` raises, the general counts as having answered: his empty `GeneralOrders` go to `resolve_turn`, his entry keeps the raw `orders`, `report` is `""`, and he gets the single "could not be checked" rejection. A general who answered in time is passed to the engine even when all his orders were rejected.
4. The three-errors streak is per seat; an unpaid turn neither adds to it nor clears it. The abort reason reads `"<nation>'s general <name> (<id>) failed N turns in a row; the last reason was: ..."`, leader seats checked before generals, generals by nation then id.
5. `run_game` ignores `generals` entries for nations without a staff, accepts more objects than `command_max_generals`, and raises if a state holds more generals than objects. The command line builds `max(1, command_max_generals)` objects per staff, so the spec is tried even when the limit is 0.
6. A generals spec of `none` is read case-insensitively; any generals flag with `--no-command` is an error. The first printed line notes "(the default with local generals)" when 420 s applies.
7. With command on by default, `tools/naval/baseline.py . tools/command/naval_baseline.json` without flags now differs in all 72 game entries (the schema entry is unchanged); the fixed point is the `--no-command` form, which prints `different: none`, as does `phase5_baseline.json --no-navy --no-command`. The baseline tool keys its briefing spy by (turn, nation), so general briefings would collide in it; playtest tooling must key by seat.

**A5 (scripted leaders and generals):**

1. `STAFF_MIN_UNITS` stays 2 (raised to 4 in step A9, below); `GENERAL_NAMES` holds 24 surnames, and past the list a name repeats with a number ("Voss 2").
2. The leader's judgement (which fronts attack) is its own plan up to and including attacks, run with every unit free on a second planner, the "judge", on a fresh copy of the leader's stream, so the real plan's draws are untouched. A leader without a staff runs exactly the old code.
3. A staff leader gives no unit orders to units that had a general at the start of the turn (they still count for room and defence), and spends its points less `situation["command"]["due"]` on builds.
4. Fronts are border regions joined through border regions, largest first, ties to the lowest region id. A front's units are its units less the capital garrison (all units in the capital, generals' too, and units walking there this turn). Each front goes to the general holding most of its units who is not yet taken (ties to the lowest id); one `assign` by id carries only the changes; every other unit of a general goes back in one last `"general": null` item. The leader never dismisses: a general left with no units retires.
5. The directive is `Attack <target>. Front: <ids>.` when the judge attacks from that front (the first such attack gives the target), else `Hold. Front: <ids>.`, cut to `directive_max_chars`.
6. The scripted general reads the directive's first word (case and punctuation ignored), keeps its share of the capital garrison, attacks under Attack only targets in its area next to its border (the region the directive names first is tried first), never attacks under Hold (a pocket still walks out but never fights out), and sends its other units to the nearest front region of its area with room. It has no rail forecast. A balanced general's "stronger" test compares the units in his area; a turtle general under Attack attacks only the named region. Its report is a canned sentence.
7. There is no affordability check before appointing, as pinned: with `--command-cost all`, 20 unpaid general-turns in 18 games.

**A9 (scripted staff, after the playtest; supersedes A5.1, 2, 4, 5 and 6 where they differ):**

The stage A playtest found command on deciding far fewer games than command off (198 of the 1,080 wide-set games against 335, paired z −8.9; balanced wins 70 to 19), because 70% of general-turns were Hold (the directive followed one turn's attacks, read a turn late) and a general's plan did not match his leader's. The fix, in `scripted.py` only:

1. The directive follows the leader's standing stance (17.11): Attack naming the first region its plan attacks out of the front, else its first attack target next to it; Hold only with none. A turtle names every region it would retake there. The judge planner is gone: the real plan's attacks give the same answer, and a 540-game rerun was identical.
2. The leader plans breakouts and attacks with every unit, its generals' included, ordering only its own; a general plans with the leader's own units in his area, ordering only his own. Attacks of the leader's and a general's units, or of two generals', can now join.
3. Fronts also join through an enemy region next to both. A front's units include the leader's units its plan brings there this turn (by own path within speed, or rail). The units of an attack on a region the fleet shells, and those next to such a region, stay with the leader (a general knows nothing of the fleet).
4. A general left with no front takes a front with none before a new one is appointed. `STAFF_MIN_UNITS` is 4: appointments fall from 6.92 to 5.98 a game at no cost in decided games. Most remaining churn is generals losing their units in battle (41 of 51 retirements in an 18-game sample).
5. A general holds his border as his strategy does under Hold and Attack, sends free units to his strategy's reserves within his area, then to the front; his random stream is the leader's (17.11 amended). His report counts his own units only.
6. Known quirk, kept: a unit standing on one front that the leader moves to another this turn stays with the first front's general, since it still stands there.
7. Not tested by a unit test: the release of shelled-attack units (the command test map has no coast); the playtests exercise it.

Wide set (seeds 101-160 and 201-260, the 9 pairs, 60 turns, 1,080 games an arm), after A9:

| | nocommand | command | paid (`--command-cost all`) | command before A9 | paid before A9 |
|---|---|---|---|---|---|
| decided | 335 | 323 | 345 | 198 | 209 |
| wins aggressor / balanced / turtle | 265/70/0 | 273/50/0 | 275/70/0 | 179/19/0 | 195/14/0 |
| median end turn | 26 | 26 | 24 | 25 | 21 |
| captures a game | 32.6 | 31.6 | 29.6 | 26.9 | 24.8 |
| longest quiet stretch (mean) | 22.9 | 24.1 | 23.6 | 26.9 | 26.7 |
| generals appointed a game | – | 5.98 | 5.45 | 9.07 | 8.58 |
| median / mean service (turns) | – | 5 / 10.0 | 5 / 10.5 | 3 / 6.4 | 3 / 6.6 |
| Attack share of directives | – | 100% | 100% | 30.5% | 28.3% |
| unpaid general-turns | – | 0 | 133 (60 games) | 0 | 340 (131 games) |
| overruled / rejected orders | – | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

Paired z: command against nocommand −0.9, paid against nocommand +0.7, paid against command +1.5; any rule change moves about 90 games each way. Determinism (`tools/command/det.py command 42,7`): hash seeds 1 and 2 and resumes after turns 20 and 33 give identical turn files. The `--no-command` fixed point is unchanged.

**Stage A review (a fresh reviewer, 2026-12-12) and what was done:**

1. The viewer's sea-zone dossier threw `ReferenceError` (a general column header placed in the ship table), breaking every naval run; the header moved to the region table, where its cells were. Fixed.
2. Two generals of one nation serving at once could share a ring colour, because both nations draw ids from one counter (g3 and g9). The viewer now picks colours per turn: each nation's generals of the previous and this turn, in id order, take the colour their id picks unless an earlier general of the same nation has it, then the first free one. Fixed.
3. The five command rules were in every nation's `static["rules"]` with command on, so a nation without a staff could read that the enemy has one. They are now there for a nation with a staff only (17.9 amended). Fixed.
4. With command off, or for a nation without a staff, a non-empty `command` list is rejected ("you have no generals in this game; ...") and a non-list too, where before this phase the key was ignored. Kept: it tells a leader its section was not read, a strict schema cannot produce the key, and the `--no-command` baseline is unchanged. A known exception to "the same validation" with command off.
5. The command line's per-turn line listed unpaid generals under "missed"; they now have their own "unpaid:" part.
6. Not changed (nits): `command.area` and `named_regions` sort region ids as plain strings (harmless with zero-padded ids); `next_general_seq` is not checked against the generals in a hand-edited state; a whitespace-only `general` gets the name check's reason.
7. A coordinator slip found while checking the fixes: an apostrophe in a single-quoted string in `viewer/viewer.js` (commit 82c8f47) stopped the whole page. Fixed, and `tests/test_viewer_syntax.py` now checks every viewer module parses (skipped without Node).

### 17.16 Stage B: the standing adviser

Plan choice 12, settled by the coordinator. Sections 17.16 to 17.31 are stage
B; 17.1 to 17.15 hold unless one of them says otherwise. Where the plan's
outline (plan section 3) and these differ, these hold; 17.31 lists what was
decided while pinning and the measurements behind the budgets.

A nation **has an adviser seat** when command is in play, the nation has a
staff, and its id is in the new setting `adviser_nations` (17.17). Everything
in 17.16 to 17.28 happens only for such a nation. A game in which no nation
has an adviser seat is **the stage A game**: the same `catalog.json`, turn
files, briefing texts and dicts, schemas and validation as stage A's code
gives, byte for byte (17.29).

An **adviser** is a standing staff officer with a **question** (free text from
the leader). A nation has at most one. He has no name and no id, commands no
unit and gives no orders. Each turn he is asked at the same time as the leader
and the generals, on the question he held when the turn began; he reads what
his leader reads (the leader's briefing without MEMORY and ORDERS FORMAT) and
answers with a **paper**, which the leader reads in its next situation. He is
a seat (17.10), the fourth kind.

The lag, for an `advise` item sent in turn T: the adviser exists from the end
of turn T, is first asked in turn T+1, and his first paper is read in turn
T+2. A new question sent in turn T is the one he answers in turn T+1; the
paper the leader reads in turn T+1 still answers the earlier one and is
marked so.

### 17.17 Settings, manifest, catalog and command line (stage B)

```python
@dataclass
class Settings:
    ...
    adviser_nations: tuple[str, ...] = ()     # nation ids with an adviser seat, sorted
    adviser_paid: tuple[str, ...] = ()        # those whose adviser pays upkeep, sorted
```

- `to_dict` writes `"adviser_nations": [...]` only when it is not empty, and
  `"adviser_paid": [...]` only when that is not empty, after `command_paid`.
  `from_dict` sorts and de-duplicates both and refuses: a list that is not a
  list of strings; an id in `adviser_nations` that is not in
  `command_nations`; an id in `adviser_paid` that is not in
  `adviser_nations`. A manifest without the keys (every stage A run) reads as
  two empty tuples.
- `setup.initial_state` needs no check of its own: `adviser_nations` is a
  subset of `command_nations`, which it checks already.
- **Manifest.** The nation object of a nation with an adviser seat gains
  `"adviser": <leader spec>`, in the shape of its `leader` object (3.3),
  after `generals`. The key is absent for a nation without the seat.
- **Catalog.** Three new rules, `ADVISER_RULE_DEFAULTS` in `model.py`, whole
  numbers, in their alphabetical places in `frontlines/data/catalog.json`:

  | Rule | Default | Meaning |
  |---|---|---|
  | `adviser_upkeep` | 4 | production points a paying adviser costs each turn (0 or more) |
  | `paper_max_chars` | 800 | longest paper kept (1 or more) |
  | `question_max_chars` | 160 | longest question kept (1 or more) |

  `Catalog.rule` falls back to the defaults. `Catalog.for_settings` removes
  the three when `settings.adviser_nations` is empty (`has_adviser_content`),
  independently of what it does for command, tech and navy. So the
  `catalog.json` of the stage A game is stage A's file byte for byte (new
  fixture `tests/fixtures/catalog_stagea.json`, written from the catalog as
  it was before this stage).
- **Command line, `run`:**
  - `--a-adviser SPEC` and `--b-adviser SPEC`: a leader spec as `--a` takes
    (6.9), or `none` (read case-insensitively). The default, for a side that
    has a staff, is that side's own leader spec: `--a scripted:balanced` gets
    a `scripted:balanced` adviser, `--a ollama:qwen3.5:9b@low` an adviser on
    the same model and think setting. A side without a staff has no adviser
    seat.
  - `adviser_nations` is the sides with a staff whose adviser is not `none`.
  - **The stage A game** is `--a-adviser none --b-adviser none`.
  - An error (`CliError`): either flag together with `--no-command`; a spec
    other than `none` for a side whose generals are `none`.
  - `--command-cost` (17.1) also sets `adviser_paid`, by the adviser's own
    spec: `claude`: the nations with an adviser seat whose adviser's spec has
    kind `claude`; `all`: every nation with the seat; `none`: nobody.
    `command_paid` is set as before, by the generals' spec. So a Claude
    adviser of an Ollama leader pays under the default, and that leader's
    Ollama generals do not.
  - When `--deadline` is not given and some side's adviser is `ollama`, the
    default is `ADVISER_LOCAL_EXTRA_S` (60) seconds more than 17.1 gives: 480
    with `ollama` generals, 360 with an `ollama` leader only, 180 otherwise.
    It is a guess until a model adviser has played (plan section 7).
  - The first printed line names each side's adviser after its generals, in
    the form a leader spec is printed in (`none` for a side without).
  - Every adviser's leader object is built before turn 1 (17.26), so a Claude
    model with no price, missing credentials or an Ollama server that is not
    running stops the game before it starts.
- `resume` reads `adviser_nations`, `adviser_paid` and each nation's
  `adviser` spec from the manifest and builds the same objects. It takes no
  new flag. A manifest that names an adviser seat for a nation with no
  `adviser` spec cannot be resumed (`CliError`). A stage A run resumes and
  finishes with no adviser.

### 17.18 State and turn file (stage B)

```python
@dataclass
class Adviser:
    question: str
    appointed_turn: int                # the turn in which he was appointed
    question_turn: int                 # the turn in which his question was last set

@dataclass
class NationState:
    ...
    adviser: Adviser | None = None     # None: the nation has no adviser now
```

- In the turn file a nation has `"adviser": {"question", "appointed_turn",
  "question_turn"}` only while it has an adviser; otherwise the key is
  absent, with or without a seat. `from_dict` reads an absent key as None;
  `copy()` copies him.
- At the start no nation has an adviser.
- `resolve_turn` raises `ValueError` when a nation without an adviser seat
  has an adviser in the state.
- The paper is not part of the state. It is in `record.advisers` (17.26).
- `beliefs` do not change (17.24).

### 17.19 `frontlines/command.py` (stage B)

```python
def has_adviser_seat(settings: Settings, nation_id: str) -> bool: ...
def adviser_pays(settings: Settings, nation_id: str) -> bool: ...

def clean_quoted(text: object, limit: int) -> str: ...
    # A question or a paper as it is kept. ValueError if not a string.

def adviser_called(state: GameState, catalog: Catalog, settings: Settings,
                   nation_id: str) -> bool: ...
    # Whether the nation's adviser is asked (and, if he pays, charged) this turn.
def adviser_upkeep(state: GameState, catalog: Catalog, settings: Settings,
                   nation_id: str) -> int: ...
    # The points the adviser will cost the nation this turn.
def upkeep(state, catalog, settings, nation_id) -> int: ...
    # CHANGED: the generals' upkeep of 17.3 plus adviser_upkeep(...).
```

- **`clean_quoted`:** `clean_line` (17.3) without its cut; then the longest
  prefix whose length, counting each `"` and each `\` twice, is at most
  `limit`; then trimmed. So the text written as a JSON string by the
  briefing's `_quote` is never longer than `limit + 2` characters, whatever
  it holds: this is what makes the 300-token paper line (17.25) a hard
  limit. Plain text of `limit` characters is kept whole.
- **`adviser_called`:** false when the nation has no adviser seat or no
  adviser in `state`. Otherwise true when the adviser does not pay or
  `adviser_upkeep` (the rule) is 0. When he pays: true when the nation's
  `production_points` in `state` (not below 0), less what the generals of
  `payable(...)` cost it (0 when its generals are free), is at least the
  rule. So the generals are paid first and the adviser last, from the points
  held at the start of the turn.
- **`adviser_upkeep`:** the rule when the adviser pays and is called, else 0.
- **`upkeep`** keeps its name and signature and now returns the whole staff's
  cost: `len(payable(...)) * general_upkeep` for a nation whose generals pay,
  plus `adviser_upkeep(...)`. For a nation without an adviser the result is
  stage A's. Validation (17.4, "what the nation can afford"), the engine's
  `due` (17.7) and `situation["command"]["due"]` (17.9) all read it, so they
  agree without a change of their own. The generals' share, where it is
  needed alone, is `upkeep(...) - adviser_upkeep(...)`.
- `payable` does not change.

### 17.20 The `advise` item

```json
"command": [
  {"general": null, "action": "advise", "unit_ids": [],
   "directive": "Where is the enemy weakest?"},
  {"general": null, "action": "dismiss", "unit_ids": [], "directive": null}
]
```

For a nation with an adviser seat the `action` enum of the `command`
property (17.4) is `["assign", "dismiss", "advise"]`. Nothing else in the
property changes, and a nation without the seat keeps stage A's property.

What the new forms mean:

- **`advise` with a string `directive`** is the leader's question. With no
  adviser it appoints one with that question. With an adviser it replaces his
  question when it differs from the standing one; an equal question changes
  nothing and is not an error, so a leader may repeat the item.
- **`advise` with `"directive": null`**, or a string that is empty once
  cleaned, keeps the standing question when there is an adviser (as an
  `assign` keeps a directive) and is rejected when there is none.
- **`dismiss` with `"general": null`** dismisses the adviser.
- For `advise`, `general` and `unit_ids` are not read and not checked; for a
  `dismiss` of the adviser `unit_ids` and `directive` are not read.
- A question longer than `question_max_chars` is cut, not rejected
  (`clean_quoted`).
- Items are checked and applied in order with the others (17.4), so a
  `dismiss` followed by an `advise` in one list gives a new adviser,
  appointed that turn. The section stays one-shot: a leader that misses
  changes nothing, and the adviser and his question stand.
- The adviser has no name. A general may be named "Adviser"; nothing reads
  the word.

`CommandItem.action` gains two values:

```python
    action: str    # ... | "advise" | "dismiss_adviser"
    # advise: directive is the question, cleaned, or None to keep the
    # standing one; name None, unit_ids []. dismiss_adviser: all defaults.
```

Rejections, in the form and place of 17.4's:

| Case | Reason |
|---|---|
| adviser seat: `action` is none of the three | `action must be "assign", "dismiss" or "advise", got <shown>` |
| no adviser seat: `advise` | stage A's `action must be "assign" or "dismiss", got <shown>` |
| `advise`: `directive` is neither a string nor null | `directive must be a string or null, got <kind>` |
| `advise` with no adviser (counting the earlier items) and a `directive` that is null or empty once cleaned | `a new adviser needs a question` |
| adviser seat: `dismiss` with `"general": null` and no adviser (counting the earlier items) | `you have no adviser to dismiss` |
| no adviser seat: `dismiss` with `"general": null` | stage A's `dismiss needs a general's name` |

`validate_orders` keeps its signature. The upkeep taken off before builds is
`command.upkeep(...)`, which now holds the adviser's (17.19).

### 17.21 The adviser's paper

```json
{"paper": "Weakest at r13: two divisions seen, none dug in. r17 can spare u6 and u10."}
```

```python
# orders.py
ADVISER_JSON_SCHEMA = {
    "type": "object",
    "properties": {"paper": {"type": "string",
                             "description": "Your answer to your leader's question, read next turn."}},
    "required": ["paper"],
    "additionalProperties": False,
}

def validate_adviser_paper(catalog: Catalog, raw: object) -> tuple[str, list[dict]]: ...
    # The paper as it is kept ("" when there is none) and the rejections.
```

- `raw` is not an object: `""` and one rejection, `{"order": {"reply":
  <echo>}, "reason": "the reply must be a JSON object with the key paper, got
  <kind>; nothing was kept"}`.
- `paper` is missing, null or not a string: `""`; a rejection only when it is
  present and not null, `{"order": {"paper": <echo>}, "reason": "paper must
  be a string, got <kind>; it was ignored"}`.
- Otherwise the paper is `clean_quoted(paper, paper_max_chars)`. A paper that
  is too long is cut, not rejected. An empty paper is kept as `""`.
- Any other key with a value that is not empty (null, `""`, `[]`, `{}`) is
  reported after that, in the order it appears, shown as 17.15 A1.12 shows a
  general's: `an adviser sends only a paper; "<key>" was ignored`.
- It never raises for anything a model can send, takes no state, and draws
  nothing.

### 17.22 Schemas and providers (stage B)

- **`schema_for`** (17.6) also reads whether `static` has the key `adviser`.
  - `role` is `"adviser"`: `ADVISER_JSON_SCHEMA`, whatever else is in
    `static`.
  - `role` is `"general"`: as before.
  - Otherwise as before, and when `static` has both `command` and `adviser`
    the `command` property carries the three-value enum of 17.20. A static
    with `adviser` and no `command` is read as one without either.
- **`specs_for`** returns `[]` for an adviser's static: he has no tools.
- **The adviser's call.** When `static.get("role") == "adviser"` a provider
  does exactly what it does for a general (17.6): one model call constrained
  to `schema_for(static)`, also in a game with memory; no tools, no
  documents, no loop; `max_steps` is not read; `LeaderResult.orders` is the
  object the model sent; `documents` and `tool_log` are None.
  - **Claude:** the single-call request of 6.9.1: `static_text()` as the
    cached system block, `situation_text()` as the user message,
    `output_config.format` with the schema, the spec's `effort`, `max_tokens`
    `min(self.max_tokens, ADVISER_MAX_TOKENS)`. The adviser's system block
    differs from the leader's from its first line and the leader's request
    carries tools, so the two share no cache entry; the adviser's own block
    is the same bytes every turn and caches on its own.
  - **Ollama:** the single-call request of 6.9.2: `/api/chat` with `format`
    set to the schema, `num_predict` `min(self.output_allowance(),
    ADVISER_MAX_TOKENS)`, the spec's think setting, and the context size
    chosen as for any single call from the capped allowance
    (`single_output_tokens`, as 17.15 A3.2 does for a general). Measured
    (17.31): the call needs the 16,384 context on nearly every turn and has
    not needed 32,768; an adviser on the leader's model runs at the leader's
    size, which is 16,384 or more already.
  - `ADVISER_MAX_TOKENS = 4000`, a constant in each of the two modules, of
    its own so that it can be tuned apart from `GENERAL_MAX_TOKENS`.
  - Miss reasons are the single call's: `timeout`, `refusal`, `truncated`,
    `invalid_output`, `error: ...`.
- **Scripted:** `ScriptedLeader.take_turn` returns a paper when
  `briefing.role == "adviser"` (17.27).
- `LeaderResult`, `Leader.take_turn` and `make_leader` do not change. The
  adviser's leader object is built by `make_leader(spec, nation_id, seed)`
  from the nation's `adviser` spec, one object a nation, and takes everything
  else from the briefing it is given.

### 17.23 Turn resolution (stage B)

`resolve_turn` keeps the signature of 17.7. The paper never reaches the
engine: nothing an adviser writes can change an outcome.

1. **Start of the turn.** `due = upkeep(state, ...)` now holds the adviser's
   share. `adviser_called(state, ...)` and `adviser_upkeep(state, ...)` are
   read on the input state too.
2. **Step 1.1, upkeep,** after the `command_upkeep` and `general_unpaid`
   events of 17.7, for a nation that has an adviser in the input state and
   whose adviser pays, when the `adviser_upkeep` rule is above 0: an
   `adviser_upkeep` event when he is called (his points are part of `due`),
   an `adviser_unpaid` event when he is not. `command_upkeep`'s `cost` stays
   the generals' share. A nation whose adviser is free writes neither, and
   the two halves are independent: a nation may pay for its adviser and not
   for its generals, or the other way round.
3. **Step 1.3, command items,** in the order given with the others:
   - `advise` with no adviser: `Adviser(question, turn, turn)`. Event
     `adviser_appointed`.
   - `advise` with an adviser: when `directive` is not None and differs from
     his question, it replaces it, `question_turn` becomes the turn, and a
     `question_set` event is written. Otherwise nothing.
   - `dismiss_adviser`: he is removed. Event `adviser_dismissed`.
4. An adviser is never retired. He stays until he is dismissed.
5. The engine raises `ValueError` for anything validation would refuse: an
   `advise` or `dismiss_adviser` item for a nation without an adviser seat; a
   `dismiss_adviser` when the nation has no adviser at that point; an
   `advise` with `directive` None when it has none.

Event order in step 1 for a nation: `command_upkeep`, `general_unpaid`
events, `adviser_upkeep` or `adviser_unpaid`, then as 17.7 says, the adviser
events standing among the command events in item order.

New events (section 3.5):

| Type | Fields |
|---|---|
| `adviser_upkeep` | `nation`, `cost` |
| `adviser_unpaid` | `nation` |
| `adviser_appointed` | `nation`, `question` |
| `question_set` | `nation`, `question` |
| `adviser_dismissed` | `nation` |

### 17.24 Fog (stage B)

- The enemy learns nothing of an adviser, with fog on or off: not that a
  nation has one, not his question, no paper, none of the five events.
- `fog.py` does not change, and a belief entry has the keys it has today.
- `record.advisers` is a nation's own, like its orders.
- The adviser never sees more than his nation does: his situation is the
  leader's own dict (17.25).
- A general learns nothing of the adviser: nothing in his briefing changes.

### 17.25 Briefing (stage B)

```python
@dataclass
class Briefing:
    ...
    role: str = "leader"               # "leader" | "general" | "adviser"

def build_adviser_briefing(state: GameState, game_map: GameMap, catalog: Catalog,
                           settings: Settings, nation_id: str,
                           last_record: dict | None,
                           beliefs: dict | None = None) -> Briefing: ...
```

`build_briefing` and `build_general_briefing` keep their signatures.
`build_adviser_briefing` raises `ValueError` when the nation has no adviser in
`state`. All three go through `_nation_view`.

**The leader's briefing, a nation with an adviser seat.** A nation without the
seat has none of this: its texts and dicts are stage A's.

- `static["rules"]` holds the three rules of 17.17, for such a nation only.
- `static["adviser"]`: `{"upkeep": <adviser_upkeep, or 0 when this nation's
  adviser is free>}`. Its presence is what `schema_for` and scripted leaders
  read.
- Static text, COMMAND: one more bullet, the last of the part. The numbers
  are the rules'; the second sentence pair is there only when the adviser
  pays:

  ```
  - Adviser (one): action "advise" with your question as directive (up to 160 characters) appoints him or changes it; action "dismiss" with general null dismisses him. Each turn he reads this briefing and answers in up to 800 characters, shown next turn. He gives no orders. Upkeep 4 points a turn, after your generals'; unpaid, he is not asked.
  ```

  ORDERS FORMAT: the `command` line of the example gets a second item, and
  nothing else in the part changes:

  ```
   "command": [{"general": "Voss", "action": "assign", "unit_ids": ["u2", "u5"], "directive": "Hold r02."},
    {"general": null, "action": "advise", "unit_ids": [], "directive": "Where is the enemy weakest?"}],
  ```
- `situation["command"]["due"]` is `upkeep(...)`, so it now holds the
  adviser's share. The YOUR GENERALS header prints the generals' share, `due`
  less the adviser's.
- `situation["adviser"]`: the key exists for a nation with the seat only. It
  is null when the nation has no adviser, otherwise:

  ```json
  {"question": "Where is the enemy weakest?", "appointed_turn": 3,
   "question_turn": 5, "called": true, "due": 4,
   "last": {"paper": "Weakest at r13: ...", "question": "Where is the enemy weakest?",
            "missed_deadline": false, "miss_reason": null, "rejections": []}}
  ```

  `called` is `adviser_called(...)` and `due` is `adviser_upkeep(...)` this
  turn. `last` is from the nation's entry in the last record's `advisers`
  (17.26): its `paper` (null when it is empty), `question`,
  `missed_deadline`, `miss_reason` and `rejections`. It is null when there is
  no such entry, and when the adviser was appointed in the last turn (a
  dismissed adviser's paper is not shown to his successor's leader).
- Situation text: **YOUR ADVISER**, directly after YOUR GENERALS and before
  YOUR UNITS:

  ```
  YOUR ADVISER (since turn 3; 4 points taken this turn before your builds)
  question (turn 5): "Where is the enemy weakest?"
  paper: "Weakest at r13: two divisions seen, none dug in. r17 can spare u6 and u10."
  ```

  - With no adviser the section is the one line `YOUR ADVISER: none`.
  - The header is `YOUR ADVISER (since turn <n>)` when the adviser is free.
    When he pays it ends `; <due> points taken this turn before your builds`
    when he is called and `; NOT PAID this turn, he writes no paper` when he
    is not.
  - The question line is `question (turn <n>; the paper below answers your
    earlier one): <JSON string>` when `last` is not null, has a paper, and
    its `question` differs from the standing one.
  - The paper line is `paper: <JSON string>`, or `paper: none (<why>)`:
    `appointed last turn` when `last` is null, `not paid last turn`, or
    `missed last turn: <miss_reason>`; and plain `paper: none` when he
    answered with no paper. His rejections are not shown to the leader.
  - Question and paper are written by `_quote`, as directives and reports
    are.
- LAST TURN gains nothing. None of the five events of 17.23 is in anyone's
  `last_turn.events` (they are not added to `COMMAND_OWN_EVENTS`): what they
  did is in YOUR ADVISER. Rejected `advise` items appear with the other
  rejections. `past_turn_text` gains nothing.

**A general's briefing does not change.** His static dict drops `adviser` and
the three rules along with what 17.9 drops, so for the same state both of his
texts are stage A's byte for byte, in a game with advisers too.

**The adviser's briefing.** `role` is `"adviser"`, `general_id` None,
`documents` `{}`, `history` None.

- `static`: the leader's static dict of the same nation with `"role":
  "adviser"` added, `memory` false, and without `doc_max_count` and
  `doc_max_chars`. Nothing else is dropped: he keeps `command`, `adviser`,
  `tech`, `navy` and the rest. It takes no state, so `static_text()` is the
  same bytes on every turn of a run.
- Static text: the title line `FRONTLINES: STANDING BRIEFING FOR THE ADVISER
  OF <NATION NAME>` (upper case), a blank line, then this paragraph in place
  of the leader's:

  ```
  You are the adviser of the leader of <Name> (nation id <id>). The enemy is <Name> (nation id <id>). There are no other nations and no neutral land. You give no orders. Each turn you read what your leader reads and write him one short paper that answers his standing question. The rules below are written to your leader: in them "you" is your leader, and "your" units, regions and orders are your nation's.
  ```

  Then every part of the leader's static text from GOAL up to and not
  including ORDERS FORMAT, in the leader's order and wording, rendered with
  `memory` false (so without MEMORY) and with the adviser bullet in COMMAND.
  Then, in place of ORDERS FORMAT (the last sentence of the fourth bullet
  only when the adviser pays):

  ```
  YOUR PAPER
  - Your leader's standing question is at the end of each turn's briefing, under YOUR TASK.
  - Answer it for the situation as it is now, in at most 800 characters of plain text; a longer paper is cut. Name regions and units by id. Give your conclusion and the reasons that matter.
  - He reads it at the start of next turn and never sees your reasoning. You are asked at the same time as he is, so you do not know this turn's orders.
  - You remember nothing between turns but your last paper, shown under YOUR TASK. On a turn your nation cannot pay for you, you are not asked.
  - Reply with one JSON object with exactly this key: {"paper": "Your answer."}
  ```
- `situation`: the leader's situation dict for the same state, `last_record`
  and `beliefs`, with `documents` `[]`. Nothing is added and nothing else is
  taken away, so he can never see more than the leader. He finds his
  question and his last paper in `situation["adviser"]`.
- Situation text: the leader's situation text rendered with `memory` false
  (no YOUR DOCUMENTS), without the YOUR ADVISER section, and after LAST TURN
  a blank line and:

  ```
  YOUR TASK
  Question from your leader (turn 5): "Where is the enemy weakest?"
  Your paper last turn: "Weakest at r13: two divisions seen, none dug in."
  ```

  The last line is `Your paper last turn: none (<why>)` with `you were
  appointed last turn`, `you were not paid last turn` or `you missed last
  turn: <miss_reason>`, and plain `none` when he sent no paper. After it,
  one line `Rejected last turn: <reason>` for each of his rejections. A
  paper he wrote to an earlier question is shown as it is.

**Budgets,** tested as 17.9's are (characters divided by 2.75), on the
default 30-region game with every rule on, seeds 1 to 30, both nations:

1. A leader with an adviser seat and no adviser, turn 1: its static text,
   situation text and tool definitions together are at most **160 tokens**
   more than in the stage A game when the adviser is free, and at most
   **185** when he pays (measured 146 to 147 and 172 to 173).
2. In the leader's situation text the paper line is at most **300 tokens**
   for any paper, also one of 800 quote marks or backslashes (295 at the
   limit). The whole YOUR ADVISER section, with a question of 160 characters,
   a paper of 800, a paying adviser and the longer question line, is at most
   **410 tokens** (404).
3. The adviser's static text is at most **5,600 tokens** (5,363 to 5,458),
   and his static and situation texts together are at most **7,100** on turn
   1 with a question and a last paper at their limits (6,694 to 6,921 free,
   48 more when he pays). The
   prompt grows with the war as the leader's situation does; 17.31 has the
   in-play numbers and the context size they need.
4. A general's two texts are byte-identical to the stage A game's for the
   same state.
5. `static_text()` of an adviser is byte-identical on every turn, and the
   leader's is too, as before.

If the contents cannot fit, the part reports the smallest it reached and what
it would cut.

### 17.26 Runner (stage B)

```python
def create_run(runs_root: Path, run_id: str, game_map: GameMap, catalog: Catalog,
               settings: Settings, leader_specs: dict[str, dict],
               general_specs: dict[str, dict] | None = None,
               adviser_specs: dict[str, dict] | None = None) -> RunDir: ...

def run_game(run_dir: RunDir, leaders: dict[str, Leader],
             on_turn: Callable[[dict], None] | None = None,
             max_cost_usd: float | None = None,
             generals: dict[str, list[Leader]] | None = None,
             advisers: dict[str, Leader] | None = None) -> dict: ...
```

- `create_run`: `adviser_specs` maps each nation with an adviser seat to its
  manifest `adviser` object. Its keys must be exactly
  `settings.adviser_nations` (None and `{}` are the same); otherwise
  `ValueError` before anything is written.
- `run_game`: `advisers` must hold one leader object, built from the
  nation's `adviser` spec, for every nation with an adviser seat
  (`ValueError` otherwise). Entries for other nations are ignored. With no
  adviser seat in the game the argument is not read.
- **The seat** is `(nation, "adviser")` (`ADVISER_SEAT = "adviser"`; a
  general's id is always `g` and digits, so the two cannot meet), on its own
  thread `frontlines-adviser-<nation>`, sharing the turn's one mailbox and
  deadline with the other seats (17.10). The busy lock is per leader object,
  as before.
- **A turn,** for each nation where `adviser_called(state, ...)`:
  1. `build_adviser_briefing(...)` with the same `last_record` and `beliefs`
     as the leader's. An adviser who is not called is not briefed.
  2. He is asked with every other seat. At the deadline he has missed with
     `timeout`; a late answer is only looked at for what it cost.
  3. His answer goes through the same reading of a `LeaderResult` as a
     general's (a raise is `error: ...`, a wrong type likewise) and then
     `validate_adviser_paper(catalog, raw)`; if that raises (it should
     never), the paper is `""` and he gets the one "could not be checked"
     rejection. His `documents`, `tool_log` and `steps` are not read.
  4. `resolve_turn` is called exactly as in 17.10. Nothing of his reaches
     it.
- **`record.advisers`,** in a game where some nation has an adviser seat and
  for played turns only: a key for every nation, null for a nation that had
  no adviser at the start of the turn, otherwise:

  ```json
  {"kind": "ollama", "model": "qwen3.5:9b",
   "question": "Where is the enemy weakest?",
   "reply": {"paper": "Weakest at r13: ..."},
   "paper": "Weakest at r13: ...",
   "rejections": [],
   "missed_deadline": false, "miss_reason": null,
   "latency_s": 18.2,
   "usage": {"input_tokens": 0, "output_tokens": 0,
             "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
   "cost_usd": 0.0}
  ```

  `question` is the one he held at the start of the turn, the one he was
  asked. `reply` is the raw object made JSON-safe, null for any miss.
  `paper` is the accepted paper, `""` when there is none. An adviser who was
  not called has `missed_deadline` true, `miss_reason` `"unpaid"`, `reply`
  null, `paper` `""`, `latency_s` 0.0 and zero usage and cost. In the stage
  A game the record has no `advisers` key.
- **Money and late spend** as a general's (17.10): his `usage` and
  `cost_usd` go to his nation's row of the manifest totals, so the cost
  limit counts them; what his timed-out call turns out to cost goes to his
  nation's leader record of the next turn written and its `late_cost_usd`.
- **Three errors.** His streak is kept per nation; a turn he is not called,
  or the nation has no adviser, neither adds to it nor clears it. The
  `abort_reason` reads `"<nation>'s adviser failed N turns in a row; the
  last reason was: ..."`. Advisers are checked after leaders and generals,
  by nation.
- The command line's per-turn line names a missed adviser `<nation>
  adviser` under "missed" and an unpaid one under "unpaid".
- `resume` continues like any run: the state holds the adviser, the last
  record his paper.

### 17.27 Scripted leaders and the scripted adviser

Scripted seats read only their briefing, use no clock and no random draw for
anything of this stage, and give 0 rejections.

**A scripted leader with an adviser seat** (its `static` has `adviser`):

- When `situation["adviser"]` is null it adds one item at the end of its
  `command` list: `{"general": null, "action": "advise", "unit_ids": [],
  "directive": SCRIPTED_QUESTION}`, with `SCRIPTED_QUESTION = "How strong is
  each side on each front?"` in `scripted.py`. So it has an adviser from
  turn 1, asked from turn 2. It does so whether or not the adviser pays, and
  without checking what it can afford, as for generals (17.15 A5.7).
- It never changes the question and never dismisses him.
- **Its orders never depend on the paper.** It reads nothing of
  `situation["adviser"]` but whether it is null. It spends its points less
  `situation["command"]["due"]`, which holds the adviser's upkeep, so it
  never orders what it cannot pay.
- With a free adviser, then, a scripted game is stage A's game with an
  adviser beside it (17.29, fixed point 3).

**A scripted adviser** (`briefing.role == "adviser"`) returns `{"paper":
<text>}`, a strength count in a fixed form, built from `situation` only:

```
Strength count, turn 12. Ours: 23 units [212.0], 14 regions. Enemy: 16 regions, 9 units seen [80.5]. Fronts: r10 3 [28.0] against 5 [44.0]; r11 2 [17.5] against 0? [0.0]; +2 more. Weakest: r10.
```

- `Ours`: the nation's `units`, `strength` and `regions` in
  `situation["nations"]`. `Enemy`: the enemy's `regions` there, the number of
  entries in `situation["enemy_units"]` and the sum of their strengths; the
  word ` seen` only with fog on. Strengths have one decimal.
- `Fronts`: one entry for each entry of `situation["front"]`, in its order:
  `<region> <own units> [<own strength>] against <enemy units>[?]
  [<enemy strength>]`, the enemy units being the distinct unit ids in the
  entry's `faces`, the enemy strength the sum of the faces' strengths, and
  `?` standing when some face is not seen. Entries are joined by `; `. They
  are added in order for as long as the whole paper stays within
  `paper_max_chars`; the ones left out are counted as `; +<k> more`. With no
  front the sentence is `Fronts: none.` and there is no `Weakest`.
- `Weakest`: the front region with the lowest own strength less enemy
  strength over all entries, ties to the lowest region id.
- The same paper for every strategy; it reads no question.

### 17.28 Viewer (stage B)

From the run files only, and only when the keys are there; a stage A run and
a run without command look exactly as before. Questions and papers are
written by models, so each goes in as text, never as HTML.

It reads: `settings.adviser_nations` and each nation's `adviser` spec in the
manifest; `state.nations[x].adviser`; `record.advisers`; the events of
17.23.

It shows:

- In each nation's **Staff panel**, below the generals, an **Adviser** block
  for a nation with an adviser seat: the turn he was appointed, his question
  and its turn, the paper of this turn's record in full (all 800
  characters, wrapped), a mark for a turn he missed (with the reason) or was
  not paid, and the spec that plays him; `none` when the nation has no
  adviser this turn. A paper answering a question that has since changed
  shows the question it answered (the record entry's).
- **Log lines** for `adviser_appointed`, `question_set`, `adviser_dismissed`,
  `adviser_upkeep` and `adviser_unpaid`, in the `command` category.
- All of it in the truth view and in the nation's own view. In the enemy's
  view none of it is shown.

### 17.29 Fixed points (stage B)

1. **Command off** is still the naval-step game: both commands of 17.13
   fixed point 1 print "different: none".
2. **The stage A game.** `tools/command/baseline.py .
   tools/command/stagea_baseline.json --a-adviser none --b-adviser none`
   prints "different: none": maps, catalogs, turn files, every briefing text
   and dict of leaders and generals. The recorded file is not written again.
   Until part B4 adds the two flags the command is run without them and must
   print the same. The tool's seat key becomes (turn, nation, and the
   general's id, `adviser` for an adviser's briefing, or `""`), and it drops
   `latency_s` from the entries of `record.advisers` as it does from the
   others (B4 makes both changes).
3. **Advisers beside the stage A game.** With scripted seats and free
   advisers, every turn file of the default game equals the stage A game's
   once these are taken out: each nation's `adviser` key, the events of
   17.23, `record.advisers`, the `advise` item in `record.orders`, and
   `latency_s`. Same units, battles, regions and outcome, turn for turn. With
   `--command-cost all` the adviser's 4 points a turn make it another game.
4. **Old runs.** A stage A run, and any earlier one, loads in the viewer,
   resumes and finishes as on the old code.
5. **Signatures.** Nothing pinned in sections 3 to 17.15 is renamed or
   dropped. `create_run` and `run_game` gain one optional argument at the
   end; `Settings` and `NationState` gain fields with defaults at the end;
   `CommandItem.action` gains two values; `command.upkeep` keeps its
   signature and now counts the adviser. `resolve_turn`, `validate_orders`,
   `validate_general_orders`, `build_briefing`, `build_general_briefing`,
   `orders_schema`, `tool_specs`, `ollama_tools`, `LeaderResult`,
   `Leader.take_turn` and `make_leader` are unchanged.
6. **Determinism.** With scripted seats the same seed and settings give
   byte-identical turn files, under any `PYTHONHASHSEED` and however the
   seats' threads are scheduled (`tools/command/det.py`).
7. **Free and clean.** Scripted games with advisers, all nine pairs, give 0
   rejected orders from leaders and generals and 0 rejections for advisers,
   with `--command-cost all` and with the default.
8. **Budgets:** the five of 17.25.
9. **The rules that hold in every phase,** as 17.13 fixed point 6. The
   adviser sees the world only through his `Briefing`, and a leader object
   playing him never raises for a model-side problem.
10. A test that pins a scripted outcome of the default game keeps its seed
    (fixed point 3). One that compares whole turn files of the default game
    with stored ones needs the stored ones written again, or the two
    `none` flags.

### 17.30 Parts, and the tests each adds

B2 and B3 run side by side after B1; B5 and B6 after B4. Each part runs the
whole suite and both baseline commands (fixed points 1 and 2) before it
reports.

- **B1** (`model.py`, `data/catalog.json`, `command.py`, `orders.py`,
  `engine/resolve.py`, the catalog fixture; tests): 17.17's settings and
  rules, 17.18 to 17.21, `schema_for`'s part of 17.22, 17.23. Tests:
  `Settings` round trips and each refusal; `for_settings` strips the three
  rules and the stage A catalog is the fixture byte for byte; `Adviser`
  round trip and a turn file without the key; `clean_quoted` (control
  characters, folding, the cut with plain text, with quote marks and with
  backslashes, never over `limit + 2` once quoted); `adviser_called`,
  `adviser_upkeep` and `upkeep` free, paid, with the points short by one,
  and with generals taking the points first; every row of 17.20's table with
  and without the seat, the keep and repeat cases, `dismiss` then `advise`
  in one list; builds checked against points less the whole upkeep;
  `validate_adviser_paper` (each rejection, the cut, an empty paper, an
  extra key); `schema_for` for the three roles and the enum with and without
  the seat; the engine's five events, their order and fields, a paying
  adviser of free generals and the reverse, the engine's `ValueError`s, and
  that a turn's outcome is the same with and without an adviser in the
  state.
- **B2** (`briefing.py`; tests): 17.24, 17.25. Tests: the five budgets; the
  stage A texts and dicts for a nation without the seat; every form of the
  header, the question line and the paper line; `last` null after an
  appointment and after a dismiss and re-appoint; the adviser's static
  against the leader's part by part (no MEMORY, no ORDERS FORMAT, the paid
  sentence only when paid); the adviser's situation dict equal to the
  leader's but for `documents`; YOUR TASK in each form; no adviser event in
  any `last_turn.events`; the enemy's and a general's briefings unchanged
  in a game with advisers, fog on and off.
- **B3** (`leaders/claude.py`, `leaders/local.py`, `leaders/tools.py`; tests
  on the fake servers): the adviser's call of 17.22. Tests: one request, no
  tools, the schema, the capped `max_tokens` and `num_predict`, the context
  estimate from the capped allowance, in a game with memory; each miss
  reason; `specs_for` is `[]`; a leader's and a general's requests
  unchanged.
- **B4** (`runner.py`, `cli.py`, `tools/command/baseline.py`; tests): 17.26
  and the command line of 17.17. Tests: the seat is asked with the others
  and not when unpaid or absent; the record entry in each case and no key in
  the stage A game; totals, the cost limit and late spend; the streak and
  the abort reason; a raise and a wrong type from the adviser's object;
  `create_run` and `run_game` refusals; every flag combination of 17.17
  with its manifest; the deadline defaults; resume with an adviser, and of a
  stage A run; the first printed line.
- **B5** (`leaders/scripted.py`; tests): 17.27. Tests: the item on turn 1
  and never again; the paper's form on a hand-built situation (fog on and
  off, no front, an unseen face, a tie for weakest, more fronts than fit);
  fixed point 3 on three seeds; fixed points 6 and 7.
- **B6** (`viewer/`; the fixture run if it needs an adviser): 17.28. Checks:
  the block in each state, the enemy view, a stage A run unchanged, no
  `innerHTML`, `tests/test_viewer_syntax.py` green.
- **B7:** a fresh review of the stage, read-only.
- **B8** (`tools/command/`): `tokens.py --games` with the adviser's seat and
  the leader's new need; the nine pairs with advisers against the stage A
  arms, default and `--command-cost all`; `det.py`.

### 17.31 Decisions made while pinning stage B

Where choice 12 and the plan's outline left a detail open. The measurements
are at the end.

1. **No name and no id.** There is at most one adviser, so nothing needs to
   tell two apart, and a name could meet a general's. The seat is keyed by
   the word `adviser`.
2. **One new action word, `advise`,** with the question in `directive`: the
   strict item of 17.4 keeps its four keys, and the schema grows by one enum
   value (about 4 tokens).
3. **Dismissal is `dismiss` with `"general": null`,** not `advise` with a
   null directive. Null means "keep what stands" for a general's directive,
   and a model that repeats its `advise` item with null would otherwise
   dismiss its adviser by accident. Stage A rejected that form of `dismiss`,
   and still does for a nation without the seat.
4. **A question is at most 160 characters** (`question_max_chars`), not the
   300 of a directive: the leader's situation prints it every turn (67
   tokens at the limit), and a question is one or two sentences.
5. **Two more settings,** `adviser_nations` and `adviser_paid`, written only
   when not empty, so a stage A manifest and a stage A game's manifest need
   no migration. An adviser seat needs a staff, because the item lives in
   the `command` section.
6. **The default adviser is the side's own leader spec,** as generals are
   (plan choice 2: a feature that is off by default is never seen). One rule
   for both flags; scripted games then exercise the whole path for free; and
   with scripted seats the default game's outcomes are stage A's (17.29,
   fixed point 3), so the playtests of stage A still stand. What it costs is
   in the measurements: about 147 tokens in every leader prompt, up to 527
   (570 paying) with a full question and paper, one more model call a side
   a turn, and on Ollama about a minute of deadline. `--a-adviser none
   --b-adviser none` is the stage A game.
7. **Rules of its own.** `adviser_upkeep` is 4, the value of
   `general_upkeep`, but a rule of its own so that it can be tuned alone;
   `Catalog.for_settings` strips the three rules in the stage A game.
8. **The adviser is paid last.** An unpaid general leaves units on old
   orders; an unpaid adviser only costs a paper. `payable` is unchanged, and
   `upkeep` keeps its name and now counts both, so every caller agrees on
   what is left to spend without a change.
9. **Who pays is read from the adviser's own spec,** so `--command-cost
   claude` charges a Claude adviser beside free Ollama generals. The engine's
   upkeep step can no longer return early for a nation whose generals are
   free.
10. **`clean_quoted`.** `clean_line` cuts by characters, but the briefing
    writes the text as a JSON string, where a quote mark or a backslash is
    two characters. A paper of 800 quote marks would be about 585 tokens. Counting
    them twice at the cut makes 300 tokens a limit no paper can pass. (Stage
    A's directives and reports have the same gap; see the report to the
    coordinator.)
11. **The paper is not state.** It is in `record.advisers`, the engine never
    sees it and `resolve_turn` keeps its signature, so no paper can change
    an outcome and a scripted game stays deterministic whatever plays the
    adviser.
12. **Five events, none of them in LAST TURN.** YOUR ADVISER already says
    what stands, what was paid and why there is no paper, so the leader's
    situation grows by that section only.
13. **The adviser's situation is the leader's dict** with `documents`
    emptied: one filter, nothing to prove about what he may see. He keeps
    COMMAND, RESEARCH and SEA ZONES, since the leader may ask about any of
    them. He is shown his own last paper and nothing older.
14. **A paper written to an earlier question** is still shown, marked on the
    question line; marking it on the paper line would take the line past
    300 tokens. After a dismissal and a new appointment in one turn the old
    paper is not shown.
15. **The reply cap is 4,000 tokens,** the general's, under its own name. A
    paper needs about 300; the rest is room for a thinking model, whose
    thinking counts against the cap on both providers.
16. **`record.advisers` holds null for a nation with no adviser,** and the
    key is absent in the stage A game.
17. **A scripted leader always appoints,** also when the adviser pays, so
    the unpaid path runs in free games; and its orders never read the paper,
    because no reason to has been shown and fixed point 3 depends on it. The
    paper is a strength count, the same for every strategy.
18. **Sixty seconds more by default with an Ollama adviser:** one more
    prompt of 7,000 to 10,000 tokens and up to 1,536 of reply on the same
    GPU. A guess until one has played.
19. **Not in stage B:** tools or documents for the adviser, more than one
    adviser, an adviser for a general, a leader that picks his model, and a
    scripted leader that acts on the paper.

**Measurements** (2026-12-12, stage A code at 0974ddd with the texts of 17.25
laid over today's renderers; characters divided by 2.75; all rules on).

Turn 1, seeds 1 to 30, both nations:

| | Tokens |
|---|---|
| Leader's static, situation, tool definitions (stage A) | 6,043 to 6,091; 952 to 1,131; 2,302 |
| Added for a leader with a seat and no adviser, free / paying | 146 to 147 / 172 to 173 (bullet 100 / 126, example line 38, section 7, enum about 4) |
| YOUR ADVISER at both limits, free / paying | 388 / 404 (header 27, question 82, paper 295) |
| Adviser's static, free / paying | 5,363 to 5,410 / 5,411 to 5,458 |
| Adviser's static and situation, scripted question, no paper | 6,323 to 6,550 |
| The same with a 160-character question and an 800-character last paper | 6,694 to 6,921 (a paying adviser's static is 48 longer) |

In play, the nine scripted pairs over 60 turns. "Need" is the leader's loop
need as `local.py` counts it: static, situation and tool definitions, 64 for
the template, 1,024 of reply and 2,048 of headroom.

| | Seeds 42 and 7 (18 games, 1,388 nation-turns) | The same, `--command-cost all` (1,460) | Seeds 101 to 110 (90 games, 9,170) |
|---|---|---|---|
| Stage A: largest need / over 16,384 | 15,973 / 0 | 15,947 / 0 | 16,326 / 0 |
| Seat, no adviser: added / largest / over | 146 to 147 / 16,120 / 0 | 172 to 173 / 16,120 / 0 | 146 to 147 / 16,473 / 8 |
| Scripted adviser and paper: added / largest / over | 184 to 317 / 16,204 / 0 | 227 to 362 / 16,231 / 0 | 184 to 341 / 16,557 / 12 |
| Question and paper at their limits: added / largest / over | 526 to 527 / 16,500 / 10 | 569 to 570 / 16,516 / 1 | 526 to 527 / 16,853 / 125 |
| Adviser's prompt at the limits: median / largest | 7,323 / 10,158 | 7,451 / 10,180 | 7,418 / 10,511 |
| Scripted paper, characters: median / longest | 215 / 389 | 214 / 397 | 186 / 456 |

- **The leader's need can pass 16,384.** Stage A alone comes within 58
  tokens of it on the wider seeds (seed 106, a balanced mirror, turn 58, 101
  units). With advisers a few late turns of the largest wars pass it: 8 of
  9,170 nation-turns for the seat alone, 12 with the scripted paper, 125
  (1.4%) if every question and paper were full length. On Ollama the leader
  then takes the 32,768 context for the rest of the game; nothing fails.
  The stage A handoff's "15,909" is the first column without the template's
  64. The paper line is the 295 of it that choice 12 set; a shorter
  `paper_max_chars` is the rule to turn if the owner's GPU minds (500
  characters would take 109 tokens off the worst case).
- **The adviser's own call** needs, at its largest measured prompt, 12,111
  tokens with a 1,536-token reply and 14,575 at the 4,000 cap: it fits the
  16,384 context and has never needed 32,768. It fits 8,192 on 4 of 9,170
  turns, so in practice it runs at 16,384, the size a leader on the same
  model already uses.
- **A general's prompt** is unchanged, byte for byte.
- On Claude the adviser's static is one cached block of its own of about
  5,400 tokens, well over the smallest cacheable prefix of the current
  models.
- Not measured, since no model has played an adviser: how long the call
  takes, whether a small model writes a useful paper or a leader uses one,
  and whether a Claude adviser at high effort hits the 4,000 cap
  (`truncated`), the open risk of 17.15 A3.6.

**Coordinator's ruling on the crossing (2026-12-12):** keep `paper_max_chars`
800 and advisers on by default. The crossings come only late in 60-turn wars
of 100 or more units, where stage A alone is already within 58 tokens of
16,384, so they belong to the size of the war, not to the adviser; a 500-
character paper would not prevent them. Games on Ollama, the only seats that
pay for a larger context, are short and their armies small. B8 measures the
leader's need again on the built code; if a model game ever crosses, the
first lever is `paper_max_chars`.

B8 measured it on the built code over the whole wide set (1,080 games), not
seeds 101 to 110: the stage A game itself passes 16,384 on 230 nation-turns
(24 games, largest 16,726), so the "58 tokens short" above holds for those
ten seeds only; with free scripted advisers 994 of 109,526 nation-turns
pass it (0.9%, largest 16,968), with every question and paper at full
length 3,036 (2.8%, largest 17,252), all at turn 32 or later with 79 units
or more. The ruling stands on these numbers (Phase 6 decisions in
`docs/findings.md`).

### 17.32 Decisions made while building stage B

**B1 (settings, state, validation, engine):**

1. In the turn file `adviser` follows `generals` in a nation's object; in the manifest `adviser_nations` and `adviser_paid` follow `command_paid`. `Settings.from_dict` reads the adviser lists whether command is on or not; with command off `adviser_nations` is refused ("settings adviser_nations names 'x', which is not in command_nations"), and `adviser_paid` must be within `adviser_nations`.
2. `clean_quoted` folds whitespace first (line separators as whitespace, other control characters dropped), then trims by width, `"` and `\` counting 2: quoted, the result is never longer than `limit + 2`.
3. `adviser_called` reads the points as `max(0, points)` less what the generals cost; a rule of 0 or a free adviser is always called.
4. `_check_command`: the action is checked first; `advise` is handled before the `general` check, so its `general` and `unit_ids` are never read; a directive that is neither a string nor null is rejected with or without an adviser. A kept question is `advise` with `directive=None`; a repeated equal question is accepted and the engine writes no event. `dismiss` with `"general": null` and a seat ignores `unit_ids` and `directive`.
5. `validate_adviser_paper(None)` is one "not an object" rejection (a general's None gives none; the runner validates answers only). A non-string `paper` is reported first, other keys in their order.
6. The engine takes the whole `due` in one step; `command_upkeep.cost` is the generals' share, written only when they pay and it is above 0. An adviser dismissed this turn pays this turn's upkeep (upkeep comes before the items); one appointed this turn pays from next turn. "An adviser without a seat" raises with command off too.
7. `schema_for` caches the leader schema by (flags, whether the static has `adviser`); the `command` property with the seat is stage A's with the enum `["assign", "dismiss", "advise"]`.

**B2 (briefings):**

1. "When he pays" in the texts means `static["adviser"]["upkeep"] > 0`, as for generals; a paying adviser with a rule of 0 reads as free.
2. The header's points use `_plural` ("1 point"); `last` is null when `appointed_turn >= state.turn`.
3. The adviser's "Rejected last turn:" lines stop after 30, then one "... and k more" line, as the leader's list is capped; the dict keeps them all.
4. An adviser situation with no `adviser` entry (hand-built only) prints "Question from your leader: none". `situation["adviser"]` comes last; `static["adviser"]` after `command`; the adviser's static has `"role"` first.
5. Budget 3 "with a last paper" is measured on the briefing for turn 2, since no paper can show on turn 1. The pinning draft's "6,694 to 6,921 free" used the paying static: built, free is 6,664 to 6,890 and paying 6,712 to 6,938. The whole YOUR ADVISER section is 403 tokens at its limits (the draft's 404 counted a trailing blank line).

**B3 (providers):**

1. A provider recognises an adviser only by `static.get("role") == "adviser"`; a leader's static that carries `adviser` still plays the tool loop. An adviser always takes the single call, whatever `memory` says.
2. Both providers cap the reply at their own `ADVISER_MAX_TOKENS` (4000, independent of `GENERAL_MAX_TOKENS`); Ollama's context estimate and growth check use the capped allowance, as for a general. A truncated reply is a miss at once, with no second ask.
3. `specs_for` returns `[]` for an adviser; with `adviser` but no `command` a static reads as a plain leader's. No server-side fallbacks were added to the Claude request (A3.6 stands); a Claude adviser at high effort may come back `truncated` at the 4,000 cap, as a general may: open until credentials exist.

**B4 (runner and command line):**

1. The adviser's seat is `(nation, "adviser")` on thread `frontlines-adviser-<nation>`. `create_run` also refuses, before writing, a nation in `adviser_nations` without a staff; `run_game` needs an object with a callable `take_turn` for each seat nation and never reads `advisers` in a game with no seat.
2. A `validate_adviser_paper` that raises gives the leader's and general's single "could not be checked" rejection. `record.advisers` is null for every nation with no adviser in the state when the turn began.
3. The command line calls `create_run` and `run_game` without the new arguments when there is no seat. Deadline notes: "(the default with local generals and a local adviser)" 480, "(the default with a local model and a local adviser)" 360, "(the default with a local adviser)" 180. An adviser spec other than `none` for a side whose generals are `none` is an error; either adviser flag with `--no-command` is one too. The end-of-game summary names each adviser spec.
4. Fixed point 2 is `tools/command/baseline.py . tools/command/stagea_baseline.json --a-adviser none --b-adviser none`. Without the flags every entry differs, as 17.17 means (the seat adds the three catalog rules, the COMMAND bullet, YOUR ADVISER and `record.advisers`); on the 72 baseline games the default and `none none` give the same map, a catalog differing only by the three rules, and turn files equal once `record.advisers` is removed (2,389 turns).

**B6 (viewer):**

1. A nation has an adviser seat for the viewer if `settings.adviser_nations` or its manifest `adviser` spec says so, or a turn shows an adviser or a record for one. The block sits under the generals in the Staff panel (a panel of its own when the nation has no generals block); the enemy's view drops it with the rest of that nation's panel, and the five events go in the Command log category, filtered by nation.
2. Question shows the state's current question; an "Answered" line shows the record's question when it differs or after a dismissal. On the turn he is dismissed his last paper still shows ("he answered before he went"). The log lines' wording is the viewer's own.

**B5 (scripted leader and adviser):**

1. The 17.27 example said "Weakest: r11", against its own rule (r10's 28.0 − 44.0 is lower); corrected to r10.
2. Weakest compares own strength less enemy strength rounded to one decimal, as printed, so differences that print the same tie; ties go to the lowest region id (`_region_key`, r9 before r10). It is taken over every front, those left out by `+k more` too.
3. Entries are added in front order while the paper with the next entry and the new `+k more` still passes `clean_quoted` unchanged; with none fitting the sentence is `Fronts: +<k> more.`. Plurals stay fixed ("1 units"), as the form has them.
4. The scripted question is `SCRIPTED_QUESTION`, "How strong is each side on each front?". The `advise` item is the last command item, after the return-to-leader item, on the turn the leader's situation shows no adviser (turn 1 in play). The adviser makes no random draw and returns no documents.
5. `tools/command/det.py`'s hash-seed half plays through `play.py`, which seats no adviser; B8 gives `play.py` adviser specs. Until then determinism with advisers was checked through the command line: the nine pairs on seeds 42 and 7, default and `--command-cost all`, under two `PYTHONHASHSEED` values, 0 of 1,405 turn files differ.
6. Measured on the nine pairs, seeds 42 and 7, 60 turns: 1,352 papers, median 214 characters, longest 389; with `--command-cost all`, 138 unpaid adviser turns. 0 rejections from leaders, generals and advisers.

**Stage B review (a fresh reviewer, 2026-12-12) and what was done:** no high- or medium-severity defect. The reviewer ran the suite, fixed points 2 and 3, resume against straight play (an unpaid stretch, just after the appointment, the stage A game, and a stage A run resumed on stage B code), two hash seeds, fog (the enemy's and every general's briefings byte-identical with and without the other side's adviser), upkeep never below 0, a crafted run (an adviser that raises, returns a list, times out with late spend, sends stray keys or an 800-character paper of quotes, backslashes and HTML; a question changed, dismiss and re-appoint in one turn), 20,000 fuzzed papers, every CLI refusal, and every turn of the viewer in each view.

1. A stray reply key holding line breaks was printed whole in the "Rejected last turn:" line of the seat's own next prompt, so a model could write fake lines into it (an adviser's, or a general's since stage A), and the number of such rejections had no limit. Fixed: a stray key is named on one line (`clean_line`) and cut to 40 characters, the first five are named, and the rest are counted in one more rejection ("k more keys were ignored").
2. After a dismiss and a new appointment in one turn with the same question, the viewer showed the old adviser's paper under the new one unmarked. Fixed: the "Answered" line shows then too.
3. CLAUDE.md's layout line for `command.py` now names the adviser.
4. Kept, as specified: the paper's 300-token limit holds under the characters ÷ 2.75 measure only (800 CJK or emoji characters are more tokens; Ollama then misses for no fit and grows its context, nothing breaks); format characters such as U+202E pass through questions and papers (control characters and line separators are removed or folded); a dismissed adviser is asked and charged on his last turn but his paper is never shown to the leader; three `error:` misses in a row by an adviser abort the game, as for any seat; with fog off a paying adviser's upkeep shows in the enemy's view of the points, as generals' does; the `command` schema's description still says "Changes to your generals" (17.20 changes only the enum).
5. Budget 3 (7,100) holds on seeds 1 to 30, as pinned; on seed 42 a paying adviser's turn-2 prompt with an ordinary paper is 7,131. B8 measures the prompt in play.

## 18. Phase 7 stage A: collapse and structured peace

Stage A of `docs/phase7-plan.md` (its section 2 and choices 1 to 9 and 13 to
15 as far as they touch stage A), all fifteen defaults approved. Where the
plan and this section differ, this section holds; 18.14 lists the differences
and what was decided while pinning. Stage B (leader-designed units) is not
pinned yet.

**Collapse is in play** when the new `collapse` setting is on, and **peace is
in play** when the new `peace` setting is on. Each works without the other.
Everything in this section happens only when its feature is in play. A game
with both off, or begun before this phase (its manifest has neither key),
plays exactly as in phase 6: the same `map.json` and `catalog.json`, the same
turn files byte for byte, the same briefing texts and dicts, the same orders
schema, tool definitions and validation.

A nation **collapses** when it has held `collapse_limit` regions or fewer
(18.3) at the end of `collapse_turns` turns in a row; it loses. Its **collapse
clock** is the number of turns in a row it has ended at or under the limit
(0 when it holds more). An **offer** is `peace` (a draw) or `surrender` (the
offering nation loses); it is made with the `peace` key of a leader's orders
(18.4). An offer made in turn t is **standing** in turn t + 1: the enemy sees
it in its briefing for that turn and may take it with that turn's orders.
Untaken, it **lapses** at the start of turn t + 1 and is gone. The **quiet
count** is the number of turns in a row in which no region changed hands.

"The turn" below means the turn being resolved, number `state.turn + 1` of
the input state.

### 18.1 Settings, manifest, catalog and command line

```python
@dataclass
class Settings:
    ...
    collapse: bool = False     # phase 7: a nation held to few regions loses
    peace: bool = False        # phase 7: offers of peace and surrender
```

- `to_dict` writes `"collapse": true` only when `collapse` is on and
  `"peace": true` only when `peace` is on, in that order, after the adviser
  keys (the last keys of the object). `from_dict` reads each with `_bool`, as
  `command` is read; an absent key is off.
- Neither setting needs the other or any other setting. Both work with fog,
  memory, the economy, supply, tech, navy and command each on or off, and on
  a flat map.
- **Manifest.** Only the two settings keys. No nation object changes.
- **Catalog.** Three new rules, written at the end of `rules` in
  `frontlines/data/catalog.json` in this order, after the adviser rules:

  | Rule | Group (`model.py`) | Default | Meaning |
  |---|---|---|---|
  | `collapse_region_share` | `COLLAPSE_RULE_DEFAULTS` | 0.1 | share of the map's regions at or under which a nation's clock runs (a number, 0 to 1) |
  | `collapse_turns` | `COLLAPSE_RULE_DEFAULTS` | 3 | turns in a row at or under the limit that make a collapse (a whole number, 1 or more) |
  | `peace_earliest_turn` | `PEACE_RULE_DEFAULTS` | 10 | first turn in which `offer_peace` may be sent (a whole number, 1 or more) |

  `Catalog.from_dict` refuses a value outside its range, as for the earlier
  groups; `_num` keeps a whole number whole, so `catalog.json` writes `3` and
  `10`, not `3.0`. `Catalog.rule` falls back to the two groups' defaults.
  `Catalog.for_settings` removes the two collapse rules when `collapse` is off
  (`has_collapse_content`) and `peace_earliest_turn` when `peace` is off
  (`has_peace_content`), each independently of the other and of what it does
  for tech, navy, command and the adviser. So the `catalog.json` of a default
  game with `--no-collapse --no-peace` is phase 6's file byte for byte: new
  fixture `tests/fixtures/catalog_phase6.json`, written from the catalog as
  it was before this stage. `catalog_naval.json` and `catalog_stagea.json`
  keep matching their games with the new flags added.
- **Command line, `run`:**
  - `--no-collapse` turns collapse off and `--no-peace` turns peace off.
    Without them both are on.
  - The first printed line gains `, no collapse` and `, no peace`, in that
    order, directly after `, no command`, when the flag was given.
- `resume` reads both settings from the manifest and takes no new flag. A
  phase 6 run resumes with both off and finishes as on the old code.

### 18.2 State and turn file

```python
@dataclass
class GameState:
    ...
    collapse: dict[str, int] | None = None      # collapse on: each nation's clock
    quiet_turns: int | None = None              # peace on: the quiet count
    peace_offers: dict[str, str] | None = None  # peace on: offers made last turn,
                                                # nation id -> "peace" | "surrender"
```

- `setup.initial_state` sets `collapse` to `{nation: 0}` for every nation
  when collapse is on, and `quiet_turns` to 0 and `peace_offers` to `{}` when
  peace is on. Each stays `None` when its feature is off.
- In the turn file's `state` the three keys come last, in the order above,
  each only when it is not `None`: `"collapse": {"ardenia": 0, "valmark":
  2}` (nations sorted), `"quiet_turns": 12`, `"peace_offers": {"valmark":
  "peace"}` (nations sorted; `{}` when there is none). `from_dict` reads
  each from its key's presence; it refuses a clock or count that is not a
  whole number of 0 or more, a `collapse` that does not name exactly the
  state's nations, an offer whose nation is not one of them, and a kind
  other than `peace` or `surrender`. `copy()` copies both dicts.
- Everything a turn needs is in the state, so a resumed game equals one
  played straight.
- `resolve_turn` raises `ValueError` when the settings and the state
  disagree: `collapse` on and `state.collapse` `None` or the reverse; `peace`
  on and `quiet_turns` or `peace_offers` `None`, or the reverse.
- `state.outcome` gains the types and the field of 18.5.

### 18.3 `frontlines/endings.py` (new)

Pure functions: no randomness, no files. It imports `model` only. The texts
that show these things live with their readers (`briefing.py`, `cli.py`, the
viewer); this module holds the rules and the names.

```python
PEACE_VALUES = ("offer_peace", "offer_surrender", "accept")  # the orders' values
PEACE_NONE = "none"                                          # the schema's "nothing"
OFFER_KIND = {"offer_peace": "peace", "offer_surrender": "surrender"}
OUTCOME_TYPES = ("collapse", "mutual_collapse", "peace", "surrender")
QUIET_SHOWN_FROM = 3          # the quiet count shows in ENDINGS from this value

@dataclass(frozen=True)
class Agreement:
    kind: str                 # "peace" | "surrender"
    by: str | None            # whose offer was taken (the surrendering nation for
                              # "surrender"); None when both offered peace this turn
                              # or both surrenders were accepted
    winner: str | None        # the nation that accepted a surrender; None for peace

def collapse_limit(game_map: GameMap, catalog: Catalog) -> int: ...
def regions_held(state: GameState, nation_id: str) -> int: ...
def clocks_after(state: GameState, game_map: GameMap, catalog: Catalog,
                 before: dict[str, int]) -> dict[str, int]: ...
def collapsed(clocks: dict[str, int], catalog: Catalog) -> tuple[str, ...]: ...
def normalize_peace(value: object) -> str | None: ...
def agreement(state: GameState, peace: Mapping[str, str | None]) -> Agreement | None: ...
def new_offers(peace: Mapping[str, str | None]) -> dict[str, str]: ...
```

- `collapse_limit` is `max(1, floor(round(len(game_map.regions) *
  share, 9)))` with `share` the catalog's `collapse_region_share`; the
  rounding keeps float error from taking a whole product below itself. 30
  regions and 0.1 give 3. Sea zones are not regions and do not count.
- `regions_held` counts the regions whose owner is the nation.
- `clocks_after` is, for each nation of `before` (sorted), `before[n] + 1`
  when `regions_held(state, n) <= collapse_limit`, else 0. `state` is the
  state after the turn's captures.
- `collapsed` is the nations whose clock is at least `collapse_turns`,
  sorted.
- `normalize_peace` turns an orders value into one of `PEACE_VALUES` or
  `None`: `None` stays `None`; a string is stripped, lower-cased, and each run
  of spaces or hyphens becomes `_`; then `""` and `"none"` give `None` and a
  value in `PEACE_VALUES` gives itself. Anything else raises `ValueError`
  (validation turns that into a rejection, 18.4).
- `agreement` reads the standing offers `state.peace_offers` and `peace`,
  each nation's validated value for the turn (a nation that sent nothing or
  missed its deadline has `None`). With A and B the two nations, in order:
  1. **Surrender.** If B's surrender stands and A sends `accept`: when A's
     surrender also stands and B also sends `accept`, it is
     `Agreement("peace", None, None)`; otherwise `Agreement("surrender", B,
     A)`. The same with A and B swapped.
  2. **Peace.** If B's peace stands and A sends `accept` or `offer_peace`:
     `Agreement("peace", B, None)`. The same with A and B swapped.
  3. **Both offer.** If both send `offer_peace`: `Agreement("peace", None,
     None)`.
  4. Otherwise `None`.

  Only an offer of the same kind takes a standing one: `offer_peace` takes a
  standing peace, never a standing surrender; `offer_surrender` takes
  nothing. Two standing offers of peace cannot occur (rule 3 ends that game
  the turn they are made).
- `new_offers` is `{n: OFFER_KIND[v]}` for each nation whose value is
  `offer_peace` or `offer_surrender`, nations sorted.

### 18.4 The `peace` key

```python
@dataclass
class ValidOrders:
    ...
    peace: str | None = None     # "offer_peace" | "offer_surrender" | "accept" | None
```

`validate_orders` checks `peace` after the command items and before
`message` and `commentary`. A rejected value leaves `peace` `None`; nothing
else in the orders is affected. The rejected order is `{"peace": <the value
as sent, through _echo>}`.

| Value sent | Peace in play | Result |
|---|---|---|
| absent, `null`, `""`, `"none"` (any case, spaces) | either | `None`, no rejection |
| anything else | off | rejected: `there is no peace in this game; the peace order was ignored` |
| a non-string, or a string that is not one of the four after `normalize_peace` | on | rejected: `peace must be "none", "offer_peace", "offer_surrender" or "accept"; it was ignored` |
| `offer_peace`, the turn before `peace_earliest_turn` | on | rejected: `"offer_peace" is allowed from turn <earliest>; this is turn <turn>` |
| `accept` with no standing enemy offer | on | rejected: `there is no enemy offer to accept; the peace order was ignored` |
| `offer_peace`, `offer_surrender`, `accept` otherwise | on | accepted, normalized |

- `offer_surrender` is allowed on every turn. Any value is allowed on the
  final turn (an offer made then can never be taken).
- With peace off, a value such as `"offer_peace"` is rejected; one that
  normalizes to nothing is not, so a phase 6 leader's orders validate as
  before.
- A general's and an adviser's orders have no `peace`; a `peace` key there
  is a stray key and is rejected as any stray key is (17.5, 17.20).
- **Schema.** `schema_for(static)` adds, when `"peace" in static`, the
  property

  ```json
  "peace": {"type": "string",
            "enum": ["none", "offer_peace", "offer_surrender", "accept"],
            "description": "See PEACE."}
  ```

  directly before `message` (before `commentary` without fog), and `peace`
  in `required` in the same place. Without peace the schema is phase 6's
  byte for byte. A general's and an adviser's schemas never change.
- **Engine checks.** `resolve_turn` raises `ValueError` for a `peace` value
  validation would refuse: any value with peace off, an `accept` with no
  standing enemy offer, `offer_peace` before `peace_earliest_turn`.

### 18.5 Turn resolution

**Step 0, agreement** (peace in play): after the consistency checks and
before anything else, `endings.agreement(state, peace)` with each nation's
`orders.peace` (`None` for a nation with no orders).

- **An agreement ends the war at once.** The events are one
  `peace_agreed` and the `game_over`. The new state is a copy of the input
  in which only these change: `turn` +1, `date` moved on by
  `months_per_turn`, `status` `finished`, `outcome` set, `peace_offers`
  `{}`. No order of either nation or of any general is applied; nothing
  moves, fights, recovers, is built, researched, paid or earned; no
  upkeep is charged; `income` keeps its input value; `quiet_turns` and the
  clocks do not change; no `peace_lapsed` or `peace_offered` event is
  written. The outcome is
  `{"type": kind, "winner": winner, "by": by, "turn": <the turn>,
  "strength": strength_summary(<the new state>)}`, with the values of the
  `Agreement`.
- **Otherwise** step 0 writes a `peace_lapsed` event for each standing
  offer (nations sorted), then a `peace_offered` event for each new offer
  (`new_offers`, nations sorted), and sets `peace_offers` to the new
  offers. The turn then runs steps 1 to 6 as before. An offer recorded in a
  turn that ends the game at step 6 stays in the final state; nothing reads
  it.

**Step 6** becomes, after `general_retired`:

- **6a. Clocks.** With collapse in play, `collapse` becomes `clocks_after`
  of the state after the turn's captures. For each nation (sorted) whose new
  or old clock is above 0, a `collapse_clock` event `{nation, regions,
  turns}` (regions held, the new clock); a reset therefore writes `turns`
  0. With peace in play, `quiet_turns` becomes `quiet_turns + 1` when the
  turn wrote no `capture` event, else 0. Both run on every turn, the last
  one too and one in which a capital falls.
- **6b. Capitals,** as before: `capital_capture` or `mutual_capture`.
- **6c. Collapse,** with collapse in play and no outcome from 6b:
  `collapsed(collapse)` of one nation gives `{"type": "collapse", "winner":
  <the other>, "by": <the collapsed nation>, ...}`; of both, `{"type":
  "mutual_collapse", "winner": null, "by": null, ...}`.
- **6d. Era end,** as before, when neither 6b nor 6c ended the game.

Each outcome sets `status` `finished` and writes `game_over` with the
outcome, as before.

**Outcome** (3.4): `"type"` gains `collapse`, `mutual_collapse`, `peace` and
`surrender`. These four, and only these, carry `"by"`, written between
`"winner"` and `"turn"`. `peace` and `mutual_collapse` are draws (`winner`
null). `capital_capture`, `mutual_capture` and `era_end` outcomes are
unchanged byte for byte. `strength` is `strength_summary` of the new state, as
before.

**Event order,** peace and collapse in play: `peace_lapsed`,
`peace_offered`, then step 1 onwards as before through `general_retired`,
then `collapse_clock`, then `game_over`. On an agreement: `peace_agreed`,
`game_over`.

New events (section 3.5):

| Type | Fields | When |
|---|---|---|
| `peace_offered` | `nation`, `kind` (`peace` \| `surrender`) | step 0, a new offer |
| `peace_lapsed` | `nation`, `kind` | step 0, a standing offer not taken |
| `peace_agreed` | `kind` (`peace` \| `surrender`), `by` (as the outcome's) | step 0, an agreement |
| `collapse_clock` | `nation`, `regions`, `turns` (the new clock) | step 6a, a clock above 0 before or after |

### 18.6 Fog

- Offers, clocks, the quiet count and the four events are public, with fog
  on or off, as ownership is. `fog.py` does not change; `beliefs` do not
  change.
- `_fogged_outcome` keeps `by` (it removes only `strength`).
- In `last_turn.events` (7.7 and the fog-off digest) the only new event is
  `peace_lapsed`, shown to both nations with fog on or off. Offers and clocks
  are shown in ENDINGS instead (18.7); `peace_agreed` ends the game, whose
  `game_over` is shown as before.

### 18.7 Briefing

`build_briefing`, `build_general_briefing` and `build_adviser_briefing` keep
their signatures.

**Static dict.** `static["collapse"] = {"limit": <collapse_limit>, "turns":
<collapse_turns>}` with collapse in play, and `static["peace"] =
{"earliest_turn": <peace_earliest_turn>}` with peace in play, both after the
existing keys. `static["rules"]` holds the new rules as the catalog does.
`GENERAL_STATIC_DROPPED` gains `collapse` and `peace`, and a general's
`rules` drop the three new rules, so **a general's two texts are
byte-identical to phase 6's for the same state.** The adviser's static is
the leader's as before (17.25), so he reads GOAL and PEACE; he has no ORDERS
FORMAT and his schema has no `peace`.

**Situation dict.** `situation["endings"]`, present when collapse or peace
is in play, absent otherwise: `"clocks": {nation: clock}` (both nations,
collapse in play), `"quiet_turns": <count>` and `"offers": {nation: kind}`
(the standing offers, peace in play). It is built in `_nation_view` and is
the same for both nations, fog on or off. The adviser's situation dict has
it as the leader's does.

**GOAL** (the leader's and the adviser's static text, collapse in play).
In the GOAL paragraph, directly after "A nation that holds the other's
capital at the end of a turn wins.", one sentence, joined by a space:

```
A nation holding 3 regions or fewer at the end of 3 turns in a row collapses and loses.
```

(`{limit} region(s)`, `{turns} turn(s)`, singular for 1.) `_shared_rules_lines`
writes it only when `"collapse" in static`; a general's static has no such
key.

**PEACE** (peace in play), after the blank line that follows "Each turn is
...", before HOW A TURN IS RESOLVED, followed by a blank line:

```
PEACE
- "offer_peace" (from turn 10) proposes a draw; "offer_surrender" proposes your defeat.
- The enemy sees an offer next turn and may "accept" it (or answer peace with peace); the war then ends at once, before any order of that turn. Otherwise the offer lapses.
- "accept" takes the enemy's offer shown under ENDINGS. Surrender is final.
```

(`10` is `peace_earliest_turn`.) Written only when `"peace" in static`.

**ORDERS FORMAT** (peace in play): the key count goes up by one
(`_COUNT_WORDS` gains `11: "eleven"`; the default game says "these eleven
keys"); the example gains ` "peace": "none",` directly after the `command`
line (before ` "message": null,`, or before `commentary` without fog); and
the rule lines gain, after the `- command:` line (where command is in play)
and before the `- message:` or `- commentary:` line:

```
- peace: "none", or a value from PEACE.
```

**ENDINGS** (the situation text), directly after the TURN line and the
blank line that follows it (before YOUR DOCUMENTS, or NATIONS without
memory), only when some line below applies, followed by a blank line. Lines,
in this order, each only when it applies:

```
ENDINGS
- Collapse: you hold 2 regions, turn 2 of 3 at 3 or fewer.
- Collapse: Valmark holds 3 regions, turn 1 of 3 at 3 or fewer.
- Valmark offers peace (a draw); "accept" ends the war now.
- Your offer of peace stands this turn; Valmark may accept it.
- No region has changed hands for 12 turns.
```

- Clock lines: the nation's own when its clock is above 0, then the enemy's
  when above 0 (collapse in play). `{regions}` is `nations[x]["regions"]`,
  `{clock}` the clock, `{turns}` and `{limit}` from the static; the enemy is
  named by its name (`static["enemy"]["name"]`).
- Offer lines (peace in play): the enemy's standing offer, then the nation's
  own. The enemy's: `- {Enemy} offers peace (a draw); "accept" ends the war
  now.` or `- {Enemy} offers to surrender (you win); "accept" ends the war
  now.` The own: `- Your offer of peace stands this turn; {Enemy} may accept
  it.` or `- Your offer to surrender stands this turn; {Enemy} may accept
  it.`
- Quiet line: peace in play and the quiet count at least `QUIET_SHOWN_FROM`
  (3): `- No region has changed hands for {n} turns.`
- The game-over line and `last_turn` keep their forms; the new outcome types
  print through the existing generic line.

**LAST TURN.** A `peace_lapsed` event is one line: the nation's own offer,
`- Your offer of peace lapsed: {Enemy} did not accept it.` (or `of peace`
→ `to surrender`); the enemy's, `- {Enemy}'s offer of peace lapsed.` (or
`to surrender`). `past_turn_text` shows it the same way.

**Budgets,** tested as 17.9's are (characters divided by 2.75), on the
default 30-region game with every rule on, seeds 1 to 30, both nations:

1. A leader on turn 1: its static text, situation text and tool definitions
   together are at most **250 tokens** more than with `--no-collapse
   --no-peace` (measured 225 to 226: static +492 characters, tools +129).
2. The ENDINGS block is at most **100 tokens** for the hand-built worst
   case: an enemy clock at 2 of 3 holding 3 regions, a standing enemy
   surrender, a standing own surrender, and a quiet count of 59 (measured
   92). The same with both clocks is reported, not bounded (114; it was not
   reached in 1,080 games).
3. The adviser's static text is at most **5,700 tokens** (5,519 to 5,615),
   and his static and situation texts together on turn 2 with a question and
   a last paper at their limits at most **7,300** (6,820 to 7,095). 17.25's
   5,600 and 7,100 hold for `--no-collapse --no-peace`.
4. A general's two texts are byte-identical to phase 6's for the same state.
5. `static_text()` is byte-identical on every turn of a run for the leader
   and the adviser.

### 18.8 Tools (`leaders/tools.py`)

`specs_for` takes the schema from `schema_for`, so `submit_orders` carries
`peace` exactly when the static has `peace`. `_structured_keys` does not
change (`peace` is a string). In `_decode_strings`, when the session's static
has `peace` and the decoded orders have the key, the value is recovered the
way `research` is, never raising: a list of exactly one string becomes that
string; a string that parses as JSON to a string (`"\"accept\""`) becomes
that string. Anything else is left for `validate_orders`.

### 18.9 Runner and command line

- `runner.py` needs no change beyond passing the settings through; the
  manifest's `outcome` is the state's, so it carries the new types and `by`.
  `create_run`, `run_game` and `resume` keep their signatures.
- **The turn line** (`cli.py`) gains two parts after `unpaid:`, each only
  when it has entries: `offers: ` and the turn's `peace_offered` events as
  `<nation> <kind>` joined by `, ` (`offers: valmark peace`), and `collapse:
  ` and the turn's `collapse_clock` events with `turns` above 0 as `<nation>
  <turns>` (`collapse: ardenia 2`).
- **`_outcome_text`** (the Outcome line of the end-of-game summary) gains:

  | Type | Text |
  |---|---|
  | `collapse` | `{Winner} ({winner}) won: {By} ({by}) collapsed on turn {turn} ({date})` |
  | `mutual_collapse` | `draw: both nations collapsed on turn {turn} ({date})` |
  | `peace`, `by` set | `draw: peace on turn {turn} ({date}), offered by {By} ({by})` |
  | `peace`, `by` null | `draw: peace on turn {turn} ({date}), agreed by both` |
  | `surrender` | `{Winner} ({winner}) won: {By} ({by}) surrendered on turn {turn} ({date})` |

  The rest of the summary does not change.

### 18.10 Scripted leaders

`leaders/scripted.py` adds `peace` to a leader's orders only when its
static has `peace`, as the last key before `message` (before `commentary`
without fog), so its orders follow the schema. Generals and advisers never
send it. No random draw is made, so scripted games stay deterministic.

```python
SCRIPTED_PEACE_QUIET = 10        # quiet turns before a scripted peace
SCRIPTED_PEACE_REGIONS = 10      # regions each nation must hold for it
```

The **condition** is: `endings["quiet_turns"]` at least 10 and both nations'
`nations[x]["regions"]` at least 10. The value is the first that applies:

1. The enemy's surrender stands: `accept` (every strategy).
2. The enemy's peace stands and the condition holds: `accept` (every
   strategy).
3. Balanced, collapse in play, its own clock at least 1: `offer_surrender`.
4. Balanced or turtle, the condition holds and the turn is at least
   `peace_earliest_turn`: `offer_peace`.
5. Otherwise `"none"`.

The aggressor never offers. Without collapse in play balanced never
surrenders. Every value is valid by construction: 0 rejections (fixed
point 5).

### 18.11 Viewer

- **Banners** (`renderOutcome`): `collapse`: `{BY} COLLAPSED` in the
  winner's colour; `surrender`: `{BY} SURRENDERED` in the winner's colour;
  `peace`: `PEACE SIGNED`, drawn as a draw; `mutual_collapse`: `DRAW — BOTH
  NATIONS COLLAPSED`. `{BY}` is the nation's name in capitals.
- **Sentences** (`outcomeSentence`): `collapse`: `Game over on turn {n}:
  {By} collapsed. {Winner} wins.`; `mutual_collapse`: `Game over on turn
  {n}: both nations collapsed in the same turn. A draw.`; `peace` with
  `by`: `Game over on turn {n}: {Other} accepted {By}'s offer of peace. A
  draw.`; `peace` without: `Game over on turn {n}: both nations agreed to
  peace. A draw.`; `surrender`: `Game over on turn {n}: {By} surrendered to
  {Winner}.`
- **Log:** the four events in a new category `endings`, titled "Peace and
  collapse". The lines' wording is the viewer's own; `collapse_clock` with
  `turns` 0 reads as the clock stopping.
- **Clock badge:** on a nation's entry in the strip, `collapse {clock}/{turns}`
  while `state.collapse[nation]` is above 0 (`{turns}` from the run's
  `catalog.json`, `collapse_turns`).
- **Offer mark:** on the offering nation's strip entry, `offers peace` or
  `offers surrender` while `state.peace_offers` has its offer.
- A run without the new keys looks as before. No `innerHTML`; unknown
  event types are still ignored.

### 18.12 Fixed points

1. **Phase 6.** `tools/command/baseline.py . tools/endings/phase6_baseline.json
   --no-collapse --no-peace` prints `different: none` (the file was recorded
   at the commit this stage starts from). Until A3 adds the flags, the check
   is the same command without them (both settings are off by default until
   then).
2. **The older fixed points,** with the flags added: `naval_baseline.json`
   with `--no-command --no-collapse --no-peace`, and `stagea_baseline.json`
   with `--a-adviser none --b-adviser none --no-collapse --no-peace`. A3
   writes these commands into `tools/command/README.md`.
3. **For stage B,** the coordinator records `tools/endings/stagea_baseline.json`
   with today's default (both on) at the end of stage A.
4. **Resume.** Phase 6 runs resumed on the new code finish as on the old,
   byte for byte; a stage A run resumed at an offer standing, a clock at 2
   and a quiet count of 9 equals one played straight.
5. **Rejections.** Scripted leaders, generals and advisers: 0 rejected
   orders, on the plan's set and the wide set, both settings on.
6. **Signatures.** `LeaderResult`, `Leader.take_turn`, `make_leader`,
   `build_briefing`, `validate_orders` and `resolve_turn` keep theirs.
7. **Reproduction.** Endings change nothing before the turn that ends a
   game, so the built engine's scripted games give the numbers measured
   after the fact (18.14) on the wide set (seeds 101 to 160 and 201 to 260,
   the nine strategy pairs, 1,080 games, the default 60 turns):

   | Arm | collapse | surrender | capital capture | peace | era end | turns played |
   |---|---|---|---|---|---|---|
   | `--no-collapse --no-peace` | 0 | 0 | 323 | 0 | 757 | 54,763 |
   | `--no-peace` | 563 | 0 | 136 | 0 | 381 | 40,199 |
   | default (both on) | 375 | 194 | 123 | 248 | 140 | 30,281 |

   `mutual_capture` and `mutual_collapse` are 0 in every arm. With both on
   the median game ends on turn 21. On the plan's set (seeds 42 and 7, 18
   games) both on gives 7 collapses, 4 surrenders, 3 capital captures, 3
   peaces and 1 era end. A difference is a bug or a rule built differently
   from this section, and is found game by game.

### 18.13 Parts, and the tests each adds

A2 and A3 run side by side after A1; A4 and A5 side by side after both. Each part runs the
whole suite and fixed points 1 and 2 before it reports.

- **A1** (`model.py`, `data/catalog.json`, `endings.py`, `orders.py`,
  `engine/resolve.py`, `setup.py`, `tests/fixtures/catalog_phase6.json`;
  tests): 18.1's settings and rules, 18.2 to 18.5, `schema_for`'s part of
  18.4. Tests: `Settings` round trips and an old manifest; `for_settings`
  strips each group alone and the phase 6 catalog is the fixture byte for
  byte; rule range refusals; state round trips, the refusals of 18.2, a
  phase 6 turn file read and written unchanged; `collapse_limit` on 30, 10,
  7 and 1 regions and a share of 0.3 (float error); `clocks_after` rising,
  resetting and at the limit exactly; `normalize_peace` on every form;
  every row of 18.4's table; the schema with and without peace, fog on and
  off, command on and off; `agreement` on accept with nothing standing (a
  validation rejection), two offers of peace in one turn, a peace and a
  surrender crossing, a peace answered with peace, a surrender answered with
  a surrender, both surrenders accepted, a missed deadline with an offer
  standing; an agreement turn's state against its input field by field (no
  upkeep, no income, no unit or build change); an offer on the final turn;
  collapse on the last turn (before era end); a capital captured on the turn
  a clock reaches 3 (capital capture); `quiet_turns` with and without a
  capture; every new event's fields and their order; the engine's
  `ValueError`s; and that each feature off gives phase 6's turn files.
- **A2** (`briefing.py`, `leaders/tools.py`; tests): 18.6 to 18.8. Tests:
  the five budgets; GOAL with limits and turns of 1 and more; PEACE and the
  orders lines, memory on and off, fog on and off; `eleven`; every ENDINGS
  line and their order, the block absent when nothing applies, the quiet
  line from 3; both lapse lines in LAST TURN and in `past_turn_text`; the
  situation dicts with each feature alone; the enemy sees the same block;
  phase 6 texts and dicts with both off; a general's texts unchanged; the
  adviser's static and situation; the tools recovery of each odd shape.
- **A3** (`runner.py`, `cli.py`, `tools/command/README.md`; tests): 18.1's
  command line, 18.9. Tests: each flag and the manifest it writes; the first
  printed line; every outcome text; the turn line's two parts; resume of a
  phase 6 run and of a run with an offer standing.
- **A4** (`leaders/scripted.py`; tests): 18.10. Tests: each rule on a
  hand-built situation, its order of priority, each strategy, collapse off;
  fixed points 4, 5 and 6; the plan's set reproduces 18.12's row.
- **A5** (`viewer/`; the fixture run if it needs an ending): 18.11. Checks:
  each banner and sentence, the log category, the badge and the mark, an old
  run unchanged, no `innerHTML`, `tests/test_viewer_syntax.py` green.
- **A6:** a fresh review of the stage, read-only.
- **A7** (`tools/endings/`, `tools/command/metrics.py`, `tools/naval/metrics.py`,
  `tools/naval/table.py`): the four outcome types and `by` in the metrics
  and tables; fixed point 7 on the wide set and the plan's set; the leader's
  loop need in play (18.14's table) from the built briefing; `det.py` with
  both settings on.

### 18.14 Decisions made while pinning

Where the plan's outline left a detail open, or was wrong. The measurements
are at the end.

1. **`peace` is a string enum with `"none"`, not a nullable enum.** The
   Claude API's structured outputs list `enum`, `anyOf` and the `null` type
   as supported but do not say that `null` may sit inside an `enum`; a plain
   string enum is what `unit_orders`' `action` already uses, so it needs no
   live check. Validation still takes `null`, absence and `""` as nothing,
   so local models and older shapes work. The plan's open item on the strict
   schema (its section 7) no longer applies to `peace`.
2. **Offers and lapses are written in step 0,** not step 1. Step 0 reads
   the standing offers to judge an agreement; recording the lapses and new
   offers in the same place keeps the rule in one function, and step 1's
   events are left exactly as in phase 6.
3. **A `peace_agreed` event** (not in the plan) is written on an agreement,
   before `game_over`, so the record says what was agreed without reading the
   outcome, and the viewer can log it.
4. **`by` is null** when both nations offered peace in the same turn, when
   both surrenders were accepted in the same turn, and for
   `mutual_collapse`. It is written only on the four new types, so the old
   outcomes stay byte-identical.
5. **Both surrenders accepted is peace.** Neither nation can win; a draw is
   the only symmetrical reading.
6. **Only the same kind takes an offer.** `offer_peace` against a standing
   peace is acceptance (the plan's "an offer matching the standing one");
   `offer_peace` against a standing surrender is a new offer, and two
   surrenders are two offers. Otherwise a nation could be ended by an offer
   it never chose.
7. **An agreement changes only turn, date, status, outcome and offers.**
   "Before any order of that turn" means nothing at all happens: no upkeep,
   no income (the input's `income` stays), no clock or quiet change. That is
   easy to test field by field and matches the PEACE text.
8. **`accept` with nothing standing is rejected,** not quietly dropped, so a
   model learns its mistake from "Rejected last turn". An offer on the final
   turn is allowed: a rule against it would need more text for no gain.
9. **`offer_peace` is judged on the turn being played** (`state.turn + 1`),
   the turn number the leader reads in its TURN line.
10. **The limit rounds as `floor(round(n × share, 9))`, at least 1,** so
    0.3 × 10 gives 3, not 2, and a tiny map still has a limit.
11. **Clocks update before the capitals are judged and on every turn;
    capitals win over collapse.** A capital capture is the older and more
    specific win; when a capital falls on the turn a clock reaches its end,
    the outcome is `capital_capture`. In the 1,080 games it never mattered.
12. **`collapse_clock` is written while a clock runs and once when it
    resets** (`turns` 0), so the viewer can clear its badge from events
    alone.
13. **The quiet count is held only with peace in play,** and counts turns
    with no `capture` event (a landing's or a river's capture included).
    Collapse does not need it.
14. **The ENDINGS budget is 100, not 90.** The worst reachable block (one
    clock, both surrenders standing, a two-digit quiet count) is 92. Both
    clocks at once would be 114; it did not happen in 1,080 games.
15. **New adviser budgets.** The GOAL sentence and PEACE part reach the
    adviser through the leader's static, which takes him past 17.25's 5,600;
    18.7 sets 5,700 and 7,300 for the endings game and keeps 17.25's for
    `--no-collapse --no-peace`.
16. **`agreement(state, peace)` takes the validated values,** not
    `ValidOrders` as the plan wrote, so `endings.py` imports `model` only and
    `orders.py` can import `endings` for `normalize_peace` without a cycle.
17. **Texts live with their readers.** The plan put "their wording" in
    `endings.py`; the briefing, the command line and the viewer each word
    things for their own reader, as for every earlier feature. `endings.py`
    holds the rules, the values and the names.
18. **`"none"`, case and spacing are accepted** (`"Offer peace"`,
    `"offer-peace"`), since a model writes them; the schema shows the exact
    form.
19. **Only `peace_lapsed` joins LAST TURN.** Offers and clocks are in
    ENDINGS every turn they matter; printing their events too would say the
    same thing twice. A lapse is the one fact ENDINGS cannot show next turn.
20. **The enemy is named by name in ENDINGS** ("Valmark"), as GOAL names
    capitals, and the regions held come from the NATIONS line, public under
    fog.
21. **`_COUNT_WORDS` gains eleven:** the default game now has eleven keys
    and the dict stopped at ten.
22. **GOAL is shared with a general's static** (`_shared_rules_lines`), so
    the sentence and PEACE are gated on the static keys a general's static
    drops; that is what keeps his prompt byte-identical.
23. **Scripted balanced surrenders as soon as its clock runs,** and only
    with collapse in play, so `--no-peace`'s and the control's games keep
    their numbers and the scripted endings are the ones measured.

**Measurements** (scratch, from the scripted trajectories of the plan's
section 0 and the drafted texts; tokens are characters divided by 2.75,
rounded up):

| Text | Tokens |
|---|---|
| GOAL sentence | 32 |
| PEACE part | 125 |
| ORDERS FORMAT lines (example and rule) | 23 |
| `peace` schema property in the tool definition | 47 |
| Leader, turn 1, static + situation + tools, added | 225 to 226 (budget 250) |
| Own clock line / enemy clock line | 22 / 23 |
| Enemy peace offer / enemy surrender offer | 22 / 25 |
| Own peace offer / own surrender offer | 23 / 24 |
| Quiet line | 16 |
| Own lapse line / enemy lapse line | 21 / 14 |
| Worst ENDINGS block, one clock (two clocks) | 92 (114) |
| Adviser static, free / paying (phase 6) | 5,519 to 5,567 / 5,567 to 5,615 (5,363 to 5,410 / 5,411 to 5,458) |
| Adviser static + situation, turn 2, limits, free / paying (phase 6) | 6,820 to 7,047 / 6,868 to 7,095 (6,664 to 6,890 / 6,712 to 6,938) |

The leader's loop need in play (`ceil((static + situation + tools) / 2.75) +
64 + 1024 + 2048`, against Ollama's 16,384), every leader nation-turn of the
wide set:

| Arm | Nation-turns | Over 16,384 | Largest | Turns with ENDINGS | Largest ENDINGS block | Lapse lines |
|---|---|---|---|---|---|---|
| `--no-collapse --no-peace` | 109,526 | 994 | 16,968 | 0 | – | 0 |
| `--no-peace` | 80,398 | 35 | 16,892 | 2,626 | 27 | 0 |
| default | 60,562 | 69 | 17,115 | 15,428 | 52 | 10 |

Shorter wars more than pay for the new text: crossings fall from 994 to 69
(the plan estimated 71), while the largest prompt grows by 147 tokens.

### 18.15 Decisions made while building stage A

**A1 (settings, state, `endings.py`, validation, engine):**

1. `catalog.json` is stored with sorted keys, so the three rules sit in sorted places (`collapse_*` after `break_threshold`, `peace_earliest_turn` after `paper_max_chars`), not at the end as 18.1 words it; the file round-trips byte for byte.
2. Event field order: `peace_offered` and `peace_lapsed` `type, nation, kind`; `peace_agreed` `type, kind, by`; `collapse_clock` `type, nation, regions, turns`.
3. A standing enemy offer is any entry of `peace_offers` whose nation is not the orderer, for the engine and validation alike; `accept` takes it whatever its kind (a surrender first, as 18.3 rule 1). `agreement` returns None unless the state has exactly two nations.
4. The engine requires normalised peace values: `"Offer Peace"` handed to `resolve_turn` raises `ValueError`; validation normalises. `_check_victory` (private) gained a `catalog` parameter.

**A3 (runner and command line):**

1. `runner.py` needed no change. The `resume` banner is left as it was, so a phase 6 resume prints exactly what it did (resume takes no new flag).
2. The manifest's settings keys are written sorted, as `catalog.json`'s are, so `collapse` and `peace` are not its last two keys.
3. The turn line's `offers:` and `collapse:` parts follow `missed:` and `unpaid:`; `collapse:` lists clocks above 0 only. A peace with `by` null prints "agreed by both" (both peace offers in one turn, or both surrenders accepted); a surrender always has `by`.
4. `--no-collapse` and `--no-peace` combine with every other flag, `--no-command` included.

**A2 (briefing and tools):**

1. `situation["endings"]` is the last key `_situation_dict` writes, after `messages` and before the keys `_leader_parts` adds; 18.7 does not pin its place.
2. `endings["clocks"]` lists every nation of the state, sorted. A hand-built state missing a value reads clock 0, quiet count 0 and offers `{}`.
3. Clock lines use the plural helper ("you hold 1 region"); the quiet line always reads "turns", since it starts at 3.
4. The ENDINGS block is not suppressed once the game is over; it follows the same rules as any other turn.
5. The lapse line takes the enemy's name from the static, "the enemy" if it is missing; a `peace_lapsed` whose kind is not `surrender` reads "of peace".
6. The `peace` recovery runs after the existing array and object leniency, so it applies to a swallowed orders object too; if that leniency raises, the orders come back raw and peace is not recovered (as `research`).
7. Measured budgets: leader turn 1 adds 225 to 226 tokens (≤ 250); ENDINGS worst case 92 (≤ 100); both clocks at once 114, which no 30-region map can produce; adviser static 5,519 to 5,615 (≤ 5,700) and static plus situation 6,820 to 7,095 (≤ 7,300); generals' texts and dicts identical to phase 6.
8. `tests/test_endings_briefing.py` pins a hash of every briefing of a 14-turn scripted game with both settings off, recorded from 7211a8a; it relies on 18.10's rule that scripted leaders add nothing with peace off.

**A5 (viewer):**

1. The badge's `{turns}` is read from `catalog.rules.collapse_turns`, where the run's `catalog.json` keeps it; `?` if it is missing.
2. The badge and the offer mark are small boxed tags in the strip, after the nation's value: the clock in dark red, the offer in the nation's colour.
3. Log lines: "Valmark offered peace." / "Ardenia offered to surrender."; "Valmark's offer of peace lapsed: it was not taken."; "Ardenia's offer of peace was accepted." or, with no `by`, "Both nations agreed to peace."; "Ardenia holds only 2 regions: collapse clock at 3." and, with `turns` 0, "Valmark holds 5 regions: its collapse clock stopped." Tags OFFER, LAPSED, AGREED, COLLAPSE.
4. The `endings` category is in the default log filter and is not narrowed by the nation view: every one of its events is public.
5. Banners for peace and mutual collapse take the draw colour (`winner` null), as before.

**A4 (scripted leaders):**

1. Rule 1 takes the enemy's `surrender` from `endings["offers"]`; rule 2 any other standing enemy offer (a peace) when the condition holds. A missing `endings` reads quiet 0 and no offers; "collapse in play" is `"collapse" in static`, and a missing own clock reads 0.
2. `peace` follows `command` and comes before `message`; without fog the orders dict already writes `commentary` earlier, so `peace` follows it. Key order does not matter to validation.
3. Rule 3 offers again every turn the clock runs, whether or not its offer already stands.
4. Fixed point 4's case of a quiet count of 9 with a clock at 2 cannot arise in scripted play (a running clock means fighting, which resets the count); the resume test covers an offer standing with the clock at 2 (seed 7, aggressor against balanced, split after turns 38 and 39), and the counts' round trips are A1's and A3's tests.
5. 18.12 point 7 first said 40 turns; the measurements were of the default 60-turn game, and at 60 the plan's set gives the row exactly (7, 4, 3, 3, 1). At 40 it gives 6, 3, 3, 3 and 3, the extra era ends being games whose clocks start after turn 40.

**A6 (review), and what was done with it.** No high or medium finding. The low ones:

1. Module docstrings of `orders.py`, `cli.py`, `model.py` and `leaders/scripted.py` gained their phase 7 paragraphs; `orders.py`'s "unknown keys are ignored" names its exception (`peace` while peace is off is rejected).
2. A peace with `by` null comes from both peace offers in one turn **or** both surrenders accepted (18.14 point 5), so "offered by both" / "both nations offered peace" was untrue in the second case. The wording is now "agreed by both" (command line), "both nations agreed to peace" (viewer sentence) and "Both nations agreed to peace." (log), true in both cases; 18.9 and 18.11 above are corrected.
3. A surrender and a peace standing with both nations sending `accept` is a surrender by the nation that offered it: 18.3 rule 1 is judged first. Now tested.
4. `test_endings_a1`'s generated-map test is renamed for what it checks (clocks and counts in step over three turns; the whole games are A4's and A7's).
5. Left as they are: PEACE says "(from turn 10)" even in a game shorter than 10 turns, where `offer_peace` can never be valid (only short development games; the rejection names the turn); and the viewer's offer mark shows an offer made on the turn a game ended at step 6, which 18.11 pins.

**A7 (playtest tooling and the stage A playtest):**

1. Fixed point 7 holds exactly: the three arms of the wide set give 18.12's table, outcome by outcome and turn by turn; the control arm's trajectories equal the planning's in all 1,080 games, and `tools/endings/ends.py project`, an independent re-implementation of 18.3, 18.5 and 18.10, finds no game that differs from play. The median end with both on is 21 for decided games and 23 over all games; 18.12 is worded so now.
2. Fixed point 5: 0 rejected orders and 0 misses from every seat in all three wide arms.
3. The loop need in play matches 18.14's table except the default arm: 63 nation-turns over 16,384 (18.14: 69) and a largest of 17,105 (18.14: 17,115). The built game adds exactly 225 or 226 tokens a turn plus the ENDINGS block; the planning estimate was about 10 tokens high on block turns. The games are identical.
4. The phase 6 arms (`command`, `paid`, `nocommand`) stay phase 6's game; phase 7 is the `+collapse` and `+peace` patches of `tools/command/play.py`, so earlier reproductions are unchanged. `det.py` resumes an arm with `--no-collapse` / `--no-peace` unless the arm has those patches.
5. Offer counts count offers that stood: an offer agreed in its own turn writes no event.
6. `tools/endings/stagea_baseline.json` is the default game at this commit, recorded twice, byte-identical; it is the fixed point of `--no-designs` in stage B.

## 19. Phase 7 stage B: leader-designed units

A leader may make up to three unit types of its own, each a variant of a land
type it can build: it chooses attack, defense, speed, full strength and a
name inside a point cap; everything else is the base's. The plan's choices
10 to 15 (`docs/phase7-plan.md`), pinned. **With `designs` off
(`--no-designs`, or a game without the economy or tech) everything behaves
exactly as in stage A**, byte for byte (19.12, fixed point 1).

### 19.1 Settings, manifest, catalog and command line

```python
@dataclass
class Settings:
    ...
    designs: bool = False      # phase 7 stage B: leader-designed units
```

- `to_dict` writes `"designs": true` only when it is on, after `peace`; the
  manifest's settings keys are written sorted (18.15 A3.2), so in the file it
  sits between `deadline_s` and `economy`. `from_dict` reads it
  with `_bool`; an absent key is off. `from_dict` refuses `designs` on with
  `economy` or `tech` off: `designs needs the economy and tech`.
- `designs` works with fog, memory, supply, navy, command, collapse and peace
  each on or off, and on a flat map.
- **Manifest.** Only the settings key. No nation object changes.
- **Catalog.** Six rules in a new group `DESIGN_RULE_DEFAULTS` (`model.py`).
  `catalog.json` is stored with sorted keys (18.15 A1.1), so the six sit
  together between `damage_scale` and `directive_max_chars`; the file
  round-trips byte for byte.

  | Rule | Default | Meaning |
  |---|---|---|
  | `design_cost` | 20 | production points one design costs (whole, 0 or more) |
  | `design_max_live` | 3 | designs a nation may have in use, not retired (whole, 1 or more) |
  | `design_name_max_chars` | 24 | longest design name (whole, 1 to 40) |
  | `design_points_per_level` | 1 | points a design may add for each level of its base's field above what the base needs (whole, 0 or more) |
  | `design_speed_points` | 4 | points that speed 2 costs (whole, 0 or more) |
  | `design_stat_mult` | 1.5 | a design's attack, defense and max strength at most this times the base's (a number, 1 to 3) |

  `Catalog.from_dict` refuses a value outside its range; `_num` keeps a
  whole number whole. `Catalog.rule` falls back to the group's defaults.
  `Catalog.for_settings` removes the six rules when `designs` is off
  (`has_designs_content`), independently of every other group. So the
  `catalog.json` of a default game with `--no-designs` is phase 7 stage A's
  file byte for byte: new fixture `tests/fixtures/catalog_phase7a.json`,
  written from the catalog as it is before this stage
  (`catalog_stagea.json` is phase 6 stage A's and keeps matching its game
  with the new flag added).
- **Ids.** `Catalog.from_dict` refuses a unit or ship id of the design form
  (`designs.DESIGN_ID`, 19.3): `unit type id <id> is reserved for designs`.
  No default id has that form.
- **Command line, `run`:**
  - `--no-designs` turns designs off. Without it `designs` is on exactly when
    the economy and tech are (`designs = economy and tech and not
    args.no_designs`), so `--no-economy` or `--no-tech` turn it off without a
    word.
  - The first printed line gains `, no designs` directly after `, no peace`
    when the flag was given.
- `resume` reads the setting from the manifest and takes no new flag. A stage
  A run resumes with designs off and finishes as on the old code.

### 19.2 State and turn file

```python
@dataclass
class Design:                       # model.py
    name: str
    base: str                       # a unit type id of the catalog (never a ship, never a design)
    attack: int
    defense: int
    speed: int                      # 1 or 2
    max_strength: int
    cost: int                       # production points per unit built
    turn: int                       # the turn in which it was made
    retired: int | None = None      # the turn in which it was retired

@dataclass
class NationState:
    ...
    designs: dict[str, Design] | None = None    # designs on: id -> design, retired ones kept
```

- `setup.initial_state` sets `designs` to `{}` for every nation when designs
  are on; it stays `None` when off.
- In the turn file's `state`, each nation's object gains `"designs"` as its
  last key (after `adviser`), only when not `None`: `{"ardenia_d1": {"attack":
  12, "base": "tank", "cost": 30, "defense": 1, "max_strength": 12, "name":
  "Assault tank", "retired": null, "speed": 2, "turn": 1}}` (ids sorted by
  number; fields sorted, as `atomic_write_json` writes them; `retired` is
  always written). `from_dict` refuses an id that is not `<this nation>_d<n>`,
  a field missing or of the wrong kind, speed other than 1 or 2, a stat below
  1, a base not in the catalog's `units`, and `retired` before `turn`. It does
  not re-check caps (a catalog edit must not make an old run unreadable).
  `copy()` copies the dict and each `Design`.
- **Ids** are `<nation>_d<n>`, n from 1. The next id is `<nation>_d<k+1>`,
  k the largest n among the nation's designs (retired ones included, so an id
  is never reused); no counter field is needed.
- A unit or build queue item of a design keeps the design's id as its `type`.
  `GameState.new_unit` and `from_dict` check a type against the merged
  catalog (19.3).
- `resolve_turn` raises `ValueError` when the settings and the state
  disagree: `designs` on and some nation's `designs` `None`, or the reverse.

### 19.3 `frontlines/designs.py` (new)

Pure: no I/O, no randomness, standard library only. Every point sum is kept
in **half-points** (`p2`, whole numbers), so nothing rounds.

```python
DESIGN_ID: re.Pattern            # r"(.+)_d([1-9][0-9]*)", fullmatch; group 1 a nation of the state

def design_id(nation_id: str, n: int) -> str            # "ardenia_d1"
def next_design_id(nation_id: str, designs: dict[str, Design]) -> str
def points2(attack: int, defense: int, speed: int, max_strength: int,
            speed_points: int) -> int
    # 2*attack + 2*defense + max_strength + 2*speed_points*(speed - 1)
def show_points(p2: int) -> str                          # "23", "23.5"
def base_points2(base: UnitType, catalog: Catalog) -> int
def cap2(catalog: Catalog, tech: dict[str, TechState] | None, base: UnitType) -> int
    # base_points2 + 2 * design_points_per_level * max(0, level(base.tech_field) - base.requires.get(base.tech_field, 0))
    # (0 extra for a base with no field, cavalry)
def stat_cap(catalog: Catalog, value: float) -> int     # floor(round(value * design_stat_mult, 9))
def strength_floor(base: UnitType) -> int               # ceil(base.max_strength / 2)
def design_cost(base: UnitType, p2: int, base_p2: int) -> int
    # ceil(base.cost * p2 / base_p2), as (base.cost * p2 + base_p2 - 1) // base_p2
def can_be_base(catalog: Catalog, type_id: object) -> bool
    # a key of catalog.units (the un-merged catalog: never a ship or a design)
    # whose attack, defense and max_strength are whole and whose speed is 1 or 2
def check(catalog: Catalog, state: GameState, nation_id: str, raw: dict) -> Design
    # the design ``raw`` asks for, priced, with turn = state.turn + 1;
    # ValueError with the reason sentence of 19.4 (name, base, stats, points;
    # not the live count or the fee)
def unit_type(design_id: str, design: Design, catalog: Catalog) -> UnitType
    # the base's UnitType with id, name, attack, defense, speed, max_strength
    # and cost replaced; build_turns, terrain_attack, sight, manpower, oil,
    # steel, requires and tech_field are the base's
def with_designs(catalog: Catalog, state: GameState) -> Catalog
def live(designs: dict[str, Design] | None) -> list[str]  # ids not retired, by number
def by_number(design_id: str) -> tuple[str, int]          # sort key
```

- **`with_designs(catalog, state)`** returns `catalog` itself when no nation
  has a design (so a game without designs reads the very catalog it did in
  stage A). Otherwise a copy (`dataclasses.replace(catalog, units={...})`)
  whose `units` are the catalog's in their order, then every design of every
  nation, nations sorted, ids by number, retired ones included (queued builds
  and living units of a retired design keep their type). A design id already
  in `units` is overwritten, so a second call on a merged catalog gives the
  same catalog. `ValueError` for a design whose base is not in
  `catalog.units`.
- **Where the merge is made.** Each entry point calls `for_settings` and then
  `with_designs` on the state it reads, once: `validate_orders` and
  `resolve_turn` (the input state), `build_briefing`'s, `build_general_briefing`'s
  and `build_adviser_briefing`'s situation (the briefing's state),
  `past_turn_text` (that turn's state), `update_beliefs` (the new state),
  `validate_general_orders`. The runner keeps passing the run's catalog
  unchanged; `catalog.json` and the manifest never hold a design. A merged
  catalog is never written.
- **The rule for every reader.** A lookup by a unit's or a queue item's type
  uses the merged catalog; a *list* of types shown to a reader (the UNIT
  TYPES table, the static dict's `unit_types`, a reason that names the types,
  research unlock lists) uses the un-merged one. The readers, measured by
  grep at the commit this stage starts from (15 sites in 8 files, not the
  plan's estimate of about 87, which counted `state.units`): `movement.py`
  (speed, twice), `combat._power`, `resolve.py` (builds via `buildable`,
  requirements, `unit_bonus`, the two recovery reads of `max_strength`),
  `GameState.new_unit`, `fog.visible_regions` (sight), `fog._tech_minimums`
  (requires), `briefing._situation_dict` (`max_strength`; the static table
  reads the un-merged one), `orders._spent` and `_check_build`,
  `tech.unit_bonus` and `tech.requirement_unmet`, `setup.py` (the starting
  armies: un-merged, there is no design at turn 0). B1 lists every site it
  touched in its report.
- A design gets its base field's tech bonus (`unit_bonus` reads
  `tech_field`) and keeps its base's requirement, so `requirement_unmet`
  works unchanged.

### 19.4 The `design` and `retire_design` keys

```python
@dataclass
class ValidOrders:
    ...
    design: Design | None = None          # the accepted design, priced
    retire_design: str | None = None      # the id of an own design to retire
```

`validate_orders` checks `retire_design` and then `design` after the command
items and the upkeep (on what is left to pay with, as the builds are) and
directly before `builds`. The fee is then taken from those points, so the
builds see what is left. A rejected value leaves the field `None`; nothing
else is affected. The rejected order is `{"design": <the item, or the value,
as sent, through _echo>}` or `{"retire_design": <the value, through _echo>}`.

**`design`.** Values that mean "no design": absent, `null`, `[]`, `""`,
`"none"` (any case, spaces). A bare object is read as a list of that one
object (the plan's shape). Only the first item of a list counts.

| Value sent | Designs in play | Result |
|---|---|---|
| a "no design" value | either | `None`, no rejection |
| anything else | off | rejected: `there are no designs in this game; the design was ignored` |
| not a list or an object | on | rejected: `design must be a list holding one design, or []; it was ignored` |
| a second or later item of the list | on | each rejected: `one design a turn; this one was ignored` |
| an item that is not an object | on | rejected: `a design must be an object with name, base, attack, defense, speed and max_strength; it was ignored` |
| an object missing one of the six (`max` is read as `max_strength` when `max_strength` is absent) | on | rejected: `a design needs name, base, attack, defense, speed and max_strength; <key> is missing` (the first missing, in that order) |
| `name` not a string, or empty after trimming | on | rejected: `a design's name must be a string` / `a design's name must not be empty` |
| `name` too long | on | rejected: `the name <show> is <n> characters long; a design's name has at most 24` |
| `name` with other characters than letters, digits, spaces and `- ' .` | on | rejected: `the name <show> has characters that are not allowed; use only letters, digits, spaces and - ' .` |
| `name` not starting with a letter | on | rejected: `the name <show> must start with a letter` |
| `name` that reads as an id (`DESIGN_ID`, or any unit or ship type id, ignoring case) | on | rejected: `the name <show> reads as an id; give a name such as Assault tank` |
| `name` equal, ignoring case, to one of the nation's designs (retired too) | on | rejected: `you already have a design named <show>` |
| `base` not a key of the un-merged `catalog.units`, or not `can_be_base` | on | rejected: `<show> is not a land unit type you can design from; the types are <the bases, sorted, ", ">` |
| `base` whose requirement is unmet | on | rejected: `<base> needs <field> <level> (you have <field> <have>)` (the build's sentence) |
| `attack`, `defense`, `speed` or `max_strength` not a whole number (`_whole_number`: `12.0` is 12, a bool is not) | on | rejected: `<key> must be a whole number, got <show>` |
| `speed` not 1 or 2 | on | rejected: `speed must be 1 or 2, got <n>` |
| `attack` or `defense` below 1 | on | rejected: `<key> must be at least 1, got <n>` |
| `attack`, `defense` or `max_strength` above `stat_cap` | on | rejected: `<key> <n> is above <cap>, 1.5 times <base>'s <base value>` |
| `max_strength` below `strength_floor` | on | rejected: `max_strength <n> is below <floor>, half of <base>'s <base max>` |
| points above the cap | on | rejected: `the design has <points> points; on <base> you may spend at most <cap> now` (`show_points` both) |
| `design_max_live` designs in use, after this turn's retirement | on | rejected: `you have 3 designs in use, the most; retire one first` |
| fewer points left than `design_cost` | on | rejected: `not enough production points: a design costs 20, you have <left>` |
| otherwise | on | accepted: `Design` with the trimmed name, `cost` priced, `turn` = state.turn + 1, `retired` None |

- Other keys of the item are ignored, not rejected (the strict schema
  forbids them; a model that adds `"id"` or `"cost"` loses nothing).
- The stats checks run in the order of the table; the first failure is the
  reason. Levels are the input state's (research this turn counts next turn).
- Speed is exempt from `design_stat_mult`: speed 2 on infantry is allowed
  (it costs `design_speed_points`), speed 1 on a tank is allowed (it saves
  them).

**`retire_design`.** Values that mean "retire nothing": absent, `null`, `""`,
`"none"` (any case, spaces).

| Value sent | Designs in play | Result |
|---|---|---|
| a "nothing" value | either | `None`, no rejection |
| anything else | off | rejected: `there are no designs in this game; retire_design was ignored` |
| not a string | on | rejected: `retire_design must be "none" or the id of one of your designs; it was ignored` |
| a string that is neither the id nor the name (trimmed, ignoring case) of one of the nation's designs | on | rejected: `<show> is not one of your designs; retire_design was ignored` |
| a retired design | on | rejected: `<id> is already retired` |
| otherwise | on | accepted: the id |

**Builds.** `_check_build` takes a type id from the merged catalog with
these limits, before its other checks:

- an own design not retired: accepted, priced at its `cost`, with the base's
  men, oil, steel and build turns;
- an own retired design: rejected `<id> is retired; it can no longer be built`;
- the id this turn's accepted design will get: rejected `<id> is the design
  you make this turn; build it from next turn`;
- the name of an own design (ignoring case): rejected `<show> is the name of
  your design <id>; build it by its id`;
- any other design id (the enemy's, or one that does not exist): the unknown
  type reason, whose list of types is the un-merged `catalog.units` plus the
  nation's own designs not retired, sorted (`; the ships are ...` as
  before). An enemy design id is never named in a reason.

**Schema.** `schema_for(static)` adds, when `"designs" in static`, the two
properties directly before `builds`, and both in `required` in the same place
(`_with_designs`, cached like `_with_peace`, applied after the command and
peace insertions):

```json
"design": {"type": "array",
           "items": {"type": "object",
                     "properties": {"name": {"type": "string"}, "base": {"type": "string"},
                                    "attack": {"type": "integer"}, "defense": {"type": "integer"},
                                    "speed": {"type": "integer"}, "max_strength": {"type": "integer"}},
                     "required": ["name", "base", "attack", "defense", "speed", "max_strength"],
                     "additionalProperties": false}},
"retire_design": {"type": "string"}
```

No `description` on either (the DESIGNS part explains them; 19.14 point 4).
Strict-schema safe, as 18.14 point 1 reasoned for `peace`: no `null` in a
type union, no `oneOf`, every property required, `additionalProperties`
false on the object. Zero or one design is the list's length, which the
model is told and validation enforces (`maxItems` is left out: not every
strict mode takes it). Without designs the schema is stage A's byte for byte.
A general's and an adviser's schemas never change; a `design` or
`retire_design` key in their orders is a stray key.

**Engine checks.** `resolve_turn` raises `ValueError` for anything validation
refuses: a design or retirement with designs off, a design that `check`
refuses, a fourth design in use, a fee the nation cannot pay, a retirement of
a retired or unknown design, a build of a retired design.

### 19.5 Turn resolution

Step 1, per nation in the usual order, gains two sub-steps **after
`research_set` and before the builds**:

1. **Retire.** With `retire_design` set: `designs[id].retired = new_turn`;
   event `design_retired`.
2. **Design.** With `design` set: `production_points -= design_cost`; the
   design is stored under `next_design_id`; event `design_made`.

Then the builds, which may not name the new id (it is not in the input
state, so validation refused it): a design is built from the turn after it
was made. Later steps of the turn read the input state's merged catalog,
which is enough, as no unit of the new design exists yet.

- A retired design's units fight on with its stats; its queued builds finish
  and appear; its id and name are never reused; it stays in `designs` for
  the rest of the game.
- Nothing else changes: no upkeep for designs, no change to income, combat,
  movement, supply, the navy, command or endings.

**Events**, fields in this order:

- `design_retired`: `type, nation, design`.
- `design_made`: `type, nation, design, name, base, attack, defense, speed,
  max_strength, cost, fee`.

`unit_built`, `build_started` and the other unit events carry the design id
as `unit_type`, as for any type.

### 19.6 Fog

- **Own designs** are always fully known.
- **Fog off:** every design of the enemy is known, as it is in the state,
  retired ones too.
- **Fog on:** `beliefs[nation]` gains `"enemy_designs"`, only when designs
  are in play, after the existing keys: a list sorted by `by_number` of
  `{"id", "name", "base", "attack", "defense", "speed", "max_strength",
  "seen_turn"}`. `update_beliefs` adds a design the first time a unit of that
  type is in the nation's `enemy_units` with `seen_turn` equal to the state's
  turn; the entry is kept for the rest of the game (memory or not: beliefs
  are always carried) and its `seen_turn` stays the first. Its stats are the
  design's as made (they never change). Whether the enemy has retired it is
  not known.
- `enemy_tech_min` reads a seen design's `requires` (the base's) through the
  merged catalog, as for any type.
- **Events.** `design_made` and `design_retired` are the nation's own events
  with fog on (the enemy never sees them) and public with fog off.
- A unit line, a LAST TURN line or a `past_turn_text` line may name an enemy
  design's **id** (the unit was seen or destroyed); its name and stats appear
  only through `enemy_designs` (fog on) or the state (fog off). The fog fuzz
  (19.12, point 7) checks this.

### 19.7 Briefing

All text below is pinned word for word; numbers in it come from the rules
(shown at their defaults).

**Static (leader and adviser), when designs are in play:**

1. The static dict gains `"designs": {"cost": 20, "max_live": 3,
   "name_max_chars": 24, "points_per_level": 1, "speed_points": 4,
   "stat_mult": 1.5}`, and each land entry of `unit_types` gains `"points"`
   (`base_points2 / 2`, an int when whole). Ship entries do not change.
   `unit_types` holds no design (it is built from the un-merged catalog), so
   `static_text()` stays byte-identical on every turn.
2. UNIT TYPES: the header gains `pts` after `max`
   (`type cost men oil/steel build_turns attack defense speed sight max pts
   attack by terrain`) and each land row its points after its max
   (`tank 30 6 2/2 3 8 5 2 1 12 23 forest 0.7, ...`). Ship rows unchanged.
3. A DESIGNS part directly before TERRAIN:

   ```
   DESIGNS
   - "design": [one design], your own unit type on a base, a land type you can build. You set name, attack, defense, speed (1-2) and max; the rest is the base's.
   - Points: attack + defense + max/2, +4 for speed 2; at most the base's pts +1 per level of its field above the base's need. Attack, defense, max at most 1.5x the base's, max at least half, attack, defense at least 1.
   - Cost: base cost x points / base pts, rounded up. A design costs 20 points (before builds), one a turn, at most 3 in use; build it by id from next turn. "retire_design": an id frees a slot.
   ```

   followed by a blank line. `+4`, `+1`, `1.5x`, `20` and `3` are the rules
   (`stat_mult` printed as `_num` prints it).
4. ORDERS FORMAT (leader only): the key count word counts the two keys
   (`_COUNT_WORDS` gains 12 `twelve` and 13 `thirteen`), and the example
   gains two lines directly before `"builds"`:

   ```
    "design": [],
    "retire_design": "none",
   ```

   No rule line is added under the example (the DESIGNS part is the rule).
5. The adviser's static gets 1 to 3 (it has no ORDERS FORMAT). A general's
   static does not change: `GENERAL_STATIC_DROPPED` gains `designs`, and the
   general's unit table drops the `points` field and the `pts` column, so a
   general's static text and dict are stage A's byte for byte.

**Situation (leader and adviser), when designs are in play.** The situation
dict gains `"designs": {"in_use": n, "max_live": 3, "own": [...], "enemy":
[...]}`, always present then:

- `own`: the nation's designs not retired, and retired ones that still have
  a unit or a queued build, by number; each `{"id", "name", "base", "cost",
  "attack", "defense", "speed", "max_strength", "turn", "retired"}`.
- `enemy`: fog on, `beliefs["enemy_designs"]` as is; fog off, every enemy
  design by number, each `{"id", "name", "base", "attack", "defense",
  "speed", "max_strength", "retired"}`.

The text gains two sections directly before YOUR BUILD QUEUE, each followed
by a blank line, each left out when its list is empty:

```
YOUR DESIGNS (2 of 3 in use; id name (base) cost attack defense speed max)
ardenia_d1 Assault tank (tank) 30 12 1 2 12
ardenia_d2 Fortress infantry (infantry) 10 1 7 1 10
ENEMY DESIGNS SEEN (id name (base) attack defense speed max)
valmark_d1 Assault tank (tank) 12 1 2 12
```

- A retired own design's line ends ` retired`. With fog off the second
  heading is `ENEMY DESIGNS (id name (base) attack defense speed max)` and a
  retired enemy design's line ends ` retired`.
- LAST TURN prints no line for `design_made` or `design_retired` (YOUR
  DESIGNS shows the result; a rejection shows under the rejected orders as
  any does). `past_turn_text` likewise.

**General's situation.** When designs are in play and any unit in his lines
(his own units, the other own units listed near him, the enemy units in his
area, seen or last seen) is of a design he may know (own; enemy: in
`enemy_designs`, or any with fog off), a section directly after his units:

```
DESIGNS (id name (base) attack defense speed max; the rest as the base)
ardenia_d1 Assault tank (tank) 12 1 2 12
valmark_d1 Assault tank (tank) 12 1 2 12
```

own designs first, then the enemy's, each by number, followed by a blank
line; his situation dict gains `"designs": [...]` (the same fields as the
leader's `enemy` entries, without `seen_turn` and `retired`) only then. With
none, his texts and dicts are stage A's.

**Budgets** (characters / 2.75, rounded up; the default 30-region game,
every rule on, seeds 1 to 30, both nations; `tests/test_designs_briefing_budget.py`):

1. A leader's static text, situation text and tool definitions on turn 1:
   at most **400** tokens more than with `--no-designs`. Measured on the
   draft: **396 to 397** (static 239 to 240: DESIGNS part 210, the `pts`
   column, the two example lines, `thirteen`; tools 157).
2. YOUR DESIGNS and ENEMY DESIGNS SEEN with three designs each, both
   sections with their blank lines: at most **200**. Measured: 162 with
   names like `Fortress infantry`, **187** with three 24-character names and
   ids of two digits.
3. The adviser's static text at most **5,900** (was 5,700; measured 5,743 to
   5,791 free, 5,791 to 5,839 paying), and with his situation on turn 2, a
   question and a paper at their limits and both design sections at budget
   2's worst, at most **7,600** (was 7,300; measured 7,231 to 7,506).
4. A general's static text is stage A's (3,219 to 3,265) and his budget 3
   of 17.9 (turn 1, 6 units) holds unchanged, as no design exists on turn 1
   and his texts are then stage A's. His DESIGNS section with six designs is
   at most **160** (measured 135 with ordinary names, 160 with six
   24-character names).
5. `static_text()` of the leader and of the adviser is byte-identical on
   every turn with designs made, retired and seen.

### 19.8 Tools (`leaders/tools.py`)

The recovery of odd shapes, as for `peace` (18.8), before validation:

- `design` sent as a JSON string: decoded by `_structured_keys` (it is an
  array property; nothing new to add).
- `_recover_design(value)`: in each item that is an object, `attack`,
  `defense`, `speed`, `max_strength` and `max` given as a string of a whole
  number (`"12"`, `" 7 "`) become ints, as `_points` does; `"1.5"` and
  `"twelve"` are left for validation to refuse. A bare object, `null` and
  `"none"` are left as they are (validation reads them).
- `_recover_retire(value)`: a list of exactly one string becomes the string;
  a JSON-quoted string (`"\"ardenia_d1\""`) is unquoted; anything else is
  left as it is.

`specs_for` takes the schema from `schema_for`, so the submit tool carries
the two properties with no further change. Providers (`claude.py`,
`local.py`) need no change.

### 19.9 Runner and command line

- `runner.py` needs no change: the entry points merge the catalog (19.3).
  The turn line and the outcome texts do not change.
- `cli.py`: the flag and the first line (19.1); `--help`'s text for `run`
  names `--no-designs` after `--no-peace`. CLAUDE.md's command comment gains
  "designs are on unless --no-designs" (the coordinator's edit).
- `tools/command/README.md` gains the fixed-point commands of 19.12 points 1
  and 2.

### 19.10 Scripted leaders

Choice 14, deterministic, no random draw added (the stream of `rng_for`
calls is unchanged, so a game is the same up to the first design).

- **When.** On the first turn on which the static has `designs`, the
  situation's `designs.own` is empty and the nation's points left after its
  generals' and adviser's upkeep are at least `design_cost`: the leader sends
  one design and plans its builds with the points less the fee (on turn 1,
  with 20 starting points, it builds nothing). It never designs again and
  never retires.
- **What**, from its base's stats `a`, `d` (the static's `unit_types`), speed
  and max as the base's:

  | Strategy | Base | Attack | Defense | Name |
  |---|---|---|---|---|
  | aggressor | `tank` | `min(floor(1.5 a), a + d - 1)` | `a + d - attack` | `Assault tank` |
  | turtle | `infantry` | `a + d - defense` | `min(floor(1.5 d), a + d - 1)` | `Fortress infantry` |
  | balanced | `infantry` | `ceil((a + d) / 2)` | `a + d - attack` | `Assault infantry` |

  With the default catalog: 12/1 on tank, 1/7 and 4/4 on infantry, each at
  the base's points, so its cost is the base's. The leader checks the
  design with `designs.check` (and its base with `requirement_unmet`) before
  sending it; if refused, it sends none and never tries again.
- **Building it.** From the first turn the design is in `designs.own` (the
  turn after it was made), wherever the plan appends the base type to its
  buys (`bought.append((choice, city))`, the one place every build passes),
  it appends the design's id instead, when the design's cost, men, oil and
  steel equal the base's (always with the default catalog); otherwise the
  base. Pools, families and `_tech_options` never hold a design, so the
  choice of what to buy is unchanged.
- **Reading designs.** Its type lookups (`self.types`) gain its own designs
  and the `enemy` designs of the situation, each as `unit_type` builds it
  (base merged with the design's stats), for its strength estimates; a
  general and an adviser of the scripted kind do the same with their
  situation's `designs`. An unknown type never reads as 0 attack.
- `--no-designs`, or a catalog without the rules: exactly stage A's leader.

### 19.11 Viewer

- `model.js` `unitDef(type)`: a type not in the run's `catalog.json` is
  looked up in the turn's `state.nations[*].designs`; the result is the
  base's definition with the design's name, attack, defense, speed,
  max_strength and cost, and `design: true`.
- `mapview.js` `unitGlyph`: a design draws its base's glyph and a small mark
  (a dot at the glyph's upper right corner, in the nation's colour's light
  tint).
- The nation panel gains a **Designs** list (only when the nation's
  `designs` is not null and not empty): `Assault tank (ardenia_d1), on tank:
  attack 12, defense 1, speed 2, max 12, cost 30`, `, retired on turn 9`
  appended when retired.
- Log lines, category `designs: 'Designs'` in the filter:
  `design_made`: `Ardenia designs Assault tank (ardenia_d1) on tank: attack
  12, defense 1, speed 2, max 12, cost 30.`; `design_retired`: `Ardenia
  retires Assault tank (ardenia_d1).`
- Text through `textContent` only, never `innerHTML` (names are written by
  models). A run without designs looks exactly as before.

### 19.12 Fixed points

1. **Stage A.** `tools/command/baseline.py . tools/endings/stagea_baseline.json
   --no-designs` prints `different: none` (recorded by A7 at the end of
   stage A with both endings on). Until B3 adds the flag the check is the
   same command without it (`designs` is off by default until then). Not to
   be confused with `tools/command/stagea_baseline.json`, phase 6 stage A's
   file.
2. **The older fixed points,** with `--no-designs` added:
   `tools/endings/phase6_baseline.json` with `--no-collapse --no-peace
   --no-designs`; `naval_baseline.json` with `--no-command --no-collapse
   --no-peace --no-designs`; `tools/command/stagea_baseline.json` with
   `--a-adviser none --b-adviser none --no-collapse --no-peace --no-designs`.
3. **Resume.** Stage A runs resumed on the new code finish as on the old,
   byte for byte. A design run resumed the turn after a design was made, and
   one resumed with a retired design whose units live and whose build is
   queued, equals one played straight.
4. **Rejections.** Scripted leaders, generals and advisers: 0 rejected
   orders, on the plan's set and the wide set, designs on.
5. **Signatures.** `LeaderResult`, `Leader.take_turn`, `make_leader`,
   `build_briefing`, `validate_orders` and `resolve_turn` keep theirs.
6. **Determinism.** A design game played twice under two `PYTHONHASHSEED`
   values gives byte-identical turn files.
7. **Fog fuzz.** In whole scripted games with fog on (names made unique per
   game), no leader, adviser or general text, no situation dict and no
   `past_turn_text` of a nation holds an enemy design's name or its stats
   line before a unit of it appears in the nation's `enemy_units` with
   `seen_turn` equal to the turn.
8. **Design fuzz (B6).** Every legal design of every base at tech levels 0
   to 3 is accepted by validation, priced as `design_cost` says, built and
   fought in real games with no engine error; one step past each cap (each
   stat, the points, speed 3, the fourth design, the fee) is rejected with
   19.4's reason.

### 19.13 Parts, and the tests each adds

B2 and B3 run side by side after B1; B4 after both. Each part runs the whole
suite and fixed points 1 and 2 before it reports.

- **B1** (`model.py`, `data/catalog.json`, `designs.py`, `orders.py`,
  `engine/`, `fog.py`, `tech.py`, `setup.py`, `supply.py` and `naval.py` if a
  read is found there, `tests/fixtures/catalog_phase7a.json`; tests;
  opus high): 19.1's settings and rules, 19.2 to 19.6, `schema_for`'s part
  of 19.4. Tests: `Settings` round trips, the refusal without economy or
  tech, an old manifest; `for_settings` strips the group alone and the stage
  A catalog is the fixture byte for byte; rule range refusals and the
  reserved ids; `Design` and `NationState` round trips and every refusal of
  19.2; `points2`, `cap2` at levels 0 to 3 with and without a requirement and
  for cavalry, `stat_cap` at 1.5 on 5 (7) and 7 (10), `strength_floor` on 6
  and 9, `design_cost` rounding up; `with_designs` returning the same object
  without designs, idempotent, retired kept, order; every row of both 19.4
  tables and the five build cases; the fee taken before builds (a design and
  builds that together overspend: the builds are cut, not the design);
  retire then design in one turn at three in use; the schema with and
  without designs, with peace and command on and off; the engine's
  `ValueError`s; both events and their field order; a design unit's combat
  power, speed, sight, tech bonus and recovery cap; the T+1 rule; a retired
  design's queued build appearing; `enemy_designs` added on first sight,
  kept, fog off; every stage A turn file unchanged with designs off.
- **B2** (`briefing.py`, `leaders/tools.py`; tests; opus high): 19.7 and
  19.8, and the merged catalog at the briefing's entry points (19.3: the
  leader's, general's and adviser's situation and `past_turn_text`). Tests: the five budgets; the DESIGNS part, the `pts` column, the
  example lines and `thirteen`/`twelve` with each combination of command and
  peace; the situation sections and dicts, empty lists left out, retired
  lines, fog off heading; no LAST TURN line; a general's DESIGNS section and
  his texts unchanged without one; the adviser's texts; stage A texts and
  dicts with designs off; each recovery case of 19.8.
- **B3** (`runner.py` if needed, `cli.py`, `leaders/scripted.py`,
  `tools/command/README.md`; tests; opus high): 19.1's command line, 19.9,
  19.10. Tests: the flag and the manifest it writes, the silent off without
  economy or tech, the first printed line; each strategy's design on a
  hand-built situation, none when points are short, none twice; the
  substitution in the buys; lookups of own and seen designs; fixed points 3
  to 6 on short games.
- **B4** (`viewer/`; the fixture run if it needs a design; sonnet medium):
  19.11. Checks: the list, the mark, both log lines and the filter, an old
  run unchanged, no `innerHTML`, `tests/test_viewer_syntax.py` green.
- **B5:** a fresh review of the stage, read-only (opus high).
- **B6** (`tools/endings/`, scratch; opus high): designs against
  `--no-designs` on the plan's set and the wide set (decided games, each
  ending's count and turn, wins by strategy, turns played, the share of
  builds that are designs, rejected orders); the design fuzz (point 8); the
  fog fuzz in played games (point 7); the leader's loop need in play from the
  built briefing, nation-turns over 16,384 against stage A's 63 of 60,562
  (18.15 A7.3).

### 19.14 Decisions made while pinning

1. **Half-points.** Choice 11's "half its max" makes odd maxima give half a
   point. Sums are kept doubled (`points2`) so every comparison is whole and
   exact; the text shows `23.5` where it is half. All twelve default land
   types have even maxima, so every base's `pts` is whole.
2. **A sixth rule, `design_speed_points`.** Choice 11's "4 for speed 2" is a
   tuning constant, so it is data (the project's rule). The plan's five rules
   stand as named.
3. **The cap is judged on the input state** (the level the nation has when
   it orders), with no extra point for a base without a field (cavalry), and
   from what the base itself needs (medium tank at armor 3: +2).
4. **The schema departs from the plan's `object | null`:** `design` is an
   array of zero or one object and `retire_design` a plain string, `"none"`
   for nothing, the reasoning of 18.14 point 1 (strict modes refuse a `null`
   in a type union on some providers). Validation still accepts the plan's
   shapes (a bare object, `null`). The two properties carry no description:
   with "See DESIGNS." the tools grow by 22 tokens and budget 1 fails
   (measured 134 for `design`, 14 for `retire_design`, 10 for the two
   `required` entries, against 44 for `peace`).
5. **Budget 1 is met at 396 to 397 of 400**, three tokens to spare, by
   wording the DESIGNS part tightly and leaving out the rule line under the
   example (`- design, retire_design: see DESIGNS.`, 15 tokens). The plan's
   own section 0 estimate (245 + 43 + 126, 414) already passed 400; the
   first draft came to 616. "max" in the text where the key is
   `max_strength` follows the UNIT TYPES column; validation reads `max` as
   `max_strength`. "Attack, defense, max at most 1.5x" names the three
   stats so that speed 2 on infantry does not read as forbidden.
6. **Format of the situation sections.** One header naming the columns
   (162 tokens typical, 187 worst) rather than labelled fields on every line
   (200 typical, 224 worst, over budget 2).
7. **The adviser's budgets rise** to 5,900 and 7,600: he gets the same
   DESIGNS part and columns as his leader (one renderer, and he advises on
   designs), and 18.7's limits had 85 and 205 tokens of room. His call stays
   inside 16,384 (7,506 + 64 + a 4,000 reply).
8. **A general's 8,192.** 17.9 sized his turn-1 prompt so that a 4,000-token
   reply fits 8,192. Turn 1 holds no design, so that holds; a later turn
   with six designs in his area can pass it, as a larger later situation
   already can, and Ollama then takes the next context size; nothing fails.
9. **Names** follow a general's name rules, plus: not an id of any kind
   (`ardenia_d2`, `tank`), unique per nation ignoring case, retired ones
   included, so an old unit line never becomes ambiguous.
10. **No LAST TURN line** for the design events: YOUR DESIGNS shows the
    result the same turn, and a line would cost tokens every turn after.
11. **Builds by id only,** with helpful reasons for a name, for this turn's
    new id and for a retired id; the unknown-type list never names an enemy
    design.
12. **Enemy design ids may appear without stats** (a unit line, a destroyed
    unit): the id leaks only that a design exists, which seeing the unit
    already shows.
13. **The scripted designers substitute at the buy,** not by adding the
    design to the pools: the pools' tie-breaks sort type ids, and
    `ardenia_d1` sorts before `infantry` while `valmark_d1` sorts after, so
    two nations would play the same strategy differently.
14. **Effect, estimated after the fact.** B3 is not built, so the scripted
    designers were emulated on the stage A code (scratch: the three designs
    added to a copied catalog as hidden types, the scripted leader buying a
    design where it bought the base from turn 2, both nations' starting
    points set to 0 to stand for the turn-1 fee). Plan's set, seeds 42 and
    7, nine pairs, 60 turns:

    | Arm | collapse | surrender | capital capture | peace | era end | decided | turns played | design builds |
    |---|---|---|---|---|---|---|---|---|
    | stage A (control) | 7 | 4 | 3 | 3 | 1 | 14 | 410 | 0 of 1,096 |
    | fee only | 6 | 4 | 3 | 3 | 2 | 13 | 418 | 0 of 1,092 |
    | designs | 7 | 4 | 2 | 3 | 2 | 13 | 440 | 460 of 1,123 (41%) |

    The control reproduces 18.12 point 7's row. Against the control two
    winners change (seed 7 balanced mirror: Ardenia to Valmark; seed 7
    balanced against turtle: Ardenia's collapse win to an era-end draw), both
    already by the fee alone; against the fee-only arm no winner changes and
    one ending's type does (seed 7 aggressor against turtle, a capture on
    turn 12 becomes a collapse on turn 15). Games grow by about 5%. 0
    rejections in every arm (validation of designs is not emulated). The
    emulation does not model fog on designs or what a seen design changes in
    the enemy's estimates, so these are an estimate only: B6 measures the
    built code on the plan's set and the wide set.
15. **The loop need is not measured in play** (it needs B2's briefing in
    whole games). Stage B adds up to 397 static and tool tokens and, with
    scripted designers (one design a side), about 60 situation tokens, 187
    at most; stage A's largest need on the wide set is 17,105 with 63 of
    60,562 nation-turns over 16,384 (as built, 18.15 A7.3), and games grow by about 5% in the
    emulation, so crossings will rise. B6 counts them; nothing fails at a
    crossing (Ollama takes 32,768), and the lever, if the owner minds, is a
    shorter DESIGNS part, not the rules.

### 19.15 Decisions made while building stage B

**B1 (settings, state, `designs.py`, validation, engine, fog):**

1. `Design.from_dict` and `GameState.from_dict` have no catalog, so they cannot refuse a base the catalog lacks or check a unit's type against the merged catalog: `from_dict` refuses a base of the design form, and `with_designs` raises for a base the catalog lacks. `NationState.from_dict` gained an optional `nation_id` so it can check `<nation>_d<n>`; `GameState.from_dict` passes it.
2. A design retired by this turn's `retire_design` cannot be built this turn, in validation (`<id> is retired; it can no longer be built`) and in the engine, which retires before the builds.
3. The engine raises for a build of any design that is not the nation's own (an enemy design, this turn's new id), and re-runs `designs.check` on the input state, raising unless the result is exactly the `Design` it was given.
4. The live-count reason prints the actual count (`you have 3 designs in use, the most; retire one first`); the fee reason prints `max(0, left)`.
5. `can_be_base` also refuses any id of the design form, so a merged catalog passed by mistake is safe. A name is checked as an id against the catalog's unit and ship ids and `DESIGN_ID`, ignoring case; with the navy off there are no ships, so a ship's name is then allowed.
6. `designs.check` gives the not-an-object reason itself and checks a missing key first; it imports `orders._show` inside the function, to avoid an import cycle.
7. `retire_design` matches the id as well as the name, ignoring case.
8. Unit-type reads routed through the merged catalog: `orders.validate_orders` and `validate_general_orders` (merge once; `_check_build`, `_spent`), `engine/resolve.resolve_turn` (merge once; movement speed, `combat._power`, the builds, `requirement_unmet`, `unit_bonus`, both recoveries, `new_unit`), `fog.update_beliefs` (merge; sight, `_tech_minimums`). `tech.py`, `supply.py`, `naval.py` and `setup.py` needed no change. Hiding `design_made` and `design_retired` from the enemy under fog is the briefing's event filter (B2).

**B2 (briefing and tools):**

1. The static's `rules` gain the six `design_*` rules, as other groups do; `points` is the last field of every land type entry (bases or not); the static's `designs` comes after `peace`. A general's static drops the rules, `designs` and each type's `points`.
2. The situation's `designs` is its last key. A general's `designs` sits after `front`, before `buildings`; his DESIGNS section follows YOUR UNITS and its blank line, before ENEMY UNITS, and lists only the designs of units in his lines: his nation's (retired ones included), then the enemy's.
3. `design_made` and `design_retired` join the event lists only with designs in play (the enemy's hidden under fog); they appear in `last_turn.events` in the dicts but print no line. A general never gets them: they name no unit or region.
4. The merged catalog goes only to `_situation_dict`, where the type lookups are; the static, the view and the economy, tech, naval and command parts take the plain catalog.
5. Enemy designs read from beliefs are cleaned: an entry without a design id, a string name and base, and whole-number stats and `seen_turn` is skipped, as are duplicates and extra keys. `in_use` counts the designs not retired, with or without units.
6. `_recover_design` converts the stats in a bare object too, keeping it bare (19.8's "left as it is" is about its shape); `"12.0"` becomes 12 as `_points` does. `_recover_retire` works as `_recover_peace`.
7. Measured as built: budget 1 is 396 to 397 of 400; budget 2 187 of 200 (167 with ordinary names on two-digit stats); the adviser 5,743 to 5,839 of 5,900 and 7,231 to 7,506 of 7,600; a general's static is stage A's and his DESIGNS section with six designs is 160 of 160 at worst.

**B3 (command line and scripted designers):**

1. A scripted leader sees only its briefing, but `designs.check` needs a `Catalog` and a `GameState`: it builds a minimal catalog from the static (unit types, ship ids, the `design_*` rules) and a state at the turn before, with its levels and no designs; a test checks it agrees with the real catalog.
2. "Never tries again" after a refusal: the leader keeps nothing between turns, so it checks again each turn; with fixed rules the same refusal repeats until its levels change.
3. The stat cap is read from `design_stat_mult`, not a literal 1.5, so a changed catalog never gives a design `check` refuses.
4. `design` (`[]` when none) and `retire_design` (`"none"`) are sent every turn designs are in the static, directly before `builds`, so `peace` stays the last key before `message`.
5. The substitution compares cost only (a design's men, oil and steel are always its base's) and takes the first own design in use on that base, by number. Type lookups by a unit's type go through a separate table of known types (own designs and the situation's enemy designs); the pools still read the static table. An unknown design id reads as infantry, never as 0 attack.
6. The fee is subtracted after upkeep and before the research hold, the order validation uses.
7. Plan's set, designs on (60 turns): 7 collapses, 4 surrenders, 2 capital captures, 3 peaces, 2 era ends, 440 turns played, 503 of 1,235 land builds designs (40.7%), 0 rejected orders: 19.14 point 14's estimate in every count. Five games end differently from `--no-designs`.
8. Designs are on by default from this part, so tests pinned to stage A games gained `--no-designs`, and so do the fixed-point commands in `tools/command/README.md`. A4's plan's-set rejection count read a key the records do not have (`rejected`, not `rejections`) and could not fail; it now counts `rejections`, still 0.

**B4 (viewer):**

1. Designs are gathered from every turn the viewer builds and kept per run (ids are never reused), so `unitDef` needs no turn; `typeLabel(type)` gives a design's name and any other type unchanged, and every type shown in the unit and ship tables, battle lines, build queue, order text and tooltips goes through it, so old runs look as before.
2. The mark is a dot at 68% of the counter's width and 20% of its height (clear of the count badge), the counter colour mixed 70% toward white with a thin outline.
3. The Designs list follows the Technology panel, by design number, in the truth view and the nation's own view; a view through the other nation's eyes hides it.
4. The `designs` log category is shown by default, as `endings` is. A `design_*` event without a string `design` is skipped; a retire line takes the name from the known designs, else the id. A design whose base is missing from the catalog is still defined from its own fields, with the first-letter glyph.

**B5 (review), and what was done with it.** No high finding.

1. Medium: the leaders' rejections in two of B3's whole-game tests (`test_designs_scripted.py`, `test_designs_cli.py`) were never counted (a record's top-level `rejections` is `{nation: [...]}`, and the counter took only lists), the same defect B3 fixed in stage A's test. Both counters now count every seat, and a test checks the counter on a hand-made record. The games themselves are clean: 0 rejections over the plan's set.
2. A design name may still read as another kind of id (`r01`, `g1`) or use letters outside ASCII that look like a type's (`ｔａｎｋ`): the code follows 19.4's table, which is narrower than 19.14 point 9's "not an id of any kind". 19.14 point 9 is read as the table: a name cannot be a design id or a unit or ship type id. No character that could break a prompt line passes (newlines, tabs, quotes other than `'`, controls are refused).
3. The viewer's log showed the other nation's `design_made` lines in a nation's own view while its panel hid them; `designs` lines are now filtered by nation in that view, as `command` lines are.
4. `retire_design: []` is now recovered as `"none"` by the tools, as `design` reads `[]`.
5. Left as they are: the DESIGNS part does not state the name rules (24 characters, letters first, the characters allowed): budget 1 has 3 tokens of room, and a rejected design costs no fee, so a model learns them from the reason. Two B1 tests are weaker than their names (designs off checks the keys are absent; stage A identity is checked by the fixed points and B2's digest), and determinism under a second hash seed is fixed point 6's test.

**B6 (playtest, fuzzes):**

1. The tooling's old arms keep designs off (the tool builds the settings without them; `det.py` resumes with `--no-designs`); `+designs` turns them on. `command+collapse+peace` still gives stage A's wide-set row and tokens exactly.
2. Wide set, designs on against off (both endings on): capital capture / collapse / surrender / peace / era end 96 / 395 / 197 / 234 / 158 against 123 / 375 / 194 / 248 / 140; 688 decided against 692 (McNemar z −0.3); 30,677 turns against 30,281; captures −1.93 a game (paired z −3.6); wins aggressor / balanced 461 / 227 against 477 / 215. 39.2% of land builds are designs (aggressor 14.5%, balanced 46.2%, turtle 78.8%). 0 rejected orders and 0 misses from every seat.
3. The enemy sees 1,970 of 2,160 designs, the first at turn 4 (median), three turns after it was made.
4. Design fuzz (`tools/endings/fuzz_designs.py`): all 36,989 legal designs of 32 base-levels accepted and priced as pinned; every step past a cap refused with 19.4's reason; 180 games with 1,032 designs on 8 bases, 190 retired, 5,372 design units built, no engine error.
5. Fog fuzz (`tools/endings/fuzz_fog.py`): 192,436 briefings and 61,354 `past_turn_text`s over 1,260 games, 0 leaks; the check shows enemy designs after sight 48,309 times, and a planted leak fails it.
6. Loop need: 832 of 61,354 nation-turns over 16,384 (stage A 63), largest 17,466. 645 of them cross on the fixed 397 tokens of DESIGNS text and tools alone; the design sections are at most 87 tokens in play (budget 200), a general's at most 63 (160). Fewer crossings than phase 6's game (994); nothing fails, Ollama takes 32,768. Kept as pinned (19.14 point 15's lever, a shorter DESIGNS part, is not pulled).
7. `det.py` with designs: identical under two `PYTHONHASHSEED` values, and resumed after the turn a design was made and after its first purchase, byte for byte.

## 20. Model readiness (2026-12-15)

What the first games with local models on every rule turned up, fixed in what a
leader is told and in what validation forgives. Nothing here changes turn
resolution, the state, the orders schema, the static briefing or either
briefing **dict**; scripted leaders read the dicts, so their games are the
same byte for byte. Only `situation_text` (and `past_turn_text`) differ.

### 20.1 Blocked builds

Models kept ordering units into full cities: twelve identical lines said they
waited, and none said why or what to do.

- YOUR BUILD QUEUE prints one line per unit type, region and ready turn, at
  the first such item's place. More than one puts the count first: `- 3
  infantry in r04 Orashire: appear at the end of turn 12`. One keeps the old
  wording.
- A due land unit (`turns_left` 0 or less) says what it waits for, the first
  that applies: the region is in `cut_off` (`due, waiting: the region is cut
  off`, as a ship's line); the region holds its capacity (`due, but the city
  is full (8 of 8 units): move units out. An order for more here is refused
  unless they fit too.`, section 21);
  else the old `due, waiting for room (tries again at the end of this turn)`.
- `build_delayed` events with the same unit type, region and reason share one
  line, at the first one's place: `Your 12 infantry in r04 Orashire are due
  but the city is full; they wait.` and `Your 3 infantry in r04 Orashire wait:
  r04 is cut off.` One event keeps the old wording. Events count toward the
  80 lines shown after grouping.

### 20.2 A message that says "none"

Text that is only `none` or `null` (any case, less spaces, full stops and quote
marks at its ends) is read as no message (7.4), as blank text is: models write
the word for the value, and as often `None.`.

### 20.3 Tried and taken out

**Examples for features not in use.** For one commit (e7eb876) a leader with no general and a FRONT region with 3 or
more units read a ready `command` item with its own unit ids, and one with no
design and points for two fees a legal `design`. In the next 15-turn
`qwen3.5:9b` mirror they stood in 27 and 21 of 30 leader briefings; no general
was appointed and no design made, as in the game before. They cost up to 90
and 80 tokens a turn in a text that is short of room, so both are gone.

**A reminder of peace.** Until the commit after 2e8b29e a leader with less
than 40% of all regions, from `earliest_turn` on and with no offer standing,
read under ENDINGS `You hold 11 of 30 regions and are behind; "peace":
"offer_peace" proposes a draw.` It works: asked again on four lost turns of
`phase7-demo`, `qwen3.5:9b` offered peace in 7 of 8 replies and not once
without it. But the side that was winning 19 or 21 regions to 11 or 9, shown
that offer, took the draw in 7 of 8 replies too (6 `accept`, 1 `offer_peace`,
which answers a standing offer). Together they would end most lopsided model
wars in a draw soon after turn 10, which is for the owner to want.

### 20.4 Fixed points

Wherever an earlier section checks a `*_baseline.json` file of `tools/`, the
file to check is now the one ending in `_c20.json`, with the same flags. The
first recordings stay: they differ from these in briefing text alone.

## 21. No builds behind a blocked one (2026-12-15)

Owner's decision of 2026-12-15. Local models went on ordering units into
cities that were full with finished units waiting, although their briefing
said so: points and men were paid for units that never appeared.

- **The rule.** A build of a **land unit** in a city is refused when at least
  one finished land unit of the nation waits there (`turns_left` 0 or less)
  and the nation's units that **stay** in the city, plus all that wait, are at
  least its capacity. Nothing is paid. The whole item is refused, whatever its
  count.
- **A unit stays** unless its order, as these orders leave it, is a move to
  another region, or it lands. A standing move counts as leaving, a general's
  unit by the order it has; whether the move succeeds is not looked at.
- **The reason**: `r04 holds 8 units: 6 stay there and 5 finished units already
  wait for room; move more units out first` (`1 finished unit already waits`).
- **Its place** in a build's checks: after the cut-off check, before the count.
- **Not covered:** a full city with nothing waiting, units still being built,
  builds in other cities, and ships, which need no room.
- Validation only. The engine, the state, the settings, the schema and the
  static briefing do not change; the queue line of 20.1 states the rule where
  it applies. There is no switch: a run begun before it is checked by it from
  its next turn.
- **Tried first:** refusing while the city was full at the start of the turn,
  whatever was ordered out. It refused good orders: a scripted leader that
  clears a city buys units for the room left over in the same turn. 640 of the
  1,080 games of the wide set changed.
- **Checked:** all 1,080 games of the wide set (designs on) are the same as
  without the rule, trajectory for trajectory. The `_c20.json` fixed points were
  recorded again for the queue line; only briefing text differs.
