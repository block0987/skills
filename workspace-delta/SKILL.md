---
name: workspace-delta
description: "Detect created, changed, moved or missing files between two workspace snapshots."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/delta.py" save results before.json
python3 "$SKILL_DIR/scripts/delta.py" compare results before.json --summary
```

Store the snapshot outside the scanned tree. Repeat `--exclude GLOB` at save time. Remove `--summary` for paths. Unique content matches suggest moves. Each scan reads regular files, skipping links and caches.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
