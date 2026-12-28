#!/usr/bin/env python3
"""Compare regular files to a relocatable, content-addressed workspace snapshot."""
import argparse
from collections import Counter
from fnmatch import fnmatchcase
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

FORMAT = "workspace-delta/1"
SKIP = {".git", ".hg", ".svn", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def paging(parser):
    parser.add_argument("--budget", type=int, default=3000, help="output characters (min 160)")
    parser.add_argument("--offset", type=int, default=0, help="resume at printed offset")
    args = parser.parse_args()
    if args.budget < 160 or args.offset < 0:
        parser.error("use --budget >= 160, --offset >= 0")
    return args


def show(args, rows):
    left, skip, buf = args.budget, args.offset, []
    for row in rows:
        row = str(row) + "\n"
        if skip >= len(row):
            skip -= len(row)
            continue
        row, skip = row[skip:], 0
        buf.append(row[:left])
        left -= len(row)
        if left < 0:
            break
    text = "".join(buf)
    if left < 0:
        stop = args.budget - 48
        nl = text.rfind("\n", stop // 2, stop)
        stop = nl + 1 if nl >= 0 else stop
        text = text[:stop] + f"\n[more: --offset {args.offset + stop}]\n"
    sys.stdout.buffer.write(text.encode("utf-8", "backslashreplace"))


def save_json(path, value, replace=False):
    """Publish only complete files. Newly named files never clobber existing ones."""
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".state-", delete=False,
                                      mode="w", encoding="utf-8")
    try:
        with tmp:
            json.dump(value, tmp, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        if replace:
            os.replace(tmp.name, path)
        else:
            os.link(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        initial = os.fstat(stream.fileno())
        while block := stream.read(1024 * 1024):
            digest.update(block)
        final = path.stat()
    if (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
            final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns):
        raise ValueError(f"file changed while reading: {path}")
    return [final.st_size, digest.hexdigest()]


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
    args = paging(p)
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
    show(args, [next(rows)] if args.summary else rows)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
