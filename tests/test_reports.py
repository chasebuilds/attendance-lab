import csv
import io
import json

import pytest
from demo_data import AN, T
from helpers import absent, run, span

from attendance_lab.reports import (
    CAVEAT,
    FINDING_COLUMNS,
    GROUP_COLUMNS,
    NOTE,
    OUTREACH_COLUMNS,
    findings_csv,
    groups_csv,
    outreach_csv,
    problems_csv,
    story_lines,
    to_json,
    to_text,
)
from attendance_lab.rules import RULES

# Built from pieces so the words never appear in the repository as written.
PUNITIVE = ("tru" + "ant", "tru" + "ancy", "delin" + "quen", "bad stu" + "dent", "la" + "zy",
            "offen" + "der", "skip" + "ping school", "habi" + "tual")
TEXT = to_text(AN)
JSON = to_json(AN)
DATA = json.loads(JSON)


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_findings_csv():
    r = rows(findings_csv(AN))
    assert list(r[0]) == list(FINDING_COLUMNS) and len(r) == len(AN.findings)


def test_outreach_csv():
    r = rows(outreach_csv(AN))
    assert list(r[0]) == list(OUTREACH_COLUMNS) and len(r) == len(AN.outreach)
    assert r[0]["rank"] == "1" and r[0]["support"] == "intensive"
    assert r[0]["reasons"].startswith("absent ") and "; " in r[0]["reasons"]


def test_groups_csv_hides_suppressed_counts():
    r = rows(groups_csv(AN))
    assert list(r[0]) == list(GROUP_COLUMNS)
    assert len(r) == len(AN.schools) + len(AN.groups)
    sup = [x for x in r if x["status"] == "suppressed"]
    assert sup and all(x["chronic"] == "" and x["chronic_pct"] == "" for x in sup)
    assert all(int(x["students"]) < 10 for x in sup)


def test_problems_csv_accepts_a_list():
    assert problems_csv([]) == "file,line,problem\n"


def test_json_top_level():
    assert DATA["tool"] == "attendance-lab" and DATA["note"] == NOTE
    assert DATA["caveat"] == CAVEAT and set(DATA["rules"]) == set(RULES)
    assert len(DATA["findings"]) == len(AN.findings) and DATA["problems"] == []
    assert DATA["story_lines"] == story_lines(AN)
    assert len(DATA["outreach"]) == len(AN.outreach) and "rate" not in DATA["outreach"][0]


def test_json_suppressed_groups_have_no_counts():
    for g in DATA["groups"]:
        if g["suppressed"]:
            assert g["chronic"] is None and g["chronic_pct"] is None


def test_suppressed_school_shows_no_chronic_count_anywhere():
    an = run([span(f"S1{n:05d}") for n in range(12)] + [span(f"S2{n:05d}", "S2")
                                                         for n in range(9)],
             [m for n in range(3) for m in absent(range(4), student=f"S2{n:05d}", sch="S2")])
    s2 = next(s for s in json.loads(to_json(an))["schools"] if s["school"] == "S2")
    assert s2["suppressed"] and s2["chronic"] is None and s2["tiers"] is None
    assert s2["chronic_pct"] is None
    assert "S2 elementary: 9, suppressed (n < 10)" in to_text(an)
    row = next(r for r in rows(groups_csv(an)) if r["group"] == "S2")
    assert row["chronic"] == "" and row["status"] == "suppressed"


def test_weekday_line_says_highest_only_when_it_is():
    flat = run([span(f"S{n:06d}") for n in range(12)],
               [m for n in range(12) for m in absent((1, 2, 3), student=f"S{n:06d}")])
    line = next(s for s in story_lines(flat) if s.startswith("Absence "))
    assert line.startswith("Absence runs 0% of enrolled days on Mondays") and "highest" not in line
    assert any(s.startswith("Absence is highest on Mondays") for s in story_lines(AN))


def test_json_has_no_floats():
    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        else:
            assert not isinstance(v, float), v

    walk(DATA)


@pytest.mark.parametrize("line", story_lines(AN))
def test_story_lines_in_text_report(line):
    assert f"- {line}" in TEXT


def test_text_report_head():
    assert TEXT.startswith("attendance-lab 0.1.0: ") and NOTE in TEXT and CAVEAT in TEXT
    assert f"Outreach list: {T['outreach']} students" in TEXT
    for q in AN.outreach[:25]:
        assert f"{q['rank']:>4}. {q['student']} {q['school']} grade {q['grade']}" in TEXT
    assert f"{AN.outreach[25]['student']} " not in TEXT.split("Schools (")[0]


def test_wording_is_supportive():
    blob = (TEXT + JSON + outreach_csv(AN) + findings_csv(AN) + groups_csv(AN)).lower()
    for word in PUNITIVE:
        assert word not in blob, word


def test_caveat_rules_out_punishment():
    assert "never a reason to punish" in CAVEAT and "synthetic" in NOTE
    assert "not any state's official calculation" in NOTE


def test_empty_data_reports():
    an = run([], [])
    assert story_lines(an) == [] and "Outreach list: 0 students" in to_text(an)
    json.loads(to_json(an))


def test_small_district_story():
    an = run([span()], absent(range(4)))
    lines = story_lines(an)
    assert lines[0].startswith("1 of 1 students enrolled at least 10 days (100%) have missed "
                               "10% or more")
    assert any("1 group cell" in s for s in lines) is False
    assert any("group cells with fewer than 10 students are suppressed" in s for s in lines)


def test_singular_wording():
    an = run([span()], absent(range(0, 12, 3), "OSS"))
    assert any(s.startswith("For 1 student, at least 50% of days absent") for s in story_lines(an))
