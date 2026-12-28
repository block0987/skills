#!/usr/bin/env python3
"""Evaluate sRGB solid-color text pairs using unrounded contrast ratios."""
import re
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


def parse(s):
    s = s.strip().lower()
    if s == "transparent":
        return 0,0,0,0
    if re.fullmatch(r"#[\da-f]{3,4}|#[\da-f]{6}(?:[\da-f]{2})?", s):
        h = s[1:]
        if len(h) <= 4:
            h = "".join(c*2 for c in h)
        return tuple(c/255 for c in bytes.fromhex(h + ("ff" if len(h)==6 else "")))
    m = re.fullmatch(r"rgba?\(([^)]+)\)", s)
    if not m:
        raise ValueError("unsupported color " + s[:60])
    if "," in m[1]:
        parts = [x.strip() for x in m[1].split(",")]
    else:
        channels, slash, alpha = m[1].partition("/")
        parts = channels.split()
        if len(parts) != 3:
            raise ValueError("expected three space-separated channels")
        if slash:
            parts.append(alpha.strip())
    if len(parts) not in (3,4):
        raise ValueError("expected three channels and optional alpha")
    values = [float(v[:-1])/100 if v.endswith("%") else float(v)/(255 if i < 3 else 1)
              for i,v in enumerate(parts)]
    if any(not 0 <= c <= 1 for c in values):
        raise ValueError("channel out of range")
    return tuple(values + [1]*(4-len(values)))


def over(fg,bg):
    return tuple(fg[i]*fg[3] + bg[i]*(1-fg[3]) for i in range(3)) + (1,)


def lum(c):
    def linear(x):
        return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
    return sum(w*linear(x) for w,x in zip((.2126,.7152,.0722),c))


def ratio(fg,bg):
    x,y = sorted([lum(over(fg,bg)), lum(bg)])
    return (y+.05)/(x+.05)


def inspect(n, nodes, canvas):
    stack = [n, *ancestors(nodes,n)]
    if any(x.get("effects") for x in stack):
        raise ValueError("opacity, blending or filter")
    layers = []
    for x in stack:
        if x.get("image"):
            raise ValueError("image or gradient")
        c = parse(x["bg"])
        layers.append(c)
        if c[3] == 1:
            break
    bg = canvas
    for layer in reversed(layers):
        bg = over(layer,bg)
    return ratio(parse(n["color"]),bg)


def result(val, threshold):
    state = "below" if val < threshold else "meets"
    return f"{val:.4f}:1 {state} {threshold:g}:1"


def analyze(a):
    canvas = parse(a.canvas)
    if canvas[3] != 1:
        raise ValueError("use an opaque canvas")
    if a.colors:
        fg,bg = map(parse,a.colors)
        yield result(ratio(fg,over(bg,canvas)), a.threshold or 4.5)
        return
    for title, _, nodes in views(a):
        tested = low = 0
        rows, skipped = [], []
        groups = {}
        for n in nodes.values():
            if not n.get("text"):
                continue
            try:
                val = inspect(n,nodes,canvas)
            except ValueError as e:
                skipped.append(f"skip {label(n)} {e}")
                if a.group:
                    groups.setdefault(("skip", str(e)), []).append(label(n))
                continue
            large = n["font"] >= 24 or (n["weight"] >= 700 and n["font"] >= 14*4/3)
            threshold = a.threshold or (3 if large else 4.5)
            tested += 1
            low += val < threshold
            if a.all or val < threshold:
                if a.group:
                    groups.setdefault((val, threshold), []).append(label(n))
                else:
                    rows.append((val, result(val,threshold) + " " + label(n)))
        yield f"{title.strip()} checked={tested} below={low} skipped={len(skipped)}"
        if a.group:
            for (value, limit), members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                title = f"skip {limit}" if value == "skip" else result(value, limit)
                yield f"{title} x{len(members)} e.g. {members[0]}"
            continue
        yield from (s for _,s in sorted(rows))
        yield from skipped


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_input(p, optional=True)
    p.add_argument("--colors", nargs=2)
    p.add_argument("--canvas", default="#fff")
    p.add_argument("--all", action="store_true")
    p.add_argument("--threshold", type=float)
    p.add_argument("--group", action="store_true", help="group equal contrast, threshold and skip results by first node")
    a = options(p)
    if bool(a.colors) == bool(a.snapshot) or (a.threshold is not None and not 1 <= a.threshold <= 21):
        p.error("choose either --colors or snapshot, threshold 1..21")
    emit(a, analyze(a))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
