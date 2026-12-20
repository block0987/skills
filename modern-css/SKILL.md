---
name: modern-css
description: "Review CSS source for modern responsive sizing, logical properties, text wrapping and layout simplifications. Refresh WebDX support for matching candidates."
---

# Modern CSS

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Pass a UTF-8 stylesheet. The scanner groups declarations by rule, including nested rules. Review the cascade, writing mode and fallback requirements before editing. CSS preprocessor syntax and runtime variables need manual review.

```sh
python3 "$SKILL_DIR/scripts/styles.py" app.css
python3 "$SKILL_DIR/scripts/styles.py" print.css --offline
```

Only matched feature IDs go to WebDX. `--offline` keeps the run local. For updated facts without network use `--data-dir` with WebDX .yml.dist files.

Check 100vw overflow at desktop scrollbar widths, physical text alignment against writing direction, and static min/max media bounds against equivalent inclusive ranges. Existing range syntax is left alone.
