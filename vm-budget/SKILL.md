---
name: vm-budget
description: "Estimate worker counts and scratch capacity before running parallel jobs in a resource-limited VM. Check specific tool availability without running it."
---

# VM Budget

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Pass per-worker costs in MiB. Use `--need` for required executables.

```sh
python3 "$SKILL_DIR/scripts/budget.py" --ram 512 --scratch 100 --reserve 256 --cap 4 --need python3 unzip
```

Treat the estimate as a snapshot. Zero means a known budget is insufficient. Unknown limits are omitted from the calculation. Recheck before scaling up.

`limiting_factors` lists tied bounds. Compare `usable_ram_mib` after the reserve with `worker_ram_mib`. Disk totals describe the filesystem at the resolved `--path`, not necessarily the VM's writable quota.
