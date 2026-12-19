---
name: diff-lockfiles
description: "Summarize dependency version and instance count changes in package-lock.json, Cargo.lock, uv.lock or poetry.lock during dependency review."
---

# Lockfile Diff

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Compare two files or a working file against a Git revision.

```sh
python "$SKILL_DIR/scripts/locks.py" package-lock.json --base HEAD
python "$SKILL_DIR/scripts/locks.py" old.lock uv.lock --package httpx
```

Read `#` as count-only churn. This view omits sources, integrity and edges. npm skips workspace links and root records. TOML includes all package records.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
