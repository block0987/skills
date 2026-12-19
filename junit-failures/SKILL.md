---
name: junit-failures
description: "Group failed test cases in JUnit XML shards and distinguish regressions from new, skipped and missing tests across runs."
---

# JUnit Failures

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Compare the same test scope, then expand a numbered group for its cases and one trace.

```sh
python "$SKILL_DIR/scripts/junit.py" shard1.xml shard2.xml --before previous.xml
python "$SKILL_DIR/scripts/junit.py" shard1.xml shard2.xml --before previous.xml --show 1
```

Repeat `--before` for shards. Identity uses class (file or suite fallback) and case name. Mixed means pass and failure share an identity.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
