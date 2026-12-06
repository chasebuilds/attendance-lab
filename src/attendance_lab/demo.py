"""Seeded generator for the synthetic demo: one made-up district, six schools, one school year
of daily attendance up to a mid-year as-of date.

Every school, student and date pattern is invented. Schools are ids only (ES-A, MS-A and so
on), students are S plus six digits, and the group flags (multilingual learner, IEP, low
income) are random synthetic attributes, not drawn from any real population. Attendance is
recorded by exception, as many student information systems do: a school day with no row is
a day present.

The baseline is ordinary attendance with realistic spread: a long-tailed absence propensity
per student, higher in kindergarten and the upper high school grades, higher on Mondays and
Fridays and in winter, with some students whose absences rise late in the term, some who were
often absent early and recovered, some with a Monday and Friday pattern, illness streaks and a
few with suspensions. Mid-year entries, exits and transfers between schools are part of it.
On top of that the generator plants an exact number of data-quality problems for each rule
AT001 to AT012 (PLANTED); the tests check that each rule fires exactly that often and nothing
else fires.
"""

from __future__ import annotations

import csv
import io
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from attendance_lab.dates import fmt_grade
from attendance_lab.model import (
    ATTEND_COLUMNS,
    CALENDAR_COLUMNS,
    ENROLL_COLUMNS,
    FILES,
    SCHOOL_COLUMNS,
)
from attendance_lab.policy import POLICY_TOML

SEED = 20260227
FIRST = date(2025, 8, 18)
LAST = date(2026, 5, 29)
AS_OF = date(2026, 2, 27)
# Weekdays with no school, by break.
BREAKS = ((date(2025, 9, 1), date(2025, 9, 1)), (date(2025, 10, 13), date(2025, 10, 14)),
          (date(2025, 11, 26), date(2025, 11, 28)), (date(2025, 12, 22), date(2026, 1, 2)),
          (date(2026, 1, 19), date(2026, 1, 19)), (date(2026, 2, 16), date(2026, 2, 16)),
          (date(2026, 3, 23), date(2026, 3, 27)), (date(2026, 5, 25), date(2026, 5, 25)))
HALF_ALL = (date(2025, 11, 25), date(2025, 12, 19), date(2026, 5, 29))
HALF_ELEMENTARY = (date(2025, 10, 1), date(2026, 2, 4))
# id, level, lowest grade, highest grade, students, absence factor, low income share
SCHOOLS = (("ES-A", "elementary", 0, 5, 430, 80, 25), ("ES-B", "elementary", 0, 5, 360, 100, 45),
           ("ES-C", "elementary", 0, 5, 300, 135, 72), ("MS-A", "middle", 6, 8, 560, 105, 48),
           ("HS-A", "high", 9, 12, 780, 120, 42), ("AP-A", "alternative", 9, 12, 32, 175, 75))
MINUTES = {"elementary": (390, 210), "middle": (400, 220), "high": (405, 225),
           "alternative": (360, 200)}
GRADE_FACTOR = (125, 100, 95, 90, 90, 95, 100, 105, 110, 115, 120, 130, 145)
WEEKDAY_FACTOR = (120, 90, 85, 90, 125)
MONTH_FACTOR = {8: 75, 9: 88, 10: 92, 11: 100, 12: 115, 1: 110, 2: 118}
EXCUSED_SHARE = {"elementary": 62, "middle": 52, "high": 42, "alternative": 32}
PLANTED = {"AT001": 6, "AT002": 5, "AT003": 4, "AT004": 3, "AT005": 4, "AT006": 3,
           "AT007": 3, "AT008": 5, "AT009": 2, "AT010": 2, "AT011": 6, "AT012": 3}
UNKNOWN_CODES = ("X", "ABS", "U", "EX")
# Twenty quantiles of a lognormal with sigma 0.75, written out so the generator uses only
# exact float arithmetic and gives the same bytes on every platform.
SPREAD = (0.23, 0.34, 0.42, 0.5, 0.57, 0.64, 0.71, 0.79, 0.87, 0.96, 1.05, 1.15, 1.27, 1.4,
          1.57, 1.77, 2.01, 2.37, 2.94, 4.35)


@dataclass
class Kid:
    id: str
    school: str
    grade: int
    flags: tuple[bool, bool, bool]
    p: float
    kind: str = "steady"
    traits: set[str] = field(default_factory=set)
    spans: list[list[Any]] = field(default_factory=list)  # [school, entry, exit]


def school_days() -> dict[str, list[tuple[date, bool, int]]]:
    """Instructional days per school for the whole year: (date, half day, minutes)."""
    off = {a + timedelta(n) for a, b in BREAKS for n in range((b - a).days + 1)}
    out: dict[str, list[tuple[date, bool, int]]] = {}
    for sid, level, *_ in SCHOOLS:
        full, half = MINUTES[level]
        halves = set(HALF_ALL) | (set(HALF_ELEMENTARY) if level == "elementary" else set())
        days = []
        d = FIRST
        while d <= LAST:
            if d.weekday() < 5 and d not in off:
                days.append((d, d in halves, half if d in halves else full))
            d += timedelta(1)
        out[sid] = days
    return out


def _kids(rng: random.Random) -> list[Kid]:
    total = sum(s[4] for s in SCHOOLS) + 40
    ids = iter(f"S{n:06d}" for n in rng.sample(range(1, 1000000), total))
    out = []
    for sid, level, low, high, size, factor, li in SCHOOLS:
        for _ in range(size):
            grade = rng.randint(low, high)
            if level == "high" and grade == 12 and rng.random() < 0.15:
                grade = 11
            flags = (rng.random() < (0.16 if level == "elementary" else 0.09),
                     rng.random() < 0.14, rng.random() * 100 < li)
            mult = factor / 100 * GRADE_FACTOR[grade] / 100
            mult *= (1.35 if flags[2] else 1.0) * (1.2 if flags[1] else 1.0)
            p = min(0.55, 0.027 * mult * rng.choice(SPREAD) * (0.85 + 0.3 * rng.random()))
            out.append(Kid(next(ids), sid, grade, flags, p))
    return out


def _plan(rng: random.Random, kids: list[Kid], days: dict[str, list[tuple[date, bool, int]]],
          upto: int) -> None:
    """Assign entries, exits, transfers and traits."""
    by_level: dict[str, list[str]] = {}
    for sid, level, *_ in SCHOOLS:
        by_level.setdefault(level, []).append(sid)
    for k in kids:
        sd = [d for d, _, _ in days[k.school]]
        r = rng.random()
        if r < 0.06:
            k.kind = "late"
            k.spans = [[k.school, sd[rng.randint(3, upto - 3)], None]]
        elif r < 0.10:
            k.kind = "leaver"
            k.spans = [[k.school, FIRST, sd[rng.randint(12, upto - 8)]]]
        elif r < 0.15 and k.school in ("ES-A", "ES-B", "ES-C", "HS-A"):
            k.kind = "transfer"
            t = rng.randint(15, upto - 20)
            other = rng.choice(sorted(s for s in by_level["elementary"] if s != k.school)) \
                if k.school.startswith("ES") else "AP-A"
            od = [d for d, _, _ in days[other]]
            after = next(i for i, d in enumerate(od) if d > sd[t])
            k.spans = [[k.school, FIRST, sd[t]], [other, od[after + rng.randint(0, 2)], None]]
            k.p = min(0.55, k.p * 1.2)
        else:
            k.spans = [[k.school, FIRST, None]]
        r = rng.random()
        if r < 0.05:
            k.traits.add("rising")
        elif r < 0.09:
            k.traits.add("recovering")
        elif r < 0.15:
            k.traits.add("monfri")
        if rng.random() < 0.06:
            k.traits.add("streak")
        if k.grade >= 6 and rng.random() < 0.035:
            k.traits.add("suspension")


def _simulate(rng: random.Random, kids: list[Kid],
              days: dict[str, list[tuple[date, bool, int]]],
              master: list[date]) -> list[list[Any]]:
    index = {d: i for i, d in enumerate(master)}
    rise_at = next(i for i, d in enumerate(master) if d >= date(2026, 1, 20))
    rows: list[list[Any]] = []
    level = {s[0]: s[1] for s in SCHOOLS}
    for k in kids:
        mine = [(sch, d, half, mins) for sch, entry, exit_ in k.spans
                for d, half, mins in days[str(sch)]
                if entry <= d <= (exit_ or LAST) and d <= AS_OF]
        if not mine:
            continue
        forced: dict[int, str] = {}
        if "streak" in k.traits and len(mine) > 12:
            start = rng.randrange(len(mine) - 10)
            for i in range(start, start + rng.randint(3, 8)):
                forced[i] = "AE"
        if "suspension" in k.traits and len(mine) > 12:
            for _ in range(rng.randint(2, 4)):
                start = rng.randrange(len(mine) - 4)
                code = "OSS" if rng.random() < 0.75 else "ISS"
                for i in range(start, start + rng.randint(1, 3)):
                    forced.setdefault(i, code)
        tardy = 0.02 + 0.25 * k.p
        for i, (sch, d, _half, mins) in enumerate(mine):
            g = index[d]
            p = k.p * WEEKDAY_FACTOR[d.weekday()] / 100 * MONTH_FACTOR[d.month] / 100
            if "rising" in k.traits and g >= rise_at:
                p = p * 2.5 + 0.05
            if "recovering" in k.traits:
                p = p * 3 + 0.1 if i < 35 else p * 0.3
            if "monfri" in k.traits and d.weekday() in (0, 4):
                p += 0.22
            code, minutes = "", ""
            if i in forced:
                code = forced[i]
            elif rng.random() < min(p, 0.9):
                code = "AE" if rng.random() * 100 < EXCUSED_SHARE[level[str(sch)]] else "AU"
            elif rng.random() < tardy:
                code = "T"
                m = rng.randint(5, 45) if rng.random() < 0.88 else rng.randint(120, 260)
                minutes = str(min(m, mins - 5))
            elif rng.random() < 0.006:
                code = "ED"
                minutes = str(min(rng.randint(30, 240), mins - 5))
            if code:
                rows.append([d, k.id, sch, code, minutes])
    return rows


def _csv(cols: tuple[str, ...], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    w.writerows(rows)
    return buf.getvalue()


def _yn(v: bool) -> str:
    return "Y" if v else "N"


def _plant(rng: random.Random, kids: list[Kid], rows: list[list[Any]],
           days: dict[str, list[tuple[date, bool, int]]], fresh: list[str]
           ) -> list[list[Any]]:
    """Plant PLANTED problems on distinct steady students. Returns extra enrollment spans."""
    steady = [k for k in kids if k.kind == "steady" and not k.traits]
    rng.shuffle(steady)
    pool = iter(steady)
    by_kid: dict[str, list[list[Any]]] = {}
    for r in rows:
        by_kid.setdefault(str(r[1]), []).append(r)

    def kid_with(test: Any = None) -> Kid:
        while True:
            k = next(pool)
            if test is None or test(k):
                return k

    to_date = {s: [d for d, _, _ in v if d <= AS_OF] for s, v in days.items()}
    holidays = [FIRST + timedelta(n) for n in range((AS_OF - FIRST).days)
                if (FIRST + timedelta(n)).weekday() < 5
                and FIRST + timedelta(n) not in set(to_date["ES-A"])
                and FIRST + timedelta(n) not in set(to_date["HS-A"])]
    for _ in range(PLANTED["AT001"]):
        k = kid_with()
        rows.append([rng.choice(holidays), k.id, k.school, "AU", ""])
    for _ in range(PLANTED["AT002"]):
        k = kid_with()
        other = rng.choice(sorted(s[0] for s in SCHOOLS if s[0] != k.school))
        rows.append([rng.choice(to_date[other][5:]), k.id, other, "AE", ""])

    def absences(k: Kid) -> list[list[Any]]:
        return [r for r in by_kid.get(k.id, []) if r[3] in ("AE", "AU")]

    for _ in range(PLANTED["AT003"]):
        k = kid_with(lambda k: len(absences(k)) >= 2)
        r = rng.choice(absences(k))
        rows.append([r[0], r[1], r[2], "AU" if r[3] == "AE" else "AE", ""])
    for _ in range(PLANTED["AT004"]):
        k = kid_with(lambda k: k.school.startswith("ES"))
        other = rng.choice(sorted(s[0] for s in SCHOOLS if s[0].startswith("ES")
                                  and s[0] != k.school))
        k.spans.append([other, rng.choice(to_date[other][20:-10]), None])
    for code in UNKNOWN_CODES[:PLANTED["AT005"]]:
        k = kid_with(lambda k: len(absences(k)) >= 1)
        rng.choice(absences(k))[3] = code

    def tardies(k: Kid) -> list[list[Any]]:
        return [r for r in by_kid.get(k.id, []) if r[3] == "T"]

    for _ in range(PLANTED["AT006"]):
        k = kid_with(lambda k: len(tardies(k)) >= 1)
        rng.choice(tardies(k))[4] = str(rng.randint(480, 600))
    for _ in range(PLANTED["AT007"]):
        sch = rng.choice(SCHOOLS)
        k = Kid(fresh.pop(), sch[0], rng.randint(sch[2], sch[3]), (False, False, True), 0)
        k.spans = [[sch[0], date(2025, 12, 22), date(2026, 1, 1)]]
        kids.append(k)
    for _ in range(PLANTED["AT008"]):
        k = kid_with()
        later = [d for d, _, _ in days[k.school] if AS_OF < d <= date(2026, 3, 20)]
        rows.append([rng.choice(later), k.id, k.school, "AE", ""])
    for _ in range(PLANTED["AT009"]):
        k = kid_with(lambda k: k.school.startswith("ES") and k.grade == 5)
        k.grade = 6
    for _ in range(PLANTED["AT010"]):
        sch = rng.choice(SCHOOLS[:3])
        k = Kid(fresh.pop(), sch[0], rng.randint(sch[2], sch[3]), (False, False, False), 0)
        k.spans = [[sch[0], date(2025, 10, 6), date(2025, 10, 3)]]
        kids.append(k)
    half = PLANTED["AT011"] // 2
    for _ in range(half):
        k = kid_with(lambda k: len(tardies(k)) >= 1)
        rng.choice(tardies(k))[4] = ""
    for _ in range(PLANTED["AT011"] - half):
        k = kid_with(lambda k: len(absences(k)) >= 1)
        rng.choice(absences(k))[4] = str(rng.randint(30, 90))
    movers = sorted((k for k in kids if k.kind == "transfer"), key=lambda k: k.id)
    for k in rng.sample(movers, PLANTED["AT012"]):
        k.spans[1].append((k.flags[0], not k.flags[1], k.flags[2]))
    return rows


def demo_inputs(seed: int = SEED) -> dict[str, str]:
    """The four input files as text, keyed like model.FILES."""
    rng = random.Random(seed)
    days = school_days()
    master = sorted({d for v in days.values() for d, _, _ in v if d <= AS_OF})
    upto = sum(1 for d, _, _ in days["ES-A"] if d <= AS_OF)
    kids = _kids(rng)
    fresh = [f"S{n:06d}" for n in rng.sample(range(1, 1000000), 40)]
    used = {k.id for k in kids}
    fresh = [f for f in fresh if f not in used]
    _plan(rng, kids, days, upto)
    rows = _simulate(rng, kids, days, master)
    rows = _plant(rng, kids, rows, days, fresh)
    seq = {id(r): n for n, r in enumerate(rows)}
    rows.sort(key=lambda r: (r[0], r[1], seq[id(r)]))
    att = [[str(s), str(sch), str(d), str(c), str(m)] for d, s, sch, c, m in rows]
    enr = []
    for k in kids:
        for span in k.spans:
            sch, entry, exit_ = span[0], span[1], span[2]
            flags = span[3] if len(span) > 3 else k.flags
            enr.append([k.id, str(sch), fmt_grade(k.grade), str(entry),
                        "" if exit_ is None else str(exit_),
                        *(_yn(f) for f in flags)])
    enr.sort(key=lambda r: (r[0], r[3], r[1]))
    cal = [[sid, str(d), "half" if half else "full", str(mins)]
           for sid, v in sorted(days.items()) for d, half, mins in v]
    sch_rows = [[s[0], s[1], fmt_grade(s[2]), fmt_grade(s[3])] for s in SCHOOLS]
    return {"schools": _csv(SCHOOL_COLUMNS, sch_rows), "calendar": _csv(CALENDAR_COLUMNS, cal),
            "enrollment": _csv(ENROLL_COLUMNS, enr), "attendance": _csv(ATTEND_COLUMNS, att)}


def write_demo(folder: str | Path, inputs_only: bool = False) -> list[Path]:
    """Write the inputs, policy.toml and (unless inputs_only) every output under out/."""
    from attendance_lab.analysis import analyze
    from attendance_lab.html_report import to_html
    from attendance_lab.loader import load_text
    from attendance_lab.policy import default_policy
    from attendance_lab.reports import findings_csv, groups_csv, outreach_csv, to_json, to_text

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    texts = demo_inputs()
    out: dict[Path, str] = {root / FILES[k]: v for k, v in texts.items()}
    out[root / "policy.toml"] = POLICY_TOML
    if not inputs_only:
        pol = default_policy()
        an = analyze(load_text(texts, pol.as_of), pol)
        o = root / "out"
        o.mkdir(exist_ok=True)
        out.update({o / "findings.csv": findings_csv(an), o / "outreach.csv": outreach_csv(an),
                    o / "groups.csv": groups_csv(an), o / "report.txt": to_text(an),
                    o / "report.json": to_json(an), o / "report.html": to_html(an)})
    for p, text in out.items():
        p.write_text(text, encoding="utf-8", newline="\n")
    return sorted(out)
