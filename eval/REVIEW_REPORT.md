# B1-B6 compatibility and reliability review — 2026-12-03

## Scope and preserved state

Reviewed the latest main (`d3ba1f0e789256efe24cb0253a7d67005c33a3be`), AGENTS,
STATUS, decisions, eval tasks, metric/log contracts and all five relevant PRs.
Ran `scripts/new_decisions.sh`; m5 is opt-in and its launcher/metadata PR #24
remains OPEN. All four B worktrees were initially clean and matched remote
heads. No prior edits were removed. Only `eval/` and `dashboard/` changed.

No main/A branch edits, merges, rebases, force pushes, PR approvals or base
changes were performed. #18/#20/#21/#28 remain Draft. #28 still targets
`feat/eval-dashboard`; its head is unchanged. Shared documents, official
fixtures, fuzzer internals, scripts and benchmark sources are unchanged.

## Findings, evidence and disposition

Critical means experiment execution or evaluation reliability is directly
compromised. Major means a specific condition can cause an error/incorrect
result. Minor means usability/documentation. Code-confirmed paths are separate
from real-experiment observations: no real jq/LLM experiment was performed.

| Severity | Evidence and cause | Impact / disposition |
|---|---|---|
| Critical | Reproduced: B3 accepted a gcovr summary alone without B4 completion, CSV consistency or seed reliability | Could display partial/unrelated replay as final P1. Fixed in #18: validate the artifact trio and campaign state before showing P1. |
| Major | Reproduced: B3 treated end timestamps as success, ignored failed/running/interrupted B5 sidecars | Misleading completion and combined cost totals. Fixed: explicit B5 states, legacy absent label, incomplete/failed totals suppressed. |
| Major | Reproduced: results-root glob admitted `.runner` and `01-coverage` | Phantom experiments and missing-data rows. Fixed: numeric repetitions in known fuzzer groups only. |
| Major | Reproduced: Smart cards pooled different method configurations | Ablations were indistinguishable in totals. Fixed: separate method combinations, absent m5=false in memory only. |
| Major | Reproduced: B5 rejected m5 universally and did not compare requested/recorded methods | Could block supported m5 or label a mismatched campaign successful. Fixed in #20 with pre-launch compatibility check and post-run boolean comparison. |
| Major | Reproduced: B2 trusted completed-looking metadata for C5 despite failed/early completion evidence | Misleading hourly results. Fixed: no C5 for failed/interrupted/invalid/early executions; valid C1 still describes recorded calls only. |
| Major | Reproduced: JSON duplicate keys silently replaced earlier token values | Ambiguous log could pass B1 and affect pricing. Fixed: line-local rejection; readable data retained, monetary totals unavailable. |
| Critical | Reproduced with synthetic records; upstream code path confirmed: successful CLI responses use `modelUsage`, but timeout/empty/invalid output falls back to requested `sonnet` | Mixed resolved ID/alias invalidates B2 cost and B6 experiment comparison, even with zero-token errors. No guessed mapping. A must verify resolved ID/error-path identity against the approved rate before real comparisons. Actual provider ID was not queried. |
| Critical | Code-confirmed conditional path in `scripts/run_one.sh`: deadline shutdown does not check `wait` status; the 30-second forced-kill path does not set failure status | Existing stats/queue can coexist with launcher code 0 and final metadata after forced termination. B5 cannot distinguish that from success using its current contract. Report to A; do not parse incidental log prose as a substitute for a reliable exit status. Not triggered with a real fuzzer here. |
| Major | Reproduced: B6 includes exact `actual_duration_sec` in cohort identity; changing only end time by one second creates another cohort | Real shutdown jitter can reduce every group to n=1 and make tests/goals unavailable. Per instruction, #28 unchanged. Agree a policy distinguishing planned exposure from actual completion/cleanup before implementation; do not silently introduce a tolerance. |
| Major | Code-confirmed: B4 manifest lacks configured replay/gcovr timeouts | B6 cannot verify those conditions match even when both manifests are complete. No new fields added; coordinate an additive artifact contract and B6 comparison behavior. Record/review exact commands meanwhile. |
| Major | Code-confirmed conditional precision mismatch: launcher end_ts is whole seconds; B5 queue mtimes retain fractions | A last-seed mtime in the final fractional second can exceed end_ts and B4 will reject it. Coordinate producer timestamp precision; do not round/clamp B4 inputs. Actual occurrence on jq is unverified. |
| Minor | Confirmed: all Smart configurations share `results/target/smart/rep` | Existing data is protected, not overwritten. Documented archival of whole campaigns including sidecars; no automatic renumbering/deletion added. |
| Minor | Environment-dependent: restricted outer sandbox prevented bubblewrap uid-map setup | Initial nine skips were reported, then all tests passed with B4 isolation retained outside that outer restriction. WSL2 namespace availability remains unverified. |

B1 cannot detect an entirely omitted record or an in-flight call never flushed to
disk when the remaining JSONL is syntactically complete. This is an observability
limit, not a claim that corrupt tails pass validation. B1 validates records;
B5 completion evidence and producer shutdown/flush remain necessary.

## Exact changes

#18:
- `eval/log_reader.py`: reject duplicate JSON fields without discarding later
  valid lines; no pricing or public aggregate-return changes.
- `eval/cost.py`: associated execution evidence gates confirmed duration/C5.
- `eval/run_data.py`: B5 status reader, in-memory m5=false compatibility, complete
  B4 artifact validation and default sibling report lookup.
- `dashboard/server.py`: filter auxiliary paths during result discovery.
- `dashboard/static/app.js`: existing pages/styles retained; explicit status and
  absent-sidecar badges, separate Smart configuration cards, failed group totals
  suppressed. Bitmap remains distinct from gcovr P1, zero from unavailable.
- Existing eval/server/browser tests extended; eval/dashboard READMEs and this
  report document behavior and unresolved producer/policy issues.

#20: `eval/run_experiment.py`, `eval/tests/test_runner.py`, `eval/RUNNER_README.md`.
Only explicit m5 requests are gated by the known launcher's m5 parser arm.
Unknown source shapes fail closed before preflight/output/campaign creation;
there is no capability-query contract and no override. This source check is
conservative compatibility detection, not authentication of arbitrary launcher
behavior. Method mismatch marks the preserved result failed; metadata is never
rewritten. Defaults, locks, sequential execution, cleanup and paths are unchanged.

#21: documentation only (`eval/COVERAGE_README.md`). No measurement code defect
requiring a scoped fix was reproduced. Added provenance limitations and a concrete
WSL2 checklist. No timeout fields or isolation fallback were introduced.

#28: no edits. Existing U, tie handling, exact small-sample permutations, A12
orientation, n-1 variance, 30%/95% thresholds and missing-data policies retained.
B1/B2 function signatures and metric dictionaries remain compatible.

## Tests: counts without double counting

| Branch / suite | Before | After review | New automated tests |
|---|---:|---:|---:|
| #18 eval + HTTP | 39 + 3 = 42 pass | 47 + 4 = 51 pass | 9 |
| #20 runner | 17 pass | 22 pass | 5 |
| #21 coverage | 20 discovered: initially 11 pass / 9 skipped; then 20 pass with working namespaces | 20 pass, including tiny-C | 0 |
| #28 own branch | 72 eval + 3 HTTP = 75 pass (includes #18 originals) | unchanged | 0 |
| Detached combined tree | Not previously established | 122 eval + 4 HTTP = **126 pass**, no skips | 14 distinct new tests above |

The original unique total is 42 + 17 + 20 + 33 = 112; 112 + 14 = 126.
Do not add #28's inherited tests to that total a second time. Three additional
review-only integration probes passed; their helper classes also reran 47
existing cases, which are not counted as new tests. Browser smoke is a separate
script, not included in the unit-test count.

Verified commands (set GCOVR_BIN to the absolute path of the local gcovr executable for the optional B4 integration run):

```bash
python3 -m unittest discover -s eval/tests -q
python3 -m unittest discover -s dashboard/tests -q
B4_TEST_GCOVR="$GCOVR_BIN" python3 -m unittest discover -s eval/tests -q
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
python3 -m py_compile eval/*.py eval/tests/*.py dashboard/server.py dashboard/tests/*.py
bash -n eval/run_experiment.sh
node --check dashboard/static/app.js
git diff --check
```

The browser smoke passed all three pages, four viewport widths, exact fixture
KPIs, missing/partial data, escaping, refresh, m5 card separation and failed-run
status. Official fixture regression remains 12 records, 10 calls, 24,566 tokens,
$0.027426 C1, 2 solved roadblocks and 7,200 seconds; no fixture was modified.

## Integrated producer/consumer evidence

A detached worktree was created from main. Only B-owned tracked files were
overlaid: latest #18, #20, #21 and the three unchanged #28 files. No source branch
was merged into another; the integration tree is not published as a PR.

1. B5's actual `queue_times` writer recorded nanosecond mtimes; B4 sorted them
   correctly, including two equal timestamps, and measured via its real bubblewrap
   isolation using fake instrumented target/gcovr programs. B1 validated the log,
   B2 included an error call, B3/B6 agreed on cost and P1 (3 branches, cumulative
   points 1 second/1 branch and 2.123456789 seconds/3 branches). Source inputs were
   byte-identical afterward. Missing/false/true m5 all behaved as intended; changing
   B5 status to failed removed P1 from comparison consumers.
2. PR #24's actual launcher source was exercised in a temporary repository with a
   fully fake `run.py`, never the real fuzzer or agent. m5-only, m1+m3+m5 and the
   unchanged m1-m4 default produced the expected metadata and successful B5 status.
   PR #24 itself was not modified, approved or merged.
3. B6's one-second actual-duration split was reproduced and left unchanged for
   policy review. All 33 existing B6 tests passed with updated B1/B2 readers in
   the combined tree, with no statistical regression.

## Commits and merge handoff

| PR | Initial head | Corrective review commit |
|---|---|---|
| #18 | cc7df861563c717ef456177315c32caaa2efefd9 | aa7bf6d (code/tests/docs); this report is a subsequent documentation commit |
| #20 | 2382fc2bf99538f01a47f0629843b8c7d4875c66 | 050929fa0038c653857e8a02658fc98e73bfb9c3 |
| #21 | a0d9034e10b974297b1f248ce6ce46de3c39e1c9 | 9d96e30 (documentation only) |
| #28 | 791c3f766904c03588ad7685abc83a8ed8f54e10 | unchanged |

The final delivery gives exact final heads and GitHub check/mergeability status.
GitHub's conflict-free status is not a scientific validation or merge approval.
#18 must precede #28's eventual integration; base/rebase decisions are deferred
and were not performed. #20/#21 remain independent. m5 requires separate #24
approval/integration. Keep every B PR Draft until reviewers resolve outstanding
producer/policy and actual-machine validation questions.

## Before real experiments: unfinished checklist

- [x] Preserve branch history and initial edits; read latest decisions/contracts.
- [x] Fix and test confirmed B-owned reader/runner compatibility defects.
- [x] Preserve fixture results, shared interfaces and B6 statistical definitions.
- [x] Run all branch suites, combined regression and focused compatibility probes.
- [x] Verify Linux tiny-C isolation, original-data preservation and repeat independence.
- [ ] A/B: verify actual resolved model ID and approved price mapping; make error
  paths identifiable without guessing aliases or dropping failure costs.
- [ ] A: ensure timeout/forced shutdown and incomplete flush cannot report a
  successful campaign; reconcile end timestamp precision with queue mtimes.
- [ ] A/B: agree planned-vs-actual duration cohort policy before B6 interpretation.
- [ ] A/B: agree timeout provenance additions, or manually establish identical
  replay settings with preserved command records before comparing coverage.
- [ ] On WSL2 Ubuntu 22.04: standard-user namespace probe; actual GCC/gcov/gcovr
  compatibility; bubblewrap installation; jq binary/notes/runtime library match;
  storage/copy timestamp preservation and two independent short replay checks.
- [ ] Actual experiment-machine CPU affinity (P/E cores), power, load and seed
  identity controls; actual agent shutdown/flush; full jq B1-B6 archive validation.

No real fuzzing, LLM calls or long campaigns were started. Successful mock and
small native tests do not establish real jq experiment readiness. Pending items
above should be resolved before collecting data intended for final comparisons.

## Late main update checked before delivery

Another contributor merged #27 while this review was running. Main advanced to
`4a91fb76c3bbe8c87eb940467fad534454ab3fd5`; the diff contains only shared runtime
status/runbook documentation, no code or metric/log interface changes. This
review did not push or merge main. The documentation was read; repeated code
tests were unnecessary for this docs-only upstream update.

A reports WSL2 Ubuntu 22.04.5 setup and one 300-second AFL smoke run completed
in 301 seconds (`jq-afl-00`, d3ba1f0). That is A's recorded smoke evidence, not
B's full-pipeline validation. The gcovr jq build, agent experiments and actual
B4 namespace/toolchain validation remain pending. The recorded 301/300 duration
also illustrates why B6's strict actual-duration grouping needs an agreed policy.

The new runbook invokes `scripts/run_one.sh` directly, so it does not obtain B5's
TSV snapshot or runner sidecar. Its `00` and `pre01` names are smoke/pilot names:
B6 rejects rep=0/null and automatic discovery requires numeric repetitions.
For comparable repeated experiments, use the reviewed canonical B5 workflow
when approved, or explicitly agree how direct-launch completion and original
queue timestamps will be captured before transfer. Do not invent timestamps,
rewrite old metadata or label smoke data as valid repeated samples.

At the delivery check, #18/#20/#21 CI passed and GitHub reported no conflicts.
#28's existing check passed; its base is unchanged and its mergeability was
being recomputed after the #18 head update. No PR was promoted or merged.
