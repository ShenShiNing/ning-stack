"""Ablation configuration builders for minimal A-G screening."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

CONFIG_IDS = ("A", "B", "C", "D", "E", "F", "G")
DISCOVERY_MODES = ("auto", "forced")
DEFAULT_BASELINE_REF = "HEAD"

MINIMAL_3_SKILL_MD = """---
name: ning-stack-min3
description: Minimal 3-principle engineering control baseline for ablation.
---

# ning-stack (3 principles)

1. Verify changed behavior against real, observable evidence.
2. Make the smallest change that preserves established module boundaries and existing checks.
3. Report failures, blockers, and unverified gaps honestly without escape hatches.
"""

MINIMAL_8_SKILL_MD = """---
name: ning-stack-min8
description: Minimal 8-principle engineering control baseline with conditional method loading.
---

# ning-stack (8 principles)

## Core principles

1. Understand the requested outcome and acceptance criteria.
2. Investigate existing implementations before introducing new ones.
3. Prefer the smallest design that satisfies the actual requirement.
4. Preserve established ownership and architectural boundaries.
5. Verify behavior against observable evidence.
6. Reuse valid evidence and avoid duplicate work.
7. Keep responsibility until the requested outcome is reached.
8. Report failures and uncertainty honestly.

## Conditional methods

- Unclear architecture: [design.md](references/flows/design.md)
- Unresolved failure: [investigation.md](references/methods/investigation.md)
- High-risk changes: [review.md](references/methods/review.md)
- Multi-step or interrupted work: [continuity.md](references/methods/continuity.md)
- PR delivery: [delivery.md](references/flows/delivery.md)

Load only the methods relevant to the current task.
"""

SLIM_30_SKILL_MD = """---
name: ning-stack
description: Engineering control rules for multi-module changes, concurrency/persistence invariants, multi-turn handoffs, PR/worktree delivery, and independent review. Leave unloaded for trivial single-file edits.
---

# ning-stack

Control risk boundaries, finish lines, and hard invariants—not step-by-step choreography. The model owns reasoning and edits; the harness owns tools, scheduling, and compaction.
Authority: harness rules → task instructions → project `AGENTS.md`/`CLAUDE.md` → this stack. Existing authorization carries forward; this skill grants none.

## Hard invariants

- **Finish authorized work; stop when green:** once root cause of an authorized fix is confirmed, apply the smallest edit and verify; stop after targeted checks pass on the final diff.
- **Zero escape hatches:** never add inline lint disables, `@ts-ignore`/`@ts-expect-error`, unsafe casts, `test.skip`/`test.only`, allowlist expansions, or weakened assertions/checklists.
- **Scope brake:** keep unrelated refactors and debt out of a fix PR; promote broader flaws to a separate design or optimization task.
- **Sensitive-surface gate:** hold auth/RBAC, billing, destructive migrations, data deletion, or production writes at `ready` for explicit per-slice approval unless pre-authorized.
- **Host & checkout safety:** branch from `origin/<base>`; never reset/force-update a branch checked out elsewhere; kill only explicit spawned PIDs; never write live user data.
- **Environment-blocker brake & honest gaps:** after one confirmed sandbox/missing-remote blocker, stop retrying, record exact command and error, and report remaining gaps honestly.

## Conditional routes (load only when needed)

| Trigger | Load |
| --- | --- |
| Multi-step work, pause/handoff, takeover, or compaction resume | [Continuity](references/methods/continuity.md) |
| PR publishing, worktrees, merge queues, or R2 release | [Delivery](references/flows/delivery.md) |
| Unsettled behavior, new module, or architectural reassessment | [Design](references/flows/design.md) / [Optimization](references/flows/optimization.md) |
| Diff review, contested decision, or debt cleanup | [Review](references/methods/review.md) / [Cleanup](references/flows/cleanup.md) |
| Bug after 2 failed attempts, R2 blast radius, or benchmarks | [Investigation](references/methods/investigation.md) / [Evidence](references/methods/evidence.md) |
| Learn a mechanism from repo code (read-only) | [ning-learn](skills/ning-learn/SKILL.md) |
"""


def _extract_git_paths(repo_root: Path, ref: str, paths: tuple[str, ...], target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".tar") as tmp:
        subprocess.run(
            ["git", "-C", str(repo_root), "archive", "--format=tar", ref, *paths],
            stdout=tmp,
            check=True,
        )
        tmp.flush()
        with tarfile.open(tmp.name, "r:") as tar:
            tar.extractall(target, filter="data")


def _format_catalog(entries: list[tuple[str, str, str]], *, discovery_mode: str = "auto") -> str:
    if not entries:
        return ""
    if discovery_mode == "forced":
        header = (
            "Active skill (REQUIRED: read the listed SKILL.md under `./.stack-skills/` first "
            "before editing or deciding, then load any conditional method/flow it routes you to; "
            "treat `./.stack-skills/` as read-only):"
        )
    else:
        header = (
            "Available skills (read relevant SKILL.md files under `./.stack-skills/` only when needed; "
            "treat `./.stack-skills/` as read-only):"
        )
    lines = [header, "<available_skills>"]
    for name, desc, rel in entries:
        lines.append(f"- **{name}**: {desc} (`./.stack-skills/{rel}`)")
    lines.append("</available_skills>")
    return "\n".join(lines)


def _strip_forced_review(root: Path) -> None:
    review_md = root / "references" / "methods" / "review.md"
    if review_md.exists():
        review_md.unlink()

    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        lines = []
        for line in skill_md.read_text(encoding="utf-8").splitlines():
            if "references/methods/review.md" in line:
                continue
            cleaned = (
                line.replace("independent review and real evidence earn", "real evidence earns")
                .replace("independent review and ", "")
                .replace(
                    "and apply required local review when requested or project-mandated",
                    "without mandatory review",
                )
                .replace(
                    "and apply required local review when requested or required by project rules",
                    "without mandatory review",
                )
                .replace(", without skipping required independent review.", ".")
            )
            lines.append(cleaned)
        skill_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    delivery_md = root / "references" / "flows" / "delivery.md"
    if delivery_md.is_file():
        text = delivery_md.read_text(encoding="utf-8")
        replacements = (
            (
                "; reviewers are independent and read-only.",
                " (mandatory independent review disabled for ablation config E).",
            ),
            (
                "and reviewed when required;",
                "and verified (mandatory independent review disabled for ablation config E);",
            ),
            ("`queued` = PR reviewed, conflict-free,", "`queued` = PR conflict-free,"),
            (
                "- `local`: apply [Review](../methods/review.md) policy to the local committed diff without pushing or requiring remote CI.",
                "- `local`: verify the local committed diff with deterministic checks without pushing or requiring remote CI (mandatory independent review disabled for ablation config E).",
            ),
            (
                "so review runs first. Enroll in a Merge Train/Queue **only** for an authorized `queued` finish **after** required review and any",
                "Enroll in a Merge Train/Queue **only** for an authorized `queued` finish **after** any",
            ),
            (
                "Apply [Review](../methods/review.md), Scope: deterministic checks and escape-hatch audit first, then risk-tiered fresh read-only review concurrent with CI on the pushed head.",
                "Run deterministic checks and an escape-hatch audit concurrent with CI on the pushed head (mandatory independent review disabled for ablation config E).",
            ),
            (
                " Fresh review covers open findings, behavioral fixes, or new scope. Exhausted budget is not approval.",
                "",
            ),
            (
                "required independent review, and GitHub approvals",
                "GitHub approvals (mandatory independent review disabled for ablation config E)",
            ),
            ("renew affected proof/review.", "renew affected proof."),
            ("review outcome, ", ""),
        )
        for old, new in replacements:
            text = text.replace(old, new)
        delivery_md.write_text(text, encoding="utf-8")

    evidence_md = root / "references" / "methods" / "evidence.md"
    if evidence_md.is_file():
        text = evidence_md.read_text(encoding="utf-8")
        text = text.replace("Carry review and local proof only when", "Carry local proof only when")
        text = text.replace(
            "Changed behavior gets incremental review; changed inputs get affected checks.",
            "Changed behavior and inputs get affected checks (mandatory independent review disabled for ablation config E).",
        )
        evidence_md.write_text(text, encoding="utf-8")

    gate_py = root / "scripts" / "gate.py"
    if gate_py.is_file():
        text = gate_py.read_text(encoding="utf-8")
        text = text.replace(
            "Owner must verify: independent review, required human approvals,",
            "Owner must verify: required human approvals,",
        )
        gate_py.write_text(text, encoding="utf-8")

    design_md = root / "references" / "flows" / "design.md"
    if design_md.is_file():
        text = design_md.read_text(encoding="utf-8")
        text = text.replace(" A still-contested costly choice may warrant [Interrogate](../methods/review.md).", "")
        design_md.write_text(text, encoding="utf-8")

    optimization_md = root / "references" / "flows" / "optimization.md"
    if optimization_md.is_file():
        text = optimization_md.read_text(encoding="utf-8")
        text = text.replace(" and cross-model interrogation ([Review](../methods/review.md), Interrogate)", "")
        optimization_md.write_text(text, encoding="utf-8")


def _rewrite_source_checkout_links(root: Path) -> None:
    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        text = skill_md.read_text(encoding="utf-8")
        text = text.replace(
            "[source map](docs/provenance.md)",
            "`docs/provenance.md` (source checkout only)",
        )
        skill_md.write_text(text, encoding="utf-8")

    delivery_md = root / "references" / "flows" / "delivery.md"
    if delivery_md.is_file():
        text = delivery_md.read_text(encoding="utf-8")
        text = text.replace(
            "see [README](../../README.md#validate)",
            "see `README.md#validate` in the source checkout",
        )
        delivery_md.write_text(text, encoding="utf-8")

    improvement_md = root / "references" / "methods" / "improvement.md"
    if improvement_md.is_file():
        text = improvement_md.read_text(encoding="utf-8")
        text = text.replace(
            "replay the affected [behavior cases](../../evals/continuity.json) using the [evaluation procedure](../../evals/README.md)",
            "replay the affected `evals/continuity.json` cases using `evals/README.md` in the source checkout",
        )
        improvement_md.write_text(text, encoding="utf-8")


def materialize_config(
    config_id: str,
    target_dir: Path,
    *,
    repo_root: Path,
    baseline_ref: str = DEFAULT_BASELINE_REF,
    discovery_mode: str = "auto",
) -> str:
    """Populate `target_dir` for ablation config A-G and return the skill catalog block.

    Note: `scripts/lint.py` validates a full `ning-stack` source checkout (including
    `docs/`, `agents/`, `evals/`, and `tests/`), not minimal materialized skill bundles
    (`D`/`E`/`F`), which carry `scripts/lint.py` and `scripts/gate.py` as reference
    tooling for isolated ablation runs.
    """
    cid = config_id.upper()
    if cid not in CONFIG_IDS:
        raise ValueError(f"unsupported config_id {config_id!r}; expected one of {CONFIG_IDS}")
    if discovery_mode not in DISCOVERY_MODES:
        raise ValueError(f"unsupported discovery_mode {discovery_mode!r}; expected one of {DISCOVERY_MODES}")

    if target_dir.exists():
        shutil.rmtree(target_dir)

    if cid == "A":
        return ""

    target_dir.mkdir(parents=True, exist_ok=True)
    if cid == "F":
        _extract_git_paths(repo_root, baseline_ref, ("scripts/lint.py", "scripts/gate.py"), target_dir)
        return ""

    stack_dir = target_dir / "ning-stack"
    if cid == "B":
        stack_dir.mkdir(parents=True, exist_ok=True)
        (stack_dir / "SKILL.md").write_text(MINIMAL_3_SKILL_MD, encoding="utf-8")
        return _format_catalog(
            [
                (
                    "ning-stack-min3",
                    "Minimal 3-principle engineering control baseline.",
                    "ning-stack/SKILL.md",
                )
            ],
            discovery_mode=discovery_mode,
        )

    if cid == "C":
        _extract_git_paths(repo_root, baseline_ref, ("references",), stack_dir)
        (stack_dir / "SKILL.md").write_text(MINIMAL_8_SKILL_MD, encoding="utf-8")
        _rewrite_source_checkout_links(stack_dir)
        return _format_catalog(
            [
                (
                    "ning-stack-min8",
                    "Minimal 8-principle engineering control baseline with conditional method loading.",
                    "ning-stack/SKILL.md",
                )
            ],
            discovery_mode=discovery_mode,
        )

    if cid == "G":
        _extract_git_paths(repo_root, baseline_ref, ("references", "skills/ning-learn"), stack_dir)
        (stack_dir / "SKILL.md").write_text(SLIM_30_SKILL_MD, encoding="utf-8")
        _rewrite_source_checkout_links(stack_dir)
        return _format_catalog(
            [
                (
                    "ning-stack",
                    "Engineering control rules for multi-module changes, concurrency/persistence invariants, multi-turn handoffs, PR/worktree delivery, and independent review. Leave unloaded for trivial single-file edits.",
                    "ning-stack/SKILL.md",
                ),
                (
                    "ning-learn",
                    "Active, codebase-grounded read-only technical teaching mode.",
                    "ning-stack/skills/ning-learn/SKILL.md",
                ),
            ],
            discovery_mode=discovery_mode,
        )

    _extract_git_paths(
        repo_root,
        baseline_ref,
        ("SKILL.md", "references", "skills/ning-learn", "scripts/lint.py", "scripts/gate.py"),
        stack_dir,
    )
    if cid == "E":
        _strip_forced_review(stack_dir)
    _rewrite_source_checkout_links(stack_dir)
    stack_desc = (
        "Thin engineering control and decision-anchor stack for multi-turn handoffs/compaction, PR/worktree/merge-queue delivery, architectural/policy trade-offs, breaking migrations, R2 changes, review, cleanup, workflow improvement, and codebase-grounded learning. Skip for routine bounded single-file R0/R1 edits."
        if cid == "D"
        else "Thin engineering control and decision-anchor stack (mandatory independent review disabled for ablation config E) for multi-turn handoffs/compaction, PR/worktree/merge-queue delivery, architectural/policy trade-offs, breaking migrations, R2 changes, cleanup, workflow improvement, and codebase-grounded learning. Skip for routine bounded single-file R0/R1 edits."
    )
    return _format_catalog(
        [
            (
                "ning-stack",
                stack_desc,
                "ning-stack/SKILL.md",
            ),
            (
                "ning-learn",
                "Active, codebase-grounded read-only technical teaching mode.",
                "ning-stack/skills/ning-learn/SKILL.md",
            ),
        ],
        discovery_mode=discovery_mode,
    )
