---
name: repo-map
description: "Orient in an unfamiliar repository or monorepo by grouping file counts, manifests and likely entry points before opening source."
---

# Repository Map

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Start at the repository root and narrow to a directory or extension.

```sh
python "$SKILL_DIR/scripts/outline.py" . --depth 2
python "$SKILL_DIR/scripts/outline.py" src --ext py --files
```

Git lists present tracked and nonignored untracked files. The filesystem fallback skips common build and dependency directories. Entry points are filename hints.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.

Both scanners skip `.hatch-browser` unless `--include-hatch-browser` is specified. Repeat `--exclude-dir generated` for other exact directory names, including tracked content.
