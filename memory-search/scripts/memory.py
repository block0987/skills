#!/usr/bin/env python3
"""Incremental lexical retrieval for UTF-8 notes with local, numbered evidence."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata

APP = 0x4E4F5431
WORDS = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7a3]+|[^\W_]+", re.UNICODE)
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7a3]")
SCHEMA = """
CREATE TABLE docs(path TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE chunks(id INTEGER PRIMARY KEY, path TEXT, title TEXT, line INTEGER,
                    body TEXT, length INTEGER, FOREIGN KEY(path) REFERENCES docs ON DELETE CASCADE);
CREATE INDEX by_path ON chunks(path);
CREATE TABLE postings(term TEXT, id INTEGER, freq INTEGER, PRIMARY KEY(term,id),
                      FOREIGN KEY(id) REFERENCES chunks ON DELETE CASCADE) WITHOUT ROWID;
CREATE INDEX by_chunk ON postings(id);
"""


def paging(parser):
    parser.add_argument("--budget", type=int, default=3000, help="output characters (min 160)")
    parser.add_argument("--offset", type=int, default=0, help="resume at printed offset")
    args = parser.parse_args()
    if args.budget < 160 or args.offset < 0:
        parser.error("use --budget >= 160, --offset >= 0")
    return args


def show(args, rows):
    left, skip, buf = args.budget, args.offset, []
    for row in rows:
        row = str(row) + "\n"
        if skip >= len(row):
            skip -= len(row)
            continue
        row, skip = row[skip:], 0
        buf.append(row[:left])
        left -= len(row)
        if left < 0:
            break
    text = "".join(buf)
    if left < 0:
        stop = args.budget - 48
        nl = text.rfind("\n", stop // 2, stop)
        stop = nl + 1 if nl >= 0 else stop
        text = text[:stop] + f"\n[more: --offset {args.offset + stop}]\n"
    sys.stdout.buffer.write(text.encode("utf-8", "backslashreplace"))


def norm(text):
    return unicodedata.normalize("NFKC", text).casefold()


def terms(text, query=False):
    # Isolate CJK runs so that a Latin prefix cannot consume the following phrase.
    text = norm(text)
    for word in WORDS.findall(text):
        chunks = re.split(r"([\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7a3]+)", word)
        for run in chunks:
            if not run:
                continue
            if not CJK.match(run):
                yield run[:80]
            else:
                if not query or len(run) == 1:
                    yield from run
                for i in range(len(run) - 1):
                    yield run[i:i + 2]


def sections(text):
    title, part, size, first, fence = "", [], 0, 1, None
    for num, row in enumerate(text.splitlines(), 1):
        marker = row.lstrip()[:3]
        if marker in ("```", "~~~") and fence in (None, marker):
            fence = None if fence else marker
        heading = re.match(r"^#{1,6}\s+(.+)", row) if not fence else None
        if part and (heading or len(part) >= 28 or size + len(row) > 1800):
            yield title, first, "\n".join(part)
            part, size = [], 0
        if heading:
            title = heading[1][:160]
        if not part:
            first = num
        part.append(row)
        size += len(row)
    if part:
        yield title, first, "\n".join(part)


def prepare(db):
    db.execute("PRAGMA foreign_keys=ON")
    marker = db.execute("PRAGMA application_id").fetchone()[0]
    if marker == APP:
        return
    if marker or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
        raise ValueError("unrelated database; specify a new index path")
    db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + f"PRAGMA application_id={APP};\nCOMMIT;")


def refresh(db, root):
    def fail(exc):
        raise exc

    db.execute("BEGIN IMMEDIATE")
    prior = dict(db.execute("SELECT path,digest FROM docs"))
    changed = skipped = 0
    for here, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules")
        for name in sorted(names):
            f = Path(here)/name
            if (name.startswith(".") or f.suffix.lower() not in (".md", ".txt", ".markdown")
                    or f.is_symlink() or not f.is_file()):
                continue
            key = f.relative_to(root).as_posix()
            raw = f.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if prior.pop(key, None) == digest:
                continue
            db.execute("DELETE FROM docs WHERE path=?", (key,))
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeError:
                skipped += 1
                continue
            db.execute("INSERT INTO docs VALUES(?,?)", (key, digest))
            changed += 1
            for heading, first, body in sections(text):
                freq = Counter(terms(body))
                length = sum(freq.values())
                for token in terms(heading):
                    freq[token] += 2
                if not freq:
                    continue
                rid = db.execute("INSERT INTO chunks(path,title,line,body,length) VALUES(?,?,?,?,?)",
                                 (key, heading, first, body, length)).lastrowid
                db.executemany("INSERT INTO postings VALUES(?,?,?)",
                               ((word, rid, count) for word, count in freq.items()))
    db.executemany("DELETE FROM docs WHERE path=?", ((k,) for k in prior))
    return changed, len(prior), skipped


def rank(db, tokens):
    total, avg = db.execute("SELECT count(*),avg(length) FROM chunks").fetchone()
    scores = defaultdict(float)
    for term in sorted(tokens):
        matches = db.execute("SELECT p.id,p.freq,c.length FROM postings p JOIN chunks c ON c.id=p.id "
                             "WHERE p.term=?", (term,)).fetchall()
        idf = math.log((total + 1) / (len(matches) + 0.5))
        for rid, freq, length in matches:
            scores[rid] += idf * (freq * 2.2) / (freq + 1.2 * (0.25 + 0.75 * length / max(1, avg)))
    return scores


def note_date(path, reference):
    """Use the nearest ISO or compact date, ignoring invalid and future dates."""
    for part in reversed(Path(path).parts):
        for match in re.finditer(r"(?<!\d)(\d{4})([-_]?)(\d{2})\2(\d{2})(?!\d)", part):
            try:
                stamp = date(int(match[1]), int(match[3]), int(match[4]))
            except ValueError:
                continue
            if stamp <= reference:
                return stamp
    return None


def snippets(db, args, stats):
    query = norm(args.query.strip())
    wanted = set(terms(query, query=True))
    if not wanted or len(wanted) > 100:
        raise ValueError("use 1 to 100 search terms")
    scores = rank(db, wanted)
    best = []
    for rid, score in scores.items():
        path, title, first, body = db.execute("SELECT path,title,line,body FROM chunks WHERE id=?",
                                              (rid,)).fetchone()
        lines = body.split("\n")
        hits = [(int(query in norm(line)), len(wanted.intersection(terms(line, query=True))), -i)
                for i, line in enumerate(lines)]
        exact, _, pos = max(hits)
        focus = -pos
        left = max(0, focus - args.context)
        right = min(len(lines), focus + args.context + 1)
        stamp = note_date(path, args.as_of) if args.recency != "off" else None
        if stamp and args.recency == "boost":
            age = (args.as_of - stamp).days
            score *= 1 + .15 * 2 ** (-age / args.half_life)
        # A lexical phrase hit precedes every partial match regardless of age.
        best.append((-exact, -score, -stamp.toordinal() if stamp else 0,
                     path, first + left, title, lines[left:right]))
    best.sort()
    if args.unique:
        distinct = {}
        for item in best:
            distinct.setdefault(tuple(map(norm, item[-1])), item)
        stats_note = f" duplicates={len(best)-len(distinct)}"
        best = list(distinct.values())
    else:
        stats_note = ""
    # Pad the variable-width counters so character offsets survive cache refresh.
    yield (f"matches={len(best)} shown={min(args.top, len(best))} "
           f"indexed={stats[0]:<6} removed={stats[1]:<6} skipped={stats[2]}{stats_note}")
    for _, _, _, path, first, title, excerpt in best[:args.top]:
        yield f"{path}:{first}-{first+len(excerpt)-1} {title}"
        for n, row in enumerate(excerpt, first):
            if len(row) > 360:
                point = norm(row).find(query)
                if point < 0:
                    point = min((i for t in wanted if (i := norm(row).find(t)) >= 0), default=0)
                a = max(0, min(len(row) - 360, point - 100))
                row = ("…" if a else "") + row[a:a+360] + ("…" if a + 360 < len(row) else "")
            yield f"{n}|{row}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("query")
    p.add_argument("--db", type=Path, help="dedicated note cache, outside root")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--context", "-C", type=int, default=1)
    p.add_argument("--recency", choices=("boost", "ties", "off"), default="boost")
    p.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    p.add_argument("--half-life", type=int, default=90, help="days for the 15 percent bonus to halve")
    p.add_argument("--unique", action="store_true", help="collapse identical normalized excerpts after ranking")
    args = paging(p)
    if args.half_life < 1:
        p.error("--half-life must be positive")
    root = args.root.resolve(strict=True)
    if not root.is_dir() or args.top < 1 or args.context < 0:
        p.error("use an existing notes directory, positive top and nonnegative context")
    if args.db and (args.db.is_symlink() or args.db.resolve().is_relative_to(root)):
        p.error("choose a dedicated database outside the notes folder")
    if args.db and not args.db.exists():
        with args.db.open("xb"):
            args.db.chmod(0o600)
    with closing(sqlite3.connect(args.db or ":memory:", timeout=10)) as db, db:
        prepare(db)
        stats = refresh(db, root)
        show(args, snippets(db, args, stats))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError, sqlite3.Error) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
