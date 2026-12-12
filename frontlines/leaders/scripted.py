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

The sea (naval step, contracts 15.9). Only when ``static["navy"]`` is true;
without it nothing below runs and every decision (and random draw) is exactly as
before. Nothing here draws at random or is remembered: the plan is worked out
again every turn from where the ships and units are. ``SEA_STYLES`` has each
strategy's numbers; the turtle never lands.

- **Operation:** the one (port, target) it works toward. First an own foothold
  short of units; else the enemy coast, never the capital, that is worth most:
  enemy regions it would cut off, nearness to the enemy capital, a city,
  deposits, less where its units could walk in. By what is known, the landers
  must take it (odds at ``landing_attack_mult``) and stand up to the enemy units
  beside it, and the fleet must beat the warships believed in its zone.
- **Party:** ``PARTY_MIN`` units or more, as many as the transports carry and
  ``share`` of the army allows, counting the units already overseas. They are
  reserves at the port or at most ``MUSTER_STEPS`` away, never the garrison, a
  held border or units an enemy threatens; what is missing is built in the port,
  if it is a city. No party with an army below ``army``, a threatened capital or
  enemies landed near it.
- **Going:** with party, transports and warships in place it flies recon over
  the beach (fog) and lands the next turn if what it sees allows. It never lands
  on a region out of sight. The transport never sails out without warships,
  which go to the landing zone in the same turn.
- **Footholds:** an own group of regions not joined to the capital by land. While
  it has units and no port a transport stays in its zone, with the warships
  there; a pocket on the coast is fed the same way. One unit holds the region
  the sea feeds, the others fight on as anywhere, and all go for the enemy
  capital when they can take it. It is reinforced to ``BEACHHEAD_UNITS``, and a
  port built there frees the transport.
- **Fleet:** otherwise it attacks enemy ships in its port zones when the odds
  reach ``sea_ratio``; then, not the turtle, in the zones of an enemy foothold;
  then, the aggressor, anywhere in reach. The rest waits in one home zone.
  Damaged warships go home. Under fog, while no enemy warship is known,
  ``HOME_FLEET`` of them are assumed in an unseen zone off the enemy capital or
  off an enemy foothold fed by sea.
- **Enemy landings:** reserves up to ``REPEL_STEPS`` away close in on a small
  enemy foothold. A leader that lands keeps ``SEA_GARRISON`` units in its
  capital, since raids on a garrison of one ended wars in their first turns.
  The capital garrison grows when enemies landed within
  ``CAPITAL_WATCH`` steps, or a known transport could reach an empty coast
  beside the capital.
- **Ships and ports** are bought with what the units leave, as buildings are,
  up to the style's numbers. One exception: a leader that lands, with an army of
  ``EARLY_SHIP_ARMY`` no weaker than the enemy's, may buy one missing ship before
  its units, for at most half its points and with no other ship queued. A nation
  without a port builds one far from the enemy.

The sea, stage B (contracts 16.9). Each part acts only when its data is in the
briefing, so a stage A run (no islands, no port ``income``, no ``bombard``, no
``requires``, no ``naval`` field) plays exactly as before:

- **Ships it can build:** a type whose ``requires`` it lacks is never wanted.
  Its ships sail ``my_ships[].speed`` zones (naval technology), the briefing's
  ``reach`` and ``targets`` for its ports; an enemy ship its type's speed plus
  what ``enemy_tech_min`` shows. Landing odds use its own landing factor.
- **Islands** (``static["islands"]``): an island is supplied by any open zone,
  so no transport is parked to feed one, none is reinforced, and no port is
  planned on one. The aggressor and balanced land on an enemy island as on any
  coast, its worth ``ISLAND_BASE`` plus half its deposits, a known port's
  income over 3, and ``ISLAND_RETAKE`` for one of its own: below most mainland
  beaches, since it cuts nothing off. One unit lands on an island believed
  empty (the least useful of the party), else the fewest that take it. At most
  ``ISLAND_UNITS`` of its units stand on islands, where they are stuck, except
  to take back one of its own, which also needs no advantage (it is no new
  coast); units on islands do not count against the share of the army sent
  overseas. A port on an island keeps one unit there.
- **Battleships** (types with ``bombard``): a strategy that lands buys one
  before its units, up to ``bombard_max_ships``, with an army of
  ``BATTLESHIP_ARMY`` no weaker than the enemy's, a capital not threatened, a
  land front on the coast and the full price in this turn's points. They are
  not counted as escorts. Each turn they go beside the first assault (in
  attack order) or landing whose region is on a zone they reach free of enemy
  warships, and the odds count their shells; otherwise beside the own coastal
  region that most needs defending.
- **Blockade** (ports earn ``income``): when its warships outnumber the
  enemy's in sight, the aggressor and balanced send the warships nothing else
  needs (the planned landing keeps what covers it) to hold every zone of an
  enemy port, enough in each against the warships seen or remembered there.
  Under fog, with no enemy port known, the enemy's first port is guessed by
  the rule of 15.3. Any leader whose port is blockaded fights for its zones
  first, the most lightly held first, at odds of ``BREAK_RATIO``: even a draw
  lifts a blockade.
- **Research:** ``TECH_PLANS`` end with ``naval`` (weight 1) for the aggressor
  and balanced; the turtle keeps its fleet home and does not research it.

Generals (phase 6 stage A, contracts 17.11). A leader changes only when its
static has ``command`` (a staff); without it every decision and draw is as
before. A general's briefing (``static["role"] == "general"``) gets a
general's orders.

- **Fronts:** its border regions joined through border regions, or through
  an enemy region next to both; the one with the most regions first, ties to
  the one holding the lowest region id. A front's units are the nation's
  units standing in it and the leader's units its plan brings there this
  turn (one move by their own path, or by rail), less the capital garrison
  (those the planner keeps there or sends there this turn) and less the units
  of an attack on a region its fleet shells, or standing next to one: a
  general knows nothing of the fleet, so the leader keeps those.
- **Staff:** each front goes to the general who commands most of its units
  and is not taken by a larger front (ties to the lowest id); a front left
  with none takes a general left with no front (the lowest id first); one
  ``assign`` gives him the rest of them, with the canned directive when it
  differs from his. A front still with no general gets a new one when the
  nation has fewer than ``command_max_generals`` (counting this turn's) and
  the front at least ``STAFF_MIN_UNITS`` units. Every other unit of a general
  goes back to the leader in one last item (``"general": null``); a general
  left with nothing retires in the engine, so it never dismisses. Names: its
  half of ``GENERAL_NAMES`` (even indexes for the nation whose id sorts
  first), the first no general of the nation has, then the same with a
  number.
- **Directive:** the leader's standing stance on the front. ``Attack
  <target>. Front: <regions>.``, the target being the first enemy region its
  own plan attacks out of the front, else the first of its attack targets
  next to the front; ``Hold. Front: <regions>.`` when it has none there. A
  turtle names every region it would retake next to the front (``Attack to
  retake.`` when there is none). Cut to ``directive_max_chars``.
- **The leader itself** plans its breakouts and attacks with every unit, its
  generals' too, so a front fights as one; it gives no unit order to a unit
  that had a general at the start of the turn (it never overrules), plans the
  rest of the turn with its own, and spends its points less
  ``situation["command"]["due"]``.
- **A general** plans on the leader's stream (``rng_for(seed, turn,
  "leader:<nation>")``, so his probes are the ones it would make) with his
  units and the leader's own units in his area (``other_units`` with no
  general), ordering only his own; other generals' units take room. He keeps
  his part of the capital garrison, ranked with the other units there.
  ``Hold`` (the directive's first word, ignoring case and punctuation): no
  attack, and no fighting out of a pocket (walking out still). Anything
  else: attacks as the strategy does, from the border of his area. Either
  way he holds the border as the strategy does (before attacks, or after
  them for the turtle) and his other units go to the strategy's reserves
  within his area, any left over to the nearest front region of his area
  with room. A turtle general retakes the enemy regions his directive names
  (his briefing has no ``lost``). He knows no nation's totals: the balanced
  "stronger" test compares the units of his area. No rail forecast, no
  builds. His report is a canned sentence of what his own units do, cut to
  ``report_max_chars``.

The adviser (phase 6 stage B, contracts 17.27). A leader with an adviser seat
(its static has ``adviser``) adds one ``advise`` item with
``SCRIPTED_QUESTION`` at the end of its ``command`` list while
``situation["adviser"]`` is null, so it has an adviser from turn 1; it never
changes the question and never dismisses him. Nothing else of its orders
reads ``situation["adviser"]`` (its builds already spend its points less
``situation["command"]["due"]``, which holds his upkeep), so the paper can
never change a scripted game. A scripted adviser (``role`` ``"adviser"``)
answers with ``adviser_paper``: a strength count in a fixed form, read from
the situation only, the same for every strategy, with no random draw.

Peace (phase 7 stage A, contracts 18.10). With peace in play a leader adds
one ``peace`` value, the first of: accept a standing enemy surrender; accept
a standing enemy peace after ``SCRIPTED_PEACE_QUIET`` quiet turns with both
nations holding ``SCRIPTED_PEACE_REGIONS`` regions; balanced offers
surrender once its own collapse clock runs; balanced and turtle offer peace
under the same quiet condition from ``peace_earliest_turn``; otherwise
``"none"``. The aggressor never offers. No random draw.

Designs (phase 7 stage B, contracts 19.10). With designs in play (the static
has ``designs``) a leader sends ``design`` and ``retire_design`` every turn
(``[]`` and ``"none"`` when it has nothing to send). On the first turn on
which ``situation["designs"]["own"]`` is empty and its points less the
staff's upkeep (``situation["command"]["due"]``) reach the fee, it sends its
strategy's one design (``scripted_design``: attack moved into defense or the
reverse, speed and max as the base's, so the points and the cost are the
base's), checked first with ``designs.check`` on a catalog and state built
from its briefing; refused, it sends none. Its builds that turn are planned
with the points less the fee. It never designs again (its design stays in
``own``, as it never retires one). From the turn the design is in ``own``,
each unit its plan buys of the design's base is bought as the design
instead, when the design costs what the base does (its men, oil and steel
are the base's); the pools never hold a design, so the choice of what to
buy, and every draw, is unchanged. No random draw is added.

Its lookups of a unit's type (strength, speed, attack and defense values)
read ``known``: the static's unit types plus its own and the enemy's designs
from the situation, each as the base with the design's stats; a scripted
general reads his situation's ``designs`` list the same way. A design id it
knows nothing of reads as the type assumed for unseen garrisons (infantry),
never as a type with no attack. The scripted adviser's paper reads only the
situation's strengths and needs nothing. Without ``designs`` in the static
nothing of this runs: the stage A leader.
"""

from __future__ import annotations

import heapq
import math
import re
from collections import deque
from dataclasses import dataclass

from ..briefing import Briefing
from ..command import clean_quoted
from ..designs import check as check_design
from ..designs import is_design_id
from ..model import (
    ADVISER_RULE_DEFAULTS,
    DESIGN_RULE_DEFAULTS,
    Catalog,
    GameState,
    NationState,
    ShipType,
    TechState,
    UnitType,
    general_sort_key,
    rng_for,
    ship_sort_key,
    unit_sort_key,
)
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
    "balanced": (("industry", 4), ("aviation", 2), ("armor", 1), ("naval", 1)),
    "aggressor": (("armor", 3), ("aviation", 2), ("infantry", 1), ("naval", 1)),
    "turtle": (("artillery", 3), ("industry", 1)),
}
TECH_RESEND_DRIFT = 1.6    # re-send when the standing total is this far off the plan's


# The sea (contracts 15.9). See the module docstring for what each one does.
PARTY_MIN = 2              # units that go ashore together, at least
MUSTER_STEPS = 2           # reserves walk at most this far to a port to embark
BEACHHEAD_UNITS = 4        # a sea-fed foothold is reinforced up to this many units
LANDER_FRAC = 0.6          # weaker units (strength / max) do not embark
SHIP_HOME_FRAC = 0.4       # a warship below this goes home to recover
SHIP_FIT_FRAC = 0.7        # ... and sails out again only above this
EARLY_SHIP_ARMY = 12       # army from which a missing ship may be bought before units
HOME_FLEET = 2             # fog: smallest warships assumed where the enemy's fleet must be
SEA_GARRISON = 2           # units a leader that lands keeps in its capital, at least
CAPITAL_WATCH = 2          # landed enemies this near the capital (steps) raise its garrison
LANDED_REGIONS = 4         # a larger enemy group is a lost front, not a landing
REPEL_STEPS = 3            # reserves come from this far against a landing
REPEL_RATIO = 1.3          # ... until the odds against it reach this

# The sea, stage B (contracts 16.9). Each acts only when its data is in the
# briefing; see the module docstring.
ISLAND_UNITS = 2           # most of its units it lets stand on islands, stuck there
ISLAND_BASE = 0.5          # an island beach's worth before what it holds
ISLAND_RETAKE = 1.5        # ... more for an island of its own the enemy took
BATTLESHIP_ARMY = 12       # units it needs, no weaker than the enemy's, to buy a battleship
BREAK_RATIO = 1.2          # fleet odds enough to fight for a zone of its blockaded port

# Generals (phase 6 stage A, contracts 17.11). See the module docstring.
STAFF_MIN_UNITS = 4        # units a front needs before a general is appointed to it
# Names for scripted generals: the nation whose id sorts first takes the even
# indexes, the other the odd ones, so the two staffs never share a name.
GENERAL_NAMES = (
    "Voss", "Kern", "Adler", "Brandt", "Falk", "Hart", "Lind", "Moro",
    "Novak", "Ostrow", "Pell", "Quist", "Rask", "Sorel", "Thal", "Ulm",
    "Varga", "Wend", "Yorke", "Zell", "Albrecht", "Baird", "Corvin", "Dane",
)

# The adviser (phase 6 stage B, contracts 17.27): the one question a scripted
# leader asks, on turn 1, and never changes.
SCRIPTED_QUESTION = "How strong is each side on each front?"


# Phase 7 stage A (contracts 18.10): when a scripted leader offers peace.
SCRIPTED_PEACE_QUIET = 10        # quiet turns before a scripted peace
SCRIPTED_PEACE_REGIONS = 10      # regions each nation must hold for it

# Phase 7 stage B (contracts 19.10): each strategy's one design, (base, name).
SCRIPTED_DESIGNS = {
    "aggressor": ("tank", "Assault tank"),
    "turtle": ("infantry", "Fortress infantry"),
    "balanced": ("infantry", "Assault infantry"),
}


def scripted_design(strategy: str, unit_types: dict, stat_mult: float) -> dict | None:
    """The design ``strategy`` asks for (contracts 19.10), from its base's
    entry in the static ``unit_types``, or None when the base is not there.
    ``a`` and ``d`` are the base's attack and defense; the aggressor moves
    defense into attack up to ``floor(stat_mult * a)``, the turtle attack
    into defense likewise, the balanced splits them evenly (attack the larger
    half). Speed and max are the base's, so the points are the base's."""
    base, name = SCRIPTED_DESIGNS[strategy]
    info = unit_types.get(base)
    if not isinstance(info, dict):
        return None
    a, d = int(info["attack"]), int(info["defense"])

    def most(value: int) -> int:
        return int(math.floor(round(value * stat_mult, 9)))

    if strategy == "aggressor":
        attack = min(most(a), a + d - 1)
        defense = a + d - attack
    elif strategy == "turtle":
        defense = min(most(d), a + d - 1)
        attack = a + d - defense
    else:
        attack = -(-(a + d) // 2)
        defense = a + d - attack
    return {"name": name, "base": base, "attack": attack, "defense": defense,
            "speed": int(info["speed"]), "max_strength": int(info["max_strength"])}


@dataclass(frozen=True)
class _SeaStyle:
    lands: bool                # whether it lands at all
    transports: int            # transports kept, not counting those feeding a foothold
    warships: int              # warships kept
    max_warships: int          # ... when the enemy's known fleet is as strong as its own
    army: int = 0              # units it needs before any are set aside to land
    share: float = 0.0         # most of its army at a port to land or overseas
    advantage: float = 0.0     # strength ratio needed to land on a new coast
    land_ratio: float = 1.0    # odds needed on the beach
    hold_ratio: float = 1.0    # the landers' defence against the threat beside the beach
    sea_ratio: float = 1.5     # fleet odds needed to sail or to attack
    fears_near: bool = False   # counts enemy warships that could follow into the zone
    hunts: bool = False        # attacks weaker enemy ships anywhere in reach


SEA_STYLES = {
    "aggressor": _SeaStyle(lands=True, transports=2, warships=3, max_warships=5, army=8,
                           share=0.35, advantage=0.0, land_ratio=1.1, hold_ratio=0.3,
                           sea_ratio=1.5, hunts=True),
    "balanced": _SeaStyle(lands=True, transports=1, warships=3, max_warships=5, army=12,
                          share=0.2, advantage=1.1, land_ratio=1.3, hold_ratio=0.6,
                          sea_ratio=1.8, fears_near=True),
    "turtle": _SeaStyle(lands=False, transports=1, warships=2, max_warships=3),
}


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
        if briefing.role == "adviser" or briefing.static.get("role") == "adviser":
            # An adviser's turn (contracts 17.27): a paper, no orders, no draw.
            return LeaderResult(orders={"paper": adviser_paper(briefing)})
        if briefing.static.get("role") == "general":
            # A general's turn (contracts 17.11): his briefing only, on his
            # leader's stream, so a probe he makes is the one it would make.
            rng = rng_for(self.seed, briefing.turn, f"leader:{self.nation_id}")
            orders = _Planner(briefing, STYLES[self.strategy], self.strategy, rng,
                              role="general").plan_general()
            return LeaderResult(orders=orders)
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


def adviser_paper(briefing: Briefing) -> str:
    """The scripted adviser's paper (contracts 17.27): a strength count in a
    fixed form, built from ``briefing.situation`` alone (the limit is the
    ``paper_max_chars`` rule of the static), whatever the strategy and the
    question::

        Strength count, turn 12. Ours: 23 units [212.0], 14 regions. Enemy:
        16 regions, 9 units seen [80.5]. Fronts: r10 3 [28.0] against 5
        [44.0]; r11 2 [17.5] against 0? [0.0]; +2 more. Weakest: r11.

    Front entries follow ``situation["front"]`` for as long as the whole paper
    stays within the limit (as ``clean_quoted`` counts it); the rest are
    counted. Weakest is over every entry: the lowest own strength less enemy
    strength (rounded to one decimal, as the strengths are, so that equal
    differences tie), ties to the lowest region id."""
    sit = briefing.situation
    me = briefing.nation_id
    nations = sit.get("nations") or {}
    enemy = next((nid for nid in sorted(nations) if nid != me), None)
    ours = nations.get(me) or {}
    theirs = nations.get(enemy) or {}
    limit = (briefing.static.get("rules") or {}).get(
        "paper_max_chars", ADVISER_RULE_DEFAULTS["paper_max_chars"])
    seen_units = sit.get("enemy_units") or []
    seen = " seen" if sit.get("fog") else ""
    head = (f"Strength count, turn {sit.get('turn', briefing.turn)}. "
            f"Ours: {ours.get('units') or 0} units [{_one(ours.get('strength'))}], "
            f"{ours.get('regions') or 0} regions. "
            f"Enemy: {theirs.get('regions') or 0} regions, {len(seen_units)} units{seen} "
            f"[{_one(sum(u.get('strength') or 0 for u in seen_units))}].")
    front = sit.get("front") or []
    if not front:
        return f"{head} Fronts: none."
    entries = []
    weakest = None
    for entry in front:
        faces = entry.get("faces") or []
        enemy_ids = {uid for face in faces for uid in face.get("units") or ()}
        enemy_strength = sum(face.get("strength") or 0 for face in faces)
        unseen = "?" if any(not face.get("seen", True) for face in faces) else ""
        own_strength = entry.get("strength") or 0
        entries.append(f"{entry['region']} {len(entry.get('units') or ())} "
                       f"[{_one(own_strength)}] against {len(enemy_ids)}{unseen} "
                       f"[{_one(enemy_strength)}]")
        key = (round(own_strength - enemy_strength, 1), _region_key(entry["region"]))
        if weakest is None or key < weakest[0]:
            weakest = (key, entry["region"])
    tail = f" Weakest: {weakest[1]}."

    def paper(shown: int) -> str:
        parts = entries[:shown]
        if shown < len(entries):
            parts.append(f"+{len(entries) - shown} more")
        return f"{head} Fronts: {'; '.join(parts)}.{tail}"

    shown = 0
    while shown < len(entries):
        longer = paper(shown + 1)
        if clean_quoted(longer, limit) != longer:
            break
        shown += 1
    return paper(shown)


def _one(value) -> str:
    """A strength with one decimal."""
    return f"{float(value or 0):.1f}"


def _region_key(region_id: str) -> tuple[int, str]:
    """Region id order: r9 before r10."""
    return (len(region_id), region_id)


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
                 skip_recon: frozenset = frozenset(), role: str = "leader"):
        self.b = briefing
        self.style = style
        self.strategy = strategy
        self.rng = rng
        self.talk = talk     # message rng, fog only
        self.skip_recon = skip_recon   # memory: targets recently found empty
        static, sit = briefing.static, briefing.situation
        # Generals (contracts 17.11). ``role``: "leader" or "general" (a
        # scripted general's planner). ``staff``: a leader with a staff, which
        # plans with every unit but orders only its own. ``commanded``: the
        # units it plans with but never orders (a staff leader: its generals'
        # units; a general: the leader's units in his area).
        self.role = role
        self.staff = role == "leader" and "command" in static
        self.commanded: set[str] = set()       # staff: units under a general now
        if self.staff:
            self.commanded = {u["id"] for u in sit["my_units"] if u.get("general")}
        self.garrison_ids: set[str] = set()    # the capital garrison, held or sent there
        self.command_items: list[dict] = []    # staff: this turn's command section
        self.appointed: list[str] = []         # staff: names of the generals it appoints
        self.me = static["nation"]["id"]
        self.enemy = static["enemy"]["id"]
        self.my_capital = static["nation"]["capital"]
        self.enemy_capital = static["enemy"]["capital"]
        self.regions = static["regions"]
        self.types = static["unit_types"]
        self.terrain = static["terrain"]
        self.rules = static["rules"]
        # Designs (contracts 19.10): read only when the static has them (a
        # leader), or from a general's situation list. ``known`` is the
        # lookup by a unit's type; ``types`` stays the list the pools read.
        self.designs_on = role == "leader" and "designs" in static
        self.own_designs: list[dict] = []
        self.design_item: dict | None = None    # the design sent this turn
        self.design_fee = 0
        design_entries: list = []
        if self.designs_on:
            seen = sit.get("designs") or {}
            self.own_designs = [d for d in seen.get("own") or () if isinstance(d, dict)]
            design_entries = self.own_designs + list(seen.get("enemy") or ())
        elif role == "general" and isinstance(sit.get("designs"), list):
            design_entries = list(sit["designs"])
        self.known = self._known_types(design_entries)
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
        # A general (17.11): he orders only his units, but his nation's other
        # units in his area take room; his border is the part in his area.
        self.area: set[str] = set(self.regions)
        self.others: list[dict] = []
        if role == "general":
            self.area = set(sit.get("area") or ())
            self.others = [u for u in sit.get("other_units") or ()
                           if isinstance(u, dict) and u.get("region") in self.occupancy]
            for u in self.others:
                self.occupancy[u["region"]] += 1
            self.border = [r for r in self.border if r in self.area]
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

        # The sea (contracts 15.9); read only when the briefing has it.
        self.navy = self.supply and bool(static.get("navy"))
        self.sea_style = SEA_STYLES[strategy]
        self.ship_types: dict = {}
        self.overseas: list[set[str]] = []        # own land groups not joined to the capital
        self.enemy_overseas: list[set[str]] = []  # the enemy's, likewise
        self.operation: tuple[str, str] | None = None   # (port, target) of the landing planned
        self.landing: tuple[str, str, list[str]] | None = None   # (target, zone, units) made now
        self.scout: str | None = None             # the beach to fly recon over first
        self.port_orders = 0                      # builds wanted in the port to fill the party
        self.fleet: dict[str, dict] = {}          # ship id -> {"type", "target"?}
        self.repelling: list[str] = []
        self.ships_bought: list[str] = []
        self.cities_full = False                  # what stopped the unit builds
        # Stage B (contracts 16.9); each is empty or off without its data.
        self.islands: set[str] = set()            # static["islands"]
        self.blockades = False                    # ports earn income, so blockade matters
        self.bombard_types: list[str] = []        # ship types that bombard
        self.bombard_plan: dict[str, str] = {}    # ship id -> zone it bombards from this turn
        self.blockading: list[str] = []           # enemy ports it sails to blockade
        self.bombarding: list[str] = []           # regions its ships are sent beside
        if self.navy:
            self._setup_sea()

    # -- designs (phase 7 stage B, contracts 19.10) --------------------------

    def _known_types(self, entries: list) -> dict:
        """The static's unit types plus each design of ``entries`` as its
        base's entry with the design's name and stats (and cost, when given),
        as ``designs.unit_type`` builds it. Without designs: ``types``."""
        if not entries:
            return self.types
        known = dict(self.types)
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            key, base = entry.get("id"), entry.get("base")
            if not isinstance(key, str) or base not in self.types or key in self.types:
                continue
            info = dict(self.types[base])
            info.update({k: entry[k] for k in ("name", "attack", "defense", "speed",
                                               "max_strength", "cost") if k in entry})
            known[key] = info
        return known

    def _info(self, unit_type) -> dict:
        """The table entry of a unit's type: ``known``'s; a design id it
        knows nothing of reads as the type assumed for unseen garrisons."""
        info = self.known.get(unit_type)
        if info is not None:
            return info
        if is_design_id(unit_type) and self.types:
            prior = "infantry" if "infantry" in self.types else min(
                self.types, key=lambda t: (self.types[t]["cost"], t))
            return self.types[prior]
        return {}

    def _points_after_upkeep(self) -> int:
        """The nation's points less its staff's upkeep (17.7), taken first."""
        sit = self.b.situation
        points = sit["nations"].get(self.me, {}).get("production_points", 0)
        if self.staff:
            points -= min(points, int((sit.get("command") or {}).get("due", 0) or 0))
        return points

    def _design_rule(self, key: str):
        return (self.b.static.get("designs") or {}).get(
            key, DESIGN_RULE_DEFAULTS["design_" + key])

    def _design(self) -> dict | None:
        """This turn's design (contracts 19.10), or None: only while it has
        no design and its points after upkeep pay the fee, and only one that
        ``designs.check`` accepts on what its briefing shows."""
        if not self.designs_on or self.own_designs:
            return None
        fee = int(self._design_rule("cost"))
        if self._points_after_upkeep() < fee:
            return None
        item = scripted_design(self.strategy, self.types, float(self._design_rule("stat_mult")))
        if item is None:
            return None
        try:
            check_design(self._check_catalog(), self._check_state(), self.me, item)
        except (ValueError, KeyError, TypeError):
            return None
        return item

    def _check_catalog(self) -> Catalog:
        """The catalog ``designs.check`` needs, from the static: its land
        types, its ship ids (a name may not read as one) and the design rules."""
        units = {}
        for type_id, info in self.types.items():
            units[type_id] = UnitType(
                id=type_id, name=info.get("name", type_id), cost=int(info["cost"]),
                build_turns=int(info.get("build_turns", 1)), attack=info["attack"],
                defense=info["defense"], speed=int(info["speed"]),
                max_strength=info["max_strength"],
                terrain_attack=dict(info.get("terrain_attack") or {}),
                manpower=int(info.get("manpower", 0) or 0),
                oil=int(info.get("oil", 0) or 0), steel=int(info.get("steel", 0) or 0),
                requires=dict(info.get("requires") or {}), tech_field=info.get("field"))
        ships = {}
        for ship_id, info in (self.b.static.get("ship_types") or {}).items():
            ships[ship_id] = ShipType(
                id=ship_id, name=info.get("name", ship_id), cost=int(info.get("cost", 0)),
                manpower=0, oil=0, steel=0, build_turns=1, attack=0.0, max_strength=1.0,
                speed=1)
        rules = {"design_" + key: value
                 for key, value in (self.b.static.get("designs") or {}).items()}
        return Catalog(units=units, terrain={}, rules=rules, ships=ships)

    def _check_state(self) -> GameState:
        """The state ``designs.check`` reads: the turn before this one, and
        this nation's levels and (no) designs."""
        levels = (self.tech_levels if self.tech else
                  {f: int((v or {}).get("level", 0) or 0)
                   for f, v in (self.b.situation.get("tech") or {}).items()})
        nation = NationState(
            production_points=self._points_after_upkeep(),
            tech={f: TechState(level=level) for f, level in levels.items()},
            designs={})
        return GameState(turn=self.b.turn - 1, date="", status="running", outcome=None,
                         nations={self.me: nation}, owners={}, units={}, build_queue=[],
                         next_unit_seq=1)

    def _as_design(self, unit_type: str) -> str:
        """``unit_type``, or its own design in use on that base when the
        design costs what the base does (19.10): its men, oil and steel are
        the base's."""
        if not self.own_designs:
            return unit_type
        base = self.types.get(unit_type) or {}
        for entry in self.own_designs:
            if (entry.get("base") == unit_type and entry.get("retired") is None
                    and isinstance(entry.get("id"), str)
                    and entry.get("cost") == base.get("cost")):
                return entry["id"]
        return unit_type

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
        most = unit.get("max_strength") or self._info(unit["type"]).get("max_strength") or 1
        return max(0.0, unit["strength"] / most)

    def _attack_value(self, unit: dict, region_id: str) -> float:
        """A unit's assault power on ``region_id`` from the region it is in
        (contracts 5.2, 9.4): attack, times strength fraction, times terrain,
        times ``river_attack_mult`` when it attacks across a river."""
        info = self._info(unit["type"])
        mult = info.get("terrain_attack", {}).get(self.regions[region_id]["terrain"], 1.0)
        value = info.get("attack", 0) * self._frac(unit) * mult
        if self.river_borders and self._across_river(unit.get("region"), region_id):
            value = value * self.rules.get("river_attack_mult", 1.0)
        if self.supply and self._out_of_supply(unit):
            value = value * self.supply_mult
        return value

    def _defense_value(self, unit: dict, region_id: str) -> float:
        info = self._info(unit["type"])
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

    def _enemy_threat(self, region_id: str, known: bool = False) -> float:
        """Attack power of enemy units next to one of my regions. ``known``
        leaves out the garrisons assumed under fog."""
        total = 0.0
        for n in self.regions[region_id]["neighbors"]:
            for u in self._enemies(n, known):
                total += self._attack_value(u, region_id)
        return total

    def _enemies(self, region_id: str, known: bool = False) -> list[dict]:
        """Enemy units believed in a region; ``known``: only those seen or
        remembered, not the garrisons assumed under fog."""
        units = self.enemy_in.get(region_id, [])
        return [u for u in units if not u["id"].startswith("assumed:")] if known else units

    def _odds(self, attackers: list[dict], target: str, by_sea: bool = False,
              known: bool = False, bombard: float = 0.0) -> float:
        """Above 1 when the attackers should break the defenders first and
        within the battle's rounds (a constant-power estimate of 5.2).
        ``by_sea``: they all land (x ``landing_attack_mult``). ``known`` as in
        ``_enemies``. ``bombard``: power ships add each round (16.6)."""
        defenders = self._enemies(target, known)
        if not defenders:
            return float("inf")
        if not attackers:
            return 0.0
        origins = len({u["region"] for u in attackers})
        flank = 1 + self.rules.get("flank_bonus", 0) * (origins - 1)
        p_att = sum(self._attack_value(u, target) for u in attackers) * flank
        if by_sea:
            p_att = p_att * self._landing_mult()
        p_att = p_att + bombard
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

    def _landing_mult(self) -> float:
        """The factor on a landing unit's attack: the rule
        ``landing_attack_mult`` plus the ``landing_attack_bonus`` of its own
        levels reached (naval technology, 16.7)."""
        rule = self.rules.get("landing_attack_mult", 0.5)
        if not self.tech:
            return rule
        fields = (self.b.static.get("tech") or {}).get("fields") or {}
        bonus = sum(float(record.get("landing_attack_bonus", 0) or 0)
                    for fid in sorted(fields)
                    for record in (fields[fid].get("levels") or [])[:self.tech_levels.get(fid, 0)])
        return rule + bonus if bonus else rule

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
        # A staff leader plans its breakouts and attacks with every unit, its
        # generals' too (17.11), so its fronts fight as one; it orders only
        # its own, and the rest of the plan is for those alone.
        free = set(self.units)
        if self.supply:
            free -= self._break_out()
        free -= self._garrison()
        if self.style.border_hold >= 0:
            free -= self._hold_border(free)
        if self.navy:
            free -= self._hold_beachheads(free)
        self._attack(free)
        free -= {uid for _, ids in self.attacks for uid in ids}
        free -= self.commanded
        if self.style.border_hold < 0:
            # Holding everything on the border: attacks (retakes) chose first.
            if self.navy and self._landed_near():
                self._fill_garrison(free)     # the capital comes before the border
                free -= set(self.desired)
            free -= self._hold_border(free)
        self._fill_garrison(free)
        free -= set(self.desired)
        if self.navy:
            free -= self._repel(free)
            free -= self._plan_landing(free)
            self._plan_fleet()
        self._reserves(free)
        for uid in self.units:
            if uid not in self.commanded:
                self.desired.setdefault(uid, {"type": "hold"})
        if self.economy:
            self._settle_rail()
        if self.staff:
            self.command_items = self._command_items()
            if "adviser" in self.b.static and self.b.situation.get("adviser") is None:
                # Stage B (17.27): an adviser from turn 1, the one question,
                # last in the list; never changed, never dismissed.
                self.command_items.append({"general": None, "action": "advise",
                                           "unit_ids": [], "directive": SCRIPTED_QUESTION})
        self.design_item = self._design()
        builds = self._builds()
        if self.navy:
            builds += self._ship_builds()
        if self.fog:
            self.recon_targets = self._recon()
        if self.aviation:
            self.bomb_targets = self._bombs()
        if self.economy:
            self.constructions = self._constructions()
        orders = {"unit_orders": self._unit_orders()}
        if self.designs_on:
            # Stage B (19.10): both keys every turn, directly before builds as
            # the schema has them.
            orders["design"] = [self.design_item] if self.design_item is not None else []
            orders["retire_design"] = "none"
        orders["builds"] = builds
        orders["commentary"] = self._commentary(builds)
        if self.navy:
            orders["fleet"] = self._fleet_orders()
        if self.economy:
            orders["construct"] = [{"building": kind, "region": r}
                                   for kind, r in self.constructions]
        if self.tech and self.research_orders is not None:
            orders["research"] = self.research_orders
        if self.aviation:
            orders["bomb"] = [{"region": r} for r in self.bomb_targets]
        if self.fog:
            orders["recon"] = [{"region": r} for r in self.recon_targets]
        if self.staff:
            orders["command"] = self.command_items   # before message, as the schema has it
        if "peace" in self.b.static:
            orders["peace"] = self._peace()      # before message, as the schema has it
        if self.fog:
            orders["message"] = self._message()
        return orders

    def _peace(self) -> str:
        """The scripted peace order (contracts 18.10): the first rule that
        applies, no random draw."""
        static, sit = self.b.static, self.b.situation
        endings = sit.get("endings") or {}
        offer = (endings.get("offers") or {}).get(self.enemy)
        if offer == "surrender":
            return "accept"
        nations = sit.get("nations") or {}
        quiet = endings.get("quiet_turns") or 0
        holds = (quiet >= SCRIPTED_PEACE_QUIET
                 and all((nations.get(n) or {}).get("regions", 0) >= SCRIPTED_PEACE_REGIONS
                         for n in (self.me, self.enemy)))
        if offer is not None and holds:
            return "accept"
        if self.strategy == "balanced" and "collapse" in static \
                and (endings.get("clocks") or {}).get(self.me, 0) >= 1:
            return "offer_surrender"
        if (self.strategy in ("balanced", "turtle") and holds
                and self.b.turn >= static["peace"]["earliest_turn"]):
            return "offer_peace"
        return "none"

    # -- generals (phase 6, contracts 17.11) ---------------------------------

    def _fronts(self) -> list[list[str]]:
        """Its fronts: border regions joined through border regions, or
        through an enemy region next to both, each in region id order; the one
        with the most regions first, ties to the one holding the lowest region
        id."""
        border = set(self.border)
        seen: set[str] = set()
        fronts = []
        for start in sorted(border, key=_region_key):
            if start in seen:
                continue
            seen.add(start)
            group, queue = [], deque([start])
            while queue:
                current = queue.popleft()
                group.append(current)
                near = list(self.regions[current]["neighbors"])
                near += [m for n in self.regions[current]["neighbors"]
                         if n in self.enemy_regions for m in self.regions[n]["neighbors"]]
                for n in near:
                    if n in border and n not in seen:
                        seen.add(n)
                        queue.append(n)
            fronts.append(sorted(group, key=_region_key))
        fronts.sort(key=lambda group: (-len(group), _region_key(group[0])))
        return fronts

    def _directive(self, front: list[str], limit: int) -> str:
        """The canned directive of a front, from the leader's standing stance:
        ``Attack <target>.`` naming the enemy region its own plan attacks out
        of the front first, else the first of its attack targets next to the
        front; ``Hold.`` when there is none. A turtle names every region it
        would retake there (``Attack to retake.`` when there is none), so its
        general, whose briefing has no ``lost``, knows them. Cut to
        ``limit``."""
        cells = set(front)
        near = [t for t in self._attack_targets()
                if any(n in cells for n in self.regions[t]["neighbors"])]
        target = next((t for t, force in self.attacks
                       if any(self.units[uid]["region"] in cells for uid in force)), None)
        if target is not None:
            near = [target] + [t for t in near if t != target]
        where = ", ".join(front)
        if self.style.retake_only:
            stance = f"Attack {', '.join(near)}" if near else "Attack to retake"
        else:
            stance = f"Attack {near[0]}" if near else "Hold"
        return f"{stance}. Front: {where}."[:max(1, limit)].strip()

    def _new_general_name(self, taken: set[str]) -> str:
        """The first name of its half of ``GENERAL_NAMES`` that no general of
        the nation has (``taken``, casefolded); past the list, the names again
        with a number."""
        own = GENERAL_NAMES[0 if self.me < self.enemy else 1::2]
        number = 1
        while True:
            for name in own:
                candidate = name if number == 1 else f"{name} {number}"
                if candidate.casefold() not in taken:
                    return candidate
            number += 1

    def _command_items(self) -> list[dict]:
        """This turn's ``command`` section (17.11): each front's units to one
        general, the front with the most regions first; the rest back to the
        leader. A front's units: those standing in it and those its plan
        brings there this turn, less the capital garrison and the units of an
        attack on a shelled region or next to one (the leader's: a general
        knows nothing of the fleet)."""
        sit = self.b.situation
        generals = [g for g in sit.get("generals") or () if isinstance(g, dict)]
        standing = {g["id"]: g.get("directive") for g in generals}
        limit = (sit.get("command") or {}).get("max")
        if not isinstance(limit, int):
            limit = int(self.rules.get("command_max_generals", 0) or 0)
        longest = int(self.rules.get("directive_max_chars", 300) or 300)
        current = {uid: self.units[uid].get("general") for uid in self.units}
        names = {str(g.get("name", "")).casefold() for g in generals}
        count = len(generals)
        taken: set[str] = set()
        placed: set[str] = set()      # units given a general this turn
        items: list[dict] = []
        fronts = self._fronts()
        shelled = {uid for t, ids in self.attacks if t in self.bombarding for uid in ids}
        shelled |= {uid for t, _ in self.attacks if t in self.bombarding
                    for r in self.regions[t]["neighbors"] if self.owners.get(r) == self.me
                    for uid in self.mine_in.get(r, [])}
        on_front = {uid for front in fronts for r in front for uid in self.mine_in.get(r, [])}
        plans = []
        for front in fronts:
            cells = set(front)
            ids = [uid for r in front for uid in self.mine_in.get(r, [])
                   if uid not in self.garrison_ids and uid not in shelled]
            for uid in self.units:
                # The leader's units that reach the front this turn.
                if uid in on_front or uid in self.commanded or uid in self.garrison_ids:
                    continue
                want = self.desired.get(uid) or {}
                goal = want.get("target")
                if want.get("type") != "move" or goal not in cells:
                    continue
                here = self.units[uid]["region"]
                speed = int(self._info(self.units[uid]["type"]).get("speed", 1) or 1)
                path = self._own_path(here, goal)
                if uid in self.rail_moved or (path and len(path) <= speed):
                    ids.append(uid)
            ids = sorted(ids, key=unit_sort_key)
            if not ids:
                continue
            directive = self._directive(front, longest)
            tally: dict[str, int] = {}
            for uid in ids:
                gid = current[uid]
                if gid in standing and gid not in taken:
                    tally[gid] = tally.get(gid, 0) + 1
            gid = None
            if tally:
                gid = min(tally, key=lambda g: (-tally[g], general_sort_key(g)))
                taken.add(gid)
            plans.append([gid, ids, directive])
        # A general whose front is gone takes a front with none, before a
        # new one is appointed.
        idle = sorted((g for g in standing if g not in taken), key=general_sort_key)
        for plan in plans:
            if plan[0] is None and idle:
                plan[0] = idle.pop(0)
                taken.add(plan[0])
        for gid, ids, directive in plans:
            if gid is not None:
                placed |= set(ids)
                moving = [uid for uid in ids if current[uid] != gid]
                new = directive if directive != standing[gid] else None
                if moving or new is not None:
                    items.append({"general": gid, "action": "assign", "unit_ids": moving,
                                  "directive": new})
            elif count < limit and len(ids) >= STAFF_MIN_UNITS:
                name = self._new_general_name(names)
                names.add(name.casefold())
                count += 1
                placed |= set(ids)
                self.appointed.append(name)
                items.append({"general": name, "action": "assign", "unit_ids": ids,
                              "directive": directive})
        released = sorted((uid for uid, gid in current.items() if gid and uid not in placed),
                          key=unit_sort_key)
        if released:
            items.append({"general": None, "action": "assign", "unit_ids": released,
                          "directive": None})
        return items

    def plan_general(self) -> dict:
        """A scripted general's orders (17.11): the planner on his units and
        area, obeying the first word of his directive."""
        general = self.b.situation.get("general") or {}
        directive = general.get("directive") if isinstance(general.get("directive"), str) else ""
        word = re.match(r"[\W\d_]*([^\W\d_]*)", directive).group(1).casefold()
        attack = word != "hold"
        own = set(self.units)
        # The leader's own units in his area: planned with his, as the leader
        # plans with every unit, but never ordered.
        for u in self.others:
            if u.get("general") is None and u["id"] not in self.units:
                self.units[u["id"]] = dict(u)
                self.mine_in.setdefault(u["region"], []).append(u["id"])
        self.commanded = set(self.units) - own
        free = set(self.units)
        if self.supply:
            free -= self._break_out(attack=attack)
            free -= {uid for uid in self.commanded if self._out_of_supply(self.units[uid])}
        free -= self._garrison()
        if self.style.border_hold >= 0:
            free -= self._hold_border(free)
        if attack:
            self._attack(free)
            free -= {uid for _, ids in self.attacks for uid in ids}
        free -= self.commanded
        if self.style.border_hold < 0:
            free -= self._hold_border(free)
        self._reserves({uid for uid in free if uid not in self.desired})
        self._to_front(free)
        for uid in own:
            self.desired.setdefault(uid, {"type": "hold"})
        return {"unit_orders": self._unit_orders(), "report": self._report()}

    def _to_front(self, free: set[str]) -> None:
        """A general's units with nothing else to do: each in a front region
        of his area holds; each elsewhere walks to the nearest one with room
        (by own path, then region id), or holds when none can be reached."""
        fronts = set(self.border)
        for uid in sorted(free, key=unit_sort_key):
            here = self.units[uid]["region"]
            if uid in self.desired or here in fronts:
                continue
            options = []
            for r in self.border:
                path = self._own_path(here, r) if self._room(r) > 0 else None
                if path:
                    options.append((len(path), _region_key(r), r))
            for _, _, r in sorted(options):
                if self._move_toward(uid, r):
                    break

    def _report(self) -> str:
        """His canned report of what he ordered, within ``report_max_chars``."""
        def units(n: int) -> str:
            return f"{n} unit" if n == 1 else f"{n} units"

        mine = [(t, [uid for uid in ids if uid not in self.commanded]) for t, ids in self.attacks]
        parts = [f"attacking {t} with {units(len(ids))}" for t, ids in mine if ids]
        if self.breakouts:
            parts.append("breaking out of " + ", ".join(self.breakouts))
        attackers = {uid for _, ids in self.attacks for uid in ids}
        moving = [uid for uid in self.moved if uid not in attackers and uid not in self.commanded]
        if moving:
            parts.append(f"moving {units(len(moving))} to the front")
        holding = sum(1 for uid in self.units if uid not in self.commanded
                      and self.desired[uid].get("type") == "hold")
        if holding:
            parts.append(f"holding with {units(holding)}")
        text = ("; ".join(parts) or "no units to order").capitalize() + "."
        longest = int(self.rules.get("report_max_chars", 300) or 300)
        return text[:max(0, longest)].strip()

    def _capital_threatened(self) -> bool:
        return any(self.enemy_in.get(n) for n in self.regions[self.my_capital]["neighbors"])

    def _garrison_size(self) -> int:
        if self.owners.get(self.my_capital) != self.me:
            return 0
        size = self.style.garrison_threatened if self._capital_threatened() else self.style.garrison
        if self.navy:
            size = max(size, self._sea_garrison())
        return min(size, self.regions[self.my_capital]["capacity"])

    def _by_defense(self, ids: list[str], region_id: str) -> list[str]:
        return sorted(ids, key=lambda uid: (-self._defense_value(self.units[uid], region_id),
                                            unit_sort_key(uid)))

    def _garrison(self) -> set[str]:
        here = self.mine_in.get(self.my_capital, [])
        if self.role == "general":
            # His units the leader would keep in the capital (17.11): ranked
            # with the nation's other units there, which he sees.
            capital = self.my_capital
            pool = {uid: self.units[uid] for uid in here}
            pool.update({u["id"]: u for u in self.others if u["region"] == capital})
            ranked = sorted(pool, key=lambda uid: (
                -self._defense_value(pool[uid], capital), unit_sort_key(uid)))
            keep = [uid for uid in ranked[:self._garrison_size()] if uid in self.units]
        else:
            keep = self._by_defense(here, self.my_capital)[:self._garrison_size()]
        self.garrison_ids |= set(keep)
        for uid in keep:
            if uid not in self.commanded:    # staff: a general's unit is released instead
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

    def _advantage(self, ratio: float | None = None) -> bool:
        """Whether its strength is ``ratio`` times the enemy's as far as it
        knows; the style's ratio when none is given."""
        ratio = self.style.advantage if ratio is None else ratio
        sit = self.b.situation
        if self.role == "general":
            # He knows no nation's totals (17.9): the units of his area, his
            # nation's against the enemy's seen and last seen there.
            mine = sum(u["strength"] for u in sit["my_units"]) + sum(
                u["strength"] for u in self.others)
            theirs = sum(u["strength"] for u in sit["enemy_units"]) + sum(
                u["strength"] for u in sit.get("last_seen") or ())
            return mine >= ratio * max(theirs, 0.1)
        nations = sit["nations"]
        mine = nations.get(self.me, {}).get("strength", 0)
        if self.fog:
            # The enemy's total is hidden: what it believes, seen plus last seen.
            theirs = sum(u["strength"] for u in sit["enemy_units"]) + sum(
                u["strength"] for u in sit.get("last_seen") or ())
        else:
            theirs = nations.get(self.enemy, {}).get("strength", 0)
        return mine >= ratio * max(theirs, 0.1)

    def _deposit(self, region_id: str) -> int:
        """The oil and steel a region yields a turn (contracts 11.7); 0 when
        resources are not in play."""
        if not self.resources:
            return 0
        info = self.regions.get(region_id) or {}
        return int(info.get("oil", 0) or 0) + int(info.get("steel", 0) or 0)

    def _attack_targets(self) -> list[str]:
        """Enemy regions next to the border, in the order attacks are tried.
        A general (17.11) tries only regions of his area; a turtle general
        retakes the enemy regions his directive names (his briefing has no
        ``lost``: his leader named them)."""
        targets = sorted({n for r in self.border for n in self.regions[r]["neighbors"]
                          if n in self.enemy_regions and n in self.area})
        if self.style.retake_only:
            if self.role == "general":
                # His briefing has no ``lost``: the regions his directive
                # names are the ones his leader would retake.
                lost = set(self.b.situation.get("named") or ())
            else:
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
                    -self._info(self.units[uid]["type"]).get("speed", 1),
                    self._defense_value(self.units[uid], target), unit_sort_key(uid)))
                self._commit_attack(target, [pick])
                continue
            ordered = self._flank_order(candidates, target)
            jammed = all(self._room(o) <= 0 for o in origins)
            needed = self.style.jammed_ratio if jammed else self.style.attack_ratio
            shells, guns = self._bombard_support(target) if self.bombard_types else (0.0, [])
            force: list[str] = already
            for uid in ordered:
                if len(force) >= capacity:
                    break
                force.append(uid)
                if self._odds([self.units[u] for u in force], target,
                              bombard=shells) >= needed * 1.25:
                    break
            odds = self._odds([self.units[u] for u in force], target, bombard=shells)
            if odds >= needed:
                self._commit_attack(target, force)
                self._claim_bombard(guns, target)
            elif jammed and (best is None or odds > best[0]):
                best = (odds, target, force, guns)
        if (not self.attacks and best is not None and self.style.probe_chance > 0
                and best[0] >= self.style.probe_ratio
                and self.rng.random() < self.style.probe_chance):
            self._commit_attack(best[1], best[2])
            self._claim_bombard(best[3], best[1])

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

    def _break_out(self, attack: bool = True) -> set[str]:
        """Orders for every unit out of supply (contracts 12.8; see the module
        docstring). Returns their ids, so the rest of the plan leaves them
        alone: no own path leads out of a pocket anyway. A staff leader plans
        its generals' units too (it orders only its own); a general leaves the
        leader's units alone; ``attack`` False (a general told to hold)
        walks out but never fights out."""
        stranded: dict[str, list[str]] = {}
        for uid in sorted(self.units, key=unit_sort_key):
            if self.role == "general" and uid in self.commanded:
                continue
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
            if not attack:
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
                self.garrison_ids.add(uid)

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
        spots = sorted((r for r in self.my_regions if r in self.area),
                       key=lambda r: (self.dist_enemy_capital.get(r, far), r))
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
        if (self._capital_threatened() and self.my_capital not in threatened
                and self.my_capital in self.area):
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
        income = sit["nations"].get(self.me, {}).get("income", 0)
        # Its generals' upkeep is taken before anything is bought (17.7).
        points = self._points_after_upkeep()
        if self.design_item is not None:
            # Then the design's fee (19.4), before the builds see the points.
            self.design_fee = min(points, int(self._design_rule("cost")))
            points -= self.design_fee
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
        if self.navy:
            ship = self._battleship(points, men, oil, steel) or \
                self._early_ship(points, men, oil, steel)
            if ship is not None:
                points -= ship["cost"]
                men -= int(ship.get("manpower", 0) or 0)
                if self.resources:
                    oil -= self._resource_cost(ship, "oil")
                    steel -= self._resource_cost(ship, "steel")
        queued_in: dict[str, int] = {}
        for item in sit["build_queue"]:
            if item["unit_type"] in self.ship_types:
                continue     # a ship takes no room in the region (15.6)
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
                self.cities_full = True
                break
            if self.port_orders > 0 and space.get(self.operation[0], 0) > 0:
                city = self.operation[0]     # fills the landing party (15.9)
                self.port_orders -= 1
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
            bought.append((self._as_design(choice), city))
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
        if self.overseas:
            border = [r for r in border if not any(r in group for group in self.overseas)]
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
        wishes = self._construction_wishes()
        if self.navy:
            wishes = self._port_wishes() + wishes
        for kind, r in wishes:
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

    # -- the sea (naval step) -----------------------------------------------

    def _setup_sea(self) -> None:
        """Read ships, zones and ports, find the land groups that live off the
        sea on both sides, and give each of its own a transport to feed it."""
        static, sit = self.b.static, self.b.situation
        self.ship_types = static["ship_types"]
        self.zones = static["sea_zones"]
        self.zones_of: dict[str, list[str]] = {}
        for z in sorted(self.zones):
            for r in self.zones[z]["coast"]:
                self.zones_of.setdefault(r, []).append(z)
        self.zone_steps = {z: self._zone_hops(z) for z in self.zones}
        self.my_ships = {s["id"]: s for s in sit["my_ships"]}
        self.enemy_ships = sit["enemy_ships"]
        self.transports = [s for s in self.my_ships if self._ship(s).get("carries", 0) > 0]
        self.warships = [s for s in self.my_ships if self._ship(s).get("attack", 0) > 0]
        self.ports = {p["region"]: p["zones"] for p in sit["ports"]
                      if p["region"] not in self.my_cut_off}
        self.home = sorted({z for zones in self.ports.values() for z in zones})
        # Stage B: islands, port income (so blockade) and bombardment.
        self.islands = set(static.get("islands") or ())
        port = (static.get("buildings") or {}).get("port") or {}
        self.port_income = int(port.get("income") or 0)
        self.blockades = self.port_income > 0
        self.bombard_types = sorted(t for t, info in self.ship_types.items()
                                    if (info.get("bombard") or 0) > 0)
        self.blockaded_zones = {z for p in sit["ports"] if p.get("blockaded")
                                for z in p["zones"]} if self.blockades else set()
        self.overseas = self._land_groups(self.me, self.my_capital)
        self.enemy_overseas = self._land_groups(self.enemy, self.enemy_capital)
        self.believed_fleet = self._believed_fleet()
        self.feeding: dict[str, str] = {}      # transport -> the zone it stays in
        self.hungry: list[set[str]] = []       # groups with units that no transport feeds
        for group in self.overseas:
            if not any(self.mine_in.get(r) for r in group) or group & set(self.ports):
                continue
            if group <= self.islands:
                continue     # an island is supplied by any open zone (16.2)
            # The last ship of a zone stays: a landing takes the first (15.5).
            here = [s for s in self.transports if s not in self.feeding
                    and self.my_ships[s]["zone"] in self._shore(group)]
            if here:
                ship = max(here, key=ship_sort_key)
                self.feeding[ship] = self.my_ships[ship]["zone"]
            elif self._shore(group):
                self.hungry.append(group)

    def _ship(self, ship_id: str) -> dict:
        """The type table entry of an own ship."""
        return self.ship_types.get(self.my_ships[ship_id]["type"], {})

    def _zone_hops(self, start: str) -> dict[str, int]:
        dist = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for n in self.zones[current]["neighbors"]:
                if n not in dist:
                    dist[n] = dist[current] + 1
                    queue.append(n)
        return dist

    def _land_groups(self, nation: str, capital: str) -> list[set[str]]:
        """The nation's regions not joined to its capital by land, as groups
        of joined regions, by first id; none when it lost its capital."""
        if self.owners.get(capital) != nation:
            return []
        groups: list[set[str]] = []
        seen: set[str] = set()
        for start in [capital] + sorted(r for r in self.regions if self.owners.get(r) == nation):
            if start in seen:
                continue
            group = {start}
            queue = deque([start])
            while queue:
                for n in self.regions[queue.popleft()]["neighbors"]:
                    if n not in group and self.owners.get(n) == nation:
                        group.add(n)
                        queue.append(n)
            seen |= group
            groups.append(group)
        return groups[1:]

    def _shore(self, group: set[str]) -> list[str]:
        """The zones on a group's coast, sorted."""
        return sorted({z for r in group for z in self.zones_of.get(r, ())})

    # Fleets

    def _speed(self, ship_id: str) -> int:
        """Zones an own ship sails a turn: its ``speed`` in ``my_ships``
        (naval technology, 16.8), else its type's."""
        speed = self.my_ships[ship_id].get("speed")
        return speed if isinstance(speed, int) else self._ship(ship_id).get("speed", 1)

    def _enemy_speed(self, ship_type: str) -> int:
        """Zones an enemy ship of this type sails a turn as far as known: the
        type's speed plus the ``ship_speed_bonus`` of the enemy levels known
        (``enemy_tech_min``)."""
        speed = self.ship_types.get(ship_type, {}).get("speed", 1)
        if not self.tech:
            return speed
        fields = (self.b.static.get("tech") or {}).get("fields") or {}
        known = self.b.situation.get("enemy_tech_min") or {}
        for fid in sorted(known):
            level = int((known.get(fid) or {}).get("level", 0) or 0)
            for record in ((fields.get(fid) or {}).get("levels") or [])[:level]:
                speed += int(record.get("ship_speed_bonus", 0) or 0)
        return speed

    def _in_reach(self, ship_id: str, zone: str) -> bool:
        steps = self.zone_steps[self.my_ships[ship_id]["zone"]].get(zone, 99)
        return steps <= self._speed(ship_id)

    def _warships_at(self, zones, known: bool = False) -> list[dict]:
        """Enemy warships believed to be in any of these zones: those seen or
        remembered there, however old the sighting; and while nothing is known
        of its warships, ``HOME_FLEET`` small ones in each zone out of sight
        off the enemy capital or an enemy foothold fed by sea (not with
        ``known``)."""
        return [s for s in self.believed_fleet if s["zone"] in zones and (s["id"] or not known)]

    def _believed_fleet(self) -> list[dict]:
        known = [s for s in self.enemy_ships if self.ship_types.get(
            s["type"], {}).get("attack", 0) > 0]
        coast = {self.enemy_capital}.union(*(
            group for group in self._landed_groups() if group - self.enemy_cut_off))
        unseen = [z for z in self._shore(coast) if z not in self.b.situation["visible_zones"]]
        fighters = [t for t, info in self.ship_types.items() if info["attack"] > 0]
        if known or not fighters or not unseen:
            return known
        kind = min(fighters, key=lambda t: (self.ship_types[t]["attack"], t))
        most = self.ship_types[kind]["max_strength"]
        return [{"id": "", "type": kind, "zone": z, "strength": float(most),
                 "max_strength": most} for z in unseen for _ in range(HOME_FLEET)]

    def _fleet_weight(self, ships: list[dict]) -> float:
        """Firepower times strength."""
        power = sum(self.ship_types.get(s["type"], {}).get("attack", 0) * self._ship_frac(s)
                    for s in ships)
        return power * sum(s["strength"] for s in ships)

    def _fleet_odds(self, mine: list[dict], theirs: list[dict]) -> float:
        """Firepower times strength, ours over theirs: 1 is an even fight, and
        three destroyers against two are 2.25."""
        if not mine:
            return 0.0
        enemy = self._fleet_weight(theirs)
        return self._fleet_weight(mine) / enemy if enemy > 0 else float("inf")

    def _ship_frac(self, ship: dict) -> float:
        return ship["strength"] / (ship.get("max_strength") or 1)

    def _fit(self, ship_id: str) -> bool:
        """Whether a warship may sail out or cover a landing: recovered, or
        already with a transport that feeds a foothold."""
        ship = self.my_ships[ship_id]
        guards = ship["zone"] in self.feeding.values()
        return self._ship_frac(ship) >= (SHIP_HOME_FRAC if guards else SHIP_FIT_FRAC)

    def _escorts(self, zone: str) -> list[str]:
        """Warships fit to be in ``zone`` this turn. One beside a transport
        that feeds another foothold stays there."""
        return [s for s in self.warships if self._in_reach(s, zone) and self._fit(s)
                and s not in self.bombard_plan
                and (self.my_ships[s]["zone"] == zone
                     or self.my_ships[s]["zone"] not in self.feeding.values())]

    def _sea_safe(self, zone: str, escorts: list[str], known: bool = False) -> bool:
        """Whether these warships can cover a landing in ``zone``: never with
        none, and with a margin over the warships known there, since a drawn
        battle cancels the landing. ``known`` as in ``_warships_at``."""
        mine = [self.my_ships[s] for s in escorts]
        if not mine or self._fleet_odds(
                mine, self._warships_at({zone}, known)) < self.sea_style.sea_ratio:
            return False
        if self.sea_style.fears_near:
            return all(self._fleet_odds(mine, self._warships_at({z}, known)) >= 1.0
                       for z in self.zones[zone]["neighbors"])
        return True

    # Bombardment (stage B)

    def _bombard_support(self, target: str) -> tuple[float, list[tuple[str, str]]]:
        """The power its ships could add each round to an assault on
        ``target`` this turn (16.6), and the (ship, zone) of each: ships that
        bombard, not yet given a battle or an order, above ``SHIP_HOME_FRAC``,
        that reach a zone on the target's coast with no enemy warship
        believed in it (the nearest such zone, then by id); the strongest
        first, then by id, up to ``bombard_max_ships``."""
        options = []
        for ship in sorted(self.my_ships, key=ship_sort_key):
            info = self._ship(ship)
            here = self.my_ships[ship]
            if ((info.get("bombard") or 0) <= 0 or ship in self.bombard_plan
                    or ship in self.fleet or self._ship_frac(here) < SHIP_HOME_FRAC):
                continue
            zones = sorted((z for z in self.zones_of.get(target, ())
                            if self._in_reach(ship, z) and not self._warships_at({z})),
                           key=lambda z: (self.zone_steps[here["zone"]].get(z, 99), z))
            if zones:
                options.append((-here["strength"], ship_sort_key(ship), ship, zones[0]))
        chosen = sorted(options)[:max(0, int(self.rules.get("bombard_max_ships", 2)))]
        power = sum(self._ship(ship)["bombard"] * self._ship_frac(self.my_ships[ship])
                    for _, _, ship, _ in chosen)
        return power, [(ship, zone) for _, _, ship, zone in chosen]

    def _claim_bombard(self, guns: list[tuple[str, str]], target: str) -> None:
        """Send these ships to bombard ``target`` from these zones this turn."""
        for ship, zone in guns:
            self.bombard_plan[ship] = zone
            self._sail(ship, zone)
        if guns:
            self.bombarding.append(target)

    def _bombard_defence(self) -> None:
        """A ship that bombards with no battle of its own goes beside the own
        coastal region that most needs defending (the enemy's attack beside it
        over its defence, then by id), if it can reach a zone there with no
        enemy warship: an assault on that region is bombarded for the
        defender too (16.6). The next region when it reaches none there."""
        needs = []
        for r in sorted(self.my_regions):
            if r not in self.zones_of:
                continue
            threat = self._enemy_threat(r)
            if threat <= 0:
                continue
            defence = sum(self._defense_value(self.units[uid], r)
                          for uid in self.mine_in.get(r, []))
            needs.append((-(threat + 1) / (defence + 1), r))
        for _, r in sorted(needs):
            guns = self._bombard_support(r)[1]
            if guns:
                self._claim_bombard(guns, r)
                return

    # Footholds, its own and the enemy's

    def _hold_beachheads(self, free: set[str]) -> set[str]:
        """In each own group that lives off the sea the best defender stays in
        the region its transport or port feeds, so the rest can push out. When
        the group can take the enemy capital, it goes for that instead."""
        held: set[str] = set()
        capital = self.enemy_capital
        for group in self.overseas:
            ids = [uid for r in sorted(group) for uid in self.mine_in.get(r, []) if uid in free]
            beside = [uid for uid in ids if capital in
                      self.regions[self.units[uid]["region"]]["neighbors"]]
            force = self._flank_order(beside, capital)[:self.regions[capital]["capacity"]]
            if (force and not self.style.retake_only and self._odds(
                    [self.units[u] for u in force], capital) >= self.style.attack_ratio):
                self._commit_attack(capital, force)
                held |= set(force)
                continue
            fed = set(self.feeding.values())
            gates = [r for r in sorted(group) if self.mine_in.get(r)
                     and (r in self.ports or fed & set(self.zones_of.get(r, ())))]
            if not gates:
                continue
            gate = max(gates, key=lambda r: len(self.mine_in[r]))     # ties: first id
            if any(uid in self.desired for uid in self.mine_in[gate]):
                continue     # the border plan already keeps one there
            for uid in self._by_defense([u for u in self.mine_in[gate] if u in free], gate)[:1]:
                self.desired[uid] = {"type": "hold"}
                held.add(uid)
        return held

    def _landed_near(self) -> list[dict]:
        """Enemy units known in a group of regions without a land link to their
        capital, within ``CAPITAL_WATCH`` steps of this nation's."""
        return [u for group in self.enemy_overseas for r in sorted(group)
                if self.dist_my_capital.get(r, 99) <= CAPITAL_WATCH
                for u in self._enemies(r, known=True)]

    def _sea_garrison(self) -> int:
        """The capital garrison wanted against the sea. Nobody can land on a
        capital, but a landing next door strikes it a turn later: so the
        threatened size while a known enemy transport could reach an empty
        coast beside it, and up to 2 more against enemies that did land near
        it while its defence is below 1.2 times their attack. Otherwise
        ``SEA_GARRISON`` for a leader that lands, 0 for the turtle, whose own
        garrison is as large."""
        capital = self.my_capital
        landed = self._landed_near()
        if not landed:
            coast = self._shore({n for n in self.regions[capital]["neighbors"]
                                 if not self.mine_in.get(n)})
            exposed = any(self.zone_steps[s["zone"]].get(z, 99) <= self._enemy_speed(s["type"])
                          for s in self.enemy_ships
                          if self.ship_types.get(s["type"], {}).get("carries", 0) > 0
                          for z in coast)
            floor = SEA_GARRISON if self.sea_style.lands else 0
            return max(floor, self.style.garrison_threatened if exposed else 0)
        threat = 1.2 * sum(self._attack_value(u, capital) for u in landed)
        best = self._by_defense(self.mine_in.get(capital, []), capital)
        size = self.style.garrison_threatened
        while size < self.style.garrison_threatened + 2 and threat > sum(
                self._defense_value(self.units[uid], capital) for uid in best[:size]):
            size += 1
        return size

    def _landed_groups(self) -> list[set[str]]:
        """The enemy's footholds in this nation's own land: small groups not
        joined to its capital by land that still live off the sea or stand
        near this nation's capital. Larger ones are a lost front, and the rest
        wither by themselves."""
        lost = set(self.b.situation.get("lost") or ())
        return [group for group in self.enemy_overseas
                if len(group) <= LANDED_REGIONS and group & lost
                and (group - self.enemy_cut_off or CAPITAL_WATCH >= min(
                    self.dist_my_capital.get(r, 99) for r in group))]

    def _repel(self, free: set[str]) -> set[str]:
        """Reserves sent against enemy footholds: those beside one stay, and
        more come from up to ``REPEL_STEPS`` away until the odds reach
        ``REPEL_RATIO``. ``_attack`` strikes when the odds are there."""
        used: set[str] = set()
        for group in self._landed_groups():
            for target in sorted(group, key=lambda r: (self.dist_my_capital.get(r, 99), r)):
                camps = sorted(n for n in self.regions[target]["neighbors"]
                               if self.owners.get(n) == self.me)
                if not camps or self._attackers_of(target):
                    continue
                force = [uid for c in camps for uid in self.mine_in.get(c, [])
                         if self.desired.get(uid, {}).get("type") != "move" and uid not in used]
                used |= set(force) & free
                options = []
                for uid in sorted(free - used, key=unit_sort_key):
                    for camp in camps:
                        path = self._own_path(self.units[uid]["region"], camp)
                        if path and len(path) <= REPEL_STEPS:
                            options.append((len(path), unit_sort_key(uid), uid, camp))
                for _, _, uid, camp in sorted(options):
                    if force and self._odds([self.units[u] for u in force], target) >= REPEL_RATIO:
                        break
                    if uid in used or self._room(camp) <= 0 or not self._move_toward(uid, camp):
                        continue
                    force.append(uid)
                    used.add(uid)
                    if target not in self.repelling:
                        self.repelling.append(target)
        return used

    # Landings

    def _plan_landing(self, free: set[str]) -> set[str]:
        """This turn's landing, or the next step toward one (see the module
        docstring). Returns the units it keeps from the reserves."""
        style = self.sea_style
        if (not style.lands or not self.transports or len(self.units) < style.army
                or self._capital_threatened() or self._landed_near()):
            return set()
        self.operation = self._best_operation(free)
        if self.operation is None:
            return set()
        port, target = self.operation
        abroad = sum(len(self.mine_in.get(r, [])) for group in self.overseas for r in group
                     if r not in self.islands)     # stuck on an island: no longer a party
        places = sum(self._ship(s)["carries"] for s in self.transports
                     if s not in self.feeding or self.feeding[s] in self.zones_of[target])
        room = (self._room(target) if self.owners.get(target) == self.me
                else self.regions[target]["capacity"])
        want = min(int(len(self.units) * style.share) - abroad, places, room)
        if target in self.islands and self.owners.get(target) != self.me:
            want = min(want, self._island_room(target),
                       self._island_party(target, self._party(port, free)))
        if want < 1:
            self.operation = None
            return set()
        party = self._party(port, free)
        if target in self.islands and not self._enemies(target):
            party = party[::-1]      # the least useful unit holds an empty island
        party = party[:want]
        if len(party) >= min(PARTY_MIN, want):
            self._embark(port, target, party)
        if self.landing is not None:
            return set(party)
        short = want - len(party)
        walkers = sorted(
            (len(path), unit_sort_key(uid), uid) for uid in free
            if self.units[uid]["region"] != port
            and self._frac(self.units[uid]) >= LANDER_FRAC
            and self._enemy_threat(self.units[uid]["region"]) <= 0
            and (path := self._own_path(self.units[uid]["region"], port))
            and len(path) <= MUSTER_STEPS)
        used = set(party)
        for _, _, uid in walkers:
            if short <= 0 or self._room(port) <= 0:
                break
            if self._move_toward(uid, port):
                used.add(uid)
                short -= 1
        self.port_orders = max(0, short)
        return used

    def _party(self, port: str, free: set[str]) -> list[str]:
        """Units at the port fit to land, the most useful first, leaving
        enough there to face what threatens it."""
        here = [uid for uid in self.mine_in.get(port, []) if uid in free
                and self._frac(self.units[uid]) >= LANDER_FRAC]

        def worth(uid: str) -> tuple:
            info = self._info(self.units[uid]["type"])
            value = (info.get("defense", 0) + info.get("attack", 0)) * self._frac(self.units[uid])
            return (-value, unit_sort_key(uid))

        here.sort(key=worth)
        threat = self._enemy_threat(port)
        stay = sum(self._defense_value(self.units[uid], port)
                   for uid in self.mine_in.get(port, []) if uid not in here)
        while here and threat > stay:
            stay += self._defense_value(self.units[here[-1]], port)
            here.pop()
        if port in self.islands and here and len(here) >= len(self.mine_in.get(port, [])):
            here.pop()       # one holds the island
        return here

    def _best_operation(self, free: set[str]) -> tuple[str, str] | None:
        """The (port, target) worth working toward: first an own foothold
        short of units, else the best enemy coast the fleet can cover and the
        landers could take and hold by what is known (garrisons assumed under
        fog left out: the beach is scouted first)."""
        speed = min(self._speed(s) for s in self.transports)
        fit = [s for s in self.warships if self._fit(s)]
        strong = self._advantage(self.sea_style.advantage)
        # Taking back an island of its own is no new coast: it needs no advantage.
        retake = {r for r in (self.b.situation.get("lost") or ()) if r in self.islands}
        best = None
        for port in sorted(self.ports):
            party = self._party(port, free)
            ids = party[:PARTY_MIN]
            for target in sorted(self.zones_of):
                zone = self._landing_zone(port, target)
                if target == port or zone is None or self._steps_from(port, zone) > speed:
                    continue
                if self.owners.get(target) == self.me:
                    value = self._reinforce_value(target)
                elif ((strong or target in retake) and target != self.enemy_capital
                      and self.regions[target]["capacity"] >= self._min_party(target)
                      and not self._attackers_of(target)
                      and (target not in self.islands or self._island_room(target) > 0)
                      and self._beach_holds(target, ids, known=True, bombard=(
                          self._bombard_support(target)[0] if self.bombard_types else 0.0))):
                    value = (self._island_value(target) if target in self.islands
                             else self._beach_value(target))
                else:
                    continue
                if value <= 0 or not self._sea_safe(zone, fit):
                    continue
                key = (-value, -len(ids), port, target)
                if best is None or key < best:
                    best = key
        return None if best is None else (best[2], best[3])

    def _steps_from(self, port: str, zone: str) -> int:
        return min(self.zone_steps[z].get(zone, 99) for z in self.ports[port])

    def _landing_zone(self, port: str, target: str) -> str | None:
        """The zone of the target's coast nearest the port's own zones."""
        return min(self.zones_of.get(target, ()),
                   key=lambda z: (self._steps_from(port, z), z), default=None)

    def _reinforce_value(self, target: str) -> float:
        """Above any new beach for a foothold on this coast that has room and
        fewer than ``BEACHHEAD_UNITS`` units; else 0. Never for an island:
        units sent there are stuck, and one holds it."""
        if target in self.islands:
            return 0.0
        for group in self.overseas:
            if target in group:
                count = sum(len(self.mine_in.get(r, [])) for r in group)
                if 0 < count < BEACHHEAD_UNITS and self._room(target) > 0:
                    return 100.0 + len(self.mine_in.get(target, []))
        return 0.0

    def _beach_value(self, target: str) -> float:
        """What a foothold there is worth: enemy regions it cuts off, nearness
        to the enemy capital, a city, deposits; less where units could walk in."""
        walk = any(self.mine_in.get(n) for n in self.regions[target]["neighbors"]
                   if self.owners.get(n) == self.me)
        near = max(0, 5 - self.dist_enemy_capital.get(target, 99))
        return (1 + 2 * min(3, self._would_cut(target)) + near
                + 2 * bool(self.regions[target]["city"]) + 0.5 * self._deposit(target)
                - 4 * walk)

    def _min_party(self, target: str) -> int:
        """Units an assault on ``target`` takes at least: ``PARTY_MIN``, but
        1 on an island, where every unit sent stays."""
        return 1 if target in self.islands else PARTY_MIN

    def _island_units(self) -> int:
        """Its units standing on islands."""
        return sum(len(self.mine_in.get(r, [])) for r in self.islands)

    def _island_room(self, target: str) -> int:
        """How many more units it lets land on this enemy island: up to
        ``ISLAND_UNITS`` on islands in all, but any number to take back an
        island of its own."""
        if target in (self.b.situation.get("lost") or ()):
            return len(self.units)
        return ISLAND_UNITS - self._island_units()

    def _island_party(self, target: str, party: list[str]) -> int:
        """How many units to land on an enemy island: 1 when nobody is
        believed there, else the fewest of the party at the port that take it
        (odds at ``land_ratio``), or one more than the party has when it
        cannot."""
        if not self._enemies(target):
            return 1
        shells = self._bombard_support(target)[0] if self.bombard_types else 0.0
        units = [self.units[uid] for uid in party]
        for n in range(1, len(units) + 1):
            if self._odds(units[:n], target, by_sea=True,
                          bombard=shells) >= self.sea_style.land_ratio:
                return n
        return max(PARTY_MIN, len(units) + 1)

    def _island_value(self, target: str) -> float:
        """What an enemy island is worth as a beach (16.9): ``ISLAND_BASE``,
        half its deposits, a known port's income over 3, and
        ``ISLAND_RETAKE`` when it was its own. It cuts nothing off and leads
        nowhere by land, so it ranks below most beaches on the mainland."""
        value = ISLAND_BASE + 0.5 * self._deposit(target)
        if self.blockades and (self.known_buildings.get(target) or {}).get("port", 0) > 0:
            value += self.port_income / 3
        if target in (self.b.situation.get("lost") or ()):
            value += ISLAND_RETAKE
        return value

    def _beach_holds(self, target: str, ids: list[str], known: bool = False,
                     bombard: float = 0.0) -> bool:
        """Whether these units can take the beach and then face what stands
        beside it. With none yet, two fresh infantry are assumed. ``known``
        leaves out the garrisons assumed under fog; ``bombard`` as in
        ``_odds``."""
        units = [self.units[uid] for uid in ids]
        if len(units) < self._min_party(target):
            kind = "infantry" if "infantry" in self.types else min(self.types)
            most = self.types[kind].get("max_strength", 1)
            units = [{"id": "", "type": kind, "region": None, "strength": float(most),
                      "max_strength": most}] * PARTY_MIN
        defense = sum(self._defense_value(u, target) for u in units)
        return (self._odds(units, target, by_sea=True, known=known,
                           bombard=bombard) >= self.sea_style.land_ratio
                and defense >= self.sea_style.hold_ratio * self._enemy_threat(target, known))

    def _embark(self, port: str, target: str, party: list[str]) -> None:
        """Land now if the ships are in place, the zone can be covered and the
        beach looks takeable; else ask for recon when only the view of the
        beach is missing."""
        zone, aboard = None, []
        for ship in sorted(self.transports, key=ship_sort_key):
            # As validation matches them (15.5): transports beside the port in
            # id order, each to the nearest zone of the target's coast.
            start = self.my_ships[ship]["zone"]
            if start not in self.ports[port]:
                continue
            to = min(self.zones_of[target], key=lambda z: (self.zone_steps[start].get(z, 99), z))
            if self.zone_steps[start].get(to, 99) > self._speed(ship):
                continue
            if (zone or to) != to or self.feeding.get(ship, to) != to:
                break        # it would leave a foothold, or split the landing
            zone = to
            aboard += [ship] * self._ship(ship)["carries"]
        ids = party[:len(aboard)]
        escorts = self._escorts(zone) if ids else []
        if not ids or not self._sea_safe(zone, escorts):
            return
        own = self.owners.get(target) == self.me
        if not own and target not in self.visible:
            self.scout = target      # never blind: look first, land next turn
            return
        shells, guns = (0.0, [])
        if not own and self.bombard_types:
            shells, guns = self._bombard_support(target)
        if not own and (len(ids) < self._min_party(target)
                        or not self._beach_holds(target, ids, bombard=shells)):
            return
        self._claim_bombard(guns, target)     # an escort among them still sails to the landing zone
        for uid in ids:
            self.desired[uid] = {"type": "land", "target": target}
            self.occupancy[port] -= 1
            self.occupancy[target] += own
        self.landing = (target, zone, ids)
        for ship in aboard[:len(ids)]:
            self.fleet[ship] = self.my_ships[ship]["order"]     # the landing steers it
        for ship in escorts:
            self._sail(ship, zone)

    # The fleet

    def _sail(self, ship: str, zone: str) -> None:
        here = self.my_ships[ship]["zone"]
        self.fleet[ship] = {"type": "hold"} if here == zone else {"type": "move", "target": zone}

    def _plan_fleet(self) -> None:
        """Orders for the ships a landing did not take: feeders stay with
        their warships, the rest fight what they can beat, feed a foothold
        without a transport, or go home."""
        for ship, zone in self.feeding.items():
            if ship not in self.fleet:
                self._sail(ship, zone)
        havens = [z for z in self.home if not self._warships_at({z})]
        for ship in self.warships:
            if ship in self.fleet:
                continue
            here = self.my_ships[ship]["zone"]
            if self._ship_frac(self.my_ships[ship]) < SHIP_HOME_FRAC:
                self._sail(ship, min(havens, key=lambda z: (
                    self.zone_steps[here].get(z, 99), z), default=here))
            elif here in self.feeding.values():
                self._sail(ship, here)
        for zone in self._prey_zones():
            team = [s for s in self.warships if s not in self.fleet and self._in_reach(s, zone)
                    and (self._fit(s) or zone in self.home)]
            theirs = self._warships_at({zone})
            # Even a drawn fight ends a blockade: the zone is no longer the enemy's.
            ratio = (min(self.sea_style.sea_ratio, BREAK_RATIO) if zone in self.blockaded_zones
                     else self.sea_style.sea_ratio)
            if team and self._fleet_odds([self.my_ships[s] for s in team], theirs) >= ratio:
                for ship in team:
                    self._sail(ship, zone)
                break
        if self.sea_style.lands:
            self._feed_hungry()
        if self.bombard_types:
            self._bombard_defence()
        if self.blockades and self.sea_style.lands:
            self._blockade()
        station = self._station(havens)
        for ship in self.my_ships:
            if ship not in self.fleet:
                self._sail(ship, station or self.my_ships[ship]["zone"])

    def _blockade(self) -> None:
        """Warships with nothing else to do blockade an enemy port (16.9),
        when its warships outnumber the enemy's in sight. Those the planned
        landing needs stay: the fewest, nearest its zone first, that make it
        safe (all of them when none do). Ships that bombard stay for the land
        war. The port: an enemy port (``_enemy_ports``) not cut off, where the spare ships
        can make every zone safe against the warships seen or remembered
        (``_sea_safe``, ``known``: the blockade goes by what is in sight, not
        by the fleet assumed under fog), each zone in zone order
        taking the nearest ships left until it is; the port with the fewest
        ships needed, then the fewest steps to sail, then by id."""
        now = set(self.b.situation["visible_zones"])
        theirs = [s for s in self.enemy_ships if s["zone"] in now
                  and self.ship_types.get(s["type"], {}).get("attack", 0) > 0]
        if len(self.warships) <= len(theirs):
            return
        spare = [s for s in self.warships if s not in self.fleet and self._fit(s)
                 and s not in self.bombard_plan and self._ship(s).get("bombard", 0) <= 0]
        if self.operation is not None and spare:
            zone = self._landing_zone(*self.operation)
            keep: list[str] = []
            for s in sorted(spare, key=lambda s: (
                    self.zone_steps[self.my_ships[s]["zone"]].get(zone, 99), ship_sort_key(s))):
                if self._sea_safe(zone, keep):
                    break
                keep.append(s)
            if not self._sea_safe(zone, keep):
                return
            spare = [s for s in spare if s not in keep]
        best = None
        for r in self._enemy_ports():
            zones = self.zones_of.get(r, [])
            if r in self.enemy_cut_off or len(zones) > len(spare):
                continue
            plan: list[tuple[str, str]] | None = []
            steps = 0
            for z in zones:
                left = sorted((s for s in spare if s not in {p for p, _ in plan}), key=lambda s: (
                    self.zone_steps[self.my_ships[s]["zone"]].get(z, 99), ship_sort_key(s)))
                team: list[str] = []
                while left and not self._sea_safe(z, team, known=True):
                    team.append(left.pop(0))
                if not self._sea_safe(z, team, known=True):
                    plan = None
                    break
                plan += [(ship, z) for ship in team]
                steps += sum(self.zone_steps[self.my_ships[ship]["zone"]].get(z, 99)
                             for ship in team)
            if plan is not None and (best is None or (len(plan), steps, r) < best[0]):
                best = ((len(plan), steps, r), plan)
        if best is not None:
            self.blockading.append(best[0][2])
            for ship, zone in best[1]:
                self._sail(ship, zone)

    def _enemy_ports(self) -> list[str]:
        """The enemy's ports it knows of, by id. Under fog, with none known,
        the one the enemy starts with is guessed by the rule of 15.3 (its
        coastal city farthest from this nation's land, not the capital on a
        tie, then by id), while that region is the enemy's and out of sight."""
        known = sorted(r for r, kinds in self.known_buildings.items()
                       if (kinds or {}).get("port", 0) > 0 and self.owners.get(r) == self.enemy
                       and r in self.zones_of)
        if known or not self.fog or not self.my_regions:
            return known
        coast = [r for r in sorted(self.enemy_regions)
                 if r in self.zones_of and r not in self.islands]
        if not coast:
            return []
        dist = self._multi_hops(self.my_regions)
        choices = [r for r in coast if self.regions[r]["city"]] or coast
        guess = min(choices, key=lambda r: (-dist.get(r, 0), r == self.enemy_capital, r))
        return [] if guess in self.visible else [guess]

    def _station(self, havens: list[str]) -> str | None:
        """The home zone the idle fleet waits in, one without enemy warships:
        beside the planned landing's port and nearest its target, else where
        most of the fleet is. None when there is no such zone."""
        def crowd(zone: str) -> int:
            return sum(s["zone"] == zone for s in self.my_ships.values())
        if self.operation is not None:
            port, target = self.operation
            zone = self._landing_zone(port, target)
            beside = [z for z in self.ports[port] if z in havens]
            if beside:
                return min(beside, key=lambda z: (self.zone_steps[z].get(zone, 99), -crowd(z), z))
        return min(havens, key=lambda z: (-crowd(z), z), default=None)

    def _prey_zones(self) -> list[str]:
        """Zones worth a sea fight, in order: own port zones with enemy ships
        in view, then (not the turtle) the zones that feed an enemy foothold,
        then (the aggressor) any other zone with enemy ships in view."""
        now = set(self.b.situation["visible_zones"])
        seen = {s["zone"] for s in self.enemy_ships if s["zone"] in now}
        prey = [z for z in self.home if z in seen]
        if self.blockaded_zones:
            # A blockaded port's zones first, the most lightly held first (16.9).
            broken = sorted((z for z in prey if z in self.blockaded_zones), key=lambda z: (
                self._fleet_weight(self._warships_at({z})), z))
            prey = broken + [z for z in prey if z not in broken]
        if not self.sea_style.lands:
            return prey
        known = {s["zone"] for s in self.enemy_ships}
        for group in self._landed_groups():
            if group - self.enemy_cut_off:
                prey += sorted(self._shore(group), key=lambda z: (z not in known, z))
        if self.sea_style.hunts:
            prey += sorted(seen)
        return prey

    def _feed_hungry(self) -> None:
        """Send a free transport, with warships, to the coast of an own group
        that no transport feeds."""
        for group in self.hungry:
            for zone in self._shore(group):
                ships = [s for s in self.transports
                         if s not in self.fleet and self._in_reach(s, zone)]
                team = [s for s in self._escorts(zone)
                        if s not in self.fleet or self.my_ships[s]["zone"] == zone]
                if ships and self._sea_safe(zone, team):
                    for ship in ships[:1] + team:
                        self._sail(ship, zone)
                    break

    def _fleet_orders(self) -> list[dict]:
        groups: dict[tuple, list[str]] = {}
        for ship in sorted(self.fleet, key=ship_sort_key):
            want, have = self.fleet[ship], self.my_ships[ship].get("order") or {}
            if want.get("type") == have.get("type") and want.get("target") == have.get("target"):
                continue
            groups.setdefault((want["type"], want.get("target")), []).append(ship)
        return [{"ship_ids": ids, "action": action, "target": target}
                for (action, target), ids in groups.items()]

    # Ships and ports

    def _wanted_ships(self, have: list[str]) -> list[str]:
        """The ship types to choose the next ship from, given the types it has
        or has queued: a first warship, then transports, then warships up to
        the goal, counted in ships of the smallest warship type."""
        # Ships that bombard are bought by their own rule (_battleship) and
        # count as no escort; nothing it cannot build yet is wanted (16.4).
        fighters = {t: info["attack"] for t, info in self.ship_types.items()
                    if info["attack"] > 0 and t not in self.bombard_types}
        carriers = [t for t, info in self.ship_types.items() if info.get("carries", 0) > 0]
        if not fighters:
            return []
        unit = min(fighters.values())
        threat = {t: info["attack"] for t, info in self.ship_types.items() if info["attack"] > 0}

        def size(kinds, table=fighters) -> int:
            return sum(round(table[k] / unit) for k in kinds if k in table)

        mine, enemy = size(have), size((s["type"] for s in self.enemy_ships), threat)
        fighters = {t: a for t, a in fighters.items() if self._ship_unlocked(t)}
        carriers = [t for t in carriers if self._ship_unlocked(t)]
        need = self.sea_style.transports + len(self.feeding) - sum(k in carriers for k in have)
        if need > 0 and mine > 0 and carriers:
            return carriers
        goal = self.sea_style.warships if enemy < mine else self.sea_style.max_warships
        return [t for t in fighters if mine < goal and size([t]) <= goal - mine + 1]

    def _ship_unlocked(self, ship_type: str) -> bool:
        """Whether the nation has every level this ship type requires."""
        requires = self.ship_types.get(ship_type, {}).get("requires") or {}
        return all(self.tech_levels.get(f, 0) >= level for f, level in requires.items())

    def _battleship(self, points: int, men: int, oil: int, steel: int) -> dict | None:
        """A ship that bombards, bought before the units (16.9): only by a
        strategy that lands, with fewer of them owned or queued than can
        bombard one battle (``bombard_max_ships``), an army of
        ``BATTLESHIP_ARMY`` no weaker than the enemy's, a capital not threatened, a land front on the coast, and the points
        (after research held back), men, oil and steel to pay for it in full
        this turn. The cheapest such type that it can build. Returns its type
        table entry."""
        if (not self.bombard_types or not self.sea_style.lands
                or len(self.units) < BATTLESHIP_ARMY or not self._advantage(1.0)
                or self._capital_threatened() or self._shipyard() is None):
            return None
        most = int(self.rules.get("bombard_max_ships", 2))
        if sum(t in self.bombard_types for t in self._ships_owned()) >= most:
            return None
        front = set(self.border) | {n for r in self.border for n in self.regions[r]["neighbors"]}
        if not any(r in self.zones_of for r in front):
            return None      # no battle it could bombard
        options = [t for t in self.bombard_types if self._ship_unlocked(t)
                   and self.ship_types[t]["cost"] <= points
                   and int(self.ship_types[t].get("manpower", 0) or 0) <= men
                   and self._resource_cost(self.ship_types[t], "oil") <= oil
                   and self._resource_cost(self.ship_types[t], "steel") <= steel]
        if not options:
            return None
        choice = min(options, key=lambda t: (self.ship_types[t]["cost"], t))
        self.ships_bought.append(choice)
        return self.ship_types[choice]

    def _ships_owned(self) -> list[str]:
        return [s["type"] for s in self.my_ships.values()] + [
            item["unit_type"] for item in self.b.situation["build_queue"]
            if item["unit_type"] in self.ship_types]

    def _shipyard(self) -> str | None:
        """The port to build ships at: the planned landing's, else the first.
        One whose first zone, where a new ship appears, has enemy warships is
        no good: they would sink the ships one by one."""
        ports = [p for p in sorted(self.ports) if not self._warships_at(set(self.ports[p][:1]))]
        if self.operation is not None and self.operation[0] in ports:
            return self.operation[0]
        return ports[0] if ports else None

    def _buy_ship(self, points: int, men: int, oil: int, steel: int) -> dict | None:
        """The dearest wanted ship these can pay for, added to the purchases;
        None when there is none. Returns its type table entry."""
        options = [t for t in self._wanted_ships(self._ships_owned() + self.ships_bought)
                   if self.ship_types[t]["cost"] <= points
                   and int(self.ship_types[t].get("manpower", 0) or 0) <= men
                   and self._resource_cost(self.ship_types[t], "oil") <= oil
                   and self._resource_cost(self.ship_types[t], "steel") <= steel]
        if not options or self._shipyard() is None or self._capital_threatened():
            return None
        choice = max(options, key=lambda t: (self.ship_types[t]["cost"], t))
        self.ships_bought.append(choice)
        return self.ship_types[choice]

    def _early_ship(self, points: int, men: int, oil: int, steel: int) -> dict | None:
        """One ship paid before the units: only by a strategy that lands, with
        an army of ``EARLY_SHIP_ARMY`` units no weaker than the enemy's, no
        other ship in the queue, and for at most half of this turn's points."""
        if (not self.sea_style.lands or len(self.units) < EARLY_SHIP_ARMY
                or not self._advantage(1.0)
                or len(self._ships_owned()) > len(self.my_ships)):
            return None
        return self._buy_ship(points // 2, men, oil, steel)

    def _ship_builds(self) -> list[dict]:
        """The turn's ship builds: the early one, and more from what the units
        left above next turn's unit reserve, unless money held the units back."""
        # With every city full, next turn's units need no points kept back.
        reserve = 0 if self.cities_full else self._unit_reserve()
        while not self.short_of_money:
            info = self._buy_ship(self.points_left - reserve, self.men_left,
                                  self.oil_left, self.steel_left)
            if info is None:
                break
            self.points_left -= info["cost"]
            self.men_left -= int(info.get("manpower", 0) or 0)
            if self.resources:
                self.oil_left -= self._resource_cost(info, "oil")
                self.steel_left -= self._resource_cost(info, "steel")
        if not self.ships_bought:
            return []
        port = self._shipyard()
        return [{"unit_type": t, "region": port, "count": self.ships_bought.count(t)}
                for t in sorted(set(self.ships_bought))]

    def _port_wishes(self) -> list[tuple[str, str]]:
        """A port in a fed foothold, which frees its transport; and, with no
        port left, a new one far from the enemy, a city first."""
        if any(item.get("building") == "port"
               for item in self.b.situation.get("construction_queue") or ()):
            return []
        wishes = []
        if self.sea_style.lands:
            for group in self.overseas:
                fed = [r for r in sorted(group) if self.mine_in.get(r) and r not in self.my_cut_off
                       and set(self.zones_of.get(r, ())) & set(self.feeding.values())]
                if fed and not group & set(self.ports):
                    wishes.append(("port", max(fed, key=lambda r: len(self.mine_in[r]))))
        if not self.ports and not wishes:
            enemy_dist = self._enemy_dist()
            coast = [r for r in self.my_regions if r in self.zones_of and r not in self.my_cut_off
                     and r not in self.islands]      # no unit could walk to it
            wishes = [("port", r) for r in sorted(coast, key=lambda r: (
                not self.regions[r]["city"], -enemy_dist.get(r, 99), r))[:1]]
        return wishes

    # -- recon and messages (fog of war) -------------------------------------

    def _recon(self) -> list[str]:
        """Recon targets for this turn (see the module docstring)."""
        cost = int(self.rules.get("recon_cost", 8))
        limit = int(self.rules.get("recon_per_turn", 1))
        radius = int(self.rules.get("recon_radius", 1))
        points = self.points_left
        if self.scout is not None and points >= cost and limit > 0:
            return [self.scout]    # the beach, the turn before a landing (15.9)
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
            if uid in self.commanded:
                continue     # staff: its general orders it (17.11)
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
        if self.landing is not None:
            target, _, ids = self.landing
            word = "unit" if len(ids) == 1 else "units"
            verb = "shipping" if self.owners.get(target) == self.me else "landing"
            parts.append(f"{verb} {len(ids)} {word} {'to' if verb == 'shipping' else 'at'} {target}")
        if self.repelling:
            parts.append("closing in on the landing at " + ", ".join(self.repelling))
        if self.bombarding:
            parts.append("ships to bombard " + ", ".join(self.bombarding))
        if self.blockading:
            parts.append("blockading " + ", ".join(self.blockading))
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
        if self.appointed:
            parts.append("appointing " + ", ".join(self.appointed))
        if not parts:
            parts.append("holding positions")
        stance = {"aggressor": "pressing toward the enemy capital",
                  "balanced": "holding the line and striking weak points",
                  "turtle": "holding the border"}[self.strategy]
        return f"{name} is {stance}: " + "; ".join(parts) + "."
