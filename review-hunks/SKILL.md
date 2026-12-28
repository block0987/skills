---
name: review-hunks
description: "Index a large Git diff and read only selected hunks by ID."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/hunks.py" --files --untracked
```

Run at the Git root. Narrow to a path without `--files`, then add `--show ID` with the same revision and context. Default compares HEAD to the worktree. Use `--staged` or `--base main...HEAD` as needed. Untracked files contribute names only.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
