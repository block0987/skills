#!/usr/bin/env python3
"""Read selected semantic blocks of a saved HTML document without network requests."""
import argparse
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import urljoin, urlsplit


def paging(parser):
    parser.add_argument("--budget", type=int, default=3000, help="output characters (min 160)")
    parser.add_argument("--offset", type=int, default=0, help="resume at printed offset")
    args = parser.parse_args()
    if args.budget < 160 or args.offset < 0:
        parser.error("use --budget >= 160, --offset >= 0")
    return args


def show(args, rows):
    left, skip, buf = args.budget, args.offset, []
    for row in rows:
        row = str(row) + "\n"
        if skip >= len(row):
            skip -= len(row)
            continue
        row, skip = row[skip:], 0
        buf.append(row[:left])
        left -= len(row)
        if left < 0:
            break
    text = "".join(buf)
    if left < 0:
        stop = args.budget - 48
        nl = text.rfind("\n", stop // 2, stop)
        stop = nl + 1 if nl >= 0 else stop
        text = text[:stop] + f"\n[more: --offset {args.offset + stop}]\n"
    sys.stdout.buffer.write(text.encode("utf-8", "backslashreplace"))


VOID = set("area base br col embed hr img input link meta param source track wbr".split())
OMIT = set("head script style nav footer aside form iframe noscript svg template canvas".split())
BLOCK = set("h1 h2 h3 h4 h5 h6 article main section header div p ul ol li blockquote pre "
            "table tr figcaption dl dt dd details summary address figure hr br".split())


class Reader(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.stack = []
        self.text, self.links, self.blocks = [], [], []
        self.primary = self.hidden = 0

    def flush(self):
        body = " ".join("".join(self.text).split())
        if body:
            self.blocks.append((bool(self.primary), body, tuple(dict.fromkeys(self.links))))
        self.text.clear()
        self.links.clear()

    def handle_starttag(self, tag, attrs):
        if tag == "body" and any(item[0] == "head" for item in self.stack):
            self.handle_endtag("head")
        attr = dict(attrs)
        hide = (tag in OMIT or "hidden" in attr or attr.get("aria-hidden") == "true"
                or attr.get("role") in ("navigation", "complementary"))
        core = tag in ("main", "article") or attr.get("role") == "main"
        if not self.hidden and (tag in BLOCK or core):
            self.flush()
        if tag not in VOID:
            self.stack.append((tag, hide, core))
            self.hidden += int(hide)
            self.primary += int(core)
        if self.hidden or hide:
            return
        if tag in ("td", "th"):
            self.text.append(" | " if self.text else "")
        if tag == "li":
            self.text.append("• ")
        if tag == "a" and attr.get("href"):
            self.links.append(attr["href"].strip())

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        i = len(self.stack) - 1
        while i >= 0 and self.stack[i][0] != tag:
            i -= 1
        if i < 0:
            return
        if not self.hidden and (tag in BLOCK or self.stack[i][2]):
            self.flush()
        while len(self.stack) > i:
            _, hide, core = self.stack.pop()
            self.hidden -= int(hide)
            self.primary -= int(core)

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def url(base, href):
    if not href or href.startswith("#") or any(not ch.isprintable() for ch in href):
        return None
    try:
        resolved = urljoin(base or "", href)
        parts = urlsplit(resolved)
        if parts.scheme.lower() not in ("", "https", "http") or parts.username is not None:
            return None
        return resolved
    except ValueError:
        return None


def rows(reader, args):
    blocks = reader.blocks
    primary = not args.all and any(row[0] for row in blocks)
    if primary:
        blocks = [row for row in blocks if row[0]]
    selected = set()
    needle = args.find.casefold()
    if needle:
        for i, (_, body, _) in enumerate(blocks):
            if needle in body.casefold():
                selected.update(range(max(0, i-args.context), min(len(blocks), i+args.context+1)))
    else:
        selected = range(len(blocks))
    yield f"scope={'primary' if primary else 'body'} blocks={len(blocks)} shown={len(selected)}"
    links = {}
    for i in sorted(selected):
        _, body, refs = blocks[i]
        marks = []
        if args.links:
            for href in refs:
                dest = url(reader.base, href)
                if dest:
                    marks.append(links.setdefault(dest, len(links)+1))
        suffix = "".join(f" [{k}]" for k in dict.fromkeys(marks))
        yield f"{i+1}|{body}{suffix}"
    for link, i in links.items():
        yield f"[{i}] {link}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html", type=Path)
    p.add_argument("--base", help="source URL for resolving relative links")
    p.add_argument("--find", default="", help="literal case-insensitive substring")
    p.add_argument("-C", "--context", type=int, default=1, help="neighbor blocks")
    p.add_argument("--links", action="store_true")
    p.add_argument("--all", action="store_true", help="include non-primary body content")
    p.add_argument("--encoding", default="utf-8-sig")
    args = paging(p)
    if args.context < 0:
        p.error("use nonnegative context")
    if args.base and urlsplit(args.base).scheme.lower() not in ("https", "http"):
        p.error("--base requires an HTTP or HTTPS URL")
    reader = Reader(args.base)
    try:
        with args.html.open(encoding=args.encoding) as f:
            while chunk := f.read(65536):
                reader.feed(chunk)
    except LookupError:
        raise ValueError("unknown text encoding") from None
    reader.close()
    reader.flush()
    show(args, rows(reader, args))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
