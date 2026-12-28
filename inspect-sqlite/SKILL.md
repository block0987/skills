---
name: inspect-sqlite
description: "Map SQLite schemas and foreign keys or compare catalog DDL after a migration without printing data rows."
---

# SQLite Schema

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Use a read-only connection to an existing database. Focus a table to include indexes and incoming references.

```sh
python "$SKILL_DIR/scripts/schema.py" app.db --table orders
python "$SKILL_DIR/scripts/schema.py" app.db --before previous.db --ddl
```

Read `!` as explicit NOT NULL and `PK1` as key position 1. Catalog changes compare stored SQL text, including formatting.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
