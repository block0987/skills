---
name: timebox-run
description: "Put a wall-clock or idle timeout on a local POSIX VM command and retain only bounded output, even when the command is very noisy."
---

# Timed Command

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Pass an intended command as arguments after `--`. Standard input is closed. Use `--idle` only when silence indicates a stall.

```sh
python3 "$SKILL_DIR/scripts/run.py" --timeout 90 --tail 2048 -- python3 analyze.py
```

Timeout returns 124 and signals the new process group. Detached processes may outlive the group. Otherwise check the child status. The tail combines stdout and stderr.
