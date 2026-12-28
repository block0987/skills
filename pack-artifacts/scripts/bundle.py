#!/usr/bin/env python3
"""Create or verify a deterministic data-only ZIP from explicit regular files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unicodedata
import zipfile

MANIFEST = "MANIFEST.json"
LIMIT = 4 * 1024 * 1024


def portable(name):
    """Reject names that can be reinterpreted on a different OS."""
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    reserved.update(prefix + str(i) for i in range(1, 10) for prefix in ("COM", "LPT"))
    parts = name.split("/")
    if (not name or len(parts) > 128 or any(ch in '\\:*?"<>|' or not ch.isprintable() for ch in name)
            or any(not part or part.endswith((" ", "."))
                   or part.split(".")[0].rstrip().upper() in reserved for part in parts)):
        raise ValueError(f"nonportable member name: {name!r}")
    return tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)


def check_names(names):
    keys = set()
    parents = set()
    for name in names:
        key = portable(name)
        if key in keys or key in parents or any(key[:i] in keys for i in range(1, len(key))):
            raise ValueError(f"duplicate or conflicting path: {name!r}")
        keys.add(key)
        parents.update(key[:i] for i in range(1, len(key)))


def member(name):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def consume(stream, remaining, sink=None):
    digest = hashlib.sha256()
    size = 0
    while data := stream.read(1024 * 1024):
        size += len(data)
        if size > remaining:
            raise ValueError("data exceeds size cap")
        if sink is not None:
            sink.write(data)
        digest.update(data)
    return {"bytes": size, "sha256": digest.hexdigest()}


def verify(path, cap):
    with zipfile.ZipFile(path) as z:
        check_names([info.orig_filename for info in z.infolist()])
        if MANIFEST not in z.namelist() or z.getinfo(MANIFEST).file_size > LIMIT:
            raise ValueError("missing or oversized manifest")
        if any(stat.S_IFMT(i.external_attr >> 16) not in (0, stat.S_IFREG) or i.flag_bits & 1
               or i.orig_filename != i.filename for i in z.infolist()):
            raise ValueError("expected unencrypted regular files")
        record = json.loads(z.read(MANIFEST))
        if (not isinstance(record, dict) or record.get("format") != "pack-artifacts/1"
                or not isinstance(record.get("files"), dict) or not record["files"]):
            raise ValueError("invalid manifest")
        files = record["files"]
        if set(z.namelist()) - {MANIFEST} != set(files):
            raise ValueError("unexpected or missing files")
        size = 0
        for name, meta in files.items():
            with z.open(name) as f:
                actual = consume(f, cap-size)
            if meta != actual:
                raise ValueError(f"manifest mismatch: {name!r}")
            size += actual["bytes"]
    return len(files), size


def create(args, cap):
    root = args.root.resolve(strict=True)
    chosen = {}
    for arg in args.files:
        if arg.is_absolute() or not arg.parts or ".." in arg.parts:
            raise ValueError(f"expected a relative file: {arg}")
        f = root
        for part in arg.parts:
            f = f / part
            if f.is_symlink():
                raise ValueError(f"symlink in path: {arg}")
        if not f.is_file() or arg.as_posix() in chosen:
            raise ValueError(f"not a regular file or duplicate: {arg}")
        chosen[arg.as_posix()] = f
    check_names([MANIFEST, *chosen])
    if args.zip.exists() or args.zip.is_symlink():
        raise ValueError("output already exists")
    if sum(p.stat().st_size for p in chosen.values()) > cap:
        raise ValueError("selection exceeds size cap")
    with tempfile.TemporaryDirectory(dir=args.zip.parent) as tmp:
        draft = Path(tmp) / "bundle.zip"
        data = {}
        size = 0
        with zipfile.ZipFile(draft, "x") as z:
            for name, f in sorted(chosen.items()):
                with f.open("rb") as src, z.open(member(name), "w", force_zip64=True) as dest:
                    before = os.fstat(src.fileno())
                    data[name] = consume(src, cap-size, dest)
                    after = os.fstat(src.fileno())
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError(f"file changed while reading: {name!r}")
                size += data[name]["bytes"]
            record = {"format": "pack-artifacts/1", "files": data}
            z.writestr(member(MANIFEST), json.dumps(record, ensure_ascii=False, sort_keys=True,
                                                     separators=(",", ":")).encode("utf-8"))
        checked = verify(draft, cap)
        os.link(draft, args.zip)
        return checked


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("create", "verify"))
    p.add_argument("zip", type=Path)
    p.add_argument("files", nargs="*", type=Path)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--max-mib", type=int, default=512)
    p.add_argument("--files-from", type=Path, help="UTF-8 list of relative paths, one per line")
    args = p.parse_intermixed_args()
    if args.files_from:
        if args.action != "create":
            p.error("--files-from requires create")
        paths = args.files_from.read_text("utf-8-sig").splitlines()
        args.files.extend(Path(item) for item in paths if item)
    if args.max_mib < 1 or (args.action == "create") != bool(args.files):
        p.error("specify files for create only, and use a positive size limit")
    cap = args.max_mib * 1024**2
    count, size = create(args, cap) if args.action == "create" else verify(args.zip, cap)
    print(f"verified files={count} bytes={size} archive={args.zip}")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError, zipfile.BadZipFile, RuntimeError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
