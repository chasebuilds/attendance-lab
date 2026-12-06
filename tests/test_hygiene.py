"""Repo hygiene: no em dash, no local paths, synthetic-looking data, packaging metadata, and
wording that talks about absence and support rather than labels for students."""

import csv
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}
TEXT_EXT = {".py", ".md", ".toml", ".csv", ".json", ".txt", ".html", ".yml", ".yaml", ".cfg",
            ".gitignore", ".gitattributes", ""}
EM_DASH = chr(0x2014)
LOCAL_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|[\\/](Users|home)[\\/]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Built from pieces so the words never appear in the repository as written.
PUNITIVE = ("tru" + "ant", "tru" + "ancy", "delin" + "quen", "bad stu" + "dent",
            "problem stu" + "dent", "la" + "zy", "offen" + "der", "habi" + "tual",
            "skip" + "ping school", "cul" + "prit", "lazi" + "ness", "absen" + "tees",
            "slack" + "er", "unmoti" + "vated", "irrespon" + "sib", "frequent fl" + "yer",
            "deadb" + "eat")
SKELETON = ("phar" + "m", "diver" + "sion", "supply" + "_par", "supply" + "-par", "PD0" + "01",
            "cabi" + "net", "witn" + "ess", "with" + "drawal")


def text_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS or part.endswith(".egg-info")
                                  for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix in TEXT_EXT or p.name in {"LICENSE", ".gitignore", ".gitattributes"}:
            out.append(p)
    return sorted(out)


FILES = text_files()
PUBLIC = [p for p in FILES
          if p.relative_to(ROOT).parts[0] in ("docs", "examples") or p.name == "README.md"]
SRC = sorted((ROOT / "src" / "attendance_lab").glob("*.py"))
WORDING = [ROOT / "README.md", *[p for p in PUBLIC if p.suffix in (".html", ".txt", ".json",
                                                                    ".csv", ".toml")], *SRC]


def ids(p):
    return p.relative_to(ROOT).as_posix()


def test_found_text_files():
    names = {p.name for p in FILES}
    assert {"README.md", "pyproject.toml", "LICENSE", "ci.yml", "schools.csv", "calendar.csv",
            "enrollment.csv", "attendance.csv", "policy.toml", "findings.csv", "outreach.csv",
            "groups.csv", "report.html", "report.json", "report.txt",
            "example-report.html"} <= names


@pytest.mark.parametrize("path", FILES, ids=ids)
def test_no_em_dash(path):
    assert EM_DASH not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", FILES, ids=ids)
def test_unix_line_endings(path):
    assert b"\r" not in path.read_bytes()


@pytest.mark.parametrize("path", FILES, ids=ids)
def test_no_email_addresses(path):
    assert not EMAIL.search(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", PUBLIC + SRC, ids=ids)
def test_no_local_paths(path):
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", FILES, ids=ids)
def test_no_leftover_skeleton_words(path):
    text = path.read_text(encoding="utf-8").lower()
    for word in SKELETON:
        assert word.lower() not in text, word


def test_local_path_regex_works():
    assert LOCAL_PATH.search("C:" + chr(92) + "x") and LOCAL_PATH.search("d:/x")
    assert LOCAL_PATH.search("/" + "home" + "/x")
    assert not LOCAL_PATH.search("https://github.com/chasebuilds/attendance-lab")
    assert not LOCAL_PATH.search("AT003: duplicate student-day")


def test_email_regex_works():
    assert EMAIL.search("someone" + "@" + "example.org")
    assert not EMAIL.search("S000123+S000456")


@pytest.mark.parametrize("path", WORDING, ids=ids)
def test_no_punitive_labels(path):
    text = path.read_text(encoding="utf-8").lower()
    for word in PUNITIVE:
        assert word not in text, word


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_no_builtin_hash_or_global_seed(path):
    text = path.read_text(encoding="utf-8")
    assert "hash" + "(" not in text and "random.seed(" not in text


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_stdlib_only_imports(path):
    allowed = set(sys.stdlib_module_names) | {"attendance_lab", "__future__"}
    for m in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", path.read_text(
            encoding="utf-8"), re.M):
        assert m.group(1) in allowed, m.group(1)


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_is_typed_with_future_annotations(path):
    if path.name in ("__init__.py", "__main__.py"):
        pytest.skip("no annotations here")
    assert "from __future__ import annotations" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_has_a_docstring_or_is_tiny(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith('"""') or len(text) < 100


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_no_float_conversion_in_logic(path):
    """Rates rest on integers and fractions; floats appear only to place SVG marks and in the
    generator's random draws."""
    if path.name in ("html_report.py", "demo.py"):
        pytest.skip("chart coordinates and random draws")
    text = path.read_text(encoding="utf-8")
    assert "float(" not in text and "import math" not in text


def test_generator_uses_an_explicit_seeded_random_and_no_libm():
    text = (ROOT / "src" / "attendance_lab" / "demo.py").read_text(encoding="utf-8")
    assert "random.Random(seed)" in text
    for s in ("import time", "datetime.now", "today(", "import math", "gauss(", "expovariate"):
        assert s not in text, s


def test_outputs_are_written_with_lf():
    for name in ("demo.py", "cli.py"):
        text = (ROOT / "src" / "attendance_lab" / name).read_text(encoding="utf-8")
        assert 'newline="\\n"' in text


def _rows(name):
    with (ROOT / "examples" / "demo" / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_demo_students_are_ids_only():
    assert all(re.fullmatch(r"S\d{6}", r["student_id"]) for r in _rows("enrollment.csv"))
    assert all(re.fullmatch(r"S\d{6}", r["student_id"]) for r in _rows("attendance.csv"))


def test_demo_schools_are_generic_ids():
    for r in _rows("schools.csv"):
        assert re.fullmatch(r"(ES|MS|HS|AP)-[A-C]", r["school"])
        assert r["level"] in ("elementary", "middle", "high", "alternative")


def test_demo_has_no_identifying_columns():
    for name in ("schools.csv", "calendar.csv", "enrollment.csv", "attendance.csv"):
        head = (ROOT / "examples" / "demo" / name).read_text(encoding="utf-8").splitlines()[0]
        cols = head.lower().split(",")
        for word in ("name", "dob", "birth", "address", "phone", "email", "ssn", "race",
                     "ethnic", "gender", "sex", "parent", "guardian", "district"):
            assert not any(word in c for c in cols), (name, word)


def test_readme_says_synthetic_plainly():
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert "All data in this repository is synthetic" in text
    for s in ("no real district, school or student", "modeled on common chronic-absence "
              "definitions", "not a state-reporting or compliance tool",
              "Support and outreach, never punishment", "suppressed for privacy"):
        assert s.lower() in text.lower(), s


@pytest.fixture(scope="module")
def pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_pyproject_script_and_python(pyproject):
    assert pyproject["project"]["scripts"]["attendance-lab"] == "attendance_lab.cli:main"
    assert pyproject["project"]["requires-python"] == ">=3.11"
    assert pyproject["project"]["dependencies"] == []
    assert pyproject["build-system"]["build-backend"] == "setuptools.build_meta"


def test_pyproject_identity_matches_this_domain(pyproject):
    proj = pyproject["project"]
    assert proj["authors"] == [{"name": "chasebuilds"}] and proj["name"] == "attendance-lab"
    assert proj["urls"]["Homepage"] == "https://github.com/chasebuilds/attendance-lab"
    about = " ".join([proj["description"], *proj["keywords"]]).lower()
    for w in ("attendance", "chronic", "k-12", "synthetic", "early warning", "suppression",
              "outreach", "not punishment"):
        assert w in about, w
    for w in ("diver" + "sion", "dispens", "controlled", "par-level", "supply", "inventory",
              "cabi" + "net", "hospital", "phar" + "macy"):
        assert w not in about, w


def test_pyproject_keywords(pyproject):
    kw = pyproject["project"]["keywords"]
    assert {"attendance", "chronic-absence", "early-warning", "k-12"} <= set(kw)


def test_pytest_and_ruff_config(pyproject):
    assert pyproject["tool"]["pytest"]["ini_options"]["pythonpath"] == ["src"]
    assert {"build", "dist"} <= set(pyproject["tool"]["ruff"]["extend-exclude"])


def test_license_text():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License") and "Copyright (c) 2026 chasebuilds" in text


def test_ci_workflow():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for s in ("ubuntu-latest", "windows-latest", '"3.11"', '"3.14"', "actions/checkout@v7",
              "actions/setup-python@v7", "contents: read", "ruff check .", "pytest"):
        assert s in ci, s


def test_gitignore_covers_caches():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for s in (".venv/", "__pycache__/", ".pytest_cache/", ".ruff_cache/", "*.egg-info/"):
        assert s in text


def test_version_matches(pyproject):
    from attendance_lab import __version__

    assert pyproject["project"]["version"] == __version__


def test_all_source_modules_present():
    assert {p.name for p in SRC} == {
        "__init__.py", "__main__.py", "_style.py", "analysis.py", "cli.py", "dates.py",
        "demo.py", "html_report.py", "loader.py", "model.py", "policy.py", "reports.py",
        "rules.py", "stats.py"}


def test_readme_urls_are_allowlisted():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", text):
        assert url.startswith(("https://github.com/chasebuilds/", "https://img.shields.io/",
                               "https://chasebuilds.github.io/")), url


@pytest.mark.parametrize("path", PUBLIC, ids=ids)
def test_public_file_urls_are_allowlisted(path):
    for url in re.findall(r"https?://[^\s)\]>\"'`<]+", path.read_text(encoding="utf-8")):
        assert url.startswith(("https://github.com/chasebuilds/", "https://img.shields.io/",
                               "https://chasebuilds.github.io/", "http://www.w3.org/2000/svg"
                               )), url


@pytest.mark.parametrize("path", FILES, ids=ids)
def test_no_long_hex_or_base64_blobs(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        text = re.sub(r"#[0-9a-fA-F]{3,8}", "", text)
    assert not re.search(r"\b[0-9a-fA-F]{32,}\b", text)
    assert not re.search(r"[A-Za-z0-9+/]{40,}={0,2}", text.replace("-", " ").replace("_", " "))
