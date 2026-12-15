"""Formatters for Markdown PR review summaries, terminal text, and JSON output."""

from __future__ import annotations

import json

from diff_risk_gate.models import RiskReport


def render_json(report: RiskReport, *, indent: int = 2) -> str:
    """Serialize a RiskReport as deterministic JSON."""
    return json.dumps(report.to_dict(), indent=indent, sort_keys=False)


def render_text(report: RiskReport) -> str:
    """Render a concise terminal-friendly summary of the PR risk assessment."""
    verdict = "PASS" if report.passed else "BLOCK"
    s = report.summary
    lines = [
        f"PR Risk Score: {report.score}/100 ({report.level.upper()}) | "
        f"Threshold: {report.threshold} | Gate: {verdict}",
        f"Diff Stats: {s.files_changed} file(s), +{s.additions}/-{s.deletions} LOC, "
        f"{len(s.packages_touched)} package(s), "
        f"{s.source_files_changed} source / {s.test_files_changed} test file(s)",
    ]

    if not report.findings:
        lines.append("Findings: none (no risk triggers fired).")
        return "\n".join(lines)

    lines.append("")
    lines.append("Itemized Risk Reasons:")
    for finding in report.findings:
        lines.append(
            f"  [+{finding.points:>2}] {finding.rule_id:<17} "
            f"({finding.severity.upper():<8}) {finding.title}"
        )
        lines.append(f"        {finding.detail}")
        if finding.files:
            preview = ", ".join(finding.files[:4])
            if len(finding.files) > 4:
                preview += f", +{len(finding.files) - 4} more"
            lines.append(f"        Files: {preview}")

    return "\n".join(lines)


def render_markdown(report: RiskReport) -> str:
    """Render a GitHub-ready Markdown PR review summary."""
    verdict = "PASS" if report.passed else "FAIL (Gate Blocked)"
    s = report.summary
    lines = [
        "## PR Risk Gate Summary",
        "",
        f"**Risk Score:** `{report.score}/100` (`{report.level.upper()}`) | "
        f"**Threshold:** `{report.threshold}` | **Gate:** `{verdict}`",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Files changed | {s.files_changed} |",
        f"| Lines changed | +{s.additions} / -{s.deletions} ({s.additions + s.deletions} total) |",
        f"| Packages touched | {len(s.packages_touched)} |",
        f"| Source / Test files | {s.source_files_changed} / {s.test_files_changed} |",
        f"| Sensitive files | {len(s.sensitive_files)} |",
        f"| Public API removals | {len(s.api_removals)} |",
        "",
    ]

    if not report.findings:
        lines.append("No risk triggers fired for this diff.")
        return "\n".join(lines)

    lines.extend(
        [
            "### Risk Breakdown",
            "",
            "| Rule | Severity | Points | Reason |",
            "| --- | --- | ---: | --- |",
        ]
    )
    for finding in report.findings:
        detail_escaped = finding.detail.replace("|", "\\|")
        lines.append(
            f"| `{finding.rule_id}` | {finding.severity.upper()} | +{finding.points} | "
            f"**{finding.title}**: {detail_escaped} |"
        )

    if s.api_removals:
        lines.extend(["", "### Public API Removals", ""])
        for removal in s.api_removals:
            lines.append(
                f"- `{removal.symbol}` ({removal.kind}) in `{removal.path}:{removal.line}`"
            )

    positive_complexity = [c for c in s.complexity_deltas if c.delta > 0]
    if positive_complexity:
        lines.extend(["", "### Python Complexity Deltas", ""])
        for comp in positive_complexity:
            hotspots = f" - hotspots: {', '.join(comp.hotspots)}" if comp.hotspots else ""
            lines.append(
                f"- `{comp.path}`: `+{comp.delta}` "
                f"({comp.before_complexity} -> {comp.after_complexity}, "
                f"mode: {comp.mode}){hotspots}"
            )

    return "\n".join(lines)
