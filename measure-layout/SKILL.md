---
name: measure-layout
description: "Capture reusable text baselines, control boxes and overflow from local HTML in Chromium."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/layout.py" site/index.html --width 390 --width 1280 --summary --save view.json
```

Use Playwright with a trusted static page and a new file. Scripts and remote resources are blocked. Check fonts and truncation. Supply `--browser /path/to/chromium` if needed. Alternatively evaluate the expression from `--print-probe` in a trusted settled browser and save its JSON. Inspect it with `--snapshot view.json --summary`. The probe briefly inserts baseline markers. Selectors may contain private data.

Page a saved snapshot with `--budget` and `--offset`.
