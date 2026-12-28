#!/usr/bin/env python3
"""Index Git patches, then expand only the hunks requested by ID."""
import argparse
import hashlib
import os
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


def add_git_options(p):
    p.add_argument("--base", help="compare against this local revision or merge base A...B")
    p.add_argument("--staged", action="store_true", help="inspect the index")
    p.add_argument("paths", nargs="*", help="optional pathspecs from the repository root")


def git(*args, probe=False):
    result = subprocess.run(["git", "--no-pager", "--no-optional-locks", *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        if probe:
            return None
        raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "git failed")
    return result.stdout


def changes(args, context):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("run from the Git worktree root")
    if args.base and args.base.startswith("-"):
        raise ValueError("invalid revision")
    flags = ["--cached"] if args.staged else []
    if args.base:
        flags.append(args.base)
    elif not args.staged:
        if git("rev-parse", "--verify", "HEAD", probe=True) is None:
            raise ValueError("unborn branch: use --staged to inspect the index")
        flags.append("HEAD")
    raw = git("diff", "--raw", "-z", "--patch", "--no-color", "--no-ext-diff",
              "--no-textconv", "--no-relative", "--find-renames", "--submodule=short",
              "--inter-hunk-context=0", "--output-indicator-new=+", "--output-indicator-old=-",
              f"-U{context}", *flags, "--", *args.paths)
    if not raw:
        return []
    meta, boundary, patch = raw.partition(b"\0\0")
    if not boundary:
        raise ValueError("unexpected Git output; check for unresolved conflicts")
    fields = iter(meta.split(b"\0"))
    rows = []
    for header in fields:
        status = header.split()[-1].decode("ascii")
        old = next(fields, None)
        new = next(fields, None) if status[0] in "RC" else old
        if not old or not new or header.startswith(b"::") or status == "U":
            raise ValueError("unmerged paths; resolve conflicts before summarizing")
        rows.append((status, os.fsdecode(old), os.fsdecode(new)))
    patches = re.split(rb"(?m)^diff --git ", patch)[1:]
    if len(patches) != len(rows):
        raise ValueError("unsupported patch layout; inspect git diff for type changes or conflicts")
    return [(*row, part) for row, part in zip(rows, patches)]


def label(name):
    return name if name.isprintable() else repr(name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_git_options(p)
    p.add_argument("--show", "-s", action="append", metavar="ID", help="repeat for several hunks")
    p.add_argument("-U", "--context", type=int, default=2, help="context lines, affects IDs")
    p.add_argument("--untracked", action="store_true", help="also list untracked names only")
    p.add_argument("--files", action="store_true", help="show file totals without hunk IDs")
    args = options(p)
    if args.files and args.show:
        p.error("choose --files or --show")
    if args.context < 0:
        p.error("context must be nonnegative")
    files = changes(args, args.context)
    summary, hunks = [], {}
    plus = minus = count = 0
    for status, old, new, patch in files:
        parts = re.split(rb"(?m)(?=^@@ -\d+)", patch)
        meta, blocks = parts[0], parts[1:]
        path = label(new) if old == new else f"{label(old)} -> {label(new)}"
        added = sum(b.count(b"\n+") for b in blocks)
        removed = sum(b.count(b"\n-") for b in blocks)
        plus += added
        minus += removed
        note = "binary" if b"\nBinary files " in meta else f"+{added} -{removed}"
        if not blocks and note != "binary":
            note = "metadata only"
        summary.append(f"{status} {path}  {note}")
        count += len(blocks)
        if args.files:
            continue
        for block in blocks:
            digest = hashlib.blake2s(os.fsencode(new) + b"\0" + block, digest_size=6).hexdigest()
            if digest in hunks:
                raise ValueError("ambiguous hunk ID")
            # An index only needs the first line. Decode bodies solely for requested IDs.
            hunks[digest] = None
            if args.show and digest in args.show:
                body = block.decode("utf-8", "replace").rstrip("\n")
                hunks[digest] = f"{path} [{digest}]\n{body}"
            elif not args.show:
                heading = block[:560].split(b"\n", 1)[0].decode("utf-8", "replace")
                summary.append(f"  {digest} {heading[:140]}")
    if args.show:
        unknown = set(args.show) - hunks.keys()
        if unknown:
            p.error(f"unknown or stale hunk: {sorted(unknown)[0]} (keep revision and -U unchanged)")
        emit(args, (hunks[key] for key in dict.fromkeys(args.show)))
        return
    untracked = []
    if args.untracked:
        names = git("ls-files", "--others", "--exclude-standard", "-z", "--", *args.paths)
        untracked = ["? " + label(os.fsdecode(k)) for k in names.split(b"\0") if k]
    heading = f"tracked files={len(files)} hunks={count} +{plus} -{minus}"
    if args.untracked:
        heading += f" untracked={len(untracked)} (names only)"
    emit(args, [heading, *summary, *untracked])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
