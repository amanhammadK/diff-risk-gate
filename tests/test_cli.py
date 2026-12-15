"""End-to-end tests for the CLI, reporters, exit codes, and live git integration."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

from diff_risk_gate.cli import main

HIGH_RISK_DIFF = """\
diff --git a/src/auth/oauth.py b/src/auth/oauth.py
--- a/src/auth/oauth.py
+++ b/src/auth/oauth.py
@@ -1,6 +1,18 @@
-def validate_oauth_state(state):
-    return bool(state)
+def validate_oauth_state_v2(state, nonce, issuer):
+    if not state or not nonce:
+        return False
+    for item in issuer:
+        if item == "corp" and len(state) > 10:
+            return True
+        elif item == "partner" or len(nonce) > 12:
+            return True
+    return False
diff --git a/migrations/0099_drop_index.sql b/migrations/0099_drop_index.sql
new file mode 100644
--- /dev/null
+++ b/migrations/0099_drop_index.sql
@@ -0,0 +1,4 @@
+DROP INDEX idx_users_email;
+ALTER TABLE users ADD COLUMN sso_id TEXT;
+UPDATE users SET sso_id = '' WHERE sso_id IS NULL;
+ALTER TABLE users ALTER COLUMN sso_id SET NOT NULL;
"""


def test_cli_gate_exits_2_on_high_risk_and_renders_markdown(tmp_path: Path) -> None:
    patch = tmp_path / "pr.patch"
    patch.write_text(HIGH_RISK_DIFF, encoding="utf-8")
    out_md = tmp_path / "summary.md"

    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(
        [
            "gate",
            "--diff-file",
            str(patch),
            "--max-risk",
            "40",
            "--format",
            "markdown",
            "--output",
            str(out_md),
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 2
    assert stderr.getvalue() == ""
    content = out_md.read_text(encoding="utf-8")
    assert "## PR Risk Gate Summary" in content
    assert "FAIL (Gate Blocked)" in content
    assert "`SENS-AUTH`" in content
    assert "`SENS-MIGRATION`" in content
    assert "### Public API Removals" in content


def test_cli_score_stdin_json_output_and_exit_zero() -> None:
    stdin = io.StringIO(HIGH_RISK_DIFF)
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(["score", "--stdin", "--format", "json"], stdin=stdin, stdout=stdout, stderr=stderr)
    assert code == 0
    payload = json.loads(stdout.getvalue())
    assert 0 <= payload["score"] <= 100
    assert payload["summary"]["files_changed"] == 2
    assert len(payload["findings"]) >= 3


def test_cli_score_fail_on_risk_and_error_exit_codes(tmp_path: Path) -> None:
    stdin = io.StringIO(HIGH_RISK_DIFF)
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(
        ["score", "--stdin", "--max-risk", "30", "--fail-on-risk"],
        stdin=stdin,
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 2
    assert "Gate: BLOCK" in stdout.getvalue()

    # Missing file -> exit code 1
    err_buf = io.StringIO()
    code_err = main(
        ["gate", "--diff-file", str(tmp_path / "nope.patch")],
        stdout=io.StringIO(),
        stderr=err_buf,
    )
    assert code_err == 1
    assert "error:" in err_buf.getvalue()

    # Invalid max-risk -> exit code 1
    err_buf2 = io.StringIO()
    code_err2 = main(
        ["score", "--stdin", "--max-risk", "150"],
        stdin=io.StringIO(""),
        stdout=io.StringIO(),
        stderr=err_buf2,
    )
    assert code_err2 == 1


def test_cli_rules_and_init_config(tmp_path: Path) -> None:
    out_rules = io.StringIO()
    assert main(["rules", "--format", "json"], stdout=out_rules, stderr=io.StringIO()) == 0
    rules_payload = json.loads(out_rules.getvalue())
    assert len(rules_payload["sensitivity_rules"]) == 6

    cfg_target = tmp_path / ".diff-risk-gate.json"
    assert (
        main(
            ["init-config", "--output", str(cfg_target)],
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 0
    )
    assert cfg_target.is_file()
    loaded = json.loads(cfg_target.read_text(encoding="utf-8"))
    assert loaded["max_risk"] == 70

    # Refuses overwrite without --force
    assert (
        main(
            ["init-config", "--output", str(cfg_target)],
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 1
    )


def test_cli_live_git_repo_ast_mode(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", *args],
            cwd=str(repo),
            check=True,
            capture_output=True,
            text=True,
        )

    git("init")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.com")

    mod = repo / "src" / "core.py"
    mod.parent.mkdir(parents=True)
    mod.write_text(
        "def public_keep(x):\n    return x\n\ndef public_removed(y):\n    return y + 1\n",
        encoding="utf-8",
    )
    git("add", ".")
    git("commit", "-m", "initial")

    # Modify working tree: remove public_removed and add complex branching to public_keep
    mod.write_text(
        "def public_keep(x, a, b, c):\n"
        "    if x > 0 and a:\n"
        "        for i in range(x):\n"
        "            if i == b or i == c:\n"
        "                return i\n"
        "    elif b and c:\n"
        "        return -1\n"
        "    return 0\n",
        encoding="utf-8",
    )

    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(
        ["score", "--repo", str(repo), "--format", "json"],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    payload = json.loads(stdout.getvalue())
    assert payload["summary"]["api_removals"][0]["symbol"] == "public_removed"
    assert payload["summary"]["complexity_deltas"][0]["mode"] == "ast"
    assert payload["summary"]["complexity_deltas"][0]["delta"] >= 5
