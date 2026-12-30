import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from scripts import abba_bench


def _make_runs(a_vals: list[float], b_vals: list[float], *, error_arm: str | None = None, zero_work_arm: str | None = None) -> list[dict]:
    runs: list[dict] = []
    for idx, (a, b) in enumerate(zip(a_vals, b_vals), start=1):
        runs.append(
            {
                "block": idx,
                "arm": "A",
                "duration_ms": a,
                "rss_kb": 1024.0,
                "error": "exit_code=1" if error_arm == "A" and idx == 1 else None,
                "zero_work": zero_work_arm == "A" and idx == 1,
            }
        )
        runs.append(
            {
                "block": idx,
                "arm": "B",
                "duration_ms": b,
                "rss_kb": 1024.0,
                "error": "missing work" if zero_work_arm == "B" and idx == 1 else None,
                "zero_work": zero_work_arm == "B" and idx == 1,
            }
        )
    return runs


class AbbaBenchTest(unittest.TestCase):
    def test_compare_abba_verdicts(self):
        b_fast = abba_bench.compare_abba(
            _make_runs([30, 31, 32, 33, 30, 31, 32, 33], [5, 6, 7, 8, 5, 6, 7, 8]),
            blocks=4,
        )
        self.assertEqual(b_fast["verdict"], "B_FASTER")

        a_fast = abba_bench.compare_abba(
            _make_runs([5, 6, 7, 8, 5, 6, 7, 8], [30, 31, 32, 33, 30, 31, 32, 33]),
            blocks=4,
        )
        self.assertEqual(a_fast["verdict"], "A_FASTER")

        overlap = abba_bench.compare_abba(
            _make_runs([10, 12, 15, 20, 10, 12, 15, 20], [11, 14, 16, 22, 11, 14, 16, 22]),
            blocks=4,
        )
        self.assertEqual(overlap["verdict"], "INCONCLUSIVE")

        short = abba_bench.compare_abba(_make_runs([30, 31], [5, 6]), blocks=1)
        self.assertEqual(short["verdict"], "INCONCLUSIVE")

        ballpark = abba_bench.compare_abba(_make_runs([30, 31], [5, 6]), blocks=1, allow_ballpark=True)
        self.assertEqual(ballpark["verdict"], "BALLPARK")

        err = abba_bench.compare_abba(_make_runs([30, 31], [5, 6], error_arm="A"), blocks=4, allow_ballpark=True)
        self.assertEqual(err["verdict"], "ERROR")

        zw = abba_bench.compare_abba(_make_runs([30, 31], [5, 6], zero_work_arm="B"), blocks=4, allow_ballpark=True)
        self.assertEqual(zw["verdict"], "ZERO_WORK")

    def test_cli_live_abba_order_rss_and_json_out(self):
        py = sys.executable
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "abba.json"
            buf = StringIO()
            with redirect_stdout(buf):
                rc = abba_bench.main(
                    [
                        "--blocks",
                        "4",
                        "--warmup",
                        "1",
                        "--cmd-a",
                        f'{py} -c "import time; time.sleep(0.02); print(\'work=ok\')"',
                        "--cmd-b",
                        f'{py} -c "import time; time.sleep(0.002); print(\'work=ok\')"',
                        "--min-work-regex",
                        "work=ok",
                        "--json-out",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0, buf.getvalue())
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["verdict"], "B_FASTER")
            self.assertEqual(data["order"], ["A", "B", "B", "A"] * 4)
            self.assertGreater(data["arms"]["A"]["peak_rss_kb"], 0)
            self.assertGreater(data["arms"]["B"]["peak_rss_kb"], 0)

    def test_cli_rejects_zero_work_and_nonzero_exit(self):
        py = sys.executable
        buf = StringIO()
        with redirect_stdout(buf):
            rc_zw = abba_bench.main(
                [
                    "--blocks",
                    "1",
                    "--warmup",
                    "0",
                    "--cmd-a",
                    f'{py} -c "print(\'nope\')"',
                    "--cmd-b",
                    f'{py} -c "print(\'work=ok\')"',
                    "--min-work-regex",
                    "work=ok",
                    "--allow-ballpark",
                ]
            )
        self.assertEqual(rc_zw, 1)
        self.assertIn("ZERO_WORK", buf.getvalue())

        buf2 = StringIO()
        with redirect_stdout(buf2):
            rc_err = abba_bench.main(
                [
                    "--blocks",
                    "1",
                    "--warmup",
                    "0",
                    "--cmd-a",
                    f'{py} -c "raise SystemExit(2)"',
                    "--cmd-b",
                    f'{py} -c "print(\'ok\')"',
                ]
            )
        self.assertEqual(rc_err, 1)
        self.assertIn("ERROR", buf2.getvalue())

        err_buf = StringIO()
        with redirect_stderr(err_buf):
            rc_bad = abba_bench.main(
                [
                    "--timeout",
                    "nan",
                    "--cmd-a",
                    f'{py} -c "pass"',
                    "--cmd-b",
                    f'{py} -c "pass"',
                ]
            )
        self.assertEqual(rc_bad, 1)

        cwd_err = StringIO()
        with redirect_stderr(cwd_err):
            rc_cwd = abba_bench.main(
                [
                    "--blocks",
                    "1",
                    "--warmup",
                    "0",
                    "--cwd",
                    "/nonexistent_dir_xyz",
                    "--cmd-a",
                    "true",
                    "--cmd-b",
                    "true",
                ]
            )
        self.assertEqual(rc_cwd, 1)
        self.assertIn("ERROR:", cwd_err.getvalue())


if __name__ == "__main__":
    unittest.main()
