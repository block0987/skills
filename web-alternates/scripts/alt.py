#!/usr/bin/env python3
"""Find alternate representations advertised by a publisher, without making requests."""
import argparse
from html.parser import HTMLParser
from ipaddress import ip_address
from pathlib import Path
import sys
from urllib.parse import urljoin, urlsplit, urlunsplit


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


def public(url):
    u = urlsplit(url)
    host = (u.hostname or "").lower().rstrip(".")
    if (u.scheme not in ("http", "https") or u.username is not None or not host
            or "\\" in url or any(c.isspace() for c in url) or u.port not in (None, 80, 443)):
        return None
    try:
        if not ip_address(host).is_global:
            return None
    except ValueError:
        if "." not in host or host.endswith((".local", ".localhost", ".internal", ".lan", ".home", ".test")):
            return None
    return urlunsplit((u.scheme, u.netloc, u.path or "/", u.query, ""))


class Routes(HTMLParser):
    def __init__(self, base):
        super().__init__()
        self.base, self.items = base, {}
        self.has_base = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and not self.has_base and a.get("href"):
            try:
                base = public(urljoin(self.base, a["href"]))
            except ValueError:
                return
            if base:
                self.base = base
                self.has_base = True
        if tag != "link" or not a.get("href"):
            return
        rel = set((a.get("rel") or "").lower().split())
        kind = sorted(rel.intersection({"canonical", "amphtml", "alternate", "next", "prev", "shortlink"}))
        if not kind:
            return
        try:
            target = public(urljoin(self.base, a["href"]))
        except ValueError:
            return
        if target:
            label = " ".join([*kind, a.get("type") or "", a.get("hreflang") or ""]).strip()
            self.items.setdefault(target, label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("--html", type=Path)
    p.add_argument("--readers", action="store_true")
    p.add_argument("--feeds", action="store_true", help="only discovered RSS, Atom and JSON Feed endpoints")
    a = options(p)
    url = public(a.url)
    if not url:
        p.error("supply a public HTTP(S) page")
    if a.readers and urlsplit(url).query:
        p.error("use a public query-free permalink for reader routes")
    if a.feeds and (not a.html or a.readers):
        p.error("--feeds requires --html and no --readers")
    parser = Routes(url)
    if a.html:
        parser.feed(a.html.read_text("utf-8-sig"))
        parser.close()
    if a.feeds:
        types = {"application/rss+xml", "application/atom+xml", "application/feed+json"}
        feeds = [f"{label} {link}" for link, label in parser.items.items()
                 if set(label.lower().replace(";", " ").split()) & types]
        emit(a, feeds or ["no advertised feed"])
        return
    rows = [f"original {url}", "request-header Accept: text/markdown, text/html;q=0.8"]
    rows.extend(f"{v} {k}" for k, v in parser.items.items())
    if a.readers:
        rows.extend(["markdown https://markdown.new/" + url, "reader https://r.jina.ai/" + url])
    emit(a, rows)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
