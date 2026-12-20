---
name: article-signals
description: "Inspect Japanese or English article provenance, note.com hosting and AI-use statements. Separate publisher disclosures, repetition and commercial context when vetting sources."
---

# Article Signals

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use saved UTF-8 HTML or text. Supply the original URL to verify the host. Review the evidence lines in context, including quotes and negations.

```sh
python3 "$SKILL_DIR/scripts/signals.py" article.html --url https://note.com/author/n/n123
```

Treat wording matches as leads. A generator tag describes publishing software. Neither stylistic repetition nor a publishing platform establishes AI authorship or accuracy.

UTF-8 is preferred. For legacy pages use `--encoding cp932`. Detected interstitials and empty inputs return `status=unavailable` with exit 3. Treat these as missing evidence.
