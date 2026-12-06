from datetime import date

import pytest

from attendance_lab.policy import (
    POLICY_TOML,
    PolicyError,
    default_policy,
    load_policy,
    parse_policy,
)


def test_default_policy_values():
    p = default_policy()
    assert p.as_of == date(2026, 2, 27) and p.threshold_pct == 10
    assert (p.at_risk_pct, p.severe_pct, p.min_enrolled_days) == (5, 20, 10)
    assert (p.half_day_weight_pct, p.partial_absent_pct, p.iss_absent) == (50, 50, False)
    assert p.min_cell == 10 and (p.recent_days, p.early_days, p.trend_points) == (20, 30, 10)
    assert (p.monfri_min_absences, p.monfri_share_pct, p.streak_days) == (5, 70, 5)
    assert (p.suspension_min_days, p.suspension_share_pct) == (3, 50)


def test_toml_says_illustrative_and_not_official():
    flat = " ".join(POLICY_TOML.split())
    assert "ILLUSTRATIVE EXAMPLE" in POLICY_TOML
    assert "not any state's official calculation" in flat and "not a compliance standard" in flat


def test_empty_policy_uses_the_same_defaults():
    p = parse_policy("")
    d = default_policy()
    assert p.as_of is None and p.name == "Unnamed policy"
    for k in ("threshold_pct", "at_risk_pct", "severe_pct", "min_enrolled_days", "min_cell",
              "recent_days", "early_days", "trend_points", "streak_days", "iss_absent"):
        assert getattr(p, k) == getattr(d, k), k


@pytest.mark.parametrize("text,msg", [
    ("[nope]\n", "unknown policy section"),
    ("[policy]\nname = ''\n", "non-empty"),
    ("[policy]\nname = 3\n", "non-empty"),
    ("[policy]\nas_of = '2026-02-30'\n", "policy.as_of"),
    ("[policy]\nas_of = 5\n", "YYYY-MM-DD"),
    ("[policy]\ncolor = 'red'\n", "unknown key policy.color"),
    ("[chronic]\nthreshold_pct = 0\n", "outside"),
    ("[chronic]\nthreshold_pct = 10.5\n", "whole number"),
    ("[chronic]\nthreshold_pct = true\n", "whole number"),
    ("[chronic]\nthreshold_pct = '10'\n", "whole number"),
    ("[chronic]\nat_risk_pct = 10\n", "at_risk_pct < threshold_pct < severe_pct"),
    ("[chronic]\nsevere_pct = 10\n", "at_risk_pct < threshold_pct < severe_pct"),
    ("[chronic]\nmin_enrolled_days = 0\n", "outside"),
    ("[chronic]\nextra = 1\n", "unknown key chronic.extra"),
    ("[days]\nhalf_day_weight_pct = 0\n", "outside"),
    ("[days]\nhalf_day_weight_pct = 101\n", "outside"),
    ("[days]\npartial_absent_pct = 0\n", "outside"),
    ("[days]\nin_school_suspension_absent = 'no'\n", "true or false"),
    ("[days]\nin_school_suspension_absent = 1\n", "true or false"),
    ("[groups]\nmin_cell = 0\n", "outside"),
    ("[groups]\nsize = 5\n", "unknown key groups.size"),
    ("[signals]\nrecent_days = 4\n", "outside"),
    ("[signals]\nstreak_days = 1\n", "outside"),
    ("[signals]\nmonfri_share_pct = 101\n", "outside"),
    ("[signals]\nwindow = 3\n", "unknown key signals.window"),
    ("policy = 3\n", "must be a table"),
    ("not toml [", "not valid TOML"),
])
def test_bad_policies(text, msg):
    with pytest.raises(PolicyError, match=msg):
        parse_policy(text)


def test_toml_date_value_is_accepted():
    assert parse_policy("[policy]\nas_of = 2026-01-15\n").as_of == date(2026, 1, 15)


def test_in_school_suspension_can_count_as_absent():
    assert parse_policy("[days]\nin_school_suspension_absent = true\n").iss_absent is True


def test_name_is_stripped():
    assert parse_policy("[policy]\nname = '  Mine  '\n").name == "Mine"


def test_load_policy_none_and_missing(tmp_path):
    assert load_policy(None) == default_policy()
    with pytest.raises(PolicyError, match="cannot read policy"):
        load_policy(tmp_path / "missing.toml")


def test_load_policy_file(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text(POLICY_TOML.replace("threshold_pct = 10", "threshold_pct = 15"),
                 encoding="utf-8")
    assert load_policy(f).threshold_pct == 15


@pytest.mark.parametrize("key", ["threshold_pct", "at_risk_pct", "severe_pct",
                                 "min_enrolled_days", "half_day_weight_pct",
                                 "partial_absent_pct", "in_school_suspension_absent",
                                 "min_cell", "recent_days", "early_days", "trend_points",
                                 "monfri_min_absences", "monfri_share_pct", "streak_days",
                                 "suspension_min_days", "suspension_share_pct"])
def test_every_setting_is_in_the_example_with_a_comment(key):
    lines = POLICY_TOML.splitlines()
    at = next(i for i, ln in enumerate(lines) if ln.startswith(f"{key} = "))
    assert lines[at - 1].startswith("#") or lines[at - 2].startswith("#")
