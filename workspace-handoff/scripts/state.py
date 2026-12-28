"""Check for concurrent edits and publish checkpoints atomically."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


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
