#!/usr/bin/env python3
"""Inspect a saved page, locate numeric claims, or compare revisions offline."""
import argparse
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin, urlsplit, parse_qsl

from document import Page, unavailable
from output import options, emit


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


def changes(a, right):
    left = Page(a.before, a.base, a.encoding, force_html=a.before.suffix.lower() not in {".txt",".md"}).content()
    if not any(b[2] or (a.links and b[3]) for b in left) or not any(
            b[2] or (a.links and b[3]) for b in right):
        unavailable("missing-comparable-body")

    def key(block):
        return block[2], block[3] if a.links else ()
    ops = SequenceMatcher(None, list(map(key, left)), list(map(key, right)), autojunk=False)
    diff = [op for op in ops.get_opcodes() if op[0] != "equal"]
    info = f"old={len(left)} new={len(right)} changed-regions={len(diff)}"
    if a.find:
        needle = a.find.casefold()
        def matches(op):
            _, i, j, k, end = op
            return any(needle in body.casefold() or (a.links and any(needle in u.casefold() for u in refs))
                       for _, _, body, refs, _ in left[i:j] + right[k:end])
        diff = [op for op in diff if matches(op)]
        info += f" selected={len(diff)}"
    yield info
    for kind, i, j, k, end in diff:
        yield f"{kind} -{j-i} +{end-k}"
        for sign, blocks in [("-", left[i:j]), ("+", right[k:end])]:
            for line, _, body, refs, _ in blocks:
                suffix = " " + " ".join(refs) if a.links and refs else ""
                yield f"{sign}{line}|{body}{suffix}"


def records(obj):
    if isinstance(obj, list):
        for value in obj:
            yield from records(value)
    if isinstance(obj, dict):
        yield obj
        for field in ("@graph", "mainEntity", "itemListElement", "item"):
            if field in obj:
                yield from records(obj[field])


def simple(value):
    if isinstance(value, list):
        return ", ".join(map(simple, value))
    if isinstance(value, dict):
        for key in ("name", "url", "@id", "value", "@value"):
            if value.get(key) is not None:
                label = simple(value[key])
                if key == "value" and value.get("propertyID"):
                    label = simple(value["propertyID"]) + "=" + label
                return label
        return ""
    return " ".join(str(value).split())


def compare_dates(out, label, published, modified):
    if not all(isinstance(v,str) and v.strip() for v in (published, modified)):
        return
    try:
        start, end = (datetime.fromisoformat(v.strip().replace("Z","+00:00"))
                      for v in (published, modified))
    except ValueError:
        return
    if start.tzinfo and end.tzinfo and end < start:
        out.append(f"warning modified-before-published {label} by={start-end}")


def metadata(a, doc):
    out = []
    pub = set(doc.meta.get("article:published_time", []))
    mod = set(doc.meta.get("article:modified_time", []))
    if len(pub) == len(mod) == 1:
        compare_dates(out, "OpenGraph", next(iter(pub)), next(iter(mod)))
    for field in ("canonical", "og:url", "title", "og:title", "og:site_name", "author", "article:author",
                  "article:published_time", "article:modified_time", "date", "citation_doi",
                  "citation_pdf_url", "citation_author", "citation_publication_date"):
        if a.dates and field not in {"article:published_time", "article:modified_time", "date", "citation_publication_date"}:
            continue
        for item in dict.fromkeys(doc.meta.get(field, [])):
            if field in ("canonical", "og:url", "citation_pdf_url"):
                item = urljoin(doc.base, item)
            out.append(f"{field} {item}")
    if not a.dates:
        out += [f"h1 L{n} {text}" for n, tag, text, _, _ in doc.content() if tag == "h1"]
    for i, raw in enumerate(doc.ld, 1):
        try:
            data = json.loads(raw)
        except ValueError:
            out.append(f"ld[{i}] malformed")
            continue
        for j, obj in enumerate(records(data), 1):
            compare_dates(out, f"ld[{i}.{j}]", obj.get("datePublished"), obj.get("dateModified"))
            for field in ("@type", "@id", "headline", "name", "url", "mainEntityOfPage", "author",
                          "publisher", "datePublished", "dateModified", "isAccessibleForFree",
                          "identifier", "citation", "isBasedOn", "creditText"):
                if a.dates and field not in {"datePublished", "dateModified"}:
                    continue
                if field in obj:
                    out.append(f"ld[{i}.{j}].{field} {simple(obj[field])}")
    return out or ["no supported dates" if a.dates else "no supported metadata"]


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


def partners(a, page):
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
    return out


DIGITS = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
# From larger units to smaller ones. Require an actual leading number.
YEN = rf"(?=[0-9])(?:{DIGITS}兆)?(?:{DIGITS}億)?(?:{DIGITS}万)?(?:{DIGITS}千)?(?:{DIGITS})?円"
CLOCK = re.compile(r"(?<!\d)(?:[0-2]?\d)時\s*\d{1,2}分(?:\s*\d{1,2}秒)?")
NUMBER = re.compile(
    rf"(?<![\d.])(?:[+-]?{YEN}|[¥$€£]\s?{DIGITS}|[+-]?{DIGITS}\s*"
    r"(?:%|ポイント|倍|万円|億円|円|[千万億兆]?(?:人|件|台|本|回)|時間|分|ミリ秒|マイクロ秒|秒|日間|度|"
    r"(?:[kmgt]?i?b(?:/s|ps)?|[mgk]?hz|[mk]?wh?|ms|μs|ns|fps|dpi|db|°c|mah|"
    r"km|cm|mm|m|kg|g|hours?|days?|seconds?|samples?|users?)(?![A-Za-z])))", re.I)


URL = re.compile(r"https?://[^\s<>)]+", re.I)


def redact(match):
    try:
        u = urlsplit(match[0])
        if u.username is not None:
            return "[credentials omitted]"
        return u._replace(query="", fragment="").geturl()
    except ValueError:
        return "[invalid URL]"


def claims(a, blocks):
    if not any(row[2] for row in blocks):
        unavailable("no-article-text")
    out, refs, groups = [], {}, {}
    seen = set()
    for i, (line, tag, body, links, _) in enumerate(blocks):
        text = unicodedata.normalize("NFKC", body)
        if unicodedata.normalize("NFKC", a.find).casefold() not in text.casefold():
            continue
        if not a.full_links:
            text = URL.sub(redact, text)
        visible = URL.sub(lambda m: " "*len(m[0]), text)
        hits = list(NUMBER.finditer(CLOCK.sub(lambda m: " "*len(m[0]), visible)))
        if not hits:
            continue
        near = []
        for j in (i, i-1, i+1):
            if not 0 <= j < len(blocks):
                continue
            row = blocks[j]
            candidates = list(row[3]) + re.findall(r"https?://[^\s<>)]+", row[2])
            for url in candidates:
                try:
                    parts = urlsplit(url)
                except ValueError:
                    continue
                if parts.scheme in ("http", "https") and parts.hostname and parts.username is None:
                    ref = refs.setdefault(url, len(refs)+1)
                    near.append(("same" if i == j else "adjacent") + f"[{ref}]")
            if near and j == i:
                break
        if near and a.unlinked:
            continue
        sources = " ".join(dict.fromkeys(near)) or "no-nearby-link"
        identity = (line, text, sources)
        if identity in seen:
            continue
        seen.add(identity)
        label = f"L{line}/B{i+1}"
        by_value = {}
        for hit in hits:
            by_value.setdefault("".join(hit[0].split()), hit.start())
        if a.group_by_value:
            for value, pos in by_value.items():
                clip = text[max(0, pos-45):pos+len(value)+75]
                groups.setdefault(value, []).append(f"  {label} {sources} {clip}")
        else:
            start = max(0, hits[0].start()-70)
            numbers = ", ".join(by_value)
            out.append(f"{label} {numbers} {sources}\n  {text[start:start+220]}")
    for value, passages in groups.items():
        out.append(f"{value} blocks={len(passages)}")
        out.extend(passages)
    if a.unlinked:
        return out or ["no matching unlinked quantities"]
    for u,n in refs.items():
        parts = urlsplit(u)
        if parts.username is not None:
            u = "[credentials omitted]"
        elif not a.full_links and (parts.query or parts.fragment):
            u = parts._replace(query="",fragment="").geturl() + " [parameters omitted]"
        out.append(f"[{n}] {u}")
    return out or ["no matching quantity with a recognized unit"]


def report(a, doc):
    if a.before:
        return changes(a, doc.content())
    if a.meta or a.dates:
        return metadata(a, doc)
    if a.affiliate or a.by_host:
        return partners(a, doc)
    if a.claims or a.unlinked or a.group_by_value:
        return claims(a, doc.content())
    if a.feeds:
        return list(dict.fromkeys(f"{mime} {u}" for mime,link in doc.feeds
                                  if (u := url(doc.base,link)))) or ["no advertised feed"]
    if a.overview:
        a.dates = a.unlinked = a.by_host = a.headings = True
        samples = []
        for label, lines, limit in (("dates",metadata(a,doc),6), ("links",partners(a,doc),4),
                                    ("unlinked",claims(a,doc.content()),3)):
            samples.extend(lines[:limit])
            if len(lines) > limit:
                samples.append(f"[{len(lines)-limit} more rows: --{'by-host' if label == 'links' else label}]")
        return [*samples, *rows(doc,a)]
    return rows(doc,a)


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
    mode = p.add_mutually_exclusive_group()
    for name in ("overview","claims","affiliate","meta","dates","feeds"):
        mode.add_argument("--"+name, action="store_true")
    mode.add_argument("--before", type=Path)
    p.add_argument("--by-host",action="store_true",help="group affiliate signals by host")
    p.add_argument("--group-by-value",action="store_true",help="group claims by value")
    p.add_argument("--unlinked",action="store_true",help="quantities lacking a nearby link")
    p.add_argument("--full-links",action="store_true",help="retain query strings for claims")
    args = options(p)
    if sum(map(bool,(args.overview, args.claims or args.unlinked or args.group_by_value or args.full_links,
                     args.affiliate or args.by_host, args.meta or args.dates, args.feeds,
                     args.before, args.headings))) > 1:
        p.error("select one analysis or use --overview")
    if args.full_links:
        args.claims = True
    if args.context < 0:
        p.error("use nonnegative context")
    if args.base and urlsplit(args.base).scheme.lower() not in ("https", "http"):
        p.error("--base requires an HTTP or HTTPS URL")
    reader = Page(args.html, args.base, args.encoding, force_html=args.html.suffix.lower() not in {".txt",".md"})
    emit(args, report(args, reader))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
