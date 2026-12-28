---
name: layout-overflow
description: "Locate the first boxes that spill outside narrow viewports, horizontal scrolling containers and clipped text. Compare responsive breakpoints from measure-layout JSON."
---

# Layout Overflow

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Inspect the first escaping ancestor before editing its children. Check intentional carousels, off-canvas navigation and ellipses in the browser. Scroll measurements are integer CSS pixels. Pseudo-elements can contribute without a node of their own.

```sh
python3 "$SKILL_DIR/scripts/overflow.py" view.json --tolerance 1
python3 "$SKILL_DIR/scripts/overflow.py" view.json --width 390 --vertical
```
