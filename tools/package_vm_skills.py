#!/usr/bin/env python3
"""Build one offline import ZIP per VM skill. Use a new destination directory."""
import argparse
import io
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VM_SKILLS = (
    "extract-webpage", "lease-queue", "memory-search", "office-slice",
    "pack-artifacts", "read-delta", "select-archive", "task-checkpoint",
    "timebox-run", "vm-budget", "workspace-delta",
)


def archive(name):
    root = ROOT / name
    files = [root / "SKILL.md", *sorted((root/"scripts").glob("*.py"))]
    if len(files) != 2:
        raise ValueError(f"{name}: expected one standalone Python script")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for path in files:
            if not path.is_file() or path.is_symlink():
                raise ValueError(f"expected a regular file: {path}")
            info = zipfile.ZipInfo(path.relative_to(root).as_posix())
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100755 if path.suffix == ".py" else 0o100644) << 16
            z.writestr(info, path.read_bytes())
    with zipfile.ZipFile(buf) as z:
        if z.testzip() is not None:
            raise ValueError(f"{name}: failed CRC check")
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory for individual ZIPs")
    parser.add_argument("--only", choices=VM_SKILLS, action="append", help="repeat to select a subset")
    args = parser.parse_args()
    packages = {name: archive(name) for name in dict.fromkeys(args.only or VM_SKILLS)}
    args.destination.mkdir()
    for name, payload in packages.items():
        target = args.destination / (name + ".zip")
        with target.open("xb") as f:
            f.write(payload)
        print(target)


if __name__ == "__main__":
    main()
