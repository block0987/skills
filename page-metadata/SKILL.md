---
name: page-metadata
description: "Check publication and modification dates, canonical URLs or author metadata in saved HTML."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/meta.py" article.html --dates
```

Check time zones before interpreting an earlier edit. Compare like records within each JSON-LD object or unique Open Graph pair. Drop `--dates` and add `--base URL` for links and bylines. Exit 3 means unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
