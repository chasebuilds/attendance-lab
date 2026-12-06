"""Data-quality rules AT001 to AT012: rows and spans to fix before the rates can be trusted.

Row rules attach to one attendance row, span rules to one enrollment row, and the student rule
to one student. None of them says anything about a student's attendance; they say the record
needs a look.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    scope: str
    title: str
    definition: str
    effect: str


_ALL = (
    Rule("AT001", "row", "Attendance on a non-instructional day",
         "An attendance row on a date that is not in the school's calendar (a weekend, "
         "holiday or break).", "row left out"),
    Rule("AT002", "row", "Attendance outside enrollment",
         "An attendance row for a student who has no kept enrollment span at that school "
         "covering that date (a span left out by AT004, AT007 or AT010 does not count).",
         "row left out"),
    Rule("AT003", "row", "Duplicate student-day",
         "A second attendance row for the same student and date (the first row by line "
         "number is kept).", "row left out"),
    Rule("AT004", "span", "Overlapping enrollment spans",
         "An enrollment span that starts on or before the exit date of the same student's "
         "earlier span.", "later span left out"),
    Rule("AT005", "row", "Unknown attendance code",
         "A code that is not one of P, AE, AU, T, ED, ISS, OSS.", "row left out"),
    Rule("AT006", "row", "Partial-day minutes longer than the day",
         "A tardy or early dismissal whose minutes_missed is more than the school day's "
         "instructional minutes.", "row left out"),
    Rule("AT007", "span", "Enrollment with zero instructional days",
         "An enrollment span with no instructional day of its school between entry and exit "
         "(for example, enrolled and withdrawn over a break).", "span left out"),
    Rule("AT008", "row", "Attendance dated after the as-of date",
         "An attendance row later than the as-of date of the run.", "row left out"),
    Rule("AT009", "span", "Grade outside the school's grades",
         "An enrollment grade the school does not serve, per schools.csv.",
         "kept, check the grade"),
    Rule("AT010", "span", "Exit before entry",
         "An enrollment span whose exit_date is earlier than its entry_date.",
         "span left out"),
    Rule("AT011", "row", "Minutes do not fit the code",
         "A tardy or early dismissal with no minutes_missed, or minutes_missed on a "
         "full-day or present code.",
         "kept, minutes ignored (a partial day with none counts as present)"),
    Rule("AT012", "student", "Group flags change between spans",
         "A student whose multilingual learner, IEP or low income flag differs between "
         "enrollment spans.", "kept, latest span's flags used"),
)
RULES: dict[str, Rule] = {r.id: r for r in _ALL}
ROW_RULES = tuple(r.id for r in _ALL if r.scope == "row")
SPAN_RULES = tuple(r.id for r in _ALL if r.scope == "span")
# One finding per row: the first of these that applies.
ROW_PRECEDENCE = ("AT008", "AT001", "AT002", "AT005", "AT003", "AT006", "AT011")
SPAN_PRECEDENCE = ("AT010", "AT007", "AT004", "AT009")
