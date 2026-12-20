---
name: measure-layout
description: "Measure responsive HTML boxes, inline text baselines, corner radii, overflow, interactive hit areas and computed colors for visual QA. Export a compact JSON snapshot for offline analysis."
---

# Layout Measurements

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

With Playwright and Chromium installed, render a trusted static page and its assets under its directory. Page scripts and remote resources are blocked. Missing resources affect measurements.

```sh
python3 "$SKILL_DIR/scripts/layout.py" site/index.html --width 390 --width 1280 --save view.json
```

With an existing browser instead, evaluate `scripts/probe.js` as a function with `{selector: "main *"}` after the page settles. Save the returned object unchanged. The probe temporarily appends a zero-size span to simple text elements to measure the final baseline. It omits text content but selectors may identify data. Check truncation and font status.

Supply an existing executable via `--browser /path/to/chromium`. If unavailable, run `layout.py --print-probe --selector 'main *'` with Python to get one full JavaScript expression. Evaluate it on a trusted, settled page in the browser console. Save the resulting single view as JSON. This mode ignores output pagination and measures the current viewport.
