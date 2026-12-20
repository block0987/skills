---
name: html-tables
description: "Extract a selected table from saved HTML into CSV, expanding row and column spans while avoiding unrelated page content."
---

# HTML Tables

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

List tables first, then pick the 1-based table number. Use a fresh path for full CSV output. Cells contain source text. Import as text when opening in a spreadsheet.

```sh
python3 "$SKILL_DIR/scripts/tables.py" prices.html
python3 "$SKILL_DIR/scripts/tables.py" prices.html --table 2 --save prices.csv
```
