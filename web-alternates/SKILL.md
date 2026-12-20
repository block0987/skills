---
name: web-alternates
description: "Find alternate public versions of a web page when the primary URL fails to render. Discover publisher feeds, canonical pages, alternate formats and reader routes."
---

# Alternate Web Formats

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Supply the public URL and optionally saved HTML. The script only prints candidate routes. Use the original publisher first. Add `--readers` for public query-free pages suitable for third-party conversion.

```sh
python3 "$SKILL_DIR/scripts/alt.py" https://example.org/story --html saved.html --readers
```

Verify title and publication date against the original. Omit private or signed URLs. An access denial is not evidence about the content.
