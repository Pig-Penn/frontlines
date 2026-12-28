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
3. **AI commanders**: built on 2026-12-27, section 5.
4. **Balance**: measured on 2026-12-28, section 6. Nothing had to change.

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

## 6. Balance

Scripted commanders only, played by `tools/battle/large.py`. Fixed on 2026-12-27, before the first of these battles:

| Question | Battles | A problem if | Then |
|---|---|---|---|
| Is a side of the field better? | all of the usual arm | Red wins less than 45% or more than 55%, by more than the margin | find what is not the same for both, and mend it |
| Is one commander too good, or too bad, with whole sides of his own? | `pure`, 3 companies, seeds 61001 to 61012: 240 battles, 96 for each | he wins more than 65% or less than 35% against all others, by more than the margin | see what his companies do beside the hill, and mend that, not his vehicles, which the usual battle shares |
| Do battles end well? | `mixed`, 2, 3 and 4 companies, seeds 62001 to 62060: 120 battles each | more than 5% end by time or as a draw, or the median is outside 3 to 7 minutes | look at those battles first |
| Is the ground beside the hill worth a company? | arm `hill`, 3 companies, the seeds of `mixed` | going straight for the hill wins at least 10 points more, by more than the margin | the companies beside it turn in earlier |
| Is the reserve worth its wait? | arm `now`, 4 companies, the same seeds | not waiting wins at least 10 points more, by more than the margin | it waits less |
| The same with planes? | `mixed`, 3 companies, seeds 62001 to 62030: 60 battles | as for the endings | as there |

Seeds 61001 to 61999 and 62001 to 62999 are for this; a change is tested on 63001 and up.

`ambusher` came out at 71 +- 9% in `pure`: over the limit, but not by more than the margin. So he alone is played again on battlefields that nobody has seen, seeds 61013 to 61042,
240 battles against the other four, and only these count: a problem if he wins more than 65% by more than the margin, taken over battlefields.

### Results (2026-12-28)

1140 battles: the 900 of the table and the 240 of `ambusher`. **Nothing passed its limit, so nothing was changed.** The margins are 95% ranges.

| Question | Result |
|---|---|
| Side of the field | Red wins 49 +- 4% of 660 battles |
| Whole sides of one commander, 96 battles each | `ambusher` 71 +- 9%, `hunter` 51 +- 10%, `raider` 49 +- 10%, `combined` 40 +- 10%, `steady` 38 +- 10% |
| `ambusher` again, 240 new battles | 69.4 +- 4.4% over 30 battlefields. The lower end is 64.97%: the limit is missed by a hair, and he is the strongest without doubt |
| Endings with 2, 3, 4 companies | by time or a draw 2.5%, 4.2%, 0.8%; median 249 s, 288 s, 339 s |
| With planes, 3 companies | by time or a draw 3.3%; median 261 s |
| Companies 2 and 3 straight for the hill | 10 +- 13 points fewer wins: they stay beside it |
| No wait for the reserve | 8 +- 12 points more wins: not shown, it goes on waiting |

Seen on the way, with no limit set for it beforehand, so a hint and not a result:

- **`ambusher` is strong beside the hill, not on it.** In the mixed battles without planes and with them, the side that alone had him in a place won 44 +- 7% with him as company 1, 64 +- 9% as company 2 and 73 +- 9% as company 3.
  The likely reason is that the enemy's company attacks that ground and drives into guns that wait for it. Whoever wants this changed begins there, not with his vehicles, which the usual battle shares.
- **Battles are decided early**: who has more left after two minutes wins 73 to 85% of them, after three minutes 82 to 89%.
- All companies do their part: each puts out between 540 and 780 points of the enemy a battle.
