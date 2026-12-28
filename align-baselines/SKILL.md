---
name: align-baselines
description: "Measure text baseline offsets within rows or against a grid in measure-layout JSON."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/align.py" view.json --width 390 --row "#price" "#currency" --ref "#price" --outliers
```

Positive dy moves down. Use `--step 4` instead of a row for grid drift. Without either, overlapping siblings form groups. Check wrapping and font metrics before adding offsets. Remeasure after adjusting alignment.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
