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
