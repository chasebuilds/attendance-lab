"""Reading the four files: what loads, what becomes a problem, what stops the run."""

from datetime import date

import pytest
from helpers import CAL, DAYS, POLICY, SCHOOLS, calendar, ds, mark, problems, school, span, texts

from attendance_lab.loader import InputError, load, load_text, read_folder
from attendance_lab.model import FILES


def test_clean_rows_load():
    d = ds([span()], [mark()])
    assert d.problems == [] and len(d.spans) == 1 and len(d.marks) == 1
    assert d.rows == {"schools": 3, "calendar": 120, "enrollment": 1, "attendance": 1}
    assert set(d.schools) == {"S1", "S2", "H1"} and len(d.calendar["S1"]) == 40


def test_records_are_parsed():
    d = ds([span(grade="K", exit_="2025-10-01", ml="Y", li="y")],
           [mark(code="t", minutes="30")])
    s, m = d.spans[0], d.marks[0]
    assert (s.grade, s.exit, s.flags) == (0, date(2025, 10, 1), (True, False, True))
    assert (m.code, m.minutes, m.date) == ("T", 30, date.fromisoformat(DAYS[1]))


@pytest.mark.parametrize("over,msg", [
    ({"student_id": ""}, "student_id is blank"),
    ({"school": ""}, "school is blank"),
    ({"grade": ""}, "grade is blank"),
    ({"entry_date": ""}, "entry_date is blank"),
    ({"school": "ZZ"}, "school ZZ is not in schools.csv"),
    ({"grade": "13"}, "grade:"),
    ({"grade": "PK"}, "grade:"),
    ({"entry_date": "2025-09-31"}, "entry_date:"),
    ({"exit_date": "09/30/2025"}, "exit_date:"),
    ({"multilingual_learner": "yes"}, "must be Y or N"),
    ({"iep": ""}, "must be Y or N"),
    ({"low_income": "1"}, "must be Y or N"),
])
def test_bad_enrollment_rows(over, msg):
    row = span()
    row.update(over)
    got = problems([row])
    assert len(got) == 1 and msg in got[0]


@pytest.mark.parametrize("over,msg", [
    ({"student_id": ""}, "student_id is blank"),
    ({"school": ""}, "school is blank"),
    ({"date": ""}, "date is blank"),
    ({"code": ""}, "code is blank"),
    ({"school": "ZZ"}, "not in schools.csv"),
    ({"date": "2025-13-01"}, "date:"),
    ({"minutes_missed": "-5"}, "minutes_missed"),
    ({"minutes_missed": "12.5"}, "minutes_missed"),
    ({"minutes_missed": "1441"}, "minutes_missed"),
    ({"minutes_missed": "ten"}, "minutes_missed"),
])
def test_bad_attendance_rows(over, msg):
    row = mark()
    row.update(over)
    got = problems([span()], [row])
    assert len(got) == 1 and msg in got[0]


@pytest.mark.parametrize("over,msg", [
    ({"school": ""}, "school is blank"),
    ({"school": "ZZ"}, "not in schools.csv"),
    ({"date": "2025-02-30"}, "date:"),
    ({"day_type": "early"}, "full or half"),
    ({"minutes": "0"}, "minutes"),
    ({"minutes": "721"}, "minutes"),
    ({"minutes": ""}, "minutes is blank"),
])
def test_bad_calendar_rows(over, msg):
    row = calendar("S1", [DAYS[0]])[0]
    row.update(over)
    got = problems(cal=[row] + calendar("S2"))
    assert len(got) == 1 and msg in got[0]


def test_duplicate_calendar_day():
    got = problems(cal=calendar("S1", DAYS[:2]) + calendar("S1", DAYS[:1]))
    assert got == [f"duplicate calendar day {DAYS[0]} for S1"]


@pytest.mark.parametrize("over,msg", [
    ({"level": ""}, "level is blank"),
    ({"low_grade": "X"}, "low_grade:"),
    ({"high_grade": "14"}, "high_grade:"),
    ({"low_grade": "9", "high_grade": "5"}, "low_grade is above high_grade"),
])
def test_bad_school_rows(over, msg):
    row = school("S9")
    row.update(over)
    got = problems(schools=SCHOOLS + [row])
    assert len(got) == 1 and msg in got[0]


def test_duplicate_school():
    assert problems(schools=SCHOOLS + [school("S1")]) == ["duplicate school S1"]


def test_unknown_school_cascades_to_its_rows():
    d = ds([span(sch="S9")], [mark(sch="S9")], schools=[school("S1")],
           cal=calendar("S1") + calendar("S9"))
    assert [p.file for p in d.problems] == ["calendar.csv"] * 40 + ["enrollment.csv",
                                                                    "attendance.csv"]


def test_problems_sorted_by_file_then_line():
    d = ds([span(grade="99")], [mark(code=""), mark(DAYS[2], student="")],
           cal=CAL + [{"school": "S1", "date": "bad", "day_type": "full", "minutes": "1"}])
    assert [(p.file, p.line) for p in d.problems] == [
        ("calendar.csv", 122), ("enrollment.csv", 2), ("attendance.csv", 2),
        ("attendance.csv", 3)]


def test_missing_column_stops_the_run():
    t = texts()
    t["attendance"] = "student_id,school,date,code\n"
    with pytest.raises(InputError, match="attendance.csv is missing column minutes_missed"):
        load_text(t)


def test_headers_may_have_spaces_and_bom():
    t = texts([span()], [mark()])
    t["attendance"] = "﻿ student_id , school,date,code,minutes_missed\n" + \
        t["attendance"].split("\n", 1)[1]
    assert load_text(t).marks[0].student == "S000001"


def test_extra_columns_are_ignored():
    t = texts([span()], [mark()])
    lines = t["attendance"].splitlines()
    t["attendance"] = lines[0] + ",note\n" + lines[1] + ",hello\n"
    assert load_text(t).problems == []


def test_as_of_defaults_to_latest_attendance_date():
    d = load_text(texts([span()], [mark(DAYS[3]), mark(DAYS[7])]))
    assert d.as_of == date.fromisoformat(DAYS[7])
    assert load_text(texts([span()], [])).as_of is None


def test_as_of_given_wins():
    assert ds([span()], [mark(DAYS[3])]).as_of == POLICY.as_of


def test_cells_are_stripped():
    row = mark(code=" ae ")
    row["student_id"] = " S000001 "
    m = ds([span()], [row]).marks[0]
    assert (m.student, m.code) == ("S000001", "AE")


def test_read_folder_and_missing_file(tmp_path):
    for k, text in texts().items():
        (tmp_path / FILES[k]).write_text(text, encoding="utf-8")
    assert set(read_folder(tmp_path)) == set(FILES)
    assert len(load(tmp_path).spans) == 1
    (tmp_path / "calendar.csv").unlink()
    with pytest.raises(InputError, match="cannot read calendar.csv"):
        read_folder(tmp_path)
