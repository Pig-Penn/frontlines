"""Scripted commanders for tests: some who are offered no squads, and one who still brings fixed guns."""

from frontlines.battle.commanders import DESIGNS, ScriptedCommander, _guard_spots, _gun_spots, _plates
from frontlines.battle.parts import without_squads


class Machines(ScriptedCommander):
    """``more``: designs of which it brings one each besides its own."""

    def __init__(self, name, *more):
        super().__init__(name)
        self.more = list(more)

    def build(self, catalog, arena, side):
        made = super().build(without_squads(catalog), arena, side)
        return {**made, "designs": made["designs"] + self.more,
                "force": made["force"] + [{"design": design["name"], "at": "start"} for design in self.more]}


class Guns(ScriptedCommander):
    """``ambusher`` with the force it had until 2026-12-24: three fixed guns (a1 to a3), two tanks (a4, a5), two rifle
    squads and one with rockets. ``alone``: without the squads."""

    def __init__(self, alone=False):
        super().__init__("ambusher")
        self.alone = alone

    def build(self, catalog, arena, side):
        made = super().build(without_squads(catalog) if self.alone else catalog, arena, side)
        guns = _gun_spots(catalog, arena, side, 3)
        gun = {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {"turret": {"front": 20}}}
        tank = {**DESIGNS["ambusher"][1], "armour": _plates((85, 30, 20), (90, 35, 25))}
        tanks = [entry for entry in made["force"] if entry["design"] == tank["name"]]
        force = [{"design": gun["name"], "at": at} for at in guns] + tanks
        if not self.alone and "squads" in catalog:
            force += [{"design": "Rifles", "at": at} for at in _guard_spots(catalog, arena, side, guns, 2)] + made["force"][-1:]
        return {**made, "designs": [gun, tank, *made["designs"][2:]], "force": force}
