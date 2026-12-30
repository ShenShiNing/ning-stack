#!/usr/bin/env python3
"""Zero-dependency POSIX interleaved ABBA benchmark runner with peak RSS and zero-work guards.

Requires POSIX (`os.wait4`, `os.killpg`) on Linux or macOS.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

EXIT_CODES = {
    "A_FASTER": 0,
    "B_FASTER": 0,
    "BALLPARK": 0,
    "ERROR": 1,
    "ZERO_WORK": 1,
    "INCONCLUSIVE": 2,
}


def _quartiles(values: list[float]) -> tuple[float, float, float]:
    if not values:
        return (0.0, 0.0, 0.0)
    if len(values) == 1:
        v = float(values[0])
        return (v, v, v)
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return (float(q1), float(q2), float(q3))


def _rss_to_kb(ru_maxrss: int) -> float:
    if sys.platform == "darwin":
        return round(ru_maxrss / 1024.0, 1)
    return round(float(ru_maxrss), 1)


def _run_timed(
    cmd: str,
    *,
    timeout: float,
    cwd: Path | None,
    work_pattern: re.Pattern[str] | None,
    min_duration_ms: float,
    check_work: bool,
) -> dict[str, Any]:
    timed_out = threading.Event()
    finished = threading.Event()
    with tempfile.TemporaryFile(mode="w+b") as out_buf:
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            cmd,
            shell=True,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            stdout=out_buf,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

        def _kill_group() -> None:
            if finished.is_set():
                return
            timed_out.set()
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        timer = threading.Timer(timeout, _kill_group)
        timer.daemon = True
        timer.start()
        try:
            _pid, status, rusage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        finally:
            finished.set()
            timer.cancel()
        duration_ms = (time.perf_counter() - t0) * 1000.0
        out_buf.seek(0)
        output = out_buf.read().decode("utf-8", errors="replace")

    rss_kb = _rss_to_kb(rusage.ru_maxrss)
    error: str | None = None
    zero_work = False
    if timed_out.is_set():
        error = f"timeout after {timeout:.2f}s"
    elif proc.returncode != 0:
        error = f"exit_code={proc.returncode}"
    elif check_work:
        if work_pattern is not None and not work_pattern.search(output):
            zero_work = True
            error = f"missing --min-work-regex match ({work_pattern.pattern!r})"
        elif duration_ms < min_duration_ms:
            zero_work = True
            error = f"duration {duration_ms:.2f}ms < min_duration_ms {min_duration_ms:.2f}ms"

    return {
        "duration_ms": round(duration_ms, 3),
        "rss_kb": rss_kb,
        "exit_code": proc.returncode,
        "timed_out": timed_out.is_set(),
        "zero_work": zero_work,
        "error": error,
    }


def _summarize_arm(runs: list[dict[str, Any]]) -> dict[str, Any]:
    durations = [float(r["duration_ms"]) for r in runs]
    rss_values = [float(r["rss_kb"]) for r in runs]
    p25, median, p75 = _quartiles(durations)
    errors = sum(1 for r in runs if r.get("error") and not r.get("zero_work"))
    zero_work_runs = sum(1 for r in runs if r.get("zero_work"))
    return {
        "runs": len(runs),
        "median_ms": round(median, 3) if runs else None,
        "min_ms": round(min(durations), 3) if runs else None,
        "max_ms": round(max(durations), 3) if runs else None,
        "p25_ms": round(p25, 3) if runs else None,
        "p75_ms": round(p75, 3) if runs else None,
        "median_rss_kb": round(statistics.median(rss_values), 1) if runs else None,
        "peak_rss_kb": round(max(rss_values), 1) if runs else None,
        "errors": errors,
        "zero_work_runs": zero_work_runs,
    }


def _report(
    verdict: str,
    reason: str,
    *,
    blocks: int,
    allow_ballpark: bool,
    runs: list[dict[str, Any]],
    arm_a: dict[str, Any] | None = None,
    arm_b: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "verdict": verdict,
        "reason": reason,
        "blocks": blocks,
        "allow_ballpark": allow_ballpark,
        "arms": {
            "A": _summarize_arm([]) if arm_a is None else arm_a,
            "B": _summarize_arm([]) if arm_b is None else arm_b,
        },
        "order": [r["arm"] for r in runs],
        "runs": runs,
    }


def compare_abba(
    runs: list[dict[str, Any]],
    *,
    blocks: int,
    allow_ballpark: bool = False,
) -> dict[str, Any]:
    """Summarize interleaved ABBA runs and return a non-overlapping-IQR verdict."""
    runs_a = [r for r in runs if r.get("arm") == "A"]
    runs_b = [r for r in runs if r.get("arm") == "B"]
    arm_a = _summarize_arm(runs_a)
    arm_b = _summarize_arm(runs_b)

    total_errors = arm_a["errors"] + arm_b["errors"]
    total_zero_work = arm_a["zero_work_runs"] + arm_b["zero_work_runs"]

    if total_errors > 0:
        verdict, reason = "ERROR", f"{total_errors} timed run(s) failed or timed out"
    elif total_zero_work > 0:
        verdict, reason = "ZERO_WORK", f"{total_zero_work} timed run(s) failed the zero-work guard"
    elif not runs_a or not runs_b or len(runs_a) != len(runs_b):
        verdict, reason = "ERROR", f"unbalanced timed runs (A={len(runs_a)}, B={len(runs_b)})"
    elif blocks < 4:
        if allow_ballpark:
            verdict, reason = "BALLPARK", f"ballpark only ({blocks} block(s) < 4; no statistical claim)"
        else:
            verdict = "INCONCLUSIVE"
            reason = f"insufficient interleaved blocks ({blocks} < 4); use --blocks 4 or --allow-ballpark"
    else:
        p25_a, p75_a = arm_a["p25_ms"], arm_a["p75_ms"]
        p25_b, p75_b = arm_b["p25_ms"], arm_b["p75_ms"]
        if p75_b < p25_a:
            verdict, reason = "B_FASTER", f"B IQR [{p25_b}, {p75_b}]ms strictly below A IQR [{p25_a}, {p75_a}]ms"
        elif p75_a < p25_b:
            verdict, reason = "A_FASTER", f"A IQR [{p25_a}, {p75_a}]ms strictly below B IQR [{p25_b}, {p75_b}]ms"
        else:
            verdict, reason = "INCONCLUSIVE", f"overlapping IQRs (A=[{p25_a}, {p75_a}]ms, B=[{p25_b}, {p75_b}]ms)"

    return _report(verdict, reason, blocks=blocks, allow_ballpark=allow_ballpark, runs=runs, arm_a=arm_a, arm_b=arm_b)


def _validate_finite(value: float, name: str, *, strictly_positive: bool = False) -> float:
    too_small = value <= 0 if strictly_positive else value < 0
    if isinstance(value, bool) or not math.isfinite(value) or too_small:
        op = ">" if strictly_positive else ">="
        raise ValueError(f"{name} must be a finite number {op} 0")
    return value


def run_benchmark(
    *,
    cmd_a: str,
    cmd_b: str,
    blocks: int = 4,
    warmup: int = 1,
    timeout: float = 60.0,
    min_work_regex: str | None = None,
    min_duration_ms: float = 0.0,
    cwd: Path | None = None,
    allow_ballpark: bool = False,
) -> dict[str, Any]:
    if blocks < 1:
        raise ValueError("--blocks must be >= 1")
    if warmup < 0:
        raise ValueError("--warmup must be >= 0")
    _validate_finite(timeout, "--timeout", strictly_positive=True)
    _validate_finite(min_duration_ms, "--min-duration-ms")
    work_pattern = re.compile(min_work_regex) if min_work_regex is not None else None

    for w_idx in range(warmup):
        for arm, cmd in (("A", cmd_a), ("B", cmd_b)):
            res = _run_timed(
                cmd,
                timeout=timeout,
                cwd=cwd,
                work_pattern=work_pattern,
                min_duration_ms=min_duration_ms,
                check_work=False,
            )
            if res["error"] is not None:
                return _report(
                    "ERROR",
                    f"warmup {w_idx + 1} arm {arm} failed: {res['error']}",
                    blocks=blocks,
                    allow_ballpark=allow_ballpark,
                    runs=[],
                )

    runs: list[dict[str, Any]] = []
    for block_idx in range(1, blocks + 1):
        for arm in ("A", "B", "B", "A"):
            cmd = cmd_a if arm == "A" else cmd_b
            res = _run_timed(
                cmd,
                timeout=timeout,
                cwd=cwd,
                work_pattern=work_pattern,
                min_duration_ms=min_duration_ms,
                check_work=True,
            )
            runs.append({"block": block_idx, "arm": arm, **res})
            if res["error"] is not None:
                return compare_abba(runs, blocks=blocks, allow_ballpark=allow_ballpark)

    return compare_abba(runs, blocks=blocks, allow_ballpark=allow_ballpark)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run interleaved ABBA benchmarks with IQR comparison, peak RSS, and zero-work guards."
    )
    parser.add_argument("--cmd-a", required=True, help="Baseline command A.")
    parser.add_argument("--cmd-b", required=True, help="Candidate command B.")
    parser.add_argument("--blocks", type=int, default=4, help="ABBA block count (default 4 = 8 runs/side).")
    parser.add_argument("--warmup", type=int, default=1, help="Warmup A/B pairs before timing.")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-run timeout in seconds.")
    parser.add_argument("--min-work-regex", default=None, help="Regex that timed stdout+stderr must match.")
    parser.add_argument("--min-duration-ms", type=float, default=0.0, help="Minimum valid run duration in ms.")
    parser.add_argument("--cwd", type=Path, default=None, help="Working directory for commands.")
    parser.add_argument("--allow-ballpark", action="store_true", help="Permit <4 blocks as BALLPARK.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path.")
    args = parser.parse_args(argv)

    try:
        report = run_benchmark(
            cmd_a=args.cmd_a,
            cmd_b=args.cmd_b,
            blocks=args.blocks,
            warmup=args.warmup,
            timeout=args.timeout,
            min_work_regex=args.min_work_regex,
            min_duration_ms=args.min_duration_ms,
            cwd=args.cwd,
            allow_ballpark=args.allow_ballpark,
        )
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, re.error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    arm_a = report["arms"]["A"]
    arm_b = report["arms"]["B"]
    print(f"ABBA verdict: {report['verdict']} — {report['reason']}")
    print(
        f"A (n={arm_a['runs']}): median={arm_a['median_ms']}ms "
        f"IQR=[{arm_a['p25_ms']}, {arm_a['p75_ms']}]ms peak_rss={arm_a['peak_rss_kb']}KiB"
    )
    print(
        f"B (n={arm_b['runs']}): median={arm_b['median_ms']}ms "
        f"IQR=[{arm_b['p25_ms']}, {arm_b['p75_ms']}]ms peak_rss={arm_b['peak_rss_kb']}KiB"
    )
    return EXIT_CODES[report["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
