"""Locate alternate editions of a public article or DOI. Never request links from the response."""

from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

ARCHIVES = {
    "archive.is",
    "archive.today",
    "archive.ph",
    "archive.fo",
    "archive.md",
    "archive.vn",
    "archive.li",
}


def doi_from(value):
    """Accept a bare DOI or a public DOI resolver link; never infer a DOI from a title."""
    if value.lower().startswith("doi:"):
        value = value[4:].strip()
    if not value.startswith("10."):
        uri = urlsplit(value)
        if uri.hostname not in {"doi.org", "dx.doi.org", "www.doi.org"}:
            return None
        if (
            uri.scheme not in {"https", "http"}
            or uri.username is not None
            or uri.port is not None
            or uri.query
        ):
            raise ValueError("use the public DOI without credentials or parameters")
        value = unquote(uri.path.lstrip("/"))
    prefix, _, rest = value.partition("/")
    digits = prefix[3:]
    if (
        not prefix.startswith("10.")
        or not 4 <= len(digits) <= 9
        or not digits.isascii()
        or not digits.isdecimal()
        or not rest
        or len(value) > 255
        or any(part in {".", "..", ""} for part in rest.split("/"))
        or any(not c.isprintable() or c.isspace() or c in '"?#&\\' for c in value)
    ):
        raise ValueError("invalid DOI")
    return value.lower()


def paper_routes(doi):
    q = urlencode({"query": f'DOI:"{doi}"', "format": "json", "resultType": "core"})
    return {
        "openalex": "https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/"),
        "europepmc": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + q,
    }


def _web(url):
    if not isinstance(url, str):
        return None
    u = urlsplit(url)
    if u.scheme in {"http", "https"} and u.hostname and u.username is None:
        return url
    return None


def paper(source, data, doi):
    items = []
    if source == "openalex":
        if doi_from(data.get("doi") or "") != doi:
            raise ValueError("DOI mismatch")
        title = data.get("title")
        for loc in data.get("locations") or []:
            if loc.get("is_oa") is not True:
                continue
            primary = _web(loc.get("landing_page_url"))
            pdf = _web(loc.get("pdf_url"))
            if pdf or primary:
                items.append(
                    {
                        "url": pdf or primary,
                        "landing_page": primary if pdf else None,
                        "version_reported": loc.get("version"),
                        "source": (loc.get("source") or {}).get("display_name"),
                    }
                )
    else:
        records = data["resultList"].get("result") or []
        matches = [row for row in records if (row.get("doi") or "").lower() == doi]
        if not matches:
            raise ValueError("no matching DOI")
        title = matches[0].get("title")
        for row in matches:
            for link in (row.get("fullTextUrlList") or {}).get("fullTextUrl") or []:
                url = _web(link.get("url"))
                if url and link.get("availabilityCode") in {"OA", "F"}:
                    items.append(
                        {
                            "url": url,
                            "source": link.get("site"),
                            "format": link.get("documentStyle"),
                        }
                    )
    seen = set()
    copies = []
    for item in items:
        if item["url"] not in seen:
            seen.add(item["url"])
            copies.append({key: val for key, val in item.items() if val})
    return {"title": title, "candidates": copies}


class VisibleArticle(HTMLParser):
    """Extract semantic article text from HTML, including snapshots using div for paragraphs."""

    void = frozenset(
        [
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        ]
    )
    skip = frozenset(
        [
            "script",
            "style",
            "template",
            "noscript",
            "nav",
            "aside",
            "footer",
            "iframe",
            "svg",
            "form",
            "button",
            "dialog",
        ]
    )
    blocks = frozenset(
        [
            "address",
            "article",
            "blockquote",
            "br",
            "div",
            "figure",
            "figcaption",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "hr",
            "li",
            "main",
            "p",
            "pre",
            "section",
            "table",
            "tr",
        ]
    )

    def __init__(self):
        super().__init__()
        self.meta = {}
        self.stack = []
        self.ignored = 0
        self.articles = []
        self.primary = []
        self.active = None
        self.title = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if (
            tag == "meta"
            and a.get("property")
            in {
                "og:title",
                "og:url",
                "article:published_time",
                "article:modified_time",
            }
            and a.get("content")
        ):
            self.meta.setdefault(a["property"], a["content"])
        if tag == "link" and a.get("href") and "canonical" in a.get("rel", "").split():
            self.meta.setdefault("canonical", a["href"])
        hidden = (
            tag in self.skip
            or "hidden" in a
            or a.get("aria-hidden") == "true"
            or a.get("role") in {"navigation", "dialog", "complementary"}
            or (tag == "article" and self.active is not None and self.active["tag"] == "article")
        )
        if tag in self.void:
            if not (hidden or self.ignored) and self.active and tag in self.blocks:
                self.active["parts"].append("\n")
            return
        self.stack.append((tag, hidden, self.active))
        if hidden:
            self.ignored += 1
        if self.ignored:
            return
        if tag == "article" or (tag == "main" and self.active is None):
            self.active = {"tag": tag, "parts": [], "links": []}
            (self.articles if tag == "article" else self.primary).append(self.active)
        if self.active:
            if tag in self.blocks:
                self.active["parts"].append("\n")
            if tag == "a" and a.get("href"):
                self.active["links"].append(a["href"])

    def handle_endtag(self, tag):
        if tag in self.void:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                if self.active and not self.ignored and tag in self.blocks:
                    self.active["parts"].append("\n")
                for _, hidden, previous in reversed(self.stack[index:]):
                    self.ignored -= int(hidden)
                    self.active = previous
                del self.stack[index:]
                break

    def handle_data(self, text):
        if self.ignored:
            return
        if self.stack and self.stack[-1][0] == "title":
            self.title.append(text)
        if self.active:
            self.active["parts"].append(text)


def url_key(url):
    u = urlsplit(url)
    return (u.hostname, u.port, u.username, unquote(u.path).rstrip("/"), u.query)


def _normal_link(raw, target):
    if raw.startswith(("/https://", "/http://")):
        raw = raw[1:]
    u = urlsplit(raw)
    if u.hostname in ARCHIVES and u.path.startswith("/o/"):
        parts = u.path.split("/", 3)
        if len(parts) == 4 and parts[3].startswith(("https://", "http://")):
            raw = parts[3] + ("?" + u.query if u.query else "")
    return _web(urljoin(target, raw))


def article(data, target):
    parser = VisibleArticle()
    parser.feed(data["body"])
    parser.close()
    meta = parser.meta
    result = {"title": meta.get("og:title") or "".join(parser.title).strip()}
    claimed = meta.get("canonical") or meta.get("og:url")
    if claimed and urlsplit(claimed).hostname in ARCHIVES:
        snapshot = urlsplit(claimed)
        stamp, _, original = snapshot.path.lstrip("/").partition("/")
        if not original.startswith(("https://", "http://")) or url_key(original) != url_key(target):
            raise ValueError("snapshot does not identify requested article")
        result["snapshot"] = _web(claimed)
        result["archived_original"] = original
        try:
            dt = datetime.strptime(stamp, "%Y.%m.%d-%H%M%S").replace(tzinfo=timezone.utc)
            result["capture_utc"] = dt.isoformat()
        except ValueError:
            pass
    else:
        urls = [_normal_link(v, target) for v in (claimed, meta.get("og:url")) if v]
        if urls and not any(u and url_key(u) == url_key(target) for u in urls):
            raise ValueError("different canonical article; verify publisher redirects")
        result["url_match"] = bool(urls)
        for key in ("article:published_time", "article:modified_time"):
            if meta.get(key):
                result[key] = meta[key]
    regions = parser.articles or parser.primary
    if not regions:
        raise ValueError("no article or main element")
    if len(regions) > 1:
        result["regions_found"] = len(regions)
    region = max(regions, key=lambda r: sum(map(len, r["parts"])))
    lines = (s.rstrip() for s in "".join(region["parts"]).splitlines())
    text = "\n".join(line for line in lines if line)
    if not text:
        raise ValueError("no article text")
    result.update(region=region["tag"], candidate=text, characters=len(text))
    links = (_normal_link(link, target) for link in region["links"])
    result["links"] = list(dict.fromkeys(link for link in links if link))[:40]
    return result
