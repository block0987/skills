---
name: pdf-passages
description: "Locate a figure, phrase or quantitative claim in a text PDF. Extract short page-numbered evidence windows or inspect a specific range without reading the whole report into context."
---

# PDF Passages

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use pdftotext (Poppler) or pypdf. Page numbers count physical pages from one. This searches the text layer. Check charts, multi-column reading order and scanned pages in the original.

```sh
python3 "$SKILL_DIR/scripts/pdf.py" report.pdf --find 'sample size' --find '回答者数'
python3 "$SKILL_DIR/scripts/pdf.py" report.pdf --pages 8-10 --chars 800
```
