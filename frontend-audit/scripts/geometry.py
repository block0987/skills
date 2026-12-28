"""Box geometry and solid sRGB paint calculations."""
import math
import re


def ancestors(nodes, n):
    while n.get("parent"):
        n = nodes[n["parent"]]
        yield n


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


def length(x, size):
    val = float(x[:-1])*size/100 if x.endswith("%") else float(x.removesuffix("px"))
    if not math.isfinite(val) or val < 0:
        raise ValueError("expected a nonnegative finite length")
    return val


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


def solve(w, h, r, insets, child):
    if any(v < -.02 or not math.isfinite(v) for v in insets):
        raise ValueError("inner rectangle extends outside parent")
    top, right, bottom, left = [max(0,v) for v in insets]
    r, outer = scale(r,w,h)
    inner = [(max(0,x-dx), max(0,y-dy)) for (x,y),(dx,dy) in
             zip(r, [(left,top),(right,top),(right,bottom),(left,bottom)])]
    inner, factor = scale(inner,w-left-right,h-top-bottom)
    yield f"insets={top:g} {right:g} {bottom:g} {left:g} outer-scale={outer:.4g} inner-scale={factor:.4g}"
    actual,_ = scale(radius(child), child["w"], child["h"])
    yield "current " + css(actual)
    yield "delta(x,y) TL TR BR BL " + " ".join(f"({x-u:+.2f},{y-v:+.2f})" for (x,y),(u,v) in zip(inner,actual))
    yield css(inner)
    if factor < 1 or any(x*y == 0 for x,y in inner):
        yield "Concentricity limited by edge overlap or a square corner."
