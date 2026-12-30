#!/usr/bin/env python3
"""Zero-dependency structural linter for ning-stack."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FENCE_RE = re.compile(r"^(```+|~~~+)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")
TAG_RE = re.compile(r"<[^>]+>")
NON_SLUG_RE = re.compile(r"[^\w\s-]", re.UNICODE)
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
REF_DEF_RE = re.compile(r"^[ ]{0,3}\[([^\]]+)\]:[ \t]*(.*?)\s*$")
ATX_HEADING_RE = re.compile(r"^[ ]{0,3}#{1,6}(?:\s|$)")
THEMATIC_BREAK_RE = re.compile(r"^[ ]{0,3}(?:[-*_][ \t]*){3,}$")
PIPE_TABLE_ROW_RE = re.compile(r"^[ ]{0,3}\|")
LIST_ITEM_RE = re.compile(r"^[ ]{0,3}(?:[-+*]|\d+[.)])\s+")
BLOCKQUOTE_PREFIX_RE = re.compile(r"^(?:[ ]{0,3}>[ ]?)+")
PLACEHOLDER_RE = re.compile(r"\x00\d+\x00")
DOUBLE_QUOTE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
}
INLINE_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]*)\)")
FULL_REF_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\[([^\]]+)\]")
COLLAPSED_REF_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\[\]")
SHORTCUT_REF_LINK_RE = re.compile(r"(?<!!)(?<!\])\[([^\]]+)\](?![(\[:])")
NUMBER_RE = re.compile(
    r"^(?:[+-]?0[xX][0-9a-fA-F_]+|[+-]?0[oO][0-7_]+|[+-]?0[bB][01_]+|"
    r"[+-]?(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?|"
    r"[+-]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"
)
RETIRED_STAGE_RE = re.compile(r"\bStage\s+[0-7]\b")

ALLOWED_REFERENCE_DIRS = ("flows", "methods")
REQUIRED_COMPANION_SKILLS = ("ning-learn",)
LINE_BUDGETS = {
    "root_skill": 60,
    "companion_skill": 65,
    "flow": 60,
    "method": 65,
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
)
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".json"}
# Built via concatenation so this file does not match its own privacy rule.
FORBIDDEN_HOME_PREFIXES = (
    "/ho" + "me/",
    "/Us" + "ers/",
)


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


def _strip_inline_code_with_map(text: str, placeholders: dict[str, str]) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] != "`":
            out.append(text[i])
            i += 1
            continue
        tick_end = i
        while tick_end < n and text[tick_end] == "`":
            tick_end += 1
        tick_len = tick_end - i
        close = text.find("`" * tick_len, tick_end)
        while close != -1:
            after = close + tick_len
            if after < n and text[after] == "`":
                next_pos = after
                while next_pos < n and text[next_pos] == "`":
                    next_pos += 1
                close = text.find("`" * tick_len, next_pos)
                continue
            break
        if close == -1:
            out.append(text[i:tick_end])
            i = tick_end
        else:
            token = f"\x00{len(placeholders)}\x00"
            placeholders[token] = text[i : close + tick_len]
            out.append(token)
            i = close + tick_len
    return "".join(out)


def strip_inline_code(text: str) -> str:
    return _strip_inline_code_with_map(text, {})


def _restore_placeholders(label: str, placeholders: dict[str, str]) -> str:
    return PLACEHOLDER_RE.sub(lambda m: placeholders.get(m.group(0), m.group(0)), label)


def _split_md_blocks(unfenced: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    blockquote_depth = 0

    def flush() -> None:
        if current:
            blocks.append("\n".join(current))
            current.clear()

    for line in unfenced.splitlines():
        if not line.strip():
            flush()
            blockquote_depth = 0
            continue
        bq_match = BLOCKQUOTE_PREFIX_RE.match(line)
        if bq_match:
            depth = bq_match.group(0).count(">")
            inner = line[bq_match.end() :]
            if not inner.strip():
                flush()
                blockquote_depth = 0
                continue
            if (
                REF_DEF_RE.match(inner)
                or ATX_HEADING_RE.match(inner)
                or THEMATIC_BREAK_RE.match(inner)
                or PIPE_TABLE_ROW_RE.match(inner)
            ):
                flush()
                blockquote_depth = 0
                blocks.append(line)
                continue
            if LIST_ITEM_RE.match(inner):
                flush()
                blockquote_depth = depth
                current.append(line)
                continue
            if depth > blockquote_depth:
                flush()
                blockquote_depth = depth
            current.append(line)
            continue
        if (
            REF_DEF_RE.match(line)
            or ATX_HEADING_RE.match(line)
            or THEMATIC_BREAK_RE.match(line)
            or PIPE_TABLE_ROW_RE.match(line)
        ):
            flush()
            blockquote_depth = 0
            blocks.append(line)
            continue
        if LIST_ITEM_RE.match(line):
            flush()
            blockquote_depth = 0
            current.append(line)
            continue
        current.append(line)
    flush()
    return blocks


def strip_code(text: str) -> str:
    return "\n\n".join(strip_inline_code(block) for block in _split_md_blocks(strip_fences(text)))


def _normalize_ref_label(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip()).lower()


def _extract_dest_token(raw: str) -> str:
    stripped = raw.strip()
    if not stripped:
        return ""
    if stripped.startswith("<"):
        end = stripped.find(">")
        if end != -1:
            return stripped[1:end].strip()
    return stripped.split()[0]


def extract_links(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    defs: dict[str, str] = {}
    placeholders: dict[str, str] = {}
    body_blocks: list[str] = []
    for block in _split_md_blocks(strip_fences(text)):
        if "\n" not in block:
            m = REF_DEF_RE.match(block)
            if m:
                defs.setdefault(_normalize_ref_label(m.group(1)), m.group(2))
                continue
        body_blocks.append(_strip_inline_code_with_map(block, placeholders))

    body = "\n\n".join(body_blocks)
    targets: list[tuple[str, str]] = []
    issues: list[str] = []

    for match in INLINE_LINK_RE.finditer(body):
        raw = match.group(1)
        token = _extract_dest_token(raw)
        if not token:
            issues.append(f"empty link target ({raw!r})")
        else:
            targets.append((raw, token))

    for match in FULL_REF_LINK_RE.finditer(body):
        label = _restore_placeholders(match.group(1), placeholders)
        norm = _normalize_ref_label(label)
        if norm not in defs:
            issues.append(f"undefined reference link [{label}]")
            continue
        raw = defs[norm]
        token = _extract_dest_token(raw)
        if not token:
            issues.append(f"empty reference definition [{label}]")
        else:
            targets.append((raw, token))

    for match in COLLAPSED_REF_LINK_RE.finditer(body):
        label = _restore_placeholders(match.group(1), placeholders)
        norm = _normalize_ref_label(label)
        if norm not in defs:
            issues.append(f"undefined reference link [{label}]")
            continue
        raw = defs[norm]
        token = _extract_dest_token(raw)
        if not token:
            issues.append(f"empty reference definition [{label}]")
        else:
            targets.append((raw, token))

    for match in SHORTCUT_REF_LINK_RE.finditer(body):
        label = _restore_placeholders(match.group(1), placeholders)
        norm = _normalize_ref_label(label)
        if norm not in defs:
            continue
        raw = defs[norm]
        token = _extract_dest_token(raw)
        if not token:
            issues.append(f"empty reference definition [{label}]")
        else:
            targets.append((raw, token))

    return targets, issues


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


def strip_yaml_comment(line: str) -> str:
    quote = None
    escaped = False
    index = 0
    while index < len(line):
        ch = line[index]
        if escaped:
            escaped = False
            index += 1
            continue
        if quote == '"' and ch == "\\":
            escaped = True
            index += 1
            continue
        if quote == "'" and ch == "'":
            if index + 1 < len(line) and line[index + 1] == "'":
                index += 2
                continue
            quote = None
            index += 1
            continue
        if quote == '"' and ch == '"':
            quote = None
            index += 1
            continue
        if quote is None:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#":
                return line[:index]
        index += 1
    return line


def _parse_yaml_scalar(raw_value: str) -> tuple[str | None, str | None]:
    val = strip_yaml_comment(raw_value).strip()
    if not val:
        return None, "empty value"
    if val[0] in ('"', "'"):
        quote = val[0]
        escaped = False
        chars: list[str] = []
        end_idx = None
        idx = 1
        while idx < len(val):
            ch = val[idx]
            if escaped:
                if ch not in DOUBLE_QUOTE_ESCAPES:
                    return None, f"unsupported escape \\{ch} in double-quoted string"
                chars.append(DOUBLE_QUOTE_ESCAPES[ch])
                escaped = False
                idx += 1
                continue
            if quote == '"' and ch == "\\":
                escaped = True
                idx += 1
                continue
            if quote == "'" and ch == "'":
                if idx + 1 < len(val) and val[idx + 1] == "'":
                    chars.append("'")
                    idx += 2
                    continue
                end_idx = idx
                break
            if quote == '"' and ch == '"':
                end_idx = idx
                break
            chars.append(ch)
            idx += 1
        if end_idx is None:
            return None, f"unterminated quoted string {val!r}"
        trailing = val[end_idx + 1 :].strip()
        if trailing:
            return None, f"unexpected trailing text after quoted string {val!r}"
        inner = "".join(chars)
        if not inner.strip():
            return None, "empty quoted string"
        return inner, None
    if val[0] in ("[", "{", "|", ">"):
        return None, f"non-string YAML value {val!r}"
    if val.lower() in ("null", "~", "true", "false"):
        return None, f"non-string YAML literal {val!r}"
    if NUMBER_RE.match(val):
        return None, f"non-string YAML number {val!r}"
    return val, None


def parse_frontmatter(path: Path) -> tuple[dict[str, str] | None, list[str]]:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None, ["missing YAML frontmatter"]
    fields: dict[str, str] = {}
    seen_keys: set[str] = set()
    errors: list[str] = []
    for raw_line in match.group(1).splitlines():
        uncommented = strip_yaml_comment(raw_line)
        if not uncommented.strip():
            continue
        if len(uncommented) - len(uncommented.lstrip(" \t")) > 0:
            errors.append(f"unsupported nested frontmatter line {raw_line.strip()!r}")
            continue
        if ":" not in uncommented:
            errors.append(f"invalid frontmatter line {raw_line.strip()!r}")
            continue
        key, raw_value = uncommented.split(":", 1)
        key = key.strip()
        if not key:
            errors.append(f"empty frontmatter key in {raw_line.strip()!r}")
            continue
        if key in seen_keys:
            errors.append(f"duplicate frontmatter key {key!r}")
            continue
        seen_keys.add(key)
        parsed, err = _parse_yaml_scalar(raw_value)
        if err or parsed is None:
            errors.append(f"frontmatter key {key!r} has invalid value ({err})")
            continue
        fields[key] = parsed
    return fields, errors


def parse_openai_interface(path: Path) -> tuple[dict[str, str] | None, str | None]:
    in_interface = False
    interface_indent = None
    fields: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = strip_yaml_comment(raw_line).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.lstrip(" ")
        if indent == 0:
            in_interface = stripped == "interface:"
            interface_indent = None
            continue
        if not in_interface:
            continue
        if interface_indent is None:
            interface_indent = indent
        if indent != interface_indent or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        fields[key.strip()] = value.strip().strip('"').strip("'").strip()
    if not fields:
        return None, "missing interface metadata"
    return fields, None


def markdown_files(root: Path) -> list[Path]:
    files = []
    for name in ("SKILL.md", "README.md"):
        p = root / name
        if p.exists():
            files.append(p)
    for subdir in ("skills", "references", "docs", "evals"):
        base = root / subdir
        if base.exists():
            files.extend(sorted(base.rglob("*.md")))
    return files


def active_files(root: Path) -> list[Path]:
    files = []
    for name in ("SKILL.md", "README.md"):
        p = root / name
        if p.exists():
            files.append(p)
    for subdir in ("skills", "references"):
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
            check=False,
        )
        if res.returncode == 0:
            files = []
            for rel in res.stdout.split("\0"):
                if not rel:
                    continue
                p = root / rel
                if p.is_file() and p.suffix in TEXT_SUFFIXES:
                    files.append(p)
            return sorted(set(files))
    files = []
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix not in TEXT_SUFFIXES:
            continue
        rel_parts = p.relative_to(root).parts
        if any(part.startswith(".") or part == "__pycache__" for part in rel_parts):
            continue
        files.append(p)
    return sorted(files)


def _companion_skill_entries(root: Path) -> list[tuple[Path, Path, str]]:
    by_name: dict[str, tuple[Path, Path, str]] = {}
    for name in REQUIRED_COMPANION_SKILLS:
        skill_dir = root / "skills" / name
        by_name[name] = (skill_dir / "SKILL.md", skill_dir / "agents" / "openai.yaml", name)
    skills_dir = root / "skills"
    if skills_dir.exists():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            name = skill_md.parent.name
            by_name[name] = (skill_md, skill_md.parent / "agents" / "openai.yaml", name)
    return [by_name[name] for name in sorted(by_name)]


def _check_taxonomy(root: Path, errors: list[str]) -> None:
    refs_dir = root / "references"
    if not refs_dir.exists():
        return
    for md in sorted(refs_dir.rglob("*.md")):
        rel = md.relative_to(refs_dir)
        if len(rel.parts) != 2 or rel.parts[0] not in ALLOWED_REFERENCE_DIRS:
            errors.append(
                f"taxonomy: references/{rel.as_posix()} must sit directly in "
                "references/flows/ or references/methods/"
            )


def _check_reachability(root: Path, errors: list[str]) -> None:
    skill_md = root / "SKILL.md"
    if not skill_md.exists():
        errors.append("reachability: missing root SKILL.md")
        return
    linked_targets: set[Path] = set()
    targets, _issues = extract_links(skill_md.read_text(encoding="utf-8"))
    for _raw, token in targets:
        if token.startswith(("http://", "https://", "mailto:", "#")):
            continue
        rel_path = token.split("#", 1)[0]
        if rel_path:
            linked_targets.add((skill_md.parent / rel_path).resolve())

    required: list[Path] = []
    for subdir in ALLOWED_REFERENCE_DIRS:
        base = root / "references" / subdir
        if base.exists():
            required.extend(sorted(base.glob("*.md")))
    for companion_md, _meta, _name in _companion_skill_entries(root):
        required.append(companion_md)

    seen: set[Path] = set()
    for path in required:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved not in linked_targets:
            rel = path.relative_to(root).as_posix()
            errors.append(f"reachability: {rel} is not linked from SKILL.md; add a route or remove it")


def _check_skill_metadata(root: Path, errors: list[str]) -> None:
    entries: list[tuple[Path, Path, str]] = [
        (root / "SKILL.md", root / "agents" / "openai.yaml", "ning-stack"),
        *_companion_skill_entries(root),
    ]
    for skill_md, meta_yaml, expected_name in entries:
        rel_skill = skill_md.relative_to(root).as_posix()
        rel_meta = meta_yaml.relative_to(root).as_posix()
        if not skill_md.exists():
            errors.append(f"metadata: missing {rel_skill}")
        else:
            fm, fm_errors = parse_frontmatter(skill_md)
            for err in fm_errors:
                errors.append(f"metadata: {rel_skill} ({err})")
            if fm is not None:
                if fm.get("name") != expected_name:
                    errors.append(
                        f"metadata: {rel_skill} frontmatter name {fm.get('name')!r} != {expected_name!r}"
                    )
                if not fm.get("description"):
                    errors.append(f"metadata: {rel_skill} needs a non-empty description")

        if not meta_yaml.exists():
            errors.append(f"metadata: missing {rel_meta}")
            continue
        interface, err = parse_openai_interface(meta_yaml)
        if err or interface is None:
            errors.append(f"metadata: {rel_meta} ({err})")
            continue
        if interface.get("display_name") != expected_name:
            errors.append(
                f"metadata: {rel_meta} interface.display_name "
                f"{interface.get('display_name')!r} != {expected_name!r}"
            )
        if not interface.get("short_description"):
            errors.append(f"metadata: {rel_meta} needs a non-empty interface.short_description")
        if not interface.get("default_prompt"):
            errors.append(f"metadata: {rel_meta} needs a non-empty interface.default_prompt")


def _check_script_tests(root: Path, errors: list[str]) -> None:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return
    for script in sorted(scripts_dir.glob("*.py")):
        if script.name == "__init__.py":
            continue
        expected_test = root / "tests" / f"test_{script.stem}.py"
        if not expected_test.exists():
            errors.append(
                f"pairing: scripts/{script.name} is missing tests/test_{script.stem}.py"
            )


def _check_line_budgets(root: Path, errors: list[str]) -> None:
    checks: list[tuple[Path, int]] = []
    if (root / "SKILL.md").exists():
        checks.append((root / "SKILL.md", LINE_BUDGETS["root_skill"]))
    if (root / "skills").exists():
        for p in sorted((root / "skills").glob("*/SKILL.md")):
            checks.append((p, LINE_BUDGETS["companion_skill"]))
    if (root / "references" / "flows").exists():
        for p in sorted((root / "references" / "flows").glob("*.md")):
            checks.append((p, LINE_BUDGETS["flow"]))
    if (root / "references" / "methods").exists():
        for p in sorted((root / "references" / "methods").glob("*.md")):
            checks.append((p, LINE_BUDGETS["method"]))

    for path, limit in checks:
        count = len(path.read_text(encoding="utf-8").splitlines())
        if count > limit:
            rel = path.relative_to(root).as_posix()
            errors.append(f"budget: {rel} has {count} lines (limit {limit}); trim or move detail")


def _check_links(root: Path, errors: list[str]) -> None:
    anchor_cache: dict[Path, set[str]] = {}
    for md in markdown_files(root):
        rel_md = md.relative_to(root).as_posix()
        targets, issues = extract_links(md.read_text(encoding="utf-8"))
        for issue in issues:
            errors.append(f"link: {rel_md} -> {issue}")
        for raw_target, token in targets:
            if token.startswith(("http://", "https://", "mailto:")):
                continue
            if token.startswith("#"):
                dest = md
                anchor = token[1:]
            elif "#" in token:
                rel, anchor = token.split("#", 1)
                dest = (md.parent / rel).resolve()
            else:
                dest = (md.parent / token).resolve()
                anchor = None
            if not dest.exists():
                errors.append(f"link: {rel_md} -> {raw_target} (missing file)")
                continue
            if anchor:
                anchors = anchor_cache.setdefault(dest, heading_anchors(dest))
                if anchor not in anchors:
                    errors.append(f"link: {rel_md} -> {raw_target} (missing anchor #{anchor})")


def _check_stale_references(root: Path, errors: list[str]) -> None:
    for md in active_files(root):
        rel_md = md.relative_to(root).as_posix()
        text = md.read_text(encoding="utf-8")
        for term in STALE_TERMS:
            if term in text:
                errors.append(f"stale: {rel_md} references removed/moved term {term!r}")
        for match in RETIRED_STAGE_RE.finditer(text):
            errors.append(f"stale: {rel_md} references retired delivery stage {match.group(0)!r}")


def _check_privacy(root: Path, errors: list[str]) -> None:
    for path in tracked_text_files(root):
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for prefix in FORBIDDEN_HOME_PREFIXES:
                if prefix in line:
                    errors.append(
                        f"privacy: {rel}:{lineno} contains local path prefix {prefix!r}; "
                        "remove personal path"
                    )


def _check_evals(root: Path, errors: list[str]) -> None:
    evals_dir = root / "evals"
    if not evals_dir.exists():
        return
    for json_path in sorted(evals_dir.glob("*.json")):
        rel = json_path.relative_to(root).as_posix()
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"evals: {rel} invalid JSON ({exc.msg})")
            continue
        cases = data.get("cases") if isinstance(data, dict) else None
        if not isinstance(cases, list) or not cases:
            errors.append(f"evals: {rel} must contain a non-empty 'cases' list")
            continue
        seen_ids: set[str] = set()
        for idx, case in enumerate(cases):
            if not isinstance(case, dict):
                errors.append(f"evals: {rel} cases[{idx}] must be an object")
                continue
            cid = case.get("id")
            if not isinstance(cid, str) or not cid.strip():
                errors.append(f"evals: {rel} cases[{idx}].id must be a non-empty string")
            elif cid in seen_ids:
                errors.append(f"evals: {rel} duplicate case id {cid!r}")
            else:
                seen_ids.add(cid)
            for field in ("request", "snapshot"):
                val = case.get(field)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"evals: {rel} cases[{idx}].{field} must be a non-empty string")
            expected = case.get("expected")
            if (
                not isinstance(expected, list)
                or not expected
                or not all(isinstance(item, str) and item.strip() for item in expected)
            ):
                errors.append(
                    f"evals: {rel} cases[{idx}].expected must be a non-empty list of strings"
                )


def lint_repo(root: Path) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    _check_taxonomy(root, errors)
    _check_reachability(root, errors)
    _check_skill_metadata(root, errors)
    _check_script_tests(root, errors)
    _check_line_budgets(root, errors)
    _check_links(root, errors)
    _check_stale_references(root, errors)
    _check_privacy(root, errors)
    _check_evals(root, errors)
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
