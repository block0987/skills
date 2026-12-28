---
name: vm-budget
description: "Estimate parallel worker capacity from VM memory, CPU and disk limits before a batch."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/budget.py" --ram 512 --scratch 100 --reserve 256 --cap 4 --need python3 unzip --brief
```

Use peak MiB per worker. Resolve missing tools before launching. Zero signals insufficient capacity. Unknown memory is omitted. Drop `--brief` to see reservations and the filesystem behind `--path`. Free space may exceed your quota.
