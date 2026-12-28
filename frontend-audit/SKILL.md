---
name: frontend-audit
description: "Diagnose layout shifts, baseline drift, irregular spacing or clipping in UI work from source, screenshots or measured boxes. No browser automation."
---

# Frontend audit

Identify the affected component, state and intended relationship. Read nearby design tokens and one working peer. Two different font sizes may share a baseline, while an icon may intentionally align to the optical center. Choose the check that answers the question. Set S to this skill's absolute scripts directory. Python 3.11+.

- **HTML/CSS** — Run `python3 "$S/audit.py" source index.html app.css`. Include the relevant stylesheets explicitly. Pass `--step 4` only for an established 4px scale. Group repeated candidates with `--group`. Inspect the reported lines and actual breakpoint cascade. Source checks identify risks, never a measured shift.
- **Screenshot** — With Pillow, use `python3 "$S/pixels.py" screen.png --rect 10 80 720 8 --bg ffffff --scale 2 --gap 12`. Pick a flat strip through solid component interiors, clear of shadows and labels. Rectangle units are image pixels. Set scale to the known capture ratio. Use `--axis y` for a vertical strip. Ink bounds cannot recover font baselines.
- **Geometry or timing** — Run `python3 "$S/audit.py" check view.json`. See [capture and fields](references/capture.md) for native measurement in a trusted dev page or existing JSON. No browser is needed to analyze a file.

Use `--box price` to find the exact selector or `--baseline-step 8 --origin 4` for an established baseline grid. For a specific text row, add `--row '#price' '#unit' --ref '#price'`. Positive dy means lower. For a rounded inset, use `--pair '#card' '#photo'`. Filter noise with `--only gap` or another category from the summary. Default tolerance is 0.5 CSS px.

Check an affected shift's time against the loading sequence and the element immediately above it. Reserve the final aspect ratio or slot, match fallback font metrics, or keep the action label width stable. Prefer baseline alignment for text and one owner for gaps. Trace overflow to the first constrained child before changing wrapping or minimum size. Avoid hiding content, hard-coded offsets or shifting a whole row to repair one label.

Make the smallest supported edit. Compare the same state with `check after.json --before before.json`. Check both sides of the affected breakpoint, long localized text and zoom. Report the affected selector and residual issue. Distinguish measured changes from unverified predictions.
