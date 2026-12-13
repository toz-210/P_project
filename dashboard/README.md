# HyLL Observatory — B3 dashboard

A read-only experiment dashboard with Overview, LLM Analytics and Experiment
Comparison views. The dark interface uses navy surfaces, restrained color,
responsive cards and SVG charts. It has no runtime packages, CDN resources,
external fonts, build step or model calls. Python 3.10+ and a modern browser
are sufficient.

![Overview with the official synthetic fixture](docs/overview.png)

## Display language

Korean is the default. Use **English** or **한국어** in the top bar to switch
without resetting the current page, target, experiment or M5 filter. The browser
remembers the language locally when storage is available. Switching does not
translate identifiers, metadata, file names or API fields. English mode shows
the original server diagnostic if a message format is unknown.

| English | 한국어 |
| --- | --- |
| Overview | [실험 개요](docs/ko/01_overview_ko.png) |
| LLM Analytics | [LLM 호출 분석](docs/ko/02_analytics_ko.png) |
| Experiment Comparison | [실험 비교](docs/ko/03_comparison_ko.png) |
| M5 ONLY (filter) | M5 실험만 보기 |
| Preliminary / No data | 예비 결과 / 데이터 없음 |
| Solved / Unsolved / Error | 해결 / 미해결 / 오류 |
| Token usage / API equivalent cost | 토큰 사용량 / API 환산 비용 |
| AFL bitmap coverage / P1 branch coverage | AFL Bitmap 커버리지 / P1 분기 커버리지 |
| Baseline / Smart | 기준선 / Smart Fuzzer |

The three Korean screenshots show a recorded MuJS M5 run (preliminary, n=1).
Only matching runs appear in the comparison cards. Missing P1 data and
unmatched groups cannot support a final comparison. Recorded solved calls
and imported inputs have separate counts. The English screenshot above uses
the synthetic fixture.

## Run the official fixture

From the repository root:

```sh
python3 dashboard/server.py eval/fixtures/results/jq/smart/01
```

Open `http://127.0.0.1:3000`. Stop the server with Ctrl+C. Choose a different
port with `--port 3001`. For a remote development machine, explicitly use
`--host 0.0.0.0` with that machine's authenticated forwarding/preview facility.
The server defaults to loopback and is intended for a trusted local workspace.
It serves static assets and the read-only `/api/runs` and `/api/comparisons` endpoints.

The browser refreshes every five seconds while visible. The top-right button
refreshes immediately. No files are written to the supplied experiment folders.
A disconnected server leaves the last snapshot visible with an error message.

## Select and compare runs

```sh
python3 dashboard/server.py --results-root eval/fixtures/results
python3 dashboard/server.py results/jq/afl/01 results/jq/hyllfuzz/01 results/jq/smart/01
```

`--results-root` accepts an existing empty directory and refreshes discovery
on each poll. Use only a trusted, isolated tree. Stable directory keys keep the
selection when the list changes. The target filter narrows the experiment
selector. The comparison page shows matching conditions and columns for
all three fuzzer groups, even when a group has no data. Group cards show **raw
sums across loaded runs**, not means, significance tests or success judgments.
Inspect model, seed source, methods, cores, machine, commit and duration before
comparing results. Matched comparisons show B6 diagnostics for the selected
run. A delayed snapshot warns when a previous display value was retained.
Comparison statistics always read disk independently. An end timestamp without
B5 status or an explicit exit code leaves the exit unverified. Only completed
runs with consistent B4 artifacts can display final P1. A live snapshot
contains recorded calls only, including results that arrived out of order.

## P1 branch coverage

AFL `plot_data.map_size` and `fuzzer_stats.bitmap_cvg` are bitmap occupancy
percentages. They are **not** P1 branch coverage, and `new_edges` is never used
to manufacture P1. Without an independent measurement, P1 shows **No data**.

If a run already has a gcovr `--json-summary` report, explicitly associate it:

```sh
python3 dashboard/server.py results/jq/smart/01 \
  --gcov-report results/jq/smart/01=/path/to/gcovr-summary.json
```

Repeat `--gcov-report` for additional runs. The reader requires
`gcovr/summary_format_version`, integer `branch_covered` and `branch_total`,
and `0 <= branch_covered <= branch_total` with a positive total. The comparison
shows the covered branch count, denominator, percentage and report filename.
This is a consumer-side option for an existing report, **not a new required
experiment artifact or an agreed B4 output format**. The operator must associate
the correct report; the dashboard does not replay queues or invoke gcovr.

## Data and metric semantics

The implementation follows `project_docs/log_format.md` and
`project_docs/evaluation_metrics.md`:

- All 17 log fields are read. Invalid records produce line-number diagnostics;
  the remaining records are processed. Unknown extra fields are ignored.
- Records are stably sorted by aware ISO-8601 `ts`, not file order. Each snapshot
  rebuilds aggregates, so late records do not double count on refresh. Curves
  use the recorded `elapsed_sec`; data may arrive late because outcomes are
  written only after resolution.
- Calls are exactly `decision == "call"`, including errors and retries.
  Skip and defer are decision counts. The latest main interface also accepts
  `dict` decisions: these do not count as calls or consume tokens, but a solved
  dictionary record contributes to distinct solved roadblocks (P3). The outcome
  summary shows dictionary attempts and solved outcomes separately.
- Total tokens are `input_tokens + output_tokens`. Cache tokens are already in
  `input_tokens`; uncached input subtracts cache write and cache read.
- API equivalent cost uses the repository's **2026-12-02** rates for the exact
  `claude-sonnet-5-5` model ID: $2 / $2.50 / $0.10 / $10 per million uncached
  input / cache write / cache read / output tokens. Constants live in
  `eval/metrics.py`. This is not a subscription charge or a current price lookup.
- Mixed/unknown models, mismatched run IDs and partial logs suppress the cost
  value with a diagnostic. Valid-record counts from a damaged log are explicitly
  marked partial; they are not a complete experiment result.
- Missing or empty logs mean **No data**, not zero. This also applies to AFL-only
  runs; a missing agent log is expected for AFL and does not generate a warning.
  A valid log containing zero-token calls correctly displays zero tokens/cost.
- Completed duration is `end_ts - start_ts`, never the current clock. Without
  complete metadata, duration uses `fuzzer_stats.last_update - start_time` and
  is labeled **Snapshot**. Configured duration is not treated as elapsed time.
- Queue timestamps come from `queue_times.tsv` (`name`, `mtime`), never clone
  filesystem mtimes. Available timestamp count is shown in the configuration.
- Missing, empty, corrupt, unreadable and malformed artifacts produce warnings
  and unavailable values. A warning drawer explains what was skipped.
- The log has no error-type field. Error subtypes and method-2 counted retries
  cannot be reconstructed reliably; the UI does not infer them.
- Official fixtures are labeled **Synthetic fixture**. They are not measured
  results and cannot establish the 30% cost / 95% P1 performance targets.

## Verify

Runtime and unit tests use only the Python standard library:

```sh
python3 -m unittest discover -s eval/tests -v
python3 -m unittest discover -s dashboard/tests -v
```

Optional browser smoke test (requires a separately installed Playwright test
tool and Chromium; neither is a dashboard runtime dependency):

```sh
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
# Optional captures, outside the source tree:
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium --screenshots /tmp/b3-review
```

The browser test starts its own temporary server and disposable copies. It
checks all three pages at widths 390, 768, 1024 and 1920, run selection, missing
and partial data, untrusted metadata escaping, refresh stability and browser
errors. Official fixtures are never edited.

| Official fixture metric | Expected |
|---|---:|
| Duration | 7,200 seconds |
| Log records / calls | 12 / 10 |
| Solved / unsolved / error | 2 / 4 / 4 |
| Skip / defer | 1 / 1 |
| Total tokens | 24,566 |
| API equivalent cost | $0.027426 |
| Unique solved roadblocks | 2 |
| AFL bitmap coverage | 1.02% → 1.45% |

## Implementation boundary

- `eval/log_reader.py`: tolerant JSONL reader and reusable record diagnostics.
- `eval/metrics.py`: shared aggregation and fixed evaluation prices.
- `eval/run_data.py`: metadata, stats, plot, queue timestamp and optional report readers.
- `dashboard/server.py`: standard-library HTTP server and CLI configuration.
- `dashboard/static/`: dependency-free interface and accessible SVG descriptions.

No B1/B2 CLI, coverage measurement, experiment launcher or statistics pipeline is
included. Nothing imports or changes `hyllfuzz/`. Shared documents and official
fixtures are unchanged. Per the requested scope, this README records the B3
handoff instead of modifying the shared `STATUS.md`.

The next integration step is to load A's first real Linux output alongside the
fixture. Larger experiment archives may need incremental reads and chart
sampling; B3 currently rebuilds snapshots from all selected artifacts each poll.

## B4/B5/m5 compatibility review (2026-12-03)

Result discovery accepts numeric repetitions under afl/hyllfuzz/smart only;
`.runner`, `01-coverage` and unrelated directories are excluded. B5 sidecar
states override a completed-looking end timestamp. Failed, interrupted, running
and invalid status remain visible with readable diagnostic data. Legacy runs
without a sidecar are explicitly labeled `No B5 status`; timestamps alone do
not prove successful completion. Early-ended metadata is marked incomplete.

Missing m5 is normalized to false only in memory. Comparison cards separate
Smart method combinations and suppress group cost totals if any included run
is not completed. This remains a raw-results UI, not B6 statistical analysis.

P1 now defaults to `<run>-coverage/gcovr-summary.json`. Explicit `--gcov-report`
associations remain supported, but the adjacent `measurement.json` and
`coverage.csv` are required. Complete status, matching run identity/start,
reliable cumulative rows, accepted seed diagnostics and final counts must agree.
A standalone or partial JSON summary no longer establishes verified P1. Failed
experiments do not receive a comparison P1 value. Measured zero is preserved;
missing/invalid data remains No data. AFL bitmap coverage remains separate.

Review validation: 47 eval tests and 4 server/discovery tests pass (9 new tests
beyond the original 42). The existing browser smoke also passes with added
checks for separate m5 cards and failed B5 badges, across all three pages and
four viewport widths. UI styling and page structure remain unchanged.

### Closed runs from the December delivery

Point --results-root at a deduplicated target/fuzzer/run tree. Numeric runs
and named directories containing run_meta.json are discovered. Named candidate
runs can be inspected individually. The M5-only filter selects the named
m5_01 snapshot as well. The accounting panel separates P3 and C6 from the
final queue linkage and shows incomplete model evidence as a subtotal only.
Use [the evaluation handoff](../eval/FINAL_STUDY.md) for archive and timing
limitations. The 5-second refresh reads the latest files. It does not
simulate live activity from a finished run.
