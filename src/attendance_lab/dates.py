"""Dates and grades: parse YYYY-MM-DD, name weekdays and months, read K to 12."""

from __future__ import annotations

import re
from datetime import date

_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class ParseError(ValueError):
    """A date or grade that cannot be read."""


def parse_date(text: str) -> date:
    m = _DATE.fullmatch(text.strip())
    if not m:
        raise ParseError(f"{text!r} is not YYYY-MM-DD")
    try:
        return date(*(int(g) for g in m.groups()))
    except ValueError as e:
        raise ParseError(f"{text!r} is not a real date: {e}") from e


def parse_grade(text: str) -> int:
    """'K' is 0, '1' to '12' are themselves."""
    t = text.strip().upper()
    if t == "K":
        return 0
    if t.isdigit() and 1 <= int(t) <= 12 and t == str(int(t)):
        return int(t)
    raise ParseError(f"{text!r} is not a grade K or 1 to 12")


def fmt_grade(grade: int) -> str:
    return "K" if grade == 0 else str(grade)


def grade_band(grade: int) -> str:
    return "K-5" if grade <= 5 else "6-8" if grade <= 8 else "9-12"


def month_key(day: date) -> str:
    """'2025-09' sorts in calendar order across a school year."""
    return f"{day.year}-{day.month:02d}"


def month_label(key: str) -> str:
    year, month = key.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"
