---
name: workspace-delta
description: "Find newly created, modified, moved or missing files after VM jobs, including workspaces without Git. Compare content hashes across copies."
---

# Workspace Changes

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Keep the snapshot outside the scanned directory. Use the same root scope when comparing. Repeat `--exclude` for relative path globs.

```sh
python3 "$SKILL_DIR/scripts/delta.py" save results before.json
python3 "$SKILL_DIR/scripts/delta.py" compare results before.json --budget 2000
```

Moves are unique content matches. Links and cache directories are skipped. Every comparison reads the regular files. Page with `--offset` on unchanged input.
