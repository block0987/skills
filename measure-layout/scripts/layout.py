#!/usr/bin/env python3
"""Render trusted static HTML with local-only assets in a fresh Chromium context."""
import argparse
import json
import mimetypes
from pathlib import Path
import sys
from urllib.parse import urlsplit, unquote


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


def probe_source():
    return Path(__file__).with_name("probe.js").read_text("utf-8").strip()


def render(a):
    try:
        from playwright.sync_api import sync_playwright, Error
    except ImportError:
        raise ValueError("requires Playwright + Chromium, or use --print-probe in an existing browser") from None
    if not a.html.is_file():
        raise ValueError("input HTML missing")
    entry = a.html.resolve()
    root = entry.parent
    probe = probe_source()
    views = []
    policy = ("default-src 'none'; img-src 'self' data:; font-src 'self' data:; "
              "style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'")
    origin = "https://preview.invalid"
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(executable_path=a.browser)
            except Error as exc:
                cause = str(exc).splitlines()[0][:155]
                raise ValueError(f"{cause}. Pass --browser /path/to/chromium or use --print-probe on an open page.") from None
            for size in dict.fromkeys(a.width or [390, 1280]):
                ctx = browser.new_context(viewport={"width": size, "height": a.height},
                                          service_workers="block", reduced_motion="reduce")
                blocked = set()

                def serve(route):
                    req = route.request
                    u = urlsplit(req.url)
                    try:
                        f = (root / unquote(u.path.lstrip("/"))).resolve()
                    except (ValueError, OSError, RuntimeError):
                        blocked.add(req.url)
                        route.abort()
                        return
                    if (u.scheme == "https" and u.netloc == "preview.invalid" and req.method == "GET"
                            and f.is_relative_to(root) and f.is_file()
                            and ((f == entry and req.resource_type == "document") or
                                 req.resource_type in {"stylesheet", "font", "image"})):
                        mime = "text/html" if f == entry else mimetypes.guess_type(f.name)[0]
                        route.fulfill(path=str(f), content_type=mime or "application/octet-stream",
                                      headers={"Content-Security-Policy": policy})
                    else:
                        blocked.add(req.url)
                        route.abort()

                ctx.route("**/*", serve)
                page = ctx.new_page()
                page.goto(origin + "/" + entry.as_uri().rsplit("/", 1)[1], timeout=15000)
                page.add_style_tag(content="*{animation:none!important;transition:none!important}")
                view = page.evaluate(probe, {"selector": a.selector, "limit": a.limit})
                view["blocked"] = len(blocked)
                views.append(view)
                ctx.close()
            browser.close()
    except Error as exc:
        raise ValueError("Chromium render failed: " + str(exc).splitlines()[0]) from None
    return views


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html", type=Path, nargs="?")
    p.add_argument("--width", action="append", type=int)
    p.add_argument("--height", type=int, default=900)
    p.add_argument("--selector", default="*")
    p.add_argument("--browser", help="path to a compatible local Chromium executable")
    p.add_argument("--limit", type=int, default=2500)
    p.add_argument("--save", type=Path)
    p.add_argument("--print-probe", action="store_true",
                   help="print the full async measurement expression for an existing browser")
    p.add_argument("--snapshot", type=Path, help="inspect JSON from a prior capture or an existing browser")
    p.add_argument("--summary", action="store_true", help="one line per viewport, full geometry remains in --save")
    a = options(p)
    if not 1 <= a.limit <= 20000 or any(not 1 <= n <= 8192 for n in [a.height, *(a.width or [])]):
        p.error("use 1..20000 nodes and 1..8192 CSS pixels")
    if a.print_probe:
        if a.html or a.save or a.browser or a.width or a.offset or a.summary or a.snapshot:
            p.error("--print-probe uses the current browser viewport and accepts --selector and --limit")
        arg = json.dumps({"selector": a.selector, "limit": a.limit}, ensure_ascii=True)
        print(f"await ({probe_source()})({arg})")
        return
    if a.snapshot:
        if a.html or a.save or a.browser or a.selector != "*":
            p.error("--snapshot reads an existing capture without rendering")
        doc = json.loads(a.snapshot.read_text("utf-8-sig"))
        views = doc.get("views", [doc]) if isinstance(doc, dict) else []
        if not isinstance(views, list) or not all(isinstance(v, dict) and isinstance(v.get("nodes"), list)
                                                and "width" in v for v in views):
            p.error("expected a single probe result or a views array")
        views = [v for v in views if not a.width or v["width"] in a.width]
        if not views:
            p.error("no matching viewport")
    else:
        if not a.save or not a.html:
            p.error("supply HTML with --save, --snapshot JSON, or --print-probe")
        if a.save.exists():
            p.error("choose a new output path")
        views = render(a)
        with a.save.open("x", encoding="utf-8") as f:
            json.dump({"views": views}, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    def summary():
        for v in views:
            yield (f"{v['width']}x{v['height']} nodes={len(v['nodes'])} scrollWidth={v['pageWidth']} "
                   f"fonts={v['fontStatus']} truncated={v['truncated']} blocked={v.get('blocked', 'unknown')}")
            if a.summary:
                continue
            for n in v["nodes"]:
                if n["target"] or n["baseline"] is not None:
                    yield f"{n['id']} {n['selector']} {n['w']}x{n['h']} y={n['y']} baseline={n['baseline']}"
    emit(a, summary())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (KeyError, TypeError, OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
