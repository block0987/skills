#!/usr/bin/env python3
"""Fold overlapping ripgrep contexts and sample distinct files before repeat hits."""
import argparse
import base64
from collections import defaultdict
import json
import os
import subprocess
import sys
import tempfile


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


def raw(field):
    return field["text"].encode() if "text" in field else base64.b64decode(field["bytes"])


def excerpt(data, width):
    payload = raw(data["lines"]).rstrip(b"\r\n")
    start = data.get("submatches") or []
    focus = start[0]["start"] if start else 0
    text = payload.decode("utf-8", "replace")
    pos = len(payload[:focus].decode("utf-8", "replace"))
    a = min(max(0, pos - width // 3), max(0, len(text) - width))
    b = a + width
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("query")
    p.add_argument("paths", nargs="*", default=["."])
    p.add_argument("--regex", action="store_true")
    p.add_argument("-i", "--ignore-case", action="store_true")
    p.add_argument("-g", "--glob", action="append", default=[])
    p.add_argument("-C", "--context", type=int, default=2)
    p.add_argument("--per-file", type=int, default=3, help="maximum windows per path")
    p.add_argument("--width", type=int, default=180, help="characters per source line")
    p.add_argument("--counts", action="store_true", help="rank files by matched lines, omit excerpts")
    args = options(p)
    if args.per_file < 1 or args.width < 16 or args.context < 0 or not args.query:
        p.error("check query, window count, context and width (minimum 16)")
    cmd = ["rg", "--no-config", "--json", "--sort", "path", "-C", str(0 if args.counts else args.context)]
    if not args.regex:
        cmd.append("-F")
    if args.ignore_case:
        cmd.append("-i")
    for glob in args.glob:
        cmd += ["-g", glob]
    cmd += ["-e", args.query, "--", *args.paths]
    windows = defaultdict(list)
    counts = defaultdict(int)
    hits = spans = clipped = 0
    dest = None
    current, last = None, -2
    with tempfile.TemporaryFile() as err:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as proc:
            for event in proc.stdout:
                row = json.loads(event)
                if row["type"] not in ("context", "match"):
                    continue
                data = row["data"]
                name = os.fsdecode(raw(data["path"]))
                n = data["line_number"]
                if n is None:
                    continue
                match = row["type"] == "match"
                hits += int(match)
                if args.counts:
                    if match:
                        counts[name] += 1
                    continue
                groups = windows[name]
                if name != current or n > last + 1:
                    spans += 1
                    if len(groups) < args.per_file:
                        groups.append([])
                        dest = groups[-1]
                    else:
                        dest = None
                current, last = name, n
                if dest is not None:
                    if len(dest) < 200:
                        dest.append(f"{n}{'>' if match else '|'}{excerpt(data, args.width)}")
                    else:
                        clipped += 1
        if proc.returncode not in (0, 1):
            err.seek(0)
            raise ValueError(err.read(420).decode(errors="replace").strip() or "ripgrep failed")
    if args.counts:
        out = [f"matched-lines={hits} files={len(counts)}"]
        for path, count in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
            out.append(f"{count} {path if path.isprintable() else repr(path)}")
        emit(args, out)
        return
    kept = sum(map(len, windows.values()))
    out = [f"matched-lines={hits} files={len(windows)} windows={kept}/{spans} "
           f"long-window-lines-skipped={clipped}"]
    for i in range(max(map(len, windows.values()), default=0)):
        for name, groups in windows.items():
            if i < len(groups):
                out.append(name if name.isprintable() else repr(name))
                out.extend(groups[i])
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
