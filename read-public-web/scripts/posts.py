"""Parse only public post records. Keep original IDs as strings."""

from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit

HOSTS = {p + h for p in ("", "www.", "mobile.", "m.") for h in ("x.com", "twitter.com")}
MIRRORS = {"fxtwitter.com", "vxtwitter.com", "fixupx.com", "fixvx.com", "mdfromx.com"}
YAHOO = "https://search.yahoo.co.jp/realtime/search"


def handle(s):
    return 1 <= len(s) <= 15 and s.isascii() and all(c.isalnum() or c == "_" for c in s)


def number(s):
    return (
        len(s) <= 20
        and s.isascii()
        and s.isdecimal()
        and 0 < int(s) < 2**64
        and not s.startswith("0")
    )


def identify(url):
    """Return handle and status ID. Never identify a post from a query or article ID."""
    u = urlsplit(url)
    if u.scheme not in ("https", "http") or u.username is not None or u.port is not None:
        return None
    p = u.path.strip("/").split("/")
    if u.hostname == "search.yahoo.co.jp" and p[:3] == ["realtime", "search", "tweet"]:
        p = ["i", "status", *p[3:]]
    elif u.hostname not in HOSTS | MIRRORS:
        return None
    if p[:2] == ["i", "web"]:
        p.pop(1)
    if len(p) == 2 and p[0] in ("status", "statuses"):
        p.insert(0, "i")
    if len(p) > 3 and p[3] in ("photo", "video", "analytics", "quotes", "media"):
        p = p[:3]
    if len(p) == 3 and handle(p[0]) and p[1] in ("status", "statuses") and number(p[2]):
        return p[0], p[2]
    return None


def routes(name, sid, thread):
    path = f"/{name}/status/{sid}"
    post = "https://x.com" + path
    return {
        "oembed": "https://publish.x.com/oembed?" + urlencode({"url": post, "omit_script": "true"}),
        "md": "https://mdfromx.com" + path + "?format=json" + ("" if thread else "&thread=off"),
        "fx": "https://api.fxtwitter.com/i/status/" + sid,
        "vx": "https://api.vxtwitter.com" + path,
        "yahoo": YAHOO + "/tweet/" + sid,
    }


def compact(**kw):
    return {k: v for k, v in kw.items() if v is not None and v != "" and v != [] and v != {}}


class Embed(HTMLParser):
    def __init__(self):
        super().__init__()
        self.body, self.links, self.dates = [], [], {}
        self.paragraph, self.anchor = False, None

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.paragraph = True
        if tag == "br" and self.paragraph:
            self.body.append("\n")
        if tag == "a":
            if self.paragraph and self.body and self.body[-1] in self.links:
                self.body.append(" ")
            self.anchor = dict(attrs).get("href") or ""
            if self.paragraph and self.anchor.startswith(("https://", "http://")):
                self.links.append(self.anchor)

    def handle_data(self, text):
        if self.paragraph:
            self.body.append(text)
        elif self.anchor and identify(self.anchor):
            self.dates[identify(self.anchor)[1]] = text

    def handle_endtag(self, tag):
        if tag == "a":
            self.anchor = None
        if tag == "p":
            self.paragraph = False


def embed(d, sid):
    pair = identify(d.get("url", ""))
    e = Embed()
    e.feed(d.get("html", ""))
    e.close()
    if not pair or pair[1] != sid or sid not in e.dates or not e.body:
        raise ValueError("embed ID missing or inconsistent")
    profile = urlsplit(d.get("author_url", ""))
    name = profile.path.strip("/")
    if (
        profile.hostname not in HOSTS
        or not handle(name)
        or (pair[0] != "i" and pair[0].lower() != name.lower())
    ):
        raise ValueError("unknown author")
    return compact(
        url=f"https://x.com/{name}/status/{sid}",
        author=name,
        name=d.get("author_name"),
        date_label=e.dates[sid],
        text="".join(e.body).strip(),
        links=e.links,
    )


def article(a):
    if not isinstance(a, dict):
        return {}
    c = a.get("content") or {}
    parts = [b.get("text", "") for b in c.get("blocks", []) if b.get("text", "").strip()]
    entities = c.get("entityMap") or []
    values = (
        entities.values() if isinstance(entities, dict) else (e.get("value", {}) for e in entities)
    )
    links = [v["data"]["url"] for v in values if (v.get("data") or {}).get("url")]
    images = [
        (m.get("media_info") or {}).get("original_img_url") for m in a.get("media_entities") or []
    ]
    return compact(
        id=a.get("id"),
        title=a.get("title"),
        modified_at=a.get("modified_at"),
        body="\n\n".join(parts),
        preview=None if parts else a.get("preview_text"),
        links=list(dict.fromkeys(links)),
        images=[i for i in images if i],
    )


def record(t, nested=False):
    sid = str(t.get("id") or t.get("tweetID") or "")
    address = t.get("url") or t.get("tweetURL") or ""
    pair = identify(address)
    author = t.get("author") or {}
    name = author.get("screen_name") or t.get("user_screen_name") or ""
    if author.get("protected") or not pair or pair[1] != sid or not handle(name):
        return None
    if pair[0] != "i" and pair[0].casefold() != name.casefold():
        return None
    raw = t.get("raw_text") or {}
    links = [
        f["replacement"]
        for f in raw.get("facets") or []
        if f.get("type") == "url" and f.get("replacement")
    ]
    media = [
        compact(
            type=m.get("type"),
            url=m.get("url"),
            alt=m.get("altText") or m.get("alt_text"),
            thumbnail=m.get("thumbnail_url"),
        )
        for m in (t.get("media") or {}).get("all") or []
    ]
    parent = t.get("replying_to") or {}
    parent_url = parent.get("url") if isinstance(parent, dict) else None
    quoted = t.get("quote") or t.get("qrt")
    quote = record(quoted, True) if isinstance(quoted, dict) and not nested else None
    data = compact(
        id=sid,
        url=f"https://x.com/{name}/status/{sid}",
        author=name,
        name=author.get("name") or t.get("user_name"),
        created_at=t.get("created_at") or t.get("date"),
        text=t.get("text") or raw.get("text"),
        article=article(t.get("article")),
        media=media or t.get("mediaURLs"),
        links=links,
        quote=quote or t.get("qrtURL"),
        reply_to=parent_url or t.get("replying_to_status"),
        context=t.get("context"),
    )
    if any(k in data for k in ("text", "media", "article", "quote")):
        return data
    return None


def posts(source, d, sid, limit):
    if source == "oembed":
        return {"post": embed(d, sid)}
    items = {"md": d.get("posts"), "fx": [d.get("tweet")], "vx": [d]}.get(source) or []
    found = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        rec = record(item)
        if rec:
            found.setdefault(rec["id"], rec)
    if sid not in found:
        raise ValueError("no usable record matching the requested ID")
    target = found.pop(sid)
    context = list(found.values())
    return compact(
        post=target,
        surrounding=context[:limit],
        surrounding_returned=len(context) or None,
        upstream=d.get("source"),
        fetched_at=d.get("fetched_at"),
        cache=d.get("cache"),
        warnings=d.get("warnings"),
    )


class Yahoo(HTMLParser):
    """Read visible result cards only, pairing each body with its own time permalink."""

    def __init__(self):
        super().__init__()
        self.cards, self.results = [], {}
        self.level = 0

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        css = (attr.get("class") or "").split()
        if tag == "div":
            self.level += 1
            if any(c.startswith("Tweet_bodyContainer__") for c in css):
                self.cards.append(
                    {"level": self.level, "body": [], "date": [], "field": None, "pair": None}
                )
        if not self.cards:
            return
        c = self.cards[-1]
        if tag == "p" and any(i.startswith("Tweet_body__") for i in css):
            c["field"] = "body"
        if tag == "time" and any(i.startswith("Tweet_time__") for i in css):
            c["field"] = "date"
        if tag == "a" and c["field"] == "date":
            c["pair"] = identify(attr.get("href") or "")
        if tag == "br" and c["field"] == "body":
            c["body"].append("\n")

    def handle_data(self, data):
        if self.cards and self.cards[-1]["field"]:
            c = self.cards[-1]
            c[c["field"]].append(data)

    def handle_endtag(self, tag):
        if self.cards and tag in ("p", "time"):
            self.cards[-1]["field"] = None
        if tag != "div":
            return
        if self.cards and self.cards[-1]["level"] == self.level:
            c = self.cards.pop()
            if c["pair"]:
                name, sid = c["pair"]
                self.results[sid] = compact(
                    url=f"https://x.com/{name}/status/{sid}",
                    author=name,
                    date_label="".join(c["date"]),
                    snippet="".join(c["body"]).strip(),
                )
        self.level -= 1


def yahoo(html, sid, limit, author=None):
    p = Yahoo()
    p.feed(html)
    p.close()
    if sid:
        if sid not in p.results:
            raise ValueError("target absent from visible cards")
        return {"index_entry": p.results[sid]}
    hits = [
        item
        for item in p.results.values()
        if not author or item["author"].lower() == author.lower()
    ]
    return {"candidates": hits[:limit], "visible_ids": len(p.results)}
