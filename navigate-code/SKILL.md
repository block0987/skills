---
name: navigate-code
description: "Locate code, trace Python callers and affected tests, or isolate Jupyter cells without opening whole files."
---

Run from the project root. Set S to this skill's absolute scripts directory. Choose the narrowest entry point.

```sh
python3 "$S/outline.py" src --largest 5
python3 "$S/windows.py" 'accept_order' src tests --counts
python3 "$S/symbols.py" src/orders.py --find accept_order
python3 "$S/impact.py" src/orders.py --tests --paths-only
python3 "$S/cells.py" model.ipynb --find 'fit('
```

For a known path skip the inventory. Drop `--counts` for folded ripgrep contexts. Use `-g '*.ts'` to narrow noisy results. For Python, pass `-s Class.method` or `--line 84 --refs` to symbols.py. References are candidates. Verify a test route by omitting `--paths-only`. Add `--source lib` for a custom import root. Dynamic imports and fixtures can be missed.

Notebook hits are cell:line. Read only the matching `--cell 4` or compare source with `--before old.ipynb --patch`. Preserve outputs in the original file. Resume unchanged reports at the printed `--offset`.
