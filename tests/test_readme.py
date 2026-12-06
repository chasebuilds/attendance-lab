"""README claims are backed by real output: demo numbers, links, counts, rule table."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from demo_data import AN, COUNTS, DS, POLICY, T

from attendance_lab.demo import PLANTED
from attendance_lab.model import CODES, COLUMNS
from attendance_lab.reports import story_lines
from attendance_lab.rules import ROW_PRECEDENCE, RULES, SPAN_PRECEDENCE

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
STATED_TESTS = 1_100


def _collected():
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
                        "no:cacheprovider", str(ROOT / "tests")], capture_output=True, text=True,
                       cwd=ROOT, check=False)
    return [ln for ln in r.stdout.splitlines() if "::" in ln]


@pytest.fixture(scope="module")
def collected():
    return _collected()


def test_first_line():
    assert README.splitlines()[0] == "# attendance-lab"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/attendance-lab/actions/"
                            "workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/"
                            "attendance-lab/actions)")
    assert "python-3.11%2B-blue" in badge and "license-MIT-green" in badge


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**",
             "**Support and outreach, never punishment.**",
             "![Overview of the attendance-lab report, light theme](docs/overview-light.png)",
             "![Patterns tab with day-of-week and month absence rates, dark theme]"
             "(docs/patterns-dark.png)",
             "[Live example report](https://chasebuilds.github.io/attendance-lab/"
             "example-report.html)", "## What it answers", "## Quick start", "## Input",
             "## Method", "## Rules", "## Honesty and limits", "## Tests", "## Development"]
    at_ = [README.index(s) for s in order]
    assert at_ == sorted(at_)


def test_who_its_for_names_the_audience():
    who = README.split("**Who it's for:**")[1].split("\n\n")[0].lower()
    assert "attendance teams" in who and "family liaisons" in who and "counselors" in who


@pytest.mark.parametrize("name", ["overview-light.png", "patterns-dark.png"])
def test_screenshots_exist_and_are_wide_pngs(name):
    data = (ROOT / "docs" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20_000
    assert int.from_bytes(data[16:20], "big") == 1280


@pytest.mark.parametrize("repo", ["survey-stats", "cohort-lab"])
def test_related_repo_links(repo):
    assert f"[{repo}](https://github.com/chasebuilds/{repo})" in README


def test_demo_scope_line():
    assert f"{T['students']} students in {T['schools']} schools, {T['days_to_date']} of " \
        f"{T['calendar_days']} school days, {T['first_day']} to {T['as_of']}" in FLAT


def test_data_claims():
    assert f"{T['marks']:,} attendance rows ({T['marks_used']:,} counted) and " \
        f"{len(DS.spans):,} enrollment spans, with {T['problems']} unreadable rows and " \
        f"{T['findings']} data-quality findings" in FLAT


def test_outreach_claims():
    s = T["supports"]
    assert f"The outreach list has {T['outreach']} students: {s['intensive']} intensive, " \
        f"{s['early outreach']} early outreach and {s['universal']} universal" in FLAT


def test_every_rule_fires_exactly_planted():
    assert dict(COUNTS) == PLANTED


@pytest.mark.parametrize("line", story_lines(AN))
def test_story_sentences_appear_verbatim(line):
    assert line in FLAT


def test_test_count_is_stated_and_true(collected):
    assert f"{STATED_TESTS:,}+ tests (the suite collects at least {STATED_TESTS:,})" in README
    assert len(collected) >= STATED_TESTS


def test_test_breakdown_is_honest(collected):
    def module(i):
        return i.split("::")[0].replace("\\", "/").rsplit("/", 1)[-1]

    hygiene = sum(1 for i in collected if module(i) == "test_hygiene.py" and "[" in i)
    invariants = sum(1 for i in collected if module(i) == "test_invariants.py" and "[" in i)
    examples = sum(1 for i in collected if module(i) == "test_examples.py" and "[" in i
                   and "_committed_file" in i)
    assert invariants == len(AN.findings) + len(AN.schools) + len(AN.groups) + min(
        100, len(AN.outreach))
    assert f"{invariants} are one consistency check" in FLAT
    assert f"and {examples} compare each committed demo file" in FLAT
    m = re.search(r"about (\d+) are the same hygiene check", FLAT)
    assert m and abs(hygiene - int(m.group(1))) <= 25, hygiene
    rest = len(collected) - hygiene - invariants - examples
    m = re.search(r"The remaining (\d+) or so", FLAT)
    assert m and abs(rest - int(m.group(1))) <= 25, rest


@pytest.mark.parametrize("rid", list(RULES))
def test_rule_table_matches_rules(rid):
    m = re.search(rf"\| {rid} \| (\w+) \| (.+?) \| (.+?) \|", README)
    assert m and m.group(1) == RULES[rid].scope and m.group(3) == RULES[rid].effect


def test_rule_range_stated():
    assert "`AT001` to `AT012`" in FLAT


@pytest.mark.parametrize("cmd", ["demo", "validate", "check", "outreach", "groups", "report",
                                 "policy", "rules"])
def test_quickstart_commands_exist(cmd):
    assert f"attendance-lab {cmd}" in README


def test_method_states_the_projection():
    assert "projected = (days absent + recent rate x days left) / (days enrolled + days left)" \
        in README


@pytest.mark.parametrize("key,value", [
    ("half_day_weight_pct", POLICY.half_day_weight_pct),
    ("partial_absent_pct", POLICY.partial_absent_pct),
    ("min_enrolled_days", POLICY.min_enrolled_days), ("threshold_pct", POLICY.threshold_pct),
    ("at_risk_pct", POLICY.at_risk_pct), ("severe_pct", POLICY.severe_pct),
    ("min_cell", POLICY.min_cell), ("recent_days", POLICY.recent_days),
    ("early_days", POLICY.early_days), ("trend_points", POLICY.trend_points),
    ("monfri_min_absences", POLICY.monfri_min_absences),
    ("monfri_share_pct", POLICY.monfri_share_pct), ("streak_days", POLICY.streak_days),
    ("suspension_min_days", POLICY.suspension_min_days),
    ("suspension_share_pct", POLICY.suspension_share_pct)])
def test_method_numbers_match_the_policy(key, value):
    assert f"`{key}` ({value})" in FLAT


def test_precedence_in_readme_matches_code():
    assert "wins: " + ", ".join(f"`{r}`" for r in ROW_PRECEDENCE) in FLAT
    assert "span rules " + ", ".join(f"`{r}`" for r in SPAN_PRECEDENCE) in FLAT


def test_readme_input_columns_match_the_loader():
    section = README.split("## Input")[1].split("## Method")[0]
    for cols in COLUMNS.values():
        for col in cols:
            assert col in section, col
    for c in CODES:
        assert f"| {c} |" in section, c


def test_readme_mentions_example_paths():
    for name in ("schools.csv", "calendar.csv", "enrollment.csv", "attendance.csv",
                 "policy.toml"):
        assert (ROOT / "examples" / "demo" / name).exists() and name in README
    assert "examples/demo/out/report.html" in README


def test_tiers_are_called_commonly_used():
    assert "commonly used tiers" in FLAT.lower() and "Commonly used" in to_html_text()


def to_html_text():
    return (ROOT / "docs" / "example-report.html").read_text(encoding="utf-8")
