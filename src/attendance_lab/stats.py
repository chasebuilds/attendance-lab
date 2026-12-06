"""Exact percentages and rounding on fractions."""

from __future__ import annotations

from fractions import Fraction


def pct(part: int | Fraction, whole: int | Fraction) -> Fraction:
    return Fraction(100) * part / whole if whole else Fraction(0)


def show(f: Fraction | int, places: int = 2) -> str:
    """Round half away from zero to places decimals, exactly, and drop trailing zeros."""
    f = Fraction(f)
    scale = 10 ** places
    n = abs(f) * scale
    q = int(n) + (1 if n - int(n) >= Fraction(1, 2) else 0)
    sign = "-" if f < 0 and q else ""
    whole, frac = divmod(q, scale)
    tail = f".{frac:0{places}d}".rstrip("0") if frac else ""
    return f"{sign}{whole}{tail}"
