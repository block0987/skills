---
name: clean-links
description: "Deduplicate public URLs from research or feed exports. Remove known campaign parameters while retaining meaningful query strings and signed URLs."
---

# Clean Links

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Read one HTTP(S) URL per line from a UTF-8 file or stdin. Preserve fragments unless `--drop-fragment` is requested. Use `--counts` to show frequency.

```sh
python3 "$SKILL_DIR/scripts/links.py" links.txt --counts
```

Drops `traffic_source` case-insensitively and keeps `source`, `ref` and `traffic_source_id`. URLs with recognized signature keys pass through unchanged. Keep the original URL for authentication.
