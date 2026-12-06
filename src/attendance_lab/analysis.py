"""Apply AT001 to AT012, count days enrolled and absent, rate students, schools and groups,
compute early-warning signals and build the outreach list.

Attendance is counted in units of 1/200 of a day (model.UNITS_PER_DAY), so a half day and a
half-day partial absence stay whole numbers and every rate is an exact fraction.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Any

from attendance_lab.dates import WEEKDAYS, fmt_grade, grade_band, month_key, month_label
from attendance_lab.model import (
    CODES,
    FILES,
    FLAG_NAMES,
    FLAGS,
    PARTIAL,
    UNITS_PER_DAY,
    Dataset,
    Finding,
    Mark,
    Span,
)
from attendance_lab.policy import Policy
from attendance_lab.rules import RULES
from attendance_lab.stats import pct, show

# Commonly used tiers, most severe first.
TIERS = ("severe chronic", "moderate chronic", "at risk", "satisfactory")
SUPPORTS = ("intensive", "early outreach", "universal")
KINDS = ("excused", "unexcused", "suspension", "partial")
SIGNALS = ("rising", "crossing", "recovering", "monfri", "streak", "suspension")
SIGNAL_NAMES = {"rising": "Rising recent absence", "crossing": "Projected to cross 10%",
                "recovering": "Recovering", "monfri": "Monday and Friday pattern",
                "streak": "Absence streak", "suspension": "Mostly suspensions"}


@dataclass
class Student:
    id: str
    school: str
    grade: int
    flags: tuple[bool, bool, bool]
    spans: int
    days: int = 0
    enrolled: int = 0
    absent: int = 0
    kinds: Counter[str] = field(default_factory=Counter)
    absences: int = 0
    monfri: int = 0
    streak: int = 0
    recent: tuple[int, int] = (0, 0)
    earlier: tuple[int, int] = (0, 0)
    early: tuple[int, int] = (0, 0)
    earlier_days: int = 0
    remaining: int | None = None
    rated: bool = False
    rate: Fraction = Fraction(0)
    tier: str = "satisfactory"
    projected: Fraction | None = None
    signals: dict[str, bool] = field(default_factory=dict)

    @property
    def recent_rate(self) -> Fraction:
        return Fraction(self.recent[1], self.recent[0]) if self.recent[0] else Fraction(0)

    @property
    def earlier_rate(self) -> Fraction:
        return Fraction(self.earlier[1], self.earlier[0]) if self.earlier[0] else Fraction(0)

    @property
    def early_rate(self) -> Fraction:
        return Fraction(self.early[1], self.early[0]) if self.early[0] else Fraction(0)


@dataclass
class SchoolRow:
    school: str
    level: str
    students: int
    chronic: int
    rate: Fraction | None
    suppressed: bool
    tiers: dict[str, int]
    enrolled: int
    absent: int


@dataclass
class GroupRow:
    dimension: str
    label: str
    students: int
    chronic: int
    rate: Fraction | None
    suppressed: bool


@dataclass
class Analysis:
    ds: Dataset
    policy: Policy
    as_of: date | None
    findings: list[Finding]
    students: list[Student]
    schools: list[SchoolRow]
    groups: list[GroupRow]
    weekdays: list[tuple[str, int, int]]
    months: list[tuple[str, int, int]]
    outreach: list[dict[str, Any]]
    totals: dict[str, Any] = field(default_factory=dict)
    story: dict[str, Any] = field(default_factory=dict)


def tier_of(rate: Fraction, pol: Policy) -> str:
    p = rate * 100
    return ("severe chronic" if p >= pol.severe_pct else
            "moderate chronic" if p >= pol.threshold_pct else
            "at risk" if p >= pol.at_risk_pct else "satisfactory")


def days(units: int) -> str:
    return show(Fraction(units, UNITS_PER_DAY), 1)


def _ref(file: str, line: int) -> str:
    return f"{FILES[file]}:{line}"


def check(ds: Dataset, pol: Policy) -> tuple[list[Finding], dict[tuple[str, str, date], Mark],
                                             list[Span]]:
    """Run the data-quality rules. Returns the findings, the attendance rows to count (keyed
    student, school, date) and the enrollment spans to count."""
    keyed: list[tuple[tuple[Any, ...], Finding]] = []

    def add(rule: str, student: str, school: str, file: str, line: int, day: str,
            text: str) -> None:
        f = Finding(rule, student, school, _ref(file, line) if file else student, day, text)
        keyed.append(((rule, student, day, file, line), f))

    by_student: dict[str, list[Span]] = defaultdict(list)
    for s in sorted(ds.spans, key=lambda s: s.line):
        iso = s.entry.isoformat()
        if s.exit is not None and s.exit < s.entry:
            add("AT010", s.student, s.school, "enrollment", s.line, iso,
                f"exit {s.exit.isoformat()} is before entry {iso}")
            continue
        if not any(s.covers(d) for d in ds.calendar.get(s.school, {})):
            add("AT007", s.student, s.school, "enrollment", s.line, iso,
                f"{iso} to {s.exit.isoformat() if s.exit else 'open'} has no instructional "
                f"day at {s.school}")
            continue
        by_student[s.student].append(s)
    kept: list[Span] = []
    for student in sorted(by_student):
        prev: Span | None = None
        mine: list[Span] = []
        for s in sorted(by_student[student], key=lambda s: (s.entry, s.line)):
            iso = s.entry.isoformat()
            if prev is not None and (prev.exit is None or s.entry <= prev.exit):
                add("AT004", s.student, s.school, "enrollment", s.line, iso,
                    f"{s.school} from {iso} overlaps {prev.school} from "
                    f"{prev.entry.isoformat()} to "
                    f"{prev.exit.isoformat() if prev.exit else 'open'}")
                continue
            sch = ds.schools[s.school]
            if not sch.low <= s.grade <= sch.high:
                add("AT009", s.student, s.school, "enrollment", s.line, iso,
                    f"grade {fmt_grade(s.grade)} at {s.school}, which serves "
                    f"{fmt_grade(sch.low)} to {fmt_grade(sch.high)}")
            mine.append(s)
            prev = s
        if len({s.flags for s in mine}) > 1:
            changed = [FLAG_NAMES[f] for i, f in enumerate(FLAGS)
                       if len({s.flags[i] for s in mine}) > 1]
            add("AT012", student, mine[-1].school, "", 0, "",
                f"{', '.join(changed)} differs across {len(mine)} spans; latest used")
        kept += mine
    # Enrollment first: a row is inside enrollment only under a span that is kept, so a row
    # under a span left out by AT004, AT007 or AT010 is AT002 instead of silently uncounted.
    cover: dict[tuple[str, str], list[Span]] = defaultdict(list)
    for s in kept:
        cover[(s.student, s.school)].append(s)
    seen: set[tuple[str, date]] = set()
    used: dict[tuple[str, str, date], Mark] = {}
    for m in sorted(ds.marks, key=lambda m: m.line):
        day = ds.calendar.get(m.school, {}).get(m.date)
        iso = m.date.isoformat()

        def hit(rule: str, text: str, m: Mark = m, iso: str = iso) -> None:
            add(rule, m.student, m.school, "attendance", m.line, iso, text)

        if ds.as_of is not None and m.date > ds.as_of:
            hit("AT008", f"{m.code} on {iso}, after the as-of date {ds.as_of.isoformat()}")
        elif day is None:
            hit("AT001", f"{m.code} on {iso} ({WEEKDAYS[m.date.weekday()]}), not an "
                         f"instructional day at {m.school}")
        elif not any(s.covers(m.date) for s in cover[(m.student, m.school)]):
            hit("AT002", f"{m.code} on {iso}, but {m.student} is not enrolled at {m.school} "
                         "that day")
        elif m.code not in CODES:
            hit("AT005", f"code {m.code!r} on {iso} is not one of {', '.join(CODES)}")
        elif (m.student, m.date) in seen:
            hit("AT003", f"second row for {m.student} on {iso} ({m.code})")
        else:
            seen.add((m.student, m.date))
            if m.code in PARTIAL and m.minutes and m.minutes > day.minutes:
                hit("AT006", f"{m.code} with {m.minutes} minutes missed on a {day.minutes}-"
                             "minute day")
                continue
            if m.code in PARTIAL and not m.minutes:
                hit("AT011", f"{m.code} on {iso} with no minutes_missed; counted present")
            elif m.code not in PARTIAL and m.minutes:
                hit("AT011", f"{m.code} on {iso} with {m.minutes} minutes_missed; minutes "
                             "ignored")
            used[(m.student, m.school, m.date)] = m
    keyed.sort(key=lambda kf: kf[0])
    return [f for _, f in keyed], used, kept


def _absent_units(m: Mark | None, w: int, minutes: int, pol: Policy) -> tuple[int, str]:
    if m is None or m.code == "P":
        return 0, ""
    if m.code == "AE":
        return w, "excused"
    if m.code == "AU":
        return w, "unexcused"
    if m.code == "OSS" or (m.code == "ISS" and pol.iss_absent):
        return w, "suspension"
    if m.code in PARTIAL and m.minutes and m.minutes * 100 >= pol.partial_absent_pct * minutes:
        return w // 2, "partial"
    return 0, ""


def _students(ds: Dataset, pol: Policy, used: dict[tuple[str, str, date], Mark],
              spans: list[Span], cutoff: date | None
              ) -> tuple[list[Student], dict[tuple[str, str], list[int]],
                         dict[tuple[str, str], int], Counter[str], Counter[str],
                         Counter[str], Counter[str]]:
    half = 2 * pol.half_day_weight_pct
    by_student: dict[str, list[Span]] = defaultdict(list)
    for s in spans:
        by_student[s.student].append(s)
    out = []
    at_school: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    school_grade: dict[tuple[str, str], int] = {}
    wd_en: Counter[str] = Counter()
    wd_ab: Counter[str] = Counter()
    mo_en: Counter[str] = Counter()
    mo_ab: Counter[str] = Counter()
    sorted_cal = {k: sorted(v.values(), key=lambda d: d.date) for k, v in ds.calendar.items()}
    for sid in sorted(by_student):
        mine = sorted(by_student[sid], key=lambda s: (s.entry, s.line))
        last = mine[-1]
        st = Student(sid, last.school, last.grade, last.flags, len(mine))
        entries: list[tuple[date, int, int]] = []
        for s in mine:
            school_grade[(s.school, sid)] = s.grade
            cell = at_school[(s.school, sid)]
            for d in sorted_cal.get(s.school, []):
                if not s.covers(d.date) or (cutoff is not None and d.date > cutoff):
                    continue
                w = half if d.half else UNITS_PER_DAY
                a, kind = _absent_units(used.get((sid, s.school, d.date)), w, d.minutes, pol)
                entries.append((d.date, w, a))
                cell[0] += 1
                cell[1] += w
                cell[2] += a
                if kind:
                    st.kinds[kind] += a
        entries.sort()
        st.days = len(entries)
        st.enrolled = sum(w for _, w, _ in entries)
        st.absent = sum(a for _, _, a in entries)
        run = 0
        for d, w, a in entries:
            if a:
                st.absences += 1
                st.monfri += d.weekday() in (0, 4)
            run = run + 1 if a == w else 0
            st.streak = max(st.streak, run)
        rec = entries[-pol.recent_days:]
        before = entries[:-pol.recent_days] if len(entries) > pol.recent_days else []
        st.recent = (sum(w for _, w, _ in rec), sum(a for _, _, a in rec))
        st.earlier = (sum(w for _, w, _ in before), sum(a for _, _, a in before))
        st.earlier_days = len(before)
        first = entries[:pol.early_days]
        st.early = (sum(w for _, w, _ in first), sum(a for _, _, a in first))
        if cutoff is not None and (last.exit is None or last.exit > cutoff):
            st.remaining = sum(half if d.half else UNITS_PER_DAY
                               for d in sorted_cal.get(last.school, [])
                               if d.date > cutoff and last.covers(d.date))
        st.rated = st.days >= pol.min_enrolled_days
        if st.rated:
            st.rate = Fraction(st.absent, st.enrolled)
            st.tier = tier_of(st.rate, pol)
            for d, w, a in entries:
                wd_en[WEEKDAYS[d.weekday()]] += w
                wd_ab[WEEKDAYS[d.weekday()]] += a
                mo_en[month_key(d)] += w
                mo_ab[month_key(d)] += a
            _signals(st, pol)
        out.append(st)
    return out, dict(at_school), school_grade, wd_en, wd_ab, mo_en, mo_ab


def _signals(st: Student, pol: Policy) -> None:
    thr = Fraction(pol.threshold_pct, 100)
    pts = Fraction(pol.trend_points, 100)
    recent, earlier, early = st.recent_rate, st.earlier_rate, st.early_rate
    if st.remaining is not None:
        st.projected = Fraction(st.absent * st.recent[0] + st.recent[1] * st.remaining,
                                (st.enrolled + st.remaining) * st.recent[0]) \
            if st.recent[0] else st.rate
    susp = st.kinds["suspension"]
    st.signals = {
        "rising": (st.earlier_days >= pol.recent_days and recent >= thr
                   and recent - earlier >= pts),
        "crossing": st.rate < thr and st.projected is not None and st.projected >= thr,
        "recovering": (st.days >= pol.early_days + pol.recent_days and early >= thr
                       and recent < thr and early - recent >= pts),
        "monfri": (st.absences >= pol.monfri_min_absences
                   and st.monfri * 100 >= pol.monfri_share_pct * st.absences),
        "streak": st.streak >= pol.streak_days,
        "suspension": (susp >= pol.suspension_min_days * UNITS_PER_DAY
                       and susp * 100 >= pol.suspension_share_pct * st.absent),
    }


def _group(dimension: str, label: str, members: list[Student], pol: Policy) -> GroupRow:
    n = len(members)
    chronic = sum(1 for s in members if s.rate * 100 >= pol.threshold_pct)
    sup = n < pol.min_cell
    return GroupRow(dimension, label, n, chronic, None if sup else Fraction(chronic, n), sup)


def _schools(ds: Dataset, pol: Policy, at_school: dict[tuple[str, str], list[int]]
             ) -> tuple[list[SchoolRow], dict[str, dict[str, Fraction]]]:
    rows = []
    rates: dict[str, dict[str, Fraction]] = defaultdict(dict)
    for (school, sid), (n, en, ab) in at_school.items():
        if n >= pol.min_enrolled_days:
            rates[school][sid] = Fraction(ab, en)
    for sid in sorted(ds.schools):
        mine = rates.get(sid, {})
        tiers = Counter(tier_of(r, pol) for r in mine.values())
        chronic = tiers["severe chronic"] + tiers["moderate chronic"]
        n = len(mine)
        sup = n < pol.min_cell
        en = sum(v[1] for k, v in at_school.items() if k[0] == sid)
        ab = sum(v[2] for k, v in at_school.items() if k[0] == sid)
        rows.append(SchoolRow(sid, ds.schools[sid].level, n, chronic,
                              None if sup or not n else Fraction(chronic, n), sup or not n,
                              {t: tiers[t] for t in TIERS}, en, ab))
    return rows, rates


def _groups(ds: Dataset, pol: Policy, rated: list[Student],
            rates: dict[str, dict[str, Fraction]], school_grade: dict[tuple[str, str], int]
            ) -> list[GroupRow]:
    thr = Fraction(pol.threshold_pct, 100)
    out = [_group("District", "All students", rated, pol)]
    for band in ("K-5", "6-8", "9-12"):
        out.append(_group("Grade band", band, [s for s in rated if grade_band(s.grade) == band],
                          pol))
    for g in sorted({s.grade for s in rated}):
        out.append(_group("Grade", fmt_grade(g), [s for s in rated if s.grade == g], pol))
    for i, f in enumerate(FLAGS):
        for val, word in ((True, "yes"), (False, "no")):
            out.append(_group(FLAG_NAMES[f], word, [s for s in rated if s.flags[i] == val],
                              pol))
    for school in sorted(rates):
        cells: dict[int, list[Fraction]] = defaultdict(list)
        for sid, r in rates[school].items():
            cells[school_grade[(school, sid)]].append(r)
        for g in sorted(cells):
            rs = cells[g]
            n, chronic = len(rs), sum(1 for r in rs if r >= thr)
            sup = n < pol.min_cell
            out.append(GroupRow("School x grade", f"{school} grade {fmt_grade(g)}", n, chronic,
                                None if sup else Fraction(chronic, n), sup))
    return out


def reasons(st: Student, pol: Policy) -> list[str]:
    out = [f"absent {days(st.absent)} of {days(st.enrolled)} days enrolled "
           f"({show(st.rate * 100, 1)}%): {st.tier}"]
    sg = st.signals
    if sg.get("rising"):
        out.append(f"rising: {show(st.recent_rate * 100, 1)}% in the last {pol.recent_days} "
                   f"school days vs {show(st.earlier_rate * 100, 1)}% before")
    if sg.get("crossing") and st.projected is not None:
        out.append(f"projected {show(st.projected * 100, 1)}% by the last day of the calendar "
                   "at the recent pace")
    if sg.get("recovering"):
        out.append(f"improving: {show(st.early_rate * 100, 1)}% in the first "
                   f"{pol.early_days} school days, {show(st.recent_rate * 100, 1)}% in the "
                   f"last {pol.recent_days}")
    if sg.get("monfri"):
        out.append(f"{st.monfri} of {st.absences} absences on a Monday or Friday")
    if sg.get("streak"):
        out.append(f"{st.streak} school days absent in a row")
    if sg.get("suspension"):
        out.append(f"{days(st.kinds['suspension'])} of {days(st.absent)} days absent were "
                   "suspensions: a separate conversation about discipline practice, not "
                   "attendance outreach alone")
    return out


def support_of(st: Student) -> str:
    sg = st.signals
    if st.tier == "severe chronic":
        return "intensive"
    if st.tier == "moderate chronic" or (st.tier == "at risk" and
                                         (sg.get("rising") or sg.get("crossing"))):
        return "early outreach"
    return "universal"


def _outreach(students: list[Student], pol: Policy) -> list[dict[str, Any]]:
    out = []
    for st in students:
        if not st.rated or (st.tier == "satisfactory" and not (st.signals["rising"]
                                                              or st.signals["crossing"])):
            continue
        trend = ("rising" if st.signals["rising"] else "projected to cross"
                 if st.signals["crossing"] else "recovering" if st.signals["recovering"]
                 else "")
        out.append({"student": st.id, "school": st.school, "grade": fmt_grade(st.grade),
                    "support": support_of(st), "tier": st.tier, "rate": st.rate,
                    "absent_days": days(st.absent), "enrolled_days": days(st.enrolled),
                    "trend": trend, "signals": [k for k in SIGNALS if st.signals[k]],
                    "conversation": "suspension review" if st.signals["suspension"] else "",
                    "reasons": reasons(st, pol)})
    out.sort(key=lambda q: (SUPPORTS.index(q["support"]), TIERS.index(q["tier"]),
                            q["trend"] not in ("rising", "projected to cross"), -q["rate"],
                            q["student"]))
    for n, q in enumerate(out, start=1):
        q["rank"] = n
    return out


def analyze(ds: Dataset, policy: Policy) -> Analysis:
    findings, used, spans = check(ds, policy)
    cal_days = sorted({d for v in ds.calendar.values() for d in v})
    cutoff = ds.as_of or (cal_days[-1] if cal_days else None)
    students, at_school, school_grade, wd_en, wd_ab, mo_en, mo_ab = _students(
        ds, policy, used, spans, cutoff)
    rated = [s for s in students if s.rated]
    schools, rates = _schools(ds, policy, at_school)
    groups = _groups(ds, policy, rated, rates, school_grade)
    weekdays = [(d, wd_en[d], wd_ab[d]) for d in WEEKDAYS if wd_en[d]]
    months = [(month_label(k), mo_en[k], mo_ab[k]) for k in sorted(mo_en)]
    an = Analysis(ds, policy, ds.as_of, findings, students, schools, groups, weekdays, months,
                  _outreach(students, policy))
    an.totals = _totals(an, used, cal_days, cutoff)
    an.story = _story(an)
    return an


def _totals(an: Analysis, used: dict[tuple[str, str, date], Mark], cal_days: list[date],
            cutoff: date | None) -> dict[str, Any]:
    ds, pol = an.ds, an.policy
    rated = [s for s in an.students if s.rated]
    tiers = Counter(s.tier for s in rated)
    chronic = tiers["severe chronic"] + tiers["moderate chronic"]
    kinds: Counter[str] = Counter()
    for s in rated:
        kinds.update(s.kinds)
    rules = Counter(f.rule for f in an.findings)
    supports = Counter(q["support"] for q in an.outreach)
    to_date = [d for d in cal_days if cutoff is None or d <= cutoff]
    absent = sum(s.absent for s in rated)
    enrolled = sum(s.enrolled for s in rated)
    return {
        "as_of": an.as_of.isoformat() if an.as_of else "",
        "first_day": cal_days[0].isoformat() if cal_days else "",
        "last_day": cal_days[-1].isoformat() if cal_days else "",
        "calendar_days": len(cal_days), "days_to_date": len(to_date),
        "rows": dict(ds.rows), "problems": len(ds.problems),
        "schools": len(ds.schools), "spans": len(ds.spans),
        "students": len(an.students), "rated": len(rated),
        "not_rated": len(an.students) - len(rated),
        "transfers": sum(1 for s in an.students if s.spans > 1),
        "marks": len(ds.marks), "marks_used": len(used),
        "chronic": chronic, "chronic_pct": show(pct(chronic, len(rated)), 1),
        "tiers": {t: tiers[t] for t in TIERS},
        "absent_days": days(absent), "enrolled_days": days(enrolled),
        "absence_rate": show(pct(absent, enrolled), 1),
        "kinds": {k: days(kinds[k]) for k in KINDS},
        "findings": len(an.findings),
        "by_rule": {r: rules[r] for r in RULES},
        "outreach": len(an.outreach), "supports": {s: supports[s] for s in SUPPORTS},
        "signals": {k: sum(1 for s in rated if s.signals.get(k)) for k in SIGNALS},
        "groups": len(an.groups),
        "groups_suppressed": sum(1 for g in an.groups if g.suppressed),
        "threshold_pct": pol.threshold_pct,
    }


def _story(an: Analysis) -> dict[str, Any]:
    t, pol = an.totals, an.policy
    story: dict[str, Any] = {}
    rated = [s for s in an.students if s.rated]
    if not rated:
        return story
    story["district"] = {"chronic": t["chronic"], "rated": t["rated"], "pct": t["chronic_pct"],
                         "severe": t["tiers"]["severe chronic"], "as_of": t["as_of"],
                         "days": t["days_to_date"]}
    shown = [s for s in an.schools if s.rate is not None]
    if len(shown) >= 2:
        hi = max(shown, key=lambda s: (s.rate, s.school))
        lo = min(shown, key=lambda s: (s.rate, s.school))
        story["schools"] = {"high": hi.school, "high_level": hi.level,
                            "high_pct": show((hi.rate or 0) * 100, 1), "low": lo.school,
                            "low_level": lo.level, "low_pct": show((lo.rate or 0) * 100, 1)}
    grades = [g for g in an.groups if g.dimension == "Grade" and g.rate is not None]
    if len(grades) >= 2:
        hi_g = max(grades, key=lambda g: (g.rate, g.label))
        lo_g = min(grades, key=lambda g: (g.rate, g.label))
        story["grades"] = {"high": hi_g.label, "high_pct": show((hi_g.rate or 0) * 100, 1),
                           "low": lo_g.label, "low_pct": show((lo_g.rate or 0) * 100, 1)}
    wd = {d: Fraction(a, e) for d, e, a in an.weekdays}
    if all(d in wd for d in WEEKDAYS[:5]):
        mid = Fraction(sum(a for d, _, a in an.weekdays if d in WEEKDAYS[1:4]),
                       sum(e for d, e, _ in an.weekdays if d in WEEKDAYS[1:4]))
        story["weekday"] = {"mon": show(wd["Mon"] * 100, 1), "fri": show(wd["Fri"] * 100, 1),
                            "mid": show(mid * 100, 1),
                            "top": min(wd["Mon"], wd["Fri"]) > max(wd[d] for d in WEEKDAYS[1:4])}
    if an.months:
        top = max(an.months, key=lambda m: (Fraction(m[2], m[1]), m[0]))
        low = min(an.months, key=lambda m: (Fraction(m[2], m[1]), m[0]))
        story["months"] = {"high": top[0], "high_pct": show(pct(top[2], top[1]), 1),
                           "low": low[0], "low_pct": show(pct(low[2], low[1]), 1)}
    sig = t["signals"]
    story["early"] = {"crossing": sig["crossing"], "rising": sig["rising"],
                      "rising_new": sum(1 for s in rated if s.signals.get("rising")
                                        and s.rate * 100 < pol.threshold_pct)}
    story["recovery"] = {"students": sig["recovering"]}
    chronic = [s for s in rated if s.rate * 100 >= pol.threshold_pct]
    ab = sum(s.absent for s in chronic)
    if ab:
        story["excused"] = {"pct": show(pct(sum(s.kinds["excused"] for s in chronic), ab), 0),
                            "unexcused_pct": show(pct(sum(s.kinds["unexcused"]
                                                          for s in chronic), ab), 0)}
    story["suspension"] = {"students": sig["suspension"]}
    li = {g.label: g for g in an.groups if g.dimension == "Low income"}
    if all(k in li and li[k].rate is not None for k in ("yes", "no")):
        story["income"] = {"yes": show((li["yes"].rate or 0) * 100, 1),
                           "no": show((li["no"].rate or 0) * 100, 1)}
    story["suppressed"] = {"cells": t["groups_suppressed"], "min_cell": pol.min_cell}
    return story
