#!/usr/bin/env python3
"""Index Git patches, then expand only the hunks requested by ID."""
import argparse
import hashlib
import os
import re
import sys
from output import options, emit
from patches import add_git_options, changes, git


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
