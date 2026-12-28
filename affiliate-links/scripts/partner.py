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
    p.add_argument("--encoding", help="override input text encoding")
    p.add_argument("--by-host", action="store_true", help="combine equal signals per host and depth, retain first line")
    a = options(p)
    page = Page(a.html, a.base, a.encoding, force_html=True)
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
    if a.by_host:
        first, totals = {}, Counter()
        for (label, host, n, depth), count in events.items():
            sample = first.setdefault((label, host, depth), n)
            totals[(label, host, sample, depth)] += count
        events = totals
    for (label,host,n,d), count in events.most_common():
        out.append(f"L{n} {label} {host} depth={d} count={count}")
    for n,_,text,_,_ in page.blocks:
        m = re.search(r"アフィリエイト|広告(?:を含|が含まれ)|購入により|プロモーションを含|Amazonの?アソシエイト|"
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
