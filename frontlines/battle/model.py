"""The shared data of a battle (docs/battle-contracts.md section 8).

``Spec`` is what a design comes to once built; it never changes. ``Machine``,
``Shell`` and ``World`` are the changing state, and ``World.to_dict`` holds all
of it, so a battle can go on from any round's file.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from functools import cached_property

from .maths import unit

TICKS_PER_S = 60
DT = 1 / TICKS_PER_S
SIDES = ("a", "b")
CREW = ("driver", "commander", "gunner", "loader")
OUTSIDE = ("track_l", "track_r", "barrel")          # and the wheels of a car: Spec.wheels

FIGHTING, ABANDONED, DESTROYED = "fighting", "abandoned", "destroyed"


@dataclass(frozen=True)
class Spec:
    """One built design: everything the engine needs, worked out once.

    ``hull`` and ``turret`` are the catalog entries (slopes in radians), as are
    ``engine``, ``tracks`` (None for a fixed gun; tyres for a car) and ``gun``. ``armour`` is
    ``{"hull": {face: mm}, "turret": {face: mm}}`` with the faces front, side,
    rear, top and bottom.
    """
    name: str
    design: dict                 # as accepted, with every armour face filled in
    hull_id: str
    hull: dict
    engine: dict | None
    tracks: dict | None
    turret: dict
    gun: dict
    armour: dict
    mass: float
    inertia: tuple[float, float, float]     # about hull x, y, z
    cost: int
    ammo: dict                              # {"ap": rounds, "he": rounds} when full
    aft: dict | None = None                 # a boat's second gun (section 15.4): its turret, gun, armour and ammo

    @property
    def fixed(self) -> bool:
        return bool(self.hull["fixed"])

    @property
    def casemate(self) -> bool:
        """Whether its gun stands in walls built on the hull instead of in a turret: the gun
        turns only within its ``arc``, and the driver brings it round with the hull."""
        return self.turret["ring"] == 0 and not self.fixed

    @property
    def shielded(self) -> bool:
        """Whether its crew has a plate in front of it and nothing at its sides and back."""
        return self.fixed or bool(self.turret.get("shield"))

    @property
    def mg(self) -> bool:
        """Whether it has a machine gun beside its gun."""
        return not self.fixed and self.turret.get("mg", True)

    @property
    def usual(self) -> str:
        """The round that is loaded when there is nothing to choose it by: what it has more of."""
        return "he" if self.ammo["he"] > self.ammo["ap"] else "ap"

    @property
    def wheels(self) -> dict[str, tuple[float, float]]:
        """A car's wheels, by part: how far each stands ahead of the hull's middle and to
        its left. Empty for a machine on tracks and for a fixed gun."""
        if self.tracks is None:
            return {}
        out = (self.hull["width"] + self.tracks["width"]) / 2
        return {f"wheel_{side}{i + 1}": (x, y) for side, y in (("l", out), ("r", -out))
                for i, x in enumerate(self.hull.get("axles", ()))}

    @property
    def half(self) -> tuple[float, float, float]:
        """Half the hull box's length, width and height. The box's centre is
        ``hull["hull_up"]`` above the machine's origin."""
        return (self.hull["length"] / 2, self.hull["width"] / 2, self.hull["height"] / 2)

    @property
    def turret_half(self) -> tuple[float, float, float]:
        return (self.turret["length"] / 2, self.turret["width"] / 2, self.turret["height"] / 2)

    @property
    def turret_at(self) -> tuple[float, float, float]:
        """The centre of the turret box in the hull frame; it turns about the
        vertical line through this point. The barrel starts at the middle of the
        turret's front face and is ``gun["length"]`` long."""
        up = self.hull["hull_up"] + self.hull["height"] / 2 + self.turret["height"] / 2
        return (self.hull.get("turret_x", self.turret["x"]), 0.0, up)

    @property
    def seats(self) -> tuple[str, ...]:
        """The crew this machine has, in the order of ``CREW``."""
        inside = set(self.hull["inside"]) | set(self.turret["inside"]) | set(self.hull.get("boat", {}).get("bridge", {}).get("inside", ()))
        return tuple(name for name in CREW if name in inside)

    @property
    def parts(self) -> tuple[str, ...]:
        """Every part that is not crew, sorted; tracks or wheels only when it has them."""
        inside = (set(self.hull["inside"]) | set(self.turret["inside"])) - set(CREW)
        inside.add("barrel")
        if self.tracks is not None:
            inside |= set(self.wheels) or {"track_l", "track_r"}
        return tuple(sorted(inside))


@dataclass(frozen=True)
class SquadSpec:
    """One design of infantry (contracts section 12). ``kind`` is its entry in the
    catalog's ``squads.weapons``."""
    name: str
    design: dict                 # as accepted: {"name", "hull": "squad", "weapon"}
    weapon: str
    kind: dict
    cost: int
    hull_id: str = "squad"
    fixed: bool = False


@dataclass(frozen=True)
class PlaneSpec:
    """One design of plane (contracts section 14). ``kind`` is its entry in the catalog's
    ``air.planes``, ``stores`` what hangs under it: "bombs", "rockets" or None."""
    name: str
    design: dict                 # as accepted: {"name", "hull"} and for some "stores"
    kind_id: str
    kind: dict
    stores: str | None
    cost: int
    fixed: bool = False

    @property
    def hull_id(self) -> str:
        return self.kind_id


@dataclass
class Force:
    """What a side brings: checked designs and where its machines start."""
    side: str
    specs: dict[str, Spec]
    machines: list[dict]         # {"id", "design", "x", "y", "heading"}
    rejections: list[dict]
    plan: str = ""
    raw: object = None
    squad_specs: dict[str, SquadSpec] = field(default_factory=dict)
    squads: list[dict] = field(default_factory=list)      # as ``machines``; the ids of both are one series
    plane_specs: dict[str, PlaneSpec] = field(default_factory=dict)
    planes: list[dict] = field(default_factory=list)      # as ``machines``, and of the same series
    tasks: list[dict] = field(default_factory=list)       # what an AI commander's companies begin with, in a larger battle (16.5)


@dataclass
class Machine:
    id: str
    side: str
    spec: str                    # key into World.specs: "<side>:<design name>"
    pos: list[float]
    rot: list[float]
    vel: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    spin: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])   # hull frame
    turret: float = 0.0
    gun: float = 0.0
    # controls, set by the crew and obeyed by the physics
    drive: float = 0.0
    steer: float = 0.0
    brake: float = 1.0
    want_turret: float = 0.0
    want_gun: float = 0.0
    # condition
    status: str = FIGHTING
    parts: dict[str, str] = field(default_factory=dict)       # name -> ok, damaged, out
    crew: dict[str, str] = field(default_factory=dict)        # seat -> ok, hurt, lost
    swap: dict = field(default_factory=dict)                  # {"seat", "from", "at"}: who moves, done at "at"
    fire: float = 0.0            # seconds it has burned; 0 is no fire
    tipped: float = 0.0          # seconds it has lain past 70 degrees
    turret_off: bool = False
    ammo: dict[str, int] = field(default_factory=dict)
    loaded: str | None = "ap"
    reload: float = 0.0          # seconds left
    aim: float = 0.0             # 0 just turned or moved, 1 fully settled
    fired_at: float = -1000.0
    hit_at: float = -1000.0      # last time something struck it
    hit_from: list[float] | None = None     # unit vector back along that shell's path
    hit_by: str | None = None    # whose shell it was, so a fire it started counts as theirs
    order: dict = field(default_factory=lambda: {"action": "hold", "fire": "free", "speed": "full"})
    mind: dict = field(default_factory=dict)   # the crew's own notes (route, target, range errors); JSON only


@dataclass
class Man:
    """One soldier. He stands on the ground: his height comes from the arena."""
    x: float
    y: float
    gun: str                     # "rifle" | "mg" | "rocket" | "at_rifle": his entry in the catalog's ``small_arms``
    vx: float = 0.0
    vy: float = 0.0
    pose: str = "stand"          # one of POSES
    state: str = "ok"            # ok, hurt, down
    mind: dict = field(default_factory=dict)              # his place in the squad, where he runs to; JSON only
    team: int = 0                # 1, 2...: he and the other man of that number work one heavy weapon; 0 none


POSES = ("stand", "run", "kneel", "lie", "down")          # a frame holds the index; "lie" while moving is a crawl


@dataclass
class Squad:
    """A squad decides and shoots as one, but every man has his own place, cover and
    wounds. Its men keep their order and are never taken out: man 3 of a5 is ``men[2]``."""
    id: str
    side: str
    spec: str                    # key into World.squad_specs: "<side>:<design name>"
    men: list[Man]
    status: str = FIGHTING       # or ABANDONED: it has given up the fight
    stress: float = 0.0          # what the fire around it has done to its nerves; falls with time
    pinned: bool = False
    fired_at: float = -1000.0
    hit_at: float = -1000.0      # last time a man was hit or a burst struck beside it
    hit_from: list[float] | None = None     # unit vector towards where that came from
    hit_by: str | None = None
    order: dict = field(default_factory=lambda: {"action": "hold", "fire": "free", "speed": "full"})
    mind: dict = field(default_factory=dict)              # its leader's notes; JSON only
    rockets: int = 0             # rounds left for its heavy weapons
    team: dict | None = None     # of a mortar or machine gun team (section 17): where its weapon is and how far it is put up

    def up(self) -> list[Man]:
        """The men who are not down, in order."""
        return [man for man in self.men if man.state != "down"]

    def at(self) -> tuple[float, float]:
        """The middle of the men who are up, or of all if none is."""
        men = self.up() or self.men
        x = y = 0.0
        for man in men:
            x, y = x + man.x, y + man.y
        return x / len(men), y / len(men)


@dataclass
class Plane:
    """A plane and its pilot (contracts section 14). It flies where its nose points: that is
    ``vel``, and ``bank`` how far it leans to the right."""
    id: str
    side: str
    spec: str                    # key into World.plane_specs: "<side>:<design name>"
    pos: list[float]
    vel: list[float]
    bank: float = 0.0
    status: str = FIGHTING       # or DESTROYED, from when nobody can save it
    on: bool = False             # over the field, or on its way there or home; else away
    back: float | None = 0.0     # when it comes in next; None: it stays at home
    parts: dict[str, str] = field(default_factory=dict)       # name -> ok, damaged, out
    stores: int = 0              # bombs or rockets left
    rounds: int = 0              # for its cannon
    fire: float = 0.0            # seconds it has burned
    # controls, set by the pilot
    aim: list[float] = field(default_factory=lambda: [1.0, 0.0, 0.0])      # the way he wants to fly
    push: float = 1.0
    order: dict = field(default_factory=dict)
    mind: dict = field(default_factory=dict)                  # the pilot's notes; JSON only
    hit_by: str | None = None
    fired_at: float = -1000.0


@dataclass
class Boat:
    """What a boat has besides being a machine (contracts section 15). Places are in its own frame."""
    id: str
    yaw: float
    water: float = 0.0           # tonnes in it
    side: float = 0.0            # where that lies: tonnes times metres to the left,
    trim: float = 0.0            # and ahead
    holes: list[list[float]] = field(default_factory=list)       # [x, y, z, size], the one being closed first
    closing: float = 0.0         # seconds the crew has worked on that one
    torpedoes: int = 0
    aft: Machine | None = None   # its second gun: a machine that is carried, turned to astern
    sunk: float | None = None    # seconds since it went under
    aground: bool = False
    cargo: Machine | Squad | None = None    # whom it has aboard (15.11): not in ``World.machines`` or ``squads`` until ashore
    ramp: float = 0.0            # 1 when it is down
    out: float = 0.0             # metres those aboard have gone towards the beach


@dataclass
class Shell:
    id: int
    by: str                      # machine or squad id
    ammo: str                    # "ap" | "he" | "rocket" | "at_rifle"
    gun: str                     # gun id in the catalog, or as ``ammo`` for a weapon of men; of a mortar's "he" its key in ``small_arms``
    pos: list[float]
    vel: list[float]
    muzzle: float                # speed relative to the gun when fired
    age: float = 0.0
    bounced: bool = False


def munition(catalog: dict, shell: Shell) -> dict:
    """The entry that says what a shell is: its gun's, or for what men fire the one in
    ``small_arms``, for what planes fire and drop the one in ``air.arms``. All have the same keys."""
    if shell.ammo not in ("ap", "he"):                      # men, and planes, have something called "rocket"
        return catalog["small_arms"][shell.gun]
    if "air" in catalog and shell.gun in catalog["air"]["arms"]:
        return catalog["air"]["arms"][shell.gun]
    return catalog["guns"][shell.gun] if shell.gun in catalog["guns"] else catalog["small_arms"][shell.gun]     # a mortar's bomb is HE


@dataclass
class Impact:
    """A shell met something this tick. For a machine, ``box`` is hull, turret,
    track_l, track_r or barrel, and ``face`` front, left, right, rear, top or bottom."""
    shell: Shell
    pos: list[float]
    vel: list[float]
    what: str                    # "machine" | "ground" | "house" | "work" | "plane" | "water" | "gone"
    unit: str | None = None      # of a work: its id, and in ``box`` the number of its part
    box: str | None = None
    face: str | None = None
    into: list | None = None     # [work, part] if it bursts inside a trench or a bunker (section 13)


@dataclass
class Bump:
    """Two machines, or a machine and a house (``b`` None), met at ``speed``."""
    a: str
    b: str | None
    pos: list[float]
    speed: float


@dataclass
class Arena:
    seed: int
    name: str
    size: float
    cell: float
    n: int
    heights: list[list[float]]
    woods: list[dict]
    trees: list[list[float]]
    houses: list[dict]
    hill: dict
    zones: dict[str, list[float]]
    places: list[dict]
    works: list[dict] = field(default_factory=list)       # field works (section 13): where each part lies
    sea: dict | None = None      # on a coast (section 15): {"level", "side"}; there is water where the ground is lower

    @cached_property
    def tops(self) -> list[list[float]]:
        """By row and column of the grid's cells a height that the ground there is below: just over the
        highest corner. For the lines that pass well above it."""
        return [[max(low[i], low[i + 1], high[i], high[i + 1]) + 1e-6 for i in range(self.n - 1)]
                for low, high in zip(self.heights, self.heights[1:])]

    def __getstate__(self) -> dict:
        """What a copy takes over: the fields, not ``tops``, which it finds out from its own heights."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def height(self, x: float, y: float) -> float:
        top = self.n - 1
        u, v = x / self.cell, y / self.cell
        u = 0.0 if u < 0 else (top if u > top else u)
        v = 0.0 if v < 0 else (top if v > top else v)
        i, j = min(int(u), top - 1), min(int(v), top - 1)
        u -= i
        v -= j
        low, high = self.heights[j], self.heights[j + 1]
        return ((low[i] * (1 - u) + low[i + 1] * u) * (1 - v)
                + (high[i] * (1 - u) + high[i + 1] * u) * v)

    def normal(self, x: float, y: float) -> list[float]:
        """The ground's upward normal, from heights one metre either side."""
        dx = (self.height(x + 1, y) - self.height(x - 1, y)) / 2
        dy = (self.height(x, y + 1) - self.height(x, y - 1)) / 2
        return unit([-dx, -dy, 1.0])

    def in_wood(self, x: float, y: float) -> bool:
        for wood in self.woods:
            dx, dy = x - wood["x"], y - wood["y"]
            if dx * dx + dy * dy < wood["r"] * wood["r"]:
                return True
        return False

    def place(self, name: object) -> dict | None:
        """The place with this id or name, ignoring case and outer spaces."""
        if not isinstance(name, str):
            return None
        wanted = name.strip().lower()
        for place in self.places + self.works:
            if wanted in (place["id"].lower(), place["name"].lower()):
                return place
        return None

    def to_dict(self) -> dict:
        out = {"format": "frontlines-battle-arena", "version": 1, **asdict(self)}
        for name in ("works", "sea"):                       # as before there were any
            if not out[name]:
                del out[name]
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Arena":
        return cls(**{f.name: data[f.name] for f in fields(cls) if f.name in data})


@dataclass
class World:
    seed: int
    catalog: dict
    arena: Arena
    specs: dict[str, Spec]
    machines: dict[str, Machine]             # in id order: a1, a2 ... b1, b2 ...
    tick: int = 0
    round: int = 0                           # rounds finished
    shells: list[Shell] = field(default_factory=list)
    next_shell: int = 1
    known: dict[str, dict] = field(default_factory=lambda: {"a": {}, "b": {}})
    # known[side][enemy id] = {"seen": bool, "t": last seen, "pos": [x, y, z], "vel": [x, y, z],
    #                          "status": str, "by": [ids that see it now]}; a squad's also has "men",
    #                          how many were up when it was last seen, and "weapon", its kind
    hill: dict = field(default_factory=lambda: {"side": None, "clock": 0.0})
    outcome: dict | None = None
    physics: dict = field(default_factory=dict, repr=False, compare=False)   # a cache; never saved
    squad_specs: dict[str, SquadSpec] = field(default_factory=dict)
    squads: dict[str, Squad] = field(default_factory=dict)      # by side and then number, as the machines
    stranded: float | None = None            # since when no machine can drive, in a battle with squads (12.7)
    works: dict[str, list[float]] = field(default_factory=dict)     # what is left of each part of a field work, 0 if gone
    plane_specs: dict[str, PlaneSpec] = field(default_factory=dict)
    planes: dict[str, Plane] = field(default_factory=dict)
    boats: dict[str, Boat] = field(default_factory=dict)        # by the id of its machine
    torpedoes: list[dict] = field(default_factory=list)         # {"id", "by", "pos", "way", "run"}
    sky: dict[str, dict] = field(default_factory=lambda: {"a": {}, "b": {}})      # what each side knows of the enemy's planes, as ``known``
    companies: dict[str, int] = field(default_factory=dict)     # by unit, in a larger battle (16); from the forces, never saved
    tasks: dict[str, list[dict]] = field(default_factory=dict)  # by side that an AI commander leads there: its companies' tasks (16.5)

    @property
    def t(self) -> float:
        return self.tick / TICKS_PER_S

    def spec(self, machine: Machine) -> Spec:
        return self.specs[machine.spec]

    def fighting(self, side: str) -> list[Machine]:
        return [m for m in self.machines.values() if m.side == side and m.status == FIGHTING]

    def squads_of(self, side: str) -> list[Squad]:
        """The squads of a side that still fight."""
        return [s for s in self.squads.values() if s.side == side and s.status == FIGHTING]

    def unit(self, uid: str) -> Machine | Squad | Plane:
        """A machine, a squad or a plane by its id."""
        if uid in self.planes:
            return self.planes[uid]
        return self.machines[uid] if uid in self.machines else self.squads[uid] if uid in self.squads else self.aboard[uid]

    @property
    def aboard(self) -> dict[str, Machine | Squad]:
        """Those who are carried by boats, by their ids."""
        return {boat.cargo.id: boat.cargo for boat in self.boats.values() if boat.cargo is not None}

    def flying(self, side: str | None = None) -> list[Plane]:
        """The planes over the field, of one side or both, that somebody still flies."""
        return [p for p in self.planes.values() if p.on and p.status == FIGHTING and side in (None, p.side)]

    def unit_spec(self, uid: str) -> Spec | SquadSpec | PlaneSpec:
        if uid in self.planes:
            return self.plane_specs[self.planes[uid].spec]
        unit = self.unit(uid)
        return self.squad_specs[unit.spec] if isinstance(unit, Squad) else self.specs[unit.spec]

    def to_dict(self) -> dict:
        """The changing state only: the seed, catalog, arena and specs are in the
        run's other files. ``squads`` is there only if there are any."""
        return {
            "tick": self.tick, "round": self.round, "next_shell": self.next_shell,
            "machines": [asdict(m) for m in self.machines.values()],
            "shells": [asdict(s) for s in self.shells],
            "known": {side: {uid: dict(entry) for uid, entry in self.known[side].items()}
                      for side in SIDES},
            "hill": dict(self.hill), "outcome": self.outcome,
            **({"squads": [_squad(asdict(s)) for s in self.squads.values()]} if self.squads else {}),
            **({"stranded": self.stranded} if self.stranded is not None else {}),
            **({"works": {wid: list(parts) for wid, parts in self.works.items()}} if self.works else {}),
            **({"planes": [asdict(p) for p in self.planes.values()],
                "sky": {side: {uid: dict(entry) for uid, entry in self.sky[side].items()} for side in SIDES}} if self.planes else {}),
            **({"boats": [self._boat(b) for b in self.boats.values()]} if self.boats else {}),
            **({"torpedoes": [dict(t) for t in self.torpedoes]} if self.torpedoes else {}),
            **({"tasks": {side: [dict(t) for t in tasks] for side, tasks in self.tasks.items()}} if self.tasks else {}),
        }

    def _boat(self, boat: Boat) -> dict:
        """As the files have it: who is aboard and the ramp only of one that carries."""
        out = asdict(boat)
        if out["cargo"] is not None and "men" in out["cargo"]:
            _squad(out["cargo"])
        if "hold" not in self.spec(self.machines[boat.id]).hull["boat"]:
            for name in ("cargo", "ramp", "out"):
                del out[name]
        return out

    def forget(self) -> None:
        """Empty the cache, but for the route finder's grids (names that begin with
        ``grid``): they follow from the arena and the catalog alone."""
        self.physics = {name: held for name, held in self.physics.items()
                        if isinstance(name, str) and name.startswith("grid")}

    def load_state(self, data: dict) -> None:
        """Take over a state written by ``to_dict``."""
        self.tick, self.round = data["tick"], data["round"]
        self.next_shell = data["next_shell"]
        self.machines = {m["id"]: Machine(**m) for m in data["machines"]}
        self.shells = [Shell(**s) for s in data["shells"]]
        self.squads = {s["id"]: Squad(**{**s, "men": [Man(**man) for man in s["men"]]})
                       for s in data.get("squads", [])}
        self.known = {side: {uid: dict(e) for uid, e in data["known"][side].items()}
                      for side in SIDES}
        self.hill, self.outcome = dict(data["hill"]), data["outcome"]
        self.stranded = data.get("stranded")
        self.works = {wid: list(parts) for wid, parts in data.get("works", {}).items()}
        self.planes = {p["id"]: Plane(**p) for p in data.get("planes", [])}
        self.boats = {b["id"]: Boat(**{**b, "aft": b["aft"] and Machine(**b["aft"]), "cargo": _cargo(b.get("cargo"))})
                      for b in data.get("boats", [])}
        self.torpedoes = [dict(t) for t in data.get("torpedoes", [])]
        self.tasks = {side: [dict(t) for t in tasks] for side, tasks in data.get("tasks", {}).items()}
        self.sky = {side: {uid: dict(e) for uid, e in data.get("sky", {}).get(side, {}).items()} for side in SIDES}


def _squad(out: dict) -> dict:
    """As the files have it: ``team`` only of a team."""
    if out["team"] is None:
        del out["team"]
    return out


def _cargo(data: dict | None) -> Machine | Squad | None:
    if data is None:
        return None
    return Squad(**{**data, "men": [Man(**man) for man in data["men"]]}) if "men" in data else Machine(**data)


@dataclass
class RoundResult:
    round: int
    frames: dict                 # contracts section 9
    events: list[dict]
    men: dict | None = None      # the frames of men (12.8), only if there is a squad
    planes: dict | None = None   # the frames of planes (14.2), only if there is one
    boats: dict | None = None    # what the frames leave out of boats (15.10), only if there is one


@dataclass
class View:
    """What a commander may know: its own machines whole, the enemy only as
    ``known``. A copy; changing it changes nothing."""
    side: str
    round: int
    t: float
    arena: Arena
    catalog: dict
    specs: dict[str, Spec]       # its own designs only
    machines: list[Machine]      # its own, wrecks included
    known: dict[str, dict]       # as World.known[side], plus "hull": the enemy's hull id
    hill: dict
    last: dict | None = None     # the round just played, as the side may know it: orders, rejections,
    #                              plan, missed, events
    squad_specs: dict[str, SquadSpec] = field(default_factory=dict)     # its own
    squads: list[Squad] = field(default_factory=list)                   # its own, whole
    plane_specs: dict[str, PlaneSpec] = field(default_factory=dict)     # its own
    planes: list[Plane] = field(default_factory=list)                   # its own, whole
    boats: list[Boat] = field(default_factory=list)                     # its own, as ``machines`` has them
    sky: dict[str, dict] = field(default_factory=dict)                  # the enemy's planes, as World.sky[side]
    works: dict[str, list[float | None]] = field(default_factory=dict)  # by field work that is damaged where the side sees
    #                              it now: what is left of each part, None for one that is whole or out of sight
    companies: dict[str, int] = field(default_factory=dict)             # its own units' companies, in a larger battle (16)
    tasks: list[dict] = field(default_factory=list)                     # and their tasks, if an AI commander leads them (16.5)
