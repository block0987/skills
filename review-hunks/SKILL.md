---
name: review-hunks
description: "Index a large Git diff by file and hunk, then expand specific edits during review or debugging."
---

# Git Hunk Review

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Run at the Git root. Default is HEAD to working tree, including staged edits.

```sh
python "$SKILL_DIR/scripts/hunks.py" --untracked
python "$SKILL_DIR/scripts/hunks.py" --show 123456abcdef
```

Use `--staged` for the index or `--base main...HEAD` for a branch. Keep the same options when expanding IDs. Untracked files contribute names only.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
