---
name: diff-records
description: "Compare CSV, TSV or JSON/JSONL exports by unique key, with per-field counts and decimal tolerance."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/records.py" old.csv new.csv -k id --field amount --numeric amount --atol 0.01 --examples 0
```

Repeat `-k` for composite keys. If any key is absent or blank, `--fallback-key url` switches both files to URL identity. Duplicates fail. Match key types across files. Repeat `--field` to limit comparisons or omit it for all columns. Remove `--examples 0` for IDs and add `--values` only for shareable data.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
