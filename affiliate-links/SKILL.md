---
name: affiliate-links
description: "Inspect saved HTML for affiliate networks, nested referrals, sponsored links and disclosures."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/partner.py" review.html --base https://example.org/review/ --by-host
```

Read the sample line for each signal. Omit `--by-host` for locations. Counts include repeated links. Verify shorteners separately. These signals cannot establish payment. Use `--encoding cp932` for legacy HTML. Exit 3 means unavailable.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
