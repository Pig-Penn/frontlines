"""Deterministic rule-based leaders, used to test the engine without a model.

A scripted leader reads only its ``Briefing`` dicts (never engine state) and
returns a raw orders object, exactly as a model would, so its orders go
through the same validation. The leader object keeps nothing between turns
(with memory on, its only memory is the ``recon log`` document in the
briefing, see the end of this docstring): the same briefing and seed always
give the same orders. Its plan's randomness comes
from ``model.rng_for(seed, briefing.turn, f"leader:{nation_id}")``; with fog
of war on, its canned message is drawn from a second stream,
``f"leader:{nation_id}:talk"``, so the plan's draws are the same with fog on
or off.

Strategies:

- ``aggressor``: keeps a small capital garrison, attacks adjacent enemy
  regions where it has local superiority (nearest the enemy capital first),
  masses everything else on the border toward the enemy capital, and builds
  an attack-heavy mix.
- ``balanced``: keeps a garrison and one unit in each threatened border
  region, attacks weakly held adjacent regions (drawing attackers from
  several regions for the flanking bonus), reinforces the most threatened
  border regions, builds a mixed force, and pushes toward the enemy capital
  when clearly stronger.
- ``turtle``: holds every border region and its capital, moves reserves to
  the most threatened regions, builds mostly infantry, and attacks only to
  retake regions it started with.

Every turn each unit gets a desired order; only units whose standing order
differs from it are listed, so a unit thrown back from an attack does not
keep attacking unless the plan still wants it to.

Under fog of war (``situation["fog"]``, contracts 7.9) the leader plans with
what it believes instead of the truth:

- Enemy units it sees now (``enemy_units``) are taken as they are.
- Remembered units (``last_seen``) are taken at face value: in the region and
  at the strength they were last seen, however old the sighting (the
  briefing drops sightings older than ``memory_turns``). The leader does not
  guess where they went or how much they recovered.
- An enemy region out of sight with no remembered unit is assumed to hold one
  full-strength infantry (two for the turtle), so the unknown is not treated
  as empty. These assumed units count toward threats and odds, never toward
  the enemy's believed strength.
- The balanced leader's "clearly stronger" test compares its own strength
  with the enemy strength it believes in: seen now plus last seen.
- Recon: flown only with points the builds could not use. That is, only
  when this turn's builds were held back by the unit cap or by full cities,
  not by money (running out of points, or stopping to save up for a unit),
  and the points left after them pay for the mission. Spending leftover
  change on recon while still buying units starved the turtle's builds in
  playtests. Aggressor and balanced target the first region out
  of sight on the route the engine would take from their capital to the
  enemy's; the turtle targets the region out of sight nearest its border
  regions, ties by region id. A region in sight is never a target (a mission
  over it would reveal nothing new), and when nothing qualifies no mission is
  flown. With more than one mission a turn, later targets skip regions an
  earlier mission already covers.
- One canned message per turn, or ``None`` on some turns: the aggressor
  threatens, the balanced leader is terse, the turtle asks for calm.

With fog off none of this runs: the orders are exactly phase 1's, with no
``recon`` or ``message`` key.

Rivers (contracts 9.9). The leader reads them only from the briefing: each
static region's ``river_neighbors`` and the rules ``river_attack_mult`` and
``river_path_cost``. Its estimate of a unit's assault power (and so its odds,
its attacker ranking and the threat it feels) takes the river multiplier when
the unit's region and the target share a river border, and its copy of the
engine's route adds the river path cost. It plans nothing new around rivers.
With no river fields in the briefing every decision is exactly as before.

Memory (phase 3, contracts 8.10). With memory and fog both on, the leader
keeps one document, ``recon log``, and that document is all it remembers: the
leader object itself still holds nothing between turns.

- One line per recon mission, ``T<turn> <region>: <n> enemy units``: the turn
  the mission was flown, its target, and how many enemy units the recon
  report showed in the target and the regions it covered. The line for the
  mission flown on turn T is written on turn T+1, when its report is in the
  briefing. The oldest lines are dropped to stay within ``doc_max_chars``.
- A target whose most recent line within the last 4 turns (mission turn from
  ``turn - 4`` up to the turn before this one) shows 0 enemy units is skipped,
  and the next candidate under the rules above is used; with none left, no
  mission is flown. Only the target named on the line is skipped, not the
  regions around it that the same mission saw.
- The log is read tolerantly: a missing or empty document, or lines the
  leader did not write, are fine; lines it cannot parse are ignored (and kept).
- The leader returns its whole set of documents only when the log changed,
  else ``None``. With memory or fog off it returns no documents and plays
  exactly as before.

Economy (phase 4 stage A, contracts 10.10). Only when ``static["economy"]``
is true; with it off nothing below runs, the orders have no ``construct`` key
and every decision (and random draw) is exactly as before.

- No unit cap: ``unit_cap`` is ``None``, so builds stop only for points, city
  room or men. A unit costs its ``manpower`` from the nation's men; when the
  men cannot pay for the type drawn, the draw is made again among the types
  they can pay for, and builds stop when there are none. Being short of men
  is not being short of money: like a full city it leaves points the builds
  cannot use, which recon and then buildings may take.
- Buildings (``construct``): paid after builds and recon, from the points
  left minus a reserve, and only when the builds were not held back by money.
  The reserve is what next turn's units would cost beyond next turn's income:
  ``n * avg_cost - income``, where ``n`` is how many units of the strategy's
  weighted-average men cost the men left plus ``manpower_income`` would pay
  for (at most 3), and ``avg_cost`` the weighted-average point cost. Each
  strategy has an ordered wish list; an item is taken when it is affordable
  and valid (own region, no construction queued or chosen there this turn,
  level below ``max_level``):

  - turtle: a fort on each border region, most threatened first (ties by
    id), then on the capital, then on its own neighbours by id.
  - balanced: rail along the own path from the capital to the main front
    region (the border region nearest the enemy capital, then nearest its
    own, then by id), then from the capital to each threatened border region
    (most threatened first), always outward from the capital so the railed
    regions stay joined; then factories inland: own regions off the border,
    farthest from the enemy first (then most production, then id), skipping
    a region on a rail chain until its rail is built.
  - aggressor: only the rail chain to the main front region.
- Rail: after the plan, its moves are checked in unit-id order as the engine
  does (contracts 10.6 step 2). A unit sent toward an own region whose
  walking route would cross enemy land (so it was given only the first own
  step) is sent straight to that region when both regions have rail, are
  joined through own railed regions, a rail slot is left
  (``rail_moves_per_turn``) and the region has room by the units in it at
  that moment. Every other move that qualifies takes a slot as the engine
  would give it one.
- Attack odds multiply the defenders' power by the fort multiplier
  (``defense_mult_per_level ** level`` over the kinds in the static
  ``buildings`` table) of a target whose buildings the situation shows.

Oil and steel (phase 4 stage B, contracts 11.8). Only when the economy is on
and ``static["resources"]`` is true; otherwise nothing below runs and every
decision (and random draw) is exactly as in stage A. Costs come from the
static ``unit_types[x]`` and ``buildings[x]`` ``oil``/``steel``, deposits from
``regions[x]`` ``oil``/``steel``, stockpiles from the nation's ``oil`` and
``steel`` in the situation; a missing key reads as 0.

- Builds: oil and steel are counted down per unit like men. The type is drawn
  only among the types the men, oil and steel left can all pay for, and builds
  stop when there are none. Like men, being short of them is not being short
  of money.
- Constructions are paid from the oil and steel the builds left (a factory
  costs steel); an item they cannot pay is skipped, as one the points cannot.
- Deposits (a region's ``oil + steel``):
  - Attack targets: a deposit region's believed defence counts for
    ``1 / (1 + DEPOSIT_TARGET_DISCOUNT * deposit)`` of itself, and its
    distance to the enemy capital as ``DEPOSIT_TARGET_HOPS`` hop less (but
    never less than 1, so never level with the capital), in both target
    orders (distance first, or weakness first). Ties go to the larger
    deposit, then by id as before.
  - Defenders: when reserves reinforce, an own region's need
    ``(threat + 1) / (defence + 1)`` is multiplied by
    ``1 + DEPOSIT_THREAT_WEIGHT * deposit``. The threat itself (and so which
    regions count as threatened, and who holds the border) is unchanged.
  - Turtle forts: border regions with a deposit come first in its wish list
    (most threatened first among them), then the other border regions as
    before, then the capital and its neighbours.

Supply lines (phase 4 stage C, contracts 12.8). Only when the economy is on
and ``static["supply"]`` is true; otherwise nothing below runs and every
decision (and random draw) is exactly as before stage C. Cut-off regions come
from ``situation["cut_off"]`` (both nations), a unit's status from its
``out_of_supply`` key, the multiplier from ``rules["supply_combat_mult"]``.

- No build in a cut-off city of its own, no construction in a cut-off region
  of its own, and a cut-off region is never the main front of a rail chain.
- Breakout, before anything else is planned: the units out of supply in each
  region act together. With ``hops`` the distance to the nearest own region
  that is not cut off (through any land), they move to the nearest own
  neighbour that is closer to supply, and on through own regions while each
  step is closer still. When no own neighbour is closer, they attack the
  adjacent enemy region closer to supply with the best odds (ties by id) if
  those reach ``BREAKOUT_RATIO``, every unit that fits in it going; else they
  hold, as they do when nothing leads to supply. A region one pocket attacks
  is one attack: another pocket's breakout, and then the usual attack from
  supplied land, join it (their odds counted with it) up to its capacity.
- Odds: a unit out of supply (its key, or standing in a region listed in
  ``cut_off``, which also covers last-seen and assumed enemy units under fog)
  has its attack and defence times ``supply_combat_mult``, wherever the
  planner values units (odds, weakness, threat).
- Targets (aggressor and balanced): after the usual order, a stable re-sort
  puts enemy regions in ``cut_off`` first, then regions whose loss would cut
  the most other enemy regions off from the enemy capital (counted from the
  public owners). The aggressor, which goes for the capital first, keeps the
  enemy capital ahead of both.

Technology (phase 5 stage A, contracts 13.9). Only when ``static["tech"]`` is
present; without it nothing below runs and every decision (and random draw) is
exactly as before phase 5. Fields, requirements and levels come from the
briefing (``static["tech"]``, ``unit_types[x]["requires"]``/``["field"]``,
``situation["tech"]``/``["research"]``/``["enemy_tech_min"]``).

- Research: each strategy has a plan, ``TECH_PLANS``: fields in priority order
  with a weight, ``TECH_SHARE``, the allocation as a share of its income
  (all into the first open field until it reaches level 1, then split by weight
  over the fields not at their top level) and ``TECH_HOLD``,
  the part of the income held back from spending. The
  allocation is sent on the first turn (when none is standing) and again only
  when the fields to fund change (one tops out) or the standing total is far
  (``TECH_RESEND_DRIFT``) from what the plan wants now; otherwise ``research``
  is left out and the standing allocation holds.
- Research is paid after builds, constructions and recon, from what they
  leave, so the leader holds ``TECH_HOLD`` of its income back from them
  (never more than the allocation or the points): builds, recon and buildings
  see the points minus that. Whatever they leave beyond it goes to research too,
  up to the allocation.
- Builds: a family is a unit type's ``field`` (cavalry, with none, is its own).
  The family's weight is the strategy's weight for its base type (the one with
  no requirements). Each build draws a family, then buys its best type that
  the men, oil and steel left (and the points, when saving up is not wanted)
  can pay for: the highest required level unlocked, else a cheaper one. A
  type whose requirement is unmet is never bought. A turtle that sees enemy
  armor (``enemy_tech_min``) prefers the anti-tank gun in its artillery family.
"""

from __future__ import annotations

import heapq
import re
from collections import deque
from dataclasses import dataclass

from ..briefing import Briefing
from ..model import rng_for, unit_sort_key
from ..workspace import DEFAULT_DOC_MAX_CHARS, DEFAULT_DOC_MAX_COUNT
from .base import LeaderResult

STRATEGIES = ("aggressor", "balanced", "turtle")

# Oil and steel (contracts 11.8): how much a deposit is worth to the planner.
DEPOSIT_TARGET_DISCOUNT = 0.5   # a deposit target's defence counts 1 / (1 + 0.5 * deposit)
DEPOSIT_TARGET_HOPS = 1         # ... and it counts as this many hops nearer the enemy capital
DEPOSIT_THREAT_WEIGHT = 0.5     # an own region's reinforcement need, times 1 + 0.5 * deposit

# Supply (contracts 12.8): odds a pocket accepts to fight its way out. Low,
# since units out of supply wither every turn they wait.
BREAKOUT_RATIO = 0.8

# Technology (contracts 13.9). TECH_SHARE: each strategy's allocation as a
# share of its income (research takes what the builds, buildings and recon
# leave, up to this). TECH_HOLD: the part of its income held back from them, so
# some research is always paid; the aggressor buys units first. TECH_PLANS:
# fields in priority order with a weight; the allocation is split by weight
# over the fields not yet at their top level.
TECH_SHARE = {"balanced": 0.9, "aggressor": 0.7, "turtle": 0.9}
TECH_HOLD = {"balanced": 0.0, "aggressor": 0.0, "turtle": 0.0}
TECH_PLANS = {
    "balanced": (("industry", 4), ("aviation", 2), ("armor", 1)),
    "aggressor": (("armor", 3), ("aviation", 2), ("infantry", 1)),
    "turtle": (("artillery", 3), ("industry", 1)),
}
TECH_RESEND_DRIFT = 1.6    # re-send when the standing total is this far off the plan's


@dataclass(frozen=True)
class _Style:
    garrison: int              # units kept in the capital
    garrison_threatened: int   # ... when enemy units are next to it
    border_hold: int           # units kept in each threatened border region (-1: all)
    leave_behind: int          # units an attack must leave in each region it starts from
    attack_ratio: float        # estimated odds needed to attack
    jammed_ratio: float        # odds accepted when the front is full and cannot grow
    min_attack_frac: float     # weaker units (strength / max) stay out of attacks
    retake_only: bool          # attack only regions this nation started with
    reserves: str              # "stage", "reinforce" or "auto"
    build_weights: tuple       # (unit type, weight); unlisted types weigh 1
    advantage: float           # strength ratio at which "auto" switches to staging
    probe_ratio: float = 0.0   # with a jammed front and no other attack, odds accepted ...
    probe_chance: float = 0.0  # ... this often, so a deadlocked front still sees fighting
    unknown_prior: int = 1     # fog: full-strength infantry assumed in an unknown enemy region


STYLES = {
    "aggressor": _Style(garrison=1, garrison_threatened=2, border_hold=0, leave_behind=0,
                        attack_ratio=1.1, jammed_ratio=0.8, min_attack_frac=0.35,
                        retake_only=False, reserves="stage",
                        build_weights=(("tank", 3), ("artillery", 3), ("cavalry", 2),
                                       ("infantry", 2)),
                        advantage=0.0, probe_ratio=0.5, probe_chance=0.35),
    "balanced": _Style(garrison=1, garrison_threatened=2, border_hold=1, leave_behind=0,
                       attack_ratio=1.3, jammed_ratio=1.1, min_attack_frac=0.45,
                       retake_only=False, reserves="auto",
                       build_weights=(("infantry", 4), ("artillery", 2), ("cavalry", 2),
                                      ("tank", 2)),
                       advantage=1.4, probe_ratio=0.6, probe_chance=0.15),
    "turtle": _Style(garrison=2, garrison_threatened=3, border_hold=-1, leave_behind=1,
                     attack_ratio=1.3, jammed_ratio=1.3, min_attack_frac=0.5,
                     retake_only=True, reserves="reinforce",
                     build_weights=(("infantry", 8), ("artillery", 2), ("cavalry", 0),
                                    ("tank", 1)),
                     advantage=float("inf"), unknown_prior=2),
}

# Canned messages under fog of war. "{capital}" is the enemy capital's name,
# "{target}" the region this turn's attack goes for (else the enemy capital),
# "{front}" one of this nation's border regions.
MESSAGES = {
    "aggressor": (
        "Your lines are breaking. {target} is next.",
        "Surrender {capital} while you still can.",
        "We are coming for {capital}.",
        "Every turn you wait costs you another region.",
        "Our guns are already zeroed on {target}.",
        "Pull back now or be buried where you stand.",
    ),
    "balanced": (
        "Noted.",
        "We hold {front}.",
        "Our position is unchanged.",
        "Proceed at your own risk.",
        "No comment.",
        "We are watching {front}.",
    ),
    "turtle": (
        "We want no war. Stay on your side of {front}.",
        "Let us both stand down.",
        "We will defend our land, nothing more. Please, calm.",
        "There is nothing for either of us to gain here.",
        "Our only concern is our own border. Hold your fire.",
        "Peace is still possible. Leave {front} alone.",
    ),
}
# How often each strategy sends no message.
QUIET = {"aggressor": 0.3, "balanced": 0.5, "turtle": 0.3}


class ScriptedLeader:
    kind = "scripted"
    model = None

    def __init__(self, strategy: str, nation_id: str, seed: int):
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown scripted strategy {strategy!r}; "
                             f"choose one of {', '.join(STRATEGIES)}")
        self.strategy = strategy
        self.nation_id = nation_id
        self.seed = seed

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        rng = rng_for(self.seed, briefing.turn, f"leader:{self.nation_id}")
        talk = None
        fog = bool(briefing.situation.get("fog"))
        if fog:
            talk = rng_for(self.seed, briefing.turn, f"leader:{self.nation_id}:talk")
        skip: frozenset = frozenset()
        documents = None
        if fog and briefing.static.get("memory"):
            log = recon_log_text(briefing)
            skip = empty_recon_targets(log, briefing.turn)
            documents = _documents_with_log(briefing, log)
        orders = _Planner(briefing, STYLES[self.strategy], self.strategy, rng, talk,
                          skip_recon=skip).plan()
        return LeaderResult(orders=orders, documents=documents)


# ---------------------------------------------------------------------------
# The recon log (memory, contracts 8.10)
# ---------------------------------------------------------------------------

RECON_LOG = "recon log"
RECON_SKIP_TURNS = 4     # an empty finding is trusted for this many turns
_RECON_LINE = re.compile(r"T(\d+) (r\d+): (\d+) enemy units?")


def parse_recon_line(line: str) -> tuple[int, str, int] | None:
    """``(mission turn, region, enemy units)`` from one log line, or None
    for a line that is not in the log's format."""
    match = _RECON_LINE.fullmatch(line.strip())
    if match is None:
        return None
    return int(match.group(1)), match.group(2), int(match.group(3))


def _stored_text(briefing: Briefing, name: str) -> str | None:
    entry = briefing.documents.get(name) if isinstance(briefing.documents, dict) else None
    if isinstance(entry, dict) and isinstance(entry.get("text"), str):
        return entry["text"]
    return None


def _doc_limit(briefing: Briefing, key: str, default: int) -> int:
    value = briefing.static.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return default
    return value


def recon_log_text(briefing: Briefing) -> str:
    """The log as it stands after this turn: the stored text plus one line per
    mission in this briefing's recon report (flown last turn), oldest lines
    dropped to fit ``doc_max_chars``. A line already in the log is not
    written twice."""
    old = _stored_text(briefing, RECON_LOG) or ""
    lines = old.split("\n") if old else []
    known = {parsed for parsed in map(parse_recon_line, lines) if parsed is not None}
    flown = briefing.turn - 1
    added = []
    for report in briefing.situation.get("recon_report") or ():
        if not isinstance(report, dict) or not isinstance(report.get("target"), str):
            continue
        units = report.get("units")
        entry = (flown, report["target"], len(units) if isinstance(units, list) else 0)
        if parse_recon_line(f"T{entry[0]} {entry[1]}: {entry[2]} enemy units") != entry \
                or entry in known:
            continue    # not a region id the format can hold, or already logged
        known.add(entry)
        added.append(f"T{entry[0]} {entry[1]}: {entry[2]} enemy units")
    if not added:
        return old
    while lines and not lines[-1].strip():
        lines.pop()      # no blank lines between old and new entries
    lines += added
    max_chars = _doc_limit(briefing, "doc_max_chars", DEFAULT_DOC_MAX_CHARS)
    while lines and len("\n".join(lines)) > max_chars:
        lines.pop(0)
    return "\n".join(lines)


def empty_recon_targets(log: str, turn: int) -> frozenset:
    """Regions whose most recent mission in the last ``RECON_SKIP_TURNS``
    turns before ``turn`` found no enemy units. Later lines win ties."""
    latest: dict[str, tuple[int, int]] = {}
    for line in log.split("\n"):
        parsed = parse_recon_line(line)
        if parsed is None:
            continue
        flown, region, count = parsed
        if not turn - RECON_SKIP_TURNS <= flown < turn:
            continue
        if region not in latest or flown >= latest[region][0]:
            latest[region] = (flown, count)
    return frozenset(r for r, (_, count) in latest.items() if count == 0)


def _documents_with_log(briefing: Briefing, log: str) -> dict | None:
    """The nation's whole new set of documents (contracts 8.7) with the log
    in it, or None when the log is unchanged (or would not fit the count)."""
    old = _stored_text(briefing, RECON_LOG)
    if log == (old or ""):
        return None
    docs = {name: entry["text"] for name, entry in sorted(briefing.documents.items())
            if isinstance(entry, dict) and isinstance(entry.get("text"), str)}
    if RECON_LOG not in docs and len(docs) >= _doc_limit(briefing, "doc_max_count",
                                                         DEFAULT_DOC_MAX_COUNT):
        return None
    docs[RECON_LOG] = log
    return docs


# ---------------------------------------------------------------------------
# The planner
# ---------------------------------------------------------------------------

class _Planner:
    def __init__(self, briefing: Briefing, style: _Style, strategy: str, rng, talk=None,
                 skip_recon: frozenset = frozenset()):
        self.b = briefing
        self.style = style
        self.strategy = strategy
        self.rng = rng
        self.talk = talk     # message rng, fog only
        self.skip_recon = skip_recon   # memory: targets recently found empty
        static, sit = briefing.static, briefing.situation
        self.me = static["nation"]["id"]
        self.enemy = static["enemy"]["id"]
        self.my_capital = static["nation"]["capital"]
        self.enemy_capital = static["enemy"]["capital"]
        self.regions = static["regions"]
        self.types = static["unit_types"]
        self.terrain = static["terrain"]
        self.rules = static["rules"]
        # Rivers (contracts 9.9): the borders on a river, read from the
        # briefing's static data. Empty on a flat map, where nothing changes.
        self.river_borders = frozenset(
            (r, n) for r, info in self.regions.items()
            for n in info.get("river_neighbors", ()))
        self.owners = sit["owners"]
        self.units = {u["id"]: u for u in sit["my_units"]}
        self.fog = bool(sit.get("fog"))
        self.visible = set(sit.get("visible") or ()) if self.fog else set(self.regions)
        self.enemy_units = self._believed_enemy_units() if self.fog else sit["enemy_units"]

        self.mine_in: dict[str, list[str]] = {}
        for u in sit["my_units"]:
            self.mine_in.setdefault(u["region"], []).append(u["id"])
        self.enemy_in: dict[str, list[dict]] = {}
        for u in self.enemy_units:
            self.enemy_in.setdefault(u["region"], []).append(u)

        self.my_regions = [r for r in self.regions if self.owners.get(r) == self.me]
        self.enemy_regions = {r for r in self.regions if self.owners.get(r) == self.enemy}
        self.dist_enemy_capital = self._hops(self.enemy_capital)
        self.dist_my_capital = self._hops(self.my_capital)
        self.border = [r for r in self.my_regions
                       if any(n in self.enemy_regions for n in self.regions[r]["neighbors"])]

        self.desired: dict[str, dict] = {}      # unit id -> {"type", "target"?}
        self.occupancy = {r: 0 for r in self.regions}  # planned own units per region
        for r, ids in self.mine_in.items():
            self.occupancy[r] = len(ids)
        self.attacks: list[tuple[str, list[str]]] = []
        self.moved: list[str] = []
        # Set by _builds: the points left after them, and whether money held
        # them back (they ran out of points or stopped to save up), as opposed
        # to the unit cap or a lack of city space.
        self.points_left = 0
        self.short_of_money = False
        self.recon_targets: list[str] = []

        # Economy (contracts 10.10); every key is read only when it is on.
        self.economy = bool(static.get("economy"))
        self.building_types: dict = {}
        self.known_buildings: dict = {}
        self.railed: set[str] = set()
        self.walk_goal: dict[str, str] = {}   # unit id -> goal it was sent toward a step at a time
        self.rail_moved: list[str] = []
        self.men_left = 0
        self.constructions: list[tuple[str, str]] = []
        if self.economy:
            self.building_types = static.get("buildings") or {}
            self.known_buildings = sit.get("buildings") or {}
            self.railed = {r for r in self.my_regions
                           if (self.known_buildings.get(r) or {}).get("rail", 0) > 0}

        # Oil and steel (contracts 11.8); read only when they are in play.
        self.resources = self.economy and bool(static.get("resources"))
        self.oil_left = 0
        self.steel_left = 0

        # Technology (contracts 13.9); read only when the briefing has it.
        self.tech = self.economy and bool(static.get("tech"))
        self.tech_levels: dict[str, int] = {}
        self.tech_open: list[str] = []         # fields below their top level, plan order
        self.research_orders: dict | None = None   # the section to send, if any
        self.research_alloc: dict[str, int] = {}   # the allocation in force this turn
        self.tech_hold = 0                         # points of it held back from the builds
        self.aviation = False                      # stage B: the catalog has the aviation field
        self.bomb_targets: list[str] = []          # this turn's bombing missions
        if self.tech:
            self.aviation = "aviation" in ((static.get("tech") or {}).get("fields") or {})
            self._setup_tech()

        # Supply (contracts 12.8); read only when it is in play.
        self.supply = self.economy and bool(static.get("supply"))
        self.my_cut_off: set[str] = set()
        self.enemy_cut_off: set[str] = set()
        self.supply_mult = 1.0
        self.breakouts: list[str] = []    # regions whose units break out this turn
        if self.supply:
            cut = sit.get("cut_off") or {}
            self.my_cut_off = set(cut.get(self.me) or ())
            self.enemy_cut_off = set(cut.get(self.enemy) or ())
            self.supply_mult = self.rules.get("supply_combat_mult", 0.7)

    # -- beliefs (fog of war) -----------------------------------------------

    def _believed_enemy_units(self) -> list[dict]:
        """Seen now, plus last seen at face value, plus the assumed garrison
        of every enemy region out of sight with no remembered unit."""
        sit = self.b.situation
        believed = [dict(u) for u in sit["enemy_units"]]
        known = set()
        for u in sit.get("last_seen") or ():
            if u["region"] in self.visible:
                continue   # cannot happen in a real briefing: sighting overruled
            believed.append({"id": u["id"], "type": u["type"], "region": u["region"],
                             "strength": u["strength"], "max_strength": u.get("max_strength"),
                             "order": None})
            known.add(u["region"])
        prior_type = "infantry" if "infantry" in self.types else min(
            self.types, key=lambda t: (self.types[t]["cost"], t), default=None)
        if prior_type is None:
            return believed
        most = self.types[prior_type].get("max_strength", 1)
        for r in self.regions:
            if (self.owners.get(r) == self.enemy and r not in self.visible
                    and r not in known):
                for i in range(self.style.unknown_prior):
                    believed.append({"id": f"assumed:{r}:{i + 1}", "type": prior_type,
                                     "region": r, "strength": float(most),
                                     "max_strength": most, "order": None})
        return believed

    # -- geometry -----------------------------------------------------------

    def _hops(self, start: str) -> dict[str, int]:
        dist = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for n in self.regions[current]["neighbors"]:
                if n not in dist:
                    dist[n] = dist[current] + 1
                    queue.append(n)
        return dist

    def _own_path(self, start: str, goal: str) -> list[str] | None:
        """Shortest path through this nation's regions (excluding start)."""
        if start == goal:
            return []
        previous = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for n in self.regions[current]["neighbors"]:
                if n in previous or self.owners.get(n) != self.me:
                    continue
                previous[n] = current
                if n == goal:
                    path = [n]
                    while previous[path[-1]] != start:
                        path.append(previous[path[-1]])
                    return path[::-1]
                queue.append(n)
        return None

    def _across_river(self, a: str, b: str) -> bool:
        """Whether the border a-b is on a river (either order)."""
        return (a, b) in self.river_borders or (b, a) in self.river_borders

    def _engine_route(self, start: str, goal: str) -> list[str] | None:
        """A route that mirrors the engine's ``find_path`` (contracts 5.1,
        9.4): cheapest by path cost, entering across a river costing
        ``river_path_cost`` more, ties to the lexicographically smallest list
        of region ids. The engine recomputes its route every tick, so this is
        a forecast, not a promise. A goal next to ``start`` is always entered
        directly, as in the engine."""
        own_cost = self.rules.get("own_region_path_cost", 1)
        enemy_cost = self.rules.get("enemy_region_path_cost", 3)
        river_cost = self.rules.get("river_path_cost", 0)
        if start != goal and goal in self.regions[start]["neighbors"]:
            return [goal]    # a neighbouring goal is entered directly (a no-op when flat)
        heap = [(0, [], start)]
        done = set()
        while heap:
            cost, path, current = heapq.heappop(heap)
            if current == goal:
                return path
            if current in done:
                continue
            done.add(current)
            for n in self.regions[current]["neighbors"]:
                if n in done:
                    continue
                step = own_cost if self.owners.get(n) == self.me else enemy_cost
                if self.river_borders and self._across_river(current, n):
                    step = step + river_cost
                heapq.heappush(heap, (cost + step, path + [n], n))
        return None

    def _move_toward(self, unit_id: str, goal: str) -> bool:
        """Order a unit toward an own region without straying into enemy
        land. Returns False if there is no route through own regions."""
        unit = self.units[unit_id]
        own = self._own_path(unit["region"], goal)
        if not own:
            return False
        route = self._engine_route(unit["region"], goal)
        self.walk_goal.pop(unit_id, None)
        if route is not None and all(self.owners.get(r) == self.me for r in route):
            target = goal
        else:
            target = own[0]
            if self.economy:
                self.walk_goal[unit_id] = goal   # rail may carry it there (_settle_rail)
        self.desired[unit_id] = {"type": "move", "target": target}
        self.occupancy[unit["region"]] -= 1
        self.occupancy[goal] += 1
        self.moved.append(unit_id)
        return True

    def _room(self, region_id: str) -> int:
        return self.regions[region_id]["capacity"] - self.occupancy[region_id]

    # -- unit values --------------------------------------------------------

    def _frac(self, unit: dict) -> float:
        most = unit.get("max_strength") or self.types.get(unit["type"], {}).get("max_strength") or 1
        return max(0.0, unit["strength"] / most)

    def _attack_value(self, unit: dict, region_id: str) -> float:
        """A unit's assault power on ``region_id`` from the region it is in
        (contracts 5.2, 9.4): attack, times strength fraction, times terrain,
        times ``river_attack_mult`` when it attacks across a river."""
        info = self.types.get(unit["type"], {})
        mult = info.get("terrain_attack", {}).get(self.regions[region_id]["terrain"], 1.0)
        value = info.get("attack", 0) * self._frac(unit) * mult
        if self.river_borders and self._across_river(unit.get("region"), region_id):
            value = value * self.rules.get("river_attack_mult", 1.0)
        if self.supply and self._out_of_supply(unit):
            value = value * self.supply_mult
        return value

    def _defense_value(self, unit: dict, region_id: str) -> float:
        info = self.types.get(unit["type"], {})
        mult = self.terrain.get(self.regions[region_id]["terrain"], {}).get("defense_mult", 1.0)
        value = info.get("defense", 0) * self._frac(unit) * mult
        if self.supply and self._out_of_supply(unit):
            value = value * self.supply_mult
        return value

    def _out_of_supply(self, unit: dict) -> bool:
        """Whether a unit (own or enemy) is out of supply: its briefing key,
        or a region in either nation's ``cut_off`` list (a unit stands in its
        own nation's regions, and last-seen or assumed enemy units carry no
        key). Supply only."""
        region = unit.get("region")
        return bool(unit.get("out_of_supply")) or region in self.my_cut_off \
            or region in self.enemy_cut_off

    def _enemy_threat(self, region_id: str) -> float:
        """Attack power of enemy units next to one of my regions."""
        total = 0.0
        for n in self.regions[region_id]["neighbors"]:
            for u in self.enemy_in.get(n, []):
                total += self._attack_value(u, region_id)
        return total

    def _odds(self, attackers: list[dict], target: str) -> float:
        """Above 1 when the attackers should break the defenders first and
        within the battle's rounds (a constant-power estimate of 5.2)."""
        defenders = self.enemy_in.get(target, [])
        if not defenders:
            return float("inf")
        if not attackers:
            return 0.0
        origins = len({u["region"] for u in attackers})
        flank = 1 + self.rules.get("flank_bonus", 0) * (origins - 1)
        p_att = sum(self._attack_value(u, target) for u in attackers) * flank
        p_def = sum(self._defense_value(u, target) for u in defenders)
        if self.economy:
            p_def = p_def * self._fort_mult(target)
        s_att = sum(u["strength"] for u in attackers)
        s_def = sum(u["strength"] for u in defenders)
        scale = self.rules.get("damage_scale", 0.35)
        lose = 1 - self.rules.get("break_threshold", 0.5)
        if p_att <= 0:
            return 0.0
        t_def = lose * s_def / (p_att * scale)
        t_att = lose * s_att / (p_def * scale) if p_def > 0 else float("inf")
        rounds = self.rules.get("battle_rounds", 4) * 0.9
        return min(t_att, rounds) / t_def if t_def > 0 else float("inf")

    def _fort_mult(self, region_id: str) -> float:
        """The defence multiplier of a region's known buildings (contracts
        10.2 ``fort_multiplier``, from the briefing's tables): the product of
        ``defense_mult_per_level ** level``; 1.0 when nothing is known."""
        result = 1.0
        known = self.known_buildings.get(region_id) or {}
        for kind in sorted(known):
            info = self.building_types.get(kind)
            if isinstance(info, dict):
                result *= info.get("defense_mult_per_level", 1.0) ** known[kind]
        return result

    # -- plan ---------------------------------------------------------------

    def plan(self) -> dict:
        free = set(self.units)
        if self.supply:
            free -= self._break_out()
        free -= self._garrison()
        if self.style.border_hold >= 0:
            free -= self._hold_border(free)
        self._attack(free)
        free -= {uid for _, ids in self.attacks for uid in ids}
        if self.style.border_hold < 0:
            # Holding everything on the border: attacks (retakes) chose first.
            free -= self._hold_border(free)
        self._fill_garrison(free)
        free -= set(self.desired)
        self._reserves(free)
        for uid in self.units:
            self.desired.setdefault(uid, {"type": "hold"})
        if self.economy:
            self._settle_rail()
        builds = self._builds()
        if self.fog:
            self.recon_targets = self._recon()
        if self.aviation:
            self.bomb_targets = self._bombs()
        if self.economy:
            self.constructions = self._constructions()
        orders = {
            "unit_orders": self._unit_orders(),
            "builds": builds,
            "commentary": self._commentary(builds),
        }
        if self.economy:
            orders["construct"] = [{"building": kind, "region": r}
                                   for kind, r in self.constructions]
        if self.tech and self.research_orders is not None:
            orders["research"] = self.research_orders
        if self.aviation:
            orders["bomb"] = [{"region": r} for r in self.bomb_targets]
        if self.fog:
            orders["recon"] = [{"region": r} for r in self.recon_targets]
            orders["message"] = self._message()
        return orders

    def _capital_threatened(self) -> bool:
        return any(self.enemy_in.get(n) for n in self.regions[self.my_capital]["neighbors"])

    def _garrison_size(self) -> int:
        if self.owners.get(self.my_capital) != self.me:
            return 0
        size = self.style.garrison_threatened if self._capital_threatened() else self.style.garrison
        return min(size, self.regions[self.my_capital]["capacity"])

    def _by_defense(self, ids: list[str], region_id: str) -> list[str]:
        return sorted(ids, key=lambda uid: (-self._defense_value(self.units[uid], region_id),
                                            unit_sort_key(uid)))

    def _garrison(self) -> set[str]:
        here = self.mine_in.get(self.my_capital, [])
        keep = self._by_defense(here, self.my_capital)[:self._garrison_size()]
        for uid in keep:
            self.desired[uid] = {"type": "hold"}
        return set(keep)

    def _hold_border(self, free: set[str]) -> set[str]:
        held = set()
        if self.style.border_hold == 0:
            return held
        for r in self.border:
            if self.style.border_hold > 0 and self._enemy_threat(r) <= 0:
                continue
            here = [uid for uid in self.mine_in.get(r, []) if uid in free]
            count = len(here) if self.style.border_hold < 0 else self.style.border_hold
            for uid in self._by_defense(here, r)[:count]:
                self.desired[uid] = {"type": "hold"}
                held.add(uid)
        return held

    def _advantage(self) -> bool:
        sit = self.b.situation
        nations = sit["nations"]
        mine = nations.get(self.me, {}).get("strength", 0)
        if self.fog:
            # The enemy's total is hidden: what it believes, seen plus last seen.
            theirs = sum(u["strength"] for u in sit["enemy_units"]) + sum(
                u["strength"] for u in sit.get("last_seen") or ())
        else:
            theirs = nations.get(self.enemy, {}).get("strength", 0)
        return mine >= self.style.advantage * max(theirs, 0.1)

    def _deposit(self, region_id: str) -> int:
        """The oil and steel a region yields a turn (contracts 11.7); 0 when
        resources are not in play."""
        if not self.resources:
            return 0
        info = self.regions.get(region_id) or {}
        return int(info.get("oil", 0) or 0) + int(info.get("steel", 0) or 0)

    def _attack_targets(self) -> list[str]:
        """Enemy regions next to the border, in the order attacks are tried."""
        targets = sorted({n for r in self.border for n in self.regions[r]["neighbors"]
                          if n in self.enemy_regions})
        if self.style.retake_only:
            lost = set(self.b.situation.get("lost", []))
            targets = [t for t in targets if t in lost]
        toward_capital = self.strategy == "aggressor" or (
            self.style.reserves == "auto" and self._advantage())

        def weakness(t: str) -> float:
            return sum(self._defense_value(u, t) for u in self.enemy_in.get(t, []))

        if self.resources:
            # Deposits make a target worth more (contracts 11.8).
            def key(t: str) -> tuple:
                deposit = self._deposit(t)
                weak = weakness(t) / (1 + DEPOSIT_TARGET_DISCOUNT * deposit)
                dist = self.dist_enemy_capital.get(t, 99)
                if deposit > 0 and dist > 1:
                    # Never level with the enemy capital itself.
                    dist = max(1, dist - DEPOSIT_TARGET_HOPS)
                if toward_capital:
                    return (dist, weak, -deposit, t)
                return (weak, dist, -deposit, t)
            targets.sort(key=key)
        elif toward_capital:
            targets.sort(key=lambda t: (self.dist_enemy_capital.get(t, 99), weakness(t), t))
        else:
            targets.sort(key=lambda t: (weakness(t), self.dist_enemy_capital.get(t, 99), t))
        if self.supply and self.strategy != "turtle":
            # Pockets first, then the regions that would make one (12.8);
            # the sort is stable, so the order above breaks ties.
            def supply_key(t: str) -> tuple:
                capital_first = toward_capital and t == self.enemy_capital
                return (not capital_first, t not in self.enemy_cut_off, -self._would_cut(t))
            targets.sort(key=supply_key)
        return targets

    def _would_cut(self, region_id: str) -> int:
        """How many enemy regions now joined to the enemy capital would lose
        that link if ``region_id`` changed hands (0 for the capital itself and
        for a region already cut off). Worked out from the public owners."""
        if region_id == self.enemy_capital:
            return 0
        joined = self._enemy_joined(None)
        if region_id not in joined:
            return 0
        return len(joined) - 1 - len(self._enemy_joined(region_id))

    def _enemy_joined(self, without: str | None) -> set[str]:
        """Enemy regions joined to the enemy capital through enemy regions,
        leaving out ``without``; empty when the enemy lost its capital."""
        if self.owners.get(self.enemy_capital) != self.enemy:
            return set()
        seen = {self.enemy_capital}
        queue = deque([self.enemy_capital])
        while queue:
            current = queue.popleft()
            for n in self.regions[current]["neighbors"]:
                if n not in seen and n != without and self.owners.get(n) == self.enemy:
                    seen.add(n)
                    queue.append(n)
        return seen

    def _attack(self, free: set[str]) -> None:
        targets = self._attack_targets()
        best = None   # (odds, target, force) of the best jammed attack not made
        for target in targets:
            origins = [n for n in self.regions[target]["neighbors"]
                       if self.owners.get(n) == self.me]
            candidates = []
            for o in origins:
                here = [uid for uid in self.mine_in.get(o, [])
                        if uid in free and uid not in self.desired]
                allowed = len(here) - self.style.leave_behind
                fit = [uid for uid in here
                       if self._frac(self.units[uid]) >= self.style.min_attack_frac]
                fit.sort(key=lambda uid: (-self._attack_value(self.units[uid], target),
                                          unit_sort_key(uid)))
                candidates.extend(fit[:max(0, allowed)])
            if not candidates:
                continue
            capacity = self.regions[target]["capacity"]
            already = self._attackers_of(target)   # a breakout's units (supply only)
            if not self.enemy_in.get(target):
                if already:
                    continue    # the breakout takes it
                # Empty: one fast, light unit takes it.
                pick = min(candidates, key=lambda uid: (
                    -self.types.get(self.units[uid]["type"], {}).get("speed", 1),
                    self._defense_value(self.units[uid], target), unit_sort_key(uid)))
                self._commit_attack(target, [pick])
                continue
            ordered = self._flank_order(candidates, target)
            jammed = all(self._room(o) <= 0 for o in origins)
            needed = self.style.jammed_ratio if jammed else self.style.attack_ratio
            force: list[str] = already
            for uid in ordered:
                if len(force) >= capacity:
                    break
                force.append(uid)
                if self._odds([self.units[u] for u in force], target) >= needed * 1.25:
                    break
            odds = self._odds([self.units[u] for u in force], target)
            if odds >= needed:
                self._commit_attack(target, force)
            elif jammed and (best is None or odds > best[0]):
                best = (odds, target, force)
        if (not self.attacks and best is not None and self.style.probe_chance > 0
                and best[0] >= self.style.probe_ratio
                and self.rng.random() < self.style.probe_chance):
            self._commit_attack(best[1], best[2])

    def _flank_order(self, candidates: list[str], target: str) -> list[str]:
        """Best unit of each origin region first (for the flanking bonus),
        then the rest, strongest first."""
        def value(uid: str):
            return (-self._attack_value(self.units[uid], target), unit_sort_key(uid))
        ranked = sorted(candidates, key=value)
        first, rest, seen = [], [], set()
        for uid in ranked:
            region = self.units[uid]["region"]
            (rest if region in seen else first).append(uid)
            seen.add(region)
        return first + rest

    def _commit_attack(self, target: str, force: list[str]) -> None:
        for uid in force:
            self.desired[uid] = {"type": "move", "target": target}
        for i, (t, ids) in enumerate(self.attacks):
            if t == target:     # joins a breakout on the same region (supply only)
                self.attacks[i] = (t, ids + [uid for uid in force if uid not in ids])
                return
        self.attacks.append((target, force))

    def _attackers_of(self, target: str) -> list[str]:
        """Units already sent against ``target`` this turn: only a breakout
        (supply) commits one before ``_attack``; else always empty."""
        return next((list(ids) for t, ids in self.attacks if t == target), [])

    # -- supply: breaking out of a pocket -----------------------------------

    def _break_out(self) -> set[str]:
        """Orders for every unit out of supply (contracts 12.8; see the module
        docstring). Returns their ids, so the rest of the plan leaves them
        alone: no own path leads out of a pocket anyway."""
        stranded: dict[str, list[str]] = {}
        for uid in sorted(self.units, key=unit_sort_key):
            if self._out_of_supply(self.units[uid]):
                stranded.setdefault(self.units[uid]["region"], []).append(uid)
        supplied = [r for r in self.my_regions if r not in self.my_cut_off]
        hops = self._multi_hops(supplied) if supplied and stranded else {}
        for here in sorted(stranded):
            ids = stranded[here]
            for uid in ids:
                self.desired[uid] = {"type": "hold"}     # unless a way out is found
            if here not in hops:
                continue     # nothing leads to supply
            goal = self._pocket_walk(here, hops)
            if goal != here:
                moved = False
                for uid in ids:
                    if self._room(goal) > 0 and self._move_toward(uid, goal):
                        moved = True
                if moved:
                    self.breakouts.append(here)
                continue
            best = None      # (odds, target, force)
            for target in sorted(n for n in self.regions[here]["neighbors"]
                                 if n in self.enemy_regions and hops.get(n, 99) < hops[here]):
                already = self._attackers_of(target)     # another pocket's breakout
                force = sorted(ids, key=lambda uid: (-self._attack_value(self.units[uid], target),
                                                     unit_sort_key(uid)))
                force = force[:max(0, self.regions[target]["capacity"] - len(already))]
                if not force:
                    continue
                odds = self._odds([self.units[uid] for uid in already + force], target)
                if best is None or odds > best[0]:
                    best = (odds, target, force)
            if best is not None and best[0] >= BREAKOUT_RATIO:
                self._commit_attack(best[1], best[2])
                self.breakouts.append(here)
        return {uid for ids in stranded.values() for uid in ids}

    def _pocket_walk(self, here: str, hops: dict[str, int]) -> str:
        """The own region a pocket's units walk to: from ``here``, step to
        the own neighbour nearest supply (ties by id) while it is nearer than
        the region before; ``here`` when no own neighbour is nearer."""
        current = here
        while True:
            steps = sorted((n for n in self.regions[current]["neighbors"]
                            if self.owners.get(n) == self.me
                            and hops.get(n, 99) < hops[current]),
                           key=lambda n: (hops[n], n))
            if not steps:
                return current
            current = steps[0]

    def _fill_garrison(self, free: set[str]) -> None:
        if self.owners.get(self.my_capital) != self.me:
            return
        missing = self._garrison_size() - self.occupancy[self.my_capital]
        if missing <= 0:
            return
        options = sorted(
            (uid for uid in free if uid not in self.desired
             and self.units[uid]["region"] != self.my_capital),
            key=lambda uid: (self.dist_my_capital.get(self.units[uid]["region"], 99),
                             unit_sort_key(uid)))
        for uid in options:
            if missing <= 0 or self._room(self.my_capital) <= 0:
                break
            if self._move_toward(uid, self.my_capital):
                missing -= 1

    def _reserves(self, free: set[str]) -> None:
        mode = self.style.reserves
        if mode == "auto":
            mode = "stage" if self._advantage() else "reinforce"
        ids = sorted(free, key=unit_sort_key)
        if mode == "stage":
            self._stage(ids)
        else:
            self._reinforce(ids)

    def _stage(self, ids: list[str]) -> None:
        """Move reserves as close to the enemy capital as own land allows."""
        far = 99
        ids = sorted(ids, key=lambda uid: (self.dist_enemy_capital.get(self.units[uid]["region"], far),
                                           unit_sort_key(uid)))
        spots = sorted(self.my_regions, key=lambda r: (self.dist_enemy_capital.get(r, far), r))
        for uid in ids:
            here = self.units[uid]["region"]
            here_dist = self.dist_enemy_capital.get(here, far)
            for r in spots:
                if self.dist_enemy_capital.get(r, far) >= here_dist:
                    break
                if self._room(r) > 0 and self._move_toward(uid, r):
                    break

    def _reinforce(self, ids: list[str]) -> None:
        """Move reserves to the threatened region whose defence is weakest
        against what faces it. Units already there stay."""
        threatened = [r for r in self.border if self._enemy_threat(r) > 0]
        if self._capital_threatened() and self.my_capital not in threatened:
            threatened.append(self.my_capital)
        if not threatened:
            threatened = list(self.border)
        if not threatened:
            return
        defense = {r: sum(self._defense_value(self.units[uid], r)
                          for uid in self.mine_in.get(r, []))
                   for r in threatened}
        threat = {r: self._enemy_threat(r) for r in threatened}
        # A deposit makes a region more worth defending (contracts 11.8);
        # 1 for every region when resources are not in play.
        weight = {r: 1 + DEPOSIT_THREAT_WEIGHT * self._deposit(r) for r in threatened}
        for uid in ids:
            here = self.units[uid]["region"]

            def need(r: str) -> tuple:
                return (-(threat[r] + 1) * weight[r] / (defense[r] + 1),
                        self.dist_my_capital.get(r, 99), r)

            options = sorted((r for r in threatened if r == here or self._room(r) > 0), key=need)
            for r in options:
                if r == here:
                    break
                if self._move_toward(uid, r):
                    defense[r] += self._defense_value(self.units[uid], r)
                    break

    # -- rail (economy) -----------------------------------------------------

    def _rail_reach(self, start: str) -> set[str]:
        """Own railed regions joined to ``start`` through own railed regions
        (``start`` included); empty when ``start`` has no rail."""
        if start not in self.railed:
            return set()
        seen = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for n in self.regions[current]["neighbors"]:
                if n in self.railed and n not in seen:
                    seen.add(n)
                    queue.append(n)
        return seen

    def _settle_rail(self) -> None:
        """Mirror the engine's rail step (contracts 10.6 step 2) over the
        planned orders, in unit-id order: a move between two joined railed
        regions takes a slot if one is left and the target has room at that
        moment. A unit sent a step at a time toward a farther own region goes
        straight there instead when rail can carry it."""
        if not self.railed:
            return
        limit = int(self.rules.get("rail_moves_per_turn", 4))
        present = {r: len(ids) for r, ids in self.mine_in.items()}
        for u in self.b.situation.get("enemy_units") or ():
            present[u["region"]] = present.get(u["region"], 0) + 1
        reach: dict[str, set[str]] = {}
        for uid in sorted(self.units, key=unit_sort_key):
            if len(self.rail_moved) >= limit:
                break
            want = self.desired.get(uid) or {}
            if want.get("type") != "move":
                continue
            origin = self.units[uid]["region"]
            if origin not in reach:
                reach[origin] = self._rail_reach(origin)
            joined = reach[origin]

            def fits(r: str) -> bool:
                return (r != origin and r in joined
                        and present.get(r, 0) < self.regions[r]["capacity"])

            goal = self.walk_goal.get(uid)
            if goal is not None and fits(goal):
                want["target"] = goal
            elif not fits(want.get("target")):
                continue
            present[origin] = present.get(origin, 0) - 1
            present[want["target"]] = present.get(want["target"], 0) + 1
            self.rail_moved.append(uid)

    # -- builds -------------------------------------------------------------

    def _builds(self) -> list[dict]:
        sit = self.b.situation
        points = sit["nations"].get(self.me, {}).get("production_points", 0)
        income = sit["nations"].get(self.me, {}).get("income", 0)
        cap = sit.get("unit_cap")
        room = cap["room"] if isinstance(cap, dict) else float("inf")   # None: no cap (economy)
        men = 0
        if self.economy:
            men = sit["nations"].get(self.me, {}).get("manpower") or 0
        oil = steel = 0
        if self.resources:
            oil = sit["nations"].get(self.me, {}).get("oil") or 0
            steel = sit["nations"].get(self.me, {}).get("steel") or 0
        if self.tech:
            points -= min(points, self.tech_hold, sum(self.research_alloc.values()))   # paid after the builds
        queued_in: dict[str, int] = {}
        for item in sit["build_queue"]:
            queued_in[item["region"]] = queued_in.get(item["region"], 0) + 1
        enemy_dist = self._enemy_dist()
        cities = sorted((r for r in self.my_regions if self.regions[r]["city"]
                         and r not in self.my_cut_off),     # a pocket cannot build (12.4)
                        key=lambda r: (enemy_dist.get(r, 99), r))
        space = {r: self.regions[r]["capacity"] - self.occupancy[r] - queued_in.get(r, 0)
                 for r in cities}
        weights = dict(self.style.build_weights)
        pool = [(t, weights.get(t, 1)) for t in self.types if weights.get(t, 1) > 0]
        bought: list[tuple[str, str]] = []
        while room > 0 and pool:
            city = next((r for r in cities if space[r] > 0), None)
            if city is None:
                break
            options = pool
            if self.tech:
                options = self._tech_options(men, oil, steel)
                if not options:
                    break
            elif self.economy:
                # Men are a limit like city room, not like money (10.10), and
                # so are oil and steel (11.8).
                options = [(t, w) for t, w in pool if self._men_cost(t) <= men]
                if self.resources:
                    options = [(t, w) for t, w in options
                               if self._resource_cost(self.types[t], "oil") <= oil
                               and self._resource_cost(self.types[t], "steel") <= steel]
                if not options:
                    break
            choice = self._weighted(options)
            cost = self.types[choice]["cost"]
            if cost > points:
                self.short_of_money = True
                if cost <= points + income and not self.tech:
                    break   # save up for it (tech: fall back down the family instead)
                affordable = (self._tech_options(men, oil, steel, points) if self.tech else
                              [(t, w) for t, w in options if self.types[t]["cost"] <= points])
                if not affordable:
                    break
                self.short_of_money = False
                choice = self._weighted(affordable)
                cost = self.types[choice]["cost"]
            points -= cost
            if self.economy:
                men -= self._men_cost(choice)
            if self.resources:
                oil -= self._resource_cost(self.types[choice], "oil")
                steel -= self._resource_cost(self.types[choice], "steel")
            room -= 1
            space[city] -= 1
            bought.append((choice, city))
        self.points_left = points
        self.men_left = men
        self.oil_left = oil
        self.steel_left = steel
        merged: list[dict] = []
        for unit_type, city in bought:
            if merged and merged[-1]["unit_type"] == unit_type and merged[-1]["region"] == city:
                merged[-1]["count"] += 1
            else:
                merged.append({"unit_type": unit_type, "region": city, "count": 1})
        return merged

    def _weighted(self, pool: list[tuple[str, int]]) -> str:
        total = sum(w for _, w in pool)
        pick = self.rng.random() * total
        for unit_type, weight in pool:
            pick -= weight
            if pick < 0:
                return unit_type
        return pool[-1][0]

    def _enemy_dist(self) -> dict[str, int]:
        """Hops from each region to the nearest enemy region."""
        enemy_dist: dict[str, int] = {}
        for r in sorted(self.enemy_regions):
            for region_id, d in self._hops(r).items():
                enemy_dist[region_id] = min(d, enemy_dist.get(region_id, 99))
        return enemy_dist

    def _men_cost(self, unit_type: str) -> int:
        return int(self.types[unit_type].get("manpower", 0) or 0)

    @staticmethod
    def _resource_cost(info, resource: str) -> int:
        """The ``oil`` or ``steel`` a unit type or building kind costs, from
        its static table entry (contracts 11.7); 0 when it has none."""
        if not isinstance(info, dict):
            return 0
        return int(info.get(resource, 0) or 0)

    # -- technology (phase 5) -----------------------------------------------

    def _setup_tech(self) -> None:
        """Read the nation's levels, pick this turn's allocation and, when it
        must be sent, the ``research`` section (see the module docstring)."""
        sit = self.b.situation
        own = sit.get("tech") or {}
        fields = (self.b.static.get("tech") or {}).get("fields") or {}
        self.tech_levels = {f: int((own.get(f) or {}).get("level", 0) or 0) for f in fields}
        open_fields = {f for f in fields if (own.get(f) or {}).get("price") is not None}
        plan = [(f, w) for f, w in TECH_PLANS[self.strategy] if f in open_fields]
        if plan and self.tech_levels.get(plan[0][0], 0) < 1:
            plan = plan[:1]      # all of it into the first field until it reaches level 1
        self.tech_open = [f for f, _ in plan]
        income = (sit["nations"].get(self.me, {}).get("income") or 0)
        self.tech_hold = int(income * TECH_HOLD[self.strategy])
        budget = income * TECH_SHARE[self.strategy]
        total_weight = sum(w for _, w in plan)
        wanted = {f: max(1, int(round(budget * w / total_weight))) for f, w in plan} \
            if plan and budget >= 1 else {}
        standing = {f: int(v) for f, v in sorted((sit.get("research") or {}).items())
                    if f in open_fields and isinstance(v, int) and v > 0}
        stale = any(f not in open_fields for f in (sit.get("research") or {}))
        have, want = sum(standing.values()), sum(wanted.values())
        send = stale or set(standing) != set(wanted) or (
            want > 0 and (have * TECH_RESEND_DRIFT < want or want * TECH_RESEND_DRIFT < have))
        if send:
            self.research_orders = dict(sorted(wanted.items()))
            self.research_alloc = dict(self.research_orders)
        else:
            self.research_alloc = standing

    def _bombs(self) -> list[str]:
        """This turn's bombing missions (contracts 14.6): paid from the points
        the builds and recon left; targets are enemy regions within
        ``bomb_range`` steps of an own region, the best known first: a
        factory, then rail, then (units are damaged) a region with enemy units
        seen or last seen. A region believed empty is never a target."""
        if self.short_of_money:
            return []
        fields = self.b.static["tech"]["fields"]
        own = self.b.situation.get("tech") or {}
        level = int((own.get("aviation") or {}).get("level", 0) or 0)
        levels = fields["aviation"]["levels"][:level]
        missions = sum(int(l.get("bomb_missions", 0) or 0) for l in levels)
        hits_units = sum(float(l.get("bomb_unit_damage", 0) or 0) for l in levels) > 0
        cost = int(self.rules.get("bomb_cost", 15))
        reach = int(self.rules.get("bomb_range", 3))
        points = self.points_left - int(self.rules.get("recon_cost", 8)) * len(self.recon_targets)
        if missions <= 0 or cost <= 0 or not self.my_regions:
            return []
        dist = self._multi_hops(self.my_regions)
        sit = self.b.situation
        seen = {u["region"] for u in sit.get("enemy_units") or ()}
        seen |= {u["region"] for u in sit.get("last_seen") or ()}
        wishes = []
        for r in sorted(self.enemy_regions):
            if dist.get(r, 99) > reach:
                continue
            known = self.known_buildings.get(r) or {}
            if known.get("factory", 0) > 0:
                rank = 0
            elif known.get("rail", 0) > 0:
                rank = 1
            elif hits_units and r in seen:
                rank = 2
            else:
                continue
            wishes.append((rank, dist[r], r))
        targets = []
        for _, _, r in sorted(wishes):
            if len(targets) >= missions or points < cost:
                break
            targets.append(r)
            points -= cost
        return targets

    def _unlocked(self, unit_type: str) -> bool:
        """Whether the nation has every level this unit type requires."""
        requires = self.types[unit_type].get("requires") or {}
        return all(self.tech_levels.get(f, 0) >= level for f, level in requires.items())

    def _tech_options(self, men: int, oil: int, steel: int,
                      points: int | None = None) -> list[tuple[str, int]]:
        """One ``(unit type, weight)`` per family: its best unlocked type that
        the men, oil and steel (and ``points``, when given) can pay for, the
        highest required level first, then the dearest. The family's weight is
        the strategy's weight for its base type; weight 0 drops the family."""
        weights = dict(self.style.build_weights)
        families: dict[str, list[str]] = {}
        for t in sorted(self.types):
            families.setdefault(self.types[t].get("field") or t, []).append(t)
        enemy_armor = ((self.b.situation.get("enemy_tech_min") or {}).get("armor") or {}).get("level", 0)
        options = []
        for family in sorted(families):
            members = families[family]
            bases = [t for t in members if not self.types[t].get("requires")]
            weight = weights.get(min(bases, key=lambda t: (self.types[t]["cost"], t)), 1) \
                if bases else 1
            if weight <= 0:
                continue
            ranked = sorted((t for t in members if self._unlocked(t)),
                            key=lambda t: (-max((self.types[t].get("requires") or {}).values(),
                                                default=0), -self.types[t]["cost"], t))
            if (self.strategy == "turtle" and enemy_armor >= 1 and "antitank" in ranked):
                ranked.remove("antitank")
                ranked.insert(0, "antitank")
            for t in ranked:
                info = self.types[t]
                if (self._men_cost(t) <= men
                        and self._resource_cost(info, "oil") <= oil
                        and self._resource_cost(info, "steel") <= steel
                        and (points is None or info["cost"] <= points)):
                    options.append((t, weight))
                    break
        return options

    # -- buildings (economy) ------------------------------------------------

    def _unit_reserve(self) -> int:
        """Points kept back for next turn's units: ``n * avg_cost - income``,
        where ``n`` (at most 3) is how many units of the build mix's
        weighted-average men cost next turn's men will pay for."""
        nation = self.b.situation["nations"].get(self.me, {})
        men_next = self.men_left + (nation.get("manpower_income") or 0)
        income = nation.get("income") or 0
        weights = dict(self.style.build_weights)
        pool = [(t, weights.get(t, 1)) for t in sorted(self.types) if weights.get(t, 1) > 0
                and (not self.tech or self._unlocked(t))]
        total = sum(w for _, w in pool)
        if total <= 0:
            return 0
        avg_cost = -(-sum(w * self.types[t]["cost"] for t, w in pool) // total)
        avg_men = max(1, sum(w * self._men_cost(t) for t, w in pool) // total)
        units = min(3, max(0, men_next) // avg_men)
        return max(0, units * avg_cost - income)

    def _level(self, region_id: str, kind: str) -> int:
        return (self.known_buildings.get(region_id) or {}).get(kind, 0)

    def _main_front(self) -> str | None:
        border = [r for r in self.border if r not in self.my_cut_off]   # no rail into a pocket
        if not border:
            return None
        return min(border, key=lambda r: (self.dist_enemy_capital.get(r, 99),
                                          self.dist_my_capital.get(r, 99), r))

    def _rail_chain(self, fronts: list[str]) -> list[str]:
        """Regions from the capital out to each front region along own paths,
        in that order, each once: rail laid in this order stays joined."""
        if self.owners.get(self.my_capital) != self.me:
            return []
        chain: list[str] = []
        for front in fronts:
            path = self._own_path(self.my_capital, front)
            if path is None:
                continue
            for r in [self.my_capital] + path:
                if r not in chain:
                    chain.append(r)
        return chain

    def _construction_wishes(self) -> list[tuple[str, str]]:
        """(building kind, region) in the order this strategy wants them."""
        threat = {r: self._enemy_threat(r) for r in self.border}
        by_threat = sorted(self.border, key=lambda r: (-threat[r], r))
        main = self._main_front()
        if self.strategy == "turtle":
            regions = list(by_threat)
            if self.resources:
                # Deposit regions on the border first (contracts 11.8).
                regions = ([r for r in by_threat if self._deposit(r) > 0]
                           + [r for r in by_threat if self._deposit(r) <= 0])
            if self.owners.get(self.my_capital) == self.me:
                regions.append(self.my_capital)
                regions += sorted(n for n in self.regions[self.my_capital]["neighbors"]
                                  if self.owners.get(n) == self.me)
            return [("fort", r) for r in regions]
        if main is None:
            return []
        if self.strategy == "aggressor":
            return [("rail", r) for r in self._rail_chain([main])]
        fronts = [main] + [r for r in by_threat if threat[r] > 0 and r != main]
        chain = self._rail_chain(fronts)
        wishes = [("rail", r) for r in chain]
        rail = self.building_types.get("rail")
        rail_max = rail.get("max_level", 1) if isinstance(rail, dict) else 0
        waiting = {r for r in chain if self._level(r, "rail") < rail_max}
        border = set(self.border)
        enemy_dist = self._enemy_dist()
        inland = sorted((r for r in self.my_regions if r not in border and r not in waiting),
                        key=lambda r: (-enemy_dist.get(r, 99),
                                       -self.regions[r].get("production", 0), r))
        wishes += [("factory", r) for r in inland]
        return wishes

    def _constructions(self) -> list[tuple[str, str]]:
        """This turn's ``construct`` items (contracts 10.5, 10.10)."""
        if self.short_of_money or not self.building_types:
            return []
        spent = int(self.rules.get("recon_cost", 8)) * len(self.recon_targets)
        spent += int(self.rules.get("bomb_cost", 0)) * len(self.bomb_targets)
        budget = self.points_left - spent - self._unit_reserve()
        busy = {item.get("region") for item in self.b.situation.get("construction_queue") or ()
                if isinstance(item, dict)}
        oil, steel = self.oil_left, self.steel_left   # what the builds left (11.8)
        chosen: list[tuple[str, str]] = []
        for kind, r in self._construction_wishes():
            info = self.building_types.get(kind)
            if not isinstance(info, dict) or r in busy or self.owners.get(r) != self.me:
                continue
            if r in self.my_cut_off:
                continue     # nothing can be built in a pocket (12.4)
            if self._level(r, kind) >= info.get("max_level", 1):
                continue
            cost = info.get("cost", 0)
            if cost > budget:
                continue
            if self.resources:
                need_oil = self._resource_cost(info, "oil")
                need_steel = self._resource_cost(info, "steel")
                if need_oil > oil or need_steel > steel:
                    continue
                oil -= need_oil
                steel -= need_steel
            budget -= cost
            busy.add(r)
            chosen.append((kind, r))
        return chosen

    # -- recon and messages (fog of war) -------------------------------------

    def _recon(self) -> list[str]:
        """Recon targets for this turn (see the module docstring)."""
        cost = int(self.rules.get("recon_cost", 8))
        limit = int(self.rules.get("recon_per_turn", 1))
        radius = int(self.rules.get("recon_radius", 1))
        points = self.points_left
        if self.short_of_money:
            return []   # the points are wanted for units
        if self.strategy == "turtle":
            sources = self.border or self.my_regions
            dist = self._multi_hops(sources)
            candidates = sorted((r for r in self.regions if r not in self.visible and r in dist),
                                key=lambda r: (dist[r], r))
        else:
            route = self._engine_route(self.my_capital, self.enemy_capital) or []
            candidates = [r for r in route if r not in self.visible]
        candidates = [r for r in candidates if r not in self.skip_recon]
        targets: list[str] = []
        covered: set[str] = set()
        for r in candidates:
            if len(targets) >= limit or points < max(cost, 0):
                break
            if r in covered:
                continue
            targets.append(r)
            points -= cost
            covered |= {n for n, d in self._hops(r).items() if d <= radius}
        return targets

    def _multi_hops(self, sources: list[str]) -> dict[str, int]:
        dist = {r: 0 for r in sources}
        queue = deque(sorted(sources))
        while queue:
            current = queue.popleft()
            for n in self.regions[current]["neighbors"]:
                if n not in dist:
                    dist[n] = dist[current] + 1
                    queue.append(n)
        return dist

    def _message(self) -> str | None:
        talk = self.talk
        if talk is None or talk.random() < QUIET[self.strategy]:
            return None
        def pick(options):
            return options[int(talk.random() * len(options))]

        line = pick(MESSAGES[self.strategy])
        names = {r: info.get("name", r) for r, info in self.regions.items()}
        target = self.attacks[0][0] if self.attacks else self.enemy_capital
        front = sorted(self.border)
        return line.format(capital=names.get(self.enemy_capital, self.enemy_capital),
                           target=names.get(target, target),
                           front=names.get(pick(front), "our border") if front
                           else "our border")

    # -- output -------------------------------------------------------------

    def _unit_orders(self) -> list[dict]:
        groups: dict[tuple, list[str]] = {}
        for uid in sorted(self.units, key=unit_sort_key):
            want = self.desired[uid]
            have = self.units[uid].get("order") or {}
            if want.get("type") == have.get("type") and want.get("target") == have.get("target"):
                continue
            key = (want["type"], want.get("target"))
            groups.setdefault(key, []).append(uid)
        items = [{"unit_ids": ids, "action": action, "target": target}
                 for (action, target), ids in groups.items()]
        items.sort(key=lambda item: unit_sort_key(item["unit_ids"][0]))
        return items

    def _commentary(self, builds: list[dict]) -> str:
        name = self.b.static["nation"]["name"]
        parts = []
        if self.attacks:
            parts.append("attacking " + ", ".join(t for t, _ in self.attacks))
        if self.breakouts:
            parts.append("breaking out of " + ", ".join(self.breakouts))
        if self.moved:
            word = "unit" if len(self.moved) == 1 else "units"
            purpose = {"aggressor": "toward the front", "turtle": "to threatened regions",
                       "balanced": "to the front line"}[self.strategy]
            parts.append(f"moving {len(self.moved)} {word} {purpose}")
        if builds:
            counts: dict[str, int] = {}
            for item in builds:
                counts[item["unit_type"]] = counts.get(item["unit_type"], 0) + item["count"]
            parts.append("building " + ", ".join(f"{n} {t}" for t, n in counts.items()))
        if self.rail_moved:
            word = "unit" if len(self.rail_moved) == 1 else "units"
            parts.append(f"sending {len(self.rail_moved)} {word} by rail")
        if self.constructions:
            kinds: dict[str, int] = {}
            for kind, _ in self.constructions:
                kinds[kind] = kinds.get(kind, 0) + 1
            parts.append("constructing " + ", ".join(f"{n} {k}" for k, n in kinds.items()))
        if self.bomb_targets:
            parts.append("bombing " + ", ".join(self.bomb_targets))
        if self.tech and self.research_orders:
            parts.append("researching " + ", ".join(sorted(self.research_orders)))
        if self.recon_targets:
            parts.append("recon over " + ", ".join(
                self.regions[r].get("name", r) for r in self.recon_targets))
        if not parts:
            parts.append("holding positions")
        stance = {"aggressor": "pressing toward the enemy capital",
                  "balanced": "holding the line and striking weak points",
                  "turtle": "holding the border"}[self.strategy]
        return f"{name} is {stance}: " + "; ".join(parts) + "."
