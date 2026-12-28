#!/usr/bin/env python3
"""Check a trusted local target against an independently written executable specification."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from mutants import edits


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def dump(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True)


def job(folder, cfg, phase, **extra):
    request = folder / "request.json"
    response = folder / "response.json"
    response.unlink(missing_ok=True)
    request.write_text(dump(dict(cfg, phase=phase, **extra)), encoding="ascii")
    cmd = [sys.executable, "-B", "-E", "-s", str(Path(__file__).with_name("campaign.py").resolve()), str(folder)]
    kwargs = {"start_new_session": True} if os.name == "posix" else {}
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, **kwargs) as proc:
        try:
            code = proc.wait(timeout=cfg["timeout"])
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            try:
                if os.name == "posix":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
            except ProcessLookupError:
                pass
            if isinstance(exc, KeyboardInterrupt):
                raise
            return {"status": "timeout", "phase": phase}
    if code or not response.is_file():
        return {"status": "error", "error": f"{phase} worker exit={code}, missing valid response"}
    return json.loads(response.read_text(encoding="ascii"))


def confirmed(folder, cfg, result, site=None):
    if result["status"] != "mismatch":
        return result
    witness = result["counterexample"]
    check = job(folder, cfg, "confirm", case=witness, site=site)
    if check["status"] != "mismatch" or dump(witness) != dump(check["counterexample"]):
        return {"status": "unstable", "first": result, "replay": check}
    return result


def campaign(args, folder, cfg):
    plan = job(folder, cfg, "plan")
    if plan["status"] != "ready":
        return plan
    if dump(job(folder, cfg, "plan")) != dump(plan):
        return {"status": "unstable", "error": "case generation or specification changed on replay"}
    cfg["plan_sha256"] = plan["plan_sha256"]
    first = job(folder, cfg, "run")
    if first["status"] != "passed":
        return {**plan, **confirmed(folder, cfg, first)}
    second = job(folder, cfg, "run")
    if second != first:
        return {**plan, "status": "unstable", "error": "baseline changed on replay", "second": second}
    missing = [k for k, n in plan["hits"].items() if not n]
    result = {**plan, "status": "gaps" if missing else "passed", "missing": missing}
    if missing or not cfg["mutate"]:
        return result

    sites = [dict(info, id=i) for i, (info, _) in enumerate(
        edits(ast.parse(Path(cfg["target"]).read_bytes()), cfg["mutate"]), 1)]
    if not sites:
        return {**result, "status": "no_sites", "error": "no supported mutation sites in scope"}
    rows = []
    for site in sites[:args.limit]:
        trial = job(folder, cfg, "run", site=site)
        outcome = confirmed(folder, cfg, trial, site)
        status = outcome["status"]
        if status == "passed":
            status = "survived" if site["line"] in first["lines"] else "uncovered"
            outcome = {}
        elif status == "mismatch":
            status = "killed"
        rows.append({**site, **outcome, "status": status})
    counts = Counter(m["status"] for m in rows)
    omitted = len(sites)-len(rows)
    result.update(mutants=rows, counts=dict(counts), candidates=len(sites), omitted=omitted)
    if omitted or set(counts) - {"killed", "survived", "uncovered"}:
        result["status"] = "incomplete"
    elif counts["survived"] or counts["uncovered"]:
        result["status"] = "review"
    return result


def summary(report):
    prefix = f"status={report['status']} seed={report['seed']}"
    if "hits" in report:
        hits = report["hits"]
        prefix += (f" unique={report['cases']} model-rules={sum(bool(v) for v in hits.values())}/{len(hits)}"
                   f" draws={report['draws']}")
    yield prefix
    if report.get("missing"):
        yield "unexercised=" + ", ".join(report["missing"])
    if "error" in report:
        yield report["error"]
    for key in ("counterexample", "case", "reference", "model", "missing_ids", "unexpected_ids"):
        if key in report:
            yield f"{key}={json.dumps(report[key], ensure_ascii=False)}"
    if "mutants" in report:
        yield (f"mutants={report['candidates']} omitted={report['omitted']} " +
               " ".join(f"{k}={v}" for k,v in sorted(report["counts"].items())))
        for m in report["mutants"]:
            if m["status"] != "killed":
                yield f"#{m['id']} L{m['line']}:{m['column']} {m['edit']} {m['status']} {m.get('error','')}".rstrip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", type=Path, help="Python module, or artifact path with --external")
    p.add_argument("contract", type=Path, help="trusted Python contract defining RULES, expect and observe")
    p.add_argument("--spec", type=Path, help="record the authoritative source file's SHA-256")
    p.add_argument("--acceptance", type=Path, help="independent JSON requirement IDs and acceptance examples")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--samples", type=int, default=200, help="random draws when generate(rng) is defined")
    p.add_argument("--max-cases", type=int, default=10000, help="hard draw limit, including fixed cases")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--mutate", metavar="FUNCTION", help="apply first-order edits to function or Class.method")
    mode.add_argument("--external", action="store_true", help="pass target Path to observe for native adapters")
    p.add_argument("--limit", type=int, default=24, help="maximum mutation sites to run")
    p.add_argument("--timeout", type=float, default=10, help="per worker deadline in seconds")
    p.add_argument("--report", type=Path, help="new JSON file with per-rule and mutant evidence")
    p.add_argument("--replay", type=Path, help="include the counterexample from a previous mismatch report first")
    p.add_argument("--budget", type=int, default=1600, help="maximum summary characters")
    a = p.parse_args()
    if min(a.max_cases, a.limit) < 1 or a.samples < 0 or not 0 < a.timeout < math.inf or a.budget < 160:
        p.error("use positive limits, nonnegative samples and a budget of at least 160")
    if a.mutate is not None and not all(part.isidentifier() for part in a.mutate.split(".")):
        p.error("specify a function or Class.method")
    if a.report and a.report.exists():
        p.error("choose a new report file")
    if a.target.resolve() == a.contract.resolve():
        p.error("use a separate contract")
    cfg = {k: getattr(a,k) for k in ("seed","samples","max_cases","mutate","timeout","external")}
    for name in ("target", "contract", "spec", "acceptance"):
        path = getattr(a,name)
        if path:
            cfg[name] = str(path.resolve(strict=True))
            cfg[name+"_sha256"] = digest(path)
    if a.replay:
        prev = json.loads(a.replay.read_text("utf-8"))
        if not isinstance(prev, dict) or prev.get("status") != "mismatch":
            p.error("--replay requires a mismatch report")
        cfg["replay"] = prev["counterexample"]["case"]
    with TemporaryDirectory(prefix="spec-") as name:
        result = campaign(a, Path(name), cfg)
    for key in ("target", "contract", "spec", "acceptance"):
        if key in cfg and digest(Path(cfg[key])) != cfg[key+"_sha256"]:
            result.update(status="unstable", error=f"{key} changed during run")
    report = {**cfg, **result}
    if a.report:
        with a.report.open("x",encoding="utf-8") as out:
            out.write(dump(report)+"\n")
    text = "\n".join(summary(report))
    if len(text) > a.budget-1:
        text = text[:a.budget-40] + "\n[truncated, use --report]"
    print(text)
    return {"passed": 0, "mismatch": 1, "review": 1}.get(report["status"], 2)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, SyntaxError, AttributeError, RecursionError) as exc:
        print(f"invalid input: {str(exc)[:400]}", file=sys.stderr)
        sys.exit(2)
