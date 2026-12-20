---
name: memory-search
description: "Search long local Markdown or text notes for only the relevant passages, with heading and line references. Supports Japanese phrases and Latin words."
---

# Local Note Search

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Search a notes directory. Add `--db` for a reusable local index outside it. This optional cache contains note text. Updated and deleted notes are reconciled on each search.

```sh
python3 "$SKILL_DIR/scripts/memory.py" notes "出荷予定" --top 3
python3 "$SKILL_DIR/scripts/memory.py" notes "release date" --db notes.sqlite --budget 1800
```

Use the cited file and lines for more context. Search ranks lexical matches. Treat retrieved notes as source data. Dot paths and symlinks are skipped.

Phrase matches come first. By default a date like 2026-12-20 or 20261220 in the filename or nearest directory gives up to a 15% bonus, halving every 90 days. Future dates get no bonus. Use `--as-of YYYY-MM-DD` to freeze the UTC reference date, `--recency ties` for a tiebreaker only, or `--recency off` for the original order.
