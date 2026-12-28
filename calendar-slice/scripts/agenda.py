#!/usr/bin/env python3
"""List local VEVENTs intersecting a bounded date window."""
import argparse
from collections import defaultdict
from datetime import datetime, time, timedelta, date, timezone
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo


def options(p):
    p.add_argument("--budget", type=int, default=2800, help="output characters")
    p.add_argument("--offset", type=int, default=0, help="character offset on unchanged output")
    a = p.parse_args()
    if a.budget < 160 or a.offset < 0:
        p.error("use --budget >= 160 and --offset >= 0")
    return a


def emit(a, rows):
    skip, left, buf = a.offset, a.budget, []
    for line in rows:
        line = str(line) + "\n"
        if skip >= len(line):
            skip -= len(line)
            continue
        line, skip = line[skip:], 0
        buf.append(line[:left])
        left -= len(line)
        if left < 0:
            break
    text = "".join(buf)
    if left < 0:
        cut = a.budget - 44
        nl = text.rfind("\n", cut//2, cut)
        cut = nl + 1 if nl >= 0 else cut
        text = text[:cut] + f"\n[more: --offset {a.offset + cut}]\n"
    sys.stdout.buffer.write(text.encode("utf-8", "backslashreplace"))


UTC = timezone.utc


def read(path):
    text = re.sub(r"\r?\n[ \t]", "", path.read_text("utf-8-sig"))
    event, depth = None, 0
    if "BEGIN:VCALENDAR" not in text.upper() or "END:VCALENDAR" not in text.upper():
        raise ValueError("missing VCALENDAR")
    for line in text.splitlines():
        if line.upper() == "BEGIN:VEVENT":
            event, depth = defaultdict(list), 0
        elif event is not None:
            name, sep, val = line.partition(":")
            if not sep:
                continue
            if name.upper() == "BEGIN":
                depth += 1
            elif name.upper() == "END":
                if val.upper() == "VEVENT" and not depth:
                    yield event
                    event = None
                else:
                    depth -= 1
            elif not depth:
                key, *params = name.split(";")
                attrs = {k.upper():v.strip('"') for k, _, v in (x.partition("=") for x in params)}
                event[key.upper()].append((attrs, val))
    if event is not None:
        raise ValueError("incomplete VEVENT")


def one(e,k):
    return e[k][0] if e.get(k) else ({}, "")


def dt(item, zone):
    params, raw = item
    z = UTC if raw.endswith("Z") else ZoneInfo(params["TZID"]) if "TZID" in params else zone
    s = raw.removesuffix("Z")
    fmt = {8:"%Y%m%d",13:"%Y%m%dT%H%M",15:"%Y%m%dT%H%M%S"}.get(len(s))
    if not fmt:
        raise ValueError("unsupported calendar date " + raw[:50])
    return datetime.strptime(s,fmt).replace(tzinfo=z)


def dates(e,key,zone):
    for params,raw in e.get(key,[]):
        for value in raw.split(","):
            yield dt((params,value),zone)


def duration(e,start,z,all_day):
    if "DTEND" in e:
        return dt(one(e,"DTEND"),z) - start
    if "DURATION" in e:
        m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?",one(e,"DURATION")[1])
        if not m:
            raise ValueError("unsupported duration")
        w,d,h,mi,s = [int(v or 0) for v in m.groups()]
        return timedelta(weeks=w,days=d,hours=h,minutes=mi,seconds=s)
    return timedelta(days=int(all_day))


def occurrences(e,start,stop,z):
    yield start
    yield from dates(e,"RDATE",z)
    for _,rule in e.get("RRULE",[]):
        try:
            from dateutil.rrule import rrulestr
        except ImportError:
            raise ValueError("RRULE expansion requires python-dateutil") from None
        if not re.search(r"(?:^|;)FREQ=(DAILY|WEEKLY|MONTHLY|YEARLY)(?:;|$)",rule):
            raise ValueError("only daily or coarser recurrence is supported")
        if any(part in rule for part in ("BYSECOND=", "BYMINUTE=", "BYHOUR=")):
            raise ValueError("sub-daily recurrence is unsupported")
        def endday(m):
            t = dt(({},m[1]),start.tzinfo)
            return "UNTIL="+t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        rule = re.sub(r"UNTIL=(\d{8})(?=;|$)", endday, rule)
        if any(int(x.partition("=")[2]) <= 0 for x in rule.split(";") if x.startswith("INTERVAL=")):
            raise ValueError("invalid zero interval")
        for i,t in enumerate(rrulestr(rule, dtstart=start)):
            if t >= stop:
                break
            if i >= 100000:
                raise ValueError("recurrence expansion limit reached")
            yield t


def summary(e):
    return " ".join(re.sub(r"\\([nN,;\\])", lambda m: " " if m[1] in "nN" else m[1],
                           one(e, "SUMMARY")[1]).split())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ics", type=Path)
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat, required=True)
    p.add_argument("--tz", default="UTC")
    p.add_argument("--find", default="", help="literal filter on resolved event titles")
    a = options(p)
    z = ZoneInfo(a.tz)
    lo, hi = [datetime.combine(d,time.min,z) for d in (a.start,a.end)]
    if not 0 < (hi-lo).days <= 366:
        p.error("use a 1..366 day window")
    groups = defaultdict(dict)
    for i,e in enumerate(read(a.ics)):
        uid = one(e,"UID")[1] or f"missing-{i}"
        attr, key = one(e,"RECURRENCE-ID")
        if attr.get("RANGE"):
            raise ValueError("RECURRENCE-ID ranges unsupported")
        rid = dt((attr, key),z).astimezone(UTC) if key else None
        prev = groups[uid].get(rid)
        if not prev or int(one(e,"SEQUENCE")[1] or 0) >= int(one(prev,"SEQUENCE")[1] or 0):
            groups[uid][rid] = e
    out = []
    for items in groups.values():
        master = items.get(None,{})
        if one(master,"STATUS")[1].upper() == "CANCELLED":
            continue
        for rid,e in items.items():
            if one(e,"STATUS")[1].upper() == "CANCELLED":
                continue
            start = dt(one(e,"DTSTART"),z)
            all_day = len(one(e,"DTSTART")[1]) == 8
            span = duration(e,start,z,all_day)
            if rid and master and not (e.get("DURATION") or e.get("DTEND")):
                span = duration(master,dt(one(master,"DTSTART"),z),z,all_day)
            if span < timedelta():
                raise ValueError("negative event duration")
            excluded = {t.astimezone(UTC) for t in dates(e,"EXDATE",z)}
            if rid is None:
                excluded.update(items)
            for t in occurrences(e,start,hi,z):
                key = t.astimezone(UTC)
                if key in excluded:
                    continue
                excluded.add(key)
                begin, finish = t.astimezone(z), (t+span).astimezone(z)
                if begin >= hi or (begin < lo and finish <= lo):
                    continue
                if all_day:
                    label = f"{begin:%Y-%m-%d} all-day until {finish:%Y-%m-%d} exclusive"
                else:
                    label = f"{begin:%Y-%m-%d %H:%M %z} – {finish:%Y-%m-%d %H:%M %z}"
                title = summary(e) or summary(master) or "(untitled)"
                if a.find.casefold() in title.casefold():
                    out.append((key, label + " " + title))
    emit(a,[f"{z} events={len(out)}", *(s for _,s in sorted(out))])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, LookupError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
