#!/usr/bin/env python3
"""Summarize RFC email exports locally without loading external content."""
import argparse
from datetime import timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import mailbox
from pathlib import Path
import re
import sys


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


class Body(HTMLParser):
    def __init__(self, full):
        super().__init__()
        self.hidden = {"script", "style", "head", "template"}
        if not full:
            self.hidden.add("blockquote")
        self.skip = 0
        self.buf = []

    def handle_starttag(self, tag, attrs):
        self.skip += tag in self.hidden
        if tag in ("br","p","div","li","tr","hr","blockquote"):
            self.buf.append("\n")

    def handle_endtag(self, tag):
        if tag in self.hidden:
            self.skip = max(0,self.skip-1)
        if tag in ("p","div","li","tr","blockquote"):
            self.buf.append("\n")

    def handle_data(self, s):
        if not self.skip:
            self.buf.append(s)


def messages(paths):
    parser = BytesParser(policy=policy.default)
    for path in paths:
        if path.suffix.lower() in (".mbox", ".mbx"):
            box = mailbox.mbox(str(path), create=False, factory=parser.parse)
            try:
                yield from box
            finally:
                box.close()
        else:
            yield parser.parsebytes(path.read_bytes())


def extract(msg, full):
    part = msg.get_body(preferencelist=("plain","html"))
    if not part:
        return "[no inline body]"
    try:
        text = part.get_content()
    except (LookupError, UnicodeError):
        text = (part.get_payload(decode=True) or b"").decode("utf-8","replace")
    if part.get_content_type() == "text/html":
        reader = Body(full)
        reader.feed(text)
        reader.close()
        text = "".join(reader.buf)
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not full and (s.startswith((">", "＞")) or re.fullmatch(r"On .{3,300} wrote:|.{5,250}さんのメール:", s)):
            continue
        if s:
            rows.append(s)
    return "\n".join(rows)


def stamp(msg):
    try:
        raw = str(msg["Date"])
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None and re.search(r"\s-0000(?:\s|$)", raw):
            return dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo:
            return dt.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--chars", type=int, default=400)
    p.add_argument("--find", default="")
    p.add_argument("--full", action="store_true")
    p.add_argument("--timezone", "--tz", default="UTC", help="display zone, e.g. Asia/Tokyo")
    p.add_argument("--latest", type=int, help="keep N most recent dated messages after filtering")
    p.add_argument("--headers", action="store_true", help="omit message bodies and attachment names")
    a = options(p)
    try:
        zone = timezone.utc if a.timezone == "UTC" else ZoneInfo(a.timezone)
    except ZoneInfoNotFoundError:
        p.error("unknown time zone or missing IANA zone data")
    if a.latest is not None and a.latest < 1:
        p.error("--latest must be positive")
    if a.headers and a.full:
        p.error("choose --headers or --full")
    if a.chars < 1:
        p.error("--chars must be positive")
    rows, ids = [], set()
    duplicates = 0
    for i, msg in enumerate(messages(a.files)):
        sender = str(msg.get("From",""))
        subject = str(msg.get("Subject",""))
        if a.find.casefold() not in (sender+" "+subject).casefold():
            continue
        key = str(msg.get("Message-ID","")).strip()
        if key and key in ids:
            duplicates += 1
            continue
        ids.add(key)
        body = "" if a.headers else extract(msg,a.full)
        files = [] if a.headers else [part.get_filename() or part.get_content_type() for part in msg.iter_attachments()
                 if part.get_filename() or part.is_attachment()]
        rows.append((stamp(msg), i, sender, subject, body, files))
    def order(row):
        stamp, index = row[:2]
        return (stamp is None, stamp, index)

    def show():
        ordered = sorted(rows, key=order)
        info = f"messages={len(rows)} duplicate-ids={duplicates}"
        if a.latest:
            dated = [row for row in ordered if row[0] is not None]
            ordered = dated[-a.latest:]
            info += f" latest={len(ordered)} undated-skipped={len(rows)-len(dated)}"
        yield info
        for instant, _, sender, subject, body, files in ordered:
            when = instant.astimezone(zone).isoformat(timespec="seconds") if instant else "undated"
            yield f"{when} {sender} | {subject}"
            if a.headers:
                continue
            if files:
                yield "  attachments: " + " | ".join(files)
            if not a.full and len(body) > a.chars:
                body = body[:a.chars] + "… [clipped]"
            yield body or "[no new text]"
    emit(a, show())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, mailbox.Error) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
