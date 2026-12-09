"""Extra arms for play.py. One-sided arms act on map side A (ardenia, first) or B (second).

Stage B rule switches (contracts 16.9), each by data or a module function, so a navy game with all
four off is stage A's: noisl (mapgen.island_count 0), noinc (port income 0), nobomb (no ship has
bombard), nonaval (no naval field, no ship with requires), stagea (all four). Settings arms change the
game's settings instead of the rules: date=YYYY (start date), regions=N, nofog (and no memory), notech.
"""
import dataclasses

STAGE_B = ("noisl", "noinc", "nobomb", "nonaval")
def _side(p): return "A" if p.b.static["nation"]["id"] == _first(p) else "B"
def _first(p): return min(p.me, p.enemy)        # ardenia < valmark: the map's first nation
def apply(k, v, S, edits, cfg):
    """Patch for one arm part: S is leaders.scripted, edits a list of catalog-dict editors, cfg the
    game settings play.py uses (regions, start, fog, tech)."""
    P = S._Planner
    if k == "nolandside":            # this side never lands; the other plays as shipped
        init = P.__init__
        def new(self, briefing, style, strategy, *a, **kw):
            init(self, briefing, style, strategy, *a, **kw)
            me, en = briefing.static["nation"]["id"], briefing.static["enemy"]["id"]
            if ("A" if me < en else "B") == v:          # set on this planner only: leaders run in two threads
                self.sea_style = dataclasses.replace(self.sea_style, lands=False)
        P.__init__ = new
    elif k == "blindside":           # this side neither watches its coast nor repels landings
        for name, dead in (("_sea_garrison", 0), ("_landed_near", []), ("_repel", set())):
            old = getattr(P, name)
            def new(self, *a, _old=old, _dead=dead):
                return (type(_dead)() if not isinstance(_dead, int) else _dead) if _side(self) == v else _old(self, *a)
            setattr(P, name, new)
    elif k == "noscout":             # lands without having seen the beach
        pass
    elif k == "nostart":             # no starting ships
        edits.append(lambda c: [t.__setitem__("starting", 0) for t in c["ships"].values()])
    elif k == "garrison":            # aggressor and balanced keep at least v units in the capital
        n = int(v)
        for st in ("aggressor", "balanced"):
            S.STYLES[st] = dataclasses.replace(S.STYLES[st], garrison=n, garrison_threatened=max(n, S.STYLES[st].garrison_threatened))
    elif k == "fromturn":            # a rule: no assault landing is ordered before turn v (first possible result turn v)
        n = int(v); old = P._plan_landing
        P._plan_landing = lambda self, free: set() if self.b.turn < n else old(self, free)
    elif k == "capring":             # a rule: no landing within v steps of the enemy capital
        n = int(v); old = P._beach_value
        P._beach_value = lambda self, t: 0.0 if self.dist_enemy_capital.get(t, 99) <= n else old(self, t)
    elif k == "seafloor":            # the recommended edit itself: a floor in _sea_garrison, navy only, not the turtle
        n = int(v); oldg = P._sea_garrison
        P._sea_garrison = lambda self: max(oldg(self), n if self.sea_style.lands else 0)
    elif k == "tired":               # a rule: units that landed on enemy land hold the next turn (leaders are not told)
        import frontlines.engine.resolve as R
        from frontlines.model import UnitOrder
        old = R.run_movement_phase; tired = set(); last = [0]
        def phase(state, *a, landings=None, **kw):
            if state.turn == 0 or state.turn < last[0]: tired.clear()
            last[0] = state.turn
            for u in tired:
                if u in state.units: state.units[u].order = UnitOrder("hold")
            tired.clear()
            tired.update(u for u, t in (landings or {}).items() if state.owners[t] != state.units[u].nation)
            return old(state, *a, landings=landings, **kw)
        R.run_movement_phase = phase
    elif k == "nobuyside":           # this side never buys ships
        old = P._buy_ship
        P._buy_ship = lambda self, *a: None if _side(self) == v else old(self, *a)
    elif k == "bbside":              # this side buys battleships as its warships, with all its points if it must
        oldw, olde = P._wanted_ships, P._early_ship
        def want(self, have):
            r = oldw(self, have)
            if _side(self) != v: return r
            if any(self.ship_types[t].get("carries") for t in r): return r
            return ["battleship"] if sum(h == "battleship" for h in have) < 1 else []
        def early(self, points, men, oil, steel):
            if _side(self) != v: return olde(self, points, men, oil, steel)
            if (not self.sea_style.lands or len(self.units) < S.EARLY_SHIP_ARMY or not self._advantage(1.0)
                    or len(self._ships_owned()) > len(self.my_ships)): return None
            return self._buy_ship(points, men, oil, steel)
        P._wanted_ships, P._early_ship = want, early
    elif k == "ddside":              # control for bbside: this side buys 3 destroyers more, same timing rule
        oldw, olde = P._wanted_ships, P._early_ship
        def want(self, have):
            r = oldw(self, have)
            if _side(self) != v: return r
            if any(self.ship_types[t].get("carries") for t in r): return r
            return ["destroyer"] if sum(h == "destroyer" for h in have) < 5 else []
        def early(self, points, men, oil, steel):
            if _side(self) != v: return olde(self, points, men, oil, steel)
            if (not self.sea_style.lands or len(self.units) < S.EARLY_SHIP_ARMY or not self._advantage(1.0)
                    or len(self._ships_owned()) > len(self.my_ships)): return None
            return self._buy_ship(points, men, oil, steel)
        P._wanted_ships, P._early_ship = want, early
    elif k in STAGE_B or k == "stagea":
        parts = STAGE_B if k == "stagea" else (k,)
        if "noisl" in parts:
            import frontlines.mapgen as MG
            MG.island_count = lambda n: 0
        if "noinc" in parts:
            edits.append(lambda c: [b.pop("income", None) for b in c["buildings"].values()])
        if "nobomb" in parts:
            edits.append(lambda c: [t.pop("bombard", None) for t in c["ships"].values()])
        if "nonaval" in parts:
            def drop(c):
                c.get("tech", {}).get("fields", {}).pop("naval", None)
                for t in [t for t, x in c["ships"].items() if x.get("requires")]:
                    c["ships"].pop(t)
            edits.append(drop)
    elif k == "tp":                  # tp=balanced-1 adds ("naval", 1) last to that strategy's plan
        st, w = v.split("-")
        S.TECH_PLANS[st] = tuple(S.TECH_PLANS[st]) + (("naval", int(w)),)
    elif k == "navalfirst":          # navalfirst=W: aggressor and balanced research naval first, weight W
        for st in ("aggressor", "balanced"):
            rest = tuple(x for x in S.TECH_PLANS[st] if x[0] != "naval")
            S.TECH_PLANS[st] = (("naval", int(v or 3)),) + rest
    elif k == "date": cfg["start"] = f"{int(v)}-01"
    elif k == "regions": cfg["regions"] = int(v)
    elif k == "nofog": cfg["fog"] = False
    elif k == "notech": cfg["tech"] = False
    else: raise SystemExit("unknown arm part " + k)
