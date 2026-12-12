"""fuzz_fog.py [--quick] [--pkg=DIR] [--procs=K] [--seeds=SEEDS] [--turns=N] [--plant]

The fog fuzz of phase 7 stage B (docs/contracts.md 19.12 point 7, 19.6, B6). Plays whole scripted
games with fog on (the default game: 30 regions, every rule on, command with free scripted generals
and advisers, collapse, peace and designs on, 1918) and checks that no nation is told an enemy
design's name or stats before it has seen a unit of it.

**Seen** is worked out here from the turn files alone, not from ``enemy_designs``: an enemy design
is seen by a nation from the first turn k whose turn file's ``beliefs[nation]["enemy_units"]``
holds a unit of that type with ``seen_turn`` k (the design's id is the unit's ``type``; which
nation owns it is read from the state). The briefings of turn k+1 on (built from turn file k) and
the ``past_turn_text`` of turn k on may name it; earlier ones may not.

**Unique names.** The scripted designers give both sides the same name when both play one
strategy, so the planner is patched here (nothing in ``frontlines/`` changes): each design's name
gains a word of its own per nation (``Assault tank Qzar`` and ``Assault tank Qzva``).

**Checked**, for every seat that is asked (leader, each general, adviser) on every turn: the static
text, the situation text and the static and situation dicts (as JSON) hold no unseen enemy design's
name; neither text holds its stats line (its id, then on the same line ``(base) attack defense speed
max``); no dict in the situation is an entry of it (a dict whose ``id`` is its id and that has
``attack``). And for every nation and every turn file k >= 1, ``briefing.past_turn_text`` of turn
k (as the memory tool gives it) holds neither name nor stats line of a design unseen at k. Also:
``enemy_designs`` in the beliefs lists exactly the designs seen so far, each with the first
``seen_turn``, and with the design's stats as made. And, so the check is not empty: how many
briefings did show a seen enemy design's name.

``--plant`` shows that the fuzz finds a leak: it patches ``fog._design_beliefs`` to add every
enemy design the turn it is made, as if it had been seen, and must then FAIL (exit 1).

Exits 1 on any leak. SEEDS default 1-20 (quick: 1); N default 60 (quick: 25). Standard library only;
nothing in the game imports this file (tests/test_designs_tools.py runs ``--quick``)."""
import json
import re
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
STRATS = ("aggressor", "balanced", "turtle")
MAX_SHOWN = 20

G = {}               # the game being played in this process (see play_one)


def seeds_of(s):
    out = []
    for p in s.split(","):
        x, _, y = p.partition("-")
        out += range(int(x), int(y or x) + 1)
    return out


def tag(nation):
    """The word a nation's design names gain: unique per nation, found in no other text."""
    return "Qz" + nation[:2]


def designs_of(state):
    """{design id: (nation, design dict)} of a state dict."""
    out = {}
    for n, v in state["nations"].items():
        for did, d in (v.get("designs") or {}).items():
            out[did] = (n, d)
    return out


def stats_re(did, d):
    return re.compile(re.escape(did) + r"\b[^\n]*\(" + re.escape(d["base"]) + r"\) "
                      + f"{d['attack']} {d['defense']} {d['speed']} {d['max_strength']}\\b")


def leaks(nation, texts, dicts, unseen):
    """The unseen enemy designs ``texts`` and ``dicts`` give away: [(design id, how)]."""
    out = []
    for did, d in unseen.items():
        for label, text in texts:
            if d["name"] in text:
                out.append((did, f"name in {label}"))
            if stats_re(did, d).search(text):
                out.append((did, f"stats line in {label}"))
        for label, obj in dicts:
            if d["name"] in json.dumps(obj):
                out.append((did, f"name in {label}"))
            if _entry(obj, did):
                out.append((did, f"entry in {label}"))
    return out


def _entry(obj, did):
    if isinstance(obj, dict):
        if obj.get("id") == did and "attack" in obj:
            return True
        return any(_entry(v, did) for v in obj.values())
    if isinstance(obj, list):
        return any(_entry(v, did) for v in obj)
    return False


def unseen_for(nation):
    """The enemy designs ``nation`` has not seen, as of the latest turn file written."""
    return {did: d for did, (n, d) in G["designs"].items() if n != nation and did not in G["seen"][nation]}


def patch(plant=False):
    from frontlines.leaders import scripted as S
    if getattr(S, "_fogfuzzed", False):
        return
    if plant:
        import frontlines.fog as F
        real = F._design_beliefs

        def planted(previous, state, nation_id, enemy_units):
            known = {e["id"]: e for e in real(previous, state, nation_id, enemy_units)}
            for other in sorted(state.nations):
                for did, d in sorted((state.nations[other].designs or {}).items()):
                    if other != nation_id and did not in known:
                        known[did] = {"id": did, "name": d.name, "base": d.base, "attack": d.attack,
                                      "defense": d.defense, "speed": d.speed,
                                      "max_strength": d.max_strength, "seen_turn": state.turn}
            return [known[k] for k in sorted(known, key=F.by_number)]
        F._design_beliefs = planted
    P = S._Planner
    orig_design = P._design

    def design(self):
        it = orig_design(self)
        if it is not None:
            it = dict(it, name=f"{it['name']} {tag(self.me)}")
        return it
    P._design = design
    orig_take = S.ScriptedLeader.take_turn

    def take_turn(self, br, deadline_s):
        static = br.static if isinstance(br.static, dict) else {}
        role = static.get("role") or "leader"
        seat = ((br.situation.get("general") or {}).get("id") or "general") if role == "general" else role
        unseen = unseen_for(self.nation_id)
        st, sit = br.static_text(), br.situation_text()
        found = leaks(self.nation_id, [("static text", st), ("situation text", sit)],
                      [("static dict", br.static), ("situation dict", br.situation)], unseen)
        G["checked"] += 1
        for did, how in found:
            G["leaks"].append([br.turn, self.nation_id, seat, did, how])
        shown = {did for did, (n, d) in G["designs"].items()
                 if n != self.nation_id and did in G["seen"][self.nation_id] and d["name"] in sit}
        if shown:
            G["shown"][role] = G["shown"].get(role, 0) + 1
        return orig_take(self, br, deadline_s)
    S.ScriptedLeader.take_turn = take_turn
    S._fogfuzzed = True


def after_turn(t, gm, cat, settings):
    """A turn file is written: update what each nation has seen, then check its past_turn_text and
    its enemy_designs."""
    from frontlines.briefing import past_turn_text
    from frontlines.model import GameState
    state, turn = t["state"], t["turn"]
    G["designs"] = designs_of(state)
    for n, b in (t.get("beliefs") or {}).items():
        for eu in (b or {}).get("enemy_units") or []:
            ty = eu.get("type")
            if eu.get("seen_turn") == turn and ty in G["designs"] and G["designs"][ty][0] != n:
                G["seen"][n].setdefault(ty, turn)
        want = sorted((did, G["seen"][n][did]) for did in G["seen"][n])
        got = sorted((e.get("id"), e.get("seen_turn")) for e in (b or {}).get("enemy_designs") or [])
        if got != want:
            G["belief_errors"].append([turn, n, "ids or seen_turn", got, want])
        for e in (b or {}).get("enemy_designs") or []:
            d = G["designs"].get(e.get("id"), (None, {}))[1]
            if any(e.get(k) != d.get(k) for k in ("name", "base", "attack", "defense", "speed", "max_strength")):
                G["belief_errors"].append([turn, n, "stats", e, d])
    if turn < 1:
        return
    gs = GameState.from_dict(state)
    for n in sorted(state["nations"]):
        text = past_turn_text(gs, gm, cat, settings, n, t.get("record"), beliefs=t.get("beliefs") or {})
        G["past"] += 1
        for did, how in leaks(n, [("past_turn_text", text)], [], unseen_for(n)):
            G["leaks"].append([turn, n, "past_turn_text", did, how])


def play(job):
    seed, a, b, turns, pkg, plant = job
    if pkg not in sys.path:
        sys.path.insert(0, pkg)
    try:
        return play_one(seed, a, b, turns, plant)
    except Exception:
        return {"seed": seed, "a": a, "b": b, "error": traceback.format_exc()[-2000:]}


def play_one(seed, a, b, turns, plant=False):
    from frontlines.model import load_default_catalog, Settings
    from frontlines.mapgen import generate_map
    from frontlines.runner import create_run, run_game
    from frontlines.leaders.base import make_leader
    from frontlines.cli import parse_leader_spec
    import frontlines.storage as storage
    patch(plant)
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    cat = load_default_catalog()
    n1, n2 = gm.nations[0].id, gm.nations[1].id
    specs = {n1: parse_leader_spec("scripted:" + a), n2: parse_leader_spec("scripted:" + b)}
    staff = tuple(sorted(specs))
    st = Settings(seed=seed, max_turns=turns, unit_cap=40, deadline_s=120.0, fog=True, memory=True,
                  economy=True, supply=True, tech=True, navy=True, start_date="1918-01", months_per_turn=1,
                  command=True, command_nations=staff, adviser_nations=staff, collapse=True, peace=True,
                  designs=True)
    G.clear()
    G.update(designs={}, seen={n1: {}, n2: {}}, leaks=[], belief_errors=[], checked=0, past=0, shown={})
    with tempfile.TemporaryDirectory() as root:
        rd = create_run(Path(root), f"s{seed}-{a}-{b}", gm, cat, st, specs,
                        {n: dict(specs[n]) for n in staff}, adviser_specs={n: dict(specs[n]) for n in staff})
        leaders = {n: make_leader(specs[n], n, seed) for n in sorted(specs)}
        k = max(1, int(cat.for_settings(st).rule("command_max_generals")))
        extra = {"generals": {n: [make_leader(specs[n], n, seed) for _ in range(k)] for n in staff},
                 "advisers": {n: make_leader(specs[n], n, seed) for n in staff}}
        old = storage.RunDir.write_turn

        def write(self, state, record, beliefs=None, workspaces=None):
            after_turn(json.loads(json.dumps(storage.make_turn_file(state, record, beliefs, workspaces))),
                       gm, cat, st)
        storage.RunDir.write_turn = write
        try:
            mf = run_game(rd, leaders, on_turn=lambda t: None, **extra)
        finally:
            storage.RunDir.write_turn = old
    names = sorted(d["name"] for _, d in G["designs"].values())
    return {"seed": seed, "a": a, "b": b, "status": mf.get("status"), "turns": mf.get("latest_turn"),
            "leaks": G["leaks"], "belief_errors": G["belief_errors"], "checked": G["checked"],
            "past": G["past"], "shown": G["shown"], "designs": len(G["designs"]), "names": names,
            "seen": {n: dict(v) for n, v in G["seen"].items()},
            "made": {did: d["turn"] for did, (_, d) in G["designs"].items()}}


def main(argv):
    quick = "--quick" in argv
    opt = lambda k, d: next((x.split("=", 1)[1] for x in argv if x.startswith(f"--{k}=")), d)
    pkg = str(Path(opt("pkg", str(PROJECT))).resolve())
    procs = int(opt("procs", 4))
    seeds = seeds_of(opt("seeds", "1" if quick else "1-20"))
    turns = int(opt("turns", 25 if quick else 60))
    jobs = [(s, a, b, turns, pkg, "--plant" in argv) for s in seeds for a in STRATS for b in STRATS]
    t0 = time.time()
    games = errors = checked = past = designs = seen = 0
    leaks, belief, shown, lags, dup = [], [], {}, [], 0
    with ProcessPoolExecutor(procs) as ex:
        for g in ex.map(play, jobs, chunksize=2):
            games += 1
            if "error" in g:
                errors += 1; leaks.append([(g["seed"], g["a"], g["b"]), "engine error", g["error"]]); continue
            key = (g["seed"], g["a"], g["b"])
            leaks += [[key] + x for x in g["leaks"]]
            belief += [[key] + x for x in g["belief_errors"]]
            checked += g["checked"]; past += g["past"]; designs += g["designs"]
            dup += len(g["names"]) != len(set(g["names"]))
            for k, v in g["shown"].items(): shown[k] = shown.get(k, 0) + v
            for n, s in g["seen"].items():
                for did, turn in s.items():
                    seen += 1; lags.append(turn - g["made"][did])
    lags.sort()
    print(f"fog fuzz: {games} games ({turns} turns at most), {checked} briefings and {past} past_turn_texts checked; "
          f"{designs} designs made, {seen} seen by the enemy (turns after made: median "
          f"{lags[len(lags) // 2] if lags else '-'}, min {lags[0] if lags else '-'}, max {lags[-1] if lags else '-'}); "
          f"games with a repeated design name: {dup}")
    print(f"  briefings that showed a seen enemy design's name, by seat: {shown}")
    print(f"  leaks: {len(leaks)}; enemy_designs disagreeing with what was seen: {len(belief)}; engine errors: {errors}")
    for x in (leaks + belief)[:MAX_SHOWN]:
        print("    ", x)
    bad = bool(leaks or belief or errors or dup or not seen)
    print(f"fog fuzz: {'FAILED' if bad else 'passed'} in {time.time() - t0:.0f} s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
