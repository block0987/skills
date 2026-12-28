---
name: table-profile
description: "Profile CSV and TSV files in one streaming pass before analysis. Check encoding, ragged rows, missing fields, leading-zero IDs, numeric ranges and bounded distinct counts without dumping records."
---

# Table Profile

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Specify `--encoding cp932` for Japanese Windows exports. Header names and aggregate counts are shown by default. Distinct counts use hashed, untrimmed fields and exclude nulls. Add `--ranges` to expose numeric extremes. Use `--null NA` to count an additional exact missing token. Quoted newlines are supported.

```sh
python3 "$SKILL_DIR/scripts/profile.py" data.csv --ranges
python3 "$SKILL_DIR/scripts/profile.py" export.tsv --encoding cp932 --null NA --distinct 1000
```
