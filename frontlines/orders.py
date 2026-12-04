"""Checking a leader's orders (docs/contracts.md sections 4 and 6.4).

``validate_orders`` takes whatever a leader sent (normally the parsed JSON
orders object) and returns the orders the engine will carry out, plus a list
of rejections ``{"order": {...}, "reason": "text"}``. It never raises on bad
leader input: wrong types, nulls, nested junk, unknown ids and huge numbers
are all turned into rejections. Each reason is a short sentence written to
the leader, because it is shown to that leader in its next briefing.

Choices made where section 4 is silent:

- A section that is missing or ``null`` is treated as empty, without a
  rejection. A section of any other wrong type is dropped with a rejection.
- Unknown keys, at the top level or inside an item, are ignored.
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
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .model import Catalog, GameMap, GameState, Settings, UnitOrder, unit_sort_key

COMMENTARY_LIMIT = 500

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


def _valid_unit_id(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        unit_sort_key(value)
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

    assigned: dict[str, UnitOrder] = {}
    for item in unit_orders or []:
        _check_unit_order(state, game_map, nation_id, item, assigned, reject)
    valid.unit_orders = {uid: assigned[uid]
                         for uid in sorted(assigned, key=unit_sort_key)}

    for item in builds or []:
        _check_build(state, game_map, catalog, settings, nation_id, item,
                     valid.builds, reject)

    valid.commentary = (commentary or "").strip()[:COMMENTARY_LIMIT]
    return valid, rejections


def _check_unit_order(state: GameState, game_map: GameMap, nation_id: str,
                      item: object, assigned: dict[str, UnitOrder], reject) -> None:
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
    if action not in ("move", "hold") or not isinstance(action, str):
        reject(narrowed(unit_ids),
               f'action must be "move" or "hold", got {_show(action)}')
        return
    if action == "move":
        if target is None:
            reject(narrowed(unit_ids), "a move order needs a target region id")
            return
        if not isinstance(target, str) or target not in game_map.regions:
            reject(narrowed(unit_ids), f"{_show(target)} is not a region on the map")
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
        unit = state.units.get(unit_id) if _valid_unit_id(unit_id) else None
        if unit is None:
            reject(narrowed([unit_id]), f"{_show(unit_id)} is not one of your units")
            continue
        if unit.nation != nation_id:
            reject(narrowed([unit_id]), f"{unit_id} is an enemy unit, not one of yours")
            continue
        if action == "move" and target != unit.region:
            assigned[unit_id] = UnitOrder("move", target)
        else:
            assigned[unit_id] = UnitOrder("hold")


def _check_build(state: GameState, game_map: GameMap, catalog: Catalog,
                 settings: Settings, nation_id: str, item: object,
                 accepted: list[tuple[str, str]], reject) -> None:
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

    if not isinstance(unit_type, str) or unit_type not in catalog.units:
        types = ", ".join(sorted(catalog.units))
        reject(narrowed(raw_count),
               f"{_show(unit_type)} is not a unit type; the types are {types}")
        return
    if not isinstance(region_id, str) or region_id not in game_map.regions:
        reject(narrowed(raw_count), f"{_show(region_id)} is not a region on the map")
        return
    if not game_map.regions[region_id].city:
        reject(narrowed(raw_count),
               f"{region_id} is not a city; units can only be built in cities you own")
        return
    if state.owners.get(region_id) != nation_id:
        reject(narrowed(raw_count), f"{region_id} is not a city you own")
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
    cost = catalog.units[unit_type].cost
    spent = sum(catalog.units[t].cost for t, _ in accepted)
    points_left = points - spent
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
