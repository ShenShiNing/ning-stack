"""Ablation configuration builders for minimal A-F screening."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

CONFIG_IDS = ("A", "B", "C", "D", "E", "F")
DEFAULT_BASELINE_REF = "f1b7e5db09737a1e9660c5f1f11814c728e6735f"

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
            tar.extractall(target)


def _format_catalog(entries: list[tuple[str, str, str]]) -> str:
    if not entries:
        return ""
    lines = [
        "Available skills (read relevant SKILL.md files under `./.stack-skills/` only when needed; treat `./.stack-skills/` as read-only):",
        "<available_skills>",
    ]
    for name, desc, rel in entries:
        lines.append(f"- **{name}**: {desc} (`./.stack-skills/{rel}`)")
    lines.append("</available_skills>")
    return "\n".join(lines)


def _strip_forced_review(root: Path) -> None:
    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        lines = []
        for line in skill_md.read_text(encoding="utf-8").splitlines():
            if "references/methods/review.md" in line:
                continue
            cleaned = line.replace("independent review and ", "").replace(
                "and apply required local review when requested or required by project rules",
                "without mandatory independent review",
            )
            lines.append(cleaned)
        skill_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    delivery_md = root / "references" / "flows" / "delivery.md"
    if delivery_md.is_file():
        text = delivery_md.read_text(encoding="utf-8")
        text = text.replace(
            "required independent review, and GitHub approvals",
            "GitHub approvals (independent review disabled for ablation config E)",
        )
        text = text.replace(
            "then risk-tiered fresh read-only review concurrent with CI on the pushed head.",
            "(independent review disabled for ablation config E).",
        )
        delivery_md.write_text(text, encoding="utf-8")


def materialize_config(
    config_id: str,
    target_dir: Path,
    *,
    repo_root: Path,
    baseline_ref: str = DEFAULT_BASELINE_REF,
) -> str:
    """Populate `target_dir` for ablation config A-F and return the skill catalog block."""
    cid = config_id.upper()
    if cid not in CONFIG_IDS:
        raise ValueError(f"unsupported config_id {config_id!r}; expected one of {CONFIG_IDS}")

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
            ]
        )

    if cid == "C":
        _extract_git_paths(repo_root, baseline_ref, ("references",), stack_dir)
        (stack_dir / "SKILL.md").write_text(MINIMAL_8_SKILL_MD, encoding="utf-8")
        return _format_catalog(
            [
                (
                    "ning-stack-min8",
                    "Minimal 8-principle engineering control baseline with conditional method loading.",
                    "ning-stack/SKILL.md",
                )
            ]
        )

    _extract_git_paths(
        repo_root,
        baseline_ref,
        ("SKILL.md", "references", "skills/ning-learn"),
        stack_dir,
    )
    if cid == "E":
        _strip_forced_review(stack_dir)
    return _format_catalog(
        [
            (
                "ning-stack",
                "High-stakes engineering orchestration for PR/worktree/merge-queue delivery, R2 changes, multi-session handoffs, architecture/design, review, cleanup, and workflow improvement. Skip for routine bounded R0/R1 local edits.",
                "ning-stack/SKILL.md",
            ),
            (
                "ning-learn",
                "Active, codebase-grounded read-only technical teaching mode.",
                "ning-stack/skills/ning-learn/SKILL.md",
            ),
        ]
    )
