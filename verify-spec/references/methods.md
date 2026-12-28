# Choosing evidence

Use the smallest check that can refute the stated requirement. Start from an independent source example for each important outcome. Preserve missing requirements as gaps even if implementation tests pass.

| Obligation | Check | Evidence to retain |
|---|---|---|
| Conditional decisions | Enumerate small domains. For larger constraints use a solver such as Z3. | A witness for every reachable branch plus any counterexample to completeness or priority |
| Arithmetic or conversions | Compare to exact integer units or an independent rational reference. Test rounding ties from both sides. | Concrete discrepancy and rounding policy |
| Lifecycle or concurrency | Enumerate small operation traces or use a state machine. Use Quint or TLA+ for schedules beyond the test harness. | Initial state, shortest known failing sequence and observed states after each step |
| Data relationships | Enumerate small graphs or use Alloy with explicit scopes. Exercise the real persistence layer. | Violating instance, actual transaction outcome and post-state |
| Universal guarantee | Use an existing Lean, Dafny or equivalent proof toolchain. Inspect assumptions, admitted claims and numeric semantics. | Checked theorem, tool output and argument connecting model and actual code |

## Generated tests

Prefer maintained project tools, for example Hypothesis with pytest, fast-check with the JS suite, jqwik on the JVM or proptest in Rust. Choose valid generators by construction and separate invalid inputs. Classify generated cases by branch. Check the distribution and rejected draws. Run fixed regressions before randomized exploration. Keep examples, reported seed and replay path. Exercise a second seed after repair.

For transformations, compare to a simple slow oracle on small inputs. On larger inputs test a relation derived from the source, such as invariance under reordering where order is immaterial. Pair round trips with independently known encodings. Two mutually wrong implementations can round-trip.

For stateful checks using the local runner, implement `cases()` with `yield from traces(["open", "commit", "cancel"], 4)` from `spec_models`. This enumerates 121 traces including the empty one. Start both model and subject from fresh state for each trace. In `expect`, return the applicable IDs and the entire sequence of outcomes plus observable state. In `observe`, collect the same observations from the actual commands. Exercise rejected transitions and ensure no forbidden writes. A final-state-only assertion can miss transient failures. For parallel behavior include actual scheduling controls or explicitly bound the result to serial traces.

## Solvers

Check satisfiability of the domain first. For guards G with domain D, ask separately whether D permits no guard, two mutually exclusive guards, and each guard while all higher priority guards are false. Test the accepted state against forbidden outcomes. Translate a satisfying assignment into an actual input and replay it. A solver timeout or unknown result is inconclusive.

For example, to distinguish a limit of ten from an exclusive boundary, run this input with the project's SMT-LIB solver. The domain should be satisfiable and the second query should return 10.

```smt2
(set-logic QF_LIA)
(declare-const units Int)
(assert (>= units 0))
(check-sat)
(assert (distinct (>= units 10) (> units 10)))
(check-sat)
(get-value (units))
```

For a surviving mutant, substitute the actual differing expressions plus their reachability conditions. Ask for a difference in the observable postcondition. Check the encoding with a known bad change. An unsatisfiable query establishes equivalence only within the encoding. Verify overflow, coercion, exceptions and side effects separately.

## Mutation and closure

Use the repository's native test and mutation commands when present, for example mutmut, Stryker or PIT. Check their installed help and configuration. Restrict edits to production behavior in scope. Run in an isolated copy if a tool writes source. Include at least one realistic missing guard or state transition if generic operators miss it. Ensure the tests exercise the changed artifact. Repeat a representative failure without cached builds. Separate test assertion failures from infrastructure faults, flaky failures, invalid builds and timeouts even if a tool combines them.

For each survivor, find an input reaching the edit, propagate the difference to a public observation and assert that observation. If no difference is possible, record the domain argument. Rerun remaining sites after changing tests. Report unresolved high-impact rules explicitly, even at high overall coverage. Do not infer a universal score threshold.

A concise evidence row contains the source clause, independent expected behavior, executed subject and domain, result, and a witness or unresolved limitation. Keep raw reports separate.

## Further reading

- [Specification verification tool comparison](https://zenn.dev/neko3cs/articles/formal-spec-verification-tools-comparison)
- [Z3 basic commands](https://microsoft.github.io/z3guide/docs/logic/basiccommands/)
- [Hypothesis state machines](https://hypothesis.readthedocs.io/en/latest/stateful.html) and [replay](https://hypothesis.readthedocs.io/en/latest/tutorial/replaying-failures.html)
- [Stryker mutant states](https://stryker-mutator.io/docs/mutation-testing-elements/mutant-states-and-metrics/)
