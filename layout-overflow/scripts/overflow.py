#!/usr/bin/env python3
"""Rank overflow sources and separate local scrolling from page-level escape."""
import argparse
import json
import math
from pathlib import Path
import sys


def options(p):
    p.add_argument("--budget", type=int, default=2800, help="output characters")
    p.add_argument("--offset", type=int, default=0, help="character offset on unchanged output")
    a = p.parse_args()
    if a.budget < 160 or a.offset < 0:
        p.error("use --budget >= 160 and --offset >= 0")
    return a


def emit(a, rows):
    skip, left, buf = a.offset, a.budget, []
    for line in rows:
        line = str(line) + "\n"
        if skip >= len(line):
            skip -= len(line)
            continue
        line, skip = line[skip:], 0
        buf.append(line[:left])
        left -= len(line)
        if left < 0:
            break
    text = "".join(buf)
    if left < 0:
        cut = a.budget - 44
        nl = text.rfind("\n", cut//2, cut)
        cut = nl + 1 if nl >= 0 else cut
        text = text[:cut] + f"\n[more: --offset {a.offset + cut}]\n"
    sys.stdout.buffer.write(text.encode("utf-8", "backslashreplace"))


def add_input(p, optional=False):
    p.add_argument("snapshot", type=Path, nargs="?" if optional else None,
                   help="measure-layout JSON, either one view or {views:[...]}")
    p.add_argument("--width", type=int, help="choose one viewport")


def views(a):
    src = json.loads(a.snapshot.read_text("utf-8-sig"))
    if not isinstance(src, dict) or not isinstance(src.get("views", []), list):
        raise ValueError("expected a layout snapshot")
    found = False
    for v in src.get("views", [src]):
        if not isinstance(v, dict) or not isinstance(v.get("nodes"), list) or not v.get("width"):
            raise ValueError("expected width and nodes")
        if a.width is not None and v["width"] != a.width:
            continue
        nodes = {}
        for n in v["nodes"]:
            if not isinstance(n, dict) or not all(k in n for k in ("id","selector","x","y","w","h")):
                raise ValueError("invalid node record")
            if n["id"] in nodes or (n.get("parent") and n["parent"] not in nodes):
                raise ValueError("expected unique IDs in parent-first order")
            if not all(isinstance(n[k], (float, int)) and math.isfinite(n[k]) for k in ("x","y","w","h")):
                raise ValueError("invalid box")
            nodes[n["id"]] = n
        found = True
        warnings = []
        if v.get("truncated"):
            warnings.append("partial snapshot")
        if v.get("fontStatus", "loaded") != "loaded":
            warnings.append("fonts pending")
        if v.get("blocked"):
            warnings.append(f"blocked={v['blocked']}")
        yield f"view={v['width']}px " + " ".join(warnings), v, nodes
    if not found:
        raise ValueError("no matching viewport")


def ancestors(nodes, n):
    while n.get("parent"):
        n = nodes[n["parent"]]
        yield n


def label(n):
    return f"{n['id']} {n['selector']}"


def analyze(a):
    for title, v, nodes in views(a):
        width = v["width"]
        yield f"{title.strip()} pageWidth={v.get('pageWidth', '?')}"
        findings, spill = [], set()
        for n in nodes.values():
            dx = max(-n["x"], n["x"]+n["w"]-width)
            if dx > a.tolerance and n["tag"] not in ("html","body"):
                chain = list(ancestors(nodes,n))
                boundary = next((x for x in chain if x["tag"] not in ("html","body")
                                 and x["overflow"][0] in ("hidden","clip","auto","scroll")), None)
                if not boundary and not any(x["id"] in spill for x in chain):
                    side = "left" if -n["x"] >= n["x"]+n["w"]-width else "right"
                    findings.append((0, -dx, f"viewport-{side} +{dx:.2f}px {label(n)} position={n['position']}"))
                    spill.add(n["id"])
            if a.viewport or n["tag"] in ("html","body"):
                continue
            for axis in range(2 if a.vertical else 1):
                mode = n["overflow"][axis]
                client = n["client"][axis]
                amount = n["scroll"][axis] - client
                if not client or amount <= a.tolerance or mode == "visible":
                    continue
                clipped = mode in ("clip","hidden")
                kind = "clip" if clipped else "local-scroll"
                findings.append((1 if clipped else 2, -amount,
                                 f"{kind}-{'xy'[axis]} +{amount:g}px {label(n)} overflow={mode}"))
        yield f"candidates={len(findings)}"
        for _, _, msg in sorted(findings):
            yield msg


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_input(p)
    p.add_argument("--vertical", action="store_true", help="include local vertical clipping and scroll")
    p.add_argument("--tolerance", type=float, default=1)
    p.add_argument("--viewport", action="store_true", help="ignore local scrolling and clipping")
    a = options(p)
    if a.viewport and a.vertical:
        p.error("--vertical inspects local overflow only")
    if not 0 <= a.tolerance < math.inf:
        p.error("expected nonnegative tolerance")
    emit(a, analyze(a))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
