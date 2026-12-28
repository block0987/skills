---
name: inspect-data
description: "Profile CSV and JSON quality, inspect SQLite relationships or compare keyed records across exports."
---

Set S to this skill's absolute scripts directory. Use the matching Python 3.11+ command. Start with counts when values are private.

```sh
python3 "$S/columns.py" export.csv --issues --null NA
python3 "$S/shape.py" events.jsonl --lines --issues
python3 "$S/schema.py" app.db --relations -t orders
python3 "$S/records.py" old.csv new.csv -k id --field amount --numeric amount --atol 0.01 --examples 0
```

Check missing fields separately from nulls. Drop `--issues` for the schema. CSV supports `--encoding cp932` and `--ranges`. Preserve leading zeros in identifiers. Use `--get /0/status` for a JSON pointer. SQLite opens read-only. Compare stored SQL with `--before old.db --ddl`.

Compare CSV, TSV or JSON exports by typed unique keys. Repeat `-k` for composite keys. `--fallback-key url` switches both inputs if a primary key is absent or blank. Resolve duplicate keys before drawing conclusions. Only request `--values` for shareable data. For more output follow the printed `--offset`.
