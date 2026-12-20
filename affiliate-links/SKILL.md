---
name: affiliate-links
description: "Trace affiliate and sponsored link evidence in saved HTML, including Japanese networks, Amazon tags and nested redirects. Separate advertising signals from ordinary tracking."
---

# Affiliate Links

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Inspect links locally. Supply the original URL for relative targets.

```sh
python3 "$SKILL_DIR/scripts/partner.py" review.html --base https://example.org/review/
```

Use the reported line and host to verify each finding. Commercial links and self-disclosures do not establish payment or factual reliability. No redirects are fetched.
