---
name: article-signals
description: "Locate AI or commercial disclosures and repeated passages in saved articles."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/signals.py" article.html --body --url https://note.com/author/n/n123
```

Drop `--body` to include site notices. Verify quotations and negations at the cited lines. Generator metadata describes publishing software. Wording alone cannot establish authorship. Use `--encoding cp932` if needed. Exit 3 means unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
