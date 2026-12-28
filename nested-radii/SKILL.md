---
name: nested-radii
description: "Calculate inner CSS border radii from an outer box and insets or a measure-layout pair."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/radii.py" view.json --pair "#card" "#photo" --width 390 --css
```

Omit `--css` to inspect current radii and deltas. For manual input use `--size 320 180 --outer "28px 20px / 24px 18px" --insets 8 12`. Insets follow CSS shorthand and include borders. Asymmetric ellipses are approximate.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
