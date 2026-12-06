"""Command line: demo, validate, check, report, outreach, groups, policy, rules.

Every command that reads data takes one folder holding schools.csv, calendar.csv,
enrollment.csv and attendance.csv. The policy is --policy, else policy.toml in that folder,
else the built-in example policy.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from attendance_lab import __version__
from attendance_lab.analysis import SUPPORTS, Analysis, analyze
from attendance_lab.dates import ParseError, parse_date
from attendance_lab.demo import write_demo
from attendance_lab.html_report import to_html
from attendance_lab.loader import InputError, load
from attendance_lab.model import Dataset
from attendance_lab.policy import POLICY_TOML, Policy, PolicyError, load_policy
from attendance_lab.reports import (
    findings_csv,
    groups_csv,
    outreach_csv,
    problems_csv,
    to_json,
    to_text,
)
from attendance_lab.rules import RULES


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="attendance-lab", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"attendance-lab {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("folder", help="folder with the four input CSVs")
        sp.add_argument("--policy", help="policy TOML (default: folder/policy.toml, else the "
                        "built-in example)")
        sp.add_argument("--as-of", help="last day of the data, YYYY-MM-DD")
        sp.add_argument("-o", "--output", help="write to this file instead of stdout")

    d = sub.add_parser("demo", help="write the synthetic inputs and every output")
    d.add_argument("folder")
    d.add_argument("--inputs-only", action="store_true")
    common(sub.add_parser("validate", help="list unreadable rows as CSV, exit 1 if any"))
    c = sub.add_parser("check", help="list data-quality findings as CSV, exit 1 if any")
    common(c)
    c.add_argument("--rule", help="only this rule, such as AT003")
    r = sub.add_parser("report", help="the full report")
    common(r)
    r.add_argument("--format", choices=["text", "json", "html"], default="text")
    o = sub.add_parser("outreach", help="the outreach list as CSV")
    common(o)
    o.add_argument("--support", choices=list(SUPPORTS), help="only this suggested support")
    common(sub.add_parser("groups", help="school and group rates as CSV, small cells "
                                         "suppressed"))
    po = sub.add_parser("policy", help="print the built-in example policy")
    po.add_argument("-o", "--output")
    sub.add_parser("rules", help="list the data-quality rules")
    return p


def _emit(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _policy(args: argparse.Namespace) -> Policy:
    local = Path(args.folder) / "policy.toml"
    policy = load_policy(args.policy or (local if local.is_file() else None))
    if args.as_of:
        try:
            policy = replace(policy, as_of=parse_date(args.as_of))
        except ParseError as e:
            raise PolicyError(f"--as-of: {e}") from e
    return policy


def _load(args: argparse.Namespace) -> tuple[Dataset, Policy]:
    policy = _policy(args)
    return load(args.folder, policy.as_of), policy


def _analysis(args: argparse.Namespace) -> Analysis:
    ds, policy = _load(args)
    return analyze(ds, policy)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "demo":
            files = write_demo(args.folder, args.inputs_only)
            print(f"wrote {len(files)} files under {args.folder}")
            return 0
        if args.cmd == "policy":
            _emit(POLICY_TOML, args.output)
            return 0
        if args.cmd == "rules":
            for r in RULES.values():
                print(f"{r.id}  {r.scope:<7} {r.title}")
            return 0
        if args.cmd == "check" and args.rule and args.rule.upper() not in RULES:
            print(f"error: unknown rule {args.rule}", file=sys.stderr)
            return 2
        if args.cmd == "validate":
            ds, _ = _load(args)
            _emit(problems_csv(ds.problems), args.output)
            return 1 if ds.problems else 0
        an = _analysis(args)
        if args.cmd == "check":
            if args.rule:
                an.findings[:] = [f for f in an.findings if f.rule == args.rule.upper()]
            _emit(findings_csv(an), args.output)
            return 1 if an.findings else 0
        if args.cmd == "outreach":
            if args.support:
                an.outreach[:] = [q for q in an.outreach if q["support"] == args.support]
            _emit(outreach_csv(an), args.output)
            return 0
        if args.cmd == "groups":
            _emit(groups_csv(an), args.output)
            return 0
        fmt = args.format
        _emit(to_html(an) if fmt == "html" else to_json(an) if fmt == "json" else to_text(an),
              args.output)
        return 0
    except (InputError, PolicyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
