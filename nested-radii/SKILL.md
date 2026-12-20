---
name: nested-radii
description: "Calculate nested border-radius values for cards, buttons or layered surfaces using actual border-box insets. Handle percentage, elliptical and overlapping corner radii."
---

# Nested Corner Radii

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use a measure-layout snapshot or supply manual outer dimensions and insets in CSS pixels. The manual radius accepts CSS shorthand with an optional slash. Insets include borders and follow top, right, bottom, left order. A zero radius indicates a collapsed axis. Asymmetric inset ellipses are concentric approximations.

```sh
python3 "$SKILL_DIR/scripts/radii.py" --size 320 180 --outer '28px 20px / 24px 18px' --insets 8 12
python3 "$SKILL_DIR/scripts/radii.py" view.json --pair '#card' '#photo' --width 390
```
