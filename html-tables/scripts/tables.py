#!/usr/bin/env python3
"""Convert the top-level tables in an HTML document to rectangular rows."""
import argparse
import csv
from html.parser import HTMLParser
import io
import unicodedata
from pathlib import Path
import re
import sys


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


class Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.group = 0
        self.response = Response()
        self.visible = []
        self.depth = 0
        self.row = self.cell = None
        self.skip = 0

    def finish_cell(self):
        if self.cell is not None:
            self.row.append((self.height, self.width, " ".join("".join(self.cell).split())))
            self.cell = None

    def finish_row(self):
        self.finish_cell()
        if self.row is not None:
            self.tables[-1].append((self.group, self.row))
        self.row = None

    def handle_starttag(self, t, attrs):
        self.response.start(t, {k:v or "" for k,v in attrs})
        if t == "table":
            self.depth += 1
            if self.depth == 1:
                self.tables.append([])
        if self.depth != 1:
            return
        if t in ("style", "script"):
            self.skip += 1
        if t in ("thead", "tbody", "tfoot"):
            self.finish_row()
            self.group += 1
        if t == "tr":
            self.finish_row()
            self.row = []
        if t in ("td", "th"):
            self.finish_cell()
            if self.row is None:
                self.row = []
            a = dict(attrs)
            self.width, self.height = int(a.get("colspan") or 1), int(a.get("rowspan") or 1)
            if not 1 <= self.width <= 1000 or not 0 <= self.height <= 65534:
                raise ValueError("invalid colspan or rowspan")
            self.cell = []
        if t == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data):
        if self.response.active:
            self.response.title.append(data)
        if len(self.visible) < 50 and data.strip():
            self.visible.append(data[:500])
        if self.depth == 1 and self.cell is not None and not self.skip:
            self.cell.append(data)

    def handle_endtag(self, t):
        if t == "title":
            self.response.active = False
        if self.depth == 1:
            if t in ("td","th"):
                self.finish_cell()
            if t in ("thead","tbody","tfoot"):
                self.finish_row()
                self.group += 1
            if t in ("table","tr"):
                self.finish_row()
            if t in ("style","script"):
                self.skip = max(0, self.skip-1)
        if t == "table":
            self.depth = max(0, self.depth-1)


def expand(rows):
    grid, width = [{} for _ in rows], 0
    stops = {group: i+1 for i,(group,_) in enumerate(rows)}
    for i, (group, row) in enumerate(rows):
        col = 0
        for height, span, body in row:
            while col in grid[i]:
                col += 1
            width = max(width, col + span)
            if width * len(rows) > 2000000:
                raise ValueError("expanded table exceeds 2M cells")
            # rowspan=0 extends to the end of the current row group only.
            end = min(stops[group], i+height) if height else stops[group]
            for y in range(i, end):
                for x in range(col, col + span):
                    if x in grid[y]:
                        raise ValueError("overlapping table cells")
                    grid[y][x] = body
            col += span
    for row in grid:
        yield [row.get(i, "") for i in range(width)]


SIGNED_NUMBER = re.compile(r"[+-](?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


def spreadsheet_text(value):
    # Check normalized text for full-width operators, but preserve original glyphs.
    s = unicodedata.normalize("NFKC", value)
    start = 0
    while start < len(s) and (s[start].isspace() or unicodedata.category(s[start]) in {"Cf", "Cc"}):
        start += 1
    s = s[start:]
    if s.startswith(("=", "+", "-", "@")) and not SIGNED_NUMBER.fullmatch(s):
        return "'" + value
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--table", type=int)
    p.add_argument("--save", type=Path)
    p.add_argument("--encoding", help="override input text encoding")
    p.add_argument("--raw-cells", action="store_true", help="retain formula-like text for non-spreadsheet consumers")
    p.add_argument("--find", help="only expanded rows containing this literal (including CSV export)")
    a = options(p)
    cell = str if a.raw_cells else spreadsheet_text
    reader = Reader()
    reader.feed(read_source(a.file, a.encoding))
    reader.close()
    reader.finish_row()
    reader.response.check(" ".join(reader.visible))
    if a.table is None:
        if a.save or a.find:
            p.error("select --table first")
        emit(a, [f"tables={len(reader.tables)}", *(
            f"{i} rows={len(rows)} " + " | ".join(cell(c[2])[:60] for c in rows[0][1][:6])
            for i, rows in enumerate(reader.tables, 1) if rows)])
        return
    if not 1 <= a.table <= len(reader.tables):
        p.error("invalid table number")
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(
        [cell(value) for value in row] for row in expand(reader.tables[a.table-1])
        if not a.find or any(a.find.casefold() in value.casefold() for value in row))
    if a.save:
        with a.save.open("x", encoding="utf-8", newline="") as stream:
            stream.write(buf.getvalue())
    emit(a, [buf.getvalue().rstrip("\n")])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
