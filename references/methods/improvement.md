# Improvement

Improve the environment, methods, and workflows from evidence of real friction: repeated corrections, escaped defects, bloated instructions, or slow stages. One-offs are not lessons.

Contents: Correct · Prune prose · Retro · Evolving this stack.

## Correct

When the user corrects the same class of mistake a second time, or cleanup finds the same debt twice, make the mistake impossible instead of adding prose.

1. **Find the classes**: read recent commits, reverts, review findings, agent instruction files and workaround comments; group mistakes. A class counts once it has happened twice.
2. **Fix each at the highest level that works**:
   1. Architecture and layout: one owner per piece of state, one supported way per task, self-describing file/directory naming, internals hidden so the wrong import fails, hand-synced lists replaced by one source, old ways deleted so nobody copies them.
   2. Types: make the bad state unrepresentable.
   3. A lint or check (import, layout, naming, or invariant) whose error message names the exact replacement file, type, or helper to use instead:
      - Gate legacy debt with a **shrink-only allowlist** checked against `merge-base` (deletions pass, new additions fail CI).
      - Keep safety and boundary invariants as **non-suppressible Tier-0 rules** (no inline disable comments).
   4. A behavior test (fix or delete tests that pass when behavior breaks or fail when only internals change).
   5. Docs or agent rules last, and only for judgement calls.
3. **Prove** each new check fails on a real past mistake; run the same command locally and in CI. An exception sits on the offending line with a reason, an expiry and a human's approval.
4. Keep a rule-to-enforcer table where the project keeps agent rules. A rule that was already written and still repeated gets an enforcer in the same change; a rule whose mistake can no longer happen is dropped.

Each enforcement change ships through [Delivery](../flows/delivery.md).

## Prune prose

Agent-facing instructions (`AGENTS.md`, skills, internal rules) compete for context and drift silently.

- Classify each claim: restates code or types (delete), mechanically enforceable (convert to type, lint, or test under Correct, then delete the prose), or irreducible judgment call (keep concise).
- Before keeping a large doc or skill set, verify empirically with a usage audit (which files agents actually open) or a blinded ablation comparing minimal vs full instructions on real tasks. Delete prose that agents ignore or that fails to improve outcomes.

## Retro

When the user asks for a retrospective on a session, or a delivery overran its stages noticeably.

Read the primary sources (the session transcript or thread, PR history, CI and runtime logs) and look for:

- **Navigation**: time lost finding information; would a pointer in an existing doc fix it?
- **Automated checks**: a mistake a lint, type, test or CI check could have caught. Read the repo's existing check commands and CI first: an existing but unwired or broken check is the finding.
- **Coding standards**: a rule the reviewer should enforce, or a stale one to drop. Mechanical rules become checks; only judgement calls go in standards prose.
- **Instruction files**: always-loaded lines that should move to a disclosed doc or a check; no-op instructions that do not change behavior (see Prune prose).
- **Tool economy**: expensive or repeated tool calls that a script or better tool would replace.
- **Information access**: something the agent needed but could not see (logs, read-only service access).
- **Workflow stages**: a stage that waited without reducing risk, measured from actual CI or runtime logs.

Present candidates by severity with evidence. Apply already-authorized edits; ask before expanding into shared skills, instructions, or global configuration outside that scope.

## Evolving this stack

Change the stack only from evidence: a pattern seen in two or more sessions, a retro finding, or a correction class. A preference stated once and contradicted elsewhere is noise.

- A trivial correction (a stale fact, a sharper sentence) is a direct edit. A new section or method goes through skill-authoring practice: keep `SKILL.md` short, disclose detail by branch, prefer a leading word or a check over more prose, and remove lines that no longer change behavior.
- Update provenance when a method is added, adapted further or dropped.
- Never edit an installed copy in place to work around a problem mid-task; record the friction and fix the stack source.
- For continuity changes, replay the affected [behavior cases](../../evals/continuity.json) using the [evaluation procedure](../../evals/README.md). Check decisions, not wording; document checks alone do not prove continued execution.
