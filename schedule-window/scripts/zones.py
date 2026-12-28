#!/usr/bin/env python3
"""Find contiguous work-hour intersections on a UTC minute timeline."""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import sys
from pathlib import Path
from agenda import intervals
from zoneinfo import ZoneInfo
from output import options, emit


def clock(s):
    if s == "24:00":
        return 1440
    t = datetime.strptime(s, "%H:%M")
    return t.hour*60+t.minute


def schedule(s):
    label, window = s.split("=",1)
    start, end = map(clock,window.split("-"))
    if start == end or start == 1440:
        raise ValueError("use distinct times, e.g. 00:00-24:00 for all day")
    return ZoneInfo(label), start, end


def works(instant, shift, days):
    z, start, end = shift
    local = instant.astimezone(z)
    m = local.hour*60 + local.minute
    day = local.isoweekday()
    if start > end and m < end:
        day = (day-2) % 7 + 1
    active = start <= m < end if start < end else m >= start or m < end
    return active and str(day) in days


def windows(a, shifts):
    first = datetime.combine(a.date, time.min, shifts[0][0])
    start = first.astimezone(timezone.utc)
    end = (first + timedelta(days=a.days)).astimezone(timezone.utc)
    busy = sorted((b.astimezone(timezone.utc), e.astimezone(timezone.utc))
                  for path in a.busy
                  for b,e,_,free,_ in intervals(path, first, first + timedelta(days=a.days), shifts[0][0])
                  if not free and b.astimezone(timezone.utc) < e.astimezone(timezone.utc))
    cursor = 0
    m = timedelta(minutes=1)
    opened = None
    current = start
    count = 0
    while current <= end:
        while cursor < len(busy) and busy[cursor][1] <= current:
            cursor += 1
        free = cursor == len(busy) or busy[cursor][0] >= current+m
        active = free and current < end and all(works(current, s, a.weekdays) for s in shifts)
        if active and opened is None:
            opened = current
        elif not active and opened is not None:
            duration = (current-opened)//m
            if duration >= a.minutes:
                count += 1
                yield f"{duration}min {opened:%Y-%m-%d %H:%M}Z – {current:%Y-%m-%d %H:%M}Z"
                for z, _, _ in shifts:
                    yield f"  {z} {opened.astimezone(z):%Y-%m-%d %H:%M %z} – {current.astimezone(z):%Y-%m-%d %H:%M %z}"
                if a.first:
                    return
            opened = None
        current += m
    if not count:
        yield "no common window long enough"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--zone", action="append", required=True, metavar="TZ=HH:MM-HH:MM")
    p.add_argument("--date", required=True, type=date.fromisoformat)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--minutes", type=int, default=30)
    p.add_argument("--weekdays", default="12345")
    p.add_argument("--first", action="store_true", help="stop after the earliest qualifying window")
    p.add_argument("--busy", action="append", type=Path, default=[], help="exclude busy ICS times, repeatable")
    a = options(p)
    if not 1 <= a.days <= 93 or a.minutes < 1 or not a.weekdays or set(a.weekdays)-set("1234567"):
        p.error("days 1..93, positive minutes and weekdays 1..7 required")
    emit(a, windows(a, [schedule(s) for s in a.zone]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, LookupError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
