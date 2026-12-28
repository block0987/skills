#!/usr/bin/env python3
"""Count JSON types and presence at each path. Values require explicit selection."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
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


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key {k!r}")
        obj[k] = v
    return obj


def invalid(name):
    raise ValueError(f"invalid JSON constant {name}")


class JsonInteger(str):
    """Preserve the original numeric spelling when extracting a subtree."""


class JsonFloat(str):
    """Avoid binary rounding of JSON decimal literals."""


def compact(value):
    if isinstance(value, (JsonFloat, JsonInteger)):
        return str(value)
    if isinstance(value, dict):
        return "{" + ",".join(compact(k) + ":" + compact(v) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(compact, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def documents(stream, lines):
    opts = dict(object_pairs_hook=unique, parse_constant=invalid,
                parse_int=JsonInteger, parse_float=JsonFloat)
    if lines:
        for n, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield json.loads(line, **opts)
                except ValueError as exc:
                    raise ValueError(f"line {n}: {exc}") from None
    else:
        yield json.load(stream, **opts)


def select(obj, pointer):
    if pointer == "":
        return obj
    if not pointer.startswith("/"):
        raise ValueError("expected a JSON pointer like /items/0")
    for part in pointer[1:].split("/"):
        if any(not t or t[0] not in "01" for t in part.split("~")[1:]):
            raise ValueError(f"invalid escape in {pointer!r}")
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, dict) and key in obj:
            obj = obj[key]
        elif (isinstance(obj, list) and key.isascii() and key.isdecimal()
              and (len(key) == 1 or key[0] != "0") and int(key) < len(obj)):
            obj = obj[int(key)]
        else:
            raise ValueError(f"missing pointer {pointer!r}")
    return obj


TYPES = {dict: "object", list: "array", str: "str", JsonInteger: "int",
         JsonFloat: "float", bool: "bool", type(None): "null"}


class Profile:
    def __init__(self, args):
        self.args = args
        self.counts = defaultdict(Counter)
        self.sizes = {}
        self.dropped = self.cut = 0

    def visit(self, obj, path=()):
        if path not in self.counts and len(self.counts) >= self.args.max_paths:
            self.dropped += 1
            return
        self.counts[path][TYPES[type(obj)]] += 1
        if isinstance(obj, list):
            lo, hi = self.sizes.get(path, (len(obj), len(obj)))
            self.sizes[path] = min(lo, len(obj)), max(hi, len(obj))
        if len(path) >= self.args.depth:
            if isinstance(obj, (dict, list)) and obj:
                self.cut += 1
        elif isinstance(obj, dict):
            for key, value in obj.items():
                self.visit(value, path + (key,))
        elif isinstance(obj, list):
            for item in obj:
                self.visit(item, path + (None,))

    def rows(self):
        yield (f"roots={self.counts[()].total()} paths={len(self.counts)} "
               f"depth-cut={self.cut} path-cap-skips={self.dropped}")
        for path, counts in self.counts.items():
            extra = ""
            if path and path[-1] is not None:
                missing = self.counts[path[:-1]]["object"] - counts.total()
                if missing:
                    extra += f" missing={missing}"
            if self.args.issues and not (extra or "null" in counts or len(counts) > 1):
                continue
            name = "$" + "".join("[*]" if k is None else
                                f"[{json.dumps(k, ensure_ascii=False)}]" for k in path)
            types = " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
            if path in self.sizes:
                lo, hi = self.sizes[path]
                extra += f" len={lo}..{hi}"
            yield f"{name} {types}{extra}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", help="JSON, .jsonl, .ndjson or - for stdin")
    p.add_argument("--lines", action="store_true", help="one document per nonblank line")
    p.add_argument("--at", default="", help="profile a JSON pointer per document")
    p.add_argument("--get", metavar="POINTER", help="print a value instead of profiling")
    p.add_argument("--depth", type=int, default=6)
    p.add_argument("--max-paths", type=int, default=2500)
    p.add_argument("--issues", action="store_true", help="only mixed, nullable or missing paths")
    args = options(p)
    if args.issues and args.get is not None:
        p.error("--issues requires a profile")
    if args.depth < 0 or args.max_paths < 1 or (args.at and args.get is not None):
        p.error("check depth, max paths, or select either --at or --get")
    stream = nullcontext(sys.stdin.buffer) if args.file == "-" else open(args.file, "rb")
    use_lines = args.lines or Path(args.file).suffix.lower() in (".jsonl", ".ndjson")
    profile = Profile(args)
    with stream as f:
        docs = documents(f, use_lines)
        if args.get is not None:
            emit(args, (compact(select(doc, args.get)) for doc in docs))
            return
        for doc in docs:
            profile.visit(select(doc, args.at))
    if not profile.counts:
        raise ValueError("no records")
    emit(args, profile.rows())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
