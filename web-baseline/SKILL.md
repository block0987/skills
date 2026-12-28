---
name: web-baseline
description: "Check WebDX feature status and browser versions before changing a fallback."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/features.py" popover anchor-positioning --browser safari_ios
```

Check the source label. Live failures may return pinned facts. Use `--offline --list` for bundled IDs, `--data-dir features` for local .yml.dist files or `--versions` for all browsers. A dash means unknown. Verify subfeatures separately.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
