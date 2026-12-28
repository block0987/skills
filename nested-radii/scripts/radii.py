#!/usr/bin/env python3
"""Derive inner radii using measured geometry and CSS overlap reduction."""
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


def identify(nodes, key):
    found = [n for n in nodes.values() if key in (n["id"], n["selector"])]
    if len(found) != 1:
        raise ValueError(f"expected one node matching {key}, got {len(found)}")
    return found[0]


def ancestors(nodes, n):
    while n.get("parent"):
        n = nodes[n["parent"]]
        yield n


def four(v):
    if len(v) not in range(1, 5):
        raise ValueError("expected one to four components")
    return [v[0], v[1 % len(v)], v[2] if len(v) > 2 else v[0], v[-1] if len(v) == 4 else v[1 % len(v)]]


def length(x, size):
    val = float(x[:-1])*size/100 if x.endswith("%") else float(x.removesuffix("px"))
    if not math.isfinite(val) or val < 0:
        raise ValueError("expected a nonnegative finite length")
    return val


def expand(s, w, h):
    x, _, y = s.partition("/")
    return [(length(i,w), length(j,h)) for i,j in zip(four(x.split()), four((y or x).split()))]


def scale(r, w, h):
    if not w > 0 or not h > 0 or not math.isfinite(w+h):
        raise ValueError("invalid box dimensions")
    f = 1.0
    for a,b,axis,dim in [(0,1,0,w),(3,2,0,w),(0,3,1,h),(1,2,1,h)]:
        total = r[a][axis] + r[b][axis]
        if total:
            f = min(f, dim/total)
    return [(x*f, y*f) for x,y in r], f


def radius(n):
    if n.get("transformed") or len(n.get("r", [])) != 4:
        raise ValueError("requires untransformed boxes with four computed radii")
    pairs = [s.split() for s in n["r"]]
    if any(len(p) not in (1,2) for p in pairs):
        raise ValueError("resolve calc() or other complex corner values first")
    return [(length(p[0], n["w"]), length(p[-1], n["h"])) for p in pairs]


def css(r):
    def side(k):
        v = [f"{round(p[k], 3):g}px" for p in r]
        if v[3] == v[1]:
            v.pop()
            if v[2] == v[0]:
                v.pop()
                if v[1] == v[0]:
                    v.pop()
        return " ".join(v)
    x, y = side(0), side(1)
    return "border-radius: " + (x if x == y else x + " / " + y) + ";"


def solve(w, h, r, insets, child=None, brief=False):
    if any(v < -.02 or not math.isfinite(v) for v in insets):
        raise ValueError("inner rectangle extends outside parent")
    top, right, bottom, left = [max(0,v) for v in insets]
    r, outer = scale(r,w,h)
    inner = [(max(0,x-dx), max(0,y-dy)) for (x,y),(dx,dy) in
             zip(r, [(left,top),(right,top),(right,bottom),(left,bottom)])]
    inner, factor = scale(inner,w-left-right,h-top-bottom)
    if not brief:
        yield f"insets={top:g} {right:g} {bottom:g} {left:g} outer-scale={outer:.4g} inner-scale={factor:.4g}"
    if child and not brief:
        actual,_ = scale(radius(child), child["w"], child["h"])
        yield "current " + css(actual)
        yield "delta(x,y) TL TR BR BL " + " ".join(f"({x-u:+.2f},{y-v:+.2f})" for (x,y),(u,v) in zip(inner,actual))
    yield css(inner)
    if factor < 1 or any(x*y == 0 for x,y in inner):
        yield "Concentricity limited by edge overlap or a square corner."


def analyze(a):
    if a.snapshot:
        for title, _, nodes in views(a):
            outer, child = [identify(nodes,k) for k in a.pair]
            if outer not in list(ancestors(nodes,child)):
                raise ValueError("expected outer node to contain inner node")
            l, t = child["x"]-outer["x"], child["y"]-outer["y"]
            w,h = outer["w"], outer["h"]
            yield title.strip()
            yield from solve(w,h,radius(outer),[t,w-child["w"]-l,h-child["h"]-t,l],child,a.css)
    else:
        w,h = a.size
        yield from solve(w,h,expand(a.outer,w,h),four(a.insets),brief=a.css)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_input(p, optional=True)
    p.add_argument("--pair", nargs=2)
    p.add_argument("--size", nargs=2, type=float)
    p.add_argument("--insets", nargs="+", type=float)
    p.add_argument("--outer")
    p.add_argument("--css", action="store_true", help="omit intermediate geometry, keep limitations")
    a = options(p)
    if (a.snapshot and (not a.pair or a.size or a.insets or a.outer)) or (
            not a.snapshot and (a.pair or not (a.size and a.insets and a.outer))):
        p.error("use a snapshot with --pair or specify --size, --outer and --insets")
    emit(a, analyze(a))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
