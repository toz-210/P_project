# Evaluation tools: B1 and B2

These read-only Python 3.10+ tools use only the standard library and the shared
B3 reader/metrics implementation. They follow `project_docs/log_format.md` and
`project_docs/evaluation_metrics.md`; they do not import the fuzzer, execute
model calls or write to logs/fixtures. B4, B5 and B6 are outside this work.

## B1: validate a log

From the repository root:

```sh
python3 eval/validate_log.py eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl
```

Expected stdout (exit code **0**):

```text
PASS: 12 records; all 17 required fields valid; run_id consistent.
```

The shared `record_errors()` validation checks all 17 required fields, types,
non-negative finite times and token counts, timezone-aware ISO-8601 timestamps,
cache sums and the `call`/`dict`/`skip`/`defer` field rules. JSON booleans are not
accepted as numbers. Extra fields are ignored for forward compatibility.
A known model price is not a schema requirement; B2 checks pricing separately.

`read_log()` checks run-ID consistency in **original file order**, against the
first structurally valid record, before sorting records by `ts`. Every mismatched
line reports its original line number and the reference line. Structurally valid
records remain accessible to the dashboard, but the log is marked partial and
cannot be priced as a complete run.

Malformed JSON, invalid UTF-8, blank lines and invalid field values are reported
to stderr. Validation continues through all remaining lines. For example:

```text
llm_calls.jsonl:3: run_id 'other-run' differs from 'jq-smart-01' on line 1
llm_calls.jsonl:6: cache tokens exceed input_tokens
```

B1 returns **1** for any diagnostic, an empty file, a missing file or an unreadable
file. An invalid log prints `FAIL` even if readable records remain. It never
repairs or rewrites the source. Incorrect CLI usage returns argparse's code **2**.

## B2: calculate C1-C6

```sh
python3 eval/cost.py eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl
```

Selected output (exit code **0**):

```text
Status: VALID
Price basis: claude-sonnet-5-5; 2026-12-02; USD per million tokens
Rates: uncached=2.00, cache_write=2.50, cache_read=0.10, output=10.00
Log records (readable): 12
C3 LLM calls: 10
Solved calls: 2
Unsolved calls: 4
Error calls: 4
Skip: 1
Defer: 1
Dictionary attempts: 0
Input tokens (including cache): 23,270
C2 Uncached input tokens: 1,210
C2 Cache write tokens: 4,100
C2 Cache read tokens: 17,960
C2 Output tokens: 1,296
Total tokens: 24,566
C4 Average tokens per call: 2,456.6
C1 API equivalent cost (USD): $0.027426
P3 Unique solved roadblocks: 2
C6 Cost per solved roadblock (USD): $0.013713
Tokens per solved roadblock: 12,283
Confirmed duration (seconds): 7,200
C5 API equivalent cost per hour (USD): $0.013713
C3 Calls by roadblock:
  src/jv_parse.c:412: 1
  src/jv_parse.c:530: 7
  src/jv_print.c:201: 2
```

### Calculation and unavailable values

`eval/metrics.py` remains the single implementation of pricing and aggregation.
Its top-level `MODEL`, `PRICES` and `PRICE_DATE` constants hold the fixed evaluation
rates; `cost.py` imports them rather than duplicating them. The rates are not a
live price lookup or subscription charges.

```text
uncached = input_tokens - cache_write_tokens - cache_read_tokens
C1 = (2 * uncached + 2.5 * cache_write + 0.1 * cache_read + 10 * output) / 1_000_000
C2 total = input_tokens + output_tokens
C3 = number of call records
C4 = total tokens / C3
C5 = C1 / (confirmed duration in seconds / 3600)
C6 = C1 / unique solved roadblocks
```

- All `call` records, including errors and retries, contribute to calls and tokens.
- Cache write/read tokens are already in `input_tokens`; they are not added again.
- `dict` records contribute no LLM calls or cost. A solved dictionary record
  contributes to P3, deduplicated with all other solved records by roadblock.
- No calls means C4 is **No data**, not a division by zero. A non-empty valid log
  containing only dictionary/skip/defer decisions has zero calls/tokens/cost.
- No solved roadblocks means C6 and tokens per solved roadblock are **No data**.
- Missing, empty or damaged logs, inconsistent run IDs, unsupported model IDs,
  mixed models, metadata run-ID/model mismatches and invalid associated metadata
  do not receive a monetary result. C1, C5 and C6 show **No data**, diagnostics
  explain the issue, and B2 returns **1**. Counts from readable records may still
  be printed under `INVALID`; these are not a complete experiment result.
- The exact supported model ID is `claude-sonnet-5-5`. An ambiguous `sonnet` alias
  is not silently priced. A mixed model run is invalid even if some calls used
  zero tokens.
- Dollar output is rounded to six decimals for display; aggregations retain the
  existing shared calculation behavior.

### Confirming elapsed time

For `<run>/agent/<log-file>`, B2 automatically reads `<run>/run_meta.json` when
present, validates its run/model association and uses `end_ts - start_ts` for a
completed run. This includes the official fixture's 7,200 seconds.

For a standalone log, explicitly associate existing metadata:

```sh
python3 eval/cost.py /path/to/llm_calls.jsonl --run-meta /path/to/run_meta.json
```

This option consumes the existing metadata interface; it does not create a new
artifact format. Without metadata, or without valid completed start/end times
and a positive duration, C5 is **No data** with an explanation. Other valid
metrics remain available and the command can return 0. Planned `duration_sec`,
wall-clock time, the last log's `elapsed_sec`, and the span between calls are
never substituted for completed run duration. An explicitly requested metadata
file that cannot be read causes failure rather than silently bypassing the
requested association.

## Tests and B3 compatibility

```sh
python3 -m unittest discover -s eval/tests -v
python3 -m unittest discover -s dashboard/tests -v
```

Optional existing B3 browser regression (Playwright is test-only, not a runtime
requirement):

```sh
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
```

The CLI tests invoke actual subprocesses from a different working directory and
cover successful/failed exit codes, original line numbers, all required fields,
UTF-8/truncated lines, dict outcomes, token/cache errors, model and metadata
mismatches, duplicate solved roadblocks, zero denominators and confirmed duration.
Disposable files are used; official fixtures are not edited.

Shared aggregation adds only `average_tokens_per_call`, `cost_per_solved_usd`
and `cost_per_hour_usd`; existing B3 fields and official fixture values remain
unchanged. B3 keeps readable records from partial logs while B1 rejects those
logs and B2 suppresses monetary metrics. No UI files are modified.

This README is the B1/B2 handoff for the requested `eval/`-only scope. Shared
`STATUS.md` and evaluation specifications remain unchanged. The older B3 README
records its original delivery scope; these CLIs now complete the B1/B2 follow-up.

## Compatibility review (2026-12-03)

B1 rejects duplicate JSON keys instead of silently accepting the last value;
other valid lines remain available to B3, but B1 fails and B2 suppresses cost.
A syntactically complete file cannot prove that all expected calls were logged:
whole missing records and an unflushed in-flight call have no recoverable count.
B1 validates records, not campaign completion; retain B5 status and original logs.

B2 now suppresses C5 when associated B5 status reports failure/interruption,
is invalid/incomplete, or metadata ends before the requested duration. C1 still
describes validated recorded calls; it is not proof of a valid experimental run.
Missing end timestamps still cannot be replaced with planned duration or the
last log timestamp. Standalone logs without associated metadata have no C5.

No model mapping or prices were changed. A normal call with a resolved ID and
a timeout/CLI failure with `sonnet` produce mixed model strings and disable C1.
Even a zero-token error cannot establish alias equivalence. A must verify the
actual resolved model, error-path identification and the evaluation rate before
real experiments. B must not silently rename recorded models or invent pricing.

## Run-scoped analysis update (2026-12-12)

See [the reliability review](RELIABILITY_REVIEW.md) for current B1–B6 behavior,
assumptions, verification and remaining limits. The earlier handoff sections
describe their original scope.

```sh
python3 -m eval.cost eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl --exclude-first-sec 90 --json
```

Read `metrics` for official totals, `auxiliary_exclusion.metrics` for the inclusive
call-end cutoff and `method_analysis.usage.runs` for the full-run diagnostic
breakdown. Keep the source directory with each result because run IDs can recur.

See [Final study](FINAL_STUDY.md) for archive handling, M5 import accounting, cost policies, P1 replay, B6 and presentation exports.
