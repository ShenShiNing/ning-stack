# Delivery

Load for PRs, branches/worktrees, review/CI/merge gates, or R2/release/data/access changes; bounded fixes stay on `SKILL.md`'s fast path.

One owner drives each coherent change; reviewers are independent and read-only. Multi-task work: [Continuity](../methods/continuity.md#continue).

## Finish lines and risk

- `local`: committed, proven, reviewed if required. `ready`: gated PR, unmerged. `queued`: reviewed, conflict-free PR in a Merge Train/Queue. `merged`: merged after gate. Order: user → project default → `ready`.
- `full send` picks `merged` (or `queued` for queues); `full stop` picks `ready`. Both grant pushes, own-branch `--force-with-lease`, and safe proofs; `full send` adds enqueueing/gated merge. Excluded: production, data deletion, closing PRs, other branches. [Sensitive surfaces](../../SKILL.md#shared-decisions) still hold at `ready`.
- For `full stop`/`ready`: disable auto-merge before work, recheck before push/handoff, stay out of queues; never merge, enqueue, enable it, or delegate merging.
- Split only independent work (name ownership, blockers, shared state). Child brief: goal, owned paths, acceptance, finish line, PR/auth limits, proof, report (evidence, head SHA).

- **R0** prose (nothing consumes it): format and link checks.
- **R1** bounded change, unchanged public capabilities: relevant tests/repro, affected type/lint.
- **R2** shared contracts/semantics, security, state, concurrency, lifecycle, persistence, broad tooling, or unknown impact: R1 plus risk checks ([Evidence](../methods/evidence.md), Blast radius).

Classify by consumer, not extension; scheduled runs never replace pre-merge proof. For R2, releases, persisted data, or access controls, frame recovery in the note and PR body: regression signal, stop/recover steps, residual data/external effects after revert, and safe-env proof or gap (irreversible recovery retains its own authorization).

## Workspace and change invariants

Follow [Shared decisions](../../SKILL.md#shared-decisions) (`Host safety`, `Scope brake`, `ADR supersession`, `Zero escape hatches`, `Env blockers`). Reuse the task checkout while preserving unrelated work; never touch another worktree's branch (especially `main`), and stop only explicitly spawned PIDs (including lingering local verification processes).

Repro first; smallest change at public seams (red-to-green, [Evidence](../methods/evidence.md); test shared premise after 2 failed fixes). Self-check module boundaries and redundancy before publishing; tie proof to head/base.

## Publish, review, and CI

- `local`: apply [Review](../methods/review.md) to the local commit; no push or remote CI.
- PR: check existing PR, push, open one PR (ready for `ready`/`merged`, draft ahead of automatic queues) so review runs first. Enroll in a queue **only** for authorized `queued` **after** review and per-slice [sensitive-surface](../../SKILL.md#shared-decisions) approval. PR body: problem, change, evidence, model/harness, recovery framing, privacy scan.
- Run [Review](../methods/review.md#scope): deterministic checks + escape-hatch audit first, then risk-tiered fresh read-only review concurrent with CI on pushed head (stricter project order wins).
- Verify findings in source (fix, rebut with evidence, or decline nit/unrelated with reason). Track findings (incl. old bot comments) only when present; unresolved survive pushes. Batch fixes into one push/round.
- Failures: **product** (fix before rerun), **established flake** (rerun once), **env blocker** (confirm once, stop, report gap). Fresh review covers open findings, behavioral fixes, or new scope; exhausted budget is not approval.

## Finish gate and closeout

Fetch and verify latest head:
1. Proof, required review, and GitHub approvals (separate from agent verdict) cover head; no open blocker, should, or change request.
2. `ready`/`merged`: required checks pass (`fast_only`/path-gated aggregates never prove full-suite for higher risk). `queued`: no reported required check failed/cancelled; pre-queue checks pass while queue checks candidate ref. Local proof never replaces remote checks.
3. No conflict; inspect base delta on dependencies/contracts/shared resources ([Evidence](../methods/evidence.md#reuse)); rebase when conflicting/interacting/gated and renew affected proof/review.

GitHub: `scripts/gate.py --repo OWNER/REPO --pr N --head SHA --finish ready|queued|merged` (`--require-label`, `--require-check`; [README](../../README.md#validate)). Checks remote state only—not review quality, scope, or authorization.

- `merged`: pin head (`--match-head-commit` or equivalent), confirm merge. `queued`: confirm enrollment. `ready`: open, auto-merge off. Preserve unmerged and report blockers on failure.
- **Outcome integrity & closeout:** separate delivery finish line from demonstrated real-world outcomes (deployment, live integration, existing-client impact, adoption); never expand authority to close a gap. Report acceptance, proof, review, state, gaps/dependencies, and next verification step; remove clean merged worktrees/branches. Promote separate debt, changed premises ([Design](design.md)), and friction ([Improvement](../methods/improvement.md)). Also: [Continuity](../methods/continuity.md), [Numbers](../methods/evidence.md#numbers).
