---
name: diff-coverage
description: "Locate uncovered additions in a Git diff using coverage.py JSON or LCOV."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/changed.py" coverage.json --gaps --base main...HEAD
```

Run at the Git root with coverage from the target tree. Use `--staged` for the index or `--strip /ci/project` for CI paths. Inspect `miss` ranges first. Only measured additions enter the ratio. Keep unmatched and unmeasured lines separate. Untracked files are excluded.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
