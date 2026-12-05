"""A nation's documents: names, limits and edits (docs/contracts.md 8.1).

A workspace, as stored in a turn file, maps document names to
``{"text": str, "written_turn": int}``. The edit functions here work on plain
``{name: text}`` dicts and return a new dict; they never change their input.
When an edit breaks a rule they raise ``ValueError`` with a sentence a model
can read and act on, because these messages go back to the model as tool
errors.

Choices made where the contract leaves room:

- "Letters and digits" in a name are the ASCII ones, so two names that look
  the same are the same string. Surrounding whitespace is trimmed.
- ``clean_text`` removes control characters other than newline and tab, and
  also lone surrogates, which cannot be written to a UTF-8 file.

Standard library only; nothing here touches the file system (a name is never
used as a path).
"""

from __future__ import annotations

import re
import unicodedata

DEFAULT_DOC_MAX_COUNT = 8
DEFAULT_DOC_MAX_CHARS = 2000

NAME_MAX_CHARS = 40
_NAME = re.compile(r"[A-Za-z0-9 \-_.'()]+")
_SHOW = 60          # longest piece of a bad name quoted back in an error


def _show(name: str) -> str:
    """A bad name, quoted safely and cut short, for an error sentence."""
    text = name if len(name) <= _SHOW else name[:_SHOW] + "..."
    shown = "".join(ch if ch.isprintable() and unicodedata.category(ch) != "Cs"
                    else f"\\u{ord(ch):04x}" for ch in text)
    return '"' + shown.replace('"', "'") + '"'


def _whole(value: object, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return default
    return value


def doc_limits(catalog_rules: dict) -> tuple[int, int]:
    """``(max_count, max_chars)`` from a catalog's ``rules``, with the
    defaults for a catalog that lacks them (or holds something unusable)."""
    rules = catalog_rules if isinstance(catalog_rules, dict) else {}
    return (_whole(rules.get("doc_max_count"), DEFAULT_DOC_MAX_COUNT),
            _whole(rules.get("doc_max_chars"), DEFAULT_DOC_MAX_CHARS))


def check_name(name: object) -> str:
    """The trimmed name, or ValueError saying what is wrong with it."""
    if not isinstance(name, str):
        raise ValueError("a document name must be a string")
    trimmed = name.strip()
    if not trimmed:
        raise ValueError("a document name must not be empty")
    if len(trimmed) > NAME_MAX_CHARS:
        raise ValueError(f"the document name {_show(trimmed)} is {len(trimmed)} characters "
                         f"long; use at most {NAME_MAX_CHARS}")
    if not _NAME.fullmatch(trimmed):
        raise ValueError(f"the document name {_show(trimmed)} has characters that are not "
                         "allowed; use only letters, digits, spaces and - _ . ' ( )")
    return trimmed


def clean_text(text: object) -> str:
    """The text with control characters (other than newline and tab) and
    lone surrogates removed. ValueError if it is not a string."""
    if not isinstance(text, str):
        raise ValueError("a document's text must be a string")
    return "".join(ch for ch in text
                   if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cs"))


def _limits(limits) -> tuple[int, int]:
    try:
        max_count, max_chars = limits
    except (TypeError, ValueError):
        return DEFAULT_DOC_MAX_COUNT, DEFAULT_DOC_MAX_CHARS
    return _whole(max_count, DEFAULT_DOC_MAX_COUNT), _whole(max_chars, DEFAULT_DOC_MAX_CHARS)


def _fit(name: str, text: str, max_chars: int) -> None:
    if len(text) > max_chars:
        raise ValueError(f"the text for {_show(name)} is {len(text):,} characters long; a "
                         f"document holds at most {max_chars:,}. Shorten it and try again")


def _room(docs: dict, name: str, max_count: int) -> None:
    if name not in docs and len(docs) >= max_count:
        raise ValueError(f"you already have {len(docs)} documents, the most allowed; delete "
                         "one or rewrite an existing one instead")


def apply_write(docs: dict[str, str], name, text, limits) -> dict[str, str]:
    """Create or replace a document."""
    max_count, max_chars = _limits(limits)
    name = check_name(name)
    text = clean_text(text)
    _fit(name, text, max_chars)
    _room(docs, name, max_count)
    new = dict(docs)
    new[name] = text
    return new


def apply_append(docs: dict[str, str], name, text, limits) -> dict[str, str]:
    """Add text to a document on a new line, creating it if it is missing."""
    max_count, max_chars = _limits(limits)
    name = check_name(name)
    text = clean_text(text)
    old = docs.get(name)
    if old is None:
        _fit(name, text, max_chars)
        _room(docs, name, max_count)
        combined = text
    else:
        combined = text if not old else old + ("" if old.endswith("\n") else "\n") + text
        if len(combined) > max_chars:
            raise ValueError(f"adding this to {_show(name)} would make it {len(combined):,} "
                             f"characters long; a document holds at most {max_chars:,}. "
                             "Rewrite it shorter with write_document instead")
    new = dict(docs)
    new[name] = combined
    return new


def apply_delete(docs: dict[str, str], name) -> dict[str, str]:
    """Remove a document."""
    name = check_name(name)
    if name not in docs:
        raise ValueError(f"you have no document named {_show(name)}")
    new = dict(docs)
    del new[name]
    return new


def check_documents(docs: object, limits) -> dict[str, str]:
    """Check a whole ``{name: text}`` dict as a leader returned it. Returns
    it with names trimmed and texts cleaned, sorted by name; raises
    ValueError on the first problem."""
    max_count, max_chars = _limits(limits)
    if not isinstance(docs, dict):
        raise ValueError("documents must be an object mapping names to texts")
    checked: dict[str, str] = {}
    for name, text in docs.items():
        clean = check_name(name)
        if clean in checked:
            raise ValueError(f"two documents are named {_show(clean)}")
        checked[clean] = clean_text(text)
    for name in sorted(checked):
        _fit(name, checked[name], max_chars)
    if len(checked) > max_count:
        raise ValueError(f"{len(checked)} documents is more than the {max_count} allowed")
    return {name: checked[name] for name in sorted(checked)}


def stamp(previous: dict, docs: dict[str, str], turn: int) -> dict:
    """The stored workspace for ``docs`` after ``turn``: a document whose text
    is the same as in ``previous`` keeps its ``written_turn``, a new or
    changed one gets ``turn``. Sorted by name."""
    previous = previous if isinstance(previous, dict) else {}
    stored = {}
    for name in sorted(docs):
        text = docs[name]
        before = previous.get(name)
        written = turn
        if isinstance(before, dict) and before.get("text") == text:
            kept = before.get("written_turn")
            if isinstance(kept, int) and not isinstance(kept, bool):
                written = kept
        stored[name] = {"text": text, "written_turn": written}
    return stored
