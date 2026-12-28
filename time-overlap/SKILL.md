---
name: time-overlap
description: "Find meeting windows across time zones and overnight shifts. Convert overlaps into local start and end times while accounting for weekends and daylight saving changes."
---

# Time Zone Overlap

Use Python 3.10+. Substitute the skill folder for `$SKILL_DIR`.

Use IANA zone names. Dates are anchored in the first zone. Weekdays apply to the start of each local shift, including overnight shifts. The script finds common work hours, without calendar availability.

```sh
python3 "$SKILL_DIR/scripts/zones.py" --date 2026-10-26 --days 7 --minutes 45 --zone Asia/Tokyo=09:00-20:00 --zone Europe/London=08:00-17:00
```

Use `--weekdays 1234567` to include weekends or `--weekdays 12345` for Monday to Friday.
