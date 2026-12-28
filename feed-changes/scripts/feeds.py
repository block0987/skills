#!/usr/bin/env python3
"""Incremental local feed reader with explicit acknowledgement."""
import argparse
import codecs
import re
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
    a = p.parse_intermixed_args()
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


DECL = re.compile(r"""^<\?xml\s+[^?]*?\bencoding\s*=\s*['"]([a-zA-Z][\w.-]*)['"]""", re.I)


def encoding_of(s):
    m = DECL.match(s)
    if not m:
        return None
    name = m[1].lower()
    if name in {"windows-31j", "windows-932", "ms932"}:
        name = "cp932"
    codec = codecs.lookup(name).name
    if codec in {"unicode-escape", "raw-unicode-escape", "idna", "punycode", "utf-7"}:
        raise ValueError("invalid XML text encoding")
    return codec


def decode_xml(raw):
    # Test UTF-32 before UTF-16 since the little-endian BOMs share a prefix.
    for marker, name in ((codecs.BOM_UTF32_LE,"utf-32-le"), (codecs.BOM_UTF32_BE,"utf-32-be"),
                         (codecs.BOM_UTF16_LE,"utf-16-le"), (codecs.BOM_UTF16_BE,"utf-16-be"),
                         (codecs.BOM_UTF8,"utf-8"), (b"\0<\0?","utf-16-be"), (b"<\0?\0","utf-16-le")):
        if raw.startswith(marker):
            text = raw.decode(name).removeprefix("\ufeff")
            declared = encoding_of(text)
            family = name.removesuffix("-le").removesuffix("-be")
            if declared and declared not in {name, family}:
                raise ValueError("encoding declaration conflicts with XML byte order")
            return text
    codec = encoding_of(raw[:2048].decode("latin1")) or "utf-8"
    return raw.decode(codec)


def literal(value):
    return " ".join(value.split())


def xml_rows(raw):
    root = ET.fromstring(decode_xml(raw))

    def tag(e):
        return e.tag.rsplit("}", 1)[-1]

    if tag(root) not in {"rss", "RDF", "feed"}:
        raise ValueError("expected RSS or Atom")
    for entry in root.iter():
        if tag(entry) not in ("item", "entry"):
            continue
        fields, links = {}, []
        for elem in entry:
            key = tag(elem)
            value = "".join(elem.itertext()).strip()
            if key in {"content", "encoded", "description", "summary", "title"}:
                kind = elem.get("type", "").lower()
                if kind in {"html", "text/html"} or (key in {"description", "encoded"} and not kind):
                    value = plain(value)
                else:
                    value = literal(value)
            fields[key] = value
            if key == "link" and elem.get("rel", "alternate") == "alternate":
                links.append(elem.get("href") or fields[key])

        def pick(*names):
            return next((fields[k] for k in names if fields.get(k)), "")
        yield (pick("guid", "id"), pick("title"), next((v for v in links if v), ""),
               pick("content","encoded","description","summary"), pick("published","pubDate","date","updated"))


def invalid_json(token):
    raise ValueError(f"invalid constant: {token}")


def rows(path):
    raw = path.read_bytes()
    if not raw.removeprefix(codecs.BOM_UTF8).lstrip().startswith(b"{"):
        yield from xml_rows(raw)
        return
    doc = json.loads(raw, parse_constant=invalid_json)
    if not isinstance(doc.get("items"), list):
        raise ValueError("missing JSON Feed items")
    for obj in doc["items"]:
        if not isinstance(obj, dict):
            raise ValueError("invalid feed item")

        def field(name):
            value = obj.get(name)
            if value is None:
                return ""
            if not isinstance(value, str):
                raise ValueError(f"expected a text field for {name}")
            return value.strip()
        detail = field("content_text")
        if not detail and field("content_html"):
            detail = plain(field("content_html"))
        yield (field("id"), field("title"), field("url") or field("external_url"),
               literal(detail or field("summary")), field("date_published") or field("date_modified"))


def checked_rows(path):
    try:
        yield from rows(path)
    except (LookupError, ValueError, ET.ParseError, UnicodeError) as exc:
        raise ValueError(f"{path}: invalid feed: {exc}") from None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feeds", nargs="+", type=Path)
    p.add_argument("--state", type=Path)
    p.add_argument("--identity", choices=("url", "id"), default="url",
                   help="prefer feed-local IDs for shared bulletin URLs, using separate state")
    p.add_argument("--ack", action="store_true")
    p.add_argument("--save", type=Path, help="new JSONL file for all changes")
    p.add_argument("--summary", action="store_true", help="one row per feed with new, revised and duplicate counts")
    a = options(p)
    if a.ack and (not a.state or not a.save or a.offset):
        p.error("ack requires --state, a new --save path and no offset")
    if a.state and a.save and a.state.resolve() == a.save.resolve():
        p.error("keep the database and output separate")
    if a.state and any(path.resolve() == a.state.resolve() for path in a.feeds):
        p.error("use a separate feed history path")
    target = a.state if a.state and (a.ack or a.state.exists()) else ":memory:"
    with closing(sqlite3.connect(target, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE" if a.ack else "BEGIN")
        marker = db.execute("PRAGMA application_id").fetchone()[0]
        if marker != MARKER:
            if marker or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError("not a feed history")
            db.execute("CREATE TABLE seen(k TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            db.execute(f"PRAGMA application_id={MARKER}")
        pending, out = {}, []
        count = duplicates = 0
        totals = []
        for path in a.feeds:
            initial, dup, start = count, duplicates, len(out)
            added = 0
            for ident, title, link, detail, date in checked_rows(path):
                count += 1
                key = link or (str(path.resolve()) + "::" + (ident or title))
                if not (link or ident or title):
                    raise ValueError(f"unidentifiable entry in {path.name}")
                if a.identity == "id" and ident:
                    key = "id:" + json.dumps([str(path.resolve()), ident], ensure_ascii=False)
                body = detail
                digest = hashlib.sha256((literal(title) + "\0" + body).encode()).hexdigest()
                if key in pending:
                    duplicates += 1
                    continue
                pending[key] = digest
                prior = db.execute("SELECT digest FROM seen WHERE k=?", (key,)).fetchone()
                if prior and prior[0] == digest:
                    continue
                added += int(prior is None)
                out.append(dict(change="revised" if prior else "new", feed=path.name,
                                title=title, date=date, url=link, id=ident, text=body))
            if a.summary:
                totals.append(f"{path} entries={count-initial} new={added} revised={len(out)-start-added} "
                              f"duplicates={duplicates-dup}")
        if a.save:
            with a.save.open("x", encoding="utf-8") as f:
                for item in out:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        if a.ack:
            db.executemany("INSERT OR REPLACE INTO seen VALUES (?,?)", pending.items())
        else:
            db.rollback()
        header = f"entries={count} duplicates={duplicates} changes={len(out)} ack={a.ack}"

        def report():
            yield header
            if a.summary:
                yield from totals
            else:
                for v in out:
                    yield f"{v['change']} {v['title']} {v['url'] or v['id']}"
        emit(a, report())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, ET.ParseError, sqlite3.Error) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
