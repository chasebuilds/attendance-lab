"""Small builders shared by the tests: rows as dicts, turned into CSV text and analyzed.

The default district has two elementary schools, S1 and S2, each with 40 instructional
weekdays from Monday 2025-09-01 (DAYS), and an as-of date after the last of them.
"""

import csv
import io
from dataclasses import replace
from datetime import date, timedelta

from attendance_lab.analysis import analyze
from attendance_lab.loader import load_text
from attendance_lab.model import (
    ATTEND_COLUMNS,
    CALENDAR_COLUMNS,
    ENROLL_COLUMNS,
    SCHOOL_COLUMNS,
)
from attendance_lab.policy import default_policy

POLICY = replace(default_policy(), as_of=date(2025, 10, 31))


def weekdays(start="2025-09-01", n=40):
    d = date.fromisoformat(start)
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(1)
    return out


DAYS = weekdays()


def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
    return buf.getvalue()


def school(sid="S1", level="elementary", low="K", high="5"):
    return {"school": sid, "level": level, "low_grade": low, "high_grade": high}


SCHOOLS = [school("S1"), school("S2"), school("H1", "high", "9", "12")]


def calendar(sid="S1", days=None, half=(), minutes=400):
    return [{"school": sid, "date": d, "day_type": "half" if d in half else "full",
             "minutes": str(minutes // 2 if d in half else minutes)} for d in (days or DAYS)]


CAL = calendar("S1") + calendar("S2") + calendar("H1")


def span(student="S000001", sch="S1", grade="3", entry="2025-09-01", exit_="", ml="N",
         iep="N", li="N"):
    return {"student_id": student, "school": sch, "grade": grade, "entry_date": entry,
            "exit_date": exit_, "multilingual_learner": ml, "iep": iep, "low_income": li}


def mark(day=None, code="AE", student="S000001", sch="S1", minutes=""):
    return {"student_id": student, "school": sch, "date": day or DAYS[1], "code": code,
            "minutes_missed": minutes}


def absent(indexes, code="AE", student="S000001", sch="S1"):
    return [mark(DAYS[i], code, student, sch) for i in indexes]


def texts(spans=None, marks=(), cal=None, schools=None):
    return {"schools": csv_text(SCHOOL_COLUMNS, SCHOOLS if schools is None else schools),
            "calendar": csv_text(CALENDAR_COLUMNS, CAL if cal is None else cal),
            "enrollment": csv_text(ENROLL_COLUMNS, [span()] if spans is None else spans),
            "attendance": csv_text(ATTEND_COLUMNS, marks)}


def ds(spans=None, marks=(), cal=None, schools=None, policy=POLICY):
    return load_text(texts(spans, marks, cal, schools), policy.as_of)


def run(spans=None, marks=(), cal=None, schools=None, policy=POLICY):
    return analyze(ds(spans, marks, cal, schools, policy), policy)


def rules_of(*a, **kw):
    return [f.rule for f in run(*a, **kw).findings]


def student(an, sid="S000001"):
    return next(s for s in an.students if s.id == sid)


def with_policy(**kw):
    return replace(POLICY, **kw)


def problems(*a, **kw):
    return [p.text for p in ds(*a, **kw).problems]
