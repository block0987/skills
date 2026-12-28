---
name: web-baseline
description: "Check current WebDX Baseline status and first browser versions before choosing web platform features or dropping a CSS or HTML fallback."
---

# Web Baseline

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Pass WebDX feature IDs. Each run requests the generated status files from web-platform-dx/web-features. Use `--list` for bundled IDs, `--offline` for the pinned subset, or `--data-dir features` for a local checkout. A missing version is unknown.

```sh
python3 "$SKILL_DIR/scripts/features.py" text-box popover anchor-positioning --versions
python3 "$SKILL_DIR/scripts/features.py" --offline --all --level newly
```

Distinguish live results from pinned fallback rows. Check the actual subfeature and target browsers before removing fallbacks.
