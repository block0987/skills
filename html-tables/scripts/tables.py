#!/usr/bin/env python3
"""Convert the top-level tables in an HTML document to rectangular rows."""
import argparse
import csv
from html.parser import HTMLParser
import io
from pathlib import Path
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


class Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.depth = 0
        self.row = self.cell = None
        self.skip = 0

    def finish_cell(self):
        if self.cell is not None:
            self.row.append((self.height, self.width, " ".join("".join(self.cell).split())))
            self.cell = None

    def finish_row(self):
        self.finish_cell()
        if self.row:
            self.tables[-1].append(self.row)
        self.row = None

    def handle_starttag(self, t, attrs):
        if t == "table":
            self.depth += 1
            if self.depth == 1:
                self.tables.append([])
        if self.depth != 1:
            return
        if t in ("style", "script"):
            self.skip += 1
        if t == "tr":
            self.finish_row()
            self.row = []
        if t in ("td", "th"):
            self.finish_cell()
            if self.row is None:
                self.row = []
            a = dict(attrs)
            self.width, self.height = int(a.get("colspan") or 1), int(a.get("rowspan") or 1)
            if not 1 <= self.width <= 1000 or not 1 <= self.height <= 65534:
                raise ValueError("expected positive numeric spans; rowspan=0 is unsupported")
            self.cell = []
        if t == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data):
        if self.depth == 1 and self.cell is not None and not self.skip:
            self.cell.append(data)

    def handle_endtag(self, t):
        if self.depth == 1:
            if t in ("td","th"):
                self.finish_cell()
            if t in ("table","tr"):
                self.finish_row()
            if t in ("style","script"):
                self.skip = max(0, self.skip-1)
        if t == "table":
            self.depth = max(0, self.depth-1)


def expand(rows):
    grid, width = [{} for _ in rows], 0
    for i, row in enumerate(rows):
        col = 0
        for height, span, body in row:
            while col in grid[i]:
                col += 1
            width = max(width, col + span)
            if width * len(rows) > 2000000:
                raise ValueError("expanded table exceeds 2M cells")
            for y in range(i, min(len(rows), i + height)):
                for x in range(col, col + span):
                    if x in grid[y]:
                        raise ValueError("overlapping table cells")
                    grid[y][x] = body
            col += span
    for row in grid:
        yield [row.get(i, "") for i in range(width)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--table", type=int)
    p.add_argument("--save", type=Path)
    a = options(p)
    reader = Reader()
    reader.feed(a.file.read_text("utf-8-sig"))
    reader.close()
    reader.finish_row()
    if a.table is None:
        if a.save:
            p.error("select --table first")
        emit(a, [f"tables={len(reader.tables)}", *(
            f"{i} rows={len(rows)} " + " | ".join(c[2][:60] for c in rows[0][:6])
            for i, rows in enumerate(reader.tables, 1) if rows)])
        return
    if not 1 <= a.table <= len(reader.tables):
        p.error("invalid table number")
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(expand(reader.tables[a.table-1]))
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
