#!/usr/bin/env python3
"""Compare keyed records in CSV, TSV, JSON or JSONL, independently of row order."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, DecimalException, localcontext
import json
from pathlib import Path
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


MISSING = object()


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate field {k!r}")
        obj[k] = v
    return obj


def invalid(value):
    raise ValueError(f"invalid JSON number {value}")


def rows(file):
    opts = dict(parse_int=Decimal, parse_float=Decimal, object_pairs_hook=unique,
                parse_constant=invalid)
    ext = file.suffix.lower()
    with file.open(encoding="utf-8-sig", newline="") as stream:
        if ext in (".csv", ".tsv"):
            reader = csv.reader(stream, delimiter="\t" if ext == ".tsv" else ",", strict=True)
            header = next(reader, [])
            if not header or not all(header) or len(set(header)) != len(header):
                raise ValueError(f"{file}: invalid or duplicate header")
            yield set(header)
            for record in reader:
                if not record:
                    continue
                if len(record) != len(header):
                    raise ValueError(f"{file}:{reader.line_num}: unexpected column count")
                yield dict(zip(header, record))
        elif ext in (".jsonl", ".ndjson"):
            yield set()
            for i, line in enumerate(stream, 1):
                if line.strip():
                    try:
                        yield json.loads(line, **opts)
                    except ValueError as exc:
                        raise ValueError(f"{file}:{i}: {exc}") from None
        elif ext == ".json":
            records = json.load(stream, **opts)
            if not isinstance(records, list):
                raise ValueError(f"{file}: expected an array of records")
            yield set()
            yield from records
        else:
            raise ValueError(f"{file}: use .csv, .tsv, .json, .jsonl or .ndjson")


def load(file):
    source = rows(file)
    fields = next(source)
    records = []
    for n, row in enumerate(source, 1):
        if not isinstance(row, dict):
            raise ValueError(f"{file}: record {n} must be an object")
        fields.update(row)
        records.append(row)
    return file, fields, records


def missing(inputs, cols):
    for file, fields, records in inputs:
        if fields and not set(cols) <= fields:
            return f"{file}: missing key column"
        for n, row in enumerate(records, 1):
            for col in cols:
                value = row.get(col)
                if value is None or (isinstance(value, str) and not value.strip()):
                    return f"{file}: empty key {col} at record {n}"
    return None


def keyed(file, records, cols):
    data = {}
    for n, row in enumerate(records, 1):
        key = []
        for col in cols:
            v = row[col]
            if isinstance(v, (dict, list)):
                raise ValueError(f"{file}: nonscalar key {col} at record {n}")
            key.append((type(v).__name__, v))
        key = tuple(key)
        if key in data:
            raise ValueError(f"{file}: duplicate key at record {n}")
        data[key] = row
    return data


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(same(v, w) for v, w in zip(a, b))
    return a == b


def differs(a, b, field, args):
    if field not in args.numeric or a in (MISSING, None, "") or b in (MISSING, None, ""):
        return not same(a, b)
    if isinstance(a, bool) or isinstance(b, bool):
        return not same(a, b)
    try:
        x, y = Decimal(a), Decimal(b)
        if not x.is_finite() or not y.is_finite():
            raise ValueError(f"nonfinite value in {field}")
        with localcontext() as ctx:
            top = max(x.adjusted(), y.adjusted(), args.atol.adjusted())
            bottom = min(t.as_tuple().exponent for t in (x, y, args.atol))
            if top - bottom > 100000:
                raise ValueError("numeric exponent span too large")
            ctx.prec = max(28, top - bottom + 3)
            return abs(x - y) > args.atol
    except (TypeError, DecimalException):
        raise ValueError(f"invalid decimal in {field}") from None


def show(value):
    if value is MISSING:
        return "<missing>"
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (dict, list)):
        return f"<{type(value).__name__} len={len(value)}>"
    return json.dumps(value, ensure_ascii=False)


def describe(key, args):
    return " ".join(f"{field}={show(v)}" for field, (_, v) in zip(args.key, key))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("-k", "--key", action="append", required=True, help="repeat for composite key")
    p.add_argument("--fallback-key", action="append", help="alternate key for both files if a primary value is missing")
    p.add_argument("--ignore", action="append", default=[])
    p.add_argument("--numeric", action="append", default=[], help="decimal column, repeatable")
    p.add_argument("--atol", default="0", help="absolute tolerance for --numeric columns")
    p.add_argument("--values", action="store_true", help="include changed scalar values")
    p.add_argument("--examples", type=int, default=5, help="examples per category, 0 for counts only")
    p.add_argument("--field", action="append", help="compare only this field, repeatable")
    args = options(p)
    try:
        args.atol = Decimal(args.atol)
    except DecimalException:
        p.error("invalid tolerance")
    if not args.atol.is_finite() or args.atol < 0 or (args.atol and not args.numeric):
        p.error("use nonnegative --atol with --numeric")
    keys = args.key + (args.fallback_key or [])
    if any(not name.strip() for name in keys):
        p.error("use nonempty column names")
    if set(keys) & (set(args.ignore) | set(args.numeric)) or args.examples < 0:
        p.error("key columns cannot be ignored or rounded; examples must be nonnegative")
    csv.field_size_limit(max(csv.field_size_limit(), 16 * 1024 * 1024))
    inputs = [load(args.before), load(args.after)]
    # Choose one identity scheme before building either index.
    reason = missing(inputs, args.key)
    if reason:
        if not args.fallback_key:
            raise ValueError(reason)
        args.key = args.fallback_key
        if problem := missing(inputs, args.key):
            raise ValueError("fallback: " + problem)
    a, b = (keyed(file, records, args.key) for file, _, records in inputs)
    fa, fb = (fields - set(args.ignore) for _, fields, _ in inputs)
    del inputs
    focus = set(args.field or ())
    if focus:
        if unknown := focus - (fa | fb):
            p.error(f"unknown or ignored field {sorted(unknown)[0]}")
        fa &= focus
        fb &= focus
    if unknown := set(args.numeric) - (fa | fb):
        p.error(f"unknown numeric field {sorted(unknown)[0]}")
    changes, counts = [], Counter()
    selected, ignored = sorted(focus), set(args.ignore)
    changed = 0
    for key, row in a.items():
        if key not in b:
            continue
        other = b[key]
        fields = selected if focus else sorted((row.keys() | other.keys()) - ignored)
        cols = [c for c in fields if differs(row.get(c, MISSING), other.get(c, MISSING), c, args)]
        if cols:
            counts.update(cols)
            changed += 1
            if changed <= args.examples:
                def item(c):
                    if not args.values:
                        return c
                    return f"{c}:{show(row.get(c, MISSING))}->{show(other.get(c, MISSING))}"
                changes.append("~ " + describe(key, args) + " " + " ".join(map(item, cols)))
    added, removed = b.keys() - a.keys(), a.keys() - b.keys()
    out = [f"added={len(added)} removed={len(removed)} changed={changed} "
           f"unchanged={len(a) - len(removed) - changed} examples<={args.examples}/kind "
           f"key={','.join(args.key)} fallback={'yes' if reason else 'no'}"]
    if focus:
        out.append("compared fields: " + ", ".join(sorted(focus)))
    if fa != fb:
        out.append(f"columns +{sorted(fb-fa)} -{sorted(fa-fb)}")
    if counts:
        out.append("changes " + " ".join(f"{k}={v}" for k, v in counts.most_common()))
    out.extend(changes)
    for symbol, keys in [("+", added), ("-", removed)]:
        out.extend(f"{symbol} {describe(k, args)}" for k in sorted(keys)[:args.examples])
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, csv.Error) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
