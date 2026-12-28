#!/usr/bin/env python3
"""Read text from standard OOXML packages with Python's ZIP and XML libraries."""
import argparse
from pathlib import Path
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile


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


def tag(node):
    return node.tag.rsplit("}", 1)[-1]


def nodes(parent, name):
    return (n for n in parent.iter() if tag(n) == name)


def text_runs(node):
    chunks = []
    for sub in node.iter():
        kind = tag(sub)
        if kind == "t":
            chunks.append(sub.text or "")
        elif kind == "tab":
            chunks.append("\t")
        elif kind in ("br", "cr"):
            chunks.append("\n")
    return "".join(chunks)


class Package:
    def __init__(self, z, limit):
        self.z, self.limit = z, limit
        self.names = set(z.namelist())
        if len(self.names) != len(z.infolist()):
            raise ValueError("duplicate ZIP members")
        self.strings = None

    def read(self, name):
        if name not in self.names:
            raise ValueError(f"missing XML part: {name}")
        size = self.z.getinfo(name).file_size
        if size > self.limit:
            raise ValueError("XML read budget exceeded; narrow the selection or adjust --max-mib")
        self.limit -= size
        raw = self.z.read(name)
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise ValueError("unsupported XML declarations")
        return ET.fromstring(raw)

    def parts(self):
        if "word/document.xml" in self.names:
            return "docx", [("document", "word/document.xml")]
        if "xl/workbook.xml" in self.names:
            kind, base, file, part = "xlsx", "xl", "workbook.xml", "sheet"
        elif "ppt/presentation.xml" in self.names:
            kind, base, file, part = "pptx", "ppt", "presentation.xml", "sldId"
        else:
            raise ValueError("expected a DOCX, PPTX or XLSX package")
        doc = self.read(f"{base}/{file}")
        rels = self.read(f"{base}/_rels/{file}.rels")
        mapping = {e.get("Id"): e.get("Target") for e in rels if e.get("TargetMode") != "External"}
        result = []
        for e in nodes(doc, part):
            rid = next((v for k, v in e.attrib.items() if k.endswith("}id")), None)
            if not rid or not mapping.get(rid):
                raise ValueError("missing internal part reference")
            path = posixpath.normpath(posixpath.join(base, mapping[rid])).lstrip("/")
            label = e.get("name", f"slide {len(result)+1}")
            if e.get("state", "visible") != "visible":
                label += " [hidden]"
            result.append((label, path))
        return kind, result

    def cell(self, node, formulas):
        fields = {tag(e): e for e in node}
        kind = node.get("t")
        if formulas and "f" in fields:
            return "=" + (fields["f"].text or "(shared)")
        if kind == "inlineStr":
            return text_runs(node)
        value = fields["v"].text if "v" in fields else None
        if value is None:
            return "(uncached)" if "f" in fields else ""
        if kind == "s":
            if self.strings is None:
                table = self.read("xl/sharedStrings.xml")
                self.strings = [text_runs(e) for e in nodes(table, "si")]
            n = int(value)
            if not 0 <= n < len(self.strings):
                raise ValueError("invalid shared string reference")
            return self.strings[n]
        if kind == "b":
            return "TRUE" if value == "1" else "FALSE"
        return value

    def extract(self, args):
        kind, parts = self.parts()
        if args.columns is not None and (kind != "xlsx" or args.list):
            raise ValueError("--columns requires worksheet data")
        if args.part is not None and not 1 <= args.part <= len(parts):
            raise ValueError("unknown part number")
        yield f"{kind} parts={len(parts)}"
        for idx, (label, name) in enumerate(parts, 1):
            if args.part is not None and idx != args.part:
                continue
            if args.list:
                yield f"{idx}|{label}"
                continue
            doc = self.read(name)
            if kind == "xlsx" and tag(doc) != "worksheet":
                yield f"{idx} {label} [non-worksheet]"
                continue
            section = False
            for pos, node in enumerate(nodes(doc, "row" if kind == "xlsx" else "p"), 1):
                num = int(node.get("r", str(pos))) if kind == "xlsx" else pos
                if num < args.start or (args.end is not None and num > args.end):
                    continue
                if kind == "xlsx":
                    cells = []
                    for c in node:
                        if tag(c) != "c":
                            continue
                        if args.columns is not None:
                            col = c.get("r", "").rstrip("0123456789").upper()
                            if not col:
                                raise ValueError("missing cell address for --columns")
                            if col not in args.columns:
                                continue
                        value = self.cell(c, args.formulas)
                        if value:
                            cells.append(c.get("r", "?") + ":" + value)
                    text = " | ".join(cells)
                else:
                    text = text_runs(node)
                text = " ".join(text.split())
                if text and args.find.casefold() in text.casefold():
                    if not section:
                        yield f"[{idx}] {label}"
                        section = True
                    yield f"{num}|{text}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--list", action="store_true", help="list sheet or slide order")
    p.add_argument("--part", type=int, help="1-based sheet or slide number")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int)
    p.add_argument("--find", default="")
    p.add_argument("--formulas", action="store_true", help="display stored formula text")
    p.add_argument("--max-mib", type=int, default=32, help="total XML bytes to decompress in MiB")
    p.add_argument("--columns", help="XLSX column letters separated by commas, e.g. A,C,AA")
    args = paging(p)
    if args.columns is not None:
        args.columns = {s.strip().upper() for s in args.columns.split(",")}
        if any(not s.isascii() or not s.isalpha() or len(s) > 3 or
               (len(s) == 3 and s > "XFD") for s in args.columns):
            p.error("expected column letters from A through XFD")
    if args.start < 1 or (args.end is not None and args.end < args.start) or args.max_mib < 1:
        p.error("use a positive range and XML budget")
    with zipfile.ZipFile(args.file) as z:
        show(args, Package(z, args.max_mib * 1024**2).extract(args))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError, zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
