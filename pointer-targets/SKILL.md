---
name: pointer-targets
description: "Find crowded controls in measure-layout JSON using 24 CSS pixel spacing."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/targets.py" view.json --width 390 --crowded
```

Check each peer and actual hit area. Tangency has zero margin. Review transformed boxes and inline exceptions manually. Use `--all --size 44` to inspect the separate design goal, which leaves spacing calculations unchanged.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
