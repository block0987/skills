#!/usr/bin/env python3
"""Trace referral indicators without visiting a link or printing query values."""
import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit, parse_qsl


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


class Page(HTMLParser):
    """Extract blocks and link positions without executing active content."""
    breaks = set("div p article main section header blockquote tr li ul ol br h1 h2 h3 h4 h5 h6 pre figcaption".split())
    hidden = set("style script template nav footer aside noscript svg iframe form".split())
    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, path, base=""):
        super().__init__(convert_charrefs=True)
        self.meta, self.blocks, self.links, self.ld = {}, [], [], []
        self.stack, self.buf, self.refs = [], [], []
        self.skip = self.primary = 0
        self.base = base
        self.ldbuf = None
        self.kind = "text"
        self.line = 1
        if path.suffix.lower() in (".htm", ".html", ".xhtml"):
            self.feed(path.read_text("utf-8-sig"))
            self.close()
            self.flush()
        else:
            for n, s in enumerate(path.read_text("utf-8-sig").splitlines(), 1):
                if s.strip():
                    self.blocks.append((n, "h" if s.startswith("#") else "text", s.strip(), (), False))

    def flush(self):
        text = " ".join("".join(self.buf).split())
        if text or self.refs:
            self.blocks.append((self.line, self.kind, text, tuple(self.refs), bool(self.primary)))
        self.buf.clear()
        self.refs.clear()

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, []).append(a.get("content", ""))
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.meta.setdefault("canonical", []).append(a.get("href", ""))
        if tag == "script" and a.get("type", "").lower().split(";")[0] == "application/ld+json":
            self.ldbuf = []
        core = tag in ("article", "main") or a.get("role") == "main"
        hide = tag in self.hidden or "hidden" in a or a.get("aria-hidden") == "true"
        if not self.skip and (tag in self.breaks or core or tag == "title"):
            self.flush()
            self.kind = tag
        if tag not in self.void:
            self.stack.append((tag, hide, core))
            self.skip += hide
            self.primary += core
        if self.skip or hide:
            return
        if tag == "a" and a.get("href"):
            try:
                url = urljoin(self.base, a["href"].strip())
            except ValueError:
                return
            self.refs.append(url)
            self.links.append((self.getpos()[0], url, a.get("rel", "").lower().split()))
        if tag in ("td", "th"):
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag == "script" and self.ldbuf is not None:
            self.ld.append("".join(self.ldbuf))
            self.ldbuf = None
        if tag in self.void:
            return
        i = len(self.stack)-1
        while i >= 0 and self.stack[i][0] != tag:
            i -= 1
        if i < 0:
            return
        if not self.skip and (tag in self.breaks or tag == "title" or self.stack[i][2]):
            if tag == "title":
                self.meta.setdefault("title", []).append(" ".join("".join(self.buf).split()))
                self.buf.clear()
            self.flush()
            self.kind = "text"
        while len(self.stack) > i:
            _, hide, core = self.stack.pop()
            self.skip -= hide
            self.primary -= core

    def handle_data(self, text):
        if self.ldbuf is not None:
            self.ldbuf.append(text)
        if not self.skip:
            if not self.buf or not any(v.strip() for v in self.buf):
                self.line = self.getpos()[0]
            self.buf.append(text)

    def content(self):
        main = [r for r in self.blocks if r[-1]]
        return main or self.blocks


# Sitewide notices and sidebar links can be outside the article.
Page.hidden = Page.hidden - {"aside", "footer", "nav"}
Page.breaks = Page.breaks | {"aside", "footer", "nav"}


NETWORKS = {
    "a8.net": "A8", "af.moshimo.com": "Moshimo", "valuecommerce.com": "ValueCommerce",
    "linksynergy.com": "LinkShare", "hb.afl.rakuten.co.jp": "Rakuten",
    "h.accesstrade.net": "AccessTrade", "t.afi-b.com": "afb", "pxf.io": "Impact",
    "click.linksynergy.com": "LinkShare", "awin1.com": "Awin", "rpx.a8.net": "A8",
    "ck.jp.ap.valuecommerce.com": "ValueCommerce", "click.j-a-net.jp": "JANet",
}
AMAZON = ("amazon.co.jp","amazon.com","amazon.co.uk","amazon.ca","amazon.fr",
          "amazon.de","amazon.it","amazon.es","amazon.com.au","amazon.in")
NESTED = {"url","u","dest","destination","redirect","redirect_url","target","link","to","m","pc"}


def domain(name, suffix):
    return name == suffix or name.endswith("." + suffix)


def inspect(url, depth=0):
    try:
        u = urlsplit(url)
        if u.scheme and u.scheme not in ("http","https"):
            return
        host = (u.hostname or "").lower().rstrip(".")
        params = parse_qsl(u.query, max_num_fields=120)
    except ValueError:
        yield "unparsed", "invalid-URL", depth
        return
    keys = {k.lower() for k,v in params if v}
    if any(domain(host, d) for d in AMAZON) and "tag" in keys:
        yield "amazon-tag", host, depth
    elif host in ("amzn.to","amzn.asia","a.co","r10.to","amzn.eu"):
        yield "shortlink-unresolved", host, depth
    else:
        network = next((label for suffix,label in NETWORKS.items() if domain(host,suffix)), None)
        if network:
            yield "network:" + network, host, depth
        elif keys & {"affid","aff_id","affiliate_id","affiliate","aff_sub","irclickid","afid"}:
            yield "referral-key", host, depth
    if depth < 2:
        for key, value in params:
            if key.lower() in NESTED and value.startswith(("http://","https://")):
                yield from inspect(value, depth+1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html", type=Path)
    p.add_argument("--base", default="")
    a = options(p)
    page = Page(a.html, a.base)
    events = Counter()
    seen = set()
    for n, link, rel in page.links:
        if "sponsored" in rel:
            events[("rel=sponsored", urlsplit(link).hostname or "relative", n, 0)] += 1
            seen.add(link)
        for label, host, depth in inspect(link):
            events[(label, host or "relative", n, depth)] += 1
            seen.add(link)
    out = [f"links={len(page.links)} distinct-flagged-URLs={len(seen)}"]
    for (label,host,n,d), count in events.most_common():
        out.append(f"L{n} {label} {host} depth={d} count={count}")
    for n,_,text,_,_ in page.blocks:
        m = re.search(r"アフィリエイト|広告を含|購入により|プロモーションを含|Amazonのアソシエイト|"
                      r"affiliate links?|earn (?:a )?commission", text, re.I)
        if m:
            out.append(f"disclosure? L{n} {text[max(0,m.start()-24):m.end()+35]}")
    emit(a, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
