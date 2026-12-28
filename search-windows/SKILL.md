---
name: search-windows
description: "Find call sites or text references across a codebase and merge overlapping ripgrep matches into numbered excerpts."
---

# Search Windows

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Run with ripgrep (`rg`) on PATH. Use a literal by default or pass `--regex`.

```sh
python "$SKILL_DIR/scripts/windows.py" 'send(' src -g '*.py'
python "$SKILL_DIR/scripts/windows.py" 'Client.send' src/client.py -C 5 --per-file 20
```

Read `>` as a hit. Each window keeps up to 200 lines. Narrow the path or query when hits exceed the sample.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
