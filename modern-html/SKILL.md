---
name: modern-html
description: "Find HTML controls, labels and image markup worth revisiting with WebDX support data."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/markup.py" index.html --group --offline
```

Expand one feature with `--feature img` instead of `--group`. Inspect actual LCP, form ownership and keyboard behavior. Omit `--offline` to request matching WebDX IDs or use `--data-dir features` for local status files.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
