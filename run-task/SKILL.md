---
name: run-task
description: "Limit long POSIX jobs, estimate VM capacity, group diagnostics or read only bytes appended to a log."
---

Set S to this skill's absolute scripts directory. For an existing log start with triage or cursor. Avoid rerunning a job for context.

```sh
python3 "$S/budget.py" --ram 512 --scratch 100 --need python3 unzip --brief
python3 "$S/run.py" --timeout 90 --failure-only --save build.log -- python3 -m compileall -q src
python3 "$S/triage.py" --log build.log --by-code
python3 "$S/cursor.py" worker.log --cursor reader.pos --budget 2048
```

Capacity inputs are peak MiB per worker. Respect a zero estimate. A timeout or optional `--idle` cutoff stops the process group and returns 124. Detached processes can survive. Use only noninteractive commands. `--save` requires a new file and enough disk for raw combined output. Omit it for a bounded tail.

For diagnostics inspect a representative `--line 100 -C 4`. For growing logs use one cursor per reader. `--peek` preserves position. First-use `--tail` skips older bytes. Repeat while more is true, joining partial lines. Rotation restarts reading.
