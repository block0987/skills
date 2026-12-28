---
name: web-alternates
description: "Discover publisher feed and alternate-format URLs in saved HTML without network requests."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/alt.py" https://example.org/story --html saved.html --feeds
```

Omit `--feeds` for canonical and language alternatives. Use `--readers` only on public query-free permalinks. Check the original title and date before relying on any route. Candidates have not been fetched.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
