# Evaluation reliability review · 2026-12-12

## Baseline and review scope

Local branch `feat/eval-cost-reliability` starts at the combined B snapshot
`f6c516d` on main `6160b75`. Remote heads reviewed were #18 `76d9a74`,
#20 `050929f`, #21 `9d96e30` and #28 `791c3f7`. All four were open drafts.
#28 depends on #18. The integration snapshot contains copies of B files.
Review the delta from `f6c516d` separately before porting changes to existing PRs.
B4 now uses the shared JSON key checker from B1. Keep that dependency when
porting. No new shared schema, rate, success criterion or experiment condition
was adopted from pending producer work including #30 and #39.

Already available before this review were the 17-field reader, C1–C6, the
optional inclusive elapsed-time cutoff, descriptive method counts, isolated B4
replay, a sequential runner with sidecars, independent-run statistics, U, A12,
and SVG reports. The following work addresses gaps in those implementations.

| Priority | Reproduction and risk | Change |
|---|---|---|
| High | Identical call rows can inflate C1. A mixed run ID can pool roadblocks in diagnostic views. | `log_reader.read_log` flags exact repeats of parsed call objects as ambiguous. `metrics.summarize` and `method_analysis.analyze_methods` suppress pooled roadblock maps for mixed IDs. |
| High | A duplicate JSON key can silently replace a model or final branch count. A stale report can disagree with queue timestamps or the baseline denominator. | `coverage.read_json` and `run_data.read_object` reject duplicate keys. `check_measurement_origin` checks recorded baseline totals and available queue digests for B3/B6. P1 failure leaves valid C1 intact. |
| High | A zero launcher exit with short or invalid completed timestamps could appear successful. | `run_experiment.metadata_warnings` verifies typed identity and elapsed duration. Preserve the raw exit and failed directory. Unknown Git status stays unknown. |
| Medium | A malformed runner provenance object or list-valued model could abort other samples. Boolean exit codes could look successful. | `stats.load_run` rejects malformed sidecars. `stats.analyze` tolerates invalid model types in excluded runs. |
| Medium | The dashboard could price a log despite malformed associated metadata. Its test mixed named pilot directories with numbered runs. | `read_run` suppresses those prices, identifies synthetic sources and labels in-flight tails when B5 says running. The smoke test now uses numbered copies and the corresponding sidecar while retaining the original card assertions. |

## Read-only use

Run from the repository root. The example log is synthetic. For B6, pass
existing run directories or an experiment root and choose a new output directory.
Use `--demo` only for explicitly labelled demonstrations.

```sh
log=eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl
python3 -m eval.validate_log "$log"
python3 -m eval.cost "$log" --exclude-first-sec 90 --json
python3 dashboard/server.py eval/fixtures/results/jq/smart/01
python3 -m eval.stats results --output-dir analysis-review
```

- `metrics` retains the complete log. `auxiliary_exclusion.metrics` uses
  `elapsed_sec >= 90` in the example. The cutoff never restores invalid prices.
- `method_analysis.usage.runs` holds separate run diagnostics. Analyze one input
  file per experiment. Preserve its source path. Two concatenated files with
  the same run ID cannot reliably be separated.
- `roadblocks` contains calls, tokens, API-equivalent cost and P3 status
  (any recorded solved call or dictionary decision). A later failure does
  not undo a recorded solution. Error calls are an overlapping subset of the
  two roadblock outcome totals. Never add that subset to their sum.
- Concentration uses called roadblocks only. Top fractions round up, breaking
  ties by roadblock name. The top 5 and 10 lists truncate to the available
  count. Distributions count observed calls and additional calls beyond the
  first. They cannot establish retry intent.
- `levels` includes result counts, per-call means and medians, input/output,
  shares and spending on roads without a recorded solution. The multiple-level
  fraction uses roads with at least one known level. Timestamp ties form a
  single cumulative batch. Invocation order and internal verdicts are unknown.
- Null context is separate. A call missing only context fails validation and
  has a separate unpriced diagnostic. Older records missing cache fields
  cannot establish C1. Completely malformed rows have unknown usage.
- Exact duplicate calls remain readable, invalidate pricing and are never
  silently deduplicated. Repeated non-call rows count in diagnostics and
  leave billing unchanged. Unknown, aliased or mixed models disable all
  subgroup prices. Unpriced counts and tokens refer to readable calls.
- B6 `comparisons[].relative_means` reports ratios of independent run means,
  reduction and retention percentages. Both groups need at least two usable
  repetitions, compatible conditions and a positive reference mean. The
  30% C1 and 95% P1 criteria remain descriptive. Small samples have limited
  power. A nonsignificant test cannot establish equivalence.

## Independent checks

The official synthetic log gave 12 records, 10 calls and 24,566 tokens
(23,270 input including 4,100 writes and 17,960 reads, plus 1,296 output).
An independent integer calculation in tenths of a microdollar used
`20*input + 5*write - 19*read + 100*output`. It matched every called
roadblock, level, outcome and the post-90-second slice. All fixture calls
occurred after that cutoff. Separate synthetic tests cover 89, 90 and 91.

| Synthetic slice | Calls | Tokens | API equivalent USD |
|---|---:|---:|---:|
| Full | 10 | 24,566 | 0.027426 |
| Recorded solution | 3 | 6,758 | 0.010070 |
| No recorded solution | 7 | 17,808 | 0.017356 |
| Error calls, overlapping | 4 | 7,013 | 0.005722 |
| Level 0 | 3 | 5,998 | 0.010124 |
| Level 1 | 3 | 5,645 | 0.007130 |
| Level 2 | 4 | 12,923 | 0.010172 |

The top roadblock used 72.49% of tokens. Two of three called roads had
multiple known levels. These numbers demonstrate report behavior only.

## Limits and coordination

No real experiment archives or production coverage builds were available.
Only the test C program was compiled. Build hashes and measured denominators
help reject inconsistent comparisons but cannot prove source revision or
effective producer configuration. File mtimes are snapshot evidence.
The unmodified launcher was tested with a replacement entry point. The
test-only fake launcher now derives its end timestamp from requested duration
instead of reporting one second for every successful run.

Ask A to confirm resolved model IDs on failures and retries. The current
launcher uses the first logged call model or a fallback alias. Keep B5
status with the run because a duration alone cannot identify an exit of 3.
Discuss durable call IDs and write timing before resolving repeated calls
or inferring missing ones. Preserve the distinction between internal verdicts,
AFL acceptance and measured P1. After agreement, review `record_errors`,
`usage_analysis`, `analyze_methods`, `summarize`, `load_run` and the B3
analytics labels together. No new M1–M3 algorithms or success categories
were introduced.

## Verification log

| Suite | Baseline | Final |
|---|---:|---:|
| Evaluation unit and integration tests | 131 passed | 158 passed |
| Dashboard HTTP tests | 4 passed | 5 passed |
| Separate Chromium smoke check | Failed with 3 of 4 expected cards | Passed on 3 pages at 4 widths |

No tests were skipped. The Linux native test used GCC and gcov 14.2.0,
gcovr 8.9 and bubblewrap. The small C program progressed from 1/2 to 2/2
covered branches and an independent replay returned 1/2. The original
profile remained unchanged. Mock tests distinguish valid zero coverage
from measurement failure. The HTTP test truncates and completes a temporary
copy of the log and compares API usage to the CLI analysis. No production
fuzzing or paid model calls were performed.

```sh
B4_TEST_GCOVR="$(command -v gcovr)" python3 -m unittest discover -s eval/tests -v
python3 -m unittest discover -s dashboard/tests -v
node --check dashboard/static/app.js
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
```

The native and browser checks need their existing optional test tools.
