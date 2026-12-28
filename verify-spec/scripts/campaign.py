"""Internal worker. Evaluate a frozen plan against the original or a single mutant."""
import ast
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from random import Random
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutants import edits


def encode(value):
    """Keep JSON comparisons type-sensitive, even for nested booleans and integers."""
    validate(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def validate(value):
    if type(value) is list:
        for item in value:
            validate(item)
    elif type(value) is dict:
        for k, item in value.items():
            if type(k) is not str:
                raise TypeError("use string object keys")
            validate(item)
    elif value is not None and type(value) not in (str, bool, int, float):
        raise TypeError(f"normalize {type(value).__name__} to JSON in the contract")


def load(path, alias, cfg, site=None):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != cfg[alias + "_sha256"]:
        raise ValueError(f"{alias} changed during run")
    spec = importlib.util.spec_from_file_location("_verify_" + alias, path)
    if spec is None:
        raise ValueError(f"{alias} must be Python source. Use --external for a non-Python target")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    tree = ast.parse(raw, filename=str(path))
    if site:
        choices = list(edits(tree, cfg["mutate"]))
        info, change = choices[site["id"]-1]
        if dict(info, id=site["id"]) != site:
            raise ValueError("mutant site changed")
        change()
    exec(compile(tree, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key in acceptance data")
    return obj


def inputs(contract, cfg, examples):
    if "replay" in cfg:
        yield "replay", cfg["replay"], None, None
    for record in examples:
        if not isinstance(record, dict) or set(record) != {"case", "expected", "rules"}:
            raise ValueError("each acceptance example needs case, expected and rules")
        ids = record["rules"]
        if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
            raise ValueError("each acceptance example needs distinct applicable requirement IDs")
        yield "acceptance", record["case"], record["expected"], ids
    if hasattr(contract, "examples"):
        for x, reference in contract.examples():
            yield "example", x, reference, None
    if hasattr(contract, "cases"):
        for x in contract.cases():
            yield "fixed", x, None, None
    if hasattr(contract, "generate"):
        rng = Random(cfg["seed"])
        for _ in range(cfg["samples"]):
            yield "random", contract.generate(rng), None, None


def predict(contract, case):
    ids, expected = contract.expect(deepcopy(case))
    if isinstance(ids, str):
        ids = [ids]
    if not isinstance(ids, (list, tuple)) or not ids or len(set(ids)) != len(ids):
        raise ValueError("expect() must identify distinct applicable requirements")
    for rid in ids:
        if rid not in contract.RULES:
            raise ValueError(f"undeclared requirement {rid!r}")
    encode(expected)
    return list(ids), deepcopy(expected)


def plan(contract, cfg):
    rules = contract.RULES
    if not isinstance(rules, dict) or not rules or not all(
            type(x) is str and x.strip() for pair in rules.items() for x in pair):
        raise ValueError("RULES must map requirement IDs to nonempty source descriptions")
    examples = []
    if "acceptance" in cfg:
        raw = Path(cfg["acceptance"]).read_bytes()
        if sha256(raw).hexdigest() != cfg["acceptance_sha256"]:
            raise ValueError("acceptance data changed during run")
        document = json.loads(raw, object_pairs_hook=unique_keys)
        if not isinstance(document, dict) or set(document) != {"rules", "examples"}:
            raise ValueError("acceptance data needs rules and examples")
        ids, examples = document["rules"], document["examples"]
        if (not isinstance(ids, list) or not all(isinstance(x,str) and x.strip() for x in ids)
                or not ids or len(set(ids)) != len(ids) or not isinstance(examples,list) or not examples):
            raise ValueError("expected distinct requirement IDs and nonempty acceptance examples")
        if set(ids) != set(rules):
            return {"status": "model_error", "error": "requirements differ from acceptance source",
                    "missing_ids": sorted(set(ids)-set(rules)), "unexpected_ids": sorted(set(rules)-set(ids))}
    totals, hits, seen, rows = Counter(), Counter(), {}, []
    witnesses = {}
    for kind, case, reference, required in inputs(contract, cfg, examples):
        totals[kind] += 1
        if sum(totals.values()) > cfg["max_cases"]:
            raise ValueError("case limit exceeded. Reduce the domain explicitly or raise --max-cases")
        key = encode(case)
        try:
            if key in seen:
                ids, expected = seen[key]
            else:
                ids, expected = predict(contract, case)
            if required is not None and set(required) != set(ids):
                return {"status": "model_error", "case": case, "error": "wrong applicable requirements",
                        "reference": required, "model": ids}
            if kind in ("example", "acceptance") and encode(reference) != encode(expected):
                return {"status": "model_error", "rules": ids, "case": case,
                        "error": "independent example disagrees with model",
                        "reference": reference, "model": expected}
        except Exception as exc:
            return {"status": "model_error", "case": case, "error": f"{type(exc).__name__}: {exc}"}
        if key in seen:
            continue
        seen[key] = (ids, expected)
        for rid in ids:
            witnesses.setdefault(rid, len(rows))
        hits.update(ids)
        rows.append({"case": deepcopy(case), "rules": ids, "expected": expected, "kind": kind})
    if not rows:
        raise ValueError("no cases generated")
    return {"status": "ready", "rules": rules, "hits": {rid: hits[rid] for rid in rules},
            "draws": dict(totals), "rows": rows, "witnesses": witnesses}


def smaller(x):
    if type(x) is int and x:
        yield 0
        sign = 1 if x > 0 else -1
        n = abs(x)
        while n > 1:
            n //= 2
            yield x - sign*n
    if type(x) in (str, list):
        step = len(x)
        while step:
            for j in range(0, len(x), step):
                yield x[:j]+x[j+step:]
            step //= 2
        if type(x) is list:
            for j, item in enumerate(x):
                for v in smaller(item):
                    yield x[:j]+[v]+x[j+1:]
    if type(x) is dict:
        for k, item in x.items():
            for v in smaller(item):
                yield {**x, k: v}


def reduce_failure(contract, sut, row):
    """Greedy shrink within the same rule set. Preserve the original witness too."""
    shrink = getattr(contract, "shrink", smaller)
    best = row
    tried = {encode(best["case"])}
    attempts = 0
    while attempts < 100:
        for x in shrink(deepcopy(best["case"])):
            attempts += 1
            if attempts > 100:
                break
            key = encode(x)
            if key in tried:
                continue
            tried.add(key)
            try:
                ids, expected = predict(contract, x)
                if ids != row["rules"]:
                    continue
                actual = contract.observe(sut, deepcopy(x))
                if encode(actual) != encode(expected):
                    best = dict(row, case=deepcopy(x), expected=expected, actual=deepcopy(actual))
                    break
            except (TypeError, ValueError, IndexError, KeyError, AssertionError):
                continue
        else:
            break
    return best


def evaluate(contract, cfg, rows, site):
    target = Path(cfg["target"])
    sut = target if cfg["external"] else load(target, "target", cfg, site)
    lines = set()
    touched = False

    def trace(frame, event, arg):
        nonlocal touched
        if frame.f_globals is not sut.__dict__:
            return None
        if event == "line":
            touched = True
            lines.add(frame.f_lineno)
        return trace

    if not cfg["external"]:
        sys.settrace(trace)
    try:
        for i, row in enumerate(rows):
            try:
                touched = False
                actual = contract.observe(sut, deepcopy(row["case"]))
                if not cfg["external"] and not touched:
                    raise ValueError("observe() did not execute the supplied target on this input")
                if encode(actual) == encode(row["expected"]):
                    continue
            except Exception as exc:
                return {"status": "error", "index": i, "case": row["case"], "rules": row["rules"],
                        "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=4)[-1100:]}
            bad = dict(row, actual=deepcopy(actual))
            result = {"status": "mismatch", "index": i, "counterexample": bad}
            if not site and cfg["phase"] != "confirm":
                result["counterexample"] = reduce_failure(contract, sut, bad)
                if result["counterexample"] != bad:
                    result["original"] = bad
            return result
    finally:
        sys.settrace(None)
    return {"status": "passed", "lines": sorted(lines)}


def run(cfg, folder):
    contract_path = Path(cfg["contract"])
    sys.path[1:1] = [str(Path(cfg["target"]).parent), str(contract_path.parent), str(Path.cwd())]
    contract = load(contract_path, "contract", cfg)
    frozen = folder / "plan.json"
    if cfg["phase"] == "plan":
        output = plan(contract, cfg)
        if output["status"] != "ready":
            return output
        raw = encode(output).encode()
        frozen.write_bytes(raw)
        rows = output.pop("rows")
        examples = {k: rows[i] for k,i in output.pop("witnesses").items()}
        return {**output, "cases": len(rows), "witnesses": examples, "plan_sha256": sha256(raw).hexdigest()}
    raw = frozen.read_bytes()
    if sha256(raw).hexdigest() != cfg["plan_sha256"]:
        raise ValueError("case plan changed")
    rows = json.loads(raw)["rows"]
    if cfg["phase"] == "confirm":
        rows = [cfg["case"]]
    return evaluate(contract, cfg, rows, cfg.get("site"))


if __name__ == "__main__":
    root = Path(sys.argv[1])
    try:
        result = run(json.loads((root / "request.json").read_text()), root)
        response = encode(result)
    except BaseException as exc:
        response = encode({"status": "error", "error": f"{type(exc).__name__}: {exc}",
                           "trace": traceback.format_exc(limit=5)[-1300:]})
    (root / "response.json").write_text(response, encoding="utf-8")
