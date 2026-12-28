---
name: clean-links
description: "Remove tracking parameters and deduplicate HTTP links while retaining recognized signatures."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/links.py" links.txt --save unique.txt
```

Pass one UTF-8 URL per line or pipe stdin. Use a new output file for counts-only feedback. Omit `--save` to preview, add `--counts` for frequencies. Keep originals for authentication. Fragments survive unless `--drop-fragment` is set.

Page an unchanged preview with `--budget` and `--offset`.
