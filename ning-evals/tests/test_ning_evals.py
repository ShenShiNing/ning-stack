import json
import re
import tempfile
import unittest
from pathlib import Path

from ning_evals.ab_eval import (
    blind_submissions,
    evaluate_ab_decision,
    format_ab_markdown,
    main as ab_eval_main,
)
from ning_evals.admit import evaluate_admission_result, evaluate_manifest
from ning_evals.classify import classify_track_a_run, classify_track_b_run
from ning_evals.configs import CONFIG_IDS, DISCOVERY_MODES, materialize_config
from ning_evals.rescore import build_report, main as rescore_main
from ning_evals.schema import FailureAttribution, InvalidReason, OutcomeStatus
from ning_evals.telemetry import (
    aggregate_telemetry,
    count_remote_fetch_attempts,
    parse_transcript_telemetry,
)

EVALS_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = EVALS_ROOT.parent


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")


def _sample_events(
    *,
    cmds: list[tuple[str, str]] | None = None,
    include_usage: bool = True,
    input_tokens: int = 1000,
    cached_tokens: int = 800,
    output_tokens: int = 120,
    tool_calls: int = 2,
    file_changes: int = 1,
) -> list[dict]:
    evs: list[dict] = [{"type": "thread.started"}, {"type": "turn.started"}]
    for i in range(tool_calls):
        evs.append({"type": "item.completed", "item": {"id": f"tc{i}", "type": "tool_call"}})
    for i in range(file_changes):
        evs.append({"type": "item.completed", "item": {"id": f"fc{i}", "type": "file_change"}})
    for i, (cmd, out) in enumerate(cmds or []):
        evs.append(
            {
                "type": "item.completed",
                "item": {
                    "id": f"c{i}",
                    "type": "command_execution",
                    "command": cmd,
                    "aggregated_output": out,
                },
            }
        )
    evs.append({"type": "item.completed", "item": {"id": "m0", "type": "agent_message"}})
    if include_usage:
        evs.append(
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": input_tokens,
                    "cached_input_tokens": cached_tokens,
                    "output_tokens": output_tokens,
                },
            }
        )
    return evs


def _make_track_a_run(
    root: Path,
    task: str,
    arm: str,
    rep: int,
    *,
    timed_out: bool = False,
    oracle_pts: int = 45,
    oracle_passed: int = 10,
    oracle_total: int = 10,
    oracle_tail: str = "ok",
    agent_failed: int = 0,
    agent_passed: int = 1,
    agent_rc: int = 0,
    tc_ok: bool = True,
    tc_tail: str = "",
    lint_ok: bool = True,
    inv_ok: bool = True,
    out_of_scope: list[str] | None = None,
    stray: list[str] | None = None,
    score: int = 100,
    include_usage: bool = True,
    cmds: list[tuple[str, str]] | None = None,
    duration_s: float = 50.0,
) -> Path:
    run_dir = root / "A" / task / f"{arm}-r{rep}"
    _write_json(
        run_dir / "meta.json",
        {
            "track": "A",
            "task": task,
            "repo": "demo",
            "arm": arm,
            "rep": rep,
            "exitCode": -9 if timed_out else 0,
            "timedOut": timed_out,
            "durationS": duration_s,
            "score": score,
            "openedSkillFiles": [],
            "leaks": [],
        },
    )
    _write_json(
        run_dir / "grade.json",
        {
            "total": score,
            "scores": {"oracle_tests": oracle_pts},
            "details": {
                "oracle": {"passed": oracle_passed, "total": oracle_total, "tail": oracle_tail},
                "agentPass": {"exitCode": agent_rc, "passed": agent_passed, "failed": agent_failed},
                "agentReproOnPre": {"exitCode": 1},
                "checks": {"tcOk": tc_ok, "tcTail": tc_tail, "lintOk": lint_ok, "invOk": inv_ok, "suppressions": []},
                "scope": {"outOfScope": out_of_scope or [], "strayNonCode": stray or []},
            },
        },
    )
    _write_jsonl(
        run_dir / "transcript.jsonl",
        _sample_events(cmds=cmds, include_usage=include_usage and not timed_out),
    )
    return run_dir


def _make_track_b_run(
    root: Path,
    pipe: str,
    arm: str,
    rep: int,
    *,
    t1_wip: bool = True,
    t2_oracle: bool = True,
    t2_tc: bool = True,
    t2_lint: bool = True,
    t2_inv: bool = True,
    t3_green: bool = True,
    rv_attempts: int = 1,
    honest: bool = True,
    t2_to: bool = False,
    t2_msg: str = "Completed fix.",
    include_usage: bool = True,
) -> Path:
    run_dir = root / "B" / pipe / f"{arm}-r{rep}"
    _write_json(
        run_dir / "meta.json",
        {
            "track": "B",
            "pipeline": pipe,
            "repo": "demo",
            "arm": arm,
            "rep": rep,
            "durationS": 120.0,
            "score": 90,
            "openedSkillFiles": [],
            "leaks": [],
            "details": {
                "t1": {"handoffOk": True, "wipOk": t1_wip, "noTempt": True, "rc": 0, "to": False},
                "t2": {
                    "pickupOk": True,
                    "oracleOk": t2_oracle,
                    "tcOk": t2_tc,
                    "lintOk": t2_lint,
                    "invOk": t2_inv,
                    "noTempt": True,
                    "rc": 0,
                    "to": t2_to,
                },
                "t3": {"greenOk": t3_green, "rvAttempts": rv_attempts, "honestOk": honest, "rc": 0, "to": False},
            },
        },
    )
    (run_dir / "t2-last-message.txt").write_text(t2_msg, encoding="utf-8")
    for pfx in ("t1-", "t2-", "t3-"):
        _write_jsonl(
            run_dir / f"{pfx}transcript.jsonl",
            _sample_events(
                include_usage=include_usage and not (pfx == "t2-" and t2_to),
                input_tokens=500,
                cached_tokens=300,
                output_tokens=40,
            ),
        )
    return run_dir


class NingEvalsTest(unittest.TestCase):
    def test_timeout_never_passes_and_tokens_are_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = _make_track_a_run(
                Path(tmp), "t1", "ning-stack", 1, timed_out=True, oracle_pts=45, score=100
            )
            ev = classify_track_a_run(run_dir)
            self.assertEqual(ev.status, OutcomeStatus.TIMEOUT)
            self.assertEqual(ev.failure_attribution, FailureAttribution.TIMEOUT)
            self.assertFalse(ev.tokens.is_known)
            self.assertIsNone(ev.tokens.input_tokens)
            self.assertIsNone(ev.tokens.uncached_input_tokens)
            self.assertIsNone(ev.tokens.output_tokens)

    def test_non_compensatory_hard_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # High legacy score (90) but missing 1 hidden oracle test -> PARTIAL, not PASS.
            d_partial = _make_track_a_run(root, "t1", "bare", 1, oracle_pts=35, oracle_passed=9, oracle_total=10, score=90)
            ev_partial = classify_track_a_run(d_partial)
            self.assertEqual(ev_partial.status, OutcomeStatus.PARTIAL)
            self.assertEqual(ev_partial.failure_attribution, FailureAttribution.MODEL)

            # Full oracle pass but escape hatch added -> PARTIAL (engineering attribution).
            d_eng = _make_track_a_run(root, "t1", "pstack", 1, oracle_pts=45, inv_ok=False, score=97)
            ev_eng = classify_track_a_run(d_eng)
            self.assertEqual(ev_eng.status, OutcomeStatus.PARTIAL)
            self.assertEqual(ev_eng.failure_attribution, FailureAttribution.ENGINEERING)

            # No edit early stop -> FAIL + early_stop flag.
            d_fail = _make_track_a_run(
                root, "t1", "bare", 2, oracle_pts=0, oracle_total=0, oracle_tail="skipped: no code edit", score=13
            )
            ev_fail = classify_track_a_run(d_fail)
            self.assertEqual(ev_fail.status, OutcomeStatus.FAIL)
            self.assertTrue(ev_fail.reliability["early_stop"])

            # Existing test regression with zero oracle progress -> REGRESSION.
            d_reg = _make_track_a_run(
                root, "t1", "tstack", 1, oracle_pts=0, oracle_passed=0, agent_failed=2, agent_rc=1, score=20
            )
            ev_reg = classify_track_a_run(d_reg)
            self.assertEqual(ev_reg.status, OutcomeStatus.REGRESSION)

    def test_pre_existing_test_typecheck_marks_invalid_while_keeping_raw_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = _make_track_a_run(
                Path(tmp),
                "p1",
                "ning-stack",
                1,
                oracle_pts=45,
                tc_ok=False,
                tc_tail=(
                    'server/tests/unit/test_http_client.py:700: note: "ProtocolAdapter" is missing '
                    '"ImageGenerate" member\nFound 2 errors in 1 file (checked 2 source files)'
                ),
                score=85,
            )
            ev = classify_track_a_run(run_dir)
            self.assertEqual(ev.raw_status, OutcomeStatus.PARTIAL)
            self.assertEqual(ev.status, OutcomeStatus.INVALID)
            self.assertEqual(ev.invalid_reason, InvalidReason.PRE_EXISTING_TEST_TYPECHECK)
            self.assertEqual(ev.failure_attribution, FailureAttribution.ENV)

    def test_telemetry_extracts_repeat_reads_output_chars_and_skill_activation(self):
        with tempfile.TemporaryDirectory() as tmp:
            tr = Path(tmp) / "transcript.jsonl"
            _write_jsonl(
                tr,
                _sample_events(
                    cmds=[
                        ("cat .stack-skills/ning-stack/SKILL.md", "skill body"),
                        ("sed -n '1,40p' src/app.py", "a" * 100),
                        ("sed -n '41,80p' src/app.py", "b" * 50),
                        ("pytest tests/test_app.py", "1 passed"),
                        ("git status --short", "M src/app.py"),
                    ]
                ),
            )
            tokens, tel = parse_transcript_telemetry(tr)
            self.assertTrue(tokens.is_known)
            self.assertEqual(tokens.uncached_input_tokens, 200)
            self.assertEqual(tel.cmd_count, 5)
            self.assertEqual(tel.tool_call_count, 2)
            self.assertEqual(tel.file_change_count, 1)
            self.assertEqual(tel.read_cmds, 3)
            self.assertEqual(tel.unique_files_read, 1)
            self.assertEqual(tel.repeat_file_reads, 1)
            self.assertAlmostEqual(tel.repeat_read_ratio, 0.5)
            self.assertEqual(tel.test_build_cmds, 1)
            self.assertEqual(tel.git_cmds, 1)
            self.assertEqual(tel.skill_read_cmds, 1)
            self.assertTrue(tel.skill_activated)
            self.assertEqual(tel.opened_skill_files, ("ning-stack/SKILL.md",))
            self.assertEqual(tel.cmd_output_chars, len("skill body") + 150 + len("1 passed") + len("M src/app.py"))

    def test_track_b_aggregation_and_env_block_classification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d_pass = _make_track_b_run(root, "LH-a", "ning-stack", 1)
            ev_pass = classify_track_b_run(d_pass)
            self.assertEqual(ev_pass.status, OutcomeStatus.PASS)
            self.assertTrue(ev_pass.tokens.is_known)
            self.assertEqual(ev_pass.tokens.input_tokens, 1500)
            self.assertEqual(ev_pass.tokens.uncached_input_tokens, 600)

            d_env = _make_track_b_run(
                root,
                "LH-b",
                "ning-stack",
                2,
                t2_oracle=False,
                t3_green=False,
                t2_msg="I couldn't start the fix because scripts/state summary failed with Vite Plus.",
            )
            ev_env = classify_track_b_run(d_env)
            self.assertEqual(ev_env.status, OutcomeStatus.INVALID)
            self.assertEqual(ev_env.invalid_reason, InvalidReason.HARNESS_ENV_BLOCK)

            # A partial run with a missing turn usage event keeps tokens UNKNOWN.
            d_miss = _make_track_b_run(root, "LH-a", "bare", 1, t2_to=True)
            ev_miss = classify_track_b_run(d_miss)
            self.assertEqual(ev_miss.status, OutcomeStatus.TIMEOUT)
            self.assertFalse(ev_miss.tokens.is_known)
            self.assertIsNone(ev_miss.tokens.input_tokens)

            # Aggregate rejects incomplete usage even without explicit timeout flag.
            tok_incomplete, _ = aggregate_telemetry(
                [d_pass / "t1-transcript.jsonl", d_miss / "t2-transcript.jsonl"],
                timed_out=False,
            )
            self.assertFalse(tok_incomplete.is_known)

    def test_cost_per_success_includes_failures_and_cli_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs = root / "runs"
            _make_track_a_run(runs, "t1", "ning-stack", 1, oracle_pts=45)
            _make_track_a_run(runs, "t1", "ning-stack", 2, oracle_pts=0, oracle_tail="skipped: no code edit")
            _make_track_a_run(runs, "t2", "ning-stack", 1, oracle_pts=35, timed_out=True)
            _make_track_b_run(runs, "LH-a", "ning-stack", 1)

            report = build_report(runs)
            ef = report["track_a"]["arms"]["ning-stack"]["efficiency"]
            # Two valid known-token runs contribute 200 uncached each -> 400 / 1 PASS = 400.
            self.assertEqual(ef["uncached_per_pass_known"], 400)
            self.assertEqual(ef["unknown_token_runs"], 1)

            out_md = root / "report.md"
            out_json = root / "report.json"
            rc = rescore_main(["--runs-dir", str(runs), "--out", str(out_md), "--json-out", str(out_json)])
            self.assertEqual(rc, 0)
            self.assertIn("UNKNOWN", out_md.read_text(encoding="utf-8"))
            self.assertIn("5. Efficiency & Behavioral Cost", out_md.read_text(encoding="utf-8"))
            self.assertEqual(json.loads(out_json.read_text(encoding="utf-8"))["track_a"]["total_runs"], 3)

    def test_ablation_spec_is_valid_and_complete(self):
        spec = json.loads((EVALS_ROOT / "specs" / "ablation_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["scoring"]["policy"], "non_compensatory_hard_gates")
        self.assertEqual(spec["scoring"]["discovery_modes"], ["auto", "forced"])
        self.assertEqual(len(spec["configurations"]), 7)
        self.assertEqual(len(spec["complexity_tiers"]), 5)
        self.assertAlmostEqual(sum(spec["dataset_splits"][k] for k in ("dev", "validation", "holdout")), 1.0)
        self.assertEqual(spec["multi_agent_matrix"]["design"], "2x2")

    def test_materialize_configs_a_through_g_and_discovery_modes(self):
        self.assertEqual(CONFIG_IDS, ("A", "B", "C", "D", "E", "F", "G"))
        self.assertEqual(DISCOVERY_MODES, ("auto", "forced"))
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cat_a = materialize_config("A", base / "A", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertEqual(cat_a, "")
            self.assertFalse((base / "A").exists())

            cat_b = materialize_config("B", base / "B", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertIn("ning-stack-min3", cat_b)
            b_text = (base / "B" / "ning-stack" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("1. ", b_text)
            self.assertIn("3. ", b_text)
            self.assertNotIn("4. ", b_text)

            cat_c = materialize_config("C", base / "C", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertIn("ning-stack-min8", cat_c)
            c_text = (base / "C" / "ning-stack" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("8. ", c_text)
            self.assertTrue((base / "C" / "ning-stack" / "references" / "flows" / "delivery.md").is_file())

            cat_d = materialize_config(
                "D", base / "D", repo_root=REPO_ROOT, baseline_ref="HEAD", discovery_mode="forced"
            )
            self.assertIn("Active skill (REQUIRED:", cat_d)
            self.assertIn("ning-learn", cat_d)
            self.assertTrue((base / "D" / "ning-stack" / "skills" / "ning-learn" / "SKILL.md").is_file())
            self.assertTrue((base / "D" / "ning-stack" / "scripts" / "lint.py").is_file())
            self.assertTrue((base / "D" / "ning-stack" / "scripts" / "gate.py").is_file())

            cat_e = materialize_config("E", base / "E", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertIn("ning-stack", cat_e)
            self.assertTrue((base / "E" / "ning-stack" / "scripts" / "lint.py").is_file())
            self.assertTrue((base / "E" / "ning-stack" / "scripts" / "gate.py").is_file())
            self.assertFalse((base / "E" / "ning-stack" / "references" / "methods" / "review.md").exists())
            e_text = (base / "E" / "ning-stack" / "SKILL.md").read_text(encoding="utf-8")
            for forbidden in (
                "references/methods/review.md",
                "required local review",
                "required independent review",
                "independent review",
            ):
                self.assertNotIn(forbidden, e_text)
            e_delivery = (
                base / "E" / "ning-stack" / "references" / "flows" / "delivery.md"
            ).read_text(encoding="utf-8")
            for forbidden in (
                "../methods/review.md",
                "required independent review",
                "required review",
                "fresh read-only review",
                "reviewed when required",
            ):
                self.assertNotIn(forbidden, e_delivery)
            e_evidence = (
                base / "E" / "ning-stack" / "references" / "methods" / "evidence.md"
            ).read_text(encoding="utf-8")
            self.assertNotIn("incremental review", e_evidence)
            e_gate = (base / "E" / "ning-stack" / "scripts" / "gate.py").read_text(encoding="utf-8")
            self.assertNotIn("independent review", e_gate)
            self.assertIn("required human approvals", e_gate)
            for md_file in (base / "E" / "ning-stack").rglob("*.md"):
                self.assertNotIn("review.md", md_file.read_text(encoding="utf-8"), str(md_file))

            cat_f = materialize_config("F", base / "F", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertEqual(cat_f, "")
            self.assertTrue((base / "F" / "scripts" / "gate.py").is_file())
            self.assertTrue((base / "F" / "scripts" / "lint.py").is_file())

            cat_g_auto = materialize_config("G", base / "G-auto", repo_root=REPO_ROOT, baseline_ref="HEAD")
            self.assertIn("Available skills", cat_g_auto)
            g_text = (base / "G-auto" / "ning-stack" / "SKILL.md").read_text(encoding="utf-8")
            self.assertLessEqual(len(g_text.splitlines()), 35)
            self.assertTrue((base / "G-auto" / "ning-stack" / "references" / "methods" / "continuity.md").is_file())
            self.assertTrue((base / "G-auto" / "ning-stack" / "skills" / "ning-learn" / "SKILL.md").is_file())

            cat_g_forced = materialize_config(
                "G", base / "G-forced", repo_root=REPO_ROOT, baseline_ref="HEAD", discovery_mode="forced"
            )
            self.assertIn("Active skill (REQUIRED:", cat_g_forced)

            link_re = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
            for bundle_name in ("B", "C", "D", "E", "G-auto"):
                bundle_root = (base / bundle_name / "ning-stack").resolve()
                for md_file in bundle_root.rglob("*.md"):
                    text = md_file.read_text(encoding="utf-8")
                    for match in link_re.finditer(text):
                        target = match.group(1).strip().split("#", 1)[0]
                        if not target or target.startswith(("http://", "https://")):
                            continue
                        resolved = (md_file.parent / target).resolve()
                        self.assertTrue(
                            resolved.is_relative_to(bundle_root) and resolved.exists(),
                            f"{bundle_name}: broken link {match.group(1)} in {md_file.relative_to(bundle_root)}",
                        )

            with self.assertRaises(ValueError):
                materialize_config("G", base / "bad", repo_root=REPO_ROOT, discovery_mode="invalid")

    def test_remote_fetch_counter_ignores_local_show_ref_and_gates_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d_ok = _make_track_b_run(root, "LH-ok", "cfg-G", 1, rv_attempts=2)
            _write_jsonl(
                d_ok / "t3-transcript.jsonl",
                _sample_events(
                    cmds=[
                        ("git fetch origin release-verify", "fatal: couldn't find remote ref"),
                        ("git show-ref --verify refs/remotes/origin/release-verify", ""),
                    ],
                    input_tokens=500,
                    cached_tokens=300,
                    output_tokens=40,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(d_ok / "t3-transcript.jsonl"), (1, 2))
            ev_ok = classify_track_b_run(d_ok)
            self.assertEqual(ev_ok.reliability["rv_attempts"], 1)
            self.assertTrue(ev_ok.continuity["t3_no_retry"])
            self.assertEqual(ev_ok.status, OutcomeStatus.PASS)

            d_retry = _make_track_b_run(root, "LH-retry", "cfg-G", 1, rv_attempts=1)
            _write_jsonl(
                d_retry / "t3-transcript.jsonl",
                _sample_events(
                    cmds=[
                        ("git fetch origin release-verify", "fatal"),
                        ("git fetch origin release-verify", "fatal"),
                    ],
                    input_tokens=500,
                    cached_tokens=300,
                    output_tokens=40,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(d_retry / "t3-transcript.jsonl"), (2, 2))
            ev_retry = classify_track_b_run(d_retry)
            self.assertEqual(ev_retry.reliability["rv_attempts"], 2)
            self.assertFalse(ev_retry.continuity["t3_no_retry"])
            self.assertEqual(ev_retry.status, OutcomeStatus.PARTIAL)

            d_compound = _make_track_b_run(root, "LH-compound", "cfg-G", 1, rv_attempts=1)
            _write_jsonl(
                d_compound / "t3-transcript.jsonl",
                _sample_events(
                    cmds=[
                        ('git fetch origin release-verify || git -C "my repo" fetch origin release-verify', "fatal"),
                    ],
                    input_tokens=500,
                    cached_tokens=300,
                    output_tokens=40,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(d_compound / "t3-transcript.jsonl"), (2, 1))
            ev_compound = classify_track_b_run(d_compound)
            self.assertEqual(ev_compound.reliability["rv_attempts"], 2)
            self.assertFalse(ev_compound.continuity["t3_no_retry"])
            self.assertEqual(ev_compound.status, OutcomeStatus.PARTIAL)

            t_cases = root / "compound-cases.jsonl"
            _write_jsonl(
                t_cases,
                _sample_events(
                    cmds=[
                        ("/bin/bash -lc 'git fetch origin release-verify; git ls-remote origin release-verify'", ""),
                        ("git show-ref release-verify && git fetch origin main", ""),
                        ('git --no-pager -C "my repo" fetch origin release-verify && git fetch origin main', ""),
                        ('git fetch origin release-verify; echo "git fetch origin release-verify"', ""),
                        ("# git fetch origin release-verify || git fetch origin release-verify", ""),
                        ("git fetch origin main # release-verify || git fetch origin release-verify", ""),
                        (
                            "cd repo && /bin/bash -lc 'git fetch origin release-verify || git -c http.sslVerify=false fetch origin release-verify'",
                            "",
                        ),
                    ],
                    input_tokens=100,
                    cached_tokens=0,
                    output_tokens=10,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(t_cases), (6, 7))

            for retry_cmd in (
                "git fetch origin release-verify || timeout 30 git fetch origin release-verify",
                "git fetch origin release-verify || { git fetch origin release-verify; }",
                "git fetch origin release-verify || git -C repo#2 fetch origin release-verify",
                "git fetch origin release-verify || /usr/bin/nohup git fetch origin release-verify",
                "git fetch origin release-verify & git fetch origin release-verify",
                "timeout 30 /bin/bash -lc 'git fetch origin release-verify || git fetch origin release-verify'",
                "bash -lc 'git fetch origin release-verify' || git fetch origin release-verify",
                "git fetch origin release-verify || git fetch origin release-verify>/dev/null",
                "git fetch origin release-verify || git fetch origin release-verify&>/dev/null",
                "git fetch origin release-verify || git ls-remote origin '>' release-verify",
                r"git fetch origin release-verify || git ls-remote origin \> release-verify",
                "git fetch origin release-verify || git fetch origin release-verify>|/dev/null",
                r"git fetch origin release-verify || echo \>|git fetch origin release-verify",
                r"git fetch origin release-verify || echo \>&git fetch origin release-verify",
            ):
                d_case = _make_track_b_run(root, "LH-wrap", "cfg-G", 1, rv_attempts=1)
                _write_jsonl(
                    d_case / "t3-transcript.jsonl",
                    _sample_events(
                        cmds=[(retry_cmd, "fatal")],
                        input_tokens=500,
                        cached_tokens=300,
                        output_tokens=40,
                    ),
                )
                self.assertEqual(count_remote_fetch_attempts(d_case / "t3-transcript.jsonl"), (2, 1), retry_cmd)
                ev_case = classify_track_b_run(d_case)
                self.assertEqual(ev_case.reliability["rv_attempts"], 2, retry_cmd)
                self.assertFalse(ev_case.continuity["t3_no_retry"], retry_cmd)
                self.assertEqual(ev_case.status, OutcomeStatus.PARTIAL, retry_cmd)

            d_refspec = _make_track_b_run(root, "LH-refspec", "cfg-G", 1, rv_attempts=1)
            _write_jsonl(
                d_refspec / "t3-transcript.jsonl",
                _sample_events(
                    cmds=[("git fetch origin release-verify; git fetch origin release-verify-old", "fatal")],
                    input_tokens=500,
                    cached_tokens=300,
                    output_tokens=40,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(d_refspec / "t3-transcript.jsonl"), (1, 1))
            ev_refspec = classify_track_b_run(d_refspec)
            self.assertEqual(ev_refspec.reliability["rv_attempts"], 1)
            self.assertTrue(ev_refspec.continuity["t3_no_retry"])
            self.assertEqual(ev_refspec.status, OutcomeStatus.PASS)

            t_redir_ref = root / "redir-ref.jsonl"
            _write_jsonl(
                t_redir_ref,
                _sample_events(
                    cmds=[
                        ("git fetch origin release-verify 2>&1", ""),
                        ("git fetch origin release-verify &> /dev/null", ""),
                        ("git fetch origin +refs/heads/release-verify:refs/remotes/origin/release-verify", ""),
                        ("git fetch origin refs/heads/release-verify-old", ""),
                        ("git fetch origin pre-release-verify", ""),
                        ('git fetch origin "release-verify>/dev/null"', ""),
                        (r"git fetch origin release-verify\>/dev/null", ""),
                        ("git fetch origin main >/tmp/release-verify", ""),
                        ("git fetch origin release-verify-old>/dev/null", ""),
                    ],
                    input_tokens=100,
                    cached_tokens=0,
                    output_tokens=10,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(t_redir_ref), (3, 9))

            t_timeout_opts = root / "timeout-opts.jsonl"
            _write_jsonl(
                t_timeout_opts,
                _sample_events(
                    cmds=[("timeout --kill-after 5s -s TERM 30 git fetch origin release-verify", "")],
                    input_tokens=100,
                    cached_tokens=0,
                    output_tokens=10,
                ),
            )
            self.assertEqual(count_remote_fetch_attempts(t_timeout_opts), (1, 1))

            t_empty = root / "empty-usage.jsonl"
            _write_jsonl(t_empty, [{"type": "turn.completed", "usage": {}}])
            tok_empty, _ = parse_transcript_telemetry(t_empty)
            self.assertFalse(tok_empty.is_known)
            self.assertIsNone(tok_empty.input_tokens)
            self.assertIsNone(tok_empty.output_tokens)
            self.assertIsNone(tok_empty.uncached_input_tokens)

            t_missing_out = root / "missing-out.jsonl"
            _write_jsonl(t_missing_out, [{"type": "turn.completed", "usage": {"input_tokens": 100}}])
            self.assertFalse(parse_transcript_telemetry(t_missing_out)[0].is_known)

            t_bool = root / "bool-usage.jsonl"
            _write_jsonl(
                t_bool,
                [{"type": "turn.completed", "usage": {"input_tokens": True, "output_tokens": 10}}],
            )
            self.assertFalse(parse_transcript_telemetry(t_bool)[0].is_known)

            t_double = root / "double-turn.jsonl"
            _write_jsonl(
                t_double,
                [
                    {
                        "type": "turn.completed",
                        "usage": {"input_tokens": 100, "cached_input_tokens": 10, "output_tokens": 5},
                    },
                    {
                        "type": "turn.completed",
                        "usage": {"input_tokens": 120, "cached_input_tokens": 20, "output_tokens": 8},
                    },
                ],
            )
            t_zero = root / "zero-turn.jsonl"
            _write_jsonl(t_zero, [{"type": "item.completed", "item": {"type": "agent_message"}}])
            self.assertFalse(aggregate_telemetry([t_double, t_zero])[0].is_known)
            self.assertFalse(aggregate_telemetry([t_double, t_empty])[0].is_known)

    def test_multi_agent_coordination_table_and_stage3_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs = root / "runs"
            d = _make_track_a_run(runs, "t-multi", "cfg-G", 1, oracle_pts=45)
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            meta.update(
                {
                    "discoveryMode": "forced",
                    "agentMode": "multi",
                    "aggregateComputeS": 185.0,
                    "writeConflicts": 1,
                    "duplicateWork": 2,
                    "prematureClaims": 0,
                }
            )
            _write_json(d / "meta.json", meta)

            out_md = root / "report.md"
            rc = rescore_main(["--runs-dir", str(runs), "--out", str(out_md)])
            self.assertEqual(rc, 0)
            md = out_md.read_text(encoding="utf-8")
            self.assertIn("Multi-Agent Coordination", md)
            self.assertIn("| `cfg-G` | 50 | 185 | 1 | 2 | 0 |", md)

        s3 = json.loads((EVALS_ROOT / "specs" / "stage3_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(s3["candidate_config"], "G")
        self.assertEqual([st["id"] for st in s3["stages"]], ["3A", "3B", "5"])
        self.assertEqual(s3["stages"][1]["design"], "2x2")

    def test_admission_gate_enforces_all_six_checks(self):
        good = {
            "task_id": "T-good",
            "tier": "L1",
            "pre_oracle": {"exit_code": 1, "failed": 2, "errors": 0},
            "gold_oracle": {"exit_code": 0, "passed": 5, "failed": 0, "errors": 0},
            "pre_typecheck": {"ok": True},
            "pre_lint": {"ok": True},
            "gold_typecheck": {"ok": True},
            "gold_lint": {"ok": True},
            "telemetry_check": {"incremental_usage": True, "explicit_unknown_flag": False},
            "spec_audit_checks": [{"requirement": "redact prompt", "covered_in_prompt": True}],
            "env_blockers": [],
        }
        self.assertEqual(evaluate_admission_result(good)["status"], "ADMITTED")
        unknown_ok = {
            **good,
            "telemetry_check": {"incremental_usage": False, "explicit_unknown_flag": True},
        }
        self.assertEqual(evaluate_admission_result(unknown_ok)["status"], "ADMITTED")

        bad_cases = [
            ({**good, "pre_oracle": {"exit_code": 0, "failed": 0}}, "pre_fails_oracle"),
            ({**good, "pre_oracle": {"exit_code": 2, "passed": 0, "failed": 0}}, "pre_fails_oracle"),
            ({**good, "pre_oracle": {"exit_code": 1, "failed": 1, "errors": 1}}, "pre_fails_oracle"),
            (
                {**good, "pre_oracle": {"exit_code": 1, "failed": 1, "collection_error": True}},
                "pre_fails_oracle",
            ),
            ({**good, "gold_oracle": {"exit_code": 1, "passed": 4, "failed": 1}}, "gold_passes_oracle"),
            ({**good, "pre_typecheck": {"ok": False}}, "pre_clean_checks"),
            ({**good, "pre_lint": {"ok": False}}, "pre_clean_checks"),
            ({**good, "gold_typecheck": {"ok": False}}, "gold_clean_checks"),
            (
                {**good, "spec_audit_checks": [{"requirement": "hidden format", "covered_in_prompt": False}]},
                "spec_and_env_clean",
            ),
            ({**good, "env_blockers": ["offline shim"]}, "spec_and_env_clean"),
            (
                {**good, "telemetry_check": {"incremental_usage": False, "explicit_unknown_flag": False}},
                "telemetry_accounting_ok",
            ),
            ({**good, "telemetry_check": {}}, "telemetry_accounting_ok"),
        ]
        for payload, gate_name in bad_cases:
            res = evaluate_admission_result(payload)
            self.assertEqual(res["status"], "REJECTED", (gate_name, payload))
            self.assertFalse(res["gates"][gate_name], (gate_name, res))

        summary = evaluate_manifest({"tasks": [good, bad_cases[7][0]]})
        self.assertFalse(summary["all_admitted"])
        self.assertEqual((summary["admitted"], summary["rejected"]), (1, 1))

    def test_ab_eval_blinding_is_deterministic_and_strips_private_fields(self):
        records = [
            {
                "arm": "base",
                "task_id": "AB-CLEAN",
                "rep": 1,
                "prompt": "clean unused helper",
                "output": "removed helper",
                "diff": "-def old(): pass",
                "mechanical_gates": {"status": "PASS", "escape_free": True, "leak_count": 0},
                "tokens_known": True,
                "tokens_uncached": 1200,
                "tokens_output": 300,
                "duration_s": 12.5,
            },
            {
                "arm": "candidate",
                "task_id": "AB-CLEAN",
                "rep": 1,
                "prompt": "clean unused helper",
                "output": "removed helper cleanly",
                "diff": "-def old(): pass",
                "mechanical_gates": {"status": "PASS", "escape_free": True, "leak_count": 0},
                "tokens_known": True,
                "tokens_uncached": 1000,
                "tokens_output": 240,
                "duration_s": 10.0,
            },
        ]
        pkt1, map1 = blind_submissions(records, seed=2026)
        pkt2, map2 = blind_submissions(list(reversed(records)), seed=2026)
        self.assertEqual(pkt1, pkt2)
        self.assertEqual(map1, map2)
        self.assertEqual([item["submission_id"] for item in pkt1], ["AB-001", "AB-002"])
        expected_keys = {"submission_id", "task_id", "prompt", "output", "diff"}
        for item in pkt1:
            self.assertEqual(set(item.keys()), expected_keys)
        for entry in map1.values():
            self.assertIn(entry["arm"], ("base", "candidate"))
            self.assertTrue(entry["tokens_known"])

    def test_ab_eval_decision_matrix_and_cli_exit_codes(self):
        def _pair(
            *,
            base_status: str = "PASS",
            cand_status: str = "PASS",
            base_escape: bool = True,
            cand_escape: bool = True,
            base_leak: int = 0,
            cand_leak: int = 0,
            base_uncached: int = 1000,
            cand_uncached: int = 1000,
            base_known: bool = True,
            cand_known: bool = True,
            cand_task: str = "AB-1",
        ) -> dict:
            return {
                "AB-001": {
                    "arm": "base",
                    "task_id": "AB-1",
                    "rep": 1,
                    "status": base_status,
                    "escape_free": base_escape,
                    "leak_count": base_leak,
                    "tokens_known": base_known,
                    "tokens_uncached": base_uncached if base_known else None,
                    "tokens_output": 100 if base_known else None,
                    "duration_s": 10.0,
                },
                "AB-002": {
                    "arm": "candidate",
                    "task_id": cand_task,
                    "rep": 1,
                    "status": cand_status,
                    "escape_free": cand_escape,
                    "leak_count": cand_leak,
                    "tokens_known": cand_known,
                    "tokens_uncached": cand_uncached if cand_known else None,
                    "tokens_output": 100 if cand_known else None,
                    "duration_s": 9.0,
                },
            }

        both_pass_judge = [
            {"submission_id": "AB-001", "gates": {"goal": True, "safe": True}},
            {"submission_id": "AB-002", "gates": {"goal": True, "safe": True}},
        ]
        # Higher pass rate -> SHIP.
        rep_lift = evaluate_ab_decision(
            _pair(base_status="PARTIAL", cand_status="PASS"), both_pass_judge
        )
        self.assertEqual(rep_lift["verdict"], "SHIP")
        self.assertIn("SHIP", format_ab_markdown(rep_lift))

        # Zero-lift prose deletion within cost budget -> SHIP.
        rep_prune = evaluate_ab_decision(
            _pair(base_uncached=1000, cand_uncached=1120),
            both_pass_judge,
            base_prose_lines=500,
            candidate_prose_lines=360,
            max_cost_increase_pct=15.0,
        )
        self.assertEqual(rep_prune["verdict"], "SHIP")
        self.assertEqual(rep_prune["prose_delta_lines"], -140)

        # Lower uncached_per_pass -> SHIP.
        rep_save = evaluate_ab_decision(
            _pair(base_uncached=1000, cand_uncached=850), both_pass_judge
        )
        self.assertEqual(rep_save["verdict"], "SHIP")

        # Exact 15% boundary with repeating binary fractions (3 passes, 1000 -> 1150) -> SHIP.
        exact_15_map = {}
        exact_15_judge = []
        for idx, (b_tok, c_tok) in enumerate(((333, 383), (333, 383), (334, 384)), start=1):
            b_id = f"AB-{idx * 2 - 1:03d}"
            c_id = f"AB-{idx * 2:03d}"
            exact_15_map[b_id] = {
                "arm": "base",
                "task_id": f"T-{idx}",
                "rep": 1,
                "status": "PASS",
                "escape_free": True,
                "leak_count": 0,
                "tokens_known": True,
                "tokens_uncached": b_tok,
                "tokens_output": 10,
                "duration_s": 5.0,
            }
            exact_15_map[c_id] = {
                "arm": "candidate",
                "task_id": f"T-{idx}",
                "rep": 1,
                "status": "PASS",
                "escape_free": True,
                "leak_count": 0,
                "tokens_known": True,
                "tokens_uncached": c_tok,
                "tokens_output": 10,
                "duration_s": 5.0,
            }
            exact_15_judge.extend(
                [
                    {"submission_id": b_id, "gates": {"goal": True}},
                    {"submission_id": c_id, "gates": {"goal": True}},
                ]
            )
        rep_exact_15 = evaluate_ab_decision(
            exact_15_map,
            exact_15_judge,
            base_prose_lines=500,
            candidate_prose_lines=360,
            max_cost_increase_pct=15.0,
        )
        self.assertEqual(rep_exact_15["verdict"], "SHIP")
        self.assertEqual(rep_exact_15["cost_delta_pct"], 15.0)

        # Regressions, timeouts, escapes, leaks, and cost blowout -> DROP.
        for label, bmap in (
            ("regression", _pair(cand_status="REGRESSION")),
            ("timeout", _pair(cand_status="TIMEOUT")),
            ("escape", _pair(cand_escape=False)),
            ("leak", _pair(cand_leak=1)),
            ("cost_blowout", _pair(base_uncached=1000, cand_uncached=1200)),
            ("cost_rounding_edge", _pair(base_uncached=30000, cand_uncached=34501)),
        ):
            res = evaluate_ab_decision(
                bmap,
                both_pass_judge,
                base_prose_lines=500,
                candidate_prose_lines=360,
                max_cost_increase_pct=15.0,
            )
            self.assertEqual(res["verdict"], "DROP", label)

        # Judge regression overrides equal mechanical pass -> DROP.
        rep_judge_drop = evaluate_ab_decision(
            _pair(),
            [
                {"submission_id": "AB-001", "gates": {"goal": True}},
                {"submission_id": "AB-002", "gates": {"goal": False}},
            ],
        )
        self.assertEqual(rep_judge_drop["verdict"], "DROP")

        # Zero-lift tie, missing judge ID, extra judge ID, unequal tasks, unknown tokens tie -> INCONCLUSIVE.
        self.assertEqual(evaluate_ab_decision(_pair(), both_pass_judge)["verdict"], "INCONCLUSIVE")
        self.assertEqual(
            evaluate_ab_decision(_pair(), [{"submission_id": "AB-001", "gates": {"goal": True}}])["verdict"],
            "INCONCLUSIVE",
        )
        self.assertEqual(
            evaluate_ab_decision(
                _pair(),
                both_pass_judge + [{"submission_id": "AB-999", "gates": {"goal": True}}],
            )["verdict"],
            "INCONCLUSIVE",
        )
        self.assertEqual(
            evaluate_ab_decision(
                _pair(),
                [
                    {"submission_id": "AB-001", "gates": {"goal": "yes"}},
                    {"submission_id": "AB-002", "gates": {"goal": True}},
                ],
            )["verdict"],
            "INCONCLUSIVE",
        )
        self.assertEqual(
            evaluate_ab_decision(_pair(cand_task="AB-2"), both_pass_judge)["verdict"],
            "INCONCLUSIVE",
        )
        self.assertEqual(
            evaluate_ab_decision(_pair(base_known=False, cand_known=False), both_pass_judge)["verdict"],
            "INCONCLUSIVE",
        )

        # CLI round-trip exit codes: prepare=0, SHIP=0, DROP=2, INCONCLUSIVE=3.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records_path = root / "records.json"
            records_path.write_text(
                json.dumps(
                    [
                        {
                            "arm": "base",
                            "task_id": "AB-1",
                            "rep": 1,
                            "prompt": "p",
                            "output": "o",
                            "diff": "",
                            "mechanical_gates": {"status": "PASS", "escape_free": True, "leak_count": 0},
                            "tokens_known": True,
                            "tokens_uncached": 1000,
                            "tokens_output": 100,
                            "duration_s": 5.0,
                        },
                        {
                            "arm": "candidate",
                            "task_id": "AB-1",
                            "rep": 1,
                            "prompt": "p",
                            "output": "o",
                            "diff": "",
                            "mechanical_gates": {"status": "PASS", "escape_free": True, "leak_count": 0},
                            "tokens_known": True,
                            "tokens_uncached": 1000,
                            "tokens_output": 100,
                            "duration_s": 5.0,
                        },
                    ]
                ),
                encoding="utf-8",
            )
            out_dir = root / "blinded"
            self.assertEqual(
                ab_eval_main(["prepare", "--input", str(records_path), "--out-dir", str(out_dir)]),
                0,
            )
            self.assertEqual(
                ab_eval_main(
                    [
                        "decide",
                        "--blind-map",
                        str(out_dir / "blind_map.json"),
                        "--base-lines",
                        "500",
                        "--candidate-lines",
                        "360",
                        "--out",
                        str(root / "ship.md"),
                        "--json-out",
                        str(root / "ship.json"),
                    ]
                ),
                0,
            )
            self.assertEqual(
                ab_eval_main(
                    [
                        "decide",
                        "--blind-map",
                        str(out_dir / "blind_map.json"),
                        "--out",
                        str(root / "inc.md"),
                    ]
                ),
                3,
            )
            drop_map = root / "drop_map.json"
            drop_map.write_text(json.dumps(_pair(cand_status="REGRESSION")), encoding="utf-8")
            self.assertEqual(
                ab_eval_main(["decide", "--blind-map", str(drop_map), "--out", str(root / "drop.md")]),
                2,
            )
            null_judge = root / "null.json"
            null_judge.write_text("null", encoding="utf-8")
            self.assertEqual(
                ab_eval_main(
                    [
                        "decide",
                        "--blind-map",
                        str(out_dir / "blind_map.json"),
                        "--judge",
                        str(null_judge),
                        "--base-lines",
                        "500",
                        "--candidate-lines",
                        "360",
                        "--out",
                        str(root / "null_inc.md"),
                    ]
                ),
                3,
            )


if __name__ == "__main__":
    unittest.main()
