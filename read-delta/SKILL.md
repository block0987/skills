---
name: read-delta
description: "Follow a growing UTF-8 log with a persistent cursor and detect rotation."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/cursor.py" worker.log --cursor reader.pos --budget 2048
```

Add `--tail` only to skip older bytes on first use. Repeat while `more` is true. Join `midline` and `continuation` fragments. Pending bytes await a write. Use separate cursors per reader, `--peek` to preview or `--raw` for bytes. Rotation restarts at zero. Sampled anchors can miss rewrites.
