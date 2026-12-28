---
name: feed-changes
description: "Detect new and revised items in local RSS, Atom or JSON Feed files across runs."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/feeds.py" news.xml tech.json --state feeds.db --summary
```

Preview first. Add `--ack --save fresh.jsonl` to save all changes and advance history. Omit `--summary` for titles. Keep the database. Shared URLs collapse by default. For distinct bulletins on one URL use `--identity id` with stable file paths and separate history. Invalid feeds abort the batch. XML encoding declarations include Shift_JIS.

Page an unchanged preview with `--budget` and `--offset`. After acknowledgement, read the saved JSONL.
