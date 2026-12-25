"""Puts field works on a battlefield (docs/battle-works-contracts.md, section 13.2).

``dig(arena, catalog)`` fills ``Arena.works`` and changes nothing else. It draws from a stream of its
own, ``battle:works``, so the ground, woods, houses and names of a seed are the same with and without
works. The hill gets a trench, sandbags, and to its west and its east a bunker and a row of obstacles; each side
the same list in its own half; on a coast its beach has sandbags and wire too. What finds no room on one side is left out on the other.
"""

from __future__ import annotations

from dataclasses import replace

from ..model import rng_for
from .arena import SIZE, _in_house, _route_costs, _slope_at
from .maths import PI, atan2, length2, sin_cos, wrap
from .model import Arena

WORD = {"wall": "sandbags", "trench": "trench", "bunker": "bunker", "wire": "wire", "hedgehogs": "hedgehogs", "teeth": "teeth"}
STEEP = {"wall": 0.3, "trench": 0.25, "bunker": 0.2, "wire": 0.32, "hedgehogs": 0.32, "teeth": 0.32}      # rise over run
KIT = ("bunker", "trench", "wall", "row")   # what each side has in its half; wire goes with the first two
FAR = (265.0, 430.0)        # metres from its own edge
PITS = 2
FRONT = 27.0                # metres from a trench or bunker to the wire before it
TRIES = 6


class _Digger:
    def __init__(self, arena: Arena, rule: dict, rng):
        self.arena, self.rule, self.rng = arena, rule, rng
        self.works: list[dict] = []

    # -- shapes

    def parts(self, kind: str, x: float, y: float, heading: float, turn: float = 0.0) -> list[list[float]]:
        """The parts of a work with its middle at (x, y): trenches zigzag, walls turn by ``turn``
        from part to part so that their ends lie back, obstacles stand in a row."""
        rule = self.rule[kind]
        count, long = int(rule["count"]), rule["size"][1]
        if "apart" in rule:
            s, c = sin_cos(heading)
            out = []
            for k in range(count):
                left = (k - (count - 1) / 2) * rule["apart"]
                own = heading + (self.rng.uniform(-0.6, 0.6) if kind == "hedgehogs" else 0.0)
                out.append([x - left * s, y + left * c, own])
            return out
        bend = rule.get("bend", 0) * PI / 180
        middle, made = (count - 1) // 2, {}
        for step in (1, -1):
            px, py, k = x, y, middle
            while 0 <= k < count:
                own = heading + turn * (k - middle) + (bend if (k - middle) % 2 else -bend)
                s, c = sin_cos(own)
                if k != middle:
                    px, py = px - step * long / 2 * s, py + step * long / 2 * c
                made[k] = [px, py, own]
                px, py = px - step * long / 2 * s, py + step * long / 2 * c
                k += step
        return [made[k] for k in range(count)]

    def pit(self, x: float, y: float, heading: float) -> list[list[float]]:
        """Two pieces of wall about a gun at (x, y), with a gap for its barrel."""
        s, c = sin_cos(heading)
        half, out = self.rule["wall"]["size"][1] / 2, []
        for side in (-1, 1):
            own = heading + side * 0.6
            left, ahead = -sin_cos(own)[0], sin_cos(own)[1]
            ex, ey = x + 1.9 * c - side * 1.3 * s, y + 1.9 * s + side * 1.3 * c     # its end at the gap
            out.append([ex + side * half * left, ey + side * half * ahead, own])
        return out

    # -- places

    def fits(self, kind: str, parts: list, size: list, mine: bool = False) -> bool:
        arena, r = self.arena, length2(size[0], size[1]) / 2
        for x, y, heading in parts:
            s, c = sin_cos(heading)
            if not (40 < x < SIZE - 40 and 40 < y < SIZE - 40):
                return False
            if not mine and not (250 < x < SIZE - 250):         # the zones are for the forces
                return False
            for left in (-size[1] / 2, 0.0, size[1] / 2):
                px, py = x - left * s, y + left * c
                if arena.sea is not None and arena.height(px, py) < arena.sea["level"] + 0.15:
                    return False
                if _slope_at(arena, px, py) > STEEP[kind] or arena.in_wood(px, py) \
                        or _in_house(arena.houses, px, py, 3.0 + size[0] / 2):
                    return False
            for tx, ty, _ in arena.trees:
                if abs(tx - x) < r + 2 and abs(ty - y) < r + 2:
                    u, v = (tx - x) * c + (ty - y) * s, (ty - y) * c - (tx - x) * s
                    if abs(u) < size[0] / 2 + 1.5 and abs(v) < size[1] / 2 + 1.5:
                        return False
            for work in self.works:
                reach = r + length2(work["size"][0], work["size"][1]) / 2 + 4.0
                if any(length2(x - p[0], y - p[1]) < reach for p in work["parts"]):
                    return False
        return True

    def put(self, kind: str, x: float, y: float, heading: float, turn: float = 0.0, pit: bool = False) -> dict | None:
        """The work at this place, if there is room for all of it."""
        size = [float(v) for v in self.rule[kind]["size"]]
        parts = self.pit(x, y, heading) if pit else self.parts(kind, x, y, heading, turn)
        if not self.fits(kind, parts, size, pit):
            return None
        work = {"id": "", "kind": kind, "name": "", "x": round(x, 2), "y": round(y, 2), "heading": round(wrap(heading), 4),
                "size": size, "parts": [[round(px, 2), round(py, 2), round(wrap(h), 4)] for px, py, h in parts]}
        if pit:
            work["pit"] = True
        self.works.append(work)
        return work

    def anchors(self, side: str) -> list[tuple[float, float]]:
        """Places worth holding in a side's half: on ridges, before houses and woods."""
        arena, way, out = self.arena, 1 if side == "a" else -1, []
        for place in arena.places:
            x, y, kind = place["x"], place["y"], place["kind"]
            if kind == "house":
                x += way * 17.0
            elif kind == "wood":
                x += way * (next(w["r"] for w in arena.woods if w["id"] == place["id"]) + 7.0)
            elif kind != "ridge":
                continue
            far = x if side == "a" else SIZE - x
            if FAR[0] < far < FAR[1] and 230 < y < SIZE - 230:
                out.append((x, y))
        self.rng.shuffle(out)
        return out

    def on_side(self, side: str, what: str) -> bool:
        """One thing of the kit, near a place worth holding if there is room, else in the open."""
        rng, hill = self.rng, self.arena.hill
        spots = []
        for x, y in self.anchors(side) if what != "row" else ():
            spots += [(x + rng.uniform(-9, 9) * k, y + rng.uniform(-12, 12) * k) for k in (0, 1, 2, 3)]
        for _ in range(80):
            far = rng.uniform(*FAR)
            spots.append((far if side == "a" else SIZE - far, rng.uniform(230, SIZE - 230)))
        kind = what if what != "row" else ("hedgehogs", "teeth")[rng.randrange(2)]
        for x, y in spots:
            if any(length2(x - w["x"], y - w["y"]) < 60 for w in self.works):
                continue
            ahead = hill["x"] + (200 if side == "a" else -200)      # past the hill: where they come from
            heading = atan2((hill["y"] + y) / 2 - y, ahead - x) + rng.uniform(-0.12, 0.12)
            before = len(self.works)
            if self.put(kind, x, y, heading, rng.uniform(0.1, 0.35) if kind == "wall" else 0.0) is None:
                continue
            if what in ("bunker", "trench"):
                s, c = sin_cos(heading)
                aside = rng.uniform(-5, 5)
                if self.put("wire", x + FRONT * c - aside * s, y + FRONT * s + aside * c, heading, 0.08) is None:
                    del self.works[before:]                 # it has its wire, or lies elsewhere
                    continue
            return True
        return False

    def on_beach(self, side: str) -> bool:
        """Sandbags at the head of the side's beach, that look out to sea, with wire before them."""
        beach = next(place for place in self.arena.places if place["id"] == f"beach_{side}")
        out = -1 if self.arena.sea["side"] == "south" else 1
        for _ in range(60):
            x, y, before = beach["x"] + self.rng.uniform(-70, 70), beach["y"] - out * self.rng.uniform(12, 24), len(self.works)
            heading = out * PI / 2 + self.rng.uniform(-0.1, 0.1)
            if self.put("wall", x, y, heading, 0.15) is not None and self.put("wire", x, y + 17 * out, heading, 0.08) is not None:
                return True
            del self.works[before:]
        return False

    def on_hill(self) -> None:
        hill, rng = self.arena.hill, self.rng
        up = 1 if rng.random() < 0.5 else -1
        for kind, half in (("trench", up), ("wall", -up)):
            for _ in range(30):
                x, y = hill["x"] + rng.uniform(-8, 8), hill["y"] + half * rng.uniform(16, 0.6 * hill["r"])
                if self.put(kind, x, y, rng.uniform(-0.15, 0.15), 0.0) is not None:
                    break
        for kind, near, to in (("bunker", 0.3, 0.7), (("hedgehogs", "teeth")[rng.randrange(2)], 1.05, 1.45)):
            for _ in range(60):                             # one to either side, looking away from the top, or none
                far, aside, tilt = rng.uniform(near, to) * hill["r"], rng.uniform(-30, 30), rng.uniform(-0.3, 0.3)
                before = len(self.works)
                if self.put(kind, hill["x"] - far, hill["y"] + aside, PI + tilt) is not None \
                        and self.put(kind, hill["x"] + far, hill["y"] - aside, tilt) is not None:
                    break
                del self.works[before:]

    def pits_for(self, side: str) -> int:
        """Gun pits at the front of the start zone."""
        got = 0
        for low in (230.0, 530.0):
            for _ in range(60):
                far, y = self.rng.uniform(185, 226), self.rng.uniform(low, low + 260)
                heading = self.rng.uniform(-0.1, 0.1)
                if self.put("wall", far if side == "a" else SIZE - far, y, heading if side == "a" else PI + heading, pit=True):
                    got += 1
                    break
        return got

    # -- names

    def name(self) -> None:
        count: dict[str, int] = {}
        used = [place["name"].lower() for place in self.arena.places]
        for work in self.works:
            kind = work["kind"]
            count[kind] = count.get(kind, 0) + 1
            work["id"] = f"{kind}{count[kind]}"
            near = min(self.arena.places, key=lambda p: length2(p["x"] - work["x"], p["y"] - work["y"]))
            base = f"{near['name']} {'gun pit' if work.get('pit') else WORD[kind]}"
            name, k = base, 2
            while name.lower() in used:
                name, k = f"{base} {k}", k + 1
            used.append(name.lower())
            work["name"] = name


def _fair(arena: Arena) -> bool:
    """Whether every start line still has its way to the hill, on tracks and on wheels, and neither a much
    longer one. For this, what stops a machine counts as a house."""
    from .works import blocks
    for wheels in (False, True):
        solid = [{"x": x, "y": y, "w": 2 * deep, "d": 2 * long, "heading": atan2(s, c)}
                 for x, y, c, s, deep, long, _ in blocks(arena, wheels, False)]
        costs = _route_costs(replace(arena, houses=arena.houses + solid))
        if costs is None or abs(costs[0] - costs[1]) > 0.2 * min(costs):
            return False
    return True


def dig(arena: Arena, catalog: dict) -> Arena:
    """Put field works on ``arena``. A catalog that knows none leaves it as it is."""
    if "works" not in catalog:
        return arena
    rng = rng_for(arena.seed, 0, "battle:works")
    for _ in range(TRIES):
        digger = _Digger(arena, catalog["works"], rng)
        digger.on_hill()
        for what in KIT:
            kept = list(digger.works)
            sides = ("a", "b") if rng.random() < 0.5 else ("b", "a")
            if not all([digger.on_side(side, what) for side in sides]):
                digger.works = kept
        if arena.sea is not None:
            kept = list(digger.works)
            if not all([digger.on_beach(side) for side in ("a", "b")]):
                digger.works = kept
        kept = list(digger.works)
        if digger.pits_for("a") != PITS or digger.pits_for("b") != PITS:
            digger.works = kept
        digger.name()
        arena.works = digger.works
        if _fair(arena):
            return arena
    arena.works = [work for work in arena.works if work["kind"] not in ("hedgehogs", "teeth")]
    return arena
