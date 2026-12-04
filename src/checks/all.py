"""Run every check. Nothing is done until this says so.

Usage (repo root):
  python src/checks/all.py                 # basic CI + slop scan + real cases
  python src/checks/all.py --baseline REF  # compare confirmed answers against REF
  python src/checks/all.py --pr-title "..." --pr-body-file pr.md [--base-ref origin/main]
                                           # also run the anti-slop code checker on a PR
Exit code 0 = all checks passed, 1 = at least one failed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import anti_slop  # noqa: E402
import basic_ci  # noqa: E402
import run_cases  # noqa: E402
import slop_scan  # noqa: E402
from common import Result  # noqa: E402


def run_all(baseline: str = "HEAD", pr_title: str | None = None, pr_body_file: str | None = None,
            base_ref: str = "origin/main", target_branch: str | None = None) -> tuple[bool, str]:
    results: list[Result] = [*basic_ci.run(), *slop_scan.run(), *run_cases.run(baseline=baseline)]
    if pr_title is not None and pr_body_file is not None:
        results += anti_slop.run(pr_title, pr_body_file, base_ref, target_branch)
    ok = all(r.ok for r in results)
    body = "\n".join(r.render() for r in results)
    verdict = "RESULT: all checks passed" if ok else "RESULT: checks FAILED. Not done yet."
    return ok, f"{body}\n{verdict}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default="HEAD")
    ap.add_argument("--pr-title")
    ap.add_argument("--pr-body-file")
    ap.add_argument("--base-ref", default="origin/main")
    ap.add_argument("--target-branch")
    args = ap.parse_args()
    if (args.pr_title is None) != (args.pr_body_file is None):
        ap.error("--pr-title and --pr-body-file go together")
    ok, text = run_all(args.baseline, args.pr_title, args.pr_body_file, args.base_ref,
                       args.target_branch)
    print(text)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
