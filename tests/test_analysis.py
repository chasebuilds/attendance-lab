"""Days enrolled and absent, rates, tiers, signals, schools, groups and the outreach list on
hand-built districts."""

from datetime import date
from fractions import Fraction as F

import pytest
from helpers import (
    CAL,
    DAYS,
    absent,
    calendar,
    mark,
    run,
    span,
    student,
    weekdays,
    with_policy,
)

LONG = weekdays(n=100)
LONG_CAL = calendar("S1", LONG) + calendar("S2", LONG)


def at(day):
    return with_policy(as_of=date.fromisoformat(day))


def lmarks(indexes, code="AE", sid="S000001"):
    return [mark(LONG[i], code, sid) for i in indexes]


# Counting days


@pytest.mark.parametrize("n,tier", [(0, "satisfactory"), (1, "satisfactory"), (2, "at risk"),
                                    (3, "at risk"), (4, "moderate chronic"),
                                    (7, "moderate chronic"), (8, "severe chronic"),
                                    (40, "severe chronic")])
def test_rate_and_tier_over_forty_days(n, tier):
    st = student(run([span()], absent(range(n))))
    assert st.days == 40 and st.enrolled == 8000 and st.absent == 200 * n
    assert st.rate == F(n, 40) and st.tier == tier and st.rated


@pytest.mark.parametrize("code,units,kind", [("AE", 200, "excused"), ("AU", 200, "unexcused"),
                                             ("OSS", 200, "suspension"), ("ISS", 0, None),
                                             ("P", 0, None)])
def test_codes_count_as_the_method_says(code, units, kind):
    st = student(run([span()], [mark(code=code)]))
    assert st.absent == units and (st.kinds[kind] == units if kind else st.kinds == {})


def test_in_school_suspension_can_count():
    st = student(run([span()], [mark(code="ISS")], policy=with_policy(iss_absent=True)))
    assert st.absent == 200 and st.kinds["suspension"] == 200


@pytest.mark.parametrize("minutes,units", [("199", 0), ("200", 100), ("400", 100), ("5", 0)])
def test_partial_day_counts_half_from_half_the_minutes(minutes, units):
    st = student(run([span()], [mark(code="T", minutes=minutes)]))
    assert st.absent == units and st.kinds.get("partial", 0) == units


def test_partial_threshold_follows_policy():
    pol = with_policy(partial_absent_pct=25)
    assert student(run([span()], [mark(code="ED", minutes="100")], policy=pol)).absent == 100


def test_half_days_weigh_half():
    cal = calendar("S1", half={DAYS[0], DAYS[1]}) + calendar("S2")
    st = student(run([span()], [mark(DAYS[0])], cal=cal))
    assert st.enrolled == 38 * 200 + 2 * 100 and st.absent == 100 and st.days == 40


def test_half_day_weight_follows_policy():
    cal = calendar("S1", half={DAYS[0]}) + calendar("S2")
    st = student(run([span()], [mark(DAYS[0])], cal=cal,
                     policy=with_policy(half_day_weight_pct=100)))
    assert st.enrolled == 8000 and st.absent == 200


def test_partial_on_a_half_day_is_a_quarter():
    cal = calendar("S1", half={DAYS[0]}) + calendar("S2")
    st = student(run([span()], [mark(DAYS[0], "T", minutes="150")], cal=cal))
    assert st.absent == 50


def test_only_days_up_to_as_of_count():
    st = student(run([span()], absent([2, 19]), policy=at(DAYS[19])))
    assert st.days == 20 and st.absent == 400 and st.remaining == 20 * 200


@pytest.mark.parametrize("entry_at,rated", [(30, True), (31, False)])
def test_min_enrolled_days(entry_at, rated):
    st = student(run([span(entry=DAYS[entry_at])]))
    assert st.days == 40 - entry_at and st.rated is rated


def test_unrated_students_have_no_tier_or_outreach():
    an = run([span(entry=DAYS[35])], absent([36, 37, 38, 39]))
    st = student(an)
    assert not st.rated and st.tier == "satisfactory" and an.outreach == []
    assert an.totals["not_rated"] == 1 and an.totals["rated"] == 0


def test_transfer_counts_each_school_on_its_own_days():
    spans = [span(exit_=DAYS[19]), span(sch="S2", entry=DAYS[22])]
    marks = absent([1, 2]) + [mark(DAYS[25], sch="S2")]
    an = run(spans, marks)
    st = student(an)
    assert st.days == 38 and st.absent == 600 and st.school == "S2" and st.spans == 2
    s1, s2 = (next(s for s in an.schools if s.school == k) for k in ("S1", "S2"))
    assert (s1.enrolled, s1.absent, s2.enrolled, s2.absent) == (4000, 400, 3600, 200)


def test_left_the_district_has_no_projection():
    st = student(run([span(exit_=DAYS[20])], absent([1])))
    assert st.remaining is None and st.projected is None and st.rated


# Signals


@pytest.mark.parametrize("run_len,flag", [(4, False), (5, True), (9, True)])
def test_streak(run_len, flag):
    st = student(run([span()], absent(range(3, 3 + run_len))))
    assert st.streak == run_len and st.signals["streak"] is flag


def test_streak_runs_across_a_weekend_and_breaks_on_a_partial():
    st = student(run([span()], absent([3, 4, 5, 6]) + [mark(DAYS[7], "T", minutes="250")]
                     + absent([8])))
    assert DAYS[4] == "2025-09-05" and st.streak == 4


def test_streak_includes_a_full_absence_on_a_half_day():
    cal = calendar("S1", half={DAYS[5]}) + calendar("S2")
    st = student(run([span()], absent(range(3, 8)), cal=cal))
    assert st.streak == 5


MON_FRI = [i for i, d in enumerate(DAYS) if date.fromisoformat(d).weekday() in (0, 4)]
MIDWEEK = [i for i, d in enumerate(DAYS) if date.fromisoformat(d).weekday() in (1, 2, 3)]


@pytest.mark.parametrize("monfri,mid,flag", [(5, 0, True), (4, 0, False), (5, 2, True),
                                             (4, 2, False), (7, 3, True), (6, 3, False)])
def test_monday_friday_pattern(monfri, mid, flag):
    marks = absent(MON_FRI[:monfri] + MIDWEEK[:mid])
    st = student(run([span()], marks))
    assert (st.monfri, st.absences) == (monfri, monfri + mid)
    assert st.signals["monfri"] is flag


@pytest.mark.parametrize("oss,ae,flag", [(3, 0, True), (2, 0, False), (3, 3, True),
                                         (3, 4, False), (4, 4, True)])
def test_mostly_suspensions(oss, ae, flag):
    marks = absent(range(oss), "OSS") + absent(range(20, 20 + ae))
    st = student(run([span()], marks))
    assert st.signals["suspension"] is flag


def test_in_school_suspension_is_not_a_suspension_absence_by_default():
    st = student(run([span()], absent(range(5), "ISS")))
    assert not st.signals["suspension"] and st.absent == 0


@pytest.mark.parametrize("recent,flag", [(1, False), (2, True), (4, True)])
def test_rising(recent, flag):
    st = student(run([span()], absent(range(20, 20 + recent))))
    assert st.recent == (4000, 200 * recent) and st.earlier == (4000, 0)
    assert st.signals["rising"] is flag


def test_rising_needs_a_gap_over_the_earlier_rate():
    st = student(run([span()], absent([0, 1, 20, 21])))
    assert st.recent_rate == F(1, 10) and st.earlier_rate == F(1, 10)
    assert not st.signals["rising"]


def test_rising_needs_a_full_earlier_window():
    st = student(run([span(entry=DAYS[21])], absent([30, 31, 32])))
    assert st.earlier_days < 20 and not st.signals["rising"]


def test_projection_and_crossing():
    an = run([span()], lmarks([25, 30, 35]), cal=LONG_CAL, policy=at(LONG[39]))
    st = student(an)
    assert st.rate == F(3, 40) and st.recent_rate == F(3, 20) and st.remaining == 60 * 200
    assert st.projected == F(3 * 200 + F(3, 20) * 12000, 20000) == F(3, 25)
    assert st.signals["crossing"] and st.tier == "at risk"
    q = an.outreach[0]
    assert q["support"] == "early outreach" and q["trend"] == "rising"
    assert "projected 12% by the last day of the calendar at the recent pace" in q["reasons"]


def test_no_crossing_once_already_chronic():
    st = student(run([span()], lmarks(range(20, 26)), cal=LONG_CAL, policy=at(LONG[39])))
    assert st.rate >= F(1, 10) and not st.signals["crossing"]


def test_no_crossing_when_recent_pace_is_low():
    st = student(run([span()], lmarks([1, 2, 3]), cal=LONG_CAL, policy=at(LONG[39])))
    assert st.projected < F(1, 10) and not st.signals["crossing"]


@pytest.mark.parametrize("early,flag", [(2, False), (3, True), (6, True)])
def test_recovering(early, flag):
    st = student(run([span()], lmarks(range(early)), cal=LONG_CAL, policy=at(LONG[59])))
    assert st.early == (6000, 200 * early) and st.recent == (4000, 0)
    assert st.signals["recovering"] is flag


def test_recovering_needs_both_windows():
    st = student(run([span()], lmarks(range(5)), cal=LONG_CAL, policy=at(LONG[48])))
    assert st.days == 49 and not st.signals["recovering"]


def test_recovering_needs_recent_below_threshold():
    st = student(run([span()], lmarks(list(range(5)) + [45, 50]), cal=LONG_CAL,
                     policy=at(LONG[59])))
    assert st.recent_rate == F(1, 10) and not st.signals["recovering"]


# Outreach


def test_satisfactory_without_trend_is_not_listed():
    an = run([span()], absent(MON_FRI[:1]))
    assert an.outreach == []


def test_outreach_order_and_reasons():
    spans = [span(f"S00000{n}") for n in range(1, 6)]
    marks = (absent(range(10), student="S000001")            # 25% severe
             + absent(range(5), student="S000002")           # 12.5% moderate
             + absent(range(2), student="S000003")           # 5% at risk
             + absent(range(20, 22), student="S000004")      # 5% at risk, rising
             + absent([0], student="S000005"))               # satisfactory
    an = run(spans, marks)
    got = [(q["student"], q["support"], q["tier"], q["trend"]) for q in an.outreach]
    assert got == [("S000001", "intensive", "severe chronic", ""),
                   ("S000002", "early outreach", "moderate chronic", ""),
                   ("S000004", "early outreach", "at risk", "rising"),
                   ("S000003", "universal", "at risk", "")]
    assert [q["rank"] for q in an.outreach] == [1, 2, 3, 4]
    assert an.outreach[0]["reasons"][0] == "absent 10 of 40 days enrolled (25%): severe chronic"
    assert an.outreach[0]["reasons"][1] == "10 school days absent in a row"
    assert an.outreach[2]["reasons"][1] == ("rising: 10% in the last 20 school days vs 0% "
                                            "before")


def test_suspension_reason_and_conversation():
    an = run([span()], absent(range(0, 12, 3), "OSS"))
    q = an.outreach[0]
    assert q["conversation"] == "suspension review" and "suspension" in q["signals"]
    assert q["reasons"][-1].startswith("4 of 4 days absent were suspensions: a separate "
                                       "conversation about discipline practice")


def test_outreach_ties_break_on_student_id():
    spans = [span("S000009"), span("S000003")]
    marks = absent(range(4), student="S000009") + absent(range(4), student="S000003")
    assert [q["student"] for q in run(spans, marks).outreach] == ["S000003", "S000009"]


# Schools and groups


def _district(n1, n2, chronic1=0, grade="3"):
    spans = [span(f"S1{n:05d}", grade=grade) for n in range(n1)]
    spans += [span(f"S2{n:05d}", "S2", grade=grade, li="Y") for n in range(n2)]
    marks = [m for n in range(chronic1) for m in absent(range(4), student=f"S1{n:05d}")]
    return run(spans, marks)


def test_school_rates_and_suppression():
    an = _district(12, 9, chronic1=3)
    s1, s2, h1 = (next(s for s in an.schools if s.school == k) for k in ("S1", "S2", "H1"))
    assert (s1.students, s1.chronic, s1.rate, s1.suppressed) == (12, 3, F(1, 4), False)
    assert s1.tiers["moderate chronic"] == 3 and s1.tiers["satisfactory"] == 9
    assert s2.students == 9 and s2.rate is None and s2.suppressed
    assert h1.students == 0 and h1.suppressed


@pytest.mark.parametrize("n,suppressed", [(9, True), (10, False)])
def test_group_cell_size(n, suppressed):
    an = _district(n, 0)
    g = next(g for g in an.groups if g.dimension == "Grade" and g.label == "3")
    assert g.students == n and g.suppressed is suppressed and (g.rate is None) is suppressed


def test_min_cell_follows_policy():
    an = run([span(f"S{n:06d}") for n in range(4)], policy=with_policy(min_cell=3))
    assert not an.groups[0].suppressed and an.groups[0].rate == 0


def test_group_dimensions():
    an = _district(12, 10, chronic1=6)
    dims = {(g.dimension, g.label): g for g in an.groups}
    assert dims[("District", "All students")].rate == F(6, 22)
    assert dims[("Low income", "yes")].students == 10 and dims[("Low income", "no")].rate == F(1, 2)
    assert dims[("Grade band", "K-5")].students == 22 and dims[("Grade band", "9-12")].students == 0
    assert dims[("School x grade", "S1 grade 3")].chronic == 6
    assert ("School x grade", "S2 grade 3") in dims


def test_weekday_and_month_totals():
    an = run([span()], absent(MON_FRI[:2]))
    wd = {d: (e, a) for d, e, a in an.weekdays}
    assert sum(e for e, _ in wd.values()) == 8000 and wd["Mon"][1] + wd["Fri"][1] == 400
    assert [m for m, _, _ in an.months] == ["Sep 2025", "Oct 2025"]


def test_unrated_students_stay_out_of_patterns():
    an = run([span(entry=DAYS[35])], absent([36]))
    assert an.weekdays == [] and an.months == []


def test_empty_district():
    an = run([], [])
    assert an.students == [] and an.outreach == [] and an.story == {}
    assert an.totals["chronic_pct"] == "0" and an.totals["first_day"] == "2025-09-01"


def test_cal_constant_covers_three_schools():
    assert {r["school"] for r in CAL} == {"S1", "S2", "H1"}
