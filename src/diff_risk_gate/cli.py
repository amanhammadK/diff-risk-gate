"""Command-line interface for diff-risk-gate."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from diff_risk_gate import __version__
from diff_risk_gate.git_utils import GitError, get_git_diff, load_python_file_snapshots
from diff_risk_gate.models import ConfigError, DiffParseError, FileDiff, RiskConfig
from diff_risk_gate.reporter import render_json, render_markdown, render_text
from diff_risk_gate.rules import DEFAULT_SENSITIVITY_RULES, load_config
from diff_risk_gate.scorer import FileContentLoader, analyze_diff


def _add_diff_source_args(parser: argparse.ArgumentParser) -> None:
    source = parser.add_argument_group("diff input source")
    source.add_argument(
        "--diff-file",
        type=Path,
        default=None,
        help="Path to a unified diff or patch file.",
    )
    source.add_argument(
        "--stdin",
        action="store_true",
        help="Read unified diff text from standard input.",
    )
    source.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Git repository directory when running git diff (default: current directory).",
    )
    source.add_argument(
        "--base",
        default=None,
        help="Base git ref (branch, tag, or commit) for git diff.",
    )
    source.add_argument(
        "--head",
        default=None,
        help="Head git ref for three-dot git diff (base...head).",
    )
    source.add_argument(
        "--staged",
        action="store_true",
        help="Analyze staged changes (git diff --cached).",
    )
    source.add_argument(
        "--no-git-ast",
        action="store_true",
        help="Disable git file-snapshot loading and compute Python complexity purely from hunks.",
    )
    source.add_argument(
        "--strict",
        action="store_true",
        help="Fail with exit code 1 if non-empty input contains malformed or missing diff headers.",
    )


def _add_scoring_and_output_args(parser: argparse.ArgumentParser, *, default_max_risk: int) -> None:
    scoring = parser.add_argument_group("scoring and output")
    scoring.add_argument(
        "--max-risk",
        type=int,
        default=None,
        help=f"Maximum allowed risk score 0-100 (default: config value or {default_max_risk}).",
    )
    scoring.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a JSON configuration file overriding weights, thresholds, or custom rules.",
    )
    scoring.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output format (default: text).",
    )
    scoring.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write formatted report to a file instead of stdout.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="diff-risk-gate",
        description=(
            "Deterministic pull-request risk scorer and merge-gate CLI analyzing unified diffs "
            "for blast radius, missing tests, sensitive paths, API removals, and Python "
            "complexity spikes."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # `score` subcommand
    score_parser = subparsers.add_parser(
        "score",
        help="Score a unified diff and print a detailed risk report.",
    )
    _add_diff_source_args(score_parser)
    _add_scoring_and_output_args(score_parser, default_max_risk=70)
    score_parser.add_argument(
        "--fail-on-risk",
        action="store_true",
        help="Exit with code 2 when the computed risk score exceeds --max-risk.",
    )

    # `gate` subcommand
    gate_parser = subparsers.add_parser(
        "gate",
        help="Run as a CI merge gate (exits 0 on pass, 2 on risk block, 1 on error).",
    )
    _add_diff_source_args(gate_parser)
    _add_scoring_and_output_args(gate_parser, default_max_risk=70)

    # `rules` subcommand
    rules_parser = subparsers.add_parser(
        "rules",
        help="List built-in sensitivity rules and active scoring thresholds.",
    )
    rules_parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional JSON configuration file to include custom rules and thresholds.",
    )
    rules_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    # `init-config` subcommand
    init_parser = subparsers.add_parser(
        "init-config",
        help="Generate a starter JSON configuration file with default weights and thresholds.",
    )
    init_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write starter config to a file instead of stdout.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite --output if it already exists.",
    )

    return parser


def _resolve_config(config_path: Path | None, max_risk_override: int | None) -> RiskConfig:
    cfg = load_config(config_path) if config_path is not None else RiskConfig()
    if max_risk_override is not None:
        if not 0 <= max_risk_override <= 100:
            raise ConfigError("--max-risk must be an integer between 0 and 100.")
        cfg = dataclasses.replace(cfg, max_risk=max_risk_override)
    return cfg


def _load_diff_input(
    args: argparse.Namespace,
    stdin_stream: TextIO,
) -> tuple[str, FileContentLoader | None]:
    if args.diff_file is not None and args.stdin:
        raise ValueError("Specify either --diff-file or --stdin, not both.")

    if args.diff_file is not None:
        if not args.diff_file.is_file():
            raise FileNotFoundError(f"Diff file not found: {args.diff_file}")
        return args.diff_file.read_text(encoding="utf-8", errors="replace"), None

    if args.stdin:
        return stdin_stream.read(), None

    diff_text = get_git_diff(
        args.repo,
        base_ref=args.base,
        head_ref=args.head,
        staged=args.staged,
    )
    if args.no_git_ast:
        return diff_text, None

    repo_root = args.repo
    base_ref = args.base
    head_ref = args.head
    staged = args.staged

    def _loader(fdiff: FileDiff) -> tuple[str | None, str | None]:
        return load_python_file_snapshots(
            repo_root,
            fdiff.old_path,
            fdiff.new_path,
            base_ref=base_ref,
            head_ref=head_ref,
            staged=staged,
        )

    return diff_text, _loader


def _handle_score_or_gate(
    args: argparse.Namespace,
    *,
    enforce_gate: bool,
    stdin_stream: TextIO,
    stdout_stream: TextIO,
) -> int:
    cfg = _resolve_config(args.config, args.max_risk)
    diff_text, loader = _load_diff_input(args, stdin_stream)
    report = analyze_diff(
        diff_text,
        config=cfg,
        strict=args.strict,
        file_content_loader=loader,
    )

    if args.format == "markdown":
        rendered = render_markdown(report)
    elif args.format == "json":
        rendered = render_json(report)
    else:
        rendered = render_text(report)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        stdout_stream.write(rendered + "\n")

    if enforce_gate and not report.passed:
        return 2
    return 0


def _handle_rules(args: argparse.Namespace, stdout_stream: TextIO) -> int:
    cfg = _resolve_config(args.config, None)
    all_rules = DEFAULT_SENSITIVITY_RULES + cfg.extra_sensitivity_rules
    if args.format == "json":
        payload = {
            "config": cfg.to_dict(),
            "sensitivity_rules": [dataclasses.asdict(r) for r in all_rules],
        }
        stdout_stream.write(json.dumps(payload, indent=2) + "\n")
        return 0

    lines = [
        "Scoring Thresholds:",
        f"  max_risk: {cfg.max_risk}",
        f"  loc thresholds (medium/high/critical): "
        f"{cfg.loc_medium_threshold}/{cfg.loc_high_threshold}/{cfg.loc_critical_threshold}",
        f"  scatter thresholds (packages/files): "
        f"{cfg.scatter_package_threshold}/{cfg.scatter_file_threshold}",
        f"  missing_tests_min_source_loc: {cfg.missing_tests_min_source_loc} "
        f"(weight: {cfg.missing_tests_weight})",
        f"  api_removal_weight: {cfg.api_removal_weight} (max: {cfg.api_removal_max_points})",
        f"  complexity_delta_threshold: {cfg.complexity_delta_threshold} "
        f"(max: {cfg.complexity_max_points})",
        "",
        "Sensitivity Rules:",
    ]
    for rule in all_rules:
        lines.append(
            f"  {rule.rule_id:<16} [{rule.category:<12}] "
            f"weight={rule.weight:<2} max={rule.max_points:<2} - {rule.description}"
        )
    stdout_stream.write("\n".join(lines) + "\n")
    return 0


def _handle_init_config(args: argparse.Namespace, stdout_stream: TextIO) -> int:
    starter = RiskConfig().to_dict()
    rendered = json.dumps(starter, indent=2) + "\n"
    if args.output is not None:
        if args.output.exists() and not args.force:
            raise FileExistsError(
                f"Config file already exists: {args.output} (pass --force to overwrite)."
            )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        stdout_stream.write(rendered)
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entrypoint returning process exit code (0=pass, 1=error, 2=risk gate blocked)."""
    stdin_stream = stdin if stdin is not None else sys.stdin
    stdout_stream = stdout if stdout is not None else sys.stdout
    stderr_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "score":
            return _handle_score_or_gate(
                args,
                enforce_gate=bool(args.fail_on_risk),
                stdin_stream=stdin_stream,
                stdout_stream=stdout_stream,
            )
        if args.command == "gate":
            return _handle_score_or_gate(
                args,
                enforce_gate=True,
                stdin_stream=stdin_stream,
                stdout_stream=stdout_stream,
            )
        if args.command == "rules":
            return _handle_rules(args, stdout_stream)
        if args.command == "init-config":
            return _handle_init_config(args, stdout_stream)
    except (
        ConfigError,
        DiffParseError,
        GitError,
        FileNotFoundError,
        FileExistsError,
        ValueError,
    ) as exc:
        stderr_stream.write(f"error: {exc}\n")
        return 1

    return 1
