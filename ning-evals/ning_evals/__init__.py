"""Isolated, zero-dependency evaluation framework for ning-stack."""

from .admit import evaluate_admission_result, evaluate_manifest
from .classify import classify_track_a_run, classify_track_b_run
from .configs import CONFIG_IDS, materialize_config
from .schema import (
    BehavioralTelemetry,
    FailureAttribution,
    InvalidReason,
    OutcomeStatus,
    RunEvaluation,
    TokenUsage,
)
from .telemetry import aggregate_telemetry, parse_transcript_telemetry

__all__ = [
    "CONFIG_IDS",
    "BehavioralTelemetry",
    "FailureAttribution",
    "InvalidReason",
    "OutcomeStatus",
    "RunEvaluation",
    "TokenUsage",
    "aggregate_telemetry",
    "classify_track_a_run",
    "classify_track_b_run",
    "evaluate_admission_result",
    "evaluate_manifest",
    "materialize_config",
    "parse_transcript_telemetry",
]
