---
name: x-post-reader
description: "Read a public X or Twitter post when the normal view is blank or JavaScript-only. Resolve the URL, use X oEmbed or mdfromx, or parse a saved response."
---

# Public X Posts

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

List routes locally first. Use `--via x` for X oEmbed. For a public thread, `--via mdfromx --thread` sends only handle and ID to mdfromx. Inspect a saved response with `--file`.

```sh
python3 "$SKILL_DIR/scripts/post.py" https://x.com/jack/status/20
python3 "$SKILL_DIR/scripts/post.py" https://x.com/jack/status/20 --via x
```

Cite the canonical post. Keep quoted posts and replies separate. Report unavailable or partial text. Page saved output with `--offset`.
