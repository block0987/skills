---
name: calendar-slice
description: "Find appointments in local iCalendar exports across recurrences and time zones."
---

Python 3.10+. Set `SKILL_DIR` to this skill’s directory.

```sh
python3 "$SKILL_DIR/scripts/agenda.py" calendar.ics --start 2026-12-20 --end 2026-12-27 --tz Asia/Tokyo --find 面談
```

Use an exclusive end date. Omit `--find` for the whole agenda. Floating times and all-day events use the requested zone. RRULE expansion requires python-dateutil. Use IANA zones because embedded VTIMEZONE rules are ignored.

Use `--budget` for a character limit. Resume unchanged input at the printed `--offset`.
