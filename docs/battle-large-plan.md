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
2. **The owner watches some** and says what is missing. Likely questions: is the field too narrow, and should more than one hill count?
3. **AI commanders.** To try first: one model orders companies ("company 2: take the north ground"), and a scripted commander of its choice carries
   that out. The other way, a call for each company, costs up to four times the calls.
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
