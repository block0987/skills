---
name: feed-changes
description: "Detect changes across local RSS, Atom or JSON feeds and deduplicate tracking URLs or standalone link lists."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/feeds.py" news.xml tech.json --state feeds.db --clean-links --summary
```

Preview first. Add `--ack --save fresh.jsonl` to save all changes and advance history. Omit `--summary` for titles. Keep the database. Shared URLs collapse by default. For distinct bulletins on one URL use `--identity id` with stable file paths and separate history. Invalid feeds abort the batch. XML encoding declarations include Shift_JIS.

`--clean-links` removes known tracking fields for matching. JSONL keeps original URLs. Keep identity and cleaning options fixed for each history. For a standalone UTF-8 list, run `python3 "$SKILL_DIR/scripts/links.py" links.txt --save unique.txt`. Recognized signed URLs remain intact. Verify originals before sharing.

Page an unchanged preview with `--budget` and `--offset`. After acknowledgement, read the saved JSONL.
