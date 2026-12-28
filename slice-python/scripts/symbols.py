#!/usr/bin/env python3
"""Outline Python definitions or extract selected bodies without importing the target."""
import argparse
import ast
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


DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def begin(node):
    return min([node.lineno] + [d.lineno for d in node.decorator_list])


def definitions(parent, prefix=""):
    for node in ast.iter_child_nodes(parent):
        if isinstance(node, DEFS):
            name = prefix + node.name
            yield name, node
            yield from definitions(node, name + ".")
        else:
            yield from definitions(node, prefix)


def short(node):
    type_args = getattr(node, "type_params", [])
    generics = "[" + ", ".join(map(ast.unparse, type_args)) + "]" if type_args else ""
    if isinstance(node, ast.ClassDef):
        parents = ", ".join(map(ast.unparse, [*node.bases, *node.keywords]))
        return generics + (f"({parents})" if parents else "")
    hint = " -> " + ast.unparse(node.returns) if node.returns else ""
    return f"{generics}({ast.unparse(node.args)}){hint}"


def signature(name, node):
    kind = "class" if isinstance(node, ast.ClassDef) else (
        "async def" if isinstance(node, ast.AsyncFunctionDef) else "def")
    text = f"{begin(node)}-{node.end_lineno} {kind} {name}{short(node)}"
    return text if len(text) <= 220 else text[:216] + " ..."


def references(selected, entries):
    """Collect one-hop hints only. Scope and runtime dispatch can differ."""
    refs = set()
    for name, node in selected:
        for item in ast.walk(node):
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load):
                refs.add(item.id)
            elif isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name):
                if item.value.id in {"self", "cls"} and "." in name:
                    refs.add(name.rsplit(".", 1)[0] + "." + item.attr)
    return [signature(n, v) for n, v in entries if n in refs and (n, v) not in selected]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    sel = p.add_mutually_exclusive_group()
    sel.add_argument("-s", "--symbol", action="append", help="qualified name; repeatable")
    sel.add_argument("-l", "--line", type=int, help="innermost enclosing definition")
    p.add_argument("--refs", action="store_true", help="show local reference candidates")
    p.add_argument("--imports", action="store_true", help="include module imports in outline")
    sel.add_argument("--find", help="limit signatures to a qualified name substring")
    args = options(p)
    try:
        with tokenize.open(args.file) as src:
            text = src.read()
        tree = ast.parse(text, filename=str(args.file))
    except SyntaxError as exc:
        raise ValueError(str(exc)) from None
    items = list(definitions(tree))
    if args.find:
        items = [(name, node) for name, node in items if args.find.casefold() in name.casefold()]
    if args.line is not None:
        choices = [(n, v) for n, v in items if begin(v) <= args.line <= v.end_lineno]
        if not choices:
            p.error("no enclosing class or function")
        chosen = choices[-1:]
    elif args.symbol:
        unknown = set(args.symbol) - {n for n, _ in items}
        if unknown:
            p.error(f"unknown qualified name: {sorted(unknown)[0]}")
        chosen = [(n, v) for n, v in items if n in args.symbol]
    else:
        out = [f"{args.file} definitions={len(items)}"]
        if args.imports:
            out += [f"{s.lineno} {ast.unparse(s)}" for s in tree.body
                    if isinstance(s, (ast.Import, ast.ImportFrom))]
        emit(args, out + [signature(*pair) for pair in items])
        return
    lines = text.split("\n")
    out = []
    if args.refs:
        out += ["ref? " + item for item in references(chosen, items)]
    last = 0
    for name, node in chosen:
        if node.end_lineno <= last:
            continue
        out.append(f"{args.file}:{begin(node)}-{node.end_lineno} {name}")
        out.extend(f"{n}|{lines[n - 1]}" for n in range(begin(node), node.end_lineno + 1))
        last = node.end_lineno
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
