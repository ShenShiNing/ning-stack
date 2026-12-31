# Review

One independent reviewer per round, fresh and read-only, on the user/project model (another family when available). No edits, commits, pushes, comments, or subagents. Start a new task each round rather than messaging a prior reviewer.

## Scope

- **Layer 1 — Deterministic pre-audit (always first):** run lint, typecheck, invariants, unused-export checks, and API/schema snapshot diffs, plus a diff escape-hatch audit. Unauthorized inline lint disables, `@ts-ignore`/`@ts-expect-error`, unsafe casts, `test.skip`/`test.only`, allowlist growth, or weakened assertions or acceptance criteria are **blockers**.
- **Layer 2 — Risk-tiered LLM review:**
  - *Meaning-preserving prose repairs* (spelling, formatting, links): may skip unless user/project rules require it; report exemption and checks.
  - *Low-risk bounded changes* covered by Layer 1 and behavior tests: at most one focused review (or project exemption).
  - *Medium-risk changes* (cross-module wiring, state machines, shared UI, semantic edits to instructions/skills/procedures): one fresh review covering semantics, edge cases, state ownership, and cross-entry parity.
  - *High-risk changes* (auth/RBAC, migrations, concurrency/transactions, shared/upstream boundaries, irreversible refactors): cross-family review plus executable counterexamples or [Interrogate](#interrogate).

## Standard round

Supply repo, base/head SHAs, intent, acceptance, exclusions, risk class, applicable standards, proof, and CI state. Read existing `REVIEW.md`, path guidance (create no new policy file), the diff, and surrounding callers. Output:

```
VERDICT: APPROVE or CHANGES
## Spec
S1 [blocker|should|nit] [introduced|pre-existing|newly reachable] file:line — trigger, impact, evidence; suggested fix.
## Standards
T1 [blocker|should|nit] [introduced|pre-existing|newly reachable] file:line — trigger, impact, evidence; violated rule or labelled design judgement; suggested fix.
```

- Ground every finding in a concrete trigger, consequence, and source pointer, violated constraint, or live repro. Mark worsened pre-existing defects `newly reachable`. Group identical failure classes; report unrelated pre-existing defects as follow-ups.
- **Independent evidence:** model agreement is not proof. For consequential changes, challenge shared assumptions against source-of-truth behavior, external contracts, legacy-client/runtime behavior, or executable counterexamples.
- Standards check correctness and project rules. Skip tool-enforced or unrequested style; label design judgements with concrete cost. Flag escape hatches, checklist inflation (samples/mocks never check off full-scope; unavailable environments stay open gaps), unnecessary tests/guards/abstractions, narration comments, and scattered ownership. State finding count (`0` is valid).
- Severity follows impact on valid behavior, not frequency: **blocker** breaks intended behavior or reachable security/auth/data/concurrency/resource safety; **should** is a real bug valid callers hit; **nit** is style, speculative hardening, or minor cost. Blocking findings (`blocker`/`should`) require a live repro or concrete source-verified failure; speculative hardening stays `nit`.

## Findings and stop

- Owner counter-audits every finding before acting: smallest fix for verified defects, rebut with evidence, or decline speculative hardening, nit, and out-of-scope asks with reason. Keep a ledger (id, severity, outcome, evidence) only when findings exist; unresolved findings survive pushes.
- Follow-up rounds receive ledger, responses, changed hunks, and new base interactions, reviewing only open findings and newly uncovered behavior. Comment/format-only edits need no new round.
- Stop on approval with no open `blocker`/`should`. Cap LLM review at **1–2 rounds max**. When the same boundary class recurs (parser escaping, state transitions, concurrency interleavings), shift left into property, fuzz, state-machine, or fault-injection checks instead of adding rounds.
- Escalate unresolved disagreement after one exchange or the 2-round cap. Exhaustion, errors, timeouts, and silence are not approval; cancel failed runs before replacing.

## Interrogate

For contested designs or high-cost changes across two model families: send identical intent, diff/sketch, and constraints to independent read-only reviewers. Merge duplicates, note agreement, judge each finding (act, discuss with user, note, or dismiss with evidence), and present the verdict without auto-applying.

## Posting on a PR

Authorized only. Comments written for the user start with:

```md
> [!NOTE]
> 🤖 **<verified model or harness> responding on behalf of <user>**

<Conclusion, evidence, and reply>
```

Verify facts, privacy, rendered Markdown, and returned URL before resolving a thread. Descriptions and commits need no callout.
