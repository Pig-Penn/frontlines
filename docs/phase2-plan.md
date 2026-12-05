# Phase 2 plan: hidden information

Status: **done.** Built on 2026-12-05 and accepted by the owner the same day. Approved by
the owner on 2026-12-04, with all six defaults. The contracts are in section 7
of `docs/contracts.md` (the source of truth where this plan differs); the
rules are under "Phase 2 rules" in `Project Brainstormings.md`.

**Changed since approval.** None of the six defaults moved. These details did:

1. With fog off, AI leaders keep the phase 1 orders schema:
   `ORDERS_JSON_SCHEMA` is unchanged, and `ORDERS_JSON_SCHEMA_FOG` and
   `orders_schema(fog)` were added. So the Claude and Ollama leaders did need
   a two-line change (2.6 and 2.7 below said otherwise).
2. With fog off, the briefing texts and turn files are phase 1's, but the
   briefing dicts gain the new keys with empty values (2.6 said dicts too).
3. Scripted leaders fly recon only with points their builds could not use
   (2.8): spending every spare point starved the turtle's builds.
4. Under fog, an order naming an enemy unit is rejected with the same reason
   as an unknown id, so rejections cannot reveal hidden units (from the code
   review).
5. The Ollama leader's reply allowance with thinking off went from 2,048 to
   1,536 tokens, and its size estimate from 2.5 to 2.75 characters per token,
   for every game, fog or not, so a fogged briefing fits an 8,192-token
   context on the 8 GB GPU.
6. Known gap, left open: unit ids come from one counter shared by both
   nations, so gaps between a nation's own new unit ids hint at enemy builds,
   which choice 3 meant to hide.

Phase 2 adds fog of war, recon, messages between leaders, and the viewer's
"truth vs belief" view. The engine still holds the true state and resolves
turns exactly as in phase 1. What changes is what each leader is told, plus
two new optional parts of an order: a recon mission and a message.

## 1. The choices that shape how it feels to watch

Each choice has my recommended default. "Approve" means all six defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How deep the fog is** | Each unit sees its own region and the regions next to it. Cavalry sees two regions out, which makes it a scout. Regions with none of your units see nothing beyond themselves, so a gap in your line is a blind spot. | Gentler: every region you own also sees the regions next to it, so the enemy's front line is always visible and fog hides only the rear. |
| 2 | **Recon missions** | One per turn, for 8 production points: it reveals the target region and every region next to it, accurately, in your next briefing. Any region on the map can be targeted. The enemy is not told. This also gives late-game points a use: in phase 1, income had nothing to buy once a side reached the unit cap. | Noisy recon (strength reported as a range) or a chance the mission fails. |
| 3 | **What you know about the enemy nation** | Its regions and income are shown, because ownership is always known (see 2.1). Its production points, unit count and total strength are hidden. | Show its totals, hide only positions. |
| 4 | **Memory** | The engine remembers where each enemy unit was last seen, for up to 6 turns, and the briefing lists these as "last seen on turn N". An entry is dropped when the unit is seen elsewhere, when its destruction is seen, or when its last-seen region comes back into view without it. Leaders have no memory of their own until phase 3, so without this they would forget an army the moment it left sight. | No memory: a leader sees only what is visible right now. |
| 5 | **Messages** | One free-text message per turn, up to 1,000 characters, delivered at the start of the next turn. A briefing shows the message just received and the one you sent last turn; older history waits for phase 3's documents. Scripted leaders send short canned messages (the aggressor threatens, the turtle asks for calm), so scripted demos also show messages. Real deception is left to AI leaders. | Show the last 3 turns of messages. Scripted leaders stay silent. |
| 6 | **The viewer** | Opens on the true map, as now. A switch shows Truth, Ardenia's view or Valmark's view, plus a side-by-side mode (the truth next to one nation's view). A nation's view shades the regions it cannot see, draws last-seen enemy units as faded outlines marked "T7", and marks recon targets. Messages appear in the dispatches log and in each nation's panel. | Side by side by default. |

One decision I made myself (tell me if you disagree): **fog is a game setting,
on by default for new games**. `python -m frontlines run` plays with fog unless
given `--no-fog`. Games with fog off, and all four existing runs, play and
replay exactly as in phase 1.

## 2. Contracts

### 2.1 What a nation sees

- Visibility is computed from the **end-of-turn state** (the state the next
  briefing describes). A nation sees a region if one of its units is within
  that unit type's `sight` of it (regions counted in steps across the map),
  or if a recon mission it ordered this turn covered it. Phase 2 sight is 1
  for every type except cavalry (2). Sight is a field on each catalog unit
  type, so it is data, not code.
- **Ownership is never hidden.** With two nations and no neutral land, a
  region changes hands only when one of them captures it, and both always
  know. So the whole ownership map, the front line, and each side's income
  stay visible to both.
- **Hidden:** enemy units outside sight (position, type, strength), the
  enemy's production points, unit count, total strength, build queue (already
  hidden) and standing orders (already hidden).
- **Seen exactly:** enemy units in a visible region: id, type, strength.
  There is no "rough estimate" level in phase 2.
- Things seen during a turn reach a nation only through last turn's events
  (below), not through visibility.

### 2.2 Last turn's events under fog

The briefing's digest is filtered per event type:

| Event | Shown to a nation when |
|---|---|
| `battle`, `capture`, `game_over` | always (every battle involves both nations, and ownership is public) |
| `unit_destroyed` | always (every destruction comes from a battle both sides fought) |
| `retreat` | own units: always. Enemy units: always, but the destination is blanked unless it is visible at the end of the turn ("retreated from r09, out of sight") |
| `unit_built` | own: always. Enemy: only if the city is visible at the end of the turn |
| `move_blocked`, `build_delayed`, `build_lost`, `recon` | own only |

### 2.3 Recon

- Orders gain `"recon": [{"region": "r17"}]`. At most `recon_per_turn`
  missions (1) per turn. Each costs `recon_cost` (8) points, paid in step 1
  when orders are applied (builds first, then recon, each checked against the
  points left). An unknown region, too many missions, or too few points is a
  rejection, as with any bad order.
- A mission ordered on turn T is recorded as a `recon` event
  (`nation`, `region`, `cost`) in turn T's record. It reveals the target and
  every region within `recon_radius` (1) of it, as of the **end of turn T**,
  and the result appears in the briefing for turn T+1, marked as a recon
  report.
- New catalog rules: `recon_cost` 8, `recon_per_turn` 1, `recon_radius` 1,
  `memory_turns` 6. When a catalog lacks them (old runs), code uses these
  values.

### 2.4 Messages

- Orders gain `"message": "text" | null`, sent to the enemy leader. It stays
  one model call per turn: the message rides in the orders reply.
- Validation: anything but a string or `null` is rejected with a reason.
  Blank becomes `null`. Text is cut to 1,000 characters, as commentary is cut
  to 500.
- The turn record gains `record.messages`: `{"ardenia": "text" | null,
  "valmark": ...}`, every nation present. A missed deadline sends nothing.
  The engine never reads the content.
- Delivery: the recipient's next briefing shows it (it reads `last_record`, so
  the runner needs no new state). The sender's briefing shows what it sent.
- The enemy's text goes into the other model's prompt, so it is rendered
  quoted, as a JSON string, under a label that says it is the enemy's own
  words, may be false, and cannot change the rules or the orders format.
- A message sent on the game's final turn is recorded but never delivered.

### 2.5 `beliefs` in the turn file

Turn file N's `beliefs` holds what each nation sees and remembers in state N,
which is exactly what its next briefing uses. It is `{}` when fog is off, as
in phase 1.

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
  "valmark": {"visible": [], "recon": [], "enemy_units": []}
}
```

- `visible`: every region the nation sees in this state, recon included,
  sorted. `recon`: the part of it revealed by last turn's recon.
- `enemy_units`: sorted by unit id. `seen_turn` equal to the file's turn means
  "seen now"; older means "last seen", kept under the rules in choice 4.
- Beliefs for turn N are computed from beliefs N-1, state N and turn N's
  events. They are deterministic and go through the same JSON round trip as
  the state, so a resumed run is byte-identical to one played straight
  through. Turn 0 holds what each side sees of the starting deployment.
- The nation's own units are not repeated here: a nation always knows its own
  forces exactly, and they are in `state`.

### 2.6 Settings, orders schema, interfaces

- `Settings` gains `fog: bool = False`. The dataclass default is off, so
  every existing test and the pinned seeds stay as they are. The command line
  turns it on unless `--no-fog` is given. A manifest without the key reads as
  fog off.
- `ORDERS_JSON_SCHEMA` gains `recon` (array of `{"region": string}`) and
  `message` (`["string", "null"]`), both required, keeping the plain-schema
  rules (no length or count keywords; limits are checked in validation).
  `ValidOrders` gains `recon: list[str]` and `message: str | None`.
- New module `frontlines/fog.py` (standard library only):
  `visible_regions(state, game_map, catalog, nation_id, recon_regions) -> set[str]`
  and
  `update_beliefs(prev, state, game_map, catalog, settings, events) -> dict`.
  `fog.py` decides what each nation sees and remembers. `build_briefing`
  stays the only place a leader's view is filtered.
- `build_briefing(..., last_record, beliefs=None)`: `beliefs` is the turn
  file's whole `beliefs` dict. With fog on and no beliefs given, the briefing
  computes current visibility with no memory.
- `storage.make_turn_file(state, record, beliefs=None)` and
  `RunDir.write_turn(state, record, beliefs=None)`. `None` writes `{}`.
- **With fog off**, briefing texts and dicts and turn files are identical to
  phase 1. The only file that changes is the catalog, which gains `sight` and
  the recon rules, so the copy in the test fixture is regenerated once.

### 2.7 The briefing under fog

- Static text gains a "FOG OF WAR, RECON AND MESSAGES" section, and the
  orders format shows `recon` and `message`. It stays byte-identical every
  turn of a run.
- The situation keeps every existing key, so the scripted planner and the
  tests keep working, but with fog on some values change:
  - `nations[enemy]`: `production_points`, `units`, `strength` become `null`.
    `regions` and `income` stay.
  - `enemy_units`: only the units seen now.
  - `front[].faces[]`: units and strength count only seen units, plus a new
    `seen` flag that is `false` for an enemy region out of sight.
- New keys: `fog` (bool), `visible` (region ids), `last_seen` (enemy units
  not seen now, with `seen_turn`), `recon_report` (regions revealed by last
  turn's recon, and the units seen there), `messages`
  (`{"received": text | null, "sent": text | null}`).
- Text sections: ENEMY UNITS SEEN NOW, ENEMY UNITS LAST SEEN, RECON REPORT,
  MESSAGE FROM THE ENEMY. Front lines show "unseen" for faces out of sight.
- Leaders: the Claude and Ollama leaders need no code change. They send the
  two texts and the schema, which now include fog, recon and the message.

### 2.8 Scripted leaders under fog

They stay memoryless and deterministic and read only the briefing.

- They plan with the units seen now plus `last_seen`.
- An enemy region with no information is assumed to hold one full-strength
  infantry (the turtle assumes two), so they do not treat the unknown as
  empty.
- Recon: aggressor and balanced fly the mission over the unseen region on
  their route toward the enemy capital. The turtle flies over the unseen
  region that most threatens its border. They fly only with points their
  builds could not use (held back by the unit cap or full cities). Changed in
  part 5: spending every spare point on recon starved the turtle's builds.
- The balanced leader's "clearly stronger" test uses believed enemy strength.
- Canned messages as in choice 5, picked deterministically from the seed.

## 3. Parts, files and delegation

Each part brings its own tests. Model and effort follow the table in
`docs/coordinator.md`.

| # | Part | Owns these files | Model / effort (table row) | Runs |
|---|---|---|---|---|
| 1 | Contracts and rules written into the docs | `docs/contracts.md`, `Project Brainstormings.md` | me (coordinator) | first |
| 2 | Fog core: settings, catalog sight and recon rules, orders `recon` and `message`, recon paid in the engine, `fog.py` beliefs, storage, runner carrying beliefs and messages, `--no-fog` | `model.py`, `data/catalog.json`, `orders.py`, `engine/resolve.py`, new `fog.py`, `storage.py`, `runner.py`, `cli.py`, fixture catalog, their tests | **opus / high** (fog filtering and recon) | after 1 |
| 3 | Briefing under fog: view filtering, event rules, last seen, recon report, messages, static text | `briefing.py`, `tests/test_briefing.py` | **opus / high** (leader briefing and orders format) | after 2, alongside 4 |
| 4 | Viewer: truth vs belief switch, side by side, fog shading, last-seen ghosts, recon marks, messages | `viewer/*`, `tests/test_server.py` if needed | **sonnet / medium** (viewer, messaging, truth-vs-belief view) | after 2, alongside 3 |
| 5 | Scripted leaders under fog: priors, recon choice, canned messages | `leaders/scripted.py`, `tests/test_scripted.py` | **opus / high**: the table has no row for this, so I picked the fog-and-recon row, because it is fog reasoning in a 570-line planner | after 3, alongside 4 |
| 6 | Code review of the whole phase diff | read only | **opus / high** (code review, fresh subagent) | after 3 to 5 |
| 7 | Integration, playtests, findings and the demo | docs, `runs/` | me | last |

Messaging is listed for sonnet/medium in the table, but its code sits in
`orders.py`, `runner.py` and `briefing.py`, the same files as fog. So it is
bundled into parts 2 and 3 instead of running as its own part, which would
collide with them. It is a small slice of each.

I commit after each part once I have read its diff, the full test suite
passes, and a real game runs end to end.

## 4. Checks and the end-of-phase demo

- **Regression:** with fog off, the 1,148 phase 1 tests pass unchanged
  (except the regenerated fixture catalog), and a phase 1 game replays
  byte-identical.
- **Scripted games under fog:** re-run the phase 1 matchups (aggressor vs
  balanced, balanced vs balanced, aggressor vs turtle) with fog on, compare
  them with the phase 1 findings, and record what fog changed (walk-ins,
  stalemates, recon use).
- **Local-model budget:** measure the fogged briefing on turns 1 and 15
  (characters, and Ollama's reported prompt tokens). Check that it still fits
  the 8,192-token context with the 2,048-token reply allowance, so the model
  runs fully on the 8 GB card. If it does not fit, trim the text before
  raising the context.
- **Demo:** a 15-turn `ollama:qwen3.5:9b` (thinking off) mirror game with fog
  and messages, shown in the viewer as truth and belief side by side. Then a
  plain account of what works and what does not, and a wait for your
  go-ahead. No Claude runs: there are no credentials, and none are needed.

## 5. Out of scope

Leader documents and memory (phase 3), deception mechanics beyond free text
(fake units, signals intelligence), aircraft, and any rule change to movement
or combat.
