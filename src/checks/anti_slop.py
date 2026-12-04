"""Anti-slop code checker: runs the anti-slop-pr skill's preflight on a pull request.

The preflight re-implements the peakoss/anti-slop GitHub Action rules (comment count,
final newlines, blocked paths, commit message length and author, PR size, and the PR
title/description). It needs the PR text, so it only runs when a title and body are given:
  python src/checks/all.py --pr-title "feat(backend): add lockout" --pr-body-file pr.md
"""
from __future__ import annotations

import subprocess
import sys

from common import ROOT, Result

PREFLIGHT = ROOT / ".claude" / "skills" / "anti-slop-pr" / "scripts" / "preflight.py"


def run(title: str, body_file: str, base_ref: str, target_branch: str | None = None) -> list[Result]:
    r = Result("Anti-slop code checker")
    if not PREFLIGHT.exists():
        r.fail(f"{PREFLIGHT.relative_to(ROOT).as_posix()} missing: reinstall the anti-slop-pr skill")
        return [r]
    cmd = [sys.executable, str(PREFLIGHT), "--repo", str(ROOT), "--base", base_ref,
           "--title", title, "--body-file", body_file]
    if target_branch:
        cmd += ["--target-branch", target_branch]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in proc.stdout.splitlines():
        if line.startswith("[FAIL]"):
            r.fail(line[len("[FAIL] "):])
        elif line.startswith(("[PASS]", "[SKIP]")) or "failing check(s)" in line:
            r.info(line)
    if proc.returncode != 0 and r.ok:
        r.fail(f"preflight exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return [r]
