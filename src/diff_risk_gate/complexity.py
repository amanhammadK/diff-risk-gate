"""Python AST cyclomatic complexity delta and public API removal analysis."""

from __future__ import annotations

import ast
import io
import re
import textwrap
import tokenize
from collections.abc import Iterable

from diff_risk_gate.models import ApiRemoval, ComplexityDelta, FileDiff

_PY_TOP_DEF_RE = re.compile(r"^(?:async\s+)?def\s+([A-Za-z][A-Za-z0-9_]*)\s*\(")
_PY_TOP_CLASS_RE = re.compile(r"^class\s+([A-Za-z][A-Za-z0-9_]*)\s*(?:\(|:)")
_PY_METHOD_DEF_RE = re.compile(r"^(?: {2,4}|\t)(?:async\s+)?def\s+([A-Za-z][A-Za-z0-9_]*)\s*\(")

_JS_EXPORT_RE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?"
    r"(?:function|class|const|let|var|type|interface|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)"
)
_GO_EXPORT_FUNC_RE = re.compile(r"^func\s+(?:\([^)]+\)\s+)?([A-Z][A-Za-z0-9_]*)\s*\(")
_RUST_PUB_RE = re.compile(
    r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)"
)

_DECISION_KEYWORDS = frozenset({"if", "elif", "for", "while", "except", "and", "or", "assert"})


def _node_decision_points(node: ast.AST) -> int:
    """Count McCabe decision points contributed by a single AST node."""
    if isinstance(node, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)):
        return 1
    if isinstance(node, ast.Assert):
        return 1
    if isinstance(node, ast.comprehension):
        return len(node.ifs)
    if isinstance(node, ast.BoolOp):
        return max(0, len(node.values) - 1)
    if isinstance(node, ast.Match):
        count = 0
        for case in node.cases:
            is_bare_wildcard = (
                isinstance(case.pattern, ast.MatchAs)
                and case.pattern.pattern is None
                and case.pattern.name is None
                and case.guard is None
            )
            if not is_bare_wildcard:
                count += 1
        return count
    return 0


def _subtree_decision_points(node: ast.AST) -> int:
    """Count decision points within a function/block without double-counting nested functions."""
    total = 0

    def _visit(curr: ast.AST) -> None:
        nonlocal total
        for child in ast.iter_child_nodes(curr):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            total += _node_decision_points(child)
            _visit(child)

    _visit(node)
    return total


def compute_python_complexity(source: str) -> tuple[int, dict[str, int]]:
    """Compute file-level decision complexity and per-function McCabe complexity via AST.

    Returns ``(total_decision_points, {qualified_func_name: mccabe_score})``.
    Raises ``SyntaxError`` if ``source`` cannot be parsed as Python.
    """
    if not source.strip():
        return 0, {}
    tree = ast.parse(source)
    func_scores: dict[str, int] = {}

    def _collect_functions(node: ast.AST, prefix: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                cls_prefix = f"{prefix}{child.name}."
                _collect_functions(child, cls_prefix)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                func_scores[qual] = 1 + _subtree_decision_points(child)
                _collect_functions(child, f"{qual}.")

    _collect_functions(tree)

    total_decisions = sum(_node_decision_points(node) for node in ast.walk(tree))
    return total_decisions, func_scores


def _tokenize_decision_points(lines: Iterable[str]) -> int:
    """Count Python decision keywords via stdlib tokenize, ignoring comments and strings."""
    code = "\n".join(lines)
    if not code.strip():
        return 0

    # Try AST first on dedented snippet for exact counting when the hunk is syntactically valid.
    dedented = textwrap.dedent(code)
    try:
        tree = ast.parse(dedented)
        return sum(_node_decision_points(node) for node in ast.walk(tree))
    except SyntaxError:
        pass

    count = 0
    try:
        tokens = tokenize.generate_tokens(io.StringIO(code).readline)
        for tok in tokens:
            if tok.type == tokenize.NAME and tok.string in _DECISION_KEYWORDS:
                count += 1
    except (tokenize.TokenError, IndentationError):
        # Partial multi-line string or truncated hunk: fallback to regex after stripping comments.
        for raw in lines:
            stripped = raw.split("#", 1)[0]
            for word in re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", stripped):
                if word in _DECISION_KEYWORDS:
                    count += 1
    return count


def analyze_python_complexity_delta(
    file_diff: FileDiff,
    before_source: str | None = None,
    after_source: str | None = None,
) -> ComplexityDelta | None:
    """Compute cyclomatic complexity delta for a changed Python file.

    Uses full-file AST analysis when ``before_source`` or ``after_source`` is available,
    otherwise computes hunk-level decision-point deltas from the unified diff.
    """
    if not file_diff.is_python_file or file_diff.is_binary:
        return None

    if before_source is not None or after_source is not None:
        try:
            before_total, before_funcs = compute_python_complexity(before_source or "")
            after_total, after_funcs = compute_python_complexity(after_source or "")
            max_func_delta = 0
            hotspots: list[str] = []
            for name, after_val in sorted(after_funcs.items()):
                before_val = before_funcs.get(name, 1)
                f_delta = after_val - before_val
                if f_delta > max_func_delta:
                    max_func_delta = f_delta
                if f_delta >= 3:
                    hotspots.append(f"{name} (+{f_delta}, now {after_val})")
            return ComplexityDelta(
                path=file_diff.path,
                before_complexity=before_total,
                after_complexity=after_total,
                delta=after_total - before_total,
                max_function_delta=max_func_delta,
                hotspots=tuple(hotspots[:5]),
                mode="ast",
            )
        except SyntaxError:
            # Fall back to diff-based complexity when a file uses syntax unsupported by runtime.
            pass

    before_total = 0
    after_total = 0
    max_hunk_delta = 0
    hotspots_diff: list[str] = []

    for hunk in file_diff.hunks:
        removed_code = [text for _, text in hunk.removed_lines]
        added_code = [text for _, text in hunk.added_lines]
        rem_points = _tokenize_decision_points(removed_code)
        add_points = _tokenize_decision_points(added_code)
        before_total += rem_points
        after_total += add_points
        hunk_delta = add_points - rem_points
        if hunk_delta > max_hunk_delta:
            max_hunk_delta = hunk_delta
        if hunk_delta >= 3:
            label = hunk.header if hunk.header else f"L{hunk.new_start}"
            hotspots_diff.append(f"{label} (+{hunk_delta})")

    if before_total == 0 and after_total == 0:
        return None

    return ComplexityDelta(
        path=file_diff.path,
        before_complexity=before_total,
        after_complexity=after_total,
        delta=after_total - before_total,
        max_function_delta=max_hunk_delta,
        hotspots=tuple(hotspots_diff[:5]),
        mode="diff",
    )


def _extract_python_ast_public_symbols(source: str) -> dict[str, tuple[str, int]]:
    """Return mapping of public Python symbols -> (kind, lineno) from AST."""
    tree = ast.parse(source)
    symbols: dict[str, tuple[str, int]] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                symbols[node.name] = ("function", node.lineno)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            symbols[node.name] = ("class", node.lineno)
            for item in node.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and not item.name.startswith("_"):
                    symbols[f"{node.name}.{item.name}"] = ("method", item.lineno)
    return symbols


def detect_public_api_removals(
    file_diff: FileDiff,
    before_source: str | None = None,
    after_source: str | None = None,
) -> list[ApiRemoval]:
    """Detect newly removed public functions, classes, methods, or language exports."""
    if file_diff.is_binary or file_diff.is_test_file or file_diff.is_doc_only:
        return []

    # Exact AST comparison for Python when full file contents are available.
    if file_diff.is_python_file and before_source is not None:
        try:
            before_syms = _extract_python_ast_public_symbols(before_source)
            after_syms = (
                _extract_python_ast_public_symbols(after_source) if after_source is not None else {}
            )
            removed_classes = {
                name
                for name, (kind, _) in before_syms.items()
                if kind == "class" and name not in after_syms
            }
            removals: list[ApiRemoval] = []
            for name, (kind, lineno) in sorted(before_syms.items(), key=lambda x: x[1][1]):
                if name in after_syms:
                    continue
                # Avoid double-counting methods whose enclosing class was already removed.
                if kind == "method" and name.split(".", 1)[0] in removed_classes:
                    continue
                removals.append(
                    ApiRemoval(path=file_diff.path, symbol=name, kind=kind, line=lineno)
                )
            return removals
        except SyntaxError:
            pass

    removed_defs: list[tuple[str, str, int]] = []
    added_names: set[str] = set()
    suffix = file_diff.suffix

    if file_diff.is_python_file:
        for hunk in file_diff.hunks:
            for _, text in hunk.added_lines:
                for regex in (_PY_TOP_DEF_RE, _PY_TOP_CLASS_RE, _PY_METHOD_DEF_RE):
                    m = regex.match(text)
                    if m:
                        added_names.add(m.group(1))
                        break
            for lineno, text in hunk.removed_lines:
                m_func = _PY_TOP_DEF_RE.match(text)
                if m_func and not m_func.group(1).startswith("_"):
                    removed_defs.append((m_func.group(1), "function", lineno))
                    continue
                m_cls = _PY_TOP_CLASS_RE.match(text)
                if m_cls and not m_cls.group(1).startswith("_"):
                    removed_defs.append((m_cls.group(1), "class", lineno))
                    continue
                m_meth = _PY_METHOD_DEF_RE.match(text)
                if m_meth and not m_meth.group(1).startswith("_"):
                    removed_defs.append((m_meth.group(1), "method", lineno))
    elif suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for hunk in file_diff.hunks:
            for _, text in hunk.added_lines:
                m = _JS_EXPORT_RE.match(text)
                if m:
                    added_names.add(m.group(1))
            for lineno, text in hunk.removed_lines:
                m = _JS_EXPORT_RE.match(text)
                if m:
                    removed_defs.append((m.group(1), "export", lineno))
    elif suffix == ".go":
        for hunk in file_diff.hunks:
            for _, text in hunk.added_lines:
                m = _GO_EXPORT_FUNC_RE.match(text)
                if m:
                    added_names.add(m.group(1))
            for lineno, text in hunk.removed_lines:
                m = _GO_EXPORT_FUNC_RE.match(text)
                if m:
                    removed_defs.append((m.group(1), "function", lineno))
    elif suffix == ".rs":
        for hunk in file_diff.hunks:
            for _, text in hunk.added_lines:
                m = _RUST_PUB_RE.match(text)
                if m:
                    added_names.add(m.group(1))
            for lineno, text in hunk.removed_lines:
                m = _RUST_PUB_RE.match(text)
                if m:
                    removed_defs.append((m.group(1), "export", lineno))

    seen: set[str] = set()
    results: list[ApiRemoval] = []
    for symbol, kind, lineno in removed_defs:
        if symbol in added_names or symbol in seen:
            continue
        seen.add(symbol)
        results.append(ApiRemoval(path=file_diff.path, symbol=symbol, kind=kind, line=lineno))
    return results
