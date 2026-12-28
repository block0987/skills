#!/usr/bin/env python3
"""Compare regular files to a relocatable, content-addressed workspace snapshot."""
import argparse
from collections import Counter
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import sys
from state import fingerprint, save_json
from output import options, emit

FORMAT = "workspace-delta/1"
SKIP = {".git", ".hg", ".svn", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def scan(root, exclude):
    def fail(exc):
        raise exc

    def skip(path):
        label = path.relative_to(root).as_posix()
        return path.is_symlink() or any(fnmatchcase(label, rule) for rule in exclude)

    files, ignored = {}, 0
    for here, dirs, names in os.walk(root, onerror=fail):
        base = Path(here)
        keep = sorted(d for d in dirs if d not in SKIP and not skip(base/d))
        ignored += len(dirs) - len(keep)
        dirs[:] = keep
        for name in sorted(names):
            path = base / name
            if skip(path) or not path.is_file():
                ignored += 1
                continue
            files[path.relative_to(root).as_posix()] = fingerprint(path)
    return files, ignored


def differences(before, after, ignored):
    added, removed = after.keys() - before.keys(), before.keys() - after.keys()
    modified = {k for k in before.keys() & after.keys() if before[k] != after[k]}
    n1 = Counter(v[1] for v in before.values())
    n2 = Counter(v[1] for v in after.values())
    prior = {before[k][1]: k for k in removed if n1[before[k][1]] == 1}
    moved = []
    for new in sorted(added):
        digest = after[new][1]
        if digest in prior and n2[digest] == 1:
            old = prior[digest]
            moved.append((old, new))
            removed.remove(old)
            added.remove(new)
    yield (f"added={len(added)} changed={len(modified)} moved?={len(moved)} "
           f"removed={len(removed)} skipped={ignored}")
    for tag, names in [("+", added), ("~", modified), ("-", removed)]:
        for name in sorted(names):
            meta = before[name] if tag == "-" else after[name]
            yield f"{tag} {json.dumps(name, ensure_ascii=False)} {meta[0]}B"
    for pair in moved:
        yield "move? " + " -> ".join(json.dumps(n, ensure_ascii=False) for n in pair)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("save", "compare"))
    p.add_argument("root", type=Path)
    p.add_argument("snapshot", type=Path)
    p.add_argument("--exclude", action="append", default=[])
    p.add_argument("--summary", action="store_true", help="compare totals only")
    args = options(p)
    root = args.root.resolve(strict=True)
    if not root.is_dir() or args.snapshot.resolve().is_relative_to(root):
        p.error("choose an existing directory and a snapshot outside it")
    if args.action == "save":
        if args.summary:
            p.error("--summary is for compare")
        files, ignored = scan(root, args.exclude)
        save_json(args.snapshot, {"format": FORMAT, "files": files, "exclude": args.exclude})
        print(f"snapshot files={len(files)} skipped={ignored}")
        return
    if args.exclude:
        p.error("compare reuses the saved exclusion list")
    data = json.loads(args.snapshot.read_text("utf-8"))
    if (not isinstance(data, dict) or data.get("format") != FORMAT
            or not isinstance(data.get("files"), dict) or not isinstance(data.get("exclude"), list)
            or not all(isinstance(s, str) for s in data["exclude"])):
        raise ValueError("invalid snapshot")
    for value in data["files"].values():
        if (not isinstance(value, list) or len(value) != 2 or type(value[0]) is not int
                or not isinstance(value[1], str)):
            raise ValueError("malformed fingerprint")
    files, ignored = scan(root, data["exclude"])
    rows = differences(data["files"], files, ignored)
    emit(args, [next(rows)] if args.summary else rows)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
