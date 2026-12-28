---
name: page-changes
description: "Compare saved pages and isolate changes to a term or link destination."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/changes.py" old.html new.html --links --find deadline
```

Compare captures of the same URL. Read both sides of matching regions. Omit `--find` for all edits. Source lines refer to each file separately. Use `--encoding cp932` if needed. Exit 3 means a capture was unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
