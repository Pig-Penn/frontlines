"""Reading and writing the files of a run (docs/contracts.md sections 1, 3, 6.3).

A turn file's ``beliefs`` (phase 2, section 7.5) is written as given; ``None``
writes ``{}``, which is what every fog-off turn file holds. Its
``workspaces`` (phase 3, section 8.2) is written as given, and ``None`` writes
no key at all, so a memory-off turn file is phase 2's.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path

from .model import (
    FORMAT_VERSION,
    RUN_FORMAT,
    TURN_FORMAT,
    Catalog,
    GameMap,
    GameState,
    check_format,
)

MANIFEST_NAME = "run.json"
MAP_NAME = "map.json"
CATALOG_NAME = "catalog.json"
TURNS_DIR = "turns"

# On Windows, renaming over a file fails while another process has it open
# (the viewer's server, a sync client). Those holds are brief, so try again.
_REPLACE_ATTEMPTS = 10
_REPLACE_WAIT_S = 0.05


def atomic_write_json(path: Path, data: dict, compact: bool = False) -> None:
    """Write ``data`` as JSON so that a reader never sees a half-written file.

    The text is the same on every platform: one-space indent, sorted keys,
    UTF-8, LF line ends, one trailing newline. It goes to a temp file in the
    same directory, which is then renamed over ``path``. ``compact`` leaves out
    the indent and every space between values, for files of many numbers.
    """
    path = Path(path)
    layout = {"separators": (",", ":")} if compact else {"indent": 1}
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, **layout) + "\n"
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == _REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(_REPLACE_WAIT_S * (attempt + 1))
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def read_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def turn_file_name(turn: int) -> str:
    """The file name for a turn: 7 -> "turn_0007.json"."""
    if isinstance(turn, bool) or not isinstance(turn, int) or turn < 0:
        raise ValueError(f"not a turn number: {turn!r}")
    return f"turn_{turn:04d}.json"


def empty_record(nation_ids: list[str]) -> dict:
    """The record of a turn in which nothing happened (turn 0)."""
    return {
        "events": [],
        "orders": {nation_id: None for nation_id in nation_ids},
        "rejections": {nation_id: [] for nation_id in nation_ids},
        "leaders": {},
    }


def make_turn_file(state: GameState, record: dict | None,
                   beliefs: dict | None = None,
                   workspaces: dict | None = None) -> dict:
    """The contents of the turn file for ``state`` (contracts 3.4). With no
    record, an empty one is used; with no beliefs, ``{}``; with no
    workspaces, no ``workspaces`` key."""
    if record is None:
        record = empty_record(sorted(state.nations))
    data = {
        "format": TURN_FORMAT,
        "version": FORMAT_VERSION,
        "turn": state.turn,
        "date": state.date,
        "state": state.to_dict(),
        "record": record,
        "beliefs": {} if beliefs is None else copy.deepcopy(beliefs),
    }
    if workspaces is not None:
        data["workspaces"] = copy.deepcopy(workspaces)
    return data


class RunDir:
    """One run's directory: run.json, map.json, catalog.json and turns/."""

    def __init__(self, path: Path):
        self.path = Path(path)

    @property
    def manifest_path(self) -> Path:
        return self.path / MANIFEST_NAME

    @property
    def map_path(self) -> Path:
        return self.path / MAP_NAME

    @property
    def catalog_path(self) -> Path:
        return self.path / CATALOG_NAME

    @property
    def turns_path(self) -> Path:
        return self.path / TURNS_DIR

    def turn_path(self, turn: int) -> Path:
        return self.turns_path / turn_file_name(turn)

    @classmethod
    def create(cls, root: Path, run_id: str, game_map: GameMap,
               catalog: Catalog, manifest: dict) -> "RunDir":
        """Make ``root/run_id`` and write the map, the catalog and the manifest
        into it. Refuses to write over an existing run."""
        if (not isinstance(run_id, str) or not run_id or run_id in (".", "..")
                or any(char in run_id for char in '/\\:')):
            raise ValueError(f"not a usable run id: {run_id!r}")
        run_dir = cls(Path(root) / run_id)
        if run_dir.manifest_path.exists():
            raise FileExistsError(f"a run already exists at {run_dir.path}")
        run_dir.turns_path.mkdir(parents=True, exist_ok=True)
        atomic_write_json(run_dir.map_path, game_map.to_dict())
        atomic_write_json(run_dir.catalog_path, catalog.to_dict())
        run_dir.write_manifest(manifest)
        return run_dir

    def write_manifest(self, manifest: dict) -> None:
        atomic_write_json(self.manifest_path, manifest)

    def read_manifest(self) -> dict:
        manifest = read_json(self.manifest_path)
        check_format(manifest, RUN_FORMAT, f"run manifest {self.manifest_path}")
        return manifest

    def write_turn(self, state: GameState, record: dict | None,
                   beliefs: dict | None = None,
                   workspaces: dict | None = None) -> None:
        """Write the turn file for ``state.turn``."""
        self.turns_path.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.turn_path(state.turn),
                          make_turn_file(state, record, beliefs, workspaces))

    def read_turn(self, turn: int) -> dict:
        """The whole turn file as a dict. Its ``state`` loads with
        ``GameState.from_dict``."""
        path = self.turn_path(turn)
        data = read_json(path)
        check_format(data, TURN_FORMAT, f"turn file {path}")
        return data

    def load_map(self) -> GameMap:
        return GameMap.from_dict(read_json(self.map_path))

    def load_catalog(self) -> Catalog:
        return Catalog.from_dict(read_json(self.catalog_path))
