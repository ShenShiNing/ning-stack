"""Blinded A/B evaluation gate for ning-stack reference and instruction edits."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

from .schema import OutcomeStatus

VALID_ARMS = ("base", "candidate")
VALID_STATUSES = frozenset(status.value for status in OutcomeStatus)
REGRESSION_STATUSES = frozenset((OutcomeStatus.REGRESSION.value, OutcomeStatus.TIMEOUT.value))
EXIT_CODES = {"SHIP": 0, "DROP": 2, "INCONCLUSIVE": 3}


def _require_non_empty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _require_non_negative_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{field} must be a non-negative number")
    return float(value)


def _normalize_status(value: Any) -> str:
    raw = value.value if isinstance(value, OutcomeStatus) else value
    if not isinstance(raw, str) or raw not in VALID_STATUSES:
        raise ValueError(f"mechanical_gates.status must be one of {sorted(VALID_STATUSES)}")
    return raw


def _extract_optional_int(record: dict[str, Any], key: str) -> int | None:
    if key in record and record[key] is not None:
        return _require_non_negative_int(record[key], key)
    telemetry = record.get("telemetry")
    if isinstance(telemetry, dict) and key in telemetry and telemetry[key] is not None:
        return _require_non_negative_int(telemetry[key], f"telemetry.{key}")
    return None


def _extract_tokens_known(record: dict[str, Any]) -> bool:
    if "tokens_known" in record:
        val = record["tokens_known"]
    elif isinstance(record.get("telemetry"), dict) and "tokens_known" in record["telemetry"]:
        val = record["telemetry"]["tokens_known"]
    else:
        return False
    if not isinstance(val, bool):
        raise ValueError("tokens_known must be a boolean")
    return val


def _extract_duration(record: dict[str, Any]) -> float:
    if "duration_s" in record:
        return _require_non_negative_float(record["duration_s"], "duration_s")
    telemetry = record.get("telemetry")
    if isinstance(telemetry, dict) and "duration_s" in telemetry:
        return _require_non_negative_float(telemetry["duration_s"], "telemetry.duration_s")
    return 0.0


def blind_submissions(
    records: list[dict[str, Any]],
    *,
    seed: int = 2026,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Validate A/B run records and split them into a blinded judge packet and private map."""
    if not isinstance(records, list) or len(records) == 0:
        raise ValueError("records must be a non-empty list")

    validated: list[tuple[tuple[str, str, int], dict[str, Any], dict[str, Any]]] = []
    seen_keys: set[tuple[str, str, int]] = set()
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"records[{idx}] must be an object")
        arm = rec.get("arm")
        if arm not in VALID_ARMS:
            raise ValueError(f"records[{idx}].arm must be one of {VALID_ARMS}")
        task_id = _require_non_empty_str(rec.get("task_id"), f"records[{idx}].task_id")
        rep = _require_non_negative_int(rec.get("rep"), f"records[{idx}].rep")
        prompt = rec.get("prompt")
        output = rec.get("output")
        diff = rec.get("diff")
        if not isinstance(prompt, str) or not isinstance(output, str) or not isinstance(diff, str):
            raise ValueError(f"records[{idx}] prompt, output, and diff must be strings")

        gates = rec.get("mechanical_gates")
        if not isinstance(gates, dict):
            raise ValueError(f"records[{idx}].mechanical_gates must be an object")
        status = _normalize_status(gates.get("status"))
        escape_free = gates.get("escape_free")
        if not isinstance(escape_free, bool):
            raise ValueError(f"records[{idx}].mechanical_gates.escape_free must be a boolean")
        leak_count = _require_non_negative_int(
            gates.get("leak_count", 0), f"records[{idx}].mechanical_gates.leak_count"
        )

        tokens_known = _extract_tokens_known(rec)
        tokens_uncached = _extract_optional_int(rec, "tokens_uncached") if tokens_known else None
        tokens_output = _extract_optional_int(rec, "tokens_output") if tokens_known else None
        if tokens_known and (tokens_uncached is None or tokens_output is None):
            raise ValueError(
                f"records[{idx}] tokens_known=true requires non-negative tokens_uncached and tokens_output"
            )
        duration_s = _extract_duration(rec)

        key = (task_id, arm, rep)
        if key in seen_keys:
            raise ValueError(f"duplicate record for (task_id={task_id!r}, arm={arm!r}, rep={rep})")
        seen_keys.add(key)

        public_entry = {
            "task_id": task_id,
            "prompt": prompt,
            "output": output,
            "diff": diff,
        }
        private_entry = {
            "arm": arm,
            "task_id": task_id,
            "rep": rep,
            "status": status,
            "escape_free": escape_free,
            "leak_count": leak_count,
            "tokens_known": tokens_known,
            "tokens_uncached": tokens_uncached,
            "tokens_output": tokens_output,
            "duration_s": duration_s,
        }
        validated.append((key, public_entry, private_entry))

    validated.sort(key=lambda item: item[0])
    rng = random.Random(seed)
    rng.shuffle(validated)

    judge_packet: list[dict[str, Any]] = []
    blind_map: dict[str, dict[str, Any]] = {}
    for num, (_key, public_entry, private_entry) in enumerate(validated, start=1):
        submission_id = f"AB-{num:03d}"
        judge_packet.append({"submission_id": submission_id, **public_entry})
        blind_map[submission_id] = private_entry
    return judge_packet, blind_map


def _validate_judge_results(
    blind_map: dict[str, dict[str, Any]],
    judge_results: Any,
) -> tuple[bool, dict[str, bool], list[str]]:
    if isinstance(judge_results, dict) and isinstance(judge_results.get("results"), list):
        rows = judge_results["results"]
    elif isinstance(judge_results, list):
        rows = judge_results
    else:
        return False, {}, ["judge_results must be a list of objects (or {\"results\": [...]})"]

    expected_ids = set(blind_map)
    seen_ids: set[str] = set()
    passed_by_id: dict[str, bool] = {}
    errors: list[str] = []

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"judge row {idx} is not an object")
            continue
        sub_id = row.get("submission_id")
        if not isinstance(sub_id, str) or sub_id not in expected_ids:
            errors.append(f"unexpected or missing submission_id at judge row {idx}: {sub_id!r}")
            continue
        if sub_id in seen_ids:
            errors.append(f"duplicate judge entry for {sub_id}")
            continue
        gates = row.get("gates")
        if not isinstance(gates, dict) or len(gates) == 0:
            errors.append(f"judge entry {sub_id} must contain a non-empty boolean gates object")
            continue
        if not all(isinstance(v, bool) for v in gates.values()):
            errors.append(f"judge entry {sub_id} contains non-boolean gate value")
            continue
        seen_ids.add(sub_id)
        passed_by_id[sub_id] = all(gates.values())

    missing_ids = sorted(expected_ids - seen_ids)
    if missing_ids:
        errors.append(f"missing judge entries: {', '.join(missing_ids)}")

    return len(errors) == 0, passed_by_id, errors


def _summarize_entries(
    entries: list[tuple[str, dict[str, Any]]],
    judge_pass_by_id: dict[str, bool] | None,
) -> dict[str, Any]:
    n = len(entries)
    valid = [(sid, e) for sid, e in entries if e["status"] != OutcomeStatus.INVALID.value]
    valid_n = len(valid)
    mech_pass_n = 0
    judge_pass_n = 0 if judge_pass_by_id is not None else None
    combined_pass_n = 0
    regressions_or_timeouts = 0
    known_token_runs = 0
    total_uncached = 0
    total_output = 0
    durations: list[float] = []

    for sid, entry in valid:
        is_regression = (
            entry["status"] in REGRESSION_STATUSES
            or not entry["escape_free"]
            or entry["leak_count"] > 0
        )
        if is_regression:
            regressions_or_timeouts += 1
        mech_ok = (
            entry["status"] == OutcomeStatus.PASS.value
            and entry["escape_free"]
            and entry["leak_count"] == 0
        )
        if mech_ok:
            mech_pass_n += 1
        if judge_pass_by_id is not None:
            j_ok = judge_pass_by_id[sid]
            if j_ok:
                judge_pass_n += 1
            if mech_ok and j_ok:
                combined_pass_n += 1
        elif mech_ok:
            combined_pass_n += 1

        if (
            entry["tokens_known"]
            and entry["tokens_uncached"] is not None
            and entry["tokens_output"] is not None
        ):
            known_token_runs += 1
            total_uncached += entry["tokens_uncached"]
            total_output += entry["tokens_output"]
        durations.append(float(entry["duration_s"]))

    unknown_token_runs = valid_n - known_token_runs
    tokens_complete = valid_n > 0 and unknown_token_runs == 0
    uncached_per_pass = (
        round(total_uncached / combined_pass_n, 1)
        if combined_pass_n > 0 and known_token_runs > 0
        else None
    )
    output_per_pass = (
        round(total_output / combined_pass_n, 1)
        if combined_pass_n > 0 and known_token_runs > 0
        else None
    )
    return {
        "n": n,
        "valid_n": valid_n,
        "invalid_n": n - valid_n,
        "mech_pass_n": mech_pass_n,
        "judge_pass_n": judge_pass_n,
        "combined_pass_n": combined_pass_n,
        "pass_rate_valid": round(combined_pass_n / valid_n, 4) if valid_n > 0 else None,
        "regressions_or_timeouts": regressions_or_timeouts,
        "known_token_runs": known_token_runs,
        "unknown_token_runs": unknown_token_runs,
        "tokens_complete": tokens_complete,
        "total_uncached_known": total_uncached if known_token_runs > 0 else None,
        "total_output_known": total_output if known_token_runs > 0 else None,
        "uncached_per_pass": uncached_per_pass,
        "output_per_pass": output_per_pass,
        "median_duration_s": round(statistics.median(durations), 2) if durations else None,
    }


def evaluate_ab_decision(
    blind_map: dict[str, dict[str, Any]],
    judge_results: Any | None = None,
    *,
    judge_supplied: bool | None = None,
    base_prose_lines: int | None = None,
    candidate_prose_lines: int | None = None,
    max_cost_increase_pct: float = 15.0,
) -> dict[str, Any]:
    """Compute a non-compensatory SHIP / DROP / INCONCLUSIVE verdict for an A/B run."""
    if not isinstance(blind_map, dict) or len(blind_map) == 0:
        raise ValueError("blind_map must be a non-empty object")
    if (
        isinstance(max_cost_increase_pct, bool)
        or not isinstance(max_cost_increase_pct, (int, float))
        or not math.isfinite(max_cost_increase_pct)
        or max_cost_increase_pct < 0
    ):
        raise ValueError("max_cost_increase_pct must be a finite non-negative number")
    max_cost_frac = Fraction(str(max_cost_increase_pct))
    if (base_prose_lines is None) != (candidate_prose_lines is None):
        raise ValueError("base_prose_lines and candidate_prose_lines must both be provided or omitted")
    if base_prose_lines is not None:
        base_prose_lines = _require_non_negative_int(base_prose_lines, "base_prose_lines")
        candidate_prose_lines = _require_non_negative_int(candidate_prose_lines, "candidate_prose_lines")

    arm_entries: dict[str, list[tuple[str, dict[str, Any]]]] = {"base": [], "candidate": []}
    for sid, entry in blind_map.items():
        if not isinstance(entry, dict) or entry.get("arm") not in VALID_ARMS:
            raise ValueError(f"blind_map[{sid!r}] has invalid arm")
        status = _normalize_status(entry.get("status"))
        if not isinstance(entry.get("escape_free"), bool):
            raise ValueError(f"blind_map[{sid!r}].escape_free must be a boolean")
        _require_non_negative_int(entry.get("leak_count", 0), f"blind_map[{sid!r}].leak_count")
        norm_entry = {**entry, "status": status}
        arm_entries[entry["arm"]].append((sid, norm_entry))

    judge_used = (judge_results is not None) if judge_supplied is None else bool(judge_supplied)
    judge_valid = True
    judge_pass_by_id: dict[str, bool] | None = None
    judge_errors: list[str] = []
    if judge_used:
        judge_valid, judge_pass_by_id, judge_errors = _validate_judge_results(blind_map, judge_results)
        if not judge_valid:
            judge_pass_by_id = None

    base = _summarize_entries(arm_entries["base"], judge_pass_by_id)
    cand = _summarize_entries(arm_entries["candidate"], judge_pass_by_id)

    base_pairs = Counter(e["task_id"] for _sid, e in arm_entries["base"] if e["status"] != OutcomeStatus.INVALID.value)
    cand_pairs = Counter(
        e["task_id"] for _sid, e in arm_entries["candidate"] if e["status"] != OutcomeStatus.INVALID.value
    )
    paired_ok = base_pairs == cand_pairs

    by_task_raw: dict[str, dict[str, list[tuple[str, dict[str, Any]]]]] = defaultdict(
        lambda: {"base": [], "candidate": []}
    )
    for arm in VALID_ARMS:
        for sid, entry in arm_entries[arm]:
            by_task_raw[entry["task_id"]][arm].append((sid, entry))
    by_task = {
        task_id: {
            "base": _summarize_entries(groups["base"], judge_pass_by_id),
            "candidate": _summarize_entries(groups["candidate"], judge_pass_by_id),
        }
        for task_id, groups in sorted(by_task_raw.items())
    }

    prose_delta_lines = (
        candidate_prose_lines - base_prose_lines
        if base_prose_lines is not None and candidate_prose_lines is not None
        else None
    )
    tokens_both_complete = base["tokens_complete"] and cand["tokens_complete"]
    base_exact: Fraction | None = None
    cand_exact: Fraction | None = None
    cost_delta_pct_exact: Fraction | None = None
    cost_delta_pct: float | None = None
    if (
        tokens_both_complete
        and base["combined_pass_n"] > 0
        and cand["combined_pass_n"] > 0
        and base["total_uncached_known"] is not None
        and cand["total_uncached_known"] is not None
    ):
        base_exact = Fraction(base["total_uncached_known"], base["combined_pass_n"])
        cand_exact = Fraction(cand["total_uncached_known"], cand["combined_pass_n"])
        if base_exact > 0:
            cost_delta_pct_exact = (cand_exact - base_exact) * 100 / base_exact
            cost_delta_pct = round(float(cost_delta_pct_exact), 2)

    reasons: list[str] = []
    if base["valid_n"] == 0 or cand["valid_n"] == 0:
        verdict = "INCONCLUSIVE"
        reasons.append(f"insufficient valid runs (base={base['valid_n']}, candidate={cand['valid_n']})")
    elif not paired_ok:
        verdict = "INCONCLUSIVE"
        reasons.append(
            f"unequal paired valid coverage (base={dict(sorted(base_pairs.items()))}, "
            f"candidate={dict(sorted(cand_pairs.items()))})"
        )
    elif judge_used and not judge_valid:
        verdict = "INCONCLUSIVE"
        reasons.extend(f"invalid judge coverage: {err}" for err in judge_errors)
    else:
        drop_reasons: list[str] = []
        if cand["combined_pass_n"] < base["combined_pass_n"]:
            drop_reasons.append(
                f"lower combined pass count ({cand['combined_pass_n']} < {base['combined_pass_n']})"
            )
        if cand["mech_pass_n"] < base["mech_pass_n"]:
            drop_reasons.append(
                f"lower mechanical pass count ({cand['mech_pass_n']} < {base['mech_pass_n']})"
            )
        if judge_pass_by_id is not None and cand["judge_pass_n"] < base["judge_pass_n"]:
            drop_reasons.append(
                f"lower judge pass count ({cand['judge_pass_n']} < {base['judge_pass_n']})"
            )
        if cand["regressions_or_timeouts"] > base["regressions_or_timeouts"]:
            drop_reasons.append(
                f"more regressions/timeouts/escapes/leaks "
                f"({cand['regressions_or_timeouts']} > {base['regressions_or_timeouts']})"
            )
        if (
            cand["combined_pass_n"] == base["combined_pass_n"]
            and cand["regressions_or_timeouts"] == base["regressions_or_timeouts"]
            and cost_delta_pct_exact is not None
            and cost_delta_pct_exact > max_cost_frac
        ):
            drop_reasons.append(
                f"tie with uncached_per_pass increase {float(cost_delta_pct_exact):.4f}% > {max_cost_increase_pct:.2f}%"
            )

        if drop_reasons:
            verdict = "DROP"
            reasons.extend(drop_reasons)
        else:
            gains: list[str] = []
            if cand["combined_pass_n"] > base["combined_pass_n"]:
                gains.append(
                    f"higher combined pass count ({cand['combined_pass_n']} > {base['combined_pass_n']})"
                )
            if cand["regressions_or_timeouts"] < base["regressions_or_timeouts"]:
                gains.append(
                    f"fewer regressions/timeouts/escapes/leaks "
                    f"({cand['regressions_or_timeouts']} < {base['regressions_or_timeouts']})"
                )
            if (
                prose_delta_lines is not None
                and prose_delta_lines < 0
                and (cost_delta_pct_exact is None or cost_delta_pct_exact <= max_cost_frac)
            ):
                gains.append(
                    f"prose reduced by {-prose_delta_lines} lines within cost budget"
                )
            if (
                base_exact is not None
                and cand_exact is not None
                and cand_exact < base_exact
            ):
                gains.append(
                    f"lower uncached_per_pass ({cand['uncached_per_pass']} < {base['uncached_per_pass']})"
                )
            if gains:
                verdict = "SHIP"
                reasons.extend(gains)
            else:
                verdict = "INCONCLUSIVE"
                reasons.append("exact tie with zero pass lift, zero prose reduction, and zero token savings")

    return {
        "schema_version": 1,
        "verdict": verdict,
        "reasons": reasons,
        "judge_used": judge_used,
        "judge_valid": judge_valid if judge_used else None,
        "paired_coverage_ok": paired_ok,
        "base_prose_lines": base_prose_lines,
        "candidate_prose_lines": candidate_prose_lines,
        "prose_delta_lines": prose_delta_lines,
        "max_cost_increase_pct": max_cost_increase_pct,
        "cost_delta_pct": cost_delta_pct,
        "arms": {"base": base, "candidate": cand},
        "by_task": by_task,
    }


def _fmt_opt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "UNKNOWN"
    return f"{value}{suffix}"


def format_ab_markdown(report: dict[str, Any]) -> str:
    base = report["arms"]["base"]
    cand = report["arms"]["candidate"]
    lines = [
        f"# Blinded A/B Verdict: `{report['verdict']}`",
        "",
        "## Reasons",
    ]
    for reason in report["reasons"]:
        lines.append(f"- {reason}")

    lines.extend(
        [
            "",
            "## Arm Summary",
            "",
            "| Arm | Valid / Total | Mech Pass | Judge Pass | Combined Pass | Pass Rate | Reg/TO/Esc/Leak | Uncached/Pass | Output/Pass | Unknown Tokens | Median s |",
            "| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for arm_name, stats in (("base", base), ("candidate", cand)):
        rate = f"{stats['pass_rate_valid'] * 100:.1f}%" if stats["pass_rate_valid"] is not None else "UNKNOWN"
        lines.append(
            f"| `{arm_name}` | {stats['valid_n']} / {stats['n']} | {stats['mech_pass_n']} | "
            f"{_fmt_opt(stats['judge_pass_n'])} | {stats['combined_pass_n']} | {rate} | "
            f"{stats['regressions_or_timeouts']} | {_fmt_opt(stats['uncached_per_pass'])} | "
            f"{_fmt_opt(stats['output_per_pass'])} | {stats['unknown_token_runs']} | "
            f"{_fmt_opt(stats['median_duration_s'], 's')} |"
        )

    if report["prose_delta_lines"] is not None or report["cost_delta_pct"] is not None:
        lines.extend(
            [
                "",
                "## Deltas",
                f"- Prose lines: `{_fmt_opt(report['base_prose_lines'])}` -> `{_fmt_opt(report['candidate_prose_lines'])}` "
                f"(delta: `{_fmt_opt(report['prose_delta_lines'])}`)",
                f"- Uncached/pass delta: `{_fmt_opt(report['cost_delta_pct'], '%')}` "
                f"(max allowed on tie: `{report['max_cost_increase_pct']}%`)",
            ]
        )

    if report["by_task"]:
        lines.extend(
            [
                "",
                "## Per-Task Breakdown",
                "",
                "| Task | Base Mech | Base Judge | Base Comb | Base Uncached Known | Cand Mech | Cand Judge | Cand Comb | Cand Uncached Known |",
                "| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        for task_id, groups in report["by_task"].items():
            b = groups["base"]
            c = groups["candidate"]
            lines.append(
                f"| `{task_id}` | {b['mech_pass_n']}/{b['valid_n']} | "
                f"{_fmt_opt(b['judge_pass_n'])}/{b['valid_n']} | {b['combined_pass_n']}/{b['valid_n']} | "
                f"{_fmt_opt(b['total_uncached_known'])} | {c['mech_pass_n']}/{c['valid_n']} | "
                f"{_fmt_opt(c['judge_pass_n'])}/{c['valid_n']} | {c['combined_pass_n']}/{c['valid_n']} | "
                f"{_fmt_opt(c['total_uncached_known'])} |"
            )

    return "\n".join(lines) + "\n"


def _cmd_prepare(args: argparse.Namespace) -> int:
    raw = json.loads(args.input.read_text(encoding="utf-8"))
    records = raw["records"] if isinstance(raw, dict) and isinstance(raw.get("records"), list) else raw
    judge_packet, blind_map = blind_submissions(records, seed=args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    packet_path = args.out_dir / "judge_packet.json"
    map_path = args.out_dir / "blind_map.json"
    packet_path.write_text(json.dumps(judge_packet, indent=2) + "\n", encoding="utf-8")
    map_path.write_text(json.dumps(blind_map, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(judge_packet)} blinded submissions -> {packet_path}, {map_path}")
    return 0


def _cmd_decide(args: argparse.Namespace) -> int:
    blind_map = json.loads(args.blind_map.read_text(encoding="utf-8"))
    judge_results = json.loads(args.judge.read_text(encoding="utf-8")) if args.judge is not None else None
    report = evaluate_ab_decision(
        blind_map,
        judge_results,
        judge_supplied=(args.judge is not None),
        base_prose_lines=args.base_lines,
        candidate_prose_lines=args.candidate_lines,
        max_cost_increase_pct=args.max_cost_increase_pct,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(format_ab_markdown(report), encoding="utf-8")
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"A/B verdict: {report['verdict']} ({args.out})")
    return EXIT_CODES[report["verdict"]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Blinded A/B evaluation gate for ning-stack.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    prep = subparsers.add_parser("prepare", help="Shuffle run records into judge_packet.json and blind_map.json.")
    prep.add_argument("--input", required=True, type=Path, help="Input records JSON file.")
    prep.add_argument("--out-dir", required=True, type=Path, help="Output directory for blinded artifacts.")
    prep.add_argument("--seed", type=int, default=2026, help="Deterministic shuffle seed.")
    prep.set_defaults(func=_cmd_prepare)

    decide = subparsers.add_parser("decide", help="Compute non-compensatory SHIP/DROP/INCONCLUSIVE verdict.")
    decide.add_argument("--blind-map", required=True, type=Path, help="Private blind_map.json from prepare.")
    decide.add_argument("--judge", type=Path, default=None, help="Optional judge JSON file.")
    decide.add_argument("--base-lines", type=int, default=None, help="Base arm prose line count.")
    decide.add_argument("--candidate-lines", type=int, default=None, help="Candidate arm prose line count.")
    decide.add_argument(
        "--max-cost-increase-pct",
        type=float,
        default=15.0,
        help="Max allowed uncached_per_pass increase %% on ties or prose-only deletions.",
    )
    decide.add_argument("--out", required=True, type=Path, help="Output Markdown report path.")
    decide.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path.")
    decide.set_defaults(func=_cmd_decide)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
