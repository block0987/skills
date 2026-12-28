#!/usr/bin/env python3
"""Intersect Git additions with coverage.py JSON or LCOV measurements."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import sys
from output import options, emit
from patches import add_git_options, changes


def normalize(path):
    return os.path.normpath(path.replace("\\", "/")).replace("\\", "/")


def load_report(path):
    data = defaultdict(dict)
    with path.open(encoding="utf-8-sig") as stream:
        start = stream.read(1024).lstrip()
        stream.seek(0)
        if start.startswith("{"):
            doc = json.load(stream)
            if not isinstance(doc, dict) or not isinstance(doc.get("files"), dict):
                raise ValueError("expected coverage.py JSON with files")
            for name, item in doc["files"].items():
                if not isinstance(item, dict) or not all(isinstance(item.get(k), list)
                        for k in ("executed_lines", "missing_lines")):
                    raise ValueError(f"missing line arrays for {name}")
                lines = data[normalize(name)]
                for field in ("missing_lines", "executed_lines"):
                    if any(type(n) is not int or n <= 0 for n in item[field]):
                        raise ValueError(f"invalid {field} in {name}")
                for n in item["missing_lines"]:
                    lines.setdefault(int(n), False)
                for n in item["executed_lines"]:
                    lines[int(n)] = True
        else:
            lines = None
            for line in stream:
                if line.startswith("SF:"):
                    lines = data[normalize(line[3:].rstrip("\r\n"))]
                elif line.startswith("DA:"):
                    parts = line[3:].split(",")
                    if lines is None or len(parts) < 2:
                        raise ValueError("malformed LCOV line")
                    n, hits = int(parts[0]), int(parts[1])
                    if n <= 0 or hits < 0:
                        raise ValueError("invalid LCOV line number or count")
                    lines[n] = lines.get(n, False) or hits > 0
                elif line.startswith("end_of_record"):
                    lines = None
            if not data:
                raise ValueError("expected LCOV SF records or coverage.py JSON")
    return data


def ranges(nums):
    out = []
    for n in sorted(nums):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--strip", help="remove this path prefix from report names")
    add_git_options(p)
    p.add_argument("--gaps", action="store_true", help="hide fully measured, covered files")
    args = options(p)
    files = changes(args, 0)
    data = load_report(args.report)
    names = defaultdict(list)
    for name in data:
        key = name
        if args.strip:
            key = key.removeprefix(normalize(args.strip).rstrip("/") + "/")
        if os.path.isabs(key):
            try:
                key = normalize(os.path.relpath(key))
            except ValueError:
                pass
        names[key].append(name)
    details = []
    hit = measured = other = unmatched = 0
    for _, _, path, patch in files:
        added = set()
        for first, count in re.findall(rb"(?m)^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", patch):
            added.update(range(int(first), int(first) + int(count or 1)))
        if not added:
            continue
        keys = names.get(path, [])
        if len(keys) != 1:
            why = "unmatched" if not keys else "ambiguous"
            details.append((1, f"{path} {why} +{len(added)}"))
            unmatched += len(added)
            continue
        lines = data[keys[0]]
        present = added.intersection(lines)
        missing = {n for n in present if not lines[n]}
        unseen = len(added) - len(present)
        measured += len(present)
        hit += len(present) - len(missing)
        other += unseen
        row = f"{path} hit={len(present) - len(missing)}/{len(present)}"
        if missing:
            row += " miss=" + ranges(missing)
        if unseen:
            row += f" no-data={unseen}"
        if missing or unseen or not args.gaps:
            details.append((0 if missing else 2, row))
    ratio = f"{hit / measured:.1%}" if measured else "n/a"
    header = f"added lines: hit={hit}/{measured} ({ratio}) no-data={other} unmatched={unmatched}"
    emit(args, [header, *(s for _, s in sorted(details))])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
