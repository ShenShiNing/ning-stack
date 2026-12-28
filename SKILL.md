---
name: ning-stack
description: High-stakes engineering orchestration for PR/worktree/merge-queue delivery, R2 changes (auth, migrations, concurrency, persistence, shared contracts), multi-session handoffs, architecture/design, review, cleanup, workflow improvement, and codebase-grounded learning. Skip for routine bounded R0/R1 local edits already governed by project lint, types, and tests.
---

# ning-stack

Orchestrate boundaries, finish lines, and hard invariants—not step-by-step choreography. Let the model choose how to read, debug, and implement within project tooling.

One owner carries each outcome; independent review and evidence earn the finish. Execution, delegation, and monitoring follow the active environment.

## Authority and project rules

Read the project's `AGENTS.md` / `CLAUDE.md` and relevant references for product constraints, architecture, safe environments, commands, model roles, and merge policy.

Order: harness and tool rules → task instructions → project rules → this stack. Surface conflicts that change the route. Existing authorization carries forward; this skill grants none. Optional preferences live in a short `ning-stack` section of `AGENTS.md`.

## Route

Read a method directly for a focused request; load a flow only when its lifecycle applies.

| Request | Read |
| --- | --- |
| Read-only codebase/history explanation, or diagnosing a bug after 2 failed attempts | [Investigation](references/methods/investigation.md); read-only unless diagnosing an authorized fix |
| Review a diff or contested decision | [Review](references/methods/review.md); read-only |
| Assess R2 blast radius, benchmark claims, evidence reuse, or build a verification harness | [Evidence](references/methods/evidence.md) |
| Prototype an unsettled behavior or interface | [Design, Prototype](references/flows/design.md#prototype) |
| Decide a new capability's behavior | [Design](references/flows/design.md) |
| Publish/ship a PR, manage branches/worktrees, or coordinate R2 delivery | [Delivery](references/flows/delivery.md) |
| Remove dead code, stale comments, excess tests, or debt | [Cleanup](references/flows/cleanup.md) |
| Reassess logical or physical architecture | [Optimization](references/flows/optimization.md) |
| Coordinate multi-task work, resume, hand off, take over, or triage a backlog | [Continuity](references/methods/continuity.md) |
| Learn an unfamiliar mechanism from this repo's real code | [ning-learn](skills/ning-learn/SKILL.md); read-only teaching |
| Stop repeated rule violations, prune prose, or encode recurring fixes | [Improvement](references/methods/improvement.md) |

**Bounded local fast path:** for a bounded local **R0/R1** fix or change (no PR/branch/worktree lifecycle, merge queue, cross-slice coordination, or R2 impact such as shared contracts, auth/RBAC, migrations, concurrency, or persistence semantics), skip this skill or stay in `SKILL.md` without loading `references/flows/delivery.md`, `references/methods/investigation.md` (unless diagnosing a bug after 2 failed attempts), or `references/methods/evidence.md`. Rely on the project's naming, types, lint, and tests; obey `## Shared decisions`; commit locally and apply required local review when requested or required by project rules; and report observed output and open gaps. Escalate unknown or growing impact, PR publishing, worktrees/branches, CI/merge gates, or R2/release/data/access-control work to [Delivery](references/flows/delivery.md).

- **Anti-early-stop:** once the root cause of an authorized local fix is confirmed, apply the smallest edit and verify instead of stopping with a next-step plan.
- **Verification stop condition:** once targeted tests, types, and lint pass on the final diff, stop without redundant re-runs or unrelated git archaeology.

Design produces the brief delivery consumes. Cleanup and optimization ship through delivery.

## Shared decisions

- **Structure & code over prose:** encode responsibilities, boundaries, and recurring rules in self-describing naming, module layout, types, lint rules, and executable checks rather than explanatory docs; let clear code and flow explain what a module does, reserving comments strictly for non-obvious why or external constraints that code and types cannot express, and prune redundant text.
- **Decisions & ADRs:** look up facts yourself. Bring consequential product, ownership, and irreversible choices together with a recommendation; decide reversible details yourself. Reuse settled decisions and seams. Treat ADRs as revisable decisions: when a simpler or better design conflicts with one, propose replacing it (what it solved, what changed, what updates) and do not change required behavior or remove an ADR-required check until the user agrees; then supersede it in one change (new ADR, old ADR marked superseded with a link, code and docs updated together). Prefer hard cuts without compatibility layers where project rules allow.
- **Host & checkout safety:** preserve unrelated checkouts; branch from `origin/<base>` and never reset or force-update a branch checked out in another worktree (especially `main`); stop only explicit spawned PIDs (never broad kills like `pkill -f`); never write to live user data directories.
- **Scope brake:** when a bounded task exposes a broader architectural flaw, finish the bounded fix or pause and promote a separate design or optimization task. Do not refactor unrelated modules inside a fix PR or stack features onto half-retired dual paths.
- **Sensitive-surface gate:** even under batch or merge-authorized requests, slices touching auth/RBAC, billing, destructive migrations, data deletion, or production writes stay at `ready` for explicit per-slice user approval unless that slice was pre-authorized.
- **Zero escape hatches:** never add inline lint disables, `@ts-ignore`/`@ts-expect-error`, unsafe type erasures, `test.skip`/`test.only`, allowlist expansions, or weakened assertions/checklists to turn checks green.
- **Environment-blocker brake:** when a check or command fails from an environment/sandbox restriction (permission denied, blocked port/syscall, missing git remote/base ref) rather than a code defect, confirm once and stop retrying. Record the exact command and error as an unverified gap and continue with runnable checks.
- **Evidence & finish:** prove claims on real artifacts (distinguish observation from inference and uncertainty). Decline steps, tests, comments, or abstractions that neither address current risk nor reduce complexity. Reuse existing records (commits, check output, PRs) rather than creating extra documents. Report finish-line state, evidence, consequential decisions, and remaining gaps.

## Sources

Adapted from Matt Pocock's skills, Lauren Tan's pstack, and Theo Browne's tstack. Read the [source map](docs/provenance.md) only when updating the stack or checking attribution.
