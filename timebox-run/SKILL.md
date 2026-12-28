---
name: timebox-run
description: "Bound a noninteractive POSIX command by time and keep its output tail on failure."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/run.py" --timeout 90 --failure-only --tail 2048 -- python3 analyze.py
```

Pass command arguments directly. Stdin is closed. Drop `--failure-only` for successful output. Use `--idle` only when silence means a stall. Timeout signals the process group and returns 124. Detached children can survive.
