#!/usr/bin/env python3
"""Condense a log or run a command directly, retaining its exit status."""
import argparse
from collections import deque
from contextlib import ExitStack
import re
import subprocess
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


ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*?(?:\x07|\x1b\\))")
ERROR = re.compile(r"(?i)\b(?:error\w*|fatal|panic|exception|failed|failures?|"
                   r"traceback|assertion\w*|[a-z_]\w*(?:exception|error))\b|^E\s{2,}|^not ok ")
WARN = re.compile(r"(?i)\b(?:warning\w*|warn|deprecated|[a-z_]\w*warning)\b")
STAMP = re.compile(r"^\s*\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d[.,+\d:Z-]*\]?\s*")
FRAME = re.compile(r'^\s*(?:File ".+", line \d+|at .+:\d+:\d+)')
# Ruff concise, GCC and TypeScript diagnostics may recur at many locations.
CODE = re.compile(r"^.+?(?::\d+(?::\d+)?:|\(\d+,\d+\):)\s*(?:(error|warning)\s+)?"
                  r"(\[?[A-Z]{1,8}\d{2,5}\]?)(?=[:\s])")
LINE_CAP = 256 * 1024


def clean(data):
    text = ANSI.sub("", data.decode("utf-8", "replace")).strip("\r\n")
    return "".join(ch if ch.isprintable() or ch == "\t" else " " for ch in text)


def records(stream, copy):
    """Keep the first chunk of long lines. Preserve all bytes in a requested copy."""
    while raw := stream.readline(LINE_CAP):
        if copy:
            copy.write(raw)
        total = len(raw)
        tail = raw
        while len(tail) == LINE_CAP and not tail.endswith(b"\n"):
            tail = stream.readline(LINE_CAP)
            total += len(tail)
            if copy:
                copy.write(tail)
        yield clean(raw), total, total > len(raw)


def collect(stream, args, copy):
    recent = deque(maxlen=5)
    small, groups, focus = [], {}, []
    n = total = lost = overlong = errors = 0
    prev = frame = None
    for n, (line, size, clipped) in enumerate(records(stream, copy), 1):
        overlong += int(clipped)
        total += size
        if args.line:
            if n > args.line + args.context and not copy:
                break
            if abs(n - args.line) <= args.context:
                focus.append(f"{n}|{line}" + (" [long line clipped]" if clipped else ""))
            continue
        if total <= 1400:
            small.append(line)
        if not line.strip():
            continue
        if FRAME.search(line):
            frame = (n, line[:300])
        rank = 0 if ERROR.search(line) else 1 if WARN.search(line) else None
        code = CODE.match(line)
        if code:
            rank = 1 if code[1] == "warning" else 0
        row = (n, line[:380] + ("…" if len(line) > 380 or clipped else ""))
        if rank is not None:
            key = (rank, code[2] if code and args.by_code else STAMP.sub("", row[1]).strip())
            if key in groups:
                groups[key][0] += 1
            elif len(groups) < 400 or (rank == 0 and errors < 400):
                context = frame if frame and n - frame[0] <= 4 else prev
                groups[key] = [1, row, context]
                errors += int(rank == 0)
            else:
                lost += 1
        recent.append(row)
        prev = row
    if args.line:
        if n < args.line:
            raise ValueError(f"line beyond end of log ({n})")
        return focus
    header = f"lines={n} bytes={total}"
    if total <= 1400 and not (args.summary or args.by_code):
        return [header, *small]
    header += f" diagnostic-groups={len(groups)} overflow={lost} long-lines={overlong}"
    out = [header]
    # Keep the end visible even when there are hundreds of distinct diagnostics.
    ranked = sorted(groups.items(), key=lambda pair: (pair[0][0], pair[1][1][0]))
    if ranked:
        _, (count, (num, text), before) = ranked[0]
        out.append(f"{num}|{text}" + (f" [x{count}]" if count > 1 else ""))
        if before and before[1] != text:
            out.append(f"  prior {before[0]}|{before[1]}")
    tail = {}
    for num, text in recent:
        code = CODE.match(text)
        key = code[2] if code and args.by_code else STAMP.sub("", text).strip()
        if (0, key) not in groups and (1, key) not in groups:
            tail[key] = num, text
    for num, text in sorted(tail.values()):
        out.append(f"tail {num}|{text}")
    for _, (count, (num, text), _) in ranked[1:]:
        out.append(f"{num}|{text}" + (f" [x{count}]" if count > 1 else ""))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", help="read a saved log (default stdin)")
    p.add_argument("--save", help="write a new raw log, fails if it exists")
    p.add_argument("--summary", action="store_true", help="also summarize short inputs")
    p.add_argument("--line", type=int, help="read a numbered source line and its neighbors")
    p.add_argument("-C", "--context", type=int, default=3)
    p.add_argument("--by-code", action="store_true", help="group concise lint and compiler diagnostics by code")
    p.add_argument("command", nargs=argparse.REMAINDER, help="-- executable arg ...")
    args = options(p)
    cmd = args.command
    if cmd[:1] == ["--"]:
        cmd = cmd[1:]
    if args.context < 0 or (args.line is not None and args.line < 1):
        p.error("invalid line or context")
    if cmd and (args.log or args.offset or args.line):
        p.error("use --log to inspect previous output without rerunning the command")
    status = 0
    with ExitStack() as stack:
        source = stack.enter_context(open(args.log, "rb")) if args.log else sys.stdin.buffer
        copy = stack.enter_context(open(args.save, "xb")) if args.save else None
        if cmd:
            proc = stack.enter_context(subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                                       stderr=subprocess.STDOUT))
            source = proc.stdout
        rows = collect(source, args, copy)
        if cmd:
            status = proc.wait()
            prefix = f"exit={status} "
            sys.stdout.buffer.write(prefix.encode())
            args.budget -= len(prefix)
    emit(args, rows)
    return 128 - status if status < 0 else status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
