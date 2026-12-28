#!/usr/bin/env python3
"""Page citations and literal search with Unicode and whitespace normalization."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata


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


def pages(a,first,last):
    if a.engine != "pypdf" and shutil.which("pdftotext"):
        cmd = ["pdftotext","-enc","UTF-8","-f",str(first)]
        if last:
            cmd += ["-l",str(last)]
        cmd += [str(a.file.resolve()),"-"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            raise ValueError("text extraction timed out. Narrow --pages") from None
        if r.returncode:
            raise ValueError("pdftotext: " + r.stderr.decode("utf-8","replace")[:200])
        data = r.stdout.decode("utf-8","replace").split("\f")
        if data and not data[-1].strip():
            data.pop()
        yield from enumerate(data, first)
    else:
        if a.engine == "pdftotext":
            raise ValueError("pdftotext is unavailable")
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("requires pdftotext or pypdf") from None
        try:
            doc = PdfReader(a.file)
            for i in range(first-1,min(last or len(doc.pages),len(doc.pages))):
                yield i+1, doc.pages[i].extract_text() or ""
        except Exception as e:
            raise ValueError("pypdf: " + str(e)[:150]) from None


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def excerpts(a, first,last):
    keys = [normalize(x) for x in a.find]
    if any(not k or len(k) > a.chars for k in keys):
        raise ValueError("use nonempty search terms no longer than --chars")
    rx = re.compile("|".join(re.escape(x) for x in sorted(keys,key=len,reverse=True)),re.I) if keys else None
    total = hits = 0
    blank = []
    for page,raw in pages(a, first,last):
        total += 1
        body = normalize(raw)
        if not body:
            blank.append(page)
            continue
        if not rx:
            yield f"p.{page} {body[:a.chars]}" + ("…" if len(body)>a.chars else "")
            continue
        if a.counts:
            count = sum(1 for _ in rx.finditer(body))
            if count:
                yield f"p.{page} x{count}"
                hits += count
            continue
        end = 0
        for m in rx.finditer(body):
            hits += 1
            if m.end() <= end:
                continue
            start = max(0,min(len(body)-a.chars,m.start()-(a.chars-len(m[0]))//2))
            end = start+a.chars
            yield f"p.{page} " + ("…" if start else "") + body[start:end] + ("…" if end<len(body) else "")
    if not total:
        raise ValueError("no pages in requested range")
    yield f"pages={total} blank-text={len(blank)}" + (f" matches={hits}" if rx else "")
    if blank:
        yield "check for scans: " + ", ".join(map(str,blank[:30]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--find", action="append", default=[])
    p.add_argument("--pages", help="physical page numbers, e.g. 3 or 2-7")
    p.add_argument("--engine", choices=("auto","pdftotext","pypdf"), default="auto")
    p.add_argument("--chars", type=int, default=280)
    p.add_argument("--counts", action="store_true", help="only show matching page numbers and hit counts")
    a = options(p)
    first,last = 1,None
    if a.pages:
        pair = a.pages.split("-",1)
        first,last = int(pair[0]),int(pair[-1])
    if a.counts and not a.find:
        p.error("--counts requires --find")
    if first < 1 or (last is not None and last < first) or a.chars < 10:
        p.error("use ascending positive page numbers and at least 10 characters")
    emit(a,excerpts(a,first,last))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
