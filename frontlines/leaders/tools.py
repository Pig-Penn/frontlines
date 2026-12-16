"""The tools a leader uses during its turn when memory is on (docs/contracts.md 8.5).

Provider-neutral and standard library only. ``tool_specs`` defines the tools;
the Claude and Ollama leaders translate them to their wire formats and run
the loop. ``ToolSession`` executes the calls of one turn.

A model's arguments may not match the schemas (Ollama does not enforce them),
so ``ToolSession.call`` checks every argument itself and never raises: a bad
call gives ``ToolOutcome(text="Error: ...", is_error=True)`` and changes
nothing. Document text is the model's own writing; it only ever goes back to
the model in tool results, labelled as its own note.

``submit_orders`` passes the orders on raw, with one leniency: a top-level
value of an orders key whose schema type is array or object (``unit_orders``,
``builds``, ``recon``, ``construct``, ``bomb``) that is a string holding JSON for a list or an object
is replaced by the parsed value (qwen3.5:9b once sent ``unit_orders`` as such
a string, on 2026-12-05). A string that does not parse cleanly is recovered in
this order: (a) if the arguments object has exactly one key, the text
``{"<key>": <value>`` (plus ``}`` when the value does not end with one) is
parsed, and an object result replaces the arguments (the model swallowed the
whole orders object into that one string; the per-key leniency then runs once
more, without this step); (b) otherwise the leading JSON value of the string
is taken when it is a list or an object, and what follows is ignored; (c) a
list whose last brackets are missing is read with them added (qwen3.5:9b sent
``fleet`` as ``[{...}`` on 2026-12-15), but not one cut off inside a string,
nor an object, since a partial ``research`` would replace the allocation; (d) a
value that is still a string is logged as one warning (the key and its first
200 characters) and left as it came. It never raises. Strings such as
``commentary`` and ``message`` are never touched; everything else is left for
``validate_orders``.

Phase 4 stage A: ``tool_specs(fog, economy)`` gives ``submit_orders`` the
schema ``orders_schema(fog, economy)``, and a session takes the economy flag
from ``briefing.static["economy"]`` (absent means off), so ``construct`` is
recovered like the other array sections.

Phase 5 stage A: ``tool_specs(fog, economy, tech_fields)`` gives
``submit_orders`` the schema ``orders_schema(fog, economy, tech_fields)``
(the nullable ``research`` object), and a session takes the field ids from
``briefing.static["tech"]["fields"]`` (``tech_fields_of``; none without
tech). ``research`` is then decoded from a JSON string like the other
sections, and these shapes are recovered (contracts 13.5 accepts an object
of whole numbers): a list of ``{"field", "points"}`` objects, or of
one-key ``{field: points}`` objects, becomes one object (an empty list
does not: it would clear the allocation, where ``[]`` elsewhere changes
nothing); a string holding a
whole number (``"10"``, ``"10.0"``) becomes that number; a key that names a
field in other letter case (``"Armor"``) becomes the field id. A list that
is not entirely of those shapes, a field named twice, two keys that fold to
the same field, and every other value are passed on as they came, for
``validate_orders`` to reject. ``true``/``false`` are never turned into
numbers.

Phase 5 stage B: the schema (and so ``tool_specs``) has the ``bomb`` array
whenever it has ``research`` (contracts 14.2). Like ``recon``, ``bomb`` gets
only the leniency above (a JSON string is parsed); its items are passed on
as they came, for ``validate_orders`` to check.

The naval step (contracts 15.5, 15.8): ``tool_specs(..., navy)`` gives
``submit_orders`` the schema with ``fleet`` and the action ``land``, and a
session takes the flag from ``briefing.static["navy"]`` (``navy_of``; absent
means off), so ``fleet`` is recovered from a JSON string as ``unit_orders`` is.

Phase 6 stage A (contracts 17.6): ``specs_for(static)`` gives the tools of the
reader of a briefing whose ``static`` dict this is: ``tool_specs`` for its
flags, with ``orders.schema_for(static)`` as the schema of ``submit_orders``
(so a leader with a staff gets the ``command`` section), and no tools at all
for a general. The providers take their tools from it, and a session takes
its array and object keys from ``schema_for(static)``, so ``command`` sent as
a JSON string is recovered as ``unit_orders`` is; its items are passed on as
they came, for ``validate_orders`` to check.

Phase 6 stage B (contracts 17.22): ``specs_for`` gives no tools for an
adviser's static either (``role`` ``adviser``): he sends a paper in one call.
For a leader with an adviser seat the ``command`` property of
``submit_orders`` is the one ``schema_for`` gives, with the action ``advise``.

Phase 7 stage A (contracts 18.8): ``submit_orders`` has the ``peace`` string
exactly when the static has ``peace`` (``schema_for``). ``peace`` is a string,
so the array and object leniency above never touches it; instead, when the
session's static has ``peace`` and the orders have the key, two shapes are
recovered as ``research`` is, never raising: a list of exactly one string
becomes that string, and a string that parses as JSON to a string
(``"\"accept\""``) becomes that string. Anything else is left for
``validate_orders``.

Phase 7 stage B (contracts 19.8): ``submit_orders`` has ``design`` (an array)
and ``retire_design`` (a string) exactly when the static has ``designs``
(``schema_for``). ``design`` sent as JSON text is decoded with the other array
keys; then, when the session's static has ``designs``, in each object of the
list (or a bare object) ``attack``, ``defense``, ``speed``, ``max_strength``
and ``max`` written as a whole number in a string (``"12"``, ``" 7 "``)
become that number, as a research value does; ``"1.5"``, ``"twelve"``, a
bare object's shape, ``null`` and ``"none"`` are left for ``validate_orders``.
``retire_design`` is recovered as ``peace`` is.
"""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass

from ..briefing import Briefing
from ..orders import orders_schema, schema_for
from ..workspace import (
    DEFAULT_DOC_MAX_CHARS,
    DEFAULT_DOC_MAX_COUNT,
    apply_append,
    apply_delete,
    apply_write,
    check_name,
)

log = logging.getLogger(__name__)

TOOL_NAMES = ("read_document", "write_document", "append_document",
              "delete_document", "past_turn", "submit_orders")

_LOG_CHARS = 40       # longest name or tool name kept in the log
_SHOW_CHARS = 40      # longest unknown tool name quoted back in an error
_CLOSE_DEPTH = 16     # deepest nesting of a list whose closing brackets are added

_NAME_PROPERTY = {
    "type": "string",
    "description": "The document's name: 1 to 40 letters, digits, spaces and - _ . ' ( ). "
                   "Names are case-sensitive.",
}


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _specs_without_orders() -> list[dict]:
    return [
        {"name": "read_document",
         "description": "Show the full text of one of your documents. Your briefing lists "
                        "them by name with their first line.",
         "input_schema": _object({"name": _NAME_PROPERTY})},
        {"name": "write_document",
         "description": "Create a document, or replace the whole text of an existing one. "
                        "Documents are your only memory from one turn to the next.",
         "input_schema": _object({
             "name": _NAME_PROPERTY,
             "text": {"type": "string", "description": "The complete new text."}})},
        {"name": "append_document",
         "description": "Add text on a new line at the end of a document, creating it if "
                        "it does not exist. Good for logs.",
         "input_schema": _object({
             "name": _NAME_PROPERTY,
             "text": {"type": "string", "description": "The text to add."}})},
        {"name": "delete_document",
         "description": "Delete one of your documents.",
         "input_schema": _object({"name": _NAME_PROPERTY})},
        {"name": "past_turn",
         "description": "Show what your briefing told you about an earlier turn: its "
                        "events, your rejected orders and the messages.",
         "input_schema": _object({
             "turn": {"type": "integer",
                      "description": "A turn already played, from 1 to last turn."}})},
    ]


def tech_fields_of(static: object) -> tuple[str, ...]:
    """The research field ids of a briefing's ``static``, sorted; ``()``
    without tech (no ``tech`` key, or one that cannot be read)."""
    tech = static.get("tech") if isinstance(static, dict) else None
    fields = tech.get("fields") if isinstance(tech, dict) else None
    if not isinstance(fields, dict):
        return ()
    return tuple(sorted(f for f in fields if isinstance(f, str)))


def navy_of(static: object) -> bool:
    """Whether a briefing's ``static`` has navy in play (``navy``; absent
    means off)."""
    return isinstance(static, dict) and bool(static.get("navy", False))


def tool_specs(fog: bool, economy: bool = False,
               tech_fields: tuple[str, ...] | list[str] = (),
               navy: bool = False) -> list[dict]:
    """``[{"name", "description", "input_schema"}]`` in ``TOOL_NAMES`` order,
    the same on every call (a fresh copy each time). ``submit_orders`` takes
    ``orders_schema(fog, economy, tech_fields)`` (with ``tech_fields``, the
    nullable ``research`` object and the ``bomb`` array, placed as there);
    with no ``tech_fields`` the specs are exactly as before phase 5. With
    ``navy`` the schema also has ``fleet`` and the action ``land`` (15.5)."""
    return _specs(orders_schema(bool(fog), bool(economy), tuple(tech_fields), bool(navy)))


def specs_for(static: object) -> list[dict]:
    """The tools of the reader of a briefing whose ``static`` dict this is
    (contracts 17.6): ``tool_specs`` for its flags, with
    ``orders.schema_for(static)`` as the input schema of ``submit_orders``
    (the ``command`` section for a leader with a staff). ``[]`` for a
    general's static (17.6) and for an adviser's (17.22): neither has tools.
    A fresh copy on every call."""
    if isinstance(static, dict) and static.get("role") in ("general", "adviser"):
        return []
    return _specs(schema_for(static))


def _specs(schema: dict) -> list[dict]:
    """The five document tools and ``submit_orders`` taking a copy of ``schema``."""
    specs = copy.deepcopy(_specs_without_orders())   # the name schema is shared within
    specs.append({
        "name": "submit_orders",
        "description": "Send your orders for this turn and end your turn. Takes the orders "
                       "object described under ORDERS FORMAT. Call it exactly once, last.",
        "input_schema": copy.deepcopy(schema),
    })
    return specs


@dataclass
class ToolOutcome:
    text: str                    # what goes back to the model
    is_error: bool = False
    orders: dict | None = None   # set only by a successful submit_orders


def _quoted(name: str) -> str:
    return f'"{name}"'


def _shown(value: object) -> str:
    """A short, printable rendering of something the model sent."""
    text = value if isinstance(value, str) else repr(value)
    text = text if len(text) <= _SHOW_CHARS else text[:_SHOW_CHARS] + "..."
    return "".join(ch if ch.isprintable() else "?" for ch in text)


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


def _structured_keys(schema: dict) -> tuple[str, ...]:
    """The keys of an object schema whose type is array or object (a type
    may be a list such as ``["string", "null"]``), sorted."""
    keys = []
    for key, prop in (schema.get("properties") or {}).items():
        kind = prop.get("type") if isinstance(prop, dict) else None
        kinds = kind if isinstance(kind, list) else [kind]
        if "array" in kinds or "object" in kinds:
            keys.append(key)
    return tuple(sorted(keys))


def _swallowed_object(key: str, value: str) -> dict | None:
    """The orders object a model wrote inside the string of its first key
    (``{"unit_orders": "[...], \\"builds\\": [...]}"}``), or None."""
    head = '{"' + key + '": '
    for tail in ("",) if value.endswith("}") else ("", "}"):
        try:
            whole = json.loads(head + value + tail)
        except (ValueError, RecursionError):
            continue
        if isinstance(whole, dict):
            return whole
    return None


def _leading_value(value: str) -> object:
    """The JSON value at the start of ``value``, or None."""
    try:
        return json.JSONDecoder().raw_decode(value.lstrip())[0]
    except (ValueError, RecursionError):
        return None


def _closed_list(value: str) -> list | None:
    """The list in ``value`` with its missing closing brackets added, or None
    when that does not make a non-empty list (cut off inside a string, a
    bracket that does not match, not a list at all, nested too deep)."""
    text = value.strip()
    if not text.startswith("["):
        return None
    missing: list[str] = []          # the closers still owed, innermost last
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            missing.append("]" if char == "[" else "}")
            if len(missing) > _CLOSE_DEPTH:
                return None
        elif char in "]}":
            if not missing or missing.pop() != char:
                return None
    if in_string or not missing:
        return None
    try:
        closed = json.loads(text + "".join(reversed(missing)))
    except (ValueError, RecursionError):
        return None
    return closed if isinstance(closed, list) and closed else None


def _points(value: object) -> object:
    """A research value with a whole number written as a string (``"10"``,
    ``" 10.0 "``) as that number; anything else as it came."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError:
        return value
    return int(number) if number.is_integer() else value


def _recover_research(value: object, fields: tuple[str, ...]) -> object:
    """``research`` in the shape ``validate_orders`` reads (see the module
    notes), or ``value`` unchanged when it cannot be recovered."""
    if (isinstance(value, dict) and set(value) == {"field", "points"}
            and isinstance(value["field"], str) and "field" not in fields):
        value = [value]                      # one {field, points} object
    if isinstance(value, list) and value:   # [] is not an allocation: validation rejects it
        merged: dict = {}
        for item in value:
            if not isinstance(item, dict):
                return value
            if set(item) == {"field", "points"} and isinstance(item["field"], str):
                key, points = item["field"], item["points"]
            elif len(item) == 1 and "field" not in item:
                key, points = next(iter(item.items()))
            else:
                return value
            if key in merged:
                return value
            merged[key] = points
        value = merged
    if not isinstance(value, dict):
        return value
    by_fold = {field.casefold(): field for field in fields}
    recovered: dict = {}
    for key, points in value.items():
        name = key
        if isinstance(key, str) and key not in fields:
            name = by_fold.get(key.strip().casefold(), key)
        if name in recovered:
            return value                     # two keys for one field: leave it to validation
        recovered[name] = _points(points)
    return recovered


def _recover_peace(value: object) -> object:
    """``peace`` in the shape ``validate_orders`` reads (contracts 18.8): a
    list of exactly one string as that string, a string holding a JSON
    string as that string; anything else as it came."""
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        return value[0]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            return value
        if isinstance(parsed, str):
            return parsed
    return value


# The stats a design's object may send as a string of a whole number (19.8).
_DESIGN_NUMBERS = ("attack", "defense", "speed", "max_strength", "max")


def _design_numbers(item: dict) -> dict:
    """A design object with its stats written as whole numbers in strings
    turned into numbers; a new dict, other keys as they came."""
    recovered = dict(item)
    for key in _DESIGN_NUMBERS:
        if key in recovered:
            recovered[key] = _points(recovered[key])
    return recovered


def _recover_design(value: object) -> object:
    """``design`` in the shape ``validate_orders`` reads (contracts 19.8):
    in each object of a list, and in a bare object, the stats sent as a
    string of a whole number become that number. The shape is never changed
    (a bare object, ``null`` and ``"none"`` stay as they are) and the value
    sent is not changed."""
    if isinstance(value, dict):
        return _design_numbers(value)
    if isinstance(value, list):
        return [_design_numbers(item) if isinstance(item, dict) else item for item in value]
    return value


def _recover_retire(value: object) -> object:
    """``retire_design`` in the shape ``validate_orders`` reads (contracts
    19.8), as ``peace`` is: a list of exactly one string as that string, a
    string holding a JSON string as that string, and an empty list as
    ``"none"`` (as ``design`` reads ``[]``); anything else as it came."""
    if isinstance(value, list) and not value:
        return "none"
    return _recover_peace(value)


class _BadCall(Exception):
    """A call the model can fix; the message is the reason."""


class ToolSession:
    """One turn's tool calls, on a working copy of the nation's documents."""

    _ARGS = {
        "read_document": ("name",),
        "write_document": ("name", "text"),
        "append_document": ("name", "text"),
        "delete_document": ("name",),
        "past_turn": ("turn",),
    }

    def __init__(self, briefing: Briefing):
        self._turn = briefing.turn
        self._history = getattr(briefing, "history", None)
        static = briefing.static if isinstance(briefing.static, dict) else {}
        self._limits = (self._limit(static.get("doc_max_count"), DEFAULT_DOC_MAX_COUNT),
                        self._limit(static.get("doc_max_chars"), DEFAULT_DOC_MAX_CHARS))
        stored = getattr(briefing, "documents", None)
        stored = stored if isinstance(stored, dict) else {}
        self._original: dict[str, str] = {}
        self._written: dict[str, int] = {}
        for name in sorted(n for n in stored if isinstance(n, str)):
            entry = stored[name]
            if isinstance(entry, dict) and isinstance(entry.get("text"), str):
                self._original[name] = entry["text"]
                written = entry.get("written_turn")
                if isinstance(written, int) and not isinstance(written, bool):
                    self._written[name] = written
        self._docs = dict(self._original)
        self._log: list[dict] = []
        self._tech_fields = tech_fields_of(static)
        self._structured_keys = _structured_keys(schema_for(static))
        self._peace = "peace" in static                 # phase 7 (18.8)
        self._designs = "designs" in static             # phase 7 stage B (19.8)

    @staticmethod
    def _limit(value: object, default: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return default
        return value

    # -- public -----------------------------------------------------------

    def call(self, name: str, args: object) -> ToolOutcome:
        """Run one tool call. Never raises."""
        try:
            entry = self._log_entry(name, args)
        except Exception:                    # e.g. a name whose repr fails
            entry = {"tool": "?"}
        self._log.append(entry)
        try:
            outcome = self._call(name, args)
        except _BadCall as exc:
            outcome = ToolOutcome(text=f"Error: {exc}", is_error=True)
        except ValueError as exc:            # a workspace rule: its sentence is for the model
            outcome = ToolOutcome(text=f"Error: {exc}.", is_error=True)
        except Exception as exc:             # a bug here must not end the turn
            outcome = ToolOutcome(
                text=f"Error: the tool failed ({type(exc).__name__}); try something else.",
                is_error=True)
        if outcome.is_error:
            entry["error"] = True
        return outcome

    def documents(self) -> dict[str, str] | None:
        """The working copy as ``{name: text}`` sorted by name, or None if it
        is the same as at the start of the turn."""
        if self._docs == self._original:
            return None
        return {name: self._docs[name] for name in sorted(self._docs)}

    def log(self) -> list[dict]:
        return [dict(entry) for entry in self._log]

    # -- the tools ----------------------------------------------------------

    @staticmethod
    def _log_entry(name: object, args: object) -> dict:
        if isinstance(name, str) and name in TOOL_NAMES:
            entry: dict = {"tool": name}
        else:
            text = name if isinstance(name, str) else repr(name)
            entry = {"tool": text[:_LOG_CHARS]}
            return entry
        if isinstance(args, dict):
            if name in ("read_document", "write_document", "append_document",
                        "delete_document") and isinstance(args.get("name"), str):
                entry["name"] = args["name"][:_LOG_CHARS]
            elif name == "past_turn":
                turn = args.get("turn")
                if isinstance(turn, int) and not isinstance(turn, bool):
                    entry["turn"] = turn
        return entry

    def _call(self, name: object, args: object) -> ToolOutcome:
        if not isinstance(name, str) or name not in TOOL_NAMES:
            raise _BadCall(f"there is no tool named {_shown(name)}. The tools are: "
                           + ", ".join(TOOL_NAMES) + ".")
        if name == "submit_orders":
            if not isinstance(args, dict):
                raise _BadCall(f"submit_orders takes the orders object, got {_kind(args)}.")
            return ToolOutcome(text="Orders received. Your turn is over.",
                               orders=self._decode_strings(args))
        self._check_args(name, args)
        return getattr(self, f"_{name}")(args)

    def _decode_strings(self, args: dict) -> dict:
        """The orders with list or object sections a model sent as JSON text
        (``"unit_orders": "[{...}]"``) parsed, and the whole orders object
        recovered when it was swallowed into one string. Only keys whose
        schema type is array or object are touched; everything else stays raw
        for ``validate_orders``. Returns a new dict; ``args`` is not changed.
        Never raises."""
        try:
            decoded = self._decode_keys(args, True)
        except Exception:                     # leniency must never end the turn
            return dict(args)
        if self._tech_fields and "research" in decoded:
            try:
                decoded["research"] = _recover_research(decoded["research"],
                                                        self._tech_fields)
            except Exception:
                pass
        if self._peace and "peace" in decoded:
            try:
                decoded["peace"] = _recover_peace(decoded["peace"])
            except Exception:
                pass
        if self._designs:
            for key, recover in (("design", _recover_design),
                                 ("retire_design", _recover_retire)):
                if key in decoded:
                    try:
                        decoded[key] = recover(decoded[key])
                    except Exception:
                        pass
        return decoded

    def _decode_keys(self, args: dict, allow_whole: bool) -> dict:
        decoded = dict(args)
        for key in self._structured_keys:
            value = decoded.get(key)
            if not isinstance(value, str):
                continue
            try:
                parsed = json.loads(value)
            except (ValueError, RecursionError):
                pass
            else:
                if isinstance(parsed, (list, dict)):
                    decoded[key] = parsed
                continue                      # parsed cleanly: nothing to recover
            if allow_whole and len(args) == 1:
                whole = _swallowed_object(key, value)
                if whole is not None:
                    return self._decode_keys(whole, False)
            leading = _leading_value(value)
            if leading is None:
                leading = _closed_list(value)
            if isinstance(leading, (list, dict)):
                decoded[key] = leading
            else:
                log.warning("submit_orders: %r is a string that is not JSON for a list or "
                            "an object; left as it came: %r", key, value[:200])
        return decoded

    def _check_args(self, tool: str, args: object) -> None:
        wanted = self._ARGS[tool]
        listed = ", ".join(wanted)
        if not isinstance(args, dict):
            raise _BadCall(f"{tool} takes an object with {listed}; got {_kind(args)}.")
        extra = sorted(_shown(key) for key in args if key not in wanted)
        if extra:
            raise _BadCall(f"{tool} takes only {listed}; remove {', '.join(extra)}.")
        missing = [key for key in wanted if key not in args]
        if missing:
            raise _BadCall(f"{tool} needs {', '.join(missing)}.")
        for key in wanted:
            value = args[key]
            if key == "turn":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise _BadCall(f"turn must be a whole number, got {_kind(value)}.")
            elif not isinstance(value, str):
                raise _BadCall(f"{key} must be a string, got {_kind(value)}.")

    def _count(self) -> str:
        return f"You have {len(self._docs)} of {self._limits[0]} documents."

    def _read_document(self, args: dict) -> ToolOutcome:
        name = check_name(args["name"])
        if name not in self._docs:
            names = ", ".join(_quoted(n) for n in sorted(self._docs)) or "none"
            raise _BadCall(f"you have no document named {_quoted(name)}. "
                           f"Your documents: {names}.")
        text = self._docs[name]
        written = self._written.get(name)
        when = ("written earlier this turn" if written == self._turn
                else f"last written on turn {written}" if written is not None
                else "of unknown date")
        return ToolOutcome(
            text=f"Your own note {_quoted(name)}, {when} ({len(text):,} of "
                 f"{self._limits[1]:,} characters):\n" + (text if text else "(empty)"))

    def _write_document(self, args: dict) -> ToolOutcome:
        name = check_name(args["name"])
        existed = name in self._docs
        self._docs = apply_write(self._docs, name, args["text"], self._limits)
        self._written[name] = self._turn
        verb = "Replaced" if existed else "Created"
        return ToolOutcome(text=f"{verb} {_quoted(name)} ({len(self._docs[name]):,} of "
                                f"{self._limits[1]:,} characters). {self._count()}")

    def _append_document(self, args: dict) -> ToolOutcome:
        name = check_name(args["name"])
        existed = name in self._docs
        self._docs = apply_append(self._docs, name, args["text"], self._limits)
        self._written[name] = self._turn
        verb = "Added to" if existed else "Created"
        return ToolOutcome(text=f"{verb} {_quoted(name)} (now {len(self._docs[name]):,} of "
                                f"{self._limits[1]:,} characters). {self._count()}")

    def _delete_document(self, args: dict) -> ToolOutcome:
        name = check_name(args["name"])
        self._docs = apply_delete(self._docs, name)
        self._written.pop(name, None)
        return ToolOutcome(text=f"Deleted {_quoted(name)}. {self._count()}")

    def _past_turn(self, args: dict) -> ToolOutcome:
        turn = args["turn"]
        last = self._turn - 1
        if last < 1:
            raise _BadCall("no turn has been played yet, so there is no past turn to show.")
        allowed = "turn 1" if last == 1 else f"turns 1 to {last}"
        if not 1 <= turn <= last:
            raise _BadCall(f"turn {turn} has not been played or is out of range; you can ask "
                           f"for {allowed}.")
        text = None
        if callable(self._history):
            try:
                text = self._history(turn)
            except Exception:
                text = None
        if not isinstance(text, str):
            raise _BadCall(f"the record of turn {turn} is not available; you can ask for "
                           f"{allowed}.")
        return ToolOutcome(text=text)
