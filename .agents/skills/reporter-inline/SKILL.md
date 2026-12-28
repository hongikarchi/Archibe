---
name: reporter-inline
description: Record a just-shipped change — PR closes its GitHub Issue, deferred follow-ups become issues — before publishing, in the same PR as the work. Codex pointer to .claude/skills/reporter-inline/SKILL.md.
---

# reporter-inline (Codex pointer)

**Read and follow `.claude/skills/reporter-inline/SKILL.md`.** Nothing in it is
Claude-specific. Key facts:

- `docs/algorithm.md`: only the narrow writes listed in `AGENTS.md` § Data rules
  (dated `_(Updated …)_` one-liners + the "Last verified" line). Values are never
  copied: run `make hyperparams` to regenerate `docs/algorithm-hyperparameters.md`.
- When the audit changed a file, commit it with `git-commit` on the same feature branch so it squashes into
  the same PR; then the publish gate applies (`git-publish`).
- Tracking lives in GitHub Issues (since 2026-10-07): the PR body carries `Closes #N`;
  deferred follow-ups become new issues. `Task.md` holds only the conventions.
