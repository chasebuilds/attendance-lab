"""Each data-quality rule on hand-built rows: it fires, it stays quiet, its effect on the
counts is what the rule table says, and precedence gives one finding per row or span."""

from datetime import date

import pytest
from helpers import DAYS, absent, calendar, mark, rules_of, run, span, student, with_policy

from attendance_lab.rules import (
    ROW_PRECEDENCE,
    ROW_RULES,
    RULES,
    SPAN_PRECEDENCE,
    SPAN_RULES,
)


def test_clean_rows_are_quiet():
    assert rules_of([span()], absent([1, 2, 3]) + [mark(DAYS[5], "T", minutes="20")]) == []


# AT001 non-instructional day


@pytest.mark.parametrize("day", ["2025-09-06", "2025-09-07", "2025-10-30", "2025-08-29"])
def test_attendance_off_calendar_is_at001(day):
    an = run([span(entry="2025-08-01")], [mark(day)])
    assert [f.rule for f in an.findings] == ["AT001"] and student(an).absent == 0


def test_at001_names_the_weekday():
    an = run([span()], [mark("2025-09-06")])
    assert "(Sat)" in an.findings[0].text and an.findings[0].ref == "attendance.csv:2"


def test_at001_uses_the_school_calendar_not_any_calendar():
    cal = calendar("S1", DAYS[1:]) + calendar("S2")
    assert rules_of([span()], [mark(DAYS[0])], cal=cal) == ["AT001"]


# AT002 outside enrollment


@pytest.mark.parametrize("entry,exit_,day,want", [
    (DAYS[5], "", DAYS[4], ["AT002"]), (DAYS[5], "", DAYS[5], []),
    (DAYS[0], DAYS[9], DAYS[9], []), (DAYS[0], DAYS[9], DAYS[10], ["AT002"])])
def test_enrollment_edges_are_inclusive(entry, exit_, day, want):
    assert rules_of([span(entry=entry, exit_=exit_)], [mark(day)]) == want


def test_attendance_at_another_school_is_at002():
    an = run([span()], [mark(sch="S2")])
    assert [f.rule for f in an.findings] == ["AT002"]
    assert "not enrolled at S2" in an.findings[0].text


def test_attendance_for_unknown_student_is_at002():
    assert rules_of([span()], [mark(student="S999999")]) == ["AT002"]


# AT003 duplicate student-day


def test_second_row_same_day_is_at003_and_first_is_kept():
    an = run([span()], [mark(code="AU"), mark(code="AE")])
    assert [(f.rule, f.ref) for f in an.findings] == [("AT003", "attendance.csv:3")]
    assert student(an).kinds["unexcused"] == 200 and student(an).kinds["excused"] == 0


def test_duplicate_across_schools_is_still_one_student_day():
    spans = [span(exit_=DAYS[20]), span(sch="S2", entry=DAYS[21])]
    assert rules_of(spans, [mark(DAYS[21], sch="S2"), mark(DAYS[21], sch="S2", code="T",
                                                          minutes="10")]) == ["AT003"]


def test_three_rows_same_day_give_two_findings():
    assert rules_of([span()], [mark(), mark(), mark()]) == ["AT003", "AT003"]


# AT004 overlapping spans


def test_overlapping_span_is_at004_and_left_out():
    spans = [span(), span(sch="S2", entry=DAYS[10])]
    an = run(spans, [mark(DAYS[12], sch="S2")])
    # The row under the span left out is not counted anywhere, so it is reported, not hidden.
    assert [f.rule for f in an.findings] == ["AT002", "AT004"]
    st = student(an)
    assert st.school == "S1" and st.spans == 1 and st.absent == 0


@pytest.mark.parametrize("exit_,entry,want", [(DAYS[9], DAYS[9], ["AT004"]),
                                              (DAYS[9], DAYS[10], [])])
def test_overlap_boundary(exit_, entry, want):
    assert rules_of([span(exit_=exit_), span(sch="S2", entry=entry)]) == want


def test_overlap_is_charged_to_the_later_span_regardless_of_file_order():
    spans = [span(sch="S2", entry=DAYS[10]), span()]
    an = run(spans)
    assert an.findings[0].ref == "enrollment.csv:2" and an.findings[0].school == "S2"


# AT005 unknown code


@pytest.mark.parametrize("code", ["X", "ABS", "U", "PR", "A"])
def test_unknown_code_is_at005(code):
    an = run([span()], [mark(code=code)])
    assert [f.rule for f in an.findings] == ["AT005"] and student(an).absent == 0


@pytest.mark.parametrize("code", ["P", "AE", "AU", "ISS", "OSS"])
def test_known_full_day_codes_are_quiet(code):
    assert rules_of([span()], [mark(code=code)]) == []


# AT006 minutes longer than the day


@pytest.mark.parametrize("minutes,want", [("400", []), ("401", ["AT006"]), ("999", ["AT006"])])
def test_partial_minutes_against_day_length(minutes, want):
    assert rules_of([span()], [mark(code="ED", minutes=minutes)]) == want


def test_half_day_has_its_own_length():
    cal = calendar("S1", half={DAYS[1]}) + calendar("S2")
    assert rules_of([span()], [mark(code="T", minutes="201")], cal=cal) == ["AT006"]
    assert rules_of([span()], [mark(code="T", minutes="200")], cal=cal) == []


def test_at006_row_is_left_out():
    an = run([span()], [mark(code="T", minutes="500")])
    assert student(an).absent == 0 and student(an).kinds == {}


# AT007 zero instructional days


@pytest.mark.parametrize("entry,exit_", [("2025-09-06", "2025-09-07"),
                                         ("2025-12-20", "2026-01-04"),
                                         ("2026-06-01", "")])
def test_span_without_school_days_is_at007(entry, exit_):
    an = run([span(entry=entry, exit_=exit_)])
    assert [f.rule for f in an.findings] == ["AT007"] and an.students == []


def test_one_day_span_is_not_at007():
    assert rules_of([span(entry=DAYS[3], exit_=DAYS[3])]) == []


# AT008 after the as-of date


def test_row_after_as_of_is_at008():
    pol = with_policy(as_of=date.fromisoformat(DAYS[9]))
    an = run([span()], [mark(DAYS[9]), mark(DAYS[10])], policy=pol)
    assert [f.rule for f in an.findings] == ["AT008"] and student(an).absent == 200


def test_at008_wins_over_everything():
    pol = with_policy(as_of=date.fromisoformat(DAYS[9]))
    assert rules_of([span()], [mark("2025-12-25", code="ZZ")], policy=pol) == ["AT008"]


def test_no_as_of_means_latest_row_so_nothing_is_late():
    an = run([span()], absent([3, 30]), policy=with_policy(as_of=None))
    assert an.findings == [] and an.as_of == date.fromisoformat(DAYS[30])


# AT009 grade outside the school


@pytest.mark.parametrize("grade,want", [("K", []), ("5", []), ("6", ["AT009"]),
                                        ("12", ["AT009"])])
def test_grade_against_school_range(grade, want):
    assert rules_of([span(grade=grade)]) == want


def test_at009_span_is_kept():
    an = run([span(grade="7")], absent([1]))
    assert student(an).absent == 200 and "serves K to 5" in an.findings[0].text


# AT010 exit before entry


def test_exit_before_entry_is_at010_only():
    an = run([span(entry=DAYS[5], exit_=DAYS[4], grade="9")])
    assert [f.rule for f in an.findings] == ["AT010"] and an.students == []


def test_exit_before_entry_does_not_cover_rows():
    assert rules_of([span(entry=DAYS[5], exit_=DAYS[4])], [mark(DAYS[4])]) == [
        "AT002", "AT010"]


# AT011 minutes do not fit the code


@pytest.mark.parametrize("code,minutes,want", [("T", "", ["AT011"]), ("T", "0", ["AT011"]),
                                               ("ED", "", ["AT011"]), ("AE", "30", ["AT011"]),
                                               ("P", "5", ["AT011"]), ("AE", "0", []),
                                               ("T", "1", [])])
def test_minutes_and_code(code, minutes, want):
    assert rules_of([span()], [mark(code=code, minutes=minutes)]) == want


def test_at011_rows_are_kept():
    an = run([span()], [mark(DAYS[1], "AE", minutes="30"), mark(DAYS[2], "T")])
    assert student(an).absent == 200


# AT012 flags change


@pytest.mark.parametrize("flags", [{"ml": "Y"}, {"iep": "Y"}, {"li": "Y"}])
def test_flag_change_is_at012_once(flags):
    spans = [span(exit_=DAYS[9]), span(sch="S2", entry=DAYS[10], **flags)]
    an = run(spans)
    assert [f.rule for f in an.findings] == ["AT012"]
    assert student(an).flags == tuple(flags.get(k, "N") == "Y" for k in ("ml", "iep", "li"))


def test_at012_lists_every_changed_flag():
    spans = [span(exit_=DAYS[9]), span(sch="S2", entry=DAYS[10], ml="Y", li="Y")]
    f = run(spans).findings[0]
    assert "Multilingual learner, Low income differs across 2 spans" in f.text
    assert f.ref == "S000001" and f.date == ""


def test_dropped_span_flags_do_not_count():
    spans = [span(), span(sch="S2", entry=DAYS[10], iep="Y")]
    assert rules_of(spans) == ["AT004"]


# Shape of the rule set


def test_twelve_rules_with_scopes():
    assert list(RULES) == [f"AT{n:03d}" for n in range(1, 13)]
    assert set(ROW_RULES) == set(ROW_PRECEDENCE) and set(SPAN_RULES) == set(SPAN_PRECEDENCE)
    assert [r for r in RULES if RULES[r].scope == "student"] == ["AT012"]


@pytest.mark.parametrize("rid", list(RULES))
def test_every_rule_says_what_happens(rid):
    r = RULES[rid]
    assert r.title and r.definition.endswith(".") and r.effect
    assert r.effect.startswith(("row left out", "span left out", "later span left out", "kept"))


def test_findings_sorted_by_rule_then_student():
    spans = [span("S000002"), span("S000001")]
    marks = [mark("2025-09-06", student="S000002"), mark(code="Q", student="S000001"),
             mark("2025-09-06", student="S000001")]
    an = run(spans, marks)
    assert [(f.rule, f.student) for f in an.findings] == [
        ("AT001", "S000001"), ("AT001", "S000002"), ("AT005", "S000001")]
