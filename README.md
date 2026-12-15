# diff-risk-gate

Deterministic pull-request risk scorer and merge-gate CLI. Parses unified git diffs (from `git diff`, patch files, or stdin) and computes a reproducible 0-100 risk score with itemized reasons, Markdown PR review summaries, and CI exit-code gating.

Zero third-party runtime dependencies. Pure Python 3.10+ standard library.

## What It Measures

1. **Blast Radius (LOC and Scatter):** Total lines added/removed and cross-package/file fan-out.
2. **Missing Test Coverage:** Modified or added source files without corresponding test updates (doc-only changes are ignored).
3. **High-Sensitivity Paths:** Built-in matchers for `auth`, `migrations`, `ci_workflows`, `lockfiles`, `crypto`, and `iam` (plus custom JSON rules).
4. **Public API Removals:** Newly removed public functions, classes, methods, and module exports across Python (AST or diff), JS/TS, Go, and Rust.
5. **Python Cyclomatic Complexity Deltas:** McCabe decision-point deltas via full Python `ast` snapshots when inspecting a git repository, or `ast`/`tokenize` hunk analysis when scoring raw patches or stdin.
6. **Merge Gate & Reporting:** Deterministic `text`, `markdown`, and `json` outputs with clear CI exit codes (`0` pass, `2` risk gate blocked, `1` input/config/git error).

## Architecture

```text
  git diff / --diff-file / --stdin
                 |
                 v
     +-----------------------+
     |  Unified Diff Parser  |  (hunks, line numbers, renames, binaries)
     +-----------------------+
                 |
                 v
     +-----------------------+     +---------------------------------+
     |   Rule & AST Engine   |<----| Optional git file snapshots     |
     | - Blast radius/scatter|     | (exact Python AST complexity    |
     | - Missing tests       |     |  and public symbol diffs)       |
     | - Sensitivity rules   |     +---------------------------------+
     | - Public API removals |
     | - Complexity deltas   |
     +-----------------------+
                 |
                 v
     +-----------------------+
     | Deterministic Scorer  |  (0-100 score, LOW/MEDIUM/HIGH/CRITICAL)
     +-----------------------+
                 |
                 v
     +-----------------------+
     |  Reporter & Exit Gate |  (text / markdown / json -> exit 0|2|1)
     +-----------------------+
```

## Installation

```bash
pip install git+https://github.com/amanhammadK/diff-risk-gate.git
```

Or run directly from source:

```bash
git clone https://github.com/amanhammadK/diff-risk-gate.git
cd diff-risk-gate
pip install -e .
```

## Quick Start

Score a branch diff against `main` in a git repository:

```bash
diff-risk-gate score --base origin/main --head HEAD
```

Enforce a CI merge gate and write a Markdown summary for a PR comment:

```bash
diff-risk-gate gate --base origin/main --head HEAD --max-risk 65 --format markdown --output pr-risk.md
```

Pipe a diff via stdin:

```bash
git diff origin/main...HEAD | diff-risk-gate gate --stdin --max-risk 60 --format text
```

### Sample Output (`text`)

```text
PR Risk Score: 64/100 (HIGH) | Threshold: 55 | Gate: BLOCK
Diff Stats: 2 file(s), +13/-2 LOC, 2 package(s), 2 source / 0 test file(s)

Itemized Risk Reasons:
  [+18] COMPLEXITY-SPIKE  (HIGH    ) Python cyclomatic complexity spike
        Net complexity delta +7 across 1 Python file(s) (max single-function/hunk delta +7). Hotspots: src/auth/oauth.py: L1 (+7).
        Files: src/auth/oauth.py
  [+18] SENS-AUTH         (HIGH    ) Sensitive path touched (auth)
        Authentication, authorization, session, or access-control code touched. Matched 1 file(s).
        Files: src/auth/oauth.py
  [+18] SENS-MIGRATION    (HIGH    ) Sensitive path touched (migrations)
        Database schema or migration files modified. Matched 1 file(s).
        Files: migrations/0099_drop_index.sql
  [+10] API-REMOVAL       (MEDIUM  ) Public API symbol(s) removed
        Removed 1 public symbol(s): validate_oauth_state (src/auth/oauth.py:1).
        Files: src/auth/oauth.py
```

### Sample Output (`markdown`)

```markdown
## PR Risk Gate Summary

**Risk Score:** `64/100` (`HIGH`) | **Threshold:** `55` | **Gate:** `FAIL (Gate Blocked)`

| Metric | Value |
| --- | --- |
| Files changed | 2 |
| Lines changed | +13 / -2 (15 total) |
| Packages touched | 2 |
| Source / Test files | 2 / 0 |
| Sensitive files | 2 |
| Public API removals | 1 |
```

## CLI Reference

| Subcommand | Purpose | Key Flags |
| --- | --- | --- |
| `score` | Score a diff and emit a report (exits `0` unless `--fail-on-risk` is set). | `--diff-file`, `--stdin`, `--repo`, `--base`, `--head`, `--staged`, `--max-risk`, `--fail-on-risk`, `--format text\|markdown\|json`, `--output`, `--config`, `--no-git-ast`, `--strict` |
| `gate` | CI merge gate mode (exits `0` if score <= `--max-risk`, `2` if blocked, `1` on error). | Same input, scoring, and formatting flags as `score` |
| `rules` | Display built-in sensitivity rules and active scoring thresholds. | `--config`, `--format text\|json` |
| `init-config` | Generate a starter `.diff-risk-gate.json` config file. | `--output`, `--force` |

### Exit Codes

| Code | Meaning |
| ---: | --- |
| `0` | Success (or risk score is within `--max-risk` threshold). |
| `1` | Input, config, parse (`--strict`), or `git` command error. |
| `2` | Risk gate blocked (`score > --max-risk`). |

## Custom Configuration

Generate a starter configuration file:

```bash
diff-risk-gate init-config --output .diff-risk-gate.json
```

You can adjust thresholds, ignore generated files with glob patterns (`ignored_paths`), or add repository-specific `extra_sensitivity_rules`:

```json
{
  "max_risk": 60,
  "ignored_paths": ["generated/*", "docs/snapshots/*"],
  "extra_sensitivity_rules": [
    {
      "rule_id": "SENS-PAYMENTS",
      "category": "payments",
      "weight": 22,
      "max_points": 30,
      "patterns": ["(^|/)billing/ledger\\.py$"],
      "description": "Core payment ledger modified."
    }
  ]
}
```

## GitHub Actions Integration

```yaml
- name: Run PR Risk Gate
  run: |
    pip install git+https://github.com/amanhammadK/diff-risk-gate.git
    diff-risk-gate gate \
      --base "origin/${{ github.base_ref }}" \
      --head HEAD \
      --max-risk 70 \
      --format markdown \
      --output pr-risk-summary.md
```

## Development

```bash
ruff format --check src tests
ruff check src tests
pytest -q
python -m diff_risk_gate --help
```

## License

MIT License. See [LICENSE](LICENSE).
