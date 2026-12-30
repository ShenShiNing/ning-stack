from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from scripts import lint

ROOT = Path(__file__).resolve().parent.parent


def _rm_tree(path: Path) -> None:
    def _on_error(func, target, _exc) -> None:
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_on_error)
    else:
        shutil.rmtree(path, onerror=_on_error)


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_valid_repo(root: Path) -> None:
    write(
        root / "SKILL.md",
        "---\nname: ning-stack\ndescription: Root skill.\n---\n\n# ning-stack\n\n"
        "- [Delivery](references/flows/delivery.md)\n"
        "- [Review](references/methods/review.md)\n"
        "- [ning-learn](skills/ning-learn/SKILL.md)\n",
    )
    write(
        root / "agents" / "openai.yaml",
        'interface:\n  display_name: "ning-stack"\n  short_description: "Root"\n  default_prompt: "Use."\n',
    )
    write(root / "skills" / "ning-learn" / "SKILL.md", "---\nname: ning-learn\ndescription: Learn.\n---\n\n# ning-learn\n")
    write(
        root / "skills" / "ning-learn" / "agents" / "openai.yaml",
        'interface:\n  display_name: "ning-learn"\n  short_description: "Learn"\n  default_prompt: "Use."\n',
    )
    write(root / "references" / "flows" / "delivery.md", "# Delivery\n\nSee [Review](../methods/review.md#scope).\n")
    write(root / "references" / "methods" / "review.md", "# Review\n\n## Scope\n\nKeep focused.\n")
    write(root / "README.md", "# Readme\n\nSee [Delivery](references/flows/delivery.md).\n")
    write(root / "scripts" / "tool.py", "def ok():\n    return True\n")
    write(root / "tests" / "test_tool.py", "import unittest\n")
    write(
        root / "evals" / "continuity.json",
        json.dumps({"cases": [{"id": "c1", "request": "Do X.", "snapshot": "State Y.", "expected": ["Result Z."]}]}),
    )


class StructuralLintTest(unittest.TestCase):
    def test_repo_and_fixture_pass(self):
        self.assertEqual(lint.lint_repo(ROOT), [])
        with tempfile.TemporaryDirectory() as tmp:
            build_valid_repo(Path(tmp))
            self.assertEqual(lint.lint_repo(Path(tmp)), [])

    def test_taxonomy_reachability_and_inline_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "stray.md", "# Stray\n")
            write(root / "references" / "methods" / "orphan.md", "# Orphan\n")
            write(
                root / "SKILL.md",
                "---\nname: ning-stack\ndescription: Root.\n---\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- `[Review](references/methods/review.md)`\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("taxonomy:" in e and "stray.md" in e for e in errors), errors)
            self.assertTrue(any("reachability:" in e and "orphan.md" in e for e in errors), errors)
            self.assertTrue(any("reachability:" in e and "review.md" in e for e in errors), errors)

    def test_links_anchors_and_empty_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\nname: ning-stack\ndescription: Root.\n---\n\n"
                "- [Delivery][del]\n- [Review][]\n- [ning-learn]\n\n"
                "[del]: references/flows/delivery.md\n"
                "[Review]: references/methods/review.md\n"
                "[ning-learn]: skills/ning-learn/SKILL.md\n",
            )
            self.assertEqual(lint.lint_repo(root), [])
            write(
                root / "README.md",
                "[Bad](references/flows/missing.md) [Anc](references/methods/review.md#nope) "
                "[Empty](   ) [Ref][gone] [Undef][missing-def]\n\n[gone]: references/flows/gone.md\n",
            )
            errors = lint.lint_repo(root)
            for needle in ("missing.md", "#nope", "empty link target", "gone.md", "undefined reference link [missing-def]"):
                self.assertTrue(any(needle in e for e in errors), (needle, errors))

    def test_metadata_companion_and_pairing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            shutil.rmtree(root / "skills" / "ning-learn")
            write(root / "agents" / "openai.yaml", 'interface:\n  # display_name: "ning-stack"\n  short_description: " "\n')
            write(root / "scripts" / "unpaired.py", "x = 1\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("ning-learn/SKILL.md" in e for e in errors), errors)
            self.assertTrue(any("openai.yaml" in e and "interface" in e for e in errors), errors)
            self.assertTrue(any("pairing:" in e and "test_unpaired.py" in e for e in errors), errors)

    def test_word_budget_stale_terms_privacy_and_evals(self):
        leaked = "/ho" + "me/alice/repo"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "SKILL.md", "---\nname: ning-stack\ndescription: false\n---\n\n" + "word " * 700)
            write(root / "references" / "flows" / "delivery.md", "# Delivery\n\n" + "word " * 700)
            write(root / "references" / "methods" / "review.md", "# Review\n\n" + "word " * 700)
            write(root / "README.md", f"Old trail.py, abba_bench.py, zero_work_guard.py, Stage 1. {leaked}\n")
            write(root / "evals" / "continuity.json", json.dumps({"cases": [{"id": "d", "request": "", "snapshot": "s", "expected": []}, {"id": "d", "request": "a", "snapshot": "s", "expected": ["e"]}]}))
            errors = lint.lint_repo(root)
            for target in ("SKILL.md", "references/flows/delivery.md", "references/methods/review.md"):
                self.assertTrue(any(e.startswith("budget:") and target in e and "(limit 650)" in e for e in errors), (target, errors))
            for needle in ("description", "trail.py", "abba_bench.py", "zero_work_guard.py", "Stage 1", "privacy:", "duplicate case id", "cases[0].request"):
                self.assertTrue(any(needle in e for e in errors), (needle, errors))

        win_leaked = "C:\\Us" + "ers\\alice\\repo"
        tmp_dir = Path(tempfile.mkdtemp())
        try:
            build_valid_repo(tmp_dir)
            subprocess.run(["git", "-C", str(tmp_dir), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(tmp_dir), "add", "-A"], check=True)
            write(tmp_dir / "docs" / "untracked.md", f"Path: {leaked}\nWin: {win_leaked}\n")
            write(tmp_dir / "docs" / "escaped.json", json.dumps({"p": win_leaked}))
            write(tmp_dir / "README.md", "# Readme\n\nAPI: https://example.com/users/abc\n")
            errors = lint.lint_repo(tmp_dir)
            self.assertTrue(any("privacy:" in e and "untracked.md" in e and "/ho" + "me/" in e for e in errors), errors)
            self.assertTrue(any("privacy:" in e and "untracked.md" in e and "C:" in e and "Us" + "ers" in e for e in errors), errors)
            self.assertTrue(any("privacy:" in e and "escaped.json" in e for e in errors), errors)
            self.assertFalse(any("privacy:" in e and "README.md" in e for e in errors), errors)
        finally:
            _rm_tree(tmp_dir)

    def test_cli_exit_codes(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(lint.main([str(ROOT)]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "stray.md", "# Stray\n")
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(lint.main([str(root)]), 1)


if __name__ == "__main__":
    unittest.main()
