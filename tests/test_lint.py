import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lint  # noqa: E402


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_valid_repo(root: Path) -> None:
    write(
        root / "SKILL.md",
        "---\n"
        "name: ning-stack\n"
        "description: Root skill.\n"
        "---\n\n"
        "# ning-stack\n\n"
        "- [Delivery](references/flows/delivery.md)\n"
        "- [Review](references/methods/review.md)\n"
        "- [ning-learn](skills/ning-learn/SKILL.md)\n",
    )
    write(
        root / "agents" / "openai.yaml",
        "interface:\n"
        '  display_name: "ning-stack"\n'
        '  short_description: "Root desc"\n'
        '  default_prompt: "Use ning-stack."\n',
    )
    write(
        root / "skills" / "ning-learn" / "SKILL.md",
        "---\n"
        "name: ning-learn\n"
        "description: Learn skill.\n"
        "---\n\n"
        "# ning-learn\n",
    )
    write(
        root / "skills" / "ning-learn" / "agents" / "openai.yaml",
        "interface:\n"
        '  display_name: "ning-learn"\n'
        '  short_description: "Learn desc"\n'
        '  default_prompt: "Use ning-learn."\n',
    )
    write(
        root / "references" / "flows" / "delivery.md",
        "# Delivery\n\nSee [Review](../methods/review.md#scope).\n",
    )
    write(
        root / "references" / "methods" / "review.md",
        "# Review\n\n## Scope\n\nKeep focused.\n",
    )
    write(root / "README.md", "# Readme\n\nSee [Delivery](references/flows/delivery.md).\n")
    write(root / "scripts" / "tool.py", "def ok():\n    return True\n")
    write(root / "tests" / "test_tool.py", "import unittest\n")
    write(
        root / "evals" / "continuity.json",
        json.dumps(
            {
                "cases": [
                    {
                        "id": "case-1",
                        "request": "Do X.",
                        "snapshot": "State Y.",
                        "expected": ["Result Z."],
                    }
                ]
            }
        ),
    )


class StructuralLintTest(unittest.TestCase):
    def test_repo_passes_lint(self):
        self.assertEqual(lint.lint_repo(ROOT), [])

    def test_fixture_passes_lint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            self.assertEqual(lint.lint_repo(root), [])

    def test_rejects_stray_reference_outside_flows_or_methods(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "stray.md", "# Stray\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("taxonomy:" in e and "references/stray.md" in e for e in errors), errors)

    def test_rejects_orphan_reference_doc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "methods" / "orphan.md", "# Orphan\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("reachability:" in e and "orphan.md" in e for e in errors), errors)

    def test_rejects_broken_link_and_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "README.md",
                "# Readme\n\n[Bad](references/flows/missing.md) [Anchor](references/methods/review.md#nope)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("missing.md" in e and "missing file" in e for e in errors), errors)
            self.assertTrue(any("#nope" in e and "missing anchor" in e for e in errors), errors)

    def test_rejects_commented_or_missing_metadata_and_name_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "agents" / "openai.yaml",
                "interface:\n"
                '  # display_name: "ning-stack"\n'
                '  short_description: "   "\n',
            )
            write(
                root / "skills" / "ning-learn" / "SKILL.md",
                "---\n"
                "name: wrong-name\n"
                "description: Learn skill.\n"
                "---\n\n# ning-learn\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("display_name" in e for e in errors), errors)
            self.assertTrue(any("short_description" in e for e in errors), errors)
            self.assertTrue(any("default_prompt" in e for e in errors), errors)
            self.assertTrue(any("wrong-name" in e for e in errors), errors)

    def test_rejects_unpaired_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "scripts" / "unpaired.py", "x = 1\n")
            errors = lint.lint_repo(root)
            self.assertTrue(
                any("pairing:" in e and "tests/test_unpaired.py" in e for e in errors), errors
            )

    def test_rejects_line_budget_violations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            skill_text = (root / "SKILL.md").read_text(encoding="utf-8")
            write(root / "SKILL.md", skill_text + ("\nline" * 60))
            flow_text = (root / "references" / "flows" / "delivery.md").read_text(encoding="utf-8")
            write(root / "references" / "flows" / "delivery.md", flow_text + ("\nline" * 60))
            errors = lint.lint_repo(root)
            self.assertTrue(any("budget:" in e and "SKILL.md" in e for e in errors), errors)
            self.assertTrue(any("budget:" in e and "delivery.md" in e for e in errors), errors)

    def test_rejects_stale_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "README.md",
                "# Readme\n\nOld trail.py, learning.md, and references/delivery.md.\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("trail.py" in e for e in errors), errors)
            self.assertTrue(any("learning.md" in e for e in errors), errors)
            self.assertTrue(any("references/delivery.md" in e for e in errors), errors)

    def test_rejects_leaked_local_home_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            leaked = "/ho" + "me/alice/repo"
            write(root / "README.md", f"# Readme\n\nLocal path: {leaked}\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("privacy:" in e and "README.md" in e for e in errors), errors)

    def test_rejects_malformed_eval_schema_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "evals" / "continuity.json",
                json.dumps(
                    {
                        "cases": [
                            {"id": "dup", "request": "a", "snapshot": "b", "expected": ["c"]},
                            {"id": "dup", "request": "", "snapshot": "b", "expected": []},
                        ]
                    }
                ),
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("duplicate case id" in e for e in errors), errors)
            self.assertTrue(any("cases[1].request" in e for e in errors), errors)
            self.assertTrue(any("cases[1].expected" in e for e in errors), errors)

    def test_cli_exit_codes(self):
        out = StringIO()
        err = StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = lint.main([str(ROOT)])
        self.assertEqual(rc, 0, err.getvalue())
        self.assertIn("PASS:", out.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "stray.md", "# Stray\n")
            out2 = StringIO()
            err2 = StringIO()
            with redirect_stdout(out2), redirect_stderr(err2):
                rc2 = lint.main([str(root)])
            self.assertEqual(rc2, 1)
            self.assertIn("FAIL:", err2.getvalue())


if __name__ == "__main__":
    unittest.main()
