# B integration upgrade — 2026-12-11

## Scope and status

This is a local integration worktree based on main 6160b75. B-owned files were
restored from #18 (76d9a74), #20 (050929f), #21 (9d96e30), and #28 (791c3f7).
No source branch was merged, rewritten, pushed, or deleted. Shared documents,
fixtures, scripts and fuzzer code are unchanged. This report is a partial
implementation handoff, not a declaration that every requested feature is done.

## Remote evidence

- Main: 6160b75. M5 metadata and launcher exit code 3 are merged (#24, #29).
- #18/#20/#21/#28 remain Draft/Open; #28 targets feat/eval-dashboard.
- Fast branch checks: e4863ee, PR #39 OPEN, includes MuJS target configuration,
  queue-based M3 and immediate M2 escalation. These are NOT main contracts.
- Precise timestamps/exit metadata: 0094cb5, #30 OPEN.
- Probe timing: adab0be, #37 Draft/Open.
- Original agent fixes: 3587cf9, #33 OPEN.
- docs/afl-main-and-probe-timing: 397d7ff.

The main STATUS still describes December 5; the fast-check branch describes
December 10. Its reported MuJS runs are documentary evidence, not locally
validated raw archives. MuJS coverage instrumentation remains unverified here.
M2's internal immediate result is not the JSONL AFL acceptance result.
PROBE_QUEUE_SEEDS is a constant (8) in globals.py on e4863ee, not an environment
lookup. Recording an environment value does not establish that it was applied.
Four-hour experiments and choosing MuJS as primary are not silently adopted.

## Changes and reproducible defects

- B4 options previously defaulted to `. @@` even with an explicit MuJS binary.
  It now selects jq `. @@` or MuJS `@@` after reading target metadata, and
  requires explicit arguments for unknown targets. `--target-config` accepts
  a B-local JSON profile with target/binary/args and rejects target mismatch.
  Existing isolation, snapshots, hashes and cumulative reliability checks remain.
- B6 load_run used actual elapsed seconds in cohort identity. A one-second
  completion difference split otherwise matched repetitions. An explicit
  `--duration-tolerance-sec` permits completion overhead within that threshold;
  planned duration then identifies the cohort, actual duration is retained.
  Default remains strict. Early completion remains excluded, even with tolerance.
  This is a user analysis setting, not an official agreed tolerance.
- B6 includes runner parameter provenance in cohort identity, keeps commits
  separate, discovers metadata-bearing pilot paths and excludes them explicitly
  from official statistics. Extended summaries add sample standard deviation and
  inclusive-quartile IQR. The existing describe API default remains compatible.
- B1 already permits the documented reason values without inventing mandatory
  decision/reason pairs and already accepts positive call new_edges. New optional
  running context labels an unterminated invalid tail as possibly in flight;
  it still fails B1 and suppresses pricing. A missing newline alone is not damage.
- B2 adds --exclude-first-sec and --json. Official full-log metrics are unchanged.
  The supplementary subset includes records with elapsed_sec >= threshold at
  CALL END, not call start or plateau detection. Filtering cannot repair invalid
  full-log pricing/model identity. Empty subsets remain unavailable.
- method_analysis.py adds mean/median input/output, context-level recorded
  outcomes, roadblock tokens/cost, error usage, hourly tokens and defer followups.
  Strictly later call-end timestamps establish followup. Equal timestamps are
  ambiguous and are not inferred. Missing later calls are not saved calls.
- B3 uses shared analysis on Analytics; comparison totals only use the selected
  target/planned duration/seed path/commit/machine/cores/base fuzzer, pilot class
  and recorded runner parameters. This is not a full statistical comparability
  proof: paths do not establish seed-byte identity.
- B5 sidecars record allowlisted explicit overrides, commit, dirty tracked tree,
  launcher and target-config digests. Effective defaults remain unknown. Secrets
  and arbitrary environment variables are not recorded.
- Existing B5 tests expected only four method keys despite main's merged m5
  interface. The assertions now retain m1-m4 checks and require m5=false.

## Usage (read-only analysis)

```sh
python3 -m eval.validate_log RUN/agent/llm_calls.jsonl
python3 -m eval.validate_log RUN/agent/llm_calls.jsonl --running
python3 -m eval.cost RUN/agent/llm_calls.jsonl --exclude-first-sec 90 --json
python3 -m eval.stats results --output-dir NEW_OUTPUT --duration-tolerance-sec 1
python3 dashboard/server.py RUN
```

The tolerance example is not an approved experimental criterion. Agree it
before final comparisons. Costs remain API-equivalent, not subscription bills.
Unknown/mixed models are not normalized or assigned guessed prices.

MuJS replay (only once a matching instrumented build is prepared):

```sh
python3 eval/coverage.py RUN BUILD --binary /absolute/gcov/mujs --args '@@'
```

A profile is JSON such as
`{"target":"mujs","binary":"/absolute/gcov/mujs","args":"@@"}` and is
selected with `--target-config profile.json`. Build path remains positional;
interval/timeouts retain their existing explicit CLI options. Use matching
GCC/gcov, retained gcno files and sources, and gcovr; confirm tiny-C isolation
first. This work does not establish source/binary equivalence for MuJS.

## Outstanding work — do not claim complete

- Full B4 profiles for separate source roots/file filters/build paths and tool
  provenance extension need implementation/consumer compatibility review.
- B5 does not yet hash all resolved seed/binary contents or attest effective
  producer settings; target environment files must exist in the chosen checkout.
- B6 pilot promotion, cross-commit agreement mechanism, equal-budget coverage,
  threshold time comparisons, confidence intervals and token/P1 SVG are pending.
- B3 new P1 comparison curves, export controls and full per-configuration
  reproducibility warnings remain pending; /api/runs already exports JSON.
- New cross-module B5→B4→B6→B3 MuJS integration scenario is pending. Existing
  integration tests and synthetic additions do not replace real experiments.
- Unmerged exit metadata #30 is not yet consumed as a stable contract.
- No real jq/MuJS fuzzing or paid LLM calls were performed. No actual MuJS gcov
  build, raw newer experiment logs, browser visual check or WSL2 proof obtained.

## A/B agreements still required

Confirm primary MuJS target, repetition count/duration, M3 inclusion and rule,
M3 decision/timing fields, internal M2 verdict logging, immediate call recording
and later verdict updates, plateau/start timestamps, real new_edges, exact model
ID/rate mapping, #30 metadata, actual duration tolerance, cross-commit matching,
and MuJS gcov build provenance. Section 7's causal savings/misclassification
wording cannot be inferred from the existing records; descriptive followups are
provided without rewriting the shared definition.

## Merge guidance and research contribution

Do not merge this integration snapshot directly on top of the separate PRs.
Review scoped improvements and port them to their owning branches after the
integration review. #18 must precede #28; #20 and #21 are otherwise independent.
#39/#30/#33/#37 remain separate A review decisions. Main was not modified.
Useful presentation claims: transparent timestamp-based sensitivity analysis,
noncausal method diagnostics, target-aware replay arguments and conservative
comparison grouping. Do not present synthetic tests as measured performance.

## Validation ledger

- Existing eval suite: 122 cases. Nine new focused synthetic tests: total 131.
- Initial restricted execution: 131 evaluated, 122 passed, 9 isolation skips.
- Re-executed with working outer permissions, retaining B4 bubblewrap isolation
  and B4_TEST_GCOVR=/workspace/work/b4-tools/bin/gcovr: 131 passed, no skips.
- Dashboard HTTP suite: 4 passed. Total distinct automated cases: 135.
- Subsequent additive diagnostic/UI edits: focused upgrade suite 9 passed,
  dashboard HTTP suite 4 passed before the final dictionary display addition;
  node --check passed after the final JavaScript edit. No browser visual test.
- B1 official fixture: PASS 12 records. B2: 10 calls, 24,566 tokens,
  $0.027426, 2 solved roadblocks. Auxiliary 90-second analysis runs separately.
- Existing exact-statistical-answer tests retained and passing. Duration tolerance
  test verifies strict two cohorts versus explicit one-second one cohort.
- Source fixtures are byte-for-byte unchanged relative to main. No real LLM,
  fuzzer, jq replay or MuJS replay used; tiny-C and fake executables only.
