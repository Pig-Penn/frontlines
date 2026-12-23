"""Arithmetic that gives the same bits on every machine (battle contracts 1.2).

``math.sin`` and friends come from the system's C library and may differ in
the last digit between platforms, which a physics simulation magnifies. These
use only + - * / and ``sqrt``, which IEEE 754 defines exactly. They are good to
about 1e-12, far finer than the simulation needs.

Vectors are lists or tuples of three floats, quaternions ``[w, x, y, z]``.
"""

from __future__ import annotations

from math import floor, sqrt

PI = 3.141592653589793
TAU = 6.283185307179586
HALF_PI = 1.5707963267948966


def wrap(angle: float) -> float:
    """The same angle within -pi to pi."""
    return angle - TAU * floor((angle + PI) / TAU)


def _sin_small(x: float) -> float:
    """Taylor series, for -pi/4 <= x <= pi/4."""
    q = x * x
    return x * (1 - q / 6 * (1 - q / 20 * (1 - q / 42 * (1 - q / 72 * (
        1 - q / 110 * (1 - q / 156 * (1 - q / 210)))))))


def _cos_small(x: float) -> float:
    q = x * x
    return 1 - q / 2 * (1 - q / 12 * (1 - q / 30 * (1 - q / 56 * (
        1 - q / 90 * (1 - q / 132 * (1 - q / 182 * (1 - q / 240)))))))


def sin_cos(angle: float) -> tuple[float, float]:
    turns = floor(angle / HALF_PI + 0.5)
    x = angle - turns * HALF_PI
    s, c = _sin_small(x), _cos_small(x)
    quarter = int(turns) % 4
    if quarter == 0:
        return s, c
    if quarter == 1:
        return c, -s
    if quarter == 2:
        return -s, -c
    return -c, s


def sin(angle: float) -> float:
    return sin_cos(angle)[0]


def cos(angle: float) -> float:
    return sin_cos(angle)[1]


ATAN_SERIES = tuple(1 / n for n in (19, 17, 15, 13, 11, 9, 7, 5, 3))


def _atan_unit(x: float) -> float:
    """atan for 0 <= x <= 1: the argument is halved three times, then a series."""
    scale = 1.0
    for _ in range(3):
        x = x / (1 + sqrt(1 + x * x))
        scale *= 2
    q = x * x
    total = 0.0
    for part in ATAN_SERIES:
        total = q * (part - total)
    return scale * x * (1 - total)


def atan2(y: float, x: float) -> float:
    """The angle of (x, y) from the x axis; 0 for (0, 0)."""
    ax, ay = abs(x), abs(y)
    if ax == 0 and ay == 0:
        return 0.0
    angle = _atan_unit(ay / ax) if ay <= ax else HALF_PI - _atan_unit(ax / ay)
    if x < 0:
        angle = PI - angle
    return -angle if y < 0 else angle


def acos(x: float) -> float:
    x = max(-1.0, min(1.0, x))
    return atan2(sqrt(1 - x * x), x)


def asin(x: float) -> float:
    x = max(-1.0, min(1.0, x))
    return atan2(x, sqrt(1 - x * x))


# -- vectors -----------------------------------------------------------------

def dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def add(a, b) -> list[float]:
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def sub(a, b) -> list[float]:
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def scale(a, k: float) -> list[float]:
    return [a[0] * k, a[1] * k, a[2] * k]


def norm(a) -> float:
    return sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def unit(a) -> list[float]:
    """``a`` at length 1; straight up for a zero vector."""
    length = norm(a)
    if length == 0:
        return [0.0, 0.0, 1.0]
    return [a[0] / length, a[1] / length, a[2] / length]


def length2(x: float, y: float) -> float:
    """The length of a flat vector (instead of ``math.hypot``)."""
    return sqrt(x * x + y * y)


# -- rotations ---------------------------------------------------------------

def quat_axis(axis, angle: float) -> list[float]:
    s, c = sin_cos(angle / 2)
    return [c, axis[0] * s, axis[1] * s, axis[2] * s]


def quat_mul(a, b) -> list[float]:
    """The rotation ``b`` followed by ``a``."""
    return [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
            a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
            a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
            a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]]


def quat_unit(q) -> list[float]:
    length = sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    if length == 0:
        return [1.0, 0.0, 0.0, 0.0]
    return [q[0] / length, q[1] / length, q[2] / length, q[3] / length]


def axes(q) -> tuple[list[float], list[float], list[float]]:
    """The body's forward, left and up directions in the world."""
    w, x, y, z = q
    return ([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)],
            [2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)],
            [2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])


def to_world(frame, v) -> list[float]:
    """A body-frame vector in the world; ``frame`` is what ``axes`` returns."""
    f, l, u = frame
    return [f[0] * v[0] + l[0] * v[1] + u[0] * v[2],
            f[1] * v[0] + l[1] * v[1] + u[1] * v[2],
            f[2] * v[0] + l[2] * v[1] + u[2] * v[2]]


def to_body(frame, v) -> list[float]:
    return [dot(frame[0], v), dot(frame[1], v), dot(frame[2], v)]
