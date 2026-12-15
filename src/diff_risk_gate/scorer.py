"""Deterministic pull-request risk scoring engine."""

from __future__ import annotations

from collections.abc import Callable

from diff_risk_gate.complexity import analyze_python_complexity_delta, detect_public_api_removals
from diff_risk_gate.models import (
    ApiRemoval,
    ComplexityDelta,
    FileDiff,
    RiskConfig,
    RiskFinding,
    RiskReport,
    RiskSummary,
    SensitivityRule,
)
from diff_risk_gate.parser import parse_unified_diff
from diff_risk_gate.rules import (
    DEFAULT_SENSITIVITY_RULES,
    extract_package_key,
    find_untested_source_files,
    is_ignored_path,
    match_sensitivity_rules,
)

FileContentLoader = Callable[[FileDiff], tuple[str | None, str | None]]


def classify_risk_level(score: int) -> str:
    """Map numeric risk score (0-100) to a risk level band."""
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def _severity_for_points(points: int) -> str:
    if points >= 20:
        return "critical"
    if points >= 14:
        return "high"
    if points >= 7:
        return "medium"
    return "low"


def score_file_diffs(
    files: list[FileDiff],
    *,
    config: RiskConfig | None = None,
    file_content_loader: FileContentLoader | None = None,
) -> RiskReport:
    """Compute a transparent, reproducible PR risk report from parsed FileDiff objects."""
    cfg = config or RiskConfig()
    active_files = [f for f in files if not is_ignored_path(f.path, cfg.ignored_paths)]

    if not active_files:
        return RiskReport(
            score=0,
            level="low",
            threshold=cfg.max_risk,
            passed=True,
            findings=(),
            summary=RiskSummary(
                files_changed=0,
                additions=0,
                deletions=0,
                packages_touched=(),
                source_files_changed=0,
                test_files_changed=0,
                sensitive_files=(),
                api_removals=(),
                complexity_deltas=(),
            ),
        )

    findings: list[RiskFinding] = []
    additions = sum(f.additions for f in active_files)
    deletions = sum(f.deletions for f in active_files)
    total_loc = additions + deletions
    packages = sorted({extract_package_key(f.path) for f in active_files})
    source_files = [f for f in active_files if f.is_source_file]
    test_files = [f for f in active_files if f.is_test_file]

    # 1. Blast radius: changed LOC
    if total_loc >= cfg.loc_critical_threshold:
        points = 20
        findings.append(
            RiskFinding(
                rule_id="BLAST-LOC",
                category="blast_radius",
                severity="critical",
                points=points,
                title="Very large diff size",
                detail=(
                    f"{total_loc} lines changed (+{additions}/-{deletions}) across "
                    f"{len(active_files)} files (threshold >= {cfg.loc_critical_threshold})."
                ),
                files=tuple(f.path for f in active_files[:8]),
            )
        )
    elif total_loc >= cfg.loc_high_threshold:
        points = 14
        findings.append(
            RiskFinding(
                rule_id="BLAST-LOC",
                category="blast_radius",
                severity="high",
                points=points,
                title="Large diff size",
                detail=(
                    f"{total_loc} lines changed (+{additions}/-{deletions}) across "
                    f"{len(active_files)} files (threshold >= {cfg.loc_high_threshold})."
                ),
                files=tuple(f.path for f in active_files[:8]),
            )
        )
    elif total_loc >= cfg.loc_medium_threshold:
        points = 8
        findings.append(
            RiskFinding(
                rule_id="BLAST-LOC",
                category="blast_radius",
                severity="medium",
                points=points,
                title="Moderate diff size",
                detail=(
                    f"{total_loc} lines changed (+{additions}/-{deletions}) across "
                    f"{len(active_files)} files (threshold >= {cfg.loc_medium_threshold})."
                ),
                files=tuple(f.path for f in active_files[:8]),
            )
        )

    # 2. Blast radius: cross-package scatter & broad file fan-out
    if (
        len(packages) >= cfg.scatter_package_threshold
        or len(active_files) >= cfg.scatter_file_threshold
    ):
        pkg_over = max(0, len(packages) - cfg.scatter_package_threshold + 1)
        file_over = max(0, len(active_files) - cfg.scatter_file_threshold + 1)
        points = min(15, 6 + pkg_over * 2 + (file_over // 3) * 2)
        findings.append(
            RiskFinding(
                rule_id="BLAST-SCATTER",
                category="blast_radius",
                severity=_severity_for_points(points),
                points=points,
                title="High cross-package scatter",
                detail=(
                    f"Changes span {len(packages)} packages ({', '.join(packages[:6])}) "
                    f"and {len(active_files)} files."
                ),
                files=tuple(f.path for f in active_files[:8]),
            )
        )

    # 3. Missing tests for source changes
    untested = find_untested_source_files(active_files)
    untested_loc = sum(f.changed_loc for f in untested)
    if untested and untested_loc >= cfg.missing_tests_min_source_loc:
        if not test_files:
            points = cfg.missing_tests_weight
            title = "Source edits without any test changes"
            detail = (
                f"{len(untested)} source file(s) changed ({untested_loc} LOC) "
                "with zero test files modified."
            )
        else:
            # Partial test coverage: some packages/modules were modified without matching tests.
            points = max(6, cfg.missing_tests_weight // 2)
            title = "Source edits without matching test updates"
            detail = (
                f"{len(untested)} source file(s) ({untested_loc} LOC) lack corresponding "
                f"test file updates ({len(test_files)} other test file(s) changed)."
            )
        findings.append(
            RiskFinding(
                rule_id="TEST-MISSING",
                category="missing_tests",
                severity=_severity_for_points(points),
                points=points,
                title=title,
                detail=detail,
                files=tuple(f.path for f in untested),
            )
        )

    # 4. High-sensitivity path triggers
    all_rules: tuple[SensitivityRule, ...] = DEFAULT_SENSITIVITY_RULES + cfg.extra_sensitivity_rules
    matched_by_rule: dict[str, tuple[SensitivityRule, list[str]]] = {}
    sensitive_file_set: set[str] = set()
    for fdiff in active_files:
        for rule in match_sensitivity_rules(fdiff.path, all_rules):
            sensitive_file_set.add(fdiff.path)
            if rule.rule_id not in matched_by_rule:
                matched_by_rule[rule.rule_id] = (rule, [])
            matched_by_rule[rule.rule_id][1].append(fdiff.path)

    for rule_id, (rule, matched_paths) in sorted(matched_by_rule.items()):
        unique_paths = sorted(set(matched_paths))
        extra_files = max(0, len(unique_paths) - 1)
        points = min(rule.max_points, rule.weight + extra_files * 3)
        findings.append(
            RiskFinding(
                rule_id=rule_id,
                category=f"sensitivity:{rule.category}",
                severity=_severity_for_points(points),
                points=points,
                title=f"Sensitive path touched ({rule.category})",
                detail=f"{rule.description} Matched {len(unique_paths)} file(s).",
                files=tuple(unique_paths),
            )
        )

    # 5. Public API removals & 6. Python cyclomatic complexity deltas
    all_api_removals: list[ApiRemoval] = []
    all_complexity_deltas: list[ComplexityDelta] = []

    for fdiff in active_files:
        before_src: str | None = None
        after_src: str | None = None
        if file_content_loader is not None and fdiff.is_python_file and not fdiff.is_binary:
            before_src, after_src = file_content_loader(fdiff)

        removals = detect_public_api_removals(
            fdiff, before_source=before_src, after_source=after_src
        )
        all_api_removals.extend(removals)

        if fdiff.is_python_file and not fdiff.is_binary:
            comp = analyze_python_complexity_delta(
                fdiff, before_source=before_src, after_source=after_src
            )
            if comp is not None:
                all_complexity_deltas.append(comp)

    if all_api_removals:
        points = min(cfg.api_removal_max_points, len(all_api_removals) * cfg.api_removal_weight)
        symbol_preview = ", ".join(f"{r.symbol} ({r.path}:{r.line})" for r in all_api_removals[:5])
        if len(all_api_removals) > 5:
            symbol_preview += f", +{len(all_api_removals) - 5} more"
        findings.append(
            RiskFinding(
                rule_id="API-REMOVAL",
                category="public_api",
                severity=_severity_for_points(points),
                points=points,
                title="Public API symbol(s) removed",
                detail=f"Removed {len(all_api_removals)} public symbol(s): {symbol_preview}.",
                files=tuple(sorted({r.path for r in all_api_removals})),
            )
        )

    positive_deltas = [c for c in all_complexity_deltas if c.delta > 0]
    total_complexity_delta = sum(c.delta for c in positive_deltas)
    max_func_spike = max((c.max_function_delta for c in positive_deltas), default=0)
    if (
        total_complexity_delta >= cfg.complexity_delta_threshold
        or max_func_spike >= cfg.complexity_function_spike_threshold
    ):
        base_pts = 6
        delta_pts = max(0, total_complexity_delta - cfg.complexity_delta_threshold) * 2
        spike_pts = max(0, max_func_spike - cfg.complexity_function_spike_threshold + 1) * 2
        points = min(cfg.complexity_max_points, base_pts + delta_pts + spike_pts)
        hotspot_list: list[str] = []
        for comp in positive_deltas:
            if comp.hotspots:
                hotspot_list.extend(f"{comp.path}: {h}" for h in comp.hotspots)
            else:
                hotspot_list.append(f"{comp.path} (+{comp.delta})")
        findings.append(
            RiskFinding(
                rule_id="COMPLEXITY-SPIKE",
                category="complexity",
                severity=_severity_for_points(points),
                points=points,
                title="Python cyclomatic complexity spike",
                detail=(
                    f"Net complexity delta +{total_complexity_delta} across "
                    f"{len(positive_deltas)} Python file(s) "
                    f"(max single-function/hunk delta +{max_func_spike}). "
                    f"Hotspots: {', '.join(hotspot_list[:4])}."
                ),
                files=tuple(c.path for c in positive_deltas),
            )
        )

    # Sort findings deterministically by points descending, then rule_id ascending.
    findings.sort(key=lambda item: (-item.points, item.rule_id))

    raw_score = sum(item.points for item in findings)
    score = max(0, min(100, raw_score))
    level = classify_risk_level(score)
    passed = score <= cfg.max_risk

    summary = RiskSummary(
        files_changed=len(active_files),
        additions=additions,
        deletions=deletions,
        packages_touched=tuple(packages),
        source_files_changed=len(source_files),
        test_files_changed=len(test_files),
        sensitive_files=tuple(sorted(sensitive_file_set)),
        api_removals=tuple(all_api_removals),
        complexity_deltas=tuple(all_complexity_deltas),
    )

    return RiskReport(
        score=score,
        level=level,
        threshold=cfg.max_risk,
        passed=passed,
        findings=tuple(findings),
        summary=summary,
    )


def analyze_diff(
    diff_text: str,
    *,
    config: RiskConfig | None = None,
    strict: bool = False,
    file_content_loader: FileContentLoader | None = None,
) -> RiskReport:
    """Parse unified diff text and return a complete RiskReport."""
    parsed = parse_unified_diff(diff_text, strict=strict)
    return score_file_diffs(parsed, config=config, file_content_loader=file_content_loader)
