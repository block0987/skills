#!/usr/bin/env python3
"""Inventory or selectively copy ZIP and TAR data to a fresh directory."""
import argparse
from fnmatch import fnmatchcase
from pathlib import Path
import shutil
import stat
import sys
import tarfile
import zipfile
from paths import check_names, portable
from output import options, emit


def entries(src, zipped):
    if zipped:
        for info in src.infolist():
            if info.is_dir():
                continue
            kind = stat.S_IFMT(info.external_attr >> 16)
            valid = (kind in (0, stat.S_IFREG) and not info.flag_bits & 1
                     and info.orig_filename == info.filename)
            yield info.filename, info.file_size, valid, info
    else:
        for info in src:
            if not info.isdir():
                yield info.name, info.size, info.isfile() and not info.issparse(), info


def copy_one(src, zipped, info, target, expected):
    stream = src.open(info) if zipped else src.extractfile(info)
    if stream is None:
        raise ValueError(f"unreadable member {target.name!r}")
    target.parent.mkdir(parents=True, exist_ok=True)
    left = expected
    with stream, target.open("xb") as out:
        while left:
            data = stream.read(min(left, 1024 * 1024))
            if not data:
                raise ValueError(f"short member {target.name!r}")
            out.write(data)
            left -= len(data)
        if stream.read(1):
            raise ValueError(f"oversized member {target.name!r}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--match", action="append", default=[])
    p.add_argument("--into", type=Path, help="new output directory; omit to list")
    p.add_argument("--max-mib", type=int, default=256)
    p.add_argument("--max-files", type=int, default=1000)
    p.add_argument("--by-type", action="store_true", help="group listing by extension and total uncompressed bytes")
    args = options(p)
    if min(args.max_files, args.max_mib) < 1:
        p.error("use positive caps")
    if args.into and (not args.match or args.offset or args.by_type):
        p.error("extract with explicit --match and no listing options")
    zipped = zipfile.is_zipfile(args.source)
    archive = zipfile.ZipFile(args.source) if zipped else tarfile.open(args.source, "r:*")
    with archive as src:
        selected = []
        total = 0
        for name, size, valid, info in entries(src, zipped):
            while name.startswith("./"):
                name = name[2:]
            if args.match and not any(fnmatchcase(name, pat) for pat in args.match):
                continue
            try:
                portable(name)
            except ValueError:
                valid = False
            if size < 0:
                raise ValueError("invalid member size")
            total += size
            selected.append((name, size, valid, info))
            if args.into:
                if not valid:
                    raise ValueError(f"blocked member: {name!r}")
                if total > args.max_mib * 1024**2 or len(selected) > args.max_files:
                    raise ValueError("selection exceeds extraction cap")
        if not args.into:
            def listing():
                yield f"members={len(selected)} bytes={total}"
                if args.by_type:
                    groups = {}
                    for name, size, valid, _ in selected:
                        ext = Path(name).suffix.lower() or "(none)"
                        item = groups.setdefault(ext, [0, 0, 0])
                        item[0] += size
                        item[1] += 1
                        item[2] += int(not valid)
                    for ext, (size, count, blocked) in sorted(groups.items(), key=lambda x: (-x[1][0], x[0])):
                        yield f"{ext!r} files={count} bytes={size} blocked={blocked}"
                    return
                for name, size, valid, _ in selected:
                    yield f"{size}B {name!r}" + ("" if valid else " [blocked]")
            emit(args, listing())
            return
        if not selected:
            raise ValueError("no matching members")
        check_names(row[0] for row in selected)
        if shutil.disk_usage(args.into.parent).free < total:
            raise ValueError("insufficient destination space")
        args.into.mkdir(mode=0o700)
        try:
            for name, size, _, info in selected:
                copy_one(src, zipped, info, args.into / name, size)
        except BaseException:
            shutil.rmtree(args.into)
            raise
        print(f"extracted={len(selected)} bytes={total} directory={args.into}")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError, zipfile.BadZipFile, tarfile.TarError, EOFError, RuntimeError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
