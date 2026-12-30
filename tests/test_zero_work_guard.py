import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from scripts import zero_work_guard


class ZeroWorkGuardTest(unittest.TestCase):
    def test_parses_all_named_runners_and_generic_regex(self):
        cases = [
            (
                "unittest",
                "test_a ... ok\n----------------------------------------------------------------------\nRan 12 tests in 0.1s\n\nOK\n",
                12,
                0,
                True,
            ),
            (
                "pytest",
                "collected 5 items\n\n=== 4 passed, 1 skipped in 0.2s ===\n",
                4,
                1,
                False,
            ),
            (
                "vitest",
                "\x1b[32m Test Files  1 passed (1)\x1b[39m\n\x1b[32m      Tests  7 passed (7)\x1b[39m\n",
                7,
                0,
                True,
            ),
            (
                "jest",
                "Test Suites: 2 passed, 2 total\nTests:       9 passed, 9 total\n",
                9,
                0,
                True,
            ),
            (
                "cargo",
                "test result: ok. 3 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n"
                "test result: ok. 4 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n",
                7,
                1,
                False,
            ),
            (
                "go",
                "--- PASS: TestOne (0.00s)\n--- PASS: TestTwo (0.00s)\n--- SKIP: TestOpt (0.00s)\nPASS\n",
                2,
                1,
                False,
            ),
        ]
        for expected_runner, sample, expected_exec, expected_skip, ok_default in cases:
            with self.subTest(runner=expected_runner):
                parsed = zero_work_guard.parse_test_output(sample, runner="auto")
                if expected_runner == "jest":
                    self.assertEqual(parsed["runner"], "vitest")
                else:
                    self.assertEqual(parsed["runner"], expected_runner)
                self.assertTrue(parsed["parsed"])
                self.assertEqual(parsed["executed"], expected_exec)
                self.assertEqual(parsed["skipped"], expected_skip)
                self.assertEqual(zero_work_guard.evaluate_guard(parsed)["ok"], ok_default)
                self.assertTrue(
                    zero_work_guard.evaluate_guard(parsed, max_skipped=expected_skip)["ok"]
                )

        gen_num = zero_work_guard.parse_test_output(
            "checks_run=6\n", runner="generic", count_regex=r"checks_run=(\d+)"
        )
        self.assertEqual(gen_num["executed"], 6)
        self.assertTrue(zero_work_guard.evaluate_guard(gen_num, min_tests=6)["ok"])

        gen_cnt = zero_work_guard.parse_test_output("OK\nOK\n", runner="generic", count_regex=r"^OK$")
        self.assertEqual(gen_cnt["executed"], 2)

    def test_rejects_zero_tests_silent_skips_unparsed_and_nonzero_exit(self):
        for sample in (
            "Ran 0 tests in 0.000s\n\nOK\n",
            "collected 0 items\n\n=== no tests ran in 0.01s ===\n",
            "No test files found\n",
            "?   \texample.com/pkg\t[no test files]\n",
            "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n",
        ):
            with self.subTest(sample=sample.strip()):
                parsed = zero_work_guard.parse_test_output(sample, runner="auto")
                self.assertTrue(parsed["parsed"])
                self.assertEqual(parsed["executed"], 0)
                self.assertFalse(zero_work_guard.evaluate_guard(parsed)["ok"])

        unparsed = zero_work_guard.parse_test_output("all good!\n", runner="auto")
        self.assertFalse(unparsed["parsed"])
        self.assertFalse(zero_work_guard.evaluate_guard(unparsed)["ok"])

        nonzero = zero_work_guard.parse_test_output("Ran 5 tests in 0.1s\n\nOK\n", runner="unittest")
        self.assertFalse(zero_work_guard.evaluate_guard(nonzero, exit_code=1)["ok"])

        skipped = zero_work_guard.parse_test_output(
            "Ran 3 tests in 0.1s\n\nOK (skipped=2)\n", runner="unittest"
        )
        self.assertEqual(skipped["executed"], 1)
        self.assertFalse(zero_work_guard.evaluate_guard(skipped, max_skipped=0)["ok"])
        self.assertTrue(zero_work_guard.evaluate_guard(skipped, max_skipped=2)["ok"])

        go_sub = zero_work_guard.parse_test_output(
            "--- PASS: TestGroup (0.00s)\n    --- SKIP: TestGroup/optional (0.00s)\nPASS\n",
            runner="auto",
        )
        self.assertEqual(go_sub["runner"], "go")
        self.assertEqual(go_sub["skipped"], 1)
        self.assertFalse(zero_work_guard.evaluate_guard(go_sub, max_skipped=0)["ok"])
        self.assertTrue(zero_work_guard.evaluate_guard(go_sub, max_skipped=1)["ok"])

        vitest_err = zero_work_guard.parse_test_output(
            "Tests  1 passed (1)\nErrors  1 error\n",
            runner="auto",
        )
        self.assertEqual(vitest_err["runner"], "vitest")
        self.assertEqual(vitest_err["errors"], 1)
        self.assertFalse(zero_work_guard.evaluate_guard(vitest_err)["ok"])

        unexp = zero_work_guard.parse_test_output(
            "Ran 1 test in 0.001s\n\nFAILED (unexpected successes=1)\n",
            runner="auto",
        )
        self.assertEqual(unexp["runner"], "unittest")
        self.assertEqual(unexp["failed"], 1)
        self.assertFalse(zero_work_guard.evaluate_guard(unexp)["ok"])

        for sample, exp_runner, exp_err, exp_fail in (
            (" Test Files  1 failed | 1 passed (2)\n      Tests  1 passed (1)\n", "vitest", 1, 0),
            ("Test Suites: 1 failed, 1 passed\nTests: 1 passed, 1 total\n", "vitest", 1, 0),
            (" Test Files  1 failed (1)\n", "vitest", 1, 0),
            ("--- PASS: TestA (0.00s)\n=== RUN   TestB\npanic: boom\nFAIL\texample.com/pkg\t0.012s\n", "go", 0, 1),
            ("test result: FAILED. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n", "cargo", 0, 1),
        ):
            with self.subTest(regression=sample.strip()):
                parsed = zero_work_guard.parse_test_output(sample, runner="auto")
                self.assertEqual(parsed["runner"], exp_runner)
                self.assertTrue(parsed["parsed"])
                self.assertEqual(parsed["errors"], exp_err)
                self.assertEqual(parsed["failed"], exp_fail)
                self.assertFalse(zero_work_guard.evaluate_guard(parsed)["ok"])

        truncated = zero_work_guard.parse_test_output(
            "test_a ... ok\n----------------------------------------------------------------------\nRan 5 tests in 0.100s\n",
            runner="auto",
        )
        self.assertEqual(truncated["runner"], "unittest")
        self.assertFalse(truncated["parsed"])
        self.assertFalse(zero_work_guard.evaluate_guard(truncated)["ok"])

        truncated_after_ok = zero_work_guard.parse_test_output(
            "Ran 0 tests in 0.000s\n\nOK\nRan 5 tests in 0.100s\n",
            runner="auto",
        )
        self.assertEqual(truncated_after_ok["runner"], "unittest")
        self.assertFalse(truncated_after_ok["parsed"])
        self.assertFalse(zero_work_guard.evaluate_guard(truncated_after_ok)["ok"])

        two_ok = zero_work_guard.parse_test_output(
            "Ran 2 tests in 0.01s\n\nOK\nRan 3 tests in 0.02s\n\nOK\n",
            runner="auto",
        )
        self.assertEqual(two_ok["executed"], 5)
        self.assertTrue(zero_work_guard.evaluate_guard(two_ok)["ok"])

        desel_zero = zero_work_guard.parse_test_output(
            "collected 10 items / 10 deselected / 0 selected\n=== 10 deselected in 0.01s ===\n",
            runner="auto",
        )
        self.assertEqual(desel_zero["runner"], "pytest")
        self.assertTrue(desel_zero["parsed"])
        self.assertEqual(desel_zero["executed"], 0)
        self.assertFalse(zero_work_guard.evaluate_guard(desel_zero)["ok"])

        desel_pass = zero_work_guard.parse_test_output(
            "=== 5 passed, 2 deselected in 0.10s ===\n",
            runner="auto",
        )
        self.assertEqual(desel_pass["runner"], "pytest")
        self.assertEqual(desel_pass["executed"], 5)
        self.assertTrue(zero_work_guard.evaluate_guard(desel_pass)["ok"])

    def test_cli_live_command_and_json_out(self):
        py = sys.executable
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "guard.json"
            out = StringIO()
            with redirect_stdout(out):
                rc = zero_work_guard.main(
                    [
                        "--min-tests",
                        "2",
                        "--json-out",
                        str(out_json),
                        "--",
                        py,
                        "-c",
                        "print('Ran 2 tests in 0.01s\\n\\nOK')",
                    ]
                )
            self.assertEqual(rc, 0, out.getvalue())
            self.assertIn("PASS: zero-work guard", out.getvalue())
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["executed"], 2)

            err_buf = StringIO()
            with redirect_stdout(StringIO()), redirect_stderr(err_buf):
                rc_zero = zero_work_guard.main(
                    [
                        "--min-tests",
                        "1",
                        "--",
                        py,
                        "-c",
                        "print('Ran 0 tests in 0.00s\\n\\nOK')",
                    ]
                )
            self.assertEqual(rc_zero, 1)
            self.assertIn("executed 0 test(s) < min_tests 1", err_buf.getvalue())

            log_path = Path(tmp) / "sample.log"
            log_path.write_text("Ran 3 tests in 0.1s\n\nOK\n", encoding="utf-8")
            with redirect_stderr(StringIO()):
                rc_both = zero_work_guard.main(
                    ["--log", str(log_path), "--", py, "-c", "pass"]
                )
            self.assertEqual(rc_both, 1)

            unexp_log = Path(tmp) / "unexp.log"
            unexp_log.write_text(
                "Ran 1 test in 0.001s\n\nFAILED (unexpected successes=1)\n", encoding="utf-8"
            )
            unexp_err = StringIO()
            with redirect_stderr(unexp_err):
                rc_unexp = zero_work_guard.main(["--log", str(unexp_log)])
            self.assertEqual(rc_unexp, 1)
            self.assertIn("failed=1", unexp_err.getvalue())


if __name__ == "__main__":
    unittest.main()
