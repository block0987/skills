# Executable contracts

Run from the project root with Python 3.11+. Set `S` to this skill's absolute `scripts` directory. Only run trusted targets and contracts in a disposable environment with test data. The runner never rewrites the subject. Its fresh processes are not a sandbox. Code under test can still access files and services.

## Minimal example

Suppose the source requirements say that negative units are rejected, orders below ten pay full price, and orders of ten or more get two free. The Python subject exports `fee(n)` and represents rejection as `None`. Author the following `contract.py` in scratch space, replacing the example with the actual source clauses.

```python
from spec_models import choose

RULES = {"R1": "spec §1 negative", "R2": "spec §2 standard", "R3": "spec §3 bulk"}

def examples():
    return [(-1, None), (1, 1), (11, 9)]

def cases():
    return [0, 9, 10]

def generate(rng):
    return rng.randint(-10000, 10000)

def expect(n):
    return choose([("R1", n < 0, None),
                   ("R2", 0 <= n < 10, n),
                   ("R3", n >= 10, n - 2)])

def observe(subject, n):
    return subject.fee(n)
```

```sh
python3 "$S/verify.py" price.py contract.py --spec SPEC.md --seed 71 --mutate fee --report run.json
```

Inspect `run.json` locally. Remove the exact boundary 10 in a temporary contract and use `--samples 0`. A change from inclusive to exclusive at ten should survive. Restore the boundary and confirm the change is detected. Use this pattern with real thresholds.

## Independent acceptance data

When a requirements inventory and acceptance examples already exist, normalize the in-scope subset separately from the contract. Preserve source IDs and expected values. Pass `--acceptance approved.json` alongside `--spec SPEC.md`. The JSON uses this shape.

```json
{
  "rules": ["R1", "R2", "R3"],
  "examples": [
    {"rules": ["R1"], "case": -1, "expected": null},
    {"rules": ["R2"], "case": 9, "expected": 9},
    {"rules": ["R3"], "case": 10, "expected": 8}
  ]
}
```

The runner checks exact ID sets, rule applicability and typed expected values before running the target on those cases. An unmodeled ID, contradictory example or missing exercise blocks success. Never populate this file from observed output. For requirements in prose, check the transcription against the original clauses. If there is no independent inventory, disclose that coverage is relative to the contract.

## Interface

- `RULES` maps every in-scope ID to its source and intent. Reconcile this list with the original document. `--spec FILE` fingerprints a source for attribution. It cannot interpret prose or detect omitted clauses.
- Supply `examples()` as (input, expected) pairs from acceptance examples or independently calculated anchors. A disagreement with the model stops the run before testing the implementation.\n- Supply `cases()` for fixed examples, finite products or action lists and/or `generate(rng)` for biased random draws. Cover zero, edges, invalid data and rare combinations deliberately. The default is 200 draws if a generator exists. Change `--seed` for a second independent run. Duplicate inputs count once. The hard `--max-cases` cap includes duplicates and replay.
- `expect(x)` returns `(id, expected)` or `([ids], expected)` from the independent specification. `choose(rows)` rejects holes and simultaneous matches. Only use `priority=True` for explicit first-match semantics. Include one ID per decision branch to expose masking. Missing IDs mean unexercised within this run. Prove unreachability separately.
- `observe(subject, x)` returns the corresponding actual value. Use JSON primitives, lists and string-keyed objects. Types are significant. Normalize dates and units explicitly. For a property, compare a map of expected booleans with predicates evaluated on real outputs. Include concrete examples to rule out constant implementations. Capture documented exceptions as structured outcomes. Unexpected exceptions are errors.
- Each observation must call the supplied module. The module loads in memory with its directory on the import path. Use project-native tooling for package-relative imports, asynchronous workers, C extensions and complex builds. With `--external`, the subject is the target path. Call the actual artifact using an argument vector and a deadline. Check exit status and parse output. Apply the project's own mutation tool separately.
- For structured inputs, define `shrink(x)` yielding simpler domain-valid candidates. Default reduction shortens lists and strings and moves integers toward zero. A reduced witness must retain the applicable IDs and reproduce in a fresh process. Keep fixtures independent across calls. A reduction is local, never guaranteed minimal.
- A model error or missing rule blocks a positive verdict. The plan is regenerated for stability. Every mutant runs against the same frozen cases and expectations after two successful baselines. `--mutate function` or `--mutate Class.method` edits one Python AST site at a time. Operators include boundaries and equality, arithmetic, boolean changes, omitted conditions and skipped branches. This measures the adapter's detection ability. It does not mutate dependencies or assess unrelated project tests.
- The default `--limit 24` bounds mutation work. Increase to the reported candidate count to finish the selected function if practical. `--timeout 10` is per worker. The line trace identifies candidate lines never executed. An executed line alone cannot establish that every expression ran. Use an independent witness to distinguish unexecuted short circuits from equivalent edits.
- `--report FILE` creates a new JSON file containing hashes, per-rule counts, a representative input and expectation per exercised rule, and witnesses for discrepancies and detected mutants. Counts describe the generated plan. A failing run stops at its first discrepancy. Keep sensitive inputs local. For a baseline mismatch run the same command with `--replay run.json` and a fresh report path after repair. Replay adds the previous input first and recomputes expectations from the current model. Verify any source or contract change independently.

| Exit | Interpretation |
|---|---|
| 0 | Checks passed for the declared inputs and all requested mutation sites |
| 1 | Reproducible mismatch or mutants requiring review |
| 2 | Incomplete evidence, unstable run, model gap or tool error |

Only reproducible differences in observable results count as kills. Review the JSON for details if CLI output is capped. Keep a reviewed equivalent mutant in the raw totals and explain the equivalence outside the report.
