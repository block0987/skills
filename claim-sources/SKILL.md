---
name: claim-sources
description: "Find quantitative statements and nearby source links in saved articles."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/claims.py" report.html --find latency --unlinked
```

Remove `--unlinked` and set `--base URL` to inspect same-block or adjacent links. Verify support in the linked passage. `--group-by-value` compares repeated quantities. Parameters are hidden unless `--full-links` is set. Exit 3 means unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
