---
name: diff-coverage
description: "Find newly added or modified lines missing tests by joining a Git diff to coverage.py JSON or LCOV."
---

# Changed Line Coverage

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Use a report from the exact target tree. Run at the Git root.

```sh
python "$SKILL_DIR/scripts/changed.py" coverage.json
python "$SKILL_DIR/scripts/changed.py" lcov.info --base main...HEAD --strip /ci/project
```

Use `--staged` for the index. Count only measured added lines in the ratio. Check unmatched paths and unmeasured lines separately. Untracked files are outside the diff.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
