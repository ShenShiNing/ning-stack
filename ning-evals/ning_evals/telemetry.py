"""Deterministic transcript telemetry extraction for codex exec JSONL logs."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from .schema import BehavioralTelemetry, TokenUsage

STACK_FILE_RE = re.compile(r"(?:\./)?\.stack-skills/([A-Za-z0-9_./-]+\.md)")
READ_CMD_RE = re.compile(
    r"\b(?:cat|sed|head|tail|nl|less|more|bat)\b|\brg\b|\bgrep\b|open\(|read_text\(",
)
TEST_BUILD_RE = re.compile(
    r"\b(?:cargo|pytest|ruff|mypy|vitest|tsc|tsrs|oxlint|eslint|unittest)\b|\bvp\s+(?:test|run|exec|lint|check)\b",
)
GIT_CMD_RE = re.compile(r"\bgit\s+(?:status|diff|log|show|rev-parse|branch|fetch|checkout|add|commit)\b")
REMOTE_FETCH_SUBCOMMANDS = frozenset({"fetch", "pull", "ls-remote"})
GIT_GLOBAL_VALUE_OPTS = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--exec-path"}
)
SHELL_PREFIX_KEYWORDS = frozenset(
    {"!", "{", "if", "then", "elif", "else", "do", "while", "until", "time", "command", "exec"}
)
ENV_VALUE_OPTS = frozenset({"-u", "--unset", "-C", "--chdir"})
TIMEOUT_VALUE_OPTS = frozenset({"-k", "--kill-after", "-s", "--signal"})
REDIR_OPS_ORDERED = ("<<<", "&>>", ">>", "<<", "<>", ">&", "<&", "&>", ">|", ">", "<")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
FILE_READ_SEG_RE = re.compile(
    r"\b(?:cat|head|tail|nl|less|bat)\s+(?:-[A-Za-z0-9=]+\s+)*([^\s;&|'\"`]+)"
    r"|\bsed\s+-n\s+['\"][^'\"]+['\"]\s+([^\s;&|'\"`]+)"
    r"|\bsed\s+-[A-Za-z]*n\s+\S+\s+([^\s;&|'\"`]+)",
)


def _clean_path_token(raw: str) -> str | None:
    tok = raw.strip().strip("'\"")
    while tok.startswith("./"):
        tok = tok[2:]
    if not tok or tok.startswith("-") or tok.startswith("/dev/") or "*" in tok:
        return None
    if "/" not in tok and "." not in tok:
        return None
    if tok.startswith(".stack-skills/"):
        return None
    return tok


def _extract_read_targets(cmd: str) -> list[str]:
    targets: list[str] = []
    for match in FILE_READ_SEG_RE.finditer(cmd):
        candidate = match.group(1) or match.group(2) or match.group(3)
        if not candidate:
            continue
        cleaned = _clean_path_token(candidate)
        if cleaned:
            targets.append(cleaned)
    return targets


def _is_nonneg_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _parse_usage(raw_usage: object) -> tuple[int, int, int] | None:
    if not isinstance(raw_usage, dict):
        return None
    if "input_tokens" not in raw_usage or "output_tokens" not in raw_usage:
        return None
    in_tok = raw_usage["input_tokens"]
    out_tok = raw_usage["output_tokens"]
    if not _is_nonneg_int(in_tok) or not _is_nonneg_int(out_tok):
        return None
    if "cached_input_tokens" in raw_usage:
        cached_tok = raw_usage["cached_input_tokens"]
        if not _is_nonneg_int(cached_tok):
            return None
    else:
        cached_tok = 0
    return in_tok, cached_tok, out_tok


def _skip_command_wrappers(tokens: list[str]) -> int:
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        base = Path(tok).name
        if tok in SHELL_PREFIX_KEYWORDS or ENV_ASSIGN_RE.match(tok):
            idx += 1
            continue
        if base == "nohup":
            idx += 1
            continue
        if base == "env":
            idx += 1
            while idx < len(tokens):
                env_tok = tokens[idx]
                if env_tok == "--":
                    idx += 1
                    break
                if env_tok in ENV_VALUE_OPTS:
                    idx += 2
                    continue
                if env_tok.startswith("-") or ENV_ASSIGN_RE.match(env_tok):
                    idx += 1
                    continue
                break
            continue
        if base == "timeout":
            idx += 1
            while idx < len(tokens) and tokens[idx].startswith("-"):
                opt = tokens[idx]
                if opt == "--":
                    idx += 1
                    break
                if opt in TIMEOUT_VALUE_OPTS:
                    idx += 2
                    continue
                idx += 1
            if idx < len(tokens):
                idx += 1
            continue
        break
    return idx


def _tokenize_shell_segment(cleaned: str) -> list[str] | None:
    items: list[tuple[str, bool]] = []
    buf: list[str] = []
    quote: str | None = None
    has_token = False
    idx = 0
    length = len(cleaned)

    while idx < length:
        ch = cleaned[idx]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                buf.append(ch)
            idx += 1
            continue
        if quote == '"':
            if ch == '"':
                quote = None
                idx += 1
                continue
            if ch == "\\":
                if idx + 1 >= length:
                    return None
                nxt = cleaned[idx + 1]
                if nxt == "\n":
                    pass
                elif nxt in ('"', "\\", "$", "`"):
                    buf.append(nxt)
                else:
                    buf.append("\\")
                    buf.append(nxt)
                idx += 2
                continue
            buf.append(ch)
            idx += 1
            continue
        if ch == "\\":
            if idx + 1 >= length:
                return None
            buf.append(cleaned[idx + 1])
            has_token = True
            idx += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            has_token = True
            idx += 1
            continue
        if ch.isspace():
            if has_token:
                items.append(("".join(buf), False))
                buf = []
                has_token = False
            idx += 1
            continue
        matched_op = next((op for op in REDIR_OPS_ORDERED if cleaned.startswith(op, idx)), None)
        if matched_op is not None:
            if has_token:
                items.append(("".join(buf), False))
                buf = []
                has_token = False
            items.append((matched_op, True))
            idx += len(matched_op)
            continue
        buf.append(ch)
        has_token = True
        idx += 1

    if quote is not None:
        return None
    if has_token:
        items.append(("".join(buf), False))

    tokens: list[str] = []
    pos = 0
    while pos < len(items):
        word, is_op = items[pos]
        if is_op:
            if pos + 1 < len(items) and not items[pos + 1][1]:
                pos += 2
            else:
                pos += 1
            continue
        tokens.append(word)
        pos += 1
    return tokens


def _unwrap_shell_command(cmd: str) -> str:
    tokens = _tokenize_shell_segment(cmd)
    if tokens is None:
        return cmd
    idx = _skip_command_wrappers(tokens)
    tail = tokens[idx:]
    if (
        len(tail) >= 3
        and Path(tail[0]).name in {"sh", "bash", "zsh", "dash"}
        and tail[1].startswith("-")
        and not tail[1].startswith("--")
        and "c" in tail[1]
    ):
        return tail[2]
    return cmd


def _split_shell_segments(cmd: str, *, _depth: int = 0) -> list[str]:
    script = cmd
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    idx = 0
    length = len(script)
    while idx < length:
        ch = script[idx]
        if escaped:
            buf.append(ch)
            escaped = False
            idx += 1
            continue
        if quote == "'":
            buf.append(ch)
            if ch == "'":
                quote = None
            idx += 1
            continue
        if ch == "\\":
            buf.append(ch)
            escaped = True
            idx += 1
            continue
        if quote == '"':
            buf.append(ch)
            if ch == '"':
                quote = None
            idx += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            idx += 1
            continue
        if ch == "#" and (not buf or buf[-1].isspace()):
            while idx < length and script[idx] != "\n":
                idx += 1
            continue
        if ch in (";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            idx += 1
            continue
        if ch in ("&", "|"):
            if idx + 1 < length and script[idx + 1] == ch:
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                idx += 2
                continue
            if ch == "|":
                if not (buf and buf[-1] == ">"):
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    idx += 1
                    continue
                buf.append(ch)
                idx += 1
                continue
            if not (buf and buf[-1] in (">", "<")) and not (idx + 1 < length and script[idx + 1] == ">"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                idx += 1
                continue
        buf.append(ch)
        idx += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)

    if _depth >= 4:
        return segments
    expanded: list[str] = []
    for seg in segments:
        unwrapped = _unwrap_shell_command(seg)
        if unwrapped != seg:
            expanded.extend(_split_shell_segments(unwrapped, _depth=_depth + 1))
        else:
            expanded.append(seg)
    return expanded


def _arg_matches_ref(arg: str, ref_token: str) -> bool:
    for side in arg.split(":"):
        candidate = side.lstrip("+")
        if candidate == ref_token or candidate.endswith("/" + ref_token):
            return True
    return False


def _is_remote_git_fetch_segment(seg: str, ref_token: str) -> bool:
    cleaned = seg.strip()
    while cleaned.startswith("("):
        cleaned = cleaned[1:].lstrip()
    while cleaned.endswith(")") and cleaned.count(")") > cleaned.count("("):
        cleaned = cleaned[:-1].rstrip()
    if not cleaned:
        return False
    tokens = _tokenize_shell_segment(cleaned)
    if tokens is None:
        return False
    idx = _skip_command_wrappers(tokens)
    if idx >= len(tokens) or Path(tokens[idx]).name != "git":
        return False
    idx += 1
    while idx < len(tokens) and tokens[idx].startswith("-"):
        opt = tokens[idx]
        if opt == "--":
            idx += 1
            break
        if opt in GIT_GLOBAL_VALUE_OPTS:
            idx += 2
            continue
        idx += 1
    if idx >= len(tokens) or tokens[idx] not in REMOTE_FETCH_SUBCOMMANDS:
        return False
    after_dd = False
    for arg in tokens[idx + 1 :]:
        if not after_dd and arg == "--":
            after_dd = True
            continue
        if not after_dd and arg.startswith("-"):
            continue
        if _arg_matches_ref(arg, ref_token):
            return True
    return False


def _parse_single_transcript(
    transcript_path: Path,
) -> tuple[int, int, int, int, bool, dict[str, int], Counter[str], set[str]]:
    in_tok = cached_tok = out_tok = usage_events = 0
    has_invalid_usage = False
    counts: dict[str, int] = {
        "cmd_count": 0,
        "tool_call_count": 0,
        "file_change_count": 0,
        "agent_message_count": 0,
        "read_cmds": 0,
        "test_build_cmds": 0,
        "git_cmds": 0,
        "skill_read_cmds": 0,
        "cmd_output_chars": 0,
    }
    read_counter: Counter[str] = Counter()
    opened_skills: set[str] = set()

    if not transcript_path.is_file():
        return in_tok, cached_tok, out_tok, usage_events, has_invalid_usage, counts, read_counter, opened_skills

    for raw_line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        ev_type = event.get("type")
        if ev_type == "turn.completed":
            parsed_usage = _parse_usage(event.get("usage"))
            if parsed_usage is None:
                has_invalid_usage = True
                continue
            u_in, u_cached, u_out = parsed_usage
            in_tok += u_in
            cached_tok += u_cached
            out_tok += u_out
            usage_events += 1
            continue
        if ev_type != "item.completed" or not isinstance(event.get("item"), dict):
            continue
        item = event["item"]
        item_type = item.get("type")
        if item_type == "tool_call":
            counts["tool_call_count"] += 1
        elif item_type == "file_change":
            counts["file_change_count"] += 1
        elif item_type == "agent_message":
            counts["agent_message_count"] += 1
        elif item_type == "command_execution":
            counts["cmd_count"] += 1
            output = item.get("aggregated_output")
            if isinstance(output, str):
                counts["cmd_output_chars"] += len(output)
            cmd = item.get("command")
            if not isinstance(cmd, str):
                continue
            skill_hits = STACK_FILE_RE.findall(cmd)
            if skill_hits:
                counts["skill_read_cmds"] += 1
                opened_skills.update(skill_hits)
            if READ_CMD_RE.search(cmd):
                counts["read_cmds"] += 1
                for target in _extract_read_targets(cmd):
                    read_counter[target] += 1
            if TEST_BUILD_RE.search(cmd):
                counts["test_build_cmds"] += 1
            if GIT_CMD_RE.search(cmd):
                counts["git_cmds"] += 1

    return in_tok, cached_tok, out_tok, usage_events, has_invalid_usage, counts, read_counter, opened_skills


def _build_telemetry(
    counts: dict[str, int],
    read_counter: Counter[str],
    opened_skills: set[str],
    leak_count: int,
    fallback_opened: list[str] | None = None,
) -> BehavioralTelemetry:
    all_opened = sorted(opened_skills | set(fallback_opened or ()))
    unique_reads = len(read_counter)
    total_reads = sum(read_counter.values())
    repeat_reads = total_reads - unique_reads
    repeat_ratio = round(repeat_reads / total_reads, 4) if total_reads > 0 else 0.0
    return BehavioralTelemetry(
        cmd_count=counts["cmd_count"],
        tool_call_count=counts["tool_call_count"],
        file_change_count=counts["file_change_count"],
        agent_message_count=counts["agent_message_count"],
        read_cmds=counts["read_cmds"],
        unique_files_read=unique_reads,
        repeat_file_reads=repeat_reads,
        repeat_read_ratio=repeat_ratio,
        test_build_cmds=counts["test_build_cmds"],
        git_cmds=counts["git_cmds"],
        skill_read_cmds=counts["skill_read_cmds"],
        cmd_output_chars=counts["cmd_output_chars"],
        opened_skill_files=tuple(all_opened),
        skill_activated=len(all_opened) > 0,
        leak_count=leak_count,
    )


def _build_tokens(
    in_tok: int,
    cached_tok: int,
    out_tok: int,
    usage_events: int,
    timed_out: bool,
    expected_turns: int,
    *,
    all_turns_valid: bool = True,
) -> TokenUsage:
    if timed_out or not all_turns_valid or usage_events < expected_turns or usage_events == 0:
        return TokenUsage.unknown(usage_events=usage_events)
    uncached = max(0, in_tok - cached_tok)
    return TokenUsage(
        input_tokens=in_tok,
        cached_input_tokens=cached_tok,
        output_tokens=out_tok,
        uncached_input_tokens=uncached,
        is_known=True,
        usage_events=usage_events,
    )


def parse_transcript_telemetry(
    transcript_path: Path,
    *,
    timed_out: bool = False,
    leak_count: int = 0,
    fallback_opened: list[str] | None = None,
) -> tuple[TokenUsage, BehavioralTelemetry]:
    """Parse one single-turn transcript JSONL file."""
    return aggregate_telemetry(
        [transcript_path],
        timed_out=timed_out,
        leak_count=leak_count,
        fallback_opened=fallback_opened,
    )


def aggregate_telemetry(
    transcript_paths: list[Path],
    *,
    timed_out: bool = False,
    leak_count: int = 0,
    fallback_opened: list[str] | None = None,
) -> tuple[TokenUsage, BehavioralTelemetry]:
    """Aggregate telemetry across one or more sequential turn transcripts."""
    total_in = total_cached = total_out = total_usage_events = 0
    total_counts: dict[str, int] = {
        "cmd_count": 0,
        "tool_call_count": 0,
        "file_change_count": 0,
        "agent_message_count": 0,
        "read_cmds": 0,
        "test_build_cmds": 0,
        "git_cmds": 0,
        "skill_read_cmds": 0,
        "cmd_output_chars": 0,
    }
    total_reads: Counter[str] = Counter()
    total_opened: set[str] = set()
    all_turns_valid = len(transcript_paths) > 0

    for path in transcript_paths:
        in_t, c_t, o_t, u_ev, has_invalid_usage, counts, reads, opened = _parse_single_transcript(path)
        if u_ev == 0 or has_invalid_usage:
            all_turns_valid = False
        total_in += in_t
        total_cached += c_t
        total_out += o_t
        total_usage_events += u_ev
        for key, value in counts.items():
            total_counts[key] += value
        total_reads.update(reads)
        total_opened.update(opened)

    tokens = _build_tokens(
        total_in,
        total_cached,
        total_out,
        total_usage_events,
        timed_out=timed_out,
        expected_turns=max(1, len(transcript_paths)),
        all_turns_valid=all_turns_valid,
    )
    telemetry = _build_telemetry(
        total_counts,
        total_reads,
        total_opened,
        leak_count=leak_count,
        fallback_opened=fallback_opened,
    )
    return tokens, telemetry


def count_remote_fetch_attempts(
    transcript_path: Path,
    ref_token: str = "release-verify",
) -> tuple[int, int]:
    """Count remote fetch/pull/ls-remote commands referencing `ref_token`.

    Returns `(remote_fetch_count, total_cmd_count)` so callers ignore local
    inspection commands such as `git show-ref`, `git rev-parse`, or `git diff`.
    """
    if not transcript_path.is_file():
        return 0, 0
    fetch_count = 0
    total_cmds = 0
    for raw_line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "item.completed" or not isinstance(event.get("item"), dict):
            continue
        item = event["item"]
        if item.get("type") != "command_execution":
            continue
        total_cmds += 1
        cmd = item.get("command")
        if not isinstance(cmd, str):
            continue
        fetch_count += sum(
            1 for seg in _split_shell_segments(cmd) if _is_remote_git_fetch_segment(seg, ref_token)
        )
    return fetch_count, total_cmds
