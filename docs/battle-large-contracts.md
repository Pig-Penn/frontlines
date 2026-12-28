# 16. Larger battles

Part of [battle-contracts.md](battle-contracts.md). A side of two to four *companies*, each what a whole side is otherwise. Why it is
so, and what was measured: [battle-large-plan.md](battle-large-plan.md).

## 16.1 The switch

`--companies N` (`companies=N` of `create_battle`, `make_commanders` and `run_battle`), 1 if left out. With 1 nothing in this section applies and
every file is as before.

- The table `large` of `battle.json` has `most`, the most companies of a side, and `rounds`, the rounds of such a battle. No run's
  `parts.json` has that table. With `N` above 1 it has `companies: N` instead; `budget`, `max_machines` and `max_designs` are `N`
  times as large, and `end.rounds` is that of the table. The margin of a draw grows with the budget.
- Only on land: a coast is a `ValueError` before a file is written. With `--planes` too. An AI commander leads all companies of its side, by 16.5.
- `run.json` has `settings.companies`.

## 16.2 Units and orders

- An entry of a build's `force` may have `company`, a whole number from 1 to `N`; 1 if left out, or, with a rejection, if it is something else.
  Without `companies` in the catalog the key is ignored.
- Each entry of `machines`, `squads` and `planes` in `forces.json` then has `company`. It never changes, so no state saves it.
  `World.companies` and `View.companies` give it by unit id; a view has those of its own side alone.
- The engine takes points and places from the whole side, and does not check that a company keeps to its share.
- A side may send 16 orders a round for each company.

## 16.3 The scripted commander (companies.py)

```python
class Battalion:                                    # build and command as every commander
    def __init__(self, names: str, companies: int): ...     # "hunter+steady"; fewer names than companies begin again
def objectives(arena) -> list[tuple[str, dict]]: ...        # name and place of each company's goal, the same for both sides
```

Each company is built and led by a `ScriptedCommander`, which sees a `View` with its own units alone and its objective as `arena.hill`:

1. the hill;
2. the best ground 260 m beside it, on the side where the ground lies lower;
3. the same on the other side;
4. the reserve: the hill too, but it starts 75 m further back, tank destroyers excepted, and waits two minutes, or until an enemy is within 250 m.

A company beside the hill turns in on the hill after two minutes if no enemy lately seen is within 250 m of it or its objective; at any time
when the enemy's clock on the hill stands at 20 s or more; and in any case after five minutes. Once most of it is nearer to the hill than to
its objective, two minutes or later, it stays with the hill. In the first five minutes each company knows only of enemies within 330 m of its objective or 250 m of one of its units. A field work
goes to the first company that sends somebody there, and is left to one whose squad is in it. Planes keep away from
all units of their side. Designs of the same name and content are shared; another one of the same name gets a number.

## 16.4 The viewer

A side's panel shows each unit as a small tile, with its kind, id and strength, under a heading for each company with its commander and how many still fight. The headings are hidden while
the side is seen through the enemy's eyes. Under an AI commander a heading also has the company's task in the round that is shown.

## 16.5 An AI commander (ai.py, companies.py, briefing_large.py)

One model leads the side. It picks a scripted commander for each company and gives the companies *tasks*; those commanders build the
forces and order the units. The model names no unit and designs nothing. Two scripted sides play as in 16.3.

A task is `{"commander", "task", "place", "since", "left"}`: a style, `attack`, `hold` or `wait`, the name of a ground (none with `wait`), the battle's
time in seconds when it was given, and how many units of the company could still do something when the round began (`companies.fit`; a damaged plane that is home for good cannot). **Grounds** (`companies.grounds(arena)`) are the hill, `North ground` and `South ground` (the places of 16.3), and
the battlefield's other places. Names are read without regard to case; `hill` is the hill too.

| Task | What the company's commander is shown |
|---|---|
| `attack` | the ground as `arena.hill`, and the enemies within 330 m of it, or within 250 m of one of his units that is no nearer to it than they are: he fights his way there and runs after nobody |
| `hold` | the same with 150 m and 100 m: he takes the ground if need be, but goes after nobody further off |
| `wait` | nothing: machines and squads get `hold`, and fire at whom they see; planes go on with their orders |

A company does its task until it gets another one, however long that is: none of the rules of 16.3 by which companies turn in on the hill or stop
waiting apply. What 16.3 says of field works, planes, designs and points outside the field does.

Nor may the commander undo the task (`companies._kept`): a squad he would send home, and any unit he would send further from the ground than 330 m (`attack`) or
150 m (`hold`), goes under cover on the ground instead. Left alone are machines that cannot shoot any more, which go home, planes, anti-aircraft guns, and the tank destroyers
of `ambusher` with the squads that guard them, which do their work from far off.

**The build.** The answer is `{"plan", "companies": [{"company", "commander", "task", "at"}]}`. `companies.staffed(catalog, arena, side, raw)` checks it and
returns the `Force`. Company 1 starts opposite the hill, 2 and 3 opposite the ground on its lower and its other side, 4 behind company 1, whatever their tasks. What is
missing or wrong for a company is taken from a default: `steady`, `combined`, `raider`, `hunter`, with the objectives of 16.3 to attack and the fourth waiting. The model is asked at most three times, again
only after a rejection or no answer; the try with the fewest rejections counts, the later one if equal.

**The orders.** The answer is `{"plan", "orders": [{"company", "task", "at"}]}`, only for companies that get another task. `companies.told(view, raw)` returns the side's
tasks after it, with `left` as it is then, and what was refused; `Battalion.command` then makes the orders for the units from a view with these tasks. The same task again changes nothing, `since`
neither. A company of which nothing is left gets none. An order that is refused leaves the old task. No answer leaves all tasks, and the units still get orders.

**What is saved.** `forces.json` has `tasks` for the side, a list by company, and its `raw` is the model's answer. So is `raw` in a round's `orders`, where `accepted` has the orders of the
units and `rejections` those of both steps, the model's first. The state has `tasks`, by side, as they stood in that round. `World.tasks` holds them, `View.tasks` those of its own side; a side of
scripted commanders has none, and with none the key is left out everywhere.

**The briefing** (`briefing_large.py`) has two rules texts and two texts of the situation, as 11.2. The orders text is made from the `View` alone. It has no list of units but: the time and the hill's clock; for each company its
commander, its task and since when, what still fights and in what state, where it is, how far from its ground, and whom it is near; who is where, by grounds; and the losses of the last round.
