"""A battlefield by the sea (docs/battle-sea-contracts.md, section 15.2): the ground of ``arena``, with the
sea along one long side, shallows and a beach.

``generate_coast(seed)`` draws from a stream of its own, ``battle:coast``, and passes the checks of ``arena``.
There is water wherever the ground lies below ``Arena.sea["level"]``.
"""

from __future__ import annotations

from ..model import rng_for
from . import arena as land
from .arena import CELL, MAX_TRIES, N, SIZE
from .maths import length2, sin_cos
from .model import Arena

SHORE = (196.0, 214.0)      # how wide the sea is, in the middle of its winding
DEEP = 5.0
# metres inland from the water's edge and how high the ground is there, over the level
PROFILE = ((-75.0, -DEEP), (-45.0, -2.7), (-18.0, -1.0), (0.0, 0.0), (32.0, 1.9))
BEHIND = 130.0              # from here on the ground is as it was
ISLET = (45.0, 42.0, 62.0, 10.5)     # off the middle of the field: how far out, half as wide, half as long, and how high over the sea's bed
SEAS = ("Bay", "Sound", "Roads", "Water", "Reach")
ISLETS = ("Rock", "Skerry", "Holm", "Islet")
BEACHES = ("Sands", "Strand", "Beach", "Landing", "Shingle")


def _profile(d: float) -> float:
    if d <= PROFILE[0][0]:
        return PROFILE[0][1]
    for (a, low), (b, high) in zip(PROFILE, PROFILE[1:]):
        if d < b:
            return low + (high - low) * (d - a) / (b - a)
    return PROFILE[-1][1]


class _Shore:
    """Where the water's edge runs, and the ground beside it."""

    def __init__(self, rng):
        self.south = rng.random() < 0.5
        self.wide = rng.uniform(*SHORE)
        self.waves = [(rng.uniform(4.0, 9.0), 6.2831853 / long, rng.uniform(0, 6.28)) for long in (rng.uniform(420, 700), rng.uniform(180, 300))]

    def edge(self, x: float) -> float:
        """How far the water reaches from its side of the field."""
        out = self.wide
        for high, often, off in self.waves:
            out += high * sin_cos(x * often + off)[0]
        return out

    def inland(self, x: float, y: float) -> float:
        return (y if self.south else SIZE - y) - self.edge(x)

    def bed(self, x: float, y: float) -> float:
        """How high the ground is over the level of the sea, there and on the beach: with the islet, that hides the boats of
        one side from the other's until they come round it."""
        far, wide, long, high = ISLET
        q = 1 - length2((x - SIZE / 2) / wide, ((y if self.south else SIZE - y) - far) / long)
        return max(_profile(self.inland(x, y)), high * q * q * (3 - 2 * q) - DEEP if q > 0 else -DEEP)

    def __call__(self, heights: list, hill: dict) -> tuple[list, dict]:
        lowest = min(heights[j][i] for j in range(N) for i in range(N) if self.inland(i * CELL, j * CELL) > BEHIND)
        level = max(DEEP + 1.0, lowest - 1.2)       # below all ground behind the beach
        lift, out = level - (lowest - 1.2), []
        for j in range(N):
            row = []
            for i in range(N):
                d = self.inland(i * CELL, j * CELL)
                share = max(0.0, min(1.0, (d - PROFILE[-1][0]) / (BEHIND - PROFILE[-1][0])))
                share = share * share * (3 - 2 * share)
                own = max(heights[j][i] + lift, level + 1.2)
                row.append(round(own * share + (level + self.bed(i * CELL, j * CELL)) * (1 - share), 2))
            out.append(row)
        return out, {"level": round(level, 2), "side": "south" if self.south else "north"}


def _name(arena: Arena, shore: _Shore, rng) -> None:
    """The sea, its islet and a beach in each half join the places."""
    first, used = arena.name.split(" ")[0], [place["name"].lower() for place in arena.places]

    def add(uid: str, words: tuple, x: float, inland: float, kind: str, adjective: str = "") -> None:
        at = shore.edge(x) + inland
        word = words[rng.randrange(len(words))]
        name = f"{adjective or first} {word}"
        while name.lower() in used:
            name += " II"
        used.append(name.lower())
        arena.places.append({"id": uid, "name": name, "x": x, "y": round(at if shore.south else SIZE - at, 1), "kind": kind})
    add("sea", SEAS, SIZE / 2, -58.0, "sea")
    add("islet", ISLETS, SIZE / 2, ISLET[0] - shore.edge(SIZE / 2), "islet")
    add("beach_a", BEACHES, 330.0, 12.0, "beach", "West")
    add("beach_b", BEACHES, SIZE - 330.0, 12.0, "beach", "East")


def coast_with_tries(seed: int) -> tuple[Arena, int]:
    """The coast for ``seed`` and how many draws it took."""
    rng = rng_for(seed, 0, "battle:coast")
    for tries in range(1, MAX_TRIES + 1):
        shore = _Shore(rng)
        arena = land._attempt(seed, rng, shore)
        if arena is not None:
            _name(arena, shore, rng)
            return arena, tries
    raise RuntimeError(f"no coast passed the checks for seed {seed} in {MAX_TRIES} draws")


def generate_coast(seed: int) -> Arena:
    return coast_with_tries(seed)[0]
