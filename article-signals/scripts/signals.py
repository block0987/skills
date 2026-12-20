#!/usr/bin/env python3
"""Keep article provenance evidence separate from stylistic statistics."""
import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin, urlsplit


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


AI = re.compile(r"(?:生成AI|AI|ChatGPT|Claude|Gemini|人工知能).{0,22}(?:生成|作成|執筆|校正|加筆|要約|使用|活用|支援|書き|書い)|"
                r"(?:執筆|作成|生成|校正|加筆).{0,20}(?:AI|ChatGPT|Claude|Gemini)|"
                r"\b(?:AI[- ](?:generated|assisted|written)|(?:written|generated|edited|created|produced) "
                r"(?:in part )?(?:with|by|using) (?:an? )?(?:AI|ChatGPT|Claude|Gemini))\b", re.I)
MONEY = re.compile(r"(アフィリエイト|プロモーションを含|広告を含|広告収入|提供を受け|タイアップ|"
                   r"有料部分|ここから先は|メンバーシップ限定|affiliate links?|sponsored by|earn a commission)", re.I)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--url", default="")
    a = options(p)
    doc = Page(a.file, a.url)
    out = []
    for source, urls in (("input", [a.url]), ("canonical", doc.meta.get("canonical", [])),
                         ("og:url", doc.meta.get("og:url", []))):
        for url in urls:
            if not url:
                continue
            u = urlsplit(urljoin(a.url, url))
            site = (u.hostname or "").lower()
            if site == "note.com" or site.endswith(".note.com") or site == "note.mu":
                out.append(f"note-host {source} {site}{u.path}")
            elif site:
                out.append(f"host {source} {site}")
    for key in ("og:site_name", "author", "generator", "article:published_time", "article:modified_time"):
        for val in doc.meta.get(key, []):
            out.append(f"{key} {val}")
    counts = Counter()
    evidence = []
    sentences = []
    has_primary = any(r[-1] for r in doc.blocks)
    for n, _, body, _, primary in doc.blocks:
        text = unicodedata.normalize("NFKC", body)
        for kind, rx in (("AI-mention", AI), ("commercial-mention", MONEY)):
            m = rx.search(text)
            if m:
                counts[kind] += 1
                evidence.append(f"{kind} L{n} " + text[max(0,m.start()-45):m.end()+60])
        if primary or not has_primary:
            sentences.extend(s.strip() for s in re.split(r"(?<=[。！？!?])|\.(?=\s)", text) if len(s.strip()) >= 18)
    repeated = [(s,c) for s,c in Counter(sentences).most_common() if c > 1]
    out.append(f"AI-mention={counts['AI-mention']} commercial-mention={counts['commercial-mention']} "
               f"sentences>=18={len(sentences)} repeated-groups={len(repeated)} authorship=unverified")
    out.extend(evidence)
    out.extend(f"repeat x{n} {s[:110]}" for s,n in repeated[:4])
    emit(a, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
