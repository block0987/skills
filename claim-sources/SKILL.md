---
name: claim-sources
description: "Find numerical claims in saved articles, map nearby citations and isolate measurements to cross-check before relying on reviews or comparisons."
---

# Claim Sources

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Pass the public source URL with HTML to resolve links. Filter by a literal metric or product. Link parameters are omitted by default. Use `--full-links` for public references. Nearness is a search aid, not verification that a source supports a claim.

```sh
python3 "$SKILL_DIR/scripts/claims.py" report.html --base https://example.org/ --find latency
```

UTF-8 is preferred. For legacy pages use `--encoding cp932`. Detected interstitials and empty inputs return `status=unavailable` with exit 3. Treat these as missing evidence.

Use `--group-by-value` to inspect each quantity across distinct passages. L/B numbers identify the source line and extracted block. Clock times are skipped. Count cited sources separately from repeated mentions.
