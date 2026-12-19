---
name: trace-imports
description: "Trace transitive Python importers and test candidates after editing .py files, including src layouts and relative imports."
---

# Python Import Impact

Use Python 3.11+ from the project. Substitute this skill’s directory for `$SKILL_DIR`.

Pass existing changed files from the project root. Each route follows imports from caller to change.

```sh
python "$SKILL_DIR/scripts/impact.py" src/pkg/api.py --tests
python "$SKILL_DIR/scripts/impact.py" lib/core.py --source lib --depth 3
```

Use routes as test candidates. Dynamic imports and fixtures may be missed. Conditional imports and ambiguous module names can overselect.

Limit output with `--budget N` characters. Resume unchanged input with the printed `--offset N`.
