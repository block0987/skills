---
name: select-archive
description: "List ZIP or TAR members and extract a small selection within a VM disk budget, without unpacking unrelated files."
---

# Archive Selection

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

List first. Repeat `--match` for shell-style member patterns. Extract to a new directory. The default extraction cap is 256 MiB or 1000 files.

```sh
python3 "$SKILL_DIR/scripts/archive.py" data.tar.gz --match "*.csv"
python3 "$SKILL_DIR/scripts/archive.py" data.tar.gz --match "raw/day01.csv" --into selected --max-mib 32
```

Use `--offset` for more listing entries. Extraction rejects links and unsafe or colliding paths. Use only ordinary data archives within available resources.
