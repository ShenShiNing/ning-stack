#!/usr/bin/env python3
"""Zero-dependency test zero-work guard preventing empty, silent-skip, or unparsed runs from passing."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RUNNERS = ("auto", "unittest", "pytest", "vitest", "jest", "go", "cargo", "generic")

UNITTEST_RAN_RE = re.compile(r"^Ran (\d+) tests?\b", re.MULTILINE)
UNITTEST_STATUS_RE = re.compile(r"^(OK|FAILED)(?:\s*\(([^)]+)\))?\s*$", re.MULTILINE)
UNITTEST_SKIP_RE = re.compile(r"\bskipped=(\d+)\b")
UNITTEST_FAIL_RE = re.compile(r"\bfailures=(\d+)\b")
UNITTEST_ERR_RE = re.compile(r"\berrors=(\d+)\b")
UNITTEST_UNEXPECTED_RE = re.compile(r"\bunexpected successes=(\d+)\b")

PYTEST_ZERO_RE = re.compile(r"\b(?:no tests ran|collected 0 items|\d+\s+deselected)\b", re.IGNORECASE)
PYTEST_SUMMARY_RE = re.compile(
    r"(?:^=+.*\b(?:passed|failed|errors?|skipped|xfailed|xpassed|deselected|no tests ran)\b.*=+$"
    r"|^\d+\s+(?:passed|failed|errors?|skipped|xfailed|xpassed|deselected)\b.*$)",
    re.MULTILINE | re.IGNORECASE,
)
PYTEST_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed)\b", re.IGNORECASE)

JS_NO_FILES_RE = re.compile(r"\bNo test files found\b", re.IGNORECASE)
JS_FILES_LINE_RE = re.compile(r"^\s*Test\s+(?:Files|Suites)(?::|\s{2,})(.+)$", re.MULTILINE)
JS_TESTS_LINE_RE = re.compile(r"^\s*Tests(?::|\s{2,})(.+)$", re.MULTILINE)
JS_ERRORS_LINE_RE = re.compile(r"^\s*Errors(?::|\s{2,})(\d+)\s+errors?\b", re.MULTILINE | re.IGNORECASE)
JS_FAILED_RE = re.compile(r"(\d+)\s+failed\b", re.IGNORECASE)
JS_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|skipped)\b", re.IGNORECASE)

CARGO_RESULT_RE = re.compile(
    r"test result:\s+(ok|FAILED)\.\s+(\d+)\s+passed;\s+(\d+)\s+failed;\s+(\d+)\s+ignored;"
)

GO_LINE_RE = re.compile(r"^[ \t]*---\s+(PASS|FAIL|SKIP):", re.MULTILINE)
GO_PKG_FAIL_RE = re.compile(r"^FAIL\s+\S+", re.MULTILINE)
GO_EMPTY_RE = re.compile(r"\[(?:no test files|no tests to run)\]")


def _result(
    runner: str,
    *,
    parsed: bool = False,
    executed: int = 0,
    passed: int = 0,
    failed: int = 0,
    errors: int = 0,
    skipped: int = 0,
) -> dict[str, Any]:
    return {
        "runner": runner,
        "parsed": parsed,
        "executed": executed,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
    }


def _detect_runner(text: str, count_regex: str | None) -> str:
    if count_regex is not None:
        return "generic"
    if CARGO_RESULT_RE.search(text):
        return "cargo"
    if UNITTEST_RAN_RE.search(text):
        return "unittest"
    if (
        JS_FILES_LINE_RE.search(text)
        or JS_TESTS_LINE_RE.search(text)
        or JS_ERRORS_LINE_RE.search(text)
        or JS_NO_FILES_RE.search(text)
    ):
        return "vitest"
    if PYTEST_SUMMARY_RE.search(text) or PYTEST_ZERO_RE.search(text):
        return "pytest"
    if GO_LINE_RE.search(text) or GO_PKG_FAIL_RE.search(text) or GO_EMPTY_RE.search(text):
        return "go"
    return "unknown"


def parse_test_output(
    text: str,
    *,
    runner: str = "auto",
    count_regex: str | None = None,
) -> dict[str, Any]:
    clean = ANSI_RE.sub("", text)
    selected = _detect_runner(clean, count_regex) if runner == "auto" else runner
    if selected == "unknown":
        return _result("unknown")

    if selected == "unittest":
        ran_matches = list(UNITTEST_RAN_RE.finditer(clean))
        if not ran_matches:
            return _result("unittest")
        ran = skipped = failed = errors = 0
        for idx, match in enumerate(ran_matches):
            ran_n = int(match.group(1))
            ran += ran_n
            seg_end = ran_matches[idx + 1].start() if idx + 1 < len(ran_matches) else len(clean)
            status_match = UNITTEST_STATUS_RE.search(clean[match.end() : seg_end])
            if ran_n > 0 and status_match is None:
                return _result("unittest")
            if status_match is None:
                continue
            details = status_match.group(2) or ""
            skipped += sum(int(m) for m in UNITTEST_SKIP_RE.findall(details))
            s_fail = sum(int(m) for m in UNITTEST_FAIL_RE.findall(details))
            s_err = sum(int(m) for m in UNITTEST_ERR_RE.findall(details))
            s_unexp = sum(int(m) for m in UNITTEST_UNEXPECTED_RE.findall(details))
            failed += s_fail + s_unexp + (1 if status_match.group(1) == "FAILED" and (s_fail + s_err + s_unexp) == 0 else 0)
            errors += s_err
        executed = max(0, ran - skipped)
        return _result(
            "unittest",
            parsed=True,
            executed=executed,
            passed=max(0, executed - failed - errors),
            failed=failed,
            errors=errors,
            skipped=skipped,
        )

    if selected == "pytest":
        summary_lines = PYTEST_SUMMARY_RE.findall(clean)
        if not summary_lines:
            return _result("pytest", parsed=bool(PYTEST_ZERO_RE.search(clean)))
        counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "xfailed": 0, "xpassed": 0}
        last_summary = summary_lines[-1]
        found_any = False
        for num_s, kind_raw in PYTEST_COUNT_RE.findall(last_summary):
            found_any = True
            kind = kind_raw.lower()
            counts["errors" if kind in ("error", "errors") else kind] += int(num_s)
        if not found_any and not PYTEST_ZERO_RE.search(last_summary):
            return _result("pytest")
        return _result(
            "pytest",
            parsed=True,
            executed=counts["passed"] + counts["failed"] + counts["xfailed"] + counts["xpassed"],
            passed=counts["passed"],
            failed=counts["failed"],
            errors=counts["errors"],
            skipped=counts["skipped"],
        )

    if selected in ("vitest", "jest"):
        err_matches = JS_ERRORS_LINE_RE.findall(clean)
        file_lines = JS_FILES_LINE_RE.findall(clean)
        file_failed = sum(int(n) for n in JS_FAILED_RE.findall(file_lines[-1])) if file_lines else 0
        errors = (int(err_matches[-1]) if err_matches else 0) + file_failed
        if JS_NO_FILES_RE.search(clean):
            return _result(selected, parsed=True, errors=errors)
        tests_lines = JS_TESTS_LINE_RE.findall(clean)
        if not tests_lines:
            return _result(selected, parsed=errors > 0, errors=errors)
        counts = {"passed": 0, "failed": 0, "skipped": 0}
        found_any = False
        for num_s, kind_raw in JS_COUNT_RE.findall(tests_lines[-1]):
            found_any = True
            counts[kind_raw.lower()] += int(num_s)
        if not found_any:
            return _result(selected, errors=errors)
        return _result(
            selected,
            parsed=True,
            executed=counts["passed"] + counts["failed"],
            passed=counts["passed"],
            failed=counts["failed"],
            errors=errors,
            skipped=counts["skipped"],
        )

    if selected == "cargo":
        matches = CARGO_RESULT_RE.findall(clean)
        if not matches:
            return _result("cargo")
        passed = failed = ignored = executed = 0
        for status, p_s, f_s, i_s in matches:
            p, f, ig = int(p_s), int(f_s), int(i_s)
            passed += p
            executed += p + f
            failed += max(f, 1) if status == "FAILED" else f
            ignored += ig
        return _result("cargo", parsed=True, executed=executed, passed=passed, failed=failed, skipped=ignored)

    if selected == "go":
        matches = GO_LINE_RE.findall(clean)
        pkg_fails = len(GO_PKG_FAIL_RE.findall(clean))
        if not matches and not GO_EMPTY_RE.search(clean) and pkg_fails == 0:
            return _result("go")
        passed = sum(1 for m in matches if m == "PASS")
        test_failed = sum(1 for m in matches if m == "FAIL")
        skipped = sum(1 for m in matches if m == "SKIP")
        return _result(
            "go",
            parsed=True,
            executed=passed + test_failed,
            passed=passed,
            failed=max(test_failed, pkg_fails),
            skipped=skipped,
        )

    if selected == "generic":
        if count_regex is None:
            raise ValueError("--runner generic requires --count-regex")
        compiled = re.compile(count_regex, re.MULTILINE)
        found = list(compiled.finditer(clean))
        if compiled.groups >= 1 and found and all(m.group(1) is not None and m.group(1).isdigit() for m in found):
            executed = sum(int(m.group(1)) for m in found)
        else:
            executed = len(found)
        return _result("generic", parsed=True, executed=executed, passed=executed)

    raise ValueError(f"unsupported runner {runner!r}")


def evaluate_guard(
    parsed: dict[str, Any],
    *,
    exit_code: int = 0,
    min_tests: int = 1,
    max_skipped: int = 0,
) -> dict[str, Any]:
    if min_tests < 1:
        raise ValueError("--min-tests must be >= 1")
    if max_skipped < 0:
        raise ValueError("--max-skipped must be >= 0")

    reasons: list[str] = []
    if exit_code != 0:
        reasons.append(f"command exited with code {exit_code}")
    if not parsed.get("parsed"):
        reasons.append(f"unable to parse test summary for runner={parsed.get('runner')!r}")
    else:
        if parsed["executed"] < min_tests:
            reasons.append(f"executed {parsed['executed']} test(s) < min_tests {min_tests}")
        if parsed["failed"] > 0:
            reasons.append(f"failed={parsed['failed']}")
        if parsed["errors"] > 0:
            reasons.append(f"errors={parsed['errors']}")
        if parsed["skipped"] > max_skipped:
            reasons.append(f"skipped={parsed['skipped']} > max_skipped {max_skipped}")

    return {
        "schema_version": 1,
        "ok": len(reasons) == 0,
        "exit_code": exit_code,
        "min_tests": min_tests,
        "max_skipped": max_skipped,
        **parsed,
        "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail closed when a test command executes too few tests, skips silently, or is unparseable."
    )
    parser.add_argument("--runner", choices=RUNNERS, default="auto", help="Test output parser.")
    parser.add_argument("--min-tests", type=int, default=1, help="Minimum executed test count.")
    parser.add_argument("--max-skipped", type=int, default=0, help="Maximum allowed skipped/ignored tests.")
    parser.add_argument("--count-regex", default=None, help="Custom regex for --runner generic.")
    parser.add_argument("--log", type=Path, default=None, help="Read test output from a log file.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path.")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command after -- to execute and guard.")
    args = parser.parse_args(argv)

    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if (args.log is not None) == bool(cmd):
        print("ERROR: supply exactly one of --log <file> or -- <command...>", file=sys.stderr)
        return 1

    try:
        if args.min_tests < 1:
            raise ValueError("--min-tests must be >= 1")
        if args.max_skipped < 0:
            raise ValueError("--max-skipped must be >= 0")

        if args.log is not None:
            output = args.log.read_text(encoding="utf-8", errors="replace")
            cmd_rc = 0
        else:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            )
            assert proc.stdout is not None
            chunks: list[str] = []
            with proc.stdout:
                for line in proc.stdout:
                    sys.stdout.write(line)
                    chunks.append(line)
            cmd_rc = proc.wait()
            output = "".join(chunks)

        parsed = parse_test_output(output, runner=args.runner, count_regex=args.count_regex)
        report = evaluate_guard(
            parsed,
            exit_code=cmd_rc,
            min_tests=args.min_tests,
            max_skipped=args.max_skipped,
        )
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, re.error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if report["ok"]:
        print(
            f"PASS: zero-work guard (runner={report['runner']}, "
            f"executed={report['executed']}, skipped={report['skipped']})"
        )
        return 0

    for reason in report["reasons"]:
        print(f"FAIL: zero-work guard: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
