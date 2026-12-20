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
