---
name: modern-html
description: "Review saved HTML for native elements, image loading, responsive sizing, form semantics and built-in interactive controls. Fetch current WebDX support for each relevant feature."
---

# Modern HTML

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use UTF-8 markup. Review source line candidates against runtime behavior, keyboard access and the actual LCP image. Only matched feature IDs go to WebDX. Use `--offline` for pinned facts or `--data-dir` for a local WebDX checkout.

```sh
python3 "$SKILL_DIR/scripts/markup.py" index.html
python3 "$SKILL_DIR/scripts/markup.py" view.html --offline
```
