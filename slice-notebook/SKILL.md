---
name: slice-notebook
description: "Navigate or diff Jupyter notebooks by source cell while ignoring embedded images, outputs and execution metadata."
---

# Notebook Source

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Use the 1-based cell list, then extract source or compare versions without execution.

```sh
python "$SKILL_DIR/scripts/cells.py" model.ipynb
python "$SKILL_DIR/scripts/cells.py" model.ipynb -c 4 -c 8
python "$SKILL_DIR/scripts/cells.py" model.ipynb --before old.ipynb --patch
```

Read saved error names as historical. Diffs align cell type and text. Moves can appear as deletion and insertion.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
