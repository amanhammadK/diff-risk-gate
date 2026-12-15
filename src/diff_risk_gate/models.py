"""Core data structures for diff parsing and pull-request risk scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Any

SOURCE_EXTENSIONS = frozenset(
    {
        ".py",
        ".pyi",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".mjs",
        ".cjs",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".kts",
        ".scala",
        ".c",
        ".cc",
        ".cpp",
        ".h",
        ".hpp",
        ".cs",
        ".rb",
        ".php",
        ".swift",
        ".sql",
        ".sh",
        ".bash",
        ".ps1",
        ".tf",
    }
)

DOC_ONLY_EXTENSIONS = frozenset(
    {
        ".md",
        ".markdown",
        ".rst",
        ".txt",
        ".adoc",
        ".svg",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".ico",
    }
)


class DiffParseError(ValueError):
    """Raised when strict unified diff parsing encounters malformed input."""


class ConfigError(ValueError):
    """Raised when a risk gate configuration file is invalid."""


@dataclass(frozen=True)
class Hunk:
    """A single unified diff hunk with line numbers for added and removed lines."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    header: str = ""
    added_lines: tuple[tuple[int, str], ...] = ()
    removed_lines: tuple[tuple[int, str], ...] = ()
    context_lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileDiff:
    """Parsed unified diff metadata and hunks for a single file."""

    old_path: str | None
    new_path: str | None
    status: str = "modified"
    is_binary: bool = False
    hunks: tuple[Hunk, ...] = ()

    @property
    def path(self) -> str:
        """Primary display path for the changed file."""
        if self.new_path and self.new_path != "/dev/null":
            return self.new_path
        if self.old_path and self.old_path != "/dev/null":
            return self.old_path
        return "<unknown>"

    @property
    def additions(self) -> int:
        return sum(len(hunk.added_lines) for hunk in self.hunks)

    @property
    def deletions(self) -> int:
        return sum(len(hunk.removed_lines) for hunk in self.hunks)

    @property
    def changed_loc(self) -> int:
        return self.additions + self.deletions

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.path).suffix.lower()

    @property
    def is_python_file(self) -> bool:
        return self.suffix in {".py", ".pyi"}

    @property
    def is_doc_only(self) -> bool:
        name = PurePosixPath(self.path).name.lower()
        if name in {"license", "licence", "notice", "changelog", "authors", ".gitignore"}:
            return True
        return self.suffix in DOC_ONLY_EXTENSIONS

    @property
    def is_test_file(self) -> bool:
        norm = self.path.replace("\\", "/").lower()
        parts = PurePosixPath(norm).parts
        name = PurePosixPath(norm).name
        if any(
            part in {"test", "tests", "__tests__", "spec", "specs", "testing"}
            for part in parts[:-1]
        ):
            return True
        if name.startswith("test_") or name.endswith("_test.py") or name.endswith("_test.go"):
            return True
        if (
            ".test." in name
            or ".spec." in name
            or name.endswith("test.java")
            or name.endswith("tests.cs")
        ):
            return True
        return name == "conftest.py"

    @property
    def is_source_file(self) -> bool:
        if self.is_test_file or self.is_doc_only:
            return False
        return self.suffix in SOURCE_EXTENSIONS


@dataclass(frozen=True)
class SensitivityRule:
    """Rule matching high-sensitivity paths such as auth, migrations, CI, crypto, or IAM."""

    rule_id: str
    category: str
    weight: int
    max_points: int
    patterns: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class ApiRemoval:
    """A public API symbol removed or renamed away in the diff."""

    path: str
    symbol: str
    kind: str
    line: int


@dataclass(frozen=True)
class ComplexityDelta:
    """Cyclomatic complexity delta computed for a changed Python file."""

    path: str
    before_complexity: int
    after_complexity: int
    delta: int
    max_function_delta: int = 0
    hotspots: tuple[str, ...] = ()
    mode: str = "diff"


@dataclass(frozen=True)
class RiskFinding:
    """Single itemized contribution to the overall PR risk score."""

    rule_id: str
    category: str
    severity: str
    points: int
    title: str
    detail: str
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class RiskSummary:
    """Aggregate diff telemetry surfaced alongside findings."""

    files_changed: int
    additions: int
    deletions: int
    packages_touched: tuple[str, ...]
    source_files_changed: int
    test_files_changed: int
    sensitive_files: tuple[str, ...]
    api_removals: tuple[ApiRemoval, ...]
    complexity_deltas: tuple[ComplexityDelta, ...]


@dataclass(frozen=True)
class RiskConfig:
    """Scoring thresholds, weights, and custom sensitivity rules."""

    max_risk: int = 70
    loc_medium_threshold: int = 200
    loc_high_threshold: int = 500
    loc_critical_threshold: int = 1000
    scatter_package_threshold: int = 4
    scatter_file_threshold: int = 12
    missing_tests_min_source_loc: int = 25
    missing_tests_weight: int = 18
    api_removal_weight: int = 10
    api_removal_max_points: int = 25
    complexity_delta_threshold: int = 5
    complexity_function_spike_threshold: int = 4
    complexity_max_points: int = 20
    extra_sensitivity_rules: tuple[SensitivityRule, ...] = ()
    ignored_paths: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RiskReport:
    """Complete deterministic PR risk assessment and gate verdict."""

    score: int
    level: str
    threshold: int
    passed: bool
    findings: tuple[RiskFinding, ...] = field(default_factory=tuple)
    summary: RiskSummary = field(
        default_factory=lambda: RiskSummary(
            files_changed=0,
            additions=0,
            deletions=0,
            packages_touched=(),
            source_files_changed=0,
            test_files_changed=0,
            sensitive_files=(),
            api_removals=(),
            complexity_deltas=(),
        )
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "level": self.level,
            "threshold": self.threshold,
            "passed": self.passed,
            "findings": [asdict(f) for f in self.findings],
            "summary": {
                "files_changed": self.summary.files_changed,
                "additions": self.summary.additions,
                "deletions": self.summary.deletions,
                "packages_touched": list(self.summary.packages_touched),
                "source_files_changed": self.summary.source_files_changed,
                "test_files_changed": self.summary.test_files_changed,
                "sensitive_files": list(self.summary.sensitive_files),
                "api_removals": [asdict(a) for a in self.summary.api_removals],
                "complexity_deltas": [asdict(c) for c in self.summary.complexity_deltas],
            },
        }
