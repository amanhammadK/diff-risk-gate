"""Tests for Python AST complexity delta and public API removal detection."""

from __future__ import annotations

from diff_risk_gate.complexity import (
    analyze_python_complexity_delta,
    compute_python_complexity,
    detect_public_api_removals,
)
from diff_risk_gate.parser import parse_unified_diff


def test_compute_python_complexity_counts_branches_and_booleans() -> None:
    source = """\
def evaluate(items, flag):
    total = 0
    for item in items:
        if item > 0 and flag or item == -1:
            total += item
    return [x for x in items if x > 0]
"""
    total, funcs = compute_python_complexity(source)
    # for (+1), if (+1), boolop and (+1), boolop or (+1), comprehension if (+1) = 5 decisions
    assert total == 5
    assert funcs["evaluate"] == 6


def test_complexity_delta_ast_mode_detects_hotspot_function() -> None:
    before = """\
def route(kind):
    if kind == "a":
        return 1
    return 0
"""
    after = """\
def route(kind, role, active):
    if kind == "a":
        if role == "admin" and active:
            return 10
        elif role == "ops":
            return 5
        return 1
    for i in range(3):
        if i == 2 or not active:
            return i
    return 0
"""
    diff_text = """\
diff --git a/src/router.py b/src/router.py
--- a/src/router.py
+++ b/src/router.py
@@ -1,4 +1,11 @@
-def route(kind):
+def route(kind, role, active):
     if kind == "a":
         return 1
     return 0
"""
    fdiff = parse_unified_diff(diff_text)[0]
    delta = analyze_python_complexity_delta(fdiff, before_source=before, after_source=after)
    assert delta is not None
    assert delta.mode == "ast"
    assert delta.delta >= 5
    assert delta.max_function_delta >= 5
    assert any("route" in h for h in delta.hotspots)


def test_complexity_delta_diff_only_ignores_comments_and_strings() -> None:
    diff_text = """\
diff --git a/src/engine.py b/src/engine.py
--- a/src/engine.py
+++ b/src/engine.py
@@ -10,2 +10,12 @@ def check(data):
-    return True
+    # if for while and or inside a comment should not count
+    msg = "if while for and or inside a string should not count"
+    if data and len(data) > 1:
+        for x in data:
+            if x > 0 or x == -1:
+                return msg
+    return ""
"""
    fdiff = parse_unified_diff(diff_text)[0]
    delta = analyze_python_complexity_delta(fdiff)
    assert delta is not None
    assert delta.mode == "diff"
    # Real decisions: if, and, for, if, or => 5
    assert delta.delta == 5


def test_detect_public_api_removals_python_and_js() -> None:
    py_diff = """\
diff --git a/src/sdk/client.py b/src/sdk/client.py
--- a/src/sdk/client.py
+++ b/src/sdk/client.py
@@ -1,12 +1,6 @@
-def _private_helper():
-    return 0
-
-def fetch_user(user_id):
-    return user_id
-
-def update_user(user_id):
-    return user_id
+def update_user(user_id, strict=True):
+    return user_id
 
-class LegacyClient:
-    pass
"""
    fdiff_py = parse_unified_diff(py_diff)[0]
    removals_py = detect_public_api_removals(fdiff_py)
    names_py = {(r.symbol, r.kind) for r in removals_py}
    # `_private_helper` ignored; `update_user` was modified in place (re-added); others removed.
    assert ("fetch_user", "function") in names_py
    assert ("LegacyClient", "class") in names_py
    assert all(r.symbol != "_private_helper" for r in removals_py)
    assert all(r.symbol != "update_user" for r in removals_py)

    ts_diff = """\
diff --git a/web/api.ts b/web/api.ts
--- a/web/api.ts
+++ b/web/api.ts
@@ -1,4 +1,1 @@
-export function createSession(id: string) {}
-export interface AuthConfig { token: string }
+export function createSession(id: string, ttl: number) {}
"""
    fdiff_ts = parse_unified_diff(ts_diff)[0]
    removals_ts = detect_public_api_removals(fdiff_ts)
    assert [r.symbol for r in removals_ts] == ["AuthConfig"]


def test_detect_public_api_removals_ast_mode_does_not_double_count_class_methods() -> None:
    before = """\
class OldService:
    def run(self):
        return 1

class KeepService:
    def keep(self):
        return 2
    def dropped_method(self):
        return 3
"""
    after = """\
class KeepService:
    def keep(self):
        return 2
"""
    diff_text = """\
diff --git a/src/service.py b/src/service.py
--- a/src/service.py
+++ b/src/service.py
@@ -1,9 +1,3 @@
-class OldService:
-    def run(self):
-        return 1
"""
    fdiff = parse_unified_diff(diff_text)[0]
    removals = detect_public_api_removals(fdiff, before_source=before, after_source=after)
    assert [(r.symbol, r.kind) for r in removals] == [
        ("OldService", "class"),
        ("KeepService.dropped_method", "method"),
    ]
