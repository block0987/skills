#!/usr/bin/env python3
"""Consume appended log bytes with an atomic, restartable file position."""
import argparse
import codecs
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

FORMAT = "read-delta/1"


def save_json(path, value, replace=False):
    """Publish only complete files. Newly named files never clobber existing ones."""
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".state-", delete=False,
                                      mode="w", encoding="utf-8")
    try:
        with tmp:
            json.dump(value, tmp, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        if replace:
            os.replace(tmp.name, path)
        else:
            os.link(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def anchor(stream, offset):
    h = hashlib.sha256()
    for start in (0, max(0, offset - 512)):
        stream.seek(start)
        h.update(stream.read(min(512, offset - start)))
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--cursor", required=True, type=Path)
    p.add_argument("--peek", action="store_true")
    p.add_argument("--raw", action="store_true", help="emit only the original payload bytes")
    p.add_argument("--budget", type=int, default=3000)
    p.add_argument("--byte-chunks", action="store_true", help="fill the budget across line boundaries")
    p.add_argument("--tail", action="store_true", help="on first read only, start near EOF and skip older bytes")
    args = p.parse_args()
    path, pos = args.log.resolve(strict=True), args.cursor
    if not path.is_file() or pos.is_symlink() or pos.resolve() == path:
        p.error("use a regular log and a separate cursor file")
    if not 4 <= args.budget <= 16777216:
        p.error("use a byte budget between 4 and 16777216")
    old = None
    if pos.exists():
        old = json.loads(pos.read_text("utf-8"))
        if (not isinstance(old, dict) or old.get("format") != FORMAT
                or old.get("source") != str(path) or type(old.get("offset")) is not int
                or old["offset"] < 0):
            raise ValueError("unrelated cursor; choose a fresh --cursor file")
    with path.open("rb") as stream:
        st = os.fstat(stream.fileno())
        identity = [st.st_dev, st.st_ino]
        start, event = 0, "first"
        if old:
            if old.get("identity") != identity:
                event = "replaced"
            elif st.st_size < old["offset"]:
                event = "truncated"
            elif old.get("anchor") != anchor(stream, old["offset"]):
                event = "rewritten"
            else:
                start, event = old["offset"], "append"
        if not old and args.tail and st.st_size > args.budget:
            start = st.st_size - args.budget
            stream.seek(start)
            # Do not start in the middle of a UTF-8 sequence.
            while start < st.st_size and (byte := stream.read(1)) and (byte[0] & 0xC0) == 0x80:
                start += 1
            event = "first-tail"
        stream.seek(max(0,start-1))
        continuation = start > 0 and stream.read(1) != b"\n"
        block = stream.read(min(args.budget, st.st_size - start))
        dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        text = dec.decode(block, final=False)
        pending = len(dec.getstate()[0])
        size = len(block) - pending
        if not args.byte_chunks and start + size < st.st_size:
            cut = block.rfind(b"\n", 0, size) + 1
            if 0 < cut < size:
                size = cut
                text = block[:size].decode("utf-8", errors="replace")
                pending = 0
        stop = start + size
        more = stop + pending < st.st_size
        midline = bool(size and block[size-1] != 10 and stop < st.st_size)
        state = dict(format=FORMAT, source=str(path), identity=identity, offset=stop,
                     anchor=anchor(stream, stop))
        if os.fstat(stream.fileno()).st_size < stop:
            raise ValueError("log truncated during read; retry")
    header = dict(event=event, start=start, end=stop, pending=pending,
                  more=more, midline=midline, continuation=continuation, peek=args.peek)
    if args.raw:
        sys.stdout.buffer.write(block[:stop-start])
    else:
        sys.stdout.buffer.write((json.dumps(header, separators=(",", ":")) + "\n" + text).encode("utf-8"))
    sys.stdout.buffer.flush()
    if not args.peek and old != state:
        save_json(pos, state, replace=old is not None)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
