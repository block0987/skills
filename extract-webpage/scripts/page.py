#!/usr/bin/env python3
"""Read selected semantic blocks of a saved HTML document without network requests."""
import argparse
from html.parser import HTMLParser
from pathlib import Path
import re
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


def read_source(path, encoding):
    source = decode_source(path, encoding)
    if not source.strip("\ufeff").strip():
        unavailable("empty-response")
    return source


def decode_source(path, encoding):
    raw = path.read_bytes()
    if not encoding:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            encoding = "utf-16"
        else:
            try:
                return raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                decl = re.search(br"""<meta\b[^>]*\bcharset\s*=\s*["']?\s*([a-z0-9_.-]+)""",
                                 raw[:8192], re.I)
                if not decl:
                    raise ValueError(f"{path}: specify --encoding for non-UTF-8 input") from None
                encoding = decl[1].decode("ascii")
    try:
        return raw.decode(encoding)
    except LookupError:
        raise ValueError(f"unsupported encoding: {encoding}") from None


def unavailable(reason):
    print("status=unavailable reason=" + reason)
    raise SystemExit(3)


class Response:
    """Check document structure, not arbitrary words quoted inside articles."""
    def __init__(self):
        self.title = []
        self.active = False
        self.gate = self.article = self.widget = self.error = False

    def start(self, tag, a):
        if tag == "title":
            self.active = True
        if {"error404", "error-404", "error-page", "not-found"} & set(a.get("class","").lower().split()):
            self.error = True
        if tag in ("body", "article"):
            self.active = False
        if tag == "article" or "articlebody" in a.get("itemprop", "").lower().split():
            self.article = True
        name = a.get("id", "").lower()
        src = a.get("src", "").lower()
        action = a.get("action", "").lower()
        if (name in {"challenge-form", "cf-challenge-running", "challenge-running", "cf-please-wait"}
                or (tag == "script" and "/cdn-cgi/challenge-platform/" in src and "orchestrate" in src)
                or (tag == "form" and ("__cf_chl" in action or "/sorry/" in action))):
            self.gate = True
        if "captcha" in src or "turnstile" in src or "captcha" in name:
            self.widget = True

    def check(self, text):
        title = " ".join("".join(self.title).lower().split())
        start = " ".join(text[:1400].lower().split())
        gate_title = title.rstrip(".…! ") in {
            "just a moment", "attention required! | cloudflare", "security check",
            "verify you are human", "access denied", "are you a robot?", "しばらくお待ちください",
            "人間であることを確認しています", "セキュリティチェック", "ロボットではないことを確認"}
        prompt = any(x in start for x in ("verify you are human", "verify that you are human",
                     "checking your browser", "enable javascript and cookies to continue",
                     "performing security verification", "人間であることを確認", "ロボットではないことを確認"))
        if self.gate and (gate_title or prompt or not self.article):
            unavailable("verification-page")
        if not self.article and (gate_title or (self.widget and prompt)
                or (not title and prompt and len(text) < 200 and "「" not in text)):
            unavailable("possible-verification-page")
        label = title or start
        http_error = re.match(r"^(?:error\s*)?(?:401|403|404|429|50[0-4])(?:\s|:|$)", label)
        reason = re.search(r"forbidden|access denied|not found|too many requests|unavailable|"
                           r"gateway|unauthorized|error|見つかりません|エラー|ページが存在しません|"
                           r"アクセス(?:が拒否|できません)", label)
        if (http_error and reason and (self.error or not self.article or len(text) < 160)
                or (self.error and reason) or label in {"403", "404", "ページが見つかりません"}):
            unavailable("http-error-page")


class Page(HTMLParser):
    """Collect visible blocks with an inherited editorial scope."""
    breaks = set("div p article main section header blockquote tr li ul ol br h1 h2 h3 h4 h5 h6 "
                 "pre figcaption dl dt dd table figure details summary hr address".split())
    hidden = set("style script template noscript svg iframe form canvas".split())
    void = set("area base br col embed hr img input link meta param source track wbr".split())
    body_keys = set("articlebody articlecontent entrycontent entrybody postbody postcontent "
                    "cmsbody cntimage storybody storycontent articledetailbody articletext".split())
    extra_keys = set("sidebar sidecolumn relatedarticles relatedposts recommendation sharebuttons "
                     "socialshare sharebutton socialbuttons socialbutton socialbar snsbar "
                     "mastersocialbutton donationbanner supportbanner endlink houseadsarea "
                     "adslot breadcrumbs".split())

    def __init__(self, path, base="", encoding=None, force_html=False):
        super().__init__(convert_charrefs=True)
        self.meta, self.blocks, self.links, self.ld = {}, [], [], []
        self.stack, self.buf, self.refs = [], [], []
        self.response = Response()
        self.base = base or ""
        self.got_base = False
        self.anchor = None
        self.leads = set()
        self.ldbuf = None
        self.kind, self.line, self.scope, self.skip = "text", 1, 0, False
        source = read_source(path, encoding)
        if (force_html or path.suffix.lower() in (".htm", ".html", ".xhtml")
                or re.match(r"\s*(?:<!doctype\s+html|<html\b|<head\b|<article\b)", source, re.I)):
            self.feed(source)
            self.close()
            self.flush()
            self.response.check(" ".join(row[2] for row in self.blocks))
            if not any(row[2] for row in self.blocks) and not (self.links or self.meta or self.ld):
                unavailable("no-static-content")
        else:
            for n,s in enumerate(source.splitlines(), 1):
                if s.strip():
                    self.blocks.append((n, "h" if s.startswith("#") else "text", s.strip(), (), 0))
        self.best = max((r[4] for r in self.blocks if r[2] and r[4] >= 0), default=0)

    def content(self):
        # Retain the article heading even if it precedes a more specific body.
        return [r for i,r in enumerate(self.blocks) if r[4] == self.best or
                (self.best > 0 and r[4] >= 0 and (r[1] == "h1" or i in self.leads))]

    def flush(self):
        text = " ".join("".join(self.buf).split())
        if text or (self.refs and not self.anchor):
            if self.scope >= 1 and self.kind in {"h1","h2","h3","h4","h5","h6"}:
                if any(t[0] == "header" for t in self.stack):
                    self.leads.add(len(self.blocks))
            self.blocks.append((self.line, self.kind, text, tuple(self.refs), self.scope))
        self.buf.clear()
        self.refs.clear()

    def level(self, tag, a):
        keys = {x.lower().replace("-", "").replace("_", "")
                for x in (a.get("id","") + " " + a.get("class","")).split()}
        role = a.get("role", "").lower()
        if (self.scope < 0 or tag in ("aside","nav","footer") or keys & self.extra_keys
                or role in ("navigation", "complementary", "contentinfo")):
            return -1
        if keys & self.body_keys or "articlebody" in a.get("itemprop","").lower().split():
            return 3
        if tag == "article" or role == "article" or "article" in keys:
            return max(self.scope, 2)
        if tag == "main" or role == "main" or a.get("id","").lower() == "main":
            return max(self.scope, 1)
        return self.scope

    def handle_starttag(self, tag, attrs):
        a = {k:v or "" for k,v in attrs}
        self.response.start(tag,a)
        if tag == "base" and not self.got_base and a.get("href") and not self.scope:
            try:
                candidate = urljoin(self.base, a["href"])
                parts = urlsplit(candidate)
                if parts.scheme in ("http", "https") and parts.hostname and parts.username is None:
                    self.base = candidate
                    self.got_base = True
            except ValueError:
                pass
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, []).append(a.get("content", ""))
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.meta.setdefault("canonical", []).append(a.get("href",""))
        if tag == "script" and a.get("type","").lower().split(";")[0].strip() == "application/ld+json":
            self.ldbuf = []
        if tag == "body" and any(t[0] == "head" for t in self.stack):
            self.handle_endtag("head")
        hidden = (self.skip or tag in self.hidden or tag in ("head", "title") or "hidden" in a
                  or a.get("aria-hidden") == "true"
                  or re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important\s*)?(?:;|$)",
                               a.get("style",""), re.I) is not None)
        level = self.level(tag, a)
        boundary = tag in self.breaks or level != self.scope
        if boundary and not self.skip:
            self.flush()
        if tag not in self.void:
            self.stack.append((tag, self.skip, self.scope, self.kind, boundary))
            self.skip, self.scope = hidden, level
            if boundary:
                self.kind = tag
        if hidden:
            return
        if tag == "a" and a.get("href"):
            try:
                link = urljoin(self.base, a["href"].strip())
                urlsplit(link)
            except ValueError:
                return
            self.anchor = link
            self.refs.append(link)
            self.links.append((self.getpos()[0], link, a.get("rel","").lower().split()))
        if tag in ("td", "th"):
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag == "a":
            self.anchor = None
        if tag == "title" and self.response.active:
            self.response.active = False
            self.meta.setdefault("title", []).append(" ".join("".join(self.response.title).split()))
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
        if not self.skip and any(t[4] for t in self.stack[i:]):
            self.flush()
        _, self.skip, self.scope, self.kind, _ = self.stack[i]
        del self.stack[i:]

    def handle_data(self, data):
        if self.response.active:
            self.response.title.append(data)
        if self.ldbuf is not None:
            self.ldbuf.append(data)
        if not self.skip:
            if not self.buf:
                self.line = self.getpos()[0]
            if self.buf or data.strip():
                if self.anchor and not self.refs:
                    self.refs.append(self.anchor)
                self.buf.append(data)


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
    primary = not args.all and reader.best > 0
    rows_ = reader.blocks if args.all else reader.content()
    blocks = [(tag, text, links) for _, tag, text, links, _ in rows_ if text]
    if not blocks:
        unavailable("no-static-body")
    selected = set()
    needle = args.find.casefold()
    if args.headings:
        selected = [i for i, (tag, body, _) in enumerate(blocks)
                    if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and needle in body.casefold()]
    elif needle:
        for i, (_, body, _) in enumerate(blocks):
            if needle in body.casefold():
                selected.update(range(max(0, i-args.context), min(len(blocks), i+args.context+1)))
    else:
        selected = range(len(blocks))
    yield f"scope={'primary' if primary else 'body'} blocks={len(blocks)} shown={len(selected)}"
    links = {}
    for i in sorted(selected):
        tag, body, refs = blocks[i]
        marks = []
        if args.links:
            for href in refs:
                dest = url("", href)
                if dest:
                    marks.append(links.setdefault(dest, len(links)+1))
        suffix = "".join(f" [{k}]" for k in dict.fromkeys(marks))
        prefix = tag + " " if args.headings else ""
        yield f"{i+1}|{prefix}{body}{suffix}"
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
    p.add_argument("--encoding", help="override input text encoding")
    p.add_argument("--headings", action="store_true", help="list section headings with original block numbers")
    args = paging(p)
    if args.context < 0:
        p.error("use nonnegative context")
    if args.base and urlsplit(args.base).scheme.lower() not in ("https", "http"):
        p.error("--base requires an HTTP or HTTPS URL")
    reader = Page(args.html, args.base, args.encoding, force_html=True)
    show(args, rows(reader, args))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
