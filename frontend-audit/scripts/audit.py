#!/usr/bin/env python3
"""Inspect CSS risks and measured layout. No browser driver or server."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median
import sys

import geometry as geo
from output import options, emit
import source


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def read(path, width):
    data = json.loads(path.read_text("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("expected a view or {views:[...]}")
    views = {}
    for v in data.get("views", [data]):
        if not number(v["width"]) or v["width"] <= 0 or not isinstance(v["nodes"], list):
            raise ValueError("invalid viewport or node list")
        if width and v["width"] != width:
            continue
        nodes = {}
        for n in v["nodes"]:
            if (not isinstance(n["id"],str) or not isinstance(n["selector"],str) or
                    not n["id"] or not n["selector"] or n["id"] in nodes or
                    n.get("parent") and n["parent"] not in nodes):
                raise ValueError("expected selectors and unique IDs in parent-first order")
            if not all(number(n[k]) for k in "xywh") or min(n["w"], n["h"]) < 0:
                raise ValueError("invalid box")
            if n.get("baseline") is not None and not number(n["baseline"]):
                raise ValueError("invalid baseline")
            nodes[n["id"]] = n
        if v["width"] in views:
            raise ValueError("use separate files for repeated widths")
        views[v["width"]] = v, nodes
    if not views:
        raise ValueError("no matching viewport")
    return views


def shifts(view):
    status = view.get("shiftStatus", "observed" if "shifts" in view else "unknown")
    if status != "observed":
        return f"CLS=n/a ({status})", []
    entries = view["shifts"]
    for e in entries:
        if (not all(number(e[k]) and e[k] >= 0 for k in ("startTime", "value"))
                or type(e["hadRecentInput"]) is not bool):
            raise ValueError("expected startTime in ms, value and hadRecentInput")
    start = last = -math.inf
    score = best = 0
    session, peak = [], []
    for e in sorted(entries, key=lambda e: e["startTime"]):
        if e["hadRecentInput"]:
            continue
        t = e["startTime"]
        if t - last >= 1000 or t - start >= 5000:
            start, score, session = t, 0, []
        last = t
        score += e["value"]
        session.append(e)
        if score > best:
            best, peak = score, session
    details = []
    for e in sorted(peak, key=lambda e: -e["value"]):
        targets = []
        for item in e.get("sources", []):
            name = item.get("selector") or "detached"
            if item.get("previous") and item.get("current"):
                dx, dy = (b-a for a,b in zip(item["previous"][:2],item["current"][:2]))
                name += f"({dx:+g},{dy:+g})"
            targets.append(name)
        details.append(("shift", f"{e['startTime']:g}ms +{e['value']:.5f} affected={' '.join(targets) or '?'}"))
    lost = view.get("dropped", 0)
    score = f">={best:.5f} partial lost={lost}" if lost else f"={best:.5f}"
    return f"CLS{score} peak={len(peak)} input-excluded={sum(e['hadRecentInput'] for e in entries)}", details


def identify(nodes, key):
    found = [n for n in nodes.values() if key in (n["id"], n["selector"])]
    if len(found) != 1:
        raise ValueError(f"expected one match for {key}, found {len(found)}")
    return found[0]


def drift(view, nodes, old, tol):
    prior, records = old
    for key in ("height", "scroll", "dpr"):
        if view.get(key) != prior.get(key):
            raise ValueError(f"different {key} at width {view['width']}")
    def by_name(data):
        counts = Counter(n["selector"] for n in data.values())
        return {n["selector"]: n for n in data.values() if counts[n["selector"]] == 1}
    before, after = by_name(records), by_name(nodes)
    common = before.keys() & after.keys()
    yield "compare", f"matched={len(common)} old-unmatched={len(records)-len(common)} new-unmatched={len(nodes)-len(common)}"
    for name, n in after.items():
        if name not in common:
            continue
        p = before[name]
        keys = list("xywh")
        if p.get("baseline") is not None and n.get("baseline") is not None:
            keys.append("baseline")
        diff = {k: n[k]-p[k] for k in keys}
        # Suppress a translated subtree only when its parent moved by the same amount.
        parent = nodes.get(n.get("parent"))
        if parent and parent["selector"] in common:
            prev = before[parent["selector"]]
            if prev["id"] == p.get("parent") and all(
                    abs(diff[k] - (parent[axis]-prev[axis])) <= tol
                    for k,axis in [("x","x"), ("y","y"), ("baseline","y")] if k in diff):
                diff = {k: diff[k] for k in "wh"}
        changes = " ".join(f"d{k}={d:+g}" for k,d in diff.items() if abs(d) > tol)
        if changes:
            yield "drift", f"{name} {changes}"


def bands(items, axis, size):
    """Use shared vertical/horizontal overlap, not a transitive chain of neighbors."""
    band = []
    for n in sorted(items, key=lambda v: v[axis]):
        start, length = n[axis], n[size]
        if band and end-start < 0.45*min(min_size, length):
            yield band
            band = []
        end = min(end, start + length) if band else start + length
        min_size = min(min_size, length) if band else length
        band.append(n)
    if band:
        yield band


def baseline(row, tol, ref=None, explicit=False):
    if any(n.get("baseline") is None or n.get("transformed") or n.get("multiline") for n in row):
        raise ValueError("no reliable baseline for selection. Choose single-line untransformed text")
    anchor = ref or row[0]
    target = anchor["baseline"] if ref or len(row) == 2 else median(n["baseline"] for n in row)
    for n in row:
        delta = n["baseline"] - target
        if explicit or abs(delta) > tol:
            yield "baseline", f"{n['selector']} y={n['baseline']:g} ref={target:g} dy={delta:+g}px"


def spacing(band, axis, size, declared, args):
    band.sort(key=lambda n: n[axis])
    gaps = [b[axis]-a[axis]-a[size] for a,b in zip(band,band[1:])]
    tol = args.tolerance
    if isinstance(declared, str) and declared.endswith("px"):
        expected, reason = float(declared[:-2]), "css"
    elif len(gaps) >= 3:
        expected, reason = median(gaps), "peers"
        if sum(abs(g-expected) <= tol for g in gaps)*2 <= len(gaps):
            expected = None
    else:
        expected = None
    for a,b,gap in zip(band,band[1:],gaps):
        pair = f"{axis} {a['selector']} → {b['selector']} {gap:g}px"
        if gap < -tol:
            yield "overlap", pair
        elif expected is not None and abs(gap-expected) > tol:
            yield "gap", f"{pair} {reason}={expected:g} delta={gap-expected:+g}px"
        elif args.step and abs(gap-args.step*round(gap/args.step)) > tol:
            yield "step", f"{pair} step={args.step:g}"


def alignment(nodes, args):
    siblings = defaultdict(list)
    for n in nodes.values():
        if (n.get("parent") and n.get("position") not in {"absolute","fixed"} and
                not n.get("transformed") and not n.get("multiline") and min(n["w"], n["h"]) > 0):
            siblings[n["parent"]].append(n)
    if args.baseline_step:
        for n in nodes.values():
            y = n.get("baseline")
            if y is None or n.get("transformed") or n.get("multiline"):
                continue
            target = args.origin + round((y-args.origin)/args.baseline_step)*args.baseline_step
            if abs(y-target) > args.tolerance:
                yield "baseline", f"{n['selector']} y={y:g} grid={target:g} dy={y-target:+g}px"
    if args.row:
        row = [identify(nodes,key) for key in args.row]
        ref = identify(nodes,args.ref) if args.ref else row[0]
        if ref not in row:
            raise ValueError("--ref must belong to --row")
        yield from baseline(row, args.tolerance, ref, True)
    for parent, items in siblings.items():
        p = nodes[parent]
        if len(items) < 2 or p.get("writing","horizontal-tb") != "horizontal-tb":
            continue
        for index,(axis,size,cross,other) in enumerate([("x","w","y","h"),("y","h","x","w")]):
            for band in bands(items, cross, other):
                if len(band) < 2:
                    continue
                if not index and not args.row and not args.baseline_step:
                    text = [n for n in band if n.get("baseline") is not None]
                    if len(text) >= 2:
                        yield from baseline(text, args.tolerance)
                if "space-" in p.get("justify","") or "space-" in p.get("alignContent",""):
                    continue
                flex = "flex" in p.get("display","")
                if flex and p.get("direction","row").startswith("column") != bool(index):
                    continue
                declared = p.get("gap",[None,None])[index] if flex or "grid" in p.get("display","") else None
                yield from spacing(band, axis, size, declared, args)
                if len(band) < 3:
                    continue
                # Align repeated starts only if a majority already share that edge.
                edge = median(n[cross] for n in band)
                off = [n for n in band if abs(n[cross]-edge) > args.tolerance]
                if len(off)*2 < len(band) and p.get("align") not in {"center","end","flex-end","baseline"}:
                    for n in off:
                        yield "edge", f"{n['selector']} {cross}={n[cross]:g} peers={edge:g} delta={n[cross]-edge:+g}px"


def other(view, nodes, args):
    spill = set()
    paint = defaultdict(list)
    targets = [n for n in nodes.values() if n.get("target") and not (n.get("multiline") or n.get("transformed"))]
    unknown = 0
    for n in nodes.values():
        name = n["selector"]
        if n.get("tag") not in {"html","body"}:
            dx = max(-n["x"], n["x"]+n["w"]-view["width"])
            if not view.get("scroll",[0])[0] and dx > args.tolerance and not any(
                    p["id"] in spill or (p.get("tag") not in {"html","body"} and
                    p.get("overflow",["visible"])[0] in {"clip","hidden","scroll","auto"})
                    for p in geo.ancestors(nodes,n)):
                spill.add(n["id"])
                yield "overflow", f"{name} viewport +{dx:g}px"
            for i,mode in enumerate(n.get("overflow",[])):
                amount = n["scroll"][i]-n["client"][i]
                if n["client"][i] and amount > args.tolerance and mode in {"hidden","clip"}:
                    yield "clip", f"{name} {'xy'[i]} +{amount:g}px"
        if n.get("text") and n.get("color"):
            try:
                ratio = geo.inspect(n,nodes,(1,1,1,1))
            except (ValueError,KeyError):
                unknown += 1
                continue
            large = n.get("font",0) >= (56/3 if n.get("weight",400) >= 700 else 24)
            threshold = 3 if large else 4.5
            if ratio < threshold:
                paint[(round(ratio,4),threshold)].append(name)
    for (ratio,threshold), names in paint.items():
        if args.expand:
            for name in names:
                yield "contrast", f"{name} {ratio:.4f}:1 < {threshold:g}"
        else:
            yield "contrast", f"{names[0]} {ratio:.4f}:1 < {threshold:g} x{len(names)}"
    if unknown:
        yield "manual", f"unresolved paint={unknown}"
    for n in targets:
        if geo.small(n,24):
            gap,peer = min(((geo.separation(n,m,24),m["selector"]) for m in targets if m is not n),
                           default=(math.inf,""))
            if gap < -1e-7:
                yield "target", f"{n['selector']} near {peer} 24px spacing deficit={-gap:.2f}px"


def checks(args):
    old = read(args.before,args.width) if args.before else {}
    for width,(v,nodes) in read(args.snapshot,args.width).items():
        if args.box is not None:
            subset = [n for n in nodes.values() if args.box in n["selector"] or args.box == n["id"]]
            yield f"view={width}px matching={len(subset)} of {len(nodes)}"
            for n in subset:
                yield (f"{n['id']} {n['selector']} xywh=" + ",".join(f"{n[k]:g}" for k in "xywh")
                       + f" baseline={n.get('baseline')} parent={n.get('parent')}")
            continue
        status, details = shifts(v)
        if v.get("pageWidth",width) > width+args.tolerance:
            details.append(("overflow",f"document width={v['pageWidth']}px excess={v['pageWidth']-width:g}px"))
        if old:
            if width not in old:
                raise ValueError(f"no matching before width {width}")
            old_score,_ = shifts(old[width][0])
            details.append(("compare","before " + old_score))
            details.extend(drift(v,nodes,old[width],args.tolerance))
        if args.pair:
            p,n = (identify(nodes,k) for k in args.pair)
            x,y = n["x"]-p["x"], n["y"]-p["y"]
            insets = (y,p["w"]-n["w"]-x,p["h"]-n["h"]-y,x)
            details.extend(("radius", s) for s in geo.solve(p["w"],p["h"],geo.radius(p),insets,n))
        details.extend(alignment(nodes,args))
        details.extend(other(v,nodes,args))
        measured = sum(n.get("baseline") is not None for n in nodes.values())
        flags = " partial" if v.get("truncated") else ""
        if v.get("fontStatus","loaded") != "loaded":
            flags += " fonts-pending"
        yield f"view={width}px boxes={len(nodes)} baselines={measured}{flags} {status}"
        yield " ".join(f"{k}={count}" for k,count in Counter(k for k,_ in details).items()) or "no candidates"
        for k,text in details:
            if not args.only or k in args.only:
                yield f"{k} {text}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    static = sub.add_parser("source", help="scan explicit HTML/CSS files")
    static.add_argument("--group",action="store_true",help="group repeated risks with sample lines")
    static.add_argument("files", nargs="+", type=Path)
    preview = sub.add_parser("preview", help="create instrumented sibling HTML for local development")
    preview.add_argument("html", type=Path)
    preview.add_argument("--out", type=Path, required=True)
    inspect = sub.add_parser("check", help="analyze a saved layout")
    inspect.add_argument("snapshot", type=Path)
    inspect.add_argument("--width",type=int)
    inspect.add_argument("--before",type=Path)
    inspect.add_argument("--row", nargs="+", help="IDs or exact captured selectors")
    inspect.add_argument("--box", help="list geometry by ID or selector substring")
    inspect.add_argument("--expand",action="store_true",help="show every low-contrast occurrence")
    inspect.add_argument("--baseline-step", type=float,help="check against a known baseline grid in CSS px")
    inspect.add_argument("--origin", type=float, default=0,help="grid origin in viewport coordinates")
    inspect.add_argument("--ref", help="reference member of --row, defaults to first")
    inspect.add_argument("--pair",nargs=2, help="outer and inner boxes for concentric radii")
    inspect.add_argument("--only", action="append",
                         choices="shift compare drift baseline gap step overlap edge radius clip overflow contrast manual target".split(),
                         help="show details for one category, repeatable")
    for cmd in (static,inspect):
        cmd.add_argument("--step",type=float, help="spacing token step, CSS px")
        cmd.add_argument("--tolerance",type=float,default=.5)
    for cmd in (static,inspect):
        cmd.add_argument("--budget",type=int,default=argparse.SUPPRESS,help="output characters")
        cmd.add_argument("--offset",type=int,default=argparse.SUPPRESS,help="resume a report")
    a = options(p)
    if a.cmd == "preview":
        return source.preview(a.html, a.out)
    if not 0 <= a.tolerance < math.inf or a.step is not None and not 0 < a.step < math.inf:
        p.error("use a finite nonnegative tolerance and positive step")
    if a.cmd == "source":
        return emit(a,source.analyze(a.files,a.step,a.tolerance,a.group))
    if a.baseline_step is not None and (a.row or not 0 < a.baseline_step < math.inf or not math.isfinite(a.origin)):
        p.error("use a positive baseline grid and finite origin without --row")
    if a.ref and not a.row or a.row and len(a.row) < 2:
        p.error("use --row with at least two nodes and optional --ref")
    emit(a,checks(a))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError, AttributeError) as exc:
        sys.exit(f"invalid input: {str(exc)[:300]}")
