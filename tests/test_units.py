"""Dates, grades, exact percentages, tiers and day units."""

from dataclasses import replace
from datetime import date
from fractions import Fraction as F

import pytest

from attendance_lab.analysis import TIERS, days, support_of, tier_of
from attendance_lab.dates import (
    WEEKDAYS,
    ParseError,
    fmt_grade,
    grade_band,
    month_key,
    month_label,
    parse_date,
    parse_grade,
)
from attendance_lab.model import UNITS_PER_DAY, Span
from attendance_lab.policy import default_policy
from attendance_lab.stats import pct, show

POL = default_policy()


@pytest.mark.parametrize("text,want", [("2026-02-27", date(2026, 2, 27)),
                                       (" 2025-08-18 ", date(2025, 8, 18)),
                                       ("2024-02-29", date(2024, 2, 29))])
def test_parse_date(text, want):
    assert parse_date(text) == want


@pytest.mark.parametrize("text", ["2026-02-30", "2026/02/27", "27-02-2026", "2026-2-7", "",
                                  "2026-02-27 08:00", "2025-02-29", "20260227"])
def test_bad_dates(text):
    with pytest.raises(ParseError):
        parse_date(text)


@pytest.mark.parametrize("text,want", [("K", 0), ("k", 0), ("1", 1), ("9", 9), ("12", 12),
                                       (" 5 ", 5)])
def test_parse_grade(text, want):
    assert parse_grade(text) == want


@pytest.mark.parametrize("text", ["0", "13", "PK", "01", "-1", "", "3.0", "K5"])
def test_bad_grades(text):
    with pytest.raises(ParseError):
        parse_grade(text)


@pytest.mark.parametrize("grade,text,band", [(0, "K", "K-5"), (5, "5", "K-5"), (6, "6", "6-8"),
                                             (8, "8", "6-8"), (9, "9", "9-12"),
                                             (12, "12", "9-12")])
def test_fmt_grade_and_band(grade, text, band):
    assert fmt_grade(grade) == text and grade_band(grade) == band
    assert parse_grade(fmt_grade(grade)) == grade


def test_months_sort_across_the_year():
    keys = [month_key(date(2025, 12, 1)), month_key(date(2026, 1, 5)),
            month_key(date(2025, 9, 30))]
    assert sorted(keys) == ["2025-09", "2025-12", "2026-01"]
    assert month_label("2026-01") == "Jan 2026" and month_label("2025-09") == "Sep 2025"


def test_weekday_names():
    assert WEEKDAYS[date(2025, 9, 1).weekday()] == "Mon" and len(WEEKDAYS) == 7


@pytest.mark.parametrize("f,places,want", [(F(1, 3), 2, "0.33"), (F(2, 3), 1, "0.7"),
                                           (F(1, 8), 2, "0.13"), (F(-1, 8), 2, "-0.13"),
                                           (F(5), 2, "5"), (F(1, 1000), 2, "0"),
                                           (F(-1, 1000), 2, "0"), (F(45, 2), 1, "22.5"),
                                           (F(225, 1000), 1, "0.2"), (F(25, 100), 1, "0.3"),
                                           (7, 1, "7"), (F(100), 0, "100")])
def test_show_rounds_half_away_from_zero(f, places, want):
    assert show(f, places) == want


def test_pct_is_exact_and_safe():
    assert pct(1, 3) == F(100, 3) and pct(5, 0) == 0 and pct(F(1, 2), 1) == 50


@pytest.mark.parametrize("rate,tier", [(F(0), "satisfactory"), (F(49, 1000), "satisfactory"),
                                       (F(5, 100), "at risk"), (F(99, 1000), "at risk"),
                                       (F(1, 10), "moderate chronic"),
                                       (F(199, 1000), "moderate chronic"),
                                       (F(2, 10), "severe chronic"), (F(1), "severe chronic")])
def test_tier_boundaries(rate, tier):
    assert tier_of(rate, POL) == tier


def test_tier_boundaries_follow_policy():
    pol = replace(POL, at_risk_pct=3, threshold_pct=8, severe_pct=15)
    assert [tier_of(F(x, 100), pol) for x in (2, 3, 8, 15)] == [
        "satisfactory", "at risk", "moderate chronic", "severe chronic"]


def test_tier_order_is_most_severe_first():
    assert TIERS == ("severe chronic", "moderate chronic", "at risk", "satisfactory")


@pytest.mark.parametrize("units,want", [(0, "0"), (200, "1"), (100, "0.5"), (50, "0.3"),
                                        (24300, "121.5"), (UNITS_PER_DAY * 7, "7")])
def test_days_formatting(units, want):
    assert days(units) == want


def test_span_covers_inclusive_and_open():
    s = Span(2, "S1", "A", 3, date(2025, 9, 1), date(2025, 9, 5), (False, False, False))
    assert s.covers(date(2025, 9, 1)) and s.covers(date(2025, 9, 5))
    assert not s.covers(date(2025, 8, 31)) and not s.covers(date(2025, 9, 6))
    o = replace(s, exit=None)
    assert o.covers(date(2026, 6, 1)) and not o.covers(date(2025, 8, 1))


class _St:
    def __init__(self, tier, **signals):
        self.tier, self.signals = tier, signals


@pytest.mark.parametrize("tier,signals,want", [
    ("severe chronic", {}, "intensive"),
    ("severe chronic", {"recovering": True}, "intensive"),
    ("moderate chronic", {}, "early outreach"),
    ("at risk", {"rising": True}, "early outreach"),
    ("at risk", {"crossing": True}, "early outreach"),
    ("at risk", {}, "universal"),
    ("at risk", {"monfri": True, "streak": True}, "universal"),
    ("satisfactory", {"rising": True}, "universal"),
])
def test_support_levels(tier, signals, want):
    assert support_of(_St(tier, **signals)) == want
