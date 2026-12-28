import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FENCE_RE = re.compile(r"^(```+|~~~+)")
LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")
TAG_RE = re.compile(r"<[^>]+>")
NON_SLUG_RE = re.compile(r"[^\w\s-]", re.UNICODE)
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def strip_fences(text: str) -> str:
    lines = []
    fence = None
    for line in text.splitlines():
        match = FENCE_RE.match(line.lstrip())
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
            continue
        if fence is None:
            lines.append(line)
    return "\n".join(lines)


def slugify_heading(heading: str) -> str:
    cleaned = TAG_RE.sub("", heading).replace("`", "").strip().lower()
    cleaned = NON_SLUG_RE.sub("", cleaned)
    return re.sub(r"\s+", "-", cleaned)


def heading_anchors(path: Path) -> set[str]:
    anchors = set()
    seen: dict[str, int] = {}
    for line in strip_fences(path.read_text(encoding="utf-8")).splitlines():
        match = HEADING_RE.match(line)
        if not match:
            continue
        base = slugify_heading(match.group(1))
        count = seen.get(base, 0)
        seen[base] = count + 1
        anchors.add(base if count == 0 else f"{base}-{count}")
    return anchors


def markdown_files() -> list[Path]:
    files = [ROOT / "SKILL.md", ROOT / "README.md"]
    for subdir in ("skills", "references", "docs", "evals"):
        base = ROOT / subdir
        if base.exists():
            files.extend(sorted(base.rglob("*.md")))
    return files


def active_files() -> list[Path]:
    files = [ROOT / "SKILL.md", ROOT / "README.md"]
    for subdir in ("skills", "references"):
        base = ROOT / subdir
        if base.exists():
            files.extend(sorted(base.rglob("*.md")))
    return files


def parse_frontmatter(path: Path) -> dict[str, str]:
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    if not match:
        raise AssertionError(f"{path.relative_to(ROOT)} is missing YAML frontmatter")
    fields = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip('"').strip("'")
    return fields


class SkillIntegrity(unittest.TestCase):
    def test_relative_markdown_links_and_anchors_resolve(self):
        broken = []
        anchor_cache: dict[Path, set[str]] = {}
        for md in markdown_files():
            text = strip_fences(md.read_text(encoding="utf-8"))
            for raw_target in LINK_RE.findall(text):
                target = raw_target.strip().split()[0]
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                if target.startswith("#"):
                    dest = md
                    anchor = target[1:]
                elif "#" in target:
                    rel, anchor = target.split("#", 1)
                    dest = (md.parent / rel).resolve()
                else:
                    dest = (md.parent / target).resolve()
                    anchor = None
                if not dest.exists():
                    broken.append(f"{md.relative_to(ROOT)} -> {raw_target} (missing file)")
                    continue
                if anchor:
                    anchors = anchor_cache.setdefault(dest, heading_anchors(dest))
                    if anchor not in anchors:
                        broken.append(f"{md.relative_to(ROOT)} -> {raw_target} (missing anchor #{anchor})")
        self.assertEqual(broken, [], "\n".join(broken))

    def test_skill_frontmatter_and_openai_metadata(self):
        expected = [
            (ROOT / "SKILL.md", ROOT / "agents" / "openai.yaml", "ning-stack"),
            (ROOT / "skills" / "ning-learn" / "SKILL.md", ROOT / "skills" / "ning-learn" / "agents" / "openai.yaml", "ning-learn"),
        ]
        for skill_md, meta_yaml, name in expected:
            with self.subTest(skill=name):
                self.assertTrue(skill_md.exists())
                fm = parse_frontmatter(skill_md)
                self.assertEqual(fm.get("name"), name)
                self.assertTrue(fm.get("description"), f"{skill_md} needs a non-empty description")
                self.assertTrue(meta_yaml.exists(), f"missing {meta_yaml}")
                meta_text = meta_yaml.read_text(encoding="utf-8")
                self.assertIn(f'display_name: "{name}"', meta_text)

    def test_active_docs_have_no_stale_references(self):
        stale = []
        for md in active_files():
            text = md.read_text(encoding="utf-8")
            for term in ("trail.py", "learning.md"):
                if term in text:
                    stale.append(f"{md.relative_to(ROOT)} references {term}")
        self.assertEqual(stale, [], "\n".join(stale))


if __name__ == "__main__":
    unittest.main()
