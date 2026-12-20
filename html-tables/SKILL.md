---
name: html-tables
description: "Extract a selected table from saved HTML into CSV, expanding row and column spans while avoiding unrelated page content."
---

# HTML Tables

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

List tables first, then pick the 1-based table number. Use a fresh path for full CSV output. CSV output prefixes formula-like cells with an apostrophe. Ordinary signed numbers stay numeric.

```sh
python3 "$SKILL_DIR/scripts/tables.py" prices.html
python3 "$SKILL_DIR/scripts/tables.py" prices.html --table 2 --save prices.csv
```

Use `--raw-cells` only for non-spreadsheet processing. For spreadsheets, import columns as text. Reopening or re-exporting CSV can change how cells are interpreted.

UTF-8 is preferred. For legacy pages use `--encoding cp932`. Detected interstitials and empty inputs return `status=unavailable` with exit 3. Treat these as missing evidence.
