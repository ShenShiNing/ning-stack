# Optimization

Reassess logical and physical architecture, and recommend what to change or keep with evidence. Keeping the current architecture is a valid outcome.

## Global map

Build one low-resolution map from architecture docs, manifests, entry points, dependency graph, and `git log` hotspots. Note what each item is, why it is that way (ADRs/history), and whether code agrees:

- **Logical:** languages/runtime boundaries, work scheduling and state placement; enforced principles (types, lint, review); ownership and dependency direction; data/state contracts; founding ADRs and premises.
- **Physical:** packages, directories, entry points, and how build/test/deploy units map to logical owners.

Done when every top-level package and runtime has a source pointer and unknowns are named rather than guessed.

## Select

Pick one to three areas from evidence of friction (the user's named direction overrides):

- Hotspots causing shotgun surgery or unrelated churn in one module.
- Shallow modules or concepts scattered across many small files.
- Areas lacking a clean test seam, or with two ways of doing one thing / dual ownership / pass-through layers.
- A principle or ADR whose premise changed, or repeated agent corrections ([Improvement](../methods/improvement.md)).

## Investigate

For each selected area:

1. Run `how` and `why` ([Investigation](../methods/investigation.md)); turn Preserve / Change / Avoid / Risk into constraints.
2. Apply the deletion test to each suspect module: does removing it concentrate complexity or just move it?
3. Test the premise of every rule or ADR it leans on against today's facts. A changed premise warrants revisiting; an inconvenient rule does not.
4. Sketch the deepened or moved shape in deep-module and domain glossary terms. For one-way doors or contested calls, use competing sketches and cross-model interrogation ([Review](../methods/review.md), Interrogate).

## Judge

Decide per candidate:

- **Keep:** earns its cost; state why so future reviews do not re-suggest it.
- **Deepen or move:** concrete restructure with locality, leverage, and testability gains plus migration route (retire the old path cleanly instead of stacking on dual engines; use prefactor/expand/migrate/contract only when live data requires it).
- **Revise the standard:** propose a superseding ADR with the changed premise and evidence, superseding only after user agreement ([Shared decisions](../../SKILL.md#shared-decisions)). Deviations from a sound norm are migration debt, never blessed by rewriting the norm.

Rate each `Strong`, `Worth exploring`, or `Speculative`, and name one top recommendation.

## Report

Lead with the top recommendation, then a short map summary, each candidate (modules, problem, proposal, benefits, cost/migration, strength, ADR conflicts), kept items with reasons, and unknowns. Propose no code until the user picks a candidate.

## Hand off

Send the chosen candidate to [Design](design.md) at Shape (grounding is done), then to [Delivery](delivery.md) as R2. Record a rejected candidate with a load-bearing reason as an ADR only if a future review would re-suggest it.
