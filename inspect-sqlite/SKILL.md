---
name: inspect-sqlite
description: "Inspect SQLite foreign keys and indexes or compare migration DDL without reading data rows."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/schema.py" app.db --relations -t orders
```

Read outbound and incoming references. Omit `--relations` for columns and indexes. Compare stored SQL with `app.db --before previous.db --ddl`. Formatting alone can change the diff. Connections are read-only.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
