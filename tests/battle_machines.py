"""Scripted commanders who are offered no squads, for tests that look at machines alone."""

from frontlines.battle.commanders import ScriptedCommander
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
