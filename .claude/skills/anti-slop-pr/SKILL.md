---
name: anti-slop-pr
description: Write code, commits and PR descriptions that pass the peakoss/anti-slop GitHub Action. Use whenever writing code that will become a pull request, committing, or drafting a PR title/description, especially for open-source repos.
---

# Anti-Slop-proof contributions

The Anti-Slop GitHub Action (peakoss/anti-slop) closes pull requests that fail too many
of its checks (default: 4 failures closes the PR). Most checks look at the shape of the
PR: what files it touches, how the code is commented, how commits are written and how
the description reads. Satisfy these rules **while writing**, not as a cleanup pass at the end.

**Aim for zero failures.** The strike limit is a tolerance for humans, not a budget,
and repos can lower it.

Exact rule logic and defaults are in `references/rules.md`.

## 0. Before writing any code

1. Look for `.github/workflows/*.yml` that `uses: peakoss/anti-slop`. Its `with:` block
   overrides the defaults below; obey the repo's values. Also read `CONTRIBUTING.md` and
   any `.github/pull_request_template.md`.
2. Note any of these enabled settings: `require-conventional-title`, `require-conventional-commits`,
   `require-linked-issue`, `require-pr-template`, `blocked-terms`, `allowed-paths`,
   `allowed-file-extensions`.
3. Create a **feature branch**, e.g. `fix/parser-empty-input`. Never work on `main` or `master`;
   those source branches are blocked by default.
4. If the change has an issue, note its number now (for `Fixes #123`).

## 1. While writing code

**Keep the diff small and focused.** Do one change per PR. Don't make drive-by reformatting,
mass renames, or "while I was here" edits. The hard caps are 50 files and 10,000 changed
lines, but reviewers want far less than that.

**Leave these files alone:** `README.md`, `SECURITY.md`, `LICENSE`, `CODE_OF_CONDUCT.md`.
Any change to them counts as a failure, even a one-character typo fix. If docs need updating,
say so in the PR description instead, unless the repo has unblocked them.

**Write few comments (max 10 added comment lines in the whole PR).** The action counts every
added line that starts with a comment prefix (`//`, `/*`, `#`, `--`, `<!--`, `;`, `%`, `!`,
depending on file type), across all files, including YAML/TOML/shell `#` lines.
- Don't narrate code (`# loop over items`, `// increment counter`, `# Step 1:`).
- Only comment the *why*: a non-obvious constraint, a workaround with a link, a tricky invariant.
- Use clear names and small functions instead of comments.
- A multi-line docstring/JSDoc block counts once (`*` continuation lines are ignored).
  Python `"""docstrings"""` don't count at all. Still, match the repo's existing
  docstring density; don't add docstrings to every function if the codebase doesn't.
- Don't leave commented-out code, TODO lists or AI-style section banners.

**End every file with a newline.** No file may end without a trailing `\n`.
Write files with a final newline and never strip it.

**Match the repo.** Follow its existing style, formatter, lint config and test layout.
Run its formatter, linter and tests before committing. Don't add new dependencies,
config files or file types unless the task needs them (`allowed-file-extensions`/`allowed-paths`
may be set).

## 2. Commits

- **Author identity must be the PR author's GitHub account.** Every non-merge commit's
  GitHub author must equal the PR opener's login. Commit with the user's own `git config
  user.name/user.email`, and the email must be linked to their GitHub account.
  Never commit as a bot or generic identity, and never mix identities in one PR.
  A `Co-authored-by:` trailer is fine (it doesn't change the author).
- **Keep each commit message at 500 characters or fewer** (subject + body + trailers).
  Use a short subject (~50–72 chars) and, if needed, a few lines of why.
- If conventional commits are required, every subject must match `type(scope)!: description`,
  e.g. `fix(parser): handle empty input`. Using that form by default is harmless.
- Don't paste the PR description, test logs or diffs into commit messages.

## 3. PR title

- Write it short, specific and imperative: `fix(parser): handle empty input`, not
  `Update code` or `🚀 Amazing improvements to parser!!!`.
- Use the conventional format (`type(scope): summary`) whenever the repo uses it or has
  it required; it's safe as a default.
- No emoji (they count toward the same limit as the body).

## 4. PR description

The description is checked hardest. Write it like a busy maintainer would: brief, concrete, human.

- **Never leave it empty.** It must also be **2,500 characters or fewer**. Aim for 300–1,200.
- **Use at most 2 emoji across title and body combined.** Prefer zero. This includes
  `:shortcode:` forms (`:rocket:`), ✅/❌ checklists, and emoji in tool-generated footers.
- **Use at most 5 code references.** The counter matches file paths (`src/utils/parse.ts`,
  `foo/bar.py`), `Foo::bar()` / `$a->b()` calls, and any `word()` with 3+ letters (`parse()`).
  Backticks don't hide them, but URLs are excluded. Describe behaviour, not a list
  of every function touched. Bad: "Updated `parse()`, `validate()`, `format()` in
  `src/a.ts`, `src/b.ts`, `src/c.ts`." Good: "The parser now rejects empty input
  instead of crashing; see the new test."
- Link the issue (`Fixes #123`, `owner/repo#123`, `GH-123`, or the full issue URL), always
  when `require-linked-issue` is on, and whenever an issue exists. Never reference an issue
  number you didn't verify.
- If the repo has a PR template, fill it in:
  - Keep **every heading exactly as written** (same `#` level and text). Don't delete
    sections; write "N/A" if one doesn't apply.
  - In a section with multiple checkboxes (e.g. "Type of change"), tick **exactly one**.
  - In sections listed as strict (often checklists like "I have tested…"), tick
    **every** checkbox, and only if it's true. Do the thing, then tick it.
  - Don't add your own extra `##` sections if `max-additional-pr-template-sections` is set.
  - Never submit the template unchanged.
- Avoid `blocked-terms` from the repo config (case-sensitive, checked outside HTML comments).
  Common ones: "Generated with", "As an AI", "I hope this helps", "Certainly!".
- Skip slop patterns even when no rule names them: marketing adjectives ("robust",
  "seamless", "comprehensive", "enhanced"), long "Changes" bullet lists restating the diff,
  "Benefits"/"Impact" essays, headings for a three-sentence PR, and claims of testing you
  didn't run.

A good default shape (when there's no template):

```
<1–3 sentences: what was wrong / what this changes, and why.>

Fixes #123

Testing: <the exact command you ran, or how a reviewer can verify it.>
```

## 5. Things the code can't fix (tell the user)

Some checks look at the account, not the PR. Flag these to the user if they apply;
don't try to work around them:
- Ask the user to keep **"Allow edits by maintainers"** ticked when opening the PR
  (`maintainer_can_modify`). With `gh pr create` it's on by default for forks; don't pass `--no-maintainer-edit`.
- Account requirements: older than 30 days, public profile, at least 4 of these profile
  signals filled (name, company, blog, location, email, hireable, bio, twitter, followers, following, public),
  no more than 6 forks in 24h, and at least 30% of their PRs across GitHub merged.
- Spam-looking usernames: all digits, 3+ consecutive digits, or an `ai` segment (`foo-ai`).
- Maintainers (OWNER/MEMBER/COLLABORATOR), common bots, and PRs labelled `exempt` skip all checks.

Never open many PRs in quick succession across repos, and never spam forks.
That pattern is exactly what the account checks catch.

## 6. Preflight before pushing (required)

Write the PR body to a file, then run:

```bash
python3 <skill-dir>/scripts/preflight.py --repo . --base origin/main \
  --title "fix(parser): handle empty input" --body-file /tmp/pr_body.md
```

The script uses the repo's own anti-slop config if found and re-implements every locally
checkable rule with the action's exact regexes. It exits with 1 if anything fails.
**Fix every FAIL, then rerun until it reports 0 failing checks.** Only then push and open the PR.
When reporting back to the user, mention the preflight result and any account-level
items from section 5 they should check.
