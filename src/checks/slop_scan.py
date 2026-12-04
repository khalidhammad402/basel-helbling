"""Slop scan: leftovers and filler that should never reach the demo.

Each rule is (description, regex, file suffixes it applies to). TODO comments are allowed
on purpose: the build spec asks for TODOs wherever something is unspecified.
"""
from __future__ import annotations

import re

from common import ROOT, Result, repo_files

RULES = [
    ("debugger statement", re.compile(r"^\s*debugger\s*;?\s*$", re.M), {".js", ".html"}),
    ("console.log left in", re.compile(r"\bconsole\.log\("), {".js", ".html"}),
    ("Python breakpoint", re.compile(r"\bbreakpoint\(\)|\bpdb\.set_trace\(|^\s*import pdb\b", re.M), {".py"}),
    ("merge conflict marker", re.compile(r"^(<{7}|>{7}|={7})( |$)", re.M), None),
    ("lorem ipsum filler", re.compile(r"(?i)lorem ipsum"), None),
    ("AI boilerplate phrase", re.compile(r"(?i)\bas an ai\b|I hope this helps|Certainly!"), None),
    ("FIXME/XXX marker", re.compile(r"\b(FIXME|XXX)\b"), {".py", ".js", ".html", ".css"}),
    ("unfinished stub", re.compile(r"(?i)not implemented yet|implement me"), {".py", ".js", ".html"}),
]
SCAN_SUFFIXES = {".py", ".js", ".mjs", ".html", ".css", ".json", ".md", ".yml", ".yaml", ".sh", ".ps1"}
SELF = "src/checks/slop_scan.py"


def run() -> list[Result]:
    r = Result("Slop scan")
    files = [f for f in repo_files() if (ROOT / f).suffix.lower() in SCAN_SUFFIXES and f != SELF]
    problems = 0
    for f in files:
        text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        suffix = (ROOT / f).suffix.lower()
        for desc, pat, suffixes in RULES:
            if suffixes and suffix not in suffixes:
                continue
            for m in pat.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                r.fail(f"{f}:{line} {desc}")
                problems += 1
        if f.startswith("src/") and text and not text.endswith("\n"):
            r.fail(f"{f} does not end with a newline")
            problems += 1
    r.info(f"{len(files)} files read, {problems} problems")
    return [r]
