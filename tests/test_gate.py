from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gate.py"
HEAD = "a" * 40
OTHER = "b" * 40

# A stand-in `gh` that replays canned answers. Each answer is used once, by the
# first unused entry whose `match` is a substring of the joined arguments.
FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
state_file = os.environ["FAKE_GH_STATE"]
with open(state_file, encoding="utf-8") as f:
    state = json.load(f)
line = " ".join(sys.argv[1:])
state["calls"].append(line)
for answer in state["answers"]:
    if not answer.get("used") and answer["match"] in line:
        answer["used"] = True
        break
else:
    answer = {"code": 99, "stdout": "", "stderr": "unexpected call: " + line}
with open(state_file, "w", encoding="utf-8") as f:
    json.dump(state, f)
sys.stdout.write(answer["stdout"])
sys.stderr.write(answer["stderr"])
sys.exit(answer["code"])
"""


def view(head=HEAD, state="OPEN", draft=False, auto=None, mergeable="MERGEABLE", review=None, labels=None):
    return {
        "match": "pr view",
        "code": 0,
        "stdout": json.dumps(
            {"headRefOid": head, "state": state, "isDraft": draft, "autoMergeRequest": auto,
             "baseRefName": "main", "mergeable": mergeable, "reviewDecision": review,
             "labels": [{"name": name} for name in (labels or [])]}
        ),
        "stderr": "",
    }


def checks(match, rows, code=0):
    return {"match": match, "code": code, "stdout": json.dumps(rows), "stderr": ""}


def required(rows, code=0):
    return checks("--required", rows, code)


def all_checks(rows, code=0):
    return checks("pr checks 7 -R o/r --json", rows, code)


def row(name, bucket="pass", state="SUCCESS"):
    return {"name": name, "bucket": bucket, "state": state}


NO_REQUIRED = {
    "match": "--required",
    "code": 1,
    "stdout": "",
    "stderr": "no required checks reported on the 'feature' branch\n",
}


class Gate(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        if sys.platform == "win32":
            (root / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
            (root / "gh.cmd").write_text(
                f'@echo off\r\n"{sys.executable}" "%~dp0fake_gh.py" %*\r\n',
                encoding="utf-8",
            )
        else:
            gh = root / "gh"
            gh.write_text(FAKE_GH, encoding="utf-8")
            gh.chmod(0o755)
        self.state = root / "state.json"

    def tearDown(self):
        self.dir.cleanup()

    def gate(self, answers, *extra, head=HEAD, finish="ready", policy=None, rules=None, classic_checks=None, policy_unavailable=False):
        contexts = policy if policy is not None else []
        answers = [
            checks("branches/main/protection", {"required_status_checks": {
                "contexts": contexts, "checks": classic_checks or []}}),
            checks("rules/branches/", [rules or []]),
            *answers,
        ]
        if policy_unavailable:
            message = "Upgrade to GitHub Pro or make this repository public to enable this feature."
            for index, answer in enumerate(answers[:2]):
                body = {"message": message, "status": "403"}
                answer.update(code=1, stdout=json.dumps(body if index == 0 else [body]), stderr=message)
        self.state.write_text(json.dumps({"answers": answers, "calls": []}), encoding="utf-8")
        env = {
            **os.environ,
            "PATH": f"{self.dir.name}{os.pathsep}{os.environ['PATH']}",
            "FAKE_GH_STATE": str(self.state),
        }
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--repo", "o/r", "--pr", "7",
             "--head", head, "--finish", finish, *extra],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        )
        return result, json.loads(self.state.read_text(encoding="utf-8"))["calls"]

    def passes(self, answers, *extra, **kw):
        result, calls = self.gate(answers, *extra, **kw)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "PASS: remote state checks only")
        return calls

    def fails(self, answers, expect, *extra, **kw):
        result, _ = self.gate(answers, *extra, **kw)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("PASS", result.stdout)
        self.assertIn(expect, result.stdout + result.stderr)

    def test_good_result_only_reads(self):
        calls = self.passes([view(), required([row("build")]), view()])
        for call in calls:
            self.assertRegex(call, r"^(pr (view|checks) |api --method GET )")

    def test_conflict_or_unknown_mergeability_blocks_either_snapshot(self):
        for state in ("CONFLICTING", "UNKNOWN"):
            for index in (0, 1):
                with self.subTest(state=state, snapshot=index):
                    views = [view(), view()]
                    views[index] = view(mergeable=state)
                    self.fails([views[0], required([row("build")]), views[1]], state)

    def test_changes_requested_blocks_either_snapshot(self):
        for index in (0, 1):
            with self.subTest(snapshot=index):
                views = [view(), view()]
                views[index] = view(review="CHANGES_REQUESTED")
                self.fails([views[0], required([row("build")]), views[1]], "CHANGES_REQUESTED")

    def test_review_summary_does_not_replace_callers_review_decision(self):
        for review in (None, "", "APPROVED", "REVIEW_REQUIRED"):
            with self.subTest(review=review):
                result, _ = self.gate([view(review=review), required([row("build")]), view(review=review)])
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.splitlines()[0], "PASS: remote state checks only")
                self.assertIn("Checked:", result.stdout)
                outstanding = result.stdout.split("Owner must verify:", 1)[1]
                for condition in ("independent review", "required human approvals", "unresolved findings",
                                  "authorization", "queue state", "base interactions",
                                  "skipped/fast-only check scope", "final pinned merge"):
                    self.assertIn(condition, outstanding)

    def test_missing_or_invalid_gate_states_fail_closed(self):
        for field, values in (("mergeable", (None, "OTHER", [])),
                              ("reviewDecision", (False, "OTHER", {}))):
            for invalid in (*values, "missing"):
                with self.subTest(field=field, invalid=invalid):
                    answer = view()
                    body = json.loads(answer["stdout"])
                    if invalid == "missing":
                        del body[field]
                    else:
                        body[field] = invalid
                    answer["stdout"] = json.dumps(body)
                    self.fails([answer, required([row("build")]), view()], field)

    def test_never_reported_classic_requirement_cannot_pass(self):
        self.fails([view(), required([row("build")]), view()], "never-reported",
                   policy=["build", "never-reported"])

    def test_never_reported_ruleset_requirement_cannot_pass(self):
        rules = [{"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "never-reported"}]}}]
        self.fails([view(), required([row("build")]), view()], "never-reported", rules=rules)

    def test_app_bound_requirement_is_not_lost_from_classic_policy(self):
        self.fails([view(), required([row("build")]), view()], "never-reported",
                   classic_checks=[{"context": "never-reported", "app_id": 42}])

    def test_allow_no_checks_cannot_waive_policy_access_errors(self):
        result, _ = self.gate([view(), required([]), view()], "--allow-no-checks")
        self.assertEqual(result.returncode, 0, result.stdout)
        data = json.loads(self.state.read_text(encoding="utf-8"))
        for answer in data["answers"]:
            answer.pop("used", None)
            if "/protection" in answer["match"]:
                answer.update(code=1, stdout="", stderr="HTTP 403: denied")
        self.state.write_text(json.dumps(data), encoding="utf-8")
        env = {**os.environ, "PATH": f"{self.dir.name}{os.pathsep}{os.environ['PATH']}",
               "FAKE_GH_STATE": str(self.state)}
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "--repo", "o/r", "--pr", "7",
                                 "--head", HEAD, "--finish", "ready", "--allow-no-checks"],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("403", result.stdout)

    def test_plan_without_protection_requires_explicit_project_policy(self):
        answers = [view(), NO_REQUIRED, view()]
        self.passes(answers, "--allow-no-checks", policy_unavailable=True)
        self.fails(answers, "no required checks", policy_unavailable=True)
        self.fails([view(), NO_REQUIRED, all_checks([]), view()], "build",
                   "--require-check", "build", policy_unavailable=True)

    def test_stale_head(self):
        self.fails([view(head=OTHER), required([row("build")]), view(head=OTHER)], "head")

    def test_closed_and_draft_prs_fail(self):
        self.fails([view(state="CLOSED"), required([row("b")]), view(state="CLOSED")], "open")
        self.fails([view(draft=True), required([row("b")]), view(draft=True)], "draft")

    def test_ready_requires_auto_merge_off_but_merged_does_not(self):
        on = {"enabledBy": {"login": "x"}}
        answers = [view(auto=on), required([row("b")]), view(auto=on)]
        self.fails(answers, "auto-merge")
        self.passes(answers, finish="merged")

    def test_nonpassing_required_checks_fail_even_when_gh_returns_json(self):
        for bucket, state, code in [
            ("pending", "IN_PROGRESS", 8),
            ("fail", "FAILURE", 1),
            ("cancel", "CANCELLED", 1),
            ("skipping", "SKIPPED", 0),
        ]:
            with self.subTest(bucket):
                self.fails([view(), required([row("build"), row("test", bucket, state)], code), view()], "test")

    def test_same_name_passing_context_cannot_mask_failing_one(self):
        rows = [row("build"), row("build", "fail", "FAILURE")]
        self.fails([view(), required(rows, 1), view()], "build")

    def test_explicit_checks_supplement_required_policy(self):
        everything = [row("build"), row("e2e")]
        answers = [view(), required([row("build")]), all_checks(everything), view()]
        self.passes(answers, "--require-check", "e2e")
        missing = [view(), required([row("build")]), all_checks([row("build")]), view()]
        self.fails(missing, "e2e", "--require-check", "e2e")

    def test_explicit_checks_never_waive_a_failing_server_requirement(self):
        answers = [
            view(),
            required([row("build", "fail", "FAILURE")], 1),
            all_checks([row("build", "fail", "FAILURE"), row("e2e")], 1),
            view(),
        ]
        self.fails(answers, "build", "--require-check", "e2e")

    def test_no_required_policy_needs_names_or_flag(self):
        self.fails([view(), NO_REQUIRED, view()], "no required checks")
        self.passes([view(), NO_REQUIRED, view()], "--allow-no-checks")
        named = [view(), NO_REQUIRED, all_checks([row("e2e")]), view()]
        self.passes(named, "--require-check", "e2e")

    def test_allow_no_checks_never_waives_query_failure_or_failing_check(self):
        broken = {"match": "--required", "code": 1, "stdout": "", "stderr": "HTTP 502\n"}
        self.fails([view(), broken, view()], "502", "--allow-no-checks")
        failing = required([row("build", "fail", "FAILURE")], 1)
        self.fails([view(), failing, view()], "build", "--allow-no-checks")

    def test_malformed_responses_fail_closed(self):
        garbage = {"match": "--required", "code": 0, "stdout": "not json", "stderr": ""}
        self.fails([view(), garbage, view()], "checks")
        self.fails([view(), required([{"name": "build"}]), view()], "build")
        self.fails([view(), required({"name": "build"}), view()], "checks")
        no_head = {"match": "pr view", "code": 0, "stdout": "{}", "stderr": ""}
        self.fails([no_head, required([row("b")]), no_head], "pr view")

    def test_query_errors_fail_closed(self):
        broken = {"match": "pr view", "code": 1, "stdout": "", "stderr": "HTTP 404\n"}
        self.fails([broken], "404")

    def test_head_moving_between_snapshots_fails(self):
        self.fails([view(), required([row("build")]), view(head=OTHER)], "head")

    def test_auto_merge_enabled_between_snapshots_fails_ready(self):
        on = {"enabledBy": {"login": "x"}}
        self.fails([view(), required([row("build")]), view(auto=on)], "auto-merge")

    def test_missing_or_invalid_labels_fail_closed(self):
        for invalid in ("missing", None, "train:queue", [{}], [{"name": ""}], [{"name": 42}]):
            with self.subTest(invalid=invalid):
                answer = view()
                body = json.loads(answer["stdout"])
                if invalid == "missing":
                    del body["labels"]
                else:
                    body["labels"] = invalid
                answer["stdout"] = json.dumps(body)
                self.fails([answer, required([row("build")]), view()], "labels")

    def test_require_label_checks_both_snapshots(self):
        queued = view(labels=["train:queue"])
        plain = view(labels=[])
        result, _ = self.gate(
            [queued, required([row("build")]), queued],
            "--require-label", "train:queue",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("required labels", result.stdout)
        for views in ([plain, queued], [queued, plain]):
            with self.subTest(views=views):
                self.fails([views[0], required([row("build")]), views[1]],
                           "train:queue", "--require-label", "train:queue")

    def test_missing_or_invalid_auto_merge_request_fails_closed(self):
        for finish in ("ready", "queued"):
            for invalid in ("missing", False, True, {}, [], "on", 1):
                with self.subTest(finish=finish, invalid=invalid):
                    answer = view()
                    body = json.loads(answer["stdout"])
                    if invalid == "missing":
                        del body["autoMergeRequest"]
                    else:
                        body["autoMergeRequest"] = invalid
                    answer["stdout"] = json.dumps(body)
                    self.fails([answer, required([row("build")]), view()],
                               "autoMergeRequest", finish=finish)

    def test_queued_finish_allows_recognized_incomplete_and_pass_states(self):
        queued = view(labels=["train:queue"])
        for rows, code in [
            ([], 0),
            ([row("build", "pass", "SUCCESS")], 0),
            ([row("build", "pending", "IN_PROGRESS")], 8),
            ([row("build", "pending", "QUEUED")], 8),
            ([row("build", "pending", "STALE")], 8),
            ([row("build", "skipping", "SKIPPED")], 0),
            ([row("build", "skipping", "NEUTRAL")], 0),
        ]:
            with self.subTest(rows=rows):
                result, _ = self.gate(
                    [queued, required(rows, code), queued],
                    "--require-label", "train:queue",
                    finish="queued",
                    policy=["build", "never-reported"],
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("queue enrollment", result.stdout)
                self.assertIn("required labels", result.stdout)

    def test_queued_finish_rejects_unknown_or_contradictory_check_states(self):
        queued = view(labels=["train:queue"])
        for entry, code in [
            (row("build", "unknown", "FAILURE"), 1),
            (row("build", "pending", "FAILURE"), 1),
            (row("build", "pass", "FAILURE"), 1),
            (row("build", "skipping", "ERROR"), 1),
            (row("", "pass", "SUCCESS"), 0),
        ]:
            with self.subTest(entry=entry):
                self.fails([queued, required([entry], code), queued],
                           "check", "--require-label", "train:queue", finish="queued")

    def test_nonzero_exit_with_empty_json_array_fails_closed(self):
        queued = view(labels=["train:queue"])
        for code in (1, 8):
            empty = {"match": "--required", "code": code, "stdout": "[]", "stderr": "unexpected failure"}
            for finish, views, extra in [
                ("queued", [queued, queued], ("--require-label", "train:queue")),
                ("ready", [view(), view()], ("--allow-no-checks",)),
                ("merged", [view(), view()], ("--allow-no-checks",)),
            ]:
                with self.subTest(code=code, finish=finish):
                    self.fails([views[0], empty, views[1]], f"exited {code} with empty results",
                               *extra, finish=finish)
        no_req_json = {"match": "--required", "code": 1, "stdout": "[]",
                       "stderr": "no required checks reported on the 'feature' branch\n"}
        self.passes([queued, no_req_json, queued], "--require-label", "train:queue", finish="queued")
        self.passes([view(), no_req_json, view()], "--allow-no-checks", finish="ready")

    def test_queued_finish_accepts_auto_merge_without_label(self):
        on = {"enabledBy": {"login": "x"}}
        self.passes([view(auto=on), NO_REQUIRED, view(auto=on)], finish="queued", policy=["build"])

    def test_queued_finish_requires_label_or_auto_merge_in_both_snapshots(self):
        on = {"enabledBy": {"login": "x"}}
        plain = view()
        self.fails([plain, NO_REQUIRED, plain], "queued finish requires", finish="queued")
        for views in ([plain, view(auto=on)], [view(auto=on), plain]):
            with self.subTest(views=views):
                self.fails([views[0], NO_REQUIRED, views[1]], "queued finish requires", finish="queued")

    def test_queued_finish_still_blocks_failures_and_named_checks_and_pr_state(self):
        queued = view(labels=["train:queue"])
        for bucket, state in [("fail", "FAILURE"), ("cancel", "CANCELLED")]:
            with self.subTest(bucket=bucket):
                self.fails([queued, required([row("build", bucket, state)], 1), queued],
                           "build", "--require-label", "train:queue", finish="queued")
        self.fails([queued, required([{"name": "build"}]), queued],
                   "build", "--require-label", "train:queue", finish="queued")
        self.fails([queued, NO_REQUIRED, all_checks([]), queued],
                   "fast-gate", "--require-label", "train:queue", "--require-check", "fast-gate", finish="queued")
        self.fails([queued, NO_REQUIRED, all_checks([row("fast-gate", "fail", "FAILURE")], 1), queued],
                   "fast-gate", "--require-label", "train:queue", "--require-check", "fast-gate", finish="queued")
        self.fails([view(draft=True, labels=["train:queue"]), NO_REQUIRED, view(draft=True, labels=["train:queue"])],
                   "draft", "--require-label", "train:queue", finish="queued")
        self.fails([view(state="CLOSED", labels=["train:queue"]), NO_REQUIRED, view(state="CLOSED", labels=["train:queue"])],
                   "open", "--require-label", "train:queue", finish="queued")
        self.fails([view(mergeable="CONFLICTING", labels=["train:queue"]), NO_REQUIRED, view(mergeable="CONFLICTING", labels=["train:queue"])],
                   "CONFLICTING", "--require-label", "train:queue", finish="queued")
        self.fails([view(review="CHANGES_REQUESTED", labels=["train:queue"]), NO_REQUIRED, view(review="CHANGES_REQUESTED", labels=["train:queue"])],
                   "CHANGES_REQUESTED", "--require-label", "train:queue", finish="queued")
        self.fails([queued, NO_REQUIRED, view(head=OTHER, labels=["train:queue"])],
                   "head", "--require-label", "train:queue", finish="queued")


if __name__ == "__main__":
    unittest.main()
