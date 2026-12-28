---
name: x-post-reader
description: "Parse a saved X oEmbed, Markdown or read-public-web capture for one status ID without refetching."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/post.py" https://x.com/jack/status/20 --file saved.json
```

Matching author and body pairs collapse across sources. Verify authorship and any ID missing from plain Markdown manually. Omit `--file` for local routes. Use `--via x` for a single public oEmbed or `--via mdfromx --thread` for public context. Keep replies separate.

Page saved files with `--budget` and `--offset`.
