# Mortar and machine gun teams

Asked for by the owner on 2026-12-28: "start on the mortar and machine gun teams", and all four weapons rather than one of each kind. Rules and formats:
[battle-teams-contracts.md](battle-teams-contracts.md). How the teams look: `viewer/battle/teams.js`, finished on 2026-12-28; pictures in
`C:\Users\pigpe\frontlines-notes\team-drawings\round-2\`.

## 1. What for

Squads sit in trenches and bunkers, and rifles still run straight at them. Nothing in the game shoots over a hill. And open ground is dangerous only
where a tank looks at it. A mortar answers the first two, a machine gun team the third, for a small part of a tank's price.

**The danger** is four new names that nobody has a reason to buy. The one at risk is the air-cooled gun: a rifle squad (55 points, eight men) already has a light machine gun. If section 3 shows
that a weapon has no job, change its numbers once; if that does not help, tell the owner and leave it a drawing.

## 2. Stages

1. **Rules, engine, viewer**, behind `--teams`, which is off. Ends with a battle the owner can watch, before any tuning.
2. **Scripted commanders.** Who brings what is tried, not decided here. To begin with: `steady` a `heavy_mg` on the shoulder of the hill, `ambusher` a `heavy_mortar`
   behind its guns, `combined` a `mortar`, `raider` or `hunter` a `light_mg`. Test all five together early.
3. **AI commanders.** What the briefing says of the four, and whether a longer list makes small models buy worse. If it does, they may be offered fewer. Then `--teams` becomes the default, or not.

Each stage is one session.

## 3. Checks of stage 1, fixed before the first battle

Small set scenes, no commanders, 40 seeds each, on ground as the generator makes it, orders given once. They ask whether each weapon does its job, and the numbers may be changed twice.
With 40 seeds a share is good to about 15 points.

| Scene | Expected |
|---|---|
| `heavy_mortar`, 400 m from a rifle squad in a trench that a friend sees | the squad is beaten or has left the trench within 120 s in at least half |
| the same against a rifle squad in a bunker | the bunker is cracked or broken within the bombs it carries in at least half |
| `mortar` against a squad behind a crest, 250 m, seen by a friend | the squad is pinned within 60 s in at least two thirds |
| either mortar at a squad that walks past | fewer than one man in eight lost: it is no weapon against movement |
| `heavy_mg` against a rifle squad that crosses 200 m of open ground towards it | the squad is pinned or beaten before it has crossed in at least three quarters |
| `light_mg` in the place of `heavy_mg` | clearly less than the heavy one while hot, clearly more than one rifle squad in its place |
| each of the four against a tank that finds it | the tank wins |
| each of the four, points lost by the enemy for points spent, in 40 battles beside `combined`'s force against `steady`'s | between half and twice that of a rifle squad |

`tools/battle/fixed.py` stays unchanged throughout: all of this is behind the switch.

## 4. What was measured

Nothing yet.
