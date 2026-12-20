---
name: page-changes
description: "Compare two saved versions of a web page, article or text file. Report changed passages and link targets while skipping navigation noise."
---

# Page Changes

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Compare UTF-8 files from the same URL. Use `--links` to include changed destinations. Read the printed old and new source lines to check context.

```sh
python3 "$SKILL_DIR/scripts/changes.py" yesterday.html today.html --links
```
