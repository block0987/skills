---
name: pack-artifacts
description: "Prepare a reproducible handoff ZIP from explicitly named VM artifacts and check its contents against a built-in SHA-256 manifest."
---

# Artifact Bundle

Run with Python 3.10+ from the task directory. Replace $SKILL_DIR with this skill’s directory.

Pass individual files relative to `--root`. The output path must be new. Verify after moving the bundle.

```sh
python3 "$SKILL_DIR/scripts/bundle.py" create results.zip --root out summary.md data/table.csv
python3 "$SKILL_DIR/scripts/bundle.py" verify results.zip
```

Includes a reserved `MANIFEST.json`. Use `--max-mib` to adjust the 512 MiB data cap. Verification checks internal consistency only.
