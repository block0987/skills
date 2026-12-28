#!/usr/bin/env python3
"""Stream tabular data with bounded distinct counters and Decimal comparisons."""
import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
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


class Column:
    def __init__(self,label):
        self.label = label
        self.missing = self.leading = self.maxlen = 0
        self.counts, self.values = Counter(), set()
        self.lo = self.hi = None

    def add(self,raw,a):
        v = raw.strip()
        if v in a.null:
            self.missing += 1
            return
        self.maxlen = max(self.maxlen,len(raw))
        if len(self.values) <= a.distinct:
            self.values.add(hash(raw))
        if re.fullmatch(r"[+-]?[0-9]+",v):
            self.counts["int"] += 1
            self.leading += int(len(v) > 1 and v.startswith("0"))
        elif re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?",v):
            self.counts["decimal"] += 1
        else:
            try:
                if len(v)!=10:
                    raise ValueError
                date.fromisoformat(v)
                self.counts["date"] += 1
            except ValueError:
                self.counts["text"] += 1
            return
        if a.ranges:
            try:
                n = Decimal(v)
            except InvalidOperation:
                raise ValueError("unsupported numeric exponent") from None
            self.lo = n if self.lo is None else min(self.lo,n)
            self.hi = n if self.hi is None else max(self.hi,n)

    def describe(self,a,i):
        size = len(self.values)
        count = f">{a.distinct}" if size > a.distinct else str(size)
        kinds = " ".join(f"{k}={v}" for k,v in self.counts.most_common())
        flags = f" leading-zero={self.leading}" if self.leading else ""
        if self.lo is not None:
            flags += f" numeric-range={self.lo}..{self.hi}"
        return (f"{i} {self.label!r} null={self.missing} distinct={count} "
                f"max-chars={self.maxlen} {kinds}{flags}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--encoding", default="utf-8-sig")
    p.add_argument("--delimiter", help="one character or 'tab'")
    p.add_argument("--null", action="append", default=[""])
    p.add_argument("--ranges", action="store_true")
    p.add_argument("--no-header", action="store_true")
    p.add_argument("--distinct", type=int, default=1024)
    p.add_argument("--issues", action="store_true", help="only missing, mixed, leading-zero or problematic headers")
    a = options(p)
    delim = a.delimiter or ("tab" if a.file.suffix.lower() == ".tsv" else ",")
    if delim == "tab":
        delim = "\t"
    if len(delim)!=1 or delim in "\n\r" or not 1 <= a.distinct <= 100000:
        p.error("choose one delimiter and a distinct cap of 1..100000")
    csv.field_size_limit(8*1024*1024)
    cols = []
    count = ragged = blanks = extra = 0
    sample = []
    try:
        f = a.file.open(encoding=a.encoding,newline="")
    except LookupError:
        raise ValueError("unknown encoding") from None
    with f:
        reader = csv.reader(f, delimiter=delim, strict=True)
        for row in reader:
            if not row:
                blanks += 1
                continue
            if not cols:
                labels = [f"c{i+1}" for i in range(len(row))] if a.no_header else row
                cols = [Column(s) for s in labels]
                if not a.no_header:
                    continue
            count += 1
            if len(row) != len(cols):
                ragged += 1
                extra += max(0,len(row)-len(cols))
                if len(sample)<8:
                    sample.append(reader.line_num)
            for i,c in enumerate(cols):
                c.add(row[i] if i < len(row) else "",a)
    dup = len(cols)-len({c.label for c in cols})
    header = (f"rows={count} columns={len(cols)} duplicate-headers={dup} blank-lines={blanks} "
              f"ragged={ragged} extra-fields={extra} ragged-end-lines={sample}")
    names = Counter(c.label for c in cols)
    def show(c):
        return (not a.issues or c.missing or c.leading or len(c.counts) > 1
                or not c.label.strip() or names[c.label] > 1)
    emit(a, [header, *(c.describe(a, i) for i, c in enumerate(cols, 1) if show(c))])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, csv.Error) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
