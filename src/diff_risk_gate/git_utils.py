"""Safe git subprocess helpers for retrieving unified diffs and file snapshots."""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    """Raised when a git command fails."""


def _run_git(args: list[str], repo_root: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError("git executable not found on PATH.") from exc


def get_git_diff(
    repo_root: str | Path = ".",
    *,
    base_ref: str | None = None,
    head_ref: str | None = None,
    staged: bool = False,
) -> str:
    """Run ``git diff`` safely and return unified diff text."""
    root = Path(repo_root).resolve()
    args = ["diff", "--no-color", "--unified=3"]
    if staged:
        args.append("--cached")
        if base_ref:
            args.append(base_ref)
    elif base_ref and head_ref:
        args.append(f"{base_ref}...{head_ref}")
    elif base_ref:
        args.append(base_ref)

    proc = _run_git(args, root)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        raise GitError(f"git {' '.join(args)} failed: {detail}")
    return proc.stdout


def read_git_file_at_ref(repo_root: str | Path, ref: str, rel_path: str) -> str | None:
    """Return file content at a git ref, or None if the file did not exist."""
    root = Path(repo_root).resolve()
    norm_path = rel_path.replace("\\", "/")
    proc = _run_git(["show", f"{ref}:{norm_path}"], root)
    if proc.returncode != 0:
        return None
    return proc.stdout


def read_working_tree_file(repo_root: str | Path, rel_path: str) -> str | None:
    """Return UTF-8 content of a file in the working tree, or None if absent."""
    target = Path(repo_root).resolve() / rel_path
    if not target.is_file():
        return None
    try:
        return target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def load_python_file_snapshots(
    repo_root: str | Path,
    old_path: str | None,
    new_path: str | None,
    *,
    base_ref: str | None = None,
    head_ref: str | None = None,
    staged: bool = False,
) -> tuple[str | None, str | None]:
    """Load before/after Python source content for exact AST analysis when possible."""
    before_ref = base_ref or "HEAD"
    before_src = read_git_file_at_ref(repo_root, before_ref, old_path) if old_path else None

    after_src: str | None = None
    if new_path:
        if head_ref:
            after_src = read_git_file_at_ref(repo_root, head_ref, new_path)
        elif staged:
            after_src = read_git_file_at_ref(repo_root, "", new_path)
        else:
            after_src = read_working_tree_file(repo_root, new_path)

    return before_src, after_src
