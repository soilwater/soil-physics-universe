"""Small unit system: parse unit strings, convert values, and expose dimensions.

Units are written as in the literature, with exponents after the symbol:
``"m s-1"``, ``"J kg-1 K-1"``, ``"cm3 cm-3"``. A slash is also accepted: ``"cm/d"``.
Everything inside the universe is in SI; conversion happens at the edges.
"""
from __future__ import annotations

import re
from fractions import Fraction
from functools import lru_cache
from typing import NamedTuple

BASE = ("kg", "m", "s", "K", "mol", "A")


class UnitError(ValueError):
    """Unknown unit, or units with incompatible dimensions."""


class Unit(NamedTuple):
    """SI value = factor * value + offset; dims are exponents of BASE."""
    factor: float
    offset: float
    dims: tuple


def _dims(**powers):
    return tuple(Fraction(powers.get(b, 0)) for b in BASE)


ONE = _dims()
_PA = _dims(kg=1, m=-1, s=-2)
_J = _dims(kg=1, m=2, s=-2)

# symbol: (factor to SI, dimensions)
_UNITS = {
    "1": (1.0, ONE), "%": (0.01, ONE), "ppm": (1e-6, ONE), "ppb": (1e-9, ONE), "rad": (1.0, ONE), "deg": (0.017453292519943295, ONE),
    "kg": (1.0, _dims(kg=1)), "g": (1e-3, _dims(kg=1)), "mg": (1e-6, _dims(kg=1)),
    "Mg": (1e3, _dims(kg=1)), "t": (1e3, _dims(kg=1)),
    "m": (1.0, _dims(m=1)), "cm": (1e-2, _dims(m=1)), "mm": (1e-3, _dims(m=1)),
    "um": (1e-6, _dims(m=1)), "nm": (1e-9, _dims(m=1)), "km": (1e3, _dims(m=1)),
    "inch": (0.0254, _dims(m=1)), "ha": (1e4, _dims(m=2)), "L": (1e-3, _dims(m=3)),
    "mL": (1e-6, _dims(m=3)),
    "s": (1.0, _dims(s=1)), "ns": (1e-9, _dims(s=1)), "Hz": (1.0, _dims(s=-1)), "MHz": (1e6, _dims(s=-1)), "GHz": (1e9, _dims(s=-1)), "min": (60.0, _dims(s=1)),
    "h": (3600.0, _dims(s=1)), "d": (86400.0, _dims(s=1)), "yr": (31557600.0, _dims(s=1)),
    "K": (1.0, _dims(K=1)), "mol": (1.0, _dims(mol=1)), "mmol": (1e-3, _dims(mol=1)),
    "A": (1.0, _dims(A=1)),
    "N": (1.0, _dims(kg=1, m=1, s=-2)), "mN": (1e-3, _dims(kg=1, m=1, s=-2)), "kN": (1e3, _dims(kg=1, m=1, s=-2)),
    "Pa": (1.0, _PA), "hPa": (1e2, _PA), "kPa": (1e3, _PA), "MPa": (1e6, _PA),
    "mbar": (1e2, _PA), "bar": (1e5, _PA), "atm": (101325.0, _PA),
    "J": (1.0, _J), "kJ": (1e3, _J), "MJ": (1e6, _J),
    "W": (1.0, _dims(kg=1, m=2, s=-3)),
    "V": (1.0, _dims(kg=1, m=2, s=-3, A=-1)), "mV": (1e-3, _dims(kg=1, m=2, s=-3, A=-1)),
    "ohm": (1.0, _dims(kg=1, m=2, s=-3, A=-2)), "kohm": (1e3, _dims(kg=1, m=2, s=-3, A=-2)), "mA": (1e-3, _dims(A=1)), "uA": (1e-6, _dims(A=1)), "mW": (1e-3, _dims(kg=1, m=2, s=-3)),
    "S": (1.0, _dims(kg=-1, m=-2, s=3, A=2)), "dS": (0.1, _dims(kg=-1, m=-2, s=3, A=2)),
}
_TOKEN = re.compile(r"^([A-Za-z%]+|1)(?:\^?(-?\d+(?:\.\d+)?))?$")


@lru_cache(maxsize=None)
def parse(text: str) -> Unit:
    """Parse a unit string into a Unit."""
    text = str(text).strip()
    if text in ("degC", "C", "°C"):
        return Unit(1.0, 273.15, _dims(K=1))
    if not text:
        raise UnitError("Empty unit. Use '1' for dimensionless quantities.")
    factor, dims = 1.0, list(ONE)
    for i, part in enumerate(text.replace("µ", "u").replace("°", "deg").split("/")):
        for token in re.split(r"[\s*·]+", part.strip()):
            match = _TOKEN.match(token)
            if not match or match.group(1) not in _UNITS:
                raise UnitError(f"Unknown unit '{token}' in '{text}'. Known units: "
                                + " ".join(sorted(_UNITS)) + " degC")
            power = Fraction(match.group(2) or 1) * (-1 if i else 1)
            f, d = _UNITS[match.group(1)]
            factor *= f ** float(power)
            dims = [a + b * power for a, b in zip(dims, d)]
    return Unit(factor, 0.0, tuple(dims))


def same_dimension(a: str, b: str) -> bool:
    return parse(a).dims == parse(b).dims


def to_si(value, unit: str, expected: str | None = None):
    """Convert a value from `unit` to SI; `expected` guards the dimension."""
    u = parse(unit)
    if expected is not None and u.dims != parse(expected).dims:
        raise UnitError(f"'{unit}' is not compatible with '{expected}'.")
    return value * u.factor + u.offset


def from_si(value, unit: str, expected: str | None = None):
    """Convert an SI value to `unit`."""
    u = parse(unit)
    if expected is not None and u.dims != parse(expected).dims:
        raise UnitError(f"'{unit}' is not compatible with '{expected}'.")
    return (value - u.offset) / u.factor


def convert(value, unit_from: str, unit_to: str):
    """Convert between two compatible units."""
    return from_si(to_si(value, unit_from, unit_to), unit_to)


def describe(dims) -> str:
    """Dimensions as text, for error messages."""
    text = " ".join(f"{b}{'' if p == 1 else p}" for b, p in zip(BASE, dims) if p != 0)
    return text or "1"
