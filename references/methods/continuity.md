# Continuity

Read the section for the transition at hand; reuse existing records.

**Scope ceiling — interactive sessions only:** never use Markdown runbooks plus an LLM chat as an unattended, batch, or multi-PR scheduler. Put state, retries, and gate transitions in deterministic workflow code (durable workflow + DB) spawning fresh stateless agent runs.

## Continue

- Track outcomes, blockers, owners, handles, and evidence pointers in existing records (refer to runtime state, no second registry). The request owner holds whole-goal acceptance and cross-task decisions.
- Parallel waves state **write-path partition**, **merge order & freeze window**, **shared heavy-resource budget**, and **per-slice approval tier** ([sensitive-surface gate](../../SKILL.md#shared-decisions)).
- Reconcile ready, active, returned-unaccepted, accepted, and blocked work. Accept a returned run only after checking its artifact and proof; running checks stay pending with an owner and recoverable handle (never duplicate or claim passing).
- Account for every unfinished outcome before waiting or closing. Continue authorized, unblocked independent work within resource limits, merge freezes, and mandatory host turn-ending rules (if a tool requires ending the turn, end as required while keeping ready streams recorded for the next continuation). Stop at the agreed finish line (never invent extra merge/deployment steps), explicit pause, or genuine blockers; name partial completion and gaps.
- External waits: verify a supported resume trigger and recipient before claiming automatic continuation (an ended runner is not a subscription). Without one, leave work pending and report automatic resumption unavailable, the pending terminal condition, and manual resume action; never invent subscriptions, monitors, schedules, polling, or duplicate submissions without authorization.

## Decision notes

Reuse existing notes. For long sessions, keep a short append-only out-of-repo note of consequential forks, verified units, pivots/reverts, and blockers. Name inherited notes; verify entries resolve before handoff. Notes preserve context, not correctness.

## Pause and Handoff

- **Explicit pause:** start no new work; stop active execution at a safe preserved boundary per user instructions, keep WIP in the task checkout, and report paused state and resume point.
- **Owner replacement:** old owner stops accepting work, preserves WIP/pending checks, and accounts for all writers. Successor writes only after old writers are confirmed stopped or transferred with one owner and preserved WIP (retaining auth limits; if the old owner is unavailable, verify actual task and checkout state—unresolved ownership stays a handoff gap; never run concurrent writers or discard WIP).
- **Context compaction:** verify live worker/check state; retain active handles and completion routes without stopping, recreating, or duplicating live work.
- Leave a short redacted out-of-repo resume note (intent, branch/worktree, decisions, verified/open items, active handles/pending results, next action/flow, artifact pointers); state what is durable and where to resume.

## Pickup

Read the resume note, recent decisions, and source. Reconcile branch, diff, commits, findings, unaccepted results, and runnable units; apply Continue without repeating completed investigation. Inherited gate claims must resolve to real evidence and pass [Evidence](evidence.md#reuse) on current head/base.

## Takeover, Modernize, and Backlog

- **Takeover:** read original request, PR/thread, findings, corrections, and uncommitted code; preserve intended behavior, not inherited code by default. For a replacement PR, import original commits and add fixes separately (honor explicit in-place or stacked continuations), retain author/co-author credit through squash, link original, check base interactions, verify failure independently, and resume [Delivery](../flows/delivery.md). Never alter or close the original PR without authorization.
- **Modernize:** fetch base, inspect contract/ownership/schema/dependency changes and whether solved or deliberately removed. Choose before pushing: **Modernize** (safe branch, range-diff, proof, authorized `--force-with-lease` against the observed head), **Rework** (propose smallest rewrite; implement if authorized), or **Close** (if authorized). Modernization alone never authorizes merging.
- **Backlog:** read each issue and prior decisions, verify against source/duplicates, and recommend disposition with durable concepts (not line numbers): ready items need acceptance, key interfaces, exclusions, and current/desired behavior; needs-info items need established facts and specific questions. Confirm before tracker mutations unless overridden; follow authorization and AI-attribution rules. Assigned work goes straight to delivery.
