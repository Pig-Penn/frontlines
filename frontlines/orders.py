"""Checking a leader's orders (docs/contracts.md sections 4, 6.4, 7.3, 7.4, 7.6).

``validate_orders`` takes whatever a leader sent (normally the parsed JSON
orders object) and returns the orders the engine will carry out, plus a list
of rejections ``{"order": {...}, "reason": "text"}``. It never raises on bad
leader input: wrong types, nulls, nested junk, unknown ids and huge numbers
are all turned into rejections. Each reason is a short sentence written to
the leader, because it is shown to that leader in its next briefing.

Choices made where section 4 is silent:

- A section that is missing or ``null`` is treated as empty, without a
  rejection. A section of any other wrong type is dropped with a rejection.
- Unknown keys, at the top level or inside an item, are ignored (except
  ``peace`` while peace is off, which phase 7 rejects).
- A ``hold`` order ignores its ``target``.
- A ``move`` whose target is the region the unit already stands in becomes a
  ``hold`` (the unit has already reached its target).
- A unit id repeated within one list counts once. A unit named in several
  items gets the order of the last one.
- A build's ``count`` that is missing or ``null`` means 1. A float with no
  fractional part (``2.0``) is read as that whole number.
- A rejection's ``order`` is always an object. It echoes what was sent in a
  bounded, JSON-safe form: long strings and lists are cut, non-finite numbers
  become text. Something that is not an object is wrapped in the key it came
  under: ``{"orders": ...}`` for the whole reply, ``{"unit_orders": [item]}``
  or ``{"builds": [item]}`` for one item, and likewise for a bad section.

Phase 2 (fog of war) adds two sections, ``recon`` and ``message``:

- Recon items are checked one by one, in order, after every build: with fog
  off each item is rejected; otherwise an item must be an object with a known
  ``region``, the nation may fly at most ``recon_per_turn`` missions, and each
  needs ``recon_cost`` points from what the builds left. A ``recon`` section
  that is not a list is dropped with a rejection, fog or no fog, as for any
  other section. The same region may be named twice (two missions, both
  paid) when the limit allows it.
- ``message`` must be a string or null. It is stripped, blank becomes None,
  and it is cut to ``MESSAGE_LIMIT`` characters. With fog off a message that
  is still non-null after stripping is rejected; a blank one is just None.
- Phase 1's reason sentences are unchanged, since they are written into turn
  files that must stay byte-identical with fog off.
- ``ORDERS_JSON_SCHEMA`` is phase 1's schema, untouched. ``ORDERS_JSON_SCHEMA_FOG``
  is a copy with ``recon`` and ``message`` added; ``orders_schema(fog)`` picks
  one.

Phase 4 stage A (economy, contracts 10.5) adds ``construct``:

- With ``settings.economy`` on, a build also costs the unit type's
  ``manpower`` in men, checked in order with the points (a count that can pay
  for fewer units accepts what it can and names whichever ran short; points
  when both did), and the unit cap is not checked. Constructions are checked
  last, after builds and recon, each spending from the points they left.
  ``orders_schema(fog, economy)`` adds a required ``construct`` after
  ``builds`` and ``recon``; with the economy off it returns the same schema
  objects as before.
- With the economy off, a ``construct`` that is present and not empty is
  rejected as a whole, once (``NO_ECONOMY_REASON``). A ``construct`` that is
  not a list is dropped with a rejection either way, as for other sections.
- A construct item's rejection echoes the item itself (bounded, as above).
  An unknown region gets its own reason; checks that read the queue, the
  level and the points come after the ownership check.

Phase 4 stage B (oil and steel, contracts 11.4), only when
``model.uses_resources`` is true (economy on and a map with deposits):

- A build also costs its unit type's ``oil`` and ``steel`` per unit, and a
  construction its building's, checked in order with points and men: each
  accepted item lowers the stock left for the next (builds, then
  constructions; recon costs neither). A count that can pay for fewer units
  accepts what it can.
- A rejection names the first of points, men, oil and steel that the next
  unit could not pay for: "not enough oil (needs 2, has 1)", where "needs" is
  one unit's or one level's cost and "has" what is left after the accepted
  part. The points and men reasons are stage A's.
- Without resources in play the catalog's oil and steel are ignored, so a
  stage A game gives the same results and reasons as before.

Phase 4 stage C (supply, contracts 12.4), only when ``supply.uses_supply``:

- A build in a city that is cut off from the nation's capital, and a
  construct item in a cut-off region, are rejected with ``cut_off_reason``,
  judged on the state given (``supply.cut_off``). The check comes right after
  ownership and before the count, points, men, oil and steel, so the item
  spends nothing. Without supply in play nothing changes.

A build of a land unit in a city that its staying units and the finished ones
already waiting there fill is rejected right after that check, in every game
(contracts 21, ``_blocked_reason``).

Phase 5 stage A (tech, contracts 13.5), only when ``tech.uses_tech``; the
catalog is first passed through ``Catalog.for_settings``, so with tech off
nothing below exists:

- A ``research`` section is ``null`` (keep the standing allocation) or an
  object that replaces it. Its entries are checked one by one in sorted key
  order and a bad one is rejected on its own. A section of any other type is
  rejected whole. Without tech in play a ``research`` key is rejected whole.
- A build whose unit type needs a tech level the nation lacks is rejected
  right after the unit type is known ("medium_tank needs armor 1 (you have
  armor 0)").
- A factory may be built up to ``tech.factory_max_level`` of the nation.

Phase 5 stage B (aviation, contracts 14.2), only with tech in play:

- A ``bomb`` section is a list of ``{"region": id}`` items, checked one by one
  in order after recon (shape and region, aviation, the per-turn limit, an
  enemy region, range, a repeat, points). A section that is not a list is
  rejected whole; without tech in play any ``bomb`` that is not null is
  rejected whole. Constructions are checked against the points bombing left.

The naval step (contracts 15.5), only when ``naval.uses_navy``:

- ``fleet`` has the shape and the checks of ``unit_orders``, with ``ship_ids``
  and zones. A section that is not a list is rejected whole; without navy in
  play any ``fleet`` that is not null is.
- The action ``land`` is a one-shot order. The target's own checks (known, on
  a coast, not an enemy capital) reject the item once. After all unit orders
  are read, ``naval.plan_landing`` matches the rest to transports, and each
  unit it refuses gets its own rejection, in unit id order, after those of the
  unit orders. A rejected order changes nothing: a unit whose landing is
  refused keeps the ``move`` or ``hold`` an earlier item gave it, if any.
  Without navy ``land`` is an unknown action, with the reason it always had.
- A ship type in ``builds`` needs a region of the nation's with a port. The
  owner is checked first, so a reason never tells of an enemy port. Points,
  men, oil and steel are checked in order with the units.
- A ``coastal`` building is rejected inland, right after the ownership check.
- ``orders_schema(..., navy=True)`` adds ``land`` and a required ``fleet``.
- A ``recon`` item may name a sea zone (15.7), at the same cost and within the
  same limit. Without navy a zone id gets the reason an unknown region gets,
  even on a map that has zones.
- Stage B (16.4): a ship type whose ``requires`` the nation lacks is rejected
  as such a unit type is ("cruiser needs naval 1 (you have naval 0)"), before
  the region is looked at. The ``naval`` field is researched like any other.

Phase 6 stage A (generals, contracts 17.4 to 17.6):

- A ``command`` section is checked item by item, in order, each on what the
  earlier ones left (``CommandItem``: appoint, assign, release, dismiss). A
  section that is not a list is rejected whole; one that is not empty from a
  nation without a staff (or with command off) is rejected whole
  (``NO_COMMAND_REASON``). Its items are checked after the unit orders and
  landings and before the fleet, so their rejections come in that place.
  ``CommandItem.unit_ids`` are sorted by id.
- An ``assign`` to a general the nation has whose directive is empty once
  cleaned keeps his standing directive (``directive`` None), as a null one
  does; a new general's is rejected.
- With command in play, builds, recon, bombing and constructions are checked
  against the points less ``command.upkeep`` (taken first, 17.7).
- ``validate_general_orders`` checks a general's orders (17.5);
  ``GENERAL_ORDERS_JSON_SCHEMA`` is their schema and ``schema_for(static)`` the
  one place that turns a briefing's ``static`` into a schema (17.6).

Phase 6 stage B (the standing adviser, contracts 17.20 to 17.22):

- For a nation with an adviser seat a ``command`` item may also be
  ``advise`` (the question in ``directive``; ``CommandItem`` action
  ``advise``) or ``dismiss`` with ``"general": null`` (``dismiss_adviser``),
  checked in order with the others, on whether the nation has an adviser
  once the earlier items are applied. A nation without the seat keeps stage
  A's actions and reasons.
- The upkeep taken off before builds is ``command.upkeep``, which holds the
  adviser's share.
- ``validate_adviser_paper`` reads an adviser's reply; ``ADVISER_JSON_SCHEMA``
  is its schema, which ``schema_for`` gives for ``role`` ``adviser``. A
  leader's static with both ``command`` and ``adviser`` gets the ``command``
  property with the three-value enum.

Phase 7 stage A (collapse and structured peace, contracts 18.4):

- With peace in play a leader's orders take one ``peace`` value,
  ``"none"``, ``"offer_peace"``, ``"offer_surrender"`` or ``"accept"``,
  read leniently by ``endings.normalize_peace`` (case, spacing, null and
  ``""`` as nothing). ``accept`` with no enemy offer standing, and
  ``offer_peace`` before ``peace_earliest_turn``, are rejected. With peace
  off a ``peace`` key other than nothing is rejected. Generals and advisers
  never send one; ``schema_for`` adds the property only to a leader's schema
  when the static has ``peace``.

Phase 7 stage B (leader-designed units, contracts 19.4):

- ``validate_orders`` merges the catalog with the state's designs once
  (``designs.with_designs``): every lookup by a type reads the merged one, the
  list of types in an unknown-type reason the un-merged one plus the nation's
  own designs in use.
- ``retire_design`` and then ``design`` are checked after the command items
  and the upkeep, directly before the builds; the design's fee is taken from
  the points the builds then see. A design is built by its id from the turn
  after it was made; a retired design, this turn's new id, a design's name
  and another nation's design id are each refused with their own reason.
- Choice where 19.4 is silent: a design retired by this turn's
  ``retire_design`` counts as retired for this turn's builds, as the engine
  retires it before the builds.
- ``schema_for`` adds ``design`` and ``retire_design`` directly before
  ``builds`` when the static has ``designs``.
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field, replace

from .command import (
    check_general_name,
    clean_line,
    clean_quoted,
    find_general,
    has_adviser_seat,
    has_staff,
    upkeep as command_upkeep,
)
from .designs import (
    by_number,
    check as check_design,
    live as live_designs,
    next_design_id,
    uses_designs,
    with_designs,
)
from .endings import normalize_peace
from .model import (
    Catalog,
    Design,
    GameMap,
    GameState,
    Settings,
    UnitOrder,
    general_sort_key,
    ship_sort_key,
    unit_sort_key,
    uses_resources,
)
from .naval import (
    Landing,
    has_port,
    is_coastal,
    landing_target_problem,
    plan_landing,
    uses_navy,
)
from .supply import cut_off, uses_supply
from .tech import (
    bomb_missions,
    factory_max_level,
    region_distance,
    requirement_unmet,
    ship_requirement_unmet,
    uses_tech,
)

COMMENTARY_LIMIT = 500
MESSAGE_LIMIT = 1000

NO_FOG_REASON = "there is no fog of war in this game"
NO_MESSAGES_REASON = "there are no messages in this game"
NO_ECONOMY_REASON = "there are no buildings in this game"
NO_TECH_REASON = "there is no research in this game"
NO_BOMBING_REASON = "there is no bombing in this game"
NO_NAVY_REASON = "there is no navy in this game"
NO_COMMAND_REASON = "you have no generals in this game"
NO_PEACE_REASON = "there is no peace in this game; the peace order was ignored"
NO_OFFER_REASON = "there is no enemy offer to accept; the peace order was ignored"
NO_DESIGNS_REASON = "there are no designs in this game"
BAD_PEACE = object()          # normalize_peace refused the value


def cut_off_reason(region_id: str) -> str:
    """Why nothing can be built in a cut-off region (contracts 12.4)."""
    return f"{region_id} is cut off from your capital; nothing can be built there"

# Bounds for echoing a rejected item back (keeps turn files and briefings small).
_ECHO_STRING = 120
_ECHO_ITEMS = 20
_ECHO_DEPTH = 4
_ECHO_INT_BITS = 512     # larger ints are described, not printed (154 digits at most)
_SHOW_LIMIT = 40

_PLAIN = re.compile(r"[A-Za-z0-9_.:-]+")


@dataclass
class ValidOrders:
    unit_orders: dict[str, UnitOrder] = field(default_factory=dict)  # unit id -> new standing order
    builds: list[tuple[str, str]] = field(default_factory=list)      # (unit_type, region), one per unit
    commentary: str = ""
    recon: list[str] = field(default_factory=list)                   # phase 2: recon targets, in order
    message: str | None = None                                       # phase 2: text for the enemy leader
    construct: list[tuple[str, str]] = field(default_factory=list)   # phase 4: (building, region), in order
    research: dict[str, int] | None = None                           # phase 5: None keeps the allocation
    bomb: list[str] = field(default_factory=list)                    # phase 5 stage B: bombed regions, in order
    fleet: dict[str, UnitOrder] = field(default_factory=dict)        # naval: ship id -> new standing order
    landings: dict[str, Landing] = field(default_factory=dict)       # naval: unit id -> (target, ship id, zone)
    command: list["CommandItem"] = field(default_factory=list)       # phase 6: accepted items, in order
    peace: str | None = None                                         # phase 7: "offer_peace" | "offer_surrender" | "accept"
    design: Design | None = None          # stage B: the accepted design, priced
    retire_design: str | None = None      # stage B: the id of an own design to retire


@dataclass
class CommandItem:
    """One accepted item of a leader's ``command`` section (contracts 17.4)."""
    action: str                    # "appoint" | "assign" | "release" | "dismiss"
                                   # | "advise" | "dismiss_adviser" (stage B, 17.20):
                                   # advise: directive is the question, cleaned,
                                   # or None to keep the standing one; name None,
                                   # unit_ids []. dismiss_adviser: all defaults.
    name: str | None = None        # appoint: the new name, checked; assign and
                                   # dismiss: the general's name as stored, or
                                   # as appointed earlier in this list; release: None
    unit_ids: list[str] = field(default_factory=list)   # sorted by id; [] for dismiss
    directive: str | None = None   # appoint: the directive, cleaned; assign:
                                   # the new one, cleaned, or None to keep; else None


@dataclass
class GeneralOrders:
    """A general's accepted orders (contracts 17.5)."""
    unit_orders: dict[str, UnitOrder] = field(default_factory=dict)   # by unit id
    report: str = ""


ORDERS_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "unit_orders": {
            "type": "array",
            "description": "New standing orders. List only units whose order should change.",
            "items": {
                "type": "object",
                "properties": {
                    "unit_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Ids of your units, such as \"u12\".",
                    },
                    "action": {"type": "string", "enum": ["move", "hold"]},
                    "target": {
                        "type": ["string", "null"],
                        "description": "Region id for move, such as \"r07\"; null for hold.",
                    },
                },
                "required": ["unit_ids", "action", "target"],
                "additionalProperties": False,
            },
        },
        "builds": {
            "type": "array",
            "description": "One-shot builds, checked in order. Only in cities you own.",
            "items": {
                "type": "object",
                "properties": {
                    "unit_type": {"type": "string"},
                    "region": {"type": "string"},
                    "count": {"type": "integer"},
                },
                "required": ["unit_type", "region", "count"],
                "additionalProperties": False,
            },
        },
        "commentary": {
            "type": "string",
            "description": "One or two sentences for the war diary.",
        },
    },
    "required": ["unit_orders", "builds", "commentary"],
    "additionalProperties": False,
}


def _fog_schema() -> dict:
    """Phase 1's schema plus ``recon`` and ``message`` (contracts 7.6), with
    the keys in the order the briefing shows them."""
    base = copy.deepcopy(ORDERS_JSON_SCHEMA)
    properties = base["properties"]
    fog_properties = {
        "unit_orders": properties["unit_orders"],
        "builds": properties["builds"],
        "recon": {
            "type": "array",
            "description": "Recon missions, paid from production points after builds. "
                           "Empty for none.",
            "items": {
                "type": "object",
                "properties": {
                    "region": {
                        "type": "string",
                        "description": "Region id to reconnoitre, such as \"r17\".",
                    },
                },
                "required": ["region"],
                "additionalProperties": False,
            },
        },
        "message": {
            "type": ["string", "null"],
            "description": "A message for the enemy leader, delivered next turn; null for none.",
        },
        "commentary": properties["commentary"],
    }
    base["properties"] = fog_properties
    base["required"] = list(fog_properties)
    return base


ORDERS_JSON_SCHEMA_FOG: dict = _fog_schema()

_CONSTRUCT_PROPERTY: dict = {
    "type": "array",
    "description": "Buildings to construct, paid from production points after builds and "
                   "recon. Empty for none.",
    "items": {
        "type": "object",
        "properties": {
            "building": {"type": "string",
                         "description": "Building kind, such as \"fort\"."},
            "region": {"type": "string",
                       "description": "A region you own, such as \"r05\"."},
        },
        "required": ["building", "region"],
        "additionalProperties": False,
    },
}


def _economy_schema(base: dict) -> dict:
    """``base`` plus a required ``construct`` (contracts 10.5), placed after
    ``builds`` and ``recon``, the order the engine spends points in."""
    schema = copy.deepcopy(base)
    properties = {}
    for key, prop in schema["properties"].items():
        if key in ("message", "commentary") and "construct" not in properties:
            properties["construct"] = copy.deepcopy(_CONSTRUCT_PROPERTY)
        properties[key] = prop
    schema["properties"] = properties
    schema["required"] = list(properties)
    return schema


ORDERS_JSON_SCHEMA_ECONOMY: dict = _economy_schema(ORDERS_JSON_SCHEMA)
ORDERS_JSON_SCHEMA_FOG_ECONOMY: dict = _economy_schema(ORDERS_JSON_SCHEMA_FOG)


def _research_property(tech_fields) -> dict:
    """The ``research`` entry of a tech game's schema (contracts 13.5): every
    field a required integer, the whole object nullable (null keeps the
    standing allocation)."""
    return {
        "type": ["object", "null"],
        "description": "Points a turn for each field, a standing allocation paid after "
                       "builds, recon and constructions. An object replaces it (a field "
                       "left at 0 stops); null keeps it.",
        "properties": {fid: {"type": "integer"} for fid in tech_fields},
        "required": list(tech_fields),
        "additionalProperties": False,
    }


def _bomb_property() -> dict:
    """The ``bomb`` entry of a tech game's schema (contracts 14.2)."""
    return {
        "type": "array",
        "description": "Bombing missions, paid from production points after builds and "
                       "recon. Empty for none.",
        "items": {
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "An enemy region in range to bomb, such as \"r17\".",
                },
            },
            "required": ["region"],
            "additionalProperties": False,
        },
    }


def _navy_schema(base: dict) -> dict:
    """``base`` with navy in play (contracts 15.5): the action ``land`` and a
    required ``fleet`` right after ``unit_orders``."""
    schema = copy.deepcopy(base)
    properties = {}
    for key, prop in schema["properties"].items():
        properties[key] = prop
        if key == "unit_orders":
            item = prop["items"]["properties"]
            item["action"]["enum"] = ["move", "hold", "land"]
            item["target"]["description"] = (
                "Region id for move or land, such as \"r07\"; null for hold.")
            properties["fleet"] = {
                "type": "array",
                "description": "New standing orders for ships. List only ships whose order "
                               "should change.",
                "items": {
                    "type": "object",
                    "properties": {
                        "ship_ids": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Ids of your ships, such as \"n3\".",
                        },
                        "action": {"type": "string", "enum": ["move", "hold"]},
                        "target": {
                            "type": ["string", "null"],
                            "description": "Sea zone id for move, such as \"s03\"; "
                                           "null for hold.",
                        },
                    },
                    "required": ["ship_ids", "action", "target"],
                    "additionalProperties": False,
                },
            }
        elif key == "recon":
            prop["items"]["properties"]["region"]["description"] = (
                "Region or sea zone id to reconnoitre, such as \"r17\" or \"s03\".")
        elif key == "builds":
            prop["description"] = ("One-shot builds, checked in order. Units only in cities "
                                   "you own, ships only in regions you own with a port.")
    schema["properties"] = properties
    schema["required"] = list(properties)
    return schema


def orders_schema(fog: bool, economy: bool = False,
                  tech_fields: tuple[str, ...] | list[str] = (),
                  navy: bool = False) -> dict:
    """The orders schema for a game with fog of war and the economy on or
    off. With the economy off it is exactly the earlier schema. With
    ``tech_fields`` (the catalog's field ids, tech in play) it also has a
    required, nullable ``research`` object after ``construct`` (13.5) and a
    required ``bomb`` array after ``recon`` (``builds`` without fog, 14.2)
    when the fields include ``aviation`` (a stage A catalog has no bombing,
    so its schema is stage A's, 14.8); an empty ``tech_fields`` leaves the
    schema exactly as before phase 5. With ``navy`` (which, like the tech
    fields, needs the economy) the actions gain ``land`` and a required
    ``fleet`` array follows ``unit_orders`` (15.5)."""
    if navy and economy:
        return _navy_schema(orders_schema(fog, economy, tech_fields))
    if economy:
        base = ORDERS_JSON_SCHEMA_FOG_ECONOMY if fog else ORDERS_JSON_SCHEMA_ECONOMY
        if not tech_fields:
            return base
        schema = copy.deepcopy(base)
        properties = {}
        after_bomb = "recon" if fog else "builds"
        for key, prop in schema["properties"].items():
            properties[key] = prop
            if key == after_bomb and "aviation" in tech_fields:
                properties["bomb"] = _bomb_property()
            if key == "construct":
                properties["research"] = _research_property(sorted(tech_fields))
        schema["properties"] = properties
        schema["required"] = list(properties)
        return schema
    return ORDERS_JSON_SCHEMA_FOG if fog else ORDERS_JSON_SCHEMA


# Phase 6 stage A (contracts 17.4): the leader's command section.
_COMMAND_PROPERTY: dict = {
    "type": "array",
    "description": "Changes to your generals, applied in order after this turn's unit orders.",
    "items": {
        "type": "object",
        "properties": {
            "general": {"type": ["string", "null"]},
            "action": {"type": "string", "enum": ["assign", "dismiss"]},
            "unit_ids": {"type": "array", "items": {"type": "string"}},
            "directive": {"type": ["string", "null"]},
        },
        "required": ["general", "action", "unit_ids", "directive"],
        "additionalProperties": False,
    },
}

# A general's orders (contracts 17.5): base unit orders and a report.
GENERAL_ORDERS_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "unit_orders": copy.deepcopy(ORDERS_JSON_SCHEMA["properties"]["unit_orders"]),
        "report": {
            "type": "string",
            "description": "Your report to your leader, read next turn.",
        },
    },
    "required": ["unit_orders", "report"],
    "additionalProperties": False,
}

# Stage B (contracts 17.20): the property for a nation with an adviser seat,
# whose action enum also holds "advise".
_ADVISER_COMMAND_PROPERTY: dict = copy.deepcopy(_COMMAND_PROPERTY)
_ADVISER_COMMAND_PROPERTY["items"]["properties"]["action"]["enum"] = [
    "assign", "dismiss", "advise"]

# The adviser's reply (contracts 17.21): his paper and nothing else.
ADVISER_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {"paper": {"type": "string",
                             "description": "Your answer to your leader's question, read next turn."}},
    "required": ["paper"],
    "additionalProperties": False,
}

_COMMAND_SCHEMAS: dict[tuple, dict] = {}


def _with_command(base: dict, adviser: bool = False) -> dict:
    """``base`` with the ``command`` property inserted directly before
    ``message`` (before ``commentary`` without one) and required there; with
    ``adviser`` the property's action enum holds ``advise`` too (17.20)."""
    schema = copy.deepcopy(base)
    anchor = "message" if "message" in schema["properties"] else "commentary"
    command = _ADVISER_COMMAND_PROPERTY if adviser else _COMMAND_PROPERTY
    properties = {}
    for key, prop in schema["properties"].items():
        if key == anchor:
            properties["command"] = copy.deepcopy(command)
        properties[key] = prop
    schema["properties"] = properties
    required = []
    for key in schema["required"]:
        if key == anchor:
            required.append("command")
        required.append(key)
    schema["required"] = required
    return schema


_PEACE_PROPERTY: dict = {
    "type": "string",
    "enum": ["none", "offer_peace", "offer_surrender", "accept"],
    "description": "See PEACE.",
}

_PEACE_SCHEMAS: dict[tuple, dict] = {}


def _with_peace(base: dict) -> dict:
    """``base`` with the ``peace`` property inserted directly before
    ``message`` (before ``commentary`` without one) and required there
    (contracts 18.4)."""
    schema = copy.deepcopy(base)
    anchor = "message" if "message" in schema["properties"] else "commentary"
    properties = {}
    for key, prop in schema["properties"].items():
        if key == anchor:
            properties["peace"] = copy.deepcopy(_PEACE_PROPERTY)
        properties[key] = prop
    schema["properties"] = properties
    required = []
    for key in schema["required"]:
        if key == anchor:
            required.append("peace")
        required.append(key)
    schema["required"] = required
    return schema


_DESIGN_PROPERTY: dict = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "base": {"type": "string"},
                       "attack": {"type": "integer"}, "defense": {"type": "integer"},
                       "speed": {"type": "integer"}, "max_strength": {"type": "integer"}},
        "required": ["name", "base", "attack", "defense", "speed", "max_strength"],
        "additionalProperties": False,
    },
}
_RETIRE_DESIGN_PROPERTY: dict = {"type": "string"}

_DESIGNS_SCHEMAS: dict[tuple, dict] = {}


def _with_designs(base: dict) -> dict:
    """``base`` with the ``design`` and ``retire_design`` properties inserted
    directly before ``builds`` and required there (contracts 19.4)."""
    schema = copy.deepcopy(base)
    properties = {}
    for key, prop in schema["properties"].items():
        if key == "builds":
            properties["design"] = copy.deepcopy(_DESIGN_PROPERTY)
            properties["retire_design"] = copy.deepcopy(_RETIRE_DESIGN_PROPERTY)
        properties[key] = prop
    schema["properties"] = properties
    required = []
    for key in schema["required"]:
        if key == "builds":
            required += ["design", "retire_design"]
        required.append(key)
    schema["required"] = required
    return schema


def schema_for(static: object) -> dict:
    """The JSON schema of what the reader of a briefing whose ``static`` dict
    this is must send (contracts 17.6, 17.22). A general's static gives
    ``GENERAL_ORDERS_JSON_SCHEMA``, an adviser's ``ADVISER_JSON_SCHEMA``; a
    leader's gives ``orders_schema`` for its flags, with the ``command``
    property when the static has ``command`` (its enum with ``advise`` when
    it also has ``adviser``). Anything that is not a dict reads as a leader's
    static with every flag off. Callers must not change the result."""
    if not isinstance(static, dict):
        return orders_schema(False)
    if static.get("role") == "general":
        return GENERAL_ORDERS_JSON_SCHEMA
    if static.get("role") == "adviser":
        return ADVISER_JSON_SCHEMA
    tech = static.get("tech")
    fields = tech.get("fields") if isinstance(tech, dict) else None
    tech_fields = (tuple(sorted(f for f in fields if isinstance(f, str)))
                   if isinstance(fields, dict) else ())
    flags = (bool(static.get("fog")), bool(static.get("economy", False)), tech_fields,
             bool(static.get("navy", False)))
    base = orders_schema(*flags)
    if "command" in static:
        key = (flags, "adviser" in static)
        if key not in _COMMAND_SCHEMAS:
            _COMMAND_SCHEMAS[key] = _with_command(base, adviser=key[1])
        base = _COMMAND_SCHEMAS[key]
    if "peace" in static:
        # Phase 7 (18.4): the peace property goes in after the command one.
        key = (flags, "command" in static, "adviser" in static)
        if key not in _PEACE_SCHEMAS:
            _PEACE_SCHEMAS[key] = _with_peace(base)
        base = _PEACE_SCHEMAS[key]
    if "designs" in static:
        # Stage B (19.4): after the command and peace insertions.
        key = (flags, "command" in static, "adviser" in static, "peace" in static)
        if key not in _DESIGNS_SCHEMAS:
            _DESIGNS_SCHEMAS[key] = _with_designs(base)
        base = _DESIGNS_SCHEMAS[key]
    return base


# ---------------------------------------------------------------------------
# Small helpers for describing bad input safely
# ---------------------------------------------------------------------------

def _kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, (list, tuple)):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return "an unsupported value"


_STRAY_KEYS_SHOWN = 5   # stray reply keys named one by one; the rest are counted


def _stray_key(key: object) -> str:
    """A stray reply key for a reason sentence: on one line (a model's key
    must not print as lines of its own next prompt), cut to ``_SHOW_LIMIT``."""
    shown = clean_line(key, len(key)) if isinstance(key, str) else _show(key)
    if len(shown) > _SHOW_LIMIT:
        shown = shown[:_SHOW_LIMIT] + "..."
    return shown


def _show(value: object) -> str:
    """A short rendering of a value for a reason sentence."""
    if isinstance(value, str):
        text = value if len(value) <= _SHOW_LIMIT else value[:_SHOW_LIMIT] + "..."
        if _PLAIN.fullmatch(text):
            return text
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        text = str(value) if value.bit_length() < 128 else "a huge number"
        return text
    if isinstance(value, float):
        return repr(value) if math.isfinite(value) else "a non-finite number"
    return _kind(value)


def _echo(value: object, depth: int = 0) -> object:
    """A bounded, JSON-safe copy of a value a leader sent."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        if value.bit_length() < 64:
            return value
        # str() of an int raises past 4300 digits, so never call it on one
        # that could be that long.
        if value.bit_length() >= _ECHO_INT_BITS:
            return "a huge number"
        return str(value)[:_ECHO_STRING]
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, str):
        return value if len(value) <= _ECHO_STRING else value[:_ECHO_STRING] + "..."
    if depth >= _ECHO_DEPTH:
        return "..."
    if isinstance(value, (list, tuple)):
        items = [_echo(item, depth + 1) for item in list(value)[:_ECHO_ITEMS]]
        if len(value) > _ECHO_ITEMS:
            items.append(f"... {len(value) - _ECHO_ITEMS} more")
        return items
    if isinstance(value, dict):
        out = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _ECHO_ITEMS:
                out["..."] = f"{len(value) - _ECHO_ITEMS} more"
                break
            key_text = key if isinstance(key, str) else _show(key)
            out[_echo(key_text)] = _echo(item, depth + 1)
        return out
    return _kind(value)


def _whole_number(value: object) -> int | None:
    """``value`` as an int if it is a whole number (not a bool), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


def _valid_id(value: object, sort_key) -> bool:
    """Whether ``sort_key`` (of unit or ship ids) can read ``value``."""
    if not isinstance(value, str):
        return False
    try:
        sort_key(value)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                    settings: Settings, nation_id: str,
                    raw: object) -> tuple[ValidOrders, list[dict]]:
    """Check one nation's orders. Returns the accepted orders and the
    rejections, in the order the bad items appeared."""
    plain = catalog.for_settings(settings)         # contracts 13.2
    catalog = with_designs(plain, state)           # stage B (19.3): lookups by type
    valid = ValidOrders()
    rejections: list[dict] = []
    if raw is None:
        return valid, rejections

    def reject(order: object, reason: str) -> None:
        rejections.append({"order": order, "reason": reason})

    if not isinstance(raw, dict):
        reject({"orders": _echo(raw)}, "orders must be a JSON object with unit_orders, builds "
                           f"and commentary, got {_kind(raw)}; nothing was applied")
        return valid, rejections

    unit_orders = raw.get("unit_orders")
    if unit_orders is not None and not isinstance(unit_orders, list):
        reject({"unit_orders": _echo(unit_orders)},
               f"unit_orders must be a list, got {_kind(unit_orders)}; "
               "the whole section was ignored")
        unit_orders = None
    builds = raw.get("builds")
    if builds is not None and not isinstance(builds, list):
        reject({"builds": _echo(builds)},
               f"builds must be a list, got {_kind(builds)}; "
               "the whole section was ignored")
        builds = None
    commentary = raw.get("commentary")
    if commentary is not None and not isinstance(commentary, str):
        reject({"commentary": _echo(commentary)},
               f"commentary must be a string, got {_kind(commentary)}; it was ignored")
        commentary = None
    recon = raw.get("recon")
    if recon is not None and not isinstance(recon, list):
        reject({"recon": _echo(recon)},
               f"recon must be a list, got {_kind(recon)}; "
               "the whole section was ignored")
        recon = None
    construct = raw.get("construct")
    if construct is not None and not isinstance(construct, list):
        reject({"construct": _echo(construct)},
               f"construct must be a list, got {_kind(construct)}; "
               "the whole section was ignored")
        construct = None
    bomb = raw.get("bomb")
    if bomb is not None and not uses_tech(settings):
        reject({"bomb": _echo(bomb)},
               f"{NO_BOMBING_REASON}; the whole bomb section was ignored")
        bomb = None
    elif bomb is not None and not isinstance(bomb, list):
        reject({"bomb": _echo(bomb)},
               f"bomb must be a list, got {_kind(bomb)}; "
               "the whole section was ignored")
        bomb = None

    research = raw.get("research")
    if research is not None and not uses_tech(settings):
        reject({"research": _echo(research)},
               f"{NO_TECH_REASON}; the whole research section was ignored")
        research = None
    elif research is not None and not isinstance(research, dict):
        reject({"research": _echo(research)},
               f"research must be an object or null, got {_kind(research)}; "
               "the whole section was ignored and your allocation is kept")
        research = None
    elif research is not None:
        valid.research = _check_research(state, catalog, nation_id, research, reject)

    navy = uses_navy(settings)
    fleet = raw.get("fleet")
    if fleet is not None and not navy:
        reject({"fleet": _echo(fleet)},
               f"{NO_NAVY_REASON}; the whole fleet section was ignored")
        fleet = None
    elif fleet is not None and not isinstance(fleet, list):
        reject({"fleet": _echo(fleet)},
               f"fleet must be a list, got {_kind(fleet)}; "
               "the whole section was ignored")
        fleet = None

    # Phase 6 (contracts 17.4): the command section.
    command = raw.get("command")
    if command is not None and not isinstance(command, list):
        reject({"command": _echo(command)},
               f"command must be a list, got {_kind(command)}; "
               "the whole section was ignored")
        command = None
    elif command and not has_staff(settings, nation_id):
        reject({"command": _echo(command)},
               f"{NO_COMMAND_REASON}; the whole command section was ignored")
        command = None

    assigned: dict[str, UnitOrder] = {}
    landing: dict[str, str] | None = {} if navy else None      # unit id -> target
    for item in unit_orders or []:
        _check_unit_order(state, game_map, nation_id, item, assigned, reject,
                          fog=bool(settings.fog), landing=landing)
    if landing:
        # Matched together, once every unit's last order is known (15.5).
        valid.landings, refused = plan_landing(state, game_map, catalog, nation_id, landing)
        for unit_id, reason in refused.items():
            reject({"unit_ids": [unit_id], "action": "land", "target": landing[unit_id]},
                   reason)
        for unit_id in valid.landings:
            assigned.pop(unit_id, None)
    valid.unit_orders = {uid: assigned[uid]
                         for uid in sorted(assigned, key=unit_sort_key)}

    if command:
        valid.command = _check_command(state, catalog, settings, nation_id, command,
                                       reject)

    # With command in play the upkeep is taken first (17.4, 17.7), so every
    # check of what the nation can pay starts from the points it leaves.
    paying = state
    if has_staff(settings, nation_id) and nation_id in state.nations:
        due = command_upkeep(state, catalog, settings, nation_id)
        if due > 0:
            nation = state.nations[nation_id]
            paying = replace(state, nations={
                **state.nations,
                nation_id: replace(nation, production_points=nation.production_points - due)})

    ships: dict[str, UnitOrder] = {}
    for item in fleet or []:
        _check_fleet_order(state, game_map, nation_id, item, ships, reject,
                           fog=bool(settings.fog))
    valid.fleet = {sid: ships[sid] for sid in sorted(ships, key=ship_sort_key)}

    # Stage B (19.4): a retirement, then a design, on what the upkeep left;
    # the fee is taken before the builds see the points.
    valid.retire_design = _check_retire(state, settings, nation_id,
                                        raw.get("retire_design"), reject)
    valid.design = _check_design(paying, plain, settings, nation_id, raw.get("design"),
                                 valid.retire_design, reject)
    if valid.design is not None:
        fee = int(plain.rule("design_cost"))
        if fee > 0:
            nation = paying.nations[nation_id]
            paying = replace(paying, nations={
                **paying.nations,
                nation_id: replace(nation, production_points=nation.production_points - fee)})
    own = state.nations[nation_id].designs if nation_id in state.nations else None
    build_designs = None
    if own is not None:
        build_designs = {
            "own": own, "plain": plain, "retiring": valid.retire_design,
            "new": (next_design_id(nation_id, own) if valid.design is not None else None)}

    resources = uses_resources(game_map, settings)    # stage B: oil and steel
    # Stage C: the regions cut off from the capital in the state given.
    pocket = (frozenset(cut_off(state, game_map, nation_id, catalog))
              if uses_supply(settings) else frozenset())
    staying = _staying(state, nation_id, valid) if builds else {}     # contracts 21
    for item in builds or []:
        _check_build(paying, game_map, catalog, settings, nation_id, item,
                     valid.builds, reject, resources, pocket, build_designs, staying)

    # Recon after builds: each mission is paid from the points they left.
    for item in recon or []:
        _check_recon(paying, game_map, catalog, settings, nation_id, item,
                     valid.builds, valid.recon, reject)

    # Bombing after recon (phase 5 stage B): paid from what they left.
    for item in bomb or []:
        _check_bomb(paying, game_map, catalog, nation_id, item,
                    valid.builds, valid.recon, valid.bomb, reject)

    # Constructions last (phase 4): paid from what builds, recon and bombing left.
    if construct and not settings.economy:
        reject({"construct": _echo(construct)},
               f"{NO_ECONOMY_REASON}; the whole construct section was ignored")
    elif construct:
        for item in construct:
            _check_construct(paying, game_map, catalog, nation_id, item, valid, reject,
                             resources, pocket)

    valid.peace = _check_peace(state, catalog, settings, nation_id, raw.get("peace"),
                               reject)
    valid.message = _check_message(settings, raw.get("message"), reject)
    valid.commentary = (commentary or "").strip()[:COMMENTARY_LIMIT]
    return valid, rejections


def _check_research(state: GameState, catalog: Catalog, nation_id: str,
                    research: dict, reject) -> dict[str, int] | None:
    """The new standing allocation (contracts 13.5): entries are checked one
    at a time in sorted key order; a bad entry is rejected and the rest still
    count. A field left out counts as 0. Only entries above 0 are kept. When
    the object has entries and every one is rejected, None: the allocation
    is kept (13.11), so a misspelt field does not stop all research."""
    nation = state.nations.get(nation_id)
    tech = nation.tech if nation is not None and nation.tech is not None else {}
    allocation: dict[str, int] = {}
    accepted = 0
    for key in sorted(research, key=lambda key: str(key)):
        value = research[key]

        def narrowed() -> dict:
            return {"research": {_show(key) if not isinstance(key, str) else _echo(key):
                                 _echo(value)}}

        if not isinstance(key, str) or key not in catalog.tech:
            fields = ", ".join(sorted(catalog.tech))
            reject(narrowed(), f"{_show(key)} is not a research field; the fields are {fields}")
            continue
        points = _whole_number(value)
        if points is None:
            reject(narrowed(),
                   f"research points must be a whole number, got {_show(value)}")
            continue
        if points < 0:
            reject(narrowed(), f"research points must be 0 or more, got {_show(points)}")
            continue
        if points > 0 and (tech[key].level if key in tech else 0) >= len(catalog.tech[key].levels):
            reject(narrowed(), f"{key} is already at its top level")
            continue
        accepted += 1
        if points > 0:
            allocation[key] = points
    if research and not accepted:
        return None
    return {fid: allocation[fid] for fid in sorted(allocation)}


def _check_unit_order(state: GameState, game_map: GameMap, nation_id: str,
                      item: object, assigned: dict[str, UnitOrder], reject,
                      fog: bool = False,
                      landing: dict[str, str] | None = None,
                      allowed: frozenset[str] | None = None) -> None:
    """One ``unit_orders`` item. ``landing`` collects the units to land and
    their targets; None without navy in play, where nobody can land.
    ``allowed`` (a general's orders, 17.5) is the units he may order; a unit
    of the nation outside it is rejected as not under his command."""
    if not isinstance(item, dict):
        reject({"unit_orders": [_echo(item)]}, "each unit order must be an object with unit_ids, "
                            f"action and target, got {_kind(item)}")
        return
    unit_ids = item.get("unit_ids")
    action = item.get("action")
    if isinstance(action, str):
        action = action.strip().lower()   # models sometimes write "Move"
    target = item.get("target")

    def narrowed(ids: object) -> dict:
        return {"unit_ids": _echo(ids), "action": _echo(action), "target": _echo(target)}

    if not isinstance(unit_ids, list):
        reject(narrowed(unit_ids),
               f'unit_ids must be a list of unit ids such as ["u12"], got {_kind(unit_ids)}')
        return
    if not isinstance(action, str) or not (
            action in ("move", "hold") or (action == "land" and landing is not None)):
        known = '"move" or "hold"' if landing is None else '"move", "hold" or "land"'
        reject(narrowed(unit_ids), f"action must be {known}, got {_show(action)}")
        return
    if action != "hold":
        if target is None:
            reject(narrowed(unit_ids), f"a {action} order needs a target region id")
            return
        if not isinstance(target, str) or target not in game_map.regions:
            reject(narrowed(unit_ids), f"{_show(target)} is not a region on the map")
            return
    if action == "land":
        problem = landing_target_problem(state, game_map, nation_id, target)
        if problem is not None:
            reject(narrowed(unit_ids), problem)
            return

    seen: set[str] = set()
    for unit_id in unit_ids:
        if not isinstance(unit_id, str):
            reject(narrowed([unit_id]),
                   f'unit ids must be strings such as "u12", got {_kind(unit_id)}')
            continue
        if unit_id in seen:
            continue
        seen.add(unit_id)
        unit = state.units.get(unit_id) if _valid_id(unit_id, unit_sort_key) else None
        if unit is None:
            reject(narrowed([unit_id]), f"{_show(unit_id)} is not one of your units")
            continue
        if unit.nation != nation_id:
            # Under fog the reason must not tell an enemy unit from a unit
            # that does not exist, or rejections would reveal hidden units.
            reason = (f"{unit_id} is not one of your units" if fog
                      else f"{unit_id} is an enemy unit, not one of yours")
            reject(narrowed([unit_id]), reason)
            continue
        if allowed is not None and unit_id not in allowed:
            reject(narrowed([unit_id]), f"{unit_id} is not under your command")
            continue
        if action == "land":
            landing[unit_id] = target
            continue
        if landing is not None:
            landing.pop(unit_id, None)         # the later order replaces the landing
        if action == "move" and target != unit.region:
            assigned[unit_id] = UnitOrder("move", target)
        else:
            assigned[unit_id] = UnitOrder("hold")


def _check_fleet_order(state: GameState, game_map: GameMap, nation_id: str,
                       item: object, assigned: dict[str, UnitOrder], reject,
                       fog: bool = False) -> None:
    """One ``fleet`` item (contracts 15.5): ``_check_unit_order`` for ships."""
    if not isinstance(item, dict):
        reject({"fleet": [_echo(item)]}, "each fleet order must be an object with ship_ids, "
                                         f"action and target, got {_kind(item)}")
        return
    ship_ids = item.get("ship_ids")
    action = item.get("action")
    if isinstance(action, str):
        action = action.strip().lower()
    target = item.get("target")

    def narrowed(ids: object) -> dict:
        return {"ship_ids": _echo(ids), "action": _echo(action), "target": _echo(target)}

    if not isinstance(ship_ids, list):
        reject(narrowed(ship_ids),
               f'ship_ids must be a list of ship ids such as ["n3"], got {_kind(ship_ids)}')
        return
    if not isinstance(action, str) or action not in ("move", "hold"):
        reject(narrowed(ship_ids),
               f'a fleet action must be "move" or "hold", got {_show(action)}')
        return
    if action == "move":
        if target is None:
            reject(narrowed(ship_ids), "a fleet move needs a target sea zone id")
            return
        if not isinstance(target, str) or target not in game_map.sea_zones:
            reject(narrowed(ship_ids), f"{_show(target)} is not a sea zone on the map")
            return

    seen: set[str] = set()
    for ship_id in ship_ids:
        if not isinstance(ship_id, str):
            reject(narrowed([ship_id]),
                   f'ship ids must be strings such as "n3", got {_kind(ship_id)}')
            continue
        if ship_id in seen:
            continue
        seen.add(ship_id)
        ship = state.ships.get(ship_id) if _valid_id(ship_id, ship_sort_key) else None
        if ship is None:
            reject(narrowed([ship_id]), f"{_show(ship_id)} is not one of your ships")
            continue
        if ship.nation != nation_id:
            # As for units: under fog a reason must not reveal a hidden ship.
            reject(narrowed([ship_id]), f"{ship_id} is not one of your ships" if fog
                   else f"{ship_id} is an enemy ship, not one of yours")
            continue
        if action == "move" and target != ship.zone:
            assigned[ship_id] = UnitOrder("move", target)
        else:
            assigned[ship_id] = UnitOrder("hold")


def _spent(catalog: Catalog, builds: list[tuple[str, str]], what: str) -> int:
    """What the accepted builds cost together: ``what`` is ``cost``,
    ``manpower``, ``oil`` or ``steel``."""
    return sum(getattr(catalog.buildable(type_id), what) for type_id, _ in builds)


def _staying(state: GameState, nation_id: str, valid: ValidOrders) -> dict[str, int]:
    """How many of the nation's units each region keeps under these orders:
    not those ordered, now or earlier, to move elsewhere or to land."""
    staying: dict[str, int] = {}
    for unit_id, unit in state.units.items():
        if unit.nation != nation_id or unit_id in valid.landings:
            continue
        order = valid.unit_orders.get(unit_id, unit.order)
        if order.type != "move" or order.target == unit.region:
            staying[unit.region] = staying.get(unit.region, 0) + 1
    return staying


def _blocked_reason(state: GameState, game_map: GameMap, catalog: Catalog,
                    nation_id: str, region_id: str, staying: int) -> str | None:
    """Why no land unit can be ordered in this city (contracts 21): finished
    land units wait there, and with the units that stay they fill it."""
    waiting = sum(1 for item in state.build_queue
                  if item.nation == nation_id and item.region == region_id
                  and item.turns_left <= 0 and item.unit_type not in catalog.ships)
    capacity = game_map.regions[region_id].capacity
    if not waiting or staying + waiting < capacity:
        return None
    units = "1 finished unit already waits" if waiting == 1 else (
        f"{waiting} finished units already wait")
    return (f"{region_id} holds {capacity} units: {staying} stay there and {units} for room; "
            "move more units out first")


def _check_build(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings, nation_id: str, item: object,
                 accepted: list[tuple[str, str]], reject,
                 resources: bool = False,
                 pocket: frozenset[str] = frozenset(),
                 designs: dict | None = None,
                 staying: dict[str, int] | None = None) -> None:
    """One build item. ``staying``: ``_staying`` of the orders so far. ``catalog`` is the merged one (19.3). ``designs``
    (designs in play): ``{"own": the nation's designs, "plain": the
    un-merged catalog, "retiring": this turn's retired id or None, "new":
    the id this turn's design will get or None}``."""
    if not isinstance(item, dict):
        reject({"builds": [_echo(item)]}, "each build must be an object with unit_type, region "
                            f"and count, got {_kind(item)}")
        return
    unit_type = item.get("unit_type")
    region_id = item.get("region")
    raw_count = item.get("count", 1)

    def narrowed(count: object) -> dict:
        return {"unit_type": _echo(unit_type), "region": _echo(region_id),
                "count": _echo(count)}

    kind = catalog.buildable(unit_type) if isinstance(unit_type, str) else None
    plain = designs["plain"] if designs is not None else catalog
    own = designs["own"] if designs is not None else {}
    if kind is not None and unit_type not in plain.units and unit_type not in plain.ships:
        # A design (stage B, 19.4): only an own one in use.
        if unit_type not in own:
            kind = None
        elif own[unit_type].retired is not None or unit_type == designs["retiring"]:
            reject(narrowed(raw_count), f"{unit_type} is retired; it can no longer be built")
            return
    if kind is None:
        if designs is not None and isinstance(unit_type, str):
            if unit_type == designs["new"]:
                reject(narrowed(raw_count), f"{unit_type} is the design you make this "
                                            "turn; build it from next turn")
                return
            folded = unit_type.strip().casefold()
            for key in sorted(own, key=by_number):
                if own[key].name.casefold() == folded:
                    reject(narrowed(raw_count), f"{_show(unit_type)} is the name of your "
                                                f"design {key}; build it by its id")
                    return
        in_use = [key for key in live_designs(own) if key != (designs or {}).get("retiring")]
        types = ", ".join(sorted(list(plain.units) + in_use))
        if plain.ships:
            types += f"; the ships are {', '.join(sorted(plain.ships))}"
        reject(narrowed(raw_count),
               f"{_show(unit_type)} is not a unit type; the types are {types}")
        return
    is_ship = unit_type in catalog.ships
    unmet = (ship_requirement_unmet if is_ship else requirement_unmet)(
        catalog, state.nations[nation_id].tech if nation_id in state.nations else None,
        unit_type)
    if unmet is not None:
        field_id, needed = unmet
        have = state.nations[nation_id].tech if nation_id in state.nations else None
        reject(narrowed(raw_count),
               f"{unit_type} needs {field_id} {needed} (you have {field_id} "
               f"{have[field_id].level if have and field_id in have else 0})")
        return
    if not isinstance(region_id, str) or region_id not in game_map.regions:
        reject(narrowed(raw_count), f"{_show(region_id)} is not a region on the map")
        return
    if not is_ship and not game_map.regions[region_id].city:
        reject(narrowed(raw_count),
               f"{region_id} is not a city; units can only be built in cities you own")
        return
    if state.owners.get(region_id) != nation_id:
        reject(narrowed(raw_count),
               f"{region_id} is not a {'region' if is_ship else 'city'} you own")
        return
    if is_ship and not has_port(state, region_id):
        # After the owner: an enemy region's port may be hidden (15.5).
        reject(narrowed(raw_count),
               f"{region_id} has no port; ships can only be built at a port you own")
        return
    if region_id in pocket:
        reject(narrowed(raw_count), cut_off_reason(region_id))
        return
    blocked = None if is_ship else _blocked_reason(
        state, game_map, catalog, nation_id, region_id, (staying or {}).get(region_id, 0))
    if blocked is not None:
        reject(narrowed(raw_count), blocked)
        return
    count = 1 if raw_count is None else _whole_number(raw_count)
    if count is None:
        reject(narrowed(raw_count), f"count must be a whole number, got {_show(raw_count)}")
        return
    if count < 1:
        reject(narrowed(raw_count), f"count must be at least 1, got {_show(count)}")
        return

    nation = state.nations.get(nation_id)
    points = nation.production_points if nation is not None else 0
    cost = kind.cost
    points_left = points - _spent(catalog, accepted, "cost")
    if settings.economy:
        # Phase 4: men as well as points, and no unit cap (contracts 10.5).
        men = kind.manpower
        men_left = ((nation.manpower or 0) if nation is not None else 0) \
            - _spent(catalog, accepted, "manpower")
        by_points = count if cost <= 0 else max(0, points_left) // cost
        by_men = count if men <= 0 else max(0, men_left) // men
        limits = [by_points, by_men]
        stock: list[tuple[int, int]] = []
        if resources:
            # Stage B: oil and steel too, per unit (contracts 11.4).
            stock = _stock_left(nation, kind, _spent(catalog, accepted, "oil"),
                                _spent(catalog, accepted, "steel"))
            limits += [count if needs <= 0 else max(0, left) // needs
                       for needs, left in stock]
        take = min([count] + limits)
        accepted.extend((unit_type, region_id) for _ in range(take))
        if take == count:
            return
        short = limits.index(take)    # the first of points, men, oil, steel to run out
        if short == 0:
            reason = (f"not enough production points: {unit_type} costs {cost}, "
                      f"you have {max(0, points_left - take * cost)} left")
        elif short == 1:
            reason = (f"not enough men: {unit_type} needs {men}, "
                      f"you have {max(0, men_left - take * men)} left")
        else:
            needs, left = stock[short - 2]
            reason = _resource_reason(("oil", "steel")[short - 2], needs, left - take * needs)
        reject(narrowed(count - take), reason)
        return
    used = (len(state.units_of(nation_id))
            + sum(1 for queued in state.build_queue if queued.nation == nation_id)
            + len(accepted))
    cap_room = max(0, settings.unit_cap - used)
    affordable = count if cost <= 0 else max(0, points_left) // cost

    take = min(count, affordable, cap_room)
    accepted.extend((unit_type, region_id) for _ in range(take))
    if take == count:
        return
    if cap_room < count and cap_room <= affordable:
        reason = (f"unit cap reached: you have {used + take} units alive or queued "
                  f"and the cap is {settings.unit_cap}")
    else:
        reason = (f"not enough production points: {unit_type} costs {cost}, "
                  f"you have {max(0, points_left - take * cost)} left")
    reject(narrowed(count - take), reason)


def _check_recon(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings, nation_id: str, item: object,
                 builds: list[tuple[str, str]], accepted: list[str], reject) -> None:
    if not isinstance(item, dict):
        if not settings.fog:
            reject({"recon": [_echo(item)]}, NO_FOG_REASON)
            return
        reject({"recon": [_echo(item)]},
               'each recon mission must be an object with a region id, such as '
               f'{{"region": "r17"}}, got {_kind(item)}')
        return
    region_id = item.get("region")
    narrowed = {"region": _echo(region_id)}
    if not settings.fog:
        reject(narrowed, NO_FOG_REASON)
        return
    if not isinstance(region_id, str):
        reject(narrowed, 'a recon mission needs a region id string, such as "r17", '
                         f"got {_kind(region_id)}")
        return
    navy = uses_navy(settings)
    if region_id not in game_map.regions and not (navy and region_id in game_map.sea_zones):
        reject(narrowed, f"{_show(region_id)} is not a region "
                         f"{'or a sea zone ' if navy else ''}on the map")
        return
    limit = int(catalog.rule("recon_per_turn"))
    if len(accepted) >= limit:
        reject(narrowed, f"at most {limit} recon mission{'' if limit == 1 else 's'} "
                         "a turn; this one was not flown")
        return
    nation = state.nations.get(nation_id)
    points = nation.production_points if nation is not None else 0
    cost = int(catalog.rule("recon_cost"))
    points_left = points - _spent(catalog, builds, "cost") - cost * len(accepted)
    if points_left < cost:
        reject(narrowed, f"not enough production points: a recon mission costs {cost}, "
                         f"you have {max(0, points_left)} left after builds")
        return
    accepted.append(region_id)


def _bombing_level(catalog: Catalog) -> tuple[str, int] | None:
    """The first (field, level) that gives a bomb mission, fields in sorted
    order, or None when the catalog has none."""
    for field_id in sorted(catalog.tech):
        for index, level in enumerate(catalog.tech[field_id].levels, start=1):
            if level.bomb_missions > 0:
                return field_id, index
    return None


def _check_bomb(state: GameState, game_map: GameMap, catalog: Catalog,
                nation_id: str, item: object, builds: list[tuple[str, str]],
                recon: list[str], accepted: list[str], reject) -> None:
    """One bombing mission (contracts 14.2), checked in the pinned order."""
    if not isinstance(item, dict):
        reject({"bomb": [_echo(item)]},
               'each bombing mission must be an object with a region id, such as '
               f'{{"region": "r17"}}, got {_kind(item)}')
        return
    region_id = item.get("region")
    narrowed = {"region": _echo(region_id)}
    if not isinstance(region_id, str):
        reject(narrowed, 'a bombing mission needs a region id string, such as "r17", '
                         f"got {_kind(region_id)}")
        return
    if region_id not in game_map.regions:
        reject(narrowed, f"{_show(region_id)} is not a region on the map")
        return
    nation = state.nations.get(nation_id)
    tech = nation.tech if nation is not None else None
    limit = bomb_missions(catalog, tech)
    if limit < 1:
        gate = _bombing_level(catalog)
        if gate is None:
            reject(narrowed, NO_BOMBING_REASON)
            return
        field_id, needed = gate
        have = tech[field_id].level if tech and field_id in tech else 0
        reject(narrowed, f"bombing needs {field_id} {needed} (you have {field_id} {have})")
        return
    if len(accepted) >= limit:
        reject(narrowed, f"at most {limit} bombing mission{'' if limit == 1 else 's'} "
                         "a turn; this one was not flown")
        return
    owner = state.owners.get(region_id)
    if owner is None or owner == nation_id:
        reject(narrowed, f"{region_id} is not an enemy region")
        return
    reach = int(catalog.rule("bomb_range"))
    mine = {rid for rid, held in state.owners.items() if held == nation_id}
    distance = region_distance(game_map, mine, region_id)
    if distance is None or distance > reach:
        reject(narrowed, f"{region_id} is out of range: bombers reach {reach} "
                         f"region{'' if reach == 1 else 's'} from your territory")
        return
    if region_id in accepted:
        reject(narrowed, f"{region_id} is already being bombed in these orders")
        return
    cost = int(catalog.rule("bomb_cost"))
    points = nation.production_points if nation is not None else 0
    points_left = (points - _spent(catalog, builds, "cost")
                   - int(catalog.rule("recon_cost")) * len(recon)
                   - cost * len(accepted))
    if points_left < cost:
        reject(narrowed, f"not enough production points: a bombing mission costs {cost}, "
                         f"you have {max(0, points_left)} left after builds and recon")
        return
    accepted.append(region_id)


def _check_construct(state: GameState, game_map: GameMap, catalog: Catalog,
                     nation_id: str, item: object, valid: ValidOrders, reject,
                     resources: bool = False,
                     pocket: frozenset[str] = frozenset()) -> None:
    """One construct item (contracts 10.5), economy on. Shape, kind and
    ownership are checked before the queue, the level and the points, so a
    reason never tells anything about a region that is not the nation's.
    With resources in play, oil and then steel are checked after the points
    (contracts 11.4). With supply in play a region in ``pocket`` (cut off)
    is rejected right after ownership (contracts 12.4)."""
    if not isinstance(item, dict):
        reject({"construct": [_echo(item)]},
               "each construction must be an object with a building and a region, such as "
               f'{{"building": "fort", "region": "r05"}}, got {_kind(item)}')
        return
    shown = _echo(item)
    building_id = item.get("building")
    region_id = item.get("region")
    if not isinstance(building_id, str) or not isinstance(region_id, str):
        reject(shown, "a construction needs a building kind and a region id, both strings, "
                      'such as {"building": "fort", "region": "r05"}')
        return
    building = catalog.buildings.get(building_id)
    if building is None:
        kinds = ", ".join(sorted(catalog.buildings)) or "none"
        reject(shown, f"{_show(building_id)} is not a building; the buildings are {kinds}")
        return
    if region_id not in game_map.regions:
        reject(shown, f"{_show(region_id)} is not a region on the map")
        return
    if state.owners.get(region_id) != nation_id:
        reject(shown, f"{region_id} is not a region you own")
        return
    if building.coastal and not is_coastal(game_map, region_id):
        reject(shown, f"{region_id} is not on the coast")
        return
    if region_id in pocket:
        reject(shown, cut_off_reason(region_id))
        return
    if any(queued.region == region_id for queued in state.construction_queue):
        reject(shown, f"{region_id} already has a construction under way; "
                      "one construction per region at a time")
        return
    if any(region == region_id for _, region in valid.construct):
        reject(shown, f"{region_id} already has a construction in these orders; "
                      "one construction per region at a time")
        return
    level = state.buildings.get(region_id, {}).get(building_id, 0)
    if level >= building_max_level(catalog, state.nations.get(nation_id), building_id):
        reject(shown, f"the {building_id} in {region_id} is already at level {level}, "
                      "the highest")
        return
    nation = state.nations.get(nation_id)
    points = nation.production_points if nation is not None else 0
    points_left = (points
                   - _spent(catalog, valid.builds, "cost")
                   - int(catalog.rule("recon_cost")) * len(valid.recon)
                   - int(catalog.rule("bomb_cost")) * len(valid.bomb)
                   - sum(catalog.buildings[b].cost for b, _ in valid.construct))
    if points_left < building.cost:
        reject(shown, f"not enough production points: a {building_id} costs {building.cost}, "
                      f"you have {max(0, points_left)} left after builds and recon")
        return
    if resources:
        spent_oil = (_spent(catalog, valid.builds, "oil")
                     + sum(catalog.buildings[b].oil for b, _ in valid.construct))
        spent_steel = (_spent(catalog, valid.builds, "steel")
                       + sum(catalog.buildings[b].steel for b, _ in valid.construct))
        for name, (needs, left) in zip(("oil", "steel"),
                                       _stock_left(nation, building, spent_oil, spent_steel)):
            if needs > 0 and left < needs:
                reject(shown, _resource_reason(name, needs, left))
                return
    valid.construct.append((building_id, region_id))


def building_max_level(catalog: Catalog, nation, building_id: str) -> int:
    """The highest level of a building this nation may build: the catalog's
    ``max_level``, and for the factory what its research allows (13.5)."""
    building = catalog.buildings[building_id]
    if building_id == "factory" and nation is not None and nation.tech is not None:
        return factory_max_level(catalog, nation.tech)
    return building.max_level


def _stock_left(nation, kind, spent_oil: int, spent_steel: int) -> list[tuple[int, int]]:
    """``[(oil needed, oil left), (steel needed, steel left)]`` for one unit or
    one level of ``kind``, after what the accepted items spent (stage B). A
    stockpile that is missing counts as empty."""
    oil = (nation.oil or 0) if nation is not None else 0
    steel = (nation.steel or 0) if nation is not None else 0
    return [(int(kind.oil), oil - spent_oil), (int(kind.steel), steel - spent_steel)]


def _resource_reason(name: str, needs: int, left: int) -> str:
    """The reason for a resource that ran short (contracts 11.4)."""
    return f"not enough {name} (needs {needs}, has {max(0, left)})"


def _check_peace(state: GameState, catalog: Catalog, settings: Settings,
                 nation_id: str, value: object, reject) -> str | None:
    """The ``peace`` key (contracts 18.4): the normalized value, or ``None``
    with a rejection."""
    try:
        peace = normalize_peace(value)
    except ValueError:
        peace = BAD_PEACE
    if peace is None:
        return None
    if not settings.peace:
        reject({"peace": _echo(value)}, NO_PEACE_REASON)
        return None
    if peace is BAD_PEACE:
        reject({"peace": _echo(value)},
               'peace must be "none", "offer_peace", "offer_surrender" or "accept"; '
               "it was ignored")
        return None
    turn = state.turn + 1
    if peace == "offer_peace":
        earliest = catalog.rule("peace_earliest_turn")
        if turn < earliest:
            reject({"peace": _echo(value)},
                   f'"offer_peace" is allowed from turn {earliest}; this is turn {turn}')
            return None
    elif peace == "accept":
        if not any(nid != nation_id for nid in (state.peace_offers or {})):
            reject({"peace": _echo(value)}, NO_OFFER_REASON)
            return None
    return peace


def _nothing(value: object, empty_list: bool) -> bool:
    """Whether ``value`` means "no design" / "retire nothing" (19.4)."""
    if value is None or (empty_list and isinstance(value, list) and not value):
        return True
    return isinstance(value, str) and value.strip().lower() in ("", "none")


def _check_retire(state: GameState, settings: Settings, nation_id: str,
                  value: object, reject) -> str | None:
    """The ``retire_design`` key (contracts 19.4): the id of an own design in
    use, or None."""
    if _nothing(value, empty_list=False):
        return None
    shown = {"retire_design": _echo(value)}
    nation = state.nations.get(nation_id)
    if not uses_designs(settings) or nation is None or nation.designs is None:
        reject(shown, f"{NO_DESIGNS_REASON}; retire_design was ignored")
        return None
    if not isinstance(value, str):
        reject(shown, 'retire_design must be "none" or the id of one of your designs; '
                      "it was ignored")
        return None
    folded = value.strip().casefold()
    found = None
    for key in sorted(nation.designs, key=by_number):
        if key.casefold() == folded or nation.designs[key].name.casefold() == folded:
            found = key
            break
    if found is None:
        reject(shown, f"{_show(value)} is not one of your designs; retire_design was ignored")
        return None
    if nation.designs[found].retired is not None:
        reject(shown, f"{found} is already retired")
        return None
    return found


def _check_design(state: GameState, catalog: Catalog, settings: Settings,
                  nation_id: str, value: object, retiring: str | None,
                  reject) -> Design | None:
    """The ``design`` key (contracts 19.4) on ``state`` (the points the upkeep
    left) and the un-merged ``catalog``: the accepted design, priced, or None."""
    if _nothing(value, empty_list=True):
        return None
    nation = state.nations.get(nation_id)
    if not uses_designs(settings) or nation is None or nation.designs is None:
        reject({"design": _echo(value)}, f"{NO_DESIGNS_REASON}; the design was ignored")
        return None
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        reject({"design": _echo(value)},
               "design must be a list holding one design, or []; it was ignored")
        return None
    item = value[0]
    accepted = None
    if not isinstance(item, dict):
        reject({"design": _echo(item)},
               "a design must be an object with name, base, attack, defense, speed and "
               "max_strength; it was ignored")
    else:
        try:
            design = check_design(catalog, state, nation_id, item)
        except ValueError as exc:
            reject({"design": _echo(item)}, str(exc))
        else:
            in_use = len([key for key in live_designs(nation.designs) if key != retiring])
            most = int(catalog.rule("design_max_live"))
            fee = int(catalog.rule("design_cost"))
            if in_use >= most:
                reject({"design": _echo(item)},
                       f"you have {in_use} designs in use, the most; retire one first")
            elif nation.production_points < fee:
                reject({"design": _echo(item)},
                       f"not enough production points: a design costs {fee}, you have "
                       f"{max(0, nation.production_points)}")
            else:
                accepted = design
    for extra in value[1:]:
        reject({"design": _echo(extra)}, "one design a turn; this one was ignored")
    return accepted


def _check_message(settings: Settings, message: object, reject) -> str | None:
    if message is None:
        return None
    if not isinstance(message, str):
        reject({"message": _echo(message)},
               f"message must be a string or null, got {_kind(message)}; no message was sent")
        return None
    text = message.strip()
    if text.strip(" .\"'").lower() in ("", "none", "null"):     # 20.2: the word for the value
        return None
    if not settings.fog:
        reject({"message": _echo(text)}, NO_MESSAGES_REASON)
        return None
    return text[:MESSAGE_LIMIT]


# ---------------------------------------------------------------------------
# Phase 6 stage A: the leader's command section and a general's orders
# ---------------------------------------------------------------------------

_COMMAND_ITEM_SHAPE = "general, action, unit_ids and directive"


def _check_command(state: GameState, catalog: Catalog, settings: Settings,
                   nation_id: str, items: list, reject) -> list[CommandItem]:
    """The command items (contracts 17.4), checked in order, each on what the
    earlier ones left: the generals the nation has, less those dismissed,
    plus those appointed (by name; they have no id yet)."""
    nation = state.nations.get(nation_id)
    held = nation.generals if nation is not None and nation.generals else {}
    # (id or None for one appointed in this list, name), oldest first.
    staff: list[tuple[str | None, str]] = [
        (general_id, held[general_id].name) for general_id in sorted(held, key=general_sort_key)]
    most = int(catalog.rule("command_max_generals"))
    limit = int(catalog.rule("directive_max_chars"))
    fog = bool(settings.fog)
    # Stage B (17.20): the adviser, for a nation with the seat, as the earlier
    # items leave him.
    seat = has_adviser_seat(settings, nation_id)
    advised = seat and nation is not None and nation.adviser is not None
    actions = ("assign", "dismiss", "advise") if seat else ("assign", "dismiss")
    question_limit = int(catalog.rule("question_max_chars"))

    def lookup(ref: str) -> tuple[str | None, str] | None:
        known = {general_id: held[general_id] for general_id, _ in staff
                 if general_id is not None}
        found = find_general(known, ref)
        if found is not None:
            return found, held[found].name
        folded = ref.strip().casefold()
        for entry in staff:
            if entry[0] is None and entry[1].casefold() == folded:
                return entry
        return None

    accepted: list[CommandItem] = []
    for item in items:
        if not isinstance(item, dict):
            reject({"command": [_echo(item)]},
                   f"each command item must be an object with {_COMMAND_ITEM_SHAPE}, "
                   f"got {_kind(item)}")
            continue
        general = item.get("general")
        action = item.get("action")
        if isinstance(action, str):
            action = action.strip().lower()
        unit_ids = item.get("unit_ids")
        directive = item.get("directive")

        def narrowed(ids: object = unit_ids) -> dict:
            return {"command": [{"general": _echo(general), "action": _echo(action),
                                 "unit_ids": _echo(ids), "directive": _echo(directive)}]}

        if action not in actions:
            if seat:
                reject(narrowed(), 'action must be "assign", "dismiss" or "advise", '
                                   f"got {_show(action)}")
            else:
                reject(narrowed(),
                       f'action must be "assign" or "dismiss", got {_show(action)}')
            continue
        if action == "advise":
            # general and unit_ids are not read (17.20).
            if directive is not None and not isinstance(directive, str):
                reject(narrowed(), f"directive must be a string or null, got {_kind(directive)}")
                continue
            question = (clean_quoted(directive, question_limit)
                        if isinstance(directive, str) else "")
            if not advised and not question:
                reject(narrowed(), "a new adviser needs a question")
                continue
            advised = True
            accepted.append(CommandItem("advise", directive=question or None))
            continue
        if general is not None and not (isinstance(general, str) and general):
            reject(narrowed(), f"general must be a general's name or null, got {_show(general)}")
            continue
        if action == "dismiss":
            if general is None and seat:
                if not advised:
                    reject(narrowed(), "you have no adviser to dismiss")
                    continue
                advised = False
                accepted.append(CommandItem("dismiss_adviser"))
                continue
            if general is None:
                reject(narrowed(), "dismiss needs a general's name")
                continue
            found = lookup(general)
            if found is None:
                reject(narrowed(), f"you have no general {_show(general)}")
                continue
            staff.remove(found)
            accepted.append(CommandItem("dismiss", name=found[1]))
            continue

        if not isinstance(unit_ids, list):
            reject(narrowed(),
                   f'unit_ids must be a list of unit ids such as ["u12"], got {_kind(unit_ids)}')
            continue
        if general is not None and directive is not None and not isinstance(directive, str):
            reject(narrowed(), f"directive must be a string or null, got {_kind(directive)}")
            continue
        ids: list[str] = []
        seen: set[str] = set()
        for unit_id in unit_ids:
            if not isinstance(unit_id, str):
                reject(narrowed([unit_id]),
                       f'unit ids must be strings such as "u12", got {_kind(unit_id)}')
                continue
            if unit_id in seen:
                continue
            seen.add(unit_id)
            unit = state.units.get(unit_id) if _valid_id(unit_id, unit_sort_key) else None
            if unit is None:
                reject(narrowed([unit_id]), f"{_show(unit_id)} is not one of your units")
                continue
            if unit.nation != nation_id:
                reject(narrowed([unit_id]), f"{unit_id} is not one of your units" if fog
                       else f"{unit_id} is an enemy unit, not one of yours")
                continue
            ids.append(unit_id)
        ids.sort(key=unit_sort_key)
        if general is None:
            accepted.append(CommandItem("release", unit_ids=ids))
            continue
        cleaned = clean_line(directive, limit) if isinstance(directive, str) else None
        found = lookup(general)
        if found is not None:
            accepted.append(CommandItem("assign", name=found[1], unit_ids=ids,
                                        directive=cleaned or None))
            continue
        try:
            name = check_general_name(general)
        except ValueError as error:
            reject(narrowed(), str(error))
            continue
        if len(staff) >= most:
            reject(narrowed(), f"you already have {len(staff)} generals; "
                               "dismiss one before you appoint another")
            continue
        if not ids:
            reject(narrowed(), "a new general needs at least one of your units")
            continue
        if not cleaned:
            reject(narrowed(), "a new general needs a directive")
            continue
        staff.append((None, name))
        accepted.append(CommandItem("appoint", name=name, unit_ids=ids, directive=cleaned))
    return accepted


def validate_adviser_paper(catalog: Catalog, raw: object) -> tuple[str, list[dict]]:
    """An adviser's reply (contracts 17.21): the paper as it is kept (``""``
    when there is none) and the rejections. Never raises for anything a model
    can send; takes no state and draws nothing."""
    rejections: list[dict] = []

    def reject(order: object, reason: str) -> None:
        rejections.append({"order": order, "reason": reason})

    if not isinstance(raw, dict):
        reject({"reply": _echo(raw)}, "the reply must be a JSON object with the key paper, "
                                      f"got {_kind(raw)}; nothing was kept")
        return "", rejections
    paper = raw.get("paper")
    kept = ""
    if paper is not None and not isinstance(paper, str):
        reject({"paper": _echo(paper)}, f"paper must be a string, got {_kind(paper)}; "
                                        "it was ignored")
    elif isinstance(paper, str):
        kept = clean_quoted(paper, int(catalog.rule("paper_max_chars")))
    stray = [key for key, value in raw.items() if key != "paper"
             and not (value is None or value == "" or value == [] or value == {})]
    for key in stray[:_STRAY_KEYS_SHOWN]:
        shown = _stray_key(key)
        reject({_echo(shown): _echo(raw[key])},
               f'an adviser sends only a paper; "{shown}" was ignored')
    if len(stray) > _STRAY_KEYS_SHOWN:
        more = len(stray) - _STRAY_KEYS_SHOWN
        reject({}, f"{more} more {'key was' if more == 1 else 'keys were'} ignored")
    return kept, rejections


def validate_general_orders(state: GameState, game_map: GameMap, catalog: Catalog,
                            settings: Settings, nation_id: str, general_id: str,
                            raw: object) -> tuple[GeneralOrders, list[dict]]:
    """Check one general's orders (contracts 17.5). Never raises for anything
    in ``raw``; raises ValueError when the nation has no general
    ``general_id`` in ``state`` (a bug in the caller)."""
    nation = state.nations.get(nation_id)
    if nation is None or not nation.generals or general_id not in nation.generals:
        raise ValueError(f"'{nation_id}' has no general '{general_id}' in this state")
    catalog = with_designs(catalog.for_settings(settings), state)    # stage B (19.3)
    valid = GeneralOrders()
    rejections: list[dict] = []
    if raw is None:
        return valid, rejections

    def reject(order: object, reason: str) -> None:
        rejections.append({"order": order, "reason": reason})

    if not isinstance(raw, dict):
        reject({"orders": _echo(raw)}, "orders must be a JSON object with unit_orders and "
                                       f"report, got {_kind(raw)}; nothing was applied")
        return valid, rejections

    unit_orders = raw.get("unit_orders")
    if unit_orders is not None and not isinstance(unit_orders, list):
        reject({"unit_orders": _echo(unit_orders)},
               f"unit_orders must be a list, got {_kind(unit_orders)}; "
               "the whole section was ignored")
        unit_orders = None
    mine = frozenset(unit.id for unit in state.units_of(nation_id)
                     if unit.general == general_id)
    assigned: dict[str, UnitOrder] = {}
    for item in unit_orders or []:
        _check_unit_order(state, game_map, nation_id, item, assigned, reject,
                          fog=True, landing=None, allowed=mine)
    valid.unit_orders = {uid: assigned[uid] for uid in sorted(assigned, key=unit_sort_key)}

    report = raw.get("report")
    if report is not None and not isinstance(report, str):
        reject({"report": _echo(report)},
               f"report must be a string, got {_kind(report)}; it was ignored")
        report = None
    valid.report = clean_line(report or "", int(catalog.rule("report_max_chars")))

    stray = [key for key, value in raw.items() if key not in ("unit_orders", "report")
             and not (value is None or value == "" or value == [] or value == {})]
    for key in stray[:_STRAY_KEYS_SHOWN]:
        shown = _stray_key(key)
        reject({_echo(shown): _echo(raw[key])},
               f'a general gives only unit_orders and a report; "{shown}" was ignored')
    if len(stray) > _STRAY_KEYS_SHOWN:
        more = len(stray) - _STRAY_KEYS_SHOWN
        reject({}, f"{more} more {'key was' if more == 1 else 'keys were'} ignored")
    return valid, rejections
