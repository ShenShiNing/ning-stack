"""Isolated, zero-dependency evaluation framework for ning-stack."""

from .ab_eval import blind_submissions, evaluate_ab_decision, format_ab_markdown
from .admit import evaluate_admission_result, evaluate_manifest
from .classify import classify_track_a_run, classify_track_b_run
from .configs import CONFIG_IDS, DISCOVERY_MODES, materialize_config
from .schema import (
    BehavioralTelemetry,
    FailureAttribution,
    InvalidReason,
    OutcomeStatus,
    RunEvaluation,
    TokenUsage,
)
from .telemetry import aggregate_telemetry, count_remote_fetch_attempts, parse_transcript_telemetry

__all__ = [
    "CONFIG_IDS",
    "DISCOVERY_MODES",
    "BehavioralTelemetry",
    "FailureAttribution",
    "InvalidReason",
    "OutcomeStatus",
    "RunEvaluation",
    "TokenUsage",
    "aggregate_telemetry",
    "blind_submissions",
    "classify_track_a_run",
    "classify_track_b_run",
    "count_remote_fetch_attempts",
    "evaluate_ab_decision",
    "evaluate_admission_result",
    "evaluate_manifest",
    "format_ab_markdown",
    "materialize_config",
    "parse_transcript_telemetry",
]
