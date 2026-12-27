"""Water on the battlefield (docs/battle-sea-contracts.md, sections 15.2 and 15.3): how deep it is where, what
it does to those on land, and how a boat finds its way.

The sea lies along one long side, so the nearest dry ground is always about straight inland and the nearest
water straight out: that is how a place on the wrong side of the edge is moved. Every caller asks
``arena.sea is not None`` first, or this module does.
"""

from __future__ import annotations

from .maths import PI, length2, sin_cos
from .model import Arena, World
from .route import TRACKS, Grid, _search

RIM = 25.0                  # metres from the edge of the field that boats keep


def depth(arena: Arena, x: float, y: float) -> float:
    """Metres of water at a place; below 0 on land, and everywhere where there is no sea."""
    return arena.sea["level"] - arena.height(x, y) if arena.sea is not None else -1000.0


def surface(arena: Arena, x: float, y: float) -> float:
    """How high the ground is, or the water over it."""
    ground = arena.height(x, y)
    return ground if arena.sea is None else max(ground, arena.sea["level"])


def _out(arena: Arena) -> float:
    """The way along y that leads out to sea."""
    return -1.0 if arena.sea["side"] == "south" else 1.0


def ashore(arena: Arena, x: float, y: float, wade: float) -> tuple[float, float]:
    """The place itself, or where the water before it is no deeper than ``wade``."""
    if arena.sea is None:
        return x, y
    way, most = _out(arena), arena.sea["level"] - wade
    while arena.height(x, y) < most and 0 < y - 2 * way < arena.size:
        y -= 2 * way
    return x, y


def near(arena: Arena, x: float, y: float, wade: float) -> tuple[float, float]:
    """The place itself, or the nearest one that is no deeper than ``wade``, whichever way that lies."""
    if depth(arena, x, y) <= wade:
        return x, y
    for r in range(1, 41):
        for k in range(16):
            s, c = sin_cos(k * PI / 8)
            px, py = x + r * c, y + r * s
            if 0 < px < arena.size and 0 < py < arena.size and depth(arena, px, py) <= wade:
                return px, py
    return ashore(arena, x, y, wade)


def floats(arena: Arena, x: float, y: float, r: float, need: float) -> bool:
    """Whether the water is at least ``need`` deep at a place and ``r`` metres round it."""
    most, s = arena.sea["level"] - need, 0.7 * r
    return all(arena.height(x + a, y + b) <= most for a, b in (
        (0, 0), (r, 0), (-r, 0), (0, r), (0, -r), (s, s), (s, -s), (-s, s), (-s, -s)))


def afloat(arena: Arena, x: float, y: float, r: float, need: float, by: list | None = None) -> tuple[float, float]:
    """The place itself if a boat floats there, else the nearest such water straight out; and where there is none, as
    behind the islet, the nearest of all. Of water that is about as near, that on the side of a boat which is ``by``."""
    x, y = min(max(x, RIM), arena.size - RIM), min(max(y, RIM), arena.size - RIM)
    way, own = _out(arena), y
    while not floats(arena, x, y, r, need):
        if not RIM <= y + 4 * way <= arena.size - RIM:
            break
        y += 4 * way
    else:
        return x, y
    best, found, count = None, [], int((arena.size - 2 * RIM) / 8)
    for j in range(count + 1):
        for i in range(count + 1):
            px, py = RIM + 8.0 * i, RIM + 8.0 * j
            far = length2(px - x, py - own)
            if (best is None or far < best[0] + (8.0 if by is not None else 0.0)) and floats(arena, px, py, r, need):
                found.append((far, px, py))
                best = found[-1] if best is None or far < best[0] else best
    if best is None:
        return x, own
    if by is not None:
        best = min((spot for spot in found if spot[0] < best[0] + 8.0), key=lambda spot: length2(spot[1] - by[0], spot[2] - by[1]))
    return best[1:]


def lee(arena: Arena, side: str) -> list[float]:
    """Where a boat of a side lies behind the islet, hidden from most of the water on the enemy's side."""
    islet = next(place for place in arena.places if place["kind"] == "islet")
    return [islet["x"] - (100 if side == "a" else -100), islet["y"]]


def shallow(world: World, x: float, y: float) -> float:
    """How much of his pace a man keeps at a place: 1 on land and at the water's edge."""
    return world.catalog["sea"]["men_pace"] if depth(world.arena, x, y) > 0.25 else 1.0


def holds(world: World, x: float, y: float, vx: float, vy: float) -> tuple[float, float]:
    """What the water does to a machine that drives or slides into it, as an acceleration: it holds it back,
    and where it is too deep there is a way only towards the land."""
    arena, rule = world.arena, world.catalog["sea"]
    deep = depth(arena, x, y)
    if deep <= 0:
        return 0.0, 0.0
    hold = -rule["drag"] * min(deep, 2.0)
    ax, ay = hold * vx, hold * vy
    if deep > rule["wade"] + 0.2:
        ay -= _out(arena) * 6.0 * min(1.0, deep - rule["wade"])
    return ax, ay


class SeaGrid(Grid):
    """The route finder's grid for boats that need ``need`` metres of water."""

    def __init__(self, arena: Arena, need: float):
        super().__init__(arena, TRACKS)
        self.most = arena.sea["level"] - need
        self.houses, self.hinders, self.woods = [], [], []

    def cost(self, ax, ay, bx, by) -> float | None:
        far = length2(bx - ax, by - ay)
        pieces = int(far / 8) + 1
        for k in range(pieces + 1):
            if self.arena.height(ax + (bx - ax) * k / pieces, ay + (by - ay) * k / pieces) > self.most:
                return None
        return far


def lane(world: World, need: float) -> SeaGrid:
    name = f"grid of boats {need:.2f}"
    held = world.physics.get(name)
    if held is None or held.arena is not world.arena:
        held = world.physics[name] = SeaGrid(world.arena, need)
    return held


def find(world: World, start, goal, need: float, standing=()) -> list[list[float]]:
    """The points a boat goes through from ``start`` to ``goal``, as ``route.find``."""
    return _search(lane(world, need), start, goal, standing)
