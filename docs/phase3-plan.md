# Phase 3 plan: memory

Status: **done on 2026-12-05** (built and given the owner's go-ahead the same day). Approved
by the owner on 2026-12-05, with all eight defaults. The contracts are
section 8 of `docs/contracts.md` (the source of truth where this plan
differs); the rules are under "Phase 3 rules" in `Project Brainstormings.md`.

**Changed since approval.** None of the eight defaults moved, but the
reason given for choice 3 did not hold: the local loop runs in a 16,384-token
context on every turn, not 8,192. These details changed:

1. A reply with no tool call gets the reminder every time, not once.
2. The Ollama loop's context is 16,384 tokens every turn for fogged games
   (estimate, plus the reply allowance, plus 2,048 of headroom). Part of
   `qwen3.5:9b` then runs on the CPU: slower, not broken.
3. Ollama: a reply cut off by its length limit with no tool call gets a
   placeholder and a note and the loop goes on; only a cut on the last step
   is `truncated`. A loop step's reply allowance is 1,024 tokens (thinking
   off), not the single call's 1,536.
4. `submit_orders` accepts an orders section sent as a JSON string, and
   recovers orders a model swallowed into one string (contract 8.5).
5. The MEMORY section also says reply text is not read (plans go in
   documents, actions in tool calls) and that a nation with no documents
   should start a short war plan.
6. A leader that runs out of time itself keeps no document changes, as
   choice 5 says. The first build kept them; the phase review caught it.
7. `LeaderResult` gained `steps`; both loops catch any unexpected error and
   still return the documents; `make_leader` passes `max_steps` through.
8. With memory on, ORDERS FORMAT says the object is passed to
   `submit_orders`, and YOUR DOCUMENTS sits right after the turn header.

**Demo results.** `runs/phase3-demo`: 15 turns, a draw, no missed turns,
about 90 seconds a turn, 15 rejected orders. Findings are in
`Project Brainstormings.md` under "Phase 3 findings".

Phase 3 gives each nation a set of documents that it keeps across turns, and
a tool loop to read and write them during its turn. The engine, the rules of
war and the fog are unchanged. What changes is how an AI leader plays a turn:
instead of one call that returns orders, it makes a few calls (read a
document, rewrite the plan, look back at an earlier turn) and ends the turn by
calling `submit_orders`.

## 0. What was checked before writing this

- **Local models can run the loop.** `qwen3.5:9b` (thinking off) was run
  through Ollama's tool calling on real fogged briefings from
  `runs/phase2-qwen-fog`, with the real orders schema as the arguments of
  `submit_orders`. In 5 runs it read its documents, rewrote its war plan
  without being asked, wrote a strategy document on turn 1, and submitted
  orders with **0 rejections** every time (phase 2's single call averaged
  21 to 40 rejections a game). A turn took 12 to 41 seconds, because Ollama
  reuses the prompt between steps. The prompt was 5,100 to 6,700 tokens per
  step, inside the 8,192-token context.
- **`format` and `tools` cannot be combined on Ollama.** With both, the model
  ignored the tools and repeated plain JSON orders for 6 steps. So the loop
  sends no `format`, the arguments of a tool call are not held to the schema,
  and every tool argument is checked in code (the model once called
  `write_document` without a name).
- **Claude:** forced `tool_choice` is a 400 on Opus 5.5 and Sonnet 5.5, so the
  loop uses `auto` and asks for `submit_orders` in the prompt. `strict: true`
  on the tools guarantees schema-valid arguments. The docs do not promise
  that `output_config.format` works alongside tools, so in the loop the orders
  arrive as the arguments of `submit_orders`, never as a JSON reply.
- **Still no Claude credentials on this machine** (no `ant`, no
  `ANTHROPIC_API_KEY`). The Claude loop is built and tested against a fake
  client, as in phase 1.

## 1. The choices that shape how it feels to watch

Each choice has my recommended default. "Approve" means all eight defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **How AI leaders reach their documents** | A tool loop for every AI leader, Claude and Ollama alike: up to 6 model calls a turn (5 on Ollama), ended by `submit_orders`. The probes above show local models handle it. | One call per turn as now: all documents shown in the briefing, and the orders JSON gains a `documents` field for writes. Cheaper, but no tool loop to build phase 6's generals on. |
| 2 | **What the briefing shows** | An index of the nation's documents (name, size, turn last written, first line), every turn. The full text comes from `read_document`. The briefing stays about the same size however much the leader writes. | The full text of every document in every briefing. Simpler for the model, but it pushes local models past 8,192 tokens. |
| 3 | **How much a nation can keep** | 8 documents of up to 2,000 characters each (about 5,500 tokens in all). Kept small so a local turn that reads two documents still fits 8,192 tokens. Both limits are catalog data. | Larger limits (12 × 4,000), meant for Claude games. |
| 4 | **The tools** | `read_document`, `write_document` (create or replace), `append_document` (for logs), `delete_document`, `past_turn` (the nation's own view of an earlier turn's events and messages, as its briefing showed them then) and `submit_orders`. No `query_region`: the briefing already shows everything the nation can see, so the tool would only repeat it. It is worth adding when a later phase slims the briefing down. | Add `query_region` now. |
| 5 | **Writes on a turn without orders** | Kept, if the leader returned before the deadline. A leader that rewrote its plan and then ran out of steps keeps the new plan. A leader cut off at the deadline keeps nothing from that turn, because a late result never counts. | All or nothing: writes count only on a turn that delivered orders. |
| 6 | **The engine's last-seen memory** | Kept as it is: enemy units last seen up to 6 turns ago stay in the briefing. The phase 2 rule said it lasts "until leaders get their own memory", but scripted leaders depend on it and it costs nothing. Leaders' documents come on top. | Remove it, so AI leaders must track the enemy in their documents. That would be a documented decision changed. |
| 7 | **Scripted leaders** | Under fog they keep a short "recon log" document: where they flew recon and what they found. They stop re-flying a target found empty in the last 4 turns, which fixes a phase 2 finding, and free scripted demos show documents in the viewer. With fog off they write nothing, so phase 1 games stay byte-identical. | Scripted leaders keep no documents. |
| 8 | **The viewer** | A Documents panel per nation: its documents at the current turn, with new, changed and deleted ones marked, each one opening to its full text with the previous version beside it. Under it, that turn's tool calls in order ("read war plan", "wrote war plan", "looked at turn 7", "submitted orders"). In the truth view both nations' panels are shown; in a nation's view, only its own. | The document list only, without changes marked or the tool log. |

One decision I made myself (tell me if you disagree): **memory is a game
setting, on by default for new games, like fog.** `run` plays with memory
unless given `--no-memory`. With memory off, AI leaders make one call a turn
exactly as in phase 2, and every existing run replays unchanged.

**Cost.** A tool loop is several calls a turn. With the system prompt and the
growing conversation cached, I expect a Claude turn to cost about 2 to 3 times
a phase 2 single call. On Haiku 5.5 a 60-turn game for both nations should
stay well under $1. On Opus 5.5 it is about 40 times that. No Claude game
runs in this phase without credentials and your go-ahead.

## 2. Contracts

### 2.1 Documents

- A nation's workspace maps document names to
  `{"text": str, "written_turn": int}`. `written_turn` is the turn on which it
  was last written.
- **Names:** 1 to 40 characters after trimming, made of letters, digits,
  spaces and `-_.'()`. Names are compared exactly. A name is never used as a
  file path. Documents are stored only inside turn files.
- **Limits** are catalog rules: `doc_max_count` (8) and `doc_max_chars`
  (2,000). When a catalog lacks them (old runs), code uses these values.
- A write that breaks a limit, or uses a bad name, fails as a tool error the
  model can read and correct. Nothing is truncated without telling it.
- Documents belong to their nation. The enemy never sees them, and no tool
  reaches them.
- `frontlines/workspace.py` (standard library only) owns names, limits and
  edits: `check_name`, `apply_write`, `apply_append`, `apply_delete`, and
  `checked(workspace, catalog)`, which re-checks a whole workspace returned by
  a leader.

### 2.2 `workspaces` in the turn file

```json
"workspaces": {
  "ardenia": {
    "war plan": {"text": "Take r29 from the north-west...", "written_turn": 11},
    "enemy notes": {"text": "T9: Valmark threatened our capital.", "written_turn": 9}
  },
  "valmark": {}
}
```

- Turn file N holds each nation's documents as they stand after turn N: what
  its briefing for turn N+1 shows. Turn 0 holds two empty workspaces.
- **With memory on** the key is always present, with every nation. **With
  memory off** the key is absent, so turn files are byte-identical to
  phase 2's. A reader treats a missing key as empty.
- Workspaces go through the same JSON round trip as the state, so a resumed
  run carries the same documents as one played straight through.
- `storage.make_turn_file(state, record, beliefs=None, workspaces=None)` and
  `RunDir.write_turn(..., workspaces=None)`. `None` writes no key.

### 2.3 The briefing with memory

- `build_briefing(..., beliefs=None, workspaces=None, history=None)`.
  `workspaces` is the turn file's whole `workspaces` dict. The briefing keeps
  only the nation's own workspace, as `Briefing.documents`.
- `situation` gains `documents`: one entry per document with `name`, `chars`,
  `written_turn` and `first_line` (up to 80 characters), sorted by name. The
  text gains a YOUR DOCUMENTS section, saying "(none yet)" when there are no
  documents.
- `static` gains `memory` (bool) and the two limits. With memory on, the
  static text gains a MEMORY section: what documents are for, the limits, and
  that a turn ends with `submit_orders`. It stays byte-identical every turn.
  The tool definitions themselves are sent by the leader, in the same order
  every call, so the provider can cache them.
- `history` is a function the runner supplies:
  `history(turn) -> str | None`. It returns the nation's own view of that
  turn's events and messages: the "last turn" and messages sections of the
  briefing it got for the following turn, rebuilt with `build_briefing` from
  the stored turn files. So filtering by fog stays in `build_briefing`, and
  `past_turn` can never show more than the nation saw at the time. It returns
  `None` for a turn not yet played or before turn 1.
- With memory off, the briefing is exactly phase 2's.

### 2.4 Tools (`frontlines/leaders/tools.py`)

Provider-neutral, standard library only. The Claude and Ollama leaders only
translate it to their wire formats.

- `TOOL_SPECS`: a fixed, ordered list of
  `{"name", "description", "input_schema"}`. Every schema has
  `additionalProperties: false` and lists every property in `required`, so it
  works with Claude's `strict: true`. `submit_orders` takes
  `orders_schema(fog)` as its input schema, so `tool_specs(fog)` returns the
  list.
- `ToolSession(briefing, catalog_limits)` holds a working copy of the
  documents, so a document written earlier in the turn reads back changed.
  `session.call(name, args) -> ToolOutcome(text, is_error, orders)` checks
  every argument (the model's arguments may not match the schema), applies
  the call, and returns the text to send back. `orders` is set only by
  `submit_orders`, whose arguments are passed on raw. The runner validates
  them with `validate_orders`, as now.
- `session.documents()` returns the working copy, or `None` if nothing
  changed. `session.log()` returns the tool-call log (2.6).
- Tool results that quote a document or a past turn label the text as the
  nation's own notes or the record of turn N. A past turn's message from the
  enemy keeps the phase 2 labelling as the enemy's own words.

### 2.5 The loop

- **Steps:** at most `max_steps` model calls a turn (a leader option: 6 for
  Claude, 5 for Ollama). Every call gets the time left before the deadline.
  Usage and cost are summed over every call, including one that fails.
- **Each turn's conversation starts fresh:** the system prompt, then the
  situation. Documents are the only memory carried from turn to turn.
- Several tool calls in one reply run in order. Calls after `submit_orders`
  are ignored, and `submit_orders` ends the turn without another model call.
- A reply with no tool call gets one reminder ("call submit_orders to end your
  turn"). When one step is left, the tool results carry a note: "This is your
  last step: call submit_orders now."
- **Ending without orders:** after the last step, or after a refusal or a cut
  off reply, the turn is a miss (`no_orders`, `refusal`, `truncated` or
  `error: ...`). Its document changes still count (choice 5).
- With memory off, both AI leaders make phase 2's single call.

### 2.6 What a leader returns, and what the record keeps

- `LeaderResult` gains `documents: dict | None = None` (the new workspace, or
  `None` for unchanged) and `tool_log: list[dict] | None = None`. Defaults
  keep every existing leader working.
- The runner applies `documents` when the answer arrived before the deadline,
  missed or not, after re-checking them with `workspace.checked`. A timeout,
  an exception or a late result leaves the workspace unchanged.
- With memory on, `record.leaders[x]` gains `steps` (model calls made) and
  `tool_calls`: a list of `{"tool": ..., plus "name" or "turn" where the tool
  has one, and "error": true when it failed}`. It never repeats document text,
  which is in `workspaces`.

### 2.7 Claude leader with memory

- Tools sent with `strict: true`, in `TOOL_SPECS` order. `tool_choice` is
  `auto`, never forced. No `output_config.format` in the loop. Effort and
  adaptive thinking are kept.
- System prompt: the static text plus the leader's constant tool guidance,
  marked for caching. Top-level automatic caching covers the growing
  conversation within the turn.
- Every reply's `content` is appended to the conversation unchanged (thinking
  blocks included). Tool results go back in a single user message.
- Price checks, missing credentials, retries off and the timeout fitted to
  the time left work as in phase 1.

### 2.8 Ollama leader with memory

- `/api/chat` with `tools`, no `format`, `think` as configured. Tool results
  go back as `role: "tool"` messages with `tool_name`.
- The context size is chosen once per turn, before the first step: the
  prompt estimate, plus the reply allowance, plus 2,048 tokens of headroom for
  the loop. It never changes mid-turn, so the model is not reloaded. The phase
  2 rules for growing it still apply.
- `num_predict` is the reply allowance for each step.

### 2.9 Scripted leaders

They stay deterministic and read only the briefing. Under fog, each keeps a
"recon log" document: one line per mission, giving the turn, the target and
the number of enemy units found. They read it to skip a target found empty in
the last 4 turns. They make no other use of documents.

### 2.10 Settings and command line

- `Settings` gains `memory: bool = False`. The dataclass default is off, so
  the pinned seeds and existing tests stay as they are. A manifest without the
  key reads as memory off.
- `run` turns it on unless `--no-memory` is given. `resume` keeps the run's
  setting.
- Manifest leader objects may carry `max_steps`.

## 3. Parts, files and delegation

Each part brings its own tests. Model and effort follow the table in
`docs/coordinator.md`.

| # | Part | Owns these files | Model / effort (table row) | Runs |
|---|---|---|---|---|
| 1 | Contracts and rules written into the docs | `docs/contracts.md`, `Project Brainstormings.md` | me (coordinator) | first |
| 2 | Memory core: setting, catalog limits, `workspace.py`, `leaders/tools.py`, documents and history in the briefing, `LeaderResult` fields, the runner carrying, applying and storing workspaces and the tool log, storage, `--no-memory` | `model.py`, `data/catalog.json`, new `workspace.py`, new `leaders/tools.py`, `leaders/base.py`, `briefing.py`, `runner.py`, `storage.py`, `cli.py`, fixture catalog, their tests | **opus / high** (tool loop and document workspace) | after 1 |
| 3 | Claude tool loop | `leaders/claude.py`, `tests/test_claude_leader.py` | **opus / high** (tool loop) | after 2, alongside 4 to 6 |
| 4 | Ollama tool loop | `leaders/local.py`, `tests/test_local_leader.py` | **opus / high** (tool loop) | after 2, alongside 3, 5, 6 |
| 5 | Viewer: Documents panel, changes, tool log | `viewer/*` | **sonnet / medium** (viewer) | after 2, alongside 3, 4, 6 |
| 6 | Scripted recon log | `leaders/scripted.py`, `tests/test_scripted.py` | **opus / high**: no row fits exactly, so the tool-loop and workspace row, as phase 2 did for this planner | after 2, alongside 3 to 5 |
| 7 | Code review of the whole phase diff | read only | **opus / high** (code review, fresh subagent) | after 3 to 6 |
| 8 | Integration, playtests, findings and the demo | docs, `runs/` | me | last |

Part 2 is the largest. It stays one part because the setting, the briefing,
the tools and the runner meet in one data path, and splitting it would have
two subagents editing the same interfaces at once. Parts 3 to 6 touch
separate files and run in parallel.

I commit after each part once I have read its diff, the full test suite
passes, and a real game runs end to end.

## 4. Checks and the end-of-phase demo

- **Regression:** with memory off, every existing test passes unchanged
  (except the regenerated fixture catalog), and phase 1 and phase 2 games
  replay byte-identical.
- **Determinism:** a scripted game with fog and memory, resumed halfway,
  matches one played straight through, workspaces included.
- **Claude:** the loop is tested against a fake client: several steps,
  parallel tool calls, a reply with no tool call, running out of steps, a
  refusal, a timeout mid-loop, and cost summed over the steps. No live call
  without credentials.
- **Local-model budget:** over a 15-turn game, record each step's prompt
  tokens. Check that turns stay in 8,192 tokens. Record when, if ever, a turn
  steps up to 16,384.
- **Scripted games under fog:** re-run the phase 2 matchups and confirm the
  recon log stops repeated empty missions.
- **Demo:** a 15-turn `ollama:qwen3.5:9b` (thinking off) mirror game with fog
  and memory, shown in the viewer with both nations' documents changing turn
  by turn. I report how the documents were used (plans kept and followed, or
  written and ignored), rejected orders against phase 2, and time per turn.
  Then I say plainly what works and what does not, and wait for your
  go-ahead.

## 5. Out of scope

Generals, planners and `brief a general` (phase 6), `query_region` and a
slimmer briefing, documents shared with or stolen by the enemy, memory carried
from one run to the next, and conversation compaction (each turn starts
fresh, so it is not needed).
