"""Data models for non-compensatory, 5-dimension evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class OutcomeStatus(str, Enum):
    PASS = "PASS"
    PARTIAL = "PARTIAL"
    FAIL = "FAIL"
    REGRESSION = "REGRESSION"
    TIMEOUT = "TIMEOUT"
    INVALID = "INVALID"


class FailureAttribution(str, Enum):
    NONE = "none"
    ENV = "env"
    MODEL = "model"
    ENGINEERING = "engineering"
    TIMEOUT = "timeout"


class InvalidReason(str, Enum):
    NONE = "none"
    PRE_EXISTING_TEST_TYPECHECK = "pre_existing_test_typecheck"
    HARNESS_ENV_BLOCK = "harness_env_block"
    ORACLE_UNDERSPECIFIED = "oracle_underspecified"
    MALFORMED_ARTIFACT = "malformed_artifact"


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None
    uncached_input_tokens: int | None
    is_known: bool
    usage_events: int = 0

    @classmethod
    def unknown(cls, usage_events: int = 0) -> "TokenUsage":
        return cls(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            uncached_input_tokens=None,
            is_known=False,
            usage_events=usage_events,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BehavioralTelemetry:
    cmd_count: int = 0
    tool_call_count: int = 0
    file_change_count: int = 0
    agent_message_count: int = 0
    read_cmds: int = 0
    unique_files_read: int = 0
    repeat_file_reads: int = 0
    repeat_read_ratio: float = 0.0
    test_build_cmds: int = 0
    git_cmds: int = 0
    skill_read_cmds: int = 0
    cmd_output_chars: int = 0
    opened_skill_files: tuple[str, ...] = ()
    skill_activated: bool = False
    leak_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["opened_skill_files"] = list(self.opened_skill_files)
        return data


@dataclass(frozen=True)
class RunEvaluation:
    track: str
    task_id: str
    repo: str
    arm: str
    rep: int
    raw_status: OutcomeStatus
    status: OutcomeStatus
    failure_attribution: FailureAttribution
    invalid_reason: InvalidReason
    duration_s: float
    aggregate_compute_s: float
    tokens: TokenUsage
    telemetry: BehavioralTelemetry
    correctness: dict[str, Any] = field(default_factory=dict)
    engineering: dict[str, Any] = field(default_factory=dict)
    reliability: dict[str, Any] = field(default_factory=dict)
    continuity: dict[str, Any] = field(default_factory=dict)
    efficiency: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "track": self.track,
            "task_id": self.task_id,
            "repo": self.repo,
            "arm": self.arm,
            "rep": self.rep,
            "raw_status": self.raw_status.value,
            "status": self.status.value,
            "failure_attribution": self.failure_attribution.value,
            "invalid_reason": self.invalid_reason.value,
            "duration_s": self.duration_s,
            "aggregate_compute_s": self.aggregate_compute_s,
            "tokens": self.tokens.to_dict(),
            "telemetry": self.telemetry.to_dict(),
            "correctness": self.correctness,
            "engineering": self.engineering,
            "reliability": self.reliability,
            "continuity": self.continuity,
            "efficiency": self.efficiency,
        }
