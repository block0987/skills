---
name: json-shape
description: "Locate missing, nullable or mixed-type paths in JSON and JSONL before extracting specific values."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/shape.py" events.jsonl --issues
```

Missing counts use object parents. Check depth and path skips. For a nested response use `response.json --at /items` for a subtree or `--get /items/0/id` for a value. Escape slash as `~1` in pointers. JSONL streams per record.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
