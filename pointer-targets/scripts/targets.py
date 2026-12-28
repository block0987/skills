#!/usr/bin/env python3
"""Report undersized targets and overlapping spacing circles in CSS pixels."""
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


def label(n):
    return f"{n['id']} {n['selector']}"


def small(n,d):
    return min(n["w"],n["h"]) < d


def separation(n, other, d):
    x,y = (n[k] + n[length]/2 for k,length in (("x","w"),("y","h")))
    dx = max(other["x"]-x, x-other["x"]-other["w"], 0)
    dy = max(other["y"]-y, y-other["y"]-other["h"], 0)
    margin = math.hypot(dx,dy)-d/2
    if small(other,d):
        distance = math.hypot(other["x"]+other["w"]/2-x, other["y"]+other["h"]/2-y)
        margin = min(margin, distance-d)
    return margin


def analyze(a):
    for title, _, nodes in views(a):
        targets = [n for n in nodes.values() if n.get("target")]
        hits, other = [], []
        minimum = 24
        manual = 0
        for n in targets:
            desc = f"{label(n)} {n['w']}x{n['h']}"
            if n.get("multiline") or n.get("transformed"):
                manual += 1
                other.append("manual geometry " + desc)
            elif small(n, minimum):
                gap, peer = min(((separation(n, m, minimum), m["id"])
                                 for m in targets if m is not n), default=(math.inf, "none"))
                if gap < -1e-7:
                    hits.append((gap, f"crowded {desc} peer={peer} spacing-deficit={-gap:.2f}px"))
                else:
                    margin = f"{max(0,gap):.2f}px" if math.isfinite(gap) else "no-peer"
                    other.append(f"small with space {desc} peer={peer} margin={margin}")
            elif a.all:
                other.append(("below design goal " if small(n, a.size) else "box fits ") + desc)
        yield (f"{title.strip()} controls={len(targets)} undersized={sum(small(n,minimum) for n in targets)} "
               f"crowded={len(hits)} diameter=24 manual={manual} "
               f"design-size={a.size:g} below-design={sum(small(n,a.size) for n in targets)}")
        yield from (s for _,s in sorted(hits))
        yield from other


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_input(p)
    p.add_argument("--size", "--design-size", type=float, default=44, help="separate box-size goal in CSS px")
    p.add_argument("--all", action="store_true")
    a = options(p)
    if not math.isfinite(a.size) or a.size <= 0:
        p.error("expected a positive design size")
    emit(a, analyze(a))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
