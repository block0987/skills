---
name: schedule-window
description: "Expand ICS schedules and find shared hours across time zones after subtracting existing events."
---

Set S to this skill's absolute scripts directory. Use IANA zones. Select dates in the first zone. Weekdays default to Monday through Friday.

```sh
python3 "$S/zones.py" --date 2027-01-12 --zone Asia/Tokyo=09:00-19:00 --zone Europe/London=09:00-17:00 --busy team.ics --minutes 45 --first
python3 "$S/agenda.py" team.ics --start 2027-01-12 --end 2027-01-19 --tz Asia/Tokyo --find 面談
```

Repeat `--busy` for additional files. Transparent and cancelled events leave time free. Floating times and date-only events use the first zone. For calendars with differing local assumptions, normalize them first. Recurrences require python-dateutil. Embedded VTIMEZONE rules are ignored.

The agenda end date is exclusive. Drop `--first` for all qualifying intervals. Use `--weekdays 1234567` for every day. Windows are evaluated on a UTC minute timeline. Return the date and UTC offset for each participant, stating which calendars were checked.
