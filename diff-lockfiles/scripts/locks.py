#!/usr/bin/env python3
"""Compare resolved package versions and instance counts in npm or TOML lockfiles."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys
import tomllib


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


def npm1(deps):
    if not isinstance(deps, dict):
        raise ValueError("malformed npm dependencies")
    for name, obj in deps.items():
        if not isinstance(obj, dict):
            raise ValueError(f"invalid dependency {name}")
        yield name, obj
        yield from npm1(obj.get("dependencies", {}))


def packages(text):
    result = defaultdict(Counter)
    ignored = 0
    if text.lstrip().startswith("{"):
        doc = json.loads(text)
        if not isinstance(doc, dict) or "lockfileVersion" not in doc:
            raise ValueError("expected an npm lockfile")
        family = "npm"
        if "packages" in doc:
            if not isinstance(doc["packages"], dict):
                raise ValueError("malformed packages map")
            rows = []
            for path, obj in doc["packages"].items():
                if not isinstance(obj, dict):
                    raise ValueError("malformed package entry")
                if not path or "node_modules/" not in path or obj.get("link"):
                    ignored += 1
                    continue
                slot = path.rsplit("node_modules/", 1)[1]
                name = obj.get("name", slot)
                rows.append((slot if name == slot else f"{slot}->{name}", obj))
        elif "dependencies" in doc or doc.get("lockfileVersion") == 1:
            rows = npm1(doc.get("dependencies", {}))
        else:
            raise ValueError("missing npm packages or dependencies")
    else:
        doc = tomllib.loads(text)
        if not isinstance(doc.get("package"), list):
            raise ValueError("expected [[package]] records in Cargo, uv or Poetry lock")
        family = "toml"
        if not all(isinstance(item, dict) for item in doc["package"]):
            raise ValueError("malformed TOML package")
        rows = [(obj.get("name"), obj) for obj in doc["package"]]
    for name, pkg in rows:
        if not isinstance(name, str) or not name:
            raise ValueError("missing package name")
        version = pkg.get("version", "(unversioned)")
        if not isinstance(version, str):
            raise ValueError(f"invalid version for {name}")
        result[name][version] += 1
    return family, result, ignored


def versions(counter):
    return ", ".join(k + (f" x{n}" if n > 1 else "") for k, n in sorted(counter.items())) or "-"


def git_text(rev, path):
    if not rev or rev.startswith("-") or ":" in rev:
        raise ValueError("invalid Git revision")
    prefix = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True)
    if prefix.returncode:
        raise ValueError("run in a Git working tree")
    root = Path(prefix.stdout.decode().rstrip("\r\n")).resolve()
    rel = path.resolve().relative_to(root).as_posix()
    result = subprocess.run(["git", "cat-file", "blob", f"{rev}:{rel}"], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout.decode("utf-8-sig")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("first", type=Path, help="previous file, or current file with --base")
    p.add_argument("second", nargs="?", type=Path, help="current file")
    p.add_argument("--base", help="previous revision of the same file, e.g. HEAD")
    p.add_argument("--package", help="show one exact package name, even when unchanged")
    p.add_argument("--duplicates", action="store_true", help="only changes involving multiple versions")
    args = options(p)
    if bool(args.base) == bool(args.second):
        p.error("supply OLD NEW or CURRENT --base REV")
    before = git_text(args.base, args.first) if args.base else args.first.read_text("utf-8-sig")
    after = (args.second or args.first).read_text("utf-8-sig")
    kind, a, skip1 = packages(before)
    other, b, skip2 = packages(after)
    if kind != other:
        p.error("different lockfile families")
    added, removed = b.keys() - a.keys(), a.keys() - b.keys()
    changed = {k for k in a.keys() & b.keys() if a[k].keys() != b[k].keys()}
    counts = {k for k in (a.keys() & b.keys()) - changed if a[k] != b[k]}
    out = [f"{kind} names={len(a)}->{len(b)} added={len(added)} removed={len(removed)} "
           f"versions={len(changed)} counts-only={len(counts)} skipped={skip1}->{skip2}"]
    if args.duplicates:
        if args.package:
            p.error("choose --package or --duplicates")
        # Keep both new splits and collapses to a single version.
        multi = {k for k in a.keys() | b.keys() if max(len(a.get(k, ())), len(b.get(k, ()))) > 1}
        added &= multi
        removed &= multi
        changed &= multi
        counts &= multi
        out.append(f"multi-version changes={len(added | removed | changed | counts)}")
    if args.package:
        if args.package not in a and args.package not in b:
            p.error("unknown package")
        out.append(f"{args.package} {versions(a[args.package])} -> {versions(b[args.package])}")
    else:
        for k in sorted(changed):
            out.append(f"~ {k} {versions(a[k])} -> {versions(b[k])}")
        out.extend(f"+ {k} {versions(b[k])}" for k in sorted(added))
        out.extend(f"- {k} {versions(a[k])}" for k in sorted(removed))
        out.extend(f"# {k} {versions(a[k])} -> {versions(b[k])}" for k in sorted(counts))
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
