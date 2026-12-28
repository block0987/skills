---
name: slice-notebook
description: "Search or diff Jupyter source cells without execution metadata or embedded output."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/cells.py" model.ipynb --find "fit("
```

Read hits as cell:line, then replace the filter with `-c 4 -c 8`. Use `--before old.ipynb` to locate changed blocks and add `--patch` for source diffs. Moved cells can appear as deletions and insertions.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
