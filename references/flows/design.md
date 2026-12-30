# Design

Agree on behavior and shape, then hand delivery the smallest executable brief.

## Classify

- **Covered:** an agreed spec, pattern, or design authority already answers it. Cite it and go to delivery.
- **Bounded:** fits one session. Ground it, resolve consequential choices, write an inline brief.
- **Deep:** uncertainty, irreversible choices, contested ownership, or explicit grilling warrants repeated alignment and a spec.
- **Foggy:** exceeds one session with an unclear route. Use Long horizon below.

## Ground

- Read the owner, callers, glossary/ADRs, and nearest feature, test, and UI precedent. Trace runtime flow for unfamiliar behavior, check git history/ADRs before reversing a decision, look up observable facts yourself, and proceed once current behavior, ownership, and constraints have source pointers.
- Keep product-specific principles, goals, and empirical facts repo-local rather than copying them into generic prompts.
- When evidence contradicts a proposal, premature infrastructure, or a breaking migration, reject or defer it with cited files/measurements and offer an alternative, experiment, or staged plan with an approval gate.

## Align

- Ask only consequential product, scope, ownership, or irreversible choices; decide reversible details yourself and carry settled answers forward.
- Group currently answerable questions into one numbered round with options and a recommendation that “yes” accepts. Defer dependent questions; recompute after answers and stop once the frontier is empty and confirmed. Never implement those choices before agreement.
- Challenge ambiguous terms against the glossary and concrete scenarios; update domain docs only when project rules call for it.
- Offer an ADR when a choice is hard to reverse, non-obvious without context, and rests on a real trade-off.

## Shape

- For new or changed interfaces, sketch caller usage first; state ownership, data/state shape, errors, constraints, test seams, and placement. Established seams need no new round.
- Prefer deep modules (little a caller must know, substantial behavior behind the interface), one authoritative owner per rule and state across UI/dynamic/tool/API entries, and discriminated unions over correlated booleans for mutually exclusive states.
- Apply the deletion test: if removing a module removes complexity, it is a pass-through; if complexity spreads across callers, it earns its place. Justify adapters only with a second real implementation or present ownership/lifecycle need.
- Follow [Shared decisions](../../SKILL.md#shared-decisions) for code-over-prose, hard cuts, and ADR supersession.
- Draft 2–3 competing sketches only for contested, irreversible, or unprecedented shapes; use [Interrogate](../methods/review.md#interrogate) for high-cost disputes.
- Surface consequential departures during implementation and revisit the sketch or ADR instead of stacking workarounds or caller leakage.

## Prototype

- Settle empirical questions with a throwaway runnable sketch: minimal state, no polish or test suite, full state visible for logic experiments.
- UI follows project design authority first. For uncovered UI, compose one static mock from existing patterns and wait for approval; build variants only if no pattern fits.
- Fold the decision into the brief and keep prototypes off `main`.

## Output

- **Inline brief (default):** acceptance, decisions and reasons, ownership/seams, constraints, exclusions.
- **Spec (multi-owner/session or requested):** problem/solution, testable behaviors, decisions, test seams, exclusions. Prefer durable concepts over drifting paths; keep prototype snippets only when encoding a decision.
- **Tickets (multi-owner/session):** independently demonstrable vertical slices sized to one context, prefactor first, explicit blocking edges; confirm granularity and edges once. Migration strategy follows project data and hard-cut rules.
- Keep artifacts local unless tracker publication is authorized.

## Long horizon

- Keep a local map: destination, settled decisions with links, open questions, exclusions.
- Turn sharp questions into research, prototype, grilling, or implementation tickets with blocking edges.
- Work the unblocked frontier, resolve a coherent decision per session, and update the map; enter delivery once relevant decisions settle. Publish only when authorized.
