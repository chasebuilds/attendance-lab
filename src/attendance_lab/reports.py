"""Text, JSON and CSV output, and the plain-language story lines shared with the HTML."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from attendance_lab import __version__
from attendance_lab.analysis import SUPPORTS, TIERS, Analysis
from attendance_lab.rules import RULES
from attendance_lab.stats import show

NOTE = ("All data is synthetic. Modeled on common chronic-absence definitions; not a "
        "state-reporting or compliance tool, and the numbers are not any state's official "
        "calculation.")
CAVEAT = ("Chronic absence is a reason to reach out and support, never a reason to punish. "
          "Absences come from illness, transportation, housing, caregiving and how safe and "
          "welcome school feels; the outreach list says who to check in with first and why, "
          "not what is wrong with anyone.")
FINDING_COLUMNS = ("rule", "scope", "student_id", "school", "ref", "date", "detail")
OUTREACH_COLUMNS = ("rank", "student_id", "school", "grade", "support", "tier", "absence_pct",
                    "absent_days", "enrolled_days", "trend", "conversation", "reasons")
GROUP_COLUMNS = ("dimension", "group", "students", "chronic", "chronic_pct", "status")


def _write(cols: tuple[str, ...], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    w.writerows(rows)
    return buf.getvalue()


def _s(n: int, word: str = "student") -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def story_lines(an: Analysis) -> list[str]:
    s, pol, out = an.story, an.policy, []
    thr = pol.threshold_pct
    d = s.get("district")
    if d:
        out.append(
            f"{d['chronic']} of {d['rated']} students enrolled at least "
            f"{pol.min_enrolled_days} days ({d['pct']}%) have missed {thr}% or more of the "
            f"days they were enrolled, over the first {d['days']} school days through "
            f"{d['as_of']}; {d['severe']} of them have missed {pol.severe_pct}% or more.")
    sc = s.get("schools")
    if sc:
        out.append(
            f"{sc['high']} ({sc['high_level']}) has the highest chronic absence rate, "
            f"{sc['high_pct']}%, and {sc['low']} ({sc['low_level']}) the lowest, "
            f"{sc['low_pct']}%. A school's rate counts students enrolled there at least "
            f"{pol.min_enrolled_days} days, on their days at that school only.")
    g = s.get("grades")
    if g:
        out.append(f"By grade, chronic absence runs from {g['low_pct']}% in grade {g['low']} "
                   f"to {g['high_pct']}% in grade {g['high']}.")
    w = s.get("weekday")
    if w:
        if w["top"]:
            out.append(f"Absence is highest on Mondays ({w['mon']}% of enrolled days) and "
                       f"Fridays ({w['fri']}%), against {w['mid']}% from Tuesday to Thursday.")
        else:
            out.append(f"Absence runs {w['mon']}% of enrolled days on Mondays and {w['fri']}% "
                       f"on Fridays, against {w['mid']}% from Tuesday to Thursday.")
    m = s.get("months")
    if m:
        out.append(f"{m['high']} has the highest absence rate of any month so far "
                   f"({m['high_pct']}%) and {m['low']} the lowest ({m['low_pct']}%).")
    e = s.get("early")
    if e:
        out.append(
            f"Early warning: {_s(e['crossing'])} below {thr}% today are on pace to cross it "
            f"by the last day of the calendar, and {_s(e['rising'])} missed {thr}% or more "
            f"of their last {pol.recent_days} school days, at least {pol.trend_points} points "
            f"above their rate before ({e['rising_new']} of them not chronic yet).")
    r = s.get("recovery")
    if r and r["students"]:
        out.append(
            f"{_s(r['students'])} who missed {thr}% or more of their first "
            f"{pol.early_days} school days {'has' if r['students'] == 1 else 'have'} been "
            f"below {thr}% over the last {pol.recent_days}: improvement worth noticing and "
            "keeping.")
    x = s.get("excused")
    if x:
        out.append(
            f"For chronically absent students, {x['pct']}% of days absent were excused and "
            f"{x['unexcused_pct']}% unexcused, so counting only unexcused absences would miss "
            "much of the problem.")
    sp = s.get("suspension")
    if sp and sp["students"]:
        out.append(
            f"For {_s(sp['students'])}, at least {pol.suspension_share_pct}% of days absent "
            f"were {'suspensions' if pol.iss_absent else 'out-of-school suspensions'}. That "
            "calls for a separate conversation about discipline practice, not attendance "
            "outreach alone.")
    li = s.get("income")
    if li:
        out.append(
            f"Students flagged low income are chronically absent at {li['yes']}%, against "
            f"{li['no']}% for other students. The flags are synthetic; in real data a gap "
            "like this points to barriers to remove (transportation, health care, housing), "
            "not to the students.")
    su = s.get("suppressed")
    if su and su["cells"]:
        out.append(
            f"{su['cells']} group cell{'s' if su['cells'] != 1 else ''} with fewer than "
            f"{su['min_cell']} students {'is' if su['cells'] == 1 else 'are'} suppressed for "
            "privacy, as public attendance reports do.")
    return out


def findings_csv(an: Analysis) -> str:
    return _write(FINDING_COLUMNS, [[f.rule, f.scope, f.student, f.school, f.ref, f.date,
                                     f.text] for f in an.findings])


def outreach_csv(an: Analysis) -> str:
    return _write(OUTREACH_COLUMNS, [[q["rank"], q["student"], q["school"], q["grade"],
                                      q["support"], q["tier"], show(q["rate"] * 100, 1),
                                      q["absent_days"], q["enrolled_days"], q["trend"],
                                      q["conversation"], "; ".join(q["reasons"])]
                                     for q in an.outreach])


def groups_csv(an: Analysis) -> str:
    rows = [["School", s.school, s.students, "" if s.suppressed else s.chronic,
             "" if s.rate is None else show(s.rate * 100, 1),
             "suppressed" if s.suppressed else "shown"] for s in an.schools]
    rows += [[g.dimension, g.label, g.students, "" if g.suppressed else g.chronic,
              "" if g.rate is None else show(g.rate * 100, 1),
              "suppressed" if g.suppressed else "shown"] for g in an.groups]
    return _write(GROUP_COLUMNS, rows)


def problems_csv(an_or_problems: Any) -> str:
    probs = getattr(getattr(an_or_problems, "ds", None), "problems", an_or_problems)
    return _write(("file", "line", "problem"), [[p.file, p.line, p.text] for p in probs])


def _rate(v: Any) -> str | None:
    return None if v is None else show(v * 100, 1)


def to_dict(an: Analysis) -> dict[str, Any]:
    return {
        "tool": "attendance-lab", "version": __version__, "note": NOTE, "caveat": CAVEAT,
        "policy": an.policy.name, "as_of": an.totals["as_of"], "totals": an.totals,
        "story": an.story, "story_lines": story_lines(an),
        "rules": {r.id: {"scope": r.scope, "title": r.title, "definition": r.definition,
                         "effect": r.effect, "count": an.totals["by_rule"][r.id]}
                  for r in RULES.values()},
        "schools": [{"school": s.school, "level": s.level, "students": s.students,
                     "chronic": None if s.suppressed else s.chronic,
                     "chronic_pct": _rate(s.rate), "suppressed": s.suppressed,
                     "tiers": None if s.suppressed else s.tiers} for s in an.schools],
        "groups": [{"dimension": g.dimension, "group": g.label, "students": g.students,
                    "chronic": None if g.suppressed else g.chronic,
                    "chronic_pct": _rate(g.rate), "suppressed": g.suppressed}
                   for g in an.groups],
        "weekdays": [{"day": d, "absence_pct": show(a * 100 / e, 1) if e else "0"}
                     for d, e, a in an.weekdays],
        "months": [{"month": m, "absence_pct": show(a * 100 / e, 1) if e else "0"}
                   for m, e, a in an.months],
        "outreach": [{**{k: v for k, v in q.items() if k != "rate"},
                      "absence_pct": show(q["rate"] * 100, 1)} for q in an.outreach],
        "findings": [{"rule": f.rule, "scope": f.scope, "student": f.student,
                      "school": f.school, "ref": f.ref, "date": f.date, "detail": f.text}
                     for f in an.findings],
        "problems": [{"file": p.file, "line": p.line, "problem": p.text}
                     for p in an.ds.problems],
    }


def _jsonable(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_jsonable(x) for x in v]
    if hasattr(v, "numerator") and not isinstance(v, int):
        return show(v)
    return v


def to_json(an: Analysis) -> str:
    return json.dumps(_jsonable(to_dict(an)), indent=1, sort_keys=False) + "\n"


def to_text(an: Analysis, top: int = 25) -> str:
    t, pol = an.totals, an.policy
    lines = [f"attendance-lab {__version__}: {pol.name}", NOTE, "",
             f"Data: {t['first_day']} to {t['as_of']} ({t['days_to_date']} of "
             f"{t['calendar_days']} calendar school days), {t['schools']} schools, "
             f"{t['students']} students ({t['rated']} rated, {t['not_rated']} with fewer than "
             f"{pol.min_enrolled_days} days), {t['transfers']} with more than one span.",
             f"Attendance rows: {t['marks']} ({t['marks_used']} counted); {t['problems']} "
             f"input problems; {t['findings']} data-quality findings.",
             f"Chronically absent ({pol.threshold_pct}% or more of days enrolled): "
             f"{t['chronic']} ({t['chronic_pct']}%). Tiers: "
             + ", ".join(f"{t['tiers'][k]} {k}" for k in TIERS) + ".",
             f"Absence rate: {t['absence_rate']}% of {t['enrolled_days']} enrolled student-days "
             f"(excused {t['kinds']['excused']}, unexcused {t['kinds']['unexcused']}, "
             f"suspension {t['kinds']['suspension']}, partial {t['kinds']['partial']} days).",
             f"Outreach list: {t['outreach']} students ("
             + ", ".join(f"{t['supports'][k]} {k}" for k in SUPPORTS) + ").",
             "", "What stands out:"]
    lines += [f"- {s}" for s in story_lines(an)]
    lines += ["", f"Caveat: {CAVEAT}", "", f"Outreach list, first {top}:"]
    for q in an.outreach[:top]:
        lines.append(f"{q['rank']:>4}. {q['student']} {q['school']} grade {q['grade']}: "
                     f"{q['support']}, {q['tier']}")
        lines += [f"        {r}" for r in q["reasons"]]
    lines += ["", "Schools (rated students, chronic, rate):"]
    for s in an.schools:
        if s.suppressed:
            lines.append(f"{s.school} {s.level}: {s.students}, suppressed (n < {pol.min_cell})")
        else:
            lines.append(f"{s.school} {s.level}: {s.students}, {s.chronic}, "
                         f"{show((s.rate or 0) * 100, 1)}%")
    lines += ["", "Groups (students, chronic rate):"]
    for g in an.groups:
        rate = f"suppressed (n < {pol.min_cell})" if g.rate is None else \
            f"{show(g.rate * 100, 1)}%"
        lines.append(f"{g.dimension} {g.label}: {g.students}, {rate}")
    lines += ["", "Data-quality rules:"]
    for r in RULES.values():
        lines.append(f"{r.id} {r.scope:<7} {t['by_rule'][r.id]:>3}  {r.title} ({r.effect})")
    return "\n".join(lines) + "\n"
