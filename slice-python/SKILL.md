---
name: slice-python
description: "Find Python signatures, enclosing definitions and local references without importing code."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/symbols.py" src/api.py --find send
```

Replace the substring with `-s Client.send --refs` for source and possible references or `--line 72` for the innermost definition. Use `--imports` for module imports. Choose Python matching the source syntax.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
