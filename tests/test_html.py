import re
from html import escape
from html.parser import HTMLParser

import pytest
from demo_data import AN, T
from helpers import absent, run, span

from attendance_lab.html_report import (
    OUTREACH_SHOWN,
    TABS,
    columns,
    hbar,
    nice_ticks,
    to_html,
)
from attendance_lab.reports import CAVEAT, NOTE, story_lines
from attendance_lab.rules import RULES

HTML = to_html(AN)
VOID = ("meta", "line", "rect", "circle", "polyline", "br", "input")


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.ids, self.bad, self.svgs = [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "svg":
            self.svgs.append(a)
        if tag == "p" and "p" in self.stack:
            self.bad.append("p in p")
        if tag == "div" and self.stack and self.stack[-1] == "p":
            self.bad.append("div in p")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.bad.append(tag)
        else:
            self.stack.pop()


P = Tags()
P.feed(HTML)


def section(name):
    return HTML.split(f'<section id="{name}"')[1].split("</section>")[0]


def test_html_is_well_nested():
    assert P.bad == [] and P.stack == []
    assert len(P.ids) == len(set(P.ids))


def test_every_svg_is_an_image_with_a_label():
    assert len(P.svgs) >= 9
    for a in P.svgs:
        assert a.get("role") == "img" and a.get("aria-label")


def test_every_chart_has_its_own_scroller():
    assert HTML.count("<svg") == len(re.findall(
        r'<div class="scroll"><div style="min-width:\d+px"><svg', HTML))


def test_every_table_has_its_own_scroller():
    assert HTML.count("<table") == HTML.count('<div class="scroll"><table')


def test_bars_carry_their_values_as_text():
    """Color is never the only signal: every bar has a title and a printed value."""
    for svg in re.findall(r"<svg.*?</svg>", HTML, re.S):
        assert svg.count("<rect") == svg.count("<title>")


@pytest.mark.parametrize("tab", [k for k, _ in TABS])
def test_every_tab_has_a_section_and_a_nav_link(tab):
    assert f'<section id="{tab}"' in HTML and f'href="#{tab}"' in HTML


def test_only_the_overview_is_shown_first():
    assert re.findall(r'<section id="(\w+)"(?! hidden)', HTML) == ["overview"]


def test_no_external_assets():
    assert not re.search(r'(src|href)="https?://', HTML)
    assert "<link" not in HTML and "@import" not in HTML


def test_theme_support():
    assert "prefers-color-scheme:dark" in HTML and ":root[data-theme=dark]" in HTML
    assert 'id="theme"' in HTML and "get('theme')" in HTML


def test_glass_look_and_mobile_rules():
    assert "backdrop-filter:blur" in HTML and "border-radius:999px" in HTML
    assert 'name="viewport"' in HTML and "@media (max-width:640px)" in HTML
    assert ".two{grid-template-columns:minmax(0,1fr)}" in HTML


def test_title_note_and_caveat():
    assert "<title>attendance-lab report</title>" in HTML
    assert escape(NOTE, quote=True) in HTML and escape(CAVEAT, quote=True) in HTML
    assert "Support, not punishment." in HTML


@pytest.mark.parametrize("line", story_lines(AN))
def test_story_callouts(line):
    assert f'<p class="callout">{escape(line, quote=True)}</p>' in HTML


def test_outreach_table_shows_the_first_rows_with_reasons():
    body = HTML.split('id="outreachtable"')[1].split("</table>")[0]
    shown = AN.outreach[:OUTREACH_SHOWN]
    assert body.count("<tr data-g=") == len(shown)
    assert body.count("<div>") == sum(len(q["reasons"]) for q in shown)
    assert f"Showing the first {len(shown)} of {len(AN.outreach)}" in HTML


def test_support_filters():
    for k, n in T["supports"].items():
        assert f'data-k="{k.replace(" ", "-")}">{k} ({n})</button>' in HTML


def test_findings_table_lists_every_finding():
    body = HTML.split('id="findingtable"')[1].split("</table>")[0]
    assert body.count("<tr data-g=") == len(AN.findings)


@pytest.mark.parametrize("rid", list(RULES))
def test_rule_in_method_table(rid):
    assert f'<td class="">{rid}</td>' in section("method")


def test_suppressed_cells_show_no_rate():
    groups = section("groups")
    for g in AN.groups:
        if g.suppressed:
            assert f"<td class=\"\">{escape(g.label)}</td><td class=\"n\">{g.students}</td>" \
                   f"<td class=\"n\">-</td><td class=\"n\">suppressed (n &lt; 10)</td>" in groups


def test_suppressed_school_row_shows_no_counts():
    an = run([span(f"S1{n:05d}") for n in range(12)] + [span(f"S2{n:05d}", "S2")
                                                         for n in range(9)],
             [m for n in range(3) for m in absent(range(4), student=f"S2{n:05d}", sch="S2")])
    html = to_html(an)
    row = re.search(r"<tr><td class=\"\">S2</td>.*?</tr>", html).group(0)
    assert "suppressed (n &lt; 10)" in row and ">3<" not in row and ">6<" not in row


def test_histogram_bins_follow_policy_tier_edges():
    from helpers import with_policy

    from attendance_lab.html_report import _bin_edges

    assert [lo for lo, _, _ in _bin_edges(with_policy())] == [0, 5, 10, 15, 20, 30]
    pol = with_policy(at_risk_pct=4, threshold_pct=12, severe_pct=25)
    assert [lo for lo, _, _ in _bin_edges(pol)] == [0, 4, 5, 10, 12, 15, 20, 25, 30]


def test_school_chart_has_a_district_reference_line():
    assert f"district {T['chronic_pct']}%" in section("overview")


def test_signal_tables():
    sig = section("signals")
    assert "On pace to cross 10%" in sig and "Recovering" in sig and "Mostly suspensions" in sig


@pytest.mark.parametrize("top,want", [(0, [0.0, 1.0]), (9, [0, 5, 10]),
                                      (13, [0, 5, 10, 15]), (100, [0, 50, 100])])
def test_nice_ticks(top, want):
    assert nice_ticks(top) == want


def test_empty_charts_say_nothing_to_show():
    assert "Nothing to show" in hbar([], "x") and "Nothing to show" in columns([], "x")
    assert "Nothing to show" in hbar([("a", 0, 1)], "x")


def test_hbar_reference_line():
    svg = hbar([("a", 5, 1)], "x", ref=(10, "ten"))
    assert 'class="tgt"' in svg and ">ten</text>" in svg


def test_small_dataset_renders():
    html = to_html(run([span()], absent(range(4))))
    assert html.endswith("</html>\n") and "S000001" in html


def test_empty_dataset_renders():
    html = to_html(run([], []))
    assert html.count("Nothing to show") >= 4 and "None." in html


def test_text_is_escaped():
    an = run([span("<b>x</b>")], absent(range(4), student="<b>x</b>"))
    assert "<b>x</b>" not in to_html(an) and "&lt;b&gt;x&lt;/b&gt;" in to_html(an)
