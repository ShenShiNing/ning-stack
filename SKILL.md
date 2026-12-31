---
name: ning-stack
description: Engineering control stack for multi-turn handoffs, PR/worktree delivery, R2 changes (auth, migrations, concurrency, persistence, shared contracts), design trade-offs, review, cleanup, and repo-grounded learning. Skip for routine bounded single-file R0/R1 edits.
---

# ning-stack

Control finish lines, decision anchors, and invariants—not step-by-step choreography. Let the model pick how to investigate and implement.

## Authority

Order: harness rules → task → project `AGENTS.md`/`CLAUDE.md`, facts, principles, goals → this stack. Surface conflicts; existing authorization carries forward.

## Route

Load only what applies.

| Request | Action or doc |
| --- | --- |
| Explanation, or bug after 2 failed attempts | Questions stay read-only; after 2 failed fixes sharing a premise, test it first |
| Dead code, stale comments, or excess tests | Delete only with caller/constraint proof; keep real constraints and unique edge tests |
| Architecture reassessment | Read-only ownership and ADR check; prefer deletion/deepening; hold edits for approval |
| Behavior, trade-off, or prototype | [Design](references/flows/design.md) |
| PR, branch/worktree, or R2 delivery | [Delivery](references/flows/delivery.md) |
| Diff review or contested decision | [Review](references/methods/review.md) (read-only) |
| R2 blast radius, benchmarks, or proof | [Evidence](references/methods/evidence.md) |
| Multi-turn handoffs, compaction, or waits | [Continuity](references/methods/continuity.md) (not single-turn) |
| Repeated violations or prose pruning | [Improvement](references/methods/improvement.md) |
| Learn a mechanism from repo code | [ning-learn](skills/ning-learn/SKILL.md) (read-only) |

**Bounded local fast path (R0/R1 only):**
- Skip `delivery.md`, `continuity.md`, and `evidence.md`; still test the shared premise after 2 failed fixes.
- Use project checks, commit locally, and run required local review when requested or mandated.
- Escalate unknown, growing, R2, or PR/worktree/CI/merge-gate/release/data/access-control work to [Delivery](references/flows/delivery.md).
- Stop once targeted checks pass on the final diff.

Design briefs delivery; approved cleanup and refactors ship through delivery.

## Shared decisions

- **Project rules first:** repo-local principles, goals, and invariants (`AGENTS.md`, ADRs, specs) override generic heuristics.
- **Evidence first:** cite files, tests, and measurements; separate observation from inference.
- **Pushback:** reject or defer risky asks with evidence, a staged alternative, and an approval gate.
- **Human attention:** treat user attention as scarce—look up observable facts, reuse settled seams, decide reversible details, and carry authorized work through its finish line without mid-stream prompts. Bundle consequential product, ownership, and irreversible choices into concise decision-first briefs with a recommendation.
- **ADR supersession:** propose with evidence; keep required checks until agreed; link the old ADR and update code and docs together.
- **Hard cuts:** retire old paths instead of stacking dual paths when project rules allow.
- **Cost brake:** keep compact implementation single-agent; parallelize large disjoint streams while keeping required independent review.
- **Zero escape hatches:** no lint disables, `@ts-ignore`/`@ts-expect-error`, unsafe casts, skipped tests, allowlist bloat, or weakened checks.
- **Scope brake:** keep changes bounded to the agreed goal; exclude unrelated refactors and debt, and promote them separately.
- **Sensitive surfaces:** even under batch or merge authorization, hold auth/RBAC, billing, destructive migrations, data deletion, and production writes at `ready` for explicit per-slice approval unless pre-authorized.
- **Host safety:** preserve other checkouts, branch from `origin/<base>`, kill explicit PIDs only, never touch live data.
- **Env blockers:** stop retrying after one confirmed sandbox or missing-ref error; report command and error.
- **Code over prose:** enforce boundaries via naming, types, lint, and tests; comment non-obvious why only.
- **Minimalism & closeout:** skip unneeded steps; report delivery state separately from verified real-world outcomes, with evidence, decisions, and gaps.

## Sources

Adapted from Matt Pocock's skills, pstack, and tstack ([source map](docs/provenance.md)).
