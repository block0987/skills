---
name: triage-output
description: "Reduce verbose build, test or lint output to diagnostic groups and a tail. Use for a saved log, a pipe or a command whose exit code matters."
---

# Build Log Triage

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Read an existing log, or wrap an intended command directly. Choose a fresh path for `--save`, which preserves raw stdout and stderr together.

```sh
python "$SKILL_DIR/scripts/triage.py" --save build.log -- python -m unittest discover
python "$SKILL_DIR/scripts/triage.py" --log build.log --line 138 -C 5
```

Retain the wrapped exit status. Diagnostic matches are hints. Read the saved log for clipped lines or overflow.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
