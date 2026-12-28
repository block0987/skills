#!/usr/bin/env python3
"""Write an immutable task handoff or compare it against a relocated workspace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

FORMAT = "task-checkpoint/1"


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        initial = os.fstat(stream.fileno())
        while block := stream.read(1024 * 1024):
            digest.update(block)
        final = path.stat()
    if (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
            final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns):
        raise ValueError(f"file changed while reading: {path}")
    return [final.st_size, digest.hexdigest()]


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


def local(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"use a relative path under the root: {name!r}")
    parent = root
    for part in path.parts:
        parent = parent / part
        if parent.is_symlink():
            raise ValueError(f"symlink in tracked path: {name!r}")
    if not parent.is_file():
        raise ValueError(f"not a regular file: {name!r}")
    return parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("save", "resume"))
    p.add_argument("checkpoint", type=Path)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--goal")
    p.add_argument("--next", dest="step")
    p.add_argument("--note", default="")
    p.add_argument("--input", action="append", default=[])
    p.add_argument("--output", action="append", default=[])
    p.add_argument("--limit", type=int, default=12, help="number of changed or tracked paths to show")
    p.add_argument("--drift-only", action="store_true", help="omit verified paths on resume")
    args = p.parse_args()
    root = args.root.resolve(strict=True)
    if not root.is_dir() or args.limit < 1:
        p.error("use a directory root and a positive limit")
    if args.action == "save":
        if args.drift_only:
            p.error("--drift-only is for resume")
        if not args.goal or not args.step:
            p.error("save requires --goal and --next")
        if any(len(s) > 1000 for s in [args.goal, args.step, args.note]):
            p.error("limit each field to 1000 characters")
        data = {"format": FORMAT, "goal": args.goal, "next": args.step, "note": args.note, "files": {}}
        for role, names in (("input", args.input), ("output", args.output)):
            for value in names:
                path = local(root, value)
                key = path.relative_to(root).as_posix()
                if key in data["files"]:
                    p.error(f"duplicate file: {key}")
                data["files"][key] = [role, *fingerprint(path)]
        save_json(args.checkpoint, data)
        print(f"saved files={len(data['files'])} checkpoint={args.checkpoint}")
        return
    if args.input or args.output or args.goal or args.step or args.note:
        p.error("supply handoff fields with save only")
    data = json.loads(args.checkpoint.read_text("utf-8"))
    if (not isinstance(data, dict) or data.get("format") != FORMAT
            or not isinstance(data.get("files"), dict)
            or not all(isinstance(data.get(k), str) and len(data[k]) <= 1000
                       for k in ("goal", "next", "note"))):
        raise ValueError("invalid checkpoint")
    errors, good = [], []
    for name, record in data["files"].items():
        if not isinstance(record, list) or len(record) != 3 or record[0] not in ("input", "output"):
            raise ValueError("malformed checkpoint record")
        try:
            state = "ok" if fingerprint(local(root, name)) == record[1:] else "changed"
        except (ValueError, OSError):
            state = "missing-or-unreadable"
        (good if state == "ok" else errors).append([state, record[0], name])
    out = {key: data[key] for key in ("goal", "next", "note") if data[key]}
    out.update(verified=len(good), drift=len(errors), files=(errors if args.drift_only else errors + good)[:args.limit])
    sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    return 3 if errors else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
