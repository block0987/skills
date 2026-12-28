---
name: junit-failures
description: "Separate regressions, new failures and recoveries across JUnit XML shards."
---

Python 3.11+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/junit.py" now.xml --before old.xml --regressions
```

Repeat `--before` for shards with matching scope. Add `--show 1` for cases and a trace. Keep filters fixed for group IDs. Mixed means pass and failure share a case identity. Drop `--regressions` for persistent failures and absent or skipped cases.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
