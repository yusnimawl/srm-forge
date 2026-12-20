# One search across cooling options

PR #61 merged on 11 December 2026 as `78362b7`, srmapp 0.20.1.
This report was reconstructed on 20 December from the
[plan](../superpowers/plans/2026-12-11-shared-cooling-search.md) and merge diff.

## Goal

Run the loss-only search once for each ratio and seed. Keep thermal
ratings, winners and exports separate for each cooling option.

## What shipped

[The study runner](../../src/srmapp/study.py) evaluates the first cooling
and derives design lines for subsequent coolings. It rewrites the run key,
hash, cooling note and binding limits. The derived line records
`shared_from` and zero evaluation seconds. Resume fills only missing lines.

## Results

| Check | Recorded outcome | Evidence |
| --- | --- | --- |
| Before sharing | Six designs had matching search results across three cooling options | [Study 7843623a and plan](../superpowers/plans/2026-12-11-shared-cooling-search.md) |
| Repeated scans | 34 minutes per spray option before the change | Same study, cached maps |
| Shared search and resume | Tests passed on the merge and in the 20 December review | [Study tests](../../tests/app/test_app_study.py) |

## Decisions

Share the search only where the cooling choice leaves its results unchanged.
Retain the original run hashes and the existing per-cooling rating rules.

## Open after this step

The timings above describe repeated work in the earlier run. They do not
measure end-to-end speedup. PR #63 subsequently fixed the web form so a new
study keeps all cooling options from the bike preset.

## Evidence

[Main CI for PR #61](https://github.com/yusnimawl/srm-forge/actions/runs/48719702086)
passed. The focused tests cover call count, equality of derived and fresh
lines, key fields and interrupted resume. No new bike search ran for this report.
