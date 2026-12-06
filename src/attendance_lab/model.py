"""Column names, attendance codes, record types, findings and input problems."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from attendance_lab.rules import RULES

SCHOOL_COLUMNS = ("school", "level", "low_grade", "high_grade")
CALENDAR_COLUMNS = ("school", "date", "day_type", "minutes")
ENROLL_COLUMNS = ("student_id", "school", "grade", "entry_date", "exit_date",
                  "multilingual_learner", "iep", "low_income")
ATTEND_COLUMNS = ("student_id", "school", "date", "code", "minutes_missed")
FILES = {"schools": "schools.csv", "calendar": "calendar.csv", "enrollment": "enrollment.csv",
         "attendance": "attendance.csv"}
COLUMNS = {"schools": SCHOOL_COLUMNS, "calendar": CALENDAR_COLUMNS,
           "enrollment": ENROLL_COLUMNS, "attendance": ATTEND_COLUMNS}
CODES = {"P": "present", "AE": "absent, excused", "AU": "absent, unexcused",
         "T": "tardy (partial day)", "ED": "early dismissal (partial day)",
         "ISS": "in-school suspension", "OSS": "out-of-school suspension"}
FULL_DAY = ("AE", "AU", "ISS", "OSS")
PARTIAL = ("T", "ED")
FLAGS = ("multilingual_learner", "iep", "low_income")
FLAG_NAMES = {"multilingual_learner": "Multilingual learner", "iep": "IEP",
              "low_income": "Low income"}
DAY_TYPES = ("full", "half")
# Attendance is counted in units of 1/200 of a school day, so half days and half-day partial
# absences stay whole numbers.
UNITS_PER_DAY = 200


@dataclass(frozen=True)
class School:
    line: int
    id: str
    level: str
    low: int
    high: int


@dataclass(frozen=True)
class Day:
    school: str
    date: date
    half: bool
    minutes: int


@dataclass(frozen=True)
class Span:
    line: int
    student: str
    school: str
    grade: int
    entry: date
    exit: date | None
    flags: tuple[bool, bool, bool]

    def covers(self, day: date) -> bool:
        return self.entry <= day and (self.exit is None or day <= self.exit)


@dataclass(frozen=True)
class Mark:
    line: int
    student: str
    school: str
    date: date
    code: str
    minutes: int | None


@dataclass(frozen=True)
class Problem:
    file: str
    line: int
    text: str


@dataclass(frozen=True)
class Finding:
    rule: str
    student: str
    school: str
    ref: str
    date: str
    text: str

    @property
    def scope(self) -> str:
        return RULES[self.rule].scope


@dataclass
class Dataset:
    schools: dict[str, School] = field(default_factory=dict)
    calendar: dict[str, dict[date, Day]] = field(default_factory=dict)
    spans: list[Span] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    rows: dict[str, int] = field(default_factory=dict)
    as_of: date | None = None
