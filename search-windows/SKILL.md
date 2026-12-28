---
name: search-windows
description: "Rank files by ripgrep matches, then read merged line-numbered excerpts."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/windows.py" "client.send(" src --counts -g "*.py"
```

Requires `rg`. Start literal, use `--regex` for patterns. Replace `--counts` with `-C 3` on a chosen path. `>` marks hits. Check window totals before relying on the default three windows per file. Raise `--per-file` or narrow the query.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
