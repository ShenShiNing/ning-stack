# Delivery

Load for PR publishing, branch/worktree lifecycles, review/CI/merge gates, or R2/release/data/access-control changes. Bounded local fixes stay on the `SKILL.md` fast path.

One owner carries each coherent change to its finish line; reviewers are independent and read-only. For multi-task work, also apply [Continuity, Continue](../methods/continuity.md#continue).

## Finish lines and risk

`local` = committed, proven, and reviewed when required; `ready` = PR passes its gate, left unmerged; `queued` = PR reviewed, conflict-free, and enrolled in a Merge Train or Merge Queue; `merged` = merged after the gate. Order: user instructions → project default → `ready`.

- `full send` selects `merged`, or `queued` when the project lands through a Merge Train/Queue. `full stop` selects `ready`. Both authorize this task's pushes, own-branch `--force-with-lease`, and safe proof runs; `full send` also authorizes enqueueing or the gated merge. Production, data deletion, closing PRs, and other branches stay outside these grants, and the [sensitive-surface gate](../../SKILL.md#shared-decisions) still holds high-risk slices at `ready`.
- For `full stop` or any `ready` finish, leave auto-merge off and stay out of merge queues (disable before work; recheck before each push and handoff). Never merge, enqueue, enable auto-merge, or delegate a merge.
- Split only genuinely independent work; name ownership, blocking steps, and shared state. Give each child a standalone brief: goal, owned paths, acceptance, finish line, PR/auth limits, proof, and report with evidence and head SHA.

| Risk | Local proof |
| --- | --- |
| R0 prose (no code, config, or build consumes it) | scoped format and link checks |
| R1 bounded behavior or wiring unchanged public capabilities | relevant tests/repro, affected type and lint checks |
| R2 shared contracts/semantics, security, state, concurrency, lifecycle, persistence, broad tooling, or unknown impact | R1 plus checks for affected risks; read [Evidence](../methods/evidence.md), Blast radius |

Classify instructions by what consuming them changes, not file extension. Scheduled runs never replace required pre-merge proof. For R2, releases, persisted data, or access controls, frame recovery in the existing note and PR body: regression signal, how to stop/recover, residual data/external effects after revert, and safe-environment proof (or unverified gap). Irreversible recovery steps retain their own authorization.

## Workspace and change invariants

- Reuse the task's safe checkout; preserve the user's primary checkout and unrelated work. Create task branches directly from `origin/<base>` and never reset or force-update a branch checked out in another worktree (especially `main`).
- Never kill processes by broad name or path pattern (for example `pkill -f`); stop only explicit spawned PIDs. Never write to live user data directories.
- Repro bugs before fixing; make the smallest change at existing public seams (red-to-green vertical slices for behavior changes; see [Evidence](../methods/evidence.md); after 2 failed fixes sharing a premise, test the premise first). Keep proof tied to tested head/base.
- Enforce the `SKILL.md` shared invariants: **scope brake**, **ADR supersession**, **zero escape hatches**, and **environment-blocker brake** (stop after one confirmed sandbox/missing-base blocker; report exact error as a gap).

## Publish, review, and CI

- `local`: apply [Review](../methods/review.md) policy to the local committed diff without pushing or requiring remote CI.
- PR finish: check for an existing PR, push, and open one PR (ready for `ready`/`merged`, or draft ahead of an automatic queue) so review runs first. Enroll in a Merge Train/Queue **only** for an authorized `queued` finish **after** required review and any [sensitive-surface gate](../../SKILL.md#shared-decisions) per-slice approval pass. PR body carries problem, change, evidence, model/harness, framed recovery guidance, and privacy scan.
- Apply [Review](../methods/review.md), Scope: deterministic checks and escape-hatch audit first, then risk-tiered fresh read-only review concurrent with CI on the pushed head. Stricter project ordering wins.
- Verify findings against source: fix real defects, disagree with evidence, or decline nits/unrelated scope with a reason. Track findings (including older bot comments) only when present; unresolved findings survive pushes. Batch fixes into one push per round. Distinguish **product failures** (fix before re-running), **established CI flakes** (rerun once), and **environment blockers** (confirm once, stop retrying, report gap). Fresh review covers open findings, behavioral fixes, or new scope. Exhausted budget is not approval.

## Finish gate and closeout

Fetch and verify the latest head:
1. Proof, required independent review, and GitHub approvals (checked separately from agent verdict) cover the head; no unresolved blocker, should, or change request remains.
2. For `ready`/`merged`, required checks pass on this head (`fast_only` or path-gated green aggregate checks never prove full-suite verification for higher-risk changes). For `queued`, no reported required check failed or was cancelled and project pre-queue checks pass while the queue checks its candidate ref. Local proof never replaces required remote checks.
3. No merge conflict; inspect base changes affecting dependencies, contracts, and shared resources ([Evidence](../methods/evidence.md), Reuse). Rebase for conflicts, interactions, or project gates and renew affected proof/review.

For GitHub PRs, run `scripts/gate.py --repo OWNER/REPO --pr NUMBER --head REVIEWED_SHA --finish ready|queued|merged` (`--require-label NAME` for label-driven queues; `--require-check NAME` for extra checks; see [README](../../README.md#validate)). Passing covers only observable remote state, not review quality, check scope, or authorization.

`merged`: pin head (`--match-head-commit` or equivalent) and confirm merge. `queued`: confirm enrollment and leave to queue. `ready`: leave open with auto-merge off. Report blockers and preserve the PR unmerged if any gate fails.

Close out with acceptance, proof, review outcome, finish state, and gaps; remove this task's clean merged worktree and local branch without touching unrelated checkouts. Promote separate debt, changed architectural premises (to [Design](design.md)), and recurring process friction (to [Improvement](../methods/improvement.md)) without expanding scope. Special entries: [Continuity](../methods/continuity.md), [Evidence, Numbers](../methods/evidence.md#numbers).
