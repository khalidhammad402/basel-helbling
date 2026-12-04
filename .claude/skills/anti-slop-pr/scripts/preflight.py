#!/usr/bin/env python3
"""Local preflight for the peakoss/anti-slop GitHub Action.

Re-implements every check that can be evaluated from the local git repo and
the PR text you are about to submit, using the same logic as anti-slop's
source (src/checks/*.ts). Account-level checks (account age, profile,
merge ratio, forks, reactions) cannot be verified locally and are listed
as reminders.

Usage:
  python3 preflight.py --title "fix(parser): handle empty input" \
      --body-file pr_body.md [--base origin/main] [--repo .]

Exit code 0 = no failures, 1 = at least one failing check.
Uses only the standard library; uses PyYAML / regex if they are installed.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

try:
    import regex as _uregex  # supports \p{Extended_Pictographic}
except ImportError:  # pragma: no cover
    _uregex = None

try:
    import yaml as _yaml
except ImportError:  # pragma: no cover
    _yaml = None

# ---------------------------------------------------------------- defaults --
DEFAULTS = {
    "max-failures": 4,
    "allowed-target-branches": [],
    "blocked-target-branches": [],
    "allowed-source-branches": [],
    "blocked-source-branches": ["main", "master"],
    "max-changed-files": 50,
    "max-changed-lines": 10000,
    "require-conventional-title": False,
    "require-description": True,
    "max-description-length": 2500,
    "max-emoji-count": 2,
    "max-code-references": 5,
    "require-linked-issue": False,
    "blocked-terms": [],
    "blocked-issue-numbers": [],
    "require-pr-template": False,
    "strict-pr-template-sections": [],
    "optional-pr-template-sections": [],
    "max-additional-pr-template-sections": 0,
    "max-commit-message-length": 500,
    "require-conventional-commits": False,
    "require-commit-author-match": True,
    "allowed-file-extensions": [],
    "allowed-paths": [],
    "blocked-paths": ["README.md", "SECURITY.md", "LICENSE", "CODE_OF_CONDUCT.md"],
    "require-final-newline": True,
    "max-added-comments": 10,
}
LIST_KEYS = {k for k, v in DEFAULTS.items() if isinstance(v, list)}
BOOL_KEYS = {k for k, v in DEFAULTS.items() if isinstance(v, bool)}

# ------------------------------------------------- patterns from the source --
CONVENTIONAL = re.compile(r"^(\w+)(?:\([^)]+\))?!?:\s.+")
SQUASH_TITLE = re.compile(r"\(#\d+\)$")
SHORTCODE = re.compile(r"(?<!\w):[\w+-]+:(?!\w)")
URL = re.compile(r"\bhttps?://\S+")
CODE_REFS = [
    re.compile(r"(?:[\w@.-]+/)+[\w.-]+\.\w{1,10}"),  # file paths
    re.compile(r"\w+(?:->|::)\w+\(\)"),  # Foo::bar(), $a->b()
    re.compile(r"\w{3,}\(\)"),  # fooBar()
]
ISSUE_REFS = [
    re.compile(r"https?://github\.com/[\w.-]+/[\w.-]+/issues/(\d+)", re.I),
    re.compile(r"(?:[\w.-]+/[\w.-]+)#(\d+)"),
    re.compile(r"GH-(\d+)", re.I),
    re.compile(r"(?:^|[\s(])#(\d+)", re.M),
]
HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.M)
CHECKBOX = re.compile(r"^\s*(?:>\s*)*-\s+\[([ xX])\]\s+(.+)$", re.M)
TEMPLATE_PATHS = [
    ".github/pull_request_template.md",
    "docs/pull_request_template.md",
    "pull_request_template.md",
    ".github/PULL_REQUEST_TEMPLATE/pull_request_template.md",
    "docs/PULL_REQUEST_TEMPLATE/pull_request_template.md",
    "PULL_REQUEST_TEMPLATE/pull_request_template.md",
]

_C = ["//", "/*", "*", "{/*"]
COMMENT_PREFIXES: dict[str, list[str]] = {}
for exts, prefixes in [
    ("c cjs cpp cs css dart go h hpp java js jsx kt less mjs php proto rs scala scss swift ts tsx zig", _C),
    ("bash cmake coffee cr ex jl nim pl ps1 py r rb sh tf toml yaml yml zsh", ["#"]),
    ("ada elm hs lua sql vhdl", ["--"]),
    ("htm html svg xml", ["<!--", "-->"]),
    ("astro svelte vue", _C + ["<!--", "-->"]),
    ("asm clj cljs el ini lisp rkt scm", [";"]),
    ("erl pro sty tex", ["%"]),
    ("f f90 f95 for", ["!"]),
]:
    for e in exts.split():
        COMMENT_PREFIXES[e] = prefixes
BLOCK_CONTINUATIONS = ["*", "-->"]

# Fallback emoji ranges when the `regex` module is unavailable (approximates
# Unicode Extended_Pictographic closely enough for PR text).
_EMOJI_FALLBACK = re.compile(
    "[©®‼⁉™ℹ↔-↙↩↪⌚⌛"
    "⌨⏏⏩-⏳⏸-⏺Ⓜ▪▫▶◀"
    "◻-◾☀-➿⤴⤵⬅-⬇⬛⬜⭐"
    "⭕〰〽㊗㊙\U0001f000-\U0001faff\U0001fc00-\U0001fffd]"
)


def count_unicode_emoji(text: str) -> int:
    if _uregex is not None:
        return len(_uregex.findall(r"\p{Extended_Pictographic}", text))
    return len(_EMOJI_FALLBACK.findall(text))


# ---------------------------------------------------------------- helpers --
def git(repo: str, *args: str) -> str:
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    parts = re.split(r"[\n,]", str(value))
    return [p.strip() for p in parts if p.strip()]


def as_bool(value) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def load_repo_config(repo: str) -> tuple[dict, str | None]:
    """Read the `with:` block of the repo's anti-slop workflow step, if any."""
    cfg = dict(DEFAULTS)
    wf_dir = Path(repo, ".github", "workflows")
    if not wf_dir.is_dir():
        return cfg, None
    for wf in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        text = wf.read_text(encoding="utf-8", errors="replace")
        if "anti-slop" not in text:
            continue
        overrides = _parse_with_block(text)
        for k, v in overrides.items():
            if k not in DEFAULTS:
                continue
            if k in LIST_KEYS:
                cfg[k] = as_list(v)
            elif k in BOOL_KEYS:
                cfg[k] = as_bool(v)
            else:
                try:
                    cfg[k] = int(str(v).strip())
                except ValueError:
                    pass
        return cfg, str(wf)
    return cfg, None


def _parse_with_block(text: str) -> dict:
    if _yaml is not None:
        try:
            doc = _yaml.safe_load(text) or {}
            for job in (doc.get("jobs") or {}).values():
                for step in job.get("steps") or []:
                    if "anti-slop" in str(step.get("uses", "")):
                        return step.get("with") or {}
        except Exception:
            pass
    # Minimal fallback parser: find `uses: ...anti-slop...` then its `with:` keys.
    lines = text.splitlines()
    result: dict = {}
    for i, line in enumerate(lines):
        if "uses:" in line and "anti-slop" in line:
            step_indent = len(line) - len(line.lstrip(" -"))
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("with:"):
                j += 1
            if j >= len(lines):
                return result
            with_indent = len(lines[j]) - len(lines[j].lstrip())
            j += 1
            key, buf = None, []
            while j < len(lines):
                ln = lines[j]
                if ln.strip() and len(ln) - len(ln.lstrip()) <= with_indent:
                    break
                m = re.match(r"\s*([\w-]+):\s*(.*)$", ln)
                if m and len(ln) - len(ln.lstrip()) == with_indent + 2:
                    if key:
                        result[key] = "\n".join(buf)
                    key, val = m.group(1), m.group(2).strip()
                    buf = [] if val in {"|", ">", ""} else [val.strip("\"'")]
                elif key:
                    buf.append(ln.strip())
                j += 1
            if key:
                result[key] = "\n".join(buf)
            _ = step_indent
            return result
    return result


def path_match(name: str, pattern: str) -> bool:
    n, p = name.lower(), pattern.lower()
    return n.startswith(p) if p.endswith("/") else n == p


def branch_match(branch: str, pattern: str) -> bool:
    if "*" not in pattern:
        return branch == pattern
    src = pattern.replace("**", "\0")
    src = "[^/]*".join(re.escape(seg) for seg in src.split("*"))
    src = src.replace(re.escape("\0"), ".*").replace("\0", ".*")
    return re.fullmatch(src, branch) is not None


def parse_sections(text: str):
    matches = list(HEADING.finditer(text))
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append({"heading": m.group(0), "text": m.group(2).strip(),
                    "content": text[m.end():end].strip()})
    return out


def checkboxes(content: str):
    return [{"text": m.group(2).strip().lower(), "checked": m.group(1) != " "}
            for m in CHECKBOX.finditer(content)]


# ------------------------------------------------------------------ main --
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--base", help="base ref (default: origin/HEAD, origin/main, origin/master, main, master)")
    ap.add_argument("--title", required=True)
    ap.add_argument("--body-file", required=True, help="markdown file with the PR description")
    ap.add_argument("--target-branch", help="branch the PR will merge into (default: name of --base)")
    args = ap.parse_args()

    repo = args.repo
    cfg, cfg_src = load_repo_config(repo)
    body = Path(args.body_file).read_text(encoding="utf-8")
    title = args.title

    base = args.base
    if not base:
        for cand in ["origin/HEAD", "origin/main", "origin/master", "main", "master"]:
            try:
                git(repo, "rev-parse", "--verify", "-q", cand)
                base = cand
                break
            except RuntimeError:
                continue
    if not base:
        print("Could not determine base ref; pass --base.", file=sys.stderr)
        return 2
    merge_base = git(repo, "merge-base", base, "HEAD").strip()
    head_branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    target = args.target_branch or base.split("/")[-1]
    if target == "HEAD":
        target = "main"

    results: list[tuple[str, bool, str]] = []

    def rec(name: str, passed: bool, msg: str) -> None:
        results.append((name, passed, msg))

    # Branch checks
    if cfg["allowed-target-branches"] or cfg["blocked-target-branches"]:
        if cfg["allowed-target-branches"] and not any(branch_match(target, p) for p in cfg["allowed-target-branches"]):
            rec("target-branch", False, f'target "{target}" not in allowed list')
        elif any(branch_match(target, p) for p in cfg["blocked-target-branches"]):
            rec("target-branch", False, f'target "{target}" is blocked')
        else:
            rec("target-branch", True, f'target "{target}" allowed')
    if cfg["allowed-source-branches"] or cfg["blocked-source-branches"]:
        if cfg["allowed-source-branches"] and not any(branch_match(head_branch, p) for p in cfg["allowed-source-branches"]):
            rec("source-branch", False, f'source "{head_branch}" not in allowed list')
        elif any(branch_match(head_branch, p) for p in cfg["blocked-source-branches"]):
            rec("source-branch", False, f'source "{head_branch}" is blocked; use a feature branch')
        else:
            rec("source-branch", True, f'source "{head_branch}" allowed')

    # Size checks
    numstat = git(repo, "diff", "--numstat", merge_base, "HEAD").strip().splitlines()
    files_changed = len(numstat)
    lines_changed = 0
    for ln in numstat:
        a, d, _ = ln.split("\t", 2)
        lines_changed += (int(a) if a.isdigit() else 0) + (int(d) if d.isdigit() else 0)
    if cfg["max-changed-files"] > 0:
        rec("max-changed-files", files_changed <= cfg["max-changed-files"],
            f"{files_changed} files (max {cfg['max-changed-files']})")
    if cfg["max-changed-lines"] > 0:
        rec("max-changed-lines", lines_changed <= cfg["max-changed-lines"],
            f"{lines_changed} lines (max {cfg['max-changed-lines']})")

    # Title
    if cfg["require-conventional-title"]:
        rec("conventional-title", bool(CONVENTIONAL.match(title)), f'title "{title}"')

    # Description checks
    if cfg["require-description"]:
        rec("description-empty", bool(re.sub(r"\s", "", body)), "description present" if body.strip() else "description empty")
    if cfg["max-description-length"] > 0:
        rec("description-max-length", len(body) <= cfg["max-description-length"],
            f"{len(body)} chars (max {cfg['max-description-length']})")
    if cfg["max-emoji-count"] > 0:
        text = f"{title} {body}"
        n = count_unicode_emoji(text) + len(SHORTCODE.findall(text))
        rec("emoji-count", n <= cfg["max-emoji-count"], f"{n} emoji/shortcodes in title+body (max {cfg['max-emoji-count']})")
    if cfg["blocked-terms"]:
        visible = re.sub(r"<!--[\s\S]*?-->", "", body)
        found = [t for t in cfg["blocked-terms"] if t in visible]
        rec("blocked-terms", not found, f"found: {found}" if found else "none")
    if cfg["max-code-references"] > 0:
        stripped = URL.sub("", body)
        hits = [m for p in CODE_REFS for m in p.findall(stripped)]
        rec("code-references", len(hits) <= cfg["max-code-references"],
            f"{len(hits)} code refs (max {cfg['max-code-references']}): {hits[:10]}")
    issues = {int(m) for p in ISSUE_REFS for m in p.findall(body)}
    if cfg["require-linked-issue"]:
        rec("linked-issue", bool(issues), f"issues: {sorted(issues)}" if issues else "no linked issue (add e.g. 'Fixes #123')")
    if cfg["blocked-issue-numbers"]:
        blocked = {int(x) for x in cfg["blocked-issue-numbers"] if x.isdigit()}
        bad = sorted(issues & blocked)
        rec("blocked-issue-numbers", not bad, f"blocked refs: {bad}" if bad else "none")

    # Template checks
    if cfg["require-pr-template"]:
        tpl = next((Path(repo, p) for p in TEMPLATE_PATHS if Path(repo, p).is_file()), None)
        if tpl is None:
            print("[SKIP] pr-template: no template in repo")
        else:
            tpl_text = tpl.read_text(encoding="utf-8")
            if body.strip() == tpl_text.strip():
                rec("pr-template", False, "description identical to unfilled template")
            else:
                ts, bs = parse_sections(tpl_text), parse_sections(body)
                strict = [s.lower() for s in cfg["strict-pr-template-sections"]]
                optional = [s.lower() for s in cfg["optional-pr-template-sections"]]
                issues_t, issues_s, missing = [], [], []
                for t in ts:
                    if t["text"].lower() in optional:
                        continue
                    b = next((x for x in bs if x["heading"].lower() == t["heading"].lower()), None)
                    if b is None:
                        missing.append(t["text"])
                        if t["text"].lower() in strict:
                            issues_s.append(f'strict section "{t["text"]}" missing')
                        continue
                    tcb, bcb = checkboxes(t["content"]), checkboxes(b["content"])
                    if t["text"].lower() in strict:
                        for c in tcb:
                            mb = next((x for x in bcb if x["text"] == c["text"]), None)
                            if mb is None:
                                issues_s.append(f'"{t["text"]}" missing checkbox "{c["text"]}"')
                            elif not mb["checked"]:
                                issues_s.append(f'"{t["text"]}" unchecked "{c["text"]}"')
                    elif len(tcb) > 1:
                        tset = {c["text"] for c in tcb}
                        mcb = [x for x in bcb if x["text"] in tset]
                        checked = sum(x["checked"] for x in mcb)
                        if not mcb:
                            issues_t.append(f'"{t["text"]}" missing all template checkboxes')
                        elif checked != 1:
                            issues_t.append(f'"{t["text"]}" must have exactly 1 checkbox checked (has {checked})')
                if missing:
                    issues_t.insert(0, f"missing sections: {missing} (headings must match exactly, incl. # level)")
                rec("pr-template", not issues_t, "; ".join(issues_t) or "follows template")
                if strict:
                    rec("strict-pr-template-sections", not issues_s, "; ".join(issues_s) or "ok")
                if cfg["max-additional-pr-template-sections"] > 0:
                    extra = [b["text"] for b in bs if not any(t["heading"].lower() == b["heading"].lower() for t in ts)]
                    rec("max-additional-pr-template-sections", len(extra) <= cfg["max-additional-pr-template-sections"],
                        f"{len(extra)} extra sections {extra}")

    # Commit checks (merge commits are excluded, as in the action)
    log = git(repo, "log", "--no-merges", "--format=%H%x1f%ae%x1f%an%x1f%B%x1e", f"{merge_base}..HEAD")
    commits = [c.strip("\n").split("\x1f") for c in log.split("\x1e") if c.strip()]
    if cfg["max-commit-message-length"] > 0:
        long_ = [c[0][:8] for c in commits if len(c[3].rstrip("\n")) > cfg["max-commit-message-length"]]
        rec("max-commit-message-length", not long_, f"too long: {long_}" if long_ else f"{len(commits)} commits ok")
    if cfg["require-conventional-commits"]:
        bad = [c[3].split("\n")[0] for c in commits
               if not SQUASH_TITLE.search(c[3].split("\n")[0]) and not CONVENTIONAL.match(c[3].split("\n")[0])]
        rec("conventional-commits", not bad, f"non-conventional: {bad}" if bad else "ok")
    if cfg["require-commit-author-match"]:
        emails = sorted({c[1] for c in commits})
        try:
            me = git(repo, "config", "user.email").strip()
        except RuntimeError:
            me = ""
        ok = len(emails) <= 1 and (not emails or not me or emails[0] == me)
        rec("commit-author-match (local approx.)", ok,
            f"author emails {emails}; git user.email={me!r}. All commits must be authored by the PR "
            "author's GitHub account (email linked to that account).")

    # File checks
    status = git(repo, "diff", "--name-status", "--no-renames", merge_base, "HEAD").strip().splitlines()
    files = [(ln.split("\t")[0], ln.split("\t")[-1]) for ln in status if ln]
    if cfg["allowed-file-extensions"]:
        allowed = [e.lower() if e.startswith(".") else "." + e.lower() for e in cfg["allowed-file-extensions"]]
        bad = []
        for _, f in files:
            fn = f.rsplit("/", 1)[-1]
            dot = fn.rfind(".")
            if dot > 0 and fn[dot:].lower() not in allowed:
                bad.append(f)
        rec("file-extensions", not bad, f"disallowed: {bad}" if bad else "ok")
    if cfg["allowed-paths"]:
        bad = [f for _, f in files if not any(path_match(f, p) for p in cfg["allowed-paths"])]
        rec("allowed-paths", not bad, f"outside allowed paths: {bad}" if bad else "ok")
    if cfg["blocked-paths"]:
        bad = [f for _, f in files if any(path_match(f, p) for p in cfg["blocked-paths"])]
        rec("blocked-paths", not bad, f"touches blocked paths: {bad}" if bad else "ok")

    total_comments, comment_lines, no_newline = 0, [], []
    for st, f in files:
        if st.startswith("D"):
            continue
        patch = git(repo, "diff", merge_base, "HEAD", "--", f)
        lines = patch.split("\n")
        if any(l == "\\ No newline at end of file" and i > 0 and not lines[i - 1].startswith("-")
               for i, l in enumerate(lines)):
            no_newline.append(f)
        ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
        prefixes = COMMENT_PREFIXES.get(ext)
        if not prefixes:
            continue
        for l in lines:
            if not l.startswith("+") or l.startswith("+++ "):
                continue
            t = l[1:].strip()
            if any(t.startswith(p) for p in prefixes) and not any(t.startswith(c) for c in BLOCK_CONTINUATIONS):
                total_comments += 1
                comment_lines.append(f"{f}: {t[:70]}")
    if cfg["require-final-newline"]:
        rec("final-newline", not no_newline, f"missing final newline: {no_newline}" if no_newline else "ok")
    if cfg["max-added-comments"] > 0:
        rec("max-added-comments", total_comments <= cfg["max-added-comments"],
            f"{total_comments} added comment lines (max {cfg['max-added-comments']})")

    # Report
    print(f"anti-slop preflight  base={base}  head={head_branch}  config={'defaults + ' + cfg_src if cfg_src else 'defaults (no anti-slop workflow found)'}")
    print("-" * 78)
    for name, passed, msg in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: {msg}")
    if total_comments > cfg["max-added-comments"] > 0:
        print("\nAdded comment lines:")
        for c in comment_lines:
            print("   ", c)
    fails = sum(1 for _, p, _ in results if not p)
    print("-" * 78)
    print(f"{fails} failing check(s); the action closes the PR at {cfg['max-failures']}. Target: 0.")
    print("Not checkable locally (account-level): require-maintainer-can-modify (tick 'Allow edits by maintainers'),\n"
          "  spam username, account age, public profile/completeness, daily forks, merge ratios, negative reactions.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
