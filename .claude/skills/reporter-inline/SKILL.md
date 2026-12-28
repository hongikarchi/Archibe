---
name: reporter-inline
description: Record a just-shipped change — verify the PR closes its GitHub Issue, file deferred follow-ups as issues, conditionally annotate docs/algorithm.md. Runs in the main session BEFORE `git-publish` admin squash merge so the audit ships in the SAME PR as the work — eliminates separate reporter PRs. Supersedes the `reporter` agent for routine session-end housekeeping.
---

# reporter-inline — audit recorded in same PR as work

Use this skill after `git-commit` creates the code commit on a feature branch, and BEFORE `git-publish` ships the PR. The audit is keyed on the stable **TASK ID** (e.g. `SNS-RESULTS-UI-1`) — the GitHub PR# is NOT needed at write-time: `gh pr merge` auto-stamps `(#N)` onto the squash commit, recoverable from `git log`, so cite the PR# only as an optional backfill. When the audit changes a file, it lands as an additional commit on the same feature branch, squashed together with the code into a single PR.

**Pipeline position**:
```
front-maker/back-maker → code commit (git-commit) → [REPORTER-INLINE HERE] → audit commit (git-commit) → git-publish (push + PR open + admin squash)
```

Result: 1 PR carrying both code + audit. No separate reporter PR cycle.

**(The `reporter` agent was removed 2026-05-31 — this skill replaces it.)**

---

## Hard scope — issues and one doc

Read git state for context. NEVER run state-mutating git/gh commands in this skill:
- ❌ `git commit`, `git push`, `git rebase`, `git checkout -b`
- ❌ `gh pr create`, `gh pr merge`, `gh pr close`

You write only:
- GitHub Issues, and the `Closes #N` lines of the PR body (Step 2)
- Conditionally: `docs/algorithm.md` and the generated `docs/algorithm-hyperparameters.md` (per Step 3 narrow scope)

Then STOP. The main session's next step is the `git-commit` skill when a file changed, then `git-publish`.

---

## Step 0 — Preconditions

Verify all are true:
- Current branch is `feature/*` (not main/develop). Abort otherwise.
- A code commit already exists on this branch ahead of `origin/develop`.
- No PR is needed yet — this skill runs BEFORE `git-publish`. The audit is keyed on the TASK ID; the GitHub PR# is optional (backfilled once known).
- The change you're auditing is "audit-worthy" — anything more than a typo / trivial whitespace fix. For genuinely trivial changes (single-character typo, comment fix), **skip this skill** entirely.

---

## Step 1 — Gather information

```bash
git log -1 --stat                        # last commit + files
git diff HEAD~1 --name-only               # files changed
TZ=Asia/Seoul date '+%Y-%m-%d %H:%M KST'  # writer time in KST
git rev-parse --short HEAD                # current feature branch tip
git rev-parse --abbrev-ref HEAD           # branch name
```

---

## Step 2 — Close / file issues (tracking lives in GitHub Issues since 2026-10-07)

`Task.md` no longer carries `## Now` / `## Next` / `## Done`; do not add them back.
Use `gh` (read `Task.md` § Workflow Rules for the ID + label conventions).

### 2a. Make sure the PR closes its issue

- Find the issue: `gh issue list --label now` (or `--search "<ID>"`). If the work had
  no issue (small standalone fix), create one now so the history has a record:
  `gh issue create --title "<ID> — <Korean title>" --label priority:medium,area:<x> --body "<one paragraph>"`.
- The PR body MUST contain `Closes #N` (one line per issue). `git-publish` Step 3 puts
  it in the template; if the PR already exists, `gh pr edit <PR> --body-file -`.
- Remove the `now` label when the PR is opened: `gh issue edit N --remove-label now`.

### 2b. Deferred follow-ups → new issues

For every `Deferred: …` note the session produced (fix-loop leftovers, review MINORs
that did not ship): `gh issue create` with the next free `<SURFACE>-<TOPIC>-<N>` ID,
Korean title ≤ 25 chars, body = the note + file:line, labels `priority:medium` (or
`priority:high` if the note says urgent, `priority:low` + `deferred` if the user parked
it) + `area:<surface>`. Skip if an open issue with the same title already exists.

### 2c. Session-start reminders

Something the next session must see first → `gh issue create --label session-start-todo`
(or add the label to the relevant issue). Never write `SESSION-START-TODO` into `Task.md`.

---

## Step 3 — Sync `docs/algorithm.md` (conditional)

Run ONLY if the commit touched any of:
- `backend/config/settings.py` (`RECOMMENDATION` dict specifically)
- `backend/apps/recommendation/engine.py`
- `backend/apps/recommendation/views.py` (algorithm-relevant — phase transitions, convergence, swipe processing, fallback, MMR)

If diff doesn't touch any of those, skip this entire step.

**The write-permission contract is `AGENTS.md` § Data rules.** Values are never hand-copied:

- (a) `RECOMMENDATION` changed → run `make hyperparams` (`python tools/gen-hyperparams.py`) and commit the regenerated `docs/algorithm-hyperparameters.md`. CI fails if it is stale. A key without a code comment shows up under "Undocumented keys" — add the comment in `settings.py`, not in the doc.
- (b) Behaviour of a phase / formula / edge case changed → append ONE line `_(Updated YYYY-MM-DD <sha_short>: <what changed>)_` at the END of the semantically matching section of `docs/algorithm.md` (e.g. convergence fix → "Convergence Detection"); no matching section → skip.
- (c) Bump the `**Last verified against code:**` line near the top of `docs/algorithm.md`.
- Forbidden: rewriting theory, removing content, adding sections, editing `docs/algorithm-hyperparameters.md` by hand, touching other `docs/*` files (admin-owned, PR-edited). If an edit would cross this, STOP and surface it.

---

## Step 4 — Report

```
REPORTER-INLINE: DONE
Closes: #<N>[, #<N>]
Deferred → issues: <#N, … | none>
algorithm.md sync: <SKIPPED | the parts of Step 3 applied>
```

---

## Rules

- `Task.md` holds only the conventions: record nothing there.
- All `docs/*` files except the two of Step 3 are admin-owned (PR-edited).
- Every human-facing timestamp is `YYYY-MM-DD HH:mm KST`.

---

## Related skills
- `git-commit` — runs AFTER this skill to commit the audit changes.
- `git-publish` — runs AFTER `git-commit` to push and squash-merge.
