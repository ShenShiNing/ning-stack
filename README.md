# ning-stack

An engineering skill combining methods from Matt Pocock's skills, Lauren Tan's pstack, and Theo Browne's tstack. Two core workflows compose the methods around the requested outcome; cleanup, architectural reassessment, and investigation rules live inline in `SKILL.md` after blinded A/B ablation. Execution, delegation, and monitoring follow the active environment.

Build complex things as simply as possible. Keep one owner accountable, agree on consequential decisions with the user, and prove the result on the real artifact.

## What the stack contains

| Part | Role |
| --- | --- |
| Thin control plane & decision anchors | `SKILL.md` keeps execution light while anchoring decisions in repo-local principles, goals, empirical evidence, sensitive-surface approvals, and a single-agent implementation cost brake. |
| Engineering methods | Review, risk-matched evidence and blast radius, multi-turn continuity, and structural improvement. Inline `SKILL.md` rules cover premise-testing diagnosis, debt deletion checks, and read-only architecture assessment. |
| Two core flows | Design and delivery compose the methods around an outcome and finish line. |
| Executable tools | Zero-dependency structural linter (`scripts/lint.py`), read-only GitHub PR gate (`scripts/gate.py`, `ready`/`queued`/`merged` modes), interleaved ABBA benchmark runner (`scripts/abba_bench.py`), and test zero-work guard (`scripts/zero_work_guard.py`). |
| Evaluation harness | Isolated zero-dependency ablation, scoring, and blinded A/B decision package ([ning-evals](ning-evals/README.md), including `ning_evals.ab_eval`). |
| Project instructions | Supply product constraints, principles, goals, architecture, commands, model choices, permissions, and merge requirements repo-locally. |

Matt's skills contribute decision clarity, deep modules, vertical slices, and behavior-focused tests. pstack contributes investigation, design exploration, blast-radius analysis, and structural correction. tstack contributes delivery finish lines, bounded review, PR supervision, and continuity. The [source map](docs/provenance.md) explains the adaptations.

## Principles

- One request owner carries the work to its agreed finish line. One implementer owns each coherent slice through review and CI fixes.
- Investigate observable facts before asking questions. Bring consequential product choices together, with a recommendation and its trade-offs.
- Use the smallest design that meets the current need. Additional tests, comments, abstractions, and options must address a concrete risk or reduce existing complexity.
- Run focused local checks, open a ready PR, and run independent review alongside CI. Batch fixes and evaluate the merge gate on the final commit.
- Keep reviewers independent and read-only. Assess requirements and engineering standards separately.
- Match verification to risk. Reuse evidence only while its assumptions remain valid.

## Two core flows

| Flow | Purpose | Reference |
| --- | --- | --- |
| Design | Understand the existing system, resolve consequential choices, shape the implementation, and agree on a brief or specification. | [Design](references/flows/design.md) |
| Delivery | Carry an agreed change through implementation, proof, independent review, and the requested finish line. | [Delivery](references/flows/delivery.md) |

Cleanup, architectural reassessment, and investigation were folded into inline 1-line rules in `SKILL.md` after a 12-run blinded A/B ablation (`-141` prose lines, `-10.1%` uncached tokens/pass, equal combined pass rate, zero regressions).

## Use a method or compose a workflow

`SKILL.md` is the entrypoint for multi-turn handoffs/compaction, PR/worktree/merge-queue delivery, architectural/policy trade-offs, breaking migrations, R2 changes, review, cleanup, and workflow improvement. Routine bounded single-file R0/R1 local edits can skip the stack or stay on its fast path without loading `delivery.md`, `continuity.md`, or `evidence.md` (still stopping to test the shared premise after 2 failed fix attempts); a focused review goes straight to its method, and multi-stage PR/R2 work loads a flow. Keep compact implementation slices single-agent (without skipping required independent review) and load `continuity.md` only for multi-turn, compaction, external-wait, or multi-task work. Loading is conditional in all cases.

Ask the agent to use ning-stack to investigate a decision, prototype a state model, review a diff, audit test value, or resume work. These requests do not require a delivery cycle. Shipping code, publishing artifacts, or changing external state still requires the corresponding authorization.

- [Review](references/methods/review.md): Spec and Standards assessments, findings ledgers, and 1–2 round live-repro review caps (shifting repeated boundary classes into automated checks). Cross-model interrogation is available for consequential disputes.
- [Evidence](references/methods/evidence.md): proof by risk, test quality, blast radius, evidence reuse, measurements, and reusable verification tools.
- [Continuity](references/methods/continuity.md): multi-task continuation and acceptance, external waits, decision notes, pause and resume, ownership handoffs, takeovers, old PRs, and backlogs (interactive sessions only; move unattended/batch scheduling into deterministic workflow code).
- [Improvement](references/methods/improvement.md): structural fixes for recurring mistakes, prose pruning/ablation, and retrospectives.

## Companion skill: `ning-learn`

[`skills/ning-learn/SKILL.md`](skills/ning-learn/SKILL.md) is a standalone active teaching skill for turning real code in the current repository into durable mental models (database transactions, concurrency, Effect, agent orchestration, architecture). Invoke `$ning-learn` (or route through `ning-stack`) to switch into read-only coaching mode without loading delivery workflows.

- **Three depth modes:** **Quick** (5–10 min single-symbol deep-dive + 1 counterfactual question), **Deep** (default 6-step loop: anchor in real code, diagnose baseline, one layer per turn, strict correction, escalate failures, Feynman closeout), and **Lab / Solo** (isolated fault repro requiring a prediction before running, or solo diagnosis/design check).
- **Optional out-of-repo log:** after a passing closeout, it asks once before appending a blind-spot card to `~/.local/share/ning-learn/log.md` (never inside a project repo).

Small changes use an inline frame and existing check output. Separate specs and decomposition checklists are conditional; a findings ledger starts only when a finding exists. Review starts with deterministic checks and an escape-hatch audit; LLM review rounds are risk-tiered with a ceiling, not a required count. Meaning-preserving prose repairs may skip review when user/project rules allow; semantic changes to agent instructions and operating procedures retain it. Competing designs and review panels stay conditional.

## Connect the two core flows

| Input | Flow | Outcome and next step |
| --- | --- | --- |
| A new capability, unsettled requirement, or changed architectural premise | Design | Agree acceptance and constraints; hand an inline brief, spec, or vertical tickets to Delivery. |
| An agreed feature, fix, cleanup, or refactor | Delivery | Prove, review, and finish locally, ready, queued, or merged. Record separate debt and improvement findings without expanding the task. |

Improvement feeds observed failures and friction back into these methods. Recurring maintenance uses an agreed scope, cadence, and action budget; schedules and external writes need authorization. Existing records carry the handoffs, so a small task does not need four documents or four separate agent sessions.

## Install

The repository root is the `ning-stack` skill directory; `skills/ning-learn` is the companion teaching skill.

```bash
git clone https://github.com/ShenShiNing/ning-stack ~/.agents/skills/ning-stack

# Codex (link both skills from the single clone)
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
ln -sfn ~/.agents/skills/ning-stack "${CODEX_HOME:-$HOME/.codex}/skills/ning-stack"
ln -sfn ~/.agents/skills/ning-stack/skills/ning-learn "${CODEX_HOME:-$HOME/.codex}/skills/ning-learn"

# Claude Code
mkdir -p ~/.claude/skills
ln -sfn ~/.agents/skills/ning-stack ~/.claude/skills/ning-stack
ln -sfn ~/.agents/skills/ning-stack/skills/ning-learn ~/.claude/skills/ning-learn
```

For Antigravity, register both `~/.agents/skills/ning-stack` and `~/.agents/skills/ning-stack/skills/ning-learn` in `~/.gemini/config/skills.json`. Automatic discovery is enabled; you can also invoke `ning-stack` or `ning-learn` explicitly.

## Use it in a project

No setup or activation step is required. The skill reads the project's existing `AGENTS.md`, `CLAUDE.md`, and referenced instructions for product constraints, safe environments, design authority, architecture, commands, model roles, and merge requirements.

The order of authority is: harness and tool rules, explicit instructions for the task, project rules, then ning-stack. If an existing project rule conflicts, follow it and identify the conflict. Replacing that rule is a deliberate project change.

A project may add a short preferences section to `AGENTS.md`:

```markdown
## ning-stack
- Default finish line: ready
- Reviewer: an independent model from a different family, medium effort
- Focused checks: `npm test -- <files>`, `npm run typecheck`
- Broader checks for persistence changes: `npm run test:integration`
```

Keep project-specific constraints and operating procedures in the project.

## Validate

`scripts/gate.py` is a read-only GitHub PR check using an authenticated GitHub CLI. Supply the full head SHA covered by your proof and review:

```bash
python3 scripts/gate.py --repo OWNER/REPO --pr 123 --head FULL_SHA --finish ready
python3 scripts/gate.py --repo OWNER/REPO --pr 123 --head FULL_SHA --finish queued --require-label train:queue
```

It prints `PASS: remote state checks only`, lists the checked conditions and the remaining owner checks, or reports the failed conditions: head mismatch, closed/draft PR, auto-merge enabled for a `ready` finish, missing queue enrollment for a `queued` finish, missing `--require-label` values, merge conflicts, unknown mergeability, GitHub `CHANGES_REQUESTED`, or failing/missing checks. Both PR snapshots must report `MERGEABLE`; `UNKNOWN` blocks with a request to check again after calculation, without an internal retry loop. Missing or invalid state fields fail closed.

It reads classic branch protection and active branch rules to catch required checks that never reported, then queries their current results. The token must be able to read those policies. Use repeatable `--require-check NAME` for additional project checks and `--require-label NAME` for required labels (such as Merge Train queue labels). For `--finish queued`, enrollment requires either `--require-label` or enabled auto-merge; unreported, pending, or skipped server-policy checks are tolerated because the queue runs them on its candidate ref, while reported `fail`/`cancel` required checks and missing/failing `--require-check` entries still fail closed. For `ready` and `merged`, if there are no server requirements, supply project check names or explicitly confirm a no-check policy with `--allow-no-checks`. GitHub's explicit response that the plan does not offer protection counts as no server policy; it still requires an explicit project policy. Permission errors, other query failures, and missing evidence fail closed. Required-workflow rules need separate verification and block this helper.

It neither changes PR state nor merges. `reviewDecision` is only an extra veto: an empty value, `APPROVED`, or `REVIEW_REQUIRED` does not establish independent review or satisfy required approvals. Review acceptance, required GitHub approvals, authorization, queue state, skipped/`fast_only` check scope, base interactions, and the final pinned merge remain the owner's responsibility. A pass is a snapshot, not protection against later head, base, or review changes.

Structural lint and tests use the Python standard library:

```bash
python3 scripts/lint.py
python3 scripts/zero_work_guard.py --min-tests 50 -- python3 -m unittest discover -s tests -v
python3 scripts/abba_bench.py --blocks 4 --warmup 1 \
  --cmd-a "python3 -c 'print(\"work=ok\")'" \
  --cmd-b "python3 -c 'print(\"work=ok\")'" \
  --min-work-regex "work=ok"
```

`scripts/abba_bench.py` requires POSIX (Linux/macOS, for `os.wait4` and `os.killpg`). For Go suites, pass `go test -v` to `scripts/zero_work_guard.py` so per-test `--- PASS/FAIL/SKIP:` lines are present.

`scripts/lint.py` enforces repository layout (`references/flows/` vs `references/methods/`), reachability from `SKILL.md`, skill metadata, script-to-test pairing, line budgets, relative links/anchors, stale references, privacy hygiene, and `evals/*.json` schemas. GitHub Actions runs both on pushes and pull requests.

Continuity instruction changes also use the [behavior replay cases](evals/README.md). These are independent decision exercises, separate from deterministic script tests; they do not establish unattended runtime reliability.

## Measure the improvement

The intended improvements are shorter handoffs, continuous ownership, focused checks, concurrent review and CI, and retesting based on actual impact. No speedup has been measured or promised.

Compare several tasks of similar scope and risk using actual CI and runtime logs, rework counts, and the measurement discipline in [Evidence, Numbers](references/methods/evidence.md#numbers). A delegated task's elapsed time includes its investigation, coding, and checks; it is not a measurement of model latency alone.

## Sources

Methods are adapted from the upstream projects below. The [source map](docs/provenance.md) records what was retained, changed, and made conditional. Raw upstream skill files are not runtime dependencies.

| Source | Author | Main contributions | License notice |
| --- | --- | --- | --- |
| [mattpocock/skills](https://github.com/mattpocock/skills/tree/main) | Matt Pocock | Decision-frontier interviews, domain modeling, deep modules, prototypes, specifications, vertical tickets, TDD, diagnosis, Spec/Standards review, architecture exploration, handoffs, triage, wayfinding, and retrospectives. | [MIT](LICENSES/mattpocock-skills.txt) |
| [pstack](https://github.com/cursor/plugins/tree/main/pstack) | Lauren Tan | Investigation, design shaping, competing designs, adversarial review, bounded parallel work, blast-radius proof, benchmark discipline, structural correction, continuity, cleanup, and verification tools. | [MIT](LICENSES/pstack.txt) |
| [tstack](https://github.com/t3dotgg/tstack/tree/main) | Theo Browne | Full-send/full-stop finish lines, Sol review loops, concise PRs, event-driven PR supervision, attributed comments, takeovers, and modernization. | [MIT](LICENSES/tstack.txt) |

Local adaptations include single-owner defaults, conditional multi-model work, review concurrent with CI, impact-based severity, and preserving ambiguous constraint comments until their purpose is understood. Provider-specific names and worker machinery are resolved through the active harness rather than copied from upstream.

## License

[MIT](LICENSE). Original upstream copyright and permission notices are retained in `LICENSES/`.
