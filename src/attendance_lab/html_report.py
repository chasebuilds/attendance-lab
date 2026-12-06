"""Self-contained HTML report: inline SVG charts, tabs, light and dark, no external assets."""

from __future__ import annotations

import math
from fractions import Fraction
from html import escape
from typing import Any

from attendance_lab import __version__
from attendance_lab._style import CSS as BASE_CSS
from attendance_lab.analysis import SIGNAL_NAMES, SIGNALS, SUPPORTS, TIERS, Analysis, days
from attendance_lab.model import CODES
from attendance_lab.reports import CAVEAT, NOTE, story_lines
from attendance_lab.rules import ROW_PRECEDENCE, RULES, SPAN_PRECEDENCE
from attendance_lab.stats import pct, show

TABS = (("overview", "Overview"), ("outreach", "Outreach"), ("groups", "Schools and groups"),
        ("patterns", "Patterns"), ("signals", "Early warning"), ("quality", "Data quality"),
        ("method", "Method"))
TIER_CLASS = {"severe chronic": 4, "moderate chronic": 0, "at risk": 3, "satisfactory": 2}
SUPPORT_CLASS = {"intensive": 4, "early outreach": 3, "universal": 1}
SCOPE_CLASS = {"row": 1, "span": 3, "student": 5}
OUTREACH_SHOWN = 150
SIGNAL_SHOWN = 25

EXTRA_CSS = """
.callout{border-left:4px solid var(--accent);padding:8px 14px;margin:0 0 10px;font-size:14px}
.illus{border:1px dashed var(--warn);border-radius:14px;padding:8px 14px;margin:0 0 12px;
font-size:13px}
.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
@media (max-width:640px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
@media (max-width:860px){.two{grid-template-columns:minmax(0,1fr)}}
.act{display:inline-block;padding:1px 9px;border-radius:999px;font-size:11px;font-weight:600;
color:#fff;white-space:nowrap}
.act.a4{background:var(--bad)}.act.a3{background:var(--warn);color:#2b1d16}
.act.a1{background:var(--blue)}.act.a5{background:var(--muted)}.act.a2{background:var(--ok)}
.act.a0{background:var(--accent)}
td.notes{font-size:12px;color:var(--muted);min-width:320px;text-align:left;white-space:normal}
td.notes div{margin:0 0 3px}
td:first-child{white-space:nowrap}
h3{font-size:14px;margin:0 0 6px}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=%TABS%;
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a){a.classList.toggle('on',x===id);
if(x===id)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(location.hash.slice(1));window.scrollTo(0,0);
setTimeout(function(){window.scrollTo(0,0);},0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
function rows(sel,table){document.querySelectorAll(sel+' button').forEach(function(b){
b.addEventListener('click',function(){var k=b.getAttribute('data-k');
document.querySelectorAll(sel+' button').forEach(function(x){x.classList.toggle('on',x===b);
x.setAttribute('aria-pressed',x===b?'true':'false');});
document.querySelectorAll(table+' tbody tr').forEach(function(tr){
tr.hidden=!(k==='all'||tr.getAttribute('data-g').split(' ').indexOf(k)>=0);});});});}
rows('#sfilter','#outreachtable');
rows('#rfilter','#findingtable');
})();
""".replace("%TABS%", "[" + ",".join(f"'{k}'" for k, _ in TABS) + "]")


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _g(v: float) -> str:
    return f"{v:,.1f}".rstrip("0").rstrip(".") if abs(v) >= 1000 else f"{v:g}"


def _p(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".") + "%"


def _tile(k: str, v: str, hi: bool = False) -> str:
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div></div>')


def _table(headers: list[str], rows: list[list[Any]], left: int = 1,
           keys: list[str] | None = None, table_id: str = "", raw: set[int] | None = None,
           notes: int | None = None) -> str:
    """A table in its own horizontal scroller. Cells in columns listed in raw are already
    HTML; the notes column wraps."""
    def cls(i: int) -> str:
        return "notes" if i == notes else "" if i < left else "n"

    head = "".join(f'<th class="{"" if i < left or i == notes else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = []
    for k, r in enumerate(rows):
        cells = "".join(f'<td class="{cls(i)}">{c if raw and i in raw else _e(c)}</td>'
                        for i, c in enumerate(r))
        attr = f' data-g="{_e(keys[k])}"' if keys else ""
        body.append(f"<tr{attr}>{cells}</tr>")
    tid = f' id="{table_id}"' if table_id else ""
    return (f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _svg(w: int, h: int, aria: str, body: str) -> str:
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
            f'xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def _scrolled(w: int, svg: str) -> str:
    """A chart in its own horizontal scroller, so a phone scrolls it instead of shrinking its
    text below legibility."""
    return f'<div class="scroll"><div style="min-width:{w * 4 // 5}px">{svg}</div></div>'


def _none() -> str:
    return '<p class="note">Nothing to show.</p>'


def _legend(items: list[tuple[int, str]]) -> str:
    return '<div class="legend">' + "".join(
        f'<span><span class="sw b{c}"></span>{_e(n)}</span>' for c, n in items) + "</div>"


def nice_ticks(top: float, n: int = 4) -> list[float]:
    """Round tick values from 0 to at least top, about n steps of 1, 2 or 5 times a power of 10."""
    if top <= 0:
        return [0.0, 1.0]
    raw = top / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    return [step * i for i in range(math.ceil(top / step - 1e-9) + 1)]


def hbar(items: list[tuple[str, float, int]], aria: str, left: int = 170, fmt_v: Any = None,
         w: int = 560, ref: tuple[float, str] | None = None) -> str:
    """Horizontal bars from zero, each (label, value, color), with an optional dashed
    reference line (value, label)."""
    if not items or max(abs(v) for _, v, _ in items) == 0:
        return _none()
    show_v = fmt_v or _g
    right, row, pad = 84, 24, 18 if ref else 0
    top = max([abs(v) for _, v, _ in items] + [ref[0] if ref else 0]) * 1.05
    sc = (w - left - right) / top
    p = []
    for i, (label, v, c) in enumerate(items):
        y = pad + 4 + row * i
        bw = abs(v) * sc
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 15}" text-anchor="end">'
                 f'{_e(label)}</text><rect class="bar b{c}" x="{left}" y="{y + 3}" '
                 f'width="{max(bw, 1.5):.1f}" height="{row - 8}" rx="4"><title>{_e(label)}: '
                 f'{_e(show_v(v))}</title></rect><text x="{left + bw + 6:.1f}" y="{y + 15}">'
                 f'{_e(show_v(v))}</text>')
    h = pad + 8 + row * len(items)
    if ref:
        x = left + ref[0] * sc
        p.append(f'<line class="tgt" x1="{x:.1f}" x2="{x:.1f}" y1="{pad - 2}" y2="{h - 2}"/>'
                 f'<text class="muted" x="{x + 4:.1f}" y="{pad - 5}">{_e(ref[1])}</text>')
    return _scrolled(w, _svg(w, h, aria, "".join(p)))


def columns(values: list[tuple[str, float, str]], aria: str, fmt_v: Any = None) -> str:
    """Vertical bars, one per label. Each value is (label, value, css class)."""
    if not values or max(v for _, v, _ in values) <= 0:
        return _none()
    show_v = fmt_v or _g
    w, h, left, bottom, pad = 560, 200, 12, 24, 18
    plot = h - bottom - pad
    top = max(v for _, v, _ in values) * 1.12
    step = (w - left - 8) / len(values)
    p = [f'<line class="axis" x1="{left}" x2="{w - 8}" y1="{pad + plot}" y2="{pad + plot}"/>']
    for i, (label, v, cls) in enumerate(values):
        x = left + i * step
        bh = plot * max(v, 0) / top
        p.append(f'<text class="muted" x="{x + step / 2:.1f}" y="{h - 8}" '
                 f'text-anchor="middle">{_e(label)}</text><rect class="{cls}" '
                 f'x="{x + 6:.1f}" y="{pad + plot - bh:.1f}" width="{max(step - 12, 1):.1f}" '
                 f'height="{bh:.1f}" rx="3"><title>{_e(label)}: {_e(show_v(v))}</title></rect>'
                 f'<text x="{x + step / 2:.1f}" y="{pad + plot - bh - 4:.1f}" '
                 f'text-anchor="middle">{_e(show_v(v))}</text>')
    return _scrolled(w, _svg(w, h, aria, "".join(p)))


def _badge(text: str, cls: int) -> str:
    return f'<span class="act a{cls}">{_e(text)}</span>'


def _pct(f: Fraction | None) -> str:
    return "suppressed" if f is None else f"{show(f * 100, 1)}%"


def _f(x: Fraction) -> float:
    return x.numerator / x.denominator


def to_html(an: Analysis) -> str:
    t, pol = an.totals, an.policy
    thr = pol.threshold_pct
    rated = [s for s in an.students if s.rated]
    dist_rate = Fraction(t["chronic"] * 100, t["rated"]) if t["rated"] else Fraction(0)
    district = (_f(dist_rate), f"district {show(dist_rate, 1)}%")
    tiles = "".join([
        _tile("Students rated", f"{t['rated']:,}"),
        _tile("Chronically absent", f"{t['chronic']:,} ({t['chronic_pct']}%)", True),
        _tile("Severe chronic", f"{t['tiers']['severe chronic']:,}", True),
        _tile("Absence rate", f"{t['absence_rate']}%"),
        _tile("Outreach list", f"{t['outreach']:,}", True),
        _tile("On pace to cross", str(t["signals"]["crossing"])),
        _tile("Recovering", str(t["signals"]["recovering"])),
        _tile("Data-quality findings", str(t["findings"]))])
    stories = "".join(f'<p class="callout">{_e(x)}</p>' for x in story_lines(an)) or (
        '<p class="note">Nothing stands out.</p>')
    caveat = f'<p class="illus"><b>Support, not punishment.</b> {_e(CAVEAT)}</p>'
    school_bars = hbar([(f"{s.school} ({s.level})", _f(s.rate) * 100, 1)
                        for s in sorted(an.schools, key=lambda s: (-(s.rate or 0), s.school))
                        if s.rate is not None], "Chronic absence rate by school, percent", 170,
                       _p, ref=district)
    tier_bars = hbar([(k, t["tiers"][k], TIER_CLASS[k]) for k in TIERS],
                     "Rated students by attendance tier", 150) + _legend(
        [(TIER_CLASS[k], k) for k in TIERS])
    sup_bars = hbar([(k, t["supports"][k], SUPPORT_CLASS[k]) for k in SUPPORTS],
                    "Students on the outreach list by suggested support", 150)
    sfilt = '<button class="on" aria-pressed="true" data-k="all">all</button>' + "".join(
        f'<button aria-pressed="false" data-k="{k.replace(" ", "-")}">{k} '
        f'({t["supports"][k]})</button>' for k in SUPPORTS if t["supports"][k])
    shown = an.outreach[:OUTREACH_SHOWN]
    o_rows = [[q["rank"], q["student"], q["school"], q["grade"],
               _badge(q["support"], SUPPORT_CLASS[q["support"]]), q["tier"],
               f"{show(q['rate'] * 100, 1)}%",
               "".join(f"<div>{_e(r)}</div>" for r in q["reasons"])] for q in shown]
    o_table = _table(["#", "Student", "School", "Grade", "Support", "Tier", "Absent",
                      "Reasons"], o_rows, 6, [q["support"].replace(" ", "-") for q in shown],
                     "outreachtable", raw={4, 7}, notes=7)
    sch_rows = [[s.school, s.level, s.students, "-" if s.suppressed else s.chronic,
                 f"suppressed (n < {pol.min_cell})" if s.suppressed else _pct(s.rate),
                 *("-" if s.suppressed else s.tiers[k] for k in TIERS), days(s.absent),
                 days(s.enrolled)] for s in an.schools]
    grade_bars = hbar([(f"grade {g.label}", _f(g.rate) * 100, 1) for g in an.groups
                       if g.dimension == "Grade" and g.rate is not None],
                      "Chronic absence rate by grade, percent", 90, _p,
                      ref=district)
    flag_bars = hbar([(f"{g.dimension}: {g.label}", _f(g.rate) * 100,
                       1 if g.label == "no" else 0) for g in an.groups
                      if g.dimension in ("Multilingual learner", "IEP", "Low income")
                      and g.rate is not None],
                     "Chronic absence rate by synthetic group flag, percent", 200, _p)
    grp_rows = [[g.dimension, g.label, g.students,
                 "-" if g.suppressed else g.chronic,
                 f"suppressed (n < {pol.min_cell})" if g.rate is None else _pct(g.rate)]
                for g in an.groups]
    wd_cols = columns([(d, _f(pct(a, e)), "bar b4" if d in ("Mon", "Fri") else "bar b1")
                       for d, e, a in an.weekdays],
                      "Absence rate by day of the week, percent", _p)
    mo_cols = columns([(m.split()[0], _f(pct(a, e)), "bar b1") for m, e, a in an.months],
                      "Absence rate by month, percent", _p)
    kinds = [("excused", 1), ("unexcused", 0), ("suspension", 4), ("partial", 5)]
    kind_bars = hbar([(k, _f(Fraction(t["kinds"][k])), c) for k, c in kinds],
                     "Days absent by kind, rated students", 110)
    edges = _bin_edges(pol)
    bins = [0] * len(edges)
    for s in rated:
        r = s.rate * 100
        bins[next(i for i, (lo, hi, _) in enumerate(edges) if lo <= r < hi)] += 1
    dist = columns([(lbl, bins[i], f"bar b{TIER_CLASS[_bin_tier(lo, pol)]}")
                    for i, (lo, _, lbl) in enumerate(edges)],
                   "Rated students by absence rate so far") + _legend(
        [(TIER_CLASS[k], k) for k in TIERS])
    sig_bars = hbar([(SIGNAL_NAMES[k], t["signals"][k], 4 if k in ("rising", "crossing")
                      else 2 if k == "recovering" else 5) for k in SIGNALS],
                    "Rated students with each early-warning signal", 190)
    by_id = {s.id: s for s in rated}
    crossing = sorted((s for s in rated if s.signals.get("crossing")),
                      key=lambda s: (-(s.projected or 0), s.id))
    cross_rows = [[s.id, s.school, _pct(s.rate), _pct(s.recent_rate), _pct(s.projected)]
                  for s in crossing[:SIGNAL_SHOWN]]
    recovering = sorted((s for s in rated if s.signals.get("recovering")),
                        key=lambda s: (s.recent_rate - s.early_rate, s.id))
    rec_rows = [[s.id, s.school, _pct(s.early_rate), _pct(s.recent_rate), _pct(s.rate)]
                for s in recovering[:SIGNAL_SHOWN]]
    susp = [q for q in an.outreach if q["conversation"]]
    susp_rows = [[q["student"], q["school"], q["grade"],
                  days(by_id[q["student"]].kinds["suspension"]), q["absent_days"],
                  f"{show(q['rate'] * 100, 1)}%"] for q in susp]
    br = t["by_rule"]
    rule_bars = hbar([(f"{r.id} {r.title}", br[r.id], SCOPE_CLASS[r.scope])
                      for r in RULES.values()], "Data-quality findings by rule", 330,
                     w=1000) + _legend([(1, "attendance rows"), (3, "enrollment spans"),
                                       (5, "students")])
    rfilt = '<button class="on" aria-pressed="true" data-k="all">all</button>' + "".join(
        f'<button aria-pressed="false" data-k="{r}">{r} ({br[r]})</button>'
        for r in RULES if br[r])
    f_rows = [[f.rule, f.student, f.school, f.ref, f.date or "-", f.text]
              for f in an.findings]
    rule_rows = [[r.id, r.scope, r.title, r.definition, r.effect, br[r.id]]
                 for r in RULES.values()]
    code_rows = [[c, name, "absent" if c in ("AE", "AU", "OSS") else
                  ("absent" if pol.iss_absent else "present") if c == "ISS" else
                  f"half day absent if {pol.partial_absent_pct}% or more of the day missed"
                  if c in ("T", "ED") else "present"] for c, name in CODES.items()]
    thr_rows = [["chronic.threshold_pct", f"{thr}%"],
                ["chronic.at_risk_pct / severe_pct", f"{pol.at_risk_pct}% / {pol.severe_pct}%"],
                ["chronic.min_enrolled_days", pol.min_enrolled_days],
                ["days.half_day_weight_pct", f"{pol.half_day_weight_pct}%"],
                ["days.partial_absent_pct", f"{pol.partial_absent_pct}%"],
                ["days.in_school_suspension_absent", str(pol.iss_absent).lower()],
                ["groups.min_cell", pol.min_cell],
                ["signals.recent_days / early_days", f"{pol.recent_days} / {pol.early_days}"],
                ["signals.trend_points", pol.trend_points],
                ["signals.monfri_min_absences / monfri_share_pct",
                 f"{pol.monfri_min_absences} / {pol.monfri_share_pct}%"],
                ["signals.streak_days", pol.streak_days],
                ["signals.suspension_min_days / suspension_share_pct",
                 f"{pol.suspension_min_days} / {pol.suspension_share_pct}%"]]
    none = '<p class="note">None.</p>'
    nav = "".join(f'<a href="#{k}">{v}</a>' for k, v in TABS)
    head = ('<header><div><h1>attendance-lab report</h1><div class="sub">Synthetic district, '
            f'{_e(pol.name)}, {_e(t["first_day"])} to {_e(t["as_of"])}, '
            f'attendance-lab {__version__}</div></div>'
            f'<nav aria-label="Report sections">{nav}<button id="theme" type="button" '
            'aria-label="Switch light or dark theme">Theme</button></nav></header>')
    sections = f"""
<section id="overview"><div class="panel"><h2>Overview</h2><div class="tiles">{tiles}</div>
</div><div class="panel"><h2>What stands out</h2>{stories}{caveat}</div>
<div class="two"><div class="panel"><h2>Chronic absence by school</h2><p class="note">Share of
students enrolled at least {pol.min_enrolled_days} days at the school who missed {thr}% or more
of those days. Dashed line: the district rate.</p>
{school_bars}</div><div class="panel"><h2>Attendance tiers</h2><p class="note">Commonly used
tiers: satisfactory under {pol.at_risk_pct}%, at risk {pol.at_risk_pct} to {thr}%, moderate
chronic {thr} to {pol.severe_pct}%, severe chronic {pol.severe_pct}% or more.</p>{tier_bars}
</div></div></section>
<section id="outreach" hidden><div class="panel"><h2>Outreach list</h2><p class="note">For
attendance teams, counselors and family liaisons. Ranked by suggested support, then tier, then
a rising or projected trend, then absence rate. Each row lists its reasons; there is no hidden
score. Showing the first {len(shown)} of {len(an.outreach)}; outreach.csv has every row. At
risk students are listed too, so the list is long: universal entries need no individual case,
they are there so staff can watch for a change. Start with intensive and early outreach.</p>
{caveat}<div class="filters" id="sfilter">{sfilt}</div>{o_table}</div>
<div class="panel"><h2>Suggested support</h2><p class="note">As commonly described in tiered
attendance support: intensive for severe chronic absence (case management, a home visit, a
plan with the family); early outreach for moderate chronic absence or an at-risk student
trending up (a personal call, a mentor, a check-in routine); universal for the rest
(school-wide welcome, recognition and clear communication). Never discipline.</p>{sup_bars}
</div></section>
<section id="groups" hidden><div class="panel"><h2>Schools</h2><p class="note">A student
who moved schools counts at each school on their own days there, if enrolled at least
{pol.min_enrolled_days} days.</p>{_table(["School", "Level", "Students", "Chronic", "Rate",
*TIERS, "Days absent", "Days enrolled"], sch_rows, 2)}</div>
<div class="two"><div class="panel"><h2>By grade</h2>{grade_bars}</div>
<div class="panel"><h2>By group flag</h2><p class="note">Multilingual learner, IEP and low
income are synthetic attributes here. In real data a gap points to barriers to remove, not to
the students.</p>{flag_bars}</div></div>
<div class="panel"><h2>Every group</h2><p class="note">Cells with fewer than {pol.min_cell}
students are suppressed for privacy, as public reports do: no rate and no count of chronically
absent students.</p>{_table(["Dimension", "Group", "Students", "Chronic", "Rate"], grp_rows,
2)}</div></section>
<section id="patterns" hidden><div class="two"><div class="panel"><h2>Day of the week</h2><p
class="note">Share of enrolled student-days absent on each weekday. Red: Monday and Friday.
</p>{wd_cols}</div><div class="panel"><h2>Month</h2><p class="note">Share of enrolled
student-days absent each month so far.</p>{mo_cols}</div></div>
<div class="two"><div class="panel"><h2>How students are spread</h2><p class="note">Rated
students by absence rate so far; bar colors follow the tiers and every bar is labeled.</p>
{dist}</div><div class="panel"><h2>Kinds of absence</h2><p class="note">Days absent for rated
students. Partial: a tardy or early dismissal that missed {pol.partial_absent_pct}% or more of
the day counts as half a day.</p>{kind_bars}</div></div></section>
<section id="signals" hidden><div class="two"><div class="panel"><h2>Early-warning signals</h2>
<p class="note">Rising: {thr}% or more absent over the last {pol.recent_days} school days and
{pol.trend_points} points above the rate before. On pace to cross: below {thr}% now, projected
at or above it by the last calendar day at the recent pace. Recovering: {thr}% or more over the
first {pol.early_days} school days, below {thr}% and {pol.trend_points} points lower over the
last {pol.recent_days}.</p><p class="note">Monday and Friday: {pol.monfri_min_absences}+
absences, at least {pol.monfri_share_pct}% on those days. Streak: {pol.streak_days}+ school
days absent in a row. Mostly suspensions: {pol.suspension_min_days}+ suspension days and at
least {pol.suspension_share_pct}% of days absent. A signal is a reason to ask, not an
answer.</p></div><div class="panel"><h2>Students with each signal</h2>{sig_bars}</div></div>
<div class="two"><div class="panel"><h2>On pace to cross {thr}%</h2>{_table(["Student",
"School", "Now", f"Last {pol.recent_days}", "Projected"], cross_rows, 2) if cross_rows else none}
</div><div class="panel"><h2>Recovering</h2>{_table(["Student", "School",
f"First {pol.early_days}", f"Last {pol.recent_days}", "So far"], rec_rows, 2)
if rec_rows else none}</div></div>
<div class="panel"><h2>Mostly suspensions</h2><p class="note">At least
{pol.suspension_share_pct}% of these students' days absent are {"suspensions" if pol.iss_absent
else "out-of-school suspensions"}. That is a separate conversation about discipline practice
and alternatives to exclusion, not attendance outreach alone.</p>{_table(["Student", "School",
"Grade", "Suspension days", "Days absent", "Rate"], susp_rows, 3) if susp_rows else none}
</div></section>
<section id="quality" hidden><div class="panel"><h2>Data quality</h2><p class="note">Rules
AT001 to AT012 look for records to fix before the rates can be trusted. Each says what
happened to the row or span. {t['problems']} rows could not be read at all
(see validate).</p>{rule_bars}</div><div class="panel"><h2>Every finding</h2>
<div class="filters" id="rfilter">{rfilt}</div>{_table(["Rule", "Student", "School", "Ref",
"Date", "Detail"], f_rows, 5, [f.rule for f in an.findings], "findingtable", notes=5)}
</div></section>
<section id="method" hidden><div class="panel"><h2>Method</h2>
<p class="illus"><b>Modeled on common chronic-absence definitions.</b> Not a state-reporting or
compliance tool; the numbers are not any state's official calculation. It reads enrollment,
attendance and calendar exports that already exist and lists who to reach out to first, with
reasons.</p><p class="note">A student's rate is days absent divided by days enrolled, counting
only instructional days inside their enrollment spans up to the as-of date. Half days weigh
{pol.half_day_weight_pct}% of a full day. Every kind of absence counts: excused, unexcused and
out-of-school suspension. Row rules apply in this order, one finding per row:
{", ".join(ROW_PRECEDENCE)}; span rules {", ".join(SPAN_PRECEDENCE)}.</p>
{_table(["Code", "Meaning", "Counts as"], code_rows, 3)}
{_table(["Rule", "Scope", "Title", "Definition", "Effect", "Count"], rule_rows, 5, notes=3)}
</div><div class="panel"><h2>Settings in this run</h2><p class="note">Illustrative examples
set in policy.toml; set them with your own district staff.</p>
{_table(["Setting", "Value"], thr_rows, 1)}</div></section>"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>attendance-lab report</title><style>{BASE_CSS}{EXTRA_CSS}</style>"
            f'</head><body><div class="wrap">{head}{sections}<footer>{_e(NOTE)}</footer></div>'
            f"<script>{JS}</script></body></html>\n")


def _bin_edges(pol: Any) -> list[tuple[int, int, str]]:
    """Histogram bins: 0, 5, 10, 15, 20 and 30 percent plus every tier edge of the policy."""
    cuts = sorted({0, 5, 10, 15, 20, 30, pol.at_risk_pct, pol.threshold_pct, pol.severe_pct}
                  - {100})
    return [(lo, hi, f"{lo}-{hi}%") for lo, hi in zip(cuts, cuts[1:], strict=False)] + [
        (cuts[-1], 101, f"{cuts[-1]}%+")]


def _bin_tier(lo: int, pol: Any) -> str:
    return ("severe chronic" if lo >= pol.severe_pct else "moderate chronic"
            if lo >= pol.threshold_pct else "at risk" if lo >= pol.at_risk_pct
            else "satisfactory")
