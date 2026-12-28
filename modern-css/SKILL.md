---
name: modern-css
description: "Identify CSS modernization candidates by rule and check relevant WebDX support."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/styles.py" app.css --group --offline
```

Expand with `--feature viewport-units` in place of `--group`. Check cascade and writing direction. Verify actual overflow at scrollbar widths. Drop `--offline` to request matching feature IDs or use `--data-dir features` for local WebDX files.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
