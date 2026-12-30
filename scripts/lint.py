#!/usr/bin/env python3
"""Zero-dependency structural linter for ning-stack (Python 3.9+)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FENCE_RE = re.compile(r"^(```+|~~~+)")
INLINE_CODE_RE = re.compile(r"(`+)(?!`)(?:(?!\1)[^\n])*\1")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")
TAG_RE = re.compile(r"<[^>]+>")
NON_SLUG_RE = re.compile(r"[^\w\s-]", re.UNICODE)
FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
INLINE_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]*)\)")
REF_DEF_RE = re.compile(r"^[ ]{0,3}\[([^\]]+)\]:[ \t]*(.*?)\s*$")
FULL_REF_RE = re.compile(r"(?<!!)\[[^\]]+\]\[([^\]]+)\]")
COLLAPSED_REF_RE = re.compile(r"(?<!!)\[([^\]]+)\]\[\]")
SHORTCUT_REF_RE = re.compile(r"(?<!!)(?<!\])\[([^\]]+)\](?![(\[:])")
YAML_NUMBER_RE = re.compile(
    r"^[+-]?(?:0[xX][0-9a-fA-F_]+|0[oO][0-7_]+|0[bB][01_]+|"
    r"(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?|\.(?:inf|nan))$",
    re.IGNORECASE,
)
RETIRED_STAGE_RE = re.compile(r"\bStage\s+[0-7]\b")

ALLOWED_REFERENCE_DIRS = ("flows", "methods")
REQUIRED_COMPANION_SKILLS = ("ning-learn",)
WORD_BUDGETS = {
    "root_skill": 650,
    "companion_skill": 1000,
    "flow": 950,
    "method": 950,
}
STALE_TERMS = (
    "trail.py",
    "learning.md",
    "references/delivery.md",
    "references/design.md",
    "references/cleanup.md",
    "references/optimization.md",
    "references/flows/cleanup.md",
    "references/flows/optimization.md",
    "references/methods/investigation.md",
    "abba_bench.py",
    "zero_work_guard.py",
)
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".json"}
# Built via concatenation so this file does not match its own privacy rule.
FORBIDDEN_HOME_RE = re.compile(
    r"(?:/ho" + r"me/|/Us" + r"ers/|[A-Za-z]:[/\\]Us" + r"ers[/\\])",
    re.IGNORECASE,
)


def _strip_fences(text: str) -> str:
    lines: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        match = FENCE_RE.match(line.lstrip())
        if match:
            ch = match.group(1)[0]
            fence = ch if fence is None else (None if ch == fence else fence)
            continue
        if fence is None:
            lines.append(line)
    return "\n".join(lines)


def strip_code(text: str) -> str:
    return "\n".join(INLINE_CODE_RE.sub("", line) for line in _strip_fences(text).splitlines())


def _norm_label(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip()).lower()


def _dest_token(raw: str) -> str:
    stripped = raw.strip()
    if not stripped:
        return ""
    if stripped.startswith("<") and ">" in stripped:
        return stripped[1 : stripped.find(">")].strip()
    return stripped.split()[0]


def extract_links(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    defs: dict[str, str] = {}
    body_lines: list[str] = []
    for line in _strip_fences(text).splitlines():
        m = REF_DEF_RE.match(line)
        if m:
            defs.setdefault(_norm_label(m.group(1)), m.group(2))
            continue
        body_lines.append(INLINE_CODE_RE.sub("", line))
    body = "\n".join(body_lines)
    targets: list[tuple[str, str]] = []
    issues: list[str] = []
    for match in INLINE_LINK_RE.finditer(body):
        raw = match.group(1)
        token = _dest_token(raw)
        if not token:
            issues.append(f"empty link target ({raw!r})")
        else:
            targets.append((raw, token))
    for pattern, required in ((FULL_REF_RE, True), (COLLAPSED_REF_RE, True), (SHORTCUT_REF_RE, False)):
        for match in pattern.finditer(body):
            label = match.group(1)
            norm = _norm_label(label)
            if norm not in defs:
                if required:
                    issues.append(f"undefined reference link [{label}]")
                continue
            raw = defs[norm]
            token = _dest_token(raw)
            if not token:
                issues.append(f"empty reference definition [{label}]")
            else:
                targets.append((raw, token))
    return targets, issues


def heading_anchors(path: Path) -> set[str]:
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for line in strip_code(path.read_text(encoding="utf-8")).splitlines():
        match = HEADING_RE.match(line)
        if not match:
            continue
        cleaned = TAG_RE.sub("", match.group(1)).replace("`", "").strip().lower()
        base = re.sub(r"\s+", "-", NON_SLUG_RE.sub("", cleaned))
        count = seen.get(base, 0)
        seen[base] = count + 1
        anchors.add(base if count == 0 else f"{base}-{count}")
    return anchors


def _strip_comment(line: str) -> str:
    quote: str | None = None
    for idx, ch in enumerate(line):
        if quote is None:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#":
                return line[:idx]
        elif ch == quote:
            quote = None
    return line


def parse_frontmatter(path: Path) -> tuple[dict[str, str] | None, list[str]]:
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    if not match:
        return None, ["missing YAML frontmatter"]
    fields: dict[str, str] = {}
    errors: list[str] = []
    for raw_line in match.group(1).splitlines():
        line = _strip_comment(raw_line)
        if not line.strip():
            continue
        if line[0] in (" ", "\t") or ":" not in line:
            errors.append(f"invalid frontmatter line {raw_line.strip()!r}")
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        raw = raw_val.strip()
        if not raw or (
            raw[0] not in ('"', "'")
            and (
                raw[0] in "[{|>"
                or raw.lower() in ("null", "~", "true", "false")
                or YAML_NUMBER_RE.match(raw)
            )
        ):
            errors.append(f"frontmatter key {key!r} must be a non-empty string ({raw!r})")
            continue
        val = raw.strip('"').strip("'").strip()
        if not key or key in fields or not val:
            errors.append(f"invalid or duplicate frontmatter key {key!r}")
            continue
        fields[key] = val
    return fields, errors


def parse_openai_interface(path: Path) -> dict[str, str]:
    in_interface = False
    fields: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = _strip_comment(raw_line).rstrip()
        if not line.strip():
            continue
        if not line.startswith(" "):
            in_interface = line == "interface:"
            continue
        if in_interface and ":" in line:
            key, val = line.strip().split(":", 1)
            fields[key.strip()] = val.strip().strip('"').strip("'").strip()
    return fields


def _collect_md(root: Path, subdirs: tuple[str, ...]) -> list[Path]:
    files = [root / name for name in ("SKILL.md", "README.md") if (root / name).exists()]
    for subdir in subdirs:
        base = root / subdir
        if base.exists():
            files.extend(sorted(base.rglob("*.md")))
    return files


def tracked_text_files(root: Path) -> list[Path]:
    if (root / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            return sorted(
                {root / rel for rel in res.stdout.split("\0") if rel and (root / rel).is_file() and (root / rel).suffix in TEXT_SUFFIXES}
            )
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and p.suffix in TEXT_SUFFIXES and not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(root).parts)
    )


def _companion_entries(root: Path) -> list[tuple[Path, Path, str]]:
    by_name = {
        name: (root / "skills" / name / "SKILL.md", root / "skills" / name / "agents" / "openai.yaml", name)
        for name in REQUIRED_COMPANION_SKILLS
    }
    skills_dir = root / "skills"
    if skills_dir.exists():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            name = skill_md.parent.name
            by_name[name] = (skill_md, skill_md.parent / "agents" / "openai.yaml", name)
    return [by_name[name] for name in sorted(by_name)]


def lint_repo(root: Path) -> list[str]:
    root = root.resolve()
    errors: list[str] = []

    refs_dir = root / "references"
    if refs_dir.exists():
        for md in sorted(refs_dir.rglob("*.md")):
            rel = md.relative_to(refs_dir)
            if len(rel.parts) != 2 or rel.parts[0] not in ALLOWED_REFERENCE_DIRS:
                errors.append(f"taxonomy: references/{rel.as_posix()} must sit directly in references/flows/ or references/methods/")

    companions = _companion_entries(root)
    skill_md = root / "SKILL.md"
    if not skill_md.exists():
        errors.append("reachability: missing root SKILL.md")
    else:
        targets, _ = extract_links(skill_md.read_text(encoding="utf-8"))
        linked = {
            (skill_md.parent / tok.split("#", 1)[0]).resolve()
            for _, tok in targets
            if not tok.startswith(("http://", "https://", "mailto:", "#")) and tok.split("#", 1)[0]
        }
        required = [
            p
            for sub in ALLOWED_REFERENCE_DIRS
            if (root / "references" / sub).exists()
            for p in sorted((root / "references" / sub).glob("*.md"))
        ] + [cmd for cmd, _, _ in companions]
        for path in required:
            if path.resolve() not in linked:
                errors.append(f"reachability: {path.relative_to(root).as_posix()} is not linked from SKILL.md")

    for smd, yaml_path, name in [(skill_md, root / "agents" / "openai.yaml", "ning-stack"), *companions]:
        if not smd.exists():
            errors.append(f"metadata: missing {smd.relative_to(root).as_posix()}")
        else:
            fm, fm_errs = parse_frontmatter(smd)
            errors.extend(f"metadata: {smd.relative_to(root).as_posix()} ({err})" for err in fm_errs)
            if fm is not None and (fm.get("name") != name or not fm.get("description")):
                errors.append(f"metadata: {smd.relative_to(root).as_posix()} requires name={name!r} and description")
        if not yaml_path.exists():
            errors.append(f"metadata: missing {yaml_path.relative_to(root).as_posix()}")
        else:
            iface = parse_openai_interface(yaml_path)
            if iface.get("display_name") != name or not iface.get("short_description") or not iface.get("default_prompt"):
                errors.append(f"metadata: {yaml_path.relative_to(root).as_posix()} invalid interface metadata")

    if (root / "scripts").exists():
        for script in sorted((root / "scripts").glob("*.py")):
            if script.name != "__init__.py" and not (root / "tests" / f"test_{script.stem}.py").exists():
                errors.append(f"pairing: scripts/{script.name} is missing tests/test_{script.stem}.py")

    budget_targets: list[tuple[Path, int]] = []
    if skill_md.exists():
        budget_targets.append((skill_md, WORD_BUDGETS["root_skill"]))
    for pattern, key in (
        ("skills/*/SKILL.md", "companion_skill"),
        ("references/flows/*.md", "flow"),
        ("references/methods/*.md", "method"),
    ):
        budget_targets.extend((p, WORD_BUDGETS[key]) for p in sorted(root.glob(pattern)))
    for path, limit in budget_targets:
        words = len(path.read_text(encoding="utf-8").split())
        if words > limit:
            errors.append(f"budget: {path.relative_to(root).as_posix()} has {words} words (limit {limit})")

    anchor_cache: dict[Path, set[str]] = {}
    for md in _collect_md(root, ("skills", "references", "docs", "evals")):
        rel_md = md.relative_to(root).as_posix()
        targets, issues = extract_links(md.read_text(encoding="utf-8"))
        errors.extend(f"link: {rel_md} -> {issue}" for issue in issues)
        for raw, tok in targets:
            if tok.startswith(("http://", "https://", "mailto:")):
                continue
            rel, anchor = tok.split("#", 1) if "#" in tok else (tok, None)
            dest = md if tok.startswith("#") else (md.parent / rel).resolve()
            if not dest.exists():
                errors.append(f"link: {rel_md} -> {raw} (missing file)")
            elif anchor and anchor not in anchor_cache.setdefault(dest, heading_anchors(dest)):
                errors.append(f"link: {rel_md} -> {raw} (missing anchor #{anchor})")

    for md in _collect_md(root, ("skills", "references")):
        rel_md = md.relative_to(root).as_posix()
        text = md.read_text(encoding="utf-8")
        for term in STALE_TERMS:
            if term in text:
                errors.append(f"stale: {rel_md} references removed term {term!r}")
        for match in RETIRED_STAGE_RE.finditer(text):
            errors.append(f"stale: {rel_md} references retired delivery stage {match.group(0)!r}")

    for path in tracked_text_files(root):
        rel = path.relative_to(root).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = FORBIDDEN_HOME_RE.search(line)
            if match:
                errors.append(f"privacy: {rel}:{lineno} contains local path prefix {match.group(0)!r}")

    if (root / "evals").exists():
        for jp in sorted((root / "evals").glob("*.json")):
            rel = jp.relative_to(root).as_posix()
            try:
                data = json.loads(jp.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"evals: {rel} invalid JSON ({exc.msg})")
                continue
            cases = data.get("cases") if isinstance(data, dict) else None
            if not isinstance(cases, list) or not cases:
                errors.append(f"evals: {rel} must contain a non-empty 'cases' list")
                continue
            seen: set[str] = set()
            for idx, case in enumerate(cases):
                if not isinstance(case, dict):
                    errors.append(f"evals: {rel} cases[{idx}] must be an object")
                    continue
                cid = case.get("id")
                if not isinstance(cid, str) or not cid.strip() or cid in seen:
                    errors.append(f"evals: {rel} invalid or duplicate case id {cid!r}")
                else:
                    seen.add(cid)
                for field in ("request", "snapshot"):
                    val = case.get(field)
                    if not isinstance(val, str) or not val.strip():
                        errors.append(f"evals: {rel} cases[{idx}].{field} must be a non-empty string")
                exp = case.get("expected")
                if not isinstance(exp, list) or not exp or not all(isinstance(i, str) and i.strip() for i in exp):
                    errors.append(f"evals: {rel} cases[{idx}].expected must be a non-empty list of strings")

    return errors


def main(argv: list[str] | None = None) -> int:
    root = Path(argv[0]) if argv else ROOT
    errors = lint_repo(root)
    if errors:
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        print(f"FAIL: {len(errors)} structural lint error(s)", file=sys.stderr)
        return 1
    print(f"PASS: structural lint clean ({root})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
