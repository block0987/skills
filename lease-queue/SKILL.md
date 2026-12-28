---
name: lease-queue
description: "Distribute independent JSONL items across workers on one VM, reclaim expired work after an interruption, and export results in input order."
---

# Batch Queue

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Use a local SQLite file shared by the workers. Each line needs a unique nonempty string `id`. Claim one item, then finish with its ticket and a JSON result file.

```sh
python3 "$SKILL_DIR/scripts/queue.py" tasks.db init requests.jsonl
python3 "$SKILL_DIR/scripts/queue.py" tasks.db claim --seconds 600
python3 "$SKILL_DIR/scripts/queue.py" tasks.db done TICKET result.json
python3 "$SKILL_DIR/scripts/queue.py" tasks.db status
python3 "$SKILL_DIR/scripts/queue.py" tasks.db export
```

Use `renew TICKET` or `release TICKET` before expiry. Retries may repeat work. Use idempotent operations. Keep tickets private.
