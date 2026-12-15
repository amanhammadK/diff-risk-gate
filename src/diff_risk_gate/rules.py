"""Built-in sensitivity rules, package grouping, test matching, and config loading."""

from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

from diff_risk_gate.models import ConfigError, FileDiff, RiskConfig, SensitivityRule

DEFAULT_SENSITIVITY_RULES: tuple[SensitivityRule, ...] = (
    SensitivityRule(
        rule_id="SENS-AUTH",
        category="auth",
        weight=18,
        max_points=26,
        patterns=(
            r"(^|/)(auth|authn|authz|oauth|oidc|sso|jwt|rbac|acl|login|session|sessions|passport)(/|_|-|\.)",
            r"(^|/)middleware/.*auth",
            r"(^|/)permissions?\.",
        ),
        description="Authentication, authorization, session, or access-control code touched.",
    ),
    SensitivityRule(
        rule_id="SENS-MIGRATION",
        category="migrations",
        weight=18,
        max_points=26,
        patterns=(
            r"(^|/)(migrations?|alembic|flyway|liquibase)(/|$)",
            r"(^|/)prisma/migrations/",
            r"(^|/)db/migrate/",
            r"(^|/)schema\.sql$",
            r"(^|/)schema\.prisma$",
        ),
        description="Database schema or migration files modified.",
    ),
    SensitivityRule(
        rule_id="SENS-CI",
        category="ci_workflows",
        weight=12,
        max_points=20,
        patterns=(
            r"^\.github/workflows/",
            r"^\.github/actions/",
            r"^\.gitlab-ci\.ya?ml$",
            r"^\.circleci/",
            r"(^|/)jenkinsfile$",
            r"(^|/)azure-pipelines\.ya?ml$",
            r"(^|/)dockerfile(\..+)?$",
            r"(^|/)docker-compose(\..+)?\.ya?ml$",
        ),
        description="CI/CD workflow, build pipeline, or container build definition modified.",
    ),
    SensitivityRule(
        rule_id="SENS-LOCKFILE",
        category="lockfiles",
        weight=10,
        max_points=15,
        patterns=(
            r"(^|/)(poetry\.lock|uv\.lock|pipfile\.lock|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|cargo\.lock|go\.sum|gemfile\.lock|composer\.lock)$",
            r"(^|/)requirements([._-][a-z0-9]+)?\.txt$",
        ),
        description="Dependency lockfile or pinned requirements modified.",
    ),
    SensitivityRule(
        rule_id="SENS-CRYPTO",
        category="crypto",
        weight=20,
        max_points=28,
        patterns=(
            r"(^|/)(crypto|cryptography|cipher|kms|tls|ssl|x509|certs?|hmac|signing|vault|secrets?|key_?manager)(/|_|-|\.)",
        ),
        description="Cryptography, key management, TLS, or secret-handling path touched.",
    ),
    SensitivityRule(
        rule_id="SENS-IAM",
        category="iam",
        weight=18,
        max_points=26,
        patterns=(
            r"(^|/)(iam|roles?|policies|security[_-]groups?)(/|_|-|\.)",
            r"\.tf$",
            r"(^|/)terraform/",
            r"(^|/).*rbac.*\.ya?ml$",
            r"(^|/)iam[-_]?policy\.json$",
        ),
        description="IAM policy, infrastructure-as-code, or RBAC manifest modified.",
    ),
)


def _normalize_repo_path(path: str) -> str:
    """Normalize path separators and strip leading './' or '/' while preserving dotfiles."""
    norm = path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def match_sensitivity_rules(
    path: str,
    rules: tuple[SensitivityRule, ...] = DEFAULT_SENSITIVITY_RULES,
) -> list[SensitivityRule]:
    """Return all sensitivity rules whose regex patterns match a normalized file path."""
    norm = _normalize_repo_path(path)
    matched: list[SensitivityRule] = []
    for rule in rules:
        if any(re.search(pattern, norm, flags=re.IGNORECASE) for pattern in rule.patterns):
            matched.append(rule)
    return matched


def extract_package_key(path: str) -> str:
    """Group a repository path into a logical package/module bucket for scatter scoring."""
    norm = _normalize_repo_path(path)
    parts = PurePosixPath(norm).parts
    if len(parts) <= 1:
        return "<root>"
    if parts[0] in {"src", "lib", "packages", "apps", "services"} and len(parts) >= 3:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def is_ignored_path(path: str, ignored_patterns: tuple[str, ...]) -> bool:
    """Return True if path matches any configured glob pattern."""
    if not ignored_patterns:
        return False
    norm = _normalize_repo_path(path)
    return any(fnmatch.fnmatch(norm, pat) for pat in ignored_patterns)


def find_untested_source_files(files: list[FileDiff]) -> list[FileDiff]:
    """Identify modified/added source files when no test files or matching tests changed.

    If at least one test file changed in the diff, source files whose stem or package
    aligns with a changed test file are considered covered; if zero test files changed,
    all changed source files are returned.
    """
    source_files = [f for f in files if f.is_source_file and f.status != "deleted"]
    if not source_files:
        return []

    test_files = [f for f in files if f.is_test_file and f.status != "deleted"]
    if not test_files:
        return source_files

    test_stems = {
        PurePosixPath(t.path.replace("\\", "/"))
        .stem.lower()
        .removeprefix("test_")
        .removesuffix("_test")
        .removesuffix(".test")
        .removesuffix(".spec")
        for t in test_files
    }
    test_packages = {extract_package_key(t.path) for t in test_files}

    untested: list[FileDiff] = []
    for src in source_files:
        stem = PurePosixPath(src.path.replace("\\", "/")).stem.lower()
        pkg = extract_package_key(src.path)
        has_stem_match = any(
            stem == t_stem or stem in t_stem or t_stem in stem for t_stem in test_stems if t_stem
        )
        has_pkg_match = pkg in test_packages and pkg != "<root>"
        if not has_stem_match and not has_pkg_match:
            untested.append(src)
    return untested


def load_config(path: str | Path) -> RiskConfig:
    """Load a RiskConfig from a JSON configuration file."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise ConfigError(f"Configuration file not found: {cfg_path}")

    try:
        raw: Any = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in config file {cfg_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"Config root must be a JSON object: {cfg_path}")

    allowed_int_keys = {
        "max_risk",
        "loc_medium_threshold",
        "loc_high_threshold",
        "loc_critical_threshold",
        "scatter_package_threshold",
        "scatter_file_threshold",
        "missing_tests_min_source_loc",
        "missing_tests_weight",
        "api_removal_weight",
        "api_removal_max_points",
        "complexity_delta_threshold",
        "complexity_function_spike_threshold",
        "complexity_max_points",
    }
    kwargs: dict[str, Any] = {}
    for key in allowed_int_keys:
        if key in raw:
            val = raw[key]
            if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                raise ConfigError(f"Config key '{key}' must be a non-negative integer.")
            kwargs[key] = val

    if "ignored_paths" in raw:
        ignored = raw["ignored_paths"]
        if not isinstance(ignored, list) or not all(isinstance(p, str) for p in ignored):
            raise ConfigError("Config key 'ignored_paths' must be a list of strings.")
        kwargs["ignored_paths"] = tuple(ignored)

    if "extra_sensitivity_rules" in raw:
        raw_rules = raw["extra_sensitivity_rules"]
        if not isinstance(raw_rules, list):
            raise ConfigError("Config key 'extra_sensitivity_rules' must be a list of objects.")
        parsed_rules: list[SensitivityRule] = []
        for idx, item in enumerate(raw_rules):
            if not isinstance(item, dict):
                raise ConfigError(f"extra_sensitivity_rules[{idx}] must be an object.")
            try:
                patterns = item["patterns"]
                if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
                    raise ConfigError(
                        f"extra_sensitivity_rules[{idx}].patterns must be a list of regex strings."
                    )
                for pat in patterns:
                    re.compile(pat)
                parsed_rules.append(
                    SensitivityRule(
                        rule_id=str(item["rule_id"]),
                        category=str(item["category"]),
                        weight=int(item["weight"]),
                        max_points=int(item.get("max_points", item["weight"])),
                        patterns=tuple(patterns),
                        description=str(item.get("description", "Custom sensitive path matched.")),
                    )
                )
            except (KeyError, TypeError, ValueError, re.error) as exc:
                raise ConfigError(f"Invalid extra_sensitivity_rules[{idx}]: {exc}") from exc
        kwargs["extra_sensitivity_rules"] = tuple(parsed_rules)

    return RiskConfig(**kwargs)
