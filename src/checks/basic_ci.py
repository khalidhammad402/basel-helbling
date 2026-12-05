"""Basic CI checks (from the anti-slop starter kit, ported to Python).

1. Every JSON file is valid.
2. No API keys, tokens or private keys in the code.
3. No .env file committed.
4. No file over 1 MB.
PR rules (commits, comments, description) are checked by anti_slop.py.
"""
from __future__ import annotations

import json
import re

from common import ROOT, Result, git, repo_files

MAX_BYTES = 1_000_000
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"keera_sk_[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bsk_[0-9a-f]{40,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"xox[abpr]-[A-Za-z0-9\-]{10,}"),
    re.compile("-----BEGIN [A-Z ]*" + "PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[\"'][A-Za-z0-9_\-\.]{16,}[\"']"),
]
TEXT_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".html", ".css", ".json", ".md", ".yml", ".yaml",
                 ".toml", ".txt", ".sh", ".ps1", ".ini", ".cfg", ".env", ""}


def check_json(files: list[str]) -> Result:
    r = Result("JSON files are valid")
    n = 0
    for f in files:
        if f.endswith(".json"):
            n += 1
            try:
                json.loads((ROOT / f).read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                r.fail(f"{f}: {e}")
    r.info(f"{n} JSON files read")
    return r


def check_secrets(files: list[str]) -> Result:
    r = Result("No secrets in the code")
    for f in files:
        p = ROOT / f
        if p.suffix.lower() not in TEXT_SUFFIXES or f.endswith("src/checks/basic_ci.py"):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for pat in SECRET_PATTERNS:
            m = pat.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                r.fail(f"{f}:{line} looks like a secret ({pat.pattern[:24]}...)")
                break
    return r


def check_env_files() -> Result:
    r = Result("No .env files committed")
    tracked = git("ls-files").splitlines()
    for f in tracked:
        name = f.rsplit("/", 1)[-1]
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            r.fail(f"{f} is tracked by git")
    return r


def check_sizes(files: list[str]) -> Result:
    r = Result("No file over 1 MB")
    for f in files:
        size = (ROOT / f).stat().st_size
        if size > MAX_BYTES:
            r.fail(f"{f} is {size / 1e6:.1f} MB")
    return r


def run() -> list[Result]:
    files = repo_files(include_excluded=True)
    own = [f for f in files if not f.startswith(".claude/skills/")]
    return [check_json(own), check_secrets(own), check_env_files(), check_sizes(files)]
