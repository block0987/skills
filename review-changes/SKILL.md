---
name: review-changes
description: "Review Git hunks, uncovered changes, JUnit regressions or version drift in npm and TOML locks."
---

Use Python 3.11+ at the Git root. Set S to this skill's absolute scripts directory. Keep the same comparison throughout. Default is HEAD to worktree. Pass `--staged` for the index or `--base main...HEAD` for a branch.

```sh
python3 "$S/hunks.py" --files --untracked
python3 "$S/hunks.py" src/orders.py
python3 "$S/line_coverage.py" coverage.json --gaps
python3 "$S/junit.py" now.xml --before old.xml --regressions
python3 "$S/locks.py" package-lock.json --base HEAD --duplicates
```

Open a relevant hunk with `--show ID` using the same paths and context. Untracked entries show names only. Anchor findings to a changed line and reproducible failure.

Use existing reports from the target revision. For coverage.py JSON or LCOV, use `--strip /ci/project` for remote paths. Missing measurements stay separate from misses. Match JUnit shard scope before comparing. Add `--show 1` for one failure group. Mixed outcomes need investigation.

Lock comparisons count resolved versions. Drop `--duplicates` for all changes or select `old.lock uv.lock --package httpx`. Check source and integrity fields in the diff separately.
