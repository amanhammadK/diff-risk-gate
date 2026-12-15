"""Tests for unified diff parsing."""

from __future__ import annotations

import pytest

from diff_risk_gate.models import DiffParseError
from diff_risk_gate.parser import parse_unified_diff

SAMPLE_GIT_DIFF = """\
diff --git a/src/app/auth.py b/src/app/auth.py
index 1111111..2222222 100644
--- a/src/app/auth.py
+++ b/src/app/auth.py
@@ -10,4 +10,6 @@ def verify_token(token: str) -> bool:
     if not token:
         return False
-    return token == "dev"
+    if token.startswith("Bearer "):
+        token = token[7:]
+    return len(token) > 16
diff --git a/docs/old.md b/docs/new.md
similarity index 100%
rename from docs/old.md
rename to docs/new.md
diff --git a/assets/logo.png b/assets/logo.png
new file mode 100644
Binary files /dev/null and b/assets/logo.png differ
"""


def test_parse_git_diff_multi_file_rename_and_binary() -> None:
    files = parse_unified_diff(SAMPLE_GIT_DIFF)
    assert len(files) == 3

    auth_file = files[0]
    assert auth_file.path == "src/app/auth.py"
    assert auth_file.status == "modified"
    assert auth_file.additions == 3
    assert auth_file.deletions == 1
    assert auth_file.hunks[0].header == "def verify_token(token: str) -> bool:"
    assert auth_file.hunks[0].removed_lines == ((12, '    return token == "dev"'),)
    assert auth_file.hunks[0].added_lines[0] == (12, '    if token.startswith("Bearer "):')

    renamed = files[1]
    assert renamed.status == "renamed"
    assert renamed.old_path == "docs/old.md"
    assert renamed.new_path == "docs/new.md"

    binary = files[2]
    assert binary.is_binary is True
    assert binary.path == "assets/logo.png"


def test_parse_plain_unified_diff_without_git_header() -> None:
    plain = """\
--- a/utils.py\t2026-01-01 00:00:00
+++ b/utils.py\t2026-01-02 00:00:00
@@ -1,2 +1,3 @@
 def add(a, b):
-    return a + b
+    if a < 0:
+        return b
+    return a + b
"""
    files = parse_unified_diff(plain, strict=True)
    assert len(files) == 1
    assert files[0].path == "utils.py"
    assert files[0].additions == 3
    assert files[0].deletions == 1


def test_parse_quoted_paths_with_spaces_and_new_deleted_files() -> None:
    diff_text = """\
diff --git "a/dir with spaces/file one.py" "b/dir with spaces/file one.py"
new file mode 100644
--- /dev/null
+++ "b/dir with spaces/file one.py"
@@ -0,0 +1,2 @@
+def greet():
+    return "hi"
diff --git a/obsolete.py b/obsolete.py
deleted file mode 100644
--- a/obsolete.py
+++ /dev/null
@@ -1,2 +0,0 @@
-def legacy():
-    return 1
"""
    files = parse_unified_diff(diff_text, strict=True)
    assert len(files) == 2
    assert files[0].status == "added"
    assert files[0].path == "dir with spaces/file one.py"
    assert files[0].old_path is None
    assert files[1].status == "deleted"
    assert files[1].path == "obsolete.py"
    assert files[1].new_path is None


def test_parse_empty_and_strict_malformed_inputs() -> None:
    assert parse_unified_diff("") == []
    assert parse_unified_diff("   \n\t  ") == []

    # Non-strict mode tolerates non-diff text safely.
    assert parse_unified_diff("just some commit message text") == []

    # Strict mode rejects non-diff text and malformed hunks.
    with pytest.raises(DiffParseError):
        parse_unified_diff("not a unified diff", strict=True)

    malformed_hunk = """\
diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ bad hunk header @@
+x = 1
"""
    with pytest.raises(DiffParseError):
        parse_unified_diff(malformed_hunk, strict=True)
