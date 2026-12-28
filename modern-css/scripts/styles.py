#!/usr/bin/env python3
"""Find modernization candidates with source lines and WebDX support."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
import re
import sys
from urllib.request import Request, build_opener, HTTPRedirectHandler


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


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, accept, cap=4_000_000):
    req = Request(url, headers={"Accept": accept, "User-Agent": "public-reader/1.0"})
    with build_opener(NoRedirect()).open(req, timeout=10) as r:
        data = r.read(cap + 1)
        if len(data) > cap:
            raise ValueError("response exceeds byte budget")
        return data.decode("utf-8-sig")


# Status facts from https://github.com/web-platform-dx/web-features/tree/45d176fb90efbd1abe8d704db3441f5f734b02f5/features
# baseline low-date high-date, then versions in BROWSERS order. '-' means no recorded value.
# Snapshot commit 2026-12-18 UTC
REV = "45d176fb90efbd1abe8d704db3441f5f734b02f5"
BROWSERS = "chrome firefox safari edge chrome_android firefox_android safari_ios".split()
SNAPSHOT = {
    "media-query-range-syntax": "high 2023-03-27 2025-09-27 104 102 16.4 104 104 102 16.4",
    "text-align": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "viewport-units": "high 2017-10-17 2020-04-17 26 19 6 16 26 19 6",
    "a": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "anchor-positioning": "low 2026-12-08 - 157 162 27 157 157 162 27",
    "aria-attribute-reflection": "high 2023-10-24 2026-04-24 103 119 16.4 103 103 119 16.4",
    "aspect-ratio": "high 2021-09-20 2024-03-20 88 89 15 88 88 89 15",
    "box-sizing": "high 2015-07-29 2018-01-29 10 29 5.1 12 18 29 6",
    "button": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "color-mix": "high 2023-05-09 2025-11-09 111 113 16.2 111 111 113 16.2",
    "color-scheme": "high 2022-02-03 2024-08-03 98 96 13 98 98 96 13",
    "container-queries": "high 2023-02-14 2025-08-14 105 110 16 105 105 110 16",
    "content-visibility": "low 2025-09-15 - 108 130 26 108 108 130 26",
    "details-name": "low 2024-09-03 - 120 130 17.2 120 120 130 17.2",
    "details": "high 2020-01-15 2022-07-15 12 49 6 79 18 49 6",
    "dialog": "high 2022-03-14 2024-09-14 37 98 15.4 79 37 98 15.4",
    "fetch-priority": "low 2024-10-29 - 103 132 17.2 103 103 132 17.2",
    "field-sizing": "low 2026-06-16 - 123 152 26.2 123 123 152 26.2",
    "flexbox-gap": "high 2021-04-26 2023-10-26 84 63 14.1 84 84 63 14.5",
    "flexbox": "high 2015-09-30 2018-03-30 29 20 9 12 29 20 9",
    "focus-visible": "high 2022-03-14 2024-09-14 86 85 15.4 86 86 85 15.4",
    "font-optical-sizing": "high 2020-03-24 2022-09-24 79 62 13.1 17 79 62 13.4",
    "font-size-adjust": "low 2024-07-25 - 127 118 17 127 127 118 17",
    "form": "high 2015-07-29 2018-01-29 1 1 3 12 18 4 2",
    "gap-decorations": "false - - 149 - - 149 149 - -",
    "grid": "high 2017-10-17 2020-04-17 57 52 10.1 16 57 52 10.3",
    "has": "high 2023-12-19 2026-06-19 105 121 15.4 105 105 121 15.4",
    "iframe": "high 2015-07-29 2018-01-29 1 1 ≤4 12 18 4 ≤3.2",
    "image-set": "high 2023-09-18 2026-03-18 113 89 17 113 113 89 17",
    "img": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "inert": "high 2023-04-11 2025-10-11 102 112 15.5 102 102 112 15.5",
    "input": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "inputmode": "high 2021-12-07 2024-06-07 66 95 12.1 79 66 79 12.2",
    "interpolate-size": "false - - 129 - - 129 129 - -",
    "label": "high 2015-07-29 2018-01-29 1 1 ≤4 12 18 4 ≤3.2",
    "light-dark": "high 2024-05-13 2026-11-13 123 120 17.5 123 123 120 17.5",
    "line-clamp": "false - - - - - - - - -",
    "loading-lazy": "high 2023-12-19 2026-06-19 77 121 16.4 79 77 121 16.4",
    "logical-properties": "high 2021-09-20 2024-03-20 89 66 15 89 89 66 15",
    "min-max-clamp": "high 2020-07-28 2023-01-28 79 75 13.1 79 79 79 13.4",
    "navigation": "low 2026-01-13 - 102 147 26.2 102 102 147 26.2",
    "nesting": "high 2023-12-11 2026-06-11 120 117 17.2 120 120 117 17.2",
    "picture": "high 2016-03-21 2018-09-21 38 38 9.1 13 38 38 9.3",
    "popover": "low 2025-01-27 - 116 125 17 116 116 125 18.3",
    "scroll-behavior": "high 2022-03-14 2024-09-14 61 36 15.4 79 61 36 15.4",
    "scroll-snap": "high 2020-01-15 2022-07-15 69 68 11 79 69 68 11",
    "scrollbar-gutter": "low 2024-12-11 - 94 97 18.2 94 94 97 18.2",
    "search-input-type": "high 2015-07-29 2018-01-29 5 4 5 12 18 4 4.2",
    "search": "high 2023-10-13 2026-04-13 118 118 17 118 118 118 17",
    "srcset": "high 2017-03-27 2019-09-27 38 38 10.1 13 38 38 10.3",
    "subgrid": "high 2023-09-15 2026-03-15 117 71 16 117 117 79 16",
    "table": "high 2015-07-29 2018-01-29 1 1 1 12 18 4 1",
    "text-box": "low 2026-08-18 - 133 154 18.2 133 133 154 18.2",
    "text-wrap-balance": "high 2024-05-13 2026-11-13 114 121 17.5 114 114 121 17.5",
    "text-wrap-pretty": "false - - 117 - 26 117 117 - 26",
    "textarea": "high 2015-07-29 2018-01-29 1 1 ≤4 12 18 4 ≤3",
    "video": "high 2015-07-29 2018-01-29 3 3.5 3.1 12 18 4 3",
    "viewport-unit-variants": "high 2022-12-05 2025-06-05 108 101 15.4 108 108 101 15.4",
}
SOURCE = "https://raw.githubusercontent.com/web-platform-dx/web-features/main/features/"


def status(text):
    """Read only the fixed status fields of generated WebDX .yml.dist files."""
    data = {}
    inside = support = False
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not inside:
            inside = line == "status:"
            continue
        if not line.startswith(" "):
            break
        indent = len(line)-len(line.lstrip())
        key, sep, val = line.strip().partition(":")
        if not sep:
            continue
        if indent == 2:
            support = key == "support"
        if (indent == 2 and key in ("baseline", "baseline_low_date", "baseline_high_date")) or (
                indent == 4 and support and key in BROWSERS):
            v = val.strip().strip("\"'")
            if re.fullmatch(r"[\w.≤≥-]{1,24}", v):
                data[key] = v
    if data.get("baseline") not in ("high", "low", "false"):
        raise ValueError("unrecognized WebDX status")
    keys = ["baseline", "baseline_low_date", "baseline_high_date", *BROWSERS]
    return " ".join(data.get(k, "-") for k in keys)


def resolve(a, name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,100}", name):
        raise ValueError("use a WebDX feature ID")
    file = name + ".yml.dist"
    mode = "bundled"
    if a.data_dir:
        try:
            return status((a.data_dir/file).read_text("utf-8-sig")), "local"
        except FileNotFoundError:
            return None, "local/missing"
    if not a.offline:
        try:
            return status(fetch(SOURCE + file, "text/plain, */*;q=0.5")), "live"
        except (OSError, ValueError, HTTPException) as e:
            mode = "live-failed(" + str(getattr(e, "code", type(e).__name__)) + ")"
    return SNAPSHOT.get(name), (mode + "@2026-12-18/" + REV[:10]) if name in SNAPSHOT else mode + "/missing"


def support_options(p):
    g = p.add_mutually_exclusive_group()
    g.add_argument("--offline", action="store_true", help="use bundled WebDX snapshot only")
    g.add_argument("--data-dir", type=Path, help="directory of saved WebDX .yml.dist files")
    return options(p)


def lookup(a, names):
    ids = list(dict.fromkeys(names))
    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(ids, pool.map(lambda x: resolve(a, x), ids)))


def describe(name, record, versions=False):
    raw, source = record
    if not raw:
        return f"{name} unknown {source}"
    level, low, high, *vs = raw.split()
    state = {"high": "widely", "low": "newly", "false": "limited"}[level]
    line = f"{name} {state} low={low} high={high} {source}"
    if versions:
        line += "\n  " + " ".join(f"{b}={v}" for b,v in zip(BROWSERS, vs))
    return line


def report(a, findings):
    if a.feature:
        findings = [item for item in findings if item[1] in a.feature]
    records = lookup(a, [name for _, name, _ in findings])
    if a.group and findings:
        grouped = {}
        for pos, name, tip in findings:
            grouped.setdefault(name, []).append((pos, tip))
        for name, items in sorted(grouped.items(), key=lambda x: -len(x[1])):
            yield describe(name, records[name])
            suggestions = {}
            for pos, tip in items:
                # Separate distinct fixes for one feature, such as alt and image sizing.
                reason = tip.partition(" → ")[2] or tip
                suggestions.setdefault(reason, []).append((pos, tip))
            for occurrences in sorted(suggestions.values(), key=lambda rows: -len(rows)):
                lines = ",".join(str(n) for n, _ in occurrences[:5])
                yield f"  findings={len(occurrences)} lines={lines} sample: {occurrences[0][1]}"
        return
    seen = set()
    for pos, name, tip in findings:
        if name not in seen:
            yield describe(name, records[name])
            seen.add(name)
        yield f"  L{pos} {name}: {tip}"
    if not seen:
        yield "no candidates in the supported patterns"


def rules(text):
    """Tokenize declaration boundaries outside comments, strings and functions."""
    frames = [(0, "", [])]
    buf, quote, depth, line, start = [], "", 0, 1, 1
    i = 0
    while i < len(text):
        ch = text[i]
        i += 1
        if ch == "\n":
            line += 1
        if ch == "\\" and i < len(text):
            buf.extend([ch, text[i]])
            line += int(text[i] == "\n")
            i += 1
            continue
        if quote:
            if ch == quote:
                quote = ""
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "/" and text[i:i+1] == "*":
            end = text.find("*/", i+1)
            if end < 0:
                raise ValueError("unfinished CSS comment")
            line += text.count("\n", i, end+2)
            if buf:
                buf.append(" " + "\n" * text.count("\n", i, end+2))
            i = end + 2
            continue
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif not depth and ch in "{};":
            token = "".join(buf).strip()
            buf.clear()
            if ch == "{":
                frames.append((start, token, []))
                continue
            prop, sep, value = token.partition(":")
            if sep and len(frames) > 1 and not token.startswith("@"):
                frames[-1][2].append((start, prop.strip().lower(),
                                      re.sub(r"\s*!\s*important\s*$", "", value.strip().lower())))
            if ch == "}":
                if len(frames) <= 1:
                    raise ValueError(f"unexpected closing brace L{line}")
                yield frames.pop()
            continue
        if not buf and ch.isspace():
            continue
        if not buf:
            start = line
        buf.append(ch)
    if len(frames) != 1 or depth or quote:
        raise ValueError("unfinished CSS rule, string or function")


RANGE = re.compile(
    r"\(\s*(min|max)-(width|height|resolution)\s*:\s*"
    r"((?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[a-z]+)?)\s*\)", re.I)


def media(line, selector):
    if not re.match(r"@media\b", selector, re.I):
        return
    # Keep offsets stable when masking quoted tokens in custom feature values.
    clean = re.sub(r"""(["'])(?:\\.|(?!\1).)*\1""",
                   lambda m: re.sub(r"[^\n]", " ", m[0]), selector, flags=re.S)
    for cond in RANGE.finditer(clean):
        op = ">=" if cond[1].lower() == "min" else "<="
        number = line + clean.count("\n", 0, cond.start())
        yield number, "media-query-range-syntax", (
            f"@media {cond[0].strip()} → ({cond[2].lower()} {op} {cond[3]}) for an inclusive bound.")


def review(selector, decls):
    d = {k:v for _, k,v in decls}
    for n, key, value in decls:
        if key.startswith("--"):
            continue
        if key in ("width", "inline-size") and value == d[key] and re.fullmatch(r"100(?:\.0+)?vw",value):
            if not ({"max-width", "max-inline-size"} & d.keys()):
                yield n, "viewport-units", f"{key}: 100vw can include scrollbar width. Check overflow and consider 100% unless full bleed is intentional."
        if key == "text-align" and value in ("left", "right") and d[key] == value:
            logical = "start" if value == "left" else "end"
            yield n, "text-align", f"For LTR content that should follow direction use text-align: {logical}. Verify RTL and physical alignment."
        if key in ("height", "min-height", "block-size", "min-block-size") and re.search(r"(?<![\d.])100vh\b", value) and d[key] == value:
            yield n, "viewport-unit-variants", f"{key}: 100dvh for changing toolbars or 100svh for stable fit. Keep vh fallback."
        if key in ("width", "inline-size") and re.fullmatch(r"\d+(?:\.\d+)?px", value) and float(value[:-2]) >= 300 and value == d[key] and not ({"max-width", "max-inline-size"} & d.keys()):
            yield n, "min-max-clamp", f"For narrow containers consider {key}: min(100%, {value}) with border-box."
        if key in ("font-size", "line-height") and re.search(r"\d(?:\.\d+)?vw", value) and "clamp(" not in value and "clamp(" not in d[key]:
            yield n, "min-max-clamp", "Bound fluid type, e.g. font-size: clamp(1rem, .85rem + 1vw, 2rem). Check zoom."
        if key.endswith("-left") and key.startswith(("padding-", "margin-")):
            prefix = key[:-5]
            if d.get(prefix+"-right") == value:
                yield n, "logical-properties", f"For horizontal flow merge symmetric offsets into {prefix}-inline: {value}."
            elif prefix+"-inline-start" not in d:
                yield n, "logical-properties", f"If this is a leading edge use {prefix}-inline-start: {value}."
        if key == "padding-top" and value.endswith("%") and d.get("height") in ("0", "0px") and "aspect-ratio" not in d:
            m = re.fullmatch(r"(\d+(?:\.\d+)?)%", value)
            if m and float(m[1]):
                yield n, "aspect-ratio", f"For a full-width placeholder try aspect-ratio: 100 / {m[1]}. Remove the height and padding hack together."
        if key in ("overflow", "overflow-y") and value == "scroll" and "scrollbar-gutter" not in d:
            yield n, "scrollbar-gutter", "If reserving space, try overflow: auto and scrollbar-gutter: stable."
        if key == "font-size" and re.search(r"\b(h[1-6]|title|headline)\b", selector) and not any(k.startswith("text-wrap") for k in d):
            yield n, "text-wrap-balance", "For short multi-line titles try text-wrap: balance."
        if key in ("outline", "outline-width") and value in ("none", "0", "0px") and ":focus-visible" not in selector:
            yield n, "focus-visible", "Verify a visible keyboard indicator, e.g. :focus-visible { outline: 2px solid currentColor }."
        if key == "resize" and "textarea" in selector and "field-sizing" not in d:
            yield n, "field-sizing", "For auto-growing fields try field-sizing: content with max-block-size and manual resizing."


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("css", type=Path)
    p.add_argument("--group", action="store_true", help="merge repeated suggestions with sample lines")
    p.add_argument("--feature", action="append", help="only this WebDX ID, repeatable")
    a = support_options(p)
    hits = []
    for line, selector, decls in rules(a.css.read_text("utf-8-sig")):
        hits.extend(media(line, selector))
        for n, name, msg in review(selector, decls):
            hits.append((n, name, " ".join(selector.split())[:60] + " → " + msg))
    emit(a, report(a, sorted(hits)))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
