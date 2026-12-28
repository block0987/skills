---
name: time-overlap
description: "Find meeting windows across time zones, overnight shifts and daylight saving changes."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/zones.py" --date 2026-10-26 --minutes 45 --first --zone Asia/Tokyo=09:00-20:00 --zone Europe/London=08:00-17:00
```

Start dates use the first zone. Omit `--first` for all windows in `--days` (default 7). Weekdays apply to local shift starts. Use `--weekdays 1234567` to include weekends. Check actual calendars separately.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
