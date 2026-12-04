# Anti-Slop rules reference

Taken from the peakoss/anti-slop source (`src/checks/*.ts`). A value of `0` or `""` means the check is off.
The repo's workflow `with:` block overrides these defaults.

| Area | Check (setting) | Default | What fails it |
|---|---|---|---|
| Strikes | `max-failures` | 4 | This many failed checks → PR closed (`close-pr: true`) |
| Branch | `blocked-source-branches` | main, master | Opening the PR from these branches (globs `*`, `**` supported) |
| Branch | `allowed-/blocked-target-branches` | off | Targeting a disallowed base branch |
| Size | `max-changed-files` | 50 | More files changed |
| Size | `max-changed-lines` | 10000 | additions + deletions exceed it |
| Quality | `require-maintainer-can-modify` | true | "Allow edits by maintainers" unticked |
| Quality | `max-negative-reactions` | off | 👎 + 😕 reactions on the PR exceed it |
| Title | `require-conventional-title` | false | Title doesn't match `^(\w+)(\([^)]+\))?!?:\s.+` |
| Description | `require-description` | true | Body is empty or whitespace |
| Description | `max-description-length` | 2500 | Body length in characters |
| Description | `max-emoji-count` | 2 | Count of `\p{Extended_Pictographic}` + `:shortcode:` in **title + body** |
| Description | `max-code-references` | 5 | Matches (URLs removed first) of file paths `(?:[\w@.-]+/)+[\w.-]+\.\w{1,10}`, `\w+(?:->\|::)\w+\(\)`, `\w{3,}\(\)` |
| Description | `require-linked-issue` | false | No `#123`, `GH-123`, `owner/repo#123` or issue URL |
| Description | `blocked-terms` | off | Case-sensitive substring in body (HTML comments ignored) |
| Description | `blocked-issue-numbers` | off | References a listed issue number |
| Template | `require-pr-template` | false | Body equals template; template heading missing (exact heading line, case-insensitive); multi-checkbox section with ≠1 ticked |
| Template | `strict-pr-template-sections` | off | Listed section missing, or any of its checkboxes missing or unticked |
| Template | `optional-pr-template-sections` | off | Sections that may be omitted |
| Template | `max-additional-pr-template-sections` | off | Too many headings not in the template |
| Commits | `max-commit-message-length` | 500 | Any non-merge commit's full message exceeds it |
| Commits | `require-conventional-commits` | false | Any subject not conventional (subjects ending `(#123)` skipped) |
| Commits | `require-commit-author-match` | true | Any commit whose GitHub author login ≠ PR author (unlinked email = "unknown" = fail) |
| Commits | `blocked-commit-authors` | off | Commit by listed login |
| Files | `blocked-paths` | README.md, SECURITY.md, LICENSE, CODE_OF_CONDUCT.md | Any change to these (trailing `/` = directory prefix) |
| Files | `allowed-paths` | off | File outside listed paths |
| Files | `allowed-file-extensions` | off | Extension not listed (dotfiles and extensionless files exempt) |
| Files | `require-final-newline` | true | Any added/modified file ends without `\n` |
| Files | `max-added-comments` | 10 | Added diff lines (all files) whose trimmed text starts with a comment prefix for that extension; lines starting `*` or `-->` not counted |
| User | `detect-spam-usernames` | true | Login all digits, has 3+ consecutive digits, or an `ai` dash-segment |
| User | `min-account-age` | 30 days | Younger account |
| User | `max-daily-forks` | 6 | More forks in a 24h window |
| User | `require-public-profile` | true | Private profile |
| User | `min-profile-completeness` | 4 | Fewer of 11 profile signals present |
| Merge | `min-global-merge-ratio` | 30% | Share of the author's PRs on GitHub that got merged |
| Merge | `min-repo-merged-prs` / `min-repo-merge-ratio` | off | History in this repo |

Comment prefixes by extension:
- `//` `/*` `*` `{/*`: c, cjs, cpp, cs, css, dart, go, h, hpp, java, js, jsx, kt, less, mjs, php, proto, rs, scala, scss, swift, ts, tsx, zig
- `#`: bash, cmake, coffee, cr, ex, jl, nim, pl, ps1, py, r, rb, sh, tf, toml, yaml, yml, zsh
- `--`: ada, elm, hs, lua, sql, vhdl
- `<!--` `-->`: htm, html, svg, xml
- all of `//`, `/*`, `*`, `{/*`, `<!--`, `-->`: astro, svelte, vue
- `;`: asm, clj, cljs, el, ini, lisp, rkt, scm
- `%`: erl, pro, sty, tex
- `!`: f, f90, f95, for

Exempt from all checks by default: author association OWNER/MEMBER/COLLABORATOR; bots
`actions-user`, `autofix-ci[bot]`, `dependabot[bot]`, `renovate[bot]`, `github-actions[bot]`; label `exempt`.
