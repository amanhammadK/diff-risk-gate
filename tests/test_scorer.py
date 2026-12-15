"""Tests for the PR risk scoring engine, sensitivity rules, and config loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from diff_risk_gate.models import ConfigError, RiskConfig
from diff_risk_gate.rules import load_config
from diff_risk_gate.scorer import analyze_diff


def _make_added_file_diff(path: str, line_count: int) -> str:
    body = "\n".join(f"+line_{i} = {i}" for i in range(line_count))
    return (
        f"diff --git a/{path} b/{path}\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/{path}\n"
        f"@@ -0,0 +1,{line_count} @@\n"
        f"{body}\n"
    )


def test_doc_only_diff_scores_zero_and_passes() -> None:
    diff_text = """\
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1,2 +1,5 @@
 # Project
+Updated installation notes.
+Added examples.
+Clarified flags.
"""
    report = analyze_diff(diff_text)
    assert report.score == 0
    assert report.level == "low"
    assert report.passed is True
    assert report.findings == ()


def test_source_changes_without_tests_triggers_missing_test_finding() -> None:
    diff_text = _make_added_file_diff("src/billing/invoice.py", 40)
    report = analyze_diff(diff_text)
    rule_ids = {f.rule_id for f in report.findings}
    assert "TEST-MISSING" in rule_ids
    assert report.summary.source_files_changed == 1
    assert report.summary.test_files_changed == 0


def test_source_changes_with_matching_test_clears_missing_test_penalty() -> None:
    diff_text = _make_added_file_diff("src/billing/invoice.py", 40) + _make_added_file_diff(
        "tests/test_invoice.py", 30
    )
    report = analyze_diff(diff_text)
    rule_ids = {f.rule_id for f in report.findings}
    assert "TEST-MISSING" not in rule_ids
    assert report.summary.source_files_changed == 1
    assert report.summary.test_files_changed == 1


def test_high_sensitivity_paths_trigger_expected_categories() -> None:
    diff_text = (
        _make_added_file_diff("src/auth/jwt_validator.py", 10)
        + _make_added_file_diff("migrations/0042_add_tokens.sql", 10)
        + _make_added_file_diff(".github/workflows/deploy.yml", 10)
        + _make_added_file_diff("poetry.lock", 10)
        + _make_added_file_diff("src/crypto/kms_signer.py", 10)
        + _make_added_file_diff("infra/iam/roles.tf", 10)
    )
    report = analyze_diff(diff_text)
    rule_ids = {f.rule_id for f in report.findings}
    assert {
        "SENS-AUTH",
        "SENS-MIGRATION",
        "SENS-CI",
        "SENS-LOCKFILE",
        "SENS-CRYPTO",
        "SENS-IAM",
    }.issubset(rule_ids)
    assert report.score == 100
    assert report.level == "critical"
    assert report.passed is False


def test_blast_radius_loc_and_package_scatter() -> None:
    diff_text = "".join(
        [
            _make_added_file_diff("src/alpha/a.py", 80),
            _make_added_file_diff("src/beta/b.py", 80),
            _make_added_file_diff("src/gamma/c.py", 80),
            _make_added_file_diff("src/delta/d.py", 80),
            _make_added_file_diff("tests/test_all.py", 20),
        ]
    )
    report = analyze_diff(diff_text)
    rule_ids = {f.rule_id for f in report.findings}
    assert "BLAST-LOC" in rule_ids
    assert "BLAST-SCATTER" in rule_ids
    assert len(report.summary.packages_touched) >= 4


def test_combined_api_removal_and_complexity_spike_blocks_gate() -> None:
    diff_text = """\
diff --git a/src/core/auth_engine.py b/src/core/auth_engine.py
--- a/src/core/auth_engine.py
+++ b/src/core/auth_engine.py
@@ -1,10 +1,22 @@
-def legacy_authenticate(user):
-    return bool(user)
-
-def verify_claims(claims):
-    return "sub" in claims
+def authenticate_v2(user, claims, scopes, region):
+    if not user or not claims:
+        return False
+    for scope in scopes:
+        if scope == "admin" and region == "us":
+            return True
+        elif scope == "write" or scope == "delete":
+            if claims.get("mfa") and not claims.get("revoked"):
+                return True
+    return False
"""
    report = analyze_diff(diff_text, config=RiskConfig(max_risk=50))
    rule_ids = {f.rule_id for f in report.findings}
    assert "SENS-AUTH" in rule_ids
    assert "API-REMOVAL" in rule_ids
    assert "COMPLEXITY-SPIKE" in rule_ids
    assert report.score > 50
    assert report.passed is False


def test_custom_config_ignored_paths_and_extra_rules(tmp_path: Path) -> None:
    cfg_path = tmp_path / ".diff-risk-gate.json"
    cfg_data = {
        "max_risk": 40,
        "ignored_paths": ["generated/*"],
        "extra_sensitivity_rules": [
            {
                "rule_id": "SENS-PAYMENTS",
                "category": "payments",
                "weight": 22,
                "max_points": 30,
                "patterns": ["(^|/)billing/ledger\\.py$"],
                "description": "Core payment ledger touched.",
            }
        ],
    }
    cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")
    cfg = load_config(cfg_path)

    diff_text = _make_added_file_diff("generated/proto_pb2.py", 300) + _make_added_file_diff(
        "src/billing/ledger.py", 5
    )
    report = analyze_diff(diff_text, config=cfg)
    assert report.summary.files_changed == 1
    assert any(f.rule_id == "SENS-PAYMENTS" for f in report.findings)


def test_load_config_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{invalid", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(bad_json)

    bad_type = tmp_path / "bad_type.json"
    bad_type.write_text(json.dumps({"max_risk": "high"}), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(bad_type)
