"""Resolve paths and patches for one Git comparison."""
import os
import re
import subprocess


def add_git_options(p):
    p.add_argument("--base", help="compare against this local revision or merge base A...B")
    p.add_argument("--staged", action="store_true", help="inspect the index")
    p.add_argument("paths", nargs="*", help="optional pathspecs from the repository root")


def git(*args, probe=False):
    result = subprocess.run(["git", "--no-pager", "--no-optional-locks", *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        if probe:
            return None
        raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "git failed")
    return result.stdout


def changes(args, context):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("run from the Git worktree root")
    if args.base and args.base.startswith("-"):
        raise ValueError("invalid revision")
    flags = ["--cached"] if args.staged else []
    if args.base:
        flags.append(args.base)
    elif not args.staged:
        if git("rev-parse", "--verify", "HEAD", probe=True) is None:
            raise ValueError("unborn branch: use --staged to inspect the index")
        flags.append("HEAD")
    raw = git("diff", "--raw", "-z", "--patch", "--no-color", "--no-ext-diff",
              "--no-textconv", "--no-relative", "--find-renames", "--submodule=short",
              "--inter-hunk-context=0", "--output-indicator-new=+", "--output-indicator-old=-",
              f"-U{context}", *flags, "--", *args.paths)
    if not raw:
        return []
    meta, boundary, patch = raw.partition(b"\0\0")
    if not boundary:
        raise ValueError("unexpected Git output; check for unresolved conflicts")
    fields = iter(meta.split(b"\0"))
    rows = []
    for header in fields:
        status = header.split()[-1].decode("ascii")
        old = next(fields, None)
        new = next(fields, None) if status[0] in "RC" else old
        if not old or not new or header.startswith(b"::") or status == "U":
            raise ValueError("unmerged paths; resolve conflicts before summarizing")
        rows.append((status, os.fsdecode(old), os.fsdecode(new)))
    patches = re.split(rb"(?m)^diff --git ", patch)[1:]
    if len(patches) != len(rows):
        raise ValueError("unsupported patch layout; inspect git diff for type changes or conflicts")
    return [(*row, part) for row, part in zip(rows, patches)]
