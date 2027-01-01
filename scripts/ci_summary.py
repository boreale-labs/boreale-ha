"""A test job's summary, as Markdown on stdout (.github/workflows/validate.yml
appends it to $GITHUB_STEP_SUMMARY), from pytest's `--junitxml` report and,
for the integration's tests, coverage.py's JSON report.

    python scripts/ci_summary.py "Tests" junit.xml [--coverage coverage.json]

Read on a phone first, as boreale-site's tools/layout_summary.py: the verdict
in the title, then what failed as short lists, no wide table, the run's figures
last. Standard library only.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coverage_per_module import FLOOR, percentages  # noqa: E402

SHOWN = 10


def code(text: str) -> str:
    return "`" + text.replace("`", "'") + "`"


def minutes(seconds: float) -> str:
    whole = round(seconds)
    return f"{whole // 60} min {whole % 60:02d} s" if whole >= 60 else f"{whole} s"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def read_junit(path: str) -> dict | None:
    """The tests of a junit report; None when pytest stopped before writing it."""
    try:
        root = ElementTree.parse(path).getroot()
    except OSError, ElementTree.ParseError:
        return None
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    if suite is None:
        return None
    failed: dict[str, str] = {}
    skipped = total = 0
    times: list[tuple[float, str]] = []
    for case in suite.iter("testcase"):
        total += 1
        module = case.get("classname", "").replace(".", "/")
        name = f"{module}.py::{case.get('name', '')}" if module else case.get("name", "")
        times.append((float(case.get("time") or 0), name))
        if case.find("skipped") is not None:
            skipped += 1
        for problem in (*case.findall("failure"), *case.findall("error")):
            lines = (problem.get("message") or "").strip().splitlines()
            failed.setdefault(name, lines[0][:200] if lines else "")
    return {
        "total": total,
        "skipped": skipped,
        "failed": failed,
        "seconds": float(suite.get("time") or 0),
        "slowest": sorted(times, reverse=True)[:5],
    }


def folded(title: str, lines: list[str]) -> list[str]:
    return [f"<details><summary>{title}</summary>", "", *lines, "", "</details>", ""]


def summary(title: str, tests: dict | None, coverage: dict[str, float | None] | None) -> str:
    low = {module: percent for module, percent in (coverage or {}).items() if percent is None or percent <= FLOOR}
    if tests is None:
        return f"## ❌ {title}: the tests did not finish\n\nSee the log of the step that stopped.\n"
    failed = tests["failed"]
    passed = tests["total"] - len(failed) - tests["skipped"]
    if failed:
        head = f"## ❌ {title}: {plural(len(failed), 'test')} failed"
    elif not tests["total"]:
        head = f"## ❌ {title}: no test ran"
    elif low:
        head = f"## ❌ {title}: {plural(len(low), 'module')} at {FLOOR:g}% coverage or less"
    else:
        head = f"## ✅ {title}: {plural(passed, 'test')} passed"
    out = [head, ""]
    shown = list(failed.items())
    lines = [f"- {code(name)}" + (f"<br>{code(why)}" if why else "") for name, why in shown]
    if lines:
        out += [*lines[:SHOWN], ""]
        if len(lines) > SHOWN:
            out += folded(f"{len(lines) - SHOWN} more", lines[SHOWN:])
    for module, percent in sorted(low.items()):
        out.append(f"- {code(module)}: " + ("not in the report" if percent is None else f"{percent:.1f}%"))
    if low:
        out.append("")
    measured = {module: percent for module, percent in (coverage or {}).items() if percent is not None}
    if measured:
        lowest = sorted(measured.items(), key=lambda item: item[1])[:5]
        out += folded("Least covered modules", [f"- {code(Path(m).name)} {p:.1f}%" for m, p in lowest])
    if tests["slowest"]:
        out += folded("Slowest tests", [f"- {minutes(s)} · {code(name)}" for s, name in tests["slowest"]])
    facts = [plural(passed, "test") + " passed"]
    if tests["skipped"]:
        facts.append(f"{tests['skipped']} skipped")
    if measured:
        facts.append(f"lowest module {min(measured.values()):.1f}% (more than {FLOOR:g}% asked)")
    facts.append(minutes(tests["seconds"]))
    out += [f"<sub>{' · '.join(facts)}</sub>", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="A test job's summary.")
    parser.add_argument("title")
    parser.add_argument("junit")
    parser.add_argument("--coverage", help="coverage.py's JSON report")
    options = parser.parse_args(argv)
    coverage = None
    if options.coverage and Path(options.coverage).is_file():
        coverage = percentages(options.coverage)
    sys.stdout.write(summary(options.title, read_junit(options.junit), coverage))


if __name__ == "__main__":
    main()
