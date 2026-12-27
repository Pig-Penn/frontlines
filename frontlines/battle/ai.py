"""An AI commander: a model asked through the war game's leaders
(docs/battle-contracts.md section 11).

``build`` and ``command`` return the model's answer as it came, or None when it
gave none that can be used; ``log`` then says what the asking took. Neither ever
raises for anything a model or its server does. ``ModelBattalion`` does the same in a larger battle, where the
answers have tasks for companies (section 16.5).
"""

from __future__ import annotations

import json
import logging

from ..leaders.base import make_leader
from ..runner import json_safe
from . import briefing, briefing_large
from .companies import staffed
from .model import FIGHTING, Arena, Force, View
from .orders import build_schema, orders_schema
from .parts import check_force

log = logging.getLogger(__name__)

BUILD_CALLS = 3             # the first and two corrections
LOCAL_DEADLINE_S, DEADLINE_S = 300.0, 120.0
LOCAL_TOKENS, LOCAL_TOKENS_THINKING = 2500, 6000        # what a local model may write in one answer
_LIMITS = ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems")


def default_deadline(specs: dict[str, dict]) -> float:
    local = any(isinstance(spec, dict) and spec.get("kind") == "ollama" for spec in specs.values())
    return LOCAL_DEADLINE_S if local else DEADLINE_S


def without_limits(schema: object) -> object:
    """A schema as Claude's API takes it: it refuses limits on numbers and on
    the length of lists. The checks of the build and the orders hold them."""
    if isinstance(schema, dict):
        return {key: without_limits(value) for key, value in schema.items() if key not in _LIMITS}
    return [without_limits(value) for value in schema] if isinstance(schema, list) else schema


class ModelCommander:
    def __init__(self, spec: dict, side: str, deadline_s: float | None = None, leader=None):
        """``leader`` is for tests. Raises ValueError for a model that cannot play."""
        self.kind, self.side = spec["kind"], side
        self.deadline_s = float(deadline_s if deadline_s is not None else default_deadline({side: spec}))
        if leader is None:
            if self.kind == "ollama" and "max_output_tokens" not in spec:
                spec = {**spec, "max_output_tokens": LOCAL_TOKENS_THINKING if spec.get("think") else LOCAL_TOKENS}
            leader = make_leader(spec, side, 0)
        self.leader = leader
        self.log: dict | None = None
        self.allowance: float | None = None     # dollars a build may still use

    # -- asking

    def _start(self) -> None:
        self.log = {"missed": None, "calls": 0, "latency_s": 0.0, "cost_usd": 0.0, "usage": {}}

    def skip(self, reason: str, build: bool = False) -> None:
        """Not asked, and why."""
        self._start()
        self.log["missed"] = reason
        if build:
            self.log["attempts"] = []

    def _ask(self, rules: str, situation: str, schema: dict) -> tuple[dict | None, str | None]:
        """One call: the answer or None, and why there is none."""
        if self.kind == "claude":
            schema = without_limits(schema)
        note = self.log
        note["calls"] += 1
        result = self.leader.take_turn(briefing.Prompt(rules, situation, schema), self.deadline_s)
        note["latency_s"] = round(note["latency_s"] + float(result.latency_s), 2)
        note["cost_usd"] = round(note["cost_usd"] + float(result.cost_usd), 8)
        for name, count in result.usage.items():
            note["usage"][name] = note["usage"].get(name, 0) + count
        if isinstance(result.orders, dict):
            return json_safe(result.orders), None
        return None, str(result.miss_reason or "no answer")[:200]

    # -- the build

    def build(self, catalog: dict, arena: Arena, side: str) -> dict | None:
        self._start()
        self.log["attempts"] = attempts = []
        best, most, tried, said, missed = None, -1, None, "", None
        named = catalog["budget"] + 1           # the cheapest force it was told would fit
        for _ in range(BUILD_CALLS):
            if attempts and self.allowance is not None and self.log["cost_usd"] >= self.allowance:
                missed = "cost limit reached"
                break
            try:
                raw, missed = self._ask(briefing.build_rules(catalog, arena),
                                        briefing.build_text(catalog, arena, side, tried, said, missed),
                                        build_schema(catalog, arena, fitted=self.kind != "claude", side=side))
            except Exception as exc:            # a bug here must not cost anybody the battle
                log.exception("the build of side %s failed", side)
                raw, missed = None, f"error: {type(exc).__name__}"
            if raw is None:
                attempts.append({"raw": None, "missed": missed, "rejections": []})
                continue
            tried, said = check_force(catalog, arena, side, raw), json.dumps(raw, ensure_ascii=False)
            attempts.append({"raw": raw, "missed": None, "rejections": tried.rejections})
            worth = 0 if briefing.is_standard(tried) else briefing.spent(tried)
            cut = briefing.force_cut(catalog, tried) if worth else None
            if cut is not None:                 # it lost a whole design: a force it was offered instead, now or before, counts for more
                named = min(named, cut[0])
                worth = max(1, min(worth, named - 1))
            if worth >= most:
                best, most = raw, worth
            if not again(catalog, tried):
                break
        self.log["missed"] = missed if best is None else None
        return best

    # -- the orders

    def command(self, view: View) -> dict | None:
        self._start()
        try:
            squads = [s for s in view.squads if s.status == FIGHTING]
            units = [u.id for u in [*view.machines, *squads] if u.status == FIGHTING]
            targets = [uid for uid, e in view.known.items() if e["status"] == FIGHTING]
            fixed = [m.id for m in view.machines if view.specs[m.spec[2:]].fixed]
            light = [s.id for s in squads if not briefing.bites(view.catalog, s, view.squad_specs[s.spec[2:]])]
            soft = [uid for uid in targets if briefing.is_soft(view.known[uid]["hull"])]
            planes = [p for p in view.planes if briefing.flies_on(p)]
            # Claude's server works a new schema out first, so it gets one for all rounds
            schema = orders_schema(None, None, view.arena, planes=[p.id for p in view.planes]) if self.kind == "claude" \
                else orders_schema(units, targets, view.arena, fitted=True, fixed=fixed, light=light, soft=soft,
                                   squads=[s.id for s in squads], planes=[p.id for p in planes],
                                   strikers=[p.id for p in planes if view.plane_specs[p.spec[2:]].kind["gun"] is not None])
            raw, missed = self._ask(briefing.orders_rules(view.catalog, view.arena), briefing.orders_text(view),
                                    schema)
        except Exception as exc:
            log.exception("the orders of side %s failed", self.side)
            raw, missed = None, f"error: {type(exc).__name__}"
        self.log["missed"] = missed
        return raw


class ModelBattalion(ModelCommander):
    """Leads the companies of a side in a larger battle."""

    def build(self, catalog: dict, arena: Arena, side: str) -> dict | None:
        self._start()
        self.log["attempts"] = attempts = []
        best, fewest, tried, missed = None, None, None, None
        for _ in range(BUILD_CALLS):
            if attempts and self.allowance is not None and self.log["cost_usd"] >= self.allowance:
                missed = "cost limit reached"
                break
            try:
                raw, missed = self._ask(briefing_large.build_rules(catalog, arena), briefing_large.build_text(
                    catalog, arena, side, *((json.dumps(tried[0], ensure_ascii=False), tried[1]) if tried else ("", None)), missed),
                    briefing_large.build_schema(catalog, arena))
                rejections = [] if raw is None else staffed(catalog, arena, side, raw).rejections
            except Exception as exc:            # a bug here must not cost anybody the battle
                log.exception("the build of side %s failed", side)
                raw, missed, rejections = None, f"error: {type(exc).__name__}", []
            attempts.append({"raw": raw, "missed": missed, "rejections": rejections})
            if raw is None:
                continue
            tried = raw, rejections
            if fewest is None or len(rejections) <= fewest:
                best, fewest = raw, len(rejections)
            if not rejections:
                break
        self.log["missed"] = missed if best is None else None
        return best

    def command(self, view: View) -> dict | None:
        self._start()
        try:
            # one schema for all rounds, as in a usual battle
            numbers = list(range(1, len(view.tasks) + 1)) if self.kind == "claude" else briefing_large.alive_companies(view)
            raw, missed = self._ask(briefing_large.orders_rules(view.catalog, view.arena), briefing_large.orders_text(view),
                                    briefing_large.orders_schema(view.arena, numbers))
        except Exception as exc:
            log.exception("the orders of side %s failed", self.side)
            raw, missed = None, f"error: {type(exc).__name__}"
        self.log["missed"] = missed
        return raw


def again(catalog: dict, force: Force) -> bool:
    """Whether a build is worth another call: machines had no usable design, or
    much of the budget lies unused, or a whole design of its list did not fit. One design too many, a start place that was
    moved, or the last of several machines there was no money left for is not worth it."""
    if any(r["path"].startswith("force") and r["path"].endswith(".design") for r in force.rejections) \
            or briefing.is_standard(force) or briefing.force_cut(catalog, force) is not None:
        return True
    return len(force.machines) + len(force.squads) + len(force.planes) < catalog["max_machines"] \
        and catalog["budget"] - briefing.spent(force) > briefing.UNSPENT
