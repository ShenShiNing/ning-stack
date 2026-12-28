"""Deterministic task admission gate ensuring clean, spec-complete benchmark tasks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def evaluate_admission_result(task: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one candidate task's admission record against all 4 required gates."""
    task_id = str(task.get("task_id") or "unknown")
    pre = task.get("pre_oracle") or {}
    gold = task.get("gold_oracle") or {}
    gold_tc = task.get("gold_typecheck") or {}
    gold_lint = task.get("gold_lint") or {}
    spec_checks = list(task.get("spec_audit_checks") or [])
    env_blockers = list(task.get("env_blockers") or [])

    pre_exit = pre.get("exit_code")
    pre_failed = int(pre.get("failed") or 0)
    pre_fails_oracle = (pre_exit is not None and pre_exit != 0) or pre_failed > 0

    gold_exit = gold.get("exit_code")
    gold_failed = int(gold.get("failed") or 0)
    gold_passed = int(gold.get("passed") or 0)
    gold_passes_oracle = gold_exit == 0 and gold_failed == 0 and gold_passed > 0

    tc_ok = bool(gold_tc.get("ok"))
    lint_ok = bool(gold_lint.get("ok"))
    gold_clean_checks = tc_ok and lint_ok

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
        "gold_clean_checks": gold_clean_checks,
        "spec_and_env_clean": spec_and_env_clean,
    }
    reasons: list[str] = []
    if not pre_fails_oracle:
        reasons.append(f"pre_fails_oracle failed (exit_code={pre_exit}, failed={pre_failed})")
    if not gold_passes_oracle:
        reasons.append(
            f"gold_passes_oracle failed (exit_code={gold_exit}, passed={gold_passed}, failed={gold_failed})"
        )
    if not gold_clean_checks:
        reasons.append(f"gold_clean_checks failed (typecheck_ok={tc_ok}, lint_ok={lint_ok})")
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
