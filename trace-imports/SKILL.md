---
name: trace-imports
description: "Identify tests affected by Python edits through static reverse imports, including src layouts."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/impact.py" src/pkg/api.py --tests --paths-only
```

Pass changed files at the project root. Add `--source lib` for custom import roots. Omit `--paths-only` to verify a route. Check skipped files and depth cuts. Runtime imports and fixtures can hide dependencies.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
