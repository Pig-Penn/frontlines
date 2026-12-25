"""Anti-aircraft guns laid on planes (docs/battle-air-contracts.md section 14.8). ``engage`` is what the
crew of such a gun does before it looks at anything on the ground. Its note is ``Machine.mind["sky"]``:
``at`` (the plane), ``since``, ``wrong`` (how far off it judges the lead, the lay to the left and upwards),
and ``until`` when.
"""

from __future__ import annotations

from .air import fired_down
from .damage import can_shoot
from .maths import add, atan2, axes, length2, norm, scale, sin_cos, sub, to_body, to_world, wrap
from .model import FIGHTING


def engage(crew, gunner: float) -> bool:
    """Lay on a plane and fire at it. False if there is none to fire at. ``crew`` is ``crew._Crew``."""
    from .physics import muzzle
    world, m, rule = crew.world, crew.m, crew.world.catalog["air"]["flak"]
    root, note = add(m.pos, to_world(crew.frame, crew.spec.turret_at)), m.mind.get("sky")
    uid = _choose(crew, root, rule, note) if gunner > 0 and can_shoot(m) and m.order.get("fire", "free") != "hold" else None
    if uid is None:
        m.mind.pop("sky", None)
        return False
    if note is None or note["at"] != uid:
        note = m.mind["sky"] = {"at": uid, "since": crew.t, "until": -1.0, "wrong": []}
    if crew.t >= note["until"]:
        note["wrong"] = [rule["lead_error"] * _draw(crew.rng), rule["lay_error"] * _draw(crew.rng), rule["lay_error"] * _draw(crew.rng)]
        note["until"] = crew.t + rule["afresh_s"]
    m.mind.pop("aim", None)
    m.mind.pop("men", None)
    plane = world.planes[uid]
    m.want_turret, m.want_gun, _ = _solve(crew, root, plane, note["wrong"], 0.1)
    m.want_turret -= m.spin[2] * 0.1
    way = _solve(crew, root, plane, note["wrong"], 0.0)[2]
    if m.loaded is None or (crew.t - note["since"]) * gunner < rule["react_s"]:
        return True
    barrel = muzzle(world, m)[1]
    if norm(sub(barrel, way)) < rule["off"] and not blind(crew.spec, m.turret, m.gun) \
            and not crew.friend_near(root, add(root, scale(way, 200))):
        if m.loaded != "he" and m.ammo["he"] > 0:
            crew.unload("he")
            return True
        before = fired_down(m)
        crew.fire(m.loaded, barrel, crew.spec.gun["spread"], uid)
        m.mind["up"] = [m.fired_at, before]
        m.mind["shots"].pop(str(world.next_shell - 1))      # nobody corrects by where these come down
        if m.ammo["he"] > 0:
            m.mind["next"] = "he"
    return True


def blind(spec, turret: float, gun: float) -> bool:
    """Whether the machine's own cab is before the gun."""
    low = spec.hull.get("blind")
    return low is not None and gun < low[0] and abs(wrap(turret)) < low[1]


def _choose(crew, root: list, rule: dict, note: dict | None) -> str | None:
    """The plane it sees that is nearest, the one it is on first."""
    m, best = crew.m, None
    for uid, entry in crew.world.sky[m.side].items():
        plane = crew.world.planes[uid]
        if plane.status != FIGHTING or m.id not in entry["by"]:
            continue
        to = sub(plane.pos, root)
        far = norm(to)
        if far > rule["reach"] or atan2(to[2], length2(to[0], to[1])) > crew.spec.turret["elevation"][1]:
            continue
        far *= 0.6 if note is not None and note["at"] == uid else 1.0
        if best is None or far < best[0]:
            best = (far, uid)
    return None if best is None else best[1]


def _solve(crew, root: list, plane, wrong: list, ahead: float) -> tuple[float, float, list]:
    """The turret and gun angles that send a shell to where the plane will be ``ahead`` seconds from
    now and its flight, and that way in the world."""
    from .crew import flight
    lead, left, high = wrong
    at, time, drop = add(plane.pos, scale(plane.vel, ahead)), 0.0, 0.0
    for _ in range(3):
        far = norm(sub(add(at, scale(plane.vel, time)), root))
        time, drop = flight(crew.spec.gun, "he", far, crew.gravity)
    d = sub(add(at, scale(plane.vel, time * (1 + lead))), root)
    d = [d[0] - d[1] * left, d[1] + d[0] * left, d[2] + drop + norm(d) * high]
    frame = axes(crew.m.rot)
    x, y, z = to_body(frame, d)
    turret, gun = atan2(y, x), atan2(z, length2(x, y))
    (s, c), (up, flat) = sin_cos(turret), sin_cos(gun)
    return turret, gun, to_world(frame, (c * flat, s * flat, up))


def _draw(rng) -> float:
    """As in ``crew``: bell-shaped, with a standard deviation of 1."""
    return rng.uniform(-1, 1) + rng.uniform(-1, 1) + rng.uniform(-1, 1)
