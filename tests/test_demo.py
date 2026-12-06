"""The generator: deterministic, plants each rule exactly, and looks like a real school year."""

import re
from collections import Counter
from datetime import date

import pytest
from demo_data import AN, ATTEND, CALENDAR, COUNTS, DS, ENROLL, INPUTS, POLICY, RATED, SCHOOLS, T

from attendance_lab.analysis import analyze
from attendance_lab.demo import (
    AS_OF,
    FIRST,
    LAST,
    PLANTED,
    SEED,
    SPREAD,
    demo_inputs,
    school_days,
)
from attendance_lab.demo import SCHOOLS as DEMO_SCHOOLS
from attendance_lab.loader import load_text
from attendance_lab.model import ATTEND_COLUMNS, CALENDAR_COLUMNS, ENROLL_COLUMNS, SCHOOL_COLUMNS
from attendance_lab.rules import RULES


@pytest.mark.parametrize("rid", list(RULES))
def test_every_rule_fires_exactly_its_planted_count(rid):
    assert COUNTS[rid] == PLANTED[rid] > 0


def test_nothing_else_fires():
    assert set(COUNTS) == set(PLANTED) == set(RULES)
    assert sum(COUNTS.values()) == len(AN.findings) == 46


def test_no_input_problems():
    assert DS.problems == [] and T["problems"] == 0


def test_generator_is_deterministic():
    assert demo_inputs(SEED) == INPUTS


@pytest.mark.parametrize("seed", [7, 11, 2026, 99991])
def test_other_seeds_differ_but_still_plant_exactly(seed):
    other = demo_inputs(seed)
    assert other["attendance"] != INPUTS["attendance"]
    d = load_text(other, POLICY.as_of)
    an = analyze(d, POLICY)
    assert d.problems == [] and dict(Counter(f.rule for f in an.findings)) == PLANTED
    assert 15 < float(an.totals["chronic_pct"]) < 32


@pytest.mark.parametrize("key,cols", [("schools", SCHOOL_COLUMNS), ("calendar", CALENDAR_COLUMNS),
                                      ("enrollment", ENROLL_COLUMNS),
                                      ("attendance", ATTEND_COLUMNS)])
def test_headers(key, cols):
    assert INPUTS[key].splitlines()[0] == ",".join(cols)


def test_dates_and_seed():
    assert isinstance(SEED, int) and AS_OF == POLICY.as_of
    assert T["first_day"] == FIRST.isoformat() and T["last_day"] == LAST.isoformat()
    assert T["as_of"] == AS_OF.isoformat() and FIRST.weekday() == 0


def test_scale_is_a_small_district():
    assert 1500 <= T["students"] <= 3000 and T["schools"] == 6
    assert len(INPUTS["attendance"].encode()) < 5_000_000
    assert 120 <= T["days_to_date"] <= 125 and 175 <= T["calendar_days"] <= 185


def test_rates_have_realistic_spread():
    pcts = [float(s.rate) * 100 for s in AN.schools if s.rate is not None]
    assert max(pcts) - min(pcts) > 15 and 15 < float(T["chronic_pct"]) < 30
    assert all(T["tiers"][k] > 20 for k in T["tiers"])
    assert 4 < float(T["absence_rate"]) < 9


def test_every_signal_shows_up():
    assert all(T["signals"][k] > 0 for k in T["signals"])
    assert all(T["supports"][k] > 0 for k in T["supports"])


def test_mondays_and_fridays_are_higher():
    s = AN.story["weekday"]
    assert float(s["mon"]) > float(s["mid"]) and float(s["fri"]) > float(s["mid"])


def test_winter_is_higher_than_late_summer():
    m = {name: a / e for name, e, a in AN.months}
    assert m["Feb 2026"] > m["Sep 2025"] and m["Dec 2025"] > m["Aug 2025"]


def test_upper_grades_and_alternative_school_are_highest():
    assert AN.story["schools"]["high"] == "AP-A"
    assert AN.story["grades"]["high"] in ("11", "12")


def test_ids_look_synthetic():
    assert all(re.fullmatch(r"S\d{6}", r["student_id"]) for r in ENROLL)
    assert all(re.fullmatch(r"S\d{6}", r["student_id"]) for r in ATTEND)
    assert {r["school"] for r in SCHOOLS} == {"ES-A", "ES-B", "ES-C", "MS-A", "HS-A", "AP-A"}


def test_codes_are_all_known_except_the_planted_ones():
    codes = Counter(r["code"] for r in ATTEND)
    assert set(codes) == {"AE", "AU", "T", "ED", "ISS", "OSS", "X", "ABS", "U", "EX"}
    assert sum(codes[c] for c in ("X", "ABS", "U", "EX")) == PLANTED["AT005"]


def test_partial_rows_have_minutes_and_full_rows_do_not_except_planted():
    partial_blank = sum(1 for r in ATTEND if r["code"] in ("T", "ED") and not r["minutes_missed"])
    full_with = sum(1 for r in ATTEND if r["code"] not in ("T", "ED") and r["minutes_missed"])
    assert partial_blank + full_with == PLANTED["AT011"]


def test_attendance_sorted_by_date_then_student():
    keys = [(r["date"], r["student_id"]) for r in ATTEND]
    assert keys == sorted(keys)


def test_enrollment_sorted_by_student_then_entry():
    keys = [(r["student_id"], r["entry_date"]) for r in ENROLL]
    assert keys == sorted(keys)


def test_calendar_is_weekdays_only_with_breaks():
    days = {date.fromisoformat(r["date"]) for r in CALENDAR}
    assert all(d.weekday() < 5 for d in days)
    for off in ("2025-09-01", "2025-11-27", "2025-12-25", "2026-01-19", "2026-03-25"):
        assert date.fromisoformat(off) not in days
    assert {r["day_type"] for r in CALENDAR} == {"full", "half"}


def test_elementary_schools_have_extra_half_days():
    halves = Counter(r["school"] for r in CALENDAR if r["day_type"] == "half")
    assert halves["ES-A"] == halves["HS-A"] + 2


def test_school_days_match_the_calendar_file():
    assert sum(len(v) for v in school_days().values()) == len(CALENDAR)


def test_transfers_and_late_entries_exist():
    assert T["transfers"] > 40 and T["not_rated"] >= 1
    assert any(r["exit_date"] for r in ENROLL)


def test_spread_table_is_increasing():
    assert list(SPREAD) == sorted(SPREAD) and len(SPREAD) == 20


def test_demo_school_table_matches_inputs():
    assert [s[0] for s in DEMO_SCHOOLS] == [r["school"] for r in SCHOOLS]


def test_flags_are_plain_y_or_n():
    for r in ENROLL:
        assert {r["multilingual_learner"], r["iep"], r["low_income"]} <= {"Y", "N"}


def test_rated_students_are_most_students():
    assert len(RATED) > 0.95 * T["students"]
