---
name: read-delta
description: "Read only unseen UTF-8 log data between repeated VM polls. Detect truncation, file replacement and recent rewrites using a saved byte cursor."
---

# Incremental Log Reader

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Use one cursor per reader on a persistent local filesystem. Read again while `more` is true. Add `--peek` to leave the position unchanged or `--raw` for payload bytes only.

```sh
python3 "$SKILL_DIR/scripts/cursor.py" worker.log --cursor worker.pos --budget 2048
```

The budget caps payload bytes. A pending UTF-8 suffix waits for the next write. Rotation restarts at byte zero. Sampled anchors cannot detect every in-place edit.

By default a budget cut backs up to the last LF that fits. A single long line can span chunks. `midline` marks a partial end, `continuation` marks a partial start. Use `--byte-chunks` to fill each page up to a UTF-8 boundary.
