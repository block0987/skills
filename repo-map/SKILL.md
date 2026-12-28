---
name: repo-map
description: "Orient in a monorepo by directory size, manifests and candidate entry points."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/outline.py" . --ext py --largest 8
```

Drill into one directory with `src --files`. Omit filters to see manifest and entry hints. Git includes nonignored untracked files. The filesystem fallback skips common build folders. Both omit .hatch-browser by default and accept repeated `--exclude-dir NAME`.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
