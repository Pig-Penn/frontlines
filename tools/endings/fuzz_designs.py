"""fuzz_designs.py [--quick] [--pkg=DIR] [--procs=K] [--seeds=SEEDS] [--turns=N] [--no-games]

The design fuzz of phase 7 stage B (docs/contracts.md 19.12 point 8, B6). Three parts:

1. **Every legal design.** For every base (a land type ``designs.can_be_base`` takes) at its field's
   levels 0 to 3 (cavalry, with no field, at "0 to 3" alike), every design whose attack, defense
   and max strength lie within the stat caps and the strength floor, with speed 1 or 2, and whose
   points fit the cap is sent through ``orders.validate_orders`` on a real map's turn-0 state with
   designs on: it must be accepted with no rejection, as a ``Design`` with the trimmed name, the
   stats, ``turn`` 1, not retired, and ``cost`` the base's cost times its points over the base's,
   rounded up. The caps, points and prices are worked out here from the catalog's numbers (19.3's
   formulas written again, in fractions), not by calling ``designs``. A base whose requirement is
   above the level has no legal design: one design on it must be refused with the build's
   sentence. ``--quick`` sends a sample instead (every corner of the stat box, and every 7th
   design); the full set is about 37,000 designs.
2. **One step past each cap** (19.4's reasons, word for word): attack and defense each one above
   its stat cap and each at 0, max one above its cap and one below the floor, speed 3 and 0, the
   points half a point and a whole point over the cap (where the stat box reaches them), a
   fourth design with three in use, and the fee one point short. Each also checks the case one
   step inside: three in use with one retired this turn, and exactly the fee, are accepted. A
   sample of accepted designs is resolved by ``engine.resolve_turn``: the design is stored under
   ``<nation>_d1`` as accepted, the fee taken, the ``design_made`` event as 19.5 writes it.
3. **Built and fought in real games** (unless ``--no-games``): the default game (30 regions, every
   rule on, command with free scripted generals and advisers, collapse, peace and designs on)
   between scripted leaders whose planner is patched here (nothing in ``frontlines/`` changes):
   each nation draws a pool of six legal designs (three on any base, then three on bases without a
   requirement; names unique per game), sends the first one ``designs.check`` takes on what its
   briefing shows whenever it has fewer than three in use and its points pay the fee, retires its
   first design on turn 20, and buys each unit of a design's base as the design when its points
   left pay the difference in price (so no build is cut). Half the games start in 1918, half in
   1936 (higher levels). Every game must end with no engine error and no rejected order from any
   seat; the report lists the designs made by base, their units built, the battles they fought,
   and checks each ``design_made`` event's cost against part 1's formula.

Prints each part's counts and every failure (at most 20 of each kind); exits 1 on any failure.
SEEDS default 1-10 (quick: 1); N default 60 (quick: 20). Standard library only; nothing in the game
imports this file (tests/test_designs_tools.py runs ``--quick``)."""
import json
import math
import random
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
STRATS = ("aggressor", "balanced", "turtle")
NAME = "Fuzz design"
MAX_SHOWN = 20


def seeds_of(s):
    out = []
    for p in s.split(","):
        x, _, y = p.partition("-")
        out += range(int(x), int(y or x) + 1)
    return out


def use_pkg(pkg):
    if pkg not in sys.path:
        sys.path.insert(0, pkg)


# -- the formulas of 19.3, written again --------------------------------------------------------

def rules(catalog):
    r = catalog.rules
    return {"mult": Fraction(str(r["design_stat_mult"])), "speed": int(r["design_speed_points"]),
            "per_level": int(r["design_points_per_level"]), "fee": int(r["design_cost"]),
            "live": int(r["design_max_live"])}


def p2(a, d, s, m, speed_points):
    """Points, doubled: 2 attack + 2 defense + max + 2 speed_points for speed 2."""
    return 2 * a + 2 * d + m + 2 * speed_points * (s - 1)


def show(x2):
    return str(x2 // 2) if x2 % 2 == 0 else f"{x2 // 2}.5"


def num(v):
    return str(int(v)) if float(v).is_integer() else repr(v)


def box(base, R):
    """(attack cap, defense cap, max cap, max floor) of a base."""
    cap = lambda v: math.floor(Fraction(str(v)) * R["mult"])
    return (cap(base.attack), cap(base.defense), cap(base.max_strength),
            math.ceil(Fraction(str(base.max_strength)) / 2))


def need(base):
    return base.requires.get(base.tech_field, 0) if base.tech_field else 0


def cap_of(base, level, R):
    """The points cap, doubled, at this level of the base's field."""
    own = p2(int(base.attack), int(base.defense), base.speed, int(base.max_strength), R["speed"])
    if base.tech_field is None:
        return own
    return own + 2 * R["per_level"] * max(0, level - need(base))


def price(base, x2, R):
    own = p2(int(base.attack), int(base.defense), base.speed, int(base.max_strength), R["speed"])
    return math.ceil(Fraction(base.cost * x2, own))


def legal(base, level, R):
    """Every legal design on ``base`` at ``level``: (attack, defense, speed, max)."""
    if base.tech_field is not None and level < need(base):
        return []
    ca, cd, cm, fl = box(base, R)
    cap = cap_of(base, level, R)
    return [(a, d, s, m) for a in range(1, ca + 1) for d in range(1, cd + 1) for s in (1, 2)
            for m in range(fl, cm + 1) if p2(a, d, s, m, R["speed"]) <= cap]


def bases(catalog):
    """The land types a design may be made on, worked out from the catalog (whole stats, speed 1
    or 2), not by asking designs.can_be_base; the two are compared."""
    return sorted(t for t, u in catalog.units.items()
                  if all(float(v).is_integer() for v in (u.attack, u.defense, u.max_strength))
                  and u.speed in (1, 2))


def item(base_id, a, d, s, m, name=NAME):
    return {"name": name, "base": base_id, "attack": a, "defense": d, "speed": s, "max_strength": m}


# -- parts 1 and 2 ------------------------------------------------------------------------------

class World:
    """A real map's turn-0 state with designs on (no command, so no upkeep before the fee)."""

    def __init__(self, seed=1):
        from frontlines.mapgen import generate_map
        from frontlines.model import Settings, load_default_catalog
        from frontlines.setup import initial_state
        self.gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
        self.catalog = load_default_catalog()
        self.settings = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True,
                                 tech=True, navy=True, designs=True)
        self.plain = self.catalog.for_settings(self.settings)
        self.R = rules(self.plain)
        self.a, self.b = self.gm.nations[0].id, self.gm.nations[1].id
        self.state0 = initial_state(self.gm, self.catalog, self.settings)

    def state(self, base_id, level, points=1000, designs=None):
        from frontlines.model import TechState
        st = self.state0.copy()
        nation = st.nations[self.a]
        nation.production_points = points
        field = self.plain.units[base_id].tech_field
        if field is not None:
            nation.tech[field] = TechState(level=level)
        if designs is not None:
            nation.designs = designs
        return st

    def validate(self, st, raw):
        from frontlines.orders import validate_orders
        return validate_orders(st, self.gm, self.catalog, self.settings, self.a, raw)


class Tally:
    def __init__(self):
        self.counts, self.fails = {}, {}

    def ok(self, kind, n=1):
        self.counts[kind] = self.counts.get(kind, 0) + n

    def fail(self, kind, what):
        self.fails.setdefault(kind, []).append(what)

    def merge(self, other):
        for k, v in other.counts.items(): self.ok(k, v)
        for k, v in other.fails.items(): self.fails.setdefault(k, []).extend(v)


def legal_part(world, quick, tally):
    """Part 1: every legal design (or the quick sample) accepted and priced."""
    from frontlines import designs as D
    from frontlines.model import Design
    cat, R = world.plain, world.R
    mine = bases(cat)
    theirs = sorted(t for t in cat.units if D.can_be_base(cat, t))
    if mine != theirs:
        tally.fail("bases", f"bases worked out {mine}, can_be_base {theirs}")
    per = {}
    for base_id in mine:
        base = cat.units[base_id]
        for level in range(4):
            st = world.state(base_id, level)
            if base.tech_field is not None and level < need(base):
                a, d, m = int(base.attack), int(base.defense), int(base.max_strength)
                v, rej = world.validate(st, {"design": [item(base_id, a, d, base.speed, m)]})
                want = f"{base_id} needs {base.tech_field} {need(base)} (you have {base.tech_field} {level})"
                if v.design is None and [r["reason"] for r in rej] == [want]:
                    tally.ok("requirement unmet, refused")
                else:
                    tally.fail("requirement", (base_id, level, [r["reason"] for r in rej]))
                continue
            all_ = legal(base, level, R)
            per[(base_id, level)] = len(all_)
            if quick:
                ca, cd, cm, fl = box(base, R)
                corner = {(a, d, s, m) for a in (1, ca) for d in (1, cd) for s in (1, 2) for m in (fl, cm)}
                todo = [x for i, x in enumerate(all_) if i % 7 == 0 or x in corner]
            else:
                todo = all_
            for a, d, s, m in todo:
                v, rej = world.validate(st, {"design": [item(base_id, a, d, s, m, "  " + NAME + " ")]})
                want = Design(name=NAME, base=base_id, attack=a, defense=d, speed=s, max_strength=m,
                              cost=price(base, p2(a, d, s, m, R["speed"]), R), turn=1, retired=None)
                if rej or v.design != want:
                    tally.fail("legal", (base_id, level, (a, d, s, m), v.design, [r["reason"] for r in rej]))
                else:
                    tally.ok("legal designs accepted and priced")
    return per


def caps_part(world, tally):
    """Part 2: one step past each cap, refused with 19.4's reason; one step inside, accepted."""
    from frontlines.model import Design
    cat, R = world.plain, world.R
    mult = num(cat.rules["design_stat_mult"])

    def expect(kind, st, raw, reason):
        v, rej = world.validate(st, {"design": [raw]})
        got = [r["reason"] for r in rej]
        if v.design is None and got == [reason]:
            tally.ok(kind)
        else:
            tally.fail(kind, (raw, got, reason))

    for base_id in bases(cat):
        base = cat.units[base_id]
        ca, cd, cm, fl = box(base, R)
        a0, d0, m0 = int(base.attack), int(base.defense), int(base.max_strength)
        for level in range(4):
            if base.tech_field is not None and level < need(base):
                continue
            st = world.state(base_id, level)
            lo = (1, 1, 1, fl)          # the cheapest design: every stat check but one passes
            for k, i, top, b in (("attack", 0, ca, a0), ("defense", 1, cd, d0)):
                x = list(lo); x[i] = top + 1
                expect(f"{k} over its cap", st, item(base_id, *x), f"{k} {top + 1} is above {top}, {mult} times {base_id}'s {b}")
                x = list(lo); x[i] = 0
                expect(f"{k} below 1", st, item(base_id, *x), f"{k} must be at least 1, got 0")
            expect("max over its cap", st, item(base_id, 1, 1, 1, cm + 1),
                   f"max_strength {cm + 1} is above {cm}, {mult} times {base_id}'s {m0}")
            expect("max below the floor", st, item(base_id, 1, 1, 1, fl - 1),
                   f"max_strength {fl - 1} is below {fl}, half of {base_id}'s {m0}")
            for s in (3, 0):
                expect(f"speed {s}", st, item(base_id, 1, 1, s, fl), f"speed must be 1 or 2, got {s}")
            cap = cap_of(base, level, R)
            for over, kind in ((1, "points half a point over"), (2, "points a point over")):
                x = next(((a, d, s, m) for a in range(1, ca + 1) for d in range(1, cd + 1) for s in (1, 2)
                          for m in range(fl, cm + 1) if p2(a, d, s, m, R["speed"]) == cap + over), None)
                if x is None:
                    tally.ok(f"{kind}: not reachable in the stat box")
                    continue
                expect(kind, st, item(base_id, *x),
                       f"the design has {show(cap + over)} points; on {base_id} you may spend at most {show(cap)} now")
            # The live count and the fee, with the base's own stats (always legal).
            own = item(base_id, a0, d0, base.speed, m0)
            made = lambda n, retired=None: Design(name=f"Old {n}", base="infantry", attack=3, defense=5,
                                                  speed=1, max_strength=10, cost=10, turn=1, retired=retired)
            three = {f"{world.a}_d{n}": made(n) for n in (1, 2, 3)}
            st3 = world.state(base_id, level, designs=dict(three))
            expect("a fourth design in use", st3, own, f"you have {R['live']} designs in use, the most; retire one first")
            v, rej = world.validate(st3, {"design": [own], "retire_design": f"{world.a}_d2"})
            if rej or v.design is None or v.retire_design != f"{world.a}_d2":
                tally.fail("retire then design at three in use", (base_id, level, [r["reason"] for r in rej]))
            else:
                tally.ok("retire then design at three in use, accepted")
            two_and_retired = dict(three); two_and_retired[f"{world.a}_d3"] = made(3, retired=1)
            v, rej = world.validate(world.state(base_id, level, designs=two_and_retired), {"design": [own]})
            if rej or v.design is None:
                tally.fail("two in use and one retired", (base_id, level, [r["reason"] for r in rej]))
            else:
                tally.ok("two in use and one retired, accepted")
            fee = R["fee"]
            expect("the fee one point short", world.state(base_id, level, points=fee - 1), own,
                   f"not enough production points: a design costs {fee}, you have {fee - 1}")
            v, rej = world.validate(world.state(base_id, level, points=fee), {"design": [own]})
            if rej or v.design is None:
                tally.fail("exactly the fee", (base_id, level, [r["reason"] for r in rej]))
            else:
                tally.ok("exactly the fee, accepted")


def engine_part(world, tally, quick):
    """Part 2's end: accepted designs resolved by the engine."""
    from frontlines.engine.resolve import resolve_turn
    cat, R = world.plain, world.R
    for base_id in bases(cat):
        base = cat.units[base_id]
        for level in range(4):
            all_ = legal(base, level, R)
            if not all_:
                continue
            ca, cd, cm, fl = box(base, R)
            sample = [all_[0], all_[-1], max(all_, key=lambda x: (x[0], x[3])),
                      max(all_, key=lambda x: (x[1], x[3]))]
            for a, d, s, m in (sample[:2] if quick else sample):
                st = world.state(base_id, level, points=100)
                v, rej = world.validate(st, {"design": [item(base_id, a, d, s, m)]})
                if rej or v.design is None:
                    tally.fail("engine: not accepted", (base_id, level, (a, d, s, m)))
                    continue
                try:
                    res = resolve_turn(st, world.gm, world.catalog, world.settings, {world.a: v, world.b: None})
                except Exception:
                    tally.fail("engine error", (base_id, level, (a, d, s, m), traceback.format_exc()[-800:]))
                    continue
                did = f"{world.a}_d1"
                got = res.state.nations[world.a].designs.get(did)
                ev = [e for e in res.events if e["type"] == "design_made"]
                want_ev = {"type": "design_made", "nation": world.a, "design": did, "name": NAME, "base": base_id,
                           "attack": a, "defense": d, "speed": s, "max_strength": m, "cost": v.design.cost,
                           "fee": R["fee"]}
                if got != v.design or len(ev) != 1 or ev[0] != want_ev or list(ev[0]) != list(want_ev):
                    tally.fail("engine", (base_id, level, (a, d, s, m), got, ev))
                else:
                    tally.ok("resolved: stored, event as 19.5")


# -- part 3: real games ---------------------------------------------------------------------------

POOL = {}            # nation -> [design item, ...] for the game being played
SENT = {}            # nation -> names sent
RETIRE_TURN = 20


def draw_pool(catalog, R, seed, a_or_b, nation):
    """Six legal designs (at the best level, 3: the planner sends one only when check takes it):
    three on any base, then three on bases with no requirement; names unique in the game."""
    rng = random.Random(f"{seed}-{a_or_b}")
    names = bases(catalog)
    free = [b for b in names if need(catalog.units[b]) == 0]
    out = []
    for k, pick in enumerate([rng.choice(names) for _ in range(3)] + [rng.choice(free) for _ in range(3)]):
        x = rng.choice(legal(catalog.units[pick], 3, R) or legal(catalog.units[pick], need(catalog.units[pick]), R))
        out.append(item(pick, *x, name=f"Fuzz {a_or_b} {k + 1} {nation[:3]}"))
    return out


def patch_planner():
    """The game's planner patches (see the module docstring); idempotent per process."""
    from frontlines.leaders import scripted as S
    from frontlines.designs import check as check_design
    P = S._Planner
    if getattr(P, "_fuzzed", False):
        return
    orig_builds = P._builds

    def design(self):
        if not self.designs_on:
            return None
        live = [d for d in self.own_designs if d.get("retired") is None]
        if len(live) >= int(self._design_rule("max_live")) or self.b.turn == RETIRE_TURN:
            return None
        if self._points_after_upkeep() < int(self._design_rule("cost")):
            return None
        for it in POOL.get(self.me, []):
            if it["name"] in SENT[self.me]:
                continue
            try:
                check_design(self._check_catalog(), self._check_state(), self.me, it)
            except (ValueError, KeyError, TypeError):
                continue
            SENT[self.me].add(it["name"])
            return dict(it)
        return None

    def builds(self):
        merged = orig_builds(self)
        live = [d for d in self.own_designs if d.get("retired") is None and isinstance(d.get("id"), str)]
        if self.b.turn == RETIRE_TURN:
            live = live[1:]      # take_turn retires the first this turn: it can no longer be built
        if not live:
            return merged
        left, turn = self.points_left, self.b.turn
        out = []
        for entry in merged:
            on = [d for d in live if d.get("base") == entry["unit_type"]]
            base_cost = self.types.get(entry["unit_type"], {}).get("cost")
            for k in range(entry["count"]):
                t = entry["unit_type"]
                if on and base_cost is not None:
                    d = on[(turn + k) % len(on)]
                    extra = d["cost"] - base_cost
                    if extra <= left:
                        left -= extra
                        t = d["id"]
                if out and out[-1]["unit_type"] == t and out[-1]["region"] == entry["region"]:
                    out[-1]["count"] += 1
                else:
                    out.append({"unit_type": t, "region": entry["region"], "count": 1})
        self.points_left = left
        return out

    P._design = design
    P._as_design = lambda self, unit_type: unit_type
    P._builds = builds
    orig_take = S.ScriptedLeader.take_turn

    def take_turn(self, br, deadline_s):
        res = orig_take(self, br, deadline_s)
        static = br.static if isinstance(br.static, dict) else {}
        if ((static.get("role") or "leader") == "leader" and isinstance(res.orders, dict)
                and "retire_design" in res.orders and br.turn == RETIRE_TURN):
            own = [d for d in ((br.situation.get("designs") or {}).get("own") or [])
                   if d.get("retired") is None]
            if own:
                res.orders["retire_design"] = own[0]["id"]
        return res
    S.ScriptedLeader.take_turn = take_turn
    P._fuzzed = True


def play(job):
    seed, a, b, start, turns, pkg = job
    use_pkg(pkg)
    try:
        return play_one(seed, a, b, start, turns)
    except Exception:
        return {"seed": seed, "a": a, "b": b, "start": start, "error": traceback.format_exc()[-2000:]}


def play_one(seed, a, b, start, turns):
    from frontlines.model import load_default_catalog, Settings
    from frontlines.mapgen import generate_map
    from frontlines.runner import create_run, run_game
    from frontlines.leaders.base import make_leader
    from frontlines.cli import parse_leader_spec
    import frontlines.storage as storage
    patch_planner()
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    cat = load_default_catalog()
    R = rules(cat)
    n1, n2 = gm.nations[0].id, gm.nations[1].id
    POOL.clear(); SENT.clear()
    POOL[n1] = draw_pool(cat, R, f"{seed}{start}{a}{b}", "A", n1)
    POOL[n2] = draw_pool(cat, R, f"{seed}{start}{a}{b}", "B", n2)
    SENT[n1], SENT[n2] = set(), set()
    specs = {n1: parse_leader_spec("scripted:" + a), n2: parse_leader_spec("scripted:" + b)}
    staff = tuple(sorted(specs))
    st = Settings(seed=seed, max_turns=turns, unit_cap=40, deadline_s=120.0, fog=True, memory=True,
                  economy=True, supply=True, tech=True, navy=True, start_date=start, months_per_turn=1,
                  command=True, command_nations=staff, adviser_nations=staff, collapse=True, peace=True,
                  designs=True)
    files = []
    with tempfile.TemporaryDirectory() as root:
        rd = create_run(Path(root), f"s{seed}-{a}-{b}", gm, cat, st, specs,
                        {n: dict(specs[n]) for n in staff}, adviser_specs={n: dict(specs[n]) for n in staff})
        leaders = {n: make_leader(specs[n], n, seed) for n in sorted(specs)}
        k = max(1, int(cat.for_settings(st).rule("command_max_generals")))
        extra = {"generals": {n: [make_leader(specs[n], n, seed) for _ in range(k)] for n in staff},
                 "advisers": {n: make_leader(specs[n], n, seed) for n in staff}}
        old = storage.RunDir.write_turn

        def write(self, state, record, beliefs=None, workspaces=None):
            files.append(json.loads(json.dumps(storage.make_turn_file(state, record, beliefs, workspaces))))
        storage.RunDir.write_turn = write
        try:
            mf = run_game(rd, leaders, on_turn=lambda t: None, **extra)
        finally:
            storage.RunDir.write_turn = old
    return summarise(cat, R, files, mf, seed, a, b, start)


def summarise(cat, R, files, mf, seed, a, b, start):
    """What part 3 reports of one game."""
    out = {"seed": seed, "a": a, "b": b, "start": start, "status": mf.get("status"),
           "outcome": (mf.get("outcome") or {}).get("type"), "turns": len(files) - 1, "rejections": [],
           "made": [], "retired": 0, "built": {}, "battles": 0, "price_errors": []}
    owner, prev_types = {}, {}
    for t in files:
        rec = t.get("record") or {}
        for n, rs in (rec.get("rejections") or {}).items():
            out["rejections"] += [[t["turn"], n, "leader", r.get("reason")] for r in rs]
        for n, staff in (rec.get("generals") or {}).items():
            for gid, g in (staff or {}).items():
                out["rejections"] += [[t["turn"], n, gid, r.get("reason")] for r in (g or {}).get("rejections") or []]
        for n, adv in (rec.get("advisers") or {}).items():
            out["rejections"] += [[t["turn"], n, "adviser", r.get("reason")] for r in (adv or {}).get("rejections") or []]
        types = {u["id"]: u["type"] for u in t["state"]["units"]}
        for e in rec.get("events") or []:
            if e["type"] == "design_made":
                owner[e["design"]] = e["base"]
                out["made"].append([e["base"], e["attack"], e["defense"], e["speed"], e["max_strength"], e["cost"]])
                base = cat.units[e["base"]]
                want = price(base, p2(e["attack"], e["defense"], e["speed"], e["max_strength"], R["speed"]), R)
                if e["cost"] != want or e["fee"] != R["fee"]:
                    out["price_errors"].append([e, want])
            elif e["type"] == "design_retired":
                out["retired"] += 1
            elif e["type"] == "unit_built" and e.get("unit_type") in owner:
                out["built"][owner[e["unit_type"]]] = out["built"].get(owner[e["unit_type"]], 0) + 1
            elif e["type"] == "battle":
                if any(u in prev_types and prev_types[u] in owner
                       for u in e.get("attacker_units", []) + e.get("defender_units", [])):
                    out["battles"] += 1
        prev_types = types
    return out


def games_part(seeds, turns, pkg, procs, tally):
    jobs = [(s, a, b, start, turns, pkg) for s in seeds for start in ("1918-01", "1936-01")
            for a in STRATS for b in STRATS]
    made, built, battles, games = {}, {}, 0, 0
    with ProcessPoolExecutor(procs) as ex:
        for g in ex.map(play, jobs, chunksize=2):
            games += 1
            key = (g["seed"], g["a"], g["b"], g["start"])
            if "error" in g:
                tally.fail("game: engine error", (key, g["error"]))
                continue
            if g["status"] != "finished":
                tally.fail("game: not finished", (key, g["status"]))
            if g["rejections"]:
                tally.fail("game: rejected orders", (key, g["rejections"][:3]))
            if g["price_errors"]:
                tally.fail("game: design_made cost", (key, g["price_errors"][:3]))
            if not g["rejections"] and not g["price_errors"]:
                tally.ok("games with no error and no rejection")
            for m in g["made"]:
                made[m[0]] = made.get(m[0], 0) + 1
            for base, n in g["built"].items():
                built[base] = built.get(base, 0) + n
            battles += g["battles"]
            tally.ok("designs made in games", len(g["made"]))
            tally.ok("designs retired in games", g["retired"])
    tally.ok("design units built in games", sum(built.values()))
    tally.ok("battles with a design unit", battles)
    return games, made, built


def main(argv):
    quick = "--quick" in argv
    opt = lambda k, d: next((x.split("=", 1)[1] for x in argv if x.startswith(f"--{k}=")), d)
    pkg = str(Path(opt("pkg", str(PROJECT))).resolve())
    use_pkg(pkg)
    procs = int(opt("procs", 4))
    seeds = seeds_of(opt("seeds", "1" if quick else "1-10"))
    turns = int(opt("turns", 20 if quick else 60))
    t0 = time.time()
    tally = Tally()
    world = World()
    per = legal_part(world, quick, tally)
    print(f"part 1: {len(per)} base-levels with legal designs, {sum(per.values())} legal designs in all; "
          + ("sampled" if quick else "every one sent"), flush=True)
    for (b, lv), n in sorted(per.items()):
        print(f"  {b} at level {lv}: {n}")
    caps_part(world, tally)
    engine_part(world, tally, quick)
    if "--no-games" not in argv:
        games, made, built = games_part(seeds[:1] if quick else seeds, turns, pkg, procs, tally)
        print(f"part 3: {games} games ({turns} turns at most, 1918 and 1936); designs made by base "
              f"{dict(sorted(made.items()))}; design units built by base {dict(sorted(built.items()))}")
    for kind, n in sorted(tally.counts.items()):
        print(f"  ok  {kind}: {n}")
    for kind, items in sorted(tally.fails.items()):
        print(f"  FAIL {kind}: {len(items)}")
        for x in items[:MAX_SHOWN]:
            print("      ", x)
    print(f"fuzz: {'FAILED' if tally.fails else 'passed'} in {time.time() - t0:.0f} s")
    return 1 if tally.fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
