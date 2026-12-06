"""Read the four input CSVs and keep every row that can be read.

A file with missing columns stops the run. A row that cannot be read (a blank required field,
an unreadable date or grade, an unknown school, a duplicate calendar day) becomes a Problem
(file, line, text) and is left out; `validate` lists them. Rows that can be read but do not
make sense together (attendance on a holiday, overlapping spans) are not problems here: the
data-quality rules AT001 to AT012 find those.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

from attendance_lab.dates import ParseError, parse_date, parse_grade
from attendance_lab.model import (
    COLUMNS,
    DAY_TYPES,
    FILES,
    FLAGS,
    Dataset,
    Day,
    Mark,
    Problem,
    School,
    Span,
)


class InputError(ValueError):
    """An input file is missing, unreadable or lacks required columns."""


class _Bad(ValueError):
    pass


def _rows(name: str, text: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    have = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in COLUMNS[name] if c not in have]
    if missing:
        raise InputError(f"{FILES[name]} is missing column {missing[0]}")
    reader.fieldnames = have
    return [{k: (v or "").strip() for k, v in r.items() if k is not None} for r in reader]


def _need(r: dict[str, str], *keys: str) -> None:
    for k in keys:
        if not r.get(k):
            raise _Bad(f"{k} is blank")


def _date(r: dict[str, str], key: str) -> date:
    try:
        return parse_date(r[key])
    except ParseError as e:
        raise _Bad(f"{key}: {e}") from e


def _grade(r: dict[str, str], key: str) -> int:
    try:
        return parse_grade(r[key])
    except ParseError as e:
        raise _Bad(f"{key}: {e}") from e


def _whole(r: dict[str, str], key: str, lo: int, hi: int) -> int:
    v = r[key]
    if not v.isdigit() or not lo <= int(v) <= hi:
        raise _Bad(f"{key} {v!r} must be a whole number from {lo} to {hi}")
    return int(v)


def _flag(r: dict[str, str], key: str) -> bool:
    v = r[key].upper()
    if v not in ("Y", "N"):
        raise _Bad(f"{key} {r[key]!r} must be Y or N")
    return v == "Y"


def _known_school(ds: Dataset, school: str) -> None:
    if school not in ds.schools:
        raise _Bad(f"school {school} is not in schools.csv")


def _schools(rows: list[dict[str, str]], ds: Dataset) -> None:
    for n, r in enumerate(rows, start=2):
        try:
            _need(r, "school", "level", "low_grade", "high_grade")
            low, high = _grade(r, "low_grade"), _grade(r, "high_grade")
            if low > high:
                raise _Bad("low_grade is above high_grade")
            if r["school"] in ds.schools:
                raise _Bad(f"duplicate school {r['school']}")
        except _Bad as e:
            ds.problems.append(Problem(FILES["schools"], n, str(e)))
            continue
        ds.schools[r["school"]] = School(n, r["school"], r["level"], low, high)


def _calendar(rows: list[dict[str, str]], ds: Dataset) -> None:
    for n, r in enumerate(rows, start=2):
        try:
            _need(r, "school", "date", "day_type", "minutes")
            _known_school(ds, r["school"])
            day = _date(r, "date")
            if r["day_type"] not in DAY_TYPES:
                raise _Bad(f"day_type {r['day_type']!r} must be full or half")
            mins = _whole(r, "minutes", 1, 720)
            if day in ds.calendar.get(r["school"], {}):
                raise _Bad(f"duplicate calendar day {r['date']} for {r['school']}")
        except _Bad as e:
            ds.problems.append(Problem(FILES["calendar"], n, str(e)))
            continue
        ds.calendar.setdefault(r["school"], {})[day] = Day(r["school"], day,
                                                           r["day_type"] == "half", mins)


def _enrollment(rows: list[dict[str, str]], ds: Dataset) -> None:
    for n, r in enumerate(rows, start=2):
        try:
            _need(r, "student_id", "school", "grade", "entry_date")
            _known_school(ds, r["school"])
            grade = _grade(r, "grade")
            entry = _date(r, "entry_date")
            exit_ = _date(r, "exit_date") if r["exit_date"] else None
            flags = (_flag(r, FLAGS[0]), _flag(r, FLAGS[1]), _flag(r, FLAGS[2]))
        except _Bad as e:
            ds.problems.append(Problem(FILES["enrollment"], n, str(e)))
            continue
        ds.spans.append(Span(n, r["student_id"], r["school"], grade, entry, exit_, flags))


def _attendance(rows: list[dict[str, str]], ds: Dataset) -> None:
    for n, r in enumerate(rows, start=2):
        try:
            _need(r, "student_id", "school", "date", "code")
            _known_school(ds, r["school"])
            day = _date(r, "date")
            mins = _whole(r, "minutes_missed", 0, 1440) if r["minutes_missed"] else None
        except _Bad as e:
            ds.problems.append(Problem(FILES["attendance"], n, str(e)))
            continue
        ds.marks.append(Mark(n, r["student_id"], r["school"], day, r["code"].upper(), mins))


def load_text(texts: dict[str, str], as_of: date | None = None) -> Dataset:
    """Parse the four files given as text, keyed schools, calendar, enrollment, attendance."""
    rows = {k: _rows(k, texts[k]) for k in FILES}
    ds = Dataset(rows={k: len(v) for k, v in rows.items()})
    _schools(rows["schools"], ds)
    _calendar(rows["calendar"], ds)
    _enrollment(rows["enrollment"], ds)
    _attendance(rows["attendance"], ds)
    ds.as_of = as_of or (max(m.date for m in ds.marks) if ds.marks else None)
    order = list(FILES.values())
    ds.problems.sort(key=lambda p: (order.index(p.file), p.line))
    return ds


def read_folder(folder: str | Path) -> dict[str, str]:
    out = {}
    for k, name in FILES.items():
        p = Path(folder) / name
        try:
            out[k] = p.read_text(encoding="utf-8")
        except OSError as e:
            raise InputError(f"cannot read {p.name} in {Path(folder).name}: "
                             f"{e.strerror or e}") from e
    return out


def load(folder: str | Path, as_of: date | None = None) -> Dataset:
    return load_text(read_folder(folder), as_of)
