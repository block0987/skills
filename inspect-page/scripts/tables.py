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


from document import read_source, Response
from output import options, emit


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
