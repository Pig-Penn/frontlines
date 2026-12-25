"""How a plane flies (docs/battle-air-contracts.md section 14.3).

A plane is a point that flies where its nose points. ``fly`` moves it by one tick towards
``Plane.aim``, the way its pilot wants to go: it rolls until its lift points there, and
pulls. What it can do is in its ``kind``: ``top`` speed, ``stall``, ``g``, ``roll``, ``push``.
"""

from __future__ import annotations

from math import sqrt

from .maths import add, atan2, cross, dot, norm, quat_unit, scale, sin_cos, unit, wrap
from .model import FIGHTING, Plane, World
from .water import surface

BANK_LEAST = 3.0            # m/s²: with less lift than this either way there is little to turn with, and it levels its wings


def power(world: World, plane: Plane) -> float:
    state = plane.parts["engine"]
    return 0.0 if state == "out" or plane.status != FIGHTING else 0.5 if state == "damaged" else 1.0


def most_g(world: World, plane: Plane, kind: dict, speed: float) -> float:
    """How hard it can pull now, in m/s²."""
    most = kind["g"] * (0.65 if "damaged" in (plane.parts["wing_l"], plane.parts["wing_r"]) else 1.0)
    share = speed / kind["stall"]
    return world.catalog["physics"]["gravity"] * min(most, share * share)


def fly(world: World, plane: Plane, dt: float) -> None:
    kind, rule = world.plane_specs[plane.spec].kind, world.catalog["air"]["flight"]
    g = world.catalog["physics"]["gravity"]
    speed = max(norm(plane.vel), 1.0)
    ahead = scale(plane.vel, 1 / speed)
    left = _left(ahead)
    up = cross(ahead, left)
    most = most_g(world, plane, kind, speed)
    if plane.status == FIGHTING and plane.parts["control"] != "out":
        # what would bring it onto its new way in ``follow_s``, and hold it there against its weight
        along = dot(plane.aim, ahead)
        need = [(a - along * u) * speed / rule["follow_s"] for a, u in zip(plane.aim, ahead)]
        if along < 0.2:                 # it is behind him: round to it, level
            round_ = 0.8 * most if dot(plane.aim, left) >= 0 else -0.8 * most
            level = (max(-0.2, min(0.2, plane.aim[2])) - ahead[2]) * speed / rule["follow_s"]
            need = [left[0] * round_, left[1] * round_, max(-0.5 * g, min(g, level))]
        need[2] += g
        side, lift = dot(need, left), dot(need, up)
        # pushing down, the lift points the other way, and so does the bank
        want = atan2(-side * max(-1.0, min(1.0, lift / BANK_LEAST)), max(abs(lift), BANK_LEAST))
        roll = kind["roll"] * (0.4 if plane.parts["control"] == "damaged" else 1.0) * dt
    else:                               # nobody holds it: it rolls over the side that is hurt
        want = plane.bank + (1.0 if plane.parts["wing_r"] == "out" or plane.parts["wing_l"] != "out" else -1.0)
        roll, side, lift = 0.5 * kind["roll"] * dt, 0.0, 0.35 * g
    gap = wrap(want - plane.bank)
    plane.bank = wrap(plane.bank + (gap if -roll <= gap <= roll else roll if gap > 0 else -roll))
    s, c = sin_cos(plane.bank)
    over = add(scale(up, c), scale(left, -s))           # where the lift goes
    pull = lift * c - side * s
    pull = max(-rule["push_down"] * g, min(most, pull))
    drag = kind["push"] * (speed / kind["top"]) * (speed / kind["top"]) + rule["lift_drag"] * (pull / g) * (pull / g)
    forward = kind["push"] * plane.push * power(world, plane) - drag
    for i in range(3):
        plane.vel[i] += (ahead[i] * forward + over[i] * pull) * dt
    plane.vel[2] -= g * dt
    for i in range(3):
        plane.pos[i] += plane.vel[i] * dt


def _left(ahead) -> list[float]:
    flat = sqrt(ahead[0] * ahead[0] + ahead[1] * ahead[1])
    return [-ahead[1] / flat, ahead[0] / flat, 0.0] if flat > 1e-6 else [0.0, 1.0, 0.0]


def frame(plane: Plane) -> tuple[list, list, list]:
    """The plane's axes in the world: forward, left and up."""
    ahead = unit(plane.vel)
    left = _left(ahead)
    s, c = sin_cos(plane.bank)
    up = cross(ahead, left)
    return ahead, add(scale(left, c), scale(up, s)), add(scale(up, c), scale(left, -s))


def turned(plane: Plane) -> list[float]:
    """The same as a quaternion."""
    f, l, u = frame(plane)
    four = (1 + f[0] + l[1] + u[2], 1 + f[0] - l[1] - u[2], 1 - f[0] + l[1] - u[2], 1 - f[0] - l[1] + u[2])
    k = max(range(4), key=lambda i: four[i])
    big = 2 * sqrt(four[k])                             # four times the greatest of the four numbers
    a, b, c = l[2] - u[1], u[0] - f[2], f[1] - l[0]
    d, e, g = l[0] + f[1], u[0] + f[2], u[1] + l[2]
    return quat_unit(([big / 4, a / big, b / big, c / big], [a / big, big / 4, d / big, e / big],
                      [b / big, d / big, big / 4, g / big], [c / big, e / big, g / big, big / 4])[k])


def ground_below(world: World, x: float, y: float) -> float:
    """How high the ground and the trees on it are, and a house near by."""
    rule, arena = world.catalog["air"]["flight"], world.arena
    top = surface(arena, x, y)
    if 0 < x < arena.size and 0 < y < arena.size:
        if arena.in_wood(x, y):
            return top + rule["wood"]
        for house in arena.houses:
            dx, dy = x - house["x"], y - house["y"]
            if dx * dx + dy * dy < 400:
                return top + rule["house"]
    return top


def must_pull_out(world: World, plane: Plane) -> bool:
    """Whether levelling out now takes nearly all the height that is left."""
    kind, rule = world.plane_specs[plane.spec].kind, world.catalog["air"]["flight"]
    vx, vy, vz = plane.vel
    speed = max(norm(plane.vel), 1.0)
    floor = -1e9
    for k in range(1, 6):
        t = rule["look_s"] * k / 5
        floor = max(floor, ground_below(world, plane.pos[0] + vx * t, plane.pos[1] + vy * t))
    down = max(0.0, -vz / speed)
    room = 0.75 * most_g(world, plane, kind, speed) - world.catalog["physics"]["gravity"]
    curve = speed * speed / max(room, 2.0) * (1 - sqrt(1 - down * down))
    late = (rule["react_s"] + 0.7 * abs(plane.bank) / kind["roll"]) * max(0.0, -vz)
    return plane.pos[2] - curve - late < floor + rule["clear"]
