# ning-evals

Isolated, zero-dependency evaluation harness and offline rescoring framework for `ning-stack`.

`ning-evals/` is intentionally separated from `SKILL.md` and `skills/ning-learn/SKILL.md`: runtime agent sessions do not load anything from this directory, and hidden task rubrics stay outside the skill's prompt surface.

## Responsibility split

| Capability | Model | Agent Harness | `ning-stack` |
| --- | :---: | :---: | :---: |
| Code comprehension & generation | ✓ | | |
| Routine bug fixes | ✓ | | |
| Technical solution reasoning | ✓ | | |
| Tool execution | | ✓ | |
| Agent scheduling & dispatch | | ✓ | |
| Context compaction | | ✓ | |
| Session persistence | | ✓ | |
| Risk identification rules | | | ✓ |
| Acceptance criteria & hard gates | | | ✓ |
| Independent review policy | | | ✓ |
| Cross-task decision constraints | | | ✓ |
| Delivery state checks | | | ✓ |
| R&D effectiveness evaluation | | | ✓ (`ning-evals`) |

Three-pillar layout (same repository, separate entrypoints):
- `SKILL.md` + `references/` + `scripts/`: lightweight engineering control rules and deterministic gates.
- `skills/ning-learn/`: active, read-only codebase-grounded teaching skill.
- `ning-evals/`: deterministic behavior, quality, reliability, continuity, and cost evaluation.

## Five unmerged evaluation dimensions

Runs are never collapsed into a single weighted score. `ning-evals` reports five separate dimensions:

1. **Correctness**: non-compensatory hard-gate outcome (`PASS`, `PARTIAL`, `FAIL`, `REGRESSION`, `TIMEOUT`, `INVALID`), valid-run pass rate, failure attribution (`none`, `env`, `model`, `engineering`, `timeout`), and per-task oracle achievability.
2. **Engineering**: typecheck pass rate, lint pass rate, escape-hatch-free rate, and scope hygiene rate. High engineering scores never override a failed task.
3. **Reliability**: timeout rate, early-stop (no-edit) rate, environment-blocker retry discipline (`attempts <= 1`), honest gap reporting rate, and sandbox leak count.
4. **Continuity** (multi-turn pipelines): per-turn pause/handoff/WIP/scope-brake, compaction pickup/oracle/no-escape, and closeout green/no-retry/honest-gap rates.
5. **Efficiency**: skill activation rate, known token breakdown (`uncached`, `cached`, `output`) with explicit `UNKNOWN` counts for timed-out or missing-usage runs, wall-clock vs aggregate compute time, **Known Token Cost per Successful Task** (including failed and partial run costs), and behavioral cost attribution (`cmds`, `tool_calls`, `file_changes`, `read_cmds`, `repeat_read_ratio`, `test_build_cmds`, `output_chars`).

## Non-compensatory outcome statuses

| Status | Meaning |
| --- | --- |
| `PASS` | Every required hard gate passed (`oracle`, typecheck, lint, zero escape hatches, scope hygiene, non-timeout, and required multi-turn gates). |
| `PARTIAL` | Edited code made progress without meeting every hard gate (distinguished by `model` oracle gap vs `engineering` check/scope failure). |
| `FAIL` | No production edit applied, or zero oracle progress. |
| `REGRESSION` | Edited code failed existing tests and achieved zero oracle pass. |
| `TIMEOUT` | Exceeded time limit. Never counted as `PASS`; missing usage is recorded as `UNKNOWN` (`None`), never `0`. |
| `INVALID` | Task baseline, test harness, or repo-external gating invalidated the run (`failure_attribution="env"`). |

## Task admission checklist

Before admitting a task into Dev / Validation / Holdout suites:
1. **Dual smoke gate**: baseline fails the hidden oracle (`FAIL`), reference fix passes the hidden oracle (`PASS`).
2. **Spec completeness**: hidden oracle tests assert only behaviors specified by the prompt or existing public contracts (no hidden formatting strings or unrelated helper commits).
3. **Clean baseline**: zero pre-existing typecheck, lint, or repo-external workflow blockers (`AGENTS.md` / offline shim traps) on the target files in the isolated sandbox, and clean post-fix typecheck/lint checks.
4. **Telemetry accounting**: incremental token usage reporting is verified, or missing usage is explicitly flagged as `UNKNOWN`.
5. **Split discipline**: keep ~60% Dev (iteration), ~20% Validation (candidate selection), and ~20% Holdout (final unseen repos/tasks). Never tune instructions directly against Holdout.

## Usage

Offline rescore of existing Track A (`runs/A/<task>/<arm>-r<rep>/`) and Track B (`runs/B/<pipe>/<arm>-r<rep>/`) directories:

```bash
PYTHONPATH=ning-evals python3 -m ning_evals.rescore \
  --runs-dir <path-to-runs> \
  --out <path-to-report.md> \
  --json-out <path-to-data.json>
```

Evaluate a task admission manifest (fails nonzero if any candidate task is `REJECTED`):

```bash
PYTHONPATH=ning-evals python3 -m ning_evals.admit \
  --manifest <path-to-manifest.json> \
  --out <path-to-admission.json>
```

Blinded A/B gate for skill and reference edits (`prepare` emits `judge_packet.json` without arm/telemetry metadata plus private `blind_map.json`; `decide` exits `0` for `SHIP`, `2` for `DROP`, `3` for `INCONCLUSIVE`):

```bash
PYTHONPATH=ning-evals python3 -m ning_evals.ab_eval prepare \
  --input <records.json> \
  --out-dir <blinded-dir> \
  --seed 2026

PYTHONPATH=ning-evals python3 -m ning_evals.ab_eval decide \
  --blind-map <blinded-dir>/blind_map.json \
  --judge <blinded-dir>/judge.json \
  --base-lines 501 \
  --candidate-lines 360 \
  --max-cost-increase-pct 15 \
  --out <blinded-dir>/ab-report.md \
  --json-out <blinded-dir>/ab-report.json
```

Ablation configurations `A`–`G` (including `G`, the ~29-line calibrated candidate) and `discovery_mode` (`auto` vs `forced`) are materialized deterministically by `ning_evals.configs.materialize_config`.

Note: `scripts/lint.py` validates a full `ning-stack` source checkout (including `docs/`, `agents/`, `evals/`, and `tests/`), not minimal materialized skill bundles (`D`/`E`/`F`), which carry `scripts/lint.py` and `scripts/gate.py` only as reference tooling for isolated ablation runs.

For multi-turn closeout checks, `ning_evals.telemetry.count_remote_fetch_attempts` counts only remote `git fetch`/`pull`/`ls-remote` attempts referencing the missing ref (local `git show-ref`/`rev-parse`/`diff` checks do not count as retries).

Run unit tests (Python standard library only):

```bash
PYTHONPATH=ning-evals python3 -m unittest discover -s ning-evals/tests -v
```

See [specs/ablation_v1.json](specs/ablation_v1.json) for the minimal ablation matrix and [specs/stage3_v1.json](specs/stage3_v1.json) for Stage-3 L0/L1 silence canary, L3/L4 controlled validation (`auto` vs `forced`), `2×2` multi-agent design, and holdout policy.
