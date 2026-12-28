---
name: office-slice
description: "Inspect DOCX paragraphs, PPTX slides or XLSX sheets on a VM without Office. Find relevant text and retrieve numbered excerpts."
---

# Office File Reader

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

List available parts, then select a 1-based slide or sheet. Use `--start` and `--end` for paragraph numbers or worksheet rows. Use `--find` for a literal match.

```sh
python3 "$SKILL_DIR/scripts/office.py" data.xlsx --list
python3 "$SKILL_DIR/scripts/office.py" data.xlsx --part 2 --start 5 --end 18
python3 "$SKILL_DIR/scripts/office.py" slides.pptx --find "forecast"
```

Read raw XML values. Dates can be serial numbers. Formulas use saved caches unless `--formulas` is set. No rendering, OCR or recalculation. Page with `--offset`.
