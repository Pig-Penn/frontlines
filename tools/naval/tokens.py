"""tokens.py [SEEDS] [--dates=1918,1935,1941]  (run in the scratch folder, like play.py)

The naval briefing budget (contracts 15.8 and 16.8): turn-1 briefing tokens with navy minus
--no-navy, by the Ollama leader's estimate, with the same seed, 30 regions and start date, for both
nations, as in tests/test_naval_briefing.py. Also what stage B adds alone: the same island-free
map with the shipped catalog against a stage A catalog. Prints, per start date, the range, median,
the largest and its seed, and how many exceed 700."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pkg"))
from frontlines import mapgen
from frontlines.briefing import build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import estimate_prompt_tokens
from frontlines.model import Catalog, Settings, load_default_catalog
from frontlines.setup import initial_state
from play import seeds_of

FULL = load_default_catalog()


def stage_a(catalog):
    """The catalog without what stage B added (as tests/test_naval_stage_b.stage_a_dict)."""
    d = catalog.to_dict()
    for b in d.get("buildings", {}).values(): b.pop("income", None)
    d["ships"] = {k: s for k, s in d.get("ships", {}).items() if "requires" not in s}
    for s in d["ships"].values(): s.pop("bombard", None)
    fields = d.get("tech", {}).get("fields", {}); fields.pop("naval", None)
    for f in fields.values():
        for lv in f["levels"]:
            lv.pop("ship_speed_bonus", None); lv.pop("landing_attack_bonus", None)
    d.get("rules", {}).pop("bombard_max_ships", None)
    return Catalog.from_dict(d)


def tokens(seed, navy, date, islands=True, catalog=FULL):
    saved = mapgen.island_count
    if not islands: mapgen.island_count = lambda n: 0
    try:
        gm = mapgen.generate_map(seed, 30, geography=True, economy=True, navy=navy)
    finally:
        mapgen.island_count = saved
    st = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True, navy=navy, start_date=date)
    state = initial_state(gm, catalog, st)
    out = []
    for nat in gm.nations:
        beliefs = update_beliefs(None, state, gm, catalog, st, [])
        b = build_briefing(state, gm, catalog, st, nat.id, None, beliefs=beliefs)
        out.append(estimate_prompt_tokens(b.static_text(), b.situation_text()))
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seeds = seeds_of(args[0] if args else "1-60")
    dates = next((a[8:] for a in sys.argv if a.startswith("--dates=")), "1918,1935,1941").split(",")
    A = stage_a(FULL)
    for y in dates:
        date = f"{int(y)}-01"
        added, alone = [], []
        for s in seeds:
            on, off = tokens(s, True, date), tokens(s, False, date)
            b_on, b_off = tokens(s, True, date, islands=False), tokens(s, True, date, islands=False, catalog=A)
            added += [(x - y_, s, i) for i, (x, y_) in enumerate(zip(on, off))]
            alone += [(x - y_, s, i) for i, (x, y_) in enumerate(zip(b_on, b_off))]
        for lab, v in (("navy over --no-navy", added), ("stage B alone", alone)):
            v.sort(); top = v[-1]
            print(f"{date} {lab}: {v[0][0]} to {top[0]}, median {v[len(v) // 2][0]}, largest seed {top[1]} "
                  f"nation {top[2]}; over 700: {sum(x[0] > 700 for x in v)} of {len(v)}")
        s42 = [x[0] for x in added if x[1] == 42]
        if s42: print(f"  seed 42: {s42}")


if __name__ == "__main__":
    main()
