---
name: calendar-slice
description: "Read upcoming appointments from a local ICS calendar without sending data to a service. Expand recurring meetings, exception dates and individual moved or cancelled occurrences."
---

# Calendar Window

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use ISO dates and an IANA zone. The end date is exclusive. Floating times and all-day dates use that zone. Recurrence rules require python-dateutil. Use ordinary IANA TZIDs. Embedded VTIMEZONE definitions are ignored. Inspect warnings before relying on incomplete exports.

```sh
python3 "$SKILL_DIR/scripts/agenda.py" calendar.ics --start 2026-12-20 --end 2026-12-27 --tz Asia/Tokyo
```
