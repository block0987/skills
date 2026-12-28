#!/usr/bin/env python3
"""Conservative URL cleanup that preserves order, encoding and duplicate keys."""
import argparse
from collections import Counter
from pathlib import Path
import sys
from urllib.parse import unquote_plus, urlsplit, urlunsplit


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


def clean(raw, drop):
    if any(ord(c) < 32 or ord(c) == 127 for c in raw):
        raise ValueError("control character in URL")
    u = urlsplit(raw)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None:
        raise ValueError("expected HTTP(S) URL without credentials")
    query = u.query.split("&") if u.query else []
    names = [unquote_plus(part.partition("=")[0]).lower() for part in query]
    if any(k.startswith(("x-amz-", "x-goog-")) or k in {
            "signature", "sig", "token", "access_token", "expires", "policy", "key-pair-id",
            "auth", "hmac", "jwt", "hash", "credential"} for k in names):
        return raw
    tracking = {"gclid", "dclid", "fbclid", "msclkid", "mc_cid", "mc_eid", "igshid", "twclid", "traffic_source"}
    kept = [v for k, v in zip(names, query) if k not in tracking and not k.startswith("utm_")]
    host = u.hostname.lower()
    if ":" in host:
        host = "[" + host + "]"
    if u.port is not None and (u.scheme, u.port) not in (("http", 80), ("https", 443)):
        host += ":" + str(u.port)
    return urlunsplit((u.scheme, host, u.path or "/", "&".join(kept), "" if drop else u.fragment))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", nargs="?", default="-")
    p.add_argument("--counts", action="store_true")
    p.add_argument("--drop-fragment", action="store_true")
    p.add_argument("--save", type=Path, help="write the full deduplicated list to a new file and print counts only")
    a = options(p)
    raw = sys.stdin.buffer.read() if a.file == "-" else Path(a.file).read_bytes()
    counts = Counter()
    changed = 0
    for i, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if line.strip():
            try:
                normalized = clean(line.strip(), a.drop_fragment)
                changed += int(normalized != line.strip())
                counts[normalized] += 1
            except ValueError:
                raise ValueError(f"invalid URL at line {i}") from None
    rows = (f"{n} {k}" if a.counts else k for k, n in counts.items())
    if a.save:
        if a.offset:
            p.error("use --save without --offset")
        with a.save.open("x", encoding="utf-8") as dest:
            dest.writelines(row + "\n" for row in rows)
        print(f"input={sum(counts.values())} normalized={changed} unique={len(counts)}")
    else:
        emit(a, rows)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:350]}")
