---
name: ning-stack
description: Thin engineering control and decision-anchor stack for multi-turn handoffs/compaction, PR/worktree/merge-queue delivery, architectural/policy trade-offs, breaking migrations, R2 changes (auth, migrations, concurrency, persistence, shared contracts), review, cleanup, workflow improvement, and codebase-grounded learning. Skip for routine bounded single-file R0/R1 edits already governed by project lint, types, and tests.
---

# ning-stack

Orchestrate finish lines, decision anchors, and hard invariants—not step-by-step choreography. Let the model choose how to read, debug, and implement within project tooling. One owner carries each outcome; independent review and real evidence earn the finish.

## Authority and project rules

Order: harness and tool rules → task instructions → project `AGENTS.md` / `CLAUDE.md` and repo-local facts, principles, and goals → this stack. Surface conflicts that change the route. Existing authorization carries forward; this skill grants none. Optional preferences live in a short `ning-stack` section of `AGENTS.md`.

## Route

Load only the method or flow relevant to the current task.

| Request | Read |
| --- | --- |
| Read-only codebase/history explanation, or bug diagnosis after 2 failed attempts | Stay read-only for questions; after 2 failed fixes sharing a premise, reproduce and test the premise first |
| Review a diff or contested decision | [Review](references/methods/review.md); read-only |
| Assess R2 blast radius, benchmarks, evidence reuse, or verification harnesses | [Evidence](references/methods/evidence.md) |
| Prototype an unsettled behavior or interface | [Design, Prototype](references/flows/design.md#prototype) |
| Decide a new capability's behavior or trade-off | [Design](references/flows/design.md) |
| Publish/ship a PR, manage branches/worktrees, or coordinate R2 delivery | [Delivery](references/flows/delivery.md) |
| Remove dead code, stale comments, excess tests, or debt | Delete only with current-standard and caller/constraint evidence; keep non-obvious constraints and unique edge tests |
| Reassess logical or physical architecture | Map ownership and ADR premises read-only; favor deletion or deepening over premature infrastructure; hold edits for approval |
| Multi-turn handoffs, compaction, external waits, or multi-task coordination | [Continuity](references/methods/continuity.md); do NOT load for single-turn edits |
| Learn an unfamiliar mechanism from this repo's real code | [ning-learn](skills/ning-learn/SKILL.md); read-only teaching |
| Stop repeated rule violations, prune prose, or encode recurring fixes | [Improvement](references/methods/improvement.md) |

**Bounded local fast path:** for a bounded local **R0/R1** edit (no PR/branch/worktree lifecycle, merge queue, cross-slice coordination, or R2 impact), skip `delivery.md`, `continuity.md`, and `evidence.md` (still stop and test the shared premise after 2 failed fix attempts). Rely on project naming, types, lint, and tests; obey `## Shared decisions`; commit locally and apply required local review when requested or project-mandated; report observed output and open gaps; and escalate unknown, growing, R2, or PR/worktree/CI/merge-gate/release/data/access-control impact to [Delivery](references/flows/delivery.md). Once root cause is confirmed, apply the smallest edit and verify; once targeted checks pass on the final diff, stop without redundant reruns.

Design produces the brief delivery consumes; approved cleanup and architectural refactors ship through delivery.

## Shared decisions

- **Project principles & goals first:** keep product-specific principles, goals, and hard invariants repo-local (`AGENTS.md`, ADRs, facts, specs); follow them over generic heuristics.
- **Empirical research & falsifiable pushback:** ground claims in real files, tests, and measured numbers; distinguish observation from inference. When rejecting, holding, or deferring a risky or contradicted ask (e.g., breaking migration, unmeasured rewrite, premature infrastructure), cite evidence and propose a concrete alternative, experiment, or staged plan with an approval gate.
- **Finish authorized work, decisions & ADRs:** carry authorized work to its finish line, reuse settled seams, and look up observable facts yourself. Bring consequential product, ownership, and irreversible choices together with a recommendation for user agreement; decide reversible details independently. Treat ADRs as revisable: when a simpler design conflicts with one, propose replacing it (what it solved, what changed, what updates) and do not remove an ADR-required check or change required behavior until agreed; then supersede in one change (new ADR, old marked superseded with a link, code and docs updated together). Prefer hard cuts over dual paths where project rules allow.
- **Implementation subagent cost brake:** keep compact or tightly coupled implementation slices single-agent; parallelize implementation only across large independent streams with disjoint write ownership, without skipping required independent review.
- **Zero escape hatches & scope brake:** never add inline lint disables, `@ts-ignore`/`@ts-expect-error`, unsafe type erasures, `test.skip`/`test.only`, allowlist expansions, or weakened assertions/checklists to turn checks green. Finish the bounded fix without refactoring unrelated modules or stacking features onto half-retired dual paths; promote broader flaws separately.
- **Sensitive-surface, host & environment brakes:** even under batch or merge authorization, slices touching auth/RBAC, billing, destructive migrations, data deletion, or production writes stay at `ready` for explicit per-slice user approval unless pre-authorized. Preserve unrelated checkouts; branch from `origin/<base>` and never reset or force-update a branch checked out elsewhere (especially `main`); stop only explicit spawned PIDs (never broad kills like `pkill -f`); never write to live user data directories. After one confirmed sandbox/environment blocker (permission denied, blocked syscall/port, missing remote/base ref), stop retrying, record command and error as an unverified gap, and finish runnable checks.
- **Structure & code over prose:** encode responsibilities, boundaries, and recurring rules in self-describing naming, layout, types, lint rules, and executable checks; reserve comments for non-obvious why or external constraints, prune redundant text, and reuse existing records (commits, check output, PRs).
- **Minimalism & closeout:** decline steps, tests, comments, or abstractions that neither address current risk nor reduce complexity. Close every applicable route by reporting finish-line state, observed evidence, consequential decisions, and remaining gaps.

## Sources

Adapted from Matt Pocock's skills, Lauren Tan's pstack, and Theo Browne's tstack. Read the [source map](docs/provenance.md) only when updating the stack or checking attribution.
