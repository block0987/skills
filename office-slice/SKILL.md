---
name: office-slice
description: "Read selected XLSX columns, DOCX paragraphs or PPTX slides from local files."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/office.py" data.xlsx --part 2 --columns A,C,AA --start 5 --end 18
```

Use `--list` for 1-based sheet or slide order. Search with `--find TEXT` within the selection. Bounds select rows or paragraphs. Dates may be serials. Formula values come from caches. Use `--formulas` to inspect formulas. Text only.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
