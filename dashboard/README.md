# Smart Fuzzer — B3 dashboard

A read-only experiment dashboard with Overview, LLM Analytics and Experiment
Comparison views. The dark interface uses navy surfaces, restrained color,
responsive cards and SVG charts. It has no runtime packages, CDN resources,
external fonts, build step or model calls. Python 3.10+ and a modern browser
are sufficient.

[최종 시연 화면 13장 · 2026-12-14](docs/20261214/README.md) · [MuJS 검증 보고서와 결과표](docs/20261214/REPORT.md)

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

## 시연과 오류 해결

저장소 루트에서 종료 실험 사본이 있는 폴더를 선택합니다.

```bash
python3 dashboard/server.py --results-root /absolute/path/to/copied/results --host 127.0.0.1 --port 3000
```

브라우저에서 `http://127.0.0.1:3000`을 엽니다. 화면 오른쪽에서 대상과 회차를 선택하고 M5 실험만 보기로 단독 실험을 확인합니다. 단일 실행의 n=1 표시는 현재 카드의 범위입니다. 비교 표본 수는 실험 비교에서 별도로 확인합니다. 종료할 때 **이 서버를 시작한 터미널에서 Ctrl+C**를 누릅니다.

| 화면 또는 증상 | 조치 |
|---|---|
| 포트 사용 중 | 다른 프로세스를 중단하지 말고 `--port 3001`로 시작한 뒤 주소도 변경합니다. |
| 불러온 실험이 없음 | 루트 바로 아래에 대상/퍼저/회차가 있는지 확인합니다. 단일 폴더는 `python3 dashboard/server.py /path/to/run`으로 엽니다. |
| 연결 끊김 또는 갱신 지연 | 서버 터미널과 주소를 확인합니다. 마지막 표시값이 남을 수 있습니다. 탭이 보이는 동안 5초마다 재시도하며 ↻ 버튼으로 즉시 갱신합니다. |
| 불완전한 로그 | 작성 중인 마지막 줄은 다음 갱신까지 기다립니다. 종료 파일의 손상은 B1로 확인합니다. |
| API 비용 또는 P1 데이터 없음 | 모델 ID, B4 완료 상태와 실행 ID를 확인합니다. AFL 단독의 LLM 로그 부재는 정상입니다. 미측정을 0으로 해석하지 않습니다. |
| 기준선이 보이지 않음 | 커밋, 실제 실행 시간, 장비와 설정을 대조합니다. B6의 승인된 예외는 대시보드에 자동 적용되지 않습니다. |

실행 중 카드와 큐 통계는 잠정값입니다. 종료 시각만 있고 종료 코드가 없는 경우 종료 증빙을 확인합니다. 공식 비교는 B6 결과와 제외 사유를 함께 사용합니다. 로그상 해결은 목표 분기의 정확한 해결을 보장하지 않습니다.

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

Discovery includes numeric repetitions, m5_NN and named metadata folders under afl/hyllfuzz/smart;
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

## 12월 14일 시연 화면

위 문서 사진은 이전 화면입니다. 현재 기본 화면은 단일 실행을 표시합니다.
저장소 루트에서 다음처럼 실행하고 브라우저로 http://127.0.0.1:3000 을 엽니다.
서버를 띄운 터미널에서 Ctrl+C로 종료합니다.

```sh
python3 dashboard/server.py /path/to/results/mujs/smart/m5_05
python3 dashboard/server.py /path/to/results/calc/smart/01
```

- 5초마다 호출 메타데이터를 다시 읽습니다. CLI 사용량의 일반 입력에 캐시 쓰기·읽기를 한 번 더해 전체 입력을 구성합니다. JSONL은 이미 캐시를 포함합니다. 두 자료는 합산하지 않습니다. 메타데이터가 없는 기존 실행은 지연될 수 있는 JSONL로 표시합니다. 누락 또는 손상된 사용량은 합계를 보류합니다.
- 가로축은 시작 시각부터 설정한 분까지 고정합니다. 상단 수치는 전체 기록 기준입니다. 실행 정보가 없으면 폴더명과 AFL 시각을 사용합니다. 화면의 Edge는 Bitmap 점유율에서 환산하며 P1 판정에 쓰지 않습니다.
- +cov 비용의 분모는 직접 반입된 +cov 입력 수입니다. 전체 반입 기준 비용은 고급 분석에서 따로 확인합니다. 크래시 시각은 파일 수정 시각입니다. 이름순 마지막 100건의 일반 파일만 최대 512바이트까지 표시합니다. calc의 텍스트는 이스케이프하고 나머지는 HEX로 표시합니다. 외부에 공개하지 마세요.
- 기존 지표는 LLM 호출 분석 하단의 고급 분석에 있습니다. 실험 비교는 기본적으로 커밋과 시간까지 엄격히 구분합니다. B6의 승인된 MuJS 재시작 예외만 적용하려면 서버에 동일한 `--reviewed-commits REVIEW.json`을 전달합니다. 이때 B6 본 실험 필터가 적용됩니다. 기준선 커밋까지 자동 통합하지 않습니다. 12월 15일 승인된 MuJS·jq 공식 비교는 `--reviewed-commits eval/final_commits.json`으로 선택합니다. calc는 별도 사례로 조회합니다.
