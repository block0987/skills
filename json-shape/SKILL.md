---
name: json-shape
description: "Profile JSON or JSONL payloads for paths, missing keys, nulls and mixed types without dumping records. Retrieve individual values on demand."
---

# JSON Shape

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Use `--at` to profile a subtree or `--get` for a value using JSON Pointer syntax.

```sh
python "$SKILL_DIR/scripts/shape.py" events.jsonl --depth 4
python "$SKILL_DIR/scripts/shape.py" response.json --at /items
python "$SKILL_DIR/scripts/shape.py" response.json --get /items/0/id
```

Missing counts use parent objects only. JSONL streams by line. Single JSON loads in memory.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
