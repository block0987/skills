---
name: inspect-page
description: "Extract saved article text, compare revisions, inspect dates, claims, affiliate links or tables in local HTML."
---

Set S to this skill's absolute scripts directory. Supply the original `--base URL` for relative links. No scripts or network requests run.

```sh
python3 "$S/page.py" page.html --overview
python3 "$S/page.py" page.html --find 費用 -C 1 --links
python3 "$S/page.py" page.html --before old.html --find 期限
python3 "$S/tables.py" page.html --table 2 --find Tokyo
```

Choose one view. Overview samples date conflicts, affiliate signals and quantities without nearby links, then headings. Use `--headings` or `--find` to target passages. Add `--all` if primary extraction misses content. Exit 3 indicates unavailable content. For a known issue, go directly to `--dates`, `--meta`, `--feeds`, `--by-host`, `--unlinked` or `--claims --group-by-value`.

A nearby link is a lead. Read the source to verify the quantity and scope. Host signals cannot prove payment. List tables by omitting `--table` and `--find`. A new `--save FILE` receives all matching CSV rows, possibly without headers. Keep spreadsheet guards enabled. Follow `--offset` for more.
