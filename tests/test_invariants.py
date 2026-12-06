"""Consistency checks repeated over every demo finding, school, group cell and the first
outreach entries."""

from fractions import Fraction

import pytest
from demo_data import AN, ATTEND, DS, ENROLL, POLICY, RATED

from attendance_lab.analysis import SUPPORTS, TIERS, support_of, tier_of
from attendance_lab.model import UNITS_PER_DAY
from attendance_lab.rules import RULES

STUDENTS = {r["student_id"] for r in ENROLL}
BY_ID = {s.id: s for s in AN.students}
OUTREACH = AN.outreach[:100]


@pytest.mark.parametrize("f", AN.findings, ids=lambda f: f"{f.rule}-{f.ref}")
def test_finding_is_well_formed(f):
    assert f.rule in RULES and f.student in STUDENTS and f.text
    if f.scope == "row":
        line = int(f.ref.split(":")[1])
        row = ATTEND[line - 2]
        assert f.ref.startswith("attendance.csv:") and row["student_id"] == f.student
        assert row["school"] == f.school and row["date"] == f.date
    elif f.scope == "span":
        row = ENROLL[int(f.ref.split(":")[1]) - 2]
        assert f.ref.startswith("enrollment.csv:") and row["student_id"] == f.student
        assert row["entry_date"] == f.date
    else:
        assert f.ref == f.student and f.date == ""


@pytest.mark.parametrize("s", AN.schools, ids=lambda s: s.school)
def test_school_row_adds_up(s):
    assert sum(s.tiers.values()) == s.students
    assert s.chronic == s.tiers["severe chronic"] + s.tiers["moderate chronic"]
    assert s.suppressed == (s.students < POLICY.min_cell)
    if s.rate is not None:
        assert s.rate == Fraction(s.chronic, s.students)


@pytest.mark.parametrize("g", AN.groups, ids=lambda g: f"{g.dimension}-{g.label}")
def test_group_cell_respects_suppression(g):
    assert g.suppressed == (g.students < POLICY.min_cell)
    if g.suppressed:
        assert g.rate is None
    else:
        assert g.rate == Fraction(g.chronic, g.students) and 0 <= g.chronic <= g.students


@pytest.mark.parametrize("q", OUTREACH, ids=lambda q: q["student"])
def test_outreach_entry_matches_its_student(q):
    st = BY_ID[q["student"]]
    assert st.rated and q["rate"] == st.rate == Fraction(st.absent, st.enrolled)
    assert q["tier"] == st.tier == tier_of(st.rate, POLICY)
    assert q["support"] == support_of(st)
    assert q["reasons"][0].startswith(f"absent {q['absent_days']} of {q['enrolled_days']} days")
    assert q["signals"] == [k for k, v in st.signals.items() if v]
    assert len(q["reasons"]) == 1 + len(q["signals"])


def test_outreach_is_sorted_and_ranked():
    keys = [(SUPPORTS.index(q["support"]), TIERS.index(q["tier"]),
             q["trend"] not in ("rising", "projected to cross"), -q["rate"], q["student"])
            for q in AN.outreach]
    assert keys == sorted(keys)
    assert [q["rank"] for q in AN.outreach] == list(range(1, len(AN.outreach) + 1))


def test_outreach_is_exactly_the_students_who_need_it():
    want = {s.id for s in RATED if s.tier != "satisfactory" or s.signals["rising"]
            or s.signals["crossing"]}
    assert {q["student"] for q in AN.outreach} == want


def test_every_student_adds_up():
    for st in AN.students:
        assert 0 <= st.absent <= st.enrolled <= st.days * UNITS_PER_DAY
        assert st.absent == sum(st.kinds.values())
        assert st.recent[0] + st.earlier[0] == st.enrolled
        assert st.recent[1] + st.earlier[1] == st.absent
        assert st.rated == (st.days >= POLICY.min_enrolled_days)
        assert st.monfri <= st.absences <= st.days and st.streak <= st.absences


def test_district_totals_add_up():
    t = AN.totals
    assert t["rated"] + t["not_rated"] == t["students"] == len(AN.students)
    assert sum(t["tiers"].values()) == t["rated"]
    assert t["chronic"] == t["tiers"]["severe chronic"] + t["tiers"]["moderate chronic"]
    assert t["outreach"] == sum(t["supports"].values()) == len(AN.outreach)
    assert t["findings"] == sum(t["by_rule"].values())
    assert t["marks"] == len(DS.marks) == len(ATTEND)


def test_district_group_equals_the_totals():
    g = AN.groups[0]
    assert (g.dimension, g.students, g.chronic) == ("District", AN.totals["rated"],
                                                    AN.totals["chronic"])


def test_school_by_grade_cells_add_up_to_schools():
    for s in AN.schools:
        cells = [g for g in AN.groups if g.dimension == "School x grade"
                 and g.label.startswith(f"{s.school} ")]
        assert sum(g.students for g in cells) == s.students


def test_weekday_totals_equal_rated_totals():
    assert sum(e for _, e, _ in AN.weekdays) == sum(s.enrolled for s in RATED)
    assert sum(a for _, _, a in AN.weekdays) == sum(s.absent for s in RATED)
    assert sum(e for _, e, _ in AN.months) == sum(s.enrolled for s in RATED)
