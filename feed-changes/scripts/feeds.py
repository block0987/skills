#!/usr/bin/env python3
"""Incremental local feed reader with explicit acknowledgement."""
import argparse
from contextlib import closing
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import sqlite3
import sys
import xml.etree.ElementTree as ET

MARKER = 0x46454431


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


class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.words = []

    def handle_data(self, text):
        self.words.append(text)


def plain(s):
    parser = Plain()
    parser.feed(s or "")
    parser.close()
    return " ".join(" ".join(parser.words).split())


def xml_rows(raw):
    root = ET.fromstring(raw)
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    if tag(root) not in {"rss", "RDF", "feed"}:
        raise ValueError("expected RSS or Atom")
    for entry in root.iter():
        if tag(entry) not in ("item", "entry"):
            continue
        fields, links = {}, []
        for elem in entry:
            key = tag(elem)
            fields[key] = "".join(elem.itertext()).strip()
            if key == "link" and elem.get("rel", "alternate") == "alternate":
                links.append(elem.get("href") or fields[key])
        def pick(*names):
            return next((fields[k] for k in names if fields.get(k)), "")
        yield (pick("guid", "id"), pick("title"), next((s for s in links if s), ""),
               pick("content","encoded","description","summary"), pick("published","pubDate","date","updated"))


def rows(path):
    raw = path.read_bytes()
    if raw.lstrip(b"\xef\xbb\xbf \r\t\n").startswith(b"{"):
        doc = json.loads(raw)
        if not isinstance(doc.get("items"), list):
            raise ValueError("missing JSON Feed items")
        for obj in doc["items"]:
            if not isinstance(obj, dict):
                raise ValueError("invalid feed item")
            yield tuple(str(next((obj[k] for k in keys if obj.get(k)), "")) for keys in (
                ("id",), ("title",), ("url", "external_url"), ("content_text", "content_html", "summary"),
                ("date_published", "date_modified")))
    else:
        yield from xml_rows(raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feeds", nargs="+", type=Path)
    p.add_argument("--state", type=Path)
    p.add_argument("--ack", action="store_true")
    p.add_argument("--save", type=Path, help="new JSONL file for all changes")
    a = options(p)
    if a.ack and (not a.state or not a.save or a.offset):
        p.error("ack requires --state, a new --save path and no offset")
    if a.state and a.save and a.state.resolve() == a.save.resolve():
        p.error("keep the database and output separate")
    if a.state and any(path.resolve() == a.state.resolve() for path in a.feeds):
        p.error("use a separate feed history path")
    with closing(sqlite3.connect(a.state or ":memory:", timeout=10)) as db, db:
        marker = db.execute("PRAGMA application_id").fetchone()[0]
        if marker != MARKER:
            if marker or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError("not a feed history")
            db.execute("CREATE TABLE seen(k TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            db.execute(f"PRAGMA application_id={MARKER}")
        db.execute("BEGIN IMMEDIATE" if a.ack else "BEGIN")
        pending, out = {}, []
        count = duplicates = 0
        for path in a.feeds:
            for ident, title, link, detail, date in rows(path):
                count += 1
                key = link or (str(path.resolve()) + "::" + (ident or title))
                if not (link or ident or title):
                    raise ValueError(f"unidentifiable entry in {path.name}")
                body = plain(detail)
                digest = hashlib.sha256((plain(title) + "\0" + body).encode()).hexdigest()
                if key in pending:
                    duplicates += 1
                    continue
                pending[key] = digest
                prior = db.execute("SELECT digest FROM seen WHERE k=?", (key,)).fetchone()
                if prior and prior[0] == digest:
                    continue
                out.append(dict(change="revised" if prior else "new", feed=path.name,
                                title=title, date=date, url=link, id=ident, text=body))
        if a.save:
            with a.save.open("x", encoding="utf-8") as f:
                for item in out:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        if a.ack:
            db.executemany("INSERT OR REPLACE INTO seen VALUES (?,?)", pending.items())
        header = f"entries={count} duplicates={duplicates} changes={len(out)} ack={a.ack}"
        emit(a, [header, *(f"{v['change']} {v['title']} {v['url'] or v['id']}" for v in out)])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, ET.ParseError, sqlite3.Error) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
