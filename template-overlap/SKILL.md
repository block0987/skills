---
name: template-overlap
description: "Locate shared passages and number-substituted templates across local articles."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/overlap.py" --against reference.html candidates/*.html --min 0.25 --top 8
```

Omit `--against` for all pairs. Use 2–80 distinct files. Inspect cited shared blocks before inferring dependence. Headings and boilerplate can match independently. Exit 3 means unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
