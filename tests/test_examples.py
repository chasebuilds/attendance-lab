"""The committed examples are exactly what the generator writes, byte for byte."""

import csv
import json
from pathlib import Path

import pytest

from attendance_lab.cli import main
from attendance_lab.demo import PLANTED

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())


def test_expected_files_are_committed():
    assert COMMITTED == ["attendance.csv", "calendar.csv", "enrollment.csv", "out/findings.csv",
                         "out/groups.csv", "out/outreach.csv", "out/report.html",
                         "out/report.json", "out/report.txt", "policy.toml", "schools.csv"]


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_no_carriage_returns_in_committed_files(name):
    assert b"\r" not in (EX / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_files_end_with_newline(name):
    assert (EX / name).read_bytes().endswith(b"\n")


def test_docs_report_is_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == (
        EX / "out" / "report.html").read_bytes()


def test_report_json_matches_planted():
    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["findings"] == sum(PLANTED.values())
    assert {r: v["count"] for r, v in data["rules"].items()} == PLANTED
    assert data["tool"] == "attendance-lab" and "synthetic" in data["note"]


def test_findings_csv_lists_every_finding():
    with (EX / "out" / "findings.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == sum(PLANTED.values())
    assert {r["rule"] for r in rows} == {f"AT{n:03d}" for n in range(1, 13)}


def test_gitattributes_forces_lf():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in attrs and "*.png binary" in attrs
    assert "*.csv text eol=lf" in attrs


def test_policy_example_is_the_built_in_policy():
    from attendance_lab.policy import POLICY_TOML

    assert (EX / "policy.toml").read_text(encoding="utf-8") == POLICY_TOML


def test_attendance_file_stays_small():
    assert (EX / "attendance.csv").stat().st_size < 5_000_000


def test_check_on_committed_inputs_matches(capsys):
    assert main(["check", str(EX)]) == 1
    assert capsys.readouterr().out == (EX / "out" / "findings.csv").read_text(encoding="utf-8")


@pytest.mark.parametrize("cmd,name", [(["outreach"], "outreach.csv"), (["groups"], "groups.csv"),
                                      (["report"], "report.txt"),
                                      (["report", "--format", "json"], "report.json"),
                                      (["report", "--format", "html"], "report.html")])
def test_commands_on_committed_inputs_match(capsys, cmd, name):
    assert main([cmd[0], str(EX), *cmd[1:]]) == 0
    assert capsys.readouterr().out == (EX / "out" / name).read_text(encoding="utf-8")
