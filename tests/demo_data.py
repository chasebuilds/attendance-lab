"""The demo, generated and analyzed once and shared by the test modules that need it."""

import csv
import io
from collections import Counter

from attendance_lab.analysis import analyze
from attendance_lab.demo import demo_inputs
from attendance_lab.loader import load_text
from attendance_lab.policy import default_policy

POLICY = default_policy()
INPUTS = demo_inputs()
DS = load_text(INPUTS, POLICY.as_of)
AN = analyze(DS, POLICY)
COUNTS = Counter(f.rule for f in AN.findings)
T = AN.totals


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


SCHOOLS = rows(INPUTS["schools"])
CALENDAR = rows(INPUTS["calendar"])
ENROLL = rows(INPUTS["enrollment"])
ATTEND = rows(INPUTS["attendance"])
RATED = [s for s in AN.students if s.rated]
