#!/usr/bin/env python3
"""Measure foreground runs and gutters on a uniform screenshot strip without a browser."""
import argparse
import math
from pathlib import Path
import sys

from output import emit, options


def strips(a):
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("pixels.py needs Pillow. Source and JSON checks have no dependencies.")
    with Image.open(a.image) as im:
        x,y,w,h = a.rect
        if min(x,y)<0 or min(w,h)<1 or x+w>im.width or y+h>im.height:
            raise ValueError(f"rectangle must be within {im.width}x{im.height}")
        region = im.crop((x,y,x+w,y+h)).convert("RGBA")
        if region.getextrema()[3][0] < 255:
            raise ValueError("use an opaque screenshot")
        region = region.convert("RGB")
        if a.axis == "y":
            region = region.transpose(Image.Transpose.TRANSPOSE)
        origin = x if a.axis == "x" else y
        bg = bytes.fromhex(a.bg.removeprefix("#"))
        if len(bg) != 3:
            raise ValueError("use RRGGBB for --bg")
        pixels = region.load()
        runs = []
        for i in range(region.width):
            hit = sum(max(abs(c-b) for c,b in zip(pixels[i,j],bg)) > a.threshold
                      for j in range(region.height))
            if hit < a.min_pixels:
                continue
            if runs and i-runs[-1][1] <= a.merge:
                runs[-1][1] = i+1
            else:
                runs.append([i,i+1])
    yield f"axis={a.axis} runs={len(runs)} CSS px scale={a.scale:g} screenshot-px/CSS-px"
    if not runs:
        return
    previous = 0
    for start,end in runs:
        gap = (start-previous)/a.scale
        delta = "" if not previous or a.gap is None else f" delta={gap-a.gap:+g}"
        yield (f"{'gap' if previous else 'leading'}={gap:g}{delta} "
               f"ink=[{(start+origin)/a.scale:g},{(end+origin)/a.scale:g}) size={(end-start)/a.scale:g}")
        previous = end
    yield f"trailing={(region.width-previous)/a.scale:g}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("--rect", type=int, nargs=4, required=True, metavar=("X","Y","W","H"))
    p.add_argument("--axis", choices=("x","y"), default="x")
    p.add_argument("--bg", required=True, help="known solid background, RRGGBB")
    p.add_argument("--threshold", type=int, default=18, help="max RGB channel difference")
    p.add_argument("--merge", type=int, default=0, help="bridge holes up to N screenshot pixels")
    p.add_argument("--min-pixels", type=int, default=1, help="minimum foreground count per strip")
    p.add_argument("--scale", type=float, default=1, help="actual screenshot width / captured CSS width")
    p.add_argument("--gap", type=float, help="target gap in CSS pixels")
    a = options(p)
    if not (0<a.scale<math.inf and a.merge>=0 and a.min_pixels>0 and 0<=a.threshold<255
            and (a.gap is None or 0<=a.gap<math.inf)):
        p.error("invalid geometry or threshold")
    emit(a, strips(a))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError) as exc:
        sys.exit(str(exc))
