# Larger battles

What the owner asked for on 2026-12-27: battles with several times today's eight units a side. Rules and formats:
[battle-large-contracts.md](battle-large-contracts.md).

## 1. What was measured first

Prototype battles between scripted commanders with 1 to 6 times the forces (2026-12-27; Ryzen 5 5500, GTX 1070, other work running beside it):

| Times | Units in all | Engine, a round of 30 s | A round's file | Drawing a picture, whole field, 1024 x 620 |
|---|---|---|---|---|
| 1 | 11 | 0.6 s | 0.2 MB | 10 ms |
| 2 | 26 | 1.1 s | 0.5 MB | not measured |
| 3 | 37 | 1.5 s | 0.7 MB | 16 ms |
| 4 | 50 | 2.1 s | 1.0 MB | 14 ms |
| 6 | 76 | 3.2 s | 1.5 MB | 24 ms |

The picture times of 1, 3 and 6 include waiting for the graphics card, that of 4 does not. In these prototypes a side could still send only 16
orders a round, so with 3 times and more some units stood still.

- **The engine is no obstacle.** Its time grows about as fast as the units. Most of it is driving and seeing, spread over many functions; the
  commanders take less than a tenth. Nothing was made faster, because nothing had to be.
- **The viewer sets the limit**: nearly all its time is handing hundreds of meshes to the graphics card. Up to four times is smooth.

## 2. The idea

A larger side is a few **companies**, each today's force with today's commander. So nothing new has to be learned to lead
32 units, every company does something one can follow, and an AI commander can later be given a company, or give orders to companies.

## 3. Stages

1. **Scripted commanders, behind `--companies`**: built on 2026-12-27, section 4.
2. **The owner's word** (2026-12-27): the field stays as wide as it is, with one hill. Go on to AI commanders.
3. **AI commanders**: next, section 5.
4. **Balance**: which mixes win, once the rules stand.

## 4. The first stage

Final code, 40 battles for each size with mixed commanders, field works on, no planes:

| Companies a side | Engine, a round | Mean length | Ended by hill / destroyed / stranded / time | Red : Blue : draw |
|---|---|---|---|---|
| 2 | 1.3 s | 305 s | 28 / 9 / 2 / 1 | 19 : 21 : 0 |
| 3 | 2.0 s | 323 s | 32 / 5 / 3 / 0 | 22 : 18 : 0 |
| 4 | 2.8 s | 342 s | 32 / 6 / 2 / 0 | 18 : 21 : 1 |

Eight battles ran at once, so one alone is faster. No order and no unit was refused in these, nor in 12 more with planes and three companies.

A fresh review found that a company which had turned in on the hill left it again when it met an enemy there, that planes could strike beside
units of another company, and that the reserve's tank destroyers often could not see the hill. All three are mended and tested; the table is from after that.

Known: companies 1 and 4 often want the same spot on the hill and end up side by side; most losses fall in the second and third minute, when all companies meet at about the same time; and a side can hold the hill
when `stranded` ends the battle as a draw, as in battles of the usual size.

## 5. AI commanders

Built on 2026-12-27; the rules are section 16.5 of the [contract](battle-large-contracts.md).

**One model leads the side and orders companies; scripted commanders carry that out.** One call a round, as in a usual battle. At the build the model
picks one of the five scripted commanders for each company, with a first task and a ground. Every round it may give companies another task: *attack* or *hold*
a named ground, or *wait*. It designs no vehicles, which is a loss, since designing is part of the fun: look at it again when larger battles are balanced.

**The first four battles against scripted sides** (`gemma4:e4b` twice, `gemma4:12b` twice): three lost, one won. A review then found why orders were not carried out:

- Men left without tanks were sent home by their commander, off the very hill they had been told to take. Now nobody who can fight is sent home, or far from the ground, against a task.
- *Hold* sent squads up to 540 m away to look for guns, and *attack* let the last men run after a truck across the field.
- The briefing counted burnt-out wrecks as new losses, listed enemies at places they were not near, and did not say that tanks form up for a minute and a half before they go.

**Eight battles after that**, three companies a side, new seeds, against mixed scripted sides (2026-12-27):

| Model | Won | An answer takes | Refused orders, missed answers |
|---|---|---|---|
| `gemma4:12b` | 3 of 4 | 11 s | none |
| `gemma4:e4b` | 4 of 4 | 3 s | none |

That shows that it works, not how good a model is: eight battles are few, the seeds and sides are not those of the first four, and nobody compared the tasks of a model with
what the same companies do by themselves. That comparison is worth making only if larger battles are to be tuned by it.

What the models still do: they repeat tasks that a company already has, which costs nothing, and `gemma4:e4b` changes its mind often, in the worst of its battles 11 times in 11 rounds.
