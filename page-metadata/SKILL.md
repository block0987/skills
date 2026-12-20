---
name: page-metadata
description: "Reconcile canonical links, authors, dates and article identifiers in saved HTML. Compare JSON-LD with Open Graph and visible headings during source verification."
---

# Page Metadata

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Pass the original URL to resolve relative references. Preserve conflicting metadata and distinguish publication from modification.

```sh
python3 "$SKILL_DIR/scripts/meta.py" article.html --base https://example.org/post
```

UTF-8 is preferred. For legacy pages use `--encoding cp932`. Detected interstitials and empty inputs return `status=unavailable` with exit 3. Treat these as missing evidence.

Dates with explicit UTC offsets are compared within each JSON-LD object or a unique Open Graph pair. Earlier modification can reflect editing before publication. Keep both source timestamps.
