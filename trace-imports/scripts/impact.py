#!/usr/bin/env python3
"""Trace reverse import edges within a Python project, with example test paths."""
import argparse
import ast
from collections import defaultdict, deque
import os
from pathlib import Path
import sys
import tokenize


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


SKIP = {".git", ".tox", ".venv", "venv", "node_modules", "__pycache__", ".nox",
        ".mypy_cache", ".pytest_cache", "dist", "build", "site-packages"}


def sources(root):
    for here, dirs, files in os.walk(root, onerror=raise_error):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for name in sorted(files):
            f = Path(here) / name
            if name.endswith(".py") and not f.is_symlink():
                yield f


def raise_error(exc):
    raise exc


def modname(path, root):
    parts = path.relative_to(root).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        if not isinstance(node, ast.ImportFrom):
            continue
        base = node.module or ""
        if node.level:
            bits = package.split(".") if package else []
            if len(bits) < node.level:
                continue
            prefix = bits[:len(bits) + 1 - node.level]
            base = ".".join(prefix + ([base] if base else []))
        yield base, node.lineno
        for item in node.names:
            if item.name != "*":
                yield base + "." + item.name, node.lineno


def is_test(path):
    return (path.name.startswith("test_") or path.name.endswith("_test.py")
            or path.name in {"tests.py", "test.py", "conftest.py"})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("changed", nargs="+", type=Path, help="existing .py files")
    p.add_argument("--root", type=Path, default=Path.cwd(), help="project to scan")
    p.add_argument("--source", action="append", type=Path, help="import root; repeatable")
    p.add_argument("--tests", action="store_true", help="only show test candidates")
    p.add_argument("--depth", type=int, default=12)
    p.add_argument("--paths-only", action="store_true", help="omit repeated chains, one path per match")
    args = options(p)
    if args.depth < 0:
        p.error("depth must be nonnegative")
    root = args.root.resolve(strict=True)
    roots = [r.resolve(strict=True) for r in (args.source or [])]
    if not roots and (root / "src").is_dir() and not (root / "src/__init__.py").exists():
        roots.append(root / "src")
    roots = sorted(set([root, *roots]), key=lambda r: -len(r.parts))
    names, providers, packages = {}, defaultdict(set), defaultdict(set)
    for path in sources(root):
        parent = next(r for r in roots if path.is_relative_to(r))
        name = modname(path, parent)
        names[path] = name
        if name:
            providers[name].add(path)
            if path.name == "__init__.py":
                packages[name].add(path)
        if parent != root:
            providers[modname(path, root)].add(path)
    seeds = sorted(set(c.resolve(strict=True) for c in args.changed))
    for f in seeds:
        if f not in names:
            p.error(f"file outside scanned Python sources: {f}")
    graph = defaultdict(dict)
    skipped = []
    for path, name in names.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        try:
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=str(path))
        except (SyntaxError, OSError, UnicodeError, ValueError, RecursionError) as exc:
            skipped.append(f"{path.relative_to(root)} ({type(exc).__name__})")
            continue
        for imported, line in imports(tree, package):
            bits = imported.split(".")
            targets = set(providers.get(imported, ()))
            for i in range(1, len(bits)):
                targets.update(packages.get(".".join(bits[:i]), ()))
            for target in targets - {path}:
                graph[target].setdefault(path, line)
    routes = {f: [str(f.relative_to(root))] for f in seeds}
    queue = deque(seeds)
    capped = False
    while queue:
        f = queue.popleft()
        for caller, line in sorted(graph[f].items()):
            if caller in routes:
                continue
            if len(routes[f]) > args.depth:
                capped = True
                continue
            routes[caller] = [f"{caller.relative_to(root)}:{line}", *routes[f]]
            queue.append(caller)
    tests = sorted((f for f in routes if is_test(f)), key=lambda f: (len(routes[f]), f))
    collisions = sum(len(v) > 1 for v in providers.values())
    out = [f"files={len(names)} roots={len(seeds)} dependents={len(routes)-len(seeds)} "
           f"test-candidates={len(tests)} skipped={len(skipped)} ambiguous={collisions} "
           f"depth-cut={int(capped)}"]
    out.extend("skipped " + s for s in skipped[:5])
    if args.paths_only:
        chosen = tests if args.tests else sorted(set(tests) | (routes.keys() - set(seeds)))
        out.extend(str(f.relative_to(root)) for f in chosen)
        emit(args, out)
        return
    out.extend("test? " + " -> ".join(routes[f]) for f in tests)
    if not args.tests:
        out.extend("uses  " + " -> ".join(route) for f, route in routes.items()
                   if len(route) > 1 and not is_test(f))
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
