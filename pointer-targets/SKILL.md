---
name: pointer-targets
description: "Check pointer-target sizes and spacing for buttons, links and other controls captured with measure-layout. Identify crowded interactions at mobile breakpoints."
---

# Pointer Targets

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Check 24 CSS pixel boxes, then distance from the center of each small target to neighboring targets and other small-target centers. `--size 44` is an optional design check. Review inline, equivalent, user-agent and essential exceptions manually. Bounding boxes cannot prove the actual hit area.

```sh
python3 "$SKILL_DIR/scripts/targets.py" view.json --width 390
python3 "$SKILL_DIR/scripts/targets.py" view.json --all --size 44
```
