# Phase 7 plan: endings and invention

Status: **approved** on 2026-12-12: all fifteen defaults. The owner asked the
coordinator to work without stopping and to settle the questions itself ("Work
autonomously without stopping or asking me to make determinations"), so the
coordinator settled them with the recommended default in every row.

**Stage A (collapse and peace) is built** (2026-12-12, contracts section 18,
findings and decisions in `Project Brainstormings.md`): the wide set
reproduces section 0's numbers in every game, with 0 rejected orders, and the
review found no high or medium defect. Its fixed point is
`tools/endings/phase6_baseline.json` (`--no-collapse --no-peace`).

**Stage B (designs) is built** (2026-12-12, contracts section 19, findings
and decisions in `Project Brainstormings.md`): the plan's set gives the
pinning's estimate exactly, the wide set has 0 rejected orders and no fog
leak, and the review found no high defect. Its fixed point is
`tools/endings/stagea_baseline.json` (`--no-designs`). **Phase 7 is built.**
The local-model checks of section 7 were played on 2026-12-15, and since then
the fixed points to check are the `_c20.json` files (contracts 20.4).

Phase 7 is build-order item 7: "collapse, structured peace, and later
leader-designed units". The design doc's "How a war ends" names four endings:
capital capture, collapse ("a nation loses when its economy or army can no
longer function"), negotiated peace ("one leader submits a formal peace or
surrender proposal, and it takes effect when the other accepts it as an
order") and era end. Only the first and the last exist. "Units, buildings and
defenses" says that later "leaders design their own entries by spending points
on stats within caps set by their tech level". Section 2 becomes section 18
of `docs/contracts.md`, which holds where the two differ.

## 0. What was checked and measured

Measured on this machine (Linux, Python 3.13) at commit 74aaf60, the phase 6
code, with no Ollama server and no Anthropic credentials, so nothing comes
from a live model. The numbers come from scripted games of the default game
(30 regions, every rule on, command and free advisers, 60 turns from 1918):
the 9 ordered strategy pairs on seeds 42 and 7 (the plan's set, 18 games) and
on seeds 101 to 160 and 201 to 260 (the wide set, 1,080 games). One line a
game holds each nation's regions, cut-off regions, income, units, strength and
captures after every turn. The measuring scripts are in the scratch folder;
part A7 brings them into `tools/endings/`.

- **The trajectories are sound.** The wide set gives 323 decided games with a
  median end of 26, and the plan's set 11 of 18: the phase 6 stage B
  findings' free-adviser arm exactly. Its 1,080 games also match, game for
  game, a token-measuring run of the same arm (`tools/command/play.py
  --tokens`), whose largest leader loop need is 16,968 with 994 of 109,526
  nation-turns over 16,384: the figures of contracts 17.31. Every ownership
  change goes through the one `capture` event (`engine/movement.py`), so
  counting captures counts every change of hands. An ending rule changes
  nothing before the turn it ends the game, so its effect on scripted games
  can be worked out from these lines exactly, without replaying them.
- **How a war ends today.** `_check_victory` (`engine/resolve.py`, step 6):
  the holder of the other's capital wins, both capitals fallen is a draw,
  otherwise the era ends at `max_turns`. The viewer (`model.js`,
  `panels.js`) and `cli.py` print each of the three outcome types by name.
  The leader is told the rule in GOAL, a part a general's static text shares.
- **Lopsided draws are the commonest result.** 757 of 1,080 wide-set games
  are era-end draws. In 383 of them the smaller side holds 3 regions or
  fewer at the end, in 182 only 1; only 212 are near even (the smaller side
  holding 12 or more).
- **Beaten sides linger.** In 629 games (58%) a side falls to 3 regions or
  fewer before the last turn, and the game then goes on for a median of 27
  turns (30 or more in 296 games). That is 29% of all turns played. On 3
  regions or fewer a nation has a median income of 6 points, 8 units, and a
  tenth of the enemy's strength. When a capital does fall, the loser held a
  median of 3 regions the turn before (74% held 3 or fewer).
- **Nobody comes back from 3 regions.** A side that fell to 3 or fewer and
  climbed out again (79 times after one or two turns) never again held 8
  regions. Of the candidate collapse rules tried (a condition held K turns in
  a row; a region count, income and strength ratios, no land units, and
  mixes), these matter:

| Collapse rule, held 3 turns in a row | Fires | Decided games | Median end | Over by turn 10 | Turns played | Collapsing side's army at firing |
|---|---|---|---|---|---|---|
| None (today) | - | 323 | 26 | 37 captures | 54,763 | - |
| Holds 3 regions or fewer | 560 | 696 | 21 | 31 collapses | 40,199 (73%) | enemy 7.8 times stronger (median), never under 2 times |
| The same, 2 / 4 / 5 turns | 598 / 525 / 502 | 700 / 691 / 689 | 20 / 22 / 23 | 54 / 22 / 10 collapses | 72% / 74% / 75% | never under 2 times |
| Holds 2 regions or fewer | 447 | 652 | 25 | 4 collapses | 79% | never under 2 times |
| 3 regions or fewer joined to the capital | 632 | 715 | 19 | 94 collapses | 70% | under 2 times in 15 |
| Income and strength each at most a quarter of the enemy's | 658 | 747 | 19 | 27 collapses | 68% | 6 later held 8 regions again |
| No land units | 0 | 323 | 26 | - | - | a beaten side keeps a garrison |

  The region rule never names the wrong side: no collapsing side won later,
  or held 8 regions again. The 381 draws it leaves are closer (212 with the
  smaller side on 12 or more, 83 on 4 to 7).
- **Collapse frees the context.** The leader's loop need passes 16,384 on
  994 nation-turns today, all in the late, lopsided wars. With the region
  rule ending games, 34 are left (largest 16,860). With 250 more tokens on
  every turn, 71; with 600, 374; with 950, 1,171 (today's game with 250 more:
  2,768).
- **Quiet wars are draws from the start.** In 214 games no region changes
  hands in the first 10 turns while both sides hold 12 or more; 211 of them
  end as era-end draws (all 120 turtle mirrors among them).
- **Scripted endings, worked out from the lines** (the rules of choices 3, 6
  and 8 below, wide set): collapse alone gives 563 collapses, 136 capital
  captures and 381 era ends (699 decided). With scripted peace and surrender
  as well: 375 collapses, 194 surrenders, 123 captures, 248 peaces (the
  first on turn 11) and 140 era ends; 692 decided, median end 21, 30,281
  turns played (55% of today's). On the plan's set: 7 collapses, 4
  surrenders, 3 captures, 3 peaces, 1 era end (today 11 decided, 7 draws).
- **The catalog a design would build on.** Every unit type is a data record
  (`cost`, `build_turns`, `attack`, `defense`, `speed`, `max_strength`,
  `sight`, `terrain_attack`, `manpower`, `oil`, `steel`, `field`,
  `requires`). Tech gates types by `requires` (`tech.requirement_unmet`),
  and armor's level 2 raises every armor-field unit by 10%
  (`tech.unit_bonus`). Combat reads only attack, defense, strength and the
  terrain multipliers (contracts 5.2), and a region holds a number of units,
  so packing stats into one unit is worth something. With points as attack +
  defense + half the maximum strength + 4 for speed 2, a point costs 0.77 for
  infantry-field types, 1.3 to 1.5 for armor and 1.25 to 1.86 for artillery,
  so a design priced at its base's own rate cannot make any field cheaper.
  About 87 places read `catalog.units` (48 in `leaders/scripted.py`, 19 in
  `engine/resolve.py`); a design must reach all of them through one merged
  catalog.
- **Token sizes of drafted texts** (characters / 2.75, the Ollama estimate):
  stage A's GOAL sentence 31, PEACE part 126, orders-format line 25, tool
  parameter 68: 250 on turn 1. Situation lines, only when they apply: the
  collapse clock 23, a standing offer 28, the quiet count 15. Stage B's
  DESIGNS part with an example 245, orders-format line 43, tool parameters
  126; a design's line in the situation 30 to 35.

## 1. The choices that shape how it feels to watch

Each has a recommended default; "approve" means all fifteen. Numbers are
first guesses for the playtest, except where section 0 measured them.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How the phase is built** | Two stages. **A:** collapse and structured peace. **B:** leader-designed units. Each is built, reviewed and playtested; a report with numbers after A, the demo and the go-ahead after B. | Stage A only; designs become a phase of their own later. |
| 2 | **Endings are game settings** | `collapse` and `peace`, each on for new games with any other setting, each switched off alone (`--no-collapse`, `--no-peace`). Both off is exactly the phase 6 game. Old runs read as off. | Off unless asked. Safer to compare, but the lopsided draws stay. |
| 3 | **What collapse is** | A nation that ends **3 turns in a row holding at most a tenth of the regions** (rounded down, at least 1: 3 on a 30-region map) collapses, and the other wins (`collapse`). Judged at step 6 after the capitals and before era end, so a collapse on the last turn is a win, not a draw. Measured above: 560 of 1,080 games end this way, a median of 27 turns sooner; never against a side within 2 times the enemy's strength. | Income and strength each at most a quarter of the enemy's, 3 turns running: closer to the design doc's words, 747 decided, but both are hidden under fog, so nobody can see it coming, and 6 collapsed sides would have recovered. |
| 4 | **Who sees the clock** | Everyone. Ownership is public, so both leaders see both nations' clocks ("COLLAPSE: you hold 3 regions, 2nd turn of 3"), and the viewer shows it on the nation's panel. | Only the collapsing side is told. |
| 5 | **What a peace can be** | Two kinds. **Peace:** the war ends as it stands, a draw (`peace`). **Surrender:** the side that offered it loses, the other wins (`surrender`). The game ends either way; the viewer shows the strength comparison as at era end. No terms. | Terms: a peace may name regions that change hands at signing. They only change the final map, since the game ends; one more thing a small model can get wrong. |
| 6 | **How it is offered and accepted** | A new orders key, `"peace"`: `null`, `"offer_peace"`, `"offer_surrender"` or `"accept"`. An offer stands for one turn and is shown to the enemy next turn; `"accept"` then ends the war **at the start of that turn's resolution**, before any order is carried out. Offers of peace from both sides in the same turn agree at once, and an offer of the same kind as the one standing counts as acceptance. Peace may be offered from turn 10 (`peace_earliest_turn`), surrender at any time. A missed deadline offers and accepts nothing, so a standing offer lapses. Text goes in the existing message. | The war ends at the end of the accepting turn: fighting goes on that turn, and a capital captured in it wins over the peace. One more turn of war, and an order that can be overtaken. |
| 7 | **What a leader is told** | A collapse sentence in GOAL, a short PEACE part and one orders-format line in the static text (250 tokens on turn 1 with the tool parameter); in the situation, only when they apply, the clocks, a standing offer and how many turns no region has changed hands. Leaders only: a general's prompt does not change. The adviser reads it as part of the leader's briefing. | No quiet count (saves 15 tokens on quiet turns; scripted leaders then need memory to judge a stalemate). |
| 8 | **Scripted leaders** | Balanced and turtle offer peace when no region has changed hands for 10 turns and both sides hold 10 or more; any scripted leader accepts a peace under the same condition, and always accepts a surrender; balanced offers surrender as soon as its collapse clock runs; the aggressor never offers. So every ending occurs in free, deterministic games (section 0). | Scripted leaders only accept, never offer. Their games then show collapse and capture only, and peace runs only in fake-server tests. |
| 9 | **The viewer** | A banner per ending ("VALMARK COLLAPSED", "PEACE SIGNED", "ARDENIA SURRENDERED"), log lines for offers, acceptances, lapses and each collapse turn, a clock badge on the nation's panel, and an offer mark on the turn strip. | Banner and log lines only. |
| 10 | **What a design is** (stage B) | A variant of a **base**: a unit type the nation can build now. It keeps the base's field, terrain multipliers, men, oil, steel, sight and build time, and the leader sets attack, defense, speed (1 or 2) and maximum strength, with a name of up to 24 characters. It is built by its id like any type and gets its field's tech bonuses. Land units only. | A design from scratch with a chosen field. More freedom, but terrain, resources and build time all need prices. |
| 11 | **Points and caps** | Points = attack + defense + half the maximum strength + 4 for speed 2 (pinned in whole numbers in the contracts). A design may have **the base's points plus 1 for each level its field has above the base's requirement**, and no stat above 1.5 times the base's (speed 2 at most; strength at least half the base's; attack and defense at least 1). So tech raises the caps twice: through the bases a nation can pick and through the extra points. | Points up to the best catalog type of the field the nation can build. Generous, but an infantry design could then take mechanized infantry's points at infantry's price in men, oil and steel. |
| 12 | **Cost and limits** | A unit costs the base's cost times its points over the base's points, rounded up, so a point costs what it costs in the base. Designing costs 20 points, one design a turn, at most 3 designs in use; `retire_design` frees a slot (units already built stay). | No fee and no limit. Cheap to try, but a model could make one every turn and fill the briefing. |
| 13 | **Who sees a design** | The maker always. Under fog the enemy learns a design's stats when it first sees one of its units, and remembers them for the game (as the tech hint of 13.7). With fog off, all designs are public. | Public when made. Simpler, but it tells the enemy what is being built. |
| 14 | **Scripted designers** | Each strategy makes one design on turn 1 and builds it where its plan builds the base: the aggressor an assault tank (attack 12, defense 1), the turtle fortress infantry (attack 1, defense 7), balanced assault infantry (attack 4, defense 4). Deterministic, 0 rejected orders. | Scripted leaders never design. Then only fake-server tests cover designs. |
| 15 | **Designs are a game setting** | `designs`, on for new games with the economy and tech on; `--no-designs` is exactly the stage A game. | Off unless asked. |

### Where I was least sure of the default

- **Choice 8, scripted peace.** It changes the measured scripted game most:
  every turtle mirror becomes a peace on turn 11, and balanced losers
  surrender instead of collapsing. That is the point (each ending runs
  free), but stage A's numbers are then less comparable with phase 6's. The
  playtest keeps a collapse-only arm (`--no-peace`) for that.
- **Choice 6, when an acceptance takes effect.** At the start is cleaner and
  cannot be overtaken; at the end is one more turn of war. Either is easy to
  build; the scripted numbers above assume the start.
- **Choice 3's numbers** (a tenth of the regions, 3 turns) are solid for
  scripted wars and untested for models, which may hold out differently.
  Peace from turn 10 (choice 6) is a guess against a model that signs on turn 2.
- **Choices 11 to 13, designs,** have no measurement at all: nothing can be
  played until the engine reads designs. The linear price lets glass cannons
  (an assault tank with attack 12) exist at a tank's price; the playtest
  decides whether caps or price need to change.

### The risks to watch

- **A model surrenders by mistake, or signs peace at once.** Surrender ends
  the game for good, and a scripted enemy always accepts it. The wording,
  the one-turn lapse and the turn-10 floor on peace are the guards; the
  owner's demo will show it. Studies of LLM leaders (design doc, "Lessons")
  say they tend to escalate, so models may also never offer peace.
- **Collapse ends some wars early.** 31 games collapse by turn 10 (37 end by
  capital capture by then today). A model on 3 regions may be about to break
  out; nothing in the scripted data says so, but models play differently.
- **The context.** Stage A adds 250 tokens a turn to a leader that reaches
  16,968 in play. Collapse removes the long lopsided wars where that
  happens, so crossings fall from 994 to 71. Stage B adds up to 400 static
  and 200 situation tokens; with both stages the crossings stay well under
  today's.
- **Outcome-counting tools** (`tools/naval/metrics.py`,
  `tools/command/metrics.py`) must learn the three new types.
- **Designs reach every catalog read.** About 87 places read
  `catalog.units`; one missed place is a crash or a silent wrong stat. All
  must go through the merged catalog, and a fuzz must build every design
  shape in real games.
- **Designs can break balance.** Points per region slot are worth more than
  points per unit, so the strongest design may be the one that packs stats.
  Watch the decided share, wins by strategy and the share of builds that are
  designs.
- **Resume.** Clocks, the quiet count and standing offers must be state, not
  read from earlier turn files, so a resumed game equals one played straight
  through.

**Cost of this phase.** No extra model calls: endings and designs are order
sections.

## 2. Stage A contracts in outline (contracts section 18)

Every new key is left out of files when its setting is off.

- **Settings:** `collapse: bool = False` and `peace: bool = False`, written
  only when on. `--no-collapse` and `--no-peace` on the command line. Neither
  needs any other rule.
- **Catalog rules,** stripped by `Catalog.for_settings` when off:
  `collapse_region_share` 0.1, `collapse_turns` 3 (collapse);
  `peace_earliest_turn` 10 (peace).
- **`frontlines/endings.py` (new, pure):** `collapse_limit(game_map,
  catalog)` (the region count, at least 1), the clocks after a turn,
  `agreement(state, peace)` (what, if anything, the two nations agreed this
  turn, from their validated `peace` values), the values, kinds and outcome
  names; each reader words them itself (contracts 18.3). The engine,
  validation, briefing and scripted leaders all use it, so they agree.
- **State:** `GameState.collapse: {nation: turns}` (consecutive turn ends at
  or under the limit), `GameState.quiet_turns` (turns since a region last
  changed hands; with peace on), `GameState.peace_offers: {nation: "peace" |
  "surrender"}` (made this turn, read next turn).
- **Orders:** the `peace` key of choice 6, a string enum whose "nothing" is
  `"none"` (null is also taken; contracts 18.4), validated alone: an unknown
  value, `accept` with no standing enemy offer, peace before
  `peace_earliest_turn` and any value in a game with peace off are rejected
  with a reason. One-shot: a missed deadline drops it. `tools.py` recovers it
  from odd shapes like the other sections. Generals and advisers cannot send
  it.
- **Turn resolution:** a new step 0. If the nations agreed (an `accept` of
  the standing offer, both offering peace, an offer matching the standing
  one), the war ends before step 1: no order is applied and nothing moves,
  is built or is paid; the turn advances, a `peace_agreed` event is written
  and the outcome is `peace` or `surrender`. Otherwise step 0 records that a
  standing offer not taken lapses (`peace_lapsed`) and this turn's offers
  (`peace_offered`), steps 1 to 5 run as before, and step 6 runs: the
  clocks (`collapse_clock` while one runs), capitals as today, then
  `collapse`, then era end. Both nations collapsing in one
  turn is a draw (`mutual_collapse`; it cannot happen on a 30-region map).
- **Outcome:** types `collapse`, `peace` and `surrender`, and `by` (the
  nation that collapsed, made the accepted offer, or surrendered; null when
  both offered peace in one turn, both surrenders were accepted, or both
  collapsed). Its `strength` summary is as today.
- **Fog:** offers, clocks and the quiet count are public, like ownership.
- **Briefing:** the leader's GOAL gains the collapse sentence and its static
  text a PEACE part and the `peace` line in ORDERS FORMAT; its situation
  gains an ENDINGS block only when a clock runs, an offer stands, or no
  region has changed hands for 3 turns or more. **Budgets** (Ollama
  estimate, turn 1, 30 regions, every rule on): at most 250 tokens for the
  static text and tool definitions together, at most 100 for the ENDINGS
  block (the worst reachable is 92); for the adviser, whose static text
  carries GOAL and PEACE, at most 5,700 for the static text and 7,300 with
  the situation; a general's prompt unchanged.
- **Leaders and runner:** `LeaderResult`, `Leader.take_turn`, `make_leader`,
  `build_briefing` and `validate_orders` keep their signatures. The runner
  and `cli.py` print the new outcomes; the manifest's outcome carries them.
- **Scripted leaders:** choice 8, reading the clocks and the quiet count
  from the briefing.

## 3. Stage B in outline (designs)

- **Settings:** `designs: bool`, on only with the economy and tech; `--no-designs`.
- **Catalog rules:** `design_max_live` 3, `design_cost` 20,
  `design_stat_mult` 1.5, `design_points_per_level` 1,
  `design_name_max_chars` 24.
- **`frontlines/designs.py` (new, pure):** points, the point cap and stat
  caps, the price, the checks, and `with_designs(catalog, state)`: the
  catalog whose `units` also hold every design in the state (retired ones
  too, so their units keep their stats). Everything that reads unit types
  gets the catalog through it.
- **State:** `NationState.designs: {id: {"name", "base", "attack",
  "defense", "speed", "max_strength", "cost", "turn", "retired"}}`. Ids are
  the nation's id, `_d` and a number (`valmark_d1`), never reused, so one
  counter does not leak the enemy's designs.
- **Orders:** `"design": {"name", "base", "attack", "defense", "speed",
  "max_strength"} | null` and `"retire_design": id | null`. A design made in
  turn T can be built from turn T+1. A build names a design id as it names a
  type.
- **Resolution:** step 1 pays the fee and adds the design (`design_made`,
  `design_retired`). Every step reads the merged catalog.
- **Fog:** `beliefs` gains the enemy designs seen and their stats.
- **Briefing:** a DESIGNS part in the static text (rules and one example),
  YOUR DESIGNS and ENEMY DESIGNS SEEN in the situation, and a line in a
  general's situation for each design among his units. **Budgets:** static
  and tool definitions at most 400 tokens; the two situation sections at
  most 200 with three designs each.
- **Scripted designers:** choice 14. **Viewer:** a Designs list in each
  nation's panel, a mark on a designed unit's glyph, log lines.

Not in this phase: designed ships or buildings, peace terms, truces.

## 4. Parts

One after another except where marked. Model and effort are from the table
in `docs/coordinator.md`. The coordinator writes section 18 first and
records the baseline of fixed point 1 before any code.

| Part | Owns | Model, effort |
|---|---|---|
| A1. Settings, rules, state, `endings.py`, the `peace` validation and schema, step 0, the clocks, outcomes and events | `model.py`, `data/catalog.json`, `endings.py`, `orders.py`, `engine/resolve.py`, `setup.py`, the catalog fixture, tests | sonnet, medium (collapse, structured peace) |
| A2. The leader's GOAL sentence, PEACE part, orders format, ENDINGS block, `tools.py` recovery, the budgets (in parallel with A3) | `briefing.py`, `leaders/tools.py`, tests | opus, high (briefing and orders format) |
| A3. Runner and command line: flags, printed outcomes, manifest (in parallel with A2) | `runner.py`, `cli.py`, tests | sonnet, medium |
| A4. Scripted peace, acceptance and surrender (in parallel with A5) | `leaders/scripted.py`, tests | sonnet, medium |
| A5. Viewer: banners, log lines, clock badge, offer mark (in parallel with A4) | `viewer/` | sonnet, medium |
| A6. Fresh code review of stage A | read-only | opus, high |
| A7. Playtest tooling and analysis: the trajectory and ending scripts into `tools/endings/`, outcome counts in the phase 6 metrics, the arms of section 5 | `tools/endings/`, `tools/command/metrics.py`, `tools/naval/metrics.py`, scratch | opus, high (balance analysis) |
| B1. Designs: settings, rules, state, `designs.py`, validation, the merged catalog in every reader, events, fog | `model.py`, `data/catalog.json`, `designs.py`, `orders.py`, `engine/`, `fog.py`, `tech.py`, `supply.py`, `naval.py`, `setup.py`, tests | opus, high (leader-designed units and point caps) |
| B2. DESIGNS part, YOUR DESIGNS and ENEMY DESIGNS SEEN, a general's design lines, `tools.py` recovery, budgets (in parallel with B3) | `briefing.py`, `leaders/tools.py`, tests | opus, high |
| B3. `--no-designs`, runner, the scripted designers (in parallel with B2) | `runner.py`, `cli.py`, `leaders/scripted.py`, tests | opus, high |
| B4. Viewer: Designs list, glyph mark, log lines | `viewer/` | sonnet, medium |
| B5. Fresh code review of stage B | read-only | opus, high |
| B6. Playtest and analysis: designs against `--no-designs`, a design fuzz, tokens | `tools/endings/`, scratch | opus, high |

Providers (`claude.py`, `local.py`) need no change: they take the schema and
tool specs from `orders.schema_for` and `tools.specs_for`, which read the new
flags of `briefing.static`. Between parts the coordinator reads the diff,
runs the suite and plays a real scripted game end to end, and keeps
`CLAUDE.md`'s layout and commands current.

## 5. How each stage is checked without live models

- **Unit tests** for every rule of section 18 and the budgets; the order
  cases (accept with nothing standing, two offers of peace, a peace and a
  surrender crossing, an offer on the final turn, a missed deadline with an
  offer standing, collapse on the last turn).
- **Exact reproduction.** Endings change nothing before the turn they end a
  game, so the built engine must give section 0's numbers on the wide set:
  with `--no-peace`, 563 collapses, 136 captures, 381 era ends; with both on,
  375 / 194 / 123 / 248 / 140, if built as pinned. A difference is a bug or a
  rule pinned differently from the scripts, and is found game by game.
- **Fake servers.** The Claude mock and `FakeOllama` check that the schema
  and tool specs carry `peace` (and stage B's `design`) and that odd shapes
  are recovered. A whole game through the fake Ollama server where one side
  offers, the other accepts, and one where a surrender lapses on a missed
  deadline.
- **Scripted games:** the same game twice, under two `PYTHONHASHSEED`
  values, and resumed at hard points (an offer standing, a clock at 2, a
  design made the turn before) is byte-identical to one played straight.
- **Fog fuzz:** no briefing shows an enemy design's stats before one of its
  units is seen.
- **Design fuzz (stage B):** every legal design shape at each level, built
  and fought in real games; no accepted design the engine refuses; prices
  and caps as pinned.
- **Playtest:** the plan's set and the wide set, arms `--no-collapse
  --no-peace` (the control), `--no-peace` (collapse alone) and the default;
  then designs against `--no-designs`: decided games, each ending's count
  and turn, wins by strategy, turns played, the share of builds that are
  designs, rejected orders, and nation-turns whose loop need passes 16,384.

## 6. Fixed points

1. `--no-collapse --no-peace` is byte-identical to the phase 6 game. Before
   any code, the coordinator records it with today's default:
   `tools/command/baseline.py . tools/endings/phase6_baseline.json` at the
   commit stage A starts from (the flags do not exist yet, so record without
   them), then checks after every part with `... phase6_baseline.json
   --no-collapse --no-peace`. It must print `different: none`.
2. The older fixed points keep working with the new flags added:
   `naval_baseline.json` with `--no-command --no-collapse --no-peace`, and
   `stagea_baseline.json` with `--a-adviser none --b-adviser none
   --no-collapse --no-peace`. `tools/command/README.md` gets the new commands.
3. Stage B: `--no-designs` is byte-identical to the stage A game, recorded
   the same way at the end of stage A as `tools/endings/stagea_baseline.json`.
4. Phase 6 runs resumed on the new code finish as on the old.
5. Scripted leaders, generals and advisers: 0 rejected orders.
6. `LeaderResult`, `Leader.take_turn`, `make_leader`, `build_briefing`,
   `validate_orders` and `resolve_turn` keep their signatures.
7. Today's numbers to compare with: wide set 323 decided, median end 26, 757
   era-end draws, 54,763 turns played; plan's set 11 of 18 decided.

## 7. Open items for the owner's PC

**Played on 2026-12-15**, all but the Claude item: the findings are under "First
model games on every rule" in `Project Brainstormings.md`. In short: the model
accepts a peace offer even when it is winning, makes one only when reminded, never
surrendered, and makes no designs; the text fits. The list as it stood:

None can be done in these sessions. Each is a short run once the PC is
reachable.

- **The demo:** a 15-turn `qwen3.5:9b` mirror with every rule on. Does the
  model offer or accept peace, does it ever surrender, and by mistake? Does
  it notice its own collapse clock or the enemy's? A scripted opponent
  against `qwen3.5:9b` shows whether it accepts a scripted peace offer.
- **Stage B:** does the model design at all, are its designs legal, does it
  build them, and does the briefing still fit 16,384 late in a game?
- **Claude:** whether the strict schema takes `peace` (a plain string enum
  with `"none"`, contracts 18.14) and `design` (an object or null), with `research` and `command`
  still open from earlier phases. Needs credentials and the owner's word.
- **Carried over from phase 6:** no model general or adviser has played yet
  (phase 6 plan, section 7).
