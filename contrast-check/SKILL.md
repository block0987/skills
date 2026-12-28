---
name: contrast-check
description: "Measure solid text contrast from CSS colors or group repeated failures in measure-layout JSON."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/contrast.py" view.json --group
```

For one pair use `--colors "#777" "#fff"`. Remove `--group` for every failing selector. Defaults are 4.5 for normal and 3 for large text. Review skipped effects, images and overlays visually.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
