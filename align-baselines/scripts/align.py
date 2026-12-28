#!/usr/bin/env python3
"""Compute signed corrections for measured last-line baselines."""
from statistics import median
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


def label(n):
    return f"{n['id']} {n['selector']}"


def groups(nodes):
    families = {}
    for n in nodes.values():
        if n.get("baseline") is not None:
            families.setdefault(n.get("parent"), []).append(n)
    for family in families.values():
        row = []
        for n in sorted(family, key=lambda v: v["y"]):
            if row:
                first = row[0]
                overlap = min(first["y"]+first["h"], n["y"]+n["h"]) - n["y"]
                if overlap < min(first["h"], n["h"])*.5:
                    if len(row) > 1:
                        yield row
                    row = []
            row.append(n)
        if len(row) > 1:
            yield row


def analyze(a):
    for title, _, nodes in views(a):
        yield title.strip()
        if a.row:
            rows = [[identify(nodes, key) for key in a.row]]
        elif a.step:
            rows = [[n] for n in nodes.values() if n.get("baseline") is not None]
        else:
            rows = groups(nodes)
        tested = flagged = 0
        for row in rows:
            if any(n.get("baseline") is None for n in row):
                raise ValueError("no measured baseline for selected node. Select simple text or a child span")
            target = median(n["baseline"] for n in row)
            if a.ref:
                target = identify(nodes, a.ref).get("baseline")
                if target is None:
                    raise ValueError("missing reference baseline")
            if a.step:
                target = a.origin + a.step * round((target - a.origin)/a.step)
            tested += len(row)
            if (not a.row or a.outliers) and all(abs(n["baseline"] - target) <= a.tolerance for n in row):
                continue
            flagged += sum(abs(n["baseline"] - target) > a.tolerance for n in row)
            yield f"target={target:.2f}px"
            for n in row:
                if a.outliers and abs(n["baseline"] - target) <= a.tolerance:
                    continue
                yield f"  {label(n)} y={n['baseline']:.2f} dy={target - n['baseline']:+.2f}px"
        yield f"measured={tested} beyond-tolerance={flagged}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_input(p)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--row", nargs="+")
    mode.add_argument("--step", type=float)
    p.add_argument("--origin", type=float, default=0)
    p.add_argument("--ref")
    p.add_argument("--tolerance", type=float, default=.5)
    p.add_argument("--outliers", action="store_true", help="emit only offsets beyond the tolerance")
    a = options(p)
    if (a.ref and not a.row) or not math.isfinite(a.origin) or not 0 <= a.tolerance < math.inf or (
            a.step is not None and not 0 < a.step < math.inf):
        p.error("use --ref with --row, nonnegative tolerance and positive grid step")
    emit(a, analyze(a))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
