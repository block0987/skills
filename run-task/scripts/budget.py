#!/usr/bin/env python3
"""Estimate capacity using available local signals, without running external tools."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sys

MIB = 1024 * 1024


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def memory_available():
    for row in read(Path("/proc/meminfo")).splitlines():
        if row.startswith("MemAvailable:"):
            parts = row.split()
            if len(parts) > 1 and parts[1].isdigit():
                return int(parts[1]) * 1024
    try:
        pages = os.sysconf("SC_AVPHYS_PAGES")
        if pages > 0:
            return pages * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        pass
    return None


def group_limits(root, membership):
    """Read cgroup v2 at this level and its visible ancestors."""
    relative = next((s[3:] for s in membership.splitlines() if s.startswith("0::")), "/")
    node = root / relative.lstrip("/")
    if ".." in node.parts or not node.is_dir():
        node = root
    quotas, memory = [], []
    while True:
        pair = read(node/"cpu.max").split()
        if len(pair) == 2 and all(t.isdecimal() for t in pair) and int(pair[1]) > 0:
            quotas.append(int(pair[0]) / int(pair[1]))
        limit, used = read(node/"memory.max"), read(node/"memory.current")
        if limit.isdecimal() and used.isdecimal():
            memory.append(max(0, int(limit) - int(used)))
        if node == root:
            break
        node = node.parent
    return min(quotas, default=None), min(memory, default=None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--path", type=Path, default=Path.cwd(), help="scratch filesystem")
    p.add_argument("--ram", type=int, required=True, help="peak MiB per worker")
    p.add_argument("--scratch", type=int, default=0, help="MiB of output per worker")
    p.add_argument("--reserve", type=int, default=256, help="MiB to leave available in RAM")
    p.add_argument("--disk-reserve", type=int, default=64)
    p.add_argument("--cap", type=int, default=4, help="maximum workers")
    p.add_argument("--need", nargs="+", default=[], help="executables to locate on PATH")
    p.add_argument("--brief", action="store_true", help="show worker count, bottlenecks and missing programs")
    args = p.parse_args()
    if min(args.ram, args.cap) < 1 or min(args.reserve, args.scratch, args.disk_reserve) < 0:
        p.error("use positive RAM and cap, nonnegative reservations")
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count() or 1
    quota, headroom = group_limits(Path("/sys/fs/cgroup"), read(Path("/proc/self/cgroup")))
    cpu = min(cpus, quota) if quota is not None else cpus
    mem = min((v for v in (headroom, memory_available()) if v is not None), default=None)
    path = args.path.resolve(strict=True)
    usage = shutil.disk_usage(path)
    disk = usage.free // MIB
    usable_disk = max(0, disk - args.disk_reserve)
    usable_ram = None if mem is None else max(0, mem // MIB - args.reserve)
    bounds = {"cap": args.cap, "cpu": max(1, math.floor(cpu))}
    if usable_ram is not None:
        bounds["ram"] = usable_ram // args.ram
    if args.scratch:
        bounds["disk"] = usable_disk // args.scratch
    workers = min(bounds.values())
    result = {
        "workers": workers, "worker_limits": bounds,
        "cpu_slots": cpu, "cgroup_v2_cpu_quota": quota,
        "available_mib": None if mem is None else mem // MIB,
        "cgroup_v2_headroom_mib": None if headroom is None else headroom // MIB,
        "limiting_factors": [name for name, limit in bounds.items() if limit == workers],
        "usable_ram_mib": usable_ram, "reserve_mib": args.reserve, "worker_ram_mib": args.ram,
        "scratch_path": str(path), "scratch_total_mib": usage.total // MIB,
        "scratch_free_mib": disk, "usable_scratch_mib": usable_disk,
        "disk_reserve_mib": args.disk_reserve, "worker_scratch_mib": args.scratch,
        "missing_tools": [name for name in args.need if shutil.which(name) is None],
    }
    if args.brief:
        result = {k: result[k] for k in ("workers", "limiting_factors", "missing_tools")}
        if mem is None:
            result["ram_unknown"] = True
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
