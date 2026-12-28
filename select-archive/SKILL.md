---
name: select-archive
description: "Estimate ZIP or TAR contents by extension and extract only selected members."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/archive.py" data.tar.gz --by-type
python3 "$SKILL_DIR/scripts/archive.py" data.tar.gz --match "raw/*.csv" --into selected --max-mib 32
```

Preview the same glob without `--into`. Extract into a new directory. Repeat `--match` for more patterns. Extraction rejects links and unsafe or colliding paths. Defaults cap output at 256 MiB and 1,000 files.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
