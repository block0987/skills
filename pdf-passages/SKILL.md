---
name: pdf-passages
description: "Find physical pages and short passages in searchable PDFs."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/pdf.py" report.pdf --find 回答者数 --counts
```

Use Poppler pdftotext or pypdf. Remove `--counts` and add `--pages 8-10 --chars 500` for context. Repeat `--find` for alternatives. Inspect scans, figures and column order in the original.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
