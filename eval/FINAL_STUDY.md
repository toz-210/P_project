# Final study · offline handoff

Run from the repository root on an analysis machine. Work on copies of completed
archives, away from live experiments. These commands make no model calls and
launch no fuzzers. Python 3.10+ is sufficient for the reports. The optional
`--png` exporter uses Matplotlib (tested with 3.10.8). Without it, JSON, CSV
and both SVG reports remain available. B4 requires the existing isolated Linux
setup described in [COVERAGE_README.md](COVERAGE_README.md).

## December 15 comparison policy

For the closed 33-run set, see the [B6 results and reproduction commands](reports/final_b6/README.md).
Pass `--reviewed-commits eval/final_reviewed_commits.json --duration-tolerance-sec 2`
explicitly with `--final-study --submission --png`. The earlier restart examples
below remain scoped to MuJS Smart. Review does not change archive provenance.

## 1. Receive and audit

Keep the original tar and record its checksum. Use a new destination for each
trusted delivery. Confirm the actual root after unpacking. Never flatten runs
or copy one repetition over another.

```sh
sha256sum results_1212.tar.gz
python3 -m eval.unpack_results results_1212.tar.gz delivery-01 --copy-internal-links
ROOT=delivery-01
python3 -m eval.stats "$ROOT" --final-study --submission --output-dir review-before-p1
```

Inspect member types, names and uncompressed sizes before unpacking. By
default the unpacker rejects links, path traversal, special files and duplicate
files. The Dec 12 bundle contains internal hard links to initial seeds. Only
after auditing, use the option above to materialize references to prior regular
members as independent copies. No links are created. Reject external targets,
symlinks, indirect or forward references. Verify jq baseline 01 in each delivery. Select a single copy with audited timestamps.
The two earlier copies had matching content but different mtimes. Check the
corrected delivery independently.
It preserves regular-file mtimes including nanosecond PAX timestamps where
available. The separate --snapshot-queue-times flag only creates missing TSVs in the new copy using the B5
snapshot function. Keep the extraction log. Lost timestamp precision cannot
be restored. If extraction fails, set aside the partial directory. For data
already extracted, supply the existing root directly. Multiple disjoint delivery
roots may be passed to B6. Repeated run IDs across conditions are excluded within each data kind.
Inspect `warnings.txt` before presenting a result.

The final-study filter selects jq and mujs repetitions and calc case 01, 14,400 s
planned, AFL, HyLLfuzz and Smart with only M5 enabled. It works with baselines
alone. Only jq and mujs plan five runs per group. Check which of 01 to 05
are actually present. For m5_NN, B6 records evaluated_rep separately when
the target, Smart folder, run ID, M5-only flags and explicit null rep agree.
Candidate folders such as c_m2 remain outside the study. Keep a named
repetition and any renamed copy out of the same analysis.
The standard unfiltered CLI retains other experiments in separate groups.
Never use `--demo` for final reporting.

Verify target, seed source and contents, CPU, cores, machine, model, code
revision, tracked changes, launch command and any recorded script digests.
B5 captures explicit MIN_CALL_INTERVAL_SEC alongside existing allowlisted
settings. A default of 30 s when M5 is enabled comes from the proposed producer
configuration and may be overridden. The log cannot verify the effective
interval. Pacing and M5 changed together and their effects cannot be isolated.

B6 rejects early exits, failed/interrupted B5 records, exit 3 when recorded,
dirty revisions and conflicting commit evidence. If a sidecar is absent, B6
warns and uses completed metadata. Obtain independent exit evidence from A
before publication. The current launcher can omit exit status in run_meta.
Missing logs on AFL are expected. A missing LLM log on a model run cannot
establish zero cost. An incomplete cost record need not invalidate independent
P1 evidence.

## 2. Check costs and imports

```sh
LOG="$ROOT/mujs/hyllfuzz/01/agent/llm_calls.jsonl"
python3 -m eval.validate_log "$LOG"
python3 -m eval.cost "$LOG" --json
python3 -m eval.cost "$LOG" --exclude-first-sec 90
```

The optional cutoff uses recorded completion time and leaves full totals intact.
The pricing settings live in `pricing.py`. Both schedules use the approved
model ID, subtract both cache categories from total input once, and count
errors and retries. No aliases are silently resolved. If the run ID and
declared model match and the only other ID is sonnet on zero-token errors,
metrics.recorded_subtotal provides a diagnostic total for the recorded tokens.
Without corroborating timeout evidence the CLI exits 1, cost remains unavailable and B6 excludes
that run from comparisons. Missing usage cannot rule out unrecorded charges.

| USD per million tokens | Uncached | Write | Read | Output |
|---|---:|---:|---:|---:|
| Project C1, 2026-12-02 | 2.00 | 2.50 | 0.10 | 10.00 |
| Normalized sensitivity | 2.00 | 2.00 | 0.10 | 10.00 |

The [Anthropic pricing table](https://platform.claude.com/docs/en/about-claude/pricing)
for Sonnet 5.5 lists USD 4.00 for one-hour writes and USD 2.50 for five-minute
writes. The difference is USD 1.50 per million writes. The 17 fields do not
split TTLs. Neither estimate establishes an invoice or subscription charge.
Use project C1 for evaluation. Normalized cost is supplementary.
On the official **synthetic** log, 4,100 write tokens explain the entire
difference between USD 0.027426 and USD 0.025376. Total C2 stays 24,566.

Direct imports count regular AFL master queue entries matching
`id:...,sync:agent,src:...`, including entries without +cov. Descendants,
other sync sources and paths_total are excluded. Missing, empty or inconsistent
inventories yield N/A. The run-level ratio may exceed one. It cannot identify
which call generated an import. For M5, imports.linked separately joins
saved call metadata by ID and completion time to the full agent seed list and
the final master queue. It reports queued IDs, calls with imports, +cov entries
and calls with +cov. Missing or ambiguous links leave these details unavailable.
One M5 call can yield many inputs. One import within 600 seconds qualifies,
but final inventory can disagree with the recorded verdict. Never rewrite it.
Results count one recorded call once. P3
counts unique roadblocks with any logged solved decision. P4 and P5 definitions
are unchanged. Exact and incidental success require agreed call-to-input links,
target and edge evidence, and a rule for mixed outcomes from a single call.
Do not infer them from result, new_edges, input count or the offline replay study.

## 3. Prioritize final P1

The Dec 13 archives lack queue_times.tsv and include pre-start seed mtimes.
For a final checkpoint use the closed-queue checks in
[COVERAGE_README.md](COVERAGE_README.md). Do not synthesize a TSV to bypass
the time checks. Keep time-resolved P1, P2 and E1 unavailable until verified
times and initial-seed handling are agreed. Leave E2 pending independent
valid P1 and cost comparisons. Calc is a separate case study. Its standard
input profile is mock-tested only.

Ask A for the exact instrumented executable, notes, matching source/build
tree, source revision, GCC/gcov versions and approved gcovr version for each
target. Confirm those against the experimental binary's source revision.
The producer Git commit alone cannot prove target source identity. Use the
same build and toolchain across all three groups for a target. B4 records
the binary and .gcno hashes, tool versions, arguments, timeouts and supplied
revision. The revision is operator-reported. The engine does not attest it.

Set the capitalized path variables below to the supplied locations. Run once
per completed directory. B4 defaults to `@@` for MuJS and `. @@` for jq.
Optional JSON profiles with target, binary and args are supported through
`--target-config`. No target rebuild or changes to the original run are needed.

```sh
python3 -m eval.coverage "$ROOT/mujs/afl/01" "$MUJS_GCOV_BUILD" --binary "$MUJS_GCOV_BIN" --source-revision "$MUJS_REV" --final-only
python3 -m eval.coverage "$ROOT/jq/afl/01" "$JQ_GCOV_BUILD" --binary "$JQ_GCOV_BIN" --source-revision "$JQ_REV" --final-only
```

B4 replays the entire queue even in final-only mode. The default sibling
`01-coverage/` is discovered by B3 and B6. Check `measurement.json` status,
all seed diagnostics, final CSV, branch numerator and denominator. A missing
build, inconsistent queue, timeout or failed measurement leaves P1 unavailable.
A recorded zero numerator with a positive consistent denominator is valid.
Do not round timestamps into the run interval to force a pass. AFL bitmap,
paths and edges cannot replace P1.

Only with verified timing, collect the time series in a separate destination. Use the
same measurement settings for all groups in the comparison. Repeat the
association flag for every nondefault report. A single final checkpoint
cannot establish a curve.

```sh
RUN="$ROOT/mujs/afl/01"
python3 -m eval.coverage "$RUN" "$MUJS_GCOV_BUILD" --binary "$MUJS_GCOV_BIN" --source-revision "$MUJS_REV" --interval-sec 600 --output-dir series/mujs/afl/01
python3 -m eval.stats "$ROOT" --final-study --coverage "$RUN=series/mujs/afl/01" --output-dir series-check
```

## 4. Statistics and presentation

```sh
python3 -m eval.stats "$ROOT" --final-study --submission --png --output-dir final-review
python3 dashboard/server.py --results-root "$ROOT"
```

Use a new output directory outside result roots. The dashboard defaults to
http://127.0.0.1:3000 and uses strict matching. Its M5 filter selects only M5
runs while retaining comparison baselines. B6 is the source for reviewed
comparisons. A default B6 cohort separates target, exact actual duration,
planned duration, machine, seed source, commit, base, cores, script hashes and
explicit parameters. Methods and models stay separate. Incompatible P1
signatures or branch totals suppress P1 comparisons.

Only after an explicit protocol review, `--duration-tolerance-sec N` permits
up to N seconds of additional completion time and records the tolerance.
Early exits remain invalid. Only after team review of actual diffs and producer
conditions, `--reviewed-commits FILE` accepts a JSON object keyed by target.
Each entry needs a `commits` array of distinct full lowercase hashes and an
`approval` string referencing the decision. B6 retains the original metadata
and the supplied review. It cannot authenticate approval. Reviews must be explicitly selected. All other matching conditions still apply.

Read `statistics.json` for per-run evidence, sample sizes, means, medians,
sample variance, SD, tests, effect sizes and ratios. `summary.csv` contains
the long-form measurements and descriptive statistics. In each Smart vs
HyLLfuzz comparison inspect `relative_means`, `goals` and `normalized_goal`.
For either cost, reduction is 100 × (1 − mean Smart / mean HyLLfuzz).
Retention is 100 × mean Smart P1 / mean HyLLfuzz P1. Thresholds are 30%
and 95% respectively. A zero reference mean gives N/A. With fewer than two
valid independent runs per group, no comparison is made. Two to four runs
give preliminary estimates only. Inspect `incomplete_sample` with every status.

Two-sided Mann–Whitney uses alpha 0.05, exact label permutations for small
samples and tie-aware ranks. A12 is P(first > second) + 0.5 P(tie).
Below 0.5 favors Smart for cost and above 0.5 favors Smart for P1 when Smart
is first. These directions do not establish causal effects. Descriptive goals
are independent of significance. No multiple-testing correction is applied.
A nonsignificant difference cannot demonstrate equality.

`time_coverage.svg` and `cost_coverage.svg` remain available. Curves use
recorded call ends for estimated cost timing. The time mean uses the previous
observation over common support. PNG files in `figures/` are keyed by cohort
and figure number. See `index.json` for omissions and failures.

| Numbers | Content |
|---|---|
| 01–03 | Project cost, both cost schedules, disjoint token categories |
| 04–06 | Estimated cumulative cost, cumulative P1, P1 vs project cost |
| 07–08 | Savings and retention with goal lines |
| 09–10 | Calls vs imports, mean per-run imports per call |
| 11 | Reserved until exact and incidental outcomes can be validated |
| 12 | Repetition-level cost and branch counts |

For a smoke check only, use the synthetic example below. It has no B4 data
or baseline and cannot support comparison figures.

```sh
python3 -m eval.stats eval/fixtures/results --demo --png --output-dir fixture-review
```

## Submission checks · 2026-12-14

The optional `--submission` adds two files without changing B2 prices, verdicts
or B6 goals. All reports must stay outside the result and B4 directories.
Keep these files local until paths, metadata and experiment identifiers have
been reviewed for release.

- `report.csv` contains group statistics for C1–C6 (C2 by category), P1, P3,
  P4 and P6. Smart rows carry comparisons against compatible HyLLfuzz.
  One sample is one run. Variance uses n−1. Two-sided U uses tied midranks,
  exact label permutations up to 200,000 assignments, then a tie-corrected
  normal approximation. A12 is P(Smart > HyLLfuzz) plus half the ties, so
  smaller favors Smart for cost and larger for P1. A 95% descriptive retention
  threshold does not establish statistical noninferiority. Check exclusions
  and missing values before quoting results. Use statistics.json for goals.
- P2 is the first observed Smart time reaching the matching HyLLfuzz mean
  final P1. A missing curve or baseline gives unmeasured. A measured curve
  below that threshold gives not reached. P5 is a per-run histogram of
  first logged solve attempt numbers, ordered by call completion (ties
  withhold P5). Do not treat individual attempts or censored times as
  independent tests. P4 and P5 are limited to final call-only logs.
  P6 uses AFL's per-run unique_crashes counter, not confirmed unique bugs.
  Keep calc case 01 separate in the report. Both goals remain undetermined.
- `audit.json` retains source path, ID, commit, model, methods, time, C3 by
  roadblock, exclusion reasons, final queue and timestamp readiness. Use
  statistics.json for full metadata. A missing final inventory blocks timing
  attribution. This inventory check runs no programs from the archive.
- Optional PR #41 `agent/oversize_dropped.jsonl` records require a timezone-aware ts, roadblock,
  call_NNNNNN.py and integer size > 2048. An absent file gives unknown,
  an empty file gives zero records, a partial file gives only readable counts
  and line issues. Identical sizes can represent different drops. No record
  adds a call, import or solved outcome. All-dropped calls may appear as
  ordinary errors. Do not infer a cause from the error field alone.
- Queue diagnostics match saved IDs and metadata times to calls. Each direct
  input counts once and each associated call at most once, including +cov.
  Compare [0,600] seconds from the agent file mtime and separately from
  metadata end_time. File mtimes are proxies. Whole-second mtimes can
  truncate earlier than completion by less than a second. Check boundary
  calls and unknown timing. A conflicting clock or missing linkage cannot
  prove failure. Never overwrite logged P3 or C6. A single M5 call can
  generate many inputs. One timely import qualifies under the stated rule.
- The older unconfirmed-alias subtotal is diagnostic only. For confirmed
  300 s timeouts use the December 14 rule below.
- On this checkout main was 6160b75. PR #39 feb0c5c contains the main-run
  handoff. PR #40 dd7c058 describes later sandbox changes. PR #41 8320dc3
  documents the restart. None changes the pinned log or pricing documents.
  Omit m5_02_oversize, m5_03_aborted, pilots and offline samples. Use only
  corroborated repetitions 01–05. Never relabel an accident as a regular run.

### Historical MuJS restart sensitivity

By default commits stay separate. The historical `eval/mujs_restart.json`
covers only MuJS M5 01 versus 02–05. The earlier submission used
`eval/final_commits.json` for the two repeated targets. For the complete
33-run set use `eval/final_reviewed_commits.json` as described above.
The [team decision](../project_docs/decisions.md) covers the named series.
A new producer revision needs separate review. Duration, seed, machine,
measurement and model checks still apply. Exclude aborted copies and demos.

After all five runs arrive, compare the per-cohort results in Bash:

```bash
python3 -m eval.stats "$ROOT"/mujs/smart/m5_0{1..5} --final-study --reviewed-commits eval/mujs_restart.json --submission --output-dir with-first
python3 -m eval.stats "$ROOT"/mujs/smart/m5_0{2..5} --final-study --reviewed-commits eval/mujs_restart.json --submission --output-dir without-first
```

Compare like conditions only. Neither invocation approves comparisons across
baseline revisions. Do not pool means across cohorts. Keep the original raw
metadata. Note the cap change in the report even if no first-run input
exceeded 2048 bytes.

## Release review · 2026-12-12

Remote main remained at `6160b75`. The M5 pacing change `64f66f3` and A's
handoff at `85dd728` belong to open #39. Main's older status and incident
notes do not include that handoff. No shared pricing or log format changes
were merged. A's 60-prompt offline comparison is separate from this study.

| Open draft | Head | Base |
|---|---|---|
| #18 | 76d9a74 | main |
| #20 | 050929f | main |
| #21 | 9d96e30 | main |
| #28 | 791c3f7 | feat/eval-dashboard |

GitHub reported all four mergeable into their own bases. #28 split from #18
at `cc7df86`, before three later #18 commits. The local integration snapshot
`f6c516d` and reliability work `a24390b` are outside those PRs. The snapshot
copied B files, so its history does not include the original PR commits.
Local merge-tree checks with that snapshot plus reliability work show
add/add conflicts with all four drafts. Do not merge both delivery paths.

Prefer a single reviewed integration PR against main after explicit approval,
keeping existing drafts as references. Alternatively land #18, #20 and #21,
then update #28 to main and port the remaining integration changes separately.
Recheck A's producer version and repeat tests before release.

Baseline tests passed 158 evaluation and 5 HTTP checks. Final checks passed
175 evaluation and 5 HTTP tests with no skips. Chromium exercised three pages
at four widths, including M5 filtering and both prices. A new PNG test initially
selected the AFL comparison by position. It now selects the actual primary
comparison. A separate synthetic CLI smoke check read 15 temporary runs and
produced 11 PNGs, CSV, JSON, SVG and the reason for omitting figure 11.

Real GCC/gcov/gcovr tests used a disposable small C program. The two target
argument checks and the four-hour launcher check used mocks. No team archive,
production instrumented build, linked outcome evidence or billing records
were available. No experiments, paid calls, remote writes or PR changes
were performed.

## Historical December 14 handoff · C1 and presentation scope

The instructions in this section describe the earlier delivery. Both jq runs were subsequently received. For the final 33-run evaluation, follow the December 15 comparison section above.

The size-cap branch at 286cfd5 adds the zero-token timeout decision missing
from the supplied decisions snapshot. The rate table and the JSONL contract
are unchanged. For verified timeouts, C3 includes the call, C2 records zero
and C1 includes zero. B2 checks the run identity, declared price model, the
four explicit JSONL zeros, error result, exact sonnet alias and matching
numbered call metadata with the producer's 300 s timeout error and no billed
usage. No global alias is introduced. An incomplete JSONL row never qualifies.

The sensitivity scenario substitutes the same run's median for each disjoint
category (uncached input, cache write, cache read, output) using priced,
non-error calls. It never adds cache to the inclusive JSONL input. The
scenario is unavailable without peers. See statistics.json for sample sizes,
component medians, hypothetical totals and both mean-ratio tests. The
hypothetical cost is not measured usage.

Use a fresh output directory. In Bash, pass only completed run directories.
Keep each matching final-only B4 folder beside its run. After receiving jq
m5_04 and m5_05, verify both IDs, exits and measurements before re-running.
The glob includes the two new repetitions automatically. Keep calc separate.

```bash
python3 -m eval.stats "$ROOT"/{jq,mujs}/{afl,hyllfuzz}/0[1-5] \
  "$ROOT"/{jq,mujs}/smart/m5_0[1-5] --final-study --submission --png \
  --reviewed-commits eval/final_commits.json --output-dir "$OUT"
python3 dashboard/server.py --results-root "$ROOT" --reviewed-commits eval/final_commits.json
```

- Use **presentation.csv** for the talk. **report.csv**, summary.csv,
  statistics.json and audit.json preserve the internal research data,
  including legacy verdict and roadblock metrics. P6 is reserved for the
  separate calc case study. One call can import multiple +cov inputs.
  The unit price divides recorded C1 by +cov inputs, never by +cov calls.
- PNGs 13–15 are opt-in with `--submission --png`. The existing twelve
  export slots are unchanged for normal exports. Inspect figures/index.json
  before using a figure. Keep unavailable values blank or marked N/A.
- Receive each B4 report as a sibling `<run>-coverage/` or use
  `--coverage RUN=REPORT_DIR`. Request AFL, HyLLfuzz and M5 measurements at
  600 s intervals with 10 s input timeout, identical build and denominator,
  including the final checkpoint. Verify measurement.json, coverage.csv
  and gcovr-summary.json against the original run ID and start time.
  A final-only measurement cannot establish E1 or P2.
- E1 uses cumulative C1 at call completion and measured B4 samples.
  For compatible B4 summaries only, the additional branch count is the
  difference of means versus AFL. No per-branch sets are supplied. E2
  divides that signed difference by mean C1 over the same measured arm
  repetitions, requiring positive mean cost and complete matching C1.
  No pooling across targets, measurement signatures or unreviewed cohorts.
  This descriptive ratio is not evidence of noninferiority.
