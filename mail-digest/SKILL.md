---
name: mail-digest
description: "Read local EML messages or mbox threads. Extract new text, attachment names and sender chronology while suppressing repeated quotations and duplicate Message-IDs."
---

# Mail Digest

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use local exports. Select a thread by subject or sender with `--find`. The default preview clips each message. Use `--full` for original body text including quoted lines, and `--offset` for the next page. MIME attachments stay unopened.

```sh
python3 "$SKILL_DIR/scripts/mail.py" *.eml --find invoice --chars 500
python3 "$SKILL_DIR/scripts/mail.py" archive.mbox --full --budget 3500
```

Add `--timezone Asia/Tokyo` for local display. The default is UTC. Sorting uses the actual instant, with undated messages last.
