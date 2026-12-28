---
name: triage-output
description: "Group build failures and lint codes from logs or commands while preserving the exit status."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/triage.py" --log build.log --by-code
```

Use for concise Ruff or TypeScript diagnostics. Read an instance with `--log build.log --line 138 -C 5`. To run once and retain raw output, pass `--save NEW.log -- COMMAND ARGS`. Inspect saved logs for clipping or overflow. Use `--offset` on the saved log only.
