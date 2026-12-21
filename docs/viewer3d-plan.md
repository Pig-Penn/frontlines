# 3D viewer plan

Status: **on hold, not approved.** The owner took the item up from the backlog
on 2026-12-21 (`Project Brainstormings.md`, "Backlog") and the same day put it
behind the battle mode ([battle-plan.md](battle-plan.md)). No code is written.

A 3D view of the war beside the 2D map, behind a 2D/3D switch. It reads the
same run files. The engine, the leaders and the file formats do not change,
and the 2D map stays the default.

## 0. What was checked before writing this

- **three.js no longer ships as one file.** The design doc promises "a single
  ES module file". The current release (0.188.0) needs two, 2.2 MB together
  and not minified. The last release with one file is 0.170.0:
  `three.module.min.js`, 692 KB (0.171.0 is already split). MIT licence.
- **The camera helpers cost more files.** `OrbitControls` and `MapControls`
  are separate modules that import the bare name `three`, so they need an
  import map in the page.
- **WebGL 2 works** in the app's built-in browser on the owner's GTX 1070, so
  the view can be tested here.
- **The map view is already a class with a small surface.** `Game` in
  `viewer/viewer.js` uses `render(view)`, `setSelected`, `setHover`,
  `zoomBy`, `resetView`, `setViewBox`, `slideMove` and `lastView`. A 3D view
  with the same surface fits in the same place, and `beliefView` already
  gives either map what a nation knows.
- **One thing does not carry over: the turn reveal.** `runReveal` finds this
  turn's arrows and battles by their `data-seq` attribute in the page. A 3D
  canvas has no such elements, so the reveal has to ask the map instead
  (section 2.2).
- **Old and hand-written maps.** A map without polygons is drawn as circles
  and lines. It has no land to raise, so the switch is disabled there.

## 1. The choices that shape how it feels to watch

"Approve" means all eight defaults.

| # | Choice | Recommended default | Alternative |
|---|---|---|---|
| 1 | **three.js version** | 0.170.0, the last single-file release. It keeps the documented rule, and nothing here needs a newer one. | 0.188.0 in two files, three times the size, and a change to the documented rule. |
| 2 | **The look** | A board game on a table: regions as low slabs in their nation's colour, muted to match the 2D map's paper tones, with a soft sun and shadows. | A realistic landscape. Far more work, and the regions get harder to read. |
| 3 | **Height** | Set by terrain (plains low, forest and hills higher, mountains highest) and only for looks. Peaks are cones, lakes and sea flat water. | Every region flat at one height. Plainer, a little easier to read. |
| 4 | **Units** | One block per nation and unit type in a region, with the same symbol, count and strength bar as the 2D counter, always turned to face the viewer. | Small models of tanks and soldiers. Nicer close up, unreadable from above, and leader-designed units would have no model. |
| 5 | **A turn in playback** | Blocks glide along their moves in the same order as the 2D reveal, then battles flash, captured regions change colour and destroyed units sink. | Everything moves at once. Shorter, but cause and effect are lost. |
| 6 | **The camera** | Drag to pan, right-drag to turn and tilt, Ctrl+wheel to zoom (as on the 2D map, so the page still scrolls), double-click to reset. It never moves by itself. | A camera that flies to each battle. Dramatic, but it takes control from the person watching. Easy to add later. |
| 7 | **Truth and belief** | As in 2D: unseen regions are greyed under a thin haze, and units last seen earlier are faded with their turn. Side by side shows two 3D boards with linked cameras. | 3D for the truth only. |
| 8 | **What the first version leaves out** | It shows owners, front line, units, fleets, buildings, capitals and cities, moves, landings, battles, captures, bombing, fog, cut-off regions and sea control. Deposits, blockade marks, generals' rings and the wave mark stay 2D only; the panels and the log still tell them. | Everything the 2D map draws. More clutter on a tilted board. |

**The risk to watch.** The tilted board can hide a region behind a mountain
or crowd the labels. If a playtest shows it is hard to read, I will lower the
heights before adding anything.

**Cost.** None: no model plays in this step.

## 2. Contracts

These go into `docs/contracts.md` as section 22 before any code.

### 2.1 Files

```
viewer/vendor/three.module.min.js   three.js 0.170.0, unmodified
viewer/vendor/LICENSE-three.txt     its MIT licence
viewer/map3d.js                     Map3D: the scene, camera, picking, the map surface
viewer/board3d.js                   the static board: land, water, rivers, peaks, fog, front
viewer/pieces3d.js                  units, fleets, buildings, labels and this turn's action
```

`viewer.js` loads `map3d.js` with a dynamic `import()` the first time 3D is
chosen, so a 2D session never downloads three.js. Nothing comes from another
site. The camera is our own, about a hundred lines, which avoids the import
map and the extra vendored files.

### 2.2 The map surface

`MapView` and `Map3D` both provide it, and `Game` uses nothing else:

```js
el                       // the element to place in the frame (MapView: its svg)
render(view)             // draw a turn view or a belief view
lastView                 // the view last drawn
setSelected(id) / setHover(id)      // region or sea zone id, or null
zoomBy(factor) / resetView()
getCamera() / setCamera(c)          // linking two maps of the same kind; setCamera does not echo
actionSeqs()             // seq numbers of this turn's drawn action, ascending
beginReveal()            // hide this turn's action
revealSeq(seq, ms)       // show one item, animated over about ms
finishReveal()           // show everything at once and stop animating
dispose()                // release listeners, and for Map3D the WebGL context
```

The handlers are those of `MapView` today: `onHover`, `onSelect`, `onBattle`
and `onViewChange`. The log keeps its `data-seq` rows. After this change the
2D map must look and play exactly as before.

### 2.3 Rules

- 2D is the default. The choice is in the address (`3d=1`) beside `view` and
  `side`, and the key `3` toggles it.
- Without WebGL, on a map without polygons, or if the file fails to load, the
  viewer stays in 2D and says why in the view bar.
- `Map3D` draws only when something changes, so an idle page costs nothing.
- No `innerHTML`. Names are drawn as text on a canvas texture.
- Event types it does not know are ignored.
- With the system's reduced-motion setting on, blocks jump instead of glide.

## 3. Parts, files and delegation

Model and effort follow `docs/coordinator.md` (viewer: sonnet, medium).

| # | Part | Owns | Model / effort | Runs |
|---|---|---|---|---|
| 1 | Contracts; vendoring three.js and checking its hash against npm | docs, `viewer/vendor/` | coordinator | first |
| 2 | The map surface on the 2D map, the reveal through it, the switch | `viewer.js`, `mapview.js`, `index.html`, `viewer.css` | sonnet / medium | after 1 |
| 3 | Scene, camera, picking and the static board | `map3d.js`, `board3d.js` | sonnet / medium | after 1, beside 2 |
| 4 | Units, fleets, buildings, labels, action and the reveal | `pieces3d.js`, and `map3d.js` once 3 is done | sonnet / medium | after 2 and 3 |
| 5 | Review by a fresh subagent | read only | opus / high | after 4 |
| 6 | Integration, checks and the demo | docs | coordinator | last |

## 4. Checks and the demo

- `tests/test_viewer_syntax.py` covers the new modules (it reads
  `viewer/*.js`); one new test pins the vendored file's hash, and one checks
  that no viewer module uses `innerHTML`.
- 2D before and after part 2: the same SVG for every turn of four runs
  (`blocked-builds-demo`, `naval-b-demo`, `geography-demo`, `demo-scripted`),
  apart from the markup the reveal adds.
- 3D in the built-in browser on the same four runs: every turn, both belief
  views and side by side, with no console error; hover, selection and a click
  on a battle do what they do in 2D.
- Playback of `naval-b-demo` from start to end in 3D, watching frame time and
  that memory does not grow from turn to turn.
- Fog: in a belief view the 3D board draws only units that are in that view.
- **Demo:** `naval-b-demo` in 3D, with screenshots, what works and what does
  not.

## 5. Out of scope

Models of vehicles, a flying camera, sound, weather, night, video export, and
any change to the engine or the run files.
