"""The attendance policy: chronic absence threshold, tiers, day weights, cell size, signals.

The defaults are modeled on common chronic-absence definitions (missing 10% or more of the
days enrolled, every kind of absence counted). They are illustrative examples for a made-up
district, not any state's official calculation or reporting rule.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from attendance_lab.dates import ParseError, parse_date

POLICY_TOML = """\
# attendance-lab policy. Every number here is an ILLUSTRATIVE EXAMPLE for a made-up district,
# modeled on common chronic-absence definitions. It is not any state's official calculation,
# not a reporting rule and not a compliance standard. Set it with your own district staff.

[policy]
name = "Example chronic absence policy"
# The last day of data. Attendance rows after it are AT008; days after it are not counted
# yet, and the early-warning projection runs from it to the end of the calendar. Leave it out
# to use the latest attendance date.
as_of = "2026-02-27"

[chronic]
# Chronically absent: missing at least this percent of the days enrolled.
threshold_pct = 10
# Commonly used tiers: satisfactory below at_risk_pct, at risk from at_risk_pct, moderate
# chronic from threshold_pct, severe chronic from severe_pct.
at_risk_pct = 5
severe_pct = 20
# A student needs at least this many enrolled days (at a school, for school rates) to be rated.
min_enrolled_days = 10

[days]
# A half day counts as this percent of a full day, for days enrolled and days absent alike.
half_day_weight_pct = 50
# A tardy or early dismissal missing at least this percent of the day's minutes counts as half
# a day absent; a shorter one counts as present.
partial_absent_pct = 50
# Out-of-school suspension always counts as absent. In-school suspension is counted as present
# by default because the student is in the building.
in_school_suspension_absent = false

[groups]
# Group and school-by-grade rates need at least this many rated students; smaller cells are
# suppressed for privacy.
min_cell = 10

[signals]
# The recent window: the last recent_days instructional days a student was enrolled.
recent_days = 20
# The early window: the first early_days instructional days a student was enrolled.
early_days = 30
# Rising: the recent rate is at or above the threshold and this many points above the rate
# before it. Recovering: the early rate was at or above the threshold, the recent rate is
# below it, and at least this many points lower.
trend_points = 10
# Monday and Friday: at least this many absences, and at least this percent on those days.
monfri_min_absences = 5
monfri_share_pct = 70
# A run of this many consecutive instructional days fully absent.
streak_days = 5
# Mostly suspensions: at least this many suspension days and this percent of days absent.
suspension_min_days = 3
suspension_share_pct = 50
"""

SECTIONS = {"policy", "chronic", "days", "groups", "signals"}


class PolicyError(ValueError):
    """The policy file is missing, unreadable or has a bad value."""


@dataclass(frozen=True)
class Policy:
    name: str
    as_of: date | None
    threshold_pct: int
    at_risk_pct: int
    severe_pct: int
    min_enrolled_days: int
    half_day_weight_pct: int
    partial_absent_pct: int
    iss_absent: bool
    min_cell: int
    recent_days: int
    early_days: int
    trend_points: int
    monfri_min_absences: int
    monfri_share_pct: int
    streak_days: int
    suspension_min_days: int
    suspension_share_pct: int


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    v = data.get(key, {})
    if not isinstance(v, dict):
        raise PolicyError(f"[{key}] must be a table")
    return v


def _int(t: dict[str, Any], key: str, where: str, lo: int, hi: int, default: int) -> int:
    v = t.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int):
        raise PolicyError(f"{where}.{key} must be a whole number, not {v!r}")
    if not lo <= v <= hi:
        raise PolicyError(f"{where}.{key} = {v} is outside {lo} to {hi}")
    return v


def _known(t: dict[str, Any], where: str, keys: set[str]) -> None:
    extra = sorted(set(t) - keys)
    if extra:
        raise PolicyError(f"unknown key {where}.{extra[0]}")


def parse_policy(text: str) -> Policy:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise PolicyError(f"policy is not valid TOML: {e}") from e
    extra = sorted(set(data) - SECTIONS)
    if extra:
        raise PolicyError(f"unknown policy section {extra[0]!r}")
    p = _table(data, "policy")
    _known(p, "policy", {"name", "as_of"})
    name = p.get("name", "Unnamed policy")
    if not isinstance(name, str) or not name.strip():
        raise PolicyError("policy.name must be a non-empty string")
    as_of = None
    if "as_of" in p:
        raw = p["as_of"]
        if isinstance(raw, date):
            as_of = raw
        elif isinstance(raw, str):
            try:
                as_of = parse_date(raw)
            except ParseError as e:
                raise PolicyError(f"policy.as_of: {e}") from e
        else:
            raise PolicyError("policy.as_of must be a YYYY-MM-DD string")
    ch, dy, gr, sg = (_table(data, k) for k in ("chronic", "days", "groups", "signals"))
    _known(ch, "chronic", {"threshold_pct", "at_risk_pct", "severe_pct", "min_enrolled_days"})
    _known(dy, "days", {"half_day_weight_pct", "partial_absent_pct",
                        "in_school_suspension_absent"})
    _known(gr, "groups", {"min_cell"})
    _known(sg, "signals", {"recent_days", "early_days", "trend_points", "monfri_min_absences",
                           "monfri_share_pct", "streak_days", "suspension_min_days",
                           "suspension_share_pct"})
    threshold = _int(ch, "threshold_pct", "chronic", 1, 100, 10)
    at_risk = _int(ch, "at_risk_pct", "chronic", 0, 100, 5)
    severe = _int(ch, "severe_pct", "chronic", 1, 100, 20)
    if not at_risk < threshold < severe:
        raise PolicyError("chronic: need at_risk_pct < threshold_pct < severe_pct")
    iss = dy.get("in_school_suspension_absent", False)
    if not isinstance(iss, bool):
        raise PolicyError("days.in_school_suspension_absent must be true or false")
    return Policy(
        name=name.strip(), as_of=as_of, threshold_pct=threshold, at_risk_pct=at_risk,
        severe_pct=severe,
        min_enrolled_days=_int(ch, "min_enrolled_days", "chronic", 1, 365, 10),
        half_day_weight_pct=_int(dy, "half_day_weight_pct", "days", 1, 100, 50),
        partial_absent_pct=_int(dy, "partial_absent_pct", "days", 1, 100, 50),
        iss_absent=iss,
        min_cell=_int(gr, "min_cell", "groups", 1, 1000, 10),
        recent_days=_int(sg, "recent_days", "signals", 5, 200, 20),
        early_days=_int(sg, "early_days", "signals", 5, 200, 30),
        trend_points=_int(sg, "trend_points", "signals", 1, 100, 10),
        monfri_min_absences=_int(sg, "monfri_min_absences", "signals", 1, 200, 5),
        monfri_share_pct=_int(sg, "monfri_share_pct", "signals", 1, 100, 70),
        streak_days=_int(sg, "streak_days", "signals", 2, 200, 5),
        suspension_min_days=_int(sg, "suspension_min_days", "signals", 1, 200, 3),
        suspension_share_pct=_int(sg, "suspension_share_pct", "signals", 1, 100, 50))


def default_policy() -> Policy:
    return parse_policy(POLICY_TOML)


def load_policy(path: str | Path | None) -> Policy:
    if path is None:
        return default_policy()
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise PolicyError(f"cannot read policy {path}: {e.strerror or e}") from e
    return parse_policy(text)
