"""Metrics of one game, from its map, catalog and the list of turn files (dicts).

The outcome is ``type``, ``winner``, ``win_side``, ``win_strat`` and ``by`` (phase 7, contracts 18.5:
the nation that collapsed, surrendered or whose offer of peace was taken; None for the older types,
for peace offered by both and for mutual collapse) with ``by_strat`` its strategy. ``capital`` (how
the capital fell) is measured only for a ``capital_capture``."""
from collections import Counter, defaultdict, deque
from frontlines.model import GameMap, GameState, Catalog
from frontlines import supply, naval

STRATS = ("aggressor", "balanced", "turtle")


def hops(gm, start):
    d = {start: 0}; q = deque([start])
    while q:
        c = q.popleft()
        for n in gm.regions[c].neighbors:
            if n not in d:
                d[n] = d[c] + 1; q.append(n)
    return d


def land_groups(gm, owners, nat):
    """Components of nat's regions; list of sets, the capital's first (or [] for it)."""
    cap = gm.nation(nat).capital
    seen, groups = set(), []
    order = ([cap] if owners.get(cap) == nat else []) + sorted(r for r, o in owners.items() if o == nat)
    for s in order:
        if s in seen: continue
        g = {s}; q = deque([s])
        while q:
            for n in gm.regions[q.popleft()].neighbors:
                if n not in g and owners.get(n) == nat:
                    g.add(n); q.append(n)
        seen |= g; groups.append(g)
    if owners.get(cap) != nat:
        return set(), groups
    return groups[0], groups[1:]


def analyse(gm, catalog, turns, specs, bombard_cf=None):
    """``bombard_cf``: play.py's record of each bombarded assault fought again without its shells."""
    nats = [n.id for n in gm.nations]
    foe = {nats[0]: nats[1], nats[1]: nats[0]}
    caps = {n.id: n.capital for n in gm.nations}
    dcap = {n: hops(gm, caps[n]) for n in nats}
    first = {u["id"]: u for u in turns[0]["state"]["units"]}
    last = turns[-1]["state"]; out = last["outcome"] or {}
    T = last["turn"]
    navy = "ships" in last
    ships_cat = catalog.ships
    m = {"specs": specs, "sides": nats, "turns": T, "type": out.get("type"), "winner": out.get("winner"),
         "win_side": None if not out.get("winner") else ("A" if out["winner"] == nats[0] else "B"),
         "win_strat": specs.get(out.get("winner")), "by": out.get("by"), "by_strat": specs.get(out.get("by")),
         "navy": navy}
    cnt = {n: Counter() for n in nats}
    spend = {n: Counter() for n in nats}
    owners_at = [{r: v["owner"] for r, v in t["state"]["regions"].items()} for t in turns]
    units_at = [{u["id"]: u for u in t["state"]["units"]} for t in turns]
    ops, battles_sea, sunk, rej = [], [], [], []
    ever_landed = {}            # unit -> turn of its last assault landing that won
    regs = [Counter(o.values()) for o in owners_at]
    capital_story = None
    ntried = 0
    for i in range(1, len(turns)):
        t = turns[i]; ev = t["record"]["events"]; turn = t["turn"]
        prev_o, now_o = owners_at[i-1], owners_at[i]
        for n in nats:
            for r in t["record"]["rejections"][n]:
                rej.append([turn, n, r["reason"]])
            o = t["record"]["orders"][n] or {}
            ntried += len({x["target"] for x in o.get("unit_orders", []) if x.get("action") == "land"})
            if t["record"]["leaders"][n]["missed_deadline"]:
                cnt[n]["missed"] += 1
        caps_now = {e["region"]: e for e in ev if e["type"] == "capture"}
        op = {}
        for e in ev:
            k = e["type"]; n = e.get("nation")
            if k == "income": spend[n]["income"] += e["amount"]
            elif k == "build_started":
                if e["unit_type"] in ships_cat:
                    spend[n]["ships"] += e["cost"]; cnt[n]["order_" + e["unit_type"]] += 1
                    spend[n]["ship_steel"] += e.get("steel", 0); spend[n]["ship_oil"] += e.get("oil", 0); spend[n]["ship_men"] += e.get("manpower", 0)
                else: spend[n]["units"] += e["cost"]
            elif k == "construction_started":
                spend[n]["port" if e["building"] == "port" else "other_buildings"] += e["cost"]
                cnt[n]["c_" + e["building"]] += 1
            elif k == "construction_done": cnt[n]["done_" + e["building"]] += 1
            elif k == "research": spend[n]["research"] += sum(e["spent"].values())
            elif k in ("recon", "bombing"): spend[n][k] += e.get("cost", 0)   # a bombing event has no cost
            elif k == "unit_built": cnt[n]["units_built"] += 1
            elif k == "ship_built": cnt[n]["built_" + e["ship_type"]] += 1
            elif k == "unit_destroyed": cnt[n]["destroyed_" + e["cause"]] += 1
            elif k == "capture": cnt[e["to_owner"]]["captures"] += 1
            elif k == "battle": cnt[e["attacker"]]["battles"] += 1
            elif k == "ship_sunk":
                cnt[n]["sunk_" + e["ship_type"]] += 1; sunk.append([turn, n, e["ship_type"], e["cause"]])
            elif k == "sea_battle":
                # ship types before the naval phase
                ty = {s["id"]: s["type"] for s in turns[i-1]["state"]["ships"]}
                def line(x):
                    c = Counter(ty.get(s, "?") for s in e["ships"][x]); return dict(c)
                battles_sea.append({"turn": turn, "zone": e["zone"], "winner": e["winner"], "rounds": e["rounds"],
                                    "ships": {x: line(x) for x in e["ships"]},
                                    "lost": {x: e["losses"][x]["strength_lost"] for x in e["ships"]},
                                    "sunk": {x: len(e["losses"][x]["destroyed"]) for x in e["ships"]}})
            elif k in ("landing", "landing_cancelled"):
                d = op.setdefault((n, e["to"]), {"turn": turn, "nation": n, "to": e["to"], "from": e["from"], "units": [],
                                                  "gone": [], "reasons": [], "zone": e["zone"]})
                d["units"] += e["units"]
                if k == "landing": d["gone"] += e["units"]
                else: d["reasons"].append(e["reason"])
        for (n, to), d in op.items():
            d["kind"] = "ferry" if prev_o[to] == n else "assault"
            d["n_units"], d["went"] = len(d["units"]), bool(d["gone"])
            d["strat"], d["foe_strat"] = specs[n], specs[foe[n]]
            d["reg_lead_before"] = regs[i-1][n] - regs[i-1][foe[n]]
            d["dcap"] = dcap[foe[n]].get(to)
            d["city"] = bool(gm.regions[to].city) if hasattr(gm.regions[to], "city") else None
            d["own_adj"] = any(prev_o[x] == n for x in gm.regions[to].neighbors)
            if d["kind"] == "assault" and d["went"]:
                bs = [e for e in ev if e["type"] == "battle" and e["region"] == to and e.get("landing_units")]
                d["garrison_start"] = sum(u["region"] == to and u["nation"] != n for u in units_at[i-1].values())
                d["defended"] = bool(bs and bs[0]["defender_units"])
                d["defenders"] = len(bs[0]["defender_units"]) if bs else 0
                walk = {e["unit"] for e in ev if e["type"] == "move" and e["to"] == to and e["nation"] == n and e["tick"] == 1} - set(d["gone"])
                d["joint"] = bool(bs and set(bs[0]["attacker_units"]) - set(bs[0]["landing_units"])) or bool(walk)
                c = caps_now.get(to)
                d["won"] = bool(c and c["to_owner"] == n)
                if d["won"]:
                    for u in d["gone"]: ever_landed[u] = turn
                    main, others = land_groups(gm, now_o, n)
                    d["foothold"] = to not in main
                    d["cut_now"] = len(t["state"]["cut_off"][foe[n]]) - len(turns[i-1]["state"]["cut_off"][foe[n]])
                    for h in (1, 3, 6):
                        d[f"held{h}"] = None if i + h >= len(turns) else owners_at[i+h][to] == n
                    fall = next((j for j in range(i+1, len(turns)) if owners_at[j][to] != n), None)
                    d["fell_after"] = None if fall is None else fall - i
                    d["dead3"] = None if i+3 >= len(turns) else sum(u not in units_at[i+3] for u in d["gone"])
                    d["end_in3"] = T - turn < 3
                    d["end_winner"] = out.get("winner") == n if T - turn <= 5 else None
                    # captures by the landed units in the next 8 turns, other than the beach
                    g = set(d["gone"]); more = 0
                    for j in range(i+1, min(i+9, len(turns))):
                        evj = turns[j]["record"]["events"]
                        mv = {(e["to"], e["tick"]) for e in evj if e["type"] == "move" and e["unit"] in g}
                        more += sum((e["region"], e["tick"]) in mv for e in evj if e["type"] == "capture" and e["to_owner"] == n)
                    d["more_caps"] = more
            if d["kind"] == "assault":
                ps = turns[i-1]["state"]["ships"]
                def steps(a, b):
                    p = gm.zone_path(a, b); return 99 if p is None else len(p)
                ws = [s for s in ps if s["nation"] == foe[n] and ships_cat[s["type"]].attack > 0]
                d["foe_ws"] = [len(ws), sum(s["zone"] == d["zone"] for s in ws), sum(steps(s["zone"], d["zone"]) <= 2 for s in ws)]
                d["own_ws"] = sum(s["nation"] == n and ships_cat[s["type"]].attack > 0 for s in ps)
                if d.get("won"):
                    nxt = turns[i+1:i+4]
                    d["zone_battle3"] = any(e["type"] == "sea_battle" and e["zone"] == d["zone"] for t2 in nxt for e in t2["record"]["events"])
                    d["cut3"] = any(to in t2["state"]["cut_off"][n] for t2 in nxt)
                    # defender units within 1 and 2 steps of the beach, and in its capital, as the landing is ordered
                    hb = hops(gm, to); fu = [u for u in units_at[i-1].values() if u["nation"] == foe[n]]
                    d["foe_near"] = [sum(hb.get(u["region"], 99) <= k for u in fu) for k in (1, 2)]
                    d["foe_cap_garrison"] = sum(u["region"] == caps[foe[n]] for u in fu)
            d.pop("units")
            d["gone"] = len(d["gone"])
            ops.append(d)
        # the capital's fall
        if turn == T and m["winner"] and m["type"] == "capital_capture":
            w = m["winner"]; cap = caps[foe[w]]
            mv = [e for e in ev if e["type"] == "move" and e["to"] == cap and e["nation"] == w]
            main, others = land_groups(gm, prev_o, w)
            frm = {e["from"] for e in mv}
            bs = [e for e in ev if e["type"] == "battle" and e["region"] == cap and e["attacker"] == w]
            att = {u for b in bs for u in b["attacker_units"]} | {e["unit"] for e in mv}
            pos = {u: units_at[i-1][u]["region"] for u in att if u in units_at[i-1]}
            capital_story = {
                "attackers": len(att), "landed5": sum(turn - ever_landed.get(u, -99) <= 5 for u in att),
                "landed_ever": sum(u in ever_landed for u in att),
                "from_overseas": sum(pos[u] not in main for u in pos),
                "defenders": sum(len(b["defender_units"]) for b in bs[-1:]),
                "lead_before": regs[i-1][w] - regs[i-1][foe[w]],
                "lead5": regs[max(0, i-6)][w] - regs[max(0, i-6)][foe[w]]}
    m["capital"] = capital_story
    if navy and capital_story:
        w = m["winner"]
        m["capital"]["landing_near_5"] = any(o["nation"] == w and o["kind"] == "assault" and o.get("won") and
                                             T - o["turn"] <= 5 and o["dcap"] is not None and o["dcap"] <= 2 for o in ops)
    # supply by sea
    sup = {n: Counter() for n in nats}; spans = []
    live = {n: [] for n in nats}
    for i, t in enumerate(turns):
        st = GameState.from_dict(t["state"]); o = owners_at[i]
        beaches = {(x["nation"], x["to"]) for x in ops if x["turn"] == t["turn"] and x.get("won")}
        for n in nats:
            if o.get(caps[n]) != n:
                live[n] = []; continue
            main, others = land_groups(gm, o, n)
            conn = supply.connected(st, gm, n, catalog if navy else None)
            new = []
            for g in others:
                us = [u for u in units_at[i].values() if u["nation"] == n and u["region"] in g]
                old = [s for s in live[n] if s["_g"] & g]
                if old:
                    s = old[0]
                    for x in old[1:]: x["end"] = "merged"; x["last"] = t["turn"]
                else:
                    s = {"nation": n, "start": t["turn"], "beach": any((n, r) in beaches for r in g),
                         "regions0": len(g), "units0": len(us), "fed": 0, "unfed": 0, "maxunits": 0, "feeder": Counter(), "end": None}
                    spans.append(s)
                s["_g"] = set(g); new.append(s)
                fed = bool(g & conn)
                s["maxunits"] = max(s["maxunits"], len(us))
                kind = "beach" if s["beach"] else "pocket"
                if fed:
                    s["fed"] += 1; s["feeder"]["port" if any(naval.has_port(st, r) for r in g) else "transport"] += 1
                    sup[n][kind + "_region_turns"] += len(g); sup[n][kind + "_unit_turns"] += len(us)
                else:
                    s["unfed"] += 1
                    sup[n]["unfed_region_turns"] += len(g); sup[n]["unfed_unit_turns"] += len(us)
            for s in live[n]:
                if s not in new and s["end"] is None:
                    s["end"] = "rejoined" if s["_g"] & main else "fell"
                    s["last"] = t["turn"]
            live[n] = new
    for s in spans:
        s.pop("_g"); s["feeder"] = dict(s["feeder"])
        if s["end"] is None: s["end"] = "game_end"; s["last"] = T
    # shape of the war
    lead = [r[nats[0]] - r[nats[1]] for r in regs]
    sign, flips = 0, 0
    for x in lead:
        s = (x > 2) - (x < -2)
        if s and sign and s != sign: flips += 1
        if s: sign = s
    run = best = 0
    for i in range(1, len(turns)):
        c = any(e["type"] == "capture" for e in turns[i]["record"]["events"])
        run = 0 if c else run + 1; best = max(best, run)
    m.update(cnt={n: dict(cnt[n]) for n in nats}, spend={n: dict(spend[n]) for n in nats}, ops=ops, sea=battles_sea,
             sunk=sunk, rej=rej, sup={n: dict(sup[n]) for n in nats}, spans=spans, flips=flips, quiet=best,
             tried_orders=ntried, lead={k: (lead[k] if k < len(lead) else None) for k in (10, 20, 30, 45)},
             end_lead=lead[-1],
             army={k: ({n: sum(u["nation"] == n for u in units_at[k].values()) for n in nats} if k < len(turns) else None) for k in (10, 20, 40)},
             start_ships=None if not navy else len(turns[0]["state"]["ships"]))
    if navy:
        m["sb"] = stage_b(gm, catalog, turns, specs, ops, owners_at, bombard_cf)
    return m


def naval_level(t, n):
    """Nation n's naval level in turn file t (0 with no tech or no naval field)."""
    return ((((t["state"]["nations"].get(n) or {}).get("tech") or {}).get("naval") or {}).get("level", 0))


def stage_b(gm, catalog, turns, specs, ops, owners_at, bombard_cf):
    """Stage B measurements (contracts 16.9): islands, blockade, port income, bombardment, naval levels.
    Blockade is judged on each end-of-turn state with naval.blockaded_ports, so it is measured even
    when ports earn nothing; the income it cost comes from the income events (port income only)."""
    nats = [n.id for n in gm.nations]
    foe = {nats[0]: nats[1], nats[1]: nats[0]}
    isl = set(gm.islands()) if hasattr(gm, "islands") else set()     # stage A code has no islands
    owner0 = owners_at[0]
    T = len(turns) - 1
    port_income = catalog.buildings["port"].income if "port" in catalog.buildings else 0
    b = {"islands": len(isl), "isl_taken": {s: 0 for s in STRATS}, "isl_taken_held3": 0, "isl_taken_n3": 0,
         "isl_retaken": 0, "isl_first_taken": [], "blk_turns": 0, "blk_by": {s: 0 for s in STRATS},
         "blk_runs": [], "blk_end": 0, "blk_denied": 0, "port_points": 0, "bomb_battles": 0, "bomb_att": 0,
         "bomb_def": 0, "bomb_sides": 0, "bomb_won": 0, "bomb_flip_att": 0, "bomb_flip_def": 0, "bomb_cf_n": 0}
    first_take = {}
    for i in range(1, len(turns)):
        t = turns[i]
        for e in t["record"]["events"]:
            k = e["type"]
            if k == "capture" and e["region"] in isl:
                r, w = e["region"], e["to_owner"]
                if w != owner0[r]:
                    b["isl_taken"][specs[w]] += 1
                    first_take.setdefault(r, t["turn"])
                    if i + 3 < len(turns):
                        b["isl_taken_n3"] += 1; b["isl_taken_held3"] += owners_at[i + 3][r] == w
                else:
                    b["isl_retaken"] += 1
            elif k == "income":
                b["port_points"] += e.get("ports", 0)
                cut = set(t["state"].get("cut_off", {}).get(e["nation"], []))
                for r in e.get("blockaded", []):
                    if r not in cut:
                        b["blk_denied"] += port_income * t["state"].get("buildings", {}).get(r, {}).get("port", 1)
            elif k == "battle" and e.get("bombard"):
                b["bomb_battles"] += 1
                for n, ids in e["bombard"].items():
                    side = "att" if n == e["attacker"] else "def"
                    b["bomb_" + side] += len(ids); b["bomb_sides"] += 1
                    b["bomb_won"] += (side == "att") == (e["result"] == "attacker_won")
    b["isl_first_taken"] = sorted(first_take.values())
    # blockade from the state, per port: port-turns, by whom, longest run, still on at the end
    run = {}
    for i in range(1, len(turns)):
        st = GameState.from_dict(turns[i]["state"])
        now = naval.blockaded_ports(st, gm, catalog) if hasattr(naval, "blockaded_ports") else {}
        on = {(n, r) for n, rs in now.items() for r in rs}
        for n, r in on:
            b["blk_turns"] += 1; b["blk_by"][specs[foe[n]]] += 1
            run[(n, r)] = run.get((n, r), 0) + 1
        for key in [k for k in run if k not in on]:
            b["blk_runs"].append(run.pop(key))
        if i == T:
            b["blk_end"] = len(on); b["blk_runs"] += list(run.values())
    for c in bombard_cf or []:
        b["bomb_cf_n"] += 1
        if c["won"] != c["won_without"]:
            b["bomb_flip_att" if c["won"] else "bomb_flip_def"] += 1
    last = turns[-1]["state"]
    b["isl_foe_end"] = sum(owners_at[-1][r] != owner0[r] for r in isl)
    b["isl_units_end"] = sum(u["region"] in isl for u in last["units"])
    # units sitting on islands: per nation, unit-turns, the most in one turn, turns with 3 or more
    b["isl_sit"] = {}
    for n in nats:
        per = [sum(u["nation"] == n and u["region"] in isl for u in t["state"]["units"]) for t in turns[1:]]
        b["isl_sit"][n] = [sum(per), max(per, default=0), sum(x >= 3 for x in per)]
    # islands each side holds at the end, net of its own count at the start, and the winner's side
    b["isl_gain_end"] = {n: sum(owners_at[-1][r] == n and owner0[r] != n for r in isl) for n in nats}
    # naval levels: final, and the first turn each was reached
    b["naval"] = {}
    for n in nats:
        reached = {}
        for i, t in enumerate(turns):
            lv = naval_level(t, n)
            for k in range(1, lv + 1): reached.setdefault(str(k), t["turn"])
        b["naval"][n] = {"strat": specs[n], "level": naval_level(turns[-1], n), "reached": reached}
    # each assault landing that went, with its nation's naval level as ordered (the input state)
    idx = {t["turn"]: i for i, t in enumerate(turns)}
    for o in ops:
        o["island"] = o["to"] in isl
        o["naval_lv"] = naval_level(turns[idx[o["turn"]] - 1], o["nation"])
    return b
