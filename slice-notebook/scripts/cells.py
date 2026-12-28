#!/usr/bin/env python3
"""Inspect Jupyter source cells and compare revisions without replaying saved outputs."""
import argparse
from collections import Counter
from difflib import SequenceMatcher, unified_diff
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


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        doc = json.load(stream)
    if not isinstance(doc, dict) or not isinstance(doc.get("cells"), list):
        raise ValueError("expected a notebook with a cells array")
    rows = []
    for i, cell in enumerate(doc["cells"], 1):
        if not isinstance(cell, dict) or not isinstance(cell.get("cell_type"), str):
            raise ValueError(f"invalid cell {i}")
        source = cell.get("source")
        if isinstance(source, list) and all(isinstance(s, str) for s in source):
            source = "".join(source)
        if not isinstance(source, str):
            raise ValueError(f"invalid source in cell {i}")
        outputs = cell.get("outputs", [])
        if not isinstance(outputs, list):
            raise ValueError(f"invalid outputs in cell {i}")
        errors = [str(o.get("ename", "error"))[:70] for o in outputs
                  if isinstance(o, dict) and o.get("output_type") == "error"]
        rows.append((i, cell["cell_type"], source, errors))
    return rows


def preview(row, include_errors=True):
    n, kind, text, errors = row
    first = next((s.strip() for s in text.splitlines() if s.strip()), "")
    note = f" saved-error={','.join(errors)}" if errors and include_errors else ""
    return f"{n} {kind} L{len(text.splitlines())}{note} {first[:105]}"


def compare(old, new, full):
    before, after = [[(kind, text) for _, kind, text, _ in seq] for seq in (old, new)]
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    ops = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    yield f"source blocks changed={len(ops)} cells={len(before)}->{len(after)}"
    for op, a, b, c, d in ops:
        yield f"{op} old={list_range(a,b)} new={list_range(c,d)}"
        if not full:
            for row in old[a:b]:
                yield "- " + preview(row, False)
            for row in new[c:d]:
                yield "+ " + preview(row, False)
            continue
        left, right = [], []
        for lines, group in ((left, old[a:b]), (right, new[c:d])):
            for _, kind, text, _ in group:
                lines.append(f"[{kind}]")
                lines.extend(text.split("\n"))
        yield from list(unified_diff(left, right, n=2, lineterm=""))[2:]


def list_range(start, stop):
    if start == stop:
        return "-"
    return str(stop) if stop == start + 1 else f"{start+1}-{stop}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    select = p.add_mutually_exclusive_group()
    select.add_argument("--cell", "-c", type=int, action="append", help="1-based; repeatable")
    select.add_argument("--before", type=Path)
    p.add_argument("--patch", action="store_true", help="expand source diff")
    select.add_argument("--find", help="show only matching source lines with cell and line numbers")
    args = options(p)
    if args.patch and not args.before:
        p.error("--patch requires --before")
    rows = read(args.file)
    if args.before:
        emit(args, compare(read(args.before), rows, args.patch))
        return
    if args.find is not None:
        if not args.find:
            p.error("empty search")
        needle = args.find.casefold()
        def matches():
            count = 0
            for cell, kind, source, _ in rows:
                for line, text in enumerate(source.splitlines(), 1):
                    if needle in text.casefold():
                        count += 1
                        yield f"{cell}:{line} {kind} {text}"
            yield f"matching lines={count}"
        emit(args, matches())
        return
    if args.cell:
        view = []
        for n in dict.fromkeys(args.cell):
            if n < 1 or n > len(rows):
                p.error(f"unknown cell {n}")
            _, kind, source, _ = rows[n-1]
            view.append(f"[cell {n} {kind}]")
            view.extend(f"{i}|{s}" for i, s in enumerate(source.splitlines(), 1))
        emit(args, view)
        return
    types = Counter(row[1] for row in rows)
    header = f"cells={len(rows)} " + " ".join(f"{k}={v}" for k, v in sorted(types.items()))
    emit(args, [header, *map(preview, rows)])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
