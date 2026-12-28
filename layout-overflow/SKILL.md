---
name: layout-overflow
description: "Trace horizontal viewport escapes and local clipping in measure-layout JSON."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/overflow.py" view.json --width 390 --viewport
```

Check the first escaping ancestor. Drop `--viewport` to include local scrolling. Add `--vertical` for y clipping. Check intended carousels and offscreen menus before changing CSS. Pseudo-elements may affect scroll width.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
