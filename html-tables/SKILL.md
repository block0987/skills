---
name: html-tables
description: "Extract rows from saved HTML tables with rowspan and colspan expanded to CSV."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/tables.py" prices.html --table 2 --find Tokyo
```

List tables by omitting both options. A new `--save FILE` receives all matching rows, possibly without headers. Drop `--find` for the full table. Spreadsheet guards prefix formula-like fields. Use `--raw-cells` only outside spreadsheets. Exit 3 means unavailable.

Page with `--budget` and `--offset`, omitting `--save` on subsequent reads.
