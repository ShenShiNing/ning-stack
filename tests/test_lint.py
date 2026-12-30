import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from scripts import lint

ROOT = Path(__file__).resolve().parent.parent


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

    def test_rejects_orphan_reference_doc_and_inline_code_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "references" / "methods" / "orphan.md", "# Orphan\n")
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- `[Review](references/methods/review.md)`\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("reachability:" in e and "orphan.md" in e for e in errors), errors)
            self.assertTrue(any("reachability:" in e and "review.md" in e for e in errors), errors)

    def test_rejects_broken_empty_and_reference_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "README.md",
                "# Readme\n\n"
                "[Bad](references/flows/missing.md) "
                "[Anchor](references/methods/review.md#nope) "
                "[Empty](   ) "
                "[Empty2]() "
                "[Ref][broken-ref] "
                "[Undef][missing-def]\n\n"
                "[broken-ref]: references/flows/gone.md\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("missing.md" in e and "missing file" in e for e in errors), errors)
            self.assertTrue(any("#nope" in e and "missing anchor" in e for e in errors), errors)
            self.assertTrue(any("empty link target" in e for e in errors), errors)
            self.assertTrue(any("gone.md" in e and "missing file" in e for e in errors), errors)
            self.assertTrue(any("undefined reference link [missing-def]" in e for e in errors), errors)

    def test_checks_links_in_ning_evals_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "ning-evals" / "README.md", "# Evals\n\n[Missing](specs/nope.json)\n")
            errors = lint.lint_repo(root)
            self.assertTrue(
                any("ning-evals/README.md" in e and "specs/nope.json" in e for e in errors),
                errors,
            )

    def test_accepts_valid_reference_style_links_for_reachability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery][del]\n"
                "- [`Review`][rev]\n"
                "- [ning-learn][]\n\n"
                "[del]: references/flows/delivery.md\n"
                "[rev]: references/methods/review.md\n"
                "[ning-learn]: skills/ning-learn/SKILL.md\n",
            )
            self.assertEqual(lint.lint_repo(root), [])

    def test_rejects_multiline_inline_code_link_for_reachability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- `example\n"
                "[Review](references/methods/review.md)`\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("reachability:" in e and "review.md" in e for e in errors), errors)

    def test_list_item_backticks_do_not_swallow_intervening_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- literal `\n"
                "- [Review](references/methods/review.md)\n"
                "- literal `\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            self.assertEqual(lint.lint_repo(root), [])

    def test_reference_label_identity_does_not_collide_with_code_span(self):
        text = (
            "[_][]\n\n"
            "[_]: references/flows/delivery.md\n"
            "[`Review`]: references/flows/missing.md\n"
        )
        targets, issues = lint.extract_links(text)
        self.assertEqual(issues, [])
        self.assertEqual([tok for _raw, tok in targets], ["references/flows/delivery.md"])

    def test_preserves_code_formatted_shortcut_reference_label(self):
        text = "[`Review`]\n\n[`Review`]: references/flows/missing.md\n"
        targets, issues = lint.extract_links(text)
        self.assertEqual(issues, [])
        self.assertEqual([tok for _raw, tok in targets], ["references/flows/missing.md"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "README.md", f"# Readme\n\n{text}")
            errors = lint.lint_repo(root)
            self.assertTrue(any("missing.md" in e and "missing file" in e for e in errors), errors)

    def test_blockquote_paragraph_multiline_code_and_list_separation(self):
        quoted_code = "> Example: `see\n> [Review](references/methods/review.md)`\n"
        targets, issues = lint.extract_links(quoted_code)
        self.assertEqual((targets, issues), ([], []))

        quoted_lists = (
            "> - literal `\n"
            "> - [Review](references/methods/review.md)\n"
            "> - literal `\n"
        )
        targets2, issues2 = lint.extract_links(quoted_lists)
        self.assertEqual(issues2, [])
        self.assertEqual([tok for _raw, tok in targets2], ["references/methods/review.md"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                f"{quoted_code}"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("reachability:" in e and "review.md" in e for e in errors), errors)

    def test_blockquote_lazy_continuation_and_nesting_depth(self):
        lazy_cont = "> Example: `see\n[Review](references/methods/review.md)`\n"
        self.assertEqual(lint.extract_links(lazy_cont), ([], []))

        decreasing_lazy = "> > Example: `see\n> [Review](references/methods/review.md)`\n"
        self.assertEqual(lint.extract_links(decreasing_lazy), ([], []))

        nested_bq = (
            "> literal `\n"
            "> > [Review](references/flows/missing.md)\n"
            "> > literal `\n"
        )
        targets, issues = lint.extract_links(nested_bq)
        self.assertEqual(issues, [])
        self.assertEqual([tok for _raw, tok in targets], ["references/flows/missing.md"])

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

    def test_rejects_nested_duplicate_and_non_string_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "metadata:\n"
                "  name: ning-stack\n"
                "description: true\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- [Review](references/methods/review.md)\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            write(
                root / "skills" / "ning-learn" / "SKILL.md",
                "---\n"
                "name: [ning-learn]\n"
                "name: ning-learn\n"
                "description:\n"
                "---\n\n# ning-learn\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("unsupported nested frontmatter" in e for e in errors), errors)
            self.assertTrue(any("non-string YAML literal" in e for e in errors), errors)
            self.assertTrue(any("duplicate frontmatter key 'name'" in e for e in errors), errors)
            self.assertTrue(any("non-string YAML value" in e for e in errors), errors)
            self.assertTrue(any("empty value" in e for e in errors), errors)

    def test_rejects_extended_yaml_numeric_literals(self):
        for raw in ("0x10", "1.5e+3", ".inf", ".nan"):
            with self.subTest(value=raw):
                val, err = lint._parse_yaml_scalar(raw)
                self.assertIsNone(val)
                self.assertIn("non-string YAML number", err or "")

    def test_accepts_single_quoted_doubled_apostrophe_and_hash(self):
        val, err = lint._parse_yaml_scalar("'Don''t change'")
        self.assertEqual((val, err), ("Don't change", None))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: 'Don''t break # literal'\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- [Review](references/methods/review.md)\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            self.assertEqual(lint.lint_repo(root), [])

    def test_preserves_or_rejects_double_quoted_yaml_escapes(self):
        val, err = lint._parse_yaml_scalar(r'"\ning-stack"')
        self.assertEqual((val, err), ("\ning-stack", None))
        self.assertNotEqual(val, "ning-stack")

        bad_val, bad_err = lint._parse_yaml_scalar(r'"\qbad"')
        self.assertIsNone(bad_val)
        self.assertIn("unsupported escape", bad_err or "")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "SKILL.md",
                "---\n"
                'name: "\\ning-stack"\n'
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- [Review](references/methods/review.md)\n"
                "- [ning-learn](skills/ning-learn/SKILL.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("frontmatter name" in e for e in errors), errors)

    def test_rejects_missing_required_companion_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            shutil.rmtree(root / "skills" / "ning-learn")
            write(
                root / "SKILL.md",
                "---\n"
                "name: ning-stack\n"
                "description: Root skill.\n"
                "---\n\n"
                "# ning-stack\n\n"
                "- [Delivery](references/flows/delivery.md)\n"
                "- [Review](references/methods/review.md)\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("reachability:" in e and "ning-learn" in e for e in errors), errors)
            self.assertTrue(any("metadata: missing skills/ning-learn/SKILL.md" in e for e in errors), errors)
            self.assertTrue(
                any("metadata: missing skills/ning-learn/agents/openai.yaml" in e for e in errors),
                errors,
            )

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

    def test_rejects_stale_references_and_retired_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(
                root / "README.md",
                "# Readme\n\nOld trail.py, learning.md, references/delivery.md, "
                "references/flows/cleanup.md, references/flows/optimization.md, and "
                "references/methods/investigation.md. "
                "Resume Delivery at Stage 1.\n",
            )
            errors = lint.lint_repo(root)
            self.assertTrue(any("trail.py" in e for e in errors), errors)
            self.assertTrue(any("learning.md" in e for e in errors), errors)
            self.assertTrue(any("references/delivery.md" in e for e in errors), errors)
            self.assertTrue(any("references/flows/cleanup.md" in e for e in errors), errors)
            self.assertTrue(any("references/flows/optimization.md" in e for e in errors), errors)
            self.assertTrue(any("references/methods/investigation.md" in e for e in errors), errors)
            self.assertTrue(any("retired delivery stage 'Stage 1'" in e for e in errors), errors)

    def test_rejects_leaked_local_home_path_in_git_and_non_git(self):
        leaked = "/ho" + "me/alice/repo"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            write(root / "README.md", f"# Readme\n\nLocal path: {leaked}\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("privacy:" in e and "README.md" in e for e in errors), errors)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_repo(root)
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
            write(root / "docs" / "untracked.md", f"Path: {leaked}\n")
            quoted_name = 'docs/note "quoted" space.md'
            write(root / quoted_name, f"Path: {leaked}\n")
            errors = lint.lint_repo(root)
            self.assertTrue(any("privacy:" in e and "untracked.md" in e for e in errors), errors)
            self.assertTrue(any("privacy:" in e and quoted_name in e for e in errors), errors)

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
