# 16. Larger battles

Part of [battle-contracts.md](battle-contracts.md). A side of two to four *companies*, each what a whole side is otherwise. Why it is
so, and what was measured: [battle-large-plan.md](battle-large-plan.md).

## 16.1 The switch

`--companies N` (`companies=N` of `create_battle`, `make_commanders` and `run_battle`), 1 if left out. With 1 nothing in this section applies and
every file is as before.

- The table `large` of `battle.json` has `most`, the most companies of a side, and `rounds`, the rounds of such a battle. No run's
  `parts.json` has that table. With `N` above 1 it has `companies: N` instead; `budget`, `max_machines` and `max_designs` are `N`
  times as large, and `end.rounds` is that of the table. The margin of a draw grows with the budget.
- Only on land. With `--planes` too. Only scripted commanders: anything else is a `ValueError` before a file is written.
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

A side's panel lists the units under a heading for each company, with its commander and how many still fight. The headings are hidden while
the side is seen through the enemy's eyes.
