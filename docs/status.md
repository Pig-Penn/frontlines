# Where Frontlines stands

Last updated 2026-12-22. Keep this to one page. A finished stage changes a few lines here;
its details stay in its own plan. Older history: [findings.md](findings.md).

## Now

- **Battle mode, infantry, stage 2 of 3** ([battle-infantry-plan.md](battle-infantry-plan.md), sections 11 and 12).
  Rocket squads, their teams of two, how crews treat them and the finished look are built. Being
  finished: rocket squads that wait for ever, and the `combined` commander's plan. Then a battle for the owner to watch,
  the rocket test, and the AT rifle squad with its small test.
- **A test of local models** as battle commanders, to choose which ones stay installed.

## Next

1. Stage 3 of infantry: AI commanders build and order squads.
2. After infantry, later: planes and larger battles. Not planned yet.

## What works

| Part | State |
|---|---|
| **War game** | All seven phases, geography and the navy are built (2026-12-15). Scripted, local and Claude leaders. |
| **War viewer (2D)** | Map, truth against belief, documents, staff. |
| **Battle engine** | Tanks, fixed guns and cars; rifle squads (stage 1 passed its test, 2026-12-22). |
| **Battle viewer (3D)** | Everything above, with the finished look of tanks, cars and men. |
| **AI battle commanders** | Local models and Claude build and order tanks, guns and cars. They do not know infantry yet. |
| **Claude without an API key** | `claude-code:` plays on the owner's Claude plan, in wars (with `--no-memory`) and battles. |

## Known flaws

**Battle mode**

- `ambusher` wins only 5% against `combined`: nothing guards its guns against squads.
- A squad caught in the open within 200 m of a turret machine gun is lost in about half a minute.
- Attacking a standing tank without cover near it costs far more rocket squads than tanks.
- Too many battles with rocket squads end by the time limit (6.8% on 2026-12-22; the aim is 5%). Being fixed.
- AI commanders nearly always plan "attack the hill" and seldom flank. Cars did not make them win more.
- Some weak bursts pass a fixed gun's shield. Mending it would change every old battle, so it was left.

**War game**

- Local models appoint no generals, design no units, and take a draw even when they are winning.
- A leader that does not clear a full city now saves its points instead of building.

## On hold, or waiting for the owner

- **3D view of the war map:** planned, on hold behind battle mode ([viewer3d-plan.md](viewer3d-plan.md)).
- **Claude through an API key:** never played, so its cost a turn, cache and strict schema are unchecked. It needs
  credentials and the owner's word to spend.
- **Larger batches of Claude commanders** on the owner's plan: ask first. No Opus for now.
