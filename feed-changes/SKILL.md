---
name: feed-changes
description: "Compare saved RSS, Atom and JSON Feed snapshots across scheduled runs. Distinguish new items from revised content and suppress timestamp-only changes."
---

# Feed Changes

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Preview against a local SQLite history. To advance history, pass `--ack --save FILE`. This writes every change to a fresh JSONL file even when stdout is paged.

```sh
python3 "$SKILL_DIR/scripts/feeds.py" tech.xml news.json --state feeds.db
python3 "$SKILL_DIR/scripts/feeds.py" tech.xml news.json --state feeds.db --ack --save digest.jsonl
```

Use one history per feed set. A missing item does not mean deletion. Keep the database across runs.

Use local XML with a valid encoding declaration (including Shift_JIS or CP932), UTF-8 JSON Feed, or BOM-marked Unicode XML. A malformed input aborts the full batch without advancing the history. A missing history is previewed in memory.

Plain Atom and JSON Feed text preserves literal angle brackets. When different bulletins share a link, use `--identity id` with stable input paths and a separate history. The default still coalesces duplicate URLs.
