#!/usr/bin/env python3
"""Group JUnit XML failures from one or more shards and compare test identities."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def options(parser):
    parser.add_argument("--budget", type=int, default=3200,
                        help="maximum output characters including footer (min 128)")
    parser.add_argument("--offset", type=int, default=0, help="resume at this character")
    args = parser.parse_args()
    if args.budget < 128 or args.offset < 0:
        parser.error("use --budget >= 128 and --offset >= 0")
    return args


def emit(args, lines):
    """Page a deterministic stream. Stop pulling rows once this page is full."""
    buf, skip, room = [], args.offset, args.budget
    for line in lines:
        line = str(line) + "\n"
        if not line.isascii():
            line = line.encode("utf-8", "backslashreplace").decode("utf-8")
        if skip >= len(line):
            skip -= len(line)
            continue
        line, skip = line[skip:], 0
        buf.append(line[:room])
        room -= len(line)
        if room < 0:
            break
    page = "".join(buf)
    if room < 0:
        stop = args.budget - 44
        boundary = page.rfind("\n", stop // 2, stop)
        stop = boundary + 1 if boundary >= 0 else stop
        page = page[:stop] + f"\n[more: --offset {args.offset + stop}]\n"
    sys.stdout.buffer.write(page.encode("utf-8"))


def local(elem):
    return elem.tag.rpartition("}")[2]


def read(files):
    cases = defaultdict(list)
    for file in files:
        suites, valid = [], False
        for event, elem in ET.iterparse(file, events=("start", "end")):
            tag = local(elem)
            if event == "start":
                if tag == "testsuite":
                    suites.append(elem.get("name", ""))
                if tag in {"testsuite", "testsuites", "testcase"}:
                    valid = True
                continue
            if tag == "testsuite":
                suites.pop()
                elem.clear()
            if tag != "testcase":
                continue
            if not elem.get("name"):
                raise ValueError(f"unnamed test in {file}")
            owner = elem.get("classname") or elem.get("file") or "/".join(suites)
            key = (owner, elem.get("name"))
            errors = [e for e in elem if local(e) in {"failure", "error"}]
            if errors:
                for e in errors:
                    detail = "".join(e.itertext()).strip()
                    msg = (e.get("message") or "").strip() or detail or "(no message)"
                    cases[key].append(("fail", (local(e), e.get("type", ""), msg),
                                       str(file), detail))
            else:
                skipped = any(local(e) == "skipped" for e in elem)
                cases[key].append(("skip" if skipped else "pass", None, str(file), ""))
            elem.clear()
        if not valid:
            raise ValueError(f"not JUnit XML: {file}")
    return cases


def state(records):
    states = {r[0] for r in records}
    if "fail" in states:
        return "mixed" if "pass" in states else "fail"
    return "pass" if "pass" in states else "skip"


def label(case):
    return "::".join(part for part in case if part)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports", nargs="+", type=Path)
    p.add_argument("--before", type=Path, action="append", help="baseline XML; repeat for shards")
    p.add_argument("--show", type=int, help="expand one failure group, starting at 1")
    p.add_argument("--regressions", action="store_true", help="focus on previously passing tests")
    args = options(p)
    if args.regressions and not args.before:
        p.error("--regressions requires --before")
    now, old = read(args.reports), read(args.before or [])
    states = {key: state(rows) for key, rows in now.items()}
    prior = {key: state(rows) for key, rows in old.items()}
    counts = Counter(states.values())
    out = [f"tests={len(now)} " + " ".join(f"{s}={counts[s]}" for s in
           ("pass", "skip", "fail", "mixed"))]
    failing = {"fail", "mixed"}
    groups = defaultdict(dict)
    changes = {}
    for key, rows in now.items():
        if states[key] in failing:
            changes[key] = {"pass": "regressed", "skip": "was-skipped",
                            "fail": "persistent", "mixed": "was-mixed"}.get(prior.get(key), "new")
            if args.regressions and prior.get(key) != "pass":
                continue
            for status, signature, path, detail in rows:
                if status == "fail":
                    groups[signature].setdefault(key, (path, detail))
    if args.before:
        recovered = sorted(k for k, v in prior.items() if v in failing and states.get(k) == "pass")
        unknown = sorted(k for k, v in prior.items() if v in failing and states.get(k) in (None, "skip"))
        stat = Counter(changes.values())
        out.append(" ".join(f"{kind}={stat[kind]}" for kind in (
            "regressed", "new", "persistent", "was-skipped", "was-mixed")) +
            f" recovered={len(recovered)} absent-or-skipped={len(unknown)}")
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    if args.show is not None and not 1 <= args.show <= len(order):
        p.error("unknown group number")
    for i, sig in enumerate(order, 1):
        if args.show and args.show != i:
            continue
        kind, typ, msg = sig
        keys = sorted(groups[sig])
        text = " ".join(msg.split())
        if not args.show and len(text) > 180:
            text = text[:179] + "…"
        out.append(f"#{i} x{len(keys)} {kind} {typ} {text}")
        if args.show:
            path, body = groups[sig][keys[0]]
            out.append(f"sample: {path} {label(keys[0])}\n{body}")
        for key in (keys if args.show else keys[:2]):
            status = changes[key] if args.before else states[key]
            if args.before and states[key] == "mixed":
                status += "/mixed"
            out.append(f"  {status} {label(key)}")
    if args.before and not args.show and not args.regressions:
        out.extend(f"recovered {label(k)}" for k in recovered)
        out.extend(f"absent-or-skipped {label(k)}" for k in unknown)
    emit(args, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (OSError, ValueError, OverflowError, RecursionError, ET.ParseError) as exc:
        sys.exit(f"error: {str(exc)[:450]}")
