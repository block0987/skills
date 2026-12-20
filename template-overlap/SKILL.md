---
name: template-overlap
description: "Find reused passages and repetitive heading structures across a batch of saved articles when investigating duplicated or mass-produced SEO content."
---

# Template Overlap

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use two to 80 local HTML, Markdown or text files. Compare exact and number-masked character shingles. Inspect a shared passage before treating a similarity as meaningful. Common specifications, licensed copies and boilerplate can overlap.

```sh
python3 "$SKILL_DIR/scripts/overlap.py" articles/*.html --min 0.25 --top 8
```
