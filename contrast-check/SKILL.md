---
name: contrast-check
description: "Compute contrast ratios for CSS text over translucent solid backgrounds. Flag likely low-contrast text from measure-layout snapshots or compare two colors directly."
---

# Text Contrast

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Pass hex or comma-separated rgb()/rgba(). The default canvas is opaque white. Snapshot thresholds use 4.5 for regular text and 3 for large text. Inspect skipped gradients, overlays, shadows, visual states and image backgrounds in a rendered view.

```sh
python3 "$SKILL_DIR/scripts/contrast.py" --colors '#777' '#fff'
python3 "$SKILL_DIR/scripts/contrast.py" view.json --width 390 --all
```
