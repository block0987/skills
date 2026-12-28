#!/usr/bin/env python3
"""Lease local batch items using SQLite, without executing their contents."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time
import uuid

APP = 0x51554531
SCHEMA = """
CREATE TABLE jobs(
    seq INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL,
    ticket TEXT UNIQUE,
    until REAL NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    result TEXT
);
CREATE INDEX waiting ON jobs(seq) WHERE result IS NULL;
"""


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate JSON object key")
        obj[k] = v
    return obj


def bad_number(s):
    raise ValueError(f"invalid JSON number {s}")


def decode(s):
    return json.loads(s, object_pairs_hook=unique, parse_constant=bad_number)


def line(s):
    sys.stdout.buffer.write((s + "\n").encode("utf-8"))


def create(args):
    if args.db.is_symlink():
        raise ValueError("use a new database path")
    with args.db.open("xb"):
        args.db.chmod(0o600)
    try:
        with closing(sqlite3.connect(args.db)) as db, db:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            db.execute(f"PRAGMA application_id={APP}")
            with args.source.open(encoding="utf-8-sig") as f:
                count = 0
                for n, raw in enumerate(f, 1):
                    if not raw.strip():
                        continue
                    try:
                        obj = decode(raw)
                        key = obj.get("id") if isinstance(obj, dict) else None
                        if not isinstance(key, str) or not key.strip():
                            raise ValueError("expected a nonempty string id")
                        db.execute("INSERT INTO jobs(id,payload) VALUES (?,?)", (key, raw.strip()))
                    except (ValueError, sqlite3.IntegrityError) as exc:
                        raise ValueError(f"invalid or duplicate item on line {n}: {exc}") from None
                    count += 1
                if not count:
                    raise ValueError("empty batch")
    except BaseException:
        args.db.unlink(missing_ok=True)
        raise
    print(f"loaded={count}")


def status(db, now):
    total, done, leased, attempts = db.execute(
        "SELECT count(*), count(result), sum(until>?), sum(attempts) FROM jobs", (now,)
    ).fetchone()
    return {"total": total, "done": done, "leased": leased,
            "available": total - done - leased, "attempts": attempts}


def perform(db, args):
    if db.execute("PRAGMA application_id").fetchone()[0] != APP:
        raise ValueError("not a lease-queue database")
    action = args.action
    result = None
    if action == "done":
        raw = args.result.read_text("utf-8-sig")
        decode(raw)
        result = "".join(s.strip() for s in raw.split("\n"))
    if action in ("status", "export"):
        db.execute("BEGIN")
    else:
        db.execute("BEGIN IMMEDIATE")
    now = time.time()
    if action == "status":
        return json.dumps(status(db, now))
    if action == "export":
        if args.id is not None:
            row = db.execute("SELECT result FROM jobs WHERE id=?", (args.id,)).fetchone()
            if not row:
                raise ValueError("unknown job ID")
            if row[0] is None:
                raise ValueError("job not completed")
            return '{"id":' + json.dumps(args.id, ensure_ascii=False) + ',"result":' + row[0] + "}"
        if not args.partial and db.execute("SELECT 1 FROM jobs WHERE result IS NULL LIMIT 1").fetchone():
            raise ValueError("incomplete batch; use --partial to export completed items")
        for key, data in db.execute("SELECT id,result FROM jobs WHERE result IS NOT NULL ORDER BY seq"):
            line('{"id":' + json.dumps(key) + ',"result":' + data + "}")
        return None
    if action == "claim":
        row = db.execute("SELECT seq,payload,attempts FROM jobs WHERE result IS NULL AND until<=? "
                         "ORDER BY seq LIMIT 1", (now,)).fetchone()
        if not row:
            return json.dumps({"item": None, **status(db, now)})
        seq, payload, attempts = row
        ticket, expires = uuid.uuid4().hex, now + args.seconds
        db.execute("UPDATE jobs SET ticket=?,until=?,attempts=attempts+1 WHERE seq=?",
                   (ticket, expires, seq))
        return (json.dumps({"ticket": ticket, "expires": expires, "attempt": attempts + 1})[:-1]
                + ',"item":' + payload + "}")
    if action == "renew":
        cursor = db.execute("UPDATE jobs SET until=? WHERE ticket=? AND until>? AND result IS NULL",
                            (now + args.seconds, args.ticket, now))
    else:
        cursor = db.execute("UPDATE jobs SET result=?, ticket=NULL, until=0 "
                            "WHERE ticket=? AND until>? AND result IS NULL", (result, args.ticket, now))
    if cursor.rowcount != 1:
        raise ValueError("expired, unknown or already completed ticket")
    return json.dumps({"action": action, "ok": True})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("db", type=Path)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("init").add_argument("source", type=Path)
    for name in ("claim", "done", "renew", "release"):
        action = sub.add_parser(name)
        if name != "claim":
            action.add_argument("ticket")
        if name in ("claim", "renew"):
            action.add_argument("--seconds", type=int, default=600, help="lease in seconds")
        if name == "done":
            action.add_argument("result", type=Path)
    sub.add_parser("status")
    export = sub.add_parser("export")
    export.add_argument("--partial", action="store_true")
    export.add_argument("--id", help="retrieve a single completed item, even during a batch")
    args = p.parse_args()
    if not 1 <= getattr(args, "seconds", 1) <= 604800:
        p.error("use a lease of 1 second to 7 days")
    if args.action == "init":
        return create(args)
    uri = args.db.resolve(strict=True).as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db, db:
        reply = perform(db, args)
    if reply is not None:
        line(reply)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError, sqlite3.Error) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
