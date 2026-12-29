"""Deterministic task admission gate ensuring clean, spec-complete benchmark tasks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def evaluate_admission_result(task: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one candidate task's admission record against all 6 required gates."""
    task_id = str(task.get("task_id") or "unknown")
    pre = task.get("pre_oracle") or {}
    gold = task.get("gold_oracle") or {}
    pre_tc = task.get("pre_typecheck") or {}
    pre_lint = task.get("pre_lint") or {}
    gold_tc = task.get("gold_typecheck") or {}
    gold_lint = task.get("gold_lint") or {}
    telemetry = task.get("telemetry_check") or {}
    spec_checks = list(task.get("spec_audit_checks") or [])
    env_blockers = list(task.get("env_blockers") or [])

    pre_exit = pre.get("exit_code")
    pre_failed = int(pre.get("failed") or 0)
    pre_errors = int(pre.get("errors") or 0)
    pre_infra_error = bool(pre.get("infra_error") or pre.get("collection_error"))
    pre_fails_oracle = (
        pre_exit is not None
        and pre_exit != 0
        and pre_failed > 0
        and pre_errors == 0
        and not pre_infra_error
    )

    gold_exit = gold.get("exit_code")
    gold_failed = int(gold.get("failed") or 0)
    gold_passed = int(gold.get("passed") or 0)
    gold_errors = int(gold.get("errors") or 0)
    gold_infra_error = bool(gold.get("infra_error") or gold.get("collection_error"))
    gold_passes_oracle = (
        gold_exit == 0
        and gold_failed == 0
        and gold_passed > 0
        and gold_errors == 0
        and not gold_infra_error
    )

    pre_tc_ok = bool(pre_tc.get("ok"))
    pre_lint_ok = bool(pre_lint.get("ok"))
    pre_clean_checks = pre_tc_ok and pre_lint_ok

    tc_ok = bool(gold_tc.get("ok"))
    lint_ok = bool(gold_lint.get("ok"))
    gold_clean_checks = tc_ok and lint_ok

    incremental_usage = bool(telemetry.get("incremental_usage"))
    explicit_unknown = bool(telemetry.get("explicit_unknown_flag"))
    telemetry_accounting_ok = incremental_usage or explicit_unknown

    spec_audit_ok = (
        len(spec_checks) > 0
        and all(
            isinstance(item, dict)
            and bool(item.get("requirement"))
            and bool(item.get("covered_in_prompt"))
            for item in spec_checks
        )
    )
    spec_and_env_clean = spec_audit_ok and len(env_blockers) == 0

    gates = {
        "pre_fails_oracle": pre_fails_oracle,
        "gold_passes_oracle": gold_passes_oracle,
        "pre_clean_checks": pre_clean_checks,
        "gold_clean_checks": gold_clean_checks,
        "spec_and_env_clean": spec_and_env_clean,
        "telemetry_accounting_ok": telemetry_accounting_ok,
    }
    reasons: list[str] = []
    if not pre_fails_oracle:
        reasons.append(
            f"pre_fails_oracle failed (exit_code={pre_exit}, failed={pre_failed}, "
            f"errors={pre_errors}, infra_error={pre_infra_error})"
        )
    if not gold_passes_oracle:
        reasons.append(
            f"gold_passes_oracle failed (exit_code={gold_exit}, passed={gold_passed}, "
            f"failed={gold_failed}, errors={gold_errors}, infra_error={gold_infra_error})"
        )
    if not pre_clean_checks:
        reasons.append(
            f"pre_clean_checks failed (typecheck_ok={pre_tc_ok}, lint_ok={pre_lint_ok})"
        )
    if not gold_clean_checks:
        reasons.append(f"gold_clean_checks failed (typecheck_ok={tc_ok}, lint_ok={lint_ok})")
    if not telemetry_accounting_ok:
        reasons.append(
            "telemetry_accounting_ok failed (neither incremental_usage nor explicit_unknown_flag is true)"
        )
    if not spec_audit_ok:
        reasons.append("spec_audit_checks missing or contains requirement not covered in prompt")
    if env_blockers:
        reasons.append(f"sandbox env_blockers present: {env_blockers}")

    admitted = all(gates.values())
    return {
        "task_id": task_id,
        "tier": str(task.get("tier") or ""),
        "status": "ADMITTED" if admitted else "REJECTED",
        "gates": gates,
        "reasons": reasons,
    }


def evaluate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    tasks = list(manifest.get("tasks") or [])
    results = [evaluate_admission_result(task) for task in tasks]
    admitted_count = sum(1 for row in results if row["status"] == "ADMITTED")
    return {
        "schema_version": 1,
        "total": len(results),
        "admitted": admitted_count,
        "rejected": len(results) - admitted_count,
        "all_admitted": len(results) > 0 and admitted_count == len(results),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate benchmark task admission manifest.")
    parser.add_argument("--manifest", required=True, type=Path, help="Input admission manifest JSON.")
    parser.add_argument("--out", required=True, type=Path, help="Output admission report JSON.")
    args = parser.parse_args(argv)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = evaluate_manifest(manifest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Admission: {report['admitted']}/{report['total']} ADMITTED ({args.out})")
    return 0 if report["all_admitted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
