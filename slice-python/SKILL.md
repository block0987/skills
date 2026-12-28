---
name: slice-python
description: "Extract numbered Python signatures or a class, method or nested function body by qualified name or line during code navigation."
---

# Python Symbols

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

List definitions, then request exact names or the innermost definition at a line.

```sh
python "$SKILL_DIR/scripts/symbols.py" src/api.py --imports
python "$SKILL_DIR/scripts/symbols.py" src/api.py -s Client.send --refs
python "$SKILL_DIR/scripts/symbols.py" src/api.py --line 72
```

Treat `ref?` as possible same-file references. Use an interpreter that can parse the target syntax.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
