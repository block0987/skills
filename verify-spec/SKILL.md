---
name: verify-spec
description: "Verify implementation behavior against requirements. Use for test adequacy, property-based testing (PBT), mutation testing, stateful models and formal specification checks."
---

# Verify a specification

Run the checks and close the gaps. Use the repository's toolchain. For small Python modules or command adapters use the [local runner](references/runner.md). Read [methods](references/methods.md) only for the relevant model or native tooling.

1. Locate the authoritative revision and acceptance examples before reading the implementation as a guide to behavior. List the in-scope clauses with source locations and IDs. If independent acceptance data exists, use `--acceptance` to check the requirement inventory and examples. Record input domains, observable outcomes, forbidden side effects and priorities. Keep conflicting or missing requirements open. Never derive expected answers by calling the subject.
2. Run the existing affected tests on a clean baseline. Record failures and skips. In a scratch directory build an independent oracle. Check the model against known examples, verify valid states exist and deliberately violate one important clause to check detection. Exercise every rule, including rejection paths. Investigate gaps, overlaps and shadowed rules before trusting outcomes.
3. Compare actual public behavior to that oracle. Include exact boundaries and adjacent values, generated cases and relevant operation sequences. Exercise the real integration path for persistence or API guarantees. Shrink failures, replay them from a fresh state, and keep the smallest reproducible example with its seed. Distinguish specification defects, harness faults and implementation defects.
4. Mutate the affected decisions with the same inputs on a repeatably green baseline. Inspect each survivor and unexecuted site. Add a distinguishing case and rerun both versions, or justify equivalence within the stated domain. Report timeouts, invalid changes and omitted sites separately. Never weaken expectations to raise a score.
5. Where edits are authorized, fix the cause and rerun the counterexample, affected suite and relevant broader checks. Otherwise report the reproducible discrepancy. Preserve useful project regression tests when permitted. Keep temporary harnesses and full logs outside the deliverable.

Report each requirement's source, independent check, exercised domain and verdict. Highlight concrete failures and remaining unknowns first. Include commands and mutation counts. A green model alone cannot establish conformance. Bound any claim to the tested implementation and inputs. Reserve proof claims for checked theorems with explicit assumptions and a verified link to the code.
