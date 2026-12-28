#!/usr/bin/env python3
"""Map project roots, language mix and source locations without reading file contents."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import shutil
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


PROJECTS = {"pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Cargo.toml",
            "go.mod", "go.work", "package.json", "deno.json", "pom.xml", "build.gradle",
            "build.gradle.kts", "composer.json", "Gemfile", "CMakeLists.txt", "Makefile",
            "meson.build", "Package.swift", "mix.exs", "WORKSPACE", "pubspec.yaml",
            "build.zig", "gradlew", "Justfile", "justfile", "Dockerfile", "AGENTS.md"}
START = {"__main__.py", "main.py", "main.go", "main.rs", "main.c", "main.cpp", "main.ts",
         "main.js", "main.tsx", "main.jsx", "main.swift", "manage.py", "Program.cs", "cli.py",
         "server.ts", "server.js", "app.py", "app.tsx", "index.html"}
IGNORE = {".git", ".svn", ".hg", ".tox", ".nox", "node_modules", "venv", ".venv",
          "__pycache__", ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next",
          "dist", "build", "target", "coverage", ".gradle", ".idea", "vendor", ".turbo"}


def walk(root, excluded):
    def fail(exc):
        raise exc

    for here, dirs, files in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE and d not in excluded)
        for name in sorted(files):
            file = Path(here) / name
            if not file.is_symlink() and file.is_file():
                yield file.relative_to(root)


def paths(root, filesystem, excluded):
    if not filesystem and shutil.which("git"):
        result = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                                capture_output=True)
        if result.stdout.strip() == b"true":
            ls = subprocess.run(["git", "-C", str(root), "--no-optional-locks", "ls-files",
                                 "-z", "--cached", "--others", "--exclude-standard", "--", "."],
                                capture_output=True)
            if ls.returncode:
                raise ValueError(ls.stderr.decode("utf-8", "replace"))
            names = {Path(os.fsdecode(k)) for k in ls.stdout.split(b"\0") if k}
            return "git", sorted(n for n in names if not excluded.intersection(n.parts[:-1])
                                 and (root/n).is_file() and not (root/n).is_symlink())
    return "walk", list(walk(root, excluded))


def mix(counter):
    top = sorted(counter.items(), key=lambda row: (-row[1], row[0]))[:4]
    return " ".join(f"{k}={n}" for k, n in top)


def label(path):
    name = path.as_posix()
    return name if name.isprintable() else repr(name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    p.add_argument("--depth", type=int, default=2, help="group by up to N directories")
    p.add_argument("--ext", action="append", help="filter by suffix, repeatable")
    p.add_argument("--files", action="store_true", help="print a focused list of file names")
    p.add_argument("--walk", action="store_true", help="use filesystem traversal with built-in excludes")
    p.add_argument("--exclude-dir", action="append", default=[], metavar="NAME",
                   help="omit directories with this exact name at any depth, repeatable")
    p.add_argument("--include-hatch-browser", action="store_true")
    p.add_argument("--largest", type=int, metavar="N", help="top N directories by matching file count")
    args = options(p)
    if args.largest is not None and (args.largest < 1 or args.files):
        p.error("choose --files or --largest N with positive N")
    if args.depth < 0 or not args.root.is_dir():
        p.error("choose a directory and nonnegative depth")
    excluded = set(args.exclude_dir)
    if any(d in {"", ".", ".."} or "/" in d or "\\" in d for d in excluded):
        p.error("--exclude-dir takes a directory name, not a path")
    if not args.include_hatch_browser:
        excluded.add(".hatch-browser")
    root = args.root.resolve()
    if root.name in excluded:
        emit(args, ["scan=excluded files=0/0 groups=0 manifest-dirs=0 entry-hints=0"])
        return
    mode, names = paths(root, args.walk, excluded)
    focus = {"." + x.lower().lstrip(".") for x in args.ext or []}
    groups, markers = defaultdict(Counter), defaultdict(list)
    starts, files = [], []
    for f in names:
        if focus and f.suffix.lower() not in focus:
            continue
        if f.name in PROJECTS or f.suffix in (".csproj", ".sln", ".fsproj"):
            markers[label(f.parent)].append(f.name)
        if f.name in START:
            starts.append(label(f))
        files.append(label(f))
        key = label(Path(*f.parts[:-1][:args.depth]))
        groups[key][f.suffix.lower() or "(none)"] += 1
    out = [f"scan={mode} files={len(files)}/{len(names)} groups={len(groups)} "
           f"manifest-dirs={len(markers)} entry-hints={len(starts)}"]
    if args.files:
        emit(args, out + sorted(files))
        return
    if args.largest:
        top = sorted(groups.items(), key=lambda row: (-row[1].total(), row[0]))[:args.largest]
        emit(args, out + [f"{d}/ {c.total()} {mix(c)}" for d, c in top])
        return
    dirs = sorted(markers, key=lambda d: (d.count("/"), d))
    out.extend(d + "/ " + " ".join(sorted(markers[d])) for d in dirs[:10])
    starts.sort(key=lambda f: (f.count("/"), f))
    out.extend("entry? " + f for f in starts[:8])
    out.extend(f"{d}/ {c.total()} {mix(c)}" for d, c in
               sorted(groups.items(), key=lambda row: (-row[1].total(), row[0])))
    out.extend(d + "/ " + " ".join(sorted(markers[d])) for d in dirs[10:])
    out.extend("entry? " + f for f in starts[8:])
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
