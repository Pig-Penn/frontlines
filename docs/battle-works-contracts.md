# Battle mode: field works

Section 13 of `docs/battle-contracts.md`. Purpose and sizes come from `docs/battle-fields-plan.md`; every number
is in the table `works` of `frontlines/data/battle.json`. The rules are in `frontlines/battle/works.py`, the generator in
`frontlines/battle/digging.py`. A catalog without that table, or a battle without works, plays as before there were any.

## 13.1 Files

- **`arena.json`** gets `works`, only if there are any:

  ```json
  {"id": "bunker1", "kind": "bunker", "name": "Cobb Mill bunker", "x": 420.0, "y": 610.5, "heading": 0.12,
   "size": [5.0, 6.0, 2.2], "parts": [[420.0, 610.5, 0.12]]}
  ```

  `kind`: `wall`, `trench`, `bunker`, `wire`, `hedgehogs`, `teeth`. A part is `[x, y, heading]`, a rectangle on the ground; `heading` is the way it
  **faces** (radians, as everywhere), and `size` is metres **that way** (deep), across it (long), and up; for a trench down. `x`, `y`, `heading`
  of the work are those of its middle. A wall made for a gun has `"pit": true`; its `x`, `y` is where the gun stands.
  Works are not in `places`. `Arena.place(name)` finds them after the places, so an order may name one.
- **State** (`state.works` of a round, only if there are works): `{"wall1": [20.0, 0.0, 7.5]}`, the strength left of each part. 0 is broken. A bunker
  below half its strength is cracked.
- **Events**: `{"type": "work", "t", "work", "part" (from 0), "state": "cracked" | "broken", "by" (unit or null), "how": "shell" | "tracks", "pos"}`.
  An `impact` may have `"what": "work"`, with `work` and `part`. A side is told of a `work` event if one of its units did it or sees that part at the end of the round (11.2); an enemy's `by` is None then.
- **`run.json`**: `settings.works` is `true` if the switch was on, and absent if not.
- **Switch**: `battle --no-works`; `runner.create_battle(..., works=True)`. On by default.

## 13.2 Where they lie

`dig(arena, catalog)` draws from `rng_for(seed, 0, "battle:works")` alone and changes only `Arena.works`.

- **The hill**: a trench of three pieces on one half, sandbags on the other, a bunker on its western and one on its eastern
  shoulder, both looking outward, and a row of obstacles to either side.
- **Each half**: a bunker and a trench, each with wire 27 m before it, sandbags and a row of obstacles, 265 to 430 m from the side's edge; near ridges, houses
  and woods if there is room. Both sides get the same list: what finds no room on one side is left out on the other.
- **Each start zone**: two gun pits at its front.
- Nothing lies in a wood, on a house, on a tree, on another work or on ground too steep for it. Afterwards every start line must still have its way to the
  hill, on tracks and on wheels, the two sides' within 20% of each other. After six tries without that the obstacles are left out.

## 13.3 What each does

| Work | Sight and bullets | Shells | Tracks | Wheels | Men |
|---|---|---|---|---|---|
| `wall` | Stops both unless one end is within `near` of it, who looks over it. `cover` for whoever is behind it, also for the crew of a gun | Bursting ones burst on it, solid ones go through | Flatten a part | Stopped | Climb it at `men` of their speed |
| `trench` | A man in it has his eyes 0.5 m above the ground; pinned he is below it, and seen only from `close` by: a trench has bends. `cover`; `along` if fired at within `along_from` degrees of its line; `above` from steeper than `steep` | Fly over it | Cross at `pace`, with `drag` | `drag`; the route goes round | Walk in and out |
| `bunker` | A wall, but for its slit (`arc` to either side) and its door (`door` to either side of straight behind). `cover` through the slit, `cracked` when it is, `back` through the door | Stops all | Stopped | Stopped | In and out by the door. Of rifles and machine guns only the front row can fire |
| `wire` | Nothing | Nothing | Flatten a part, with `drag` | `drag`; the route goes round | `men` of their speed; the route avoids it |
| `hedgehogs`, `teeth` | A little `cover` | Teeth stop them, hedgehogs do not | Stopped | Stopped | Pass |

- `cover` here is a share of the bullets that is stopped, put into `foot.cover`; the best of all covers counts, and in a trench or bunker nothing else but trees.
- **Nerves**: men in a work feel the share `calm` of the fright of bullets, and of shells that do not burst in there with them.
- **Bursts**: a shell that comes down in a trench or within `lip` of it bursts inside, and so does, at `slit_odds`, one that meets the slit of a bunker. Whoever is in there gets `within` of the
  splinters, nobody outside a bunker gets any; others in the trench or bunker get the share `splinters`. Behind sandbags their `cover` holds splinters off too.
- **Vehicles** drive into `bunker`, `teeth` and `hedgehogs` as into a house; the machine is stopped and may lose a track as there.
  A machine that crosses a trench may hurt men below it (`crush`, ten times a second), and does not throw them aside.

## 13.4 How they go to pieces

- **Bunker**: a high-explosive shell takes `he.pen - safe` from its `strength`, a rocket `charge`, a solid shot from `calibre` mm up `ap` of what it goes through at that speed. When it breaks, each man in it is hit
  at odds `falls`, the others are shaken (`shock`) and thrown out. The rubble is 1 m high, still stops vehicles, and nobody takes it up.
- **Wall**: high explosive on it or within `blast` times its splinters' reach takes its `he.pen`, less with distance. Tracks: all.
- **Hedgehogs**: one within `reach` of a burst with `he.pen` of `safe` or more is blown aside at `odds`.
- **Wire**: tracks only. **Trench** and **teeth**: last.

Randomness: `battle:works` of the round, made only in a battle with works.

## 13.5 Who makes use of them

A work is taken by one squad of a side at a time (`Squad.mind.post.work`), and not where an enemy was seen in it within the last minute.

- **A squad** that looks for cover near a place (`haven`, `hideaway`: at the end of a march, for `cover` orders, when it falls back) takes the nearest free trench, bunker or wall
  within `use.near` that protects it from its threat by three quarters or more; a bunker only if its slit looks that way. Squads with rockets take one only within `use.beside`, because
  they choose their ground by where tanks come, and so does a squad on `hold`, which is to stay where it is.
- **An order `to`** a point in a work, or its middle, means that work; to a bunker they march to its door and go in one after the other. They go there
  whoever of their side is near, and aside only if somebody has it; they take it when it keeps off half of the fire of their threat (a trench fired along, the blind side of a bunker).
  Who finds it taken or of no use looks again every `post.every_s` seconds and goes in once he can, without another order.
- In a work the squad keeps to its places: on the step along the front of the trench, behind the wall, or in the bunker the best weapons in front. It does not fall back from it as long as
  it protects from whoever fires, nor leave it because an enemy comes close, and closes up after losses and when a part of the
  sandbags is broken. When the threat has moved to where the work keeps off less than half of its fire, it leaves. It does not set out for a hunt under fire from which it would fall back at once.
- **A squad that attacks** men in a work pays for the cover they have when it chooses from where, so it goes round to an open end, or to the door.
- **Guns** that would start within `use.gun` of a free gun pit of their side start in it. A gunner who fires at men in a bunker aims at its slit from the front, else at its middle, and one who was sent for them does so for a minute after anybody saw them.
- **Drivers** slow down for a trench. The route finder knows the works as they were at the beginning, not gaps made later; tracks go round a trench or sandbags if that is not much longer.

## 13.6 Viewer

`replay.workAt(id, part, t)` gives `{t, state: "whole" | "cracked" | "broken", by}` from the events; a round's state has the last word on what is broken.
`Ground.floor(x, y)` is where a man's boots are: 1.02 m down on the step at the front of a trench, 1.47 m on its floor.
`viewer/battle/works.js` puts the models of `fortifications.js` in place: their long works run along x with the front on +y, so they are turned by `heading - π/2`; a bunker looks along +x as here.
A trench is one model for all its parts, a row of obstacles too; walls and wire are one for each part. What breaks goes down within 0.7 s, away from the side that did it. The land drawn is opened over trenches once.
Works are drawn as they are in every view, whoever has seen them.
