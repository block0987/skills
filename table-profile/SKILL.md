---
name: table-profile
description: "Flag nulls, mixed types, leading zeros and ragged rows in CSV or TSV before import."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/profile.py" data.csv --issues --null NA
```

Use `--encoding cp932` for legacy exports. Check ragged record end lines. Drop `--issues` for all columns. Add `--ranges` for numeric extremes. Distinct counts use hashed non-null raw fields up to `--distinct`.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
