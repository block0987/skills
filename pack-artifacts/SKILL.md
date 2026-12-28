---
name: pack-artifacts
description: "Bundle an explicit file selection into a verified ZIP with a checksum manifest."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/bundle.py" create results.zip --root out --files-from paths.txt
python3 "$SKILL_DIR/scripts/bundle.py" verify results.zip
```

List one relative file per UTF-8 line, or supply paths directly. Use a new archive path. MANIFEST.json is reserved. The default cap is 512 MiB. Verify again after transfer. Internal consistency alone cannot establish origin.
