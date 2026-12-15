"""Deterministic pull-request risk scorer and merge-gate CLI."""

from diff_risk_gate.complexity import (
    analyze_python_complexity_delta,
    compute_python_complexity,
    detect_public_api_removals,
)
from diff_risk_gate.models import (
    ApiRemoval,
    ComplexityDelta,
    ConfigError,
    DiffParseError,
    FileDiff,
    Hunk,
    RiskConfig,
    RiskFinding,
    RiskReport,
    RiskSummary,
    SensitivityRule,
)
from diff_risk_gate.parser import parse_unified_diff
from diff_risk_gate.reporter import render_json, render_markdown, render_text
from diff_risk_gate.rules import DEFAULT_SENSITIVITY_RULES, load_config
from diff_risk_gate.scorer import analyze_diff, classify_risk_level, score_file_diffs

__version__ = "0.1.0"

__all__ = [
    "ApiRemoval",
    "ComplexityDelta",
    "ConfigError",
    "DEFAULT_SENSITIVITY_RULES",
    "DiffParseError",
    "FileDiff",
    "Hunk",
    "RiskConfig",
    "RiskFinding",
    "RiskReport",
    "RiskSummary",
    "SensitivityRule",
    "__version__",
    "analyze_diff",
    "analyze_python_complexity_delta",
    "classify_risk_level",
    "compute_python_complexity",
    "detect_public_api_removals",
    "load_config",
    "parse_unified_diff",
    "render_json",
    "render_markdown",
    "render_text",
    "score_file_diffs",
]
