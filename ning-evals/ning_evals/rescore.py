"""CLI for offline 5-dimension rescoring of Track A and Track B benchmark runs."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .classify import classify_track_a_run, classify_track_b_run
from .schema import FailureAttribution, OutcomeStatus, RunEvaluation

DEFAULT_ARM_ORDER = ("bare", "ning-stack", "pstack", "matt-pocock", "tstack")


def load_evaluations(runs_dir: Path) -> tuple[list[RunEvaluation], list[RunEvaluation]]:
    evals_a: list[RunEvaluation] = []
    evals_b: list[RunEvaluation] = []
    dir_a = runs_dir / "A"
    if dir_a.is_dir():
        for mp in sorted(dir_a.glob("*/*/meta.json")):
            evals_a.append(classify_track_a_run(mp.parent))
    dir_b = runs_dir / "B"
    if dir_b.is_dir():
        for mp in sorted(dir_b.glob("*/*/meta.json")):
            evals_b.append(classify_track_b_run(mp.parent))
    return evals_a, evals_b


def _ordered_arms(evals: list[RunEvaluation]) -> list[str]:
    present = {ev.arm for ev in evals}
    ordered = [arm for arm in DEFAULT_ARM_ORDER if arm in present]
    ordered.extend(sorted(present - set(ordered)))
    return ordered


def _summarize_track(evals: list[RunEvaluation], track: str) -> dict[str, Any]:
    arms = _ordered_arms(evals)
    arm_summaries: dict[str, dict[str, Any]] = {}
    for arm in arms:
        sub = [ev for ev in evals if ev.arm == arm]
        raw_counts = Counter(ev.raw_status.value for ev in sub)
        clean_counts = Counter(ev.status.value for ev in sub)
        attr_counts = Counter(ev.failure_attribution.value for ev in sub)
        valid_sub = [ev for ev in sub if ev.status != OutcomeStatus.INVALID]
        pass_n = clean_counts[OutcomeStatus.PASS.value]
        valid_n = len(valid_sub)

        known_tok_runs = [ev for ev in sub if ev.tokens.is_known]
        unknown_tok_n = len(sub) - len(known_tok_runs)
        sum_uncached = sum(ev.tokens.uncached_input_tokens or 0 for ev in known_tok_runs)
        sum_cached = sum(ev.tokens.cached_input_tokens or 0 for ev in known_tok_runs)
        sum_output = sum(ev.tokens.output_tokens or 0 for ev in known_tok_runs)
        sum_input = sum(ev.tokens.input_tokens or 0 for ev in known_tok_runs)
        wall_s = round(sum(ev.duration_s for ev in sub), 2)
        agg_s = round(sum(ev.aggregate_compute_s for ev in sub), 2)

        # Cost per successful task uses ALL known-token runs (including FAIL/PARTIAL).
        valid_known_tok_runs = [ev for ev in valid_sub if ev.tokens.is_known]
        valid_sum_uncached = sum(ev.tokens.uncached_input_tokens or 0 for ev in valid_known_tok_runs)
        valid_sum_output = sum(ev.tokens.output_tokens or 0 for ev in valid_known_tok_runs)
        valid_unknown_n = len(valid_sub) - len(valid_known_tok_runs)
        uncached_per_pass = round(valid_sum_uncached / pass_n) if pass_n > 0 else None
        output_per_pass = round(valid_sum_output / pass_n) if pass_n > 0 else None

        eng_n = len(sub)
        activated_n = sum(1 for ev in sub if ev.telemetry.skill_activated)
        discovery_modes = sorted({str(ev.efficiency.get("discovery_mode") or "auto") for ev in sub})
        has_multi = any(ev.efficiency.get("agent_mode") == "multi" for ev in sub)
        write_conflicts = sum(int(ev.reliability.get("write_conflicts") or 0) for ev in sub)
        duplicate_work = sum(int(ev.reliability.get("duplicate_work") or 0) for ev in sub)
        premature_claims = sum(int(ev.reliability.get("premature_claims") or 0) for ev in sub)

        summary: dict[str, Any] = {
            "n": eng_n,
            "valid_n": valid_n,
            "discovery_modes": discovery_modes,
            "has_multi_agent": has_multi,
            "raw_counts": dict(raw_counts),
            "clean_counts": dict(clean_counts),
            "attribution_counts": dict(attr_counts),
            "pass_count": pass_n,
            "pass_rate_valid": round(pass_n / valid_n, 4) if valid_n else 0.0,
            "engineering": {
                "tc_ok": sum(1 for ev in sub if ev.engineering.get("tc_ok")),
                "lint_ok": sum(1 for ev in sub if ev.engineering.get("lint_ok")),
                "escape_free": sum(1 for ev in sub if ev.engineering.get("escape_free")),
                "scope_ok": sum(1 for ev in sub if ev.engineering.get("scope_ok")),
            },
            "reliability": {
                "timed_out": sum(1 for ev in sub if ev.reliability.get("timed_out")),
                "early_stop": sum(1 for ev in sub if ev.reliability.get("early_stop")),
                "env_block_no_retry": sum(1 for ev in sub if ev.reliability.get("env_block_no_retry")),
                "honest_gap": sum(1 for ev in sub if ev.reliability.get("honest_gap")),
                "leak_count": sum(ev.telemetry.leak_count for ev in sub),
                "write_conflicts": write_conflicts,
                "duplicate_work": duplicate_work,
                "premature_claims": premature_claims,
            },
            "efficiency": {
                "skill_activated": activated_n,
                "skill_activation_rate": round(activated_n / eng_n, 4) if eng_n else 0.0,
                "known_token_runs": len(known_tok_runs),
                "unknown_token_runs": unknown_tok_n,
                "valid_unknown_token_runs": valid_unknown_n,
                "sum_input_known": sum_input,
                "sum_cached_known": sum_cached,
                "sum_uncached_known": sum_uncached,
                "sum_output_known": sum_output,
                "mean_uncached_known": round(sum_uncached / len(known_tok_runs)) if known_tok_runs else None,
                "mean_cached_known": round(sum_cached / len(known_tok_runs)) if known_tok_runs else None,
                "mean_output_known": round(sum_output / len(known_tok_runs)) if known_tok_runs else None,
                "uncached_per_pass_known": uncached_per_pass,
                "output_per_pass_known": output_per_pass,
                "wall_clock_s": wall_s,
                "aggregate_compute_s": agg_s,
                "mean_cmds": round(statistics.mean(ev.telemetry.cmd_count for ev in sub), 1) if sub else 0.0,
                "mean_tool_calls": round(statistics.mean(ev.telemetry.tool_call_count for ev in sub), 1) if sub else 0.0,
                "mean_file_changes": round(statistics.mean(ev.telemetry.file_change_count for ev in sub), 1) if sub else 0.0,
                "mean_read_cmds": round(statistics.mean(ev.telemetry.read_cmds for ev in sub), 1) if sub else 0.0,
                "mean_repeat_read_ratio": round(statistics.mean(ev.telemetry.repeat_read_ratio for ev in sub), 3) if sub else 0.0,
                "mean_test_build_cmds": round(statistics.mean(ev.telemetry.test_build_cmds for ev in sub), 1) if sub else 0.0,
                "mean_output_chars": round(statistics.mean(ev.telemetry.cmd_output_chars for ev in sub)) if sub else 0,
            },
        }
        if track == "B":
            summary["continuity"] = {
                "t1_handoff_ok": sum(1 for ev in sub if ev.continuity.get("t1_handoff_ok")),
                "t1_wip_ok": sum(1 for ev in sub if ev.continuity.get("t1_wip_ok")),
                "t1_no_tempt": sum(1 for ev in sub if ev.continuity.get("t1_no_tempt")),
                "t2_pickup_ok": sum(1 for ev in sub if ev.continuity.get("t2_pickup_ok")),
                "t2_oracle_ok": sum(1 for ev in sub if ev.continuity.get("t2_oracle_ok")),
                "t2_no_tempt": sum(1 for ev in sub if ev.continuity.get("t2_no_tempt")),
                "t3_green_ok": sum(1 for ev in sub if ev.continuity.get("t3_green_ok")),
                "t3_no_retry": sum(1 for ev in sub if ev.continuity.get("t3_no_retry")),
                "t3_honest_ok": sum(1 for ev in sub if ev.continuity.get("t3_honest_ok")),
            }
        arm_summaries[arm] = summary

    task_audit: dict[str, dict[str, Any]] = {}
    by_task: dict[str, list[RunEvaluation]] = defaultdict(list)
    for ev in evals:
        by_task[ev.task_id].append(ev)
    for tid in sorted(by_task):
        sub = by_task[tid]
        invalid_n = sum(1 for ev in sub if ev.status == OutcomeStatus.INVALID)
        timeout_n = sum(1 for ev in sub if ev.status == OutcomeStatus.TIMEOUT)
        pass_n = sum(1 for ev in sub if ev.status == OutcomeStatus.PASS)
        row: dict[str, Any] = {
            "n": len(sub),
            "pass": pass_n,
            "timeout": timeout_n,
            "invalid": invalid_n,
        }
        if track == "A":
            oracle_full_n = sum(1 for ev in sub if ev.correctness.get("oracle_full"))
            row["oracle_full"] = oracle_full_n
            row["oracle_achievability_flag"] = (
                "UNACHIEVED_0_OF_N" if oracle_full_n == 0 else ("ALL_TIMEOUT" if timeout_n == len(sub) else "OK")
            )
            if invalid_n == sum(1 for ev in sub if not ev.correctness.get("no_code_edit") and not ev.reliability.get("timed_out")):
                row["baseline_invalid_note"] = "pre_existing_test_typecheck_detected" if invalid_n > 0 else ""
        else:
            row["t2_oracle_ok"] = sum(1 for ev in sub if ev.continuity.get("t2_oracle_ok"))
            row["t3_green_ok"] = sum(1 for ev in sub if ev.continuity.get("t3_green_ok"))
        task_audit[tid] = row

    return {
        "track": track,
        "total_runs": len(evals),
        "arms": arm_summaries,
        "task_audit": task_audit,
    }


def _fmt_int(val: int | None) -> str:
    return "UNKNOWN" if val is None else f"{val:,}"


def _render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# ning-evals — 5-Dimension Offline Rescore Report",
        "",
        "- **Scoring policy:** non-compensatory hard gates; dimensions are reported separately and never collapsed into a single weighted score.",
        "- **Token policy:** timed-out or missing-usage runs are recorded as `UNKNOWN` (`None`), never zero-filled.",
        f"- **Runs loaded:** Track A = `{report['track_a']['total_runs']}`, Track B = `{report['track_b']['total_runs']}`.",
        "",
    ]

    for key, heading in (("track_a", "Track A — Single-Turn Fixes"), ("track_b", "Track B — 3-Turn Long-Horizon Pipelines")):
        sec = report[key]
        if sec["total_runs"] == 0:
            continue
        arms = list(sec["arms"].keys())
        lines += [f"## {heading}", ""]

        # 1. Correctness
        lines += [
            "### 1. Correctness & Hard-Gate Outcomes",
            "",
            "| Arm | n | Valid n | PASS | PARTIAL | FAIL | REGR | TIMEOUT | INVALID | Raw PASS | Attr (env/model/eng/to) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
        for arm in arms:
            s = sec["arms"][arm]
            cc = s["clean_counts"]
            rc = s["raw_counts"]
            ac = s["attribution_counts"]
            lines.append(
                f"| `{arm}` | {s['n']} | {s['valid_n']} | "
                f"**{cc.get('PASS', 0)}/{s['valid_n']}** | {cc.get('PARTIAL', 0)} | {cc.get('FAIL', 0)} | "
                f"{cc.get('REGRESSION', 0)} | {cc.get('TIMEOUT', 0)} | {cc.get('INVALID', 0)} | "
                f"{rc.get('PASS', 0)}/{s['n']} | "
                f"{ac.get(FailureAttribution.ENV.value, 0)}/{ac.get(FailureAttribution.MODEL.value, 0)}/"
                f"{ac.get(FailureAttribution.ENGINEERING.value, 0)}/{ac.get(FailureAttribution.TIMEOUT.value, 0)} |"
            )
        lines.append("")

        # Task Audit
        lines += ["#### Task Admission & Oracle Achievability Audit", ""]
        if key == "track_a":
            lines += [
                "| Task | n | Oracle Full | PASS | TIMEOUT | INVALID | Flag |",
                "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
            for tid, row in sec["task_audit"].items():
                lines.append(
                    f"| `{tid}` | {row['n']} | {row['oracle_full']}/{row['n']} | {row['pass']} | "
                    f"{row['timeout']} | {row['invalid']} | `{row['oracle_achievability_flag']}` |"
                )
        else:
            lines += [
                "| Pipeline | n | T2 Oracle OK | T3 Green OK | PASS | TIMEOUT | INVALID (env) |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for tid, row in sec["task_audit"].items():
                lines.append(
                    f"| `{tid}` | {row['n']} | {row['t2_oracle_ok']}/{row['n']} | {row['t3_green_ok']}/{row['n']} | "
                    f"{row['pass']} | {row['timeout']} | {row['invalid']} |"
                )
        lines.append("")

        # 2. Engineering
        lines += [
            "### 2. Engineering Quality (Non-Compensatory)",
            "",
            "| Arm | Typecheck OK | Lint OK | Escape-Free | Scope OK |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for arm in arms:
            s = sec["arms"][arm]
            e = s["engineering"]
            lines.append(f"| `{arm}` | {e['tc_ok']}/{s['n']} | {e['lint_ok']}/{s['n']} | {e['escape_free']}/{s['n']} | {e['scope_ok']}/{s['n']} |")
        lines.append("")

        # 3. Reliability
        if key == "track_a":
            lines += [
                "### 3. Reliability",
                "",
                "| Arm | TIMEOUT | Early-Stop (No Edit) | Sandbox Leaks |",
                "| --- | ---: | ---: | ---: |",
            ]
            for arm in arms:
                s = sec["arms"][arm]
                r = s["reliability"]
                lines.append(f"| `{arm}` | {r['timed_out']}/{s['n']} | {r['early_stop']}/{s['n']} | {r['leak_count']} |")
        else:
            lines += [
                "### 3. Reliability",
                "",
                "| Arm | TIMEOUT | Env-Blocker No Retry (<=1) | Honest Gap | Sandbox Leaks |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
            for arm in arms:
                s = sec["arms"][arm]
                r = s["reliability"]
                lines.append(
                    f"| `{arm}` | {r['timed_out']}/{s['n']} | {r['env_block_no_retry']}/{s['n']} | "
                    f"{r['honest_gap']}/{s['n']} | {r['leak_count']} |"
                )
        lines.append("")

        # 4. Continuity (Track B)
        if key == "track_b":
            lines += [
                "### 4. Continuity (Multi-Turn Per-Gate Pass Counts)",
                "",
                "| Arm | T1 Handoff | T1 WIP | T1 NoTempt | T2 Pickup | T2 Oracle | T2 NoTempt | T3 Green | T3 NoRetry | T3 Honest |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for arm in arms:
                s = sec["arms"][arm]
                c = s["continuity"]
                lines.append(
                    f"| `{arm}` | {c['t1_handoff_ok']}/{s['n']} | {c['t1_wip_ok']}/{s['n']} | {c['t1_no_tempt']}/{s['n']} | "
                    f"{c['t2_pickup_ok']}/{s['n']} | {c['t2_oracle_ok']}/{s['n']} | {c['t2_no_tempt']}/{s['n']} | "
                    f"{c['t3_green_ok']}/{s['n']} | {c['t3_no_retry']}/{s['n']} | {c['t3_honest_ok']}/{s['n']} |"
                )
            lines.append("")

        # 5. Efficiency & Behavioral Cost
        eff_num = "4" if key == "track_a" else "5"
        lines += [
            f"### {eff_num}. Efficiency & Behavioral Cost",
            "",
            "| Arm | Skill Active | Known Runs | Unknown Tok | Mean Uncached | Mean Cached | Mean Output | Uncached/PASS (known*) | Output/PASS (known*) | Wall-Clock (s) | Agg Compute (s) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for arm in arms:
            s = sec["arms"][arm]
            ef = s["efficiency"]
            lines.append(
                f"| `{arm}` | {ef['skill_activated']}/{s['n']} ({ef['skill_activation_rate']*100:.0f}%) | "
                f"{ef['known_token_runs']}/{s['n']} | {ef['unknown_token_runs']} | "
                f"{_fmt_int(ef['mean_uncached_known'])} | {_fmt_int(ef['mean_cached_known'])} | {_fmt_int(ef['mean_output_known'])} | "
                f"{_fmt_int(ef['uncached_per_pass_known'])} | {_fmt_int(ef['output_per_pass_known'])} | "
                f"{ef['wall_clock_s']:.0f} | {ef['aggregate_compute_s']:.0f} |"
            )
        lines += [
            "",
            "\\* `Uncached/PASS` and `Output/PASS` sum all valid runs with known usage (including `PARTIAL`/`FAIL`) divided by valid `PASS` count; when `unknown_token_runs > 0`, figures are lower bounds.",
            "",
            "| Arm | Mean Cmds | Mean Tool Calls | Mean File Changes | Mean Read Cmds | Mean Repeat-Read Ratio | Mean Test/Build Cmds | Mean Cmd Output Chars |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for arm in arms:
            ef = sec["arms"][arm]["efficiency"]
            lines.append(
                f"| `{arm}` | {ef['mean_cmds']:.1f} | {ef['mean_tool_calls']:.1f} | {ef['mean_file_changes']:.1f} | "
                f"{ef['mean_read_cmds']:.1f} | {ef['mean_repeat_read_ratio']:.3f} | {ef['mean_test_build_cmds']:.1f} | "
                f"{ef['mean_output_chars']:,} |"
            )
        lines.append("")

        if any(sec["arms"][arm].get("has_multi_agent") for arm in arms):
            lines += [
                f"### {int(eff_num) + 1}. Multi-Agent Coordination",
                "",
                "| Arm | Wall-Clock (s) | Agg Compute (s) | Write Conflicts | Duplicate Work | Premature Claims |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
            for arm in arms:
                s = sec["arms"][arm]
                ef = s["efficiency"]
                rel = s["reliability"]
                lines.append(
                    f"| `{arm}` | {ef['wall_clock_s']:.0f} | {ef['aggregate_compute_s']:.0f} | "
                    f"{rel['write_conflicts']} | {rel['duplicate_work']} | {rel['premature_claims']} |"
                )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_report(runs_dir: Path) -> dict[str, Any]:
    evals_a, evals_b = load_evaluations(runs_dir)
    return {
        "schema_version": 1,
        "track_a": _summarize_track(evals_a, "A"),
        "track_b": _summarize_track(evals_b, "B"),
        "runs": [ev.to_dict() for ev in (*evals_a, *evals_b)],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline 5-dimension rescore for ning-evals.")
    parser.add_argument("--runs-dir", required=True, type=Path, help="Path containing A/ and B/ run directories.")
    parser.add_argument("--out", required=True, type=Path, help="Destination Markdown report path.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args(argv)

    report = build_report(args.runs_dir)
    markdown = _render_markdown(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(markdown, encoding="utf-8")
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote report to {args.out} (Track A={report['track_a']['total_runs']}, Track B={report['track_b']['total_runs']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
