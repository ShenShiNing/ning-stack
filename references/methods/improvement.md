# Improvement

Improve environments, methods, and workflows from repeated real friction (corrections, escaped defects, bloated prose, slow stages). One-offs are not lessons.

## Correct

Act once a mistake class happens twice (inspect recent commits, reverts, review findings, agent rules, and workaround comments). Fix at the highest level that works:

1. **Architecture and layout:** single owner per state/list, one supported path per task, self-describing names, hidden internals, obsolete paths deleted.
2. **Types:** make illegal states unrepresentable.
3. **Lint or check** naming the exact replacement:
   - Gate legacy debt with a `merge-base` **shrink-only allowlist** (deletions pass, additions fail CI).
   - Keep safety/boundary invariants as **non-suppressible Tier-0 rules** (no inline disables).
4. **Behavior test:** fails when behavior breaks, survives internal refactors.
5. **Docs or rules last:** judgment calls only.

- Prove each new check fails on a real past mistake; run the same command locally and in CI. Inline exceptions need a reason, expiry, and human approval.
- Keep a rule-to-enforcer table; a rule already written and repeated gets an enforcer in the same change, and prose drops once impossible. Ship via [Delivery](../flows/delivery.md).

## Prune prose

- Classify agent instructions (`AGENTS.md`, skills, rules): restates code/types (delete), mechanically enforceable (convert under Correct, then delete), or irreducible judgment call (keep concise).
- Validate large docs/skills with a usage audit or blinded ablation on real tasks; delete ignored or zero-value prose.

## Retro

On request or after a notable stage overrun, inspect primary sources (transcript/thread, PR history, CI/runtime logs) for:

- **Navigation:** time lost finding info; would one pointer fix it?
- **Automated checks:** mistakes a lint, type, test, or CI check could catch (including existing unwired/broken checks).
- **Standards:** mechanical rules to convert; stale rules to drop.
- **Instruction files:** always-loaded lines to disclose or prune.
- **Tool economy:** repeated expensive calls replaceable by a script or better tool.
- **Information access:** needed read-only logs or access the agent lacked.
- **Workflow stages:** waits that did not reduce risk.

Present candidates by severity with evidence. Apply already-authorized edits; ask before expanding into shared skills, instructions, or global config outside that scope.

## Evolving this stack

- Change the stack only from evidence (`>= 2` sessions, a retro, or a correction class).
- Keep `SKILL.md` short, disclose detail by branch, prefer checks over prose, prune no-op lines, and update [provenance](../../docs/provenance.md) when adding, adapting, or dropping methods.
- Never patch installed copies in place mid-task; record friction and fix the stack source.
- For continuity changes, replay affected cases in [continuity.json](../../evals/continuity.json) per [evals/README.md](../../evals/README.md) (check decisions, not wording).
