# Phase 6 plan: command

Status: **approved** on 2026-12-12: all thirteen defaults. The owner asked the
coordinator to work without stopping and to settle the questions itself ("Work
autonomously without stopping or asking me to make determinations"), so the
coordinator settled them with the recommended default in every row. Section 2
becomes section 17 of `docs/contracts.md`, which holds where the two differ.
Stage A and stage B are built, reviewed and playtested (2026-12-12; contracts
section 17, findings in `Project Brainstormings.md`); step A9 was added after
stage A's playtest. **Phase 6 is built**; the local-model checks of section 7
were played on 2026-12-15. The fixed points are `tools/command/naval_baseline.json`
(`--no-command`, recorded at 6915321) and `tools/command/stagea_baseline.json`
(`--a-adviser none --b-adviser none`, recorded at 8cfcc36); since 2026-12-15
check the `_c20.json` files instead (contracts 20.4).

**Handoff for stage B (kept for the record; done).** Before writing its contracts, read 17.15 (every
stage A decision) and the stage A findings. What stage B must respect:

- The leader's loop need reaches 15,909 tokens in play (60 nation-turns
  within 1,000 of 16,384), so the paper's 300 tokens in the leader's
  situation are a hard limit. `tools/command/tokens.py --games` measures it
  again.
- A general's prompt passes 4,000 tokens in 42% of in-play turns (largest
  4,895). Stage B adds nothing to it.
- The adviser is a fourth kind of seat (`(nation, adviser id)` or its own
  key). `tools/naval/baseline.py`'s spy keys by nation; key by seat, as
  `tools/command/play.py --tokens` does.
- `--no-command` stays byte-identical to `naval_baseline.json`, and a stage A
  run (generals, no adviser) must replay the same on stage B code.
- Section 7's checks on the owner's PC are still open, and they matter more
  than stage B's polish: does `qwen3.5:9b` delegate at all, and are model
  generals any good.

Phase 6 is build-order item 6: "generals and planners, command points, and local
models behind the provider-neutral interface". The design doc's Delegation section
says leaders can create generals, planners and other subordinates; subordinates on
Claude cost in-game command points drawn from the economy; subordinates on local
models cost none and are limited by the per-turn deadline. Today one model plays a
whole nation: it reads everything and orders every unit. This phase lets a leader
hand part of its army to named generals who fight it for him, and later ask a
staff officer for advice.

## 0. What was checked before writing this

Measured on this machine (Linux, Python 3.13) at commit 6915321. It has no Ollama
server and no Anthropic credentials, so nothing below comes from a live model;
model timings are quoted from the design doc's demo findings and marked so.

- **The suite and the fixed point.** 2,916 tests pass (2 skipped) in 92 seconds.
  `tools/naval/baseline.py` with `--no-navy` still matches `phase5_baseline.json`
  (73 entries, "different: none", 6 seconds), though that file was recorded on
  Windows with Python 3.11. A baseline of today's default game recorded the same
  way (72 games, 4,954 briefings) reproduced itself on a second run. So the same
  tool can guard `--no-command`.
- **The interface is already provider-neutral, and the local leader exists.**
  `Leader.take_turn(briefing, deadline_s) -> LeaderResult` is the whole interface,
  and `OllamaLeader` was pulled forward in phase 1. What is left of that half of
  item 6 is small: `claude.py`, `local.py` and `tools.py` each rebuild the orders
  schema from four flags of `briefing.static` (`_fog`, `_economy`, `_tech_fields`,
  `_navy`, copied in each), and each has its own tool loop of about 130 lines.
- **No tool changes the game.** The six tools only touch documents; every game
  action is a section of the orders object, checked item by item, with rejections
  told next turn. The design doc names a "brief a general" tool. An order section
  fits better: it works with memory off (one call, no tools), for scripted
  leaders, and under the missed-deadline rules that already exist.
- **Local models ignore what is optional.** From the demo findings: no nation used
  `append_document`, `delete_document` or `past_turn`; the leaders ordered no
  construction, no rail and built no ship; one plan was read once. The same model
  does use order sections it is shown an example of (`research` in every demo
  since phase 5, `land` in the last one).
  Choices 3 and 12 follow from this.
- **The runner.** One thread per nation, one deadline for all, a mailbox closed
  at the deadline, late spend counted per nation, calls to one leader never
  overlapping (`runner._LeaderCalls`). The cost cap is checked between turns, so a
  run can pass it by one turn's spend. `resolve_turn` takes `ValidOrders | None`
  per nation, and `None` is a missed turn.
- **Ollama.** The leader's notes say Ollama may serve one request at a time, and
  the context size is shared by every leader on one model and server and only
  grows (a change reloads the model). So generals on the leader's own model run
  one after another on the GPU, in the 16,384 context the leader already forced.
  A smaller prompt saves prompt tokens per call; it does not bring back the
  8,192 context that runs fully on the 8 GB card.
- **Today's prompt** (30 regions, all rules on, turn 1, seeds 1 to 30, both
  nations, the Ollama estimate of characters / 2.75): static text 5,724 to 5,771
  tokens, situation 933 to 1,112, tool definitions 2,129. Static plus situation is
  6,721 to 6,948; with the tools 8,851 to 9,077; with the loop's 1,024 reply and
  2,048 headroom 11,923 to 12,149 of 16,384. The static text is 85% of it:
  COMBAT 859, BUILDING AND INCOME 652, MAP 650, MEMORY 523, ORDERS FORMAT 508,
  MOVEMENT 449, SEA ZONES 432, FOG 424, UNIT TYPES 318.
- **It grows with the army.** In eight scripted 60-turn games (878 nation-turns)
  the situation went from about 980 tokens to as much as 4,112 at 107 units: YOUR
  UNITS costs 12 tokens a unit (1,312 there) and LAST TURN up to 1,299. The
  largest loop need was 15,735. None passed 16,384, but the closest is 649 short.
- **Fronts are narrow.** A nation has a median of 2 front regions (at most 9), in
  one connected piece in 718 of the 878 nation-turns, two in 118, three or more
  in 42. A median of 41% of its units stand in front regions.
- **Armies churn.** The 9 scripted pairs on seeds 42 and 7: 7 of 18 decided,
  average end turn 45.5, 30.1 captures, 91.4 units built and 36.7 destroyed a
  game, 0 rejected orders, largest army 110. That is one new unit per nation-turn.
- **A general's briefing, put together from today's text** (the sections a land
  commander needs, a short COMMAND and fog note, a two-key orders format, the
  whole map): static 3,339 tokens; situation 425 for 6 units on turn 1, 556 for
  12, 1,097 for 23 on turn 15. A 6-unit general's prompt is 3,829 tokens against
  the leader's 8,911 with tools: 43%. With a 1,024 reply it needs 4,853.
- **Time on the owner's GPU (from the design doc, not measured here).** A
  one-call turn on a 3,900-token prompt took about 23 seconds in phase 1. With
  the loop a leader takes 25 to 190 seconds of its 300, and a 15-turn game takes
  30 minutes. So a general's call should take 15 to 30 seconds.

## 1. The choices that shape how it feels to watch

Each has a recommended default; "approve" means all thirteen. Numbers are first
guesses for the playtest.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How the phase is built** | Two stages. **A:** generals, command points, scripted generals, briefings, runner, viewer. **B:** staff officers who advise. Each is built, reviewed and playtested; a report with numbers after A, the demo and the go-ahead after B. | Stage A only. Planners wait. |
| 2 | **Command is a game setting** | On for new games, with any other setting. `--no-command` gives exactly the naval-step game. Old runs read as off. | Off unless `--command`. Safer for turn time, but nobody would see it. |
| 3 | **What a general is** | A named commander of a **list of units**, with a free-text directive of up to 300 characters. The leader creates and changes generals in a new `command` section of its orders: `{"general": "Voss", "action": "assign", "unit_ids": ["u3","u7"], "directive": "Take r13, then hold it."}`; `"dismiss"` ends him; `"general": null` takes units back. Units stay his wherever they go. A general whose last unit dies is retired. At most 3 a nation. | A sector of regions: units inside are his. It reinforces itself, but a sector goes stale as the front moves, and with fronts 2 regions wide in one piece it would mostly be the whole front. |
| 4 | **When generals act** | **At the same time as the leader, on the directive they held when the turn began.** A change the leader makes this turn reaches the general next turn, like a message. On the turn of appointment the leader still orders those units itself. Nobody waits for anybody. | After the leader, in the time it leaves (the first direction). The directive is one turn fresher, but a leader that uses 190 of 300 seconds leaves its generals 110, behind the other nation's calls, and a leader that times out leaves them none. |
| 5 | **When both order a unit** | The leader wins for that turn, the unit stays with its general, and an `overruled` event says so. To discourage it, the leader's YOUR UNITS lists only the units it commands directly; a general's units appear as ids on his line. | The leader's order is rejected with a reason. Cleaner, but an emergency then costs a turn. |
| 6 | **A general's turn** | One model call, no tools and no documents. It answers `{"unit_orders": [...], "report": "..."}`: `move` and `hold` for its own units, and a report of up to 300 characters that the leader reads next turn and the general gets back as its own memory. Builds, recon, bombing, landings, fleets and messages stay with the leader. | The tool loop and a notebook per general. Two to three times the calls. |
| 7 | **What a general sees** | Never more than its nation: its briefing is cut from the nation's own view. It gets its units, the front they stand on, enemy units seen or remembered within 2 steps of them or in regions its directive names, and last turn's events there. The static part (rules of movement and combat, unit types, the whole map) is the same for every general of a nation on every turn, so it caches. | The nation's whole situation. No blind spots, but 2 to 3 times the tokens for a 6-unit command. |
| 8 | **Whose model, and the money** | A game setting per side: `--a-generals SPEC`, default the leader's own spec, `none` for no generals. A leader names and briefs generals; it never picks a model. Every general is built at game start, so a Claude model with no price, or missing credentials, stops the game before turn 1. One call a general a turn, at most 3 generals, a 4,000-token reply cap. | The leader picks from an allowed list, dearer models costing more command points. A real choice, but a new way to spend; later. |
| 9 | **Command points** | Upkeep in production points: 4 a turn for each general that pays, taken before builds. A general is called only if the points in hand at the start of the turn cover him; otherwise he is unpaid, is not called, and his units keep their orders. **Who pays is a setting:** `--command-cost claude` (default, the design doc's rule: Claude generals pay, local and scripted ones are free), `all`, or `none`. `all` makes mixed games comparable and is what the scripted playtest uses. | A separate pool from the capital and cities, not saved. It would not compete with units, so staff size would be no choice. |
| 10 | **Deadlines and missed turns** | Each general has the nation's deadline. A general that misses: its units keep their standing orders, there is no report, and the leader is told why. A leader that misses: its `command` changes are dropped like builds, directives stand, and its generals' orders still count. A game with Ollama generals defaults to 420 seconds a turn (300 today), until measured. | A separate, shorter general deadline. One more number to tune. |
| 11 | **Scripted generals** | A scripted leader hands each separate front to one scripted general (the same planner, limited to its units and its view), moves units in and out of the command each turn, and writes a canned directive whose first word (`Attack`, `Hold`) the general obeys. So the whole path runs free and deterministic, with 0 rejected orders. | Scripted leaders never delegate. Then only fake-server tests cover generals. |
| 12 | **Staff officers (stage B)** | A standing adviser, at most 1 a nation, appointed in `command` with a standing question. Each turn, beside the leader, it reads the nation's whole briefing and writes a paper of up to 800 characters, printed in the leader's next situation. It issues no orders and pays upkeep like a general. | An `ask_staff` tool inside the leader's loop (the first direction). The answer comes the same turn, but it spends a step and about 30 seconds of the leader's own deadline on one GPU, and local models have ignored every optional tool so far. |
| 13 | **The viewer** | A Staff panel per nation: each general's name, units, directive and report, with missed and unpaid turns marked. A coloured ring on the units of each general. Appointments, dismissals, retirements and overrules in the event log. Shown in the truth view and in the nation's own view only. | The panel only. |

### Where this differs from the coordinator's first direction

- **Choice 4.** Generals do not wait for the leader. The runner already asks
  everyone at once under one deadline, the GPU serves one call at a time, and
  leaders have used up to 190 of 300 seconds. Standing directives also mean a
  nation whose leader misses a turn still fights.
- **Choice 12.** The planner is a standing officer, not a tool, for the reasons
  in the row. Both are easy for a Claude leader; only one is likely to be used by
  `qwen3.5:9b`.
- **"Smaller briefings help the 16K context."** Partly. A general's prompt is 43%
  of the leader's, so its call is quicker. But on the leader's model it runs in
  the same 16,384 context. The real help is for the leader late in a war: every
  delegated unit takes about 8 tokens off its situation.
- **A model choice changes balance.** Under the design doc's rule a Claude side
  pays for staff and a local side does not. That is kept as the default and made
  a switch (choice 9). Mirror games are fair either way.

### The risks to watch

- **Local models may not delegate, or may delegate and then order every unit
  anyway.** The example in ORDERS FORMAT and choice 5 are meant to help.
- **Turn time.** Two generals a side add about four calls a turn on one GPU: a
  turn of 100 to 120 seconds may reach 160 to 240, and a 15-turn demo 40 to 60
  minutes.
- **Generals may fight worse than their leader.** They see less and cannot flank
  with units outside their command. The scripted playtest will show it.
- **Armies wither.** One new unit a nation-turn arrives outside every command.
- **The 16,384 limit.** Command adds text to a leader's prompt that is already
  within 649 tokens of the limit late in the largest games.
- **Money.** From the price table, not measured: a general's call is about
  $0.0006 on Haiku 5.5 and $0.023 on Opus 5.5 (3,800 tokens in, 400 out), and at
  most $0.0025 and $0.10 at the reply cap (4,500 in, 4,000 out). Three generals a
  side for 60 turns is 360 calls: about $0.20 on Haiku and $8 on Opus, at most
  $0.90 and $35. The cost cap stays; it can now be passed by one turn of leaders
  and generals.

**Cost of this phase.** None. No live model can run in these sessions.

## 2. Stage A contracts in outline (contracts section 17)

Every new key is left out of files when command is off.

- **Settings:** `command: bool = False` and `command_paid` (the nation ids whose
  generals pay upkeep), both written only when set. The command line gains
  `--no-command`, `--a-generals`, `--b-generals` and `--command-cost`. A nation in
  the manifest gains `"generals": <leader spec>` when it has any.
- **Catalog rules,** stripped by `Catalog.for_settings` when command is off:
  `command_max_generals` 3, `general_upkeep` 4, `directive_max_chars` 300,
  `report_max_chars` 300, `general_view_steps` 2.
- **State:** `Unit.general: str | None`, written only when set.
  `NationState.generals: {id: {"name", "directive", "appointed_turn",
  "directive_turn"}}`, ids `g1`, `g2`, ... from one counter, never reused.
- **`frontlines/command.py` (new, pure):** name and directive checks, a general's
  units, and `payable(state, catalog, settings, nation_id)`: the generals called
  and charged this turn. The runner and the engine both use it, so they agree.
- **Leader's orders:** the `command` section of choice 3, validated item by item
  (unknown or enemy unit, too many generals, a new general with no directive or
  no units, a bad name). One-shot: a missed deadline drops it. `tools.py` recovers
  it from a JSON string like the other sections.
- **General's orders:** `validate_general_orders(state, game_map, catalog,
  settings, nation_id, general_id, raw)` accepts `move` and `hold` for the
  general's own units and the report; everything else is rejected with a reason.
- **One place for the schema:** `orders.schema_for(static)` and
  `tools.specs_for(static)` read the flags the three modules read today, plus
  `static["role"]`. Providers call only these.
- **Turn resolution,** in step 1: upkeep for the payable generals, before builds;
  then the generals' unit orders in general id order; then the leader's, which
  replace them; then the leader's `command` items. At the end of the turn a
  general with no units is retired. `resolve_turn` gains one optional argument
  for the generals' orders. Events: `command_upkeep`, `general_unpaid`,
  `general_appointed`, `general_assigned`, `directive_set`, `general_dismissed`,
  `general_retired`, `overruled`; `order_set` gains `general` when one set it.
- **Fog:** all of these, and `record.generals`, are shown only to their own
  nation. The enemy learns nothing of a staff.
- **Briefing:** `Briefing.role` (`"leader"` by default) and
  `build_general_briefing(state, game_map, catalog, settings, nation_id,
  general_id, last_record, beliefs=None)`, built from the same `_nation_view` and
  then cut down. The leader's static text gains a COMMAND part and the `command`
  key; its situation gains YOUR GENERALS (name, unit ids, strength, directive,
  last report or why there is none) and lists only its direct units in full.
- **Leaders:** `LeaderResult`, `Leader.take_turn` and `make_leader` do not change.
  A general is a `Leader` given a general's briefing. `claude.py` and `local.py`
  make their single constrained call for it; `ScriptedLeader` runs the general's
  planner, on the stream `leader:<nation>:<general id>`.
- **Runner:** `run_game` gains `generals` (per nation, one leader object per
  general slot). `_LeaderCalls` asks every seat at once: each leader and each
  payable general with units. The record gains `generals: {nation: {id: {"name",
  "kind", "model", "units", "orders", "report", "rejections", "missed_deadline",
  "miss_reason", "latency_s", "usage", "cost_usd"}}}`. A general's spend, late
  spend included, goes into its nation's totals and the cost cap. Three turns in
  a row of `error:` from any seat stop the run, as for a leader.

**Budgets** (Ollama estimate, turn 1, 30 regions, all rules on), tested as the
naval budget is: a leader with no general pays at most 450 tokens for command
(static, situation and tool definitions); each general adds at most 250 to its
situation and takes 8 off per unit he commands; a general's own prompt is at most
4,000 with 6 units, and its static part at most 3,500.

## 3. Stage B in outline

Pinned as sections 17.16 to 17.31 of `docs/contracts.md` (2026-12-12), which
hold where this outline and they differ.

- **The adviser.** At most one a nation, with no name and no id. The leader
  appoints him, or changes his question, with a `command` item whose action is
  `advise` and whose `directive` is the question (up to 160 characters);
  `dismiss` with `"general": null` dismisses him. He commands nothing and
  gives no orders.
- **His turn.** He is a fourth kind of seat, asked beside the leader and the
  generals on the question he held when the turn began: one model call with
  no tools, constrained to `{"paper": "..."}`, reply cap 4,000 tokens. He
  reads the leader's own briefing without MEMORY and ORDERS FORMAT, plus his
  question and his last paper. Appointed in turn T, he is first asked in T+1
  and first read in T+2.
- **The paper,** up to 800 characters, is kept in the turn's record
  (`record.advisers`), never in the state, and never reaches the engine. The
  leader's next situation prints it in a YOUR ADVISER section: the paper line
  is at most 300 tokens whatever the paper holds, the section at most 410.
- **Upkeep:** `adviser_upkeep`, 4 points a turn, a rule of its own, taken
  after the generals'; an adviser the points cannot cover is not asked.
  `--command-cost` decides who pays from the adviser's own spec.
- **Who plays him:** `--a-adviser SPEC` and `--b-adviser SPEC`, by default
  the side's own leader spec, or `none`. `--a-adviser none --b-adviser none`
  is exactly the stage A game, checked against
  `tools/command/stagea_baseline.json`.
- **Scripted:** a scripted leader appoints an adviser on turn 1 with a fixed
  question and never reads the paper, so with free advisers a scripted game
  has stage A's outcomes turn for turn. A scripted adviser writes a
  fixed-form strength count.
- **Viewer:** an Adviser block in each Staff panel (question, paper, missed
  and unpaid marks, the spec) and five log lines.
- **What it costs a leader's prompt** (measured, 17.31): about 147 tokens
  with a seat and no adviser, up to 527 (570 paying) with a full question
  and paper. Stage A's leader already comes within 58 tokens of the 16,384
  context on the largest scripted wars, so a few late turns pass it (8 of
  9,170 nation-turns for the seat alone, 125 if every text were full length)
  and an Ollama leader then takes 32,768. The adviser's own call fits 16,384.
  A general's prompt does not change.

Not in this phase: one shared tool loop for Claude and Ollama, a third provider,
generals that build or land, and leader-chosen staff models.

## 4. Parts

One after another except where marked. Model and effort are from the table in
`docs/coordinator.md`. The coordinator writes section 17 first (fable, high) and
records the baseline of fixed point 1 before any code. For stage B the
contracts are 17.16 to 17.31, and 17.30 lists what each part builds and tests.

| Part | Owns | Model, effort |
|---|---|---|
| A1. Settings, rules, state, `command.py`, both validations, `schema_for`, upkeep, merge and events | `model.py`, `data/catalog.json`, `command.py`, `orders.py`, `engine/resolve.py`, `setup.py`, tests | opus, high |
| A2. Leader and general briefings, what each may see (in parallel with A3) | `briefing.py`, tests | opus, high |
| A3. Providers: schema and specs from the briefing, a general's single call, `command` recovery (in parallel with A2) | `leaders/claude.py`, `leaders/local.py`, `leaders/tools.py`, tests on the fake servers | fable, high |
| A4. Runner seats, record, totals, late spend, command line | `runner.py`, `cli.py`, tests | opus, high |
| A5. Scripted leaders that delegate, scripted generals (in parallel with A6) | `leaders/scripted.py`, tests | opus, high |
| A6. Viewer (in parallel with A5) | `viewer/` | sonnet, medium |
| A7. Fresh code review of stage A | read-only | opus, high |
| A8. Playtest tooling and analysis | `tools/command/`, scratch | opus, high |
| B1. Adviser settings, rules and state, `command.py` additions, the `advise` item, the paper's validation and schema, `schema_for`, upkeep and events | `model.py`, `data/catalog.json`, `command.py`, `orders.py`, `engine/resolve.py`, the catalog fixture, tests | opus, high |
| B2. The leader's YOUR ADVISER section and COMMAND bullet, the adviser's briefing, the budgets (in parallel with B3) | `briefing.py`, tests | opus, high |
| B3. Providers: the adviser's single call, `specs_for` (in parallel with B2) | `leaders/claude.py`, `leaders/local.py`, `leaders/tools.py`, tests on the fake servers | fable, high |
| B4. The adviser's seat, `record.advisers`, totals, late spend, `--a-adviser` and `--b-adviser`, the baseline tool's seat key | `runner.py`, `cli.py`, `tools/command/baseline.py`, tests | opus, high |
| B5. Scripted leaders that appoint an adviser, the scripted adviser (in parallel with B6) | `leaders/scripted.py`, tests | opus, high |
| B6. Viewer: the Adviser block and log lines (in parallel with B5) | `viewer/` | sonnet, medium |
| B7. Fresh code review of stage B | read-only | opus, high |
| B8. Playtest tooling and analysis: tokens in play with the adviser's seat, the paid arm, determinism | `tools/command/`, scratch | opus, high |

Between parts the coordinator reads the diff, runs the suite and plays a real
scripted game end to end. It also keeps `CLAUDE.md`'s layout current.

## 5. How each stage is checked without live models

- **Unit tests** for every rule of section 17, and the briefing budgets.
- **Fake servers.** `tests/test_local_leader.py`'s `FakeOllama` and
  `tests/test_claude_leader.py`'s mock transport already check request bodies,
  timeouts and bad replies. They get the general's request: the general's
  schema, no tools, the cached static text, usage and cost.
- **A whole game through the fake Ollama server:** leaders and generals as
  `OllamaLeader`s, one general answering well, one slowly (a miss), one with
  rubbish. It checks threads, deadlines, late spend and the record together.
- **Scripted games:** the same game twice and under two hash seeds is
  byte-identical; a resumed game equals one played straight through.
- **Fog fuzz:** on every turn of many scripted games, everything in a general's
  briefing dicts is also in its nation's.
- **Playtest:** the 9 pairs on seeds 42 and 7 and a wide set, command against
  `--no-command`, and `--command-cost all` against `none`: decided games, end
  turn, captures, share of units under generals, overrules, unpaid turns,
  retirements, and nation-turns whose loop need passes 16,384.

## 6. Fixed points

1. `--no-command` is byte-identical to the naval-step game: `baseline.py` against
   a file recorded at 6915321, after every part.
2. The budgets of section 2.
3. Scripted leaders and scripted generals: 0 rejected orders.
4. `LeaderResult`, `Leader.take_turn`, `make_leader`, `build_briefing` and
   `validate_orders` keep their signatures.
5. No model is ever chosen by a leader, and no Claude model runs unpriced.
6. Today's numbers to compare with: 7 of 18 decided, end turn 45.5, 30.1 captures,
   91.4 units built a game, largest army 110.

## 7. Open items for the owner's PC

**Played on 2026-12-15**, all but the Claude item: the findings are under "First
model games on every rule" in `Project Brainstormings.md`. In short: nobody
appointed a general, so the full load of model leaders with model generals is
still untested; advisers are asked and answer usefully; model generals work;
480 seconds is enough. The list as it stood:

None can be done in these sessions. Each is a short run once the PC is reachable.

- **The demo:** a 15-turn `qwen3.5:9b` mirror with command on. Does it appoint
  anyone, how long is a general's call, how many turns are missed, is 420 seconds
  right, and in what order does Ollama serve queued calls?
- **The adviser:** with a model leader, does it ask a useful question, does
  a `qwen3.5:9b` adviser write a paper worth reading, and does the leader act
  on it? How long is the adviser's call, and is the 480-second default right?
  A Claude adviser at high effort may hit the 4,000-token cap (`truncated`).
- **Two cheap splits first:** a scripted leader with `qwen3.5:9b` generals (are
  model generals any good?), and a `qwen3.5:9b` leader with scripted generals
  (does the model delegate?), which costs no extra time.
- **Claude:** whether the strict schema takes `command` (and `research`, still
  open), and whether a 3,300-token static text is long enough to cache on the
  staff model; check with the `claude-api` skill before A3. Needs credentials and
  the owner's word.
- **Carried over from the naval step:** `qwen3.5:9b` builds no ships, and a model
  that funds every field never funds `naval`. Not in this plan unless wanted.
