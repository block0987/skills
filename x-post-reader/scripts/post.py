#!/usr/bin/env python3
"""Public X post routes and bounded, explicit retrieval."""
import argparse
from html.parser import HTMLParser
from http.client import HTTPException
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, urlencode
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


class Embed(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.links = [], []
        self.body = False
        self.permalinks = set()

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.body = True
        if self.body and tag == "br":
            self.parts.append("\n")
        if not self.body and tag == "a":
            try:
                self.permalinks.add(post(dict(attrs).get("href") or "")[1])
            except ValueError:
                pass
        if self.body and tag == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith(("https://", "http://")):
                self.links.append(href)

    def handle_data(self, text):
        if self.body:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if tag == "p":
            self.body = False


def post(value):
    u = urlsplit(value)
    host = (u.hostname or "").removeprefix("www.").removeprefix("mobile.")
    path = u.path.replace("/i/web/status/", "/i/status/", 1) if u.path.startswith("/i/web/status/") else u.path
    m = re.fullmatch(r"/([A-Za-z0-9_]{1,15})/status(?:es)?/([1-9][0-9]{0,19})(?:/(?:photo|video)/[0-9]+)?/?", path)
    if (not m or int(m[2]) >= 2**64 or u.port is not None or host not in {"x.com", "twitter.com"}
            or u.scheme not in ("http", "https") or u.username is not None):
        raise ValueError("expected a public https://x.com/HANDLE/status/ID URL")
    return f"/{m[1]}/status/{m[2]}", m[2]


def unpack(text, expected):
    if text.lstrip().startswith("{"):
        obj = json.loads(text)
        if not isinstance(obj, dict):
            raise ValueError("invalid post response")
        if obj.get("url") and (not isinstance(obj["url"], str) or post(obj["url"])[1] != expected):
            raise ValueError("response post ID does not match request")
        if "sources" in obj and obj.get("mode") == "post":
            if obj.get("requested_id") != expected or not isinstance(obj["sources"], dict):
                raise ValueError("snapshot post ID does not match request")
            bodies, notes = {}, []
            if obj.get("author_check"):
                notes.append(str(obj["author_check"]))
            for channel, result in obj["sources"].items():
                row = result.get("post") if isinstance(result, dict) else None
                if not isinstance(row, dict):
                    continue
                if "id" in row and str(row["id"]) != expected:
                    continue
                if not row.get("url") and "id" not in row:
                    continue
                if row.get("url") and (not isinstance(row["url"], str) or post(row["url"])[1] != expected):
                    raise ValueError("inconsistent snapshot URL")
                article = row.get("article")
                body = article.get("body") if isinstance(article, dict) else None
                body = body or row.get("text")
                if isinstance(body, str) and body.strip():
                    bodies.setdefault((str(row.get("author") or "?"), body.strip()), []).append(channel)
            if not bodies:
                raise ValueError("no matching post text in snapshot")
            return "\n".join(notes + [f"@{name} [{','.join(via)}] {text}" for (name, text), via in bodies.items()])
        if isinstance(obj.get("html"), str):
            parser = Embed()
            parser.feed(obj["html"])
            if parser.permalinks and expected not in parser.permalinks:
                raise ValueError("embedded permalink differs from requested post")
            text = "".join(parser.parts).strip()
            if not text:
                raise ValueError("no embedded text: media-only or unavailable")
            warning = [] if parser.permalinks or obj.get("url") else ["ID unverified"]
            return "\n".join([*warning, str(obj.get("author_name", "")), text, *dict.fromkeys(parser.links)])
        text = obj.get("markdown", "")
    if not isinstance(text, str) or not text.strip() or text.lstrip().startswith(("<", "[")):
        raise ValueError("expected public post Markdown or oEmbed JSON")
    return text.strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--via", choices=("x", "mdfromx"))
    group.add_argument("--file", type=Path)
    p.add_argument("--thread", action="store_true")
    a = options(p)
    path, ident = post(a.url)
    canonical = "https://x.com" + path
    routes = {
        "x": "https://publish.x.com/oembed?" + urlencode({"url": canonical, "omit_script": "true"}),
        "mdfromx": "https://mdfromx.com" + path + ("" if a.thread else "?thread=off"),
    }
    rows = [canonical]
    if a.via or a.file:
        if a.thread and a.via == "x":
            p.error("oEmbed covers one post")
        text = a.file.read_text("utf-8-sig") if a.file else fetch(
            routes[a.via], "application/json" if a.via == "x" else "text/markdown")
        rows.extend(["via=" + (a.via or "file"), unpack(text, ident)])
    else:
        rows.extend(f"{k} {v}" for k, v in routes.items())
    emit(a, rows)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, HTTPException) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
