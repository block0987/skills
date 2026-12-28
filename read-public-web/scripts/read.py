"""Fetch bounded public representations, with a source trail. Python 3.9+."""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.dont_write_bytecode = True
import editions
import posts


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def canonical(url):
    """Only forward an already public web address. Fail closed on unknown parameters."""
    if any(ord(c) < 32 or c == "\\" for c in unquote(url)):
        raise ValueError("invalid characters")
    u = urlsplit(url)
    if (
        u.scheme not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or u.port is not None
    ):
        raise ValueError("use an ordinary public URL without credentials or a custom port")
    host = u.hostname.encode("idna").decode("ascii").lower()
    parts = host.split(".")
    if (
        len(parts) < 2
        or not parts[-1][0:1].isalpha()
        or parts[-1]
        in {
            "local",
            "internal",
            "localhost",
            "home",
            "lan",
            "invalid",
            "test",
            "arpa",
            "onion",
            "corp",
        }
        or any(
            not part
            or len(part) > 63
            or part.startswith("-")
            or part.endswith("-")
            or not all(c.isalnum() or c == "-" for c in part)
            for part in parts
        )
    ):
        raise ValueError("use a public DNS name")
    if host in {"t.co", "bit.ly", "goo.gl", "tinyurl.com", "ow.ly", "is.gd"}:
        raise ValueError("resolve the short link with the normal browser or URL tool first")
    if host in posts.HOSTS | posts.MIRRORS:
        raise ValueError("need a status permalink; for profiles use --search and --author")
    for key, value in parse_qsl(u.query, keep_blank_values=True):
        if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid", "msclkid"}:
            raise ValueError(
                "query may contain private or essential data; use the original site or a verified canonical URL"
            )
    path = quote(u.path or "/", safe="/-._~%:@!$&'()*+,=")
    return urlunsplit((u.scheme, host, path, "", ""))


def plan(a):
    if a.search is not None:
        q = a.search.strip()
        if a.author and not posts.handle(a.author):
            raise ValueError("invalid handle")
        if not (q or a.author) or len(q) > 350:
            raise ValueError("supply a short public search query or an author")
        yq = (f"id:{a.author} " if a.author else "") + q
        mq = (f"from:{a.author} " if a.author else "") + q
        y = posts.YAHOO + "?" + urlencode({"p": yq.strip()})
        md = "https://mdfromx.com/api/v1/search?" + urlencode(
            {"q": mq.strip(), "feed": "latest", "limit": a.limit, "format": "json"}
        )
        return "search", a.author, {"yahoo": y, "md": md}
    if not a.url:
        raise ValueError("provide a public URL or --search")
    if getattr(a, "paywall", False):
        doi = editions.doi_from(a.url)
        if doi:
            return "paper", doi, editions.paper_routes(doi)
        url = canonical(a.url)
        return (
            "editions",
            url,
            {
                "wallhop": "https://wallhop.io/api/" + url,
                "wayback": "https://archive.org/wayback/available?" + urlencode({"url": url}),
            },
        )
    pair = posts.identify(a.url)
    if pair:
        if a.at or a.both:
            raise ValueError("use --at or --both with an ordinary article URL")
        return "post", pair, posts.routes(*pair, a.thread)
    if a.thread:
        raise ValueError("--thread requires a post")
    url = canonical(a.url)
    if a.at:
        if len(a.at) != 8 or not a.at.isdecimal():
            raise ValueError("expected YYYYMMDD")
        datetime.strptime(a.at, "%Y%m%d")
        return (
            "archive",
            url,
            {
                "wayback": "https://archive.org/wayback/available?"
                + urlencode({"url": url, "timestamp": a.at})
            },
        )
    return (
        "page",
        url,
        {"markdown": "https://markdown.new/" + url, "jina": "https://r.jina.ai/" + url},
    )


def page(text, mime, target):
    if mime not in ("text/plain", "text/markdown", "text/x-markdown"):
        raise ValueError("unexpected content type")
    header, marker, body = text.partition("Markdown Content:")
    if not marker:
        header, body = "", text
    body = body.strip()
    if not body:
        raise ValueError("no reader body")
    src = next(
        (
            line.split(":", 1)[1].strip()
            for line in header.splitlines()
            if line.startswith("URL Source:")
        ),
        None,
    )
    return posts.compact(
        header=header.strip(),
        reported_source=src,
        different_source=True if src and src != target else None,
        candidate=body,
        characters=len(body),
    )


def parse(kind, target, service, text, mime, limit):
    if kind == "page":
        return page(text, mime, target)
    if service == "yahoo":
        return posts.yahoo(
            text, target[1] if kind == "post" else None, limit, target if kind == "search" else None
        )
    d = json.loads(text)
    if kind == "paper":
        return editions.paper(service, d, target)
    if service == "wallhop":
        return editions.article(d, target)
    if kind == "post":
        return posts.posts(service, d, target[1], limit)
    if service == "wayback":
        s = d["archived_snapshots"].get("closest") or {}
        stamp = str(s.get("timestamp", ""))
        addr = urlsplit(s.get("url", ""))
        if not (
            s.get("available") is True
            and str(s.get("status")) == "200"
            and addr.hostname == "web.archive.org"
            and stamp.isdecimal()
            and len(stamp) == 14
            and addr.path.startswith("/web/" + stamp + "/")
        ):
            raise ValueError("no usable snapshot link returned")
        original = addr.path.split("/", 3)[-1]
        if not original.startswith(("https://", "http://")) or editions.url_key(
            original
        ) != editions.url_key(target):
            raise ValueError("snapshot returned for a different article")
        return {"snapshot_link": "https://web.archive.org" + addr.path, "capture_utc": stamp}
    data = d.get("posts") or d.get("results") or d.get("tweets") or []
    hits = {}
    for item in data:
        if isinstance(item, dict):
            r = posts.record(item)
            if r and (not target or r["author"].lower() == target.lower()):
                hits[r["id"]] = posts.compact(
                    url=r["url"],
                    author=r["author"],
                    created_at=r.get("created_at"),
                    snippet=(r.get("text") or r.get("article", {}).get("title", ""))[:400],
                )
    return {"candidates": list(hits.values())[:limit]}


def fetch(service, links, kind, target, limit):
    url = links[service]
    log = {"via": url}
    req = Request(url, headers={"User-Agent": "ReadPublicWeb/1.0", "Accept-Encoding": "identity"})
    try:
        with build_opener(StopRedirect).open(req, timeout=12) as f:
            log["http"] = f.status
            if f.status != 200:
                raise ValueError("not a complete response")
            mime = f.headers.get_content_type()
            raw = f.read(4_000_001)
            if len(raw) > 4_000_000:
                raise ValueError("response exceeds 4 MB")
            text = raw.decode("utf-8-sig")
        data = parse(kind, target, service, text, mime, limit)
        return {**log, **data}
    except HTTPError as exc:
        log.update(http=exc.code, error="HTTP error")
        if exc.headers.get("Retry-After"):
            log["retry_after"] = exc.headers.get("Retry-After")
        exc.close()
    except (HTTPException, OSError, URLError) as exc:
        log["error"] = type(exc).__name__
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, RecursionError) as exc:
        log["error"] = (
            str(exc)[:120] if type(exc) is ValueError else "unexpected data: " + type(exc).__name__
        )
    return log


def run(a):
    kind, target, links = plan(a)
    if a.via and a.via not in links:
        raise ValueError("choose a source from: " + ", ".join(links))
    if a.via:
        links = {a.via: links[a.via]}
    if a.plan:
        return {"mode": kind, "routes": links}
    results = {}

    def get(service):
        return fetch(service, links, kind, target, a.limit)

    if a.via:
        results[a.via] = get(a.via)
    elif kind == "editions":
        results["wallhop"] = get("wallhop")
        if not results["wallhop"].get("candidate") and results["wallhop"].get("http") != 429:
            results["wayback"] = get("wayback")
    elif kind == "paper":
        with ThreadPoolExecutor(max_workers=2) as pool:
            results.update(zip(links, pool.map(get, links)))
    elif kind == "post":
        with ThreadPoolExecutor(max_workers=2) as pool:
            results.update(zip(("oembed", "md"), pool.map(get, ("oembed", "md"))))
        for service in ("fx", "vx", "yahoo"):
            if any(
                s.get("post") and (not s["post"].get("article") or s["post"]["article"].get("body"))
                for k, s in results.items()
                if k != "oembed"
            ):
                break
            if any(s.get("http") == 429 for s in results.values()):
                break
            results[service] = get(service)
    elif kind == "search":
        for service in links:
            results[service] = get(service)
            if results[service].get("candidates") or results[service].get("http") == 429:
                break
    elif kind == "page":
        results["markdown"] = get("markdown")
        if results["markdown"].get("http") != 429 and (
            a.both
            or not results["markdown"].get("candidate")
            or results["markdown"].get("different_source")
        ):
            results["jina"] = get("jina")
    else:
        results["wayback"] = get("wayback")
    output = {
        "mode": kind,
        "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": results,
    }
    if kind == "post":
        handle, sid = target
        output["requested_id"] = sid
        authors = {s["post"]["author"].lower() for s in results.values() if s.get("post")}
        if len(authors) > 1 or (
            authors and handle.lower() != "i" and handle.lower() not in authors
        ):
            output["author_check"] = "conflict: check handle changes and attribution"
        if a.thread and not results.get("md", {}).get("surrounding"):
            output["thread_check"] = "no surrounding records retrieved"
    elif kind == "paper":
        output["doi"] = target
    elif kind == "editions":
        output["requested_url"] = target
        output["archive_lookup"] = "https://archive.today/" + target
    elif kind in ("page", "archive"):
        output["requested_url"] = target
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    arg = p.add_mutually_exclusive_group(required=True)
    arg.add_argument("url", nargs="?")
    arg.add_argument("--search", help="public X query; Japanese index first")
    p.add_argument("--author", help="X handle without @ for --search")
    p.add_argument(
        "--paywall",
        action="store_true",
        help="find public article editions or open copies of a DOI",
    )
    p.add_argument("--thread", action="store_true", help="request surrounding X records")
    p.add_argument("--limit", type=int, default=10, help="1-30 results or surrounding posts")
    p.add_argument("--both", action="store_true", help="fetch both article readers")
    p.add_argument("--at", metavar="YYYYMMDD", help="look up a public Wayback snapshot link")
    p.add_argument("--via", help="use a single source shown by --plan")
    p.add_argument("--plan", action="store_true", help="list URLs without making requests")
    a = p.parse_args()
    if a.paywall and (a.search is not None or a.thread or a.at or a.both):
        p.error("use --paywall with a public URL or DOI, optionally --plan or --via")
    if not 1 <= a.limit <= 30 or (a.author and a.search is None):
        p.error("require 1-30 for --limit and use --author with --search")
    if (a.search is not None and (a.at or a.both or a.thread)) or (
        a.both and (a.at or a.via or a.thread)
    ):
        p.error("conflicting retrieval modes")
    try:
        output = run(a)
    except ValueError as exc:
        p.error(str(exc))
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if not a.plan and not any(
        any(s.get(k) for k in ("candidate", "index_entry", "candidates", "post", "snapshot_link"))
        for s in output["sources"].values()
    ):
        sys.exit(1)


if __name__ == "__main__":
    main()
