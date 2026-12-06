import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import absent, mark, span, texts

from attendance_lab import __version__
from attendance_lab.cli import main
from attendance_lab.model import FILES
from attendance_lab.policy import POLICY_TOML

ROOT = Path(__file__).resolve().parents[1]
EX = str(ROOT / "examples" / "demo")


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def _folder(tmp_path, spans=None, marks=()):
    for k, text in texts(spans, marks).items():
        (tmp_path / FILES[k]).write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


def test_no_command_is_an_error():
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_rules(capsys):
    assert main(["rules"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 12 and out[0].startswith("AT001  row ") and "AT012  student" in out[-1]


def test_policy_to_stdout_and_file(capsys, tmp_path):
    assert main(["policy"]) == 0 and capsys.readouterr().out == POLICY_TOML
    f = tmp_path / "p.toml"
    assert main(["policy", "-o", str(f)]) == 0 and f.read_text(encoding="utf-8") == POLICY_TOML


def test_demo_inputs_only(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d"), "--inputs-only"]) == 0
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == [
        "attendance.csv", "calendar.csv", "enrollment.csv", "policy.toml", "schools.csv"]
    assert "wrote 5 files" in capsys.readouterr().out


def test_validate_clean_demo(capsys):
    assert main(["validate", EX]) == 0
    assert capsys.readouterr().out == "file,line,problem\n"


def test_validate_lists_problems(tmp_path, capsys):
    folder = _folder(tmp_path, [span(), span("S000002", grade="13")])
    assert main(["validate", folder]) == 1
    assert rows(capsys.readouterr().out) == [
        {"file": "enrollment.csv", "line": "3",
         "problem": "grade: '13' is not a grade K or 1 to 12"}]


def test_check_lists_findings_and_exits_one(tmp_path, capsys):
    folder = _folder(tmp_path, [span()], [mark("2025-09-06")])
    assert main(["check", folder, "--as-of", "2025-10-31"]) == 1
    r = rows(capsys.readouterr().out)
    assert [x["rule"] for x in r] == ["AT001"] and r[0]["scope"] == "row"


def test_check_with_rule_filter(capsys):
    assert main(["check", EX, "--rule", "at003"]) == 1
    r = rows(capsys.readouterr().out)
    assert len(r) == 4 and {x["rule"] for x in r} == {"AT003"}


def test_check_clean_folder_exits_zero(tmp_path, capsys):
    assert main(["check", _folder(tmp_path, [span()], absent([1])), "--as-of",
                 "2025-10-31"]) == 0
    assert capsys.readouterr().out.count("\n") == 1


def test_unknown_rule(capsys):
    assert main(["check", EX, "--rule", "AT099"]) == 2
    assert "unknown rule" in capsys.readouterr().err


def test_bad_as_of(capsys):
    assert main(["report", EX, "--as-of", "2026-02-30"]) == 2
    assert "--as-of" in capsys.readouterr().err


def test_as_of_earlier_moves_rows_to_at008(capsys):
    assert main(["check", EX, "--as-of", "2026-02-20", "--rule", "AT008"]) == 1
    assert len(rows(capsys.readouterr().out)) > 100


def test_bad_policy_file(capsys, tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[nope]\n", encoding="utf-8")
    assert main(["report", EX, "--policy", str(f)]) == 2
    assert "unknown policy section" in capsys.readouterr().err


def test_folder_policy_is_used(tmp_path, capsys):
    folder = _folder(tmp_path, [span()], absent([1]))
    (tmp_path / "policy.toml").write_text("[policy]\nas_of = '2025-09-30'\n", encoding="utf-8")
    assert main(["report", folder, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["totals"]["as_of"] == "2025-09-30"


def test_missing_folder(capsys, tmp_path):
    assert main(["report", str(tmp_path / "nope")]) == 2
    assert "cannot read schools.csv" in capsys.readouterr().err


def test_missing_column(capsys, tmp_path):
    folder = _folder(tmp_path)
    (tmp_path / "attendance.csv").write_text("student_id,date\n", encoding="utf-8")
    assert main(["outreach", folder]) == 2
    assert "missing column school" in capsys.readouterr().err


@pytest.mark.parametrize("support", ["intensive", "early outreach", "universal"])
def test_outreach_support_filter(capsys, support):
    assert main(["outreach", EX, "--support", support]) == 0
    r = rows(capsys.readouterr().out)
    assert r and {x["support"] for x in r} == {support}


def test_groups_command(capsys):
    assert main(["groups", EX]) == 0
    out = capsys.readouterr().out
    assert out.startswith("dimension,group,students,chronic,chronic_pct,status\n")
    assert "suppressed" in out


def test_report_to_file(tmp_path):
    out = tmp_path / "r.json"
    assert main(["report", EX, "--format", "json", "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["tool"] == "attendance-lab"


def test_policy_changes_the_numbers(capsys, tmp_path):
    f = tmp_path / "p.toml"
    f.write_text(POLICY_TOML.replace("threshold_pct = 10", "threshold_pct = 15"),
                 encoding="utf-8")
    assert main(["report", EX, "--policy", str(f), "--format", "json"]) == 0
    stricter = json.loads(capsys.readouterr().out)["totals"]["chronic"]
    assert main(["report", EX, "--format", "json"]) == 0
    assert stricter < json.loads(capsys.readouterr().out)["totals"]["chronic"]


def test_module_entry_point():
    r = subprocess.run([sys.executable, "-m", "attendance_lab", "rules"], capture_output=True,
                       text=True, check=False, cwd=ROOT)
    assert r.returncode == 0 and "AT012" in r.stdout
