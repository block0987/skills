---
name: align-baselines
description: "Find text that sits too high or low within a row, measure baseline drift in CSS pixels or check a vertical rhythm grid using measure-layout JSON."
---

# Baseline Alignment

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Automatic grouping compares siblings with measured baselines and overlapping boxes. Use exact selectors or node IDs to override grouping. Positive dy means move down. Prefer native baseline alignment on the row, then check line heights, wrapping and font metrics before adding offsets.

```sh
python3 "$SKILL_DIR/scripts/align.py" view.json --width 390 --row '#price' '#currency' --ref '#price'
python3 "$SKILL_DIR/scripts/align.py" view.json --step 4 --origin 0 --tolerance .5
```
