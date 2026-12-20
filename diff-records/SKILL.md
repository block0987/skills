---
name: diff-records
description: "Compare CSV, TSV, JSON arrays or JSONL exports by unique keys to find row and field changes after a pipeline edit."
---

# Record Diff

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Repeat `-k` for composite keys. Use `--examples 0` for counts only. Keys are visible in examples.

```sh
python "$SKILL_DIR/scripts/records.py" old.csv new.csv -k id --numeric amount --atol 0.01
python "$SKILL_DIR/scripts/records.py" a.jsonl b.jsonl -k region -k id --ignore updated --values
```

Keep keys type-consistent. CSV fields are strings. Only named numeric columns get decimal tolerance. Both inputs are indexed in memory.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.

If a GUID is absent or blank, add `--fallback-key url` to switch both files to URL keys. Repeat for a composite fallback. Output shows the selected key. Duplicate keys, missing fallback values and non-scalar keys are errors.
