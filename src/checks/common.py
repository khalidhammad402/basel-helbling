"""Shared helpers for the anti-slop checks (see src/checks/all.py)."""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

# Third-party or generated content we do not police line by line.
EXCLUDED_PREFIXES = (".claude/skills/", "graphify-out/", "src/results/", "docs/reference/")


@dataclass
class Result:
    name: str
    ok: bool = True
    lines: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.ok = False
        self.lines.append(f"FAIL {msg}")

    def info(self, msg: str) -> None:
        self.lines.append(msg)

    def render(self) -> str:
        head = f"{'ok  ' if self.ok else 'FAIL'} {self.name}"
        return "\n".join([head, *[f"     {l}" for l in self.lines]])


def git(*args: str) -> str:
    out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    return out.stdout if out.returncode == 0 else ""


def repo_files(include_excluded: bool = False) -> list[str]:
    """Tracked + untracked-but-not-ignored files, as repo-relative posix paths."""
    files = [f for f in git("ls-files", "-co", "--exclude-standard").splitlines() if f]
    files = [f for f in files if (ROOT / f).is_file()]
    if not include_excluded:
        files = [f for f in files if not f.startswith(EXCLUDED_PREFIXES)]
    return sorted(set(files))


def python_with_pytest() -> str | None:
    """Prefer the repo venv; fall back to the current interpreter if it has pytest."""
    for cand in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python",
                 Path(sys.executable)):
        if cand.exists():
            r = subprocess.run([str(cand), "-c", "import pytest"], capture_output=True)
            if r.returncode == 0:
                return str(cand)
    return None
