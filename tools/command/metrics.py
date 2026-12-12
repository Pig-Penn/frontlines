"""Metrics of one game for the command playtest: the naval metrics (tools/naval/metrics.py, every key
of its line) plus ``cmd``, the measurements of phase 6 stage A (contracts 17), from the map and the
turn files only. With command off ``cmd`` has the same keys, all zero (fronts are still counted).

``cmd`` (counts over the whole game; "turn" means a played turn 1..T):
  appointed, retired, dismissed      general_appointed / general_retired / general_dismissed events,
                                     by strategy of the nation (dicts)
  tenure                             turns each general served, of those retired or dismissed
  overruled, overruled_units         overruled events, and the units they name
  unpaid                             general_unpaid events (unpaid general-turns), by strategy
  upkeep                             command_upkeep points paid, by strategy
  gturns                             general-turns: each general present when a turn began, by the
                                     first word of the directive he held then ("attack", "hold",
                                     other) and by whether he was called (``called``/``unpaid``)
  gmissed, grejected                 general seats that missed other than unpaid; general rejections
  gorders                            units ordered by generals: attack (a move into a region the enemy
                                     owned when the turn began), move (elsewhere), hold
  lorders                            the same for the leaders' own unit orders
  gbattles, gbattles_won             battles whose attackers include a unit that had a general when
                                     the turn began, and of those the attacker won
  battles                            all battles
  share                              per strategy: [sum over nation-turns of the share of the nation's
                                     units under a general at the end of the turn, nation-turns,
                                     unit-turns under generals, unit-turns]
  ngen                               nation-turns with 0, 1, 2, 3 (or more) generals at the end of
                                     the turn
  fronts                             nation-turns with 0, 1, 2, 3 (or more) fronts at the end of the
                                     turn (front regions joined through front regions, contracts 17.11)
  fronts_max, ngen_max               the most in one nation-turn
  covered                            nation-turns where generals >= min(fronts, max generals 3)

``adv``, the adviser (phase 6 stage B, contracts 17.16 to 17.27), from the events of 17.23 and
``record.advisers`` (17.26); with no adviser seat in the game every count is zero and ``seat`` false:
  seat                               whether some nation has an adviser seat (record.advisers)
  appointed, dismissed, question_set adviser_appointed / adviser_dismissed / question_set events,
                                     by strategy (dicts)
  first                              the turns in which each nation first appointed one (a list)
  turns                              adviser-turns: record.advisers entries that are not null
  called, unpaid                     of those, the ones asked and the ones not paid (miss "unpaid"),
                                     unpaid by strategy (a dict)
  unpaid_events                      adviser_unpaid events (should equal unpaid's sum)
  papers                             the lengths, in characters, of the papers kept (not "")
  empty                              called adviser-turns that kept no paper
  missed, rejected                   adviser seats that missed other than unpaid (reasons in
                                     miss_reasons); rejections in his entries
  upkeep                             adviser_upkeep points paid, by strategy
  question_changes                   entries whose question differs from the nation's last one

``end``, collapse and structured peace (phase 7 stage A, contracts 18), from the turn files' state
and the events of 18.5; with neither feature in play every count is zero and both flags false. The
outcome's own ``by`` and ``by_strat`` are top-level keys (the naval metrics'):
  collapse, peace                    whether each feature was in play (the state's keys, 18.2)
  offered                            peace_offered events: {"peace": by strategy, "surrender": ...}
                                     (offers that stood: one that made an agreement in its own turn
                                     writes no event)
  first_offer                        {"peace": turn, "surrender": turn} of the first of each, or None
  lapsed                             peace_lapsed events: {"peace": n, "surrender": n}
  agreed                             the peace_agreed event's kind, or None
  clock_turns                        nation-turns with a collapse clock above 0 after the turn, by
                                     strategy
  clock_first, clock_max             the first turn a clock ran (None), the highest clock reached
  clock_resets                       collapse_clock events with turns 0 (a clock stopped)
  clocks_at_end                      {nation: clock} after the last turn (state.collapse; {} off)
  quiet_max, quiet_at_end            the highest quiet count, and the last turn's (0 off)
  regions                            after each played turn 1..T, the regions each side holds
                                     ([side A, side B], the order of ``sides``)
  captures                           after each played turn, its capture events
``regions`` and ``captures`` are the trajectory tools/endings/ends.py needs to work out how a game
would have ended under collapse and peace (in every arm, whatever is in play).

``des``, leader-designed units (phase 7 stage B, contracts 19), from the turn files' state, beliefs
and events; with designs not in play every count is zero and ``on`` false. A type is a design when
some nation's ``designs`` holds its id:
  on                                 whether designs were in play (the nations' ``designs`` key, 19.2)
  made, retired                      design_made / design_retired events, by strategy
  made_turn                          [[side, turn], ...] of each design_made, in order
  land_builds, design_builds         build_started events of land types, and of those of designs,
                                     by strategy
  units_built                        unit_built events of a design, by strategy
  strength                           per strategy: [design units' strength summed over nation-turns
                                     (at the end of each turn), all land units' strength likewise]
  battles, battles_won               battles with a design unit on either side; of those, the battles
                                     won by the side that had one (the attacker's or the defender's
                                     designs; a battle with designs on both sides counts once each)
  destroyed                          design units destroyed, by strategy of their owner
  seen                               per design ``[side, id, made turn, first seen turn]``: the first
                                     turn a unit of it is in the other nation's beliefs
                                     ``enemy_units`` with ``seen_turn`` equal to that turn (fog on);
                                     with fog off the made turn's (the state shows it); None never
"""
from collections import Counter, deque

import common

STRATS = ("aggressor", "balanced", "turtle")


def analyse(gm, catalog, turns, specs, bombard_cf=None):
    m = common.naval("metrics").analyse(gm, catalog, turns, specs, bombard_cf=bombard_cf)
    m["cmd"] = command(gm, turns, specs)
    m["adv"] = adviser(turns, specs)
    m["end"] = endings(gm, turns, specs)
    m["des"] = designs(gm, catalog, turns, specs)
    m["command"] = "generals" in (turns[-1].get("record") or {})
    return m


def fronts_of(gm, owners, nat):
    """Number of fronts: nat's regions with an enemy-owned neighbour, joined through each other."""
    front = {r for r, o in owners.items() if o == nat and
             any(owners.get(n) not in (None, nat) for n in gm.regions[r].neighbors)}
    seen, k = set(), 0
    for r in sorted(front):
        if r in seen: continue
        k += 1; q = deque([r]); seen.add(r)
        while q:
            for n in gm.regions[q.popleft()].neighbors:
                if n in front and n not in seen:
                    seen.add(n); q.append(n)
    return k


def word(directive):
    w = (directive or "").split()
    w = w[0].strip(".,;:!?'\"").lower() if w else ""
    return w if w in ("attack", "hold") else "other"


def command(gm, turns, specs):
    nats = [n.id for n in gm.nations]
    foe = {nats[0]: nats[1], nats[1]: nats[0]}
    by = lambda: {s: 0 for s in STRATS}
    c = {"appointed": by(), "retired": by(), "dismissed": by(), "tenure": [], "overruled": 0,
         "overruled_units": 0, "unpaid": by(), "upkeep": by(),
         "gturns": {"attack": 0, "hold": 0, "other": 0, "called": 0, "unpaid": 0,
                    "attack_called": 0, "hold_called": 0},
         "gmissed": 0, "grejected": 0, "gorders": {"attack": 0, "move": 0, "hold": 0},
         "lorders": {"attack": 0, "move": 0, "hold": 0}, "gbattles": 0, "gbattles_won": 0, "battles": 0,
         "share": {s: [0.0, 0, 0, 0] for s in STRATS}, "ngen": [0, 0, 0, 0], "fronts": [0, 0, 0, 0],
         "fronts_max": 0, "ngen_max": 0, "covered": 0, "miss_reasons": {}}
    miss = Counter()
    for i in range(1, len(turns)):
        prev, t = turns[i - 1]["state"], turns[i]
        st, rec = t["state"], t["record"]
        owners0 = {r: v["owner"] for r, v in prev["regions"].items()}
        gen0 = {u["id"]: u.get("general") for u in prev["units"]}
        for e in rec["events"]:
            k, n = e["type"], e.get("nation")
            if k == "general_appointed": c["appointed"][specs[n]] += 1
            elif k == "general_retired": c["retired"][specs[n]] += 1
            elif k == "general_dismissed": c["dismissed"][specs[n]] += 1
            elif k == "general_unpaid": c["unpaid"][specs[n]] += 1
            elif k == "command_upkeep": c["upkeep"][specs[n]] += e["cost"]
            elif k == "overruled":
                c["overruled"] += 1; c["overruled_units"] += len(e["units"])
            elif k == "order_set":
                o = e.get("order") or {}
                kind = "hold" if o.get("type") != "move" else \
                    "attack" if owners0.get(o.get("target")) == foe[n] else "move"
                c["gorders" if e.get("general") else "lorders"][kind] += len(e["units"])
            elif k == "battle":
                c["battles"] += 1
                if any(gen0.get(u) for u in e.get("attacker_units", [])):
                    c["gbattles"] += 1; c["gbattles_won"] += e.get("result") == "attacker_won"
            if k in ("general_retired", "general_dismissed"):
                g = (prev["nations"][n].get("generals") or {}).get(e["general"])
                if g is not None: c["tenure"].append(t["turn"] - g["appointed_turn"])
        for n in nats:
            gs = prev["nations"][n].get("generals") or {}
            entries = (rec.get("generals") or {}).get(n) or {}
            for gid, g in gs.items():
                w = word(g["directive"]); c["gturns"][w] += 1
                e = entries.get(gid) or {}
                if e.get("miss_reason") == "unpaid": c["gturns"]["unpaid"] += 1
                else:
                    c["gturns"]["called"] += 1
                    if w in ("attack", "hold"): c["gturns"][w + "_called"] += 1
            for gid, e in entries.items():
                if e.get("missed_deadline") and e.get("miss_reason") != "unpaid":
                    c["gmissed"] += 1; miss[str(e.get("miss_reason"))] += 1
                c["grejected"] += len(e.get("rejections") or [])
        owners = {r: v["owner"] for r, v in st["regions"].items()}
        for n in nats:
            us = [u for u in st["units"] if u["nation"] == n]
            under = sum(bool(u.get("general")) for u in us)
            sh = c["share"][specs[n]]
            sh[0] += under / len(us) if us else 0.0; sh[1] += 1; sh[2] += under; sh[3] += len(us)
            ng = len(st["nations"][n].get("generals") or {})
            fr = fronts_of(gm, owners, n)
            c["ngen"][min(ng, 3)] += 1; c["fronts"][min(fr, 3)] += 1
            c["ngen_max"] = max(c["ngen_max"], ng); c["fronts_max"] = max(c["fronts_max"], fr)
            c["covered"] += ng >= min(fr, 3)
    c["miss_reasons"] = dict(miss)
    return c


def adviser(turns, specs):
    by = lambda: {s: 0 for s in STRATS}
    a = {"seat": False,
         "appointed": by(), "dismissed": by(), "question_set": by(), "first": [], "turns": 0,
         "called": 0, "unpaid": by(), "unpaid_events": 0, "papers": [], "empty": 0, "missed": 0,
         "rejected": 0, "miss_reasons": {}, "upkeep": by(), "question_changes": 0}
    miss, seen, lastq = Counter(), set(), {}
    for i in range(1, len(turns)):
        rec = turns[i]["record"]
        if "advisers" in rec: a["seat"] = True
        for e in rec["events"]:
            k, n = e["type"], e.get("nation")
            if k == "adviser_appointed":
                a["appointed"][specs[n]] += 1
                if n not in seen: seen.add(n); a["first"].append(turns[i]["turn"])
            elif k == "adviser_dismissed": a["dismissed"][specs[n]] += 1
            elif k == "question_set": a["question_set"][specs[n]] += 1
            elif k == "adviser_unpaid": a["unpaid_events"] += 1
            elif k == "adviser_upkeep": a["upkeep"][specs[n]] += e["cost"]
        for n, e in sorted((rec.get("advisers") or {}).items()):
            if e is None: continue
            a["turns"] += 1
            if n in lastq and lastq[n] != e.get("question"): a["question_changes"] += 1
            lastq[n] = e.get("question")
            if e.get("miss_reason") == "unpaid":
                a["unpaid"][specs[n]] += 1; continue
            a["called"] += 1
            if e.get("missed_deadline"):
                a["missed"] += 1; miss[str(e.get("miss_reason"))] += 1
            a["rejected"] += len(e.get("rejections") or [])
            if e.get("paper"): a["papers"].append(len(e["paper"]))
            else: a["empty"] += 1
    a["miss_reasons"] = dict(miss)
    return a


def endings(gm, turns, specs):
    """The ``end`` key (phase 7 stage A): offers, lapses, clocks, the quiet count and the trajectory."""
    by = lambda: {s: 0 for s in STRATS}
    nats = [n.id for n in gm.nations]
    last = turns[-1]["state"]
    e = {"collapse": last.get("collapse") is not None, "peace": last.get("quiet_turns") is not None,
         "offered": {"peace": by(), "surrender": by()}, "first_offer": {"peace": None, "surrender": None},
         "lapsed": {"peace": 0, "surrender": 0}, "agreed": None, "clock_turns": by(), "clock_first": None,
         "clock_max": 0, "clock_resets": 0, "clocks_at_end": dict(last.get("collapse") or {}),
         "quiet_max": 0, "quiet_at_end": last.get("quiet_turns") or 0, "regions": [], "captures": []}
    for t in turns[1:]:
        turn = t["turn"]
        owners = [v["owner"] for v in t["state"]["regions"].values()]
        e["regions"].append([owners.count(n) for n in nats])
        e["captures"].append(sum(ev["type"] == "capture" for ev in t["record"]["events"]))
        for ev in t["record"]["events"]:
            k, n = ev["type"], ev.get("nation")
            if k == "peace_offered":
                e["offered"][ev["kind"]][specs[n]] += 1
                if e["first_offer"][ev["kind"]] is None: e["first_offer"][ev["kind"]] = turn
            elif k == "peace_lapsed": e["lapsed"][ev["kind"]] += 1
            elif k == "peace_agreed": e["agreed"] = ev["kind"]
            elif k == "collapse_clock":
                if ev["turns"] > 0:
                    e["clock_turns"][specs[n]] += 1
                    e["clock_max"] = max(e["clock_max"], ev["turns"])
                    if e["clock_first"] is None: e["clock_first"] = turn
                else:
                    e["clock_resets"] += 1
        e["quiet_max"] = max(e["quiet_max"], t["state"].get("quiet_turns") or 0)
    return e


def designs(gm, catalog, turns, specs):
    """The ``des`` key (phase 7 stage B): designs made, built, fielded, fought and seen."""
    by = lambda: {s: 0 for s in STRATS}
    nats = [n.id for n in gm.nations]
    foe = {nats[0]: nats[1], nats[1]: nats[0]}
    side = {nats[0]: "A", nats[1]: "B"}
    last = turns[-1]["state"]
    d = {"on": any((v.get("designs") is not None) for v in last["nations"].values()),
         "made": by(), "retired": by(), "made_turn": [], "land_builds": by(), "design_builds": by(),
         "units_built": by(), "strength": {s: [0.0, 0.0] for s in STRATS}, "battles": 0,
         "battles_won": 0, "destroyed": by(), "seen": []}
    if not d["on"]:
        return d
    owner = {}                                 # design id -> nation
    made = {}                                  # design id -> turn made
    seen = {}                                  # design id -> first turn its unit was seen by the foe
    fog = any(t.get("beliefs") for t in turns[1:])
    ships = set(catalog.ships)
    for i in range(1, len(turns)):
        prev, t = turns[i - 1]["state"], turns[i]
        st, turn = t["state"], t["turn"]
        for n, v in st["nations"].items():
            for did in v.get("designs") or {}:
                owner[did] = n
        type0 = {u["id"]: u["type"] for u in prev["units"]}
        for e in t["record"]["events"]:
            k, n = e["type"], e.get("nation")
            if k == "design_made":
                d["made"][specs[n]] += 1; d["made_turn"].append([side[n], turn]); made[e["design"]] = turn
                owner[e["design"]] = n
            elif k == "design_retired": d["retired"][specs[n]] += 1
            elif k == "build_started":
                ut = e["unit_type"]
                if ut in owner or ut in (st["nations"][n].get("designs") or {}):
                    d["land_builds"][specs[n]] += 1; d["design_builds"][specs[n]] += 1
                elif ut not in ships:
                    d["land_builds"][specs[n]] += 1
            elif k == "unit_built":
                if e.get("unit_type") in owner: d["units_built"][specs[n]] += 1
            elif k == "battle":
                att = [u for u in e.get("attacker_units", []) if type0.get(u) in owner]
                dfn = [u for u in e.get("defender_units", []) if type0.get(u) in owner]
                if att or dfn:
                    d["battles"] += 1
                    won = e.get("result") == "attacker_won"
                    d["battles_won"] += (bool(att) and won) + (bool(dfn) and not won)
            elif k == "unit_destroyed":
                if type0.get(e.get("unit")) in owner: d["destroyed"][specs[e["nation"]]] += 1
        for u in st["units"]:
            s = d["strength"][specs[u["nation"]]]
            s[1] += u["strength"]
            if u["type"] in owner: s[0] += u["strength"]
        if fog:
            for n, b in (t.get("beliefs") or {}).items():
                for eu in (b or {}).get("enemy_units") or []:
                    ty = eu.get("type")
                    if eu.get("seen_turn") == turn and owner.get(ty) == foe.get(n) and ty not in seen:
                        seen[ty] = turn
    for did in sorted(owner, key=lambda x: (x.rsplit("_d", 1)[0], int(x.rsplit("_d", 1)[1]))):
        mt = made.get(did)
        d["seen"].append([side[owner[did]], did, mt, seen.get(did) if fog else mt])
    return d

