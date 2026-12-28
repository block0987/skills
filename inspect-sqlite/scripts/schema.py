#!/usr/bin/env python3
"""Read SQLite catalog metadata, foreign keys, index columns and DDL differences."""
import argparse
from collections import defaultdict
from contextlib import closing
import difflib
import json
from pathlib import Path
import sqlite3
import sys


def options(parser):
    parser.add_argument("--budget", type=int, default=3200,
                        help="maximum output characters including footer (min 128)")
    parser.add_argument("--offset", type=int, default=0, help="resume at this character")
    args = parser.parse_args()
    if args.budget < 128 or args.offset < 0:
        parser.error("use --budget >= 128 and --offset >= 0")
    return args


def emit(args, lines):
    """Page a deterministic stream. Stop pulling rows once this page is full."""
    buf, skip, room = [], args.offset, args.budget
    for line in lines:
        line = str(line) + "\n"
        if not line.isascii():
            line = line.encode("utf-8", "backslashreplace").decode("utf-8")
        if skip >= len(line):
            skip -= len(line)
            continue
        line, skip = line[skip:], 0
        buf.append(line[:room])
        room -= len(line)
        if room < 0:
            break
    page = "".join(buf)
    if room < 0:
        stop = args.budget - 44
        boundary = page.rfind("\n", stop // 2, stop)
        stop = boundary + 1 if boundary >= 0 else stop
        page = page[:stop] + f"\n[more: --offset {args.offset + stop}]\n"
    sys.stdout.buffer.write(page.encode("utf-8"))


def catalog(db):
    return {(kind, name): (table, sql) for kind, name, table, sql in db.execute(
        "SELECT type,name,tbl_name,sql FROM main.sqlite_schema "
        "WHERE substr(name,1,7) != 'sqlite_' ORDER BY type,name")}


def connect(path):
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"expected SQLite file: {path}")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("BEGIN")
    return db


def q(name):
    if name is None:
        return "(implicit)"
    return name if name.isidentifier() else json.dumps(name, ensure_ascii=False)


def relations(db, table):
    groups = defaultdict(list)
    for row in db.execute("SELECT * FROM pragma_foreign_key_list(?, 'main') ORDER BY id,seq", (table,)):
        num, seq, parent, col, target, update, delete, _ = row[:8]
        groups[num].append((parent, q(col), q(target), update, delete))
    for parts in groups.values():
        parent, _, _, update, delete = parts[0]
        local = ",".join(r[1] for r in parts)
        remote = ",".join(r[2] for r in parts)
        actions = ""
        if update != "NO ACTION":
            actions += f" update={update}"
        if delete != "NO ACTION":
            actions += f" delete={delete}"
        yield parent, f"{q(table)}({local}) -> {q(parent)}({remote}){actions}"


def describe(db, cat, args):
    tables = {name: kind for (kind, name) in cat if kind in ("table", "view")}
    if args.table and args.table not in tables:
        raise ValueError(f"unknown table or view {args.table!r}")
    chosen = [args.table] if args.table else sorted(tables)
    yield f"tables={list(tables.values()).count('table')} views={list(tables.values()).count('view')}"
    for name in chosen:
        if args.relations:
            for _, detail in relations(db, name):
                yield detail
            continue
        cols = []
        for _, col, typ, nn, default, pk, hidden in db.execute(
                "SELECT * FROM pragma_table_xinfo(?, 'main') ORDER BY cid", (name,)):
            title = q(col) + (":" + typ if typ else "")
            if pk:
                title += f" PK{pk}"
            if nn:
                title += "!"
            if hidden:
                title += " hidden" if hidden == 1 else " generated"
            if args.table and default is not None:
                title += f"={default}"
            cols.append(title)
        yield f"{tables[name]} {q(name)} " + ", ".join(cols)
        for _, detail in relations(db, name):
            yield "  FK " + detail
        if args.table or args.indexes:
            for _, index, unique, origin, partial in db.execute(
                    "SELECT * FROM pragma_index_list(?, 'main') ORDER BY name", (name,)):
                columns = []
                for _, cid, col, desc, coll, key in db.execute(
                        "SELECT * FROM pragma_index_xinfo(?, 'main') ORDER BY seqno", (index,)):
                    if key:
                        columns.append((q(col) if cid >= 0 else "(expression)") + (" DESC" if desc else ""))
                tags = (" unique" if unique else "") + (" partial" if partial else "")
                yield f"  index {q(index)}{tags} ({', '.join(columns)})"
        if args.ddl:
            for (kind, _), (owner, sql) in cat.items():
                if owner == name and sql:
                    yield sql
    if args.table:
        for other in sorted(tables):
            if other != args.table and tables[other] == "table":
                for parent, detail in relations(db, other):
                    if parent.casefold() == args.table.casefold():
                        yield "  incoming " + detail


def compare(old, new, args):
    keys = sorted(old.keys() | new.keys())
    if args.table:
        keys = [k for k in keys if args.table in (old.get(k, (None,))[0], new.get(k, (None,))[0])]
        if not keys:
            raise ValueError("table not found in either catalog")
    changes = [key for key in keys if old.get(key) != new.get(key)]
    yield f"catalog changes={len(changes)}"
    for k in changes:
        mark = "+" if k not in old else "-" if k not in new else "~"
        yield f"{mark} {k[0]} {q(k[1])}"
        if args.ddl:
            a = (old.get(k, (None, ""))[1] or "").splitlines()
            b = (new.get(k, (None, ""))[1] or "").splitlines()
            yield from list(difflib.unified_diff(a, b, n=1, lineterm=""))[2:]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("database", type=Path)
    p.add_argument("--table", "-t", help="one table or view")
    p.add_argument("--indexes", action="store_true")
    p.add_argument("--ddl", action="store_true", help="show CREATE statements or their changes")
    p.add_argument("--before", type=Path, help="compare against this previous database")
    p.add_argument("--relations", action="store_true", help="only foreign keys, including incoming for -t")
    args = options(p)
    if args.relations and (args.ddl or args.before or args.indexes):
        p.error("--relations is a schema view, optionally with --table")
    with closing(connect(args.database)) as db:
        now = catalog(db)
        if args.before:
            with closing(connect(args.before)) as baseline:
                emit(args, compare(catalog(baseline), now, args))
        else:
            emit(args, describe(db, now, args))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, sqlite3.Error) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
