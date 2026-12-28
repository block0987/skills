---
name: lease-queue
description: "Distribute JSONL jobs across local workers using renewable SQLite leases and per-job results."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/queue.py" tasks.db init jobs.jsonl
python3 "$SKILL_DIR/scripts/queue.py" tasks.db claim --seconds 600
python3 "$SKILL_DIR/scripts/queue.py" tasks.db done TICKET result.json
python3 "$SKILL_DIR/scripts/queue.py" tasks.db export --id JOB_ID
```

Use unique string IDs. Keep tickets private. Before expiry use `renew TICKET` or `release TICKET` as needed. Retries require idempotent work. Check `status` before exporting the complete batch to a file.
