# attendance-lab

[![ci](https://github.com/chasebuilds/attendance-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/attendance-lab/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

Chronic absence and early warning from synthetic K-12 daily attendance, modeled on common
chronic-absence definitions. It reads enrollment spans, daily attendance, the school
calendar and a policy file. It counts each student's days enrolled and days absent (only
days they were enrolled, per enrollment span, with half days weighted), rates students,
schools, grades and groups, and suppresses small cells for privacy. It looks for early-warning
signals (rising absence, on pace to cross 10% by year end, Monday and Friday patterns,
streaks, absences that are mostly suspensions) and for students who are recovering. Twelve
data-quality rules `AT001` to `AT012` find records to fix before the numbers can be trusted.
The outreach list ranks students by tier and trend with every reason written out, never a
single opaque score. Output is text, JSON, CSV (findings, outreach list, group rates) and a
single-file HTML report with inline SVG charts, tabs, and light and dark themes.

**Who it's for:** district and school attendance teams, counselors, family liaisons and
data staff who already have enrollment, attendance and calendar exports and want to know who
to reach out to first, why, and where the data needs fixing.

**All data in this repository is synthetic.** The demo comes from a seeded generator in the
repo and describes no real district, school or student. Schools are ids only (`ES-A`, `MS-A`,
`HS-A`, `AP-A` and so on), students are `S` plus six digits (`S000123`), and the group flags
(multilingual learner, IEP, low income) are random synthetic attributes. There are no names,
birth dates, addresses or demographic fields anywhere.

**Support and outreach, never punishment.** Chronic absence is a reason to reach out, not a
label for a student. Absences come from illness, transportation, housing, caregiving and how
safe and welcome school feels, and the suggested supports are the tiered ones commonly
described for attendance work (universal, early outreach, intensive), never discipline. The
tool is modeled on common chronic-absence definitions (missing 10% or more of the days
enrolled, every kind of absence counted), but it is not a state-reporting or compliance tool
and its numbers do not claim to match any state's official calculation. Every threshold in
`policy.toml` is an illustrative example: set them with your own district staff.

![Overview of the attendance-lab report, light theme](docs/overview-light.png)

![Patterns tab with day-of-week and month absence rates, dark theme](docs/patterns-dark.png)

[Live example report](https://chasebuilds.github.io/attendance-lab/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (`examples/demo/`, 2462 students in 6 schools, 122 of 181 school days, 2025-08-18 to 2026-02-27).

- How clean is the data? 28,297 attendance rows (28,270 counted) and 2,568 enrollment spans, with 0 unreadable rows and 46 data-quality findings. Every rule fires exactly the number of times the generator planted it, and nothing else fires.
- How many students are chronically absent? 552 of 2459 students enrolled at least 10 days (22.4%) have missed 10% or more of the days they were enrolled, over the first 122 school days through 2026-02-27; 81 of them have missed 20% or more.
- Which schools? AP-A (alternative) has the highest chronic absence rate, 44.7%, and ES-B (elementary) the lowest, 13.8%. A school's rate counts students enrolled there at least 10 days, on their days at that school only.
- Which grades? By grade, chronic absence runs from 14.8% in grade 5 to 33.9% in grade 12.
- Which days? Absence is highest on Mondays (8.3% of enrolled days) and Fridays (8.7%), against 5.2% from Tuesday to Thursday.
- Which months? Feb 2026 has the highest absence rate of any month so far (7.6%) and Aug 2025 the lowest (5.6%).
- Who is heading the wrong way? Early warning: 116 students below 10% today are on pace to cross it by the last day of the calendar, and 252 students missed 10% or more of their last 20 school days, at least 10 points above their rate before (127 of them not chronic yet).
- Who is getting better? 165 students who missed 10% or more of their first 30 school days have been below 10% over the last 20: improvement worth noticing and keeping.
- Is it only unexcused absence? For chronically absent students, 52% of days absent were excused and 46% unexcused, so counting only unexcused absences would miss much of the problem.
- When is it something else? For 13 students, at least 50% of days absent were out-of-school suspensions. That calls for a separate conversation about discipline practice, not attendance outreach alone.
- Where are the gaps? Students flagged low income are chronically absent at 28.6%, against 17.5% for other students. The flags are synthetic; in real data a gap like this points to barriers to remove (transportation, health care, housing), not to the students.
- What is hidden? 1 group cell with fewer than 10 students is suppressed for privacy, as public attendance reports do.
- Who first? The outreach list has 1269 students: 81 intensive, 615 early outreach and 573 universal, each with its reasons.

- Stdlib only at runtime (Python 3.11+). No dependencies. Attendance is counted in whole
  units of 1/200 of a day and rates are exact fractions, so every number is the same on every
  platform.
- 1,100+ tests (the suite collects at least 1,100), ruff clean. See [Tests](#tests) for an honest
  breakdown.
- Everything is deterministic: the generator is seeded with `random.Random(int)` and uses
  only exact float arithmetic, and the committed demo outputs are regenerated byte for byte by
  a test.
- Related: [survey-stats](https://github.com/chasebuilds/survey-stats) (survey crosstabs) and [cohort-lab](https://github.com/chasebuilds/cohort-lab) (retention
  cohorts), built the same way.

## Quick start

```text
pip install -e ".[dev]"
attendance-lab demo examples/demo
attendance-lab validate examples/demo
attendance-lab check examples/demo
attendance-lab check examples/demo --rule AT003
attendance-lab outreach examples/demo --support intensive
attendance-lab groups examples/demo -o groups.csv
attendance-lab report examples/demo
attendance-lab report examples/demo --format html -o report.html
attendance-lab policy -o my-policy.toml
attendance-lab report my-exports --policy my-policy.toml --as-of 2026-03-31
attendance-lab rules
```

Every data command takes one folder holding `schools.csv`, `calendar.csv`, `enrollment.csv`
and `attendance.csv`. The policy is `--policy`, else `policy.toml` in that folder, else the
built-in example. `validate` exits 1 when any row cannot be read; `check` exits 1 when there
is any data-quality finding. `--as-of` sets the last day of the data: attendance after it is
`AT008`, days after it are not counted yet, and the early-warning projection runs from it to
the last day in the calendar. Without an as-of date the latest attendance date is used.

## Input

`schools.csv`, one row per school: `school, level, low_grade, high_grade` (grades `K` and `1`
to `12`). `calendar.csv`, one row per instructional day: `school, date, day_type, minutes`,
where `day_type` is `full` or `half` and `minutes` is that day's instructional minutes. A date
that is not in a school's calendar is not a school day there. `enrollment.csv`, one row per
enrollment span: `student_id, school, grade, entry_date, exit_date, multilingual_learner, iep,
low_income`; `exit_date` is the last day enrolled and blank while still enrolled, and the
three flags are `Y` or `N`. `attendance.csv`, by exception: `student_id, school, date, code,
minutes_missed`. A school day with no row is a day present, as in many student information
systems. The code is one of:

| Code | Meaning | Counts as |
| --- | --- | --- |
| P | present | present |
| AE | absent, excused | absent |
| AU | absent, unexcused | absent |
| T | tardy (partial day) | half a day absent if `minutes_missed` is at least `partial_absent_pct` of the day |
| ED | early dismissal (partial day) | same as T |
| ISS | in-school suspension | present by default (`in_school_suspension_absent`) |
| OSS | out-of-school suspension | absent |

A file with a missing column stops the run. A row that cannot be read (a blank required
field, an unreadable date or grade, an unknown school, a flag that is not Y or N, a duplicate
calendar day) is listed by `validate` and left out. Rows that can be read but do not fit
together are the data-quality rules below.

## Method

**Days enrolled and absent.** For each student, every enrollment span kept after the
data-quality rules contributes the instructional days of its school between entry and exit
(both inclusive), up to the as-of date. A mid-year transfer counts at each school on its own
days, so nothing is double counted and nothing between spans is charged. A half day weighs
`half_day_weight_pct` (50) of a full day for days enrolled and days absent alike. Every kind
of absence counts: excused, unexcused and out-of-school suspension. A tardy or early dismissal
missing at least `partial_absent_pct` (50) of the day's minutes is half a day absent. To keep
every sum exact, attendance is counted in units of 1/200 of a day.

**Chronic absence and tiers.** A student needs at least `min_enrolled_days` (10) days to be
rated. Rate = days absent / days enrolled. Chronically absent means a rate of at least
`threshold_pct` (10). The commonly used tiers: satisfactory below `at_risk_pct` (5), at risk
from 5 to 10, moderate chronic from 10 to `severe_pct` (20), severe chronic from 20.

**Schools and groups.** A school's rate is the share of students enrolled there at least 10
days, on their days at that school, who are chronically absent there. District, grade band,
grade, flag and school-by-grade rates use each student's latest span. A cell with fewer than
`min_cell` (10) students is suppressed for privacy: no rate and no count of chronically
absent students.

**Early-warning signals.** The recent window is the last `recent_days` (20) school days a
student was enrolled; the early window the first `early_days` (30). Rising: recent rate at
least 10% and at least `trend_points` (10) points above the rate before, with a full window
before. On pace to cross: below 10% now, and the projection is at or above it:

```text
projected = (days absent + recent rate x days left) / (days enrolled + days left)
```

where days left are the calendar days after the as-of date at the student's current school
(none for a student who has left). Recovering: at least 50 school days enrolled (the early and
recent windows do not overlap), early rate at least 10%, recent rate below 10% and at least
10 points lower. Monday and Friday: at least `monfri_min_absences` (5) days with
an absence and at least `monfri_share_pct` (70) of them on a Monday or Friday. Streak: at least
`streak_days` (5) consecutive school days fully absent. Mostly suspensions: at least
`suspension_min_days` (3) suspension days making up at least `suspension_share_pct` (50) of days
absent, flagged for a separate conversation about discipline practice.

**Outreach list.** Every rated student who is at risk or worse, or rising, or on pace to
cross. Suggested support, as commonly described in tiered attendance work: intensive for
severe chronic absence; early outreach for moderate chronic absence or an at-risk student
who is rising or on pace to cross; universal for the rest. Ranked by support, then tier,
then a rising or projected trend first, then rate, then student id. Each entry lists its
reasons in words. Because at risk (5 to 10%) is included, the list is long: about half of
rated students in the demo. The 573 universal entries need no individual case; they are
listed so staff can watch for a change while school-wide supports reach every student. Start
with intensive and early outreach.

**One finding per row or span.** Row rules apply in a fixed order, the first that applies
wins: `AT008`, `AT001`, `AT002`, `AT005`, `AT003`, `AT006`, `AT011`; span rules `AT010`,
`AT007`, `AT004`, `AT009`. `AT012` gives one finding per student.

## Rules

| Rule | Scope | What it flags | Effect |
| --- | --- | --- | --- |
| AT001 | row | Attendance on a non-instructional day | row left out |
| AT002 | row | Attendance outside enrollment at that school (spans left out by AT004, AT007 or AT010 do not count) | row left out |
| AT003 | row | Duplicate student-day (the first row is kept) | row left out |
| AT004 | span | Overlapping enrollment spans for one student | later span left out |
| AT005 | row | Unknown attendance code | row left out |
| AT006 | row | Partial-day minutes longer than the school day | row left out |
| AT007 | span | Enrollment with zero instructional days | span left out |
| AT008 | row | Attendance dated after the as-of date | row left out |
| AT009 | span | Grade outside the school's grades | kept, check the grade |
| AT010 | span | Exit before entry | span left out |
| AT011 | row | Minutes do not fit the code (partial with none, full-day with some) | kept, minutes ignored (a partial day with none counts as present) |
| AT012 | student | Group flags change between spans | kept, latest span's flags used |

## Honesty and limits

- **Not an official number.** States differ on who counts, the minimum days enrolled, how
  partial days and suspensions count, and when a student is attributed to a school. This
  tool follows one common pattern and says so; it is not a state-reporting or compliance tool.
- **Suppression is minimal.** Cells under the minimum size are suppressed, but real reports
  often also suppress when all or none of a cell is chronically absent, and apply
  complementary suppression so a hidden cell cannot be worked out from totals. This does not.
- **Projections are a straight line.** "On pace to cross" assumes the last 20 days continue to
  the end of the calendar. Winter illness, a family move or one good month all break that.
- **Signals are reasons to ask, not answers.** A Monday and Friday pattern can be a custody
  schedule; a streak is usually an illness; recent absence can be a family emergency.
- **What is not modeled:** period-level attendance, virtual or independent study days, the
  reasons behind excused absences, students in more than one program at once, and any
  outcome of outreach. Every input is taken at face value.
- **The demo is planted.** The generator plants an exact count for each data-quality rule on
  top of baseline attendance with deliberate patterns (higher on Mondays, Fridays and in
  winter, higher in the upper grades, some rising and some recovering students). It shows
  how each pattern looks, not how often it happens in a real district.
- **Thresholds are examples.** The numbers in `policy.toml` are illustrative.

## Tests

1,100+ tests (the suite collects at least 1,100), ruff clean. An honest breakdown: about 370 are
the same hygiene check repeated per file (em dash, line endings, emails, local paths,
leftover words, wording, URLs, blobs, stdlib imports), 205 are one consistency check
repeated per demo finding, school, group cell or outreach entry, and 33 compare each committed
demo file with a fresh run (bytes, line endings, final newline). The remaining 560 or so are
distinct unit, loader, policy, rule-boundary, counting, signal, generator, report, HTML, CLI
and README tests, so the total overstates the number of distinct behaviors tested.

## Development

```text
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # on Windows: .venv\Scripts\pip
ruff check .
python -m pytest
```

The demo is regenerated byte for byte by `attendance-lab demo examples/demo`; a test
compares it with the committed files, and `docs/example-report.html` is the same file as
`examples/demo/out/report.html`.
