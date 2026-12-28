---
name: memory-search
description: "Retrieve cited passages from local Markdown or text notes using Japanese phrases or Latin words."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/memory.py" notes 出荷予定 --unique --top 3 --db notes.sqlite
```

Keep the optional text cache outside the notes tree. Check cited lines before acting. Exact phrases rank first. Identical excerpts collapse after ranking. Drop `--unique` to recover other sources. Dated paths get a decaying bonus. Freeze with `--as-of YYYY-MM-DD` or disable with `--recency off`. Dot paths and symlinks are skipped.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
