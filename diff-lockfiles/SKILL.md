---
name: diff-lockfiles
description: "Review npm, Cargo, uv or Poetry lockfile version changes and duplicate installs."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/locks.py" package-lock.json --base HEAD --duplicates
```

Start with splits and collapses across versions. Drop `--duplicates` for all changes or pass `old.lock uv.lock --package httpx`. The header covers all names. `#` marks count-only churn. Sources and integrity changes are outside scope. npm omits workspace links and root entries.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
